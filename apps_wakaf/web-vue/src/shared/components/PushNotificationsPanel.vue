<script setup lang="ts">
import { watch } from 'vue'

import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import { usePushNotifications } from '@/shared/composables/usePushNotifications'

/** Isi dialog Notifikasi Otorisasi: `prompt` (setelah login) atau `settings` (menu avatar). */
const props = defineProps<{ mode: 'prompt' | 'settings' }>()
const emit = defineEmits<{ done: []; later: [] }>()

const { supported, needsInstall, permission, subscribed, enabled, eligible, loading, subscribe, unsubscribe, sendTest } =
  usePushNotifications()

// Tawaran setelah login selesai begitu notifikasi berhasil aktif.
watch(subscribed, (value) => {
  if (value && props.mode === 'prompt') emit('done')
})
</script>

<template>
  <div class="space-y-3" :aria-busy="loading">
    <p class="text-sm text-muted">
      Terima notifikasi di perangkat ini saat ada submission yang menunggu otorisasi Anda.
      Isi notifikasi hanya jumlah antrean, tanpa nama atau nominal.
    </p>
    <p v-if="loading && !enabled" class="text-sm text-muted">Memuat...</p>
    <Alert v-else-if="!eligible">Akun Anda tidak memiliki akses otorisasi.</Alert>
    <Alert v-else-if="!enabled">Layanan notifikasi otorisasi sedang nonaktif.</Alert>
    <Alert v-else-if="needsInstall">Pasang aplikasi ke Layar Utama dulu, lalu buka dari ikon aplikasi.</Alert>
    <Alert v-else-if="!supported">Notifikasi push tidak didukung di browser ini.</Alert>
    <Alert v-else-if="permission === 'denied'" class="border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-200">
      Izin notifikasi diblokir. Buka pengaturan situs di browser untuk mengizinkan notifikasi.
    </Alert>
    <template v-else>
      <p role="status" class="text-sm font-medium">
        {{ loading ? 'Memproses...' : subscribed ? 'Notifikasi aktif di perangkat ini.' : 'Notifikasi belum aktif di perangkat ini.' }}
      </p>
      <div class="flex flex-wrap justify-end gap-2">
        <template v-if="subscribed">
          <Button variant="outline" class="min-h-11" :disabled="loading" @click="unsubscribe">Nonaktifkan</Button>
          <Button class="min-h-11" :disabled="loading" @click="sendTest">Kirim tes</Button>
        </template>
        <template v-else>
          <Button v-if="mode === 'prompt'" variant="ghost" class="min-h-11" :disabled="loading" @click="emit('later')">
            Nanti
          </Button>
          <Button class="min-h-11" :disabled="loading" @click="subscribe">Aktifkan</Button>
        </template>
      </div>
    </template>
  </div>
</template>
