<template>
  <div class="page">
    <div class="page-head">
      <div class="page-heading">
        <h2 class="page-title">历史回放</h2>
        <span class="page-subtitle">固定 24 小时提前量 · 四模式与等权融合</span>
      </div>
      <div class="page-actions">
        <router-link class="btn btn-secondary btn-sm" to="/hazards">前往多灾种工作台 →</router-link>
      </div>
    </div>

    <div class="card">
      <form @submit.prevent="load">
        <div class="form-row">
          <div class="field" style="flex: 1; min-width: 160px">
            <label class="field-label" for="r-city">城市</label>
            <select id="r-city" v-model="city">
              <option v-for="c in cities" :key="c.code" :value="c.code">
                {{ c.code === 'NANJING' ? `${c.name}（实时预报重点城）` : c.name }}
              </option>
            </select>
          </div>
          <div class="field" style="flex: 1; min-width: 160px">
            <label class="field-label" for="r-date">日期（UTC）</label>
            <input id="r-date" v-model="date" type="date" />
          </div>
          <div class="field" style="flex: 1; min-width: 180px">
            <label class="field-label" for="r-threshold">阈值</label>
            <select id="r-threshold" v-model="threshold">
              <option value="MODERATE">10mm/24h（中雨）</option>
              <option value="HEAVY">25mm/24h（大雨）</option>
              <option value="STORM">50mm/24h（暴雨）</option>
            </select>
          </div>
          <div class="field">
            <button class="btn btn-primary" type="submit" :disabled="loading">
              <span v-if="loading" class="spinner"></span>
              {{ loading ? '回放中…' : '回放' }}
            </button>
          </div>
        </div>
      </form>

      <Transition name="slide-fade">
        <div v-if="isNanjingSelected" class="alert alert--info" role="status" style="margin-top: 16px">
          <span class="alert-icon" aria-hidden="true">i</span>
          <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; width: 100%">
            <span>
              南京（重点属地）已接入「实时预报中心」提供未来 5 天四模式实时融合与近 2 日实况对比；本页回放库仅含 2024–2026 九城冻结历史样本（南京离线 7 天样例见下方外部试算）。
            </span>
            <router-link class="btn btn-primary btn-sm" to="/live">前往南京实时预报中心 →</router-link>
          </div>
        </div>
      </Transition>

      <Transition name="slide-fade">
        <div v-if="error" class="alert alert--error" role="alert" style="margin-top: 16px">
          <span class="alert-icon" aria-hidden="true">!</span>
          <div>{{ error }}</div>
        </div>
      </Transition>
    </div>

    <div v-if="loading" class="card">
      <div class="skeleton skeleton-line" style="width: 45%; height: 18px"></div>
      <div class="skeleton skeleton-line" style="height: 160px; margin-top: 16px"></div>
    </div>

    <Transition name="rise">
      <div v-if="result && !loading" class="card">
        <div class="card-head">
          <h3 class="card-title">回放结果</h3>
          <span class="card-subtitle">
            {{ result.city.name }} · {{ result.valid_date }}
          </span>
          <span style="margin-left: auto">
            <StatusBadge kind="dataStatus" :value="result.data_status" />
          </span>
        </div>

        <ClosedLoopStepper :stages="replayStages" compact />

        <div class="chart-grid" style="margin-top: 16px">
          <ChartPanel
            title="四模式降水"
            :subtitle="`${result.city.name} · ${result.valid_date} · 24h`"
            :option="modelBarOption"
            :height="260"
            aria-label="四模式 24 小时累计降水柱状图"
          />
          <ChartPanel
            title="模式形态"
            subtitle="四模式降水雷达"
            :option="modelRadarOption"
            :height="260"
            empty-text="数据不完整，不展示雷达"
            aria-label="四模式降水雷达图"
          />
        </div>

        <div class="table-wrap" style="margin-top: 12px">
          <table class="table">
            <thead>
              <tr><th scope="col">模式</th><th scope="col">24h 累计降水 (mm)</th></tr>
            </thead>
            <tbody>
              <tr v-for="m in result.models" :key="m.model">
                <td class="cell-primary">{{ m.model }}</td>
                <td class="num">{{ m.precipitation_mm == null ? '缺测' : m.precipitation_mm }}</td>
              </tr>
              <tr>
                <td class="cell-primary">等权融合</td>
                <td class="cell-accent num">{{ result.fused_mm == null ? '数据不完整' : result.fused_mm }}</td>
              </tr>
              <tr>
                <td class="cell-primary">ECMWF 基线</td>
                <td class="num">{{ result.baseline_mm ?? '—' }}</td>
              </tr>
              <tr>
                <td class="cell-primary">ERA5 代理标签</td>
                <td class="num">{{ result.proxy_label_mm ?? '—' }} <span class="muted">（再分析，非站点实测）</span></td>
              </tr>
              <tr>
                <td class="cell-primary">教学风险等级</td>
                <td><StatusBadge kind="risk" :value="result.risk_level" /></td>
              </tr>
            </tbody>
          </table>
        </div>

        <p class="muted" style="margin-top: 12px">
          同一城市、同一 UTC 日、提前 24 小时：
          <template v-if="result.fused_mm != null">({{ result.models.map(m => m.precipitation_mm).join(' + ') }}) ÷ 4 = {{ result.fused_mm }} mm。</template>
          ERA5 只用于事后核验，不是第五路输入。缺任一模式时显示 PARTIAL，不生成正式预警；教学风险等级不代表国家气象台官方预警信号。
        </p>

        <div
          v-if="auth.hasAnyRole('ANALYST', 'ADMIN') && result.data_status === 'COMPLETE' && result.risk_level"
          style="margin-top: 14px"
        >
          <router-link
            class="btn btn-primary btn-sm"
            :to="{
              path: '/warnings',
              query: { city: result.city.code, date: result.valid_date, threshold: result.threshold?.code || threshold }
            }"
          >
            基于此回放创建预警 →
          </router-link>
        </div>
      </div>
    </Transition>
    <ReplayTrial v-if="auth.hasAnyRole('ANALYST', 'ADMIN')" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { apiFetch } from '../api'
