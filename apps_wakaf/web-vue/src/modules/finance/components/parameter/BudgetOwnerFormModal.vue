<script setup lang="ts">
import { computed, onMounted, reactive, ref, shallowRef } from 'vue'
import { X } from 'lucide-vue-next'

import Button from '@/shared/components/Button.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import type { OwnerRow, RevisionContext } from '@/types/budget-owner'

interface LookupItem { owner_id: number; owner_code: string; owner_name: string; is_detail: string }
interface SelectOption { value: string; label: string }

const props = defineProps<{
  mode: 'create' | 'edit'
  initialData: OwnerRow | null
  /** Bila diisi: kirim ulang submission REJECTED lewat PUT save-and-submit/{id}. */
  revision?: RevisionContext | null
}>()

const emit = defineEmits<{ close: []; saved: [] }>()

const BASE = '/api/finance/master/parameter/budget-owner'
const SUBMIT = '/api/finance/monitoring/authorization/save-and-submit'

const toast      = useToast()
const submitting = shallowRef(false)
const formError  = shallowRef<string | null>(null)
const parentOpts = ref<SelectOption[]>([])

const form = reactive({
  owner_code:      '',
  owner_name:      '',
  is_detail:       'F' as 'F' | 'T',
  parent_owner_id: '' as string,
  status:          'A' as 'A' | 'N',
})

const title = computed(() => {
  const base = props.mode === 'create' ? 'Tambah Pemilik Anggaran' : 'Ubah Pemilik Anggaran'
  return props.revision ? `${base} — Kirim Ulang` : base
})

function fillFrom(r: Partial<OwnerRow>) {
  if (r.owner_code !== undefined) form.owner_code = r.owner_code
  if (r.owner_name !== undefined) form.owner_name = r.owner_name
  if (r.is_detail !== undefined) form.is_detail = r.is_detail as 'F' | 'T'
  if (r.parent_owner_id !== undefined) form.parent_owner_id = r.parent_owner_id ? String(r.parent_owner_id) : ''
  if (r.status !== undefined) form.status = r.status as 'A' | 'N'
}

function str(val: unknown): string { return typeof val === 'string' ? val : '' }

async function prefill() {
  if (props.initialData) fillFrom(props.initialData)
  const rev = props.revision
  if (!rev) return
  const pl = rev.payload
  if (props.mode === 'create') {
    form.owner_code = str(pl.owner_code)
    form.owner_name = str(pl.owner_name)
    form.is_detail = pl.is_detail === 'T' ? 'T' : 'F'
    form.parent_owner_id = pl.parent_owner_id ? String(pl.parent_owner_id) : ''
    form.status = pl.status === 'N' ? 'N' : 'A'
    return
  }
  // Revisi edit: ambil data owner terkini untuk field yang tidak bisa diubah, lalu timpa dengan isi revisi.
  try {
    const cur = await api.get<OwnerRow>(`${BASE}/${Number(pl.owner_id)}`)
    fillFrom(cur)
  } catch {
    const before = pl.before && typeof pl.before === 'object' ? (pl.before as Record<string, unknown>) : {}
    form.owner_code = str(before.owner_code)
  }
  form.owner_name = str(pl.owner_name)
  form.status = pl.status === 'N' ? 'N' : 'A'
}

onMounted(async () => {
  await prefill()
  try {
    const res = await api.get<LookupItem[] | { data: LookupItem[] }>(`${BASE}/lookup`)
    const list = Array.isArray(res) ? res : (res?.data ?? [])
    parentOpts.value = list.map((item) => ({
      value: String(item.owner_id),
      label: `${item.owner_code} — ${item.owner_name}`,
    }))
  } catch {
    toast.error('Gagal memuat daftar pemilik induk')
  }
})

function validate(): string | null {
  if (props.mode === 'create' && !form.owner_code.trim()) return 'Kode Pemilik wajib diisi'
  if (!form.owner_name.trim()) return 'Nama Pemilik wajib diisi'
  if (props.mode === 'create' && form.is_detail === 'T' && !form.parent_owner_id) {
    return 'Pemilik Induk wajib dipilih untuk tipe Detail'
  }
  return null
}

function buildPayload(): Record<string, unknown> {
  if (props.mode === 'create') {
    return {
      action:          'create',
      owner_code:      form.owner_code.trim().toUpperCase(),
      owner_name:      form.owner_name.trim(),
      is_detail:       form.is_detail,
      parent_owner_id: form.is_detail === 'T' && form.parent_owner_id ? Number(form.parent_owner_id) : null,
      status:          form.status,
    }
  }
  const ownerId = props.revision ? Number(props.revision.payload.owner_id) : props.initialData!.owner_id
  return {
    action:     'edit',
    owner_id:   ownerId,
    owner_name: form.owner_name.trim(),
    status:     form.status,
  }
}

