<template>
  <div class="page">
    <div class="page-head">
      <div class="page-heading">
        <h2 class="page-title">预警管理</h2>
        <span class="page-subtitle">多灾种草稿、审核、发布与反馈闭环</span>
      </div>
      <div class="page-actions">
        <router-link class="btn btn-secondary btn-sm" to="/hazards">前往多灾种工作台 →</router-link>
      </div>
    </div>

    <div v-if="hasAssessmentQuery" class="card">
      <div class="card-head">
        <h3 class="card-title">重点灾种研判依据</h3>
        <span v-if="assessmentPreview" class="card-subtitle">
          {{ hazardLabel(assessmentPreview.hazard_type) }} · {{ assessmentPreview.city_name }} · {{ formatDate(assessmentPreview.valid_date) }}
        </span>
        <span v-if="assessmentPreview" style="margin-left: auto">
          <StatusBadge kind="risk" :value="assessmentPreview.risk_level" />
        </span>
      </div>
      <div v-if="assessmentLoading" class="skeleton skeleton-line" style="height: 80px"></div>
      <div v-else-if="assessmentError" class="alert alert--error" role="alert">
        <span class="alert-icon" aria-hidden="true">!</span>
        <div>{{ assessmentError }}</div>
      </div>
      <template v-else-if="assessmentPreview">
        <div class="summary-grid">
          <div class="summary-item">
            <div class="summary-value num">{{ assessmentPreview.indicator_value }} {{ assessmentPreview.indicator_unit }}</div>
            <div class="summary-label">{{ assessmentPreview.indicator_name }}</div>
          </div>
          <div class="summary-item">
            <div class="summary-value">{{ assessmentPreview.threshold_code }}</div>
            <div class="summary-label">触发阈值档位</div>
          </div>
          <div class="summary-item">
            <div class="summary-value">{{ assessmentPreview.source_mode }}</div>
            <div class="summary-label">数据来源模式</div>
          </div>
        </div>
        <p v-if="!assessmentPreview.risk_level" class="error" style="margin: 8px 0 0">
          该研判快照未达到所选阈值，不能创建正式预警。
        </p>
        <div style="margin-top: 10px">
          <button class="btn btn-ghost btn-sm" type="button" @click="clearAssessmentMode">
            取消研判绑定（切回暴雨回放草稿）
          </button>
        </div>
      </template>
    </div>

    <div v-else-if="hasReplayQuery" class="card">
      <div class="card-head">
        <h3 class="card-title">回放依据</h3>
        <span class="card-subtitle">{{ preview?.city?.name || cityName(form.city) }} · {{ form.date }}</span>
        <span v-if="preview" style="margin-left: auto">
          <StatusBadge kind="dataStatus" :value="preview.data_status" />
        </span>
      </div>
      <div v-if="previewLoading" class="skeleton skeleton-line" style="height: 80px"></div>
      <div v-else-if="previewError" class="alert alert--error" role="alert">
        <span class="alert-icon" aria-hidden="true">!</span>
        <div>{{ previewError }}</div>
      </div>
      <template v-else-if="preview">
        <div class="summary-grid">
          <div class="summary-item">
            <div class="summary-value">{{ preview.fused_mm == null ? '—' : preview.fused_mm }}</div>
            <div class="summary-label">等权融合（mm）</div>
          </div>
          <div class="summary-item">
            <div class="summary-value"><StatusBadge kind="risk" :value="preview.risk_level" /></div>
            <div class="summary-label">教学风险等级</div>
          </div>
          <div class="summary-item">
            <div class="summary-value">{{ preview.models.length }}</div>
            <div class="summary-label">参与模式</div>
          </div>
        </div>
        <div class="row" style="gap: 6px">
          <span
            v-for="m in preview.models"
            :key="m.model"
            class="badge badge--sm"
            :class="m.precipitation_mm == null ? 'badge--danger' : 'badge--neutral'"
          >
            {{ modelLabel(m.model) }} {{ m.precipitation_mm == null ? '缺测' : m.precipitation_mm }}
          </span>
        </div>
        <p v-if="preview.data_status !== 'COMPLETE'" class="muted" style="margin: 10px 0 0">
          数据不完整，不能创建正式预警；请更换日期或城市。
        </p>
      </template>
    </div>

    <div v-if="auth.hasAnyRole('ANALYST', 'ADMIN')" class="card">
      <div class="card-head">
        <h3 class="card-title">新建预警草稿</h3>
        <span class="card-subtitle">
          {{ hasAssessmentQuery ? '基于重点灾种研判快照创建，提交后进入审核' : '基于完整回放数据创建，提交后进入审核' }}
        </span>
      </div>
      <form @submit.prevent="create">
        <div v-if="hasAssessmentQuery && assessmentPreview" class="row muted" style="gap: 10px">
          <span class="badge badge--success badge--sm">{{ hazardLabel(assessmentPreview.hazard_type) }}</span>
          <span>{{ assessmentPreview.city_name }}</span>
          <span aria-hidden="true">·</span>
          <span class="mono">{{ formatDate(assessmentPreview.valid_date) }}</span>
          <span aria-hidden="true">·</span>
          <span class="num">{{ assessmentPreview.indicator_value }} {{ assessmentPreview.indicator_unit }}</span>
        </div>

        <div v-else class="form-grid">
          <div class="field">
            <label class="field-label" for="w-city">城市</label>
            <select id="w-city" v-model="form.city">
              <option v-for="c in cities" :key="c.code" :value="c.code">{{ c.name }}</option>
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="w-date">日期</label>
            <input id="w-date" v-model="form.date" type="date" />
          </div>
          <div class="field">
            <label class="field-label" for="w-threshold">阈值</label>
            <select id="w-threshold" v-model="form.threshold">
              <option value="MODERATE">10mm</option>
              <option value="HEAVY">25mm</option>
              <option value="STORM">50mm</option>
            </select>
          </div>
        </div>

        <div class="field" style="margin-top: 16px">
          <label class="field-label" for="w-title">标题</label>
          <input id="w-title" v-model="form.title" placeholder="例如：长沙市 3 月 27 日大雨预警" />
        </div>
        <div class="field" style="margin-top: 16px">
          <label class="field-label" for="w-area">影响区域</label>
          <input id="w-area" v-model="form.area" placeholder="例如：长沙市主城区" />
        </div>
        <div class="field" style="margin-top: 16px">
          <label class="field-label" for="w-impact">影响说明</label>
          <textarea id="w-impact" v-model="form.impact" rows="2"></textarea>
        </div>
        <div class="field" style="margin-top: 16px">
          <label class="field-label" for="w-reason">研判依据</label>
          <textarea id="w-reason" v-model="form.reason" rows="3" placeholder="说明关键指标数值与判定依据"></textarea>
        </div>

        <Transition name="slide-fade">
          <div v-if="formError" class="alert alert--error" role="alert" style="margin-top: 16px">
            <span class="alert-icon" aria-hidden="true">!</span>
            <div>{{ formError }}</div>
          </div>
        </Transition>

        <div class="form-actions">
          <button class="btn btn-primary" type="submit" :disabled="submitting || !canCreate">
            <span v-if="submitting" class="spinner"></span>
            {{ submitting ? '创建中…' : '创建草稿' }}
          </button>
          <span v-if="!canCreate" class="muted">
            {{ hasAssessmentQuery ? '研判快照不可用或未达阈值，无法创建' : '当前回放数据不完整，无法创建' }}
          </span>
        </div>
      </form>
    </div>

    <div class="card">
      <div class="card-head">
        <h3 class="card-title">预警列表</h3>
        <span class="card-subtitle">共 {{ warnings.length }} 条</span>
        <div class="field" style="margin-left: auto; min-width: 150px">
          <label class="sr-only" for="w-filter-hazard">按灾种筛选</label>
          <select id="w-filter-hazard" :value="activeHazard" @change="switchHazard($event.target.value)">
            <option value="">全部灾种</option>
            <option v-for="opt in keyHazardOptions" :key="opt.code" :value="opt.code">
              {{ opt.label }}
            </option>
          </select>
        </div>
      </div>

      <div class="segmented" role="tablist" aria-label="预警状态筛选" style="margin-bottom: 16px">
        <button
          v-for="tab in tabs"
          :key="tab.value"
          class="segmented-item"
          :class="{ 'is-active': activeStatus === tab.value }"
          type="button"
          role="tab"
          :aria-selected="activeStatus === tab.value"
          @click="switchStatus(tab.value)"
        >
          {{ tab.label }}
        </button>
      </div>

      <Transition name="slide-fade">
        <div v-if="loadError" class="alert alert--error" role="alert" style="margin-bottom: 16px">
          <span class="alert-icon" aria-hidden="true">!</span>
          <div>
            {{ loadError }}
            <button class="btn btn-ghost btn-sm" type="button" @click="loadWarnings">重新加载</button>
          </div>
        </div>
      </Transition>

      <TableSkeleton v-if="loading" :rows="4" :cols="7" />

      <EmptyState
        v-else-if="!warnings.length"
        title="暂无预警记录"
        description="创建第一条草稿后，会在这里看到状态流转。"
        compact
      />

      <div v-else class="table-wrap">
        <table class="table">
          <caption class="sr-only">预警列表</caption>
          <thead>
            <tr>
              <th scope="col">标题</th>
              <th scope="col">灾种</th>
              <th scope="col">城市</th>
              <th scope="col">日期</th>
              <th scope="col">研判指标</th>
              <th scope="col">等级</th>
              <th scope="col">状态</th>
              <th scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="w in warnings" :key="w.public_id">
              <td class="cell-primary">{{ w.title }}</td>
              <td><span class="badge badge--sm badge--neutral">{{ hazardLabel(w.hazard_type) }}</span></td>
              <td>{{ w.city_name || cityName(w.city_code) }}</td>
              <td class="cell-nowrap num">{{ formatDate(w.valid_date) }}</td>
              <td class="cell-nowrap num">{{ indicatorDisplay(w) }}</td>
              <td><StatusBadge kind="risk" :value="w.risk_level" size="sm" /></td>
              <td><StatusBadge :value="w.status" size="sm" dot /></td>
              <td>
                <router-link class="btn btn-ghost btn-sm" :to="'/warnings/' + w.public_id">详情</router-link>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiFetch } from '../api'
