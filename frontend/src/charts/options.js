import { appearance } from '../ui/appearance'
import {
  getAxisStyle,
  getChartTheme,
  getSignalColors,
  getStatusColors,
  getTooltipStyle
} from './theme'

function baseConfig(theme) {
  return {
    backgroundColor: 'transparent',
    animation: !appearance.reducedMotion,
    animationDuration: appearance.reducedMotion ? 0 : 450,
    animationEasing: 'cubicOut',
    textStyle: {
      color: theme.text,
      fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", sans-serif'
    }
  }
}

function currentTheme() {
  return getChartTheme(Boolean(appearance?.isDark), Boolean(appearance?.highContrast))
}

export const STATUS_ORDER = [
  'DRAFT',
  'PENDING_REVIEW',
  'APPROVED',
  'PUBLISHED',
  'WITHDRAWN',
  'REJECTED'
]

export const STATUS_LABEL = {
  DRAFT: '草稿',
  PENDING_REVIEW: '待审核',
  APPROVED: '已批准',
  PUBLISHED: '已发布',
  WITHDRAWN: '已撤回',
  REJECTED: '已驳回'
}

const RISK_LABEL = {
  BLUE: '蓝色',
  YELLOW: '黄色',
  ORANGE: '橙色',
  RED: '红色'
}

export function modelBar(models, { baseline = null, proxy = null, thresholdMm = null } = {}) {
  const theme = currentTheme()
  const modelColors = [theme.cyan, theme.teal, theme.purple, theme.orange]
  const values = models.map((m) => m.precipitation_mm)
  const numeric = values.filter((v) => v != null)
  const max = Math.max(...numeric, thresholdMm || 0, 1)

  const markLines = []
  if (baseline != null) {
    markLines.push({
      yAxis: baseline,
      label: { formatter: '基线', color: theme.blue, fontSize: 11, position: 'insideEndTop' },
      lineStyle: { color: theme.blue, type: 'dashed', width: 1.5 }
    })
  }
  if (proxy != null) {
    markLines.push({
      yAxis: proxy,
      label: { formatter: '代理标签', color: theme.yellow, fontSize: 11, position: 'insideEndBottom' },
      lineStyle: { color: theme.yellow, type: 'dotted', width: 1.5 }
    })
  }
  if (thresholdMm != null) {
    markLines.push({
      yAxis: thresholdMm,
      label: { formatter: '阈值', color: theme.orange, fontSize: 11, position: 'insideEndBottom' },
      lineStyle: { color: theme.orange, type: 'dashed', width: 1.5 }
    })
  }

  return {
    ...baseConfig(theme),
    grid: { left: 10, right: 18, top: 34, bottom: 8, containLabel: true },
    tooltip: {
      ...getTooltipStyle(theme),
      trigger: 'axis',
      axisPointer: { type: 'shadow', shadowStyle: { color: theme.barShadow } },
      valueFormatter: (v) => (v == null ? '缺测' : `${v} mm`)
    },
    xAxis: {
      type: 'category',
      data: models.map((m) => m.model),
      ...getAxisStyle(theme, { splitLine: { show: false } })
    },
    yAxis: {
      type: 'value',
      name: 'mm',
      nameTextStyle: { color: theme.faint, fontSize: 11 },
      min: 0,
      max: Math.ceil(max * 1.25),
      ...getAxisStyle(theme)
    },
    series: [
      {
        type: 'bar',
        barWidth: 28,
        data: values.map((v, i) => ({
          value: v,
          itemStyle: {
            color: modelColors[i % modelColors.length],
            borderRadius: [6, 6, 0, 0]
          }
        })),
        markLine: {
          silent: true,
          symbol: 'none',
          label: { position: 'insideEndTop', fontSize: 11 },
          data: markLines
        }
      }
    ]
  }
}

export function modelRadar(models) {
  const theme = currentTheme()
  const values = models.map((m) => m.precipitation_mm ?? 0)
  const max = Math.max(...values, 1) * 1.25
  return {
    ...baseConfig(theme),
    tooltip: { ...getTooltipStyle(theme), trigger: 'item' },
    radar: {
      radius: '64%',
      center: ['50%', '55%'],
      indicator: models.map((m) => ({ name: m.model, max })),
      axisName: { color: theme.muted, fontSize: 11 },
      axisLine: { lineStyle: { color: theme.splitLine } },
      splitLine: { lineStyle: { color: theme.splitLine } },
      splitArea: { areaStyle: { color: theme.splitArea } }
    },
    series: [
      {
        type: 'radar',
        symbolSize: 5,
        lineStyle: { color: theme.cyan, width: 2 },
        itemStyle: { color: theme.cyan },
        areaStyle: { color: theme.radarArea },
        data: [{ value: values, name: '四模式降水' }]
      }
    ]
  }
}

export function baselineRadar(baseline, fusion) {
  const theme = currentTheme()
  const indicators = [
    { name: '精确率', max: 1 },
    { name: '召回率', max: 1 },
    { name: '误报抑制', max: 1 },
    { name: 'F1', max: 1 },
    { name: 'AUC', max: 1 }
  ]
  const pick = (b) => [
    b.precision,
    b.recall,
    Number((1 - b.fpr).toFixed(4)),
    b.f1,
    b.auc
  ]
  return {
    ...baseConfig(theme),
    tooltip: { ...getTooltipStyle(theme), trigger: 'item' },
    legend: {
      bottom: 0,
      itemWidth: 10,
      itemHeight: 10,
      textStyle: { color: theme.muted, fontSize: 11 },
      data: ['基线 ECMWF', '四模式融合']
    },
    radar: {
      radius: '62%',
      center: ['50%', '50%'],
      indicator: indicators,
      axisName: { color: theme.muted, fontSize: 11 },
      axisLine: { lineStyle: { color: theme.splitLine } },
      splitLine: { lineStyle: { color: theme.splitLine } },
      splitArea: { areaStyle: { color: theme.splitArea } }
    },
    series: [
      {
        type: 'radar',
        symbolSize: 4,
        data: [
          {
            value: pick(baseline),
            name: '基线 ECMWF',
            lineStyle: { color: theme.muted, type: 'dashed', width: 1.5 },
            itemStyle: { color: theme.muted }
          },
          {
            value: pick(fusion),
            name: '四模式融合',
            lineStyle: { color: theme.cyan, width: 2.2 },
            itemStyle: { color: theme.cyan },
            areaStyle: { color: theme.radarArea }
          }
        ]
      }
    ]
  }
}

