// Copyright (c) 2026 谢文瀚(Wenhan Xie)、周嘉诣(Yijia Chou). All Rights Reserved.
// 版权所有，保留所有权利。仅限课程考核评阅，详见 LICENSE / Course evaluation only; see LICENSE.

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

export function chinaMap(points, view = {}) {
  const theme = currentTheme()
  const signalColors = getSignalColors(theme)
  const active = points.filter((p) => (p.count || 0) > 0)
  const liveOnly = points.filter((p) => !(p.count > 0) && (p.liveRunCount || 0) > 0)
  const idle = points.filter((p) => !(p.count > 0) && !(p.liveRunCount > 0))
  const toData = (list, defaultColor = theme.cyan) =>
    list.map((p) => ({
      name: p.name,
      value: [p.lon, p.lat, p.count || 0, p.liveRunCount || 0],
      risk: p.risk || null,
      itemStyle: { color: (p.risk && signalColors[p.risk]) || defaultColor }
    }))
  return {
    ...baseConfig(theme),
    tooltip: {
      ...getTooltipStyle(theme),
      trigger: 'item',
      formatter: (p) => {
        if (!p.data || !Array.isArray(p.value)) return p.name || ''
        const warnCount = p.value[2] || 0
        const runCount = p.value[3] || 0
        const risk = p.data.risk
        const lines = [
          `${p.name}`,
          `预警记录：${warnCount} 条`,
          `最高信号：${RISK_LABEL[risk] || '无'}`
        ]
        if (runCount > 0) {
          lines.push(`实时预测批次：${runCount} 次`)
        }
        return lines.join('<br/>')
      }
    },
    geo: {
      map: 'china',
      roam: true,
      scaleLimit: { min: 0.9, max: 6.0 },
      zoom: view.zoom ?? 1.32,
      center: view.center ?? [104, 35],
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
        zlevel: 3,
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
        data: toData(active, theme.cyan)
      },
      {
        name: '实时预测城市',
        type: 'effectScatter',
        coordinateSystem: 'geo',
        zlevel: 2,
        rippleEffect: appearance.reducedMotion
          ? { scale: 1, brushType: 'stroke' }
          : { scale: 1.9, brushType: 'stroke' },
        symbolSize: (val) => Math.min(16, 8 + Math.sqrt(val[3] || 1) * 2),
        label: {
          show: true,
          position: 'right',
          formatter: (p) => p.name,
          color: theme.blue,
          fontSize: 11,
          fontWeight: 500
        },
        labelLayout: { hideOverlap: true },
        data: toData(liveOnly, theme.blue)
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
        data: toData(idle, theme.cyan)
      }
    ]
  }
}

