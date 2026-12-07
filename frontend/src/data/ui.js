// Shared look for every page - one place that decides what a card, a
// filter bar, a button or a table looks like, so pages can't drift apart.
//
// Colour rules (brand colours sampled from the logo, see tailwind.config.js):
//   navy   - ink: headings, numbers, selected/active states (and, via the
//            frappe-ui token override in index.css, its solid buttons).
//   forest - actions the user takes: + New, Refresh, Excel, links, and
//            the form icon tiles.
//   green / amber / red / blue - meaning only (status, risk), never
//            decoration. See TONE below.
// Full class strings throughout, so Tailwind's content scan picks them up.

export const PAGE = 'w-full space-y-5'
// Data-heavy pages (the list view) use the whole width of the screen, so
// wide tables show more columns instead of scrolling sideways.
export const PAGE_FULL = 'w-full space-y-5'

export const CARD =
  'rounded-xl bg-white shadow-sm ring-1 ring-gray-200 dark:bg-gray-900 dark:ring-gray-800'

// A whole-card click target (Home forms, Overview programs, Work Orders
// statuses). Two per row even on a phone, with a smaller min height there,
// so a long list doesn't become one endless column.
// Shape and behaviour only - colour comes from one STAT_TONES entry (see
// ICON_TILE_BASE for why the two are kept apart).
const STAT_CARD_BASE =
  'group relative flex min-h-[8.5rem] flex-col justify-between gap-3 rounded-xl p-4 text-left ring-1 transition hover:-translate-y-0.5 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-forest-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-forest-400 sm:min-h-[10rem] sm:p-5'

// White card with a thin, even border all round in its colour; on hover
// the card is tinted and the border turns thicker and stronger. The card's
// number takes the same colour (statCountTone). navy / forest are the
// brand pair (alternated on Home and Overview); the rest are meaning
// colours for the Work Orders status cards. (A thick top-only border bent
// into a crescent at the rounded corners, so the colour is on the ring.)
// No drop shadow: it drew a grey edge under the coloured ring, so the
// border read as two colours.
const STAT_TONES = {
  white: 'bg-white ring-gray-200 hover:ring-forest-300 dark:bg-gray-900 dark:ring-gray-800 dark:hover:ring-forest-700',
  navy: 'bg-white ring-navy-300 hover:bg-navy-50 hover:ring-2 hover:ring-navy-600 dark:bg-gray-900 dark:ring-navy-600 dark:hover:bg-navy-900/40 dark:hover:ring-navy-300',
  forest: 'bg-white ring-forest-300 hover:bg-forest-50 hover:ring-2 hover:ring-forest-600 dark:bg-gray-900 dark:ring-forest-600 dark:hover:bg-forest-900/40 dark:hover:ring-forest-300',
  blue: 'bg-white ring-blue-300 hover:bg-blue-50 hover:ring-2 hover:ring-blue-600 dark:bg-gray-900 dark:ring-blue-700 dark:hover:bg-blue-900/30 dark:hover:ring-blue-300',
  amber: 'bg-white ring-amber-300 hover:bg-amber-50 hover:ring-2 hover:ring-amber-600 dark:bg-gray-900 dark:ring-amber-700 dark:hover:bg-amber-900/30 dark:hover:ring-amber-300',
  red: 'bg-white ring-red-300 hover:bg-red-50 hover:ring-2 hover:ring-red-600 dark:bg-gray-900 dark:ring-red-700 dark:hover:bg-red-900/30 dark:hover:ring-red-300',
  green: 'bg-white ring-green-300 hover:bg-green-50 hover:ring-2 hover:ring-green-600 dark:bg-gray-900 dark:ring-green-700 dark:hover:bg-green-900/30 dark:hover:ring-green-300',
}

const STAT_COUNT_TONES = {
  navy: 'text-navy-700 dark:text-navy-200',
  forest: 'text-forest-700 dark:text-forest-300',
  blue: 'text-blue-600 dark:text-blue-300',
  amber: 'text-amber-600 dark:text-amber-300',
  red: 'text-red-600 dark:text-red-300',
  green: 'text-green-700 dark:text-green-300',
}

// Plain white card - loading placeholders.
export const STAT_CARD = `${STAT_CARD_BASE} ${STAT_TONES.white}`

