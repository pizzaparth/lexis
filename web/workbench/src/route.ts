import { useSyncExternalStore } from 'react'

const read = () => window.location.hash.slice(1) || '/'
const listen = (changed: () => void) => {
  window.addEventListener('hashchange', changed)
  return () => window.removeEventListener('hashchange', changed)
}

export const useRoute = () => useSyncExternalStore(listen, read)
export const go = (path: string) => {
  window.location.hash = path
}
