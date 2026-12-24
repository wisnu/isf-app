<script setup lang="ts">
import { ChevronRight, Star } from 'lucide-vue-next'
import { computed } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { useFavoritesStore } from '@/app/stores/favorites.store'
import Card from '@/shared/components/Card.vue'
import { DOMAIN_MAP } from '@/shared/constants/domains'
import type { DomainId, NavGroup, NavItem } from '@/shared/constants/domains'

import CountKpiCard from './CountKpiCard.vue'
import type { ModuleKpi } from './types'

/**
 * Halaman awal modul: KPI hitungan (per kartu dimuat independen) + akses
 * favorit (menu bertanda ★ di sidebar). Semua elemen di-gate dengan `auth.menus`.
 */
const props = defineProps<{
  domain: DomainId
  kpis: ModuleKpi[]
}>()

const auth = useAuthStore()
const favorites = useFavoritesStore()
const config = computed(() => DOMAIN_MAP[props.domain])

function canSee(item: NavItem): boolean {
  if (item.branch_access === 'all' && auth.user?.branch_access !== 'all') return false
  return !item.menu_key || auth.hasMenu(item.menu_key)
}

const visibleKpis = computed(() => props.kpis.filter(k => auth.hasMenu(k.menu_key)))

interface FavoriteItem extends NavItem {
  groupLabel: string
  groupIcon: NavGroup['icon']
}

// Hanya menu yang ditandai ★ (favorit) di modul ini & masih boleh diakses user.
const favoriteItems = computed<FavoriteItem[]>(() =>
  config.value.groups
    .filter(g => g.id !== 'dashboard')
    .flatMap(g =>
      g.items
        .filter((i): i is NavItem => 'to' in i && Boolean(i.menu_key) && canSee(i) && favorites.has(i.to))
        .map(i => ({ ...i, groupLabel: g.label, groupIcon: g.icon })),
    ),
)

const hasAnyMenu = computed(() =>
  config.value.groups.some(g => g.items.some(i => 'to' in i && Boolean(i.menu_key) && canSee(i))),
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
        <h1 class="text-xl font-bold tracking-tight">Dashboard {{ config.label }}</h1>
        <p class="text-sm text-muted">{{ config.sub }}</p>
      </div>
    </header>

    <!-- KPI -->
    <section v-if="visibleKpis.length > 0" aria-label="Ringkasan">
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        <CountKpiCard v-for="kpi in visibleKpis" :key="kpi.label" :kpi="kpi" />
      </div>
    </section>

    <!-- Konten khusus modul (mis. kanban) — tampil sebelum Akses Favorit -->
    <slot />

    <!-- Akses favorit -->
    <section v-if="hasAnyMenu" aria-labelledby="favorite-heading" class="space-y-3">
      <h2 id="favorite-heading" class="flex items-center gap-2 text-sm font-semibold">
        <Star class="w-4 h-4 text-amber-400 fill-amber-400" aria-hidden="true" />
        Akses Favorit
      </h2>
      <div v-if="favoriteItems.length > 0" class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
        <RouterLink
          v-for="item in favoriteItems"
          :key="item.to"
          :to="item.to"
          class="group flex items-center gap-3 rounded-xl border border-border bg-surface px-3.5 py-3 shadow-sm transition-colors
                 hover:border-blue-300 dark:hover:border-blue-500/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
        >
          <span class="w-8 h-8 rounded-lg grid place-items-center shrink-0 bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-300">
            <component :is="item.groupIcon" class="w-4 h-4" aria-hidden="true" />
          </span>
          <span class="min-w-0 flex-1">
            <span :title="item.label" class="block text-sm font-medium truncate group-hover:text-blue-600 dark:group-hover:text-blue-300">{{ item.label }}</span>
            <span class="block text-2xs text-muted truncate">{{ item.groupLabel }}</span>
          </span>
          <button
            type="button"
            class="p-1 rounded text-amber-400 hover:text-amber-500 shrink-0"
            :aria-label="`Hapus ${item.label} dari favorit`"
            title="Hapus dari favorit"
            @click.prevent.stop="favorites.toggle(item.to)"
          >
            <Star class="w-4 h-4 fill-current" aria-hidden="true" />
          </button>
        </RouterLink>
      </div>
      <Card v-else class="p-6 text-center">
        <p class="text-sm font-medium">Belum ada menu favorit.</p>
        <p class="text-xs text-muted mt-1">Klik ★ pada menu di sidebar untuk menampilkannya di sini.</p>
      </Card>
    </section>

    <!-- Tanpa akses -->
    <Card v-if="!hasAnyMenu" class="p-8 text-center">
      <p class="text-sm font-medium">Belum ada menu yang dapat diakses di modul ini.</p>
      <p class="text-xs text-muted mt-1">Hubungi administrator untuk penambahan hak akses (berlaku setelah logout + login).</p>
    </Card>
  </div>
</template>
