<script setup lang="ts">
import { Hash, History } from 'lucide-vue-next'
import { computed, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/app/stores/auth.store'
import Button from '@/shared/components/Button.vue'
import Modal from '@/shared/components/Modal.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'

// Aksi baris donatur (grup 010): Generate NPWZ + tautan Histori Transaksi.
// Dipakai di daftar donatur individu & korporat.
const props = defineProps<{
  kind: 'individual' | 'corporate'
  donorId: number
  donorNo: string | null
  donorName: string | null
}>()

const emit = defineEmits<{ done: [] }>()

const router = useRouter()
const toast = useToast()
const auth = useAuthStore()

const donorPerm = usePermission(
  props.kind === 'individual' ? 'fundraising.donor.individual' : 'fundraising.donor.corporate',
)
const historyPerm = usePermission('fundraising.donor.history')

// Regenerate (force) hanya SPVPHP/ADM — BFF juga memeriksa dari session.
const canForce = computed(() => (auth.user?.roles ?? []).some((r) => r === 'SPVPHP' || r === 'ADM'))

const open = shallowRef(false)
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const exists = shallowRef(false)
const force = shallowRef(false)

function openModal() {
  errorMsg.value = null
  exists.value = false
  force.value = false
  open.value = true
}

async function confirm() {
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.post<{ npwz: string }>(
      `/api/fundraising/donors/${props.kind}/${props.donorId}/generate-npwz`,
      { force: force.value },
    )
    toast.success(`NPWZ berhasil dibuat: ${res.npwz}`)
    open.value = false
    emit('done')
  } catch (e) {
    const msg = e instanceof ApiError ? e.message : 'Gagal membuat NPWZ.'
    if (e instanceof ApiError && e.code === 'NPWZ_EXISTS') exists.value = true
    errorMsg.value = msg
    toast.error(msg)
  } finally {
    loading.value = false
  }
}

function goHistory() {
  router.push({ name: 'fundraising-donor-history', query: { donor_id: String(props.donorId) } })
}
</script>

<template>
  <button
    v-if="donorPerm.canEdit.value"
    aria-label="Generate NPWZ"
    class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-indigo-600 dark:hover:text-indigo-400 transition-colors"
    title="Generate NPWZ"
    @click="openModal"
  >
    <Hash aria-hidden="true" class="w-3.5 h-3.5" />
  </button>
  <button
    v-if="historyPerm.canView.value"
    aria-label="Histori Transaksi"
    class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-blue-600 dark:hover:text-blue-400 transition-colors"
    title="Histori Transaksi"
    @click="goHistory"
  >
    <History aria-hidden="true" class="w-3.5 h-3.5" />
  </button>

  <Modal v-if="open" max-width="max-w-sm" @close="open = false">
    <template #header>
      <h2 class="text-base font-semibold">Generate NPWZ</h2>
    </template>
    <div class="space-y-3">
      <div v-if="errorMsg" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">
        {{ errorMsg }}
      </div>
      <div class="rounded border border-border bg-muted/30 px-4 py-3 text-sm">
        <p class="font-semibold">{{ donorName }}</p>
        <p class="text-xs text-muted-foreground">No: {{ donorNo || '—' }}</p>
      </div>
      <p class="text-sm">
        NPWZ dibentuk dari Bidang Pekerjaan, Bidang Usaha, dan NPWP donatur. Data tersebut harus lengkap.
      </p>
      <label v-if="exists && canForce" class="flex items-start gap-2 text-sm cursor-pointer">
        <input v-model="force" type="checkbox" class="mt-0.5 w-4 h-4 border border-border rounded" />
        <span>Donatur sudah punya NPWZ — <strong>buat ulang</strong> dan timpa nomor lama (nomor urut baru akan terpakai).</span>
      </label>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" @click="open = false">Batal</Button>
        <Button size="sm" :disabled="loading || (exists && !force)" @click="confirm">
          {{ loading ? 'Memproses...' : 'Generate' }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
