import frappe

from chw.programmes import MASTERS_MODULE


def execute():
	"""Screening: a second card for the Main Screening Form (renamed Patient
	Registration) listing everyone who gave consent. Put it in the module that
	holds the form, right after it, once; a label someone set by hand is kept."""
	if frappe.db.exists(
		"App Module DocType Item", {"parenttype": "App Module Setting", "doctype_name": "Main Screening Form", "route": "screening"}
	):
		return
	parent = frappe.db.get_value(
		"App Module DocType Item",
		{
			"parenttype": "App Module Setting",
			"doctype_name": "Main Screening Form",
			"parent": ["!=", MASTERS_MODULE],
		},
		"parent",
	)
	if not parent:
		return
	module = frappe.get_doc("App Module Setting", parent)
	rows = list(module.doctypes)
	at = next(i for i, r in enumerate(rows) if r.doctype_name == "Main Screening Form") + 1
	module.append("doctypes", {"doctype_name": "Main Screening Form", "label": "Screening", "icon": "clipboard-check", "route": "screening"})
	new = module.doctypes.pop()
	module.doctypes.insert(at, new)
	for idx, row in enumerate(module.doctypes, 1):
		row.idx = idx
	module.save(ignore_permissions=True)