// One colour for every card (Home forms, Overview programs) - they used to
// alternate navy / forest, which read as two border colours side by side.
const CARD_TONE = 'forest'
const toneAt = () => CARD_TONE

// A card in a named tone (Work Orders statuses: 'blue', 'red', ...).
export function statCardTone(tone) {
  return `${STAT_CARD_BASE} ${STAT_TONES[tone] || STAT_TONES.white}`
}

// The card colour for a card at `index` (Home forms, Overview programs).
export function statCardAt(index) {
  return statCardTone(toneAt(index))
}

// The card's number in its card's colour.
export function statCountTone(tone) {
  return `${STAT_COUNT_BASE} ${STAT_COUNT_TONES[tone] || STAT_COUNT_TONES.navy}`
}

export function statCountAt(index) {
  return statCountTone(toneAt(index))
}

// Record page section heading bars, alternating forest / navy by position.
const SECTION_HEAD_TONES = [
  { bar: 'border-b border-forest-100 bg-forest-50/80 dark:border-forest-900 dark:bg-forest-900/25', stripe: 'bg-forest-600', text: 'text-forest-800 dark:text-forest-200' },
  { bar: 'border-b border-navy-100 bg-navy-50/80 dark:border-navy-900 dark:bg-navy-900/30', stripe: 'bg-navy-600', text: 'text-navy-800 dark:text-navy-200' },
]

export function sectionHeadAt(index) {
  return SECTION_HEAD_TONES[index % SECTION_HEAD_TONES.length]
}

export const STAT_GRID = 'grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-3 2xl:grid-cols-4'
export const STAT_GRID_4 = 'grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4'

export const STAT_LABEL = 'line-clamp-2 text-[13px] font-medium leading-snug text-gray-600 dark:text-gray-300 sm:text-sm'
const STAT_COUNT_BASE = 'block text-[1.625rem] font-bold leading-none tabular-nums sm:text-[2rem]'
export const STAT_COUNT = `${STAT_COUNT_BASE} text-navy-900 dark:text-gray-100`
export const STAT_CTA = 'inline-flex items-center gap-1 text-[13px] font-semibold text-forest-700 dark:text-forest-300 sm:text-sm'

// Shape only - pair it with exactly one colour set (ICON_TILE's brand
// tint, or a TONE). Two colour sets on one element clash unpredictably:
// which wins depends on CSS order, not class order.
export const ICON_TILE_BASE =
  'flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg ring-1 sm:h-10 sm:w-10'
export const ICON_TILE = `${ICON_TILE_BASE} bg-forest-50 text-forest-700 ring-forest-100 dark:bg-forest-900/40 dark:text-forest-200 dark:ring-forest-800`

// Home's own section headings: bigger and darker than the shared label, on a pill.
export const HOME_SECTION_LABEL =
  'inline-flex items-center whitespace-nowrap rounded-full bg-navy-50 px-3 py-1 text-xs font-bold uppercase tracking-wider text-navy-800 ring-1 ring-navy-100 dark:bg-navy-900/40 dark:text-navy-100 dark:ring-navy-800'

export const SECTION_LABEL = 'text-[11px] font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400'

export const FILTER_BAR = `${CARD} flex flex-wrap items-end gap-3 p-3 sm:p-4`
export const FILTER_FIELD = 'w-full min-[480px]:w-48'
export const FILTER_LABEL = 'mb-1.5 block text-xs font-medium text-gray-600 dark:text-gray-400'

const FOCUS = 'focus:outline-none focus-visible:ring-2 focus-visible:ring-forest-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-gray-900'

export const BTN_PRIMARY = `inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-forest-700 px-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-forest-800 disabled:cursor-not-allowed disabled:opacity-60 dark:bg-forest-600 dark:hover:bg-forest-500 ${FOCUS}`
// The main action on the cancer worklists (Start registration / screening /
// evaluation) in the cancer theme.
export const BTN_CANCER = `inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-orchid-600 px-3.5 text-sm font-semibold text-white shadow-sm shadow-orchid-600/30 transition hover:bg-orchid-700 disabled:cursor-not-allowed disabled:opacity-60 dark:bg-orchid-600 dark:hover:bg-orchid-500 ${FOCUS}`
export const BTN_SECONDARY = `inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-white px-3.5 text-sm font-medium text-gray-700 shadow-sm ring-1 ring-gray-200 transition hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-gray-900 dark:text-gray-200 dark:ring-gray-700 dark:hover:bg-gray-800 ${FOCUS}`
// The square "+ New" on cards - above the card's stretched link (z-10).
// Toolbar buttons (list Refresh / Export / Filter / Sort / Columns, form
// "More actions"): a light green fill so they read as buttons, not text.
export const BTN_TOOLBAR = `inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-forest-50 px-3.5 text-sm font-semibold text-forest-800 ring-1 ring-forest-200 transition hover:bg-forest-100 hover:ring-forest-300 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-forest-900/40 dark:text-forest-200 dark:ring-forest-800 dark:hover:bg-forest-900/70 ${FOCUS}`

