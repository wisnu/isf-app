<script setup lang="ts">
defineProps<{ class?: string }>()
</script>

<template>
  <img class="object-contain"
    src="@/assets/logo.svg"
    alt="Logo Zakat"
    :class="$props.class"
    aria-hidden="true"
  />
</template>
