<script setup lang="ts">
defineProps<{ class?: string }>()
</script>

<template>
  <img
    src="@/assets/logo.svg"
    alt="Logo Wakaf"
    :class="['object-contain', $props.class]"
    aria-hidden="true"
  />
</template>