import { auth } from '../auth'
import StatusBadge from '../components/StatusBadge.vue'
import ClosedLoopStepper from '../components/ClosedLoopStepper.vue'
import ChartPanel from '../components/ChartPanel.vue'
import ReplayTrial from '../components/ReplayTrial.vue'
import { modelBar, modelRadar } from '../charts/options'

const cities = ref([])
const city = ref('CHANGSHA')
const date = ref('2024-03-27')
const threshold = ref('HEAVY')
const result = ref(null)
const loading = ref(false)
const error = ref('')
const isNanjingSelected = computed(() => city.value === 'NANJING')

const modelBarOption = computed(() => {
  const r = result.value
  if (!r?.models?.length) return null
  return modelBar(r.models, {
    baseline: r.baseline_mm,
    proxy: r.proxy_label_mm,
    thresholdMm: r.threshold?.threshold_mm
  })
})

const modelRadarOption = computed(() => {
  const r = result.value
  if (!r?.models?.length || r.data_status !== 'COMPLETE') return null
  return modelRadar(r.models)
})

const replayStages = computed(() => {
  const r = result.value
  if (!r) return []
  const complete = r.data_status === 'COMPLETE'
  return [
    { key: 'monitor', label: '监测', state: 'done', note: '已缓存快照' },
    { key: 'forecast', label: '预测', state: 'done', note: `${r.models.length} 个模式` },
    {
      key: 'analysis',
      label: '研判',
      state: complete ? 'done' : 'current',
      note: complete ? `${r.fused_mm} mm / ${r.risk_level ?? '未达阈值'}` : '数据不完整'
    }
  ]
})

onMounted(async () => {
  try {
    cities.value = await apiFetch('/cities')
  } catch (e) {
    error.value = e.message
  }
})

async function load() {
  error.value = ''
  result.value = null
  if (city.value === 'NANJING') {
    return
  }
  loading.value = true
  try {
    result.value = await apiFetch(
      `/replay?city_code=${city.value}&date=${date.value}&threshold_code=${threshold.value}`
    )
  } catch (e) {
    error.value = e.message || '该城市/日期无样本数据'
  } finally {
    loading.value = false
  }
}
</script>
