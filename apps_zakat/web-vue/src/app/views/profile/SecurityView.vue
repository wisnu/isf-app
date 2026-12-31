<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Fingerprint, MonitorSmartphone, Plus } from 'lucide-vue-next'
import { api, ApiError } from '@/shared/api/client'
import { useAuthStore } from '@/app/stores/auth.store'
import { listSessions, markPasskeyDevice, usePasskey } from '@/shared/composables/usePasskey'
import type { DeviceSession, Passkey } from '@/shared/composables/usePasskey'
import { unsubscribeLocalPush } from '@/shared/composables/usePushNotifications'
import { useToast } from '@/shared/composables/useToast'
import { dmy, dmyt } from '@/shared/utils/date'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import Card from '@/shared/components/Card.vue'
import CardHeader from '@/shared/components/CardHeader.vue'
import CardTitle from '@/shared/components/CardTitle.vue'
import CardContent from '@/shared/components/CardContent.vue'
import Modal from '@/shared/components/Modal.vue'
import PasskeyRegistrationDialog from '@/shared/components/PasskeyRegistrationDialog.vue'

const auth = useAuthStore()
const router = useRouter()
const toast = useToast()
const { supported, config, loadConfig, listPasskeys, removePasskey } = usePasskey()
const passkeys = ref<Passkey[]>([])
const sessions = ref<DeviceSession[]>([])
const loadingPasskeys = ref(true)
const loadingSessions = ref(true)
const passkeysError = ref(false)
const sessionsError = ref(false)
const registering = ref(false)
const busy = ref(false)
type Action = { kind: 'passkey'; item: Passkey } | { kind: 'session'; item: DeviceSession } | { kind: 'others' }
const action = ref<Action | null>(null)

const methods: Record<string, string> = { password: 'Password', google: 'Google', passkey: 'Passkey' }

async function loadPasskeys() {
  loadingPasskeys.value = true
  passkeysError.value = false
  try {
    passkeys.value = await listPasskeys()
    if (!passkeys.value.length && auth.user) markPasskeyDevice(auth.user.username, false)
  } catch {
    passkeysError.value = true
    toast.error('Gagal memuat daftar passkey.')
  } finally {
    loadingPasskeys.value = false
  }
}

async function loadSessions() {
  loadingSessions.value = true
  sessionsError.value = false
  try {
    sessions.value = await listSessions()
  } catch {
    sessionsError.value = true
    toast.error('Gagal memuat daftar perangkat.')
  } finally {
    loadingSessions.value = false
  }
}

onMounted(() => {
  void loadConfig().catch(() => toast.error('Gagal memuat konfigurasi passkey.'))
  void loadPasskeys()
  void loadSessions()
})

function closeAction() {
  if (!busy.value) action.value = null
}

