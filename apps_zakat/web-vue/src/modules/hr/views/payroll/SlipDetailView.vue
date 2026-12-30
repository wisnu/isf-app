<script setup lang="ts">
import { ArrowLeft, Download, Printer } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'

import SlipBreakdown from '../../components/SlipBreakdown.vue'
import { monthName, type SlipDetail } from '../../types/payroll'

const route = useRoute()
const router = useRouter()
const toast = useToast()

const slipId = computed(() => String(route.params.id ?? ''))
const slip = ref<SlipDetail | null>(null)
const loading = shallowRef(false)
const loadError = shallowRef<string | null>(null)
const exporting = shallowRef(false)

async function load() {
  loading.value = true
  loadError.value = null
  try {
    slip.value = await api.get<SlipDetail>(`/api/hr/payroll/slips/${encodeURIComponent(slipId.value)}`)
  } catch (e) {
    slip.value = null
    loadError.value = e instanceof ApiError ? e.message : 'Gagal memuat slip gaji'
    toast.error(loadError.value)
  } finally {
    loading.value = false
  }
}

async function exportXlsx() {
  exporting.value = true
  try {
    await api.downloadBlob(`/api/hr/payroll/slips/${encodeURIComponent(slipId.value)}/export.xlsx`, `slip-gaji-${slipId.value}.xlsx`)
    toast.success('Slip gaji berhasil diunduh')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengekspor slip gaji')
  } finally {
    exporting.value = false
  }
}

function printSlip() {
  window.print()
}

onMounted(() => void load())
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center gap-2 print:hidden">
      <Button variant="outline" size="sm" @click="router.push({ name: 'hr-payroll-slips' })">
        <ArrowLeft aria-hidden="true" class="w-3.5 h-3.5" /> Kembali
      </Button>
      <div class="ml-auto flex gap-2" data-guide="slip-detail.actions">
        <Button variant="outline" size="sm" :disabled="!slip" @click="printSlip">
          <Printer aria-hidden="true" class="w-3.5 h-3.5" /> Cetak
        </Button>
        <Button variant="outline" size="sm" :disabled="!slip || exporting" @click="exportXlsx">
          <Download aria-hidden="true" class="w-3.5 h-3.5" /> {{ exporting ? 'Mengekspor...' : 'Export Excel' }}
        </Button>
      </div>
    </div>

    <div v-if="loading" class="py-10 text-center text-xs text-muted">Memuat...</div>
    <div v-else-if="loadError" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300 print:hidden">{{ loadError }}</div>

    <article v-else-if="slip" id="payroll-slip-print" class="rounded-xl border border-border bg-surface p-4 space-y-4 print:border-0 print:p-0">
      <header class="space-y-0.5">
        <h2 class="text-sm font-bold text-foreground uppercase tracking-wide">Slip Gaji — {{ monthName(slip.month_period) }} {{ slip.year_period }}</h2>
        <p class="text-xs text-muted">Dokumen rahasia — hanya untuk yang bersangkutan.</p>
      </header>
      <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-1.5" data-guide="slip-detail.info">
        <div class="grid grid-cols-[9rem_1fr] gap-2"><dt class="text-xs text-muted">NIP</dt><dd class="text-xs font-mono">{{ slip.employee_id }}</dd></div>
        <div class="grid grid-cols-[9rem_1fr] gap-2"><dt class="text-xs text-muted">Nama</dt><dd class="text-xs">{{ slip.employee_name ?? '—' }}</dd></div>
        <div class="grid grid-cols-[9rem_1fr] gap-2"><dt class="text-xs text-muted">Bidang Kerja</dt><dd class="text-xs">{{ slip.work_unit ?? '—' }}</dd></div>
        <div class="grid grid-cols-[9rem_1fr] gap-2"><dt class="text-xs text-muted">Jabatan</dt><dd class="text-xs">{{ slip.position ?? '—' }}</dd></div>
        <div class="grid grid-cols-[9rem_1fr] gap-2"><dt class="text-xs text-muted">Rencana Gaji</dt><dd class="text-xs">{{ slip.scheme_name ?? '—' }}</dd></div>
        <div class="grid grid-cols-[9rem_1fr] gap-2"><dt class="text-xs text-muted">Cabang</dt><dd class="text-xs">{{ slip.branch_code ?? '—' }}</dd></div>
        <div class="grid grid-cols-[9rem_1fr] gap-2"><dt class="text-xs text-muted">No. Rekening</dt><dd class="text-xs font-mono">{{ slip.account_no_masked ?? '—' }}</dd></div>
        <div class="grid grid-cols-[9rem_1fr] gap-2"><dt class="text-xs text-muted">Tgl Diterima</dt><dd class="text-xs tabular-nums">{{ dmy(slip.received_date) || '—' }}</dd></div>
        <div v-if="slip.description" class="grid grid-cols-[9rem_1fr] gap-2 sm:col-span-2"><dt class="text-xs text-muted">Keterangan</dt><dd class="text-xs">{{ slip.description }}</dd></div>
      </dl>
      <SlipBreakdown data-guide="slip-detail.breakdown" :income-items="slip.income_items" :deduction-items="slip.deduction_items" :totals="slip.totals" />
      <footer class="text-2xs text-muted print:hidden">
        Diajukan oleh {{ slip.created_by ?? '—' }} · Diotorisasi oleh {{ slip.approved_by ?? '—' }}
      </footer>
    </article>
  </div>
</template>

<style>
/* Cetak: hanya slip yang tampil (layout/sidebar/header disembunyikan). */
@media print {
  body * {
    visibility: hidden;
  }
  #payroll-slip-print,
  #payroll-slip-print * {
    visibility: visible;
  }
  #payroll-slip-print {
    position: absolute;
    left: 0;
    top: 0;
    width: 100%;
  }
}
</style>
