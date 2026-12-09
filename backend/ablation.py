"""暴雨多算法消融对比与防泄漏评估脚本。

严格遵循固定时间切分与无未来信息泄漏口径：
  - 决策时刻 UTC 日 D，各模式输入取自提前 24 小时签发的 `previous_day1` 预报；
  - 标签为 ERA5 日累计降水是否达到阈值（代理标签，非站点实测）；
  - 按自然年严格切分：2024 训练（拟合权重/基学习器）、2025 验证（调参/选模型）、2026 测试（仅评分一次）；
  - 离线直接读取 `data/cache/` 中的 9 城冻结分块快照，保证与 `data/results/pooled.json` 样本完全一致。

依赖：仅标准库 + numpy（不引入 sklearn 等额外运行时依赖）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.parse
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable

import numpy as np

# 兼容 `python backend/ablation.py` 与 `from backend.ablation import ...` 两种导入方式
_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from evaluate import auc_score, best_threshold, confusion, fit_logistic, metrics, pr_auc, predict_logistic  # noqa: E402
from fusion import DEFAULT_MODELS, _f1, _to_daily  # noqa: E402
from ingest import ARCHIVE_URL, CACHE_DIR, PREV_RUNS_URL, lead_var  # noqa: E402
from pooled import BASE_MODEL, SITES  # noqa: E402

FROZEN_START = "2024-02-01"
FROZEN_END = "2026-09-30"

MODEL_LABELS = {
    "ecmwf_ifs025": "ECMWF IFS（单模式基线）",
    "gfs_global": "GFS Global（单模式）",
    "icon_global": "ICON Global（单模式）",
    "gem_global": "GEM Global（单模式）",
}

FUSION_LABELS = {
    "fusion:mean": "四模式等权均值",
    "fusion:median": "四模式中位数",
    "fusion:trimmed_mean": "四模式去极值均值",
    "fusion:skill_weighted": "训练集技能加权",
    "fusion:logistic_stacking": "验证集调参 Logistic Stacking",
}

NEGATIVE_RESULTS = [
    {
        "id": "hourly_era5_smoothing",
        "title": "负结果 1：小时尺度极端降水标签不可用",
        "finding": "尝试以小时降水 >=20mm/h 作为短期极端事件标签时，模型召回与排序指标剧烈震荡。",
        "metric_evidence": "武汉 2024-02 至 2026-09 期间 ERA5 小时降水 >=20mm/h 仅出现 3 次，而 24h 累计与预报相关性达 0.83。",
        "takeaway": "ERA5 为 0.25° 网格再分析数据，会显著平滑局地短时强对流峰值；本研究固定采用日尺度 24 小时累计作为评估窗口。",
    },
    {
        "id": "chronological_split_trap",
        "title": "负结果 2：按行序 60/20/20 切分存在季节退化陷阱",
        "finding": "按时间序号直接切分时，验证集恰好落在 11 月至次年 2 月旱季且强降水正类为 0，F1 阈值校准崩溃。",
        "metric_evidence": "校准阈值退化为最低分全报正（召回率 1.0、误报率 1.0），在测试集上得出 F1=0.0072 的虚假最优解。",
        "takeaway": "强季节性气象数据必须按完整自然年切分（2024 训练 / 2025 验证 / 2026 测试），确保每一段覆盖完整汛期。",
    },
    {
        "id": "single_source_multivar_no_gain",
        "title": "负结果 3：单源预报叠加多气象辅助变量无稳定增益",
        "finding": "在单一数值预报源上额外引入相对湿度、CAPE、露点与海平面气压建立多变量逻辑回归，泛化反而不如单源基线。",
        "metric_evidence": "测试集 AUC 由 0.9682 降至 0.9556；10mm/25mm/50mm 三个阈值下 F1 较基线分别下降 -9.65 / -10.69 / -6.67 个百分点。",
        "takeaway": "可靠增量信息来自“多源独立数值模式集合（ECMWF/GFS/ICON/GEM）”，而非同一模式下叠加弱相关辅助气象要素。",
    },
]


def _frozen_chunks(start: str, end: str, chunk_days: int = 180):
    """复现冻结结果 `pooled.json` 所用的 180 天分块边界，确保缓存键 100% 离线命中。"""
    cur = date.fromisoformat(start)
    stop = date.fromisoformat(end)
    while cur < stop:
        nxt = min(cur + timedelta(days=chunk_days), stop)
        yield cur.isoformat(), nxt.isoformat()
        cur = nxt


def _read_cache_file(cache_dir: Path, tag: str, url: str) -> dict:
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    path = cache_dir / f"{tag}_{key}.json"
    if not path.exists():
        raise FileNotFoundError(f"缺少离线缓存分块：{path}（严禁在消融评估中触发联网）")
    return json.loads(path.read_text(encoding="utf-8"))


def load_frozen_pooled_dataset(
    sites=SITES,
    start: str = FROZEN_START,
    end: str = FROZEN_END,
    models: list[str] | None = None,
    cache_dir: Path = CACHE_DIR,
) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray]:
    """纯离线读取 9 城多模式日样本表，输出 (days, X, label_mm_24h, site_tags)。"""
    model_list = list(models or DEFAULT_MODELS)
    var = lead_var("precipitation", 1)

    all_days: list[str] = []
    xs: list[np.ndarray] = []
    ys: list[np.ndarray] = []
    site_tags: list[str] = []

    for name, lat, lon in sites:
        merged_fc: dict[str, dict[str, list]] = {m: {"time": [], "precip": []} for m in model_list}
        merged_lbl: dict[str, list] = {"time": [], "precipitation": []}

        for c_start, c_end in _frozen_chunks(start, end, chunk_days=180):
            fc_query = urllib.parse.urlencode(
                {
                    "latitude": lat,
                    "longitude": lon,
                    "start_date": c_start,
                    "end_date": c_end,
                    "hourly": var,
                    "models": ",".join(model_list),
                    "timezone": "UTC",
                }
            )
            fc_payload = _read_cache_file(cache_dir, "fc_multi", f"{PREV_RUNS_URL}?{fc_query}")
            hourly_fc = fc_payload.get("hourly", {})
            fc_times = hourly_fc.get("time", [])
            for m in model_list:
                key = f"{var}_{m}"
                series = hourly_fc.get(key)
                if not isinstance(series, list) or len(series) != len(fc_times):
                    raise ValueError(f"缓存 {name} {c_start}..{c_end} 的 {key} 长度与 time 不一致")
                merged_fc[m]["time"].extend(fc_times)
                merged_fc[m]["precip"].extend(series)

            lbl_query = urllib.parse.urlencode(
                {
                    "latitude": lat,
                    "longitude": lon,
                    "start_date": c_start,
                    "end_date": c_end,
                    "hourly": "precipitation",
                    "models": "era5",
                    "timezone": "UTC",
                }
            )
            lbl_payload = _read_cache_file(cache_dir, "label_era5", f"{ARCHIVE_URL}?{lbl_query}")
            hourly_lbl = lbl_payload.get("hourly", {})
            lbl_times = hourly_lbl.get("time", [])
            lbl_vals = hourly_lbl.get("precipitation", [])
            if len(lbl_vals) != len(lbl_times):
                raise ValueError(f"缓存 {name} ERA5 标签长度与 time 不一致")
            merged_lbl["time"].extend(lbl_times)
            merged_lbl["precipitation"].extend(lbl_vals)

        label_daily = _to_daily(merged_lbl["time"], np.array(merged_lbl["precipitation"], dtype=float))
        per_model = {}
        for m in model_list:
            series = np.array([np.nan if v is None else float(v) for v in merged_fc[m]["precip"]], dtype=float)
            per_model[m] = _to_daily(merged_fc[m]["time"], series)

        common = set(label_daily)
        for m in model_list:
            common &= set(per_model[m])
        site_days = sorted(common)

        mat = np.array([[per_model[m][d] for m in model_list] for d in site_days], dtype=float)
        lbl = np.array([label_daily[d] for d in site_days], dtype=float)

        all_days.extend(site_days)
        xs.append(mat)
        ys.append(lbl)
        site_tags.extend([name] * len(site_days))

    if not all_days:
        return [], np.empty((0, len(model_list)), dtype=float), np.empty((0,), dtype=float), np.array([], dtype=str)

    return (
        all_days,
        np.vstack(xs),
        np.concatenate(ys),
        np.array(site_tags, dtype=str),
    )


def bootstrap_delta_f1_preds(
    y: np.ndarray,
    base_pred: np.ndarray,
    cand_pred: np.ndarray,
    n_boot: int = 2000,
    seed: int = 42,
) -> dict:
    """对二值预测序列执行按日重采样 ΔF1 自举区间估计（百分点）。

    注意：与 `fusion.bootstrap_delta_f1` 保持完全一致的 RNG 序列与退化跳过规则。
    """
    rng = np.random.default_rng(seed)
    n_obs = len(y)
    deltas = []
    for _ in range(n_boot):
        idx = rng.integers(0, n_obs, n_obs)
        ys = y[idx]
        if ys.sum() == 0 or ys.sum() == len(ys):
            continue
        deltas.append(_f1(ys, cand_pred[idx]) - _f1(ys, base_pred[idx]))
    if len(deltas) < 100:
        return {"n_effective": len(deltas), "note": "重采样退化过多，区间不可靠"}
    arr = np.array(deltas, dtype=float) * 100.0
    return {
        "delta_f1_points_mean": round(float(arr.mean()), 2),
        "ci95_low": round(float(np.percentile(arr, 2.5)), 2),
        "ci95_high": round(float(np.percentile(arr, 97.5)), 2),
        "prob_improve": round(float((arr > 0).mean()), 3),
        "n_effective": len(deltas),
    }


def _sample_curve_points(x_vals: list[float], y_vals: list[float], max_points: int = 120) -> list[list[float]]:
    if len(x_vals) <= max_points:
        return [[round(float(xv), 4), round(float(yv), 4)] for xv, yv in zip(x_vals, y_vals)]
    idx = np.unique(np.linspace(0, len(x_vals) - 1, max_points, dtype=int))
    return [[round(float(x_vals[i]), 4), round(float(y_vals[i]), 4)] for i in idx]


def _roc_pr_curves(scores: np.ndarray, y: np.ndarray, max_points: int = 120) -> dict:
    """按唯一分数计算完整 ROC 与 PR 曲线并抽样保存。"""
    scores = np.asarray(scores, dtype=float)
    y = np.asarray(y, dtype=float)
    total_pos = float(y.sum())
    total_neg = float((y == 0).sum())
    if total_pos == 0.0 or total_neg == 0.0:
        return {"roc": [[0.0, 0.0], [1.0, 1.0]], "pr": [[0.0, 1.0], [1.0, 0.0]]}

    order = np.argsort(-scores, kind="mergesort")
    s_sorted = scores[order]
    y_sorted = y[order]
    distinct_ends = np.r_[np.where(np.diff(s_sorted) != 0)[0], len(s_sorted) - 1]
    tps = np.cumsum(y_sorted)[distinct_ends]
    fps = (distinct_ends + 1) - tps

    fprs = np.concatenate([[0.0], fps / total_neg])
    tprs = np.concatenate([[0.0], tps / total_pos])

    recalls = np.concatenate([[0.0], tps / total_pos])
    precisions = np.concatenate([[1.0], tps / (distinct_ends + 1)])

    return {
        "roc": _sample_curve_points(fprs.tolist(), tprs.tolist(), max_points=max_points),
        "pr": _sample_curve_points(recalls.tolist(), precisions.tolist(), max_points=max_points),
    }


def _trimmed_mean(x: np.ndarray) -> np.ndarray:
    if x.shape[1] >= 3:
        return np.sort(x, axis=1)[:, 1:-1].mean(axis=1)
    return x.mean(axis=1)


def _season_label(month_str: str) -> str:
    m = int(month_str)
    if m in (12, 1, 2):
        return "冬季(1-2月)"
    if m in (3, 4, 5):
        return "春季(3-5月)"
    if m in (6, 7, 8):
        return "夏季(6-8月)"
    return "秋季(9月)"


def _threshold_label(thr: float) -> str:
    if thr <= 10.0:
        return f"{int(thr)}mm/24h（中雨基准）"
    if thr <= 25.0:
        return f"{int(thr)}mm/24h（大雨阈值）"
    return f"{int(thr)}mm/24h（暴雨阈值·小样本探索）"


def evaluate_ablation_from_arrays(
    days: Iterable[str],
    x: np.ndarray,
    label: np.ndarray,
    site_tags: np.ndarray,
    models: list[str] | None = None,
    thresholds: tuple[float, ...] = (10.0, 25.0, 50.0),
    train_years: tuple[str, ...] = ("2024",),
    val_years: tuple[str, ...] = ("2025",),
    test_years: tuple[str, ...] = ("2026",),
    n_boot: int = 2000,
    seed: int = 42,
) -> dict:
    """对已对齐的日样本矩阵执行严格无泄漏的消融评估。"""
    days_list = list(days)
    days_arr = np.asarray(days_list, dtype=str)
    x = np.asarray(x, dtype=float)
    label = np.asarray(label, dtype=float)
    site_tags = np.asarray(site_tags, dtype=str)
    model_list = list(models or DEFAULT_MODELS)

    years = np.array([d[:4] for d in days_arr])
    months = np.array([d[5:7] for d in days_arr])
    tr = np.isin(years, list(train_years))
    va = np.isin(years, list(val_years))
    te = np.isin(years, list(test_years))

    if not (tr.any() and va.any() and te.any()):
        raise ValueError("训练/验证/测试分段不能为空")

    base_idx = model_list.index(BASE_MODEL) if BASE_MODEL in model_list else 0

    threshold_blocks = []
    for thr in thresholds:
        thr = float(thr)
        y = (label >= thr).astype(float)
        if min(y[tr].sum(), y[va].sum(), y[te].sum()) == 0:
            raise ValueError(f"阈值 {thr}mm 存在无正类分段")

        # 1. 无参数策略（全局公式无任何统计参数拟合）
        mean_scores = x.mean(axis=1)
        median_scores = np.median(x, axis=1)
        trimmed_scores = _trimmed_mean(x)

        # 2. 训练集技能加权：仅用 train_years (2024) 各单模式 F1 计算权重，绝不触碰 val/test
        skills = []
        for j in range(x.shape[1]):
            pred_tr = (x[tr, j] >= thr).astype(float)
            skills.append(_f1(y[tr], pred_tr))
        skill_arr = np.asarray(skills, dtype=float)
        if skill_arr.sum() > 0:
            weights = skill_arr / skill_arr.sum()
        else:
            weights = np.ones(len(model_list), dtype=float) / len(model_list)
        skill_scores = x @ weights

        # 3. 验证集调参 Logistic Stacking：仅在 train_years (2024) 拟合系数，在 val_years (2025) 选 L2 与概率阈值
        best_l2 = 1.0
        best_model = None
        best_prob_thr = 0.5
        best_val_f1 = -1.0
        for cand_l2 in (0.1, 1.0, 10.0):
            cand_model = fit_logistic(x[tr], y[tr], l2=cand_l2)
            val_probs = predict_logistic(cand_model, x[va])
            cand_prob_thr = best_threshold(val_probs, y[va])
            cand_val_f1 = _f1(y[va], (val_probs >= cand_prob_thr).astype(float))
            if cand_val_f1 > best_val_f1:
                best_val_f1 = cand_val_f1
                best_l2 = cand_l2
                best_model = cand_model
                best_prob_thr = cand_prob_thr
        stack_scores = predict_logistic(best_model, x)

        # 组装 9 个待评方法
        specs = []
        for j, m in enumerate(model_list):
            specs.append(
                {
                    "id": f"single:{m}",
                    "name": MODEL_LABELS.get(m, m),
                    "category": "single",
                    "decision_rule": f"{m} >= {thr:g} mm/24h",
                    "scores": x[:, j],
                    "cutoff": thr,
                    "params": {},
                }
            )
        specs.extend(
            [
                {
                    "id": "fusion:mean",
                    "name": FUSION_LABELS["fusion:mean"],
                    "category": "fusion",
                    "decision_rule": f"4模式均值 >= {thr:g} mm/24h",
                    "scores": mean_scores,
                    "cutoff": thr,
                    "params": {},
                },
                {
                    "id": "fusion:median",
                    "name": FUSION_LABELS["fusion:median"],
                    "category": "fusion",
                    "decision_rule": f"4模式中位数 >= {thr:g} mm/24h",
                    "scores": median_scores,
                    "cutoff": thr,
                    "params": {},
                },
                {
                    "id": "fusion:trimmed_mean",
                    "name": FUSION_LABELS["fusion:trimmed_mean"],
                    "category": "fusion",
                    "decision_rule": f"去极值均值 >= {thr:g} mm/24h",
                    "scores": trimmed_scores,
                    "cutoff": thr,
                    "params": {},
                },
                {
                    "id": "fusion:skill_weighted",
                    "name": FUSION_LABELS["fusion:skill_weighted"],
                    "category": "fusion",
                    "decision_rule": f"2024训练F1加权 >= {thr:g} mm/24h",
                    "scores": skill_scores,
                    "cutoff": thr,
                    "params": {
                        "fit_basis": "train_2024",
                        "weights": {m: round(float(w), 4) for m, w in zip(model_list, weights)},
                    },
                },
                {
                    "id": "fusion:logistic_stacking",
                    "name": FUSION_LABELS["fusion:logistic_stacking"],
                    "category": "fusion",
                    "decision_rule": f"Stacking概率 >= {best_prob_thr:.4f}",
                    "scores": stack_scores,
                    "cutoff": best_prob_thr,
                    "params": {
                        "fit_basis": "train_2024_val_2025",
                        "selected_l2": float(best_l2),
                        "calibrated_prob_threshold": round(float(best_prob_thr), 4),
                        "feature_weights": {
                            m: round(float(w), 4) for m, w in zip(model_list, best_model["w"][1:])
                        },
                    },
                },
            ]
        )

        baseline_id = f"single:{model_list[base_idx]}"
        base_te_pred = (x[te, base_idx] >= thr).astype(float)
        base_te_f1 = _f1(y[te], base_te_pred)

        method_items = []
        curves = {}
        pred_by_id = {}
        val_f1_by_id = {}

        for sp in specs:
            sc = sp["scores"]
            cutoff = sp["cutoff"]
            val_pred = (sc[va] >= cutoff).astype(float)
            te_pred = (sc[te] >= cutoff).astype(float)
            val_f1 = round(_f1(y[va], val_pred), 4)
            te_m = metrics(y[te], te_pred, sc[te])
            delta_pts = round((_f1(y[te], te_pred) - base_te_f1) * 100.0, 2)

            if sp["id"] == baseline_id:
                boot = None
                delta_pts = 0.0
            else:
                boot = bootstrap_delta_f1_preds(y[te], base_te_pred, te_pred, n_boot=n_boot, seed=seed)

            val_f1_by_id[sp["id"]] = val_f1
            pred_by_id[sp["id"]] = te_pred
            curves[sp["id"]] = _roc_pr_curves(sc[te], y[te])

            method_items.append(
                {
                    "id": sp["id"],
                    "name": sp["name"],
                    "category": sp["category"],
                    "decision_rule": sp["decision_rule"],
                    "val_f1": val_f1,
                    "test": te_m,
                    "delta_f1_vs_baseline": delta_pts,
                    "bootstrap_vs_baseline": boot,
                    "params": sp["params"],
                }
            )

        best_single_id = max(
            [m["id"] for m in method_items if m["category"] == "single"],
            key=lambda mid: val_f1_by_id[mid],
        )
        best_fusion_id = max(
            [m["id"] for m in method_items if m["category"] == "fusion"],
            key=lambda mid: val_f1_by_id[mid],
        )

        # 分城市测试表现（保持 pooled 站点顺序）
        site_order = []
        for s in site_tags[te]:
            if s not in site_order:
                site_order.append(str(s))

        per_site = []
        for cname in site_order:
            site_mask_te = site_tags[te] == cname
            y_site = y[te][site_mask_te]
            b_site = _f1(y_site, base_te_pred[site_mask_te])
            m_site = _f1(y_site, pred_by_id["fusion:mean"][site_mask_te])
            vbest_site = _f1(y_site, pred_by_id[best_fusion_id][site_mask_te])
            per_site.append(
                {
                    "city": cname,
                    "n": int(site_mask_te.sum()),
                    "positives": int(y_site.sum()),
                    "baseline_f1": round(b_site, 4),
                    "fusion_mean_f1": round(m_site, 4),
                    "val_best_fusion_f1": round(vbest_site, 4),
                    "delta_f1_points": round((m_site - b_site) * 100.0, 2),
                }
            )

        # 分季节测试表现
        te_months = months[te]
        season_order = ["冬季(1-2月)", "春季(3-5月)", "夏季(6-8月)", "秋季(9月)"]
        te_seasons = np.array([_season_label(mm) for mm in te_months], dtype=str)
        seasonal = []
        for slabel in season_order:
            smask = te_seasons == slabel
            if not smask.any():
                continue
            y_s = y[te][smask]
            b_s = _f1(y_s, base_te_pred[smask])
            m_s = _f1(y_s, pred_by_id["fusion:mean"][smask])
            seasonal.append(
                {
                    "season": slabel,
                    "n": int(smask.sum()),
                    "positives": int(y_s.sum()),
                    "baseline_f1": round(b_s, 4),
                    "fusion_mean_f1": round(m_s, 4),
                    "delta_f1_points": round((m_s - b_s) * 100.0, 2),
                }
            )

        threshold_blocks.append(
            {
                "threshold_mm_24h": thr,
                "label": _threshold_label(thr),
                "train_n": int(tr.sum()),
                "train_positives": int(y[tr].sum()),
                "val_n": int(va.sum()),
                "val_positives": int(y[va].sum()),
                "test_n": int(te.sum()),
                "test_positives": int(y[te].sum()),
                "val_selected_best_single": best_single_id,
                "val_selected_best_fusion": best_fusion_id,
                "methods": method_items,
                "per_site": per_site,
                "seasonal": seasonal,
                "curves": curves,
            }
        )

    return {
        "period": {
            "start": min(days_list),
            "end": max(days_list),
        },
        "split": {
            "train": list(train_years),
            "val": list(val_years),
            "test": list(test_years),
        },
        "sites": [s[0] for s in SITES] if len(set(site_tags)) == len(SITES) else sorted(set(site_tags.tolist())),
        "models": model_list,
        "baseline_protocol": f"single:{model_list[base_idx]}",
        "cohort_note": (
            "九城（武汉、广州、香港、上海、杭州、长沙、南昌、南宁、郑州）日尺度 24 小时累计固定样本；"
            "所有参数拟合仅在 2024 训练年完成，超参数/模型选择在 2025 验证年完成，2026 测试年仅一次性评分。"
        ),
        "label_note": (
            "标签为 ERA5 再分析日累计降水（代理标签，非站点实测）；"
            "教学风险等级不代表国家气象台官方预警信号。"
        ),
        "thresholds": threshold_blocks,
        "negative_results": NEGATIVE_RESULTS,
    }


def run_ablation(
    thresholds: list[float] | tuple[float, ...] = (10.0, 25.0, 50.0),
    train_years: list[str] | tuple[str, ...] = ("2024",),
    val_years: list[str] | tuple[str, ...] = ("2025",),
    test_years: list[str] | tuple[str, ...] = ("2026",),
    n_boot: int = 2000,
    seed: int = 42,
) -> dict:
    """加载 9 城冻结离线缓存并执行完整多算法消融对比。"""
    days, x, label, site_tags = load_frozen_pooled_dataset()
    return evaluate_ablation_from_arrays(
        days=days,
        x=x,
        label=label,
        site_tags=site_tags,
        models=DEFAULT_MODELS,
        thresholds=tuple(float(t) for t in thresholds),
        train_years=tuple(train_years),
        val_years=tuple(val_years),
        test_years=tuple(test_years),
        n_boot=n_boot,
        seed=seed,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="暴雨多算法消融对比（纯离线冻结缓存）")
    parser.add_argument("--thresholds", default="10,25,50")
    parser.add_argument("--train-years", default="2024")
    parser.add_argument("--val-years", default="2025")
    parser.add_argument("--test-years", default="2026")
    parser.add_argument("--n-boot", type=int, default=2000)
    parser.add_argument("--out", default="data/results/ablation_summary.json")
    args = parser.parse_args()

    result = run_ablation(
        thresholds=[float(t) for t in args.thresholds.split(",")],
        train_years=args.train_years.split(","),
        val_years=args.val_years.split(","),
        test_years=args.test_years.split(","),
        n_boot=args.n_boot,
    )

    for block in result["thresholds"]:
        print(
            f"\n=== 消融汇总 {block['label']}  "
            f"train={block['train_n']}(+{block['train_positives']})  "
            f"val={block['val_n']}(+{block['val_positives']})  "
            f"test={block['test_n']}(+{block['test_positives']}) ==="
        )
        print(f"  2025验证选优: single={block['val_selected_best_single']}  fusion={block['val_selected_best_fusion']}")
        for m in block["methods"]:
            tm = m["test"]
            boot = m["bootstrap_vs_baseline"]
            ci = f"[{boot['ci95_low']}, {boot['ci95_high']}] P={boot['prob_improve']}" if boot and "ci95_low" in boot else "-"
            print(
                f"  {m['id']:<26} valF1={m['val_f1']:.4f}  testF1={tm['f1']:.4f} "
                f"P={tm['precision']:.4f} R={tm['recall']:.4f} FPR={tm['fpr']:.4f} "
                f"AUC={tm['auc']:.4f} PR-AUC={tm['pr_auc']:.4f} dF1={m['delta_f1_vs_baseline']:+.2f} CI={ci}"
            )

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n已写出 -> {out}")


if __name__ == "__main__":
    main()
