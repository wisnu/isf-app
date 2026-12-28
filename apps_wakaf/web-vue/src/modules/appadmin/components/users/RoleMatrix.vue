<script setup lang="ts">
import { Check, Info, ShieldCheck, TriangleAlert } from 'lucide-vue-next'
import { computed } from 'vue'

interface RoleOption { role_id: string; role_name: string }

/**
 * Pemilih role berbentuk matriks Fungsi × Level.
 * Role `SPV<X>` otomatis dipasangkan dengan `<X>` bila keduanya ada; role tanpa
 * pasangan tampil sebagai chip di "Role lain". Tidak ada daftar fungsi yang di-hardcode.
 */
const props = defineProps<{
  roles: RoleOption[]
  /** Role awal (mode koreksi) — dipakai untuk menandai tambah/cabut. Kosongkan di mode tambah. */
  initial?: string[]
}>()
const model = defineModel<string[]>({ required: true })

/** Role berdampak luas — diberi tanda peringatan. */
const SENSITIVE_ROLES = new Set(['ADM', 'SPVADM', 'MIGRASI'])
const SPV_PREFIX = 'SPV'

interface RolePair { key: string; label: string; staff: RoleOption; spv: RoleOption }

function titleCase(s: string): string {
  return s.toLowerCase().replace(/(^|[\s/(-])(\p{L})/gu, (_, sep: string, ch: string) => sep + ch.toUpperCase())
}

const grouped = computed(() => {
  const byId = new Map(props.roles.map(r => [r.role_id, r]))
  const paired = new Set<string>()
  const pairs: RolePair[] = []
  for (const r of props.roles) {
    if (!r.role_id.startsWith(SPV_PREFIX)) continue
    const staff = byId.get(r.role_id.slice(SPV_PREFIX.length))
    if (!staff) continue
    paired.add(r.role_id)
    paired.add(staff.role_id)
    const label = r.role_name.replace(/^supervisor\s+/i, '').trim() || staff.role_name
    pairs.push({ key: staff.role_id, label: titleCase(label), staff, spv: r })
  }
  pairs.sort((a, b) => a.label.localeCompare(b.label))
  const others = props.roles.filter(r => !paired.has(r.role_id))
  return { pairs, others }
})

const selected = computed(() => new Set(model.value))
const initialSet = computed(() => new Set(props.initial ?? []))
const isEdit = computed(() => props.initial !== undefined)

const added = computed(() => model.value.filter(id => !initialSet.value.has(id)).length)
const removed = computed(() => [...initialSet.value].filter(id => !selected.value.has(id)).length)

type ChangeState = 'added' | 'removed' | null
function changeOf(id: string): ChangeState {
  if (!isEdit.value) return null
  const now = selected.value.has(id)
  const before = initialSet.value.has(id)
  if (now && !before) return 'added'
  if (!now && before) return 'removed'
  return null
}

function toggle(id: string) {
  model.value = selected.value.has(id) ? model.value.filter(x => x !== id) : [...model.value, id]
}

function isPairSensitive(p: RolePair): boolean {
  return SENSITIVE_ROLES.has(p.staff.role_id) || SENSITIVE_ROLES.has(p.spv.role_id)
}

const cellBase =
  'relative flex w-full items-center gap-1.5 rounded border px-2.5 py-1.5 text-left text-xs transition focus:outline-none focus-visible:ring-2 focus-visible:ring-primary'
const cellOn = 'border-blue-300 bg-blue-50 text-blue-700 dark:border-blue-500/40 dark:bg-blue-500/15 dark:text-blue-300'
const cellOff = 'border-border bg-surface text-secondary hover:bg-surface-muted'
</script>

<template>
  <div>
    <div class="mb-1.5 flex items-center justify-between gap-2">
      <span class="flex items-center gap-1 text-xs font-medium text-muted">
        <ShieldCheck class="h-3.5 w-3.5" />
        Role Pengguna
      </span>
      <span class="text-2xs text-muted">
        <strong class="text-foreground">{{ model.length }}</strong> dipilih
        <template v-if="isEdit && (added || removed)">
          ·
          <span v-if="added" class="text-green-600 dark:text-green-400">+{{ added }}</span>
          <span v-if="removed" class="ml-1 text-red-600 dark:text-red-400">−{{ removed }}</span>
        </template>
      </span>
    </div>

    <div class="space-y-3 rounded border border-border p-3">
      <p v-if="roles.length === 0" class="text-xs text-muted">Tidak ada role tersedia</p>

      <!-- Matriks Fungsi × Level -->
      <div v-if="grouped.pairs.length" class="grid grid-cols-[minmax(0,1fr)_minmax(0,9rem)_minmax(0,9rem)] items-center gap-x-2 gap-y-1.5">
        <span class="text-2xs font-semibold uppercase tracking-wide text-muted">Fungsi</span>
        <span class="text-2xs font-semibold uppercase tracking-wide text-muted">Staff</span>
        <span class="text-2xs font-semibold uppercase tracking-wide text-muted">Supervisor</span>

        <template v-for="p in grouped.pairs" :key="p.key">
          <span class="flex items-center gap-1 truncate text-xs text-foreground" :title="p.label">
            {{ p.label }}
            <TriangleAlert v-if="isPairSensitive(p)" class="h-3.5 w-3.5 shrink-0 text-amber-500" aria-label="Role sensitif" />
          </span>
          <button
            v-for="r in [p.staff, p.spv]"
            :key="r.role_id"
            type="button"
            role="checkbox"
            :aria-checked="selected.has(r.role_id)"
            :title="r.role_name"
            :class="[cellBase, selected.has(r.role_id) ? cellOn : cellOff]"
            @click="toggle(r.role_id)"
          >
            <span
              class="flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-sm border"
              :class="selected.has(r.role_id) ? 'border-blue-600 bg-blue-600 text-white dark:border-blue-400 dark:bg-blue-400' : 'border-border-strong'"
            >
              <Check v-if="selected.has(r.role_id)" class="h-3 w-3" />
            </span>
            <span class="truncate font-mono" :class="changeOf(r.role_id) === 'removed' && 'line-through opacity-70'">{{ r.role_id }}</span>
            <span v-if="changeOf(r.role_id) === 'added'" class="ml-auto text-2xs font-semibold text-green-600 dark:text-green-400">baru</span>
            <span v-else-if="changeOf(r.role_id) === 'removed'" class="ml-auto text-2xs font-semibold text-red-600 dark:text-red-400">dicabut</span>
          </button>
        </template>
      </div>

      <!-- Role tanpa pasangan -->
      <div v-if="grouped.others.length">
        <p v-if="grouped.pairs.length" class="mb-1.5 text-2xs font-semibold uppercase tracking-wide text-muted">Role lain</p>
        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="r in grouped.others"
            :key="r.role_id"
            type="button"
            role="checkbox"
            :aria-checked="selected.has(r.role_id)"
            :class="[cellBase, '!w-auto rounded-full', selected.has(r.role_id) ? cellOn : cellOff]"
            @click="toggle(r.role_id)"
          >
            <Check v-if="selected.has(r.role_id)" class="h-3 w-3" />
            <span class="font-mono" :class="changeOf(r.role_id) === 'removed' && 'line-through opacity-70'">{{ r.role_id }}</span>
            <span class="text-muted">{{ titleCase(r.role_name) }}</span>
            <TriangleAlert v-if="SENSITIVE_ROLES.has(r.role_id)" class="h-3.5 w-3.5 text-amber-500" aria-label="Role sensitif" />
            <span v-if="changeOf(r.role_id) === 'added'" class="text-2xs font-semibold text-green-600 dark:text-green-400">baru</span>
            <span v-else-if="changeOf(r.role_id) === 'removed'" class="text-2xs font-semibold text-red-600 dark:text-red-400">dicabut</span>
          </button>
        </div>
      </div>
    </div>

    <p v-if="roles.length && model.length === 0" class="mt-1.5 flex items-center gap-1 text-xs text-amber-600 dark:text-amber-400">
      <TriangleAlert class="h-3.5 w-3.5" />
      User tanpa role tidak akan melihat menu apa pun.
    </p>
    <p v-else-if="isEdit && (added || removed)" class="mt-1.5 flex items-center gap-1 text-xs text-muted">
      <Info class="h-3.5 w-3.5" />
      Perubahan role berlaku setelah user logout lalu login ulang.
    </p>
  </div>
</template>