export function statusBar(counts) {
  const theme = currentTheme()
  const statusColors = getStatusColors(theme)
  const items = STATUS_ORDER.map((key) => ({
    key,
    label: STATUS_LABEL[key],
    count: counts[key] || 0
  }))
  return {
    ...baseConfig(theme),
    grid: { left: 8, right: 32, top: 10, bottom: 8, containLabel: true },
    tooltip: { ...getTooltipStyle(theme), trigger: 'axis', axisPointer: { type: 'shadow' } },
    xAxis: { type: 'value', minInterval: 1, ...getAxisStyle(theme) },
    yAxis: {
      type: 'category',
      data: items.map((i) => i.label),
      ...getAxisStyle(theme, { splitLine: { show: false } })
    },
    series: [
      {
        type: 'bar',
        barWidth: 14,
        data: items.map((i) => ({
          value: i.count,
          itemStyle: {
            color: statusColors[i.key],
            borderRadius: [0, 6, 6, 0]
          }
        })),
        label: {
          show: true,
          position: 'right',
          color: theme.muted,
          fontSize: 11
        }
      }
    ]
  }
}

export function coverageBar(perCity, expected, nameOf) {
  const theme = currentTheme()
  const items = [...perCity]
    .sort((a, b) => a.model_count - b.model_count)
    .map((c) => ({
      label: nameOf(c.city_code),
      count: c.model_count
    }))
  return {
    ...baseConfig(theme),
    grid: { left: 8, right: 32, top: 20, bottom: 8, containLabel: true },
    tooltip: { ...getTooltipStyle(theme), trigger: 'axis', axisPointer: { type: 'shadow' } },
    xAxis: {
      type: 'value',
      max: expected,
      minInterval: 1,
      ...getAxisStyle(theme)
    },
    yAxis: {
      type: 'category',
      data: items.map((i) => i.label),
      ...getAxisStyle(theme, { splitLine: { show: false } })
    },
    series: [
      {
        type: 'bar',
        barWidth: 14,
        data: items.map((i) => ({
          value: i.count,
          itemStyle: {
            color: i.count >= expected ? theme.green : theme.yellow,
            borderRadius: [0, 6, 6, 0]
          }
        })),
        markLine: {
          silent: true,
          symbol: 'none',
          label: { formatter: `预期 ${expected}`, color: theme.faint, fontSize: 11 },
          lineStyle: { color: theme.faint, type: 'dashed', width: 1 },
          data: [{ xAxis: expected }]
        }
      }
    ]
  }
}

export function chinaMap(points) {
  const theme = currentTheme()
  const signalColors = getSignalColors(theme)
  const active = points.filter((p) => p.count > 0)
  const idle = points.filter((p) => !p.count)
  const toData = (list) =>
    list.map((p) => ({
      name: p.name,
      value: [p.lon, p.lat, p.count],
      risk: p.risk,
      itemStyle: { color: signalColors[p.risk] || theme.cyan }
    }))
  return {
    ...baseConfig(theme),
    tooltip: {
      ...getTooltipStyle(theme),
      trigger: 'item',
      formatter: (p) => {
        if (!p.data) return p.name
        const risk = p.data.risk
        return `${p.name}<br/>预警记录：${p.value[2]} 条<br/>最高信号：${RISK_LABEL[risk] || '无'}`
      }
    },
    geo: {
      map: 'china',
      roam: false,
      zoom: 1.32,
      center: [104, 35],
      label: { show: false },
      itemStyle: {
        areaColor: theme.mapArea,
        borderColor: theme.mapBorder,
        borderWidth: 0.9,
        shadowColor: theme.mapShadow,
        shadowBlur: 10
      },
      emphasis: {
        itemStyle: { areaColor: theme.mapHover },
        label: { show: false }
      },
      select: { disabled: true }
    },
    series: [
      {
        name: '预警城市',
        type: 'effectScatter',
        coordinateSystem: 'geo',
        zlevel: 2,
        rippleEffect: appearance.reducedMotion
          ? { scale: 1, brushType: 'stroke' }
          : { scale: 2.3, brushType: 'stroke' },
        symbolSize: (val) => Math.min(22, 8 + Math.sqrt(val[2] || 0) * 3),
        label: {
          show: true,
          position: 'right',
          formatter: (p) => p.name,
          color: theme.text,
          fontSize: 11,
          fontWeight: 500
        },
        labelLayout: { hideOverlap: true },
        data: toData(active)
      },
      {
        name: '无预警城市',
        type: 'scatter',
        coordinateSystem: 'geo',
        zlevel: 1,
        symbolSize: 7,
        itemStyle: { color: theme.cyan, opacity: 0.65 },
        label: {
          show: true,
          position: 'right',
          formatter: (p) => p.name,
          color: theme.muted,
          fontSize: 11
        },
        labelLayout: { hideOverlap: true },
        data: toData(idle)
      }
    ]
  }
}
