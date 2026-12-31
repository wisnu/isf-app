<script setup lang="ts">
import { ArrowLeft, Calculator } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import Select from '@/shared/components/Select.vue'
import { useToast } from '@/shared/composables/useToast'

import SlipBreakdown from '../../components/SlipBreakdown.vue'
import { usePayrollSubmit } from '../../composables/usePayrollSubmit'
import { currentYear, MONTH_NAMES, type SlipPreview } from '../../types/payroll'

interface EmployeeLookup {
  employee_id: string
  full_name: string | null
  position_id: string | null
  position_name?: string | null
}
interface SchemeLookup {
  scheme_id: number
  scheme_name: string
}

const BASE = '/api/hr/payroll/slips'
const router = useRouter()
const toast = useToast()
const submit = usePayrollSubmit()

const employeeId = shallowRef('')
const schemeId = shallowRef('')
const month = shallowRef(String(new Date().getMonth() + 1))
const year = shallowRef(String(currentYear()))
const description = shallowRef('')

const employees = ref<EmployeeLookup[]>([])
const schemes = ref<SchemeLookup[]>([])
const preview = ref<SlipPreview | null>(null)
const previewing = shallowRef(false)
const formError = shallowRef<string | null>(null)

const employeeOptions = computed(() =>
  employees.value.map((e) => ({ value: e.employee_id, label: `${e.employee_id} — ${e.full_name ?? ''}` })),
)
const schemeOptions = computed(() => schemes.value.map((s) => ({ value: String(s.scheme_id), label: s.scheme_name })))
const selectedEmployee = computed(() => employees.value.find((e) => e.employee_id === employeeId.value) ?? null)

async function loadEmployees() {
  try {
    const res = await api.get<{ rows: EmployeeLookup[] } | EmployeeLookup[]>(`${BASE}/lookups/employees`)
    employees.value = Array.isArray(res) ? res : res.rows
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar karyawan')
  }
}

async function loadSchemes(positionId: string | null) {
  schemes.value = []
  schemeId.value = ''
  if (!positionId) return
  try {
    const res = await api.get<{ rows: SchemeLookup[] } | SchemeLookup[]>(`${BASE}/lookups/schemes`, { position_id: positionId })
    schemes.value = Array.isArray(res) ? res : res.rows
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat rencana gaji')
  }
}

// Pilihan berubah → preview lama tidak berlaku lagi (net harus selalu hasil hitung server).
watch(employeeId, () => {
  preview.value = null
  void loadSchemes(selectedEmployee.value?.position_id ?? null)
})
watch([schemeId, month, year], () => {
  preview.value = null
})

function periodBody() {
  return {
    employee_id: employeeId.value,
    salary_scheme_id: Number(schemeId.value),
    month_period: Number(month.value),
    year_period: Number(year.value),
  }
}

function validate(): string | null {
  if (!employeeId.value) return 'Karyawan wajib dipilih'
  if (!schemeId.value) return 'Rencana gaji wajib dipilih'
  if (!/^\d{4}$/.test(year.value)) return 'Tahun harus 4 digit'
  if (description.value.length > 200) return 'Keterangan maksimal 200 karakter'
  return null
}

async function calculate() {
  formError.value = validate()
  if (formError.value) {
    toast.error(formError.value)
    return
  }
  previewing.value = true
  try {
    preview.value = await api.post<SlipPreview>(`${BASE}/calculate-preview`, periodBody())
  } catch (e) {
    preview.value = null
    formError.value = e instanceof ApiError ? e.message : 'Gagal menghitung slip gaji'
    toast.error(formError.value)
  } finally {
    previewing.value = false
  }
}

