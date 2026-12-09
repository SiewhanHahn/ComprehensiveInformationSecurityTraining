// Adaptive Apple HIG ECharts palettes synced with styles/tokens.css

const LIGHT_THEME = {
  isDark: false,
  text: '#1D1D1F',
  muted: '#515154',
  faint: '#6E6E73',
  axisLine: 'rgba(60, 60, 67, 0.20)',
  splitLine: 'rgba(60, 60, 67, 0.09)',
  splitArea: ['transparent', 'rgba(60, 60, 67, 0.025)'],
  tooltipBg: 'rgba(255, 255, 255, 0.94)',
  tooltipBorder: 'rgba(60, 60, 67, 0.16)',
  cyan: '#0071E3',
  blue: '#0058B0',
  yellow: '#B27200',
  orange: '#C45100',
  red: '#C41E22',
  green: '#1B7F37',
  purple: '#6F32A8',
  teal: '#007C91',
  mapArea: '#E8EEF5',
  mapHover: '#DCE6F2',
  mapBorder: 'rgba(0, 113, 227, 0.28)',
  mapShadow: 'rgba(0, 0, 0, 0.04)',
  radarArea: 'rgba(0, 113, 227, 0.14)',
  barShadow: 'rgba(0, 113, 227, 0.06)'
}

const DARK_THEME = {
  isDark: true,
  text: '#F5F5F7',
  muted: '#A1A1A6',
  faint: '#8E8E93',
  axisLine: 'rgba(255, 255, 255, 0.16)',
  splitLine: 'rgba(255, 255, 255, 0.08)',
  splitArea: ['transparent', 'rgba(255, 255, 255, 0.025)'],
  tooltipBg: 'rgba(28, 30, 36, 0.94)',
  tooltipBorder: 'rgba(255, 255, 255, 0.16)',
  cyan: '#409CFF',
  blue: '#64B5FF',
  yellow: '#FFD60A',
  orange: '#FF9F0A',
  red: '#FF6961',
  green: '#32D74B',
  purple: '#BF8BFF',
  teal: '#5AC8FA',
  mapArea: '#1E222B',
  mapHover: '#282E3B',
  mapBorder: 'rgba(100, 181, 255, 0.28)',
  mapShadow: 'rgba(0, 0, 0, 0.35)',
  radarArea: 'rgba(64, 156, 255, 0.18)',
  barShadow: 'rgba(64, 156, 255, 0.08)'
}

export function getChartTheme(isDark = false, highContrast = false) {
  const base = isDark ? { ...DARK_THEME } : { ...LIGHT_THEME }
  if (highContrast) {
    base.muted = isDark ? '#E5E5EA' : '#1D1D1F'
    base.faint = isDark ? '#D1D1D6' : '#424245'
    base.axisLine = isDark ? 'rgba(255, 255, 255, 0.40)' : 'rgba(29, 29, 31, 0.42)'
    base.splitLine = isDark ? 'rgba(255, 255, 255, 0.22)' : 'rgba(29, 29, 31, 0.20)'
    base.mapBorder = isDark ? 'rgba(255, 255, 255, 0.48)' : 'rgba(0, 88, 176, 0.56)'
  }
  return base
}

export function getSignalColors(theme = LIGHT_THEME) {
  return {
    BLUE: theme.blue,
    YELLOW: theme.yellow,
    ORANGE: theme.orange,
    RED: theme.red
  }
}

export function getStatusColors(theme = LIGHT_THEME) {
  return {
    DRAFT: theme.faint,
    PENDING_REVIEW: theme.yellow,
    APPROVED: theme.cyan,
    PUBLISHED: theme.green,
    WITHDRAWN: theme.muted,
    REJECTED: theme.red
  }
}

export function getTooltipStyle(theme = LIGHT_THEME) {
  return {
    backgroundColor: theme.tooltipBg,
    borderColor: theme.tooltipBorder,
    borderWidth: 1,
    padding: [8, 12],
    textStyle: { color: theme.text, fontSize: 12 },
    extraCssText: 'border-radius: 10px; box-shadow: 0 8px 24px rgba(0,0,0,0.14);'
  }
}

export function getAxisStyle(theme = LIGHT_THEME, extra = {}) {
  return {
    axisLine: { lineStyle: { color: theme.axisLine } },
    axisTick: { show: false },
    axisLabel: { color: theme.muted, fontSize: 11 },
    splitLine: { lineStyle: { color: theme.splitLine } },
    ...extra
  }
}

// Legacy compatibility exports
export const CHART = LIGHT_THEME
export const SIGNAL_COLORS = getSignalColors(LIGHT_THEME)
export const STATUS_COLORS = getStatusColors(LIGHT_THEME)
export const tooltipStyle = getTooltipStyle(LIGHT_THEME)
export function axisStyle(extra = {}) {
  return getAxisStyle(LIGHT_THEME, extra)
}
