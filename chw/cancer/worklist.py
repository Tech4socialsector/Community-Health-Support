"""Clinic worklist: everyone who has moved to Clinical Evaluation, with where
their evaluation stands. The Vue app opens this page from the Clinical
Evaluation tile (pages/ClinicalWorklist.vue)."""

import frappe
from frappe import _
from frappe.desk.reportview import get_match_cond
from frappe.utils import getdate

from chw.cancer.doctype.main_screening_form.main_screening_form import REFERRAL_FIELDS, referred_condition

SITES = tuple(REFERRAL_FIELDS)


def referred_count():
	"""The Home tile's number for Clinical Evaluation: everyone referred (the
	worklist's Total referred), not only the evaluations started so far.
	Same rule and permissions as get_clinical_worklist."""
	if not frappe.has_permission("Main Screening Form", "read"):
		return None
	return frappe.db.sql(
		f"""select count(*) from `tabMain Screening Form`
		where {referred_condition()} {get_match_cond("Main Screening Form")}"""
	)[0][0]


@frappe.whitelist()
def get_clinical_worklist():
	"""Every Main Screening Form with at least one screening finished with
	Referral = Yes (the rule the Clinical Evaluation form uses), and its
	evaluation's status:

	- to_evaluate: no Clinical Evaluation yet (or only cancelled ones)
	- in_progress: saved, not submitted
	- completed: submitted

	The user's own read permissions on both forms apply. Filtering and
	counting happen in the page."""
	if not frappe.has_permission("Clinical Evaluation", "read") or not frappe.has_permission(
		"Main Screening Form", "read"
	):
		frappe.throw(_("You don't have access to Clinical Evaluation."), frappe.PermissionError)

	site_columns = ", ".join(f"`{site}_finished`, `{site}_finished_on`, `{field}`" for site, field in REFERRAL_FIELDS.items())
	screenings = frappe.db.sql(
		f"""select name, name1, age, gender, mobile_number, village, owner, {site_columns}
		from `tabMain Screening Form`
		where {referred_condition()}
			{get_match_cond("Main Screening Form")}""",
		as_dict=True,
	)
	if not screenings:
		return []

	evaluations = {}
	for evaluation in frappe.get_all(
		"Clinical Evaluation",
		filters={"main_screening_form": ["in", [s.name for s in screenings]], "docstatus": ["<", 2]},
		fields=["name", "main_screening_form", "docstatus"],
		order_by="creation asc",
	):
		evaluations[evaluation.main_screening_form] = evaluation

	owners = {s.owner for s in screenings}
	full_names = {
		u.name: u.full_name or u.name
		for u in frappe.get_all("User", filters={"name": ["in", list(owners)]}, fields=["name", "full_name"])
	}

	rows = []
	for s in screenings:
		sites = [site for site, field in REFERRAL_FIELDS.items() if s.get(field) == "Yes" and s.get(f"{site}_finished")]
		finished_on = [getdate(s.get(f"{site}_finished_on")) for site in sites if s.get(f"{site}_finished_on")]
		evaluation = evaluations.get(s.name)
		if not evaluation:
			status = "to_evaluate"
		elif evaluation.docstatus == 1:
			status = "completed"
		else:
			status = "in_progress"
		rows.append(
			{
				"screening": s.name,
				"patient_name": s.name1,
				"age": s.age,
				"gender": s.gender,
				"mobile_number": s.mobile_number,
				"village": s.village,
				"screened_by": full_names.get(s.owner, s.owner),
				"sites": sites,
				"referred_on": str(min(finished_on)) if finished_on else None,
				"status": status,
				"evaluation": evaluation.name if evaluation else None,
			}
		)
	# Oldest referral first - the one waiting longest is at the top.
	rows.sort(key=lambda r: (r["referred_on"] or "9999-99-99", r["screening"]))
	return rows


# ---- Screening: everyone who gave consent ---------------------------------
#
# The Patient Registration (Main Screening Form) is the first desk: the
# person's details and consent. Once consent is Yes the person goes on to the
# screening desk (the doctor or nurse who does the Oral, Breast and Cervical
# screenings) - this list, the Screening card on Home. Same record, so the
# screening opens on the registration the person already has.


def screening_count():
	"""The Home tile's number for Screening: everyone who gave consent."""
	if not frappe.has_permission("Main Screening Form", "read"):
		return None
	return frappe.db.sql(
		f"""select count(*) from `tabMain Screening Form`
		where consent_given = 'Yes' {get_match_cond("Main Screening Form")}"""
	)[0][0]


