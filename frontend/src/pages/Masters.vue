<template>
  <!-- Masters: every list a programme is set up with (Cancer: outreach
  clinics, sites, places, health workers, the screening lists), in one
  place. The list is the "Masters" App Module Setting that
  chw.programmes.sync_masters_module keeps in step with the programmes
  that are on; roles and permissions already apply, so a master you cannot
  read is not shown. -->
  <AppLayout>
    <div :class="ui.PAGE">
      <header class="flex flex-wrap items-end justify-between gap-3">
        <div class="min-w-0">
          <p class="text-[13px] text-gray-500 dark:text-gray-400">{{ t('Administration') }}</p>
          <h1 class="text-xl font-semibold tracking-tight text-gray-900 dark:text-gray-100">{{ t('Masters') }}</h1>
          <p class="mt-1 text-sm text-gray-500 dark:text-gray-400">
            {{ t('Set up the clinics, places and lists the forms use. Open one to add or change its entries.') }}
          </p>
        </div>
        <input
          v-model="search"
          type="search"
          :placeholder="t('Search masters')"
          :aria-label="t('Search masters')"
          class="h-9 w-full rounded-lg border-0 bg-white px-3 text-sm text-gray-900 shadow-sm ring-1 ring-gray-200 placeholder:text-gray-400 focus:ring-2 focus:ring-forest-600 dark:bg-gray-900 dark:text-gray-100 dark:ring-gray-700 sm:w-64"
        />
      </header>

      <div v-if="modulesResource.loading && !modulesResource.data" class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div v-for="i in 6" :key="i" :class="[ui.HOME_CARD, 'flex items-center gap-3 p-4']">
          <Skeleton width="2.5rem" height="2.5rem" />
          <Skeleton width="50%" height="0.875rem" />
        </div>
      </div>
      <p v-else-if="!items.length" class="rounded-xl bg-white p-6 text-center text-sm text-gray-500 ring-1 ring-gray-200 dark:bg-gray-900 dark:text-gray-400 dark:ring-gray-800">
        {{ search ? t('No master matches your search.') : t('There are no masters to set up yet. Switch a programme on in Programme setup.') }}
      </p>
      <div v-else class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <router-link
          v-for="item in items"
          :key="item.route"
          :to="{ name: 'DoctypeList', params: { doctypeRoute: item.route } }"
          :class="[ui.HOME_CARD, 'flex items-center gap-3 p-4 transition focus:outline-none focus-visible:ring-2 focus-visible:ring-forest-600']"
        >
          <span class="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl bg-forest-50 text-forest-700 dark:bg-forest-900/40 dark:text-forest-200" aria-hidden="true">
            <LucideIcon :name="item.icon || 'database'" class="h-5 w-5" />
          </span>
          <span class="min-w-0 flex-1 truncate text-sm font-medium text-gray-800 dark:text-gray-100">{{ t(item.label || item.doctype_name) }}</span>
          <LucideIcon name="chevron-right" class="h-4 w-4 flex-shrink-0 text-gray-400" />
        </router-link>
      </div>
    </div>
  </AppLayout>
</template>

<script setup>
import { computed, ref } from 'vue'
import AppLayout from '@/layouts/AppLayout.vue'
import LucideIcon from '@/components/LucideIcon.vue'
import Skeleton from '@/components/Skeleton.vue'
import { modulesResource } from '@/data/modules'
import { setPageTitle } from '@/data/pageTitle'
import * as ui from '@/data/ui'
import { t } from '@/data/i18n'

setPageTitle('Masters')

const search = ref('')

const items = computed(() => {
  const mod = (modulesResource.data || []).find((m) => m.name === 'Masters')
  const needle = search.value.trim().toLowerCase()
  return (mod?.doctypes || [])
    .filter((d) => !needle || t(d.label || d.doctype_name).toLowerCase().includes(needle))
    .map((d) => ({ ...d, icon: d.icon !== 'file-text' ? d.icon : mod.icon }))
})
</script>
