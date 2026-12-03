import frappe


def execute():
	"""My Work gets an on/off switch for each programme (Programme setup).
	Sites that were running before it have no stored values, and an unset
	tick reads as off when the settings are saved. Store "on" for every
	programme so My Work stays where it was until someone switches it off."""
	frappe.reload_doc("chw_master", "doctype", "app_setting")
	for key in ("mch", "palliative", "mental_health", "ncd", "cancer"):
		field = f"my_work_{key}"
		stored = frappe.db.sql(
			"select 1 from tabSingles where doctype='App Setting' and field=%s", field
		)
		if not stored:
			frappe.db.set_single_value("App Setting", field, 1)
	# the earlier single switch, if a site ever stored it
	frappe.db.sql("delete from tabSingles where doctype='App Setting' and field='enable_my_work'")
