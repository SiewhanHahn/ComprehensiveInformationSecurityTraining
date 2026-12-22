<template>
  <div class="page">
    <div class="page-head">
      <div class="page-heading">
        <h2 class="page-title">多灾种工作台</h2>
        <span class="page-subtitle">
          共 {{ summary.total }} 类灾种 · {{ summary.key ?? 4 }} 类重点闭环 · {{ summary.basic ?? 4 }} 类基本预测
        </span>
      </div>
      <div class="page-actions" style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap">
        <router-link class="btn btn-secondary btn-sm" to="/live">
          查看实时未来多灾种预报 →
        </router-link>
        <div class="segmented" role="tablist" aria-label="多灾种工作区切换">
          <button
            v-for="tab in sectionTabs"
            :key="tab.value"
            class="segmented-item"
            :class="{ 'is-active': activeSection === tab.value }"
            type="button"
            role="tab"
            :aria-selected="activeSection === tab.value"
            @click="activeSection = tab.value"
          >
            {{ tab.label }}
          </button>
        </div>
      </div>
    </div>

    <Transition name="slide-fade">
      <div v-if="error" class="alert alert--error" role="alert" style="margin-bottom: 16px">
        <span class="alert-icon" aria-hidden="true">!</span>
        <div>
          {{ error }}
          <button class="btn btn-ghost btn-sm" type="button" @click="load">重新加载</button>
        </div>
      </div>
    </Transition>

    <div v-if="loading" class="grid grid-3">
      <div v-for="i in 6" :key="i" class="card">
        <div class="skeleton skeleton-line" style="width: 45%; height: 18px"></div>
        <div class="skeleton skeleton-line" style="width: 80%"></div>
        <div class="skeleton skeleton-line" style="height: 70px"></div>
      </div>
    </div>

    <EmptyState v-else-if="!hazards.length" title="暂无灾种数据" description="请稍后刷新重试。" />

    <template v-else>
      <!-- 1. 4 个重点灾种工作台 -->
      <section v-if="activeSection === 'key'" aria-label="重点灾种研判工作台">
        <div class="card">
          <div class="card-head" style="align-items: center">
            <div>
              <h3 class="card-title">重点灾种历史案例与只读试算（4 类）</h3>
              <p class="card-subtitle">已接入可溯源历史案例，支持外部 JSON 只读试算与研判转正式预警闭环</p>
            </div>
            <div class="segmented" role="tablist" aria-label="选择重点灾种" style="margin-left: auto">
              <button
                v-for="h in keyHazards"
                :key="h.code"
                class="segmented-item"
                :class="{ 'is-active': activeKeyCode === h.code }"
                type="button"
                role="tab"
                :aria-selected="activeKeyCode === h.code"
                @click="selectKeyHazard(h.code)"
              >
                {{ h.name }}
              </button>
            </div>
          </div>

          <div v-if="activeKeySpec" class="hazard-spec-panel">
            <div class="row" style="align-items: center; margin-bottom: 10px">
              <strong style="font-size: 1rem">{{ activeKeySpec.name }}（{{ activeKeySpec.code }}）</strong>
              <span class="badge badge--success badge--sm">重点闭环</span>
              <span class="badge badge--neutral badge--sm">主指标：{{ activeKeySpec.indicator }}（{{ activeKeySpec.unit }}）</span>
              <router-link
                v-if="activeKeySpec.code === 'RAINSTORM'"
                class="btn btn-secondary btn-sm"
                style="margin-left: auto"
                to="/replay"
              >
                前往暴雨回放与南京试算 →
              </router-link>
            </div>

            <div class="badge-group" style="margin-bottom: 10px">
              <span
                v-for="t in activeKeySpec.thresholds"
                :key="t.code"
                class="badge badge--sm"
                :class="thresholdToneClass(t.level || t.code)"
              >
                {{ t.label }} ≥ {{ t.value }} {{ activeKeySpec.unit }}
              </span>
            </div>

            <p class="muted" style="margin-bottom: 6px">{{ activeKeySpec.judgement }}</p>
            <ul class="hazard-list">
              <li v-for="s in activeKeySpec.data_sources" :key="s">{{ s }}</li>
            </ul>
          </div>

          <Transition name="slide-fade">
            <div v-if="keyActionError" class="alert alert--error" role="alert" style="margin-top: 14px">
              <span class="alert-icon" aria-hidden="true">!</span>
              <div>{{ keyActionError }}</div>
            </div>
          </Transition>

          <div style="margin-top: 18px">
            <div class="card-head" style="margin-bottom: 10px">
              <h4 class="card-title" style="font-size: 0.95rem">历史典型案例</h4>
              <span class="card-subtitle">共 {{ keyCases.length }} 条可溯源个例</span>
            </div>

            <TableSkeleton v-if="keyCasesLoading" :rows="4" :cols="6" />
            <EmptyState v-else-if="!keyCases.length" compact title="暂无历史案例" description="该灾种暂未加载到离线样本。" />
            <div v-else class="table-wrap">
              <table class="table">
                <thead>
                  <tr>
                    <th scope="col">城市</th>
                    <th scope="col">UTC 日期</th>
                    <th scope="col">主指标结果</th>
                    <th scope="col">建议等级</th>
                    <th scope="col">个例说明与辅助特征</th>
                    <th v-if="canWrite" scope="col">研判转预警</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="c in keyCases" :key="c.case_id">
                    <td class="cell-primary">{{ c.city_name }}</td>
                    <td class="cell-nowrap mono">{{ c.valid_date }}</td>
                    <td class="cell-nowrap num">
                      <strong>{{ c.indicator_value }}</strong> {{ c.indicator_unit }}
                    </td>
                    <td><StatusBadge kind="risk" :value="c.risk_level" size="sm" /></td>
                    <td class="cell-wrap">
                      <div>{{ c.event_note }}</div>
                      <div class="muted">{{ formatAux(c.auxiliary) }}</div>
                    </td>
                    <td v-if="canWrite" class="cell-nowrap">
                      <button
                        v-if="c.suggested_threshold_code && c.risk_level"
                        class="btn btn-primary btn-sm"
                        type="button"
                        :disabled="creatingAssessmentKey === c.case_id"
                        @click="createAssessmentFromCase(c)"
                      >
                        <span v-if="creatingAssessmentKey === c.case_id" class="spinner"></span>
                        保存研判并建预警
                      </button>
                      <span v-else class="muted">未达阈值</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div v-if="canWrite" class="hazard-trial-box">
            <div class="card-head" style="margin-bottom: 8px">
              <h4 class="card-title" style="font-size: 0.95rem">外部 JSON 只读试算（{{ activeKeySpec?.name }}）</h4>
              <span class="card-subtitle">只读计算并记录审计日志，不写入预警表</span>
            </div>
            <div class="trial-links">
              <button class="trial-pill" type="button" @click="downloadKeyTemplate">
                下载 {{ activeKeySpec?.name }} 样例 JSON 模板
              </button>
              <span class="muted">格式：schema_version=1 · hazard_type="{{ activeKeyCode }}" · 最多 200 行 / 256 KiB</span>
            </div>

            <form class="trial-controls" @submit.prevent="runKeyTrial">
              <div class="field trial-file-field">
                <label class="field-label" for="key-trial-file">上传试算 JSON 文件</label>
                <input
                  id="key-trial-file"
                  type="file"
                  accept=".json,application/json"
                  @change="selectKeyTrialFile($event.target.files?.[0])"
                />
              </div>
              <div class="field">
                <label class="field-label" for="key-trial-threshold">判定阈值</label>
                <select id="key-trial-threshold" v-model="keyTrialThreshold" @change="keyTrialResult = null">
                  <option v-for="t in activeKeySpec?.thresholds || []" :key="t.code" :value="t.code">
                    {{ t.label }}（≥ {{ t.value }} {{ activeKeySpec?.unit }}）
                  </option>
                </select>
              </div>
              <button class="btn btn-primary" type="submit" :disabled="!keyTrialFile || keyTrialBusy">
                {{ keyTrialBusy ? '试算中…' : '运行试算' }}
              </button>
            </form>

            <Transition name="slide-fade">
              <div v-if="keyTrialError" class="alert alert--error" role="alert" style="margin-top: 10px">
                <span class="alert-icon" aria-hidden="true">!</span>
                <div>{{ keyTrialError }}</div>
              </div>
            </Transition>

            <div v-if="keyTrialResult" class="table-wrap" style="margin-top: 12px">
              <table class="table">
                <thead>
                  <tr>
                    <th scope="col">城市 / UTC 日期</th>
                    <th scope="col">输入指标</th>
                    <th scope="col">是否命中（{{ keyTrialResult.threshold_label }}）</th>
                    <th scope="col">风险等级</th>
                    <th scope="col">操作</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in keyTrialResult.rows" :key="`${row.city}-${row.valid_date}`">
                    <td class="cell-primary">{{ row.city }} · {{ row.valid_date }}</td>
                    <td class="num">{{ row.indicator_value }} {{ row.indicator_unit }}</td>
                    <td>
                      <span class="badge badge--sm" :class="row.threshold_hit ? 'badge--warning' : 'badge--neutral'">
                        {{ row.threshold_hit ? '命中阈值' : '未命中' }}
                      </span>
                    </td>
                    <td><StatusBadge kind="risk" :value="row.risk_level" size="sm" /></td>
                    <td>
                      <button
                        v-if="row.threshold_hit"
                        class="btn btn-secondary btn-sm"
                        type="button"
                        :disabled="creatingAssessmentKey === `trial-${row.city}-${row.valid_date}`"
                        @click="createAssessmentFromTrialRow(row)"
                      >
                        保存研判并建预警
                      </button>
                      <span v-else class="muted">未达所选阈值</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div v-else class="alert alert--info" style="margin-top: 16px">
            <span class="alert-icon" aria-hidden="true">i</span>
            <div>当前角色为只读权限：可查看历史案例与阈值规则；外部 JSON 试算、保存研判与新建预警需「分析员 / 管理员」角色。</div>
          </div>
        </div>
      </section>

      <!-- 2. 4 个基本预测灾种工作台 -->
      <section v-else-if="activeSection === 'basic'" aria-label="基本预测灾种工作台">
        <div class="card">
          <div class="card-head" style="align-items: center">
            <div>
              <h3 class="card-title">基本灾种在线规则预测台（4 类）</h3>
              <p class="card-subtitle">提供典型场景一键填入、严格边界/异常参数校验与分级教学建议（不写正式预警表）</p>
            </div>
            <div class="segmented" role="tablist" aria-label="选择基本灾种" style="margin-left: auto">
              <button
                v-for="h in basicHazards"
                :key="h.code"
                class="segmented-item"
                :class="{ 'is-active': activeBasicCode === h.code }"
                type="button"
                role="tab"
                :aria-selected="activeBasicCode === h.code"
                @click="selectBasicHazard(h.code)"
              >
                {{ h.name }}
              </button>
            </div>
          </div>

          <div v-if="activeBasicSpec" class="hazard-spec-panel" style="margin-bottom: 16px">
            <div class="row" style="align-items: center; margin-bottom: 8px">
              <strong style="font-size: 1rem">{{ activeBasicSpec.name }}（{{ activeBasicSpec.code }}）</strong>
              <span class="badge badge--info badge--sm">基本预测</span>
              <span class="badge badge--neutral badge--sm">主指标：{{ activeBasicSpec.indicator }}（{{ activeBasicSpec.unit }}）</span>
            </div>
            <div class="badge-group" style="margin-bottom: 8px">
              <span
                v-for="t in activeBasicSpec.thresholds"
                :key="t.code"
                class="badge badge--sm"
                :class="thresholdToneClass(t.level || t.code)"
              >
                {{ t.label }} ≥ {{ t.value }} {{ activeBasicSpec.unit }}
              </span>
            </div>
            <p class="muted" style="margin: 0">{{ activeBasicSpec.judgement }}</p>
          </div>

          <TableSkeleton v-if="basicLoading" :rows="3" :cols="3" />
          <div v-else-if="basicMeta">
            <div style="margin-bottom: 16px">
              <div class="field-label" style="margin-bottom: 8px">典型情景一键填充</div>
              <div class="preset-group">
                <button
                  v-for="p in basicMeta.presets"
                  :key="p.key"
                  type="button"
                  class="preset-pill"
                  @click="applyBasicPreset(p)"
                >
                  <strong>{{ p.label }}</strong>
                  <span class="muted">{{ p.summary }}</span>
                </button>
              </div>
            </div>

            <form @submit.prevent="runBasicPredict">
              <div class="form-grid">
                <div class="field">
                  <label class="field-label" for="basic-city">城市 / 区域（可选）</label>
                  <input id="basic-city" v-model="basicForm.city_name" placeholder="例如：长沙 / 重庆" maxlength="64" />
                  <span class="field-hint">1–64 字符</span>
                </div>
                <div v-for="f in basicMeta.fields" :key="f.name" class="field">
                  <label class="field-label" :for="`basic-${f.name}`">
                    {{ f.label }}（{{ f.unit }}）<span v-if="f.required" class="error">*</span>
                  </label>
                  <input
                    :id="`basic-${f.name}`"
                    v-model="basicForm[f.name]"
                    type="number"
                    :step="f.step"
                    :placeholder="`${f.min} ~ ${f.max}`"
                  />
                  <span class="field-hint">{{ f.hint }}（范围 {{ f.min }}–{{ f.max }}）</span>
                </div>
              </div>

              <Transition name="slide-fade">
                <div v-if="basicError" class="alert alert--error" role="alert" style="margin-top: 14px">
                  <span class="alert-icon" aria-hidden="true">!</span>
                  <div>{{ basicError }}</div>
                </div>
              </Transition>

              <div v-if="canWrite" class="form-actions" style="margin-top: 16px">
                <button class="btn btn-primary" type="submit" :disabled="basicBusy">
                  <span v-if="basicBusy" class="spinner"></span>
                  {{ basicBusy ? '计算中…' : '运行在线预测' }}
                </button>
                <button class="btn btn-ghost" type="button" @click="resetBasicForm">清空参数</button>
              </div>
              <div v-else class="alert alert--info" style="margin-top: 14px">
                <span class="alert-icon" aria-hidden="true">i</span>
                <div>查看用户可浏览 3 组典型场景与阈值参数；触发在线预测（写审计日志）需「分析员 / 管理员」权限。</div>
              </div>
            </form>

            <Transition name="rise">
              <div v-if="basicResult" class="basic-result-card">
                <div class="card-head" style="align-items: center; margin-bottom: 12px">
                  <h4 class="card-title">
                    预测输出 · {{ basicResult.city_name ? `${basicResult.city_name} · ` : '' }}{{ basicResult.hazard_name }}
                  </h4>
                  <StatusBadge kind="risk" :value="basicResult.risk_level" />
                </div>
                <div class="summary-grid" style="margin-bottom: 12px">
                  <div class="summary-item">
                    <div class="summary-value num">{{ basicResult.indicator_value }} {{ basicResult.indicator_unit }}</div>
                    <div class="summary-label">{{ basicResult.indicator_name }}</div>
                  </div>
                  <div class="summary-item">
                    <div class="summary-value">
                      {{ basicResult.matched_threshold ? `${basicResult.matched_threshold.label}（≥${basicResult.matched_threshold.value}${basicResult.indicator_unit}）` : '未触发阈值' }}
                    </div>
                    <div class="summary-label">命中阈值档位</div>
                  </div>
                  <div class="summary-item">
                    <div class="summary-value num">
                      {{ basicResult.next_threshold ? `还差 ${basicResult.next_threshold.gap} ${basicResult.next_threshold.unit} 达${basicResult.next_threshold.label}` : '已达最高教学阈值' }}
                    </div>
                    <div class="summary-label">升级距离</div>
                  </div>
                </div>
                <ul v-if="basicResult.auxiliary_notes?.length" class="hazard-list" style="margin-bottom: 10px">
                  <li v-for="note in basicResult.auxiliary_notes" :key="note">{{ note }}</li>
                </ul>
                <p style="margin-bottom: 8px"><strong>教学处置建议：</strong>{{ basicResult.advice }}</p>
                <p class="muted" style="margin: 0">{{ basicResult.boundary_note }}</p>
              </div>
            </Transition>
          </div>
        </div>
      </section>

      <!-- 3. 八类灾种总览卡片网格 -->
      <section v-else aria-label="八类灾种总览">
        <div class="grid grid-3 stagger">
          <div
            v-for="h in hazards"
            :key="h.code"
            class="card card--hover"
            :class="{ 'hazard-card--implemented': h.tier === 'KEY' }"
          >
            <div class="card-head" style="align-items: center; margin-bottom: 8px">
              <h3 class="card-title">{{ h.name }}</h3>
              <span
                class="badge"
                :class="h.tier === 'KEY' ? 'badge--success' : 'badge--info'"
                style="margin-left: auto"
              >
                {{ h.tier === 'KEY' ? '重点闭环' : '基本预测' }}
              </span>
            </div>
            <div class="mono muted" style="margin-bottom: 12px">{{ h.code }}</div>

            <div class="hazard-row">
              <span class="detail-label">判定指标</span>
              <span class="detail-value">{{ h.indicator }}（{{ h.unit }}）</span>
            </div>

            <div class="hazard-row">
              <span class="detail-label">阈值</span>
              <span class="badge-group">
                <span
                  v-for="t in h.thresholds"
                  :key="t.code"
                  class="badge badge--sm"
                  :class="thresholdToneClass(t.level || t.code)"
                >
                  {{ t.label }} {{ t.value }}{{ h.unit }}
                </span>
              </span>
            </div>

            <div class="hazard-row">
              <span class="detail-label">数据源</span>
              <ul class="hazard-list">
                <li v-for="s in h.data_sources" :key="s">{{ s }}</li>
              </ul>
            </div>

            <div class="hazard-row">
              <span class="detail-label">判定方法</span>
              <span class="detail-value">{{ h.judgement }}</span>
            </div>

            <p class="muted hazard-note">{{ h.note }}</p>
            <div style="margin-top: 12px">
              <button class="btn btn-secondary btn-sm" type="button" @click="jumpToHazard(h)">
                {{ h.tier === 'KEY' ? '进入重点研判 →' : '进入在线预测 →' }}
              </button>
            </div>
          </div>
        </div>
      </section>
    </template>

    <div v-if="!loading && hazards.length" class="card hazard-boundary">
      <h3 class="card-title" style="margin-bottom: 8px">交付与科普边界说明</h3>
      <p class="muted" style="margin-bottom: 6px">
        系统严格围绕「4 个重点灾种 + 4 个基本预测灾种」建设：暴雨、台风、雪灾、雷电 4 类重点灾种均已接入可溯源历史案例，支持外部 JSON 只读试算与预警审批、发布、通知、响应、反馈及审计全闭环；干旱、高温、低温、风雹 4 类基本预测灾种提供典型场景一键填充、输入范围校验与在线分级预测。
      </p>
      <p class="muted" style="margin: 0">
        所有 ERA5 再分析指标仅作科研与教学代理标签（非气象站地面实测真值），系统输出的教学风险等级不替代国家气象台官方预警信号。
      </p>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiFetch } from '../api'
