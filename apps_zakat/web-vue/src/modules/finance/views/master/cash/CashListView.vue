<script setup lang="ts">
import CashAccountList from '@/modules/finance/components/cash/CashAccountList.vue'
</script>

<template>
  <CashAccountList data-guide="cash.page" kind="cash_branch" menu-key="finance.cash" create-route="finance-cash-create" edit-route="finance-cash-edit" />
</template>
