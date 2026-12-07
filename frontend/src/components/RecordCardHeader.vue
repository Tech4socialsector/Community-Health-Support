<template>
  <!-- The column titles above a list of RecordCards: a light lilac box with
  square-ish corners. Same grid as the cards (xl
  and up, where the cards lay out in columns), so each title sits over its
  column; below xl the cards stack and carry their own labels. -->
  <div
    class="hidden items-center rounded-md bg-orchid-50 py-3 text-xs font-bold uppercase tracking-wider text-orchid-800 dark:bg-orchid-900/30 dark:text-orchid-200 xl:grid xl:grid-cols-[minmax(0,1.4fr)_9.5rem_minmax(0,1.3fr)_14.5rem_10rem] xl:gap-x-6 xl:px-5"
    aria-hidden="true"
  >
    <span :class="MARK">{{ t('Patient') }}</span>
    <span :class="MARK">{{ sites }}</span>
    <span :class="MARK">{{ t('Details') }}</span>
    <span :class="MARK">{{ t('Status & progress') }}</span>
    <span :class="[MARK, 'justify-end']">{{ t('Action') }}</span>
  </div>
</template>

<script setup>
import { t } from '@/data/i18n'

const MARK = "flex items-center"

defineProps({
  // Title of the second column (the chips): "Screenings", "Referred for", "Consent"
  sites: { type: String, default: '' },
})
</script>
