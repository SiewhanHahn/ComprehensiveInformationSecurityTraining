<!--
  Copyright (c) 2026 谢文瀚(Wenhan Xie)、周嘉诣(Yijia Chou). All Rights Reserved.
  版权所有，保留所有权利。仅限课程考核评阅，详见 LICENSE / Course evaluation only; see LICENSE.
-->
<template>
  <div class="page">
    <div class="page-head">
      <div class="page-heading">
        <h2 class="page-title">实时预报中心</h2>
        <span class="page-subtitle">
          任意城市实时采集 · 可配置周期与融合策略 · 批次入库与实况动态回验闭环
        </span>
      </div>
      <div class="page-actions" style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap">
        <span v-if="forecast" class="badge" :class="sourceBadgeClass">
          {{ sourceText }}
        </span>
        <span v-if="forecast?.fetched_at" class="muted" style="font-size: 0.8125rem">
          更新于 {{ formatTime(forecast.fetched_at) }}
        </span>
        <button
          class="btn btn-sm"
          :class="drillMode ? 'btn-primary' : 'btn-secondary'"
          type="button"
          :aria-pressed="drillMode"
          @click="drillMode = !drillMode"
        >
          {{ drillMode ? '教学闭环演练：已开启' : '开启教学闭环演练' }}
        </button>
        <button
          class="btn btn-secondary btn-sm"
          type="button"
          :disabled="loading"
          @click="refreshAll"
        >
          {{ loading ? '拉取中…' : '强制刷新实况' }}
        </button>
      </div>
    </div>

    <div class="card" style="margin-bottom: 16px">
      <div class="card-head" style="align-items: center; margin-bottom: 8px">
        <h3 class="card-title" style="font-size: 0.95rem">动态预测闭环进度</h3>
        <span class="card-subtitle">
          {{ activeRun ? `当前批次 ${activeRun.public_id} · ${activeRun.status === 'VERIFIED' ? '已完成实况回验' : '已入库待回验'}` : '点击「立即执行实时预测」发起一次可审计的实时预测闭环' }}
        </span>
      </div>
      <ClosedLoopStepper :stages="closedLoopStages" compact />
    </div>

    <div class="card" style="margin-bottom: 16px">
      <div class="card-head" style="align-items: center; margin-bottom: 10px">
        <div>
          <h3 class="card-title" style="font-size: 0.95rem">动态实时预测控制台</h3>
          <span class="card-subtitle">支持内置十城（南京重点置顶）或检索全球任意城市 / 自定义经纬度，实时调用 Open-Meteo 四模式推理并落库留痕</span>
        </div>
        <span v-if="forecast" class="card-subtitle mono">
          {{ forecast.city_name }}（{{ forecast.lat }}°N, {{ forecast.lon }}°E）
        </span>
      </div>

      <div class="city-pills" role="tablist" aria-label="选择内置监测城市" style="margin-bottom: 12px">
        <button
          v-for="c in cityOptions"
          :key="c.code"
          type="button"
          class="city-pill"
          :class="{ 'is-active': form.cityCode === c.code, 'is-featured': c.code === 'NANJING' }"
          role="tab"
          :aria-selected="form.cityCode === c.code"
          @click="selectCity(c.code)"
        >
          <span>{{ c.name }}</span>
          <span v-if="c.code === 'NANJING'" class="featured-tag">重点属地</span>
        </button>
      </div>

      <div class="console-search">
        <input
          v-model="geocodeQuery"
          type="text"
          class="input console-search-input"
          placeholder="检索任意城市（如：哈尔滨、乌鲁木齐、东京、伦敦…）"
          aria-label="检索任意城市"
          @keyup.enter="searchGeocode"
        />
        <button
          class="btn btn-secondary btn-sm"
          type="button"
          :disabled="geocodeLoading || !geocodeQuery.trim()"
          @click="searchGeocode"
        >
          {{ geocodeLoading ? '检索中…' : '检索任意城市' }}
        </button>
        <span v-if="geocodeHint" class="muted" style="font-size: 0.78rem">{{ geocodeHint }}</span>
      </div>

      <div v-if="geocodeResults.length" class="geocode-candidates" aria-label="城市检索候选结果">
        <button
          v-for="item in geocodeResults"
          :key="`${item.city_code}-${item.lat}-${item.lon}`"
          type="button"
          class="candidate-pill"
          @click="applyGeocodeCandidate(item)"
        >
          <strong>{{ item.city_name }}</strong>
          <span v-if="item.admin1 || item.country" class="muted">
            · {{ [item.admin1, item.country].filter(Boolean).join(' ') }}
          </span>
          <span class="mono muted">({{ item.lat }}, {{ item.lon }})</span>
          <span v-if="item.source === 'LOCAL_FALLBACK'" class="badge badge--sm badge--warning">离线词库</span>
        </button>
      </div>

      <div class="console-grid">
        <label class="console-field">
          <span class="console-label">目标地点名称</span>
          <input v-model="form.cityName" type="text" class="input" maxlength="64" placeholder="例如：南京 / 哈尔滨" @input="onManualLocationInput" />
        </label>
        <label class="console-field">
          <span class="console-label">纬度 (°N, -90~90)</span>
          <input v-model.number="form.lat" type="number" step="0.0001" min="-90" max="90" class="input num" @input="onManualLocationInput" />
        </label>
        <label class="console-field">
          <span class="console-label">经度 (°E, -180~180)</span>
          <input v-model.number="form.lon" type="number" step="0.0001" min="-180" max="180" class="input num" @input="onManualLocationInput" />
        </label>
        <label class="console-field">
          <span class="console-label">预测周期</span>
          <select v-model.number="form.days" class="input">
            <option :value="1">未来 1 天</option>
            <option :value="3">未来 3 天</option>
            <option :value="5">未来 5 天</option>
            <option :value="7">未来 7 天</option>
          </select>
        </label>
        <label class="console-field">
          <span class="console-label">融合策略</span>
          <select v-model="form.fusionStrategy" class="input">
            <option value="equal_mean">四模式等权融合</option>
            <option value="skill_weighted">2024 技能加权融合</option>
            <option value="custom_weights">自定义模式权重</option>
          </select>
        </label>
        <div class="console-submit">
          <button
            class="btn btn-primary"
            type="button"
            :disabled="running"
            @click="runDynamicPrediction"
          >
            {{ running ? '实时采集推理中…' : '立即执行实时预测' }}
          </button>
        </div>
      </div>

      <div v-if="form.fusionStrategy === 'custom_weights'" class="weights-panel">
        <div class="weights-title">自定义四模式权重（提交后后端自动归一化）</div>
        <div class="weights-grid">
          <label v-for="m in MODEL_LIST" :key="m.key" class="console-field">
            <span class="console-label">{{ m.label }}（归一化 {{ normalizedWeightPct(m.key) }}%）</span>
            <input
              v-model.number="form.weights[m.key]"
              type="number"
              min="0"
              step="0.05"
              class="input num"
            />
          </label>
        </div>
      </div>
    </div>

    <div v-if="forecast || activeRun" class="card provenance-card" style="margin-bottom: 16px">
      <div class="provenance-strip">
        <div class="provenance-items">
          <span class="prov-item">
            <span class="prov-key">批次号</span>
            <strong class="mono">{{ activeRun?.public_id || '实时预览（未入库）' }}</strong>
          </span>
          <span class="prov-item">
            <span class="prov-key">实时耗时</span>
            <strong class="mono">{{ latencyText }}</strong>
          </span>
          <span class="prov-item">
            <span class="prov-key">采样点数</span>
            <strong class="mono">{{ hourlyPointsText }}</strong>
          </span>
          <span class="prov-item">
            <span class="prov-key">融合策略</span>
            <strong>{{ activeFusionLabel }}</strong>
          </span>
          <span class="prov-item">
            <span class="prov-key">SHA-256 摘要</span>
            <strong class="mono" :title="fullSha256">{{ shortSha256 }}</strong>
          </span>
        </div>
        <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
          <button
            v-if="activeRun"
            class="btn btn-secondary btn-sm"
            type="button"
            :disabled="verifyingId === activeRun.public_id"
            @click="verifyRun(activeRun.public_id)"
          >
            {{ verifyingId === activeRun.public_id ? '回验拉取中…' : '实况动态回验' }}
          </button>
          <span v-else class="muted" style="font-size: 0.78rem">执行「立即执行实时预测」后可入库并动态回验</span>
        </div>
      </div>

      <details class="prov-details">
        <summary>展开实时采集溯源详情（请求 URL / 完整 SHA-256 / 权重 / 回验明细）</summary>
        <div class="prov-details-body">
          <div class="prov-row">
            <span class="prov-key">请求地址：</span>
            <code class="prov-code">{{ activeProvenance?.request_url || activeProvenance?.endpoint || '—' }}</code>
          </div>
          <div class="prov-row">
            <span class="prov-key">完整 SHA-256：</span>
            <code class="prov-code">{{ fullSha256 || '—' }}</code>
          </div>
          <div class="prov-row">
            <span class="prov-key">当前归一化权重：</span>
            <code class="prov-code">{{ activeWeightsText }}</code>
          </div>
          <template v-if="activeRun?.verification">
            <div class="prov-row" style="margin-top: 8px">
              <span class="prov-key">实况回验遥测：</span>
              <span class="mono" style="font-size: 0.8rem">
                来源 {{ activeRun.verification.verify_source }} ·
                回验于 {{ formatTime(activeRun.verification.verified_at) }} ·
                耗时 {{ activeRun.verification.verify_latency_ms != null ? `${activeRun.verification.verify_latency_ms} ms` : '—' }} ·
                SHA-256 {{ String(activeRun.verification.verify_sha256 || '').slice(0, 16) }}…
              </span>
            </div>
            <div v-if="activeRun.verification.days?.length" class="table-wrap" style="margin-top: 8px">
              <table class="table">
                <thead>
                  <tr>
                    <th scope="col">回验日期</th>
                    <th scope="col">批次预测值</th>
                    <th scope="col">ECMWF 基线</th>
                    <th scope="col">最新实况</th>
                    <th scope="col">融合误差</th>
                    <th scope="col">10mm 命中</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="vd in activeRun.verification.days" :key="vd.date">
                    <td class="mono">{{ vd.date }}</td>
                    <td class="num cell-accent">{{ fmt(vd.predicted_mm) }} mm</td>
                    <td class="num">{{ fmt(vd.ecmwf_mm) }} mm</td>
                    <td class="num">{{ fmt(vd.observed_mm) }} mm</td>
                    <td class="num">{{ fmt(vd.abs_error_mm) }} mm</td>
                    <td>
                      <span v-if="vd.hit_10mm != null" class="badge badge--sm" :class="vd.hit_10mm ? 'badge--success' : 'badge--warning'">
                        {{ vd.hit_10mm ? '命中' : '偏差' }}
                      </span>
                      <span v-else class="muted">—</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </template>
        </div>
      </details>
    </div>

    <Transition name="slide-fade">
      <div v-if="statusMessage" class="alert alert--success" role="status" style="margin-bottom: 16px">
        <span class="alert-icon" aria-hidden="true">✓</span>
        <div>{{ statusMessage }}</div>
      </div>
    </Transition>

    <Transition name="slide-fade">
      <div v-if="drillMode" class="alert alert--info" role="status" style="margin-bottom: 16px">
        <span class="alert-icon" aria-hidden="true">i</span>
        <div>
          已开启「教学闭环演练」模式：下方 Open-Meteo 实时基线数值<strong>保持原样不篡改</strong>；对当前实况平稳未达阈值的重点灾种，可按演练预设值生成带 <code>LIVE_DRILL</code> 溯源的预警草稿，用于现场演示「实时预报 → 研判 → 创建 → 复核 → 发布 → 任务 → 审计」完整闭环。
        </div>
      </div>
    </Transition>

    <Transition name="slide-fade">
      <div v-if="forecast?.fallback_reason" class="alert alert--warning" role="status" style="margin-bottom: 16px">
        <span class="alert-icon" aria-hidden="true">!</span>
        <div>{{ forecast.fallback_reason }}</div>
      </div>
    </Transition>

    <Transition name="slide-fade">
      <div v-if="error" class="alert alert--error" role="alert" style="margin-bottom: 16px">
        <span class="alert-icon" aria-hidden="true">!</span>
        <div>{{ error }}</div>
      </div>
    </Transition>

    <Transition name="slide-fade">
      <div v-if="actionError" class="alert alert--error" role="alert" style="margin-bottom: 16px">
        <span class="alert-icon" aria-hidden="true">!</span>
        <div>{{ actionError }}</div>
      </div>
    </Transition>

    <section class="card" style="margin-bottom: 16px" aria-labelledby="live-runs-title">
      <div class="card-head">
        <div>
          <h3 id="live-runs-title" class="card-title">实时预测闭环台账（MySQL 持久化）</h3>
          <span class="card-subtitle">每次点击「立即执行实时预测」均写入数据库并记录审计日志，支持随时加载回看与重新拉取最新实况回验</span>
        </div>
        <button class="btn btn-secondary btn-sm" type="button" :disabled="runsLoading" @click="loadRuns">
          {{ runsLoading ? '刷新中…' : '刷新台账' }}
        </button>
      </div>
      <TableSkeleton v-if="runsLoading && !predictionRuns.length" :rows="3" :cols="7" />
      <EmptyState
        v-else-if="!predictionRuns.length"
        compact
        title="暂无持久化预测批次"
        description="在上方控制台选择城市、周期与融合策略，点击「立即执行实时预测」即可生成首条可追溯预测批次。"
      />
      <div v-else class="table-wrap runs-table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th scope="col">批次号</th>
              <th scope="col">地点与坐标</th>
              <th scope="col">周期 / 融合策略</th>
              <th scope="col">耗时 / SHA-256</th>
              <th scope="col">状态</th>
              <th scope="col">回验 MAE</th>
              <th scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="run in predictionRuns"
              :key="run.public_id"
              :class="{ 'is-selected': activeRun?.public_id === run.public_id }"
            >
              <td class="mono">
                <strong>{{ run.public_id }}</strong>
                <div class="muted" style="font-size: 0.72rem">{{ formatDateTime(run.created_at) }}</div>
              </td>
              <td>
                <strong>{{ run.city_name }}</strong>
                <div class="muted mono" style="font-size: 0.72rem">{{ Number(run.lat).toFixed(2) }}°N, {{ Number(run.lon).toFixed(2) }}°E</div>
              </td>
              <td>
                <span>未来 {{ run.forecast_days }} 天</span>
                <div class="muted" style="font-size: 0.75rem">{{ strategyLabel(run.fusion_strategy) }}</div>
              </td>
              <td class="mono" style="font-size: 0.78rem">
                <div>{{ run.fetch_latency_ms != null ? `${run.fetch_latency_ms} ms` : '—' }}</div>
                <div class="muted" :title="run.payload_sha256">{{ String(run.payload_sha256 || '').slice(0, 12) }}…</div>
              </td>
              <td>
                <span class="badge badge--sm" :class="run.status === 'VERIFIED' ? 'badge--success' : 'badge--info'">
                  {{ run.status === 'VERIFIED' ? '已实况回验' : '已预测入库' }}
                </span>
              </td>
              <td class="num">
                <template v-if="run.verification?.fusion_mae_mm != null">
                  {{ fmt(run.verification.fusion_mae_mm) }} mm
                  <div class="muted" style="font-size: 0.72rem">{{ run.verification.n_days }} 日命中率 {{ run.verification.hit_rate_10mm != null ? `${Math.round(run.verification.hit_rate_10mm * 100)}%` : '—' }}</div>
                </template>
                <span v-else class="muted">待回验</span>
              </td>
              <td>
                <div style="display: flex; gap: 6px; flex-wrap: wrap">
                  <button class="btn btn-ghost btn-sm" type="button" @click="loadRunDetail(run.public_id)">
                    加载查看
                  </button>
                  <button
                    class="btn btn-secondary btn-sm"
                    type="button"
                    :disabled="verifyingId === run.public_id"
                    @click="verifyRun(run.public_id)"
                  >
                    {{ verifyingId === run.public_id ? '回验中…' : '实况回验' }}
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <div class="stat-grid stat-grid--4 stagger" style="margin-bottom: 16px">
      <div class="stat-card">
        <span class="stat-icon stat-icon--blue" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path d="M12 3.5c2.9 3.9 5.5 6.9 5.5 10.2a5.5 5.5 0 1 1-11 0c0-3.3 2.6-6.3 5.5-10.2Z" stroke="currentColor" stroke-width="1.6" />
          </svg>
        </span>
        <div>
          <div class="stat-value num">{{ tomorrowPrecip }}</div>
          <div class="stat-label">{{ forecast?.city_name || '南京' }}未来 24h {{ activeFusionShortLabel }}</div>
        </div>
      </div>
      <div class="stat-card">
        <span class="stat-icon stat-icon--green" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path d="M4 19V5M4 19h16M7 14l4-4 3 3 5-6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </span>
        <div>
          <div class="stat-value num">{{ maeText }}</div>
          <div class="stat-label">{{ activeRun?.verification ? '动态回验 MAE（vs ECMWF）' : '近 2 日实况 MAE（vs ECMWF）' }}</div>
        </div>
      </div>
      <div class="stat-card">
        <span class="stat-icon stat-icon--orange" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path d="M12 3 2.8 19h18.4L12 3ZM12 9v5M12 17h.01" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" />
          </svg>
        </span>
        <div>
          <div class="stat-value">{{ highestHazardText }}</div>
          <div class="stat-label">未来 {{ activeHorizonDays }} 天最高灾种风险</div>
        </div>
      </div>
      <div class="stat-card">
        <span class="stat-icon stat-icon--yellow" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path d="M9 12l2 2 4-4M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" />
          </svg>
        </span>
        <div>
          <div class="stat-value num">{{ actionableCount }}</div>
          <div class="stat-label">{{ drillMode ? '可发起预警（含演练）' : '可一键转预警重点灾种' }}</div>
        </div>
      </div>
    </div>

    <div ref="metricSectionRef" class="card" style="margin-bottom: 14px">
      <div class="card-head" style="align-items: center; margin-bottom: 8px">
        <h3 class="card-title" style="font-size: 0.95rem">多灾种逐日要素切换</h3>
        <span class="card-subtitle">同步切换下方四模式曲线与未来 {{ activeHorizonDays }} 天逐日明细</span>
      </div>
      <div class="segmented" role="tablist" aria-label="多灾种逐日指标切换" style="flex-wrap: wrap">
        <button
          v-for="tab in METRIC_TABS"
          :key="tab.key"
          type="button"
          class="segmented-item"
          :class="{ 'is-active': activeMetricTab === tab.key }"
          role="tab"
          :aria-selected="activeMetricTab === tab.key"
          @click="activeMetricTab = tab.key"
        >
          {{ tab.label }}
        </button>
      </div>
    </div>

    <div class="chart-grid" style="margin-bottom: 16px">
      <ChartPanel
        :title="`${forecast?.city_name || '南京'}${activeTab.chartTitle}`"
        :subtitle="activeTab.chartSubtitle"
        :option="hazardChartOption"
        :height="340"
        empty-text="正在加载实时预报曲线…"
        :aria-label="`${forecast?.city_name || '南京'}${activeTab.chartTitle}`"
      />

      <div class="card" style="margin-bottom: 0">
        <div class="card-head">
          <h3 class="card-title">近 2 日预报 vs 实况对比</h3>
          <span class="card-subtitle">实时验证闭环 · 10mm 命中判定</span>
        </div>
        <TableSkeleton v-if="loading && !forecast" :rows="2" :cols="6" />
        <EmptyState v-else-if="!forecast?.past_comparison?.length" compact title="暂无近 2 日对比数据" description="请稍后刷新重试。" />
        <div v-else class="table-wrap">
          <table class="table">
            <thead>
              <tr>
                <th scope="col">日期</th>
                <th scope="col">{{ activeFusionShortLabel }}</th>
                <th scope="col">技能加权</th>
                <th scope="col">实况参考</th>
                <th scope="col">绝对误差</th>
                <th scope="col">10mm 命中</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in forecast.past_comparison" :key="row.date">
                <td class="mono">{{ row.date }}</td>
                <td class="num cell-accent">{{ fmt(row.fused_active_mm ?? row.fused_mean_mm) }} mm</td>
                <td class="num">{{ fmt(row.fused_skill_mm) }} mm</td>
                <td class="num">{{ fmt(row.observed_mm) }} mm</td>
                <td class="num">{{ fmt(row.abs_error_mm) }} mm</td>
                <td>
                  <span
                    v-if="row.hit_10mm != null"
                    class="badge badge--sm"
                    :class="row.hit_10mm ? 'badge--success' : 'badge--warning'"
                  >
                    {{ row.hit_10mm ? '命中' : '偏差' }}
                  </span>
                  <span v-else class="muted">—</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="forecast?.future_days?.length" style="margin-top: 14px">
          <h4 class="subgrid-title">未来逐日四模式明细（{{ forecast.city_name }} · {{ activeTab.label }}）</h4>
          <div class="table-wrap">
            <table class="table">
              <thead>
                <tr>
                  <th scope="col">预报日</th>
                  <th scope="col">ECMWF</th>
                  <th scope="col">GFS</th>
                  <th scope="col">ICON</th>
                  <th scope="col">GEM</th>
                  <th scope="col">{{ activeMetricTab === 'precip' ? activeFusionShortLabel : activeTab.summaryHeader }}</th>
                  <th scope="col">等级</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="d in forecast.future_days" :key="d.date">
                  <td class="mono">{{ d.date }}</td>
                  <td class="num">{{ fmtVar(modelValue(d, 'ecmwf_ifs025')) }}</td>
                  <td class="num">{{ fmtVar(modelValue(d, 'gfs_global')) }}</td>
                  <td class="num">{{ fmtVar(modelValue(d, 'icon_global')) }}</td>
                  <td class="num">{{ fmtVar(modelValue(d, 'gem_global')) }}</td>
                  <td class="num cell-accent">{{ daySummaryText(d) }}</td>
                  <td>
                    <StatusBadge v-if="activeMetricTab === 'precip'" kind="risk" :value="d.risk_level" size="sm" />
                    <span v-else class="muted" style="font-size: 0.78rem">{{ activeTab.unit }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>

    <section class="card" style="margin-bottom: 16px" aria-labelledby="live-hazards-title">
      <div class="card-head">
        <div>
          <h3 id="live-hazards-title" class="card-title">全 8 灾种未来 {{ activeHorizonDays }} 天实时风险研判（{{ forecast?.city_name || '南京' }}）</h3>
          <span class="card-subtitle">同一套 Open-Meteo 四模式实时多要素预报驱动 · 2024 技能权重仅作用于暴雨降水，其余灾种按物理特性采用等权均值或保守包络极值 · 4 类重点灾种支持达标一键转入正式预警闭环</span>
        </div>
      </div>

      <div v-if="loading && !forecast" class="grid grid-4">
        <div v-for="i in 8" :key="i" class="skeleton skeleton-line" style="height: 118px"></div>
      </div>
      <div v-else class="hazard-wall">
        <div
          v-for="h in forecast?.hazards_summary || []"
          :key="h.code"
          class="hazard-tile"
          :class="{ 'is-alert': !!h.risk_level, 'is-key': h.tier === 'KEY', 'is-drill': drillMode && h.tier === 'KEY' && !h.can_create_warning }"
        >
          <div class="hazard-tile-head">
            <div>
              <strong>{{ h.name }}</strong>
              <span class="badge badge--sm" :class="h.tier === 'KEY' ? 'badge--success' : 'badge--info'" style="margin-left: 6px">
                {{ h.tier === 'KEY' ? '重点闭环' : '基本预测' }}
              </span>
            </div>
            <StatusBadge kind="risk" :value="h.risk_level" size="sm" />
          </div>
          <div class="hazard-tile-val num">
            <span v-if="drillMode" class="muted" style="font-size: 0.76rem; font-weight: 400; display: block">实况峰值</span>
            {{ h.peak_value != null ? `${h.peak_value} ${h.unit}` : '—' }}
          </div>
          <div v-if="drillMode && h.tier === 'KEY' && !h.can_create_warning && DRILL_PRESETS[h.code]" class="drill-pill">
            演练情景：{{ DRILL_PRESETS[h.code].value }} {{ h.unit }}（{{ DRILL_PRESETS[h.code].threshold_label }}）
          </div>
          <div class="muted hazard-tile-meta">
            {{ h.indicator }} · 峰值日 {{ h.peak_date || '—' }}
          </div>
          <div class="hazard-tile-method">
            方法：{{ hazardMethodLabel(h) }}
          </div>
          <div class="hazard-tile-actions">
            <button
              class="btn btn-ghost btn-sm"
              type="button"
              @click="focusHazardCurve(h.code)"
            >
              查看逐日曲线
            </button>
            <template v-if="h.tier === 'KEY'">
              <button
                v-if="h.can_create_warning && canWrite"
                class="btn btn-primary btn-sm"
                type="button"
                :disabled="creatingCode === h.code"
                @click="createLiveWarning(h, false)"
              >
                {{ creatingCode === h.code ? '创建中…' : '一键生成研判并创建预警' }}
              </button>
              <button
                v-else-if="drillMode && canWrite && DRILL_PRESETS[h.code]"
                class="btn btn-primary btn-sm"
                type="button"
                :disabled="creatingCode === h.code"
                @click="createLiveWarning(h, true)"
              >
                {{ creatingCode === h.code ? '创建中…' : '一键生成演练预警' }}
              </button>
              <span v-else-if="h.can_create_warning || (drillMode && DRILL_PRESETS[h.code])" class="muted" style="font-size: 0.76rem">
                需分析员/管理员创建
              </span>
              <template v-else>
                <span class="muted" style="font-size: 0.76rem">当前未来 {{ activeHorizonDays }} 天实况平稳</span>
                <router-link class="btn btn-ghost btn-sm" :to="`/hazards?hazard=${h.code}`">
                  演练闭环 →
                </router-link>
              </template>
            </template>
            <template v-else>
              <router-link class="btn btn-ghost btn-sm" :to="`/hazards?hazard=${h.code}`">
                查看规则预测 →
              </router-link>
            </template>
          </div>
        </div>
      </div>
    </section>

    <section class="card" aria-labelledby="live-overview-title">
      <div class="card-head">
        <div>
          <h3 id="live-overview-title" class="card-title">十城未来 24h 实时态势总表</h3>
          <span class="card-subtitle">南京默认置顶 · 点击任意行切换主视图</span>
        </div>
      </div>
      <TableSkeleton v-if="overviewLoading && !overviewCities.length" :rows="5" :cols="6" />
      <EmptyState v-else-if="!overviewCities.length" compact title="暂无十城总览数据" description="请点击右上角强制刷新重试。" />
      <div v-else class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th scope="col">城市</th>
              <th scope="col">预报日期</th>
              <th scope="col">四模式均值</th>
              <th scope="col">技能加权</th>
              <th scope="col">近 2 日 MAE</th>
              <th scope="col">未来 5 天最高风险</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in overviewCities"
              :key="row.city_code"
              class="overview-row"
              :class="{ 'is-selected': row.city_code === selectedCity }"
              @click="selectCity(row.city_code)"
            >
              <td class="cell-primary">
                {{ row.city_name }}
                <span v-if="row.is_featured" class="featured-tag" style="margin-left: 6px">重点属地</span>
              </td>
              <td class="mono">{{ row.next_24h_date || '—' }}</td>
              <td class="num cell-accent">{{ fmt(row.fused_mean_mm) }} mm</td>
              <td class="num">{{ fmt(row.fused_skill_mm) }} mm</td>
              <td class="num">{{ fmt(row.past_mae_mm) }} mm</td>
              <td>
                <template v-if="row.highest_risk_level">
                  <StatusBadge kind="risk" :value="row.highest_risk_level" size="sm" />
                  <span class="muted" style="margin-left: 6px; font-size: 0.8rem">{{ row.highest_hazard_name }}</span>
                </template>
                <span v-else class="muted">平稳（无达标）</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { apiFetch } from '../api'
import { auth } from '../auth'
import ChartPanel from '../components/ChartPanel.vue'
import ClosedLoopStepper from '../components/ClosedLoopStepper.vue'
import EmptyState from '../components/EmptyState.vue'
import StatusBadge from '../components/StatusBadge.vue'
import TableSkeleton from '../components/TableSkeleton.vue'
import { buildLiveHazardOption } from '../charts/options'
import { formatDateTime } from '../ui/labels'

const router = useRouter()

const RISK_RANK = { BLUE: 1, YELLOW: 2, ORANGE: 3, RED: 4 }

const STRATEGY_LABELS = {
  equal_mean: '四模式等权融合',
  skill_weighted: '2024 技能加权融合',
  custom_weights: '自定义加权融合'
}

const STRATEGY_SHORT_LABELS = {
  equal_mean: '等权融合',
  skill_weighted: '技能加权',
  custom_weights: '自定义融合'
}

const MODEL_LIST = [
  { key: 'ecmwf_ifs025', label: 'ECMWF' },
  { key: 'gfs_global', label: 'GFS' },
  { key: 'icon_global', label: 'ICON' },
  { key: 'gem_global', label: 'GEM' }
]

const CITY_COORDS_MAP = {
  NANJING: [32.0603, 118.7969],
  WUHAN: [30.5928, 114.3055],
  GUANGZHOU: [23.1291, 113.2644],
  HONGKONG: [22.3193, 114.1694],
  SHANGHAI: [31.2304, 121.4737],
  HANGZHOU: [30.2741, 120.1551],
  CHANGSHA: [28.2282, 112.9388],
  NANCHANG: [28.682, 115.8579],
  NANNING: [22.817, 108.3665],
  ZHENGZHOU: [34.7466, 113.6253]
}

const DRILL_PRESETS = {
  RAINSTORM: { value: 28.5, threshold_code: 'HEAVY', threshold_label: '大雨', risk_level: 'YELLOW' },
  TYPHOON: { value: 25.4, threshold_code: 'YELLOW', threshold_label: '强热带风暴', risk_level: 'YELLOW' },
  SNOWSTORM: { value: 11.2, threshold_code: 'YELLOW', threshold_label: '暴雪', risk_level: 'YELLOW' },
  THUNDERSTORM: { value: 2180, threshold_code: 'YELLOW', threshold_label: '易发生', risk_level: 'YELLOW' }
}

const METRIC_TABS = [
  {
    key: 'precip',
    label: '暴雨·降水 (mm)',
    unit: 'mm',
    modelVarKey: 'precip',
    summaryHeader: '融合值',
    chartTitle: '四模式降水预报与实况对比',
    chartSubtitle: '柱体为近 2 日实况参考 · 粗线为当前策略融合值 · 虚线为单模式'
  },
  {
    key: 'wind',
    label: '台风·风雹 (m/s)',
    unit: 'm/s',
    modelVarKey: 'wind',
    summaryHeader: '峰值风速 / 阵风',
    chartTitle: '四模式 10m 最大风速与阵风趋势',
    chartSubtitle: '柱体为近 2 日实况最大风速 · 红线为峰值阵风 · 虚线为单模式'
  },
  {
    key: 'snow',
    label: '雪灾·降雪 (cm)',
    unit: 'cm',
    modelVarKey: 'snow',
    summaryHeader: '均值降雪',
    chartTitle: '四模式 24h 累计降雪量趋势',
    chartSubtitle: '粗线为四模式均值降雪 · 参考线为大雪 5cm 阈值'
  },
  {
    key: 'cape',
    label: '雷电·CAPE (J/kg)',
    unit: 'J/kg',
    modelVarKey: 'cape',
    summaryHeader: '峰值 CAPE',
    chartTitle: '四模式对流有效位能 (CAPE) 趋势',
    chartSubtitle: '粗线为四模式峰值 CAPE · 参考线为较易发生 1000 J/kg 阈值'
  },
  {
    key: 'temp',
    label: '高温·寒潮 (°C)',
    unit: '°C',
    modelVarKey: 'tmax',
    summaryHeader: '最高温 / 48h降温',
    chartTitle: '四模式气温与 48h 降温幅度趋势',
    chartSubtitle: '红/蓝线为日最高/最低气温 · 柱体为 48h 降温幅度 · 散点为实况最高温'
  }
]

const HAZARD_TO_TAB = {
  RAINSTORM: 'precip',
  DROUGHT: 'precip',
  TYPHOON: 'wind',
  HAIL_WIND: 'wind',
  SNOWSTORM: 'snow',
  THUNDERSTORM: 'cape',
  HEATWAVE: 'temp',
  COLD_WAVE: 'temp'
}

const cityOptions = ref([
  { code: 'NANJING', name: '南京' },
  { code: 'WUHAN', name: '武汉' },
  { code: 'GUANGZHOU', name: '广州' },
  { code: 'HONGKONG', name: '香港' },
  { code: 'SHANGHAI', name: '上海' },
  { code: 'HANGZHOU', name: '杭州' },
  { code: 'CHANGSHA', name: '长沙' },
  { code: 'NANCHANG', name: '南昌' },
  { code: 'NANNING', name: '南宁' },
  { code: 'ZHENGZHOU', name: '郑州' }
])

const form = reactive({
  cityCode: 'NANJING',
  cityName: '南京',
  lat: 32.0603,
  lon: 118.7969,
  days: 5,
  fusionStrategy: 'equal_mean',
  weights: {
    ecmwf_ifs025: 0.4,
    gfs_global: 0.2,
    icon_global: 0.25,
    gem_global: 0.15
  }
})

const selectedCity = ref('NANJING')
const forecast = ref(null)
const activeRun = ref(null)
const predictionRuns = ref([])
const overviewCities = ref([])
const loading = ref(true)
const running = ref(false)
const runsLoading = ref(false)
const verifyingId = ref('')
const overviewLoading = ref(true)
const error = ref('')
const actionError = ref('')
const statusMessage = ref('')
const creatingCode = ref('')
const drillMode = ref(false)
const activeMetricTab = ref('precip')
const geocodeQuery = ref('')
const geocodeResults = ref([])
const geocodeLoading = ref(false)
const geocodeHint = ref('')
const metricSectionRef = ref(null)

const canWrite = computed(() => auth.hasAnyRole('ANALYST', 'ADMIN'))

const activeTab = computed(() =>
  METRIC_TABS.find((t) => t.key === activeMetricTab.value) || METRIC_TABS[0]
)

const activeStrategy = computed(() =>
  activeRun.value?.fusion_strategy || forecast.value?.fusion_strategy || form.fusionStrategy || 'equal_mean'
)

const activeFusionLabel = computed(() => strategyLabel(activeStrategy.value))
const activeFusionShortLabel = computed(() => STRATEGY_SHORT_LABELS[activeStrategy.value] || '四模式融合')
const activeHorizonDays = computed(() =>
  activeRun.value?.forecast_days || forecast.value?.future_days?.length || form.days || 5
)

const activeProvenance = computed(() =>
  activeRun.value?.provenance || forecast.value?.provenance || null
)

const fullSha256 = computed(() =>
  activeRun.value?.payload_sha256 || activeProvenance.value?.payload_sha256 || ''
)

const shortSha256 = computed(() =>
  fullSha256.value ? `${fullSha256.value.slice(0, 16)}…` : '—'
)

const latencyText = computed(() => {
  const ms = activeRun.value?.fetch_latency_ms ?? activeProvenance.value?.fetch_latency_ms
  return ms != null ? `${ms} ms` : '缓存/快照'
})

const hourlyPointsText = computed(() => {
  const pts = activeProvenance.value?.hourly_points
  return pts != null ? `${pts} 条逐时` : '—'
})

const activeWeightsText = computed(() => {
  const w = activeRun.value?.weights || forecast.value?.active_weights
  if (!w) return '—'
  return MODEL_LIST.map((m) => `${m.label} ${(Number(w[m.key] || 0) * 100).toFixed(1)}%`).join(' / ')
})

const closedLoopStages = computed(() => {
  const hasRun = !!activeRun.value
  const isVerified = activeRun.value?.status === 'VERIFIED'
  const fetchMs = activeRun.value?.fetch_latency_ms ?? activeProvenance.value?.fetch_latency_ms
  return [
    {
      key: 'config',
      label: '实时参数配置',
      state: hasRun || forecast.value ? 'done' : 'current',
      note: `${form.cityName || '南京'} · ${form.days}天`
    },
    {
      key: 'fetch',
      label: '四模式实时采集',
      state: running.value ? 'current' : (hasRun || forecast.value ? 'done' : 'pending'),
      note: fetchMs != null ? `${fetchMs} ms 直连` : 'Open-Meteo'
    },
    {
      key: 'persist',
      label: '融合推理入库',
      state: hasRun ? 'done' : (forecast.value ? 'current' : 'pending'),
      note: hasRun ? activeRun.value.public_id : '待点击执行入库'
    },
    {
      key: 'verify',
      label: '实况动态回验',
      state: verifyingId.value ? 'current' : (isVerified ? 'done' : (hasRun ? 'current' : 'pending')),
      note: isVerified
        ? `MAE ${fmt(activeRun.value?.verification?.fusion_mae_mm)} mm`
        : (hasRun ? '点击回验拉取实况' : '等待批次入库')
    },
    {
      key: 'warning',
      label: '重点灾种预警',
      state: actionableCount.value > 0 ? 'current' : 'pending',
      note: actionableCount.value > 0 ? `${actionableCount.value} 项可转预警` : '平稳/可演练'
    }
  ]
})

const sourceBadgeClass = computed(() => {
  if (forecast.value?.data_source === 'FALLBACK_SNAPSHOT') return 'badge--warning'
  return forecast.value?.cache_hit ? 'badge--info' : 'badge--success'
})

const sourceText = computed(() => {
  if (forecast.value?.data_source === 'FALLBACK_SNAPSHOT') return '离线快照兜底'
  return forecast.value?.cache_hit ? 'Open-Meteo 实时（缓存）' : 'Open-Meteo 实时直连'
})

const tomorrowPrecip = computed(() => {
  const first = forecast.value?.future_days?.[0]
  const val = first?.fused_active_mm ?? first?.fused_mean_mm
  return val != null ? `${Number(val).toFixed(2)} mm` : '—'
})

const maeText = computed(() => {
  const v = activeRun.value?.verification
  const cs = v || forecast.value?.comparison_summary
  if (!cs || cs.fusion_mae_mm == null) return '—'
  const base = cs.baseline_mae_mm != null ? ` / ${Number(cs.baseline_mae_mm).toFixed(2)}` : ''
  return `${Number(cs.fusion_mae_mm).toFixed(2)}${base} mm`
})

const highestHazard = computed(() => {
  const list = forecast.value?.hazards_summary || []
  let best = null
  for (const h of list) {
    if (!best || (RISK_RANK[h.risk_level] || 0) > (RISK_RANK[best.risk_level] || 0)) {
      best = h
    }
  }
  return best
})

const highestHazardText = computed(() => {
  if (!highestHazard.value?.risk_level) return '平稳'
  return `${highestHazard.value.name} · ${highestHazard.value.threshold_label || highestHazard.value.risk_level}`
})

const actionableCount = computed(() =>
  (forecast.value?.hazards_summary || []).filter(
    (h) => h.can_create_warning || (drillMode.value && h.tier === 'KEY' && DRILL_PRESETS[h.code])
  ).length
)

const hazardChartOption = computed(() =>
  forecast.value
    ? buildLiveHazardOption(
        forecast.value.future_days || [],
        forecast.value.past_comparison || [],
        activeMetricTab.value,
        activeFusionLabel.value
      )
    : null
)

function strategyLabel(code) {
  return STRATEGY_LABELS[code] || code || '四模式等权融合'
}

function normalizedWeightPct(key) {
  const total = MODEL_LIST.reduce((acc, m) => acc + Math.max(0, Number(form.weights[m.key]) || 0), 0)
  if (total <= 0) return '0.0'
  return ((Math.max(0, Number(form.weights[key]) || 0) / total) * 100).toFixed(1)
}

function fmt(val) {
  return val == null ? '—' : Number(val).toFixed(2)
}

function fmtVar(val) {
  if (val == null) return '—'
  return activeMetricTab.value === 'cape' ? String(Math.round(Number(val))) : Number(val).toFixed(2)
}

function modelValue(day, modelKey) {
  const varKey = activeTab.value.modelVarKey
  const byVar = day?.models_by_var?.[varKey]
  if (byVar && byVar[modelKey] != null) return byVar[modelKey]
  if (varKey === 'precip') return day?.models?.[modelKey] ?? null
  return null
}

function daySummaryText(day) {
  if (activeMetricTab.value === 'precip') return `${fmt(day.fused_active_mm ?? day.fused_mean_mm)} mm`
  if (activeMetricTab.value === 'wind') return `${fmt(day.metrics?.wind_max_ms)} / ${fmt(day.metrics?.gust_max_ms)} m/s`
  if (activeMetricTab.value === 'snow') return `${fmt(day.metrics?.snowfall_cm)} cm`
  if (activeMetricTab.value === 'cape') return `${fmtVar(day.metrics?.cape_max_jkg)} J/kg`
  return `${fmt(day.metrics?.temp_max_c)}°C / ↓${fmt(day.metrics?.temp_drop_48h_c)}°C`
}

function hazardMethodLabel(hazard) {
  if (hazard?.aggregation_method) return hazard.aggregation_method
  const code = hazard?.code
  if (code === 'RAINSTORM') return activeFusionLabel.value
  if (code === 'SNOWSTORM') return '四模式等权均值'
  if (code === 'TYPHOON' || code === 'HAIL_WIND' || code === 'THUNDERSTORM' || code === 'HEATWAVE') {
    return '四模式包络最大值（防灾保守）'
  }
  if (code === 'COLD_WAVE') return '四模式最低温均值 · 48h 降幅'
  if (code === 'DROUGHT') return '融合降水 <1mm 连续干日'
  return '四模式实时聚合'
}

function focusHazardCurve(code) {
  activeMetricTab.value = HAZARD_TO_TAB[code] || 'precip'
  const el = metricSectionRef.value
  if (el && typeof el.scrollIntoView === 'function') {
    const prefersReduced =
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    el.scrollIntoView({ behavior: prefersReduced ? 'auto' : 'smooth', block: 'start' })
  }
}

function formatTime(iso) {
  if (!iso) return '—'
  return String(iso).replace('T', ' ').slice(0, 19)
}

function onManualLocationInput() {
  form.cityCode = ''
}

function syncFormFromCity(code) {
  const match = cityOptions.value.find((c) => c.code === code)
  const coords = CITY_COORDS_MAP[code]
  form.cityCode = code
  form.cityName = match?.name || code
  if (coords) {
    form.lat = coords[0]
    form.lon = coords[1]
  }
}

async function loadCity(code, refresh = false) {
  loading.value = true
  error.value = ''
  actionError.value = ''
  try {
    const data = await apiFetch(
      `/forecast/live?city=${encodeURIComponent(code)}&days=${form.days}&refresh=${refresh ? 'true' : 'false'}`
    )
    forecast.value = data
    if (data?.lat != null && data?.lon != null) {
      form.lat = data.lat
      form.lon = data.lon
    }
    if (data?.city_name) form.cityName = data.city_name
    if (!refresh || activeRun.value?.city_code !== code) {
      activeRun.value = null
    }
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

async function loadOverview(refresh = false) {
  overviewLoading.value = true
  try {
    const data = await apiFetch(`/forecast/live/overview?refresh=${refresh ? 'true' : 'false'}`)
    overviewCities.value = data.cities || []
  } catch (e) {
    overviewCities.value = []
  } finally {
    overviewLoading.value = false
  }
}

async function loadRuns() {
  runsLoading.value = true
  try {
    const data = await apiFetch('/forecast/runs?limit=20')
    predictionRuns.value = data.items || []
  } catch (e) {
    predictionRuns.value = []
  } finally {
    runsLoading.value = false
  }
}

async function searchGeocode() {
  const q = geocodeQuery.value.trim()
  if (!q) return
  geocodeLoading.value = true
  geocodeHint.value = ''
  error.value = ''
  try {
    const data = await apiFetch(`/forecast/geocode?q=${encodeURIComponent(q)}&count=6`)
    geocodeResults.value = data.items || []
    geocodeHint.value = geocodeResults.value.length
      ? `找到 ${geocodeResults.value.length} 个候选地点，点击填入控制台`
      : '未检索到匹配城市，可直接在下方填写经纬度'
  } catch (e) {
    geocodeResults.value = []
    geocodeHint.value = e.message
  } finally {
    geocodeLoading.value = false
  }
}

function applyGeocodeCandidate(item) {
  form.cityCode = item.city_code || 'CUSTOM'
  form.cityName = item.city_name || form.cityCode
  form.lat = Number(item.lat)
  form.lon = Number(item.lon)
  geocodeHint.value = `已选定 ${form.cityName}（${form.lat}, ${form.lon}），点击「立即执行实时预测」发起采集推理`
  statusMessage.value = ''
}

function upsertRunInList(run) {
  const summary = { ...run }
  delete summary.result
  const idx = predictionRuns.value.findIndex((r) => r.public_id === run.public_id)
  if (idx >= 0) {
    predictionRuns.value.splice(idx, 1, summary)
  } else {
    predictionRuns.value.unshift(summary)
  }
}

async function runDynamicPrediction() {
  if (running.value) return
  running.value = true
  error.value = ''
  actionError.value = ''
  statusMessage.value = ''
  try {
    const body = {
      city_code: form.cityCode || null,
      city_name: (form.cityName || '').trim() || null,
      lat: Number(form.lat),
      lon: Number(form.lon),
      days: Number(form.days),
      fusion_strategy: form.fusionStrategy
    }
    if (form.fusionStrategy === 'custom_weights') {
      body.weights = {
        ecmwf_ifs025: Number(form.weights.ecmwf_ifs025) || 0,
        gfs_global: Number(form.weights.gfs_global) || 0,
        icon_global: Number(form.weights.icon_global) || 0,
        gem_global: Number(form.weights.gem_global) || 0
      }
    }
    const run = await apiFetch('/forecast/live/run', {
      method: 'POST',
      body: JSON.stringify(body)
    })
    activeRun.value = run
    if (run.result) forecast.value = run.result
    selectedCity.value = run.city_code
    upsertRunInList(run)
    statusMessage.value = `已完成实时预测批次 ${run.public_id}（${run.city_name} · ${run.forecast_days}天 · ${strategyLabel(run.fusion_strategy)}），耗时 ${run.fetch_latency_ms ?? '—'} ms 并已持久化入库。`
  } catch (e) {
    error.value = e.message
  } finally {
    running.value = false
  }
}

async function loadRunDetail(publicId) {
  error.value = ''
  statusMessage.value = ''
  try {
    const run = await apiFetch(`/forecast/runs/${encodeURIComponent(publicId)}`)
    activeRun.value = run
    if (run.result) forecast.value = run.result
    selectedCity.value = run.city_code
    form.cityCode = run.city_code
    form.cityName = run.city_name
    form.lat = run.lat
    form.lon = run.lon
    form.days = run.forecast_days
    form.fusionStrategy = run.fusion_strategy
    if (run.fusion_strategy === 'custom_weights' && run.weights) {
      for (const m of MODEL_LIST) {
        form.weights[m.key] = Number(run.weights[m.key] ?? 0)
      }
    }
    statusMessage.value = `已加载历史批次 ${run.public_id}（${run.city_name}），可点击「实况动态回验」拉取最新实况误差。`
  } catch (e) {
    error.value = e.message
  }
}

async function verifyRun(publicId) {
  if (verifyingId.value) return
  verifyingId.value = publicId
  error.value = ''
  statusMessage.value = ''
  try {
    const updated = await apiFetch(`/forecast/runs/${encodeURIComponent(publicId)}/verify`, {
      method: 'POST'
    })
    upsertRunInList(updated)
    if (activeRun.value?.public_id === publicId || !activeRun.value) {
      activeRun.value = updated
      if (updated.result) forecast.value = updated.result
    }
    const v = updated.verification || {}
    statusMessage.value = `已完成批次 ${publicId} 实况动态回验（样本 ${v.n_days ?? 0} 天，融合 MAE ${v.fusion_mae_mm != null ? `${v.fusion_mae_mm} mm` : '—'}，耗时 ${v.verify_latency_ms ?? '—'} ms），已写入审计日志。`
  } catch (e) {
    error.value = e.message
  } finally {
    verifyingId.value = ''
  }
}

async function selectCity(code) {
  selectedCity.value = code
  syncFormFromCity(code)
  await loadCity(code, false)
}

async function refreshAll() {
  const isBuiltin = Object.prototype.hasOwnProperty.call(CITY_COORDS_MAP, selectedCity.value)
  if (isBuiltin) {
    await Promise.allSettled([loadCity(selectedCity.value, true), loadOverview(true), loadRuns()])
  } else {
    await Promise.allSettled([runDynamicPrediction(), loadOverview(true), loadRuns()])
  }
}

async function createLiveWarning(hazard, isDrill = false) {
  if (!forecast.value || creatingCode.value) return
  creatingCode.value = hazard.code
  actionError.value = ''
  try {
    const preset = isDrill ? DRILL_PRESETS[hazard.code] : null
    const validDate = hazard.peak_date || forecast.value.future_days?.[0]?.date
    const indicatorValue = preset
      ? Math.max(Number(hazard.peak_value || 0), preset.value)
      : hazard.peak_value
    const thresholdCode = preset ? preset.threshold_code : hazard.threshold_code
    const thresholdLabel = preset ? preset.threshold_label : (hazard.threshold_label || hazard.risk_level)
    const sourceMode = isDrill ? 'LIVE_DRILL' : 'LIVE_FORECAST'
    const runId = activeRun.value?.public_id || null

    const auxiliary = {
      data_source: forecast.value.data_source,
      fetched_at: forecast.value.fetched_at,
      indicator: hazard.indicator,
      prediction_run_id: runId,
      fusion_strategy: activeStrategy.value,
      ...(isDrill
        ? {
            live_baseline_value: hazard.peak_value,
            drill_injected_value: indicatorValue
          }
        : {})
    }

    const note = isDrill
      ? `实时闭环演练预设注入（批次 ${runId || '实时预览'}，实况基线 ${hazard.peak_value} ${hazard.unit}，演练值 ${indicatorValue} ${hazard.unit}）`
      : `实时预报中心一键生成（批次 ${runId || '实时预览'}，${forecast.value.data_source}）`

    const assessment = await apiFetch(`/hazards/${hazard.code}/assessments`, {
      method: 'POST',
      body: JSON.stringify({
        city_code: forecast.value.city_code,
        city_name: forecast.value.city_name,
        valid_date: validDate,
        threshold_code: thresholdCode,
        indicator_value: indicatorValue,
        source_mode: sourceMode,
        auxiliary,
        note
      })
    })

    const runSuffix = runId ? `，预测批次 ${runId}` : ''
    const title = isDrill
      ? `【实时闭环演练】${forecast.value.city_name}${hazard.name}${thresholdLabel}预警（${validDate}）`
      : `${forecast.value.city_name}${hazard.name}${thresholdLabel}实时预警（${validDate}）`
    const impactText = isDrill
      ? `教学闭环演练情景：演练值 ${indicatorValue} ${hazard.unit}（实况基线 ${hazard.peak_value} ${hazard.unit}），用于验证${thresholdLabel}预警响应流程。`
      : `未来 ${activeHorizonDays.value} 天峰值预计 ${indicatorValue} ${hazard.unit}，达到教学${thresholdLabel}阈值。`
    const reasoningText = isDrill
      ? `【教学闭环演练 · LIVE_DRILL】依据实时多模式预报基线（来源：${forecast.value.data_source}，更新于 ${forecast.value.fetched_at}${runSuffix}，策略：${activeFusionLabel.value}），${forecast.value.city_name}${hazard.indicator}在 ${validDate} 实况基线值为 ${hazard.peak_value} ${hazard.unit}（未达正式阈值）。为现场完整演练「实时预报 → 研判 → 创建 → 复核 → 发布 → 任务 → 审计」闭环，按演练情景注入 ${indicatorValue} ${hazard.unit}（live_baseline_value=${hazard.peak_value}, drill_injected_value=${indicatorValue}），固化研判记录 #${assessment.id}。`
      : `依据实时多模式预报（来源：${forecast.value.data_source}，更新于 ${forecast.value.fetched_at}${runSuffix}，策略：${activeFusionLabel.value}），${hazard.indicator} 在 ${validDate} 预计达到 ${indicatorValue} ${hazard.unit}，由系统一键固化研判记录 #${assessment.id} 并转入正式预警闭环。`

    const warning = await apiFetch('/warnings', {
      method: 'POST',
      body: JSON.stringify({
        hazard_type: hazard.code,
        hazard_assessment_id: assessment.id,
        title,
        area_text: `${forecast.value.city_name}及周边关注区域`,
        impact_text: impactText,
        reasoning_text: reasoningText
      })
    })
    await router.push(`/warnings/${warning.public_id}`)
  } catch (e) {
    actionError.value = e.message
  } finally {
    creatingCode.value = ''
  }
}

onMounted(async () => {
  try {
    const list = await apiFetch('/cities')
    if (Array.isArray(list) && list.length) {
      cityOptions.value = list
      syncFormFromCity(selectedCity.value)
    }
  } catch (e) {}
  await Promise.allSettled([loadCity(selectedCity.value, false), loadOverview(false), loadRuns()])
})
</script>

<style scoped>
.city-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.city-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--color-border);
  background: var(--bg-surface-secondary);
  color: var(--color-text-secondary);
  font-size: 0.84rem;
  cursor: pointer;
  transition: all 0.16s ease;
}

.city-pill:hover {
  border-color: var(--color-primary);
  color: var(--color-text);
}

.city-pill.is-active {
  background: var(--color-primary);
  border-color: var(--color-primary);
  color: #fff;
}

.city-pill.is-featured:not(.is-active) {
  border-color: var(--color-primary);
}

.featured-tag {
  display: inline-block;
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 0.7rem;
  font-weight: 600;
  background: rgba(245, 158, 11, 0.2);
  color: #f59e0b;
}

.city-pill.is-active .featured-tag {
  background: rgba(255, 255, 255, 0.24);
  color: #fff;
}

.console-search {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}

.console-search-input {
  flex: 1 1 260px;
  max-width: 440px;
}

.geocode-candidates {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.candidate-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: var(--radius-sm, 6px);
  border: 1px solid var(--color-border);
  background: var(--bg-surface-secondary);
  color: var(--color-text);
  font-size: 0.8rem;
  cursor: pointer;
}

.candidate-pill:hover {
  border-color: var(--color-primary);
}

.console-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 10px;
  align-items: end;
}

