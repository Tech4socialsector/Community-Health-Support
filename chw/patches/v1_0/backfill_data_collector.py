import frappe


def execute():
	"""Data Collector (health_worker_name) was only filled by Desk's form
	script, so households and family members made in the Vue app have it
	empty. Fill the empty ones: a household from the Health Worker of the user
	who created it; a family member from its household's Data Collector, else
	from the Health Worker of the user who created it. Records whose creator
	has no Health Worker stay empty. Modified dates are left alone."""
	worker_of = {}
	for row in frappe.get_all("Health Worker", filters={"user": ["is", "set"]}, fields=["name", "user"], order_by="creation asc"):
		worker_of.setdefault(row.user, row.name)
	if not worker_of:
		return

	empty = ["in", ["", None]]
	households = frappe.get_all("Household profile", filters={"health_worker_name": empty}, fields=["name", "owner"])
	for hh in households:
		if worker := worker_of.get(hh.owner):
			frappe.db.set_value("Household profile", hh.name, "health_worker_name", worker, update_modified=False)

	members = frappe.get_all("Family members", filters={"health_worker_name": empty}, fields=["name", "owner", "hhid"])
	for member in members:
		worker = (
			member.hhid and frappe.db.get_value("Household profile", member.hhid, "health_worker_name")
		) or worker_of.get(member.owner)
		if worker:
			frappe.db.set_value("Family members", member.name, "health_worker_name", worker, update_modified=False)
