<script setup lang="ts">
import CashAccountList from '@/modules/finance/components/cash/CashAccountList.vue'
</script>

<template>
  <CashAccountList data-guide="petty-cash-list.page" kind="petty_cash" menu-key="finance.petty_cash" create-route="finance-petty-cash-create" edit-route="finance-petty-cash-edit" />
</template>