export function worldLandMap(points, view = {}) {
  const theme = currentTheme()
  const signalColors = getSignalColors(theme)
  const warningCities = points.filter((p) => (p.count || 0) > 0)
  const liveOnlyCities = points.filter((p) => !(p.count > 0) && (p.liveRunCount || 0) > 0)
  const monitorCities = points.filter((p) => !(p.count > 0) && !(p.liveRunCount > 0))
  const toData = (list, defaultColor) =>
    list.map((p) => ({
      name: p.name,
      value: [p.lon, p.lat, p.count || 0, p.liveRunCount || 0],
      risk: p.risk || null,
      itemStyle: { color: (p.risk && signalColors[p.risk]) || defaultColor }
    }))

  return {
    ...baseConfig(theme),
    tooltip: {
      ...getTooltipStyle(theme),
      trigger: 'item',
      formatter: (p) => {
        if (!p.data || !Array.isArray(p.value)) return p.name || ''
        const [lon, lat, warnCount, runCount] = p.value
        const lines = [
          `${p.name}（${Number(lat).toFixed(2)}°, ${Number(lon).toFixed(2)}°）`,
          `预警记录：${warnCount} 条`,
          `最高信号：${RISK_LABEL[p.data.risk] || '无'}`
        ]
        if (runCount > 0) {
          lines.push(`实时预测批次：${runCount} 次`)
        }
        return lines.join('<br/>')
      }
    },
    geo: {
      map: 'world-land',
      roam: true,
      silent: true,
      scaleLimit: { min: 0.9, max: 50.0 },
      zoom: view.zoom ?? 1.15,
      center: view.center ?? [20, 20],
      label: { show: false },
      itemStyle: {
        areaColor: theme.mapArea,
        borderColor: theme.mapBorder,
        borderWidth: 0.6,
        shadowColor: theme.mapShadow,
        shadowBlur: 8
      },
      emphasis: { disabled: true },
      select: { disabled: true }
    },
    series: [
      {
        name: '预警城市',
        type: 'effectScatter',
        coordinateSystem: 'geo',
        zlevel: 3,
        rippleEffect: appearance.reducedMotion
          ? { scale: 1, brushType: 'stroke' }
          : { scale: 2.3, brushType: 'stroke' },
        symbolSize: (val) => Math.min(20, 8 + Math.sqrt(val[2] || 0) * 3),
        label: {
          show: true,
          position: 'right',
          formatter: (p) => p.name,
          color: theme.text,
          fontSize: 11,
          fontWeight: 500
        },
        labelLayout: { hideOverlap: true },
        data: toData(warningCities, theme.cyan)
      },
      {
        name: '实时预测城市',
        type: 'effectScatter',
        coordinateSystem: 'geo',
        zlevel: 2,
        rippleEffect: appearance.reducedMotion
          ? { scale: 1, brushType: 'stroke' }
          : { scale: 1.9, brushType: 'stroke' },
        symbolSize: (val) => Math.min(16, 8 + Math.sqrt(val[3] || 1) * 2),
        label: {
          show: true,
          position: 'right',
          formatter: (p) => p.name,
          color: theme.blue,
          fontSize: 11,
          fontWeight: 500
        },
        labelLayout: { hideOverlap: true },
        data: toData(liveOnlyCities, theme.blue)
      },
      {
        name: '监测城市',
        type: 'scatter',
        coordinateSystem: 'geo',
        zlevel: 1,
        symbolSize: 6,
        itemStyle: { color: theme.cyan, opacity: 0.65 },
        label: {
          show: true,
          position: 'right',
          formatter: (p) => p.name,
          color: theme.muted,
          fontSize: 11
        },
        labelLayout: { hideOverlap: true },
        data: toData(monitorCities, theme.cyan)
      }
    ]
  }
}

export function leaveOneOutBar(rows) {
  const theme = currentTheme()
  const items = [...rows].sort((a, b) => a.contribution_points - b.contribution_points)
  return {
    ...baseConfig(theme),
    grid: { left: 10, right: 52, top: 30, bottom: 8, containLabel: true },
    tooltip: {
      ...getTooltipStyle(theme),
      trigger: 'axis',
      axisPointer: { type: 'shadow', shadowStyle: { color: theme.barShadow } },
      formatter: (params) => {
        const row = items[params[0].dataIndex]
        const contrib = row.contribution_points
        return `${row.label}<br/>贡献度 ${contrib >= 0 ? '+' : ''}${contrib.toFixed(2)} 点` +
          `<br/>ΔF1 ${row.delta_f1_vs_four >= 0 ? '+' : ''}${row.delta_f1_vs_four.toFixed(2)}`
      }
    },
    xAxis: {
      type: 'value',
      name: '贡献度（百分点）',
      nameTextStyle: { color: theme.faint, fontSize: 11 },
      ...getAxisStyle(theme)
    },
    yAxis: {
      type: 'category',
      data: items.map((r) => r.label),
      ...getAxisStyle(theme, { splitLine: { show: false } })
    },
    series: [
      {
        type: 'bar',
        barWidth: 18,
        data: items.map((r) => ({
          value: r.contribution_points,
          itemStyle: {
            color: r.contribution_points >= 0 ? theme.green : theme.red,
            borderRadius: r.contribution_points >= 0 ? [0, 6, 6, 0] : [6, 0, 0, 6]
          }
        })),
        label: {
          show: true,
          position: 'right',
          color: theme.muted,
          fontSize: 11,
          formatter: (p) => `${p.value >= 0 ? '+' : ''}${Number(p.value).toFixed(2)}`
        }
      }
    ]
  }
}

