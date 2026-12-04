// Tipe & konstanta bersama untuk halaman Monitoring Kunjungan (distribusi).

export type FormMode = 'create' | 'edit' | 'view'

export interface PersonItem {
  id?: number
  name: string
  unit_field: string
}

export interface MonitoringVisitRow {
  visit_id: number
  visit_date: string
  mustahiq_name: string
  program_name: string | null
  mustahiq_product_name: string | null
  visit_location: string
}

export interface MonitoringVisitDetail extends MonitoringVisitRow {
  mustahiq_id: number
  mustahiq_product_id: number | null
  visit_address: string
  persons_amil: PersonItem[]
  persons_mustahiq: PersonItem[]
  purposes: string[]
  results: string[]
  followups: string[]
}

export interface MustahiqLookupItem {
  mustahiq_id: number
  mustahiq_name: string
  address: string | null
}

export interface ProgramLookupItem {
  mustahiq_product_id: number
  program_name: string | null
  mustahiq_product_name: string | null
  mustahiq_name: string | null
}

export interface MonitoringVisitFormState {
  mustahiq_id: number | null
  mustahiq_product_id: number | null
  visit_address: string
  visit_location: string
  visit_date: string
  persons_amil: PersonItem[]
  persons_mustahiq: PersonItem[]
  purposes: string[]
  results: string[]
  followups: string[]
}

export const API_PREFIX = '/api/distribution/monitoring-visits'