// Per-row actions at the end of a list row: view (read-only record page)
// and edit (the form).
const ROW_ACTION_BASE = `inline-flex h-8 w-8 items-center justify-center rounded-lg ring-1 transition ${FOCUS}`
export const ROW_ACTION_VIEW = `${ROW_ACTION_BASE} bg-navy-50 text-navy-700 ring-navy-100 hover:bg-navy-100 hover:ring-navy-200 dark:bg-navy-900/40 dark:text-navy-200 dark:ring-navy-800 dark:hover:bg-navy-900/70`
export const ROW_ACTION_EDIT = `${ROW_ACTION_BASE} bg-forest-50 text-forest-700 ring-forest-100 hover:bg-forest-100 hover:ring-forest-200 dark:bg-forest-900/40 dark:text-forest-200 dark:ring-forest-800 dark:hover:bg-forest-900/70`

// Form sections: a card with a thin plain border and a tinted title bar.
export const FORM_SECTION = 'overflow-hidden rounded-xl bg-white ring-1 ring-gray-200 dark:bg-gray-900 dark:ring-gray-800'
// Section title bars alternate green / blue (by position), each with an
// icon tile picked from the title (iconForSection) in the same colour.
const FORM_SECTION_HEAD_BASE = 'flex w-full items-center gap-3 border-b px-4 py-3 text-left sm:px-6'
const FORM_SECTION_TONES = {
  forest: {
    head: 'border-forest-100 bg-forest-50/80 dark:border-forest-900 dark:bg-forest-900/30',
    icon: 'bg-forest-700 text-white dark:bg-forest-600',
    title: 'text-forest-900 dark:text-forest-100',
    chevron: 'text-forest-700 dark:text-forest-300',
  },
  navy: {
    head: 'border-navy-100 bg-navy-50/80 dark:border-navy-900 dark:bg-navy-900/30',
    icon: 'bg-navy-700 text-white dark:bg-navy-600',
    title: 'text-navy-900 dark:text-navy-100',
    chevron: 'text-navy-700 dark:text-navy-300',
  },
}
const formSectionTone = (index) => FORM_SECTION_TONES[index % 2 === 0 ? 'forest' : 'navy']
export function formSectionHeadAt(index) {
  return `${FORM_SECTION_HEAD_BASE} ${formSectionTone(index).head}`
}
export function formSectionIconAt(index) {
  return `flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-lg ${formSectionTone(index).icon}`
}
export function formSectionTitleAt(index) {
  return `text-sm font-semibold sm:text-[15px] ${formSectionTone(index).title}`
}
// A sub-section (one under a tab's first section): no bar - a bold
// coloured heading inside the card, above its questions.
export const FORM_SUBSECTION_HEAD = 'flex w-full items-center gap-2 px-4 pt-4 text-left sm:px-6 sm:pt-5'
export const FORM_SUBSECTION_TITLE = 'text-[15px] font-semibold text-forest-700 dark:text-forest-300 sm:text-[16px]'
export function formSectionChevronAt(index) {
  return `h-4 w-4 ${formSectionTone(index).chevron}`
}

export const BTN_ADD = `relative z-10 flex h-8 w-8 [@media(pointer:coarse)]:h-11 [@media(pointer:coarse)]:w-11 flex-shrink-0 items-center justify-center rounded-lg bg-forest-700 text-white shadow-sm transition hover:bg-forest-800 dark:bg-forest-600 dark:hover:bg-forest-500 ${FOCUS}`

