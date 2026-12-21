<script setup lang="ts">
import { Building2 } from 'lucide-vue-next'
import { computed } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import BranchSelect from '@/shared/components/BranchSelect.vue'

// Filter cabang dashboard (L-g/L-k). Hanya kosmetik: cabang efektif SELALU
// diputuskan BFF dari session (single → primary_branch; all → pilihan ini).
// - single : badge read-only cabang sendiri.
// - all    : pilih cabang (default primary_branch). Agregat seluruh cabang
//            hanya di Dashboard Konsolidasi.
const model = defineModel<string>({ required: true })

const auth = useAuthStore()
const isAllAccess = computed(() => auth.user?.branch_access === 'all')
</script>

<template>
  <div class="flex items-center gap-2">
    <span class="text-sm text-muted">Cabang:</span>
    <div v-if="isAllAccess" class="w-56 max-lg:min-w-0 max-lg:flex-1">
      <BranchSelect
        v-model="model"
        endpoint="/api/finance/dashboard/branches"
        placeholder="Cabang default"
      />
    </div>
    <span
      v-else
      class="inline-flex h-10 items-center gap-1.5 rounded-md border border-border bg-surface px-3 text-sm text-foreground"
    >
      <Building2 class="h-4 w-4 text-muted" />
      {{ auth.user?.primary_branch ?? '–' }}
    </span>
  </div>
</template>