export function buildLivePrecipOption(futureDays = [], pastComparison = [], fusionLabel = '四模式融合') {
  const theme = currentTheme()
  const allDays = [...pastComparison, ...futureDays]
  const labels = allDays.map((d) => `${d.date.slice(5)}${d.is_past ? '(实况)' : ''}`)
  const modelMeta = [
    { key: 'ecmwf_ifs025', name: 'ECMWF', color: '#60a5fa' },
    { key: 'gfs_global', name: 'GFS', color: '#a78bfa' },
    { key: 'icon_global', name: 'ICON', color: '#34d399' },
    { key: 'gem_global', name: 'GEM', color: '#f59e0b' }
  ]

  return {
    ...baseConfig(theme),
    tooltip: {
      ...getTooltipStyle(theme),
      trigger: 'axis',
      axisPointer: { type: 'cross' }
    },
    legend: {
      top: 4,
      textStyle: { color: theme.muted, fontSize: 11 },
      data: [fusionLabel, '实况参考', ...modelMeta.map((m) => m.name)]
    },
    grid: { left: 12, right: 18, top: 44, bottom: 16, containLabel: true },
    xAxis: {
      type: 'category',
      data: labels,
      ...getAxisStyle(theme, { splitLine: { show: false } })
    },
    yAxis: {
      type: 'value',
      name: 'mm/24h',
      nameTextStyle: { color: theme.faint, fontSize: 11 },
      ...getAxisStyle(theme)
    },
    series: [
      {
        name: '实况参考',
        type: 'bar',
        barMaxWidth: 26,
        itemStyle: { color: 'rgba(16, 185, 129, 0.45)', borderRadius: [4, 4, 0, 0] },
        data: allDays.map((d) => (d.is_past ? d.observed_mm : null))
      },
      {
        name: fusionLabel,
        type: 'line',
        smooth: true,
        symbolSize: 8,
        lineStyle: { width: 3, color: theme.blue },
        itemStyle: { color: theme.blue },
        data: allDays.map((d) => d.fused_active_mm ?? d.fused_mean_mm),
        markLine: {
          silent: true,
          symbol: 'none',
          label: { color: theme.faint, fontSize: 10 },
          data: [
            { yAxis: 10, name: '中雨 10mm', lineStyle: { color: '#3b82f6', type: 'dashed', width: 1 } },
            { yAxis: 25, name: '大雨 25mm', lineStyle: { color: '#f59e0b', type: 'dashed', width: 1 } }
          ]
        }
      },
      ...modelMeta.map((m) => ({
        name: m.name,
        type: 'line',
        smooth: true,
        symbolSize: 4,
        lineStyle: { width: 1.5, type: 'dashed', color: m.color, opacity: 0.85 },
        itemStyle: { color: m.color },
        data: allDays.map((d) => d.models?.[m.key] ?? null)
      }))
    ]
  }
}

