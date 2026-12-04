<script setup lang="ts">
import { ArrowLeft } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import AmountInput from '@/shared/components/AmountInput.vue'
import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'
import { MENU_KEYS } from '@/shared/constants/menu-keys'
import { formatIdr } from '@/shared/utils/format'

// Detail Target Penghimpunan per periode. Mode ubah (?mode=edit) hanya untuk pemegang aksi edit;
// "Ajukan" TIDAK menulis langsung — membuat submission otorisasi (efektif setelah SPVADM menyetujui).
const MENU_KEY = 'fundraising.target.collection' satisfies (typeof MENU_KEYS)[number]
const BASE = '/api/fundraising/collection-targets/periods'

interface TargetItem {
  product_id: number
  product_name: string | null
  target_amount: number
}

interface PeriodDetail {
  period_id: number
  period_year: number | null
  period_code: string | null
  total_target: number
  items: TargetItem[]
}

const route = useRoute()
const router = useRouter()
const toast = useToast()
const { canEdit } = usePermission(MENU_KEY)

const periodId = computed(() => Number(route.params.periodId))
const editMode = computed(() => canEdit.value && route.query.mode === 'edit')

const detail = ref<PeriodDetail | null>(null)
const draft = ref<Record<number, number | null>>({})
const loading = shallowRef(false)
const submitting = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

const liveTotal = computed(() =>
  (detail.value?.items ?? []).reduce(
    (sum, it) => sum + (editMode.value ? (draft.value[it.product_id] ?? 0) : it.target_amount),
    0,
  ),
)

// Hanya item yang berubah dikirim (nilai desimal yang tidak disentuh tidak ikut terbulat).
const changedItems = computed(() =>
  (detail.value?.items ?? [])
    .filter((it) => (draft.value[it.product_id] ?? 0) !== it.target_amount)
    .map((it) => ({ product_id: it.product_id, target_amount: draft.value[it.product_id] ?? 0 })),
)

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<{ data: PeriodDetail }>(`${BASE}/${periodId.value}`)
    detail.value = res.data
    draft.value = Object.fromEntries(res.data.items.map((it) => [it.product_id, it.target_amount]))
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat detail target.'
    detail.value = null
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

async function submit() {
  if (!changedItems.value.length) {
    errorMsg.value = 'Tidak ada perubahan target untuk diajukan.'
    return
  }
  submitting.value = true
  errorMsg.value = null
  try {
    await api.post(`${BASE}/${periodId.value}/submit`, { items: changedItems.value })
    toast.success('Perubahan target diajukan, menunggu otorisasi.')
    await router.push({ name: 'fundraising-collection-target-list' })
  } catch (e) {
    // 409 (masih ada pengajuan tertunda) / 422 (validasi) — pesan dari server.
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal mengajukan perubahan target.'
    toast.error(errorMsg.value)
  } finally {
    submitting.value = false
  }
}

function back() { void router.push({ name: 'fundraising-collection-target-list' }) }

onMounted(() => { void loadData() })
</script>

<template>
  <div class="space-y-4">
    <PageHeader
      :title="editMode ? 'Ubah Target Penghimpunan' : 'Data Target Penghimpunan'"
      :subtitle="detail ? `Tahun ${detail.period_code ?? detail.period_year ?? '—'}` : undefined"
    >
      <template #actions>
        <Button variant="outline" size="sm" class="gap-1.5 h-8 text-xs" @click="back">
          <ArrowLeft class="w-3.5 h-3.5" />
          Kembali
        </Button>
      </template>
    </PageHeader>

    <div v-if="errorMsg" class="rounded-lg border border-red-200 bg-red-50 dark:bg-red-900/10 dark:border-red-800 px-4 py-3 text-sm text-red-700 dark:text-red-400">
      {{ errorMsg }}
    </div>

    <p v-if="editMode" class="text-xs text-muted">
      Perubahan tidak langsung berlaku: pengajuan diperiksa dan disetujui supervisor terlebih dahulu.
    </p>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-xs font-semibold text-secondary dark:text-muted bg-surface-muted dark:bg-surface-muted/50 border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium">Program</th>
              <th class="px-4 py-2 text-right font-medium w-64">Target Penghimpunan</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="2" class="px-4 py-8 text-center text-muted-foreground text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!detail || detail.items.length === 0">
              <td colspan="2" class="px-4 py-8 text-center text-muted-foreground text-xs italic">Tidak ada produk target.</td>
            </tr>
            <tr v-for="it in detail?.items ?? []" :key="it.product_id" class="hover:bg-background/60">
              <td class="px-4 py-1.5">{{ it.product_name ?? '—' }}</td>
              <td class="px-4 py-1.5 text-right tabular-nums">
                <AmountInput
                  v-if="editMode"
                  v-model="draft[it.product_id]"
                  :disabled="submitting"
                  class="h-8 w-full rounded border border-border-strong bg-surface px-3 text-right text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                />
                <template v-else>{{ formatIdr(it.target_amount) }}</template>
              </td>
            </tr>
          </tbody>
          <tfoot v-if="detail" class="border-t border-border bg-surface-muted/50 font-semibold">
            <tr>
              <td class="px-4 py-2 text-right text-xs uppercase tracking-wide text-subtle">Total Target</td>
              <td class="px-4 py-2 text-right tabular-nums">{{ formatIdr(liveTotal) }}</td>
            </tr>
          </tfoot>
        </table>
      </div>

      <div v-if="editMode && detail" class="px-4 py-3 border-t border-border flex justify-end gap-2">
        <Button variant="outline" size="sm" :disabled="submitting" @click="back">Batal</Button>
        <Button size="sm" :disabled="submitting || loading" @click="submit">
          {{ submitting ? 'Mengajukan...' : 'Ajukan' }}
        </Button>
      </div>
    </div>
  </div>
</template>
