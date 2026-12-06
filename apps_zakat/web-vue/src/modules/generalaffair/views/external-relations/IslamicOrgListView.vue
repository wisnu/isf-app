<script setup lang="ts">
import ExternalOrgTableModal from '@/modules/generalaffair/components/external-relations/ExternalOrgTableModal.vue'
</script>

<template>
  <ExternalOrgTableModal
    menu-key="generalaffair.external-relations.islamic-org"
    api-base="/api/generalaffair/external-relations/islamic-organizations"
    contacts-segment="contacts"
    entity-label="Organisasi Islam"
    contact-label="Contact Person"
  />
</template>
