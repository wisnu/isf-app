<script setup lang="ts">
import { computed, reactive, ref, shallowRef, watch } from 'vue'

import type {
  AnnouncementDetail,
  AnnouncementLevel,
  AnnouncementPayload,
  AnnouncementTarget,
  RoleOption,
} from '@/modules/appadmin/types/announcement'
import { LEVEL_LABEL } from '@/modules/appadmin/types/announcement'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import Select from '@/shared/components/Select.vue'

const BODY_MAX = 2000
const TITLE_MAX = 120

const props = defineProps<{
  /** null = tambah baru. */
  initial: AnnouncementDetail | null
  roles: RoleOption[]
  saving: boolean
}>()

const emit = defineEmits<{
  close: []
  save: [payload: AnnouncementPayload]
}>()

const form = reactive({
  title: '',
  body: '',
  level: 'info' as AnnouncementLevel,
  target_type: 'all' as AnnouncementTarget,
  role_ids: [] as string[],
  start_date: '' as string,
  end_date: '' as string,
  is_active: true,
})
const errors = reactive<Record<string, string>>({})
const roleFilter = shallowRef('')
const touched = ref(false)

watch(
  () => props.initial,
  (a) => {
    touched.value = false
    Object.keys(errors).forEach((k) => delete errors[k])
    Object.assign(form, {
      title: a?.title ?? '',
      body: a?.body ?? '',
      level: a?.level ?? 'info',
      target_type: a?.target_type ?? 'all',
      role_ids: [...(a?.role_ids ?? [])],
      start_date: a?.start_date ?? '',
      end_date: a?.end_date ?? '',
      is_active: a?.is_active ?? true,
    })
  },
  { immediate: true },
)

const visibleRoles = computed(() => {
  const q = roleFilter.value.trim().toLowerCase()
  if (!q) return props.roles
  return props.roles.filter((r) => r.role_id.toLowerCase().includes(q) || r.role_name.toLowerCase().includes(q))
})

function validate(): boolean {
  Object.keys(errors).forEach((k) => delete errors[k])
  if (!form.title.trim()) errors.title = 'Judul wajib diisi'
  else if (form.title.length > TITLE_MAX) errors.title = `Judul maksimal ${TITLE_MAX} karakter`
  if (!form.body.trim()) errors.body = 'Isi pengumuman wajib diisi'
  else if (form.body.length > BODY_MAX) errors.body = `Isi maksimal ${BODY_MAX} karakter`
  if (form.target_type === 'roles' && form.role_ids.length === 0) errors.role_ids = 'Pilih minimal satu role'
  if (form.end_date && form.start_date && form.end_date < form.start_date) {
    errors.end_date = 'Tanggal selesai tidak boleh sebelum tanggal mulai'
  }
  return Object.keys(errors).length === 0
}

function submit() {
  touched.value = true
  if (!validate()) return
  emit('save', {
    title: form.title.trim(),
    body: form.body,
    level: form.level,
    target_type: form.target_type,
    role_ids: form.target_type === 'roles' ? [...form.role_ids] : [],
    start_date: form.start_date || null,
    end_date: form.end_date || null,
    is_active: form.is_active,
  })
}
</script>

