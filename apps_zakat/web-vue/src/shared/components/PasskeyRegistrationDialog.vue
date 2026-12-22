<script setup lang="ts">
import { ref } from 'vue'
import { Fingerprint } from 'lucide-vue-next'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/app/stores/auth.store'
import { ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dismissPasskey, isPasskeyCancelled, listSessions, markPasskeyDevice, needsPassword, usePasskey } from '@/shared/composables/usePasskey'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Label from '@/shared/components/Label.vue'
import Modal from '@/shared/components/Modal.vue'

const props = defineProps<{ offer?: boolean }>()
const emit = defineEmits<{ close: []; registered: [] }>()
const auth = useAuthStore()
const router = useRouter()
const toast = useToast()
const { registerPasskey } = usePasskey()
const name = ref('')
const password = ref('')
const passwordRequired = ref(false)
const busy = ref(false)
const username = auth.user?.username

function close() {
  if (busy.value) return
  if (props.offer && username) dismissPasskey(username)
  emit('close')
}

async function register() {
  if (busy.value) return
  busy.value = true
  try {
    if (!passwordRequired.value) {
      const current = (await listSessions()).find(session => session.current)
      if (needsPassword(current)) {
        passwordRequired.value = true
        return
      }
    }
    await registerPasskey(name.value.trim() || undefined, passwordRequired.value ? password.value : undefined)
    if (username) markPasskeyDevice(username, true)
    toast.success('Passkey berhasil ditambahkan.')
    emit('registered')
    emit('close')
  } catch (error) {
    if (!isPasskeyCancelled(error)) {
      // Sesi dapat melewati batas 10 menit di antara list dan register/options.
      if (!passwordRequired.value && error instanceof ApiError && error.code === 'REAUTH_REQUIRED') {
        passwordRequired.value = true
        toast.warning('Masukkan password untuk menambahkan passkey.')
      } else {
        toast.error(error instanceof ApiError ? error.message : 'Gagal menambahkan passkey.')
      }
    }
  } finally {
    password.value = ''
    busy.value = false
  }
}

async function loginAgain() {
  busy.value = true
  try {
    await auth.logout()
    toast.success('Silakan masuk kembali untuk menambahkan passkey.')
    await router.replace({ name: 'login', query: { redirect: '/profile/security' } })
  } catch {
    toast.error('Gagal keluar dari sesi.')
    await router.replace({ name: 'login' })
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal :title="offer ? 'Masuk lebih cepat dengan sidik jari / wajah?' : 'Tambah passkey'" size="sm" @close="close">
    <form class="space-y-4" @submit.prevent="register">
      <p v-if="offer" class="flex items-start gap-3 text-sm text-secondary">
        <Fingerprint class="w-8 h-8 shrink-0 text-primary" />
        Gunakan sidik jari, wajah, atau PIN perangkat untuk masuk ke akun Anda.
      </p>
      <div class="space-y-1">
        <Label for="passkey-name">Nama passkey (opsional)</Label>
        <Input id="passkey-name" v-model="name" maxlength="100" :disabled="busy" placeholder="Mis. Laptop kantor" />
      </div>
      <template v-if="passwordRequired">
        <p class="text-sm text-secondary">Untuk menambahkan passkey, masukkan password akun Anda. Jika akun Anda hanya menggunakan Google, silakan masuk ulang.</p>
        <Label for="passkey-password">Password</Label>
        <Input id="passkey-password" v-model="password" type="password" autocomplete="current-password" required :disabled="busy" />
        <Button variant="outline" :disabled="busy" @click="loginAgain">Masuk ulang</Button>
      </template>
      <div class="flex flex-wrap justify-end gap-2">
        <Button variant="outline" :disabled="busy" @click="close">{{ offer ? 'Nanti' : 'Batal' }}</Button>
        <Button type="submit" :disabled="busy">{{ busy ? 'Memproses…' : 'Tambah passkey' }}</Button>
      </div>
    </form>
  </Modal>
</template>
