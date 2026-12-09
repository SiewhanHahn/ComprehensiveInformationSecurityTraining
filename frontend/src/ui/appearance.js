import { reactive } from 'vue'

const STORAGE_KEY = 'ww_appearance'
const VALID_MODES = ['auto', 'light', 'dark']

export const appearance = reactive({
  mode: 'auto',
  isDark: false,
  highContrast: false,
  reducedMotion: false
})

let initialized = false

function getStorage() {
  if (typeof window === 'undefined') return null
  try {
    return window.localStorage || null
  } catch (e) {
    return null
  }
}

function readStoredMode() {
  const storage = getStorage()
  if (!storage) return 'auto'
  try {
    const saved = storage.getItem(STORAGE_KEY)
    return VALID_MODES.includes(saved) ? saved : 'auto'
  } catch (e) {
    return 'auto'
  }
}

function writeStoredMode(mode) {
  const storage = getStorage()
  if (!storage) return
  try {
    storage.setItem(STORAGE_KEY, mode)
  } catch (e) {
    // ignore storage errors in restricted environments
  }
}

function matchMediaFlag(query) {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false
  return window.matchMedia(query).matches
}

function syncDocumentTheme() {
  const systemDark = matchMediaFlag('(prefers-color-scheme: dark)')
  appearance.highContrast = matchMediaFlag('(prefers-contrast: more)')
  appearance.reducedMotion = matchMediaFlag('(prefers-reduced-motion: reduce)')
  appearance.isDark = appearance.mode === 'dark' || (appearance.mode === 'auto' && systemDark)

  if (typeof document === 'undefined' || !document.documentElement) return
  const root = document.documentElement
  if (appearance.mode === 'auto') {
    delete root.dataset.theme
  } else {
    root.dataset.theme = appearance.mode
  }
}

export function setAppearanceMode(mode) {
  const next = VALID_MODES.includes(mode) ? mode : 'auto'
  appearance.mode = next
  writeStoredMode(next)
  syncDocumentTheme()
}

export function cycleAppearanceMode() {
  const idx = VALID_MODES.indexOf(appearance.mode)
  const next = VALID_MODES[(idx + 1) % VALID_MODES.length]
  setAppearanceMode(next)
  return next
}

export function appearanceModeLabel(mode = appearance.mode) {
  if (mode === 'light') return '浅色'
  if (mode === 'dark') return '深色'
  return '自动'
}

export function initAppearance() {
  if (initialized) {
    syncDocumentTheme()
    return
  }
  initialized = true
  appearance.mode = readStoredMode()
  syncDocumentTheme()

  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    const bind = (query) => {
      const mql = window.matchMedia(query)
      if (typeof mql.addEventListener === 'function') {
        mql.addEventListener('change', syncDocumentTheme)
      } else if (typeof mql.addListener === 'function') {
        mql.addListener(syncDocumentTheme)
      }
    }
    bind('(prefers-color-scheme: dark)')
    bind('(prefers-contrast: more)')
    bind('(prefers-reduced-motion: reduce)')
  }
}
