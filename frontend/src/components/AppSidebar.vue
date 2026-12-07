<template>
  <div ref="sidebarRef" class="chw-sidebar flex h-full flex-shrink-0">
    <Sidebar
      v-model:collapsed="collapsed"
      :header="header"
      :sections="sections"
      :disableCollapse="disableCollapse"
    >
      <template #sidebar-item="{ item }">
        <hr v-if="item.dividerBefore" class="my-2 border-gray-200 dark:border-gray-800" />
        <!-- Nested connected forms are indented per level, with a guide
        line; no indent when icon-collapsed, where it would push icons off. -->
        <div
          :class="{ 'border-l border-gray-200 dark:border-gray-800': item.depth && !collapsed }"
          :style="item.depth && !collapsed ? { marginLeft: `${item.depth * 0.75}rem` } : null"
        >
          <SidebarItem
            :label="item.label"
            :accessKey="item.accessKey"
            :icon="item.icon"
            :suffix="item.suffix"
            :to="item.to"
            :isActive="item.isActive"
            :onClick="item.onClick"
            :class="{ 'chw-nav-active': item.isActive }"
          />
        </div>
      </template>
      <template #footer-items="{ isCollapsed }">
        <UserHoverCard>
          <div class="flex items-center gap-2 rounded px-2 py-1.5" :class="{ 'justify-center': isCollapsed }">
            <Avatar :image="session.user_image" :label="session.full_name || session.user" size="sm" shape="square" />
            <span v-if="!isCollapsed" class="min-w-0 flex-1">
              <span class="block truncate text-sm font-medium text-gray-700 dark:text-gray-300">
                {{ session.full_name || session.user }}
              </span>
              <span class="block truncate text-xs text-gray-500 dark:text-gray-400">
                {{ session.user }}
              </span>
            </span>
          </div>
        </UserHoverCard>
      </template>
    </Sidebar>
  </div>
  <template v-if="!embedded">
    <NotificationPanel :sidebar-width="collapsed ? '3rem' : '15rem'" :ignore-outside-click="sidebarRef" />
    <SettingsDialog v-model="showSettingsDialog" />
    <AiAssistant />
  </template>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { Sidebar, SidebarItem, Avatar } from 'frappe-ui'
import moduleIcon from '@/components/moduleIcon'
import NotificationPanel from '@/components/NotificationPanel.vue'
import UserHoverCard from '@/components/UserHoverCard.vue'
import SettingsDialog from '@/components/SettingsDialog.vue'
import AiAssistant from '@/components/AiAssistant.vue'
import { sidebarCollapsed } from '@/data/sidebarState'
import { session } from '@/data/session'
import { accountActions } from '@/data/accountActions'
import { brandingResource } from '@/data/branding'
import AppMark from '@/components/AppMark.vue'
import { activeModule, sidebarTrail } from '@/data/activeModule'
import { childItemsOf, modulesResource } from '@/data/modules'
import { notificationsResource, unreadCount, toggleNotifications } from '@/data/notifications'
import { showSettingsDialog } from '@/data/settingsDialog'
import { userContextResource } from '@/data/userContext'
import { t } from '@/data/i18n'

const props = defineProps({
  // Forced open (never icon-collapsed) when rendered inside the mobile
  // drawer, where Sidebar's own `isMobile` breakpoint check would otherwise
  // collapse it to icon-only regardless of the drawer's own wider width.
  disableCollapse: { type: Boolean, default: false },
  // The mobile drawer's copy of this component shouldn't render its own
  // NotificationPanel/SettingsDialog - MobileShell already provides a
  // NotificationPanel, and both copies share the same showSettingsDialog
  // state, so rendering a second Dialog here would be a pointless duplicate.
  embedded: { type: Boolean, default: false },
})

const route = useRoute()
const MASTERS = 'Masters'
// Off only when the server says so - while the user context loads, My Work stays.
const myWorkOn = computed(() => userContextResource.data?.my_work_enabled !== false)
const mastersModule = computed(() =>
  (modulesResource.data || []).find((m) => m.name === MASTERS && m.doctypes?.length),
)
const appName = computed(() => brandingResource.data?.app_name || 'CHW')
const collapsed = sidebarCollapsed
const sidebarRef = ref(null)

notificationsResource.fetch()

