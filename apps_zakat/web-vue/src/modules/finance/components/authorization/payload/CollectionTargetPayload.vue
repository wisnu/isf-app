<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'

import { api } from '@/shared/api/client'
import { formatIdr } from '@/shared/utils/format'
import type { SubmissionRow } from '@/types/authorization'

// Renderer payload submission `collection_target` (grup FUND-009).
// Dibandingkan dengan target SAAT INI dari server (bukan snapshot di payload, agar tidak bisa
// dipalsukan inputer): produk yang nilainya berubah ditandai.

const props = defineProps<{ submission: SubmissionRow; payload: Record<string, any> }>()

interface PayloadItem { product_id?: number | string; target_amount?: number | string | null }
interface CurrentItem { product_id: number; product_name: string | null; target_amount: number }

const periodId = computed(() => (props.payload.period_id ? Number(props.payload.period_id) : null))
const items = computed<PayloadItem[]>(() => (Array.isArray(props.payload.items) ? props.payload.items : []))

const current = ref<CurrentItem[] | null>(null)
const currentLoading = shallowRef(false)
const currentError = shallowRef<string | null>(null)

async function loadCurrent() {
  if (!periodId.value) return
  currentLoading.value = true
  currentError.value = null
  try {
    const res = await api.get<{ data: { items: CurrentItem[] } }>(
      `/api/fundraising/collection-targets/periods/${periodId.value}`,
    )
    current.value = res?.data?.items ?? null
  } catch {
    currentError.value = 'Target saat ini tidak dapat dimuat — perbandingan tidak tersedia.'
  } finally {
    currentLoading.value = false
  }
}

onMounted(() => { void loadCurrent() })

const rows = computed(() =>
  items.value.map((it) => {
    const id = Number(it.product_id)
    const cur = current.value?.find((c) => c.product_id === id)
    const next = Number(it.target_amount ?? 0)
    return {
      id,
      name: cur?.product_name ?? `Produk ${id}`,
      next,
      before: cur ? cur.target_amount : null,
      changed: cur ? cur.target_amount !== next : false,
    }
  }),
)
const total = computed(() => rows.value.reduce((s, r) => s + r.next, 0))
</script>

<template>
  <div>
    <div class="px-6 py-4 flex flex-wrap items-center gap-2">
      <span class="inline-block rounded px-2 py-0.5 text-2xs font-bold uppercase tracking-wide bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300">
        Ubah Target
      </span>
      <span v-if="payload.period_year" class="text-xs text-secondary">Tahun {{ payload.period_year }}</span>
      <span v-if="currentLoading" class="text-xs text-subtle">Memuat target saat ini...</span>
      <span v-if="currentError" class="text-xs text-amber-700 dark:text-amber-300">{{ currentError }}</span>
    </div>

    <div class="px-6 pb-5">
      <div class="overflow-x-auto rounded-lg border border-border">
        <table class="w-full text-xs">
          <thead class="bg-surface-muted text-subtle font-semibold">
            <tr>
              <th class="px-3 py-2 text-left">Program</th>
              <th class="px-3 py-2 text-right">Target Diajukan</th>
              <th class="px-3 py-2 text-right">Target Saat Ini</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.id" class="border-t border-border">
              <td class="px-3 py-2">
                {{ r.name }}
                <span v-if="r.changed" class="ml-1 rounded bg-amber-100 px-1 text-2xs font-semibold text-amber-700 dark:bg-amber-900/30 dark:text-amber-300">berubah</span>
              </td>
              <td class="px-3 py-2 text-right tabular-nums font-medium">{{ formatIdr(r.next) }}</td>
              <td class="px-3 py-2 text-right tabular-nums text-subtle">{{ r.before === null ? '—' : formatIdr(r.before) }}</td>
            </tr>
            <tr v-if="!rows.length">
              <td colspan="3" class="px-3 py-3 text-center text-subtle italic">Tidak ada item.</td>
            </tr>
          </tbody>
          <tfoot v-if="rows.length" class="border-t border-border bg-surface-muted/50 font-semibold">
            <tr>
              <td class="px-3 py-2 text-right">Total item diajukan</td>
              <td class="px-3 py-2 text-right tabular-nums">{{ formatIdr(total) }}</td>
              <td></td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  </div>
</template>