export const TABLE_WRAP = 'overflow-auto rounded-xl ring-1 ring-gray-200 dark:ring-gray-800'
export const TABLE = 'w-full text-left text-sm'
export const THEAD = 'sticky top-0 z-10 bg-gray-50 text-[11px] font-semibold uppercase tracking-wider text-gray-500 dark:bg-gray-800 dark:text-gray-400'
export const TH = 'whitespace-nowrap px-4 py-3'
export const TBODY = 'divide-y divide-gray-100 bg-white dark:divide-gray-800 dark:bg-gray-900'
export const TR = 'cursor-pointer transition hover:bg-forest-100 focus:bg-forest-100 focus:outline-none dark:hover:bg-forest-900/40 dark:focus:bg-forest-900/40'
const TD_BASE = 'whitespace-nowrap px-4 py-3'
export const TD = `${TD_BASE} text-gray-700 dark:text-gray-300`
// The row's identifying column (ID / patient) - its own variant rather than
// TD plus overrides, since TD's text colour would clash with them.
export const TD_STRONG = `${TD_BASE} font-semibold text-navy-900 dark:text-gray-100`

// The full list view, Desk-style: flat (no card frame, just a line top and
// bottom), stretched edge to edge, with tighter cells - more of the
// record visible, none of the inset a framed card adds on both sides.
export const LIST_TABLE_WRAP = 'overflow-auto rounded-none bg-white shadow-sm ring-1 ring-gray-200 dark:bg-gray-900 dark:ring-gray-800'
export const LIST_TH = 'whitespace-nowrap px-3 py-2.5'
export const LIST_TD = 'whitespace-nowrap px-3 py-2.5 text-gray-700 dark:text-gray-300'
export const LIST_TD_STRONG = 'whitespace-nowrap px-3 py-2.5 font-semibold text-navy-900 dark:text-gray-100'

// The phone version of a table row: a stacked card with a light brand tint
// and a coloured stripe down its left edge, alternating navy / forest (the
// same pair as the Connections cards) so rows are easy to tell apart while
// scrolling. Shape and colour are kept apart - see ICON_TILE_BASE for why.
const MOBILE_ROW_BASE =
  'block w-full rounded-xl border-l-4 p-4 text-left shadow-sm ring-1 transition active:scale-[0.99] focus:outline-none focus-visible:ring-2 focus-visible:ring-forest-400'
const MOBILE_ROW_TONES = [
  'border-l-navy-600 bg-navy-50/70 ring-navy-100 dark:border-l-navy-400 dark:bg-navy-900/30 dark:ring-navy-800',
  'border-l-forest-600 bg-forest-50/70 ring-forest-100 dark:border-l-forest-400 dark:bg-forest-900/30 dark:ring-forest-800',
]

export function mobileRowClass(index) {
  return `${MOBILE_ROW_BASE} ${MOBILE_ROW_TONES[index % MOBILE_ROW_TONES.length]}`
}

export const EMPTY_STATE =
  'flex flex-col items-center gap-2 rounded-xl border border-dashed border-gray-300 bg-white py-12 text-center text-sm text-gray-500 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-400'

export const COUNT_BADGE =
  'rounded-full bg-navy-50 px-2 py-0.5 text-xs font-semibold tabular-nums text-navy-700 ring-1 ring-navy-100 dark:bg-navy-900/40 dark:text-navy-200 dark:ring-navy-800'

// Meaning colours, for status / risk pills and status icon tiles only.
export const TONE = {
  green: 'bg-green-50 text-green-700 ring-green-200 dark:bg-green-900/30 dark:text-green-300 dark:ring-green-900',
  amber: 'bg-amber-50 text-amber-800 ring-amber-200 dark:bg-amber-900/30 dark:text-amber-300 dark:ring-amber-900',
  red: 'bg-red-50 text-red-700 ring-red-200 dark:bg-red-900/30 dark:text-red-300 dark:ring-red-900',
  blue: 'bg-blue-50 text-blue-700 ring-blue-200 dark:bg-blue-900/30 dark:text-blue-300 dark:ring-blue-900',
  navy: 'bg-navy-50 text-navy-700 ring-navy-100 dark:bg-navy-900/40 dark:text-navy-200 dark:ring-navy-800',
  gray: 'bg-gray-50 text-gray-700 ring-gray-200 dark:bg-gray-800 dark:text-gray-300 dark:ring-gray-700',
}

export const PILL = 'inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1'
// Compact all-caps flag (e.g. HIGH RISK) beside a name.
export const FLAG = 'inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ring-1'

