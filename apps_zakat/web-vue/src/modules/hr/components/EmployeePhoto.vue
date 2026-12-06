<script setup lang="ts">
import { UserRound } from 'lucide-vue-next'
import { onBeforeUnmount, shallowRef, watch } from 'vue'

import { blob } from '@/shared/api/client'

// Foto karyawan via BFF (blob → object URL). URL di-revoke saat ganti/unmount. Gagal/404 → placeholder.
const props = defineProps<{
  employeeId: string
  type: 'profile' | 'signature' | 'initial_paraf'
  /** Naikkan nilai ini untuk memuat ulang (mis. setelah upload). */
  version?: number
  alt?: string
  class?: string
}>()

const url = shallowRef<string | null>(null)
const loading = shallowRef(false)
let seq = 0

function revoke() {
  if (url.value) URL.revokeObjectURL(url.value)
  url.value = null
}

async function load() {
  const mine = ++seq
  loading.value = true
  try {
    const res = await blob(`/api/hr/employees/${encodeURIComponent(props.employeeId)}/photos/${props.type}`)
    if (mine !== seq) return
    revoke()
    url.value = URL.createObjectURL(res.blob)
  } catch {
    if (mine === seq) revoke()
  } finally {
    if (mine === seq) loading.value = false
  }
}

watch(() => [props.employeeId, props.type, props.version], load, { immediate: true })
onBeforeUnmount(() => {
  seq++
  revoke()
})
</script>

<template>
  <div
    :class="['flex items-center justify-center overflow-hidden rounded border border-border bg-surface-muted', props.class ?? 'h-32 w-28']"
  >
    <img v-if="url" :src="url" :alt="alt ?? 'Foto karyawan'" class="h-full w-full object-cover" />
    <span v-else-if="loading" class="text-2xs text-muted">Memuat...</span>
    <UserRound v-else aria-hidden="true" class="h-8 w-8 text-muted" />
  </div>
</template>