async function submit() {
  formError.value = null
  const err = validate()
  if (err) { formError.value = err; toast.error(err); return }

  submitting.value = true
  try {
    const payload = buildPayload()
    if (props.revision) {
      await api.put(`${SUBMIT}/${props.revision.submissionId}`, { payload })
    } else {
      await api.post(`${SUBMIT}/`, { entity_type: 'budget_owner', module: 'keuangan', payload })
    }
    toast.success(
      props.mode === 'create'
        ? 'Permintaan penambahan pemilik anggaran dikirim untuk otorisasi'
        : 'Permintaan perubahan pemilik anggaran dikirim untuk otorisasi',
    )
    emit('saved')
  } catch (e) {
    // 409 = masih ada perubahan tertunda untuk owner yang sama → tampilkan pesan server apa adanya.
    const msg = e instanceof ApiError ? e.message : 'Gagal mengirim permintaan'
    formError.value = msg
    toast.error(msg)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
    <div class="w-full max-w-2xl bg-background rounded-xl shadow-xl border border-border flex flex-col max-h-[90vh]">
      <div class="flex items-center justify-between px-6 py-4 border-b border-border shrink-0">
        <h2 class="text-sm font-semibold">{{ title }}</h2>
        <button type="button" class="text-muted-foreground hover:text-foreground" @click="emit('close')"><X class="w-4 h-4" /></button>
      </div>

      <div class="px-6 py-5 space-y-4 overflow-y-auto">
        <p class="rounded-md border border-border bg-muted/30 px-3 py-2 text-xs text-muted-foreground">
          Permintaan ini akan dikirim ke supervisor untuk otorisasi sebelum data berubah.
        </p>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div class="flex flex-col gap-1">
            <label class="text-xs font-medium text-muted">Kode Pemilik <span class="text-red-500">*</span></label>
            <input v-model="form.owner_code" :disabled="mode === 'edit'" type="text" maxlength="10"
              class="h-9 w-full rounded-lg px-2.5 text-xs border border-border bg-background focus:outline-none focus:ring-1 focus:ring-ring uppercase disabled:opacity-50 disabled:cursor-not-allowed"
              placeholder="mis. PRD" />
          </div>
          <div class="flex flex-col gap-1">
            <label class="text-xs font-medium text-muted">Nama Pemilik <span class="text-red-500">*</span></label>
            <input v-model="form.owner_name" type="text" maxlength="100"
              class="h-9 w-full rounded-lg px-2.5 text-xs border border-border bg-background focus:outline-none focus:ring-1 focus:ring-ring"
              placeholder="Nama lengkap pemilik anggaran" />
          </div>
        </div>

        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Tipe <span class="text-red-500">*</span></label>
          <div class="flex gap-4">
            <label class="flex items-center gap-1.5 text-xs cursor-pointer">
              <input v-model="form.is_detail" type="radio" value="F" :disabled="mode === 'edit'" class="disabled:cursor-not-allowed" /> Induk (Grup)
            </label>
            <label class="flex items-center gap-1.5 text-xs cursor-pointer">
              <input v-model="form.is_detail" type="radio" value="T" :disabled="mode === 'edit'" class="disabled:cursor-not-allowed" /> Detail (Leaf)
            </label>
          </div>
        </div>

        <div v-if="form.is_detail === 'T'" class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Pemilik Induk <span class="text-red-500">*</span></label>
          <SearchSelect v-model="form.parent_owner_id" :options="parentOpts" :disabled="mode === 'edit'" placeholder="Pilih pemilik induk..." class="disabled:opacity-50" />
        </div>

        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium text-muted">Status</label>
          <select v-model="form.status" class="h-9 w-full rounded-lg px-2.5 text-xs border border-border bg-background focus:outline-none focus:ring-1 focus:ring-ring">
            <option value="A">Aktif</option>
            <option value="N">Tidak Aktif</option>
          </select>
        </div>

        <div v-if="formError" class="rounded-md border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ formError }}</div>
      </div>

      <div class="flex justify-end gap-2 px-6 py-3 border-t border-border shrink-0">
        <Button variant="outline" size="sm" :disabled="submitting" @click="emit('close')">Batal</Button>
        <Button size="sm" :disabled="submitting" @click="submit">
          {{ submitting ? 'Mengirim...' : revision ? 'Kirim Ulang' : 'Kirim untuk Otorisasi' }}
        </Button>
      </div>
    </div>
  </div>
</template>
