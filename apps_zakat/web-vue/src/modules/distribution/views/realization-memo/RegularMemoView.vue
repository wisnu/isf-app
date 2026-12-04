<script setup lang="ts">
import MemoPage from '@/modules/distribution/components/realization-memo/MemoPage.vue'
</script>

<template>
  <MemoPage
    api-prefix="/api/distribution/realization-memo/regular"
    page-title="Memo Penyaluran Rutin"
    picker-heading="Tambah Program"
    search-label="Cari Program Rutin"
    delete-warning="Tindakan ini tidak dapat dibatalkan. Semua detail program akan ikut terhapus."
  />
</template>
