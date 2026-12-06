<script setup lang="ts">
import type { AppraisalItemNode } from '../types/performance'

// Baris rekursif pohon penilaian (kelompok -> indikator). Teks selalu lewat interpolasi (tanpa v-html).
defineProps<{ nodes: AppraisalItemNode[]; depth?: number }>()

function label(n: AppraisalItemNode): string {
  return (!n.children.length && n.description ? n.description : n.parameter_name) ?? n.parameter_id
}
</script>

<template>
  <template v-for="n in nodes" :key="n.item_id">
    <tr :class="n.children.length ? 'bg-surface-muted/60' : ''">
      <td class="px-4 py-1 text-xs" :class="n.children.length ? 'font-semibold text-foreground' : ''">
        <span :class="(depth ?? 0) === 1 ? 'pl-4' : (depth ?? 0) >= 2 ? 'pl-8' : ''">{{ label(n) }}</span>
      </td>
      <td class="px-4 py-1 text-xs text-right tabular-nums">{{ n.value ?? '—' }}</td>
      <td class="px-4 py-1 text-xs text-right tabular-nums">{{ n.weight ?? '—' }}</td>
      <td class="px-4 py-1 text-xs text-right tabular-nums">{{ n.subtotal ?? '—' }}</td>
      <td class="px-4 py-1 text-xs">{{ n.scale ?? '—' }}</td>
    </tr>
    <AppraisalItemRows v-if="n.children.length" :nodes="n.children" :depth="(depth ?? 0) + 1" />
  </template>
</template>
