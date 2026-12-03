<template>
  <!-- Patient Registration's landing page: every family member eligible for
  cancer screening is listed on their own - no ID to type - as To register,
  with Start registration; the people already registered follow, with their
  consent answer. The cards and the filters narrow the list; they live in the
  URL, so Back from a form returns to the same view. Data: chw.cancer.worklist. -->
  <AppLayout>
    <div :class="[ui.PAGE, '!space-y-4']">
      <Breadcrumbs :crumbs="crumbs" class="sm:hidden" />

      <PageHeader :description="t('Eligible for cancer screening: register them and take their consent')">
        <template #title>
          <h1 class="text-lg font-semibold text-navy-900 dark:text-gray-100">{{ pageTitle }}</h1>
        </template>
        <template #actions>
          <button type="button" :class="[ui.BTN_SECONDARY, '!px-2.5']" :aria-label="t('Refresh')" :title="t('Refresh')" :disabled="loading" @click="load">
            <LucideIcon name="refresh-cw" class="h-4 w-4" :class="loading ? 'animate-spin' : ''" />
          </button>
          <router-link :to="{ name: 'DoctypeNew', params: { doctypeRoute } }" :class="ui.BTN_PRIMARY">
            <LucideIcon name="plus" class="h-4 w-4" />
            {{ t('New') }}
          </router-link>
          <router-link :to="{ name: 'DoctypeList', params: { doctypeRoute }, query: { view: 'all' } }" :class="ui.BTN_SECONDARY">
            <LucideIcon name="list" class="h-4 w-4" />
            {{ t('All records') }}
          </router-link>
        </template>
      </PageHeader>

      <div v-if="isOffline" :class="ui.WARNING_BOX" role="status">
        <LucideIcon name="wifi-off" class="h-4 w-4 flex-shrink-0" />
        <span>{{ rows.length ? t('You are offline. This is the list from the last time you were online.') : t('You are offline. Connect to the internet to see the eligible people.') }}</span>
      </div>

      <!-- Status cards: they pick which group the table shows. -->
      <div class="grid grid-cols-2 gap-2 sm:grid-cols-4 sm:gap-3">
        <button
          v-for="card in statusCards"
          :key="card.key"
          type="button"
          :aria-pressed="status === card.key"
          class="flex min-w-0 flex-col gap-1 rounded-xl bg-white px-3 py-3 text-left ring-1 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-forest-400 dark:bg-gray-900 sm:px-5 sm:py-4"
          :class="status === card.key ? 'ring-2 ring-forest-600 dark:ring-forest-400' : 'ring-gray-200 hover:ring-forest-300 dark:ring-gray-800 dark:hover:ring-forest-700'"
          @click="status = card.key"
        >
          <span class="flex items-center gap-1.5 text-xs font-medium text-gray-600 dark:text-gray-300 sm:gap-2 sm:text-sm">
            <span class="h-2 w-2 flex-shrink-0 rounded-full" :class="card.dot" aria-hidden="true" />
            <span class="truncate">{{ t(card.label) }}</span>
          </span>
          <span class="text-2xl font-semibold tabular-nums text-navy-900 dark:text-gray-100 sm:text-3xl">
            <template v-if="loading && !loaded">–</template>
            <template v-else>{{ card.count }}</template>
          </span>
        </button>
      </div>

      <section :class="[ui.CARD, 'overflow-visible']">
        <div class="flex flex-wrap items-center gap-2 border-b border-gray-100 p-3 dark:border-gray-800 sm:p-4">
          <input
            v-model="search"
            type="search"
            :placeholder="t('ID, name or mobile')"
            class="h-9 w-full rounded-lg border-0 bg-white px-3 text-sm text-gray-900 ring-1 ring-gray-200 focus:ring-2 focus:ring-forest-400 dark:bg-gray-900 dark:text-gray-100 dark:ring-gray-700 sm:w-64"
          />
          <select v-model="village" :class="SELECT" :aria-label="t('Village')">
            <option value="">{{ t('All villages') }}</option>
            <option v-for="v in villages" :key="v" :value="v">{{ v }}</option>
          </select>
          <select v-model="gender" :class="SELECT" :aria-label="t('Gender')">
            <option value="">{{ t('All genders') }}</option>
            <option v-for="g in genders" :key="g" :value="g">{{ t(g) }}</option>
          </select>
          <button v-if="search || village || gender" type="button" class="h-9 px-2 text-sm font-semibold text-forest-700 hover:underline dark:text-forest-300" @click="clearAll">
            {{ t('Clear all') }}
          </button>
        </div>

        <div class="flex items-center justify-between gap-2 px-4 py-2.5 text-xs text-gray-500 dark:text-gray-400">
          <span>{{ t('{0} patients', [visibleRows.length]) }}</span>
          <span>{{ t('Waiting longest first') }}</span>
        </div>

        <ErrorMessage v-if="error && !rows.length" :message="error" class="px-4 pb-4" />

        <div v-else-if="loading && !loaded" class="space-y-2 px-4 pb-4">
          <Skeleton v-for="i in 5" :key="i" height="3rem" />
        </div>

        <div v-else-if="!visibleRows.length" class="px-4 pb-10 pt-6 text-center text-sm text-gray-500 dark:text-gray-400">
          {{ rows.length ? t('No patients match these filters.') : t('No one is eligible or registered yet.') }}
        </div>

        <!-- Phones: one card per patient. -->
        <ul v-else-if="isPhone" class="divide-y divide-gray-100 border-t border-gray-100 dark:divide-gray-800 dark:border-gray-800">
          <li v-for="row in visibleRows" :key="row.registration || row.member" class="flex flex-col gap-2 px-4 py-3">
            <div class="flex items-start justify-between gap-3">
              <div class="min-w-0">
                <div class="truncate font-semibold text-navy-900 dark:text-gray-100">{{ row.patient_name || row.registration }}</div>
                <div class="text-xs text-gray-500 dark:text-gray-400">{{ personLine(row) }}</div>
              </div>
              <span class="inline-flex flex-shrink-0 items-center gap-1.5 text-xs text-gray-600 dark:text-gray-300">
                <span class="h-2 w-2 rounded-full" :class="STATUS[row.status].dot" aria-hidden="true" />
                {{ t(STATUS[row.status].label) }}
              </span>
            </div>
            <div v-if="row.consent" class="text-xs text-gray-600 dark:text-gray-300">
              <span class="text-gray-500 dark:text-gray-400">{{ t('Consent given') }}:</span> {{ t(row.consent) }}<template v-if="row.consent_date"> · {{ dateText(row.consent_date) }}</template>
            </div>
            <button type="button" :class="[actionClass(row), 'w-full']" @click="open(row)">{{ t(STATUS[row.status].action) }}</button>
          </li>
        </ul>

        <!-- Wider screens: a table. -->
        <div v-else class="overflow-x-auto border-t border-gray-100 dark:border-gray-800">
          <table :class="[ui.TABLE, 'min-w-[56rem]']">
            <thead class="bg-gray-50 text-xs text-gray-500 dark:bg-gray-800 dark:text-gray-400">
              <tr>
                <th class="px-4 py-2.5 font-medium">{{ t('Patient') }}</th>
                <th class="px-3 py-2.5 font-medium">{{ t('Village') }}</th>
                <th class="px-3 py-2.5 font-medium">{{ t('Consent given') }}</th>
                <th class="px-3 py-2.5 font-medium">{{ t('Consent date') }}</th>
                <th class="px-3 py-2.5 font-medium">{{ t('Status') }}</th>
                <th class="px-4 py-2.5 text-right font-medium">{{ t('Action') }}</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-100 dark:divide-gray-800">
              <tr v-for="row in visibleRows" :key="row.registration || row.member" class="hover:bg-gray-50 dark:hover:bg-gray-800/50">
                <td class="px-4 py-3">
                  <div class="font-semibold text-navy-900 dark:text-gray-100">{{ row.patient_name || row.registration }}</div>
                  <div class="text-xs text-gray-500 dark:text-gray-400">{{ personLine(row) }}</div>
                </td>
                <td class="px-3 py-3 text-gray-700 dark:text-gray-300">{{ row.village || '–' }}</td>
                <td class="px-3 py-3 text-gray-700 dark:text-gray-300">{{ row.consent ? t(row.consent) : '–' }}</td>
                <td class="whitespace-nowrap px-3 py-3 tabular-nums text-gray-700 dark:text-gray-300">{{ dateText(row.consent_date) }}</td>
                <td class="whitespace-nowrap px-3 py-3">
                  <span class="inline-flex items-center gap-1.5 text-sm text-gray-700 dark:text-gray-300">
                    <span class="h-2 w-2 rounded-full" :class="STATUS[row.status].dot" aria-hidden="true" />
                    {{ t(STATUS[row.status].label) }}
                  </span>
                </td>
                <td class="whitespace-nowrap px-4 py-2 text-right">
                  <button type="button" :class="actionClass(row)" @click="open(row)">{{ t(STATUS[row.status].action) }}</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </AppLayout>
