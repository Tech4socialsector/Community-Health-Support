<template>
  <!-- One patient on a worklist. Every column is a fixed track on wide screens
  (xl), so the name, sites, details, status and button line up from card to
  card whatever the text or the button label ("View" / "Start evaluation").
  Below xl the same parts stack: person, sites, details, then status + action. -->
  <article
    class="relative grid grid-cols-2 items-center gap-x-4 gap-y-3 rounded-2xl bg-white p-4 shadow-[0_1px_3px_rgba(16,24,40,0.06),0_6px_18px_-8px_rgba(62,40,82,0.18)] ring-1 ring-orchid-100/80 transition duration-200 dark:bg-gray-900 dark:ring-gray-800 xl:grid-cols-[minmax(0,1.4fr)_9.5rem_minmax(0,1.3fr)_14.5rem_10rem] xl:gap-x-6 xl:px-5 motion-safe:xl:hover:-translate-y-0.5 xl:hover:shadow-[0_10px_28px_-10px_rgba(62,40,82,0.32)]"
  >
    <span
      v-if="added"
      class="absolute right-3 top-2 cursor-default text-[11px] tabular-nums text-gray-400 dark:text-gray-500"
      :title="added.title"
    >{{ added.text }}</span>

    <div class="col-span-2 flex min-w-0 items-center gap-3.5 xl:col-span-1">
      <LucideIcon name="user" class="h-9 w-9 flex-shrink-0 text-orchid-500 [stroke-width:2.25] dark:text-orchid-300" aria-hidden="true" />
      <div class="min-w-0">
        <div class="truncate text-[15px] font-semibold text-navy-900 dark:text-gray-100">{{ name }}</div>
        <div class="truncate text-xs text-gray-500 dark:text-gray-400">{{ line }}</div>
      </div>
    </div>

    <div class="col-span-2 flex flex-wrap content-center gap-1.5 xl:col-span-1" :class="chips.length ? '' : 'hidden xl:flex'">
      <span v-for="chip in chips" :key="chip.label" :class="[ui.PILL, chip.cls]">{{ chip.label }}</span>
    </div>

    <dl
      class="col-span-2 grid grid-cols-2 gap-x-4 gap-y-2 rounded-xl bg-gray-50 px-3 py-2.5 text-[13px] dark:bg-gray-800/60 sm:grid-cols-3 xl:col-span-1 xl:grid-cols-1 xl:gap-y-1 xl:bg-transparent xl:p-0 xl:dark:bg-transparent"
    >
      <div v-for="m in meta" :key="m.k" class="flex min-w-0 flex-col xl:flex-row xl:gap-2">
        <dt class="text-[11px] font-medium uppercase tracking-wide text-gray-400 dark:text-gray-500 xl:w-[6.5rem] xl:flex-shrink-0 xl:text-[13px] xl:font-normal xl:normal-case xl:tracking-normal xl:text-gray-500 xl:dark:text-gray-400">
          {{ m.k }}
        </dt>
        <dd class="min-w-0 truncate font-medium text-gray-800 dark:text-gray-200">{{ m.v }}</dd>
      </div>
    </dl>

    <div class="col-span-2 space-y-2 sm:col-span-1">
      <span class="inline-flex items-center gap-1.5 text-sm font-semibold text-gray-800 dark:text-gray-100">
        <span class="h-2 w-2 rounded-full" :class="statusDot" aria-hidden="true" />
        {{ statusLabel }}
      </span>
      <ol v-if="stage !== null" class="flex items-center gap-3 text-[11px] text-gray-500 dark:text-gray-400" :aria-label="t('Progress')">
        <li v-for="(step, i) in STEPS" :key="step" class="flex items-center gap-1">
          <span
            class="flex h-3.5 w-3.5 items-center justify-center rounded-full"
            :class="i < stage ? 'bg-orchid-600 text-white' : 'bg-orchid-100 dark:bg-gray-700'"
            aria-hidden="true"
          >
            <LucideIcon v-if="i < stage" name="check" class="h-2.5 w-2.5" />
          </span>
          <span :class="i < stage ? 'font-medium text-gray-700 dark:text-gray-200' : ''">{{ t(step) }}</span>
        </li>
      </ol>
    </div>

    <button type="button" :class="[actionClass, 'col-span-2 w-full justify-center sm:col-span-1 sm:w-44 sm:justify-self-end xl:w-full']" @click="$emit('open')">
      {{ actionLabel }}
    </button>
  </article>
</template>

<script setup>
import LucideIcon from '@/components/LucideIcon.vue'
import * as ui from '@/data/ui'
import { t } from '@/data/i18n'

defineProps({
  name: { type: String, default: '' },
  line: { type: String, default: '' },
  // [{ label, cls }] - cancer-site / consent chips
  chips: { type: Array, default: () => [] },
  // [{ k, v }] - small label: value pairs
  meta: { type: Array, default: () => [] },
  statusLabel: { type: String, default: '' },
  statusDot: { type: String, default: '' },
  // { text, title } - how long ago the record was entered ("4d"), top right
  added: { type: Object, default: null },
  // 0-3 steps done of Registered, Screened, Evaluated; null hides the tracker
  stage: { type: Number, default: null },
  actionLabel: { type: String, default: '' },
  actionClass: { type: [String, Array], default: '' },
})
defineEmits(['open'])

const STEPS = ['Registered', 'Screened', 'Evaluated']
</script>
