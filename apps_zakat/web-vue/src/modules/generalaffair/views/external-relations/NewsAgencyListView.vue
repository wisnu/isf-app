<script setup lang="ts">
import ExternalOrgTableModal from '@/modules/generalaffair/components/external-relations/ExternalOrgTableModal.vue'
</script>

<template>
  <ExternalOrgTableModal
    title="Kantor Berita"
    subtitle="Kelola data kantor berita dan narahubungnya."
    menu-key="generalaffair.external-relations.news-agency"
    api-base="/api/generalaffair/external-relations/news-agencies"
    contacts-segment="journalists"
    entity-label="Kantor Berita"
    contact-label="Wartawan"
  />
</template>
