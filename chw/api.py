from io import BytesIO
import re

import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.query_builder.functions import IfNull
from pypika.analytics import RowNumber
from pypika.terms import ExistsCriterion
from frappe.utils.file_manager import get_file_path
from PIL import Image
from frappe.utils import getdate, add_days, add_months, cint

from chw.programmes import MASTERS_MODULE, is_doctype_disabled, my_work_enabled, my_work_work_order_keys


PRIVILEGED_ROLES = {'Administrator', 'System Manager', 'Program Coordinator'}


def get_week_bounds(any_date=None):
    """Return (monday, sunday) of the week containing any_date (defaults to today)."""
    any_date = getdate(any_date) if any_date else getdate(frappe.utils.nowdate())
    week_start = add_days(any_date, -any_date.weekday())
    week_end = add_days(week_start, 6)
    return week_start, week_end


def get_period_bounds(view_mode, any_date=None):
    """Return (start, end) of the reporting period containing any_date.

    view_mode='day' scopes the period to that single day; anything else
    (default 'week') scopes it to the Monday-Sunday week containing it.
    """
    if view_mode == 'day':
        day = getdate(any_date) if any_date else getdate(frappe.utils.nowdate())
        return day, day
    return get_week_bounds(any_date)


@frappe.whitelist()
def get_current_health_worker():
    """Resolve the Health Worker record linked to the logged-in user, if any."""
    if frappe.session.user in ('Administrator', 'Guest'):
        return None
    return frappe.db.get_value('Health Worker', {'user': frappe.session.user}, 'name')


def fill_data_collector(doc):
    """Data Collector (health_worker_name) when it is empty: the Health Worker
    of the logged-in user, else - for a family member - the household's. Done
    on the server so the Vue app and the API get it too, not only Desk's form
    script. A user with no Health Worker record leaves it empty."""
    if doc.get('health_worker_name'):
        return
    worker = get_current_health_worker()
    if not worker and doc.get('hhid'):
        worker = frappe.db.get_value('Household profile', doc.hhid, 'health_worker_name')
    if worker:
        doc.health_worker_name = worker


@frappe.whitelist()
def get_villages():
    """Return all village names for the dashboard's Village filter."""
    return frappe.get_all('Village', pluck='name', order_by='name asc')


@frappe.whitelist(allow_guest=True)
def get_app_branding():
    """Return the CHW Vue app's configurable logo/name/login text, set from
    the desk via App Setting, for the header and login page to render."""
    settings = frappe.get_single('App Setting')
    return {
        'app_name': settings.app_name or 'CHW',
        'app_logo': settings.app_logo or None,
        'login_headline': settings.login_headline or None,
        'login_description': settings.login_description or None,
    }


PWA_ICON_SIZES = [64, 192, 512]


@frappe.whitelist(allow_guest=True)
def get_pwa_manifest():
    """Serve the Web App Manifest with icons pointing at App Setting.app_logo
    (resized on request by get_pwa_icon below) instead of the static PNGs
    vite-plugin-pwa bakes in at build time - so a PWA install picks up
    whatever logo is actually configured, not whatever was uploaded when the
    app was last built. Most phones only fetch icons at install time, so
    changing the logo later won't update an already-installed icon without a
    reinstall - there's no push mechanism for that on any platform."""
    settings = frappe.get_single('App Setting')
    app_name = settings.app_name or 'CHW'
    icon_version = _app_logo_cache_key(settings.app_logo)

    icons = [
        {
            'src': f'/api/method/chw.api.get_pwa_icon?size={size}&v={icon_version}',
            'sizes': f'{size}x{size}',
            'type': 'image/png',
        }
        for size in PWA_ICON_SIZES
    ]
    icons.append({
        'src': f'/api/method/chw.api.get_pwa_icon?size=512&maskable=1&v={icon_version}',
        'sizes': '512x512',
        'type': 'image/png',
        'purpose': 'maskable',
    })

    manifest = {
        'id': '/chw/',
        'name': app_name,
        'short_name': app_name,
        'description': 'Community health worker data capture and follow-up tracking.',
        'start_url': '/chw/',
        'scope': '/chw/',
        'display': 'standalone',
        'background_color': '#ffffff',
        'theme_color': '#111827',
        'icons': icons,
    }

    frappe.response['type'] = 'download'
    frappe.response['filename'] = 'manifest.webmanifest'
    frappe.response['filecontent'] = frappe.as_json(manifest)
    frappe.response['content_type'] = 'application/manifest+json'
    frappe.response['display_content_as'] = 'inline'


def _app_logo_cache_key(app_logo):
    """A cache/URL-busting key that changes exactly when the logo does -
    the logo's own path already changes on every re-upload (Frappe names
    uploaded files uniquely), so it doubles as a fingerprint with no extra
    bookkeeping needed."""
    return frappe.utils.sha256_hash(app_logo or 'default')[:12]


@frappe.whitelist(allow_guest=True)
def get_pwa_icon(size='512', maskable=None):
    """Resize App Setting.app_logo into a square PNG at the requested size
    for the PWA manifest (see get_pwa_manifest) - phones expect specific
    icon sizes in specific formats, so the raw uploaded logo (whatever
    aspect ratio/format an admin uploaded) can't be linked directly.
    maskable=1 additionally pads the image to a safe zone on a solid
    background, per the maskable icon spec, so platforms that crop PWA
    icons into a circle/squircle don't cut off the logo's edges."""
    size = frappe.utils.cint(size) or 512
    if size not in PWA_ICON_SIZES:
        size = min(PWA_ICON_SIZES, key=lambda s: abs(s - size))
    is_maskable = frappe.utils.cint(maskable) == 1

    settings = frappe.get_single('App Setting')
    cache_key = f'pwa-icon:{_app_logo_cache_key(settings.app_logo)}:{size}:{int(is_maskable)}'
    cached = frappe.cache().get_value(cache_key)

    if cached is None:
        cached = _render_pwa_icon(settings.app_logo, size, is_maskable)
        frappe.cache().set_value(cache_key, cached, expires_in_sec=3600)

    frappe.response['type'] = 'download'
    frappe.response['filename'] = f'pwa-icon-{size}.png'
    frappe.response['filecontent'] = cached
    frappe.response['content_type'] = 'image/png'
    frappe.response['display_content_as'] = 'inline'


def _render_pwa_icon(app_logo, size, is_maskable):
    source = None
    if app_logo:
        try:
            with open(get_file_path(app_logo), 'rb') as f:
                source = Image.open(f)
                source.load()
        except Exception:
            frappe.log_error(title='PWA icon: failed to read App Setting.app_logo')
            source = None

    if source is None:
        # No logo configured (or it failed to load) - a plain colored
        # square beats a broken image in the install prompt/home screen.
        canvas = Image.new('RGB', (size, size), '#111827')
    else:
        source = source.convert('RGBA')
        # Center-crop to square before scaling, so an arbitrary-aspect-ratio
        # upload (a wide logo, a tall one) doesn't get squashed.
        w, h = source.size
        edge = min(w, h)
        left, top = (w - edge) // 2, (h - edge) // 2
        source = source.crop((left, top, left + edge, top + edge))

        if is_maskable:
            # Maskable icons must keep their subject inside an ~80% "safe
            # zone" - platforms that crop into a circle/squircle shape may
            # cut off anything closer to the edge than that.
            safe_size = int(size * 0.8)
            source = source.resize((safe_size, safe_size), Image.LANCZOS)
            corner = source.getpixel((0, 0))
            fill = corner[:3] if isinstance(corner, tuple) else (17, 24, 39)
            canvas = Image.new('RGB', (size, size), fill)
            offset = (size - safe_size) // 2
            canvas.paste(source, (offset, offset), source)
        else:
            source = source.resize((size, size), Image.LANCZOS)
            canvas = Image.new('RGB', (size, size), '#ffffff')
            canvas.paste(source, (0, 0), source)

    buffer = BytesIO()
    canvas.save(buffer, format='PNG')
    return buffer.getvalue()


@frappe.whitelist()
def search_list(doctype, search_term, fields, search_fields):
    """OR-search search_term across search_fields, returning the given
    fields - the mobile list view's single search box (replacing several
    stacked per-field filters, which don't fit well on a small screen) needs
    to match any one of several fields at once. The v2 REST document-list
    endpoint DoctypeList.vue otherwise uses (/api/v2/document/<doctype>)
    only takes `filters`, which Frappe always ANDs together field-by-field -
    there's no way to express "Village OR Head of Family OR ..." through it.
    frappe.get_list's or_filters parameter (unlike that REST endpoint) does
    support this directly. Runs with the same permission enforcement as any
    other list fetch (frappe.get_list checks doctype/row permissions itself,
    same as DoctypeList's normal query) - no extra doctype allowlist here,
    since this can't do anything a permitted, filtered list fetch couldn't."""
    fields = frappe.parse_json(fields)
    search_fields = frappe.parse_json(search_fields)
    search_term = (search_term or '').strip()

    if not search_term or not search_fields:
        return frappe.get_list(doctype, fields=fields, limit_page_length=20, order_by='modified desc')

    or_filters = [[field, 'like', f'%{search_term}%'] for field in search_fields]
    return frappe.get_list(
        doctype,
        fields=fields,
        or_filters=or_filters,
        limit_page_length=20,
        order_by='modified desc',
    )


SYSTEM_ADMIN_ROLES = {'Administrator', 'System Manager'}


@frappe.whitelist()
def get_current_user_context():
    """Return whether the logged-in user has a privileged (System Manager /
    Program Coordinator / Administrator) role, so the Vue app can show or
    hide privileged-only UI (e.g. the App Settings dialog) without exposing
    the full role list. `is_system_admin` is the narrower System Manager /
    Administrator check, for UI that's more sensitive than general app
    content settings (e.g. email server configuration)."""
    user_roles = set(frappe.get_roles())
    return {
        'is_privileged': bool(PRIVILEGED_ROLES & user_roles),
        'is_system_admin': bool(SYSTEM_ADMIN_ROLES & user_roles),
        # App Setting -> My Work (Programme setup): when off, the app hides
        # My Work everywhere.
        'my_work_enabled': my_work_enabled(),
        # The user's own roles, for form conditions like Desk's
        # frappe.user.has_role(...) (see frontend data/dependsOn.js).
        'roles': sorted(user_roles),
    }


def row_visible_to_user(row, user_roles):
    """A CHW Dashboard Card row (`enabled` + `restrict_by_role` +
    comma-separated `roles`) is visible if enabled and either
    role-restriction is off or the row shares at least one role with the
    current user."""
    if not row.enabled:
        return False
    if not row.restrict_by_role:
        return True
    allowed_roles = {r.strip() for r in (row.roles or '').split(',') if r.strip()}
    return bool(allowed_roles & user_roles)


def module_visible_to_user(module_doc, user_roles):
    """An App Module Setting doc is visible if enabled and either
    role-restriction is off or its `roles` child table shares at least one
    role with the current user."""
    if not module_doc.enabled:
        return False
    if not module_doc.restrict_by_role:
        return True
    allowed_roles = {r.role for r in (module_doc.roles or [])}
    return bool(allowed_roles & user_roles)


def _doctype_connection_links(doctype):
    """The DocType's own Desk "Connections" (its Links table, plus any
    Customize Form additions, both merged into meta.links) as plain
    {doctype, fieldname} pairs. Child-table links are skipped - their link
    field sits on a child row, not on the connected document itself, so a
    plain {fieldname: name} filter can't count or prefill them."""
    links = []
    for link in frappe.get_meta(doctype).links or []:
        if link.hidden or link.is_child_table or not link.link_doctype or not link.link_fieldname:
            continue
        if is_doctype_disabled(link.link_doctype):
            continue
        links.append({'doctype': link.link_doctype, 'fieldname': link.link_fieldname})
    return links


@frappe.whitelist()
def get_app_modules():
    """Return the CHW Vue app's navigation modules (from the standalone App
    Module Setting doctype), filtered to those enabled and visible to the
    current user's roles. Each module lists the sidebar DocTypes it exposes,
    each with its Desk connections (`links`) so the sidebar can nest a
    DocType's connected forms under it."""
    if frappe.session.user == 'Guest':
        frappe.throw(_('Not permitted'), frappe.PermissionError)

    user_roles = set(frappe.get_roles())
    names = frappe.get_all('App Module Setting', pluck='name', order_by='sort_order asc')

    modules = []
    for name in names:
        module_doc = frappe.get_cached_doc('App Module Setting', name)
        if not module_visible_to_user(module_doc, user_roles):
            continue
        doctypes = [
            {
                'doctype_name': item.doctype_name,
                'label': item.label or item.doctype_name,
                'icon': item.icon or module_doc.icon or 'file-text',
                'route': item.route or frappe.scrub(item.doctype_name).replace('_', '-'),
                'links': _doctype_connection_links(item.doctype_name),
            }
            for item in (module_doc.doctypes or [])
            if item.doctype_name
            and not is_doctype_disabled(item.doctype_name)
            # A programme-only user (Cancer Worker, ...) sees just the forms
            # they can open, as Desk does - not the other programmes'.
            and frappe.has_permission(item.doctype_name, 'read')
        ]
        if not doctypes:
            continue
        modules.append({
            'name': module_doc.name,
            'label': module_doc.label,
            'icon': module_doc.icon or 'file-text',
            'doctypes': doctypes,
        })
    return modules


# Short names for the Home page's form rows, used while an App Module
# Setting row keeps the DocType's own name as its label (a label someone
# set by hand is shown as they wrote it).
HOME_SHORT_LABELS = {
    'Preconception Reg and Followup': 'Preconception',
    'Pregnancy Registration': 'Pregnancy registration',
    'ANC Follow-up': 'ANC follow-up',
    'Birth Registration': 'Birth registration',
    'Postpartum Reg and Followup': 'Postpartum',
    'Child 6w to 1 Year Reg and Followup': 'Child 6 weeks – 1 year',
    'Child Growth Monitoring': 'Growth monitoring',
    'MCH Volunteer Intake Form Postpartum': 'Volunteer intake (postpartum)',
    'Palliative Care Initial Assessment Form': 'Initial assessment',
    'Palliative care followup': 'Follow-up',
    'Mental Health': 'Registration',
    'NCD': 'Registration',
    'Main Screening Form': 'Main screening',
    'Clinical Evaluation': 'Clinical evaluation',
}


@frappe.whitelist()
def get_home_layout():
    """The CHW app's Home page: the forms of get_app_modules (so the same
    roles, App Setting switches and form ticks apply), regrouped by what they
    are rather than by App Module Setting - Household profile and Family
    members first, then one group per programme in PROGRAMMES order (MCH
    split into its `home_stages`), then any other form an App Module Setting
    adds, under its own module's label.

    {core: [item], programmes: [{key, title, icon, stages: [{title, items}]}],
     other: [{title, items}]} - item: {doctype_name, label, route}."""
    from chw.programmes import CORE_FORMS, PROGRAMMES

    items, other, extras = {}, [], {}
    for module in get_app_modules():
        # Masters have their own section in the sidebar, not Home cards.
        if module['name'] == MASTERS_MODULE:
            continue
        leftover = []
        for item in module['doctypes']:
            dt = item['doctype_name']
            if dt in items:
                # The same form under another route and label (Main Screening
                # Form -> Screening) is a card of its own, after the first - with no
                # "+": a new record is made from the first card (Registration).
                if item['route'] != items[dt]['route'] and not any(e['route'] == item['route'] for e in extras.get(dt, [])):
                    extras.setdefault(dt, []).append({'doctype_name': dt, 'label': item['label'], 'route': item['route']})
                continue
            label = item['label']
            if label == dt:
                label = HOME_SHORT_LABELS.get(dt, label)
            items[dt] = {'doctype_name': dt, 'label': label, 'route': item['route']}
            if dt not in CORE_FORMS and not any(dt in p['doctypes'] for p in PROGRAMMES.values()):
                leftover.append(items[dt])
        if leftover:
            other.append({'title': module['label'], 'items': leftover})

    def cards(dt):
        return [items[dt], *extras.get(dt, [])]

    programmes = []
    for key, p in PROGRAMMES.items():
        mine = [dt for dt in p['doctypes'] if dt in items]
        if not mine:
            continue
        stages = []
        placed = set()
        for title, forms in p.get('home_stages') or []:
            row = [card for dt in forms if dt in items for card in cards(dt)]
            placed.update(forms)
            if row:
                stages.append({'title': title, 'items': row})
        rest = [card for dt in mine if dt not in placed for card in cards(dt)]
        if rest:
            stages.append({'title': '' if not stages else _('Other'), 'items': rest})
        # One stage left (e.g. only Pregnancy forms ticked) needs no heading.
        if len(stages) == 1:
            stages[0]['title'] = ''
        programmes.append({'key': key, 'title': p.get('home_title') or p['module'], 'icon': p['icon'], 'stages': stages})

    return {
        'core': [items[dt] for dt in CORE_FORMS if dt in items],
        'programmes': programmes,
        'other': other,
    }


def _permitted_count(doctype, filters=None):
    """How many `doctype` records the current user can see that match
    `filters` - through frappe.get_list, so user permissions apply.

    Deliberately *not* frappe.client.get_count: that one reads its arguments
    back out of the incoming request (frappe.form_dict), so called from
    inside another whitelisted method it picks up that method's own request
    params (e.g. doctype=Pregnancy Registration, name=PREG-00007) and fails
    in a real browser request - even though it works from bench execute,
    where there is no request. That silently blanked every Connections and
    Home count."""
    rows = frappe.get_list(doctype, fields=[{'COUNT': 'name', 'as': 'total'}], filters=filters or {})
    return (rows[0].get('total') if rows else 0) or 0


