<script setup lang="ts">
import { Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { onMounted, ref, shallowRef } from 'vue'

import { api } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import type { MenuKey } from '@/shared/constants/menu-keys'

import ConfirmDeleteModal from '../../components/ConfirmDeleteModal.vue'
import { usePagedList } from '../../composables/usePagedList'
import { usePayrollSubmit } from '../../composables/usePayrollSubmit'
import { parseAmount, type VariableRow } from '../../types/payroll'

const MENU_KEY: MenuKey = 'hr.payroll.variables'
const API_BASE = '/api/hr/payroll/variables'

const toast = useToast()
const { canAdd, canEdit, canDelete } = usePermission(MENU_KEY)
const list = usePagedList<VariableRow>(API_BASE, () => ({}), 'variabel penggajian')
const submit = usePayrollSubmit()

const formOpen = shallowRef(false)
const formMode = shallowRef<'create' | 'edit'>('create')
const formError = shallowRef<string | null>(null)
const form = ref({ code: '', value: '', description: '' })

function openCreate() {
  formMode.value = 'create'
  formError.value = null
  form.value = { code: '', value: '', description: '' }
  formOpen.value = true
}
function openEdit(row: VariableRow) {
  formMode.value = 'edit'
  formError.value = null
  form.value = { code: row.code, value: String(row.value ?? ''), description: row.description ?? '' }
  formOpen.value = true
}

async function save() {
  const code = form.value.code.trim()
  if (!code) {
    formError.value = 'Kode variabel wajib diisi'
    toast.error(formError.value)
    return
  }
  const value = parseAmount(form.value.value)
  if (value === null) {
    formError.value = 'Nilai harus angka tidak negatif'
    toast.error(formError.value)
    return
  }
  const description = form.value.description.trim()
  const ok = await submit.run(
    () =>
      formMode.value === 'create'
        ? api.post(API_BASE, { code, value, description })
        : api.put(`${API_BASE}/${encodeURIComponent(code)}`, { code, value, description }),
    'Gagal mengajukan variabel penggajian',
  )
  if (ok) formOpen.value = false
  else formError.value = submit.error.value
}

const deleteTarget = ref<VariableRow | null>(null)
const deleteOpen = shallowRef(false)
function openDelete(row: VariableRow) {
  deleteTarget.value = row
  deleteOpen.value = true
}

onMounted(() => void list.load())
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[180px] max-w-xs">
          <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
          <Input v-model="list.search.value" size="sm" class="w-full pl-8" placeholder="Cari kode atau keterangan..." aria-label="Cari variabel" />
        </div>
        <Button v-if="canAdd" size="sm" class="ml-auto" @click="openCreate">
          <Plus aria-hidden="true" class="w-3.5 h-3.5" />
          Tambah Variabel
        </Button>
      </div>

      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="list.loading.value">Memuat...</template>
          <template v-else-if="list.total.value > 0">
            {{ (list.page.value - 1) * list.pageSize.value + 1 }}–{{ Math.min(list.page.value * list.pageSize.value, list.total.value) }} dari {{ list.total.value }} data
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="list.page.value"
          :total-pages="list.totalPages.value"
          :total="list.total.value"
          :page-size="list.pageSize.value"
          :loading="list.loading.value"
          @prev="list.prev"
          @next="list.next"
          @update:page-size="list.changePageSize"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium w-36">Kode</th>
              <th class="px-4 py-2 text-right font-medium w-40">Nilai</th>
              <th class="px-4 py-2 text-left font-medium">Keterangan</th>
              <th class="px-4 py-2 text-right font-medium w-28">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="list.loading.value">
              <td colspan="4" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!list.rows.value.length">
              <td colspan="4" class="px-4 py-8 text-center text-muted text-xs italic">Tidak ada data yang ditemukan.</td>
            </tr>
            <tr v-for="row in list.rows.value" :key="row.code" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.code }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ row.value ?? '—' }}</td>
              <td class="px-4 py-1 text-xs text-foreground">{{ row.description ?? '—' }}</td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1">
                  <button
                    v-if="canEdit"
                    type="button"
                    aria-label="Edit variabel"
                    title="Edit"
                    class="rounded p-1.5 text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    @click="openEdit(row)"
                  >
                    <Pencil aria-hidden="true" class="w-4 h-4" />
                  </button>
                  <button
                    v-if="canDelete"
                    type="button"
                    aria-label="Hapus variabel"
                    title="Hapus"
                    class="rounded p-1.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors"
                    @click="openDelete(row)"
                  >
                    <Trash2 aria-hidden="true" class="w-4 h-4" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <Modal v-model:open="formOpen" :title="`${formMode === 'create' ? 'Tambah' : 'Edit'} Variabel Penggajian`" size="md">
      <div class="space-y-4">
        <div v-if="formError" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ formError }}</div>
        <p class="text-xs text-muted">Variabel global (tipe G). Perubahan diajukan ke SPVGA dan berlaku setelah diotorisasi.</p>
        <div class="flex flex-col gap-1">
          <label for="pv-code" class="text-xs font-semibold text-muted uppercase tracking-wide">Kode <span class="text-red-500">*</span></label>
          <Input id="pv-code" v-model="form.code" maxlength="10" :disabled="formMode === 'edit'" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="pv-value" class="text-xs font-semibold text-muted uppercase tracking-wide">Nilai <span class="text-red-500">*</span></label>
          <Input id="pv-value" v-model="form.value" inputmode="decimal" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="pv-desc" class="text-xs font-semibold text-muted uppercase tracking-wide">Keterangan</label>
          <Input id="pv-desc" v-model="form.description" maxlength="60" />
        </div>
      </div>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="submit.saving.value" @click="formOpen = false">Batal</Button>
          <Button size="sm" :disabled="submit.saving.value" @click="save">{{ submit.saving.value ? 'Mengajukan...' : 'Ajukan' }}</Button>
        </div>
      </template>
    </Modal>

    <ConfirmDeleteModal
      v-if="deleteOpen && deleteTarget"
      title="Ajukan Penghapusan Variabel"
      :description="`Ajukan penghapusan variabel ${deleteTarget.code}? Berlaku setelah diotorisasi SPVGA.`"
      :path="`${API_BASE}/${encodeURIComponent(deleteTarget.code)}`"
      success-message="Diajukan, menunggu otorisasi SPVGA"
      @close="deleteOpen = false"
      @deleted="deleteOpen = false"
    />
  </div>
</template>
