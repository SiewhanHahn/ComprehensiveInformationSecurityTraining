"""用冻结/训练好的模型对最新数据做预测（2026-10-01 起的最新观察窗）。

做法：
  - 训练口径完全复用 ablation.py：2024 训练、2025 验证、2026 测试（冻结实验期 2024-02~2026-09）。
  - 训练好的模型：
      1) 四模式等权均值（无参数）；
      2) 2024 训练集 F1 技能加权（权重仅由 2024 训练年得出）；
      3) Logistic Stacking（2024 拟合，2025 验证选 L2 与概率阈值）；
  - 把上述模型原样（不重新拟合）应用在 2026-10-01 之后的最新数据上：
      * 有 ERA5 代理标签的日期（通常滞后数日）做最新观察窗评估；
      * 最新预报日（四路 previous_day1 齐全）输出 9 城融合预测与风险等级。
  - 最新观察窗未参与任何训练/调参/测试，属于严格的时间外推检验，但样本量小，
    仅作"模型对最新数据的预测情况"展示，不替代 2026 测试年主结果。

命令行：
  python backend/latest_predictions.py --start 2026-10-01 --end 2026-12-16
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from ablation import load_frozen_pooled_dataset  # noqa: E402
from evaluate import best_threshold, fit_logistic, metrics, predict_logistic  # noqa: E402
from fusion import DEFAULT_MODELS, _f1, _to_daily  # noqa: E402
from ingest import fetch_label, fetch_precip_models  # noqa: E402
from pooled import BASE_MODEL, SITES  # noqa: E402

SHORT_LABELS = {
    "ecmwf_ifs025": "ECMWF",
    "gfs_global": "GFS",
    "icon_global": "ICON",
    "gem_global": "GEM",
}

MODEL_LABELS = {
    "ecmwf_ifs025": "ECMWF IFS",
    "gfs_global": "GFS Global",
    "icon_global": "ICON Global",
    "gem_global": "GEM Global",
}

LATEST_START = "2026-10-01"
LATEST_END = "2026-12-16"
RECENT_DAYS = 10


def _threshold_label(thr: float) -> str:
    if thr <= 10.0:
        return f"{int(thr)}mm/24h（中雨基准）"
    if thr <= 25.0:
        return f"{int(thr)}mm/24h（大雨阈值）"
    return f"{int(thr)}mm/24h（暴雨阈值·小样本探索）"


def _risk_level(values: np.ndarray) -> list[str | None]:
    """按 RAINSTORM 教学等级：>=50 ORANGE，>=25 YELLOW，>=10 BLUE，否则无等级。"""
    out: list[str | None] = []
    for v in values:
        if v >= 50.0:
            out.append("ORANGE")
        elif v >= 25.0:
            out.append("YELLOW")
        elif v >= 10.0:
            out.append("BLUE")
        else:
            out.append(None)
    return out


def _metric_or_null(y: np.ndarray, pred: np.ndarray, score: np.ndarray) -> dict:
    if len(y) == 0:
        return {"n": 0, "positives": 0, "precision": None, "recall": None, "fpr": None,
                "f1": None, "auc": None, "confusion": None}
    m = metrics(y, pred, score)
    c = m["confusion"]
    return {
        "n": int(len(y)),
        "positives": int(y.sum()),
        "precision": round(float(m["precision"]), 4),
        "recall": round(float(m["recall"]), 4),
        "fpr": round(float(m["fpr"]), 4),
        "f1": round(float(m["f1"]), 4),
        "auc": round(float(m["auc"]), 4) if m["auc"] == m["auc"] else None,
        "confusion": {"tp": int(c["tp"]), "fp": int(c["fp"]), "fn": int(c["fn"]), "tn": int(c["tn"])},
    }


def fit_frozen_models(days_train, x_train, label_train, thresholds, train_years=("2024",), val_years=("2025",)):
    """在冻结实验数据上得到训练好的参数（不触碰最新窗口）。"""
    days_arr = np.asarray(days_train, dtype=str)
    years = np.array([d[:4] for d in days_arr])
    tr = np.isin(years, list(train_years))
    va = np.isin(years, list(val_years))

    models = []
    for thr in thresholds:
        thr = float(thr)
        y_tr = (label_train[tr] >= thr).astype(float)
        y_va = (label_train[va] >= thr).astype(float)

        # 1) 2024 训练年技能加权
        skills = []
        for j in range(x_train.shape[1]):
            skills.append(_f1(y_tr, (x_train[tr, j] >= thr).astype(float)))
        skill_arr = np.asarray(skills, dtype=float)
        if skill_arr.sum() > 0:
            weights = skill_arr / skill_arr.sum()
        else:
            weights = np.ones(x_train.shape[1], dtype=float) / x_train.shape[1]

        # 2) Logistic Stacking：2024 拟合，2025 选 L2 与概率阈值
        best = {"l2": 1.0, "prob_thr": 0.5, "val_f1": -1.0, "model": None}
        for cand_l2 in (0.1, 1.0, 10.0):
            cand_model = fit_logistic(x_train[tr], y_tr, l2=cand_l2)
            val_probs = predict_logistic(cand_model, x_train[va])
            cand_thr = best_threshold(val_probs, y_va)
            cand_f1 = _f1(y_va, (val_probs >= cand_thr).astype(float))
            if cand_f1 > best["val_f1"]:
                best = {"l2": cand_l2, "prob_thr": float(cand_thr), "val_f1": cand_f1, "model": cand_model}

        models.append(
            {
                "threshold": thr,
                "skill_weights": {m: round(float(w), 4) for m, w in zip(DEFAULT_MODELS, weights)},
                "skill_weights_raw": [float(w) for w in weights],
                "stacking": {
                    "selected_l2": float(best["l2"]),
                    "prob_threshold": round(float(best["prob_thr"]), 4),
                    "feature_weights": {
                        m: round(float(w), 4)
                        for m, w in zip(DEFAULT_MODELS, best["model"]["w"][1:])
                    },
                    "intercept": round(float(best["model"]["w"][0]), 4),
                    "model": best["model"],
                },
            }
        )
    return models


def load_latest_window(sites=SITES, start: str = LATEST_START, end: str = LATEST_END, models=None):
    """读取九城最新窗口的日尺度四模式预报与 ERA5 标签（缺失最新标签日自动忽略）。"""
    model_list = list(models or DEFAULT_MODELS)
    rows: list[dict] = []
    for name, lat, lon in sites:
        raw = fetch_precip_models(lat, lon, start, end, model_list)
        lbl_raw = fetch_label(lat, lon, start, end)
        label_daily = _to_daily(lbl_raw["time"], np.array(lbl_raw["precipitation"], dtype=float))
        per_model = {}
        for m in model_list:
            series = np.array([np.nan if v is None else float(v) for v in raw[m]["precip"]], dtype=float)
            per_model[m] = _to_daily(raw[m]["time"], series)

        common = set(per_model[model_list[0]])
        for m in model_list[1:]:
            common &= set(per_model[m])
        for day in sorted(common):
            rows.append(
                {
                    "day": day,
                    "city": name,
                    "values": [per_model[m][day] for m in model_list],
                    "label": label_daily.get(day),  # None 表示 ERA5 尚未发布
                }
            )
    return rows


def build_latest_predictions(
    days_train: list[str],
    x_train: np.ndarray,
    label_train: np.ndarray,
    window_rows: list[dict],
    thresholds: tuple[float, ...] = (10.0, 25.0, 50.0),
    models: list[str] | None = None,
) -> dict:
    model_list = list(models or DEFAULT_MODELS)
    fitted = fit_frozen_models(days_train, x_train, label_train, thresholds)
    base_idx = model_list.index(BASE_MODEL)

    x = np.asarray([r["values"] for r in window_rows], dtype=float)
    w_days = [r["day"] for r in window_rows]
    w_cities = [r["city"] for r in window_rows]
    has_label = np.asarray([r["label"] is not None for r in window_rows], dtype=bool)
    label_all = np.asarray(
        [np.nan if r["label"] is None else float(r["label"]) for r in window_rows], dtype=float
    )
    labeled_days = sorted({d for d, ok in zip(w_days, has_label) if ok})
    forecast_days = sorted(set(w_days))
    latest_day = forecast_days[-1] if forecast_days else None
    latest_label_day = labeled_days[-1] if labeled_days else None

    threshold_blocks = []
    for fit in fitted:
        thr = fit["threshold"]
        y_all = (label_all >= thr).astype(float)
        y_eval = y_all[has_label]
        x_eval = x[has_label]

        mean_all = x.mean(axis=1)
        skill_w = np.asarray(fit["skill_weights_raw"], dtype=float)
        skill_all = x @ skill_w
        stack_prob_all = predict_logistic(fit["stacking"]["model"], x)

        method_specs = [
            ("baseline:ecmwf", "ECMWF IFS 单模式（基线）", (x[:, base_idx] >= thr).astype(float), x[:, base_idx], {}),
            ("fusion:mean", "四模式等权均值", (mean_all >= thr).astype(float), mean_all, {}),
            ("fusion:skill_weighted", "2024 技能加权", (skill_all >= thr).astype(float), skill_all,
             {"weights": fit["skill_weights"]}),
            ("fusion:logistic_stacking", "Logistic Stacking（2024 拟合 / 2025 调参）",
             (stack_prob_all >= fit["stacking"]["prob_threshold"]).astype(float), stack_prob_all,
             {"feature_weights": fit["stacking"]["feature_weights"],
              "prob_threshold": fit["stacking"]["prob_threshold"]}),
        ]
        method_items = []
        for mid, name, pred_all, score_all, params in method_specs:
            m = _metric_or_null(y_eval, pred_all[has_label], score_all[has_label])
            method_items.append(
                {
                    "id": mid,
                    "name": name,
                    "params": params,
                    "window": m,
                }
            )

        # 最新预报日（四路齐全）逐城结果
        latest_cities = []
        if latest_day:
            for i, (d, c) in enumerate(zip(w_days, w_cities)):
                if d != latest_day:
                    continue
                val = x[i]
                level = _risk_level(np.asarray([mean_all[i]]))[0]
                latest_cities.append(
                    {
                        "city": c,
                        "models": {SHORT_LABELS[m]: round(float(v), 2) for m, v in zip(model_list, val)},
                        "fused_mm": round(float(mean_all[i]), 2),
                        "skill_mm": round(float(skill_all[i]), 2),
                        "stacking_prob": round(float(stack_prob_all[i]), 4),
                        "risk_level": level,
                        "label_mm": None if not has_label[i] else round(float(label_all[i]), 2),
                    }
                )

        threshold_blocks.append(
            {
                "threshold_mm_24h": thr,
                "label": _threshold_label(thr),
                "skill_weights": fit["skill_weights"],
                "stacking": {
                    "selected_l2": fit["stacking"]["selected_l2"],
                    "prob_threshold": fit["stacking"]["prob_threshold"],
                    "feature_weights": fit["stacking"]["feature_weights"],
                    "intercept": fit["stacking"]["intercept"],
                },
                "methods": method_items,
                "latest_day_cities": latest_cities,
            }
        )

    # 最近 RECENT_DAYS 天的逐日逐城预测（供前端展示）
    tail_days = forecast_days[-RECENT_DAYS:]
    recent_days = []
    for d in reversed(tail_days):
        idxs = [i for i, day in enumerate(w_days) if day == d]
        mean_score = x.mean(axis=1)
        levels = _risk_level(mean_score)
        cities = []
        for i in idxs:
            cities.append(
                {
                    "city": w_cities[i],
                    "models": {SHORT_LABELS[m]: round(float(v), 2) for m, v in zip(model_list, x[i])},
                    "fused_mm": round(float(mean_score[i]), 2),
                    "risk_level": levels[i],
                    "label_mm": None if not has_label[i] else round(float(label_all[i]), 2),
                }
            )
        recent_days.append({"date": d, "cities": cities})

    return {
        "window": {
            "start": min(forecast_days) if forecast_days else None,
            "end": max(forecast_days) if forecast_days else None,
            "label_start": min(labeled_days) if labeled_days else None,
            "label_end": max(labeled_days) if labeled_days else None,
        },
        "latest_day": latest_day,
        "latest_label_day": latest_label_day,
        "n_labelled_city_days": int(has_label.sum()),
        "n_total_city_days": int(len(window_rows)),
        "models": model_list,
        "model_labels": {m: SHORT_LABELS.get(m, m) for m in model_list},
        "thresholds": threshold_blocks,
        "recent_days": recent_days,
        "notes": [
            "训练好的模型参数（技能权重、Stacking 系数与概率阈值）全部冻结自 2024/2025 年，不在最新数据上重新拟合。",
            "最新观察窗从 2026-10-01 开始，未参与训练、调参或 2026 测试年主结果；其间 ERA5 标签发布滞后数日，未发布标签的日期只做预测、不做评分。",
            "四模式输入为 Open-Meteo previous-runs 的 previous_day1（提前 24 小时签发）日累计降水；ERA5 仅为代理标签，非站点实测。",
            "风险等级为教学等级（>=10 BLUE、>=25 YELLOW、>=50 ORANGE），不代表国家气象台官方预警信号。",
        ],
    }


def run_latest_predictions(start: str = LATEST_START, end: str = LATEST_END) -> dict:
    days_train, x_train, label_train, _ = load_frozen_pooled_dataset()
    window_rows = load_latest_window(start=start, end=end)
    if not window_rows:
        raise RuntimeError("最新窗口没有可用的四模式完整日样本")
    return build_latest_predictions(days_train, x_train, label_train, window_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="训练好的模型对最新数据的预测（2026-10 起最新观察窗）")
    parser.add_argument("--start", default=LATEST_START)
    parser.add_argument("--end", default=LATEST_END)
    parser.add_argument("--out", default="data/results/latest_predictions.json")
    args = parser.parse_args()

    result = run_latest_predictions(start=args.start, end=args.end)
    print(
        f"最新预报日 {result['latest_day']}；最新有标签日 {result['latest_label_day']}；"
        f"观察窗 {result['window']}；有标签站日 {result['n_labelled_city_days']}/{result['n_total_city_days']}"
    )
    for blk in result["thresholds"]:
        print(f"\n=== {blk['label']} ===")
        for m in blk["methods"]:
            w = m["window"]
            print(f"  {m['id']:<26} n={w['n']} pos={w['positives']} F1={w['f1']} P={w['precision']} R={w['recall']} FPR={w['fpr']} AUC={w['auc']}")
    latest = result["thresholds"][0]["latest_day_cities"]
    if latest:
        print(f"\n最新预报日 {result['latest_day']} 逐城（等权融合 mm）：")
        for c in latest:
            print(f"  {c['city']}: {c['models']} -> {c['fused_mm']} mm ({c['risk_level']})")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已写出 -> {out}")


if __name__ == "__main__":
    main()
