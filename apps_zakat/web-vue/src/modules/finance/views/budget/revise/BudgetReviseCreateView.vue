<script setup lang="ts">
import { ArrowLeft, CheckCircle2 } from 'lucide-vue-next'
import { onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import SearchSelect from '@/shared/components/SearchSelect.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

interface BudgetOwner { owner_id: string; owner_name: string }
interface Period { period_id: number; period_value: number }
interface SelectOption { value: string; label: string }
/** Hasil save-and-submit otorisasi (entity `budget`). */
interface SubmitResponse { submission_id: number; status: string; entity_type?: string }

const router = useRouter()
const toast = useToast()

const owners = ref<SelectOption[]>([])
const periods = ref<SelectOption[]>([])
const selectedOwner = ref('')
const selectedPeriod = ref('')
const ownersLoading = shallowRef(false)
const periodsLoading = shallowRef(false)

const budgetCode = shallowRef('')
const itemGroup = shallowRef('')
const itemName = shallowRef('')
const amount = shallowRef(0)
const saving = shallowRef(false)
const submission = ref<(SubmitResponse & { budget_code: string }) | null>(null)

function resetForm() {
  budgetCode.value = ''
  itemGroup.value = ''
  itemName.value = ''
  amount.value = 0
  submission.value = null
}

async function loadOwners() {
  ownersLoading.value = true
  try {
    const res = await api.get<{ data: BudgetOwner[] }>('/api/finance/budget/owners')
    owners.value = (res.data ?? []).map((o) => ({ value: o.owner_id, label: o.owner_name }))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar pemilik')
  } finally {
    ownersLoading.value = false
  }
}

async function loadPeriods() {
  if (!selectedOwner.value) return
  periodsLoading.value = true
  periods.value = []
  selectedPeriod.value = ''
  try {
    const res = await api.get<{ data: Period[] }>(`/api/finance/budget/periods/${selectedOwner.value}`)
    periods.value = (res.data ?? []).map((p) => ({ value: String(p.period_id), label: String(p.period_value) }))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat periode')
  } finally {
    periodsLoading.value = false
  }
}

watch(selectedOwner, () => { if (selectedOwner.value) loadPeriods() })

async function submit() {
  if (!selectedOwner.value) { toast.error('Pemilik Anggaran wajib dipilih'); return }
  if (!selectedPeriod.value) { toast.error('Periode wajib dipilih'); return }
  if (!budgetCode.value.trim()) { toast.error('Kode Budget wajib diisi'); return }
  if (!itemGroup.value.trim()) { toast.error('Kelompok Kegiatan wajib diisi'); return }
  if (!itemName.value.trim()) { toast.error('Rincian Kebutuhan wajib diisi'); return }
  if (amount.value <= 0) { toast.error('Nilai Anggaran harus lebih dari 0'); return }

  saving.value = true
  try {
    // Anggaran baru lewat otorisasi (TRANS038): data tercatat setelah disetujui supervisor.
    const res = await api.post<SubmitResponse>('/api/finance/budget/', {
      owner_id: Number(selectedOwner.value),
      period_id: Number(selectedPeriod.value),
      budget_code: budgetCode.value.trim(),
      item_group: itemGroup.value.trim(),
      item_name: itemName.value.trim(),
      amount: amount.value,
    })
    submission.value = { ...res, budget_code: budgetCode.value.trim() }
    toast.success(`Anggaran baru diajukan (submission #${res.submission_id}). Silakan diotorisasi.`)
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengajukan anggaran')
  } finally {
    saving.value = false
  }
}

onMounted(loadOwners)
</script>

<template>
  <div class="p-3 sm:p-4 space-y-3">
    <!-- Back button -->
    <div class="flex items-center gap-2">
      <button
        class="flex items-center gap-1 rounded px-2 py-1 text-xs text-muted hover:bg-surface-muted hover:text-foreground"
        @click="router.push({ name: 'finance-budget-revise' })"
      >
        <ArrowLeft class="h-3.5 w-3.5" />
        Kembali
      </button>
      <span class="text-xs text-subtle">Tambah item anggaran baru untuk diotorisasi</span>
    </div>

    <!-- Sudah diajukan → menunggu otorisasi -->
    <div
      v-if="submission"
      class="max-w-2xl rounded-lg border border-emerald-200 dark:border-emerald-500/30 bg-emerald-50 dark:bg-emerald-500/15 p-4 space-y-3"
    >
      <div class="flex items-center gap-2 text-sm font-semibold text-emerald-800 dark:text-emerald-300">
        <CheckCircle2 class="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
        Anggaran baru berhasil diajukan ke antrian otorisasi
      </div>
      <p class="text-xs text-emerald-700 dark:text-emerald-300">
        Submission ID: <span class="font-mono font-bold">#{{ submission.submission_id }}</span> ·
        Status: <span class="font-semibold">{{ submission.status }}</span> ·
        Kode Budget <span class="font-mono font-semibold">{{ submission.budget_code }}</span>.
        Anggaran tercatat setelah disetujui supervisor.
      </p>
      <div class="flex flex-wrap gap-2">
        <button
          class="rounded bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
          @click="router.push({ name: 'finance-monitoring-authorization' })"
        >
          Lihat Otorisasi
        </button>
        <button
          class="rounded border border-emerald-300 dark:border-emerald-500/30 px-3 py-1.5 text-xs font-semibold text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-500/20"
          @click="resetForm"
        >
          Tambah Anggaran Lain
        </button>
        <button
          class="rounded border border-border-strong px-3 py-1.5 text-xs text-secondary hover:bg-surface-muted"
          @click="router.push({ name: 'finance-budget-revise' })"
        >
          Kembali ke Revisi Anggaran
        </button>
      </div>
    </div>

    <!-- Form card -->
    <div v-if="!submission" class="rounded-lg border border-border bg-surface overflow-hidden max-w-2xl">
      <!-- Card header bar -->
      <div class="flex items-center justify-between bg-slate-800 px-4 py-2">
        <h2 class="font-bold text-xs tracking-widest text-white uppercase">Tambah Anggaran</h2>
      </div>
      <!-- Card body -->
      <div class="p-4 space-y-3">
        <!-- Pemilik & Periode -->
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
              Pemilik Anggaran <span class="text-red-500">*</span>
            </label>
            <SearchSelect
              v-model="selectedOwner"
              :options="owners"
              :loading="ownersLoading"
              placeholder="Pilih pemilik..."
            />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
              Periode <span class="text-red-500">*</span>
            </label>
            <SearchSelect
              v-model="selectedPeriod"
              :options="periods"
              :loading="periodsLoading"
              :disabled="!selectedOwner"
              placeholder="Pilih periode..."
            />
          </div>
        </div>

        <!-- Kode Budget -->
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
            Kode Budget <span class="text-red-500">*</span>
          </label>
          <input
            v-model="budgetCode"
            placeholder="mis. BUD-001"
            class="w-full rounded border border-border px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>

        <!-- Kelompok Kegiatan & Rincian Kebutuhan -->
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
              Kelompok Kegiatan <span class="text-red-500">*</span>
            </label>
            <input
              v-model="itemGroup"
              placeholder="mis. Program Zakat"
              class="w-full rounded border border-border px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
              Rincian Kebutuhan <span class="text-red-500">*</span>
            </label>
            <input
              v-model="itemName"
              placeholder="mis. Operasional Kantor"
              class="w-full rounded border border-border px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
        </div>

        <!-- Nilai Anggaran -->
        <div>
          <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
            Nilai Anggaran <span class="text-red-500">*</span>
          </label>
          <input
            v-model.number="amount"
            type="number"
            placeholder="0"
            class="w-full rounded border border-border px-3 py-1.5 text-sm tabular-nums focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>

        <!-- Actions -->
        <div class="flex gap-2 pt-1">
          <button
            class="flex-1 border-2 border-border-strong text-secondary font-semibold hover:bg-surface-muted px-4 py-2 rounded text-sm"
            :disabled="saving"
            @click="router.push({ name: 'finance-budget-revise' })"
          >
            Batal
          </button>
          <button
            class="flex-1 bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-6 py-2 rounded text-sm shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
            :disabled="saving"
            @click="submit"
          >
            {{ saving ? 'Mengajukan...' : 'Ajukan Anggaran' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
