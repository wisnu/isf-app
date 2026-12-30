<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import CashAccountForm from '@/modules/finance/components/cash/CashAccountForm.vue'

// Tambah / ubah Kas Kecil lewat otorisasi. Route edit membawa param `accountNo`.
const route = useRoute()
const accountNo = computed(() => (typeof route.params.accountNo === 'string' ? route.params.accountNo : undefined))
</script>

<template>
  <CashAccountForm data-guide="petty-cash-form.page" :key="accountNo ?? 'new'" kind="petty_cash" :account-no="accountNo" list-route="/finance/petty-cash" />
</template>