</template>

<script setup>
import { computed, ref, watch, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { breakpointsTailwind, useBreakpoints } from '@vueuse/core'
import { ErrorMessage, call } from 'frappe-ui'
import AppLayout from '@/layouts/AppLayout.vue'
import PageHeader from '@/components/PageHeader.vue'
import Breadcrumbs from '@/components/Breadcrumbs.vue'
import Skeleton from '@/components/Skeleton.vue'
import LucideIcon from '@/components/LucideIcon.vue'
import { findModuleByRoute } from '@/data/modules'
import { listCrumbs } from '@/data/breadcrumbs'
import { setPageTitle, setPageCrumbs } from '@/data/pageTitle'
import { offlineState } from '@/data/offline/state'
import { t } from '@/data/i18n'
import * as ui from '@/data/ui'

const route = useRoute()
const router = useRouter()
const doctypeRoute = route.params.doctypeRoute
const pageTitle = computed(() => t(findModuleByRoute(doctypeRoute)?.label || 'Patient Registration'))
const crumbs = computed(() => listCrumbs(doctypeRoute, {}))
watchEffect(() => {
  setPageTitle(pageTitle.value)
  setPageCrumbs(route.path, crumbs.value)
})

const isPhone = useBreakpoints(breakpointsTailwind).smaller('md')
const isOffline = computed(() => !offlineState.online)

const SELECT =
  'h-9 rounded-lg border-0 bg-white px-3 pr-8 text-sm text-gray-900 ring-1 ring-gray-200 focus:ring-2 focus:ring-forest-400 dark:bg-gray-900 dark:text-gray-100 dark:ring-gray-700'
const STATUS = {
  to_register: { label: 'Awaiting registration', action: 'Start registration', dot: 'bg-amber-500' },
  consent_yes: { label: 'Consent Yes', action: 'View', dot: 'bg-forest-600' },
  consent_no: { label: 'Consent No', action: 'View', dot: 'bg-gray-400' },
  registered: { label: 'Registered', action: 'View', dot: 'bg-blue-500' },
}

// --- Data ------------------------------------------------------------------
const rows = ref([])
const loading = ref(false)
const loaded = ref(false)
const error = ref(null)

async function load() {
  loading.value = true
  error.value = null
  try {
    rows.value = (await call('chw.cancer.worklist.get_registration_worklist')) || []
    loaded.value = true
  } catch (e) {
    error.value = e?.messages?.[0] || e?.message || t('Could not load the list.')
  } finally {
    loading.value = false
  }
}
load()
// Back online: fetch a fresh list.
watch(isOffline, (offline, was) => {
  if (was && !offline) load()
})

// --- Filters (kept in the URL: ?status=…&village=…) -------------------------
const q = (key) => (typeof route.query[key] === 'string' ? route.query[key] : '')
// Opens on everyone: the people still to register come first, and a person
// who has just been registered stays in the list.
const status = ref(STATUS[route.query.status] ? route.query.status : 'all')
const search = ref(q('q'))
const village = ref(q('village'))
const gender = ref(q('gender'))
watch([status, search, village, gender], () => {
  const query = {}
  if (status.value !== 'all') query.status = status.value
  if (search.value) query.q = search.value
  if (village.value) query.village = village.value
  if (gender.value) query.gender = gender.value
  router.replace({ query })
})
function clearAll() {
  search.value = village.value = gender.value = ''
}

const distinct = (key) => [...new Set(rows.value.map((r) => r[key]).filter(Boolean))].sort((a, b) => String(a).localeCompare(String(b)))
const villages = computed(() => distinct('village'))
const genders = computed(() => distinct('gender'))

const filtered = computed(() => {
  const needle = search.value.trim().toLowerCase()
  return rows.value.filter(
    (r) =>
      (!village.value || r.village === village.value) &&
      (!gender.value || r.gender === gender.value) &&
      (!needle || [r.registration, r.member, r.patient_name, r.mobile_number].some((v) => String(v || '').toLowerCase().includes(needle))),
  )
})
const visibleRows = computed(() => filtered.value.filter((r) => status.value === 'all' || r.status === status.value))
const statusCards = computed(() => [
  { key: 'all', label: 'Total', dot: 'bg-navy-600', count: filtered.value.length },
  { key: 'to_register', label: 'Awaiting registration', dot: 'bg-amber-500', count: filtered.value.filter((r) => r.status === 'to_register').length },
  { key: 'consent_yes', label: 'Consent Yes', dot: 'bg-forest-600', count: filtered.value.filter((r) => r.status === 'consent_yes').length },
  { key: 'consent_no', label: 'Consent No', dot: 'bg-gray-400', count: filtered.value.filter((r) => r.status === 'consent_no').length },
])

// --- Rows ------------------------------------------------------------------
function personLine(row) {
  return [row.registration || row.member, row.age ? t('{0} y', [row.age]) : '', row.gender ? t(row.gender) : '', row.mobile_number].filter(Boolean).join(' · ')
}
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
function dateText(iso) {
  if (!iso) return '–'
  const [y, m, d] = iso.split('-').map(Number)
  return `${String(d).padStart(2, '0')} ${t(MONTHS[m - 1])} ${y}`
}
function actionClass(row) {
  if (row.status === 'to_register') return [ui.BTN_PRIMARY, '!h-9']
  return [ui.BTN_SECONDARY, '!h-9']
}

// Start registration: a new Patient Registration with the family member
// already picked (the form fills their details); the staff fill in the rest.
// View: the registration that exists.
function open(row) {
  if (row.registration) {
    router.push({ name: 'DoctypeForm', params: { doctypeRoute, name: row.registration } })
  } else {
    router.push({ name: 'DoctypeNew', params: { doctypeRoute }, query: { fmid: row.member } })
  }
}
</script>
