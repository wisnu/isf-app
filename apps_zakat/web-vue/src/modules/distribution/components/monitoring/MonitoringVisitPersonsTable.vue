<script setup lang="ts">
import { Plus, Trash2 } from 'lucide-vue-next'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'

import type { PersonItem } from './types'

// Tabel editable "Nama + Unit Kerja/Bidang" (dipakai Pihak BPZIS & Pihak Mustahiq).
defineProps<{
  title: string
  readonly: boolean
}>()

const persons = defineModel<PersonItem[]>({ required: true })

function addPerson() {
  persons.value.push({ name: '', unit_field: '' })
}

function removePerson(idx: number) {
  persons.value.splice(idx, 1)
}
</script>

<template>
  <div>
    <div class="flex items-center justify-between mb-2">
      <h3 class="text-sm font-semibold text-foreground">{{ title }} <span class="text-red-500">*</span></h3>
      <Button
        v-if="!readonly"
        size="sm"
        variant="outline"
        @click="addPerson"
      >
        <Plus class="w-3.5 h-3.5 mr-1" /> Tambah
      </Button>
    </div>
    <div class="overflow-x-auto border border-border rounded-lg">
      <table class="w-full text-xs">
        <thead class="bg-muted border-b border-border">
          <tr>
            <th class="px-3 py-2 text-left font-medium">Nama</th>
            <th class="px-3 py-2 text-left font-medium">Unit Kerja/Bidang</th>
            <th v-if="!readonly" class="px-3 py-2 text-right font-medium w-12">Aksi</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-border">
          <tr v-if="persons.length === 0">
            <td :colspan="readonly ? 2 : 3" class="px-3 py-2 text-center text-muted-foreground italic">
              Belum ada pihak
            </td>
          </tr>
          <tr v-for="(person, idx) in persons" :key="idx">
            <td class="px-3 py-2">
              <Input class="w-full"
                v-model="person.name"
                :disabled="readonly"
                type="text"
                maxlength="100"
                placeholder="Nama..."
              />
            </td>
            <td class="px-3 py-2">
              <Input class="w-full"
                v-model="person.unit_field"
                :disabled="readonly"
                type="text"
                maxlength="100"
                placeholder="Unit..."
              />
            </td>
            <td v-if="!readonly" class="px-3 py-2 text-right">
              <button aria-label="Hapus baris"
                class="p-1 rounded hover:bg-muted transition-colors"
                @click="removePerson(idx)"
              >
                <Trash2 aria-hidden="true" class="w-3.5 h-3.5 text-red-500" />
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