# A Home tile that shows another number than its record count: the
# function returns it (or None to hide it), with the user's permissions.
# Clinical Evaluation: everyone referred (the clinic worklist's Total), not
# only the evaluations started so far. Patient Registration likewise.
HOME_COUNT_OVERRIDES = {
    'Clinical Evaluation': 'chw.cancer.worklist.referred_count',
    # Patient Registration: the registration list's Total (people still to
    # register + registrations).
    'Main Screening Form': 'chw.cancer.worklist.registration_count',
}


# A Home tile that is a second view of a form (its own route) is counted by
# route, not by DocType: route -> the function that returns its number.
HOME_ROUTE_COUNTS = {
    'screening': 'chw.cancer.worklist.screening_count',
}


@frappe.whitelist()
def get_module_record_counts():
    """Record count per DocType on the Vue Home page tiles, in one round trip
    instead of one request per tile. Counts respect the user's own read
    permissions and user-permission restrictions (see _permitted_count) - a
    CHW only ever sees their own numbers. A DocType the user can't read (or
    that errors) maps to None, which the tile simply hides rather than
    failing the whole Home page."""
    counts = {}
    for module in get_app_modules():
        if module['name'] == MASTERS_MODULE:
            continue
        for item in module['doctypes']:
            doctype = item['doctype_name']
            route_count = HOME_ROUTE_COUNTS.get(item['route'])
            if route_count:
                try:
                    counts[item['route']] = frappe.get_attr(route_count)() if frappe.has_permission(doctype, 'read') else None
                except Exception:
                    frappe.log_error(f"Error counting {item['route']} for the Home page")
                    counts[item['route']] = None
                continue
            if doctype in counts:
                continue
            if not frappe.has_permission(doctype, 'read'):
                counts[doctype] = None
                continue
            try:
                override = HOME_COUNT_OVERRIDES.get(doctype)
                counts[doctype] = frappe.get_attr(override)() if override else _permitted_count(doctype)
            except Exception:
                frappe.log_error(f"Error counting {doctype} for the Home page")
                counts[doctype] = None
    return counts


@frappe.whitelist()
def get_doc_connections(doctype, name):
    """Record counts for one document's Desk connections - the Vue form's
    Connections panel (the same cards Desk shows above a form). Each count
    respects the user's own read permissions on the connected DocType (see
    _permitted_count); DocTypes the user can't read are left out entirely
    rather than shown as 0."""
    if not frappe.has_permission(doctype, 'read', doc=name):
        frappe.throw(_('Not permitted'), frappe.PermissionError)

    connections = []
    for link in _doctype_connection_links(doctype):
        if not frappe.has_permission(link['doctype'], 'read'):
            continue
        if not _connection_allowed(doctype, name, link['doctype']):
            continue
        try:
            count = _permitted_count(link['doctype'], {link['fieldname']: name})
        except Exception:
            frappe.log_error(f"Error counting {link['doctype']} connections for {doctype} {name}")
            count = None
        connections.append({**link, 'count': count})
    return connections


def _connection_allowed(doctype, name, link_doctype):
    """Per-record gates on a connection: a Main Screening Form shows
    Clinical Evaluation only once referred (as its Desk form script does)."""
    if doctype == 'Main Screening Form' and link_doctype == 'Clinical Evaluation':
        from chw.cancer.doctype.main_screening_form.main_screening_form import clinical_evaluation_allowed

        return clinical_evaluation_allowed(frappe.get_doc(doctype, name))
    return True


LIST_STANDARD_FIELDS = {'name', 'creation', 'modified', 'owner', 'modified_by'}
LIST_SEARCH_FIELDTYPES = {'Data', 'Link', 'Select', 'Small Text', 'Phone', 'Read Only', 'Dynamic Link'}


@frappe.whitelist()
def get_list_page(doctype, fields=None, filters=None, search=None, order_by=None, start=0, page_length=20):
    """One page of a DocType's list for the Vue list view, plus the total
    matching the same filters + search - so the page-size buttons and
    "30 of 45" always agree. `search` matches the ID, the title field and
    the list-view text columns (any of them). Field names are checked
    against the DocType's meta, so neither `fields` nor `order_by` can ask
    for anything that isn't a real column. frappe.get_list applies the
    user's own permissions to both the rows and the count."""
    meta = frappe.get_meta(doctype)
    valid = LIST_STANDARD_FIELDS | {df.fieldname for df in meta.fields}

    requested = frappe.parse_json(fields) if fields else []
    select = ['name'] + [f for f in requested if isinstance(f, str) and f in valid and f != 'name']
    if 'modified' not in select:
        select.append('modified')

    filters = frappe.parse_json(filters) if filters else {}

    or_filters = None
    term = (search or '').strip()
    if term:
        search_fields = {'name'}
        if meta.title_field and meta.has_field(meta.title_field):
            search_fields.add(meta.title_field)
        search_fields |= {
            df.fieldname for df in meta.fields if df.in_list_view and df.fieldtype in LIST_SEARCH_FIELDTYPES
        }
        or_filters = [[f, 'like', f'%{term}%'] for f in sorted(search_fields)]

    # "fieldname asc|desc" on a real column only; anything else -> newest first.
    order = 'modified desc'
    parts = (order_by or '').split()
    if len(parts) == 2 and parts[0] in valid and parts[1].lower() in ('asc', 'desc'):
        order = f'{parts[0]} {parts[1].lower()}'

    rows = frappe.get_list(
        doctype,
        fields=select,
        filters=filters,
        or_filters=or_filters,
        order_by=order,
        limit_start=cint(start),
        limit_page_length=min(max(cint(page_length), 1), 5000),
    )
    total = frappe.get_list(
        doctype,
        fields=[{'COUNT': 'name', 'as': 'total'}],
        filters=filters,
        or_filters=or_filters,
    )
    return {'rows': rows, 'total': (total[0].get('total') if total else 0) or 0}


@frappe.whitelist()
def get_connection_records(doctype, fieldname, value, limit=20):
    """The individual records behind one Connections card, so the Vue
    form's card can expand into a clickable list (Desk's connection count
    only links to a filtered list). `doctype` is the connected DocType and
    `fieldname` its link field pointing back at `value`. frappe.get_list
    applies the user's own permissions, same as the count beside it."""
    meta = frappe.get_meta(doctype)
    if not meta.has_field(fieldname):
        frappe.throw(_('Invalid field'), frappe.ValidationError)

    title_field = meta.title_field if meta.title_field and meta.has_field(meta.title_field) else None
    fields = ['name', 'creation']
    if title_field:
        fields.append(title_field)

    rows = frappe.get_list(
        doctype,
        filters={fieldname: value},
        fields=fields,
        order_by='creation desc',
        limit_page_length=min(cint(limit) or 20, 100),
    )
    return [
        {'name': r.name, 'title': r.get(title_field) if title_field else None, 'creation': r.creation}
        for r in rows
    ]


@frappe.whitelist()
def get_doc_activity(doctype, name):
    """The record's history for the Activity section under the Vue form -
    the same story Desk's form timeline tells: who created it and when,
    then each saved edit (field, old value -> new value) from its Version
    log, newest first. Version rows are only written for DocTypes with
    "Track Changes" on; for the rest this falls back to Desk's own "last
    edited by" line. Version itself is admin-only, so it's read with
    get_all - after checking the user can read this record, which is the
    same rule Desk's timeline applies."""
    from frappe.utils import get_fullname

    if not frappe.has_permission(doctype, 'read', doc=name):
        frappe.throw(_('Not permitted'), frappe.PermissionError)

    doc = frappe.db.get_value(doctype, name, ['owner', 'creation', 'modified_by', 'modified'], as_dict=True)
    if not doc:
        return []
    meta = frappe.get_meta(doctype)

    def label(fieldname):
        df = meta.get_field(fieldname)
        return (df.label if df else None) or frappe.unscrub(fieldname)

    def fieldtype(fieldname):
        df = meta.get_field(fieldname)
        return df.fieldtype if df else None

    def entry(kind, user, at, **extra):
        return {'type': kind, 'user': user, 'user_name': get_fullname(user), 'at': at, **extra}

    entries = [entry('created', doc.owner, doc.creation)]

    versions = frappe.get_all(
        'Version',
        filters={'ref_doctype': doctype, 'docname': name},
        fields=['owner', 'creation', 'data'],
        order_by='creation asc',
        limit_page_length=100,
    )
    for version in versions:
        data = frappe.parse_json(version.data or '{}') or {}
        changes = [
            {'label': label(c[0]), 'fieldtype': fieldtype(c[0]), 'from': c[1], 'to': c[2]}
            for c in (data.get('changed') or [])
            if isinstance(c, (list, tuple)) and len(c) >= 3
        ]
        # Child-table edits: [table_field, row] for added/removed rows,
        # [table_field, idx, row_name, changes] for edited ones.
        tables = {
            'added': sorted({label(r[0]) for r in (data.get('added') or []) if r}),
            'removed': sorted({label(r[0]) for r in (data.get('removed') or []) if r}),
            'changed': sorted({label(r[0]) for r in (data.get('row_changed') or []) if r}),
        }
        if not changes and not any(tables.values()):
            continue
        entries.append(entry('changed', version.owner, version.creation, changes=changes[:12],
                             more=max(0, len(changes) - 12), tables=tables))

    # No change log (Track Changes off) but saved again after creation.
    if len(entries) == 1 and doc.modified and doc.modified != doc.creation:
        entries.append(entry('edited', doc.modified_by, doc.modified))

    entries.reverse()
    return entries


@frappe.whitelist()
def global_search(txt):
    """Search across every DocType configured in the app's modules (App
    Module Setting -> doctypes), respecting the user's normal doc
    permissions on each. Used by the Vue app's navbar search box."""
    from frappe.desk.search import search_link

    txt = (txt or '').strip()
    if not txt or frappe.session.user == 'Guest':
        return []

    user_roles = set(frappe.get_roles())
    module_names = frappe.get_all('App Module Setting', pluck='name')

    seen_doctypes = set()
    doctype_routes = {}
    for module_name in module_names:
        module_doc = frappe.get_cached_doc('App Module Setting', module_name)
        if not module_visible_to_user(module_doc, user_roles):
            continue
        for item in (module_doc.doctypes or []):
            if not item.doctype_name or item.doctype_name in seen_doctypes:
                continue
            if is_doctype_disabled(item.doctype_name):
                continue
            seen_doctypes.add(item.doctype_name)
            doctype_routes[item.doctype_name] = item.route or frappe.scrub(item.doctype_name).replace('_', '-')

    results = []
    for doctype_name in seen_doctypes:
        try:
            matches = search_link(doctype_name, txt, page_length=5)
        except (frappe.PermissionError, frappe.DoesNotExistError):
            continue
        for match in matches:
            results.append({
                'doctype_name': doctype_name,
                'route': doctype_routes[doctype_name],
                'name': match.get('value'),
                'description': match.get('description'),
            })

    return results[:30]


@frappe.whitelist()
def get_dashboard_cards():
    """Return the CHW Vue app's Dashboard stat card configuration, filtered to
    those enabled and visible to the current user's roles."""
    if frappe.session.user == 'Guest':
        frappe.throw(_('Not permitted'), frappe.PermissionError)

    user_roles = set(frappe.get_roles())
    settings = frappe.get_single('App Setting')
    cards = []
    for row in (settings.dashboard_cards or []):
        if not row_visible_to_user(row, user_roles):
            continue
        cards.append({
            'stat_key': row.stat_key,
            'label': row.label,
            'icon': row.icon or 'bar-chart-2',
            'color': row.color or 'gray',
        })
    return cards


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def family_members_with_pregnancy_registration(doctype, txt, searchfield, start, page_len, filters):
    """Link query for Birth Registration's Family Member Id: only show family
    members who have at least one Pregnancy Registration on record.

    Through frappe.get_list (both lookups), so the user's own permissions and
    User Permissions apply - a raw query here listed every pregnant family
    member to anyone logged in. `searchfield` comes from the request, so only
    a real field of Family members is accepted."""
    meta = frappe.get_meta('Family members')
    if searchfield != 'name' and not meta.has_field(searchfield):
        searchfield = 'name'

    registered = frappe.get_list(
        'Pregnancy Registration',
        filters={'familymember_id': ['is', 'set']},
        pluck='familymember_id',
        distinct=True,
        limit_page_length=0,
    )
    if not registered:
        return []

    or_filters = {searchfield: ['like', f'%{txt}%']}
    if searchfield != 'family_member':
        or_filters['family_member'] = ['like', f'%{txt}%']
    return frappe.get_list(
        'Family members',
        filters={'name': ['in', list(set(registered))]},
        or_filters=or_filters,
        fields=['name', 'family_member'],
        order_by='family_member asc',
        limit_start=cint(start),
        limit_page_length=cint(page_len) or 20,
        as_list=True,
    )


def apply_village_filter(filters, village):
    if village and village != 'All Villages':   
        filters['village'] = village
    return filters


def mental_health_parents_for_village(village):
    """Return Mental Health names in `village`, or None if no village filter is active.

    Mental Health Followup Child rows don't carry their own village - it lives on the
    parent Mental Health record - so village filtering has to go through a name lookup
    instead of a direct field filter.
    """
    if not village or village == 'All Villages':
        return None
    return frappe.get_all('Mental Health', filters={'village': village}, pluck='name') or ['']


def latest_child_growth_classifications(village=None):
    """Return, per child, their most recent Completed Child Growth Followup
    classification. Uses `status = 'Completed'` rather than the row's
    (pre-generated, schedule) date, since a visit can genuinely happen before
    its originally scheduled date - the date field is a plan, not proof a
    visit occurred, and Pending rows get a placeholder classification too
    (MUAC defaults to 0) so they must never be counted."""
    ChildGrowthFollowup = frappe.qb.DocType('Child Growth Followup')
    ChildGrowthMonitoring = frappe.qb.DocType('Child Growth Monitoring')

    ranked = (
        frappe.qb.from_(ChildGrowthFollowup)
        .join(ChildGrowthMonitoring)
        .on(ChildGrowthMonitoring.name == ChildGrowthFollowup.parent)
        .select(
            ChildGrowthFollowup.parent.as_('parent'),
            ChildGrowthFollowup.classification.as_('classification'),
            RowNumber()
            .over(ChildGrowthFollowup.parent)
            .orderby(ChildGrowthFollowup.date, order=Order.desc)
            .as_('rn'),
        )
        .where(ChildGrowthFollowup.status == 'Completed')
        .where(IfNull(ChildGrowthFollowup.classification, '') != '')
    )
    if village and village != 'All Villages':
        ranked = ranked.where(ChildGrowthMonitoring.village == village)

    latest = frappe.qb.from_(ranked).select(ranked.parent, ranked.classification).where(ranked.rn == 1)
    return latest.run(as_dict=True)


def current_child_growth_classification_counts(village=None):
    """Count children currently classified Normal/MAM/SAM (see
    latest_child_growth_classifications for the per-child rule)."""
    counts = {'Normal': 0, 'MAM': 0, 'SAM': 0}
    for row in latest_child_growth_classifications(village):
        if row.classification in counts:
            counts[row.classification] += 1
    return counts


def anc_fully_completed_names(village=None):
    """Names of ANC Follow-up records counted as exited: primarily those explicitly
    `status = 'Closed'` (set automatically once her Birth Registration is recorded -
    see close_anc_followup_from_birth_registration), falling back to the older heuristic of
    every generated visit row (LMP to EDD, pre-filled by ANCFollowup.generate_visit_schedule)
    being marked Completed, for any record that finished before that status field
    existed."""
    ANCFollowup = frappe.qb.DocType('ANC Follow-up')
    ANCFollowupChild = frappe.qb.DocType('ANC Followup Child')

    has_children = ExistsCriterion(
        frappe.qb.from_(ANCFollowupChild)
        .select(ANCFollowupChild.name)
        .where(ANCFollowupChild.parent == ANCFollowup.name)
    )
    has_incomplete_children = ExistsCriterion(
        frappe.qb.from_(ANCFollowupChild)
        .select(ANCFollowupChild.name)
        .where(ANCFollowupChild.parent == ANCFollowup.name)
        .where(IfNull(ANCFollowupChild.status, '') != 'Completed')
    )

    query = (
        frappe.qb.from_(ANCFollowup)
        .select(ANCFollowup.name)
        .where(
            (ANCFollowup.status == 'Closed')
            | (has_children & has_incomplete_children.negate())
        )
    )
    if village and village != 'All Villages':
        query = query.where(ANCFollowup.village == village)

    rows = query.run(as_dict=True)
    return [row.name for row in rows]


def pnc_fully_completed_names(village=None):
    """Names of PNC records counted as exited postnatal care: her postnatal window
    (date_of_delivery + PNC_SCHEDULE_DURATION_MONTHS, the same duration her visit
    schedule was generated over) has fully elapsed. Time-based rather than an
    all-rows-completed check, since a missed visit doesn't mean her postnatal
    period hasn't ended."""
    from chw.mch.doctype.pnc.pnc import PNC_SCHEDULE_DURATION_MONTHS

    today_date = getdate(frappe.utils.nowdate())
    cutoff_delivery_date = add_months(today_date, -PNC_SCHEDULE_DURATION_MONTHS)

    PNC = frappe.qb.DocType('PNC')
    query = (
        frappe.qb.from_(PNC)
        .select(PNC.name)
        .where(PNC.date_of_delivery.isnotnull())
        .where(PNC.date_of_delivery <= cutoff_delivery_date)
    )
    if village and village != 'All Villages':
        query = query.where(PNC.village == village)

    rows = query.run(as_dict=True)
    return [row.name for row in rows]


def is_privileged_user():
    return bool(PRIVILEGED_ROLES & set(frappe.get_roles()))


def validate_phone_number(phone_number):
    """Raise if phone_number contains anything other than digits."""
    if phone_number and not phone_number.isdigit():
        frappe.throw(_('Phone Number must contain digits only'))


