<template>
  <!-- Under the Household profile's "Eligible" field: each
  member's name, the tracker (Eligible > Registered > Screened > Clinical
  evaluation > Completed) with its status, and a view icon that opens their
  next step. Members who are not eligible are listed too, marked "Not eligible". Worked out on the server
  (chw.cancer.worklist.get_household_cancer_members), so nothing is typed
  twice. Shown only while the Cancer programme is on. -->
  <div v-if="loading || (data && data.enabled && members.length)" class="mt-2 max-w-3xl">
    <Skeleton v-if="loading && !data" height="2.5rem" />
    <ul v-else class="divide-y divide-gray-100 dark:divide-gray-800">
      <li
        v-for="m in members"
        :key="m.member"
        class="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5 py-2.5 sm:grid-cols-[minmax(0,1fr)_22rem_auto]"
      >
        <span class="truncate text-sm font-semibold text-navy-900 dark:text-gray-100">{{ m.name || m.member }}</span>

        <div v-if="m.status === 'not_eligible'" class="order-last col-span-2 sm:order-none sm:col-span-1">
          <span class="inline-block rounded-full px-2 py-0.5 text-[11px] font-bold" :class="STATUS.not_eligible.badge">{{ t('Not eligible') }}</span>
          <span v-if="m.reason" class="ml-2 text-xs text-gray-500 dark:text-gray-400">{{ t(m.reason) }}</span>
        </div>

        <div v-else class="order-last col-span-2 sm:order-none sm:col-span-1">
          <ol class="flex items-start" :aria-label="t('Progress')">
            <li v-for="(step, i) in STEPS" :key="step" class="relative flex flex-1 flex-col items-center text-center">
              <span v-if="i > 0" class="absolute left-[-50%] top-[10px] h-0.5 w-full" :class="i <= m.stage ? 'bg-orchid-600' : 'bg-gray-200 dark:bg-gray-700'" aria-hidden="true" />
              <span
                class="relative z-10 flex h-5 w-5 items-center justify-center rounded-full text-[10px] font-bold"
                :class="i < m.stage ? 'bg-orchid-600 text-white' : i === m.stage ? 'bg-white text-orchid-700 ring-2 ring-orchid-600 dark:bg-gray-900' : 'bg-gray-200 text-gray-500 dark:bg-gray-700 dark:text-gray-400'"
              >
                <LucideIcon v-if="i < m.stage" name="check" class="h-3 w-3" />
                <template v-else>{{ i + 1 }}</template>
              </span>
              <span class="mt-1 text-[10px] leading-tight" :class="i <= m.stage ? 'font-bold text-gray-900 dark:text-gray-100' : 'text-gray-500 dark:text-gray-400'">{{ t(step) }}</span>
            </li>
          </ol>
          <span class="mt-1.5 inline-block rounded-full px-2 py-0.5 text-[11px] font-bold" :class="STATUS[m.status].badge">{{ t(STATUS[m.status].label) }}</span>
        </div>

        <button
          type="button"
          class="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg text-orchid-700 transition hover:bg-orchid-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-orchid-500 dark:text-orchid-200 dark:hover:bg-orchid-900/30 [@media(pointer:coarse)]:h-11 [@media(pointer:coarse)]:w-11"
          :aria-label="`${t('View record')}: ${m.name || m.member}`"
          :title="t('View record')"
          @click="open(m)"
        >
          <LucideIcon name="eye" class="h-5 w-5" />
        </button>
      </li>
    </ul>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { call } from 'frappe-ui'
import Skeleton from '@/components/Skeleton.vue'
import LucideIcon from '@/components/LucideIcon.vue'
import { flatModuleItems, findModuleByDoctype } from '@/data/modules'
import { offlineState } from '@/data/offline/state'
import * as ui from '@/data/ui'
import { t } from '@/data/i18n'

const props = defineProps({
  hhid: { type: String, required: true },
  // Changes after each save of the household, to re-read the list.
  refreshKey: { type: [String, Number], default: 0 },
})

const router = useRouter()
const data = ref(null)
const loading = ref(false)
// Everyone in the household: eligible members with their journey, the rest
// as "Not eligible" with the reason.
const members = computed(() => data.value?.members || [])

