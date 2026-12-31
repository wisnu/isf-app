<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import Dialog from 'primevue/dialog'
import TabView from 'primevue/tabview'
import TabPanel from 'primevue/tabpanel'

import Button from '@/shared/components/Button.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import MonitoringVisitMainTab from './MonitoringVisitMainTab.vue'
import MonitoringVisitPersonsTable from './MonitoringVisitPersonsTable.vue'
import MonitoringVisitTextList from './MonitoringVisitTextList.vue'
import { useMonitoringVisitForm } from './useMonitoringVisitForm'
import { useMonitoringVisitLookups } from './useMonitoringVisitLookups'
import { API_PREFIX, type FormMode, type MonitoringVisitDetail } from './types'

const props = defineProps<{
  mode: FormMode
  /** Detail kunjungan (mode edit/view); null untuk create. */
  detail: MonitoringVisitDetail | null
}>()

const visible = defineModel<boolean>('visible', { required: true })

const emit = defineEmits<{ saved: [] }>()

const toast = useToast()
const saving = shallowRef(false)

const { form, resetForm, populateForm, validateForm, buildPayload } = useMonitoringVisitForm()
const {
  mustahiqOptions,
  programOptions,
  loadingMustahiq,
  loadingPrograms,
  loadMustahiq,
  loadPrograms,
  resetLookups,
} = useMonitoringVisitLookups(() => form.mustahiq_id)

const readonly = computed(() => props.mode === 'view')

const header = computed(() =>
  props.mode === 'create'
    ? 'Tambah Monitoring Kunjungan'
    : props.mode === 'edit'
      ? 'Ubah Monitoring Kunjungan'
      : 'Detail Monitoring Kunjungan',
)

// Isi form saat dialog dibuka (create → kosong; edit/view → dari detail).
watch(visible, (open) => {
  if (!open) return
  if (props.mode === 'create') {
    resetAll()
  } else if (props.detail) {
    populateForm(props.detail)
  }
})

function resetAll() {
  resetForm()
  resetLookups()
}

function closeModal() {
  visible.value = false
  resetAll()
}

function onMustahiqChange(mustahiqId: number | null) {
  form.mustahiq_id = mustahiqId
  form.mustahiq_product_id = null
  if (mustahiqId) {
    const found = mustahiqOptions.value.find((m) => m.mustahiq_id === mustahiqId)
    if (found) {
      form.visit_address = found.address || ''
    }
  }
}

async function saveVisit() {
  if (saving.value || !visible.value) return
  const errors = validateForm()
  if (errors.length > 0) {
    toast.add({
      severity: 'error',
      summary: 'Validasi Gagal',
      detail: errors.join('; '),
      life: 5000,
    })
    return
  }

  saving.value = true
  try {
    const payload = buildPayload()

    if (props.mode === 'create') {
      await api.post(API_PREFIX, payload)
      toast.add({
        severity: 'success',
        summary: 'Berhasil',
        detail: 'Monitoring kunjungan berhasil ditambahkan',
        life: 3000,
      })
    } else if (props.mode === 'edit' && props.detail) {
      await api.put(`${API_PREFIX}/${props.detail.visit_id}`, payload)
      toast.add({
        severity: 'success',
        summary: 'Berhasil',
        detail: 'Monitoring kunjungan berhasil disimpan',
        life: 3000,
      })
    }

    visible.value = false
    emit('saved')
  } catch (e) {
    toast.add({
      severity: 'error',
      summary: 'Gagal',
      detail: e instanceof ApiError ? e.message : 'Gagal menyimpan data',
      life: 5000,
    })
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Dialog
    v-model:visible="visible"
    :header="header"
    :modal="true"
    class="w-full max-w-2xl"
    @hide="closeModal"
  >
    <template #default>
      <div class="space-y-4">
        <TabView>
          <TabPanel :value="0" header="Data Utama" headerClass="text-xs sm:text-sm">
            <MonitoringVisitMainTab
              :form="form"
              :readonly="readonly"
              :mustahiq-options="mustahiqOptions"
              :program-options="programOptions"
              :loading-mustahiq="loadingMustahiq"
              :loading-programs="loadingPrograms"
              @search-mustahiq="loadMustahiq"
              @search-programs="loadPrograms"
              @mustahiq-change="onMustahiqChange"
            />
          </TabPanel>

          <TabPanel :value="1" header="Pihak Yang Bertemu" headerClass="text-xs sm:text-sm">
            <div class="space-y-6 pr-4">
              <MonitoringVisitPersonsTable
                v-model="form.persons_amil"
                title="Pihak BPZIS"
                :readonly="readonly"
              />
              <MonitoringVisitPersonsTable
                v-model="form.persons_mustahiq"
                title="Pihak Mustahiq/Yayasan"
                :readonly="readonly"
              />
            </div>
          </TabPanel>

          <TabPanel :value="2" header="Tujuan Kunjungan" headerClass="text-xs sm:text-sm">
            <MonitoringVisitTextList
              v-model="form.purposes"
              title="Tujuan Kunjungan"
              empty-text="Belum ada tujuan"
              placeholder="Masukkan tujuan kunjungan..."
              :readonly="readonly"
            />
          </TabPanel>

          <TabPanel :value="3" header="Hasil Kunjungan" headerClass="text-xs sm:text-sm">
            <MonitoringVisitTextList
              v-model="form.results"
              title="Hasil Kunjungan"
              empty-text="Belum ada hasil"
              placeholder="Masukkan hasil kunjungan..."
              :readonly="readonly"
            />
          </TabPanel>

          <TabPanel :value="4" header="Tindak Lanjut" headerClass="text-xs sm:text-sm">
            <MonitoringVisitTextList
              v-model="form.followups"
              title="Tindak Lanjut"
              empty-text="Belum ada tindak lanjut"
              placeholder="Masukkan tindak lanjut..."
              :readonly="readonly"
            />
          </TabPanel>
        </TabView>
      </div>
    </template>

    <template #footer>
      <div class="flex items-center justify-end gap-2">
        <Button variant="outline" @click="closeModal">Batal</Button>
        <Button v-if="!readonly" :loading="saving" @click="saveVisit">Simpan</Button>
      </div>
    </template>
  </Dialog>
</template>
