"""模式级消融实验：为什么是四个模式（4→3 留一法、4→2 两两组合）与主导/拖后腿归因。

回答两个问题：
  1. 四模式等权融合去掉任意一个模式（4→3）或只保留两个模式（4→2）会怎样？
  2. 四个模式中，谁是主导贡献者、谁在拖后腿？主导/拖累是否随城市/季节/阈值变化？

口径与 ablation.py 完全一致（同一份 9 城冻结数据、同一自然年切分、同 10/25/50mm 阈值）：
  - 所有子集都用"等权均值 + 固定阈值"这一无参数规则，避免在测试年上挑权重；
  - 训练年 2024 只用于技能加权对照，验证年 2025 用于选优，测试年 2026 只评分一次；
  - 贡献度定义：contribution = F1(四模式) − F1(去掉该模式的 3 模式)。
    贡献度 > 0 表示该模式被去掉后变差（有贡献）；< 0 表示被去掉后反而更好（拖后腿）。
  - 自举区间对测试集按日重采样 2000 次（与 ablation.py 相同 RNG 口径）。
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path

import numpy as np

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from ablation import (  # noqa: E402
    MODEL_LABELS,
    bootstrap_delta_f1_preds,
    load_frozen_pooled_dataset,
)
from evaluate import metrics  # noqa: E402
from fusion import DEFAULT_MODELS, _f1  # noqa: E402
from pooled import SITES  # noqa: E402

SHORT_LABELS = {
    "ecmwf_ifs025": "ECMWF",
    "gfs_global": "GFS",
    "icon_global": "ICON",
    "gem_global": "GEM",
}

SEASON_ORDER = ["冬季(1-2月)", "春季(3-5月)", "夏季(6-8月)", "秋季(9月)"]


def _season(month: str) -> str:
    m = int(month)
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


def _test_block(y: np.ndarray, pred: np.ndarray, score: np.ndarray) -> dict:
    m = metrics(y, pred, score)
    return {
        "precision": round(float(m["precision"]), 4),
        "recall": round(float(m["recall"]), 4),
        "fpr": round(float(m["fpr"]), 4),
        "f1": round(float(m["f1"]), 4),
        "auc": round(float(m["auc"]), 4),
        "pr_auc": round(float(m["pr_auc"]), 4),
        "confusion": {
            "tp": int(m["confusion"]["tp"]),
            "fp": int(m["confusion"]["fp"]),
            "fn": int(m["confusion"]["fn"]),
            "tn": int(m["confusion"]["tn"]),
        },
    }


def _subset_id(models: tuple[str, ...] | list[str]) -> str:
    return "fusion:mean[" + "+".join(SHORT_LABELS.get(m, m) for m in models) + "]"


def _subset_name(models: tuple[str, ...] | list[str], dropped: list[str] | None = None) -> str:
    names = "+".join(SHORT_LABELS.get(m, m) for m in models)
    if dropped:
        return f"去掉 {'/'.join(SHORT_LABELS.get(m, m) for m in dropped)}（{len(models)} 模式等权）"
    return f"{names}（{len(models)} 模式等权）"


def _verdict(contribution: float) -> tuple[str, str]:
    """按留一法贡献度给出机械化判定（阈值 0.5 个百分点，避免把噪声当结论）。"""
    if contribution >= 0.5:
        return "contributor", "正向贡献"
    if contribution <= -0.5:
        return "drags", "拖后腿（去掉反而更好）"
    return "neutral", "影响不显著（±0.5 点内）"


def evaluate_model_ablation_from_arrays(
    days: list[str],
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
    days_arr = np.asarray(list(days), dtype=str)
    x = np.asarray(x, dtype=float)
    label = np.asarray(label, dtype=float)
    site_tags = np.asarray(site_tags, dtype=str)
    model_list = list(models or DEFAULT_MODELS)
    m_index = {m: i for i, m in enumerate(model_list)}

    years = np.array([d[:4] for d in days_arr])
    months = np.array([d[5:7] for d in days_arr])
    tr = np.isin(years, list(train_years))
    va = np.isin(years, list(val_years))
    te = np.isin(years, list(test_years))
    if not (tr.any() and va.any() and te.any()):
        raise ValueError("训练/验证/测试分段不能为空")

    full_models = tuple(model_list)
    full_scores = x[:, [m_index[m] for m in full_models]].mean(axis=1)

    threshold_blocks = []
    for thr in thresholds:
        thr = float(thr)
        y = (label >= thr).astype(float)
        if min(y[tr].sum(), y[va].sum(), y[te].sum()) == 0:
            raise ValueError(f"阈值 {thr}mm 存在无正类分段")

        full_pred_te = (full_scores[te] >= thr).astype(float)
        full_f1_te = _f1(y[te], full_pred_te)
        full_val_f1 = round(_f1(y[va], (full_scores[va] >= thr).astype(float)), 4)
        base_j = m_index.get("ecmwf_ifs025", 0)
        base_pred_te = (x[te, base_j] >= thr).astype(float)

        # 单模式
        singles = []
        for j, m in enumerate(model_list):
            pred = (x[:, j] >= thr).astype(float)
            singles.append(
                {
                    "model": m,
                    "label": SHORT_LABELS.get(m, m),
                    "full_name": MODEL_LABELS.get(m, m),
                    "val_f1": round(_f1(y[va], pred[va]), 4),
                    "test": _test_block(y[te], pred[te], x[te, j]),
                    "delta_f1_vs_four": round((_f1(y[te], pred[te]) - full_f1_te) * 100.0, 2),
                }
            )

        # 所有 2/3/4 模式子集（等权均值）
        subsets = []
        for size in (2, 3, 4):
            for combo in itertools.combinations(full_models, size):
                scores = x[:, [m_index[m] for m in combo]].mean(axis=1)
                pred_te = (scores[te] >= thr).astype(float)
                f1_te = _f1(y[te], pred_te)
                dropped = [m for m in full_models if m not in combo]
                if size == 4:
                    kind = "full"
                elif size == 3:
                    kind = "drop_one"
                else:
                    kind = "pair"
                subsets.append(
                    {
                        "id": _subset_id(combo),
                        "name": _subset_name(combo, dropped if kind == "drop_one" else None),
                        "kind": kind,
                        "size": size,
                        "models": list(combo),
                        "dropped": dropped,
                        "val_f1": round(_f1(y[va], (scores[va] >= thr).astype(float)), 4),
                        "test": _test_block(y[te], pred_te, scores[te]),
                        "delta_f1_vs_four": round((f1_te - full_f1_te) * 100.0, 2),
                        "delta_f1_vs_baseline": round((f1_te - _f1(y[te], base_pred_te)) * 100.0, 2),
                    }
                )

        # 留一法贡献度 + 自举区间（候选=去掉该模式，基线=四模式）
        leave_one_out = []
        subset_by_models = {tuple(s["models"]): s for s in subsets}
        for m in model_list:
            combo = tuple(mm for mm in full_models if mm != m)
            sub = subset_by_models[combo]
            scores = x[:, [m_index[mm] for mm in combo]].mean(axis=1)
            loo_pred = (scores[te] >= thr).astype(float)
            contribution = round((full_f1_te - _f1(y[te], loo_pred)) * 100.0, 2)
            verdict, verdict_label = _verdict(contribution)
            boot = bootstrap_delta_f1_preds(y[te], full_pred_te, loo_pred, n_boot=n_boot, seed=seed)
            leave_one_out.append(
                {
                    "model": m,
                    "label": SHORT_LABELS.get(m, m),
                    "dropped_model": m,
                    "subset_id": sub["id"],
                    "subset_models": list(combo),
                    "val_f1": sub["val_f1"],
                    "test_f1": sub["test"]["f1"],
                    "delta_f1_vs_four": sub["delta_f1_vs_four"],
                    "contribution_points": contribution,
                    "verdict": verdict,
                    "verdict_label": verdict_label,
                    "bootstrap_vs_full": boot,
                }
            )

        # 2025 验证年选优：每个规模里挑 val_f1 最高者，再看 2026 测试表现
        by_size = []
        for size in (2, 3, 4):
            cands = [s for s in subsets if s["size"] == size]
            best = max(cands, key=lambda s: (s["val_f1"], -s["test"]["f1"]))
            by_size.append(
                {
                    "size": size,
                    "id": best["id"],
                    "name": best["name"],
                    "models": best["models"],
                    "dropped": best["dropped"],
                    "val_f1": best["val_f1"],
                    "test_f1": best["test"]["f1"],
                    "delta_f1_vs_four": best["delta_f1_vs_four"],
                }
            )

        # 分站点主导模式与留一法（测试年 2026）
        site_order = []
        for s in site_tags[te]:
            if s not in site_order:
                site_order.append(str(s))
        per_site = []
        for cname in site_order:
            mask = site_tags[te] == cname
            y_s = y[te][mask]
            single_f1 = {}
            for j, m in enumerate(model_list):
                single_f1[m] = round(_f1(y_s, (x[te, j][mask] >= thr).astype(float)), 4)
            loo_s = {}
            for m in model_list:
                combo = [mm for mm in full_models if mm != m]
                sc = x[te][:, [m_index[mm] for mm in combo]].mean(axis=1)
                loo_s[m] = round(
                    (_f1(y_s, full_pred_te[mask]) - _f1(y_s, (sc[mask] >= thr).astype(float))) * 100.0, 2
                )
            best_m = max(model_list, key=lambda m: single_f1[m])
            worst_m = min(model_list, key=lambda m: single_f1[m])
            most_valuable = max(model_list, key=lambda m: loo_s[m])
            most_harmful = min(model_list, key=lambda m: loo_s[m])
            per_site.append(
                {
                    "city": cname,
                    "n": int(mask.sum()),
                    "positives": int(y_s.sum()),
                    "single_f1": single_f1,
                    "best_single_model": best_m,
                    "worst_single_model": worst_m,
                    "full_f1": round(_f1(y_s, full_pred_te[mask]), 4),
                    "baseline_f1": round(_f1(y_s, base_pred_te[mask]), 4),
                    "loo_contribution": loo_s,
                    "most_valuable_model": most_valuable,
                    "most_harmful_model": most_harmful,
                }
            )

        # 分季节
        te_months = months[te]
        te_seasons = np.array([_season(mm) for mm in te_months], dtype=str)
        per_season = []
        for slabel in SEASON_ORDER:
            mask = te_seasons == slabel
            if not mask.any():
                continue
            y_s = y[te][mask]
            single_f1 = {}
            for j, m in enumerate(model_list):
                single_f1[m] = round(_f1(y_s, (x[te, j][mask] >= thr).astype(float)), 4)
            loo_s = {}
            for m in model_list:
                combo = [mm for mm in full_models if mm != m]
                sc = x[te][:, [m_index[mm] for mm in combo]].mean(axis=1)
                loo_s[m] = round(
                    (_f1(y_s, full_pred_te[mask]) - _f1(y_s, (sc[mask] >= thr).astype(float))) * 100.0, 2
                )
            per_season.append(
                {
                    "season": slabel,
                    "n": int(mask.sum()),
                    "positives": int(y_s.sum()),
                    "single_f1": single_f1,
                    "best_single_model": max(model_list, key=lambda m: single_f1[m]),
                    "worst_single_model": min(model_list, key=lambda m: single_f1[m]),
                    "full_f1": round(_f1(y_s, full_pred_te[mask]), 4),
                    "baseline_f1": round(_f1(y_s, base_pred_te[mask]), 4),
                    "loo_contribution": loo_s,
                }
            )

        # 自动生成摘要事实（供前端/PPT 文案引用）
        by_size_lookup = {row["size"]: row for row in by_size}
        best_pair = by_size_lookup[2]
        best_triple = by_size_lookup[3]
        top_contrib = max(leave_one_out, key=lambda r: r["contribution_points"])
        worst_contrib = min(leave_one_out, key=lambda r: r["contribution_points"])
        singles_rank = sorted(singles, key=lambda s: -s["test"]["f1"])
        singles_text = " / ".join(f"{s['label']} {s['test']['f1']:.4f}" for s in singles_rank)
        findings = [
            f"四模式等权测试 F1={full_f1_te:.4f}（验证 F1={full_val_f1:.4f}）；"
            f"2025 验证集选出的最优 2 模式为 {best_pair['name']}（验证 F1={best_pair['val_f1']:.4f}，"
            f"测试 F1={best_pair['test_f1']:.4f}，较四模式 {best_pair['delta_f1_vs_four']:+.2f} 点）；"
            f"验证集选出的最优 3 模式为 {best_triple['name']}（验证 F1={best_triple['val_f1']:.4f}，"
            f"测试 F1={best_triple['test_f1']:.4f}，较四模式 {best_triple['delta_f1_vs_four']:+.2f} 点）。",
            f"留一法最大贡献：{top_contrib['label']}（去掉后 F1 变化 {top_contrib['delta_f1_vs_four']:+.2f} 点，"
            f"贡献度 {top_contrib['contribution_points']:+.2f} 点）；"
            f"最弱/拖累：{worst_contrib['label']}（去掉后 {worst_contrib['delta_f1_vs_four']:+.2f} 点，"
            f"贡献度 {worst_contrib['contribution_points']:+.2f} 点）。",
            f"单模式测试 F1 排名：{singles_text}。",
        ]

        threshold_blocks.append(
            {
                "threshold_mm_24h": thr,
                "label": _threshold_label(thr),
                "val_n": int(va.sum()),
                "val_positives": int(y[va].sum()),
                "test_n": int(te.sum()),
                "test_positives": int(y[te].sum()),
                "full": {
                    "id": _subset_id(full_models),
                    "name": _subset_name(full_models),
                    "val_f1": full_val_f1,
                    "test": _test_block(y[te], full_pred_te, full_scores[te]),
                },
                "singles": singles,
                "subsets": subsets,
                "leave_one_out": leave_one_out,
                "val_selected": {"by_size": by_size},
                "per_site": per_site,
                "per_season": per_season,
                "findings": findings,
            }
        )

    return {
        "period": {"start": min(days), "end": max(days)},
        "split": {"train": list(train_years), "val": list(val_years), "test": list(test_years)},
        "sites": [s[0] for s in SITES] if len(set(site_tags)) == len(SITES) else sorted(set(site_tags.tolist())),
        "models": model_list,
        "model_labels": {m: SHORT_LABELS.get(m, m) for m in model_list},
        "cohort_note": (
            "九城（武汉、广州、香港、上海、杭州、长沙、南昌、南宁、郑州）日尺度 24 小时累计固定样本；"
            "全部子集均为等权均值无参数规则；2025 验证年选优，2026 测试年仅评分一次。"
        ),
        "label_note": (
            "标签为 ERA5 再分析日累计降水（代理标签，非站点实测）；"
            "教学风险等级不代表国家气象台官方预警信号。"
        ),
        "contribution_note": (
            "贡献度 = F1(四模式等权) − F1(去掉该模式的 3 模式等权)，单位为百分点；"
            ">0 表示该模式有正向贡献，<0 表示去掉它反而更好（拖后腿）。"
        ),
        "thresholds": threshold_blocks,
    }


def run_model_ablation(
    thresholds: list[float] | tuple[float, ...] = (10.0, 25.0, 50.0),
    n_boot: int = 2000,
    seed: int = 42,
) -> dict:
    days, x, label, site_tags = load_frozen_pooled_dataset()
    result = evaluate_model_ablation_from_arrays(
        days=days,
        x=x,
        label=label,
        site_tags=site_tags,
        models=DEFAULT_MODELS,
        thresholds=tuple(float(t) for t in thresholds),
        n_boot=n_boot,
        seed=seed,
    )

    # 记录与 2026-09 冻结主表（ablation_summary.json）的口径核对：
    # 样本数与切分完全一致；Open-Meteo 历史归档在补采时存在小幅修订，
    # 因此把差异显式写出，所有子集比较均在同一份补采快照内完成。
    frozen_path = Path(__file__).resolve().parent.parent / "data" / "results" / "ablation_summary.json"
    refs: dict[float, dict] = {}
    if frozen_path.exists():
        try:
            frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
            for blk in frozen.get("thresholds", []):
                methods = {m["id"]: m for m in blk.get("methods", [])}
                fm = methods.get("fusion:mean")
                if fm:
                    refs[float(blk["threshold_mm_24h"])] = {
                        "source": "ablation_summary.json（2026-09 冻结主表）",
                        "fusion_mean_test_f1": fm["test"]["f1"],
                        "test_n": blk.get("test_n"),
                        "test_positives": blk.get("test_positives"),
                    }
        except (KeyError, TypeError, ValueError):
            refs = {}

    drifts = []
    for blk in result["thresholds"]:
        ref = refs.get(float(blk["threshold_mm_24h"]))
        if ref:
            drift = round((blk["full"]["test"]["f1"] - ref["fusion_mean_test_f1"]) * 100.0, 2)
            blk["frozen_reference"] = {**ref, "f1_drift_points": drift}
            drifts.append(drift)
    result["data_provenance_note"] = (
        "本页全部子集（4 单模式、4→3 留一法、4→2 两两组合、4 模式）均来自同一份 2026-12 补采快照"
        "（与冻结主表相同的 9 城、2024-02-01 至 2026-09-30、8,649 站日与原分块 URL 口径）。"
        "Open-Meteo 历史归档在补采时存在小幅修订，四模式等权 10mm 测试 F1 与原冻结主表 0.7900 相差 "
        f"{'+' if drifts and drifts[0] >= 0 else ''}{drifts[0] if drifts else 0.0:.2f} 点；"
        "主表 9 方法结果仍以冻结文件 ablation_summary.json 为准，模式级相对比较在同一补采快照内完成。"
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="模式级消融（4→3 留一法、4→2 两两组合、主导/拖累归因）")
    parser.add_argument("--thresholds", default="10,25,50")
    parser.add_argument("--n-boot", type=int, default=2000)
    parser.add_argument("--out", default="data/results/model_ablation_summary.json")
    args = parser.parse_args()

    result = run_model_ablation(
        thresholds=[float(t) for t in args.thresholds.split(",")],
        n_boot=args.n_boot,
    )

    for blk in result["thresholds"]:
        print(f"\n=== 模式级消融 {blk['label']}  test_n={blk['test_n']} positives={blk['test_positives']} ===")
        for row in blk["leave_one_out"]:
            boot = row["bootstrap_vs_full"]
            ci = f"[{boot.get('ci95_low')}, {boot.get('ci95_high')}]" if boot and "ci95_low" in boot else "-"
            print(
                f"  去掉 {row['label']:<5} -> 3模式 F1={row['test_f1']:.4f} "
                f"(Δvs4={row['delta_f1_vs_four']:+.2f}, 贡献={row['contribution_points']:+.2f}, {row['verdict_label']}) CI={ci}"
            )
        for size_row in blk["val_selected"]["by_size"]:
            print(
                f"  验证选优 {size_row['size']} 模式: {size_row['name']} valF1={size_row['val_f1']:.4f} "
                f"testF1={size_row['test_f1']:.4f} (Δvs4={size_row['delta_f1_vs_four']:+.2f})"
            )

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已写出 -> {out}")


if __name__ == "__main__":
    main()