# A plain text phone-number field, by name: phone_number, phone_no,
# husbands_phone_number, ..._mobile... A combined free-text field like
# "phonecontact_number" (number *and* relationship) isn't one, and Frappe's
# own Phone fieldtype / Data "Phone" option is left to Frappe, which
# validates those itself and stores them with a country code (+91-...).
PHONE_FIELDNAME = re.compile(r'(^|_)(phone|mobile)(_|$)', re.I)


def is_phone_field(df):
    return df.fieldtype == 'Data' and df.options != 'Phone' and bool(PHONE_FIELDNAME.search(df.fieldname or ''))


def _chw_modules():
    return frappe.cache.get_value(
        'chw_app_modules',
        lambda: set(frappe.get_all('Module Def', filters={'app_name': 'chw'}, pluck='name')),
    )


def validate_phone_fields(doc, method=None):
    """doc_events "*" validate: every phone-number field on every chw
    doctype - forms and masters, and any added later - must be digits only.
    Several forms checked their own phone field and others (Mental Health,
    Palliative followup, the husband's number on Child 6w-1y / Postpartum /
    Preconception) didn't check at all."""
    if doc.meta.module not in _chw_modules():
        return
    for df in doc.meta.fields:
        if not is_phone_field(df):
            continue
        value = doc.get(df.fieldname)
        if value and not str(value).isdigit():
            frappe.throw(
                _('{0} must contain digits only').format(_(df.label or 'Phone Number')),
                title=_('Invalid Phone Number'),
            )


def sync_next_visit_todo(doc, date_field, description):
    """Keep a single Open ToDo, assigned to the record's Health Worker, in sync with a next-visit date field.

    Call this from a doctype's on_update(). The ToDo's due date moves forward as the next
    visit date recalculates, instead of piling up a new reminder every time it changes.
    """
    next_date = doc.get(date_field)
    user = doc.get('health_worker_name') and frappe.db.get_value(
        'Health Worker', doc.health_worker_name, 'user'
    )

    todo_name = frappe.db.get_value(
        'ToDo',
        {'reference_type': doc.doctype, 'reference_name': doc.name, 'status': 'Open'},
        'name'
    )

    if not next_date or not user:
        if todo_name:
            frappe.db.set_value('ToDo', todo_name, 'status', 'Cancelled')
        return

    if todo_name:
        frappe.db.set_value('ToDo', todo_name, {
            'date': next_date,
            'allocated_to': user,
            'description': description,
        })
    else:
        from frappe.desk.form.assign_to import add as assign_to_add

        assign_to_args = {
            'doctype': doc.doctype,
            'name': doc.name,
            'assign_to': [user],
            'date': next_date,
            'description': description,
        }
        try:
            assign_to_add(assign_to_args, ignore_permissions=True)
        except TypeError:
            # Older Frappe versions' assign_to.add() doesn't accept
            # ignore_permissions at all (added in a later core version) -
            # fall back to calling it the old way instead of crashing, same
            # as every other site/version this app also needs to run on.
            assign_to_add(assign_to_args)


def find_matching_anc_followup(family_member_id, date_of_delivery):
    """Best-match this mother's ANC Follow-up record for a given delivery.

    A mother can have more than one Pregnancy Registration on record over time, so
    pick the one whose estimated due date is closest to the actual delivery date,
    then look up its linked ANC Follow-up.
    """
    if not family_member_id:
        return None

    registrations = frappe.get_all(
        'Pregnancy Registration',
        filters={'familymember_id': family_member_id},
        fields=['name', 'estimated_date_of_delivery'],
    )
    if not registrations:
        return None

    dated = [r for r in registrations if r.estimated_date_of_delivery]
    if date_of_delivery and dated:
        target = getdate(date_of_delivery)
        dated.sort(key=lambda r: abs((getdate(r.estimated_date_of_delivery) - target).days))
        pregnancy_registration = dated[0].name
    else:
        pregnancy_registration = registrations[0].name

    return frappe.db.get_value('ANC Follow-up', {'pregnant_id': pregnancy_registration}, 'name')


def close_anc_followup_from_birth_registration(doc, method=None):
    """When a Birth Registration is saved, close her matched ANC Follow-up
    record so its remaining (now-moot) Pending visits stop counting as
    due/backlog. Runs on after_insert, so it never fires twice for the same
    Birth Registration. PNC is no longer auto-created here - staff create it
    manually now."""
    if not doc.fmid:
        return

    anc_followup_id = find_matching_anc_followup(doc.fmid, doc.date_of_delivery)
    if not anc_followup_id:
        return

    # A failed ANC Follow-up save leaves its own error in the message queue,
    # which would otherwise pop up as an error on a birth record that saved
    # fine - so drop it and say plainly what happened instead.
    messages_before = len(frappe.local.message_log)
    try:
        anc_followup = frappe.get_doc('ANC Follow-up', anc_followup_id)
        if anc_followup.status != 'Closed':
            anc_followup.status = 'Closed'
            anc_followup.save(ignore_permissions=True)
    except Exception:
        frappe.log_error(frappe.get_traceback(), 'Failed to close ANC Follow-up from Birth Registration')
        # Its "Value missing for ANC Follow-up" errors aren't about the
        # birth record the user just saved.
        del frappe.local.message_log[messages_before:]
        frappe.msgprint(
            _('Birth Registration saved, but ANC Follow-up {0} could not be closed automatically. Please close it from ANC Follow-up.').format(anc_followup_id),
            indicator='orange',
            alert=True,
        )


@frappe.whitelist()
def chw_visit_summary(target_date=None, visit_type=None, village=None, view_mode='week'):
    """Return this health worker's pending / missed visit summary for the dashboard,
    scoped to a single day when view_mode='day' or the containing week otherwise."""
    period_start, period_end = get_period_bounds(view_mode, target_date)
    week_start, week_end = period_start, period_end

    health_worker = get_current_health_worker()
    privileged = is_privileged_user()
    no_health_worker_linked = not health_worker and not privileged

    visits = []
    per_type_scheduled = {}

    def hw_filters(filters):
        if health_worker:
            filters['health_worker_name'] = health_worker
        return apply_village_filter(filters, village)

    if not no_health_worker_linked:
        # Query PNC records due this week
        try:
            pnc_records = frappe.get_list(
                'PNC',
                filters=hw_filters({'next_pnc_visit_date': ['between', [week_start, week_end]]}),
                fields=['name', 'first_name', 'village', 'next_pnc_visit_date as visit_date'],
                limit_page_length=500
            )
            for rec in pnc_records:
                visits.append({
                    'visit_type': 'PNC',
                    'patient_name': rec.first_name or '-',
                    'visit_date': rec.visit_date,
                    'status': 'Pending'
                })
            per_type_scheduled['PNC'] = len(pnc_records)
        except Exception as e:
            frappe.log_error(f"Error fetching PNC records: {str(e)}")
            per_type_scheduled['PNC'] = 0

        # Query ANC Follow-up records due this week (note: hyphen in name)
        try:
            anc_records = frappe.get_list(
                'ANC Follow-up',
                filters=hw_filters({'next_anc_visit_date': ['between', [week_start, week_end]]}),
                fields=['name', 'pregnant_id', 'next_anc_visit_date as visit_date', 'first_name'],
                limit_page_length=500
            )
            for rec in anc_records:
                visits.append({
                    'visit_type': 'ANC Follow-up',
                    'patient_name': rec.first_name or rec.pregnant_id or '-',
                    'visit_date': rec.visit_date,
                    'status': 'Pending'
                })
            per_type_scheduled['ANC Follow-up'] = len(anc_records)
        except Exception as e:
            frappe.log_error(f"Error fetching ANC Follow-up records: {str(e)}")
            per_type_scheduled['ANC Follow-up'] = 0

        # Query NCD records due this week
        try:
            ncd_records = frappe.get_list(
                'NCD',
                filters=hw_filters({'next_followup_date': ['between', [week_start, week_end]]}),
                fields=['name', 'first_name', 'village', 'next_followup_date as visit_date'],
                limit_page_length=500
            )
            for rec in ncd_records:
                visits.append({
                    'visit_type': 'NCD',
                    'patient_name': rec.first_name or '-',
                    'visit_date': rec.visit_date,
                    'status': 'Pending'
                })
            per_type_scheduled['NCD'] = len(ncd_records)
        except Exception as e:
            frappe.log_error(f"Error fetching NCD records: {str(e)}")
            per_type_scheduled['NCD'] = 0

        # Query Child Growth Monitoring records due this week
        try:
            child_growth_records = frappe.get_list(
                'Child Growth Monitoring',
                filters=hw_filters({'next_followup_date': ['between', [week_start, week_end]]}),
                fields=['name', 'first_name', 'village', 'next_followup_date as visit_date'],
                limit_page_length=500
            )
            for rec in child_growth_records:
                visits.append({
                    'visit_type': 'Child Growth Monitoring',
                    'patient_name': rec.first_name or '-',
                    'visit_date': rec.visit_date,
                    'status': 'Pending'
                })
            per_type_scheduled['Child Growth Monitoring'] = len(child_growth_records)
        except Exception as e:
            frappe.log_error(f"Error fetching Child Growth Monitoring records: {str(e)}")
            per_type_scheduled['Child Growth Monitoring'] = 0

        # Query Mental Health followups due this week
        try:
            mh_filters = {
                'expected_date': ['between', [week_start, week_end]],
                'done': 0
            }
            if health_worker:
                mh_filters['health_worker_name'] = health_worker
            village_parents = mental_health_parents_for_village(village)
            if village_parents is not None:
                mh_filters['parent'] = ['in', village_parents]
            followup_records = frappe.get_all(
                'Mental Health Followup Child',
                filters=mh_filters,
                fields=['name', 'parent', 'expected_date as visit_date']
            )
            for followup in followup_records:
                patient_name = frappe.get_value('Mental Health', followup.parent, 'patient_name') or '-'
                visits.append({
                    'visit_type': 'Mental Health',
                    'patient_name': patient_name,
                    'visit_date': followup.visit_date,
                    'status': 'Pending'
                })
            per_type_scheduled['Mental Health'] = len(followup_records)
        except Exception as e:
            frappe.log_error(f"Error fetching Mental Health records: {str(e)}")
            per_type_scheduled['Mental Health'] = 0

        # Query Preconception records due this week
        try:
            precon_records = frappe.get_list(
                'Preconception Reg and Followup',
                filters=hw_filters({'next_visit_date': ['between', [week_start, week_end]]}),
                fields=['name', 'patient_name', 'village', 'next_visit_date as visit_date'],
                limit_page_length=500
            )
            for rec in precon_records:
                visits.append({
                    'visit_type': 'Preconception',
                    'patient_name': rec.patient_name or '-',
                    'visit_date': rec.visit_date,
                    'status': 'Pending'
                })
            per_type_scheduled['Preconception'] = len(precon_records)
        except Exception as e:
            frappe.log_error(f"Error fetching Preconception records: {str(e)}")
            per_type_scheduled['Preconception'] = 0

        # Query Postpartum records due this week
        try:
            postpartum_records = frappe.get_list(
                'Postpartum Reg and Followup',
                filters=hw_filters({'next_visit_date': ['between', [week_start, week_end]]}),
                fields=['name', 'patient_name', 'village', 'next_visit_date as visit_date'],
                limit_page_length=500
            )
            for rec in postpartum_records:
                visits.append({
                    'visit_type': 'Postpartum',
                    'patient_name': rec.patient_name or '-',
                    'visit_date': rec.visit_date,
                    'status': 'Pending'
                })
            per_type_scheduled['Postpartum'] = len(postpartum_records)
        except Exception as e:
            frappe.log_error(f"Error fetching Postpartum records: {str(e)}")
            per_type_scheduled['Postpartum'] = 0

        # Query Child 6w-1y records due this week
        try:
            child_6w_1y_records = frappe.get_list(
                'Child 6w to 1 Year Reg and Followup',
                filters=hw_filters({'next_visit_date': ['between', [week_start, week_end]]}),
                fields=['name', 'patient_name', 'village', 'next_visit_date as visit_date'],
                limit_page_length=500
            )
            for rec in child_6w_1y_records:
                visits.append({
                    'visit_type': 'Child 6w-1y',
                    'patient_name': rec.patient_name or '-',
                    'visit_date': rec.visit_date,
                    'status': 'Pending'
                })
            per_type_scheduled['Child 6w-1y'] = len(child_6w_1y_records)
        except Exception as e:
            frappe.log_error(f"Error fetching Child 6w-1y records: {str(e)}")
            per_type_scheduled['Child 6w-1y'] = 0

        # Query Palliative Care records due this week - no village field on this
        # doctype (see apply_village_filter's own docstring reasoning for Mental
        # Health), so village filtering doesn't apply here, health worker still does.
        try:
            palliative_filters = {'next_visit_date': ['between', [week_start, week_end]]}
            if health_worker:
                palliative_filters['health_worker_name'] = health_worker
            palliative_records = frappe.get_list(
                'Palliative care followup',
                filters=palliative_filters,
                fields=['name', 'name1', 'next_visit_date as visit_date'],
                limit_page_length=500
            )
            for rec in palliative_records:
                visits.append({
                    'visit_type': 'Palliative Care',
                    'patient_name': rec.name1 or '-',
                    'visit_date': rec.visit_date,
                    'status': 'Pending'
                })
            per_type_scheduled['Palliative Care'] = len(palliative_records)
        except Exception as e:
            frappe.log_error(f"Error fetching Palliative Care records: {str(e)}")
            per_type_scheduled['Palliative Care'] = 0

    total_count = len(visits)

    # Get registration statistics
    try:
        pregnancy_registrations = frappe.db.count('Pregnancy Registration', apply_village_filter({}, village))
        birth_registrations = frappe.db.count('Birth Registration', apply_village_filter({}, village))
    except:
        pregnancy_registrations = 0
        birth_registrations = 0

    # Get recent statistics (last 30 days)
    thirty_days_ago = frappe.utils.add_days(frappe.utils.nowdate(), -30)

    try:
        recent_registrations = frappe.db.count(
            'Pregnancy Registration',
            filters=apply_village_filter({'creation': ['>=', thirty_days_ago]}, village)
        )
    except:
        recent_registrations = 0

    try:
        recent_enrollments = 0  # Can be calculated from any enrollment doctype if available
    except:
        recent_enrollments = 0

    try:
        recent_visits = total_count  # Uses today's visits
    except:
        recent_visits = 0

    per_type_backlog = {}
    if not no_health_worker_linked:
        try:
            per_type_backlog['PNC'] = frappe.db.count(
                'PNC',
                hw_filters({'next_pnc_visit_date': ['<', week_start]})
            )
        except Exception as e:
            frappe.log_error(f"Error calculating PNC backlog count: {str(e)}")
            per_type_backlog['PNC'] = 0

        try:
            per_type_backlog['ANC Follow-up'] = frappe.db.count(
                'ANC Follow-up',
                hw_filters({'next_anc_visit_date': ['<', week_start]})
            )
        except Exception as e:
            frappe.log_error(f"Error calculating ANC Follow-up backlog count: {str(e)}")
            per_type_backlog['ANC Follow-up'] = 0

        try:
            per_type_backlog['NCD'] = frappe.db.count(
                'NCD',
                hw_filters({'next_followup_date': ['<', week_start]})
            )
        except Exception as e:
            frappe.log_error(f"Error calculating NCD backlog count: {str(e)}")
            per_type_backlog['NCD'] = 0

        try:
            per_type_backlog['Child Growth Monitoring'] = frappe.db.count(
                'Child Growth Monitoring',
                hw_filters({'next_followup_date': ['<', week_start]})
            )
        except Exception as e:
            frappe.log_error(f"Error calculating Child Growth Monitoring backlog count: {str(e)}")
            per_type_backlog['Child Growth Monitoring'] = 0

        try:
            mh_backlog_filters = {
                'expected_date': ['<', week_start],
                'done': 0
            }
            if health_worker:
                mh_backlog_filters['health_worker_name'] = health_worker
            village_parents = mental_health_parents_for_village(village)
            if village_parents is not None:
                mh_backlog_filters['parent'] = ['in', village_parents]
            per_type_backlog['Mental Health'] = frappe.db.count('Mental Health Followup Child', mh_backlog_filters)
        except Exception as e:
            frappe.log_error(f"Error calculating Mental Health backlog count: {str(e)}")
            per_type_backlog['Mental Health'] = 0

        try:
            per_type_backlog['Preconception'] = frappe.db.count(
                'Preconception Reg and Followup',
                hw_filters({'next_visit_date': ['<', week_start]})
            )
        except Exception as e:
            frappe.log_error(f"Error calculating Preconception backlog count: {str(e)}")
            per_type_backlog['Preconception'] = 0

        try:
            per_type_backlog['Postpartum'] = frappe.db.count(
                'Postpartum Reg and Followup',
                hw_filters({'next_visit_date': ['<', week_start]})
            )
        except Exception as e:
            frappe.log_error(f"Error calculating Postpartum backlog count: {str(e)}")
            per_type_backlog['Postpartum'] = 0

        try:
            per_type_backlog['Child 6w-1y'] = frappe.db.count(
                'Child 6w to 1 Year Reg and Followup',
                hw_filters({'next_visit_date': ['<', week_start]})
            )
        except Exception as e:
            frappe.log_error(f"Error calculating Child 6w-1y backlog count: {str(e)}")
            per_type_backlog['Child 6w-1y'] = 0

        try:
            palliative_backlog_filters = {'next_visit_date': ['<', week_start]}
            if health_worker:
                palliative_backlog_filters['health_worker_name'] = health_worker
            per_type_backlog['Palliative Care'] = frappe.db.count('Palliative care followup', palliative_backlog_filters)
        except Exception as e:
            frappe.log_error(f"Error calculating Palliative Care backlog count: {str(e)}")
            per_type_backlog['Palliative Care'] = 0

    if visit_type:
        scheduled_count = per_type_scheduled.get(visit_type, 0)
        backlog_count = per_type_backlog.get(visit_type, 0)
    else:
        scheduled_count = sum(per_type_scheduled.values())
        backlog_count = sum(per_type_backlog.values())

    # ---- Child Growth (current status, not tied to a week) ----
    try:
        classification_counts = current_child_growth_classification_counts(village)
    except Exception:
        classification_counts = {'Normal': 0, 'MAM': 0, 'SAM': 0}

    # ---- Pregnancy (current status, not tied to a week) ----
    try:
        exit_women_anc = len(anc_fully_completed_names(village))
    except Exception:
        exit_women_anc = 0

    try:
        exit_women_pnc = len(pnc_fully_completed_names(village))
    except Exception:
        exit_women_pnc = 0

    return {
        "total_count": total_count,
        "scheduled_count": scheduled_count,
        "backlog_count": backlog_count,
        "week_start": week_start,
        "week_end": week_end,
        "view_mode": view_mode,
        "health_worker_linked": bool(health_worker) or privileged,
        "visits": visits,
        "recent_registrations": recent_registrations,
        "recent_enrollments": recent_enrollments,
        "recent_visits": recent_visits,
        "total_registrations": pregnancy_registrations + birth_registrations,
        "normal_children": classification_counts['Normal'],
        "mam_children": classification_counts['MAM'],
        "sam_children": classification_counts['SAM'],
        "exit_women_anc": exit_women_anc,
        "exit_women_pnc": exit_women_pnc,
    }


