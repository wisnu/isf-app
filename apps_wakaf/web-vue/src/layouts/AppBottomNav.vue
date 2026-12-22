<script setup lang="ts">
import { LayoutDashboard, Menu, ShieldCheck, UserRound } from 'lucide-vue-next'
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import type { Component } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { useSidebarStore } from '@/app/stores/sidebar.store'
import type { MenuKey } from '@/shared/constants/menu-keys'

const auth = useAuthStore()
const sidebar = useSidebarStore()
const route = useRoute()

// Dashboard pertama yang dimiliki user (urutan prioritas sesuai specs B6).
const DASHBOARDS: { key: MenuKey; name: string }[] = [
  { key: 'dashboard.overview', name: 'dashboard' },
  { key: 'dashboard.consolidated', name: 'dashboard-consolidated' },
  { key: 'dashboard.finance', name: 'dashboard-finance' },
  { key: 'dashboard.distribution', name: 'dashboard-distribution' },
  { key: 'dashboard.collection', name: 'dashboard-collection' },
]
const AUTHORIZATION_KEY: MenuKey = 'finance.monitoring.authorization'

const homeRoute = computed(() => DASHBOARDS.find((d) => auth.hasMenu(d.key) && (d.key !== 'dashboard.consolidated' || auth.user?.branch_access === 'all'))?.name ?? null)
const canAuthorize = computed(() => auth.hasMenu(AUTHORIZATION_KEY))

const isHomeActive = computed(() => DASHBOARDS.some((d) => d.name === route.name))
const isAuthActive = computed(() => route.name === 'finance-monitoring-authorization')
const isProfileActive = computed(() => route.name === 'profile-password' || route.name === 'profile-security')

const itemClass = (active: boolean) => [
  'flex flex-col items-center justify-center gap-0.5 min-h-[44px] min-w-[44px] flex-1 rounded-lg text-2xs font-semibold transition-colors',
  active ? 'text-primary dark:text-blue-300' : 'text-muted hover:text-foreground',
]

interface ItemDef { label: string; icon: Component }
const items: Record<'home' | 'auth' | 'menu' | 'profile', ItemDef> = {
  home: { label: 'Beranda', icon: LayoutDashboard },
  auth: { label: 'Otorisasi', icon: ShieldCheck },
  menu: { label: 'Menu', icon: Menu },
  profile: { label: 'Profil', icon: UserRound },
}
</script>

<template>
  <nav
    aria-label="Navigasi bawah"
    class="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-surface pb-[env(safe-area-inset-bottom)]"
  >
    <ul class="flex items-stretch h-14 px-2">
      <li v-if="homeRoute" class="flex flex-1">
        <router-link
          :to="{ name: homeRoute }"
          :class="itemClass(isHomeActive)"
          :aria-current="isHomeActive ? 'page' : undefined"
        >
          <component :is="items.home.icon" class="w-5 h-5" aria-hidden="true" />
          <span>{{ items.home.label }}</span>
        </router-link>
      </li>
      <li v-if="canAuthorize" class="flex flex-1">
        <router-link
          :to="{ name: 'finance-monitoring-authorization' }"
          :class="itemClass(isAuthActive)"
          :aria-current="isAuthActive ? 'page' : undefined"
        >
          <component :is="items.auth.icon" class="w-5 h-5" aria-hidden="true" />
          <span>{{ items.auth.label }}</span>
        </router-link>
      </li>
      <li class="flex flex-1">
        <button
          type="button"
          :class="itemClass(false)"
          :aria-expanded="sidebar.mobileOpen"
          @click="sidebar.openMobile()"
        >
          <component :is="items.menu.icon" class="w-5 h-5" aria-hidden="true" />
          <span>{{ items.menu.label }}</span>
        </button>
      </li>
      <li class="flex flex-1">
        <router-link
          :to="{ name: 'profile-password' }"
          :class="itemClass(isProfileActive)"
          :aria-current="isProfileActive ? 'page' : undefined"
        >
          <component :is="items.profile.icon" class="w-5 h-5" aria-hidden="true" />
          <span>{{ items.profile.label }}</span>
        </router-link>
      </li>
    </ul>
  </nav>
</template>