export function buildLiveHazardOption(futureDays = [], pastComparison = [], metricKey = 'precip', fusionLabel = '四模式融合') {
  if (metricKey === 'precip') {
    return buildLivePrecipOption(futureDays, pastComparison, fusionLabel)
  }

  const theme = currentTheme()
  const allDays = [...pastComparison, ...futureDays]
  const labels = allDays.map((d) => `${d.date.slice(5)}${d.is_past ? '(实况)' : ''}`)
  const modelMeta = [
    { key: 'ecmwf_ifs025', name: 'ECMWF', color: '#60a5fa' },
    { key: 'gfs_global', name: 'GFS', color: '#a78bfa' },
    { key: 'icon_global', name: 'ICON', color: '#34d399' },
    { key: 'gem_global', name: 'GEM', color: '#f59e0b' }
  ]

  const base = {
    ...baseConfig(theme),
    tooltip: {
      ...getTooltipStyle(theme),
      trigger: 'axis',
      axisPointer: { type: 'cross' }
    },
    grid: { left: 12, right: 18, top: 44, bottom: 16, containLabel: true },
    xAxis: {
      type: 'category',
      data: labels,
      ...getAxisStyle(theme, { splitLine: { show: false } })
    }
  }

  if (metricKey === 'wind') {
    return {
      ...base,
      legend: {
        top: 4,
        textStyle: { color: theme.muted, fontSize: 11 },
        data: ['四模式峰值风速', '峰值阵风', '实况最大风速', ...modelMeta.map((m) => m.name)]
      },
      yAxis: { type: 'value', name: 'm/s', nameTextStyle: { color: theme.faint, fontSize: 11 }, ...getAxisStyle(theme) },
      series: [
        {
          name: '实况最大风速',
          type: 'bar',
          barMaxWidth: 24,
          itemStyle: { color: 'rgba(16, 185, 129, 0.4)', borderRadius: [4, 4, 0, 0] },
          data: allDays.map((d) => (d.is_past ? d.observed_wind_ms : null))
        },
        {
          name: '峰值阵风',
          type: 'line',
          smooth: true,
          symbolSize: 6,
          lineStyle: { width: 2, color: '#ef4444' },
          itemStyle: { color: '#ef4444' },
          data: allDays.map((d) => d.metrics?.gust_max_ms ?? null)
        },
        {
          name: '四模式峰值风速',
          type: 'line',
          smooth: true,
          symbolSize: 8,
          lineStyle: { width: 3, color: theme.blue },
          itemStyle: { color: theme.blue },
          data: allDays.map((d) => d.metrics?.wind_max_ms ?? null),
          markLine: {
            silent: true,
            symbol: 'none',
            label: { color: theme.faint, fontSize: 10 },
            data: [
              { yAxis: 17.2, name: '热带风暴/雷暴大风 17.2m/s', lineStyle: { color: '#f59e0b', type: 'dashed', width: 1 } }
            ]
          }
        },
        ...modelMeta.map((m) => ({
          name: m.name,
          type: 'line',
          smooth: true,
          symbolSize: 4,
          lineStyle: { width: 1.4, type: 'dashed', color: m.color, opacity: 0.8 },
          itemStyle: { color: m.color },
          data: allDays.map((d) => d.models_by_var?.wind?.[m.key] ?? null)
        }))
      ]
    }
  }

  if (metricKey === 'snow') {
    return {
      ...base,
      legend: {
        top: 4,
        textStyle: { color: theme.muted, fontSize: 11 },
        data: ['四模式均值降雪', ...modelMeta.map((m) => m.name)]
      },
      yAxis: { type: 'value', name: 'cm/24h', nameTextStyle: { color: theme.faint, fontSize: 11 }, ...getAxisStyle(theme) },
      series: [
        {
          name: '四模式均值降雪',
          type: 'line',
          smooth: true,
          symbolSize: 8,
          lineStyle: { width: 3, color: theme.blue },
          itemStyle: { color: theme.blue },
          data: allDays.map((d) => d.metrics?.snowfall_cm ?? null),
          markLine: {
            silent: true,
            symbol: 'none',
            label: { color: theme.faint, fontSize: 10 },
            data: [
              { yAxis: 5, name: '大雪 5cm', lineStyle: { color: '#3b82f6', type: 'dashed', width: 1 } }
            ]
          }
        },
        ...modelMeta.map((m) => ({
          name: m.name,
          type: 'line',
          smooth: true,
          symbolSize: 4,
          lineStyle: { width: 1.4, type: 'dashed', color: m.color, opacity: 0.8 },
          itemStyle: { color: m.color },
          data: allDays.map((d) => d.models_by_var?.snow?.[m.key] ?? null)
        }))
      ]
    }
  }

  if (metricKey === 'cape') {
    return {
      ...base,
      legend: {
        top: 4,
        textStyle: { color: theme.muted, fontSize: 11 },
        data: ['四模式峰值 CAPE', ...modelMeta.map((m) => m.name)]
      },
      yAxis: { type: 'value', name: 'J/kg', nameTextStyle: { color: theme.faint, fontSize: 11 }, ...getAxisStyle(theme) },
      series: [
        {
          name: '四模式峰值 CAPE',
          type: 'line',
          smooth: true,
          symbolSize: 8,
          lineStyle: { width: 3, color: theme.blue },
          itemStyle: { color: theme.blue },
          data: allDays.map((d) => d.metrics?.cape_max_jkg ?? null),
          markLine: {
            silent: true,
            symbol: 'none',
            label: { color: theme.faint, fontSize: 10 },
            data: [
              { yAxis: 1000, name: '雷电较易发生 1000J/kg', lineStyle: { color: '#f59e0b', type: 'dashed', width: 1 } }
            ]
          }
        },
        ...modelMeta.map((m) => ({
          name: m.name,
          type: 'line',
          smooth: true,
          symbolSize: 4,
          lineStyle: { width: 1.4, type: 'dashed', color: m.color, opacity: 0.8 },
          itemStyle: { color: m.color },
          data: allDays.map((d) => d.models_by_var?.cape?.[m.key] ?? null)
        }))
      ]
    }
  }

  // metricKey === 'temp'
  return {
    ...base,
    legend: {
      top: 4,
      textStyle: { color: theme.muted, fontSize: 11 },
      data: ['最高气温', '最低气温', '48h 降温幅度', '实况最高温', ...modelMeta.map((m) => m.name)]
    },
    yAxis: { type: 'value', name: '°C', nameTextStyle: { color: theme.faint, fontSize: 11 }, ...getAxisStyle(theme) },
    series: [
      {
        name: '48h 降温幅度',
        type: 'bar',
        barMaxWidth: 22,
        itemStyle: { color: 'rgba(56, 189, 248, 0.35)', borderRadius: [4, 4, 0, 0] },
        data: allDays.map((d) => d.metrics?.temp_drop_48h_c ?? null)
      },
      {
        name: '实况最高温',
        type: 'scatter',
        symbolSize: 9,
        itemStyle: { color: '#10b981' },
        data: allDays.map((d) => (d.is_past ? d.observed_tmax_c : null))
      },
      {
        name: '最高气温',
        type: 'line',
        smooth: true,
        symbolSize: 7,
        lineStyle: { width: 3, color: '#ef4444' },
        itemStyle: { color: '#ef4444' },
        data: allDays.map((d) => d.metrics?.temp_max_c ?? null),
        markLine: {
          silent: true,
          symbol: 'none',
          label: { color: theme.faint, fontSize: 10 },
          data: [
            { yAxis: 35, name: '高温 35°C', lineStyle: { color: '#ef4444', type: 'dashed', width: 1 } },
            { yAxis: 8, name: '寒潮降温 8°C', lineStyle: { color: '#38bdf8', type: 'dashed', width: 1 } }
          ]
        }
      },
      {
        name: '最低气温',
        type: 'line',
        smooth: true,
        symbolSize: 6,
        lineStyle: { width: 2.5, color: '#38bdf8' },
        itemStyle: { color: '#38bdf8' },
        data: allDays.map((d) => d.metrics?.temp_min_c ?? null)
      },
      ...modelMeta.map((m) => ({
        name: m.name,
        type: 'line',
        smooth: true,
        symbolSize: 3,
        lineStyle: { width: 1.2, type: 'dashed', color: m.color, opacity: 0.7 },
        itemStyle: { color: m.color },
        data: allDays.map((d) => d.models_by_var?.tmax?.[m.key] ?? null)
      }))
    ]
  }
}
