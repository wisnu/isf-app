<script setup lang="ts">
defineProps<{ label: string }>()
</script>

<template>
  <div class="mb-3">
    <label class="text-xs text-muted font-medium block mb-1.5">
      {{ label }}
    </label>
    <slot />
  </div>
</template>
