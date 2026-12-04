<script setup lang="ts">
import RealizationPage from '@/modules/distribution/components/realization/RealizationPage.vue'
</script>

<template>
  <RealizationPage
    api-prefix="/api/distribution/realization/regular"
    page-title="Realisasi Program Rutin"
    realization-type="R"
  />
</template>