import { auth } from '../auth'
import EmptyState from '../components/EmptyState.vue'
import StatusBadge from '../components/StatusBadge.vue'
import TableSkeleton from '../components/TableSkeleton.vue'

const route = useRoute()
const router = useRouter()

const hazards = ref([])
const summary = ref({ total: 8, implemented: 4, key: 4, basic: 4 })
const loading = ref(true)
const error = ref('')

const activeSection = ref('key')
const sectionTabs = [
  { value: 'key', label: '重点灾种研判（4）' },
  { value: 'basic', label: '基本预测台（4）' },
  { value: 'overview', label: '八类总览' }
]

const canWrite = computed(() => auth.hasAnyRole('ANALYST', 'ADMIN'))
const keyHazards = computed(() => hazards.value.filter((h) => h.tier === 'KEY' || h.status === 'IMPLEMENTED'))
const basicHazards = computed(() => hazards.value.filter((h) => h.tier === 'BASIC' || h.status === 'BASIC'))

const activeKeyCode = ref('TYPHOON')
const activeKeySpec = computed(() => keyHazards.value.find((h) => h.code === activeKeyCode.value) || keyHazards.value[0] || null)
const keyCases = ref([])
const keyCasesLoading = ref(false)
const keyActionError = ref('')
const creatingAssessmentKey = ref('')