async function save() {
  if (!preview.value) {
    toast.error('Hitung slip terlebih dahulu')
    return
  }
  const p = preview.value
  const items = [...p.income_items, ...p.deduction_items].map((it) => ({
    salary_item_scheme_id: it.salary_item_scheme_id,
    item_name: it.item_name,
    direction: it.direction,
    item_value: it.item_value,
    is_active: it.is_active ?? 'T',
  }))
  const ok = await submit.run(
    () => api.post(BASE, { ...periodBody(), description: description.value.trim() || null, items }),
    'Gagal mengajukan slip gaji',
  )
  if (ok) await router.push({ name: 'hr-payroll-slips' })
  else formError.value = submit.error.value
}

onMounted(() => void loadEmployees())
</script>

<template>
  <div class="space-y-4">
    <div class="flex items-center gap-2">
      <Button variant="outline" size="sm" @click="router.push({ name: 'hr-payroll-slips' })">
        <ArrowLeft aria-hidden="true" class="w-3.5 h-3.5" /> Kembali
      </Button>
      <h2 class="text-sm font-semibold text-foreground">Buat Slip Gaji</h2>
    </div>

    <div v-if="formError" role="alert" class="rounded border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300">{{ formError }}</div>
    <p class="text-xs text-muted">Nilai slip dihitung oleh server. Setelah diajukan, slip baru tercatat setelah diotorisasi SPVGA dan tidak dapat diubah.</p>

    <div class="rounded-xl border border-border bg-surface p-4 grid grid-cols-1 sm:grid-cols-2 gap-4" data-guide="slip-form.data">
      <div class="flex flex-col gap-1">
        <span class="text-xs font-semibold text-muted uppercase tracking-wide">Karyawan <span class="text-red-500">*</span></span>
        <SearchSelect v-model="employeeId" :options="employeeOptions" placeholder="Pilih karyawan" />
      </div>
      <div class="flex flex-col gap-1">
        <span class="text-xs font-semibold text-muted uppercase tracking-wide">Rencana Gaji <span class="text-red-500">*</span></span>
        <SearchSelect v-model="schemeId" :options="schemeOptions" placeholder="Pilih rencana gaji" />
      </div>
      <div class="flex flex-col gap-1">
        <label for="sl-month" class="text-xs font-medium text-muted">Bulan <span class="text-red-500">*</span></label>
        <Select id="sl-month" v-model="month">
          <option v-for="(n, i) in MONTH_NAMES" :key="n" :value="String(i + 1)">{{ n }}</option>
        </Select>
      </div>
      <div class="flex flex-col gap-1">
        <label for="sl-year" class="text-xs font-medium text-muted">Tahun <span class="text-red-500">*</span></label>
        <Input id="sl-year" v-model="year" inputmode="numeric" maxlength="4" />
      </div>
      <div class="flex flex-col gap-1 sm:col-span-2">
        <label for="sl-desc" class="text-xs font-medium text-muted">Keterangan</label>
        <Input id="sl-desc" v-model="description" maxlength="200" />
      </div>
      <div class="sm:col-span-2 flex justify-end">
        <Button size="sm" variant="outline" :disabled="previewing" data-guide="slip-form.calculate" @click="calculate">
          <Calculator aria-hidden="true" class="w-3.5 h-3.5" />
          {{ previewing ? 'Menghitung...' : 'Hitung Slip' }}
        </Button>
      </div>
    </div>

    <div v-if="!preview" class="flex items-center justify-center h-32 text-sm text-muted">
      Pilih karyawan, rencana & periode lalu klik "Hitung Slip" untuk melihat rincian
    </div>
    <template v-else>
      <SlipBreakdown data-guide="slip-form.breakdown" :income-items="preview.income_items" :deduction-items="preview.deduction_items" :totals="preview.totals" />
      <div class="flex justify-end gap-2">
        <Button variant="outline" size="sm" :disabled="submit.saving.value" @click="router.push({ name: 'hr-payroll-slips' })">Batal</Button>
        <Button size="sm" :disabled="submit.saving.value" @click="save">{{ submit.saving.value ? 'Mengajukan...' : 'Ajukan Slip' }}</Button>
      </div>
    </template>
  </div>
</template>
