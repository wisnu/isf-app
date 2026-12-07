<script setup lang="ts">
import { ChevronRight, LayoutGrid } from 'lucide-vue-next'
import { computed } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import Card from '@/shared/components/Card.vue'
import { DOMAIN_MAP } from '@/shared/constants/domains'
import type { DomainId, NavGroup, NavItem } from '@/shared/constants/domains'

import CountKpiCard from './CountKpiCard.vue'
import type { ModuleKpi } from './types'

/**
 * Halaman awal modul: KPI hitungan (per kartu dimuat independen) + akses cepat
 * ke menu modul yang dimiliki user. Semua elemen di-gate dengan `auth.menus`.
 */
const props = defineProps<{
  domain: DomainId
  kpis: ModuleKpi[]
}>()

const auth = useAuthStore()
const config = computed(() => DOMAIN_MAP[props.domain])

function canSee(item: NavItem): boolean {
  if (item.branch_access === 'all' && auth.user?.branch_access !== 'all') return false
  return !item.menu_key || auth.hasMenu(item.menu_key)
}

const visibleKpis = computed(() => props.kpis.filter(k => auth.hasMenu(k.menu_key)))

interface ShortcutGroup {
  group: NavGroup
  items: NavItem[]
}

const shortcutGroups = computed<ShortcutGroup[]>(() =>
  config.value.groups
    .filter(g => g.id !== 'dashboard')
    .map(g => ({
      group: g,
      items: g.items.filter((i): i is NavItem => 'to' in i && Boolean(i.menu_key) && canSee(i)),
    }))
    .filter(g => g.items.length > 0),
)

const greeting = computed(() => {
  const h = new Date().getHours()
  if (h < 11) return 'Selamat pagi'
  if (h < 15) return 'Selamat siang'
  if (h < 18) return 'Selamat sore'
  return 'Selamat malam'
})
</script>

<template>
  <div class="space-y-6">
    <!-- Header -->
    <header class="flex flex-wrap items-center gap-4">
      <span class="w-12 h-12 rounded-2xl grid place-items-center bg-blue-600 text-white shadow-sm shrink-0">
        <component :is="config.icon" class="w-6 h-6" :stroke-width="1.8" aria-hidden="true" />
      </span>
      <div class="min-w-0">
        <p class="text-xs text-muted">
          {{ greeting }}<template v-if="auth.user">, {{ auth.user.name || auth.user.username }}</template>
        </p>
        <h1 class="text-2xl font-bold tracking-tight">Dashboard {{ config.label }}</h1>
        <p class="text-sm text-muted">{{ config.sub }}</p>
      </div>
    </header>

    <!-- KPI -->
    <section v-if="visibleKpis.length > 0" aria-label="Ringkasan">
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        <CountKpiCard v-for="kpi in visibleKpis" :key="kpi.label" :kpi="kpi" />
      </div>
    </section>

    <!-- Akses cepat -->
    <section v-if="shortcutGroups.length > 0" aria-labelledby="shortcut-heading" class="space-y-3">
      <h2 id="shortcut-heading" class="flex items-center gap-2 text-sm font-semibold">
        <LayoutGrid class="w-4 h-4 text-muted" aria-hidden="true" />
        Akses Cepat
      </h2>
      <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        <Card v-for="{ group, items } in shortcutGroups" :key="group.id" class="p-4">
          <div class="flex items-center gap-2 mb-2">
            <component :is="group.icon" class="w-4 h-4 text-blue-600 dark:text-blue-300" aria-hidden="true" />
            <h3 class="text-sm font-semibold">{{ group.label }}</h3>
            <span class="ml-auto text-2xs text-muted tabular-nums">{{ items.length }} menu</span>
          </div>
          <ul class="divide-y divide-border">
            <li v-for="item in items" :key="item.to">
              <RouterLink
                :to="item.to"
                class="group flex items-center justify-between gap-2 py-1.5 text-sm text-foreground hover:text-blue-600 dark:hover:text-blue-300"
              >
                <span class="truncate">{{ item.label }}</span>
                <ChevronRight class="w-3.5 h-3.5 text-muted shrink-0 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
              </RouterLink>
            </li>
          </ul>
        </Card>
      </div>
    </section>

    <!-- Tanpa akses -->
    <Card v-if="visibleKpis.length === 0 && shortcutGroups.length === 0" class="p-8 text-center">
      <p class="text-sm font-medium">Belum ada menu yang dapat diakses di modul ini.</p>
      <p class="text-xs text-muted mt-1">Hubungi administrator untuk penambahan hak akses (berlaku setelah logout + login).</p>
    </Card>
  </div>
</template>
