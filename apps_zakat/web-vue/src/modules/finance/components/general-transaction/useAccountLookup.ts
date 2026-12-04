import { computed, ref, shallowRef, watch } from 'vue'

import { api } from '@/shared/api/client'

import type { LookupRow } from './types'

// Lookup rekening untuk SearchSelect: daftar opsi + pilihan (no/nama) yang
// disinkronkan dari `selected` (v-model SearchSelect = account_no).
export function useAccountLookup(buildUrl: () => string) {
  const results = ref<LookupRow[]>([])
  const loading = shallowRef(false)
  const selected = shallowRef('')
  const no = shallowRef('')
  const name = shallowRef('')

  const options = computed(() =>
    results.value.map(r => ({ value: r.account_no, label: `${r.account_no}  ${r.account_name}` }))
  )

  async function load() {
    loading.value = true
    try {
      const res = await api.get<{ rows: LookupRow[] }>(buildUrl())
      results.value = res?.rows ?? []
    } finally {
      loading.value = false
    }
  }

  function clear() {
    no.value = ''
    name.value = ''
    selected.value = ''
  }

  // Sync SearchSelect selection → downstream state (account_no + account_name)
  watch(selected, (val) => {
    const found = results.value.find(r => r.account_no === val)
    no.value = found?.account_no ?? ''
    name.value = found?.account_name ?? ''
  })

  return { results, loading, selected, no, name, options, load, clear }
}
