# Copyright (c) 2026 谢文瀚(Wenhan Xie)、周嘉诣(Yijia Chou). All Rights Reserved.
# 版权所有，保留所有权利。仅限课程考核评阅，详见 LICENSE / Course evaluation only; see LICENSE.

import json
from pathlib import Path
from threading import Lock

from ..schemas import (
    AblationSummaryOut,
    ExperimentDetail,
    ExperimentListItem,
    LatestPredictionsOut,
    MetricBundle,
    ModelAblationOut,
)

POOLED_PATH = Path(__file__).resolve().parents[3] / "data" / "results" / "pooled.json"
ABLATION_PATH = Path(__file__).resolve().parents[3] / "data" / "results" / "ablation_summary.json"
MODEL_ABLATION_PATH = Path(__file__).resolve().parents[3] / "data" / "results" / "model_ablation_summary.json"
LATEST_PREDICTIONS_PATH = Path(__file__).resolve().parents[3] / "data" / "results" / "latest_predictions.json"

LABEL_NOTE = (
    "标签为 ERA5 再分析日累计降水（代理标签，非站点实测）；"
    "教学风险等级不代表国家气象台官方预警信号。"
)

_cache_lock = Lock()
_cache_mtime: float | None = None
_cache_data: list[dict] | None = None

_ablation_lock = Lock()
_ablation_mtime: float | None = None
_ablation_data: dict | None = None


def _load() -> list[dict]:
    """解析并缓存 pooled.json，文件 mtime 变化时才重新读取。"""
    global _cache_mtime, _cache_data
    if not POOLED_PATH.exists():
        return []
    mtime = POOLED_PATH.stat().st_mtime
    with _cache_lock:
        if _cache_data is None or _cache_mtime != mtime:
            with POOLED_PATH.open("r", encoding="utf-8") as f:
                _cache_data = json.load(f)
            _cache_mtime = mtime
        return _cache_data


def _version(threshold: float) -> str:
    return f"{int(threshold)}mm"


def list_experiments() -> list[ExperimentListItem]:
    result = []
    for item in _load():
        pooled = item["pooled"]
        result.append(
            ExperimentListItem(
                version=_version(item["threshold_mm_24h"]),
                threshold_mm=item["threshold_mm_24h"],
                test_years=item["test_years"],
                n=pooled["n"],
                positives=pooled["positives"],
                delta_f1=item.get("delta_f1_points"),
            )
        )
    return result


def get_experiment(version: str) -> ExperimentDetail | None:
    for item in _load():
        if _version(item["threshold_mm_24h"]) != version:
            continue
        pooled = item["pooled"]
        b = pooled["baseline"]
        f = pooled["fusion"]
        boot = item.get("bootstrap", {})

        def bundle(m: dict) -> MetricBundle:
            c = m["confusion"]
            return MetricBundle(
                precision=m["precision"],
                recall=m["recall"],
                fpr=m["fpr"],
                f1=m["f1"],
                auc=m["auc"],
                tp=c["tp"],
                fp=c["fp"],
                fn=c["fn"],
                tn=c["tn"],
            )

        return ExperimentDetail(
            version=_version(item["threshold_mm_24h"]),
            threshold_mm=item["threshold_mm_24h"],
            test_years=item["test_years"],
            sites=item["sites"],
            n=pooled["n"],
            positives=pooled["positives"],
            baseline=bundle(b),
            fusion=bundle(f),
            delta_f1=item.get("delta_f1_points", 0.0),
            bootstrap_interval=[boot.get("ci95_low", 0.0), boot.get("ci95_high", 0.0)],
            p_improve=boot.get("prob_improve", 0.0),
            label_note=LABEL_NOTE,
        )
    return None


def _load_ablation() -> dict | None:
    """解析并缓存 ablation_summary.json，文件 mtime 变化时才重新读取。"""
    global _ablation_mtime, _ablation_data
    if not ABLATION_PATH.exists():
        return None
    mtime = ABLATION_PATH.stat().st_mtime
    with _ablation_lock:
        if _ablation_data is None or _ablation_mtime != mtime:
            with ABLATION_PATH.open("r", encoding="utf-8") as f:
                raw = json.load(f)
            cleaned_blocks = []
            for blk in raw.get("thresholds", []):
                cleaned_blocks.append({k: v for k, v in blk.items() if k != "curves"})
            _ablation_data = {**raw, "thresholds": cleaned_blocks}
            _ablation_mtime = mtime
        return _ablation_data


def get_ablation_summary() -> AblationSummaryOut | None:
    raw = _load_ablation()
    if raw is None:
        return None
    return AblationSummaryOut(**raw)


_extra_lock = Lock()
_extra_cache: dict[str, tuple[float, dict]] = {}


def _load_json_cached(path: Path) -> dict | None:
    if not path.exists():
        return None
    key = str(path)
    mtime = path.stat().st_mtime
    with _extra_lock:
        cached = _extra_cache.get(key)
        if cached is None or cached[0] != mtime:
            with path.open("r", encoding="utf-8") as f:
                _extra_cache[key] = (mtime, json.load(f))
        return _extra_cache[key][1]


def get_model_ablation_summary() -> ModelAblationOut | None:
    raw = _load_json_cached(MODEL_ABLATION_PATH)
    if raw is None:
        return None
    return ModelAblationOut(**raw)


def get_latest_predictions() -> LatestPredictionsOut | None:
    raw = _load_json_cached(LATEST_PREDICTIONS_PATH)
    if raw is None:
        return None
    return LatestPredictionsOut(**raw)