import { auth } from '../auth'
import StatusBadge from '../components/StatusBadge.vue'
import EmptyState from '../components/EmptyState.vue'
import TableSkeleton from '../components/TableSkeleton.vue'
import { HAZARD_TYPE, formatDate, modelLabel } from '../ui/labels'

const route = useRoute()
const router = useRouter()

const KEY_FALLBACK = {
  RAINSTORM: '暴雨',
  TYPHOON: '台风',
  SNOWSTORM: '雪灾',
  THUNDERSTORM: '雷电'
}

const keyHazardOptions = ['RAINSTORM', 'TYPHOON', 'SNOWSTORM', 'THUNDERSTORM'].map((code) => ({
  code,
  label: HAZARD_TYPE?.[code] || KEY_FALLBACK[code] || code
}))

const cities = ref([])
const warnings = ref([])
const loading = ref(true)
const loadError = ref('')
const formError = ref('')
const submitting = ref(false)
const activeStatus = ref('')
const activeHazard = ref('')
const preview = ref(null)
const previewLoading = ref(false)
const previewError = ref('')
const assessmentPreview = ref(null)
const assessmentLoading = ref(false)
const assessmentError = ref('')

const isViewerOnly = computed(
  () => auth.hasRole('VIEWER') && !auth.hasAnyRole('ADMIN', 'ANALYST', 'REVIEWER')
)

