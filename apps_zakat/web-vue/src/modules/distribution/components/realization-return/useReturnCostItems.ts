import { computed, ref } from 'vue'

import { api } from '@/shared/api/client'

import { API_PREFIX } from './helpers'
import type { CostItem, FormCostRow } from './types'

/** Lookup jenis biaya (di-cache setelah load pertama) untuk grid rincian biaya. */
export function useReturnCostItems() {
  const costItems = ref<CostItem[]>([])
  const costItemOptions = computed(() =>
    costItems.value.map((ci) => ({
      value: String(ci.cost_item_id),
      label: `${ci.cost_item_code} - ${ci.cost_item_description}`,
    })),
  )

  async function loadCostItems() {
    if (costItems.value.length > 0) return
    try {
      const res = await api.get<{ items: CostItem[] }>(`${API_PREFIX}/lookup/cost-items`)
      costItems.value = res.items
    } catch {
      // ignore — show empty
    }
  }

  function onCostItemSelect(row: FormCostRow, costItemId: string) {
    const ci = costItems.value.find((c) => String(c.cost_item_id) === costItemId)
    row.cost_item_id = ci ? ci.cost_item_id : null
    row.cost_item_description = ci ? ci.cost_item_description : null
  }

  return { costItemOptions, loadCostItems, onCostItemSelect }
}
