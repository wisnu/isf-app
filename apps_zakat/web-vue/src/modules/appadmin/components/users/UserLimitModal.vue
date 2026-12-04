<script setup lang="ts">
import { ref, shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { LimitItem, UserListItem } from './types'

const props = defineProps<{ target: UserListItem; initialRows: LimitItem[] }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'saved'): void }>()

const JENIS_LIMIT_LABEL: Record<string, string> = {
  O: 'Limit Otorisasi Otomatis',
  T: 'Limit Transaksi',
}

const toast = useToast()
const limitRows = ref<LimitItem[]>(props.initialRows.map(r => ({ ...r })))
const savingLimit = shallowRef(false)

async function saveLimit() {
  savingLimit.value = true
  try {
    await api.put(`/api/appadmin/users/${props.target.user_id}/limits`, {
      limits: limitRows.value.map(r => ({ jenis_limit: r.jenis_limit, nilai_limit: r.nilai_limit })),
    })
    toast.success('Limit transaksi berhasil disimpan')
    emit('saved')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menyimpan limit')
  } finally {
    savingLimit.value = false
  }
}
</script>

<template>
  <Modal max-width="max-w-md" @close="emit('close')">
    <template #header>
      <h2 class="text-base font-semibold">Ubah Limit Transaksi</h2>
    </template>

    <div class="space-y-3">
      <div class="rounded bg-surface-50 px-3 py-2 text-sm">
        <span class="text-muted text-xs">User:</span>
        <span class="ml-2 font-mono font-medium">{{ target.user_id }}</span>
        <span class="ml-2 text-xs text-muted">{{ target.display_name }}</span>
      </div>

      <p class="text-xs text-muted">
        Jika <strong>Nilai Limit &gt; 0</strong>, transaksi di bawah nilai ini akan diotorisasi otomatis.
        Nilai <strong>0</strong> = semua transaksi selalu butuh persetujuan supervisor.
      </p>

      <table class="w-full text-sm border border-border rounded">
        <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-50 border-b border-border">
          <tr>
            <th class="px-3 py-2 text-left">Jenis Limit</th>
            <th class="px-3 py-2 text-right">Nilai Limit (Rp)</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(lim, i) in limitRows" :key="lim.jenis_limit" class="border-t border-border">
            <td class="px-3 py-2 text-xs">
              {{ JENIS_LIMIT_LABEL[lim.jenis_limit] ?? lim.jenis_limit }}
            </td>
            <td class="px-3 py-2">
              <Input size="sm" class="w-full text-right"
                v-model.number="limitRows[i].nilai_limit"
                type="number"
                min="0"
                step="1000000"
              />
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" @click="emit('close')">Batal</Button>
        <Button variant="success" :disabled="savingLimit" @click="saveLimit">
          {{ savingLimit ? 'Menyimpan...' : 'Simpan Limit' }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