@frappe.whitelist()
def get_screening_worklist():
	"""Every Main Screening Form with consent Yes, and where its screening
	stands. Breast and Cervical apply to women only (not Male), Oral to all.

	- to_screen: no screening finished yet
	- in_progress: some finished, some still to do
	- screened: every screening that applies is finished

	The user's own read permissions apply. Filtering and counting happen in
	the page."""
	if not frappe.has_permission("Main Screening Form", "read"):
		frappe.throw(_("You don't have access to Screening."), frappe.PermissionError)

	site_columns = ", ".join(f"`{site}_finished`, `{site}_screening_status`" for site in SITES)
	screenings = frappe.db.sql(
		f"""select name, name1, age, gender, mobile_number, village, owner, consent_date, creation, {site_columns}
		from `tabMain Screening Form`
		where consent_given = 'Yes' {get_match_cond("Main Screening Form")}""",
		as_dict=True,
	)
	owners = {s.owner for s in screenings}
	full_names = {
		u.name: u.full_name or u.name
		for u in frappe.get_all("User", filters={"name": ["in", list(owners)]}, fields=["name", "full_name"])
	} if owners else {}

	rows = []
	for s in screenings:
		sites = {}
		for site in SITES:
			if site != "oral" and s.gender == "Male":
				continue
			sites[site] = {
				"finished": bool(s.get(f"{site}_finished")),
				"status": s.get(f"{site}_screening_status") or "Pending",
			}
		done = [site for site, v in sites.items() if v["finished"]]
		if len(done) == len(sites):
			status = "screened"
		elif done or any(v["status"] == "In Progress" for v in sites.values()):
			status = "in_progress"
		else:
			status = "to_screen"
		rows.append(
			{
				"registration": s.name,
				"patient_name": s.name1,
				"age": s.age,
				"gender": s.gender,
				"mobile_number": s.mobile_number,
				"village": s.village,
				"registered_by": full_names.get(s.owner, s.owner),
				"consent_date": str(getdate(s.consent_date or s.creation)),
				"sites": sites,
				"status": status,
			}
		)
	# Oldest consent first - the one waiting longest is at the top.
	rows.sort(key=lambda r: (r["consent_date"], r["registration"]))
	return rows


# ---- Patient Registration: eligible people, and who is registered ------------
#
# Every family member who is eligible for cancer screening appears here on
# their own - no ID to type - as "To register". Start registration opens a
# new Patient Registration (Main Screening Form) with the family member
# already picked; the staff fill in the rest. Nothing is created until they
# save. Registered people stay in the list with their consent answer; a
# Yes sends them on to Screening.


@frappe.whitelist()
def get_registration_worklist():
	"""Eligible family members without a registration yet (to_register) and
	every registration (consent_yes / consent_no), under the user's own read
	permissions. Filtering and counting happen in the page."""
	if not frappe.has_permission("Main Screening Form", "read"):
		frappe.throw(_("You don't have access to Patient Registration."), frappe.PermissionError)

	registrations = frappe.get_list(
		"Main Screening Form",
		fields=["name", "fmid", "name1", "age", "gender", "mobile_number", "village", "consent_given", "consent_date", "creation"],
		limit_page_length=0,
	)
	registered = {r.fmid for r in registrations if r.fmid}

	rows = []
	for r in registrations:
		rows.append(
			{
				"member": r.fmid,
				"registration": r.name,
				"patient_name": r.name1,
				"age": r.age,
				"gender": r.gender,
				"mobile_number": r.mobile_number,
				"village": r.village,
				"consent": r.consent_given,
				"consent_date": str(getdate(r.consent_date)) if r.consent_date else None,
				"status": "consent_yes" if r.consent_given == "Yes" else "consent_no" if r.consent_given == "No" else "registered",
				"sort": "1" + str(r.creation),
			}
		)

	if frappe.has_permission("Family members", "read"):
		members = frappe.get_list(
			"Family members",
			filters={"cancer_screening_eligible": "Yes"},
			fields=["name", "family_member", "age", "gender", "phone_number", "village", "creation"],
			limit_page_length=0,
		)
		for m in members:
			if m.name in registered:
				continue
			rows.append(
				{
					"member": m.name,
					"registration": None,
					"patient_name": m.family_member,
					"age": m.age,
					"gender": m.gender,
					"mobile_number": m.phone_number,
					"village": m.village,
					"consent": None,
					"consent_date": None,
					"status": "to_register",
					"sort": "0" + str(m.creation),
				}
			)

	# Waiting people first (the one waiting longest on top), then the registered.
	rows.sort(key=lambda r: r["sort"])
	for r in rows:
		del r["sort"]
	return rows


def registration_count():
	"""The Home tile's number for Patient Registration: the registration list's
	Total - the people still to register plus every registration - so the tile
	and the list agree. Same rule and permissions as get_registration_worklist."""
	if not frappe.has_permission("Main Screening Form", "read"):
		return None
	registrations = frappe.get_list("Main Screening Form", fields=["name", "fmid"], limit_page_length=0)
	count = len(registrations)
	if frappe.has_permission("Family members", "read"):
		registered = {r.fmid for r in registrations if r.fmid}
		eligible = frappe.get_list(
			"Family members", filters={"cancer_screening_eligible": "Yes"}, pluck="name", limit_page_length=0
		)
		count += len([name for name in eligible if name not in registered])
	return count