const keyTrialFile = ref(null)
const keyTrialThreshold = ref('BLUE')
const keyTrialResult = ref(null)
const keyTrialBusy = ref(false)
const keyTrialError = ref('')

const activeBasicCode = ref('HEATWAVE')
const activeBasicSpec = computed(() => basicHazards.value.find((h) => h.code === activeBasicCode.value) || basicHazards.value[0] || null)
const basicMeta = ref(null)
const basicLoading = ref(false)
const basicForm = reactive({ city_name: '' })
const basicBusy = ref(false)
const basicError = ref('')
const basicResult = ref(null)

function thresholdToneClass(level) {
  if (level === 'RED') return 'badge--danger'
  if (level === 'ORANGE' || level === 'STORM') return 'badge--orange'
  if (level === 'YELLOW' || level === 'HEAVY') return 'badge--yellow'
  if (level === 'BLUE' || level === 'MODERATE') return 'badge--blue'
  return 'badge--info'
}

function formatAux(aux) {
  if (!aux || typeof aux !== 'object') return '—'
  const entries = Object.entries(aux).filter(([, v]) => v !== null && v !== undefined && typeof v !== 'object')
  if (aux.models_mm) {
    entries.unshift(['四模式均值源', Object.values(aux.models_mm).join(' / ') + ' mm'])
  }
  return entries.length ? entries.map(([k, v]) => `${k}: ${v}`).join(' · ') : '—'
}

