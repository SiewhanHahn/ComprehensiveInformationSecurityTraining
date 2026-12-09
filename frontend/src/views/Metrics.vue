<template>
  <div class="page">
    <div class="page-head">
      <div class="page-heading">
        <h2 class="page-title">指标对比</h2>
        <span class="page-subtitle">基线 ECMWF 与四模式等权融合</span>
      </div>
    </div>

    <section class="card" aria-labelledby="m-source">
      <div class="card-head">
        <h3 id="m-source" class="card-title">数据来源与时间</h3>
        <span class="card-subtitle">九城冻结实验 · 历史归档，非实时预报</span>
      </div>
      <dl class="source-facts">
        <div class="source-fact-item"><dt>研究区间（UTC）</dt><dd class="num">2024-02-01 至 2026-09-30</dd></div>
        <div class="source-fact-item"><dt>按年划分</dt><dd>2024 训练 / 2025 验证 / 2026 测试</dd></div>
        <div class="source-fact-item"><dt>原始获取日期</dt><dd>未记录；实验截止日不是下载日，也不是数据源的最新日期。</dd></div>
        <div class="source-fact-item"><dt>四路预报</dt><dd>Open-Meteo Previous Runs · 提前 24 小时的预报，按 UTC 日累计（mm）。</dd></div>
        <div class="source-fact-item"><dt>事后核验</dt><dd>Open-Meteo 历史归档 / ERA5 再分析。仅作代理标签，不是站点实测，不参与融合。</dd></div>
      </dl>
    </section>

    <div class="card">
      <div class="field" style="max-width: 420px">
        <label class="field-label" for="m-version">实验版本</label>
        <select id="m-version" v-model="version" @change="loadDetail">
          <option v-for="e in experiments" :key="e.version" :value="e.version">
            {{ e.version }} /24h（n={{ e.n }}）
          </option>
        </select>
      </div>
    </div>

    <Transition name="slide-fade">
      <div v-if="error" class="alert alert--error" role="alert" style="margin-bottom: 16px">
        <span class="alert-icon" aria-hidden="true">!</span>
        <div>
          {{ error }}
          <button class="btn btn-ghost btn-sm" type="button" @click="loadDetail">重新加载</button>
        </div>
      </div>
    </Transition>

    <div v-if="loading" class="card">
      <div class="skeleton skeleton-line" style="width: 40%; height: 18px"></div>
      <div class="skeleton skeleton-line" style="width: 70%"></div>
      <div class="skeleton skeleton-line" style="height: 140px; margin-top: 16px"></div>
    </div>

    <div v-else-if="detail" class="card">
      <div class="card-head">
        <h3 class="card-title">{{ detail.version }} /24h</h3>
        <span class="card-subtitle">测试年 {{ detail.test_years.join(', ') }} · 九城合并 n={{ detail.n }} · 正类 {{ detail.positives }}</span>
      </div>
      <p class="muted">{{ detail.label_note }}</p>

      <div class="summary-grid">
        <div class="summary-item">
          <div class="summary-value success">{{ (detail.delta_f1 >= 0 ? '+' : '') + detail.delta_f1 }}</div>
          <div class="summary-label">ΔF1（百分点）</div>
        </div>
        <div class="summary-item">
          <div class="summary-value">[{{ detail.bootstrap_interval[0] }}, {{ detail.bootstrap_interval[1] }}]</div>
          <div class="summary-label">自举 95% 区间</div>
        </div>
        <div class="summary-item">
          <div class="summary-value">{{ detail.p_improve }}</div>
          <div class="summary-label">P(提升)</div>
        </div>
      </div>

      <ChartPanel
        title="指标形态"
        subtitle="基线 ECMWF vs 四模式融合 · 误报抑制 = 1 − 误报率"
        :option="radarOption"
        :height="300"
        aria-label="基线与融合模型指标雷达图"
      />

      <div class="table-wrap" style="margin-top: 16px">
        <table class="table">
          <thead>
            <tr><th scope="col">指标</th><th scope="col">基线 ECMWF</th><th scope="col">四模式融合</th></tr>
          </thead>
          <tbody>
            <tr><td>误报次数</td><td>{{ detail.baseline.fp }}</td><td class="cell-accent">{{ detail.fusion.fp }}</td></tr>
            <tr><td>漏报次数</td><td>{{ detail.baseline.fn }}</td><td class="cell-accent">{{ detail.fusion.fn }}</td></tr>
            <tr><td>精确率</td><td>{{ detail.baseline.precision }}</td><td class="cell-accent">{{ detail.fusion.precision }}</td></tr>
            <tr><td>召回率</td><td>{{ detail.baseline.recall }}</td><td class="cell-accent">{{ detail.fusion.recall }}</td></tr>
            <tr><td>误报率</td><td>{{ detail.baseline.fpr }}</td><td class="cell-accent">{{ detail.fusion.fpr }}</td></tr>
            <tr><td>F1</td><td>{{ detail.baseline.f1 }}</td><td class="cell-accent success">{{ detail.fusion.f1 }}</td></tr>
            <tr><td>AUC</td><td>{{ detail.baseline.auc }}</td><td class="cell-accent">{{ detail.fusion.auc }}</td></tr>
          </tbody>
        </table>
      </div>

      <p v-if="detail.threshold_mm === 10" class="muted" style="margin-top: 12px">10 mm/24h 为中雨阈值。这里比较的是同一批城市日样本的 F1，不是暴雨预测准确率。</p>
      <p v-if="detail.threshold_mm === 25" class="muted" style="margin-top: 12px">
        25mm 为探索性结果：融合召回率下降、精确率上升，不声称所有等级均提升。
      </p>
    </div>

    <section v-if="ablation && currentAblation" class="card" style="margin-top: 16px" aria-labelledby="m-ablation">
      <div class="card-head">
        <div>
          <h3 id="m-ablation" class="card-title">多算法消融对比（4 单模式 vs 5 融合策略）</h3>
          <span class="card-subtitle">{{ ablation.cohort_note }}</span>
        </div>
        <div class="segmented" role="tablist" aria-label="消融阈值切换">
          <button
            v-for="blk in ablation.thresholds"
            :key="blk.threshold_mm_24h"
            type="button"
            class="segmented-btn"
            :class="{ 'is-active': selectedAblationThreshold === blk.threshold_mm_24h }"
            @click="selectedAblationThreshold = blk.threshold_mm_24h"
          >
            {{ Math.round(blk.threshold_mm_24h) }}mm/24h
          </button>
        </div>
      </div>

      <p class="muted">
        {{ currentAblation.label }} · 训练 {{ currentAblation.train_n }}（正类 {{ currentAblation.train_positives }}） /
        验证 {{ currentAblation.val_n }}（正类 {{ currentAblation.val_positives }}） /
        测试 {{ currentAblation.test_n }}（正类 {{ currentAblation.test_positives }}）
      </p>

      <div class="table-wrap" style="margin-top: 12px">
        <table class="table">
          <thead>
            <tr>
              <th scope="col">方案</th>
              <th scope="col">类别</th>
              <th scope="col">2025 验证 F1</th>
              <th scope="col">2026 测试 F1</th>
              <th scope="col">精确率</th>
              <th scope="col">召回率</th>
              <th scope="col">误报率</th>
              <th scope="col">AUC</th>
              <th scope="col">PR-AUC</th>
              <th scope="col">ΔF1（vs 基线）</th>
              <th scope="col">95% 自举区间</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in currentAblation.methods" :key="m.id">
              <td>
                <strong>{{ m.name }}</strong>
                <span v-if="m.id === currentAblation.val_selected_best_fusion" class="tag-pill" style="margin-left: 6px">验证选优</span>
              </td>
              <td>{{ m.category === 'single' ? '单模式' : '多模式融合' }}</td>
              <td class="num">{{ m.val_f1.toFixed(4) }}</td>
              <td class="num cell-accent">{{ m.test.f1.toFixed(4) }}</td>
              <td class="num">{{ m.test.precision.toFixed(4) }}</td>
              <td class="num">{{ m.test.recall.toFixed(4) }}</td>
              <td class="num">{{ m.test.fpr.toFixed(4) }}</td>
              <td class="num">{{ m.test.auc.toFixed(4) }}</td>
              <td class="num">{{ m.test.pr_auc.toFixed(4) }}</td>
              <td class="num" :class="m.delta_f1_vs_baseline > 0 ? 'success' : ''">
                {{ m.id === ablation.baseline_protocol ? '基线 (0.00)' : ((m.delta_f1_vs_baseline >= 0 ? '+' : '') + m.delta_f1_vs_baseline.toFixed(2)) }}
              </td>
              <td class="num">
                <template v-if="m.bootstrap_vs_baseline && m.bootstrap_vs_baseline.ci95_low != null">
                  [{{ m.bootstrap_vs_baseline.ci95_low }}, {{ m.bootstrap_vs_baseline.ci95_high }}]
                </template>
                <template v-else>—</template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <p v-if="currentAblation.threshold_mm_24h >= 50" class="muted" style="margin-top: 10px">
        50mm/24h 为暴雨级探索阈值，2026 测试集正类仅 {{ currentAblation.test_positives }} 例，自举置信区间均跨 0，结论仅作统计趋势参考。
      </p>

      <div class="ablation-subgrids">
        <div>
          <h4 class="subgrid-title">九城市分站 F1（2026 测试集）</h4>
          <div class="table-wrap">
            <table class="table">
              <thead>
                <tr><th scope="col">城市</th><th scope="col">正类/总日</th><th scope="col">基线 F1</th><th scope="col">等权融合 F1</th><th scope="col">ΔF1</th></tr>
              </thead>
              <tbody>
                <tr v-for="s in currentAblation.per_site" :key="s.city">
                  <td>{{ s.city }}</td>
                  <td class="num">{{ s.positives }}/{{ s.n }}</td>
                  <td class="num">{{ s.baseline_f1.toFixed(4) }}</td>
                  <td class="num cell-accent">{{ s.fusion_mean_f1.toFixed(4) }}</td>
                  <td class="num" :class="s.delta_f1_points > 0 ? 'success' : ''">
                    {{ (s.delta_f1_points >= 0 ? '+' : '') + s.delta_f1_points.toFixed(2) }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div>
          <h4 class="subgrid-title">分季节 F1 分布（2026 测试集）</h4>
          <div class="table-wrap">
            <table class="table">
              <thead>
                <tr><th scope="col">季节</th><th scope="col">正类/样本</th><th scope="col">基线 F1</th><th scope="col">等权融合 F1</th><th scope="col">ΔF1</th></tr>
              </thead>
              <tbody>
                <tr v-for="sea in currentAblation.seasonal" :key="sea.season">
                  <td>{{ sea.season }}</td>
                  <td class="num">{{ sea.positives }}/{{ sea.n }}</td>
                  <td class="num">{{ sea.baseline_f1.toFixed(4) }}</td>
                  <td class="num cell-accent">{{ sea.fusion_mean_f1.toFixed(4) }}</td>
                  <td class="num" :class="sea.delta_f1_points > 0 ? 'success' : ''">
                    {{ (sea.delta_f1_points >= 0 ? '+' : '') + sea.delta_f1_points.toFixed(2) }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>

    <section v-if="ablation && ablation.negative_results?.length" class="card" style="margin-top: 16px" aria-labelledby="m-neg">
      <div class="card-head">
        <h3 id="m-neg" class="card-title">已验证负结果对照（防泄漏与方法边界）</h3>
        <span class="card-subtitle">先假设、再被数据证伪的实验记录</span>
      </div>
      <div class="source-facts">
        <div v-for="neg in ablation.negative_results" :key="neg.id" class="source-fact-item">
          <dt>{{ neg.title }}</dt>
          <dd>
            <p style="margin: 0 0 6px">{{ neg.finding }}</p>
            <p class="muted" style="margin: 0 0 6px"><strong>实测证据：</strong>{{ neg.metric_evidence }}</p>
            <p style="margin: 0"><strong>方法结论：</strong>{{ neg.takeaway }}</p>
          </dd>
        </div>
      </div>
    </section>

    <p v-else-if="ablationError" class="muted" style="margin-top: 12px">消融对比暂不可用：{{ ablationError }}</p>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { apiFetch } from '../api'
import ChartPanel from '../components/ChartPanel.vue'
import { baselineRadar } from '../charts/options'

const experiments = ref([])
const version = ref('10mm')
const detail = ref(null)
const ablation = ref(null)
const selectedAblationThreshold = ref(10)
const ablationError = ref('')
const loading = ref(true)
const error = ref('')

const radarOption = computed(() =>
  detail.value ? baselineRadar(detail.value.baseline, detail.value.fusion) : null
)

const currentAblation = computed(() => {
  const list = ablation.value?.thresholds
  if (!Array.isArray(list) || !list.length) return null
  return list.find((t) => Number(t.threshold_mm_24h) === Number(selectedAblationThreshold.value)) || list[0]
})

onMounted(async () => {
  try {
    const [expList, ablationRes] = await Promise.allSettled([
      apiFetch('/metrics/experiments'),
      apiFetch('/metrics/ablation')
    ])
    if (expList.status === 'fulfilled') {
      experiments.value = expList.value
      if (experiments.value.length) version.value = experiments.value[0].version
      await loadDetail()
    } else {
      error.value = expList.reason?.message || '实验列表加载失败'
      loading.value = false
    }
    if (ablationRes.status === 'fulfilled') {
      ablation.value = ablationRes.value
      if (ablation.value?.thresholds?.length) {
        selectedAblationThreshold.value = ablation.value.thresholds[0].threshold_mm_24h
      }
    } else {
      ablationError.value = ablationRes.reason?.message || '消融数据加载失败'
    }
  } catch (e) {
    error.value = e.message
    loading.value = false
  }
})

async function loadDetail() {
  loading.value = true
  error.value = ''
  try {
    detail.value = await apiFetch(`/metrics/experiments/${version.value}`)
  } catch (e) {
    detail.value = null
    error.value = e.message
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.source-facts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 230px), 1fr));
  gap: 12px;
  margin: 4px 0 0;
}

