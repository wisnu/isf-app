<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, watch } from 'vue'

import { api } from '@/shared/api/client'
import AmountInput from '@/shared/components/AmountInput.vue'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import { useToast } from '@/shared/composables/useToast'
import { findSelected, toSelectOptions } from '@/shared/utils/select-options'
import {
  SETTLEMENT_ASHNAF,
  SETTLEMENT_FUND_ENTITY,
  type SettlementItem,
  type SettlementItemType,
} from '@/modules/finance/composables/useSettlementItems'

interface DistProduct {
  account_no: string
  account_name: string
  product_id: number
  product_code: string
  fund_category: string | null
  suggested_fund_entity: number | null
}

interface GlAccount {
  account_code: string
  account_name: string
}

const props = defineProps<{
  itemType: SettlementItemType
  /** null = tambah; terisi = koreksi */
  item: SettlementItem | null
}>()

const emit = defineEmits<{
  close: []
  save: [item: Omit<SettlementItem, 'key'>]
}>()

const toast = useToast()
const isD = computed(() => props.itemType === 'D')
const title = computed(() => {
  const action = props.item ? 'Koreksi' : 'Tambah'
  return `${action} ${isD.value ? 'Penyaluran' : 'Amil (Akun GL)'}`
})

const productOptions = ref<DistProduct[]>([])
const glOptions = ref<GlAccount[]>([])
const product = ref<DistProduct | null>(null)
const gl = ref<GlAccount | null>(null)
const ashnaf = shallowRef<string>('')
const fundEntity = shallowRef<number>(1)
const amount = shallowRef<number | null>(null)
const description = shallowRef('')
const loadingLookup = shallowRef(false)

const ashnafLocked = computed(() => fundEntity.value !== 1)

async function searchProducts(q: string) {
  loadingLookup.value = true
  try {
    const res = await api.get<{ rows: DistProduct[] }>(
      '/api/finance/transaction/cash-advance-settlement/lookup/dist-product',
      { search: q.trim() },
    )
    productOptions.value = res.rows ?? []
  } catch {
    productOptions.value = []
    toast.error('Gagal memuat daftar produk penyaluran')
  } finally {
    loadingLookup.value = false
  }
}

async function searchGl(q: string) {
  if (q.trim().length < 2) { glOptions.value = []; return }
  loadingLookup.value = true
  try {
    const res = await api.get<{ rows: GlAccount[] }>(
      '/api/finance/transaction/cash-advance-settlement/lookup/gl-account',
      { search: q.trim() },
    )
    glOptions.value = res.rows ?? []
  } catch {
    glOptions.value = []
    toast.error('Gagal memuat daftar akun GL')
  } finally {
    loadingLookup.value = false
  }
}

function onProductChange(v: string | '') {
  product.value = findSelected(productOptions.value, product.value, v, (p) => p.account_no)
  if (product.value) {
    description.value = product.value.account_name
    if (product.value.suggested_fund_entity) fundEntity.value = product.value.suggested_fund_entity
  }
}

function onGlChange(v: string | '') {
  gl.value = findSelected(glOptions.value, gl.value, v, (g) => g.account_code)
  if (gl.value && !description.value) description.value = gl.value.account_name
}

watch(fundEntity, (fe) => {
  if (fe !== 1) ashnaf.value = 'L'
  else if (ashnaf.value === 'L') ashnaf.value = ''
})

function save() {
  if (!amount.value || amount.value <= 0) { toast.error('Nilai harus lebih dari 0'); return }
  if (description.value.length > 100) { toast.error('Keterangan maksimal 100 karakter'); return }
  if (isD.value) {
    if (!product.value) { toast.error('Produk penyaluran harus dipilih'); return }
    if (fundEntity.value === 1 && !ashnaf.value) { toast.error('Ashnaf harus dipilih untuk Jenis Dana Zakat'); return }
    emit('save', {
      item_type: 'D',
      amount: amount.value,
      description: description.value.trim(),
      product_account_no: product.value.account_no,
      product_account_name: product.value.account_name,
      fund_entity: fundEntity.value,
      ashnaf: fundEntity.value === 1 ? ashnaf.value : 'L',
    })
  } else {
    if (!gl.value) { toast.error('Kode GL harus dipilih'); return }
    emit('save', {
      item_type: 'G',
      amount: amount.value,
      description: description.value.trim(),
      gl_code: gl.value.account_code,
      gl_name: gl.value.account_name,
    })
  }
}

onMounted(() => {
  const it = props.item
  if (it) {
    amount.value = it.amount
    description.value = it.description
    if (it.item_type === 'D') {
      fundEntity.value = it.fund_entity ?? 1
      ashnaf.value = it.ashnaf ?? ''
      if (it.product_account_no) {
        product.value = {
          account_no: it.product_account_no,
          account_name: it.product_account_name ?? it.product_account_no,
          product_id: 0, product_code: '', fund_category: null, suggested_fund_entity: null,
        }
      }
    } else if (it.gl_code) {
      gl.value = { account_code: it.gl_code, account_name: it.gl_name ?? it.gl_code }
    }
  }
  if (isD.value) void searchProducts('')
})
</script>

<template>
  <Modal :title="title" size="md" @close="emit('close')">
    <div class="space-y-4">
      <template v-if="isD">
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Produk Penyaluran <span class="text-red-500">*</span></label>
          <SearchSelect
            :model-value="product?.account_no ?? null"
            :options="toSelectOptions(productOptions, product, (p) => p.account_no, (p) => `${p.account_no} — ${p.account_name}`)"
            :loading="loadingLookup"
            placeholder="Cari produk penyaluran..."
            remote
            @update:model-value="onProductChange"
            @search="searchProducts"
          />
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">Jenis Dana <span class="text-red-500">*</span></label>
            <SearchSelect
              :model-value="fundEntity"
              :options="SETTLEMENT_FUND_ENTITY.map((f) => ({ value: f.value, label: f.label }))"
              placeholder="Pilih jenis dana..."
              @update:model-value="(v) => { if (String(v) !== '') fundEntity = Number(v) }"
            />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium text-muted">
              Ashnaf <span v-if="!ashnafLocked" class="text-red-500">*</span>
            </label>
            <SearchSelect
              v-if="!ashnafLocked"
              :model-value="ashnaf || null"
              :options="SETTLEMENT_ASHNAF.map((a) => ({ value: a.value, label: a.label }))"
              placeholder="Pilih ashnaf..."
              @update:model-value="(v) => (ashnaf = String(v))"
            />
            <Input v-else :model-value="'Lainnya'" disabled />
          </div>
        </div>
      </template>
      <template v-else>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Kode GL <span class="text-red-500">*</span></label>
          <SearchSelect
            :model-value="gl?.account_code ?? null"
            :options="toSelectOptions(glOptions, gl, (g) => g.account_code, (g) => `${g.account_code} — ${g.account_name}`)"
            :loading="loadingLookup"
            placeholder="Ketik minimal 2 karakter kode / nama akun..."
            remote
            @update:model-value="onGlChange"
            @search="searchGl"
          />
        </div>
      </template>

      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Nilai <span class="text-red-500">*</span></label>
        <AmountInput v-model="amount" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium text-muted">Keterangan</label>
        <Input v-model="description" maxlength="100" placeholder="Keterangan (maks. 100 karakter)" />
      </div>
    </div>

    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" @click="emit('close')">Batal</Button>
        <Button size="sm" @click="save">{{ item ? 'Simpan Koreksi' : 'Tambah' }}</Button>
      </div>
    </template>
  </Modal>
</template>
