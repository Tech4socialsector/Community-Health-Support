import { useStorage } from '@vueuse/core'

// The desktop sidebar starts as a slim icon rail so pages get the width;
// the Collapse/expand button at its bottom opens it when needed. The choice
// is remembered per browser.
export const sidebarCollapsed = useStorage('chw-sidebar-collapsed', true)
