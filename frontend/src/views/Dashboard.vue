<!--
  Copyright (c) 2026 谢文瀚(Wenhan Xie)、周嘉诣(Yijia Chou). All Rights Reserved.
  版权所有，保留所有权利。仅限课程考核评阅，详见 LICENSE / Course evaluation only; see LICENSE.
-->
<template>
  <div class="page">
    <div class="page-head">
      <div class="page-heading">
        <h2 class="page-title">总览</h2>
        <span class="page-subtitle">多源降水融合与预警运营概览</span>
      </div>
    </div>

    <Transition name="slide-fade">
      <div v-if="error" class="alert alert--error" role="alert" style="margin-bottom: 16px">
        <span class="alert-icon" aria-hidden="true">!</span>
        <div>{{ error }}</div>
      </div>
    </Transition>

    <div class="stat-grid stat-grid--4 stagger">
      <div class="stat-card">
        <span class="stat-icon stat-icon--blue" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path d="M4 20V9l8-5 8 5v11" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" />
            <path d="M9 20v-6h6v6" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" />
          </svg>
        </span>
        <div>
          <div class="stat-value">{{ cityDisplay }}</div>
          <div class="stat-label">接入城市</div>
        </div>
      </div>
      <div class="stat-card">
        <span class="stat-icon stat-icon--orange" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path d="M4 19V5M4 19h16" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
            <path d="m7 15 4-5 3 3 5-7" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </span>
        <div>
          <div class="stat-value">{{ f1Display }}</div>
          <div class="stat-label">融合 F1（10mm/24h）</div>
        </div>
      </div>
      <div class="stat-card">
        <span class="stat-icon stat-icon--red" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path d="M12 3 2.8 19h18.4L12 3Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" />
            <path d="M12 9v5M12 17h.01" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
          </svg>
        </span>
        <div>
          <div class="stat-value">{{ warningDisplay }}</div>
          <div class="stat-label">预警记录</div>
        </div>
      </div>
      <div class="stat-card">
        <span class="stat-icon stat-icon--yellow" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path d="M6 18h12M7 15a5 5 0 1 1 10 0c0 2 1 3 1 3H6s1-1 1-3Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" />
            <path d="M10 21h4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
          </svg>
        </span>
        <div>
          <div class="stat-signals">
            <span class="signal-pill signal-pill--blue">蓝 {{ signalCounts.BLUE }}</span>
            <span class="signal-pill signal-pill--yellow">黄 {{ signalCounts.YELLOW }}</span>
            <span class="signal-pill signal-pill--orange">橙 {{ signalCounts.ORANGE }}</span>
          </div>
          <div class="stat-label">信号分布</div>
        </div>
      </div>
    </div>

    <div v-if="nanjingLive" class="card nanjing-live-banner" style="margin-bottom: 16px">
      <div class="card-head" style="align-items: center; margin-bottom: 10px">
        <div>
          <h3 class="card-title">
            南京实时未来预报
            <span class="badge badge--warning badge--sm" style="margin-left: 6px">重点属地</span>
            <span
              class="badge badge--sm"
              :class="nanjingLive.data_source === 'FALLBACK_SNAPSHOT' ? 'badge--warning' : 'badge--success'"
              style="margin-left: 6px"
            >
              {{ nanjingLive.data_source === 'FALLBACK_SNAPSHOT' ? '离线快照' : 'Open-Meteo 实时' }}
            </span>
          </h3>
          <span class="card-subtitle">
            四模式实时融合（未来 5 天）· 更新于 {{ String(nanjingLive.fetched_at || '').replace('T', ' ').slice(0, 19) }}
          </span>
        </div>
        <router-link class="btn btn-primary btn-sm" to="/live" style="margin-left: auto">
          进入实时预报中心 →
        </router-link>
      </div>
      <div class="stat-grid stat-grid--4" style="margin-bottom: 0">
        <div class="summary-item">
          <div class="summary-value num">{{ njTomorrowText }}</div>
          <div class="summary-label">未来 24h 融合降水</div>
        </div>
        <div class="summary-item">
          <div class="summary-value num">{{ njMaeText }}</div>
          <div class="summary-label">近 2 日实况对比 MAE</div>
        </div>
        <div class="summary-item">
          <div class="summary-value">{{ njTopHazardText }}</div>
          <div class="summary-label">8 灾种最高风险</div>
        </div>
        <div class="summary-item">
          <div class="summary-value num">{{ (nanjingLive.hazards_summary || []).length }} 类</div>
          <div class="summary-label">实时监测灾种数</div>
        </div>
      </div>
    </div>

    <div class="chart-grid">
      <ChartPanel
        ref="mapChartRef"
        title="城市态势"
        :subtitle="mapSubtitle"
        :option="mapOption"
        :height="416"
        :aria-label="mapScope === 'world' ? '全球陆地轮廓地图，库内城市分布' : '中国地图，十城预警分布'"
        @georoam="onMapGeoRoam"
        @point-click="onMapPointClick"
      >
        <template #overlay>
          <div class="map-glass-pill">
            <div class="map-scope-switch" role="group" aria-label="地图范围切换">
              <button
                type="button"
                class="map-scope-btn"
                :class="{ 'is-active': mapScope === 'china' }"
                :aria-pressed="mapScope === 'china'"
                @click="setMapScope('china')"
              >
                中国
              </button>
              <button
                type="button"
                class="map-scope-btn"
                :class="{ 'is-active': mapScope === 'world' }"
                :aria-pressed="mapScope === 'world'"
                @click="setMapScope('world')"
              >
                全球
              </button>
            </div>
            <span class="map-pill-divider" aria-hidden="true"></span>
            <button
              type="button"
              class="map-pill-btn"
              :class="{ 'is-active': mapFocusActive }"
              :aria-pressed="mapFocusActive"
              @click="focusActiveCity"
            >
              <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
                <path
                  d="M10 17.2s5.2-4.6 5.2-8.7a5.2 5.2 0 1 0-10.4 0c0 4.1 5.2 8.7 5.2 8.7Z"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linejoin="round"
                />
                <circle cx="10" cy="8.5" r="1.9" fill="currentColor" />
              </svg>
              <span>{{ focusButtonLabel }}</span>
            </button>
            <span class="map-pill-divider" aria-hidden="true"></span>
            <span class="map-zoom-readout mono" aria-live="polite">{{ mapZoomLabel }}</span>
          </div>

          <div class="map-glass-controls" role="group" :aria-label="mapScope === 'world' ? '全球地图缩放控制' : '中国地图缩放控制'">
            <button
              type="button"
              class="map-ctrl-btn"
              aria-label="放大地图"
              title="放大"
              :disabled="mapZoom >= currentMapMaxZoom - 0.01"
              @click="zoomInMap"
            >
              <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
                <path d="M10 4.5v11M4.5 10h11" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />
              </svg>
            </button>
            <span class="map-ctrl-divider" aria-hidden="true"></span>
            <button
              type="button"
              class="map-ctrl-btn"
              aria-label="缩小地图"
              title="缩小"
              :disabled="mapZoom <= MAP_MIN_ZOOM + 0.01"
              @click="zoomOutMap"
            >
              <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
                <path d="M4.5 10h11" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />
              </svg>
            </button>
            <span class="map-ctrl-divider" aria-hidden="true"></span>
            <button
              type="button"
              class="map-ctrl-btn"
              aria-label="重置地图视角"
              :title="mapScope === 'world' ? '重置全球视角' : '重置全国视角'"
              @click="resetMapView"
            >
              <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
                <path
                  d="M4.5 10a5.5 5.5 0 1 0 1.6-3.9L4.5 7.7M4.5 4.2v3.5H8"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>
          </div>
        </template>
      </ChartPanel>
      <div class="chart-stack">
        <ChartPanel
          title="指标对比"
          subtitle="基线 ECMWF vs 四模式融合"
          :option="radarOption"
          :height="200"
          aria-label="基线与融合模型指标雷达图"
        />
        <ChartPanel
          title="预警状态分布"
          subtitle="按当前状态计数"
          :option="statusOption"
          :height="200"
          aria-label="预警状态分布条形图"
        />
      </div>
    </div>

    <div class="chart-grid">
      <div class="card" style="margin-bottom: 0">
        <div class="card-head">
          <h3 class="card-title">量化提升（冻结指标）</h3>
          <span class="card-subtitle">九城合并 · 测试年 2026 · 10mm/24h</span>
        </div>
        <div v-if="metrics" class="table-wrap">
          <table class="table">
            <thead>
              <tr><th scope="col">指标</th><th scope="col">基线 ECMWF</th><th scope="col">四模式融合</th></tr>
            </thead>
            <tbody>
              <tr>
                <td>F1</td>
                <td class="num">{{ fmt(metrics.baseline.f1) }}</td>
                <td class="cell-accent success">{{ fmt(metrics.fusion.f1) }}（{{ signed(metrics.delta_f1) }} 点）</td>
              </tr>
              <tr>
                <td>误报率</td>
                <td class="num">{{ pct(metrics.baseline.fpr) }}</td>
                <td class="cell-accent success">{{ pct(metrics.fusion.fpr) }}</td>
              </tr>
              <tr>
                <td>AUC</td>
                <td class="num">{{ fmt(metrics.baseline.auc) }}</td>
                <td class="cell-accent">{{ fmt(metrics.fusion.auc) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="metrics" class="muted" style="margin-top: 12px">
          自举 95% 区间 [{{ signed(metrics.bootstrap_interval[0]) }}, {{ signed(metrics.bootstrap_interval[1]) }}]，
          P(提升)={{ metrics.p_improve }}。标签为 ERA5 代理标签，非站点实测。
        </p>
        <router-link class="btn btn-secondary btn-sm" to="/metrics">查看完整指标 →</router-link>
      </div>

      <ChartPanel
        title="最近预警 · 四模式输入"
        :subtitle="latestTitle || '取最新一条预警的融合输入'"
        :option="modelOption"
        :height="248"
        empty-text="暂无预警，创建后展示四模式对比"
        aria-label="最近预警的四模式降水柱状图"
      />
    </div>

    <div class="card stagger">
      <div class="card-head">
        <h3 class="card-title">最近预警</h3>
        <span class="card-subtitle">按创建顺序展示最近 10 条</span>
      </div>

      <TableSkeleton v-if="loading" :rows="4" :cols="4" />

      <EmptyState
        v-else-if="!warnings.length"
        title="暂无预警记录"
        description="分析员创建草稿后，这里会显示最近动态。"
        compact
      />

      <div v-else class="table-wrap">
        <table class="table">
          <thead>
            <tr><th scope="col">标题</th><th scope="col">城市</th><th scope="col">状态</th><th scope="col">操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="w in warnings" :key="w.public_id">
              <td class="cell-primary">{{ w.title }}</td>
              <td>{{ w.city_name || cityName(w.city_code) }}</td>
              <td><StatusBadge :value="w.status" size="sm" dot /></td>
              <td>
                <router-link class="btn btn-ghost btn-sm" :to="'/warnings/' + w.public_id">查看</router-link>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { apiFetch } from '../api'
import StatusBadge from '../components/StatusBadge.vue'
import EmptyState from '../components/EmptyState.vue'
import TableSkeleton from '../components/TableSkeleton.vue'
import ChartPanel from '../components/ChartPanel.vue'
import { useCountUp } from '../ui/useCountUp'
import { CITY_COORDS } from '../data/cityCoords'
import { baselineRadar, chinaMap, modelBar, statusBar, worldLandMap } from '../charts/options'

const RISK_RANK = { BLUE: 1, YELLOW: 2, ORANGE: 3, RED: 4 }
const MAP_DEFAULT_ZOOM = 1.32
const MAP_DEFAULT_CENTER = [104, 35]
const MAP_MIN_ZOOM = 0.9
const MAP_MAX_ZOOM = 6.0
const WORLD_DEFAULT_ZOOM = 1.15
const WORLD_DEFAULT_CENTER = [20, 20]
const WORLD_MAX_ZOOM = 50.0
const NANJING_CENTER = [118.7969, 32.0603]
const DEFAULT_FOCUS_CITY = { name: '南京', center: NANJING_CENTER }

const mapChartRef = ref(null)
const mapScope = ref('china')
const mapZoom = ref(MAP_DEFAULT_ZOOM)
const mapCenter = ref([...MAP_DEFAULT_CENTER])
const focusedCity = ref({ ...DEFAULT_FOCUS_CITY })
const mapFocusActive = ref(false)
const focusButtonLabel = computed(() => `聚焦${focusedCity.value.name}`)
const currentMapMaxZoom = computed(() => (mapScope.value === 'world' ? WORLD_MAX_ZOOM : MAP_MAX_ZOOM))
const mapZoomLabel = computed(() => `${Number(mapZoom.value).toFixed(1)}×`)

function clampMapZoom(val) {
  return Math.min(currentMapMaxZoom.value, Math.max(MAP_MIN_ZOOM, Number(val)))
}

function getCurrentScopePoints(scope = mapScope.value) {
  return scope === 'world' ? worldMapPoints.value : chinaMapPoints.value
}

function computeAdaptiveCityZoom(lon, lat, scope = mapScope.value) {
  const points = getCurrentScopePoints(scope)
  let minDist = Infinity
  for (const pt of points) {
    const dist = Math.hypot(Number(pt.lon) - lon, Number(pt.lat) - lat)
    if (dist > 0.05 && dist < minDist) {
      minDist = dist
    }
  }
  let zoom
  if (scope === 'world') {
    if (minDist <= 1.8) zoom = 18
    else if (minDist <= 4.0) zoom = 12
    else if (minDist <= 10.0) zoom = 8
    else if (minDist <= 20.0) zoom = 6
    else zoom = 5
  } else {
    if (minDist <= 1.8) zoom = 5.2
    else if (minDist <= 3.5) zoom = 4.0
    else if (minDist <= 6.0) zoom = 3.4
    else zoom = 2.6
  }
  return clampMapZoom(zoom)
}

function applyMapView(zoom, center) {
  const clamped = Number(clampMapZoom(zoom).toFixed(2))
  mapZoom.value = clamped
  if (Array.isArray(center) && center.length === 2) {
    mapCenter.value = [Number(center[0]), Number(center[1])]
  }
  mapChartRef.value?.setGeoView({ zoom: clamped, center: mapCenter.value })
}

function setMapScope(scope) {
  if (scope !== 'china' && scope !== 'world') return
  if (mapScope.value === scope) return
  mapScope.value = scope
  mapFocusActive.value = false
  if (scope === 'world') {
    applyMapView(WORLD_DEFAULT_ZOOM, WORLD_DEFAULT_CENTER)
  } else {
    const chinaNames = new Set(cities.value.map((c) => c.name))
    if (!chinaNames.has(focusedCity.value.name)) {
      focusedCity.value = { ...DEFAULT_FOCUS_CITY }
    }
    applyMapView(MAP_DEFAULT_ZOOM, MAP_DEFAULT_CENTER)
  }
}

function zoomInMap() {
  const factor = mapScope.value === 'world' ? 1.5 : 1.35
  applyMapView(mapZoom.value * factor)
}

function zoomOutMap() {
  const factor = mapScope.value === 'world' ? 1.5 : 1.35
  applyMapView(mapZoom.value / factor)
}

function resetMapView() {
  mapFocusActive.value = false
  if (mapScope.value === 'world') {
    applyMapView(WORLD_DEFAULT_ZOOM, WORLD_DEFAULT_CENTER)
  } else {
    applyMapView(MAP_DEFAULT_ZOOM, MAP_DEFAULT_CENTER)
  }
}

function onMapPointClick(point) {
  const lon = Number(point?.lon)
  const lat = Number(point?.lat)
  if (!point?.name || !Number.isFinite(lon) || !Number.isFinite(lat)) return
  focusedCity.value = { name: point.name, center: [lon, lat] }
  mapFocusActive.value = true
  applyMapView(computeAdaptiveCityZoom(lon, lat, mapScope.value), [lon, lat])
}

function focusActiveCity() {
  if (mapFocusActive.value) {
    resetMapView()
    return
  }
  mapFocusActive.value = true
  const [lon, lat] = focusedCity.value.center
  applyMapView(computeAdaptiveCityZoom(lon, lat, mapScope.value), focusedCity.value.center)
}

function onMapGeoRoam({ zoom, center } = {}) {
  if (typeof zoom === 'number' && Number.isFinite(zoom)) {
    mapZoom.value = Number(clampMapZoom(zoom).toFixed(2))
    if (mapZoom.value < 2.2) {
      mapFocusActive.value = false
    }
  }
  if (Array.isArray(center) && center.length === 2) {
    mapCenter.value = [Number(center[0]), Number(center[1])]
  }
}

const cityCount = ref(0)
const warningCount = ref(0)
const f1Value = ref(null)
const cities = ref([])
const allWarnings = ref([])
const predictionRuns = ref([])
const metrics = ref(null)
const loading = ref(true)
const error = ref('')

const latestModels = ref([])
const latestBaseline = ref(null)
const latestProxy = ref(null)
const latestTitle = ref('')
const nanjingLive = ref(null)

const njTomorrowText = computed(() => {
  const d = nanjingLive.value?.future_days?.[0]
  return d?.fused_mean_mm != null ? `${Number(d.fused_mean_mm).toFixed(2)} mm` : '—'
})

const njMaeText = computed(() => {
  const mae = nanjingLive.value?.comparison_summary?.fusion_mae_mm
  return mae != null ? `${Number(mae).toFixed(2)} mm` : '—'
})

const njTopHazardText = computed(() => {
  const list = nanjingLive.value?.hazards_summary || []
  let best = null
  for (const h of list) {
    if (!best || (RISK_RANK[h.risk_level] || 0) > (RISK_RANK[best.risk_level] || 0)) {
      best = h
    }
  }
  return best?.risk_level ? `${best.name} · ${best.threshold_label || best.risk_level}` : '平稳'
})

const cityDisplay = useCountUp(cityCount)
const warningDisplay = useCountUp(warningCount)
const f1Display = useCountUp(f1Value, { decimals: 4 })

const warnings = computed(() => allWarnings.value.slice(0, 10))

const signalCounts = computed(() => {
  const counts = { BLUE: 0, YELLOW: 0, ORANGE: 0, RED: 0 }
  for (const w of allWarnings.value) {
    if (counts[w.risk_level] != null) counts[w.risk_level] += 1
  }
  return counts
})

const statusCounts = computed(() => {
  const counts = {}
  for (const w of allWarnings.value) {
    counts[w.status] = (counts[w.status] || 0) + 1
  }
  return counts
})

const worldMapPoints = computed(() => {
  const points = []
  const byCode = {}

  for (const city of cities.value) {
    const coord = CITY_COORDS[city.code]
    if (!coord) continue
    const pt = {
      code: city.code,
      name: city.name,
      lon: Number(coord[0]),
      lat: Number(coord[1]),
      count: 0,
      liveRunCount: 0,
      risk: null
    }
    byCode[city.code] = pt
    points.push(pt)
  }

  for (const run of predictionRuns.value) {
    const lat = Number(run?.lat)
    const lon = Number(run?.lon)
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue
    let match = run.city_code ? byCode[run.city_code] : null
    if (!match) {
      match = points.find((pt) => Math.abs(pt.lat - lat) <= 0.25 && Math.abs(pt.lon - lon) <= 0.25)
    }
    if (match) {
      match.liveRunCount += 1
    } else {
      const pt = {
        code: run.city_code || '',
        name: run.city_name || run.city_code || `${lat.toFixed(1)},${lon.toFixed(1)}`,
        lon,
        lat,
        count: 0,
        liveRunCount: 1,
        risk: null
      }
      if (pt.code) byCode[pt.code] = pt
      points.push(pt)
    }
  }

  for (const w of allWarnings.value) {
    const point = byCode[w.city_code]
    if (!point) continue
    point.count += 1
    if ((RISK_RANK[w.risk_level] || 0) > (RISK_RANK[point.risk] || 0)) {
      point.risk = w.risk_level
    }
  }

  return points
})

const mapSubtitle = computed(() =>
  mapScope.value === 'world'
    ? `全球陆地轮廓（无国界）· 动态展示库内 ${worldMapPoints.value.length} 城预警与实时预测点位`
    : '十城（含南京）预警分布 · 支持滚轮/按钮缩放与拖拽平移'
)

const chinaMapPoints = computed(() => {
  if (!cities.value.length) return []
  const byCity = {}
  for (const city of cities.value) {
    const coord = CITY_COORDS[city.code]
    if (!coord) continue
    byCity[city.code] = {
      name: city.name,
      lon: coord[0],
      lat: coord[1],
      count: 0,
      risk: null
    }
  }
  for (const w of allWarnings.value) {
    const point = byCity[w.city_code]
    if (!point) continue
    point.count += 1
    if ((RISK_RANK[w.risk_level] || 0) > (RISK_RANK[point.risk] || 0)) {
      point.risk = w.risk_level
    }
  }
  return Object.values(byCity)
})

const mapOption = computed(() => {
  if (mapScope.value === 'world') {
    if (!worldMapPoints.value.length) return null
    return worldLandMap(worldMapPoints.value)
  }
  if (!chinaMapPoints.value.length) return null
  return chinaMap(chinaMapPoints.value)
})

const radarOption = computed(() =>
  metrics.value ? baselineRadar(metrics.value.baseline, metrics.value.fusion) : null
)

const statusOption = computed(() =>
  allWarnings.value.length ? statusBar(statusCounts.value) : null
)

const modelOption = computed(() =>
  latestModels.value.length
    ? modelBar(latestModels.value, {
        baseline: latestBaseline.value,
        proxy: latestProxy.value
      })
    : null
)

function cityName(code) {
  return cities.value.find((c) => c.code === code)?.name || code || '—'
}

function fmt(value, digits = 4) {
  return value == null ? '—' : Number(value).toFixed(digits)
}

function pct(value) {
  return value == null ? '—' : `${(Number(value) * 100).toFixed(2)}%`
}

function signed(value) {
  if (value == null) return '—'
  const n = Number(value)
  return n >= 0 ? `+${n.toFixed(2)}` : n.toFixed(2)
}

onMounted(async () => {
  const [citiesResult, metricsResult, detailResult, warningsResult] = await Promise.allSettled([
    apiFetch('/cities'),
    apiFetch('/metrics/experiments'),
    apiFetch('/metrics/experiments/10mm'),
    apiFetch('/warnings')
  ])

  const failed = []

  if (citiesResult.status === 'fulfilled') {
    cities.value = citiesResult.value
    cityCount.value = citiesResult.value.length
  } else {
    failed.push('城市列表')
  }

  if (detailResult.status === 'fulfilled') {
    metrics.value = detailResult.value
    f1Value.value = detailResult.value.fusion.f1
  } else {
    failed.push('指标数据')
  }

  if (metricsResult.status === 'rejected') {
    failed.push('实验列表')
  }

  if (warningsResult.status === 'fulfilled') {
    allWarnings.value = warningsResult.value
    warningCount.value = warningsResult.value.length
  } else {
    failed.push('预警列表')
  }

  if (failed.length) {
    error.value = `部分数据加载失败：${failed.join('、')}，请稍后刷新。`
  }

  loading.value = false

  if (allWarnings.value.length) {
    try {
      const detail = await apiFetch(`/warnings/${allWarnings.value[0].public_id}`)
      latestModels.value = detail.models || []
      latestBaseline.value = detail.baseline_mm
      latestProxy.value = detail.proxy_label_mm
      latestTitle.value = detail.title
    } catch (e) {
      latestModels.value = []
    }
  }

  try {
    const runsResp = await apiFetch('/forecast/runs?limit=50')
    predictionRuns.value = Array.isArray(runsResp?.items) ? runsResp.items : []
  } catch (e) {
    predictionRuns.value = []
  }

  try {
    nanjingLive.value = await apiFetch('/forecast/live?city=NANJING&days=5')
  } catch (e) {
    nanjingLive.value = null
  }
})
</script>

<style scoped>
.map-glass-pill,
.map-glass-controls {
  position: absolute;
  bottom: 12px;
  z-index: 4;
  display: flex;
  background: var(--bg-glass);
  backdrop-filter: var(--glass-blur);
  -webkit-backdrop-filter: var(--glass-blur);
  border: 1px solid var(--glass-outer-border);
  box-shadow: var(--shadow-md), inset 0 1px 0 var(--glass-border);
}

.map-glass-pill {
  left: 12px;
  align-items: center;
  border-radius: var(--radius-pill);
  padding: 2px;
}

.map-scope-switch {
  display: inline-flex;
  align-items: center;
  gap: 2px;
}

.map-scope-btn {
  min-height: 28px;
  padding: 0 9px;
  border: none;
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 0.76rem;
  font-weight: 500;
  cursor: pointer;
  transition: background-color var(--duration-fast) var(--ease-out),
    color var(--duration-fast) var(--ease-out);
}

.map-scope-btn:hover {
  background: var(--color-primary-soft);
  color: var(--color-text);
}

.map-scope-btn.is-active {
  background: var(--color-primary);
  color: var(--color-primary-text);
}

.map-scope-btn:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--focus-ring);
}