async function execute() {
  const selected = action.value
  if (!selected || busy.value) return
  busy.value = true
  try {
    if (selected.kind === 'passkey') {
      await removePasskey(selected.item.id)
      toast.success('Passkey dihapus.')
      await loadPasskeys()
    } else if (selected.kind === 'others') {
      await api.post('/api/auth/sessions/revoke-others', {})
      toast.success('Semua perangkat lain telah dikeluarkan.')
      await loadSessions()
    } else {
      await api.delete(`/api/auth/sessions/${selected.item.id}`)
      toast.success('Perangkat telah dikeluarkan.')
      if (selected.item.current) {
        await unsubscribeLocalPush()
        auth.clearSession()
        await router.replace({ name: 'login' })
      } else {
        await loadSessions()
      }
    }
    action.value = null
  } catch (error) {
    toast.error(error instanceof ApiError ? error.message : 'Gagal menjalankan tindakan.')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="space-y-4">
    <Card data-guide="security.passkey">
      <CardHeader class="flex flex-col items-start gap-3 sm:flex-row sm:items-center sm:justify-between">
        <CardTitle class="flex items-center gap-2"><Fingerprint class="w-5 h-5" /> Passkey</CardTitle>
        <Button :disabled="!supported || !config.enabled || loadingPasskeys || busy || registering" @click="registering = true">
          <Plus class="w-4 h-4" /> Tambah passkey
        </Button>
      </CardHeader>
      <CardContent class="space-y-3">
        <p class="text-sm text-muted">Masuk menggunakan sidik jari, wajah, atau PIN perangkat.</p>
        <Alert v-if="!config.enabled">Layanan passkey belum tersedia.</Alert>
        <Alert v-else-if="!supported">Perangkat ini belum mendukung passkey.</Alert>
        <p v-if="loadingPasskeys" role="status" class="text-sm text-muted">Memuat passkey…</p>
        <Alert v-else-if="passkeysError" variant="destructive">Gagal memuat passkey. <Button variant="outline" size="sm" @click="loadPasskeys">Coba lagi</Button></Alert>
        <p v-else-if="!passkeys.length" class="text-sm text-muted">Belum ada passkey terdaftar.</p>
        <ul v-else class="divide-y divide-border">
          <li v-for="item in passkeys" :key="item.id" data-testid="passkey-row" class="flex flex-col gap-3 py-3 sm:flex-row sm:items-center sm:justify-between">
            <div class="min-w-0 space-y-1">
              <p class="font-medium break-words">{{ item.name }}</p>
              <p class="text-xs text-muted">Dibuat {{ dmy(item.created_at) }} · Terakhir dipakai {{ dmy(item.last_used_at) || 'Belum pernah' }}</p>
            </div>
            <Button variant="outline" size="sm" :disabled="busy" @click="action = { kind: 'passkey', item }">Hapus</Button>
          </li>
        </ul>
      </CardContent>
    </Card>

    <Card data-guide="security.devices">
      <CardHeader class="flex flex-col items-start gap-3 sm:flex-row sm:items-center sm:justify-between">
        <CardTitle class="flex items-center gap-2"><MonitorSmartphone class="w-5 h-5" /> Perangkat yang login</CardTitle>
        <Button variant="outline" class="h-auto whitespace-normal" data-guide="security.revoke-others" :disabled="loadingSessions || busy || !sessions.some(item => !item.current)" @click="action = { kind: 'others' }">
          Keluarkan semua perangkat lain
        </Button>
      </CardHeader>
      <CardContent class="space-y-3">
        <p class="text-sm text-muted">Kelola sesi aktif dan keluarkan perangkat yang tidak Anda gunakan.</p>
        <p v-if="loadingSessions" role="status" class="text-sm text-muted">Memuat perangkat…</p>
        <Alert v-else-if="sessionsError" variant="destructive">Gagal memuat perangkat. <Button variant="outline" size="sm" @click="loadSessions">Coba lagi</Button></Alert>
        <p v-else-if="!sessions.length" class="text-sm text-muted">Tidak ada sesi aktif.</p>
        <ul v-else class="divide-y divide-border">
          <li v-for="item in sessions" :key="item.id" data-testid="device-row" :data-session-id="item.id"
            class="flex flex-col gap-3 py-3 sm:flex-row sm:items-center sm:justify-between">
            <div class="min-w-0 space-y-1">
              <div class="flex flex-wrap items-center gap-2">
                <p class="font-medium break-words">{{ item.device }}</p>
                <span v-if="item.current" class="rounded-full bg-primary/10 px-2 py-0.5 text-xs text-primary">Perangkat ini</span>
              </div>
              <p class="text-xs text-muted">{{ methods[item.auth_method] ?? item.auth_method }} · Terakhir aktif {{ dmyt(item.last_seen_at) }}</p>
            </div>
            <Button variant="outline" size="sm" :disabled="busy" @click="action = { kind: 'session', item }">Keluarkan</Button>
          </li>
        </ul>
      </CardContent>
    </Card>
    <PasskeyRegistrationDialog v-if="registering" @close="registering = false" @registered="loadPasskeys" />
    <Modal v-if="action" :title="action.kind === 'passkey' ? 'Hapus passkey?' : 'Keluarkan perangkat?'" size="sm" @close="closeAction">
      <p v-if="action.kind === 'passkey'" class="text-sm">Hapus passkey {{ action.item.name }} dari akun Anda?</p>
      <p v-else-if="action.kind === 'others'" class="text-sm">Semua perangkat lain akan keluar dari akun Anda dan notifikasi otorisasinya dinonaktifkan.</p>
      <p v-else class="text-sm">
        Keluarkan {{ action.item.device }} dari akun Anda?
        {{ action.item.current ? 'Anda akan kembali ke halaman login.' : 'Notifikasi otorisasi perangkat ini juga dinonaktifkan.' }}
      </p>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" :disabled="busy" @click="closeAction">Batal</Button>
          <Button variant="destructive" :disabled="busy" @click="execute">{{ busy ? 'Memproses…' : action.kind === 'passkey' ? 'Hapus' : 'Keluarkan' }}</Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
