import { getCurrentScope, onScopeDispose, shallowRef } from 'vue'

const DESKTOP_QUERY = '(min-width: 1024px)'

/** Breakpoint `lg` (1024px) reaktif. Listener dilepas saat scope dispose. */
export function useBreakpoint() {
  const mql = window.matchMedia(DESKTOP_QUERY)
  const isDesktop = shallowRef(mql.matches)

  function onChange(e: MediaQueryListEvent) {
    isDesktop.value = e.matches
  }
  mql.addEventListener('change', onChange)

  if (getCurrentScope()) {
    onScopeDispose(() => mql.removeEventListener('change', onChange))
  }

  return { isDesktop }
}