const tabs = computed(() => {
  if (isViewerOnly.value) return [{ value: 'PUBLISHED', label: '已发布' }]
  return [
    { value: '', label: '全部' },
    { value: 'DRAFT', label: '草稿' },
    { value: 'PENDING_REVIEW', label: '待审核' },
    { value: 'APPROVED', label: '已批准' },
    { value: 'PUBLISHED', label: '已发布' },
    { value: 'WITHDRAWN', label: '已撤回' },
    { value: 'REJECTED', label: '已驳回' }
  ]
})

const hasAssessmentQuery = computed(() => Boolean(route.query.assessment_id))

const hasReplayQuery = computed(() =>
  !hasAssessmentQuery.value && Boolean(route.query.city && route.query.date && route.query.threshold)
)

const canCreate = computed(() => {
  if (hasAssessmentQuery.value) {
    return !assessmentLoading.value && !assessmentError.value && Boolean(assessmentPreview.value?.risk_level)
  }
  return !previewLoading.value && !previewError.value && (!preview.value || preview.value.data_status === 'COMPLETE')
})

const form = reactive({
  city: 'CHANGSHA',
  date: '2024-03-27',
  threshold: 'HEAVY',
  title: '',
  area: '',
  impact: '',
  reason: ''
})

function hazardLabel(code) {
  return HAZARD_TYPE?.[code] || KEY_FALLBACK[code] || code || '—'
}

function cityName(code) {
  return cities.value.find((c) => c.code === code)?.name || code || '—'
}

function indicatorDisplay(w) {
  const val = w?.indicator_value ?? w?.fused_mm
  if (val === null || val === undefined) return '—'
  return `${val} ${w?.indicator_unit || 'mm'}`
}

