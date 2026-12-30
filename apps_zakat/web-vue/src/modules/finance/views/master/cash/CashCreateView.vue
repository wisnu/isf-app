<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import CashAccountForm from '@/modules/finance/components/cash/CashAccountForm.vue'

// Tambah / ubah Kas Besar (Cabang) lewat otorisasi. Route edit membawa param `accountNo`.
const route = useRoute()
const accountNo = computed(() => (typeof route.params.accountNo === 'string' ? route.params.accountNo : undefined))
</script>

<template>
  <CashAccountForm data-guide="cash.form" :key="accountNo ?? 'new'" kind="cash_branch" :account-no="accountNo" list-route="/finance/cash" />
</template>
