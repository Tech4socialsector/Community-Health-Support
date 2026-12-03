import frappe


def execute():
	"""Patient Registration stops at the consent, so the first question of each
	screening (Oral Examination, Breast Symptoms, Cervical Screening) is no
	longer required just because consent is Yes - it is answered at Screening,
	and still needed to finish a screening. Reload the form's meta."""
	frappe.reload_doc("cancer", "doctype", "main_screening_form")
