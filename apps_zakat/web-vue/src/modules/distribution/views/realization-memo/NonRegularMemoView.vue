<script setup lang="ts">
import MemoPage from '@/modules/distribution/components/realization-memo/MemoPage.vue'
</script>

<template>
  <MemoPage
    menu-key="distribution.program.memo-non-regular"
    api-prefix="/api/distribution/realization-memo/non-regular"
    page-title="Memo Penyaluran Non Rutin"
    picker-heading="Tambah Program Non Rutin"
    search-label="Cari Program Non Rutin"
    delete-warning="Tindakan ini tidak dapat dibatalkan."
  />
</template>