async function loadKeyCases(code) {
  keyCasesLoading.value = true
  keyActionError.value = ''
  keyTrialResult.value = null
  keyTrialError.value = ''
  const spec = keyHazards.value.find((h) => h.code === code)
  if (spec?.thresholds?.length) {
    keyTrialThreshold.value = spec.thresholds[0].code
  }
  try {
    const data = await apiFetch(`/hazards/${code}/cases`)
    keyCases.value = data.cases || []
  } catch (e) {
    keyCases.value = []
    keyActionError.value = e.message
  } finally {
    keyCasesLoading.value = false
  }
}

async function selectKeyHazard(code) {
  activeKeyCode.value = code
  keyTrialFile.value = null
  await loadKeyCases(code)
}

function selectKeyTrialFile(file) {
  keyTrialError.value = ''
  keyTrialResult.value = null
  if (!file) {
    keyTrialFile.value = null
    return
  }
  if (file.size > 256 * 1024) {
    keyTrialFile.value = null
    keyTrialError.value = '文件超过 256 KiB，请拆分批次。'
    return
  }
  keyTrialFile.value = file
}

function downloadKeyTemplate() {
  const code = activeKeyCode.value
  const sampleRows = keyCases.value.slice(0, 2).map((c) => ({
    city: c.city_name,
    valid_date: c.valid_date,
    indicator_value: c.indicator_value,
    auxiliary: { event_note: c.event_note || '样例输入' }
  }))
  const payload = {
    schema_version: 1,
    hazard_type: code,
    rows: sampleRows.length
      ? sampleRows
      : [{ city: '海口', valid_date: '2024-09-06', indicator_value: 25.0, auxiliary: { note: '样例输入' } }]
  }
  if (typeof window === 'undefined' || typeof document === 'undefined') return
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${code.toLowerCase()}_trial_sample.json`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

async function runKeyTrial() {
  if (!keyTrialFile.value || keyTrialBusy.value) return
  keyTrialBusy.value = true
  keyTrialError.value = ''
  keyTrialResult.value = null
  try {
    const body = await keyTrialFile.value.arrayBuffer()
    keyTrialResult.value = await apiFetch(
      `/hazards/${activeKeyCode.value}/trial?threshold_code=${encodeURIComponent(keyTrialThreshold.value)}`,
      { method: 'POST', body }
    )
  } catch (e) {
    keyTrialError.value = e.message
  } finally {
    keyTrialBusy.value = false
  }
}

async function createAssessmentFromCase(c) {
  creatingAssessmentKey.value = c.case_id
  keyActionError.value = ''
  try {
    const created = await apiFetch(`/hazards/${activeKeyCode.value}/assessments`, {
      method: 'POST',
      body: JSON.stringify({
        case_id: c.case_id,
        threshold_code: c.suggested_threshold_code
      })
    })
    router.push({
      path: '/warnings',
      query: { hazard_type: activeKeyCode.value, assessment_id: String(created.id) }
    })
  } catch (e) {
    keyActionError.value = e.message
  } finally {
    creatingAssessmentKey.value = ''
  }
}

async function createAssessmentFromTrialRow(row) {
  const key = `trial-${row.city}-${row.valid_date}`
  creatingAssessmentKey.value = key
  keyActionError.value = ''
  try {
    const created = await apiFetch(`/hazards/${activeKeyCode.value}/assessments`, {
      method: 'POST',
      body: JSON.stringify({
        city_name: row.city,
        valid_date: row.valid_date,
        threshold_code: keyTrialResult.value?.threshold_code || keyTrialThreshold.value,
        indicator_value: row.indicator_value,
        source_mode: 'EXTERNAL_TRIAL',
        auxiliary: row.auxiliary || {}
      })
    })
    router.push({
      path: '/warnings',
      query: { hazard_type: activeKeyCode.value, assessment_id: String(created.id) }
    })
  } catch (e) {
    keyActionError.value = e.message
  } finally {
    creatingAssessmentKey.value = ''
  }
}

function resetBasicForm() {
  for (const k of Object.keys(basicForm)) {
    delete basicForm[k]
  }
  basicForm.city_name = ''
  basicError.value = ''
  basicResult.value = null
}

function applyBasicPreset(preset) {
  resetBasicForm()
  for (const [k, v] of Object.entries(preset.inputs || {})) {
    basicForm[k] = v
  }
}

async function loadBasicMeta(code) {
  basicLoading.value = true
  basicError.value = ''
  basicResult.value = null
  try {
    const data = await apiFetch(`/hazards/${code}/presets`)
    basicMeta.value = data
    if (data.presets?.length >= 2) {
      applyBasicPreset(data.presets[1])
    } else if (data.presets?.length) {
      applyBasicPreset(data.presets[0])
    } else {
      resetBasicForm()
    }
  } catch (e) {
    basicMeta.value = null
    basicError.value = e.message
  } finally {
    basicLoading.value = false
  }
}

async function selectBasicHazard(code) {
  activeBasicCode.value = code
  await loadBasicMeta(code)
}

async function runBasicPredict() {
  if (!basicMeta.value || basicBusy.value) return
  basicError.value = ''
  basicBusy.value = true
  try {
    const payload = {}
    if (basicForm.city_name && String(basicForm.city_name).trim()) {
      payload.city_name = String(basicForm.city_name).trim()
    }
    for (const f of basicMeta.value.fields) {
      const raw = basicForm[f.name]
      if (raw !== '' && raw !== null && raw !== undefined) {
        const num = Number(raw)
        if (!Number.isFinite(num)) {
          throw new Error(`${f.label}：请输入有效数值`)
        }
        payload[f.name] = num
      }
    }
    basicResult.value = await apiFetch(`/hazards/${activeBasicCode.value}/predict`, {
      method: 'POST',
      body: JSON.stringify(payload)
    })
  } catch (e) {
    basicError.value = e.message
  } finally {
    basicBusy.value = false
  }
}

async function jumpToHazard(h) {
  if (h.tier === 'KEY') {
    activeSection.value = 'key'
    await selectKeyHazard(h.code)
  } else {
    activeSection.value = 'basic'
    await selectBasicHazard(h.code)
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await apiFetch('/hazards')
    hazards.value = data.hazards || []
    if (data.summary) summary.value = data.summary
    const qHazard = String(route?.query?.hazard || '').toUpperCase()
    const matchedKey = keyHazards.value.find((h) => h.code === qHazard)
    const matchedBasic = basicHazards.value.find((h) => h.code === qHazard)
    const firstKey = matchedKey || keyHazards.value.find((h) => h.code === 'TYPHOON') || keyHazards.value[0]
    const firstBasic = matchedBasic || basicHazards.value.find((h) => h.code === 'HEATWAVE') || basicHazards.value[0]
    if (matchedBasic) {
      activeSection.value = 'basic'
    } else if (matchedKey) {
      activeSection.value = 'key'
    }
    const tasks = []
    if (firstKey) {
      activeKeyCode.value = firstKey.code
      tasks.push(loadKeyCases(firstKey.code))
    }
    if (firstBasic) {
      activeBasicCode.value = firstBasic.code
      tasks.push(loadBasicMeta(firstBasic.code))
    }
    await Promise.allSettled(tasks)
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.hazard-card--implemented {
  border-color: var(--success-border);
  box-shadow: 0 0 0 1px var(--success-border), var(--shadow-sm);
}

.hazard-spec-panel {
  padding: var(--space-4);
  border-radius: var(--radius-md);
  background: var(--bg-surface-secondary);
  border: 1px solid var(--color-border);
}

.hazard-trial-box {
  margin-top: var(--space-5);
  padding-top: var(--space-4);
  border-top: 1px solid var(--color-border);
}

.trial-links {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin: 0 0 12px;
}

.trial-pill {
  display: inline-flex;
  align-items: center;
  padding: 5px 12px;
  border-radius: var(--radius-pill);
  background: var(--bg-surface-secondary);
  border: 1px solid var(--color-border);
  font-size: 0.78125rem;
  font-weight: 500;
  color: var(--color-primary);
}

.trial-pill:hover {
  background: var(--color-primary-soft);
  border-color: var(--info-border);
}

.trial-controls {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 12px 16px;
}

.trial-file-field {
  flex: 1 1 260px;
}

.preset-group {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.preset-pill {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  padding: 8px 14px;
  border-radius: var(--radius-md);
  background: var(--bg-surface-secondary);
  border: 1px solid var(--color-border);
  text-align: left;
  color: var(--color-text);
  transition: border-color var(--duration-fast) var(--ease-out), background-color var(--duration-fast) var(--ease-out);
}

.preset-pill:hover {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.basic-result-card {
  margin-top: var(--space-5);
  padding: var(--space-4);
  border-radius: var(--radius-md);
  background: var(--bg-surface-secondary);
  border: 1px solid var(--info-border);
}

.hazard-row {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: 10px;
}

.hazard-list {
  margin: 0;
  padding-left: 18px;
  font-size: 0.8125rem;
  color: var(--color-text-secondary);
}

.hazard-list li {
  margin: 2px 0;
}

.hazard-note {
  margin: 12px 0 0;
  padding-top: 10px;
  border-top: 1px solid var(--color-border);
}

.hazard-boundary {
  background: var(--bg-surface-secondary);
}
</style>
