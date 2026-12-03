import frappe

from chw.programmes import MASTERS_MODULE


def execute():
	"""Outreach Clinic is a master and is listed under Masters. Take it out
	of every other App Module Setting (the Cancer one) so it no longer shows
	as a card on Home."""
	parents = frappe.get_all(
		"App Module DocType Item",
		filters={
			"parenttype": "App Module Setting",
			"doctype_name": "Outreach Clinic",
			"parent": ["!=", MASTERS_MODULE],
		},
		pluck="parent",
	)
	for name in set(parents):
		module = frappe.get_doc("App Module Setting", name)
		for row in [r for r in module.doctypes if r.doctype_name == "Outreach Clinic"]:
			module.remove(row)
		module.save(ignore_permissions=True)
