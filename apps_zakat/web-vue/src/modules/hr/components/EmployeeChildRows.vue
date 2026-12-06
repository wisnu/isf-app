<script setup lang="ts">
import { Plus, Trash2 } from 'lucide-vue-next'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Select from '@/shared/components/Select.vue'

// Editor baris child profil karyawan (keluarga, pendidikan, riwayat, seminar): tambah & hapus baris.
export interface ChildColumn {
  key: string
  label: string
  type?: 'text' | 'date' | 'select'
  options?: { value: string | number; label: string }[]
  maxlength?: number
  required?: boolean
  placeholder?: string
}

type Row = Record<string, string | number | null>

const rows = defineModel<Row[]>({ required: true })
const props = defineProps<{ title: string; columns: ChildColumn[]; max: number; emptyLabel?: string }>()

function add() {
  if (rows.value.length >= props.max) return
  const row: Row = { id: null }
  for (const c of props.columns) row[c.key] = ''
  rows.value = [...rows.value, row]
}
function remove(index: number) {
  rows.value = rows.value.filter((_, i) => i !== index)
}
function setValue(index: number, key: string, value: string) {
  rows.value = rows.value.map((r, i) => (i === index ? { ...r, [key]: value } : r))
}
</script>

<template>
  <div class="rounded-xl border border-border bg-surface overflow-hidden">
    <div class="px-4 py-2 border-b border-border flex items-center justify-between">
      <h3 class="text-xs font-semibold text-muted uppercase tracking-wide">{{ title }}</h3>
      <Button size="sm" variant="outline" :disabled="rows.length >= max" @click="add">
        <Plus aria-hidden="true" class="w-3.5 h-3.5 mr-1" /> Tambah Baris
      </Button>
    </div>
    <p v-if="!rows.length" class="px-4 py-6 text-center text-xs italic text-muted">{{ emptyLabel ?? 'Belum ada data.' }}</p>
    <ul v-else class="divide-y divide-border">
      <li v-for="(row, i) in rows" :key="i" class="p-4">
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div v-for="c in columns" :key="c.key" class="flex flex-col gap-1">
            <span class="text-xs font-semibold text-muted uppercase tracking-wide">
              {{ c.label }} <span v-if="c.required" class="text-red-500">*</span>
            </span>
            <DateField
              v-if="c.type === 'date'"
              :model-value="(row[c.key] as string) ?? ''"
              @update:model-value="(v: string) => setValue(i, c.key, v)"
            />
            <Select
              v-else-if="c.type === 'select'"
              :model-value="row[c.key] ?? ''"
              :aria-label="c.label"
              @update:model-value="(v: unknown) => setValue(i, c.key, String(v ?? ''))"
            >
              <option value="">— Pilih —</option>
              <option v-for="o in c.options" :key="o.value" :value="String(o.value)">{{ o.label }}</option>
            </Select>
            <Input
              v-else
              :model-value="(row[c.key] as string) ?? ''"
              :maxlength="c.maxlength"
              :placeholder="c.placeholder"
              :aria-label="c.label"
              @update:model-value="(v: string) => setValue(i, c.key, v)"
            />
          </div>
        </div>
        <div class="mt-2 flex justify-end">
          <button
            type="button"
            :aria-label="`Hapus baris ${i + 1} ${title}`"
            class="inline-flex items-center gap-1 rounded px-2 py-1 text-xs text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors"
            @click="remove(i)"
          >
            <Trash2 aria-hidden="true" class="w-3.5 h-3.5" /> Hapus baris
          </button>
        </div>
      </li>
    </ul>
  </div>
</template>