export const WARNING_BOX =
  'flex items-start gap-3 rounded-xl bg-amber-50 p-4 text-sm text-amber-900 shadow-sm ring-1 ring-amber-200 dark:bg-amber-900/20 dark:text-amber-200 dark:ring-amber-900'

// ---- Home page (pages/Home.vue, components/home/*) -----------------------

// Borderless cards that float on a soft shadow all round, a little stronger
// on hover. Dark mode keeps a hairline ring instead (shadows don't read
// on a dark canvas).
export const HOME_CARD =
  'rounded-2xl bg-white shadow-[0_1px_3px_rgba(16,24,40,0.06),0_10px_28px_-8px_rgba(16,24,40,0.16)] transition-shadow duration-200 hover:shadow-[0_2px_6px_rgba(16,24,40,0.08),0_16px_36px_-8px_rgba(16,24,40,0.22)] dark:bg-gray-900 dark:shadow-none dark:ring-1 dark:ring-gray-800'

// A form row inside a programme panel: a light tile, no outline. On hover
// it brightens to white with its programme's tint ring (tone.rowHover).
export const HOME_ROW =
  'relative flex min-h-[3.25rem] items-center gap-3 rounded-xl py-1.5 pl-2.5 pr-2 ring-1 transition duration-150 hover:bg-white hover:shadow-[0_4px_14px_-4px_rgba(16,24,40,0.18)] dark:hover:bg-gray-800'

export const HOME_COUNT_PILL =
  'inline-flex h-7 min-w-[2rem] items-center justify-center rounded-full bg-white px-2 text-sm font-bold tabular-nums text-gray-900 shadow-[0_1px_2px_rgba(16,24,40,0.10)] dark:bg-gray-900 dark:text-gray-100'

// One colour per programme, everywhere on its panel. Literal class strings
// so Tailwind keeps them. `other` is for forms an App Module Setting adds
// outside the five programmes.
export const PROGRAMME_TONES = {
  mch: {
    wash: 'bg-forest-50/60 dark:bg-transparent',
    soft: 'bg-forest-50 ring-forest-100 dark:bg-forest-900/20 dark:ring-forest-900/40',
    rowHover: 'hover:ring-forest-300 dark:hover:ring-forest-700',
    tile: 'bg-gradient-to-br from-forest-700 to-forest-500 shadow-lg shadow-forest-700/30',
    text: 'text-forest-700 dark:text-forest-300',
    tint: 'bg-forest-50 text-forest-700 dark:bg-forest-900/40 dark:text-forest-300',
    button: 'bg-forest-700 hover:bg-forest-800 dark:bg-forest-600 dark:hover:bg-forest-500',
    dot: 'bg-forest-700 dark:bg-forest-300',
  },
  palliative: {
    wash: 'bg-navy-50/60 dark:bg-transparent',
    soft: 'bg-navy-50 ring-navy-100 dark:bg-navy-900/20 dark:ring-navy-900/40',
    rowHover: 'hover:ring-navy-300 dark:hover:ring-navy-700',
    tile: 'bg-gradient-to-br from-navy-700 to-navy-500 shadow-lg shadow-navy-600/30',
    text: 'text-navy-600 dark:text-navy-200',
    tint: 'bg-navy-50 text-navy-600 dark:bg-navy-900/40 dark:text-navy-200',
    button: 'bg-navy-600 hover:bg-navy-700 dark:bg-navy-500 dark:hover:bg-navy-400',
    dot: 'bg-navy-600 dark:bg-navy-200',
  },
  cancer: {
    wash: 'bg-orchid-50/60 dark:bg-transparent',
    soft: 'bg-orchid-50 ring-orchid-100 dark:bg-orchid-900/20 dark:ring-orchid-900/40',
    rowHover: 'hover:ring-orchid-300 dark:hover:ring-orchid-700',
    tile: 'bg-gradient-to-br from-orchid-700 to-orchid-500 shadow-lg shadow-orchid-600/30',
    text: 'text-orchid-700 dark:text-orchid-200',
    tint: 'bg-orchid-50 text-orchid-700 dark:bg-orchid-900/40 dark:text-orchid-200',
    button: 'bg-orchid-600 hover:bg-orchid-700 dark:bg-orchid-600 dark:hover:bg-orchid-500',
    dot: 'bg-orchid-600 dark:bg-orchid-200',
  },
  ncd: {
    wash: 'bg-ochre-50/60 dark:bg-transparent',
    soft: 'bg-ochre-50 ring-ochre-100 dark:bg-ochre-900/20 dark:ring-ochre-900/40',
    rowHover: 'hover:ring-ochre-300 dark:hover:ring-ochre-700',
    tile: 'bg-ochre-600 shadow-lg shadow-ochre-600/30',
    text: 'text-ochre-600 dark:text-ochre-200',
    tint: 'bg-ochre-50 text-ochre-600 dark:bg-ochre-900/40 dark:text-ochre-200',
    button: 'bg-ochre-600 hover:bg-ochre-700 dark:bg-ochre-600 dark:hover:bg-ochre-700',
    dot: 'bg-ochre-600 dark:bg-ochre-200',
  },
  mental_health: {
    wash: 'bg-iris-50/60 dark:bg-transparent',
    soft: 'bg-iris-50 ring-iris-100 dark:bg-iris-900/20 dark:ring-iris-900/40',
    rowHover: 'hover:ring-iris-300 dark:hover:ring-iris-700',
    tile: 'bg-iris-600 shadow-lg shadow-iris-600/30',
    text: 'text-iris-600 dark:text-iris-200',
    tint: 'bg-iris-50 text-iris-600 dark:bg-iris-900/40 dark:text-iris-200',
    button: 'bg-iris-600 hover:bg-iris-700 dark:bg-iris-600 dark:hover:bg-iris-700',
    dot: 'bg-iris-600 dark:bg-iris-200',
  },
  other: {
    wash: 'bg-gray-50 dark:bg-transparent',
    soft: 'bg-gray-100 ring-gray-200 dark:bg-gray-800 dark:ring-gray-700',
    rowHover: 'hover:ring-gray-300 dark:hover:ring-gray-700',
    tile: 'bg-gray-600 shadow-lg shadow-gray-600/30',
    text: 'text-gray-700 dark:text-gray-300',
    tint: 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300',
    button: 'bg-gray-700 hover:bg-gray-800 dark:bg-gray-600 dark:hover:bg-gray-500',
    dot: 'bg-gray-600 dark:bg-gray-300',
  },
}
export const programmeTone = (key) => PROGRAMME_TONES[key] || PROGRAMME_TONES.other