const header = computed(() => ({
  title: appName.value,
  subtitle: session.full_name || session.user,
  logo: AppMark,
  menuItems: [
    { label: t('Settings'), icon: 'settings', onClick: accountActions.settings },
    { label: t('Help'), icon: 'help-circle', onClick: accountActions.help },
    { label: t('Clear site data'), icon: 'refresh-cw', onClick: accountActions.clearData },
    { label: t('Go to Desk'), icon: 'grid', onClick: accountActions.desk },
    { label: t('Logout'), icon: 'log-out', onClick: accountActions.logout },
  ],
}))

// Labels are translated here (not in the template) because frappe-ui's
// Sidebar draws the section headings and header menu itself.
const sections = computed(() => {
  const sectionList = [
    {
      label: '',
      items: [
        {
          label: t('Notifications'),
          icon: moduleIcon('bell'),
          suffix: unreadCount.value > 0 ? String(unreadCount.value > 9 ? '9+' : unreadCount.value) : undefined,
          onClick: toggleNotifications,
        },
        {
          label: t('Home'),
          icon: moduleIcon('home'),
          to: { name: 'Home' },
          dividerBefore: true,
          isActive: route.name === 'Home',
        },
        // One entry for every master of the programmes that are on (its own
        // list is the "Masters" App Module Setting). Shown only to the
        // roles that module is open to, and only when it has masters.
        ...(mastersModule.value
          ? [
              {
                label: t('Masters'),
                icon: moduleIcon(mastersModule.value.icon || 'database'),
                to: { name: 'Masters' },
                isActive:
                  route.name === 'Masters' ||
                  (!!route.params.doctypeRoute && activeModule.value?.name === MASTERS),
              },
            ]
          : []),
      ],
    },
    // Switched off in Programme setup -> My Work: the whole section goes.
    ...(myWorkOn.value
      ? [
          {
            label: t('My work'),
            items: [
              {
                label: t('My Work'),
                icon: moduleIcon('clipboard-list'),
                to: { name: 'WorkOrders' },
                isActive: route.name === 'WorkOrders',
              },
            ],
          },
        ]
      : []),
  ]

  // Overview mirrors the Desk chw-dashboard page, which is privileged-only
  // (Administrator/System Manager/Program Coordinator) on the backend -
  // hidden here rather than shown and then throwing a Permission Error once
  // opened. Its whole section goes with it, so CHWs see no empty heading.
  if (userContextResource.data?.is_privileged) {
    sectionList.push({
      label: t('Administration'),
      items: [
        {
          label: t('Overview'),
          icon: moduleIcon('bar-chart-2'),
          to: { name: 'Overview' },
          isActive: route.name === 'Overview',
        },
        {
          label: t('Programme setup'),
          icon: moduleIcon('sliders'),
          to: { name: 'ProgrammeSetup' },
          isActive: route.name === 'ProgrammeSetup',
        },
      ],
    })
  }

  // The module's forms tree only belongs on its own list/form pages - Work
  // Orders, Overview and Home hide it. activeModule / sidebarTrail are left
  // untouched, so the same branch reappears when a form is opened again.
  if (activeModule.value && route.params.doctypeRoute) {
    const mod = activeModule.value
    const doctypes = mod.doctypes || []

    // Top level = forms no other form in this module connects down to
    // (Household profile). Everything else nests under its parent and only
    // appears once that parent is on the open branch (sidebarTrail). A
    // module whose forms have no connections at all stays a flat list.
    // Masters are one flat list: District, Taluk Block and Gram Panchayat
    // are connected to each other, but nesting them would hide two of the
    // three until the first is opened.
    const flat = mod.name === MASTERS
    const childRoutes = new Set(doctypes.flatMap((d) => childItemsOf(d).map((c) => c.route)))
    const roots = flat ? doctypes : doctypes.filter((d) => !childRoutes.has(d.route))
    const trail = sidebarTrail.value
    const items = []

    // Matching trail[depth] (not just "is on the trail") keeps a form with
    // two parents from expanding in both places - only the copy at the
    // position the user actually walked down to opens.
    const addLevel = (nodes, depth) => {
      for (const node of nodes) {
        const onBranch = trail[depth] === node.route
        items.push({
          label: t(node.label || node.doctype_name),
          icon: moduleIcon(node.icon || mod.icon),
          to: { name: 'DoctypeList', params: { doctypeRoute: node.route } },
          depth,
          isActive: onBranch && depth === trail.length - 1 && route.params.doctypeRoute === node.route,
        })
        if (onBranch && !flat) addLevel(childItemsOf(node), depth + 1)
      }
    }
    addLevel(roots.length ? roots : doctypes, 0)

    sectionList.push({ label: t(mod.label), items })
  }

  return sectionList
})
</script>
