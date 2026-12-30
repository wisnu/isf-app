<script setup lang="ts">
import { Bell, ChevronRight, KeyRound, LogOut, Menu, ShieldCheck } from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import { useSidebarStore } from '@/app/stores/sidebar.store'
import { usePushPromptStore } from '@/app/stores/push-prompt.store'
import ExportsMenu from '@/layouts/ExportsMenu.vue'
import GuideMenu from '@/layouts/GuideMenu.vue'
import { useBreakpoint } from '@/shared/composables/useBreakpoint'
import { dmyShort } from '@/shared/utils/date'

const auth = useAuthStore()
const sidebar = useSidebarStore()
const pushPrompt = usePushPromptStore()
const { isDesktop } = useBreakpoint()

// Hamburger: desktop toggle collapse, HP buka drawer
const menuExpanded = computed(() => (isDesktop.value ? !sidebar.collapsed : sidebar.mobileOpen))
const menuLabel = computed(() => (isDesktop.value ? (sidebar.collapsed ? 'Buka sidebar' : 'Tutup sidebar') : 'Buka menu navigasi'))

function onMenuClick() {
  if (isDesktop.value) sidebar.toggle()
  else sidebar.openMobile()
}
const route = useRoute()
const router = useRouter()

// ── Breadcrumb ────────────────────────────────────────────────────────────────
// Routes carry meta.breadcrumb?: string[] for explicit crumbs.
// Fallback: derive from meta.title split by parent inference.

const breadcrumbs = computed<string[]>(() => {
  const explicit = route.meta.breadcrumb
  if (explicit?.length) return explicit

  const title = (route.meta.title as string | undefined) ?? ''
  if (!title) return []

  // Infer parent from route name pattern:
  // e.g. "finance-transactions-general-create" → parent "Transaksi Umum", child "Input Transaksi Umum"
  const name = String(route.name ?? '')

  // Group mappings: route-name prefix → human label
  const parentMap: Record<string, string> = {
    'dashboard':                       'Dashboard',
    'finance-coa':                     'Master Data',
    'finance-cash':                    'Master Data',
    'finance-bank':                    'Master Data',
    'finance-petty-cash':              'Master Data',
    'finance-master':                  'Master Data',
    'finance-budget':                  'Anggaran',
    'finance-transactions':            'Transaksi',
    'finance-upload':                  'Upload',
    'finance-reports':                 'Laporan',
    'finance-monitoring':              'Monitoring',
    'appadmin':                        'Pengaturan Akses',
    'profile':                         'Profil',
    'exports':                         'Unduhan',
  }

  let parent: string | null = null
  for (const [prefix, label] of Object.entries(parentMap)) {
    if (name === prefix || name.startsWith(prefix + '-')) {
      parent = label
      break
    }
  }

  if (!parent || parent === title) return [title]
  return [parent, title]
})

// ── Today's date ──────────────────────────────────────────────────────────────

const todayLabel = computed(() => dmyShort())

// ── User info ─────────────────────────────────────────────────────────────────

const displayName = computed(() => auth.user?.name ?? '')
const username = computed(() => auth.user?.username ?? '')

const userInitials = computed(() => {
  const parts = displayName.value.trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return '?'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
})

// Role label: pick the first role or show generic
const roleLabel = computed(() => {
  const roles = auth.user?.roles ?? []
  if (!roles.length) return 'Pengguna'
  // map common role codes to display labels
  const roleLabels: Record<string, string> = {
    ACC: 'Admin Akuntansi',
    KEU: 'Staf Keuangan',
    ADM: 'Administrator',
    DIST: 'Distribusi',
    SPVDIST: 'Supervisor Distribusi',
  }
  return roleLabels[roles[0]] ?? roles[0]
})

// ── User dropdown ─────────────────────────────────────────────────────────────

const dropdownOpen = shallowRef(false)

function toggleDropdown() {
  dropdownOpen.value = !dropdownOpen.value
}

function closeDropdown() {
  dropdownOpen.value = false
}

function goChangePassword() {
  closeDropdown()
  router.push({ name: 'profile-password' })
}

function goSecurity() {
  closeDropdown()
  router.push({ name: 'profile-security' })
}

function openPushSettings() {
  closeDropdown()
  pushPrompt.show('settings')
}

async function doLogout() {
  closeDropdown()
  await auth.logout()
  router.push({ name: 'login' })
}

function onDocumentClick(e: MouseEvent) {
  const target = e.target as HTMLElement
  if (!target.closest('[data-user-menu]')) {
    closeDropdown()
  }
}

onMounted(() => document.addEventListener('click', onDocumentClick, true))
onBeforeUnmount(() => document.removeEventListener('click', onDocumentClick, true))
</script>