// ---- Cancer worklists (Registration / Screening / Clinical) ---------------

// One colour per cancer site, on its chip and on the patient's avatar.
const SITE_CHIPS = {
  breast: 'bg-rosewood-50 text-rosewood-700 ring-rosewood-100 dark:bg-rosewood-900/40 dark:text-rosewood-200 dark:ring-rosewood-900',
  cervical: 'bg-lagoon-50 text-lagoon-700 ring-lagoon-100 dark:bg-lagoon-900/40 dark:text-lagoon-100 dark:ring-lagoon-900',
  oral: 'bg-blue-50 text-blue-700 ring-blue-200 dark:bg-blue-900/30 dark:text-blue-300 dark:ring-blue-900',
}
const SITE_AVATARS = {
  breast: 'bg-gradient-to-br from-rosewood-700 to-rosewood-300',
  cervical: 'bg-gradient-to-br from-lagoon-700 to-lagoon-500',
  oral: 'bg-gradient-to-br from-blue-700 to-blue-400',
}
export const siteChip = (site) => SITE_CHIPS[site] || TONE.gray
export const siteAvatar = (site) => SITE_AVATARS[site] || 'bg-gradient-to-br from-orchid-700 to-orchid-400'

// The status cards above a worklist; the selected one is filled and ringed.
export function statusTile(selected) {
  const base =
    'flex min-w-0 flex-col gap-1 rounded-2xl px-3 py-3 text-left shadow-[0_1px_3px_rgba(16,24,40,0.06)] ring-1 transition duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-orchid-400 motion-safe:hover:-translate-y-0.5 sm:px-5 sm:py-4'
  return selected
    ? `${base} bg-orchid-50 ring-2 ring-orchid-600 dark:bg-orchid-900/30 dark:ring-orchid-300`
    : `${base} bg-white ring-gray-200 hover:ring-orchid-300 dark:bg-gray-900 dark:ring-gray-800 dark:hover:ring-orchid-700`
}
