<script setup lang="ts">
import { Bell } from 'lucide-vue-next'

import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Card from '@/shared/components/Card.vue'
import CardContent from '@/shared/components/CardContent.vue'
import CardHeader from '@/shared/components/CardHeader.vue'
import CardTitle from '@/shared/components/CardTitle.vue'
import { usePushNotifications } from '@/shared/composables/usePushNotifications'

const { supported, needsInstall, permission, subscribed, enabled, eligible, loading, subscribe, unsubscribe, sendTest } =
  usePushNotifications()
</script>

<template>
  <Card v-if="eligible" class="max-w-2xl" :aria-busy="loading">
    <CardHeader>
      <CardTitle class="flex items-center gap-2">
        <Bell class="w-4 h-4 text-muted shrink-0" aria-hidden="true" />
        Notifikasi Otorisasi
      </CardTitle>
    </CardHeader>
    <CardContent class="space-y-3">
      <p class="text-sm text-muted">Terima notifikasi saat ada submission yang menunggu otorisasi Anda.</p>
      <Alert v-if="!enabled">Layanan notifikasi otorisasi sedang nonaktif.</Alert>
      <Alert v-else-if="needsInstall">Pasang aplikasi ke Layar Utama dulu.</Alert>
      <Alert v-else-if="!supported">Notifikasi push tidak didukung di browser ini.</Alert>
      <Alert v-else-if="permission === 'denied'" variant="warning">
        Izin notifikasi diblokir. Buka pengaturan browser untuk mengizinkan notifikasi.
      </Alert>
      <template v-else>
        <p role="status" class="text-sm">
          {{ loading ? 'Memproses...' : subscribed ? 'Notifikasi aktif di perangkat ini.' : 'Notifikasi nonaktif di perangkat ini.' }}
        </p>
        <div class="flex flex-wrap gap-2">
          <template v-if="subscribed">
            <Button variant="outline" class="min-h-11" :disabled="loading" @click="unsubscribe">Nonaktifkan</Button>
            <Button class="min-h-11" :disabled="loading" @click="sendTest">Kirim tes</Button>
          </template>
          <Button v-else class="min-h-11" :disabled="loading" @click="subscribe">Aktifkan</Button>
        </div>
      </template>
    </CardContent>
  </Card>
</template>