<template>
  <header
    class="flex items-center shrink-0 h-14 border-b border-border bg-background/95 backdrop-blur-md px-4 gap-3"
  >
    <!-- LEFT: hamburger + breadcrumb (static, not flex-1) -->
    <div class="flex items-center gap-3 min-w-0">
      <!-- Sidebar toggle -->
      <button :aria-label="menuLabel"
        :aria-expanded="menuExpanded"
        v-if="auth.user"
        data-guide="shell.menu-toggle"
        type="button"
        class="w-8 h-8 grid place-items-center rounded-[9px] border border-border bg-surface text-muted
               hover:bg-surface-muted hover:border-border-strong transition-all shrink-0"
        :title="menuLabel"
        @click="onMenuClick"
      >
        <Menu aria-hidden="true" class="w-4 h-4" />
      </button>

      <!-- Breadcrumb -->
      <!-- Breadcrumb satu baris: hanya konteks lokasi. Judul halaman (H1) ada di konten
           (PageHeader) — jangan diulang di sini agar judul tidak tampil dobel. -->
      <nav v-if="breadcrumbs.length" aria-label="Breadcrumb" class="flex items-center gap-1.5 min-w-0 text-sm">
        <template v-for="(crumb, idx) in breadcrumbs" :key="crumb">
          <ChevronRight v-if="idx > 0" class="w-3.5 h-3.5 text-subtle shrink-0" aria-hidden="true" />
          <span
            :class="idx === breadcrumbs.length - 1 ? 'font-semibold text-foreground truncate' : 'text-muted truncate max-sm:hidden'"
            :aria-current="idx === breadcrumbs.length - 1 ? 'page' : undefined"
          >
            {{ crumb }}
          </span>
        </template>
      </nav>
    </div>

    <!-- RIGHT: date + user -->
    <div v-if="auth.user" class="ml-auto flex items-center gap-2 shrink-0">
      <span class="hidden sm:block text-xs text-muted font-semibold tabular-nums">{{ todayLabel }}</span>
      <GuideMenu />
      <ExportsMenu />
      <div class="hidden sm:block w-px h-5 bg-slate-200" aria-hidden="true" />

      <!-- User chip -->
      <div class="relative" data-user-menu data-guide="shell.user-menu">
        <button
          type="button"
          class="flex items-center gap-2 px-2 py-1.5 rounded-[10px] border border-border bg-surface hover:bg-surface-muted transition-all"
          :title="displayName"
          :aria-label="`Menu akun ${displayName}`"
          aria-haspopup="menu"
          :aria-expanded="dropdownOpen"
          @click="toggleDropdown"
        >
          <div class="w-7 h-7 rounded-full bg-blue-600 grid place-items-center shrink-0">
            <span class="text-2xs font-extrabold text-white leading-none">{{ userInitials }}</span>
          </div>
          <div class="hidden sm:flex flex-col items-start leading-none">
            <span class="text-xs font-bold text-foreground truncate max-w-[110px]">{{ displayName }}</span>
            <span class="text-2xs text-subtle truncate max-w-[110px] mt-0.5">{{ roleLabel }}</span>
          </div>
        </button>

        <!-- Dropdown -->
        <div
          v-if="dropdownOpen"
          class="absolute right-0 top-full mt-2 w-44 bg-surface border border-border rounded-xl shadow-lg z-50 py-1 overflow-hidden"
          role="menu"
        >
          <button
            type="button"
            class="flex items-center gap-2.5 w-full text-left px-4 py-2.5 text-xs text-foreground hover:bg-surface-muted transition-colors"
            role="menuitem"
            @click="goChangePassword"
          >
            <KeyRound class="w-3.5 h-3.5 shrink-0 text-subtle" />
            <span>Ubah Password</span>
          </button>
          <button
            type="button"
            class="flex items-center gap-2.5 w-full text-left px-4 py-2.5 text-xs text-foreground hover:bg-surface-muted transition-colors"
            role="menuitem"
            @click="goSecurity"
          >
            <ShieldCheck class="w-3.5 h-3.5 shrink-0 text-subtle" />
            <span>Keamanan &amp; Perangkat</span>
          </button>
          <button
            v-if="pushPrompt.eligible"
            type="button"
            class="flex items-center gap-2.5 w-full text-left px-4 py-2.5 text-xs text-foreground hover:bg-surface-muted transition-colors"
            role="menuitem"
            @click="openPushSettings"
          >
            <Bell class="w-3.5 h-3.5 shrink-0 text-subtle" />
            <span>Notifikasi Otorisasi</span>
          </button>
          <div class="my-1 border-t border-border" aria-hidden="true" />
          <button
            type="button"
            class="flex items-center gap-2.5 w-full text-left px-4 py-2.5 text-xs text-foreground hover:bg-surface-muted transition-colors"
            role="menuitem"
            @click="doLogout"
          >
            <LogOut class="w-3.5 h-3.5 shrink-0 text-subtle" />
            <span>Keluar</span>
          </button>
        </div>
      </div>
    </div>
  </header>
</template>
