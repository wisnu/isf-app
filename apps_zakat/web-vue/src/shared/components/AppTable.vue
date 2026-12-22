<script setup lang="ts">
defineOptions({ inheritAttrs: false })
defineProps<{ sticky?: boolean }>()
</script>

<template>
  <div class="overflow-x-auto" v-bind="$attrs">
    <table v-stack-mobile class="data-table">
      <thead>
        <slot name="head" />
      </thead>
      <tbody>
        <slot />
      </tbody>
    </table>
  </div>
</template>
