<script setup lang="ts">
import { Save } from 'lucide-vue-next'
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute } from 'vue-router'

import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import { api, ApiError } from '@/shared/api/client'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'
import { dmy } from '@/shared/utils/date'
import type { TemplateKind, TemplateResponse } from '@/modules/fundraising/types/notification'

const props = defineProps<{ kind: TemplateKind }>()

const route = useRoute()
const toast = useToast()
// menu_key dibaca dari meta route (sumber tunggal: registry di routes.ts).
const perm = usePermission(String(route.meta.menu_key ?? ''))

const info = ref<TemplateResponse | null>(null)
const subject = shallowRef('')
const body = shallowRef('')
const loading = shallowRef(false)
const saving = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

const isEmail = computed(() => info.value?.channel === 'email')
const maxBody = computed(() => info.value?.max_body_length ?? 160)
const maxSubject = computed(() => info.value?.max_subject_length ?? 30)
const savedBody = computed(() => info.value?.template?.body ?? '')
const savedSubject = computed(() => info.value?.template?.subject ?? '')
const dirty = computed(() => body.value !== savedBody.value || (isEmail.value && subject.value !== savedSubject.value))
const overLimit = computed(() => body.value.length > maxBody.value || (isEmail.value && subject.value.length > maxSubject.value))
const canSave = computed(
  () => perm.canEdit.value && dirty.value && !overLimit.value && !saving.value && body.value.trim() !== '' && (!isEmail.value || subject.value.trim() !== ''),
)
const updatedLabel = computed(() => {
  const t = info.value?.template
  if (!t?.updated_at) return ''
  return `${dmy(t.updated_at)} ${t.updated_at.slice(11, 16)}${t.updated_by ? ` oleh ${t.updated_by}` : ''}`
})

function apply(res: TemplateResponse) {
  info.value = res
  body.value = res.template?.body ?? ''
  subject.value = res.template?.subject ?? ''
}

async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    apply(await api.get<TemplateResponse>(`/api/fundraising/notification/templates/${props.kind}`))
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat template'
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!canSave.value) return
  saving.value = true
  try {
    const res = await api.put<TemplateResponse>(`/api/fundraising/notification/templates/${props.kind}`, {
      body: body.value,
      subject: isEmail.value ? subject.value : null,
    })
    apply(res)
    toast.success(res.changed === false ? 'Tidak ada perubahan pada template' : 'Template berhasil disimpan')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal menyimpan template')
  } finally {
    saving.value = false
  }
}

function insertPlaceholder(tag: string) {
  if (!perm.canEdit.value) return
  body.value += tag
}

onMounted(load)
</script>

<template>
  <div class="flex flex-col gap-4">
    <PageHeader
      :title="info?.label ?? 'Pengaturan Pesan'"
      :subtitle="isEmail ? 'Template email — hanya mengubah isi pesan; pengiriman belum diaktifkan' : 'Template SMS — hanya mengubah isi pesan; pengiriman belum diaktifkan'"
    />

    <Alert v-if="errorMsg" variant="destructive" :message="errorMsg" />

    <div v-else class="rounded-lg border border-border bg-surface p-4 shadow-sm flex flex-col gap-4 max-w-3xl" data-guide="template.editor">
      <div v-if="loading" class="text-sm text-muted">Memuat template...</div>
      <template v-else-if="info">
        <p v-if="!info.template" class="text-sm text-amber-600 dark:text-amber-400">
          Belum ada template aktif untuk jenis pesan ini.
        </p>

        <div v-if="isEmail">
          <label class="mb-1 block text-xs font-medium text-muted" for="tpl-subject">Subjek</label>
          <Input id="tpl-subject" v-model="subject" :class="perm.canEdit.value ? '' : 'pointer-events-none opacity-70'" />
          <p class="mt-1 text-xs tabular-nums" :class="subject.length > maxSubject ? 'text-red-600 dark:text-red-400' : 'text-muted'">
            {{ subject.length }}/{{ maxSubject }} karakter
          </p>
        </div>

        <div>
          <label class="mb-1 block text-xs font-medium text-muted" for="tpl-body">Isi Pesan</label>
          <textarea
            id="tpl-body"
            v-model="body"
            :readonly="!perm.canEdit.value"
            :rows="isEmail ? 12 : 5"
            class="w-full rounded-md border border-border-strong bg-surface px-3 py-2 text-sm text-foreground placeholder:text-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          />
          <p class="mt-1 text-xs tabular-nums" :class="body.length > maxBody ? 'text-red-600 dark:text-red-400' : 'text-muted'">
            {{ body.length }}/{{ maxBody }} karakter
          </p>
        </div>

        <div v-if="info.placeholders.length" data-guide="template.placeholders" class="flex flex-wrap items-center gap-2 text-xs text-muted">
          <span>Penanda yang dikenali:</span>
          <button
            v-for="p in info.placeholders"
            :key="p"
            type="button"
            class="rounded border border-border bg-surface-muted px-2 py-0.5 font-mono"
            :disabled="!perm.canEdit.value"
            @click="insertPlaceholder(p)"
          >
            {{ p }}
          </button>
        </div>
        <p v-else-if="isEmail" class="text-xs text-muted">
          Template ulang tahun email hanya disimpan; belum ada penanda yang dikenali.
        </p>

        <div class="flex items-center justify-between gap-3">
          <p class="text-xs text-muted">
            <template v-if="updatedLabel">Terakhir diubah {{ updatedLabel }}</template>
          </p>
          <Button v-if="perm.canEdit.value" data-guide="template.save" :disabled="!canSave" @click="save">
            <Save class="w-4 h-4 mr-1" /> Simpan
          </Button>
          <p v-else class="text-xs text-muted">Anda hanya memiliki akses lihat.</p>
        </div>
      </template>
    </div>
  </div>
</template>