<template>
  <Modal size="lg" @close="emit('close')">
    <template #header>
      <h2 class="text-base font-semibold">{{ initial ? 'Ubah Pengumuman' : 'Tambah Pengumuman' }}</h2>
    </template>

    <div class="space-y-4">
      <div>
        <label class="mb-1 block text-xs font-medium text-muted" for="ann-title">Judul <span class="text-red-500">*</span></label>
        <Input id="ann-title" v-model="form.title" size="sm" class="w-full" placeholder="Judul pengumuman" />
        <p v-if="errors.title" class="mt-0.5 text-xs text-red-500">{{ errors.title }}</p>
      </div>

      <div>
        <label class="mb-1 block text-xs font-medium text-muted" for="ann-body">Isi <span class="text-red-500">*</span></label>
        <textarea
          id="ann-body"
          v-model="form.body"
          rows="6"
          :maxlength="BODY_MAX"
          class="flex w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-foreground placeholder:text-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-background"
          placeholder="Teks biasa. Baris baru dipertahankan; tidak ada format/tautan."
        />
        <div class="mt-0.5 flex justify-between text-xs">
          <span class="text-red-500">{{ errors.body }}</span>
          <span class="tabular-nums text-muted">{{ form.body.length }}/{{ BODY_MAX }}</span>
        </div>
      </div>

      <div class="grid gap-4 sm:grid-cols-2">
        <div>
          <label class="mb-1 block text-xs font-medium text-muted" for="ann-level">Level</label>
          <Select id="ann-level" v-model="form.level" size="sm" class="w-full">
            <option value="info">{{ LEVEL_LABEL.info }}</option>
            <option value="warning">{{ LEVEL_LABEL.warning }}</option>
            <option value="critical">{{ LEVEL_LABEL.critical }} (wajib dibaca)</option>
          </Select>
        </div>
        <div class="flex items-end pb-1">
          <label class="flex cursor-pointer items-center gap-2 text-sm">
            <input v-model="form.is_active" type="checkbox" class="h-4 w-4 rounded border-border-strong accent-primary" />
            Aktif
          </label>
        </div>
      </div>

      <div class="grid gap-4 sm:grid-cols-2">
        <div>
          <span class="mb-1 block text-xs font-medium text-muted">Mulai tayang</span>
          <DateField v-model="form.start_date" />
          <p class="mt-0.5 text-xs text-muted">Kosong = hari ini.</p>
        </div>
        <div>
          <span class="mb-1 block text-xs font-medium text-muted">Sampai (inklusif)</span>
          <DateField v-model="form.end_date" :min="form.start_date || undefined" />
          <p v-if="errors.end_date" class="mt-0.5 text-xs text-red-500">{{ errors.end_date }}</p>
          <p v-else class="mt-0.5 text-xs text-muted">Kosong = tanpa batas akhir.</p>
        </div>
      </div>

      <fieldset>
        <legend class="mb-1 block text-xs font-medium text-muted">Target</legend>
        <div class="flex gap-5 text-sm">
          <label class="flex cursor-pointer items-center gap-2">
            <input v-model="form.target_type" type="radio" value="all" class="accent-primary" /> Semua user
          </label>
          <label class="flex cursor-pointer items-center gap-2">
            <input v-model="form.target_type" type="radio" value="roles" class="accent-primary" /> Role tertentu
          </label>
        </div>

        <div v-if="form.target_type === 'roles'" class="mt-3 space-y-2">
          <Input v-model="roleFilter" size="sm" class="w-full" placeholder="Cari role..." />
          <div class="max-h-44 overflow-y-auto rounded border border-border p-2">
            <p v-if="visibleRoles.length === 0" class="py-2 text-center text-xs text-muted">Role tidak ditemukan</p>
            <label
              v-for="r in visibleRoles"
              :key="r.role_id"
              class="flex cursor-pointer items-center gap-2 rounded px-1 py-1 text-sm hover:bg-surface-muted"
            >
              <input v-model="form.role_ids" type="checkbox" :value="r.role_id" class="h-4 w-4 rounded accent-primary" />
              <span class="font-mono text-xs font-medium">{{ r.role_id }}</span>
              <span class="text-muted">{{ r.role_name }}</span>
            </label>
          </div>
          <p class="text-xs text-muted">{{ form.role_ids.length }} role dipilih</p>
          <p v-if="errors.role_ids" class="text-xs text-red-500">{{ errors.role_ids }}</p>
        </div>
      </fieldset>

      <!-- Pratinjau teks biasa (interpolasi, bukan HTML). -->
      <div class="rounded border border-border bg-surface-muted p-3">
        <p class="mb-1 text-xs font-medium text-muted">Pratinjau</p>
        <p class="break-words text-sm font-semibold">{{ form.title || '(judul)' }}</p>
        <p class="mt-1 whitespace-pre-line break-words text-sm">{{ form.body || '(isi pengumuman)' }}</p>
      </div>
    </div>

    <template #footer>
      <div class="flex justify-end gap-2">
        <Button variant="outline" :disabled="saving" @click="emit('close')">Batal</Button>
        <Button variant="success" :disabled="saving" @click="submit">
          {{ saving ? 'Menyimpan...' : 'Simpan' }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
