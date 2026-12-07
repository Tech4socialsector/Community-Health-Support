<template>
  <AppLayout>
    <div :class="ui.PAGE" class="!space-y-7">
      <!-- Welcome bar: a softly tinted card with no border - the signed-in
      person's picture (their initial when they have none) at the left, today's
      date and the greeting centred, and the Language menu at the right. The
      tint takes the colour of the programme when only one is on (Cancer:
      plum), the brand green otherwise. The soft circles are clipped by their
      own rounded wrapper, so the Language menu's list can open below. -->
      <section
        class="relative z-10 grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-3 rounded-2xl p-4 shadow-[0_1px_3px_rgba(16,24,40,0.05),0_10px_28px_-12px_rgba(16,24,40,0.16)] dark:shadow-none dark:ring-1 dark:ring-gray-800 sm:gap-5 sm:p-5"
        :class="hero.bg"
      >
        <div class="pointer-events-none absolute inset-0 overflow-hidden rounded-2xl" aria-hidden="true">
          <span class="absolute -left-10 -top-14 h-40 w-40 rounded-full opacity-60" :class="hero.blob" />
          <span class="absolute -bottom-16 -right-8 h-44 w-44 rounded-full opacity-60" :class="hero.blob" />
        </div>
        <img
          v-if="session.user_image"
          :src="session.user_image"
          :alt="session.full_name || session.user"
          class="relative h-12 w-12 rounded-full object-cover ring-2 ring-white shadow-md sm:h-14 sm:w-14"
        />
        <span v-else class="relative flex h-12 w-12 items-center justify-center rounded-full text-lg font-bold text-white shadow-md ring-2 ring-white sm:h-14 sm:w-14 sm:text-xl" :class="hero.tile" aria-hidden="true">{{ initial }}</span>
        <div class="relative min-w-0 text-center">
          <span class="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full bg-white/80 px-2 py-0.5 text-[10px] font-bold uppercase tracking-normal sm:px-2.5 sm:text-[11px] sm:tracking-wide dark:bg-gray-800/80" :class="hero.pill">
            <LucideIcon name="calendar" class="hidden h-3 w-3 sm:block" />
            {{ todayLabel }}
          </span>
          <h1 class="mt-1 text-lg font-bold tracking-tight text-gray-900 dark:text-gray-50 sm:text-2xl">{{ greeting }}</h1>
        </div>
        <!-- Language menu right where the app opens, one tap away. -->
        <div class="relative flex">
          <LanguageMenu align="right" class="flex-shrink-0" />
        </div>
      </section>

      <div v-if="layoutResource.loading && !layoutResource.data" class="space-y-7">
        <div class="grid gap-4 sm:grid-cols-2 sm:gap-5">
          <div v-for="i in 2" :key="i" :class="[ui.HOME_CARD, 'flex items-center gap-5 p-6']">
            <Skeleton width="3.5rem" height="3.5rem" />
            <div class="flex-1 space-y-2">
              <Skeleton width="40%" height="0.875rem" />
              <Skeleton width="3rem" height="2rem" />
            </div>
          </div>
        </div>
        <div :class="[ui.HOME_CARD, 'h-64']" />
      </div>
      <ErrorMessage v-else-if="layoutResource.error" :message="layoutResource.error" />
      <template v-else>
        <!-- Household & Family: always on, the same for every programme mix -->
        <section v-if="core.length" class="space-y-3.5">
          <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
            <h2 :class="ui.HOME_SECTION_LABEL">{{ t('Household & Family') }}</h2>
            <span class="h-px flex-1 bg-gray-200 dark:bg-gray-800" />
          </div>
          <div class="grid gap-4 sm:grid-cols-2 sm:gap-5">
            <HomeStatCard
              v-for="(item, index) in core"
              :key="item.route"
              :item="item"
              :icon="CORE_ICONS[item.doctype_name] || 'file-text'"
              :description="t(CORE_HINTS[item.doctype_name] || '')"
              :tone-key="index === 0 ? 'palliative' : 'mch'"
              :count="countFor(item)"
              :loading="countsLoading"
            />
          </div>
        </section>

        <!-- Programmes: one panel per programme that is on (App Setting) -->
        <section class="space-y-3.5">
          <div class="flex items-center gap-3">
            <h2 :class="ui.HOME_SECTION_LABEL">{{ t('Programmes') }}</h2>
            <span class="h-px flex-1 bg-gray-200 dark:bg-gray-800" />
          </div>

          <div
            v-if="!panels.length"
            class="flex flex-col items-center gap-3.5 rounded-2xl border-[1.5px] border-dashed border-forest-200 bg-white px-6 py-12 text-center dark:border-forest-800 dark:bg-gray-900"
          >
            <span class="flex h-14 w-14 items-center justify-center rounded-2xl bg-forest-700 text-white shadow-lg shadow-forest-700/30" aria-hidden="true">
              <LucideIcon name="stethoscope" class="h-7 w-7" />
            </span>
            <p class="text-lg font-semibold text-gray-900 dark:text-gray-50">{{ t('No programme is turned on') }}</p>
            <p class="max-w-lg text-sm leading-relaxed text-gray-600 dark:text-gray-400">
              {{ t('Households and family members are always available. Turn on MCH, Palliative Care, Mental Health, NCD or Cancer in Settings → App Settings to bring their forms here.') }}
            </p>
            <button v-if="isAdmin" type="button" :class="ui.BTN_PRIMARY" @click="openSettingsDialog()">
              <LucideIcon name="settings" class="h-4 w-4" />
              {{ t('Open App Settings') }}
            </button>
          </div>

          <div v-else class="grid gap-4 sm:gap-5 lg:grid-cols-12">
            <ProgrammePanel
              v-for="panel in panels"
              :key="panel.key"
              :programme="panel"
              :span="panel.span"
              :counts="countsResource.data || {}"
              :loading="countsLoading"
              :class="SPAN_CLASS[panel.span]"
            />
          </div>
        </section>
      </template>
    </div>
  </AppLayout>
