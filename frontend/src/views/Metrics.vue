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

    <section v-if="modelAblation && currentModelAblation" class="card" style="margin-top: 16px" aria-labelledby="m-model-ablation">
      <div class="card-head">
        <div>
          <h3 id="m-model-ablation" class="card-title">模式级消融（4→3 留一法 · 4→2 两两组合）</h3>
          <span class="card-subtitle">
            2026 测试集 n={{ currentModelAblation.test_n }} · 正类 {{ currentModelAblation.test_positives }} · 等权均值
          </span>
        </div>
        <div class="segmented" role="tablist" aria-label="模式级消融阈值切换">
          <button
            v-for="blk in modelAblation.thresholds"
            :key="blk.threshold_mm_24h"
            type="button"
            class="segmented-btn"
            :class="{ 'is-active': selectedModelThreshold === blk.threshold_mm_24h }"
            @click="selectedModelThreshold = blk.threshold_mm_24h"
          >
            {{ Math.round(blk.threshold_mm_24h) }}mm/24h
          </button>
        </div>
      </div>

      <p class="muted" style="margin-top: 0">
        四模式等权 F1 {{ currentModelAblation.full.test.f1.toFixed(4) }}
        <template v-if="currentModelAblation.frozen_reference">
          · 冻结主表 {{ currentModelAblation.frozen_reference.fusion_mean_test_f1.toFixed(4) }}（{{
            signed(currentModelAblation.frozen_reference.f1_drift_points)
          }}）
        </template>
      </p>

      <h4 class="subgrid-title" style="margin-top: 14px">留一法（4→3）</h4>
      <div class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th scope="col">被去掉的模式</th>
              <th scope="col">剩余 3 模式</th>
              <th scope="col">2025 F1</th>
              <th scope="col">2026 F1</th>
              <th scope="col">ΔF1 vs 四模式</th>
              <th scope="col">贡献度（点）</th>
              <th scope="col">判定</th>
              <th scope="col">95% CI</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in currentModelAblation.leave_one_out" :key="row.model">
              <td><strong>{{ row.label }}</strong></td>
              <td>
                {{ row.subset_models.map((m) => modelAblation.model_labels[m] || m).join(' + ') }}
                <span v-if="row.subset_id === bestTripleId" class="tag-pill" style="margin-left: 6px">验证选优</span>
              </td>
              <td class="num">{{ row.val_f1.toFixed(4) }}</td>
              <td class="num cell-accent">{{ row.test_f1.toFixed(4) }}</td>
              <td class="num" :class="row.delta_f1_vs_four > 0 ? 'success' : (row.delta_f1_vs_four < 0 ? 'error' : '')">
                {{ signed(row.delta_f1_vs_four) }}
              </td>
              <td class="num" :class="row.contribution_points > 0 ? 'success' : (row.contribution_points < 0 ? 'error' : '')">
                {{ signed(row.contribution_points) }}
              </td>
              <td>{{ verdictText(row.verdict) }}</td>
              <td class="num">
                <template v-if="row.bootstrap_vs_full && row.bootstrap_vs_full.ci95_low != null">
                  [{{ row.bootstrap_vs_full.ci95_low }}, {{ row.bootstrap_vs_full.ci95_high }}]
                </template>
                <template v-else>—</template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <ChartPanel
        title="留一法贡献度（2026 测试集）"
        subtitle="F1(四模式) − F1(留一) · 正=贡献，负=拖累"
        :option="modelContributionOption"
        :height="250"
        aria-label="留一法模式贡献度条形图"
      />

      <div class="ablation-subgrids">
        <div>
          <h4 class="subgrid-title">4→2 两两组合（等权）</h4>
          <div class="table-wrap">
            <table class="table">
              <thead>
                <tr><th scope="col">两模式组合</th><th scope="col">验证 F1</th><th scope="col">测试 F1</th><th scope="col">ΔF1 vs 四模式</th></tr>
              </thead>
              <tbody>
                <tr v-for="row in pairSubsets" :key="row.id">
                  <td>
                    {{ row.name }}
                    <span v-if="row.id === bestPairId" class="tag-pill" style="margin-left: 6px">验证选优</span>
                  </td>
                  <td class="num">{{ row.val_f1.toFixed(4) }}</td>
                  <td class="num cell-accent">{{ row.test.f1.toFixed(4) }}</td>
                  <td class="num" :class="row.delta_f1_vs_four > 0 ? 'success' : (row.delta_f1_vs_four < 0 ? 'error' : '')">
                    {{ signed(row.delta_f1_vs_four) }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div>
          <h4 class="subgrid-title">分城市主导模式（2026 测试集）</h4>
          <div class="table-wrap">
            <table class="table">
              <thead>
                <tr>
                  <th scope="col">城市</th>
                  <th scope="col">最佳单模式</th>
                  <th scope="col">最差单模式</th>
                  <th scope="col">四模式 F1</th>
                  <th scope="col">最有用模式</th>
                  <th scope="col">最拖累模式</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="s in currentModelAblation.per_site" :key="s.city">
                  <td>{{ s.city }}</td>
                  <td>{{ modelShort(s.best_single_model) }} ({{ s.single_f1[s.best_single_model].toFixed(3) }})</td>
                  <td>{{ modelShort(s.worst_single_model) }} ({{ s.single_f1[s.worst_single_model].toFixed(3) }})</td>
                  <td class="num cell-accent">{{ s.full_f1.toFixed(4) }}</td>
                  <td>{{ modelShort(s.most_valuable_model) }} ({{ signed(s.loo_contribution[s.most_valuable_model]) }})</td>
                  <td :class="s.loo_contribution[s.most_harmful_model] < 0 ? 'error' : ''">
                    {{ modelShort(s.most_harmful_model) }} ({{ signed(s.loo_contribution[s.most_harmful_model]) }})
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <h4 class="subgrid-title" style="margin-top: 14px">分季节留一贡献（2026 测试集）</h4>
          <div class="table-wrap">
            <table class="table">
              <thead>
                <tr>
                  <th scope="col">季节</th>
                  <th scope="col">正类/样本</th>
                  <th v-for="m in modelAblation.models" :key="m" scope="col">{{ modelShort(m) }}</th>
                  <th scope="col">四模式 F1</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="sea in currentModelAblation.per_season" :key="sea.season">
                  <td>{{ sea.season }}</td>
                  <td class="num">{{ sea.positives }}/{{ sea.n }}</td>
                  <td
                    v-for="m in modelAblation.models"
                    :key="m"
                    class="num"
                    :class="sea.loo_contribution[m] > 0 ? 'success' : (sea.loo_contribution[m] < 0 ? 'error' : '')"
                  >
                    {{ signed(sea.loo_contribution[m]) }}
                  </td>
                  <td class="num cell-accent">{{ sea.full_f1.toFixed(4) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>

    <section v-if="latestPred" class="card" style="margin-top: 16px" aria-labelledby="m-latest">
      <div class="card-head">
        <div>
          <h3 id="m-latest" class="card-title">最新数据预测（{{ latestPred.window.start }} 至 {{ latestPred.window.end }}）</h3>
          <span class="card-subtitle">
            参数冻结自 2024/2025 · 预报日 {{ latestPred.latest_day }} · 标签日 {{ latestPred.latest_label_day }}
          </span>
        </div>
        <div class="segmented" role="tablist" aria-label="最新预测阈值切换">
          <button
            v-for="blk in latestPred.thresholds"
            :key="blk.threshold_mm_24h"
            type="button"
            class="segmented-btn"
            :class="{ 'is-active': selectedLatestThreshold === blk.threshold_mm_24h }"
            @click="selectedLatestThreshold = blk.threshold_mm_24h"
          >
            {{ Math.round(blk.threshold_mm_24h) }}mm/24h
          </button>
        </div>
      </div>

      <h4 class="subgrid-title" style="margin-top: 0">
        最新观察窗评估（有标签 {{ latestPred.n_labelled_city_days }} / {{ latestPred.n_total_city_days }} 站日）
      </h4>
      <div class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th scope="col">方案</th>
              <th scope="col">精确率</th>
              <th scope="col">召回率</th>
              <th scope="col">误报率</th>
              <th scope="col">F1</th>
              <th scope="col">AUC</th>
              <th scope="col">TP / FP / FN / TN</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in currentLatest.methods" :key="m.id">
              <td><strong>{{ m.name }}</strong></td>
              <td class="num">{{ fmt4(m.window.precision) }}</td>
              <td class="num">{{ fmt4(m.window.recall) }}</td>
              <td class="num">{{ fmt4(m.window.fpr) }}</td>
              <td class="num cell-accent">{{ fmt4(m.window.f1) }}</td>
              <td class="num">{{ fmt4(m.window.auc) }}</td>
              <td class="num">
                <template v-if="m.window.confusion">
                  {{ m.window.confusion.tp }} / {{ m.window.confusion.fp }} / {{ m.window.confusion.fn }} / {{ m.window.confusion.tn }}
                </template>
                <template v-else>—</template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <h4 class="subgrid-title" style="margin-top: 14px">最新预报日 {{ latestPred.latest_day }}（等权融合，mm）</h4>
      <div class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th scope="col">城市</th>
              <th v-for="m in latestPred.models" :key="m" scope="col">{{ latestPred.model_labels[m] || m }}</th>
              <th scope="col">等权融合</th>
              <th scope="col">技能加权</th>
              <th scope="col">Stacking 概率</th>
              <th scope="col">教学等级</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in currentLatest.latest_day_cities" :key="c.city">
              <td>{{ c.city }}</td>
              <td v-for="m in latestPred.models" :key="m" class="num">{{ c.models[latestPred.model_labels[m] || m] }}</td>
              <td class="num cell-accent">{{ c.fused_mm }}</td>
              <td class="num">{{ c.skill_mm }}</td>
              <td class="num">{{ c.stacking_prob.toFixed(4) }}</td>
              <td>{{ riskText(c.risk_level) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h4 class="subgrid-title" style="margin-top: 14px">最近 {{ latestPred.recent_days.length }} 天逐日预报（mm）</h4>
      <div class="field" style="max-width: 260px">
        <label class="field-label" for="m-latest-city">城市</label>
        <select id="m-latest-city" v-model="selectedLatestCity">
          <option v-for="c in latestCities" :key="c" :value="c">{{ c }}</option>
        </select>
      </div>
      <div class="table-wrap" style="margin-top: 10px">
        <table class="table">
          <thead>
            <tr>
              <th scope="col">日期（UTC）</th>
              <th v-for="m in latestPred.models" :key="m" scope="col">{{ latestPred.model_labels[m] || m }}</th>
              <th scope="col">等权融合</th>
              <th scope="col">教学等级</th>
              <th scope="col">ERA5 代理标签</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="day in recentForCity" :key="day.date">
              <td class="num">{{ day.date }}</td>
              <td v-for="m in latestPred.models" :key="m" class="num">{{ day.row ? day.row.models[latestPred.model_labels[m] || m] : '—' }}</td>
              <td class="num cell-accent">{{ day.row ? day.row.fused_mm : '—' }}</td>
              <td>{{ day.row ? riskText(day.row.risk_level) : '—' }}</td>
              <td class="num">{{ day.row && day.row.label_mm != null ? day.row.label_mm : '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <p class="muted" style="margin: 12px 0 0">
        注：参数冻结自 2024/2025；最新窗口不参与训练、调参或 2026 测试；ERA5 为代理标签，教学等级不代表官方预警。
      </p>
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
    <p v-if="modelAblationError" class="muted" style="margin-top: 12px">模式级消融暂不可用：{{ modelAblationError }}</p>
    <p v-if="latestError" class="muted" style="margin-top: 12px">最新数据预测暂不可用：{{ latestError }}</p>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { apiFetch } from '../api'
import ChartPanel from '../components/ChartPanel.vue'
import { baselineRadar, leaveOneOutBar } from '../charts/options'
import { RISK_LEVEL } from '../ui/labels'

const experiments = ref([])
const version = ref('10mm')
const detail = ref(null)
const ablation = ref(null)
const selectedAblationThreshold = ref(10)
const ablationError = ref('')
const loading = ref(true)
const error = ref('')

const modelAblation = ref(null)
const selectedModelThreshold = ref(10)
const modelAblationError = ref('')

const latestPred = ref(null)
const selectedLatestThreshold = ref(10)
const latestError = ref('')
const selectedLatestCity = ref('武汉')

const radarOption = computed(() =>
  detail.value ? baselineRadar(detail.value.baseline, detail.value.fusion) : null
)

const currentAblation = computed(() => {
  const list = ablation.value?.thresholds
  if (!Array.isArray(list) || !list.length) return null
  return list.find((t) => Number(t.threshold_mm_24h) === Number(selectedAblationThreshold.value)) || list[0]
})

const currentModelAblation = computed(() => {
  const list = modelAblation.value?.thresholds
  if (!Array.isArray(list) || !list.length) return null
  return list.find((t) => Number(t.threshold_mm_24h) === Number(selectedModelThreshold.value)) || list[0]
})

const pairSubsets = computed(() => {
  const cur = currentModelAblation.value
  return cur && Array.isArray(cur.subsets) ? cur.subsets.filter((s) => s.kind === 'pair') : []
})

const bestPairId = computed(() => {
  const by = currentModelAblation.value?.val_selected?.by_size
  if (!Array.isArray(by)) return ''
  const row = by.find((r) => Number(r.size) === 2)
  return row ? row.id : ''
})

const bestTripleId = computed(() => {
  const by = currentModelAblation.value?.val_selected?.by_size
  if (!Array.isArray(by)) return ''
  const row = by.find((r) => Number(r.size) === 3)
  return row ? row.id : ''
})

const modelContributionOption = computed(() => {
  const cur = currentModelAblation.value
  return cur && Array.isArray(cur.leave_one_out) ? leaveOneOutBar(cur.leave_one_out) : null
})

const currentLatest = computed(() => {
  const list = latestPred.value?.thresholds
  if (!Array.isArray(list) || !list.length) return null
  return list.find((t) => Number(t.threshold_mm_24h) === Number(selectedLatestThreshold.value)) || list[0]
})

const latestCities = computed(() => {
  const cur = currentLatest.value
  if (cur && Array.isArray(cur.latest_day_cities) && cur.latest_day_cities.length) {
    return cur.latest_day_cities.map((c) => c.city)
  }
  return []
})

const recentForCity = computed(() => {
  const days = latestPred.value?.recent_days
  if (!Array.isArray(days)) return []
  return days.map((d) => ({
    date: d.date,
    row: Array.isArray(d.cities) ? d.cities.find((c) => c.city === selectedLatestCity.value) || null : null
  }))
})

function signed(v) {
  const n = Number(v)
  if (!Number.isFinite(n)) return '—'
  return (n >= 0 ? '+' : '') + n.toFixed(2)
}

function fmt4(v) {
  if (v == null) return '—'
  const n = Number(v)
  return Number.isFinite(n) ? n.toFixed(4) : '—'
}

function modelShort(m) {
  return modelAblation.value?.model_labels?.[m] || m
}

function verdictText(verdict) {
  if (verdict === 'contributor') return '贡献'
  if (verdict === 'drags') return '拖累'
  return '不显著'
}

function riskText(level) {
  if (!level) return '无等级'
  return RISK_LEVEL[level]?.label || level
}

onMounted(async () => {
  try {
    const [expList, ablationRes, modelAblRes, latestRes] = await Promise.allSettled([
      apiFetch('/metrics/experiments'),
      apiFetch('/metrics/ablation'),
      apiFetch('/metrics/model-ablation'),
      apiFetch('/metrics/latest-predictions')
    ])
    if (expList.status === 'fulfilled') {
      experiments.value = expList.value
      if (experiments.value.length) version.value = experiments.value[0].version
      await loadDetail()
    } else {
      error.value = expList.reason?.message || '实验列表加载失败'
      loading.value = false
    }
    if (ablationRes.status === 'fulfilled' && Array.isArray(ablationRes.value?.thresholds)) {
      ablation.value = ablationRes.value
      selectedAblationThreshold.value = ablation.value.thresholds[0].threshold_mm_24h
    } else {
      ablationError.value = ablationRes.status === 'rejected'
        ? (ablationRes.reason?.message || '消融数据加载失败')
        : '消融数据加载失败'
    }
    if (modelAblRes.status === 'fulfilled' && Array.isArray(modelAblRes.value?.thresholds)) {
      modelAblation.value = modelAblRes.value
      selectedModelThreshold.value = modelAblation.value.thresholds[0].threshold_mm_24h
    } else {
      modelAblationError.value = modelAblRes.status === 'rejected'
        ? (modelAblRes.reason?.message || '模式级消融数据加载失败')
        : '模式级消融数据加载失败'
    }
    if (latestRes.status === 'fulfilled' && Array.isArray(latestRes.value?.thresholds)) {
      latestPred.value = latestRes.value
      selectedLatestThreshold.value = latestPred.value.thresholds[0].threshold_mm_24h
      const cities = latestPred.value.thresholds[0]?.latest_day_cities
      if (Array.isArray(cities) && cities.length) selectedLatestCity.value = cities[0].city
    } else {
      latestError.value = latestRes.status === 'rejected'
        ? (latestRes.reason?.message || '最新预测数据加载失败')
        : '最新预测数据加载失败'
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
