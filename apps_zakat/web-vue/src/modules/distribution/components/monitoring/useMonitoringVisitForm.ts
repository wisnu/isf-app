import { reactive } from 'vue'

import type { MonitoringVisitDetail, MonitoringVisitFormState } from './types'

/** State form kunjungan + reset/populate/validasi/payload (tanpa I/O). */
export function useMonitoringVisitForm() {
  const form = reactive<MonitoringVisitFormState>({
    mustahiq_id: null,
    mustahiq_product_id: null,
    visit_address: '',
    visit_location: '',
    visit_date: '',
    persons_amil: [],
    persons_mustahiq: [],
    purposes: [],
    results: [],
    followups: [],
  })

  function resetForm() {
    form.mustahiq_id = null
    form.mustahiq_product_id = null
    form.visit_address = ''
    form.visit_location = ''
    form.visit_date = ''
    form.persons_amil = []
    form.persons_mustahiq = []
    form.purposes = []
    form.results = []
    form.followups = []
  }

  function populateForm(detail: MonitoringVisitDetail) {
    form.mustahiq_id = detail.mustahiq_id
    form.mustahiq_product_id = detail.mustahiq_product_id
    form.visit_address = detail.visit_address
    form.visit_location = detail.visit_location
    form.visit_date = detail.visit_date
    form.persons_amil = JSON.parse(JSON.stringify(detail.persons_amil || []))
    form.persons_mustahiq = JSON.parse(JSON.stringify(detail.persons_mustahiq || []))
    form.purposes = JSON.parse(JSON.stringify(detail.purposes || []))
    form.results = JSON.parse(JSON.stringify(detail.results || []))
    form.followups = JSON.parse(JSON.stringify(detail.followups || []))
  }

  function validateForm(): string[] {
    const errors: string[] = []

    if (form.mustahiq_id === null || form.mustahiq_id === 0) {
      errors.push('Mustahiq harus dipilih')
    }
    if (form.visit_address.trim() === '') {
      errors.push('Alamat harus diisi')
    }
    if (form.visit_location.trim() === '') {
      errors.push('Tempat pertemuan harus diisi')
    }
    if (form.visit_date === '') {
      errors.push('Tanggal pelaksanaan harus diisi')
    }
    if (form.persons_amil.length === 0) {
      errors.push('Minimal 1 pihak BPZIS harus ditambahkan')
    }
    if (form.persons_mustahiq.length === 0) {
      errors.push('Minimal 1 pihak mustahiq harus ditambahkan')
    }
    if (form.purposes.length === 0) {
      errors.push('Minimal 1 tujuan kunjungan harus ditambahkan')
    }
    if (form.results.length === 0) {
      errors.push('Minimal 1 hasil kunjungan harus ditambahkan')
    }
    if (form.followups.length === 0) {
      errors.push('Minimal 1 tindak lanjut harus ditambahkan')
    }
    return errors
  }

  function buildPayload() {
    return {
      mustahiq_id: form.mustahiq_id,
      mustahiq_product_id: form.mustahiq_product_id,
      visit_address: form.visit_address,
      visit_location: form.visit_location,
      visit_date: form.visit_date,
      persons_amil: form.persons_amil,
      persons_mustahiq: form.persons_mustahiq,
      purposes: form.purposes,
      results: form.results,
      followups: form.followups,
    }
  }

  return { form, resetForm, populateForm, validateForm, buildPayload }
}
