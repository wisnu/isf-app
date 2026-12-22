<script setup lang="ts">
import RealizationPage from '@/modules/distribution/components/realization/RealizationPage.vue'
</script>

<template>
  <RealizationPage
    menu-key="distribution.realization.regular.list"
    api-prefix="/api/distribution/realization/regular"
    page-title="Realisasi Program Rutin"
    realization-type="R"
  />
</template>