def redact_drilldown_records(records):
    """Strip fields a non-privileged caller shouldn't see (phone numbers,
    village) from chw_visit_drilldown results. Only Administrator/System
    Manager/Program Coordinator get the full record - a regular Health
    Worker only needs enough to identify and open their own patients, not a
    phone-number directory of every patient in the program."""
    if is_privileged_user():
        return records
    redacted = []
    for record in records:
        record = dict(record)
        record.pop('phone', None)
        record.pop('village', None)
        redacted.append(record)
    return redacted


@frappe.whitelist()
def chw_visit_drilldown(report_type, target_date=None, from_date=None, to_date=None,
                         visit_type=None, week_start=None, village=None, view_mode='week'):
    """Whitelisted entrypoint: redacts phone/village for non-privileged
    callers before returning. See _chw_visit_drilldown for the actual
    per-report_type record building."""
    if frappe.session.user == 'Guest':
        frappe.throw(_('Not permitted'), frappe.PermissionError)
    result = _chw_visit_drilldown(
        report_type, target_date, from_date, to_date, visit_type, week_start, village, view_mode
    )
    return {'records': redact_drilldown_records(result.get('records', []))}


def _chw_visit_drilldown(report_type, target_date=None, from_date=None, to_date=None,
                          visit_type=None, week_start=None, village=None, view_mode='week'):
    if not target_date:
        target_date = to_date or frappe.utils.nowdate()
    if not to_date:
        to_date = frappe.utils.nowdate()

    if report_type == 'recent_registrations':
        start_date = from_date or frappe.utils.add_days(to_date, -30)
        pregnancy_records = frappe.get_list(
            'Pregnancy Registration',
            filters=apply_village_filter({'creation': ['>=', start_date]}, village),
            fields=['name', 'creation', 'first_name as patient'],
            order_by='creation desc',
            limit_page_length=50
        )
        birth_records = frappe.get_list(
            'Birth Registration',
            filters=apply_village_filter({'creation': ['>=', start_date]}, village),
            fields=['name', 'creation', 'first_name as patient'],
            order_by='creation desc',
            limit_page_length=50
        )
        records = [
            {
                'doctype': 'Pregnancy Registration',
                'name': rec.name,
                'patient': rec.patient,
                'creation': rec.creation
            } for rec in pregnancy_records
        ] + [
            {
                'doctype': 'Birth Registration',
                'name': rec.name,
                'patient': rec.patient,
                'creation': rec.creation
            } for rec in birth_records
        ]
        return {'records': sorted(records, key=lambda x: x['creation'], reverse=True)}

    if report_type in ('backlog_visits', 'pending_visits'):
        health_worker = get_current_health_worker()
        privileged = is_privileged_user()
        if not health_worker and not privileged:
            return {'records': []}

        if report_type == 'backlog_visits':
            cutoff = getdate(week_start) if week_start else get_period_bounds(view_mode, target_date)[0]
            date_op = '<'
            date_value = cutoff
        else:
            period_from, period_to = get_period_bounds(view_mode, week_start or target_date)
            date_op = 'between'
            date_value = [period_from, period_to]

        def hw_filters(filters):
            if health_worker:
                filters['health_worker_name'] = health_worker
            return apply_village_filter(filters, village)

        def date_window_filters(date_field):
            """Filter `date_field` against the date_op/date_value window, scoped to
            health_worker/village. For '<' (backlog), Frappe's query builder coalesces
            NULL dates to 0001-01-01 - which would wrongly flag records with no date
            set (e.g. an NCD record cleared on death) as overdue - so require the
            date to actually be set in that case."""
            if date_op == '<':
                conditions = [[date_field, 'is', 'set'], [date_field, '<', date_value]]
                if health_worker:
                    conditions.append(['health_worker_name', '=', health_worker])
                if village and village != 'All Villages':
                    conditions.append(['village', '=', village])
                return conditions
            return hw_filters({date_field: [date_op, date_value]})

        records = []

        if not visit_type or visit_type == 'PNC':
            try:
                records += [
                    {
                        'doctype': 'PNC',
                        'name': rec.name,
                        'patient': rec.first_name or '-',
                        'village': rec.village,
                        'creation': rec.next_pnc_visit_date
                    }
                    for rec in frappe.get_all(
                        'PNC',
                        fields=['name', 'first_name', 'village', 'next_pnc_visit_date'],
                        filters=date_window_filters('next_pnc_visit_date')
                    )
                ]
            except Exception as e:
                frappe.log_error(f"Error fetching PNC backlog/pending: {str(e)}")

        if not visit_type or visit_type == 'ANC Follow-up':
            try:
                records += [
                    {
                        'doctype': 'ANC Follow-up',
                        'name': rec.name,
                        'patient': rec.first_name or rec.pregnant_id or '-',
                        'village': rec.village,
                        'creation': rec.next_anc_visit_date
                    }
                    for rec in frappe.get_all(
                        'ANC Follow-up',
                        fields=['name', 'pregnant_id', 'village', 'next_anc_visit_date', 'first_name'],
                        filters=date_window_filters('next_anc_visit_date')
                    )
                ]
            except Exception as e:
                frappe.log_error(f"Error fetching ANC Follow-up backlog/pending: {str(e)}")

        if not visit_type or visit_type == 'NCD':
            try:
                records += [
                    {
                        'doctype': 'NCD',
                        'name': rec.name,
                        'patient': rec.first_name or '-',
                        'village': rec.village,
                        'creation': rec.next_followup_date
                    }
                    for rec in frappe.get_all(
                        'NCD',
                        fields=['name', 'first_name', 'village', 'next_followup_date'],
                        filters=date_window_filters('next_followup_date')
                    )
                ]
            except Exception as e:
                frappe.log_error(f"Error fetching NCD backlog/pending: {str(e)}")

        if not visit_type or visit_type == 'Child Growth Monitoring':
            try:
                records += [
                    {
                        'doctype': 'Child Growth Monitoring',
                        'name': rec.name,
                        'patient': rec.first_name or '-',
                        'village': rec.village,
                        'creation': rec.next_followup_date
                    }
                    for rec in frappe.get_all(
                        'Child Growth Monitoring',
                        fields=['name', 'first_name', 'village', 'next_followup_date'],
                        filters=date_window_filters('next_followup_date')
                    )
                ]
            except Exception as e:
                frappe.log_error(f"Error fetching Child Growth Monitoring backlog/pending: {str(e)}")

        if not visit_type or visit_type == 'Mental Health':
            try:
                if date_op == '<':
                    mh_filters = [['expected_date', 'is', 'set'], ['expected_date', '<', date_value], ['done', '=', 0]]
                    if health_worker:
                        mh_filters.append(['health_worker_name', '=', health_worker])
                else:
                    mh_filters = {
                        'expected_date': [date_op, date_value],
                        'done': 0
                    }
                    if health_worker:
                        mh_filters['health_worker_name'] = health_worker
                village_parents = mental_health_parents_for_village(village)
                if village_parents is not None:
                    if isinstance(mh_filters, list):
                        mh_filters.append(['parent', 'in', village_parents])
                    else:
                        mh_filters['parent'] = ['in', village_parents]
                followup_records = frappe.get_all(
                    'Mental Health Followup Child',
                    filters=mh_filters,
                    fields=['name', 'parent', 'expected_date as creation']
                )
                for followup in followup_records:
                    mh = frappe.db.get_value('Mental Health', followup.parent, ['patient_name', 'village'], as_dict=True) or {}
                    records.append({
                        'doctype': 'Mental Health',
                        'name': followup.parent,
                        'patient': mh.get('patient_name') or '-',
                        'village': mh.get('village'),
                        'creation': followup.creation
                    })
            except Exception as e:
                frappe.log_error(f"Error fetching Mental Health backlog/pending: {str(e)}")

        if not visit_type or visit_type == 'Preconception':
            try:
                records += [
                    {
                        'doctype': 'Preconception Reg and Followup',
                        'name': rec.name,
                        'patient': rec.patient_name or '-',
                        'village': rec.village,
                        'creation': rec.next_visit_date
                    }
                    for rec in frappe.get_all(
                        'Preconception Reg and Followup',
                        fields=['name', 'patient_name', 'village', 'next_visit_date'],
                        filters=date_window_filters('next_visit_date')
                    )
                ]
            except Exception as e:
                frappe.log_error(f"Error fetching Preconception backlog/pending: {str(e)}")

        if not visit_type or visit_type == 'Postpartum':
            try:
                records += [
                    {
                        'doctype': 'Postpartum Reg and Followup',
                        'name': rec.name,
                        'patient': rec.patient_name or '-',
                        'village': rec.village,
                        'creation': rec.next_visit_date
                    }
                    for rec in frappe.get_all(
                        'Postpartum Reg and Followup',
                        fields=['name', 'patient_name', 'village', 'next_visit_date'],
                        filters=date_window_filters('next_visit_date')
                    )
                ]
            except Exception as e:
                frappe.log_error(f"Error fetching Postpartum backlog/pending: {str(e)}")

        if not visit_type or visit_type == 'Child 6w-1y':
            try:
                records += [
                    {
                        'doctype': 'Child 6w to 1 Year Reg and Followup',
                        'name': rec.name,
                        'patient': rec.patient_name or '-',
                        'village': rec.village,
                        'creation': rec.next_visit_date
                    }
                    for rec in frappe.get_all(
                        'Child 6w to 1 Year Reg and Followup',
                        fields=['name', 'patient_name', 'village', 'next_visit_date'],
                        filters=date_window_filters('next_visit_date')
                    )
                ]
            except Exception as e:
                frappe.log_error(f"Error fetching Child 6w-1y backlog/pending: {str(e)}")

        if not visit_type or visit_type == 'Palliative Care':
            try:
                # No village field on this doctype, so date_window_filters isn't
                # reused here (it bakes in a village condition) - built by hand
                # with just the date/health-worker parts that do apply.
                if date_op == '<':
                    palliative_filters = [['next_visit_date', 'is', 'set'], ['next_visit_date', '<', date_value]]
                    if health_worker:
                        palliative_filters.append(['health_worker_name', '=', health_worker])
                else:
                    palliative_filters = {'next_visit_date': [date_op, date_value]}
                    if health_worker:
                        palliative_filters['health_worker_name'] = health_worker
                records += [
                    {
                        'doctype': 'Palliative care followup',
                        'name': rec.name,
                        'patient': rec.name1 or '-',
                        'village': None,
                        'creation': rec.next_visit_date
                    }
                    for rec in frappe.get_all(
                        'Palliative care followup',
                        fields=['name', 'name1', 'next_visit_date'],
                        filters=palliative_filters
                    )
                ]
            except Exception as e:
                frappe.log_error(f"Error fetching Palliative Care backlog/pending: {str(e)}")

        return {
            'records': sorted(
                records,
                key=lambda x: x.get('creation').isoformat()
                if hasattr(x.get('creation'), 'isoformat')
                else str(x.get('creation') or ''),
                reverse=True
            )
        }

    if report_type == 'recent_enrollments':
        # Enrollment doctype is not available in this app, return empty list
        return {'records': []}

    if report_type == 'all_registrations':
        records = []
        try:
            records += [
                {
                    'doctype': 'Pregnancy Registration',
                    'name': rec.name,
                    'patient': rec.patient,
                    'creation': rec.creation
                }
                for rec in frappe.get_all(
                    'Pregnancy Registration',
                    filters=apply_village_filter({}, village),
                    fields=['name', 'creation', 'first_name as patient'],
                    order_by='creation desc',
                    limit_page_length=100
                )
            ]
        except Exception:
            pass

        try:
            records += [
                {
                    'doctype': 'Birth Registration',
                    'name': rec.name,
                    'patient': rec.patient,
                    'creation': rec.creation
                }
                for rec in frappe.get_all(
                    'Birth Registration',
                    filters=apply_village_filter({}, village),
                    fields=['name', 'creation', 'first_name as patient'],
                    order_by='creation desc',
                    limit_page_length=100
                )
            ]
        except Exception:
            pass

        return {'records': sorted(records, key=lambda x: x.get('creation') or '', reverse=True)}

    if report_type in ('sam_children', 'mam_children', 'normal_children'):
        classification = {'sam_children': 'SAM', 'mam_children': 'MAM', 'normal_children': 'Normal'}[report_type]
        parent_names = [
            row.parent for row in latest_child_growth_classifications(village)
            if row.classification == classification
        ]
        if not parent_names:
            return {'records': []}

        records = frappe.get_list(
            'Child Growth Monitoring',
            filters={'name': ['in', parent_names]},
            fields=['name', 'first_name', 'village', 'phone_number', 'creation'],
            order_by='creation desc',
            limit_page_length=0
        )
        return {'records': [
            {
                'doctype': 'Child Growth Monitoring',
                'name': r.name,
                'patient': r.first_name,
                'village': r.village,
                'phone': r.phone_number,
                'creation': r.creation
            } for r in records
        ]}

    if report_type == 'exit_women_anc':
        parent_names = anc_fully_completed_names(village)
        if not parent_names:
            return {'records': []}

        records = frappe.get_list(
            'ANC Follow-up',
            filters={'name': ['in', parent_names]},
            fields=['name', 'first_name', 'pregnant_id', 'village', 'phone_number', 'creation'],
            order_by='creation desc',
            limit_page_length=0
        )
        return {'records': [
            {
                'doctype': 'ANC Follow-up',
                'name': r.name,
                'patient': r.first_name or r.pregnant_id,
                'village': r.village,
                'phone': r.phone_number,
                'creation': r.creation
            } for r in records
        ]}

    if report_type == 'exit_women_pnc':
        parent_names = pnc_fully_completed_names(village)
        if not parent_names:
            return {'records': []}

        records = frappe.get_list(
            'PNC',
            filters={'name': ['in', parent_names]},
            fields=['name', 'first_name', 'village', 'phone_number', 'creation'],
            order_by='creation desc',
            limit_page_length=0
        )
        return {'records': [
            {
                'doctype': 'PNC',
                'name': r.name,
                'patient': r.first_name,
                'village': r.village,
                'phone': r.phone_number,
                'creation': r.creation
            } for r in records
        ]}

    return {'records': []}


# The 6 programs that make up this team's actual maternal/child-health
# continuum - NCD, Child Growth Monitoring and Mental Health are deliberately
# left out of this worklist (they stay on the existing Scheduled/Backlog
# view above, untouched). Each tuple is
# (doctype, short label shown on the badge, the "next visit" date field,
# the patient-name field, the village field or None if the doctype doesn't
# carry one - see Palliative care followup, which has none).
WORKLIST_PROGRAMS = [
    ('ANC Follow-up', 'ANC Follow-up', 'next_anc_visit_date', 'first_name', 'village'),
    ('PNC', 'PNC', 'next_pnc_visit_date', 'first_name', 'village'),
    ('Preconception Reg and Followup', 'Preconception', 'next_visit_date', 'patient_name', 'village'),
    ('Postpartum Reg and Followup', 'Postpartum', 'next_visit_date', 'patient_name', 'village'),
    ('Child 6w to 1 Year Reg and Followup', 'Child 6w-1y', 'next_visit_date', 'patient_name', 'village'),
    ('Palliative care followup', 'Palliative Care', 'next_visit_date', 'name1', None),
]


