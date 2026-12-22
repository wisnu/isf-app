<script setup lang="ts">
import RealizationPage from '@/modules/distribution/components/realization/RealizationPage.vue'
</script>

<template>
  <RealizationPage
    menu-key="distribution.realization.non-regular.list"
    api-prefix="/api/distribution/realization/non-regular"
    page-title="Realisasi Program Non Rutin"
    realization-type="N"
  />
</template>
