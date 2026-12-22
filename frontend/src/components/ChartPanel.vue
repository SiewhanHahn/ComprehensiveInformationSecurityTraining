<template>
  <div class="chart-panel">
    <div v-if="title || subtitle" class="chart-panel-head">
      <span class="chart-panel-title">{{ title }}</span>
      <span v-if="subtitle" class="chart-panel-sub">{{ subtitle }}</span>
    </div>
    <div class="chart-stage">
      <div
        ref="host"
        class="chart-body"
        role="img"
        :aria-label="ariaLabel || title || '数据图表'"
        :style="{ height: option && !failed ? height + 'px' : '0px' }"
      ></div>
      <slot v-if="option && !failed" name="overlay" />
    </div>
    <div v-if="!option || failed" class="chart-empty">
      {{ failed ? '图表加载失败，请刷新重试' : emptyText || '暂无可展示的数据' }}
    </div>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { appearance } from '../ui/appearance'

const props = defineProps({
  option: { type: Object, default: null },
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  height: { type: Number, default: 320 },
  emptyText: { type: String, default: '' },
  ariaLabel: { type: String, default: '' },
  sweep: { type: Boolean, default: false }
})

const emit = defineEmits(['georoam', 'point-click'])

const host = ref(null)
const ready = ref(false)
const failed = ref(false)

let chart = null
let observer = null
let echartsLib = null
let disposed = false

async function ensureMapForOption(option) {
  const mapName = option?.geo?.map
  if (!mapName) return
  const { ensureChinaMap, ensureWorldLandMap } = await import('../lib/chinaMap')
  if (mapName === 'china') {
    await ensureChinaMap()
  } else if (mapName === 'world-land') {
    await ensureWorldLandMap()
  }
}

async function ensureChart() {
  if (chart || !host.value) return chart
  const [{ default: echarts }] = await Promise.all([
    import('../lib/echarts'),
    ensureMapForOption(props.option)
  ])
  if (disposed) return null
  echartsLib = echarts
  chart = echarts.init(host.value, null, { renderer: 'canvas' })
  chart.on('georoam', () => {
    const geo = chart?.getOption()?.geo?.[0]
    if (geo) {
      emit('georoam', { zoom: geo.zoom, center: geo.center })
    }
  })
  chart.on('click', (params) => {
    if (params?.componentType === 'series' && Array.isArray(params?.value) && params.value.length >= 2) {
      emit('point-click', {
        name: params.name || '',
        lon: Number(params.value[0]),
        lat: Number(params.value[1]),
        data: params.data || null,
        seriesName: params.seriesName || ''
      })
    }
  })
  ready.value = true
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(() => chart && chart.resize())
    observer.observe(host.value)
  }
  return chart
}

function setGeoView({ zoom, center } = {}) {
  if (!chart) return
  const geoPatch = {}
  if (zoom != null) geoPatch.zoom = zoom
  if (Array.isArray(center) && center.length === 2) geoPatch.center = center
  chart.setOption({ geo: [geoPatch] })
}

defineExpose({ setGeoView, getChart: () => chart })

async function render() {
  if (!props.option) return
  try {
    await nextTick()
    await ensureMapForOption(props.option)
    const instance = await ensureChart()
    if (!instance) return
    instance.setOption(props.option, { notMerge: true })
    instance.resize()
  } catch (e) {
    failed.value = true
  }
}

onMounted(() => {
  nextTick(render)
})

watch(
  () => [props.option, appearance.isDark, appearance.highContrast, appearance.reducedMotion],
  () => {
    failed.value = false
    render()
  }
)

onBeforeUnmount(() => {
  disposed = true
  if (observer) observer.disconnect()
  if (chart && echartsLib) {
    chart.dispose()
    chart = null
  }
})
</script>

<style scoped>
.chart-stage {
  position: relative;
}
</style>