.console-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.console-label {
  font-size: 0.75rem;
  color: var(--color-text-secondary);
}

.console-submit {
  display: flex;
  align-items: flex-end;
}

.console-submit .btn {
  width: 100%;
  justify-content: center;
}

.weights-panel {
  margin-top: 12px;
  padding: 12px;
  border-radius: var(--radius-md);
  border: 1px dashed var(--color-border);
  background: var(--bg-surface-secondary);
}

.weights-title {
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--color-text-secondary);
  margin-bottom: 8px;
}

.weights-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 10px;
}

.provenance-card {
  padding: 12px 16px;
}

.provenance-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.provenance-items {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}

.prov-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.82rem;
}

.prov-key {
  color: var(--color-text-muted);
  font-size: 0.78rem;
}

.prov-details {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--color-border);
}

.prov-details summary {
  cursor: pointer;
  font-size: 0.8rem;
  color: var(--color-primary);
}

.prov-details-body {
  margin-top: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.prov-row {
  display: flex;
  gap: 6px;
  align-items: baseline;
  flex-wrap: wrap;
  font-size: 0.8rem;
}

.prov-code {
  word-break: break-all;
  font-size: 0.76rem;
  padding: 2px 6px;
  border-radius: 4px;
  background: var(--bg-surface-secondary);
}

.hazard-wall {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(245px, 1fr));
  gap: 12px;
}

