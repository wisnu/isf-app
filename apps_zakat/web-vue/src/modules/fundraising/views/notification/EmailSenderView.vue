<script setup lang="ts">
import { onMounted, shallowRef } from 'vue'

import Alert from '@/shared/components/Alert.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import { api, ApiError } from '@/shared/api/client'
import type { EmailSenderResponse } from '@/modules/fundraising/types/notification'

const sender = shallowRef<EmailSenderResponse | null>(null)
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

async function load() {
  loading.value = true
  errorMsg.value = null
  try {
    sender.value = await api.get<EmailSenderResponse>('/api/fundraising/notification/email/sender')
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat pengaturan pengirim'
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="flex flex-col gap-4">
    <PageHeader title="Pengaturan Pengirim Email" subtitle="Alamat pengirim email notifikasi (hanya lihat)" />

    <Alert variant="warning">
      Kredensial (kata sandi) pengirim tidak ditampilkan dan tidak dapat diubah dari aplikasi ini.
      Pengiriman email belum diaktifkan.
    </Alert>

    <Alert v-if="errorMsg" variant="destructive" :message="errorMsg" />

    <div v-else class="rounded-lg border border-border bg-surface p-4 shadow-sm max-w-xl" data-guide="email-sender.address">
      <p v-if="loading" class="text-sm text-muted">Memuat...</p>
      <template v-else-if="sender">
        <p class="mb-1 text-xs font-semibold text-muted uppercase tracking-wide">Alamat Email Pengirim</p>
        <p v-if="sender.configured" class="text-sm font-medium">{{ sender.email_address }}</p>
        <p v-else class="text-sm text-muted">Belum dikonfigurasi</p>
      </template>
    </div>
  </div>
</template>
