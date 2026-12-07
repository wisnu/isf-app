<script setup lang="ts">
import ExternalOrgTableModal from '@/modules/generalaffair/components/external-relations/ExternalOrgTableModal.vue'
</script>

<template>
  <ExternalOrgTableModal
    title="BAZNAS, FOZ & FORSIMTA"
    subtitle="Kelola data BAZNAS, FOZ, FORSIMTA dan organisasi Islam lainnya."
    menu-key="generalaffair.external-relations.islamic-org"
    api-base="/api/generalaffair/external-relations/islamic-organizations"
    contacts-segment="contacts"
    entity-label="Organisasi Islam"
    contact-label="Contact Person"
  />
</template>