@frappe.whitelist()
def chw_worklist_summary(village=None, visit_type=None):
    """Overdue / Due Today / This Week buckets across the 6-program MCH
    continuum, for the My Worklist view - a fixed real-time split (always
    against today), independent of the broader Visit Dashboard's own
    arbitrary week/day navigation above."""
    health_worker = get_current_health_worker()
    privileged = is_privileged_user()
    if not health_worker and not privileged:
        return {'health_worker_linked': False, 'overdue': [], 'today': [], 'upcoming': []}

    today = getdate(frappe.utils.nowdate())
    week_end = getdate(get_period_bounds('week', today)[1])

    overdue, today_list, upcoming = [], [], []

    for doctype, label, date_field, patient_field, village_field in WORKLIST_PROGRAMS:
        if visit_type and visit_type != label:
            continue

        filters = {date_field: ['is', 'set']}
        if health_worker:
            filters['health_worker_name'] = health_worker
        if village_field and village and village != 'All Villages':
            filters[village_field] = village
        elif not village_field and village and village != 'All Villages':
            # This program has no village field to filter on at all (see
            # Palliative Care) - rather than silently ignoring the filter,
            # skip the program entirely so a village-scoped view never
            # leaks records that can't actually be confirmed to belong to it.
            continue

        fields = ['name', patient_field, date_field]
        if village_field:
            fields.append(village_field)

        try:
            records = frappe.get_all(doctype, filters=filters, fields=fields, limit_page_length=500)
        except Exception as e:
            frappe.log_error(f"Error fetching {doctype} for worklist: {str(e)}")
            continue

        for rec in records:
            date_val = rec.get(date_field)
            if not date_val:
                continue
            date_val = getdate(date_val)
            entry = {
                'doctype': doctype,
                'name': rec.name,
                'visit_type': label,
                'patient_name': rec.get(patient_field) or '-',
                'village': rec.get(village_field) if village_field else None,
                'visit_date': str(date_val),
            }
            if date_val < today:
                overdue.append(entry)
            elif date_val == today:
                today_list.append(entry)
            elif date_val <= week_end:
                upcoming.append(entry)

    sort_key = lambda e: e['visit_date']
    return {
        'health_worker_linked': bool(health_worker) or privileged,
        'health_worker_name': health_worker,
        'overdue': sorted(overdue, key=sort_key),
        'today': sorted(today_list, key=sort_key),
        'upcoming': sorted(upcoming, key=sort_key),
    }


@frappe.whitelist()
def chw_drilldown_excel(report_type, target_date=None, from_date=None, to_date=None,
                         visit_type=None, week_start=None, village=None, view_mode='week'):
    """Return the same records as chw_visit_drilldown but as a downloadable Excel file."""
    from frappe.utils.xlsxutils import make_xlsx

    data = chw_visit_drilldown(report_type, target_date, from_date, to_date, visit_type, week_start, village, view_mode)
    records = data.get('records', [])

    columns = ["Doctype", "Name", "Patient", "Village", "Phone", "Date"]
    rows = [columns]
    for r in records:
        rows.append([
            r.get('doctype', ''),
            r.get('name', ''),
            r.get('patient', ''),
            r.get('village', ''),
            r.get('phone', ''),
            str(r.get('creation', '') or '')
        ])

    xlsx_file = make_xlsx(rows, "CHW Report")

    frappe.response['filename'] = f"{report_type}.xlsx"
    frappe.response['filecontent'] = xlsx_file.getvalue()
    frappe.response['type'] = 'binary'


# ---- chw-dashboard (coordinator-only program overview) ----
# Separate from chw_visit_summary/chw_visit_drilldown above, which power
# each CHW's own pending/backlog worklist on the chw-visit-dashboard page
# and the mobile app. This section counts and lists raw records
# (Household/Family/Pregnancy/Birth/PNC/ANC/Palliative) for coordinators,
# filtered by village/health worker/date range wherever the underlying
# doctype carries that field. The two Palliative doctypes have neither a
# village nor a health_worker_name field, so those filters are skipped for
# them (has_village/has_health_worker below).

CHW_DASHBOARD_CARDS = [
    {
        'key': 'household',
        'label': 'Household Details',
        'doctype': 'Household profile',
        'icon': 'home',
        'color': 'gray',
        'has_village': True,
        'has_health_worker': True,
    },
    {
        'key': 'family',
        'label': 'Family Members',
        'doctype': 'Family members',
        'icon': 'users',
        'color': 'purple',
        'has_village': True,
        'has_health_worker': True,
    },
    {
        'key': 'pregnancy',
        'label': 'Pregnancy Registration',
        'doctype': 'Pregnancy Registration',
        'icon': 'user-plus',
        'color': 'blue',
        'has_village': True,
        'has_health_worker': True,
    },
    {
        'key': 'anc',
        'label': 'ANC Follow-up',
        'doctype': 'ANC Follow-up',
        'icon': 'calendar',
        'color': 'blue',
        'has_village': True,
        'has_health_worker': True,
    },
    {
        'key': 'birth',
        'label': 'Birth Registration',
        'doctype': 'Birth Registration',
        'icon': 'smile',
        'color': 'green',
        'has_village': True,
        'has_health_worker': True,
    },
    {
        'key': 'pnc',
        'label': 'PNC Followup',
        'doctype': 'PNC',
        'icon': 'clock',
        'color': 'orange',
        'has_village': True,
        'has_health_worker': True,
    },
    {
        'key': 'preconception',
        'label': 'Preconception Reg and Followup',
        'doctype': 'Preconception Reg and Followup',
        'icon': 'target',
        'color': 'green',
        'has_village': True,
        'has_health_worker': True,
    },
    {
        'key': 'postpartum',
        'label': 'Postpartum Reg and Followup',
        'doctype': 'Postpartum Reg and Followup',
        'icon': 'refresh-cw',
        'color': 'orange',
        'has_village': True,
        'has_health_worker': True,
    },
    {
        'key': 'child_6w_1y',
        'label': 'Child 6w to 1 Year Reg and Followup',
        'doctype': 'Child 6w to 1 Year Reg and Followup',
        'icon': 'trending-up',
        'color': 'purple',
        'has_village': True,
        'has_health_worker': True,
    },
    {
        'key': 'palliative_initial',
        'label': 'Palliative Care Initial Assessment',
        'doctype': 'Palliative Care Initial Assessment Form',
        'icon': 'heart',
        'color': 'red',
        'has_village': False,
        'has_health_worker': False,
    },
    {
        'key': 'palliative_followup',
        'label': 'Palliative Care followup',
        'doctype': 'Palliative care followup',
        'icon': 'activity',
        'color': 'red',
        'has_village': False,
        'has_health_worker': False,
    },
]


def _dashboard_card_by_key(key):
    for card in CHW_DASHBOARD_CARDS:
        if card['key'] == key:
            return card
    return None


def _dashboard_date_bounds(date_range):
    """Return (from_date, to_date) for a chw-dashboard date_range preset, or
    (None, None) for 'all' / anything unrecognised."""
    today = getdate(frappe.utils.nowdate())
    if date_range == 'today':
        return today, today
    if date_range == 'week':
        return get_week_bounds(today)
    if date_range == 'month':
        return today.replace(day=1), today
    return None, None


def _dashboard_filters(card, village, health_worker, date_range):
    filters = {}
    from_date, to_date = _dashboard_date_bounds(date_range)
    if from_date and to_date:
        # Full end-of-day bound - `creation` is a Datetime field, so an
        # end date alone would clip out everything after its midnight.
        filters['creation'] = ['between', [f'{from_date} 00:00:00', f'{to_date} 23:59:59']]
    if card['has_village']:
        filters = apply_village_filter(filters, village)
    if card['has_health_worker'] and health_worker and health_worker != 'All Health Workers':
        filters['health_worker_name'] = health_worker
    return filters


@frappe.whitelist()
def get_health_workers():
    """Return all Health Worker names for the chw-dashboard's Health Worker filter."""
    if not is_privileged_user():
        frappe.throw(_('Not permitted'), frappe.PermissionError)
    return frappe.get_all('Health Worker', pluck='name', order_by='name asc')


@frappe.whitelist()
def get_chw_dashboard_cards(village=None, health_worker=None, date_range=None):
    """Program-wide record counts for the chw-dashboard page, one per
    CHW_DASHBOARD_CARDS entry, filtered by village/health worker/date range
    wherever the underlying doctype supports that field."""
    if not is_privileged_user():
        frappe.throw(_('Not permitted'), frappe.PermissionError)

    cards = []
    for card in CHW_DASHBOARD_CARDS:
        if is_doctype_disabled(card['doctype']):
            continue
        filters = _dashboard_filters(card, village, health_worker, date_range)
        try:
            count = frappe.db.count(card['doctype'], filters)
        except Exception:
            frappe.log_error(f"Error counting {card['doctype']} for chw-dashboard")
            count = 0
        cards.append({
            'key': card['key'],
            'label': card['label'],
            'doctype': card['doctype'],
            'icon': card['icon'],
            'color': card['color'],
            'count': count,
            'has_village': card['has_village'],
            'has_health_worker': card['has_health_worker'],
        })
    return cards


TEXT_FIELDTYPES = {'Data', 'Small Text', 'Text', 'Long Text'}


def _dashboard_list_view_fields(meta):
    """This doctype's own in_list_view fields, in field_order - 'name'
    always first (every doctype has it, not itself a DocField). Falls back
    to just 'name' if the doctype has none marked in_list_view at all."""
    fields = [df.fieldname for df in meta.fields if df.in_list_view]
    return ['name'] + fields if fields else ['name']


@frappe.whitelist()
def chw_dashboard_doctype_fields(card_key):
    """The drilldown popup mirrors whatever this card's own doctype already
    shows/filters by in its real list view - read live from the doctype's
    own meta, instead of a fixed generic set shared by every card."""
    if not is_privileged_user():
        frappe.throw(_('Not permitted'), frappe.PermissionError)

    card = _dashboard_card_by_key(card_key)
    if not card:
        return {'list_view_fields': [], 'standard_filter_fields': []}

    meta = frappe.get_meta(card['doctype'])

    def field_dict(fieldname):
        df = meta.get_field(fieldname)
        return {
            'fieldname': fieldname,
            'label': (df.label if df else None) or frappe.unscrub(fieldname),
            'fieldtype': df.fieldtype if df else 'Data',
            'options': df.options if df else None,
        }

    list_view_fields = [field_dict(f) for f in _dashboard_list_view_fields(meta)]
    standard_filter_fields = [field_dict(df.fieldname) for df in meta.fields if df.in_standard_filter]
    return {'list_view_fields': list_view_fields, 'standard_filter_fields': standard_filter_fields}


@frappe.whitelist()
def chw_dashboard_link_options(link_doctype):
    """Dropdown options for a Link-type standard filter field in the
    drilldown popup - e.g. Village, Health Worker, Village profile - the
    same generic approach regardless of which doctype's field it's for."""
    if not is_privileged_user():
        frappe.throw(_('Not permitted'), frappe.PermissionError)
    return frappe.get_all(link_doctype, pluck='name', order_by='name asc', limit_page_length=500)


@frappe.whitelist()
def chw_dashboard_drilldown(card_key, filters=None, page_length=None, start=0):
    """Underlying records for one chw-dashboard card, most recent first -
    fields shown and filters accepted both come from the doctype's own
    in_list_view/in_standard_filter meta (see chw_dashboard_doctype_fields),
    not a fixed generic set. filters is a JSON dict of {fieldname: value} -
    only fieldnames actually marked in_standard_filter on this doctype are
    ever honored, everything else is silently dropped rather than trusted
    as a raw query filter. page_length caps how many are returned per page
    (the drilldown popup's own fixed 100-per-page), start is the offset for
    Previous/Next paging through the full matching set."""
    if not is_privileged_user():
        frappe.throw(_('Not permitted'), frappe.PermissionError)

    card = _dashboard_card_by_key(card_key)
    if not card:
        return {'records': [], 'total_count': 0, 'fields': []}

    doctype = card['doctype']
    meta = frappe.get_meta(doctype)
    list_view_fields = _dashboard_list_view_fields(meta)

    user_filters = frappe.parse_json(filters) if filters else {}
    allowed_filter_fields = {df.fieldname: df for df in meta.fields if df.in_standard_filter}
    db_filters = []
    for fieldname, value in user_filters.items():
        df = allowed_filter_fields.get(fieldname)
        if not df or value in (None, ''):
            continue
        if df.fieldtype in TEXT_FIELDTYPES:
            db_filters.append([fieldname, 'like', f'%{value}%'])
        else:
            db_filters.append([fieldname, '=', value])

    total_count = frappe.db.count(doctype, db_filters)
    records = frappe.get_list(
        doctype,
        filters=db_filters,
        fields=list_view_fields,
        order_by='creation desc',
        start=cint(start),
        limit_page_length=cint(page_length) if page_length else 100,
    )
    return {
        'records': records,
        'total_count': total_count,
        'fields': [{'fieldname': f, 'label': meta.get_label(f) or frappe.unscrub(f)} for f in list_view_fields],
    }


@frappe.whitelist()
def chw_dashboard_drilldown_excel(card_key, filters=None, page_length=None, start=0):
    """Same records as chw_dashboard_drilldown, as a downloadable Excel file -
    same dynamic doctype-driven columns, same page/offset so the export
    matches what's on screen."""
    from frappe.utils.xlsxutils import make_xlsx

    data = chw_dashboard_drilldown(card_key, filters, page_length, start)
    records = data.get('records', [])
    field_defs = data.get('fields', [])

    columns = [f['label'] for f in field_defs]
    rows = [columns]
    for r in records:
        rows.append([str(r.get(f['fieldname'], '') or '') for f in field_defs])

    xlsx_file = make_xlsx(rows, "CHW Dashboard")

    frappe.response['filename'] = f"{card_key}.xlsx"
    frappe.response['filecontent'] = xlsx_file.getvalue()
    frappe.response['type'] = 'binary'


# ---- chw-dashboard "New Indicators" - 5 cards that don't fit the generic
# one-doctype/one-field CHW_DASHBOARD_CARDS pattern above (each needs its own
# cross-table or latest-row logic), so they get their own small summary +
# drilldown pair instead of being forced into that generic engine. ----

# The 3 ANC Follow-up followup tables, by their parent fieldname (matches
# chw.mch.doctype.anc_follow_up.anc_follow_up.FOLLOWUP_TABLE_FIELDS).
ANC_FOLLOWUP_CHILD_DOCTYPES = {
    'anc_followup': 'ANC Followup Child',
    'anc_followup_for_nurse': 'ANC Followup Nurse',
    'anc_followup_for_docter': 'ANC Followup Docter',
}


def _new_indicator_anc_scope(village, health_worker):
    """ANC Follow-up names matching the village/health worker filter - the
    scope every ANC-based indicator (anc_4plus, high_risk_clinic) starts
    from, since ANC Follow-up carries its own village/health_worker_name
    (one record per pregnancy)."""
    filters = apply_village_filter({}, village)
    if health_worker and health_worker != 'All Health Workers':
        filters['health_worker_name'] = health_worker
    return frappe.get_all('ANC Follow-up', filters=filters, pluck='name')


def _anc_completed_visit_counts():
    """{anc_follow_up_name: total completed visits across all 3 tables}."""
    union_sql = ' UNION ALL '.join(
        f"SELECT parent FROM `tab{doctype}` WHERE status = 'Completed'"
        for doctype in ANC_FOLLOWUP_CHILD_DOCTYPES.values()
    )
    rows = frappe.db.sql(f"""
        SELECT parent, COUNT(*) AS completed_count
        FROM ({union_sql}) AS completed_rows
        GROUP BY parent
    """, as_dict=True)
    return {row.parent: row.completed_count for row in rows}


def _anc_clinic_referral_names(clinic_types):
    """ANC Follow-up names with at least one Completed row (any of the 3
    tables) whose referral_clinic_type is in clinic_types."""
    placeholders = ', '.join(['%s'] * len(clinic_types))
    union_sql = ' UNION ALL '.join(
        f"SELECT parent FROM `tab{doctype}` WHERE status = 'Completed' AND referral_clinic_type IN ({placeholders})"
        for doctype in ANC_FOLLOWUP_CHILD_DOCTYPES.values()
    )
    rows = frappe.db.sql(f"SELECT DISTINCT parent FROM ({union_sql}) AS t", tuple(clinic_types) * len(ANC_FOLLOWUP_CHILD_DOCTYPES), as_dict=True)
    return {row.parent for row in rows}


def _trimester_segment_map(village, health_worker):
    filters = apply_village_filter({}, village)
    if health_worker and health_worker != 'All Health Workers':
        filters['health_worker_name'] = health_worker
    rows = frappe.get_all('Pregnancy Registration', filters=filters, fields=['name', 'trimester_at_registration'])
    mapping = {}
    for r in rows:
        if r.trimester_at_registration == 'First trimester':
            mapping[r.name] = 'first'
        elif r.trimester_at_registration == 'Second trimester':
            mapping[r.name] = 'second'
        elif r.trimester_at_registration == 'Third trimester':
            mapping[r.name] = 'third'
        else:
            mapping[r.name] = None
    return mapping


def _anc4_segment_map(village, health_worker):
    scope = _new_indicator_anc_scope(village, health_worker)
    counts = _anc_completed_visit_counts()
    return {name: ('met' if counts.get(name, 0) >= 4 else 'short') for name in scope}


def _anc_high_risk_names():
    """ANC Follow-up names with at least one row (any of the 3 tables, any
    status) where patient_condition = 'Risk' - the direct per-visit
    assessment a Nurse/Doctor/Volunteer actually makes, not Pregnancy
    Registration's own high_risk flag (which is a separate, one-way-synced
    field set FROM this same patient_condition elsewhere - going straight to
    the source here instead of through that sync)."""
    union_sql = ' UNION ALL '.join(
        f"SELECT parent FROM `tab{doctype}` WHERE patient_condition = 'Risk'"
        for doctype in ANC_FOLLOWUP_CHILD_DOCTYPES.values()
    )
    rows = frappe.db.sql(f"SELECT DISTINCT parent FROM ({union_sql}) AS t", as_dict=True)
    return {row.parent for row in rows}


def _clinic_segment_map(village, health_worker):
    scope = set(_new_indicator_anc_scope(village, health_worker))
    if not scope:
        return {}
    high_risk_anc_names = _anc_high_risk_names() & scope

    drc_names = _anc_clinic_referral_names(['DRC'])
    chc_names = _anc_clinic_referral_names(['CHC'])
    other_names = _anc_clinic_referral_names(['Other'])

    mapping = {}
    for name in high_risk_anc_names:
        # A record could in theory have Completed visits at more than one
        # clinic type over time - DRC takes priority, then CHC, then Other,
        # rather than double-counting it across slices.
        if name in drc_names:
            mapping[name] = 'drc'
        elif name in chc_names:
            mapping[name] = 'chc'
        elif name in other_names:
            mapping[name] = 'other'
        else:
            mapping[name] = None
    return mapping