.hazard-tile {
  padding: 14px;
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border);
  background: var(--bg-surface-secondary);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.hazard-tile.is-alert {
  border-color: var(--warning-border, #f59e0b);
  box-shadow: 0 0 0 1px rgba(245, 158, 11, 0.25);
}

.hazard-tile.is-drill {
  border-style: dashed;
  border-color: var(--color-primary);
}

.drill-pill {
  display: inline-block;
  padding: 3px 8px;
  border-radius: var(--radius-sm, 6px);
  background: rgba(59, 130, 246, 0.14);
  color: var(--color-primary);
  font-size: 0.76rem;
  font-weight: 600;
}

.hazard-tile-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.hazard-tile-val {
  font-size: 1.35rem;
  font-weight: 700;
  color: var(--color-text);
}

.hazard-tile-meta {
  font-size: 0.78rem;
}

.hazard-tile-method {
  font-size: 0.75rem;
  line-height: 1.35;
  color: var(--color-text-secondary);
  padding: 4px 8px;
  border-radius: var(--radius-sm, 6px);
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
}

.hazard-tile-actions {
  margin-top: auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.overview-row {
  cursor: pointer;
}

.overview-row.is-selected,
tr.is-selected {
  background: rgba(59, 130, 246, 0.12);
}

.subgrid-title {
  margin: 0 0 8px;
  font-size: 0.88rem;
  color: var(--color-text-secondary);
}

.runs-table-wrap {
  max-height: 260px;
  overflow-y: auto;
}
</style>