.map-pill-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 30px;
  padding: 0 10px;
  border: none;
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--color-text);
  font-size: 0.78rem;
  font-weight: 500;
  cursor: pointer;
  transition: background-color var(--duration-fast) var(--ease-out),
    color var(--duration-fast) var(--ease-out);
}

.map-pill-btn svg {
  width: 14px;
  height: 14px;
  flex-shrink: 0;
}

.map-pill-btn:hover {
  background: var(--color-primary-soft);
}

.map-pill-btn.is-active {
  background: var(--color-primary);
  color: var(--color-primary-text);
}

.map-pill-btn:focus-visible,
.map-ctrl-btn:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--focus-ring);
}

.map-pill-divider {
  width: 1px;
  height: 16px;
  background: var(--color-border);
  margin: 0 2px;
}

.map-zoom-readout {
  padding: 0 10px 0 6px;
  font-size: 0.75rem;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: var(--color-text-secondary);
}

.map-glass-controls {
  right: 12px;
  flex-direction: column;
  border-radius: var(--radius-md);
  overflow: hidden;
}

.map-ctrl-btn {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border: none;
  background: transparent;
  color: var(--color-text);
  cursor: pointer;
  transition: background-color var(--duration-fast) var(--ease-out),
    opacity var(--duration-fast) var(--ease-out);
}

.map-ctrl-btn svg {
  width: 16px;
  height: 16px;
}

.map-ctrl-btn:hover:not(:disabled) {
  background: var(--color-primary-soft);
}

.map-ctrl-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.map-ctrl-divider {
  height: 1px;
  background: var(--color-border);
}

@media (prefers-reduced-transparency: reduce) {
  .map-glass-pill,
  .map-glass-controls {
    background: var(--bg-surface);
    backdrop-filter: none;
    -webkit-backdrop-filter: none;
  }
}

@media (prefers-contrast: more) {
  .map-glass-pill,
  .map-glass-controls {
    background: var(--bg-surface);
    border-color: var(--color-border-strong);
  }
}

@media (prefers-reduced-motion: reduce) {
  .map-pill-btn,
  .map-ctrl-btn {
    transition: none;
  }
}
</style>
