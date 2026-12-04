// Tipe modul Notifikasi (SMS/Email) — Opsi A: template + log read-only.

export type TemplateKind = 'sms-donation' | 'sms-birthday' | 'email-donation' | 'email-birthday'

export interface NotificationTemplate {
  id: number
  subject: string | null
  body: string
  updated_by: string | null
  /** 'YYYY-MM-DD HH:MM:SS' */
  updated_at: string | null
}

export interface TemplateResponse {
  kind: TemplateKind
  label: string
  channel: 'sms' | 'email'
  max_body_length: number
  max_subject_length: number
  placeholders: string[]
  template: NotificationTemplate | null
  /** hanya ada pada respons PUT */
  changed?: boolean
}

export interface SmsLogRow {
  log_id: number
  donor_id: number | null
  donor_name: string | null
  /** sudah di-mask server (0812*****890) */
  phone_number: string
  message_type: number | null
  message_type_label: string | null
  message: string | null
  /** ISO YYYY-MM-DD */
  log_date: string
  log_time: string
  user_id: string | null
  status: string | null
  message_id: string | null
  deleted_at: string | null
  deleted_by: string | null
}

export interface SmsLogResponse {
  rows: SmsLogRow[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

export interface EmailSenderResponse {
  email_address: string | null
  configured: boolean
}
