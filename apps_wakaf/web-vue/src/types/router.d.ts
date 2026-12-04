import 'vue-router'

import type { DomainId } from '@/shared/constants/domains'
import type { MenuKey } from '@/shared/constants/menu-keys'

// Meta route bertipe: `menu_key` harus ada di MENU_KEYS — typo gagal di `vue-tsc`
// (asersi `'…' as MenuKey` lama tidak pernah memeriksa apa pun).
declare module 'vue-router' {
  interface RouteMeta {
    title?: string
    menu_key?: MenuKey
    domain?: DomainId
    public?: boolean
    branch_access?: 'all'
    breadcrumb?: string[]
  }
}
