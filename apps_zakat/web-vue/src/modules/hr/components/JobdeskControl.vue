<script setup lang="ts">
import { Download, Upload } from 'lucide-vue-next'
import { shallowRef, useTemplateRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import { useToast } from '@/shared/composables/useToast'

// Upload/unduh file Job Desk (.doc/.docx/.pdf, maks 10 MB). Validasi sisi klien hanya
// kemudahan UX — validasi otoritatif (ekstensi, magic bytes, ukuran) ada di server.
const props = defineProps<{
  /** Path BFF tanpa `/jobdesk`, mis. `/api/hr/master/positions/STAFF` */
  basePath: string
  hasJobdesk: boolean
  canUpload: boolean
  downloadName: string
}>()
const emit = defineEmits<{ changed: [] }>()

const MAX_BYTES = 10 * 1024 * 1024
const ALLOWED = ['doc', 'docx', 'pdf']

const toast = useToast()
const loading = shallowRef(false)
const fileInput = useTemplateRef<HTMLInputElement>('fileInput')

function pick() {
  fileInput.value?.click()
}

async function onFile(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  const ext = file.name.includes('.') ? file.name.split('.').pop()!.toLowerCase() : ''
  if (!ALLOWED.includes(ext)) {
    toast.error('Format file harus .doc, .docx, atau .pdf')
    return
  }
  if (file.size > MAX_BYTES) {
    toast.error('Ukuran file maksimal 10 MB')
    return
  }
  loading.value = true
  try {
    const fd = new FormData()
    fd.append('file', file)
    await api.upload(`${props.basePath}/jobdesk`, fd)
    toast.success('Job Desk berhasil diunggah')
    emit('changed')
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : 'Gagal mengunggah Job Desk')
  } finally {
    loading.value = false
  }
}

async function download() {
  loading.value = true
  try {
    await api.downloadBlob(`${props.basePath}/jobdesk`, props.downloadName)
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : 'Gagal mengunduh Job Desk')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="flex items-center gap-2">
    <span v-if="!hasJobdesk" class="text-xs text-muted italic">Belum ada file</span>
    <Button v-if="hasJobdesk" variant="outline" size="sm" :disabled="loading" @click="download">
      <Download aria-hidden="true" class="w-3.5 h-3.5" />
      Unduh
    </Button>
    <template v-if="canUpload">
      <input ref="fileInput" type="file" accept=".doc,.docx,.pdf" class="hidden" @change="onFile" />
      <Button variant="outline" size="sm" :disabled="loading" @click="pick">
        <Upload aria-hidden="true" class="w-3.5 h-3.5" />
        {{ hasJobdesk ? 'Ganti' : 'Unggah' }}
      </Button>
    </template>
  </div>
</template>