def _feeding_segment_map(village, health_worker):
    filters = apply_village_filter({}, village)
    if health_worker and health_worker != 'All Health Workers':
        filters['health_worker_name'] = health_worker
    scope = frappe.get_all('Postpartum Reg and Followup', filters=filters, pluck='name')
    educated_parents = set(frappe.get_all(
        'Postpartum Followup', filters={'edu_exclusive_breastfeeding': 'Yes'}, pluck='parent',
    ))
    return {name: ('educated' if name in educated_parents else 'not_yet') for name in scope}


def _child_segment_map(village, health_worker):
    filters = apply_village_filter({}, village)
    if health_worker and health_worker != 'All Health Workers':
        filters['health_worker_name'] = health_worker
    scope = frappe.get_all('Child 6w to 1 Year Reg and Followup', filters=filters, pluck='name')

    # Only Completed visits - like ANC/PNC, this table pre-generates future
    # "Pending" placeholder rows (higher idx, blank fields), so picking the
    # highest idx without this filter would grab a not-yet-happened
    # placeholder instead of the child's actual last completed visit.
    rows = frappe.get_all(
        'Child 6w to 1 Year Followup',
        filters={'status': 'Completed'},
        fields=['parent', 'immunisation_up_to_date', 'baby_current_weight'],
        order_by='parent asc, idx desc',
    )
    latest_by_parent = {}
    for row in rows:
        if row.parent not in latest_by_parent:
            latest_by_parent[row.parent] = row

    mapping = {}
    for name in scope:
        latest = latest_by_parent.get(name)
        if not latest:
            mapping[name] = None
            continue
        immunised = latest.immunisation_up_to_date == 'Yes'
        weighed = bool(latest.baby_current_weight)
        if immunised and weighed:
            mapping[name] = 'full'
        elif weighed:
            mapping[name] = 'partial'
        else:
            mapping[name] = 'behind'
    return mapping


# Each indicator card: an ordered list of mutually-exclusive segments (for
# the donut slices/legend rows), a segment_map_fn returning {record_name:
# segment_key_or_None}, a label for the "no data"/excluded bucket (shown in
# the legend but not clickable - None if every record always falls into one
# of the real segments), and the doctype its drilldown records come from.
NEW_INDICATOR_DEFS = {
    'trimester_first': {
        'label': 'Started Care in 1st Trimester',
        'subtitle': "Pregnancy Registration, trimester as of each woman's first visit",
        'segments': [
            {'key': 'first', 'label': 'First trimester (started care here)', 'color': '#0D9488'},
            {'key': 'second', 'label': 'Second trimester', 'color': '#2563EB'},
            {'key': 'third', 'label': 'Third trimester', 'color': '#C2540A'},
        ],
        'no_data_label': 'No LMP recorded',
        'segment_map_fn': _trimester_segment_map,
        'doctype': 'Pregnancy Registration',
    },
    'anc_4plus': {
        'label': '4+ ANC Visits',
        'subtitle': 'Completed ANC Follow-up visits across Volunteer, Nurse and Doctor',
        'segments': [
            {'key': 'met', 'label': '4 or more visits', 'color': '#15803D'},
            {'key': 'short', 'label': 'Fewer than 4 visits', 'color': '#B45309'},
        ],
        'no_data_label': None,
        'segment_map_fn': _anc4_segment_map,
        'doctype': 'ANC Follow-up',
    },
    'high_risk_clinic': {
        'label': 'High Risk Followed Up at DRC/CHC',
        'subtitle': 'High Risk patients, latest ANC Follow-up visit location',
        'segments': [
            {'key': 'drc', 'label': 'DRC', 'color': '#7C3AED'},
            {'key': 'chc', 'label': 'CHC', 'color': '#2563EB'},
            {'key': 'other', 'label': 'Other facility', 'color': '#9CA3AF'},
        ],
        'no_data_label': 'Not yet referred',
        'segment_map_fn': _clinic_segment_map,
        'doctype': 'ANC Follow-up',
    },
    'lactating_educated': {
        'label': 'Lactating Mothers Educated: EBF/Feeding',
        'subtitle': 'Postpartum Followup, exclusive breastfeeding / complementary feeding counseling',
        'segments': [
            {'key': 'educated', 'label': 'Educated', 'color': '#15803D'},
            {'key': 'not_yet', 'label': 'Not yet', 'color': '#B45309'},
        ],
        'no_data_label': None,
        'segment_map_fn': _feeding_segment_map,
        'doctype': 'Postpartum Reg and Followup',
    },
    'child_immunised_weighed': {
        'label': 'Children 0-1 Fully Immunised & Weighed',
        'subtitle': 'Child 6w-1y Followup, latest completed visit per child',
        'segments': [
            {'key': 'full', 'label': 'Fully immunised & weighed', 'color': '#15803D'},
            {'key': 'partial', 'label': 'Weighed, immunisation pending', 'color': '#B45309'},
            {'key': 'behind', 'label': 'Not up to date', 'color': '#B91C1C'},
        ],
        'no_data_label': 'No completed visit yet',
        'segment_map_fn': _child_segment_map,
        'doctype': 'Child 6w to 1 Year Reg and Followup',
    },
}

# Per-doctype display columns for the drilldown table - 'name' is always
# shown separately as the ID column, so it's never repeated in here.
NEW_INDICATOR_DOCTYPE_COLUMNS = {
    'Pregnancy Registration': [
        ('first_name', 'Patient'), ('age', 'Age'), ('village', 'Village'),
        ('health_worker_name', 'Health Worker'), ('lmp_date', 'LMP Date'), ('trimester_at_registration', 'Trimester'),
    ],
    'ANC Follow-up': [('first_name', 'Patient'), ('village', 'Village'), ('health_worker_name', 'Health Worker')],
    'Postpartum Reg and Followup': [('patient_name', 'Patient'), ('village', 'Village'), ('health_worker_name', 'Health Worker')],
    'Child 6w to 1 Year Reg and Followup': [('patient_name', 'Patient'), ('village', 'Village'), ('health_worker_name', 'Health Worker')],
}


@frappe.whitelist()
def get_new_indicators_summary(village=None, health_worker=None):
    """Segment breakdown (for the donut + legend) behind each of the 5
    chw-dashboard 'New Indicators' cards."""
    if not is_privileged_user():
        frappe.throw(_('Not permitted'), frappe.PermissionError)

    result = {}
    for key, cfg in NEW_INDICATOR_DEFS.items():
        mapping = cfg['segment_map_fn'](village, health_worker)
        counts = {seg['key']: 0 for seg in cfg['segments']}
        no_data_count = 0
        for seg_key in mapping.values():
            if seg_key is None:
                no_data_count += 1
            elif seg_key in counts:
                counts[seg_key] += 1
        result[key] = {
            'label': cfg['label'],
            'subtitle': cfg['subtitle'],
            'total': len(mapping),
            'segments': [
                {'key': seg['key'], 'label': seg['label'], 'color': seg['color'], 'count': counts[seg['key']]}
                for seg in cfg['segments']
            ],
            'no_data': {'label': cfg['no_data_label'], 'count': no_data_count} if cfg['no_data_label'] else None,
        }
    return result


@frappe.whitelist()
def new_indicator_drilldown(indicator_key, segment_key=None, village=None, health_worker=None, page_length=None, start=0):
    """Underlying records behind one segment of one New Indicators card -
    every record in the card's total if segment_key isn't passed."""
    if not is_privileged_user():
        frappe.throw(_('Not permitted'), frappe.PermissionError)

    cfg = NEW_INDICATOR_DEFS.get(indicator_key)
    if not cfg:
        return {'records': [], 'total_count': 0, 'fields': [], 'doctype': None}

    mapping = cfg['segment_map_fn'](village, health_worker)
    if segment_key:
        names = [name for name, seg in mapping.items() if seg == segment_key]
    else:
        names = list(mapping.keys())

    doctype = cfg['doctype']
    columns = NEW_INDICATOR_DOCTYPE_COLUMNS.get(doctype, [])
    records = []
    if names:
        fields = ['name'] + [f for f, _label in columns]
        records = frappe.get_all(doctype, filters={'name': ['in', names]}, fields=fields, order_by='name asc')

    total_count = len(records)
    start = cint(start)
    if page_length:
        records = records[start:start + cint(page_length)]
    elif start:
        records = records[start:]

    return {
        'records': records,
        'total_count': total_count,
        'fields': [{'fieldname': f, 'label': label} for f, label in columns],
        'doctype': doctype,
    }


@frappe.whitelist()
def new_indicator_drilldown_excel(indicator_key, segment_key=None, village=None, health_worker=None, page_length=None, start=0):
    """Same records as new_indicator_drilldown, as a downloadable Excel file."""
    from frappe.utils.xlsxutils import make_xlsx

    data = new_indicator_drilldown(indicator_key, segment_key, village, health_worker, page_length, start)
    records = data.get('records', [])
    field_defs = data.get('fields', [])

    columns = [f['label'] for f in field_defs]
    rows = [columns]
    for r in records:
        rows.append([str(r.get(f['fieldname'], '') or '') for f in field_defs])

    xlsx_file = make_xlsx(rows, "New Indicators")

    frappe.response['filename'] = f"{indicator_key}.xlsx"
    frappe.response['filecontent'] = xlsx_file.getvalue()
    frappe.response['type'] = 'binary'


# ---- chw-work-order-list (new, separate page - does not read from or
# modify WORKLIST_PROGRAMS / chw_worklist_summary above, which belong to
# chw-visit-dashboard's own "My Worklist" section) ----
# The 5 programs actually used day to day: ANC, PNC, Palliative Care,
# Postpartum (1-6 weeks), Child (6 wk-1 year). NCD, Child Growth Monitoring
# and Mental Health are intentionally excluded - present in the app but not
# part of this program. Palliative Care followup has no "next visit" date
# field on the doctype, so it's marked has_date=False and simply never
# queried for a due date, rather than queried and having the missing-field
# error caught and swallowed.

CHW_WORK_ORDER_TYPES = [
    {
        'key': 'anc',
        'label': 'ANC',
        'doctype': 'ANC Follow-up',
        'date_field': 'next_anc_visit_date',
        # From-date, High Risk and Alert-date aren't stored fields for ANC -
        # they're computed live, on read, straight from LMP + the Master +
        # the Nurse followup rows (see _enrich_anc_records_live). live_risk_enrich
        # marks this type for that treatment; every other type still reads
        # plain stored fields (None below, same as before). Only the Nurse
        # follow-up table connects to the Work Order List at all - Volunteer
        # and Doctor are open-ended manual logs with no schedule, so they
        # never feed due dates, High Risk, or completed-visit counts here.
        'from_date_field': None,
        'high_risk_field': None,
        'alert_field': None,
        'live_risk_enrich': True,
        # Only ANC has a Closed/Active lifecycle on the parent record itself
        # (set when she delivers or the pregnancy ends) - a Closed record is
        # no longer an active pregnancy at all, so it's excluded from every
        # count here, including High Risk, which otherwise has no date field
        # to naturally fall out of on its own. PNC/Postpartum/Child 6w-1y/
        # Preconception have no equivalent parent-level status field.
        'active_only_filter': ['status', '!=', 'Closed'],
        'patient_field': 'first_name',
        'patient_fallback_field': 'pregnant_id',
        'has_date': True,
        'has_village': True,
        'has_health_worker': True,
        'followup_doctype': 'ANC Followup Nurse',
        'followup_table_field': 'anc_followup_for_nurse',
        'followup_date_field': 'date',
    },
    {
        'key': 'pnc',
        'label': 'PNC',
        'doctype': 'PNC',
        'date_field': 'next_pnc_visit_date',
        # high_risk is NOT read as a stored field here - PNC.high_risk is a
        # sticky flag (drives the on-form Risk Alert / window policy, never
        # downgrades) but the Work Order List's High Risk view needs to
        # reflect the CURRENT followup state, so it's computed live instead
        # (see LIVE_HIGH_RISK_RESOLVERS / _pnc_currently_risk_names).
        # pnc_visit_risk_alert stays a real stored field, computed alongside
        # next_pnc_visit_date every save. from_date_field stays None - PNC
        # doesn't store its window's start date anywhere, only the end
        # (next_pnc_visit_date); from_date is computed live too (see
        # _enrich_pnc_records_live).
        'from_date_field': None,
        'high_risk_field': None,
        'alert_field': 'pnc_visit_risk_alert',
        'live_risk_enrich': True,
        'patient_field': 'first_name',
        'patient_fallback_field': None,
        'has_date': True,
        'has_village': True,
        'has_health_worker': True,
        'followup_doctype': 'PNC Followup Child',
        'followup_table_field': 'mother',
        'followup_date_field': 'date',
    },
    {
        'key': 'preconception',
        'label': 'Preconception',
        'doctype': 'Preconception Reg and Followup',
        'date_field': 'next_visit_date',
        # Fully manual, no risk/window calculation at all - next_visit_date
        # is just whichever followup row's own "Date of Next Visit" the CHW
        # most recently typed in (see PreconceptionRegandFollowup's own
        # set_next_visit_date), same as this type already works in the
        # older Visit Dashboard. No high_risk/alert/from_date concept here.
        'from_date_field': None,
        'high_risk_field': None,
        'alert_field': None,
        'patient_field': 'patient_name',
        'patient_fallback_field': None,
        'has_date': True,
        'has_village': True,
        'has_health_worker': True,
        'followup_doctype': 'Preconception Followup',
        'followup_table_field': 'followup_visits',
        'followup_date_field': 'date_of_visit',
    },
    {
        'key': 'palliative',
        'label': 'Palliative Care',
        'doctype': 'Palliative care followup',
        'date_field': None,
        'from_date_field': None,
        'high_risk_field': None,
        'alert_field': None,
        'patient_field': 'name1',
        'patient_fallback_field': None,
        'has_date': False,
        'has_village': False,
        'has_health_worker': False,
        'followup_doctype': None,
        'followup_table_field': None,
        'followup_date_field': None,
    },
    {
        'key': 'postpartum',
        'label': 'Postpartum (1-6 weeks)',
        'doctype': 'Postpartum Reg and Followup',
        'date_field': 'next_visit_date',
        # No stored high_risk field - live-computed from the most recently
        # completed followup row's Mother's/Baby's Condition, same
        # non-sticky rule ANC/PNC now use (see LIVE_HIGH_RISK_RESOLVERS /
        # _postpartum_currently_risk_names). from_date is live too, from
        # the same schedule lookup the form itself runs (see
        # _enrich_postpartum_records_live). alert_date stays a real stored
        # field, computed alongside next_visit_date every save.
        'from_date_field': None,
        'high_risk_field': None,
        'alert_field': 'postpartum_risk_alert',
        'live_risk_enrich': True,
        'patient_field': 'patient_name',
        'patient_fallback_field': None,
        'has_date': True,
        'has_village': True,
        'has_health_worker': True,
        'followup_doctype': 'Postpartum Followup',
        'followup_table_field': 'followup_visits',
        'followup_date_field': 'date_of_visit',
    },
    {
        'key': 'child_6w_1y',
        'label': 'Child (6 wk-1 year)',
        'doctype': 'Child 6w to 1 Year Reg and Followup',
        'date_field': 'next_visit_date',
        # No stored high_risk field - live-computed from the most recently
        # completed followup row's Baby Condition, same non-sticky rule
        # ANC/PNC/Postpartum use (see LIVE_HIGH_RISK_RESOLVERS /
        # _child_6w_1y_currently_risk_names). from_date is live too, from
        # the same repeating-window lookup the form itself runs (see
        # _enrich_child_6w_1y_records_live). alert_date stays a real stored
        # field, computed alongside next_visit_date every save.
        'from_date_field': None,
        'high_risk_field': None,
        'alert_field': 'child_risk_alert',
        'live_risk_enrich': True,
        'patient_field': 'patient_name',
        'patient_fallback_field': None,
        'has_date': True,
        'has_village': True,
        'has_health_worker': True,
        'followup_doctype': 'Child 6w to 1 Year Followup',
        'followup_table_field': 'followup_visits',
        'followup_date_field': 'date_of_visit',
    },
]


def _work_order_scope(village, health_worker):
    """Privileged users get whatever village/health_worker they passed (or
    none, for everyone). Non-privileged callers are always forced to their
    own linked Health Worker, regardless of what they pass, and never see
    another worker's records."""
    if is_privileged_user():
        return village, health_worker
    return village, get_current_health_worker()


def _work_order_base_filters(wtype, village, health_worker):
    filters = []
    if wtype['has_village'] and village and village != 'All Villages':
        filters.append(['village', '=', village])
    if wtype['has_health_worker'] and health_worker and health_worker != 'All Health Workers':
        filters.append(['health_worker_name', '=', health_worker])
    return filters


def _work_order_patient_name(rec, wtype):
    name = rec.get(wtype['patient_field'])
    if not name and wtype['patient_fallback_field']:
        name = rec.get(wtype['patient_fallback_field'])
    return name or rec.get('name')


def _work_order_matching_parent_names(wtype, village, health_worker):
    """Names of this type's parent records matching village/health_worker, or
    None if there's no filter active at all (meaning "don't restrict by
    parent" - the caller then skips the parent join entirely)."""
    base = _work_order_base_filters(wtype, village, health_worker)
    if not base:
        return None
    return frappe.get_all(wtype['doctype'], filters=base, pluck='name')


