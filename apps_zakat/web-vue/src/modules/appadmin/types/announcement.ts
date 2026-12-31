export type AnnouncementLevel = 'info' | 'warning' | 'critical'
export type AnnouncementTarget = 'all' | 'roles'
export type AnnouncementState = 'live' | 'scheduled' | 'expired' | 'inactive'

export interface AnnouncementListItem {
  id: number
  title: string
  level: AnnouncementLevel
  target_type: AnnouncementTarget
  role_ids: string[]
  start_date: string
  end_date: string | null
  is_active: boolean
  state: AnnouncementState
  read_count: number
  created_by: string
  created_at: string
  updated_at: string
}

export interface AnnouncementDetail extends AnnouncementListItem {
  body: string
}

export interface AnnouncementListResponse {
  rows: AnnouncementListItem[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

export interface AnnouncementPayload {
  title: string
  body: string
  level: AnnouncementLevel
  target_type: AnnouncementTarget
  role_ids: string[]
  start_date: string | null
  end_date: string | null
  is_active: boolean
}

export interface RoleOption {
  role_id: string
  role_name: string
}

/**
 * Item antrean modal post-login (`GET /api/announcements/active`).
 * `kind='announcement'`: pengumuman biasa (id number, dicatat baca di server).
 * `kind='password_expiry'`: pengingat rotasi password dari sistem (id null, tidak pernah di-mark-read).
 */
export interface ActiveAnnouncementItem {
  kind: 'announcement'
  id: number
  title: string
  body: string
  level: AnnouncementLevel
  start_date: string
  end_date: string | null
}

export interface PasswordExpiryItem {
  kind: 'password_expiry'
  id: null
  title: string
  body: string
  level: AnnouncementLevel
  days_left: number
  expires_at: string
}

export type ActiveAnnouncement = ActiveAnnouncementItem | PasswordExpiryItem

export const LEVEL_LABEL: Record<AnnouncementLevel, string> = {
  info: 'Info',
  warning: 'Peringatan',
  critical: 'Kritis',
}

export const STATE_LABEL: Record<AnnouncementState, string> = {
  live: 'Tayang',
  scheduled: 'Terjadwal',
  expired: 'Berakhir',
  inactive: 'Nonaktif',
}