async function load() {
  if (!offlineState.online) return
  loading.value = true
  try {
    data.value = await call('chw.cancer.worklist.get_household_cancer_members', { hhid: props.hhid })
  } catch {
    data.value = null // the section just stays out of the way
  } finally {
    loading.value = false
  }
}
watch(() => [props.hhid, props.refreshKey], load, { immediate: true })

const STEPS = ['Eligible', 'Registered', 'Screened', 'Clinical evaluation', 'Completed']
const SITE_LABEL = { oral: 'Oral', breast: 'Breast', cervical: 'Cervical' }
const SITE_STATE = {
  not_screened: 'Not screened',
  in_progress: 'In progress',
  normal: 'Normal',
  referred: 'Referred',
  evaluated: 'Evaluated',
}
// Literal classes so Tailwind keeps them.
const STATUS = {
  to_register: { label: 'Awaiting registration', action: 'Start registration', primary: true, border: 'border-l-orange-500', badge: 'bg-orange-100 text-orange-900 dark:bg-orange-900/40 dark:text-orange-200' },
  registered: { label: 'Registered · to screen', action: 'Open', primary: true, border: 'border-l-orchid-500', badge: 'bg-orchid-100 text-orchid-900 dark:bg-orchid-900/40 dark:text-orchid-200' },
  to_screen: { label: 'Registered · to screen', action: 'Open', primary: true, border: 'border-l-orchid-500', badge: 'bg-orchid-100 text-orchid-900 dark:bg-orchid-900/40 dark:text-orchid-200' },
  in_screening: { label: 'Screening in progress', action: 'Open', primary: true, border: 'border-l-orchid-500', badge: 'bg-orchid-100 text-orchid-900 dark:bg-orchid-900/40 dark:text-orchid-200' },
  consent_no: { label: 'Consent declined', action: 'View', primary: false, border: 'border-l-gray-400', badge: 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300' },
  to_evaluate: { label: 'Referred · to evaluate', action: 'Start evaluation', primary: true, border: 'border-l-amber-500', badge: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200' },
  in_evaluation: { label: 'In clinical evaluation', action: 'Continue evaluation', primary: false, border: 'border-l-blue-500', badge: 'bg-blue-100 text-blue-900 dark:bg-blue-900/40 dark:text-blue-200' },
  screened: { label: 'Screened · no referral', action: 'View', primary: false, border: 'border-l-green-600', badge: 'bg-green-100 text-green-900 dark:bg-green-900/40 dark:text-green-200' },
  completed: { label: 'Completed', action: 'View', primary: false, border: 'border-l-green-600', badge: 'bg-green-100 text-green-900 dark:bg-green-900/40 dark:text-green-200' },
  not_eligible: { label: 'Not eligible', action: '', primary: false, border: 'border-l-gray-300', badge: 'bg-gray-200 text-gray-700 dark:bg-gray-800 dark:text-gray-300' },
}

// The form routes of the cards each step lives under.
const routeFor = (doctype, label) => {
  const items = flatModuleItems.value.filter((i) => i.doctype_name === doctype)
  return (items.find((i) => i.label === label) || items[0] || findModuleByDoctype(doctype))?.route
}

function open(m) {
  if (m.status === 'not_eligible') {
    const members = routeFor('Family members')
    if (members) router.push({ name: 'DoctypeForm', params: { doctypeRoute: members, name: m.member } })
    return
  }
  const registration = routeFor('Main Screening Form', 'Patient Registration')
  const clinical = routeFor('Clinical Evaluation')
  if (m.status === 'to_register') {
    router.push({ name: 'DoctypeNew', params: { doctypeRoute: registration }, query: { fmid: m.member } })
  } else if (m.status === 'to_evaluate') {
    router.push({ name: 'DoctypeNew', params: { doctypeRoute: clinical }, query: { main_screening_form: m.registration } })
  } else if (m.evaluation && (m.status === 'in_evaluation' || m.status === 'completed')) {
    router.push({ name: 'DoctypeForm', params: { doctypeRoute: clinical, name: m.evaluation } })
  } else if (m.registration) {
    router.push({ name: 'DoctypeForm', params: { doctypeRoute: registration, name: m.registration } })
  }
}
</script>