def _anc_currently_risk_names(anc_names):
    """ANC Follow-up names whose most recently COMPLETED Nurse followup row
    has Patient Condition = Risk. This is what "currently High Risk" means
    for the Work Order List: always the latest Nurse visit, never a stored
    flag that can go stale once that visit's risk is later resolved.
    Volunteer and Doctor are open-ended manual logs with no Work Order List
    connection, so their rows are never consulted here - only Nurse drives
    this. Separate from Pregnancy Registration's own High Risk field, which
    stays a one-time registration record and drives the window/quota policy
    and on-form Risk Alert, not this."""
    if not anc_names:
        return []
    rows = frappe.get_all(
        'ANC Followup Nurse',
        filters=[['parent', 'in', anc_names], ['status', '=', 'Completed']],
        fields=['parent', 'date', 'patient_condition'],
    )
    entries_by_parent = {}
    for row in rows:
        entries_by_parent.setdefault(row.parent, []).append((row.date, row.patient_condition))

    return [
        name for name, entries in entries_by_parent.items()
        if max(entries, key=lambda e: getdate(e[0]))[1] == 'Risk'
    ]


def _pnc_currently_risk_names(pnc_names):
    """PNC names whose most recently COMPLETED followup row - the Mother's
    own Patient Condition or the Baby's own Baby Condition, whichever is
    more recent - is Risk. Same "always the latest visit" rule as ANC."""
    if not pnc_names:
        return []
    mother_rows = frappe.get_all(
        'PNC Followup Child',
        filters=[['parent', 'in', pnc_names], ['status', '=', 'Completed']],
        fields=['parent', 'date', 'patient_condition'],
    )
    baby_rows = frappe.get_all(
        'Baby PNC Followup Child',
        filters=[['parent', 'in', pnc_names], ['status', '=', 'Completed']],
        fields=['parent', 'date', 'baby_condition'],
    )
    entries_by_parent = {}
    for row in mother_rows:
        entries_by_parent.setdefault(row.parent, []).append((row.date, row.patient_condition))
    for row in baby_rows:
        entries_by_parent.setdefault(row.parent, []).append((row.date, row.baby_condition))

    return [
        name for name, entries in entries_by_parent.items()
        if max(entries, key=lambda e: getdate(e[0]))[1] == 'Risk'
    ]


def _postpartum_currently_risk_names(names):
    """Postpartum Reg and Followup names whose most recently COMPLETED
    followup row - Mother's Condition or Baby's Condition, either one -
    is Risk. Same "always the latest visit" rule as ANC/PNC. Only one
    followup table here (mother and baby share a row), so no cross-table
    merge is needed."""
    if not names:
        return []
    rows = frappe.get_all(
        'Postpartum Followup',
        filters=[['parent', 'in', names], ['status', '=', 'Completed']],
        fields=['parent', 'date_of_visit', 'mother_condition', 'baby_condition'],
    )
    entries_by_parent = {}
    for row in rows:
        is_risk = row.mother_condition == 'Risk' or row.baby_condition == 'Risk'
        entries_by_parent.setdefault(row.parent, []).append((row.date_of_visit, is_risk))

    return [
        name for name, entries in entries_by_parent.items()
        if max(entries, key=lambda e: getdate(e[0]))[1]
    ]


def _child_6w_1y_currently_risk_names(names):
    """Child 6w to 1 Year Reg and Followup names whose most recently
    COMPLETED followup row's Baby Condition is Risk. Same "always the
    latest visit" rule as everywhere else."""
    if not names:
        return []
    rows = frappe.get_all(
        'Child 6w to 1 Year Followup',
        filters=[['parent', 'in', names], ['status', '=', 'Completed']],
        fields=['parent', 'date_of_visit', 'baby_condition'],
    )
    entries_by_parent = {}
    for row in rows:
        entries_by_parent.setdefault(row.parent, []).append((row.date_of_visit, row.baby_condition == 'Risk'))

    return [
        name for name, entries in entries_by_parent.items()
        if max(entries, key=lambda e: getdate(e[0]))[1]
    ]


# Keyed by CHW_WORK_ORDER_TYPES entry 'key' - each resolver takes a list of
# that type's record names and returns the subset currently High Risk, live,
# from their own followup rows. Types without a resolver here (and without a
# plain high_risk_field) simply never contribute to the High Risk view.
LIVE_HIGH_RISK_RESOLVERS = {
    'anc': _anc_currently_risk_names,
    'pnc': _pnc_currently_risk_names,
    'postpartum': _postpartum_currently_risk_names,
    'child_6w_1y': _child_6w_1y_currently_risk_names,
}


def _pnc_track_from_date(rows, delivery_date):
    """Mirrors PNC._compute_track's from-date half exactly - an open Urgent
    row on this table wins first, otherwise the normal schedule lookup for
    however many visits are completed. Returns (window_start, next_date,
    is_urgent) or (None, None, False) if this table has nothing due."""
    from chw.mch.doctype.pnc.pnc import PNC

    urgent_rows = [(i, row) for i, row in enumerate(rows) if row.urgent_followup and row.status != 'Completed']
    if urgent_rows:
        i, earliest = min(urgent_rows, key=lambda pair: getdate(pair[1].date))
        trigger_row = rows[i - 1] if i > 0 else None
        trigger_date = getdate(trigger_row.date) if trigger_row else getdate(earliest.date)
        return trigger_date, getdate(earliest.date), True

    completed_count = len([row for row in rows if row.status == 'Completed'])
    window = PNC.get_visit_window(completed_count + 1)
    if not window:
        return None, None, False
    window_start = add_days(getdate(delivery_date), window.start_offset)
    window_end = add_days(getdate(delivery_date), window.end_offset)
    return window_start, window_end, False


def _enrich_pnc_records_live(records):
    """From-date AND High-Risk for PNC records, computed live from the PNC
    Visit Interval Master's Visit Schedule + the record's own Mother and
    Baby child rows - mirroring PNC._compute_track/set_next_pnc_visit_date
    exactly (mother and baby tracked independently, whichever is due sooner
    wins), instead of the list view's generic due_date-minus-30 fallback.
    High Risk here reflects the most recently COMPLETED row's condition
    (Mother's Patient Condition or Baby's Baby Condition, whichever is
    later) - not PNC.high_risk, which is a sticky flag that never
    downgrades and drives the on-form Risk Alert instead, a separate
    concern. alert_date stays read from the real stored pnc_visit_risk_alert
    field elsewhere - unaffected by this. Mutates and returns the same
    list; non-PNC records pass through untouched."""
    pnc_records = [r for r in records if r.get('doctype') == 'PNC']
    if not pnc_records:
        return records

    pnc_names = [r['name'] for r in pnc_records]
    deliveries = frappe.get_all(
        'PNC', filters=[['name', 'in', pnc_names]], fields=['name', 'date_of_delivery']
    )
    delivery_by_name = {d.name: d.date_of_delivery for d in deliveries}

    mother_rows = frappe.get_all(
        'PNC Followup Child',
        filters=[['parent', 'in', pnc_names]],
        fields=['parent', 'status', 'urgent_followup', 'date', 'idx', 'patient_condition'],
        order_by='parent asc, idx asc',
    ) if pnc_names else []
    mother_by_parent = {}
    for row in mother_rows:
        mother_by_parent.setdefault(row.parent, []).append(row)

    baby_rows = frappe.get_all(
        'Baby PNC Followup Child',
        filters=[['parent', 'in', pnc_names]],
        fields=['parent', 'status', 'urgent_followup', 'date', 'idx', 'baby_condition'],
        order_by='parent asc, idx asc',
    ) if pnc_names else []
    baby_by_parent = {}
    for row in baby_rows:
        baby_by_parent.setdefault(row.parent, []).append(row)

    for r in pnc_records:
        completed_entries = [
            (row.date, row.patient_condition) for row in mother_by_parent.get(r['name'], [])
            if row.status == 'Completed'
        ] + [
            (row.date, row.baby_condition) for row in baby_by_parent.get(r['name'], [])
            if row.status == 'Completed'
        ]
        if completed_entries:
            _, latest_condition = max(completed_entries, key=lambda e: getdate(e[0]))
            r['high_risk'] = 'Yes' if latest_condition == 'Risk' else 'No'
        else:
            r['high_risk'] = 'No'

        delivery_date = delivery_by_name.get(r['name'])
        if not delivery_date:
            r['from_date'] = None
            continue

        mother_track = _pnc_track_from_date(mother_by_parent.get(r['name'], []), delivery_date)
        baby_track = _pnc_track_from_date(baby_by_parent.get(r['name'], []), delivery_date)

        candidates = [c for c in (mother_track, baby_track) if c[1]]
        if not candidates:
            r['from_date'] = None
            continue

        # An open urgent row on either track always outranks an ordinary due
        # date on the other - see PNC.set_next_pnc_visit_date for the same
        # rule on the form itself.
        urgent_candidates = [c for c in candidates if c[2]]
        winner_start, _, _ = min(urgent_candidates or candidates, key=lambda c: c[1])
        r['from_date'] = str(winner_start)

    return records


def _enrich_anc_records_live(records):
    """From-date / Alert-date / High-Risk for ANC records, computed live from
    LMP date + the Visit Schedule Master + the Nurse follow-up rows only
    - reusing the exact same calculation the ANC Follow-up form itself runs
    (chw.mch.doctype.anc_follow_up.anc_follow_up.ANCFollowup), instead of
    reading fields that were pre-calculated and stored on save. Volunteer and
    Doctor are open-ended manual logs with no schedule and no Work Order
    List connection, so their rows never factor in here. Batches its reads
    into a fixed number of queries regardless of how many records are passed
    in, rather than querying per patient. Mutates and returns the same list;
    non-ANC records pass through untouched."""
    anc_records = [r for r in records if r.get('doctype') == 'ANC Follow-up']
    if not anc_records:
        return records

    from chw.mch.doctype.anc_follow_up.anc_follow_up import ANCFollowup

    pregnant_ids = list({r.get('pregnant_id') for r in anc_records if r.get('pregnant_id')})
    pregnancies = frappe.get_all(
        'Pregnancy Registration',
        filters=[['name', 'in', pregnant_ids]],
        fields=['name', 'lmp_date', 'high_risk'],
    ) if pregnant_ids else []
    pregnancy_by_id = {p.name: p for p in pregnancies}

    anc_names = [r['name'] for r in anc_records]
    followup_rows = frappe.get_all(
        'ANC Followup Nurse',
        filters=[['parent', 'in', anc_names]],
        fields=['parent', 'status', 'urgent_followup', 'date', 'idx', 'patient_condition'],
        order_by='parent asc, idx asc',
    ) if anc_names else []
    rows_by_parent = {}
    for row in followup_rows:
        rows_by_parent.setdefault(row.parent, []).append(row)

    for r in anc_records:
        pregnancy = pregnancy_by_id.get(r.get('pregnant_id'))
        if not pregnancy or not pregnancy.lmp_date:
            r['from_date'] = None
            r['alert_date'] = None
            r['high_risk'] = None
            continue

        # high_risk (from Pregnancy Registration, sticky) still drives the
        # window/quota policy and the on-form Risk Alert below - unchanged.
        # The badge shown in the Work Order List is a separate, live signal:
        # the most recently COMPLETED Nurse followup row's own condition -
        # never a stored flag that can go stale once that visit's risk is
        # resolved.
        high_risk = pregnancy.high_risk or 'No'
        rows = rows_by_parent.get(r['name'], [])
        completed_rows = [row for row in rows if row.status == 'Completed']
        if completed_rows:
            latest_completed = max(completed_rows, key=lambda row: getdate(row.date))
            r['high_risk'] = 'Yes' if latest_completed.patient_condition == 'Risk' else 'No'
        else:
            r['high_risk'] = 'No'

        # An open Urgent row always wins first, exactly like the form.
        urgent_rows = [(i, row) for i, row in enumerate(rows) if row.urgent_followup and row.status != 'Completed']
        if urgent_rows:
            i, earliest = min(urgent_rows, key=lambda pair: getdate(pair[1].date))
            trigger_row = rows[i - 1] if i > 0 else None
            trigger_date = getdate(trigger_row.date) if trigger_row else getdate(earliest.date)
            r['from_date'] = str(trigger_date)
            r['alert_date'] = None
            continue

        window_days, alert_within_days, _ = ANCFollowup.get_window_policy(high_risk)
        completed_count = len(completed_rows)
        starting_window = ANCFollowup.get_window_index(r.get('creation') or getdate(), pregnancy.lmp_date, window_days)
        current_window = ANCFollowup.get_current_window(starting_window, completed_count)
        window_start = add_days(getdate(pregnancy.lmp_date), (current_window - 1) * window_days)
        r['from_date'] = str(window_start)
        r['alert_date'] = str(add_days(window_start, alert_within_days)) if high_risk == 'Yes' else None

    return records


def _enrich_postpartum_records_live(records):
    """From-date AND High-Risk for Postpartum records, computed live from
    the Visit Schedule Master's Postpartum rows + the record's
    own followup rows - mirroring PostpartumRegandFollowup's own
    set_next_visit_date/currently_high_risk exactly (an open Urgent row
    wins first for from_date, otherwise the normal schedule lookup; High
    Risk reflects the most recently COMPLETED row's Mother's/Baby's
    Condition, not a stored flag). alert_date stays read from the real
    stored postpartum_risk_alert field elsewhere - unaffected by this.
    Mutates and returns the same list; non-Postpartum records pass
    through untouched."""
    postpartum_records = [r for r in records if r.get('doctype') == 'Postpartum Reg and Followup']
    if not postpartum_records:
        return records

    from chw.mch.doctype.postpartum_reg_and_followup.postpartum_reg_and_followup import PostpartumRegandFollowup

    names = [r['name'] for r in postpartum_records]
    deliveries = frappe.get_all(
        'Postpartum Reg and Followup', filters=[['name', 'in', names]], fields=['name', 'delivery_date']
    )
    delivery_by_name = {d.name: d.delivery_date for d in deliveries}

    followup_rows = frappe.get_all(
        'Postpartum Followup',
        filters=[['parent', 'in', names]],
        fields=['parent', 'status', 'urgent_followup', 'date_of_visit', 'idx', 'mother_condition', 'baby_condition'],
        order_by='parent asc, idx asc',
    ) if names else []
    rows_by_parent = {}
    for row in followup_rows:
        rows_by_parent.setdefault(row.parent, []).append(row)

    for r in postpartum_records:
        rows = rows_by_parent.get(r['name'], [])
        completed_rows = [row for row in rows if row.status == 'Completed']
        if completed_rows:
            latest_completed = max(completed_rows, key=lambda row: getdate(row.date_of_visit))
            is_risk = latest_completed.mother_condition == 'Risk' or latest_completed.baby_condition == 'Risk'
            r['high_risk'] = 'Yes' if is_risk else 'No'
        else:
            r['high_risk'] = 'No'

        delivery_date = delivery_by_name.get(r['name'])
        if not delivery_date:
            r['from_date'] = None
            continue

        # An open Urgent row always wins first, exactly like the form.
        urgent_rows = [(i, row) for i, row in enumerate(rows) if row.urgent_followup and row.status != 'Completed']
        if urgent_rows:
            i, earliest = min(urgent_rows, key=lambda pair: getdate(pair[1].date_of_visit))
            trigger_row = rows[i - 1] if i > 0 else None
            trigger_date = getdate(trigger_row.date_of_visit) if trigger_row else getdate(earliest.date_of_visit)
            r['from_date'] = str(trigger_date)
            continue

        completed_count = len([row for row in rows if row.status == 'Completed'])
        window = PostpartumRegandFollowup.get_visit_window(completed_count + 1)
        r['from_date'] = str(add_days(getdate(delivery_date), window.start_offset)) if window else None

    return records


def _enrich_child_6w_1y_records_live(records):
    """From-date AND High-Risk for Child 6w-1y records, computed live from
    the Visit Schedule Master's named Child 6w-1y rows + the
    record's own followup rows - mirroring
    Child6wto1YearRegandFollowup.set_next_visit_date/currently_high_risk
    exactly (an open Urgent row wins first, otherwise the schedule row
    matching however many visits are already Completed, anchored on the
    child's own Date of Birth; High Risk reflects the most recently
    COMPLETED row's Baby Condition, not a stored flag). alert_date stays
    read from the real stored child_risk_alert field elsewhere - unaffected
    by this. Mutates and returns the same list; non-Child-6w-1y records
    pass through untouched."""
    child_records = [r for r in records if r.get('doctype') == 'Child 6w to 1 Year Reg and Followup']
    if not child_records:
        return records

    from chw.mch.doctype.child_6w_to_1_year_reg_and_followup.child_6w_to_1_year_reg_and_followup import (
        Child6wto1YearRegandFollowup,
    )

    names = [r['name'] for r in child_records]
    regs = frappe.get_all(
        'Child 6w to 1 Year Reg and Followup', filters=[['name', 'in', names]], fields=['name', 'date_of_birth', 'delivery_date'],
    )
    # Date of Birth (from a linked Birth Registration) is preferred, but
    # Delivery Date - a plain manual field already on this form - works as
    # the schedule's anchor too whenever no Birth Registration is linked.
    birth_date_by_name = {d.name: (d.date_of_birth or d.delivery_date) for d in regs}

    followup_rows = frappe.get_all(
        'Child 6w to 1 Year Followup',
        filters=[['parent', 'in', names]],
        fields=['parent', 'status', 'urgent_followup', 'date_of_visit', 'idx', 'baby_condition'],
        order_by='parent asc, idx asc',
    ) if names else []
    rows_by_parent = {}
    for row in followup_rows:
        rows_by_parent.setdefault(row.parent, []).append(row)

    for r in child_records:
        rows = rows_by_parent.get(r['name'], [])
        completed_rows = [row for row in rows if row.status == 'Completed']
        if completed_rows:
            latest_completed = max(completed_rows, key=lambda row: getdate(row.date_of_visit))
            r['high_risk'] = 'Yes' if latest_completed.baby_condition == 'Risk' else 'No'
        else:
            r['high_risk'] = 'No'

        birth_date = birth_date_by_name.get(r['name'])
        if not birth_date:
            r['from_date'] = None
            continue

        # An open Urgent row always wins first, exactly like the form.
        urgent_rows = [(i, row) for i, row in enumerate(rows) if row.urgent_followup and row.status != 'Completed']
        if urgent_rows:
            i, earliest = min(urgent_rows, key=lambda pair: getdate(pair[1].date_of_visit))
            trigger_row = rows[i - 1] if i > 0 else None
            trigger_date = getdate(trigger_row.date_of_visit) if trigger_row else getdate(earliest.date_of_visit)
            r['from_date'] = str(trigger_date)
            continue

        completed_count = len(completed_rows)
        window = Child6wto1YearRegandFollowup.get_visit_window(completed_count + 1)
        r['from_date'] = str(add_days(getdate(birth_date), window.start_offset)) if window else None

    return records


