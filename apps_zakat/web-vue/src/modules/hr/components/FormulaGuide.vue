<script setup lang="ts">
import { Info } from 'lucide-vue-next'

import { FORMULA_VARIABLES } from '../types/payroll'
</script>

<template>
  <div class="rounded border border-border bg-surface-muted px-3 py-2 space-y-1.5">
    <p class="flex items-center gap-1.5 text-2xs font-semibold uppercase tracking-wide text-muted">
      <Info aria-hidden="true" class="w-3.5 h-3.5" /> Panduan rumus
    </p>
    <p class="text-xs text-secondary">
      Operator: <span class="font-mono">+ − * /</span>, pembanding <span class="font-mono">= &lt; &gt;</span>, cabang dipisah
      <span class="font-mono">;</span>, kondisi <span class="font-mono">kondisi:ekspresi</span>. Sufiks
      <span class="font-mono">Rb</span> berarti ribuan (<span class="font-mono">40Rb</span> = 40.000; bukan
      <span class="font-mono">Rp</span>). Rumus divalidasi server saat diajukan.
    </p>
    <ul class="flex flex-wrap gap-1">
      <li
        v-for="v in FORMULA_VARIABLES"
        :key="v.name"
        :title="v.hint"
        class="rounded border border-border bg-surface px-1.5 py-px text-2xs font-mono text-foreground cursor-help"
      >{{ v.name }}</li>
    </ul>
    <p class="text-2xs text-muted">Arahkan kursor ke variabel untuk melihat artinya. Variabel Cuti/reimburse/plafond tidak aktif.</p>
  </div>
</template>
