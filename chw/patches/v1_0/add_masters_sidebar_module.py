from chw.programmes import sync_programme_modules


def execute():
	"""The CHW app's sidebar has a Masters section for the programmes that
	are on (Cancer: outreach clinics, sites, places, health workers and the
	screening lists). Sites that were running before it get its App Module
	Setting here; sync_programme_modules builds it from the programmes that
	are switched on."""
	sync_programme_modules()