def _work_order_completed_count(wtype, village, health_worker, from_date, to_date):
    """How many followup visits (child-table rows, across all this type's
    parent records) were actually logged in [from_date, to_date] - i.e. work
    the CHW has already done, not what's still due. Palliative Care has no
    followup table wired up for this (has_date=False), so it's never called
    for that type."""
    if not wtype['followup_doctype']:
        return 0

    parent_names = _work_order_matching_parent_names(wtype, village, health_worker)
    if parent_names is not None and not parent_names:
        return 0

    filters = [[wtype['followup_date_field'], 'between', [from_date, to_date]]]
    if parent_names is not None:
        filters.append(['parent', 'in', parent_names])

    try:
        return frappe.db.count(wtype['followup_doctype'], filters)
    except Exception:
        frappe.log_error(f"Error counting completed {wtype['followup_doctype']} for chw-work-order-list")
        return 0


def _work_order_high_risk_records(wtype, village, health_worker):
    """Every currently High Risk patient of this type, regardless of when her
    next visit is due - types with neither high_risk_field nor
    live_risk_enrich (most of them, today only ANC has either) never
    contribute any rows here."""
    if not wtype['high_risk_field'] and not wtype.get('live_risk_enrich'):
        return []

    base = _work_order_base_filters(wtype, village, health_worker)
    if wtype.get('active_only_filter'):
        base = base + [wtype['active_only_filter']]
    fields = ['name', wtype['patient_field']]
    if wtype['patient_fallback_field']:
        fields.append(wtype['patient_fallback_field'])
    if wtype['has_village']:
        fields.append('village')
    if wtype['has_date']:
        fields.append(wtype['date_field'])
    if wtype['from_date_field']:
        fields.append(wtype['from_date_field'])
    if wtype['high_risk_field']:
        fields.append(wtype['high_risk_field'])
    if wtype['alert_field']:
        fields.append(wtype['alert_field'])

    if wtype.get('live_risk_enrich'):
        fields.append('creation')
        # No stored high_risk field to filter by directly - fetch every
        # matching-base record first, then narrow to whichever ones are
        # currently Risk per their own latest completed followup row.
        resolver = LIVE_HIGH_RISK_RESOLVERS.get(wtype['key'])
        all_names = frappe.get_all(wtype['doctype'], filters=base, pluck='name')
        if not all_names or not resolver:
            return []
        risk_names = resolver(all_names)
        if not risk_names:
            return []
        risk_filter = [['name', 'in', risk_names]]
    else:
        risk_filter = [[wtype['high_risk_field'], '=', 'Yes']]

    try:
        rows = frappe.get_list(
            wtype['doctype'],
            filters=base + risk_filter,
            fields=fields,
            limit_page_length=200,
        )
    except Exception:
        frappe.log_error(f"Error fetching high risk {wtype['doctype']} for chw-work-order-list")
        return []

    records = []
    for r in rows:
        records.append({
            'doctype': wtype['doctype'],
            'name': r.name,
            'pregnant_id': r.get('pregnant_id'),
            'creation': r.get('creation'),
            'visit_type': wtype['label'],
            'patient': _work_order_patient_name(r, wtype),
            'village': r.get('village') if wtype['has_village'] else None,
            'due_date': str(r.get(wtype['date_field']) or '') if wtype['has_date'] else '',
            'from_date': str(r.get(wtype['from_date_field']) or '') if wtype['from_date_field'] else None,
            'high_risk': r.get(wtype['high_risk_field']) if wtype['high_risk_field'] else None,
            'alert_date': str(r.get(wtype['alert_field']) or '') if wtype['alert_field'] else None,
            'status': 'High Risk',
        })

    if wtype.get('live_risk_enrich'):
        records = _enrich_anc_records_live(records)
    if wtype['key'] == 'pnc':
        records = _enrich_pnc_records_live(records)
    if wtype['key'] == 'postpartum':
        records = _enrich_postpartum_records_live(records)
    if wtype['key'] == 'child_6w_1y':
        records = _enrich_child_6w_1y_records_live(records)
    return records


def _work_order_completed_records(wtype, village, health_worker, from_date, to_date):
    if not wtype['followup_doctype']:
        return []

    parent_names = _work_order_matching_parent_names(wtype, village, health_worker)
    if parent_names is not None and not parent_names:
        return []

    filters = [[wtype['followup_date_field'], 'between', [from_date, to_date]]]
    if parent_names is not None:
        filters.append(['parent', 'in', parent_names])

    try:
        rows = frappe.get_all(
            wtype['followup_doctype'],
            filters=filters,
            fields=['parent', wtype['followup_date_field']],
            limit_page_length=200,
        )
    except Exception:
        frappe.log_error(f"Error fetching completed {wtype['followup_doctype']} for chw-work-order-list")
        return []
    if not rows:
        return []

    parents = frappe.get_all(
        wtype['doctype'],
        filters=[['name', 'in', list({r.parent for r in rows})]],
        fields=['name', wtype['patient_field']] + (
            [wtype['patient_fallback_field']] if wtype['patient_fallback_field'] else []
        ) + (['village'] if wtype['has_village'] else []) + (
            [wtype['high_risk_field']] if wtype['high_risk_field'] else []
        ),
    )
    parents_by_name = {p.name: p for p in parents}

    # A completed visit has no window to show (no from_date/alert_date), but
    # High Risk is still live-looked-up so the badge stays correct here too -
    # same "latest completed row's condition" rule as everywhere else.
    live_risk_names = set()
    if wtype.get('live_risk_enrich'):
        resolver = LIVE_HIGH_RISK_RESOLVERS.get(wtype['key'])
        if resolver:
            live_risk_names = set(resolver(list(parents_by_name.keys())))

    records = []
    for r in rows:
        parent = parents_by_name.get(r.parent)
        if not parent:
            continue
        high_risk = (
            ('Yes' if parent.name in live_risk_names else 'No')
            if wtype.get('live_risk_enrich')
            else (parent.get(wtype['high_risk_field']) if wtype['high_risk_field'] else None)
        )
        records.append({
            'doctype': wtype['doctype'],
            'name': parent.name,
            'visit_type': wtype['label'],
            'patient': _work_order_patient_name(parent, wtype),
            'village': parent.get('village') if wtype['has_village'] else None,
            'due_date': str(r.get(wtype['followup_date_field']) or ''),
            'from_date': None,
            'high_risk': high_risk,
            'alert_date': None,
            'status': 'Completed',
        })
    return records


def _require_my_work():
    """The My Work endpoints answer only to users whose programme has My Work on."""
    if not my_work_enabled():
        frappe.throw(_('My Work is switched off for your programme.'), frappe.PermissionError)


def _work_order_types(visit_type=None):
    """The visit lists the user may see: only those of programmes with My Work on."""
    allowed = my_work_work_order_keys()
    return [t for t in CHW_WORK_ORDER_TYPES if t['key'] in allowed and (not visit_type or visit_type == t['label'])]


@frappe.whitelist()
def get_chw_work_order_summary(village=None, health_worker=None, visit_type=None):
    """This Week / Today (subset of This Week) / Upcoming (this month) /
    Overdue / Completed (followups actually logged this week) counts, plus a
    per-type breakdown, across the 5 CHW_WORK_ORDER_TYPES - always relative
    to the real current date, not a navigable date range."""
    _require_my_work()
    if frappe.session.user == 'Guest':
        frappe.throw(_('Not permitted'), frappe.PermissionError)

    village, health_worker = _work_order_scope(village, health_worker)
    empty = {'health_worker_linked': False, 'this_week': 0, 'today': 0, 'upcoming': 0, 'overdue': 0, 'completed': 0, 'high_risk': 0, 'by_type': []}
    if not is_privileged_user() and not health_worker:
        return empty

    today = getdate(frappe.utils.nowdate())
    week_start, week_end = get_week_bounds(today)
    # Rolling 30 days from today, not "rest of this calendar month" - a visit
    # due just after month-end (e.g. 2 days into next month) is still only a
    # couple of days away and belongs in Upcoming, not stuck in a gap between
    # this month's Upcoming and next week's This Week.
    month_start, month_end = today, add_days(today, 30)
    types = _work_order_types(visit_type)

    by_type = []
    totals = {'this_week': 0, 'today': 0, 'upcoming': 0, 'overdue': 0, 'completed': 0, 'high_risk': 0}

    for wtype in types:
        row = {'key': wtype['key'], 'label': wtype['label'], 'this_week': 0, 'today': 0, 'upcoming': 0, 'overdue': 0, 'completed': 0, 'high_risk': 0}
        base = _work_order_base_filters(wtype, village, health_worker)

        if wtype['has_date']:
            try:
                row['this_week'] = frappe.db.count(wtype['doctype'], base + [[wtype['date_field'], 'between', [week_start, week_end]]])
                row['today'] = frappe.db.count(wtype['doctype'], base + [[wtype['date_field'], '=', today]])
                row['upcoming'] = frappe.db.count(wtype['doctype'], base + [[wtype['date_field'], 'between', [month_start, month_end]]])
                row['overdue'] = frappe.db.count(
                    wtype['doctype'], base + [[wtype['date_field'], 'is', 'set'], [wtype['date_field'], '<', today]]
                )
            except Exception:
                frappe.log_error(f"Error counting {wtype['doctype']} for chw-work-order-list")

        row['completed'] = _work_order_completed_count(wtype, village, health_worker, week_start, week_end)

        # Every currently High Risk patient, regardless of when her next
        # visit is due - a separate view from the date-based buckets above,
        # not a subset of any of them.
        if wtype['high_risk_field']:
            try:
                row['high_risk'] = frappe.db.count(wtype['doctype'], base + [[wtype['high_risk_field'], '=', 'Yes']])
            except Exception:
                frappe.log_error(f"Error counting high risk {wtype['doctype']} for chw-work-order-list")
        elif wtype.get('live_risk_enrich'):
            # No stored high_risk field - count whichever matching records
            # are currently Risk per their own latest completed followup row.
            resolver = LIVE_HIGH_RISK_RESOLVERS.get(wtype['key'])
            if resolver:
                try:
                    high_risk_base = base + [wtype['active_only_filter']] if wtype.get('active_only_filter') else base
                    all_names = frappe.get_all(wtype['doctype'], filters=high_risk_base, pluck='name')
                    row['high_risk'] = len(resolver(all_names))
                except Exception:
                    frappe.log_error(f"Error counting high risk {wtype['doctype']} for chw-work-order-list")

        by_type.append(row)
        for k in totals:
            totals[k] += row[k]

    return {'health_worker_linked': True, **totals, 'by_type': by_type}


@frappe.whitelist()
def chw_work_order_drilldown(status='all', village=None, health_worker=None, visit_type=None, page_length=None, start=0):
    """Underlying records behind get_chw_work_order_summary's counts.
    status is one of 'this_week', 'today', 'upcoming', 'overdue',
    'completed', 'high_risk', 'all' ('all' excludes 'completed' and
    'high_risk' - both are a different kind of view (already-done work, and
    a risk-status view unrelated to due dates) and would double up with the
    others when mixed into one undifferentiated list). start/page_length are
    the drilldown popup's own Next/Previous pagination - records (soonest-due
    first) are sliced to [start : start + page_length], left uncapped (every
    matching record) if page_length isn't passed."""
    _require_my_work()
    if frappe.session.user == 'Guest':
        frappe.throw(_('Not permitted'), frappe.PermissionError)

    village, health_worker = _work_order_scope(village, health_worker)
    if not is_privileged_user() and not health_worker:
        return {'records': []}

    today = getdate(frappe.utils.nowdate())
    week_start, week_end = get_week_bounds(today)
    # Rolling 30 days from today - see get_chw_work_order_summary for why.
    month_start, month_end = today, add_days(today, 30)
    types = _work_order_types(visit_type)

    buckets = [
        ('this_week', [['between', [week_start, week_end]]], 'This Week'),
        ('today', [['=', today]], 'Today'),
        ('upcoming', [['between', [month_start, month_end]]], 'Upcoming'),
        ('overdue', [['is', 'set'], ['<', today]], 'Overdue'),
    ]
    # 'all' = everything still pending, with no duplicate rows. This Week
    # already contains Today (a subset) and overlaps Upcoming (a superset of
    # This Week), so 'all' only ever pulls This Week + Overdue - the same
    # two buckets the summary's own 'all' total is built from - rather than
    # looping every bucket and showing the same patient two or three times.
    # A record due earlier this week but still not done satisfies BOTH of
    # those two buckets at once (e.g. due Monday, today is Wednesday) - kept
    # in a dict keyed by (doctype, name) for the 'all' case specifically, so
    # the second match (Overdue, processed after This Week below) overwrites
    # the first rather than appending a second row for the same patient.
    all_bucket_keys = {'this_week', 'overdue'}
    records_by_key = {}
    records = []
    for wtype in types:
        if status == 'completed':
            records.extend(_work_order_completed_records(wtype, village, health_worker, week_start, week_end))
            continue
        if status == 'high_risk':
            records.extend(_work_order_high_risk_records(wtype, village, health_worker))
            continue
        if not wtype['has_date']:
            continue

        base = _work_order_base_filters(wtype, village, health_worker)
        fields = ['name', wtype['patient_field'], wtype['date_field']]
        if wtype['patient_fallback_field']:
            fields.append(wtype['patient_fallback_field'])
        if wtype['has_village']:
            fields.append('village')
        if wtype['from_date_field']:
            fields.append(wtype['from_date_field'])
        if wtype['high_risk_field']:
            fields.append(wtype['high_risk_field'])
        if wtype['alert_field']:
            fields.append(wtype['alert_field'])
        if wtype.get('live_risk_enrich'):
            fields.append('creation')

        try:
            for bucket_key, conditions, status_label in buckets:
                if status == 'all':
                    if bucket_key not in all_bucket_keys:
                        continue
                elif status != bucket_key:
                    continue
                date_conditions = [[wtype['date_field'], op, val] for op, val in conditions]
                rows = frappe.get_list(
                    wtype['doctype'],
                    filters=base + date_conditions,
                    fields=fields,
                    limit_page_length=200,
                )
                for r in rows:
                    entry = {
                        'doctype': wtype['doctype'],
                        'name': r.name,
                        'pregnant_id': r.get('pregnant_id'),
                        'creation': r.get('creation'),
                        'visit_type': wtype['label'],
                        'patient': _work_order_patient_name(r, wtype),
                        'village': r.get('village'),
                        'due_date': str(r.get(wtype['date_field']) or ''),
                        'from_date': str(r.get(wtype['from_date_field']) or '') if wtype['from_date_field'] else None,
                        'high_risk': r.get(wtype['high_risk_field']) if wtype['high_risk_field'] else None,
                        'alert_date': str(r.get(wtype['alert_field']) or '') if wtype['alert_field'] else None,
                        'status': status_label,
                    }
                    if status == 'all':
                        records_by_key[(wtype['doctype'], r.name)] = entry
                    else:
                        records.append(entry)
        except Exception:
            frappe.log_error(f"Error fetching {wtype['doctype']} for chw-work-order-list")
            continue

    if status == 'all':
        records = list(records_by_key.values())

    records = _enrich_anc_records_live(records)
    records = _enrich_pnc_records_live(records)
    records = _enrich_postpartum_records_live(records)
    records = _enrich_child_6w_1y_records_live(records)
    records.sort(key=lambda r: r['due_date'])

    total_count = len(records)
    start = cint(start)
    if page_length:
        records = records[start:start + cint(page_length)]
    elif start:
        records = records[start:]

    return {'records': records, 'total_count': total_count}


@frappe.whitelist()
def chw_work_order_drilldown_excel(status='all', village=None, health_worker=None, visit_type=None, page_length=None, start=0, risk=None):
    """Same records as chw_work_order_drilldown, as a downloadable Excel file -
    capped to the same start/page_length (the drilldown popup's own
    Next/Previous pagination) and narrowed by the same Risk filter, so the
    export always matches exactly what's currently on screen - nothing more,
    nothing less - at the moment the user clicks Download."""
    _require_my_work()
    from frappe.utils.xlsxutils import make_xlsx

    data = chw_work_order_drilldown(status, village, health_worker, visit_type, page_length, start)
    records = data.get('records', [])
    if risk == 'high_risk':
        records = [r for r in records if r.get('high_risk') == 'Yes']
    elif risk == 'normal':
        records = [r for r in records if r.get('high_risk') != 'Yes']

    columns = ["Visit Type", "Patient", "High Risk", "Village", "From Date", "Due Date", "Alert By", "Status"]
    rows = [columns]
    for r in records:
        rows.append([
            r.get('visit_type', ''),
            r.get('patient', ''),
            r.get('high_risk') or '',
            r.get('village', ''),
            r.get('from_date') or '',
            r.get('due_date', ''),
            r.get('alert_date') or '',
            r.get('status', ''),
        ])

    xlsx_file = make_xlsx(rows, "CHW My Work")

    frappe.response['filename'] = "my-work.xlsx"
    frappe.response['filecontent'] = xlsx_file.getvalue()
    frappe.response['type'] = 'binary'