async function loadWarnings() {
  loading.value = true
  loadError.value = ''
  try {
    const params = new URLSearchParams()
    if (activeStatus.value) params.set('status', activeStatus.value)
    if (activeHazard.value) params.set('hazard_type', activeHazard.value)
    const qs = params.toString()
    warnings.value = await apiFetch(qs ? `/warnings?${qs}` : '/warnings')
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

function switchStatus(value) {
  if (activeStatus.value === value) return
  activeStatus.value = value
  loadWarnings()
}

function switchHazard(value) {
  if (activeHazard.value === value) return
  activeHazard.value = value
  loadWarnings()
}

function clearAssessmentMode() {
  assessmentPreview.value = null
  assessmentError.value = ''
  router.replace({ path: '/warnings' })
}

async function loadAssessment() {
  if (!hasAssessmentQuery.value) return
  assessmentLoading.value = true
  assessmentError.value = ''
  try {
    const data = await apiFetch(`/hazards/assessments/${encodeURIComponent(route.query.assessment_id)}`)
    assessmentPreview.value = data
    if (!form.title) {
      form.title = `${data.city_name} ${formatDate(data.valid_date)} ${hazardLabel(data.hazard_type)}预警`
    }
    if (!form.area) {
      form.area = `${data.city_name}重点影响区`
    }
    if (!form.reason) {
      form.reason = `${data.indicator_name}为 ${data.indicator_value} ${data.indicator_unit}，达到 ${data.threshold_code} 阈值（来源：${data.source_mode}）。`
    }
  } catch (e) {
    assessmentPreview.value = null
    assessmentError.value = e.message
  } finally {
    assessmentLoading.value = false
  }
}

let previewSeq = 0
let lastPreviewKey = ''

async function loadPreview() {
  if (!hasReplayQuery.value) return
  const key = `${form.city}|${form.date}|${form.threshold}`
  if (previewLoading.value && lastPreviewKey === key) return
  lastPreviewKey = key
  const seq = ++previewSeq
  previewLoading.value = true
  previewError.value = ''
  try {
    const data = await apiFetch(
      `/replay?city_code=${encodeURIComponent(form.city)}&date=${encodeURIComponent(form.date)}&threshold_code=${encodeURIComponent(form.threshold)}`
    )
    if (seq === previewSeq) preview.value = data
  } catch (e) {
    if (seq === previewSeq) {
      preview.value = null
      previewError.value = e.message
    }
  } finally {
    if (seq === previewSeq) previewLoading.value = false
  }
}

watch(
  () => [form.city, form.date, form.threshold],
  () => {
    const key = `${form.city}|${form.date}|${form.threshold}`
    if (key === lastPreviewKey) return
    previewSeq += 1
    lastPreviewKey = ''
    preview.value = null
    previewError.value = ''
    if (hasReplayQuery.value) {
      loadPreview()
    }
  }
)

watch(
  () => route.query.assessment_id,
  (val) => {
    if (val) {
      loadAssessment()
    } else {
      assessmentPreview.value = null
      assessmentError.value = ''
    }
  }
)

onMounted(async () => {
  if (route.query.city) form.city = route.query.city
  if (route.query.date) form.date = route.query.date
  if (route.query.threshold) form.threshold = route.query.threshold
  activeStatus.value = isViewerOnly.value ? 'PUBLISHED' : ''

  const previewTask = hasAssessmentQuery.value ? loadAssessment() : loadPreview()
  const [citiesResult] = await Promise.allSettled([apiFetch('/cities')])
  if (citiesResult.status === 'fulfilled') {
    cities.value = citiesResult.value
  }
  await Promise.all([previewTask, loadWarnings()])
})

async function create() {
  formError.value = ''
  if (!canCreate.value) {
    formError.value = hasAssessmentQuery.value
      ? '研判快照不可用或未达阈值，无法创建预警'
      : '当前回放数据不完整，无法创建预警'
    return
  }
  if (!form.title.trim() || !form.area.trim() || !form.reason.trim()) {
    formError.value = '标题、影响区域、研判依据为必填项'
    return
  }
  submitting.value = true
  try {
    const payload = hasAssessmentQuery.value && assessmentPreview.value
      ? {
          hazard_type: assessmentPreview.value.hazard_type,
          hazard_assessment_id: assessmentPreview.value.id,
          title: form.title,
          area_text: form.area,
          impact_text: form.impact,
          reasoning_text: form.reason
        }
      : {
          city_code: form.city,
          valid_date: form.date,
          threshold_code: form.threshold,
          title: form.title,
          area_text: form.area,
          impact_text: form.impact,
          reasoning_text: form.reason
        }
    const w = await apiFetch('/warnings', {
      method: 'POST',
      body: JSON.stringify(payload)
    })
    router.push('/warnings/' + w.public_id)
  } catch (e) {
    formError.value = e.message
  } finally {
    submitting.value = false
  }
}
</script>