</template>

<script setup>
import { computed } from 'vue'
import { ErrorMessage, useCall } from 'frappe-ui'
import AppLayout from '@/layouts/AppLayout.vue'
import Skeleton from '@/components/Skeleton.vue'
import LucideIcon from '@/components/LucideIcon.vue'
import LanguageMenu from '@/components/LanguageMenu.vue'
import HomeStatCard from '@/components/home/HomeStatCard.vue'
import ProgrammePanel from '@/components/home/ProgrammePanel.vue'
import { openSettingsDialog } from '@/data/settingsDialog'
import { userContextResource } from '@/data/userContext'
import { setPageTitle } from '@/data/pageTitle'
import { session } from '@/data/session'
import * as ui from '@/data/ui'
import { t, dateLocale } from '@/data/i18n'

setPageTitle('Home')

// Household profile / Family members, then a group per programme that is
// on - roles, App Setting switches and form ticks already applied.
const layoutResource = useCall({
  url: '/api/v2/method/chw.api.get_home_layout',
  method: 'GET',
  cacheKey: 'chw-home-layout',
})

const countsResource = useCall({
  url: '/api/v2/method/chw.api.get_module_record_counts',
  method: 'GET',
  cacheKey: 'chw-home-record-counts',
})

const countsLoading = computed(() => countsResource.loading && !countsResource.data)

function countFor(item) {
  const value = countsResource.data?.[item.route] ?? countsResource.data?.[item.doctype_name]
  return typeof value === 'number' ? value : null
}

const CORE_ICONS = { 'Household profile': 'house', 'Family members': 'users' }
const CORE_HINTS = { 'Household profile': 'Homes and how they live', 'Family members': 'Everyone in each household' }

const core = computed(() => layoutResource.data?.core || [])

// Panel widths on a 12-column row (large screens; phones stack them):
// MCH, with its 7 forms in stages, takes the wide slot - the full row, or
// 2/3 beside a single small programme; the small programmes share the
// rest equally (4 in a row at most). One programme alone gets the full row.
const SPAN_CLASS = { 12: 'lg:col-span-12', 8: 'lg:col-span-8', 6: 'lg:col-span-6', 4: 'lg:col-span-4', 3: 'lg:col-span-3' }

const panels = computed(() => {
  const data = layoutResource.data || {}
  const list = [
    ...(data.programmes || []),
    // Forms an App Module Setting adds outside the five programmes keep a
    // place, as a panel of their own.
    ...(data.other || []).map((group, i) => ({
      key: `other-${i}`,
      title: group.title,
      icon: 'layout-grid',
      stages: [{ title: '', items: group.items }],
    })),
  ]
  const wide = list.find((p) => p.stages.length > 1)
  const small = list.filter((p) => p !== wide)
  const smallSpan = (n) => (n >= 4 ? 3 : n === 3 ? 4 : n === 2 ? 6 : 12)
  return list.map((p) => {
    let span
    if (list.length === 1) span = 12
    else if (p === wide) span = small.length === 1 ? 8 : 12
    else if (wide && small.length === 1) span = 4
    else span = smallSpan(small.length)
    return { ...p, span }
  })
})

// One programme alone: the banner takes its colours (Cancer: awareness
// violet into rose). Several programmes: the brand forest green.
const hero = computed(() =>
  panels.value.length === 1 && panels.value[0].key === 'cancer'
    ? {
        bg: 'bg-gradient-to-r from-orchid-100 via-orchid-50 to-orchid-100 dark:bg-gray-900',
        tile: 'bg-gradient-to-br from-orchid-700 to-orchid-400 shadow-orchid-600/30',
        pill: 'text-orchid-800 dark:text-orchid-200',
        blob: 'bg-orchid-100 dark:bg-orchid-900/30',
      }
    : {
        bg: 'bg-gradient-to-r from-forest-100 via-forest-50 to-forest-100 dark:bg-gray-900',
        tile: 'bg-gradient-to-br from-forest-800 to-forest-600 shadow-forest-700/30',
        pill: 'text-forest-800 dark:text-forest-200',
        blob: 'bg-forest-100 dark:bg-forest-900/30',
      },
)
const initial = computed(() => ((session.full_name || session.user || '?').trim()[0] || '?').toUpperCase())

// App Settings is for privileged roles only (as in the Settings dialog).
const isAdmin = computed(() => !!userContextResource.data?.is_privileged)

// computed, so the date's language follows the Language menu.
const todayLabel = computed(() =>
  new Date().toLocaleDateString(dateLocale(), { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }),
)

const greeting = computed(() => {
  const hour = new Date().getHours()
  // Whole sentence as one key ("Good morning, {0}") so languages can put
  // the name where their grammar wants it.
  // Written out in full (not built from pieces) so the auto-translate's
  // text collector finds each one.
  const firstName = (session.full_name || '').split(' ')[0] || session.user || ''
  if (hour < 12) return t('Good morning, {0}', [firstName])
  if (hour < 17) return t('Good afternoon, {0}', [firstName])
  return t('Good evening, {0}', [firstName])
})
</script>