.source-fact-item {
  padding: 12px 14px;
  border-radius: var(--radius-md);
  background: var(--bg-surface-secondary);
  border: 1px solid var(--color-border);
}

.source-facts dt {
  font-size: 0.75rem;
  font-weight: 500;
  color: var(--color-text-muted);
}

.source-facts dd {
  margin: 4px 0 0;
  font-size: 0.84375rem;
  color: var(--color-text);
  line-height: 1.5;
}

.segmented {
  display: inline-flex;
  gap: 4px;
  padding: 3px;
  border-radius: var(--radius-md);
  background: var(--bg-surface-secondary);
  border: 1px solid var(--color-border);
}

.segmented-btn {
  border: 0;
  background: transparent;
  color: var(--color-text-muted);
  font-size: 0.8125rem;
  font-weight: 500;
  padding: 5px 12px;
  border-radius: calc(var(--radius-md) - 3px);
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease;
}

.segmented-btn.is-active {
  background: var(--bg-surface);
  color: var(--color-text);
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08);
}

.tag-pill {
  display: inline-block;
  font-size: 0.6875rem;
  font-weight: 600;
  padding: 1px 7px;
  border-radius: 999px;
  background: color-mix(in srgb, var(--color-primary, #007aff) 14%, transparent);
  color: var(--color-primary, #007aff);
  vertical-align: middle;
}

.ablation-subgrids {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 360px), 1fr));
  gap: 16px;
  margin-top: 18px;
}

.subgrid-title {
  margin: 0 0 8px;
  font-size: 0.9375rem;
  font-weight: 600;
  color: var(--color-text);
}
</style>
