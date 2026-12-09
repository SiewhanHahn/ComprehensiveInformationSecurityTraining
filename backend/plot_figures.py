"""读取冻结消融汇总 JSON，离线生成 6 张论文级 300 DPI 中文图表。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

# 全局论文排版与中文字体配置
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["axes.facecolor"] = "white"
plt.rcParams["savefig.facecolor"] = "white"

CURVE_ORDER = [
    "single:ecmwf_ifs025",
    "single:gfs_global",
    "single:icon_global",
    "single:gem_global",
    "fusion:mean",
    "fusion:skill_weighted",
    "fusion:logistic_stacking",
]

SHORT_LABELS = {
    "single:ecmwf_ifs025": "ECMWF (基线)",
    "single:gfs_global": "GFS",
    "single:icon_global": "ICON",
    "single:gem_global": "GEM",
    "fusion:mean": "四模式等权均值",
    "fusion:median": "四模式中位数",
    "fusion:trimmed_mean": "四模式去极值均值",
    "fusion:skill_weighted": "训练集技能加权",
    "fusion:logistic_stacking": "Logistic Stacking",
}

STYLE_MAP = {
    "single:ecmwf_ifs025": {"color": "#1F2937", "ls": "--", "lw": 1.8},
    "single:gfs_global": {"color": "#9CA3AF", "ls": ":", "lw": 1.5},
    "single:icon_global": {"color": "#64748B", "ls": "-.", "lw": 1.5},
    "single:gem_global": {"color": "#CBD5E1", "ls": ":", "lw": 1.5},
    "fusion:mean": {"color": "#007AFF", "ls": "-", "lw": 2.4},
    "fusion:skill_weighted": {"color": "#10B981", "ls": "-", "lw": 2.2},
    "fusion:logistic_stacking": {"color": "#AF52DE", "ls": "-", "lw": 2.2},
}


def _block_map(data: dict) -> dict[float, dict]:
    return {float(b["threshold_mm_24h"]): b for b in data["thresholds"]}


def plot_roc_comparison(blocks: dict[float, dict], out_dir: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.6), dpi=300)
    for ax, thr in zip(axes, (10.0, 25.0)):
        blk = blocks[thr]
        by_id = {m["id"]: m for m in blk["methods"]}
        curves = blk["curves"]
        for mid in CURVE_ORDER:
            pts = np.asarray(curves[mid]["roc"], dtype=float)
            st = STYLE_MAP[mid]
            auc_val = by_id[mid]["test"]["auc"]
            ax.plot(
                pts[:, 0],
                pts[:, 1],
                label=f"{SHORT_LABELS[mid]} (AUC={auc_val:.4f})",
                color=st["color"],
                linestyle=st["ls"],
                linewidth=st["lw"],
            )
        ax.plot([0, 1], [0, 1], color="#D1D5DB", linestyle="--", linewidth=1.0, label="随机基准 (AUC=0.5000)")
        ax.set_title(f"{int(thr)} mm/24h 阈值（n={blk['test_n']}，正类={blk['test_positives']}）", fontsize=11.5, fontweight="bold", pad=10)
        ax.set_xlabel("假正例率 (FPR)", fontsize=10.5)
        ax.set_ylabel("真正例率 / 召回率 (TPR)", fontsize=10.5)
        ax.set_xlim(-0.02, 1.02)
        ax.set_ylim(-0.02, 1.02)
        ax.grid(True, linestyle=":", alpha=0.55)
        ax.legend(loc="lower right", fontsize=8.3, frameon=True, facecolor="white", framealpha=0.92)
    fig.suptitle("九城 2026 测试集多算法 ROC 曲线对比（24h 提前量 · ERA5 代理标签）", fontsize=13, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(out_dir / "roc_comparison.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_pr_comparison(blocks: dict[float, dict], out_dir: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.6), dpi=300)
    for ax, thr in zip(axes, (10.0, 25.0)):
        blk = blocks[thr]
        by_id = {m["id"]: m for m in blk["methods"]}
        curves = blk["curves"]
        prevalence = blk["test_positives"] / blk["test_n"]
        for mid in CURVE_ORDER:
            pts = np.asarray(curves[mid]["pr"], dtype=float)
            st = STYLE_MAP[mid]
            pr_val = by_id[mid]["test"]["pr_auc"]
            ax.plot(
                pts[:, 0],
                pts[:, 1],
                label=f"{SHORT_LABELS[mid]} (PR-AUC={pr_val:.4f})",
                color=st["color"],
                linestyle=st["ls"],
                linewidth=st["lw"],
            )
        ax.axhline(prevalence, color="#D1D5DB", linestyle="--", linewidth=1.1, label=f"正类占比 ({prevalence:.3f})")
        ax.set_title(f"{int(thr)} mm/24h 阈值（正类={blk['test_positives']}/{blk['test_n']}）", fontsize=11.5, fontweight="bold", pad=10)
        ax.set_xlabel("召回率 (Recall)", fontsize=10.5)
        ax.set_ylabel("精确率 (Precision)", fontsize=10.5)
        ax.set_xlim(-0.02, 1.02)
        ax.set_ylim(0.0, 1.04)
        ax.grid(True, linestyle=":", alpha=0.55)
        ax.legend(loc="lower left", fontsize=8.3, frameon=True, facecolor="white", framealpha=0.92)
    fig.suptitle("九城 2026 测试集多算法精确率-召回率（PR）曲线对比", fontsize=13, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(out_dir / "pr_comparison.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_confusion_matrices(blocks: dict[float, dict], out_dir: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(11.2, 9.2), dpi=300)
    panels = [
        (0, 0, 10.0, "single:ecmwf_ifs025", "10mm/24h · 基线 ECMWF 单模式"),
        (0, 1, 10.0, "fusion:mean", "10mm/24h · 四模式等权融合"),
        (1, 0, 25.0, "single:ecmwf_ifs025", "25mm/24h · 基线 ECMWF 单模式"),
        (1, 1, 25.0, "fusion:mean", "25mm/24h · 四模式等权融合"),
    ]
    for r, c, thr, mid, title in panels:
        ax = axes[r][c]
        m = {item["id"]: item for item in blocks[thr]["methods"]}[mid]["test"]
        cm = m["confusion"]
        # 行：真实(负类=0, 正类=1)；列：预测(负类=0, 正类=1)
        mat = np.array([[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]], dtype=float)
        row_pct = mat / mat.sum(axis=1, keepdims=True) * 100.0
        im = ax.imshow(row_pct, cmap="Blues", vmin=0.0, vmax=100.0)
        cell_names = [["TN", "FP"], ["FN", "TP"]]
        for i in range(2):
            for j in range(2):
                val = int(mat[i, j])
                pct = row_pct[i, j]
                txt_color = "white" if pct > 55.0 else "#111827"
                ax.text(
                    j,
                    i,
                    f"{cell_names[i][j]} = {val}\n({pct:.1f}%)",
                    ha="center",
                    va="center",
                    color=txt_color,
                    fontsize=10.5,
                    fontweight="bold",
                )
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["预测未达标 (0)", "预测达标 (1)"], fontsize=9.5)
        ax.set_yticks([0, 1])
        ax.set_yticklabels(["真实未达标 (0)", "真实达标 (1)"], fontsize=9.5)
        ax.set_title(
            f"{title}\nP={m['precision']:.4f}  R={m['recall']:.4f}  FPR={m['fpr']:.4f}  F1={m['f1']:.4f}",
            fontsize=10.3,
            fontweight="bold",
            pad=8,
        )
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04, label="行占比 (%)")
    fig.suptitle("九城 2026 测试集混淆矩阵对比（n=2,403）", fontsize=13.5, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(out_dir / "confusion_matrices.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_bootstrap_delta_f1(blocks: dict[float, dict], out_dir: Path) -> None:
    fusion_ids = [
        "fusion:mean",
        "fusion:median",
        "fusion:trimmed_mean",
        "fusion:skill_weighted",
        "fusion:logistic_stacking",
    ]
    thr_list = [10.0, 25.0, 50.0]
    fig, axes = plt.subplots(1, 3, figsize=(16.5, 4.9), dpi=300, sharey=True)
    y_pos = np.arange(len(fusion_ids))[::-1]

    for ax, thr in zip(axes, thr_list):
        blk = blocks[thr]
        by_id = {m["id"]: m for m in blk["methods"]}
        deltas, low_err, high_err, probs, colors = [], [], [], [], []
        for mid in fusion_ids:
            m = by_id[mid]
            d = float(m["delta_f1_vs_baseline"])
            b = m.get("bootstrap_vs_baseline") or {}
            lo = float(b.get("ci95_low", d))
            hi = float(b.get("ci95_high", d))
            p = b.get("prob_improve", 0.0)
            deltas.append(d)
            low_err.append(max(0.0, d - lo))
            high_err.append(max(0.0, hi - d))
            probs.append(p)
            if lo > 0:
                colors.append("#059669")
            elif d >= 0:
                colors.append("#2563EB")
            else:
                colors.append("#DC2626")

        ax.axvline(0.0, color="#6B7280", linestyle="--", linewidth=1.2)
        for yp, d, le, he, col, p in zip(y_pos, deltas, low_err, high_err, colors, probs):
            ax.errorbar(
                d,
                yp,
                xerr=[[le], [he]],
                fmt="o",
                color=col,
                ecolor=col,
                elinewidth=2.0,
                capsize=4,
                markersize=6.5,
            )
            ax.text(
                d + he + 0.8,
                yp,
                f"{d:+.2f} (P={p:.3f})",
                va="center",
                ha="left",
                fontsize=8.3,
                color="#1F2937",
            )
        lo_bound = min(d - le for d, le in zip(deltas, low_err))
        hi_bound = max(d + he for d, he in zip(deltas, high_err))
        span = max(8.0, hi_bound - lo_bound)
        ax.set_xlim(min(-4.0, lo_bound - 0.08 * span), hi_bound + 0.42 * span)
        ax.set_yticks(y_pos)
        ax.set_yticklabels([SHORT_LABELS[mid] for mid in fusion_ids], fontsize=9.8)
        ax.set_xlabel("相对 ECMWF 基线 ΔF1（百分点，95% 自举区间）", fontsize=9.8)
        ax.set_title(f"{int(thr)} mm/24h（正类={blk['test_positives']}）", fontsize=11.0, fontweight="bold", pad=8)
        ax.grid(True, axis="x", linestyle=":", alpha=0.55)

    fig.suptitle("5 种融合策略相对 ECMWF 单模式基线的 ΔF1 与 2000 次自举 95% 置信区间", fontsize=13.0, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_dir / "bootstrap_delta_f1.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_per_site_f1(blocks: dict[float, dict], out_dir: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(14.4, 5.2), dpi=300, sharey=True)
    for ax, thr in zip(axes, (10.0, 25.0)):
        blk = blocks[thr]
        sites = blk["per_site"]
        labels = [f"{s['city']}\n(n+={s['positives']})" for s in sites]
        base_f1 = [s["baseline_f1"] for s in sites]
        mean_f1 = [s["fusion_mean_f1"] for s in sites]
        x = np.arange(len(sites))
        w = 0.36
        b1 = ax.bar(x - w / 2, base_f1, width=w, label="基线 ECMWF", color="#94A3B8", edgecolor="#64748B", linewidth=0.6)
        b2 = ax.bar(x + w / 2, mean_f1, width=w, label="四模式等权融合", color="#007AFF", edgecolor="#0051D5", linewidth=0.6)
        for rect in b1:
            h = rect.get_height()
            ax.text(rect.get_x() + rect.get_width() / 2, h + 0.015, f"{h:.2f}", ha="center", va="bottom", fontsize=7.6, color="#475569")
        for rect in b2:
            h = rect.get_height()
            ax.text(rect.get_x() + rect.get_width() / 2, h + 0.015, f"{h:.2f}", ha="center", va="bottom", fontsize=7.6, color="#0051D5", fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=9.0)
        ax.set_ylim(0.0, 1.05)
        ax.set_ylabel("F1 分数", fontsize=10.5)
        ax.set_title(f"{int(thr)} mm/24h 九城分站 F1 对比", fontsize=11.5, fontweight="bold", pad=10)
        ax.grid(True, axis="y", linestyle=":", alpha=0.55)
        ax.legend(loc="upper right", fontsize=9.2, frameon=True, facecolor="white")
    fig.suptitle("九个观测站城市 2026 测试集 F1 分站表现对比（每站 n=267 天）", fontsize=13.0, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_dir / "per_site_f1.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_ablation_heatmap(blocks: dict[float, dict], out_dir: Path) -> None:
    thrs = [10.0, 25.0, 50.0]
    method_order = [m["id"] for m in blocks[10.0]["methods"]]
    row_labels = [SHORT_LABELS[mid] for mid in method_order]
    col_labels = [f"{int(t)} mm/24h\n(正类={blocks[t]['test_positives']})" for t in thrs]

    f1_mat = np.zeros((len(method_order), len(thrs)), dtype=float)
    auc_mat = np.zeros((len(method_order), len(thrs)), dtype=float)
    for j, t in enumerate(thrs):
        by_id = {m["id"]: m for m in blocks[t]["methods"]}
        for i, mid in enumerate(method_order):
            f1_mat[i, j] = by_id[mid]["test"]["f1"]
            auc_mat[i, j] = by_id[mid]["test"]["auc"]

    fig, axes = plt.subplots(1, 2, figsize=(13.2, 6.2), dpi=300, sharey=True)
    panels = [
        (axes[0], f1_mat, "测试集 F1 分数热力图", "YlGnBu", 0.20, 0.85),
        (axes[1], auc_mat, "测试集 ROC-AUC 热力图", "YlOrRd", 0.92, 0.99),
    ]
    for ax, mat, title, cmap, vmin, vmax in panels:
        im = ax.imshow(mat, cmap=cmap, aspect="auto", vmin=vmin, vmax=vmax)
        ax.axhline(3.5, color="#111827", linewidth=2.2, linestyle="--")
        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                val = mat[i, j]
                mid_thresh = (vmin + vmax) * 0.56
                txt_col = "white" if val >= mid_thresh else "#111827"
                ax.text(j, i, f"{val:.4f}", ha="center", va="center", color=txt_col, fontsize=9.6, fontweight="bold")
        ax.set_xticks(range(len(thrs)))
        ax.set_xticklabels(col_labels, fontsize=9.8)
        ax.set_yticks(range(len(method_order)))
        ax.set_yticklabels(row_labels, fontsize=9.8)
        ax.set_title(title, fontsize=11.5, fontweight="bold", pad=10)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)

    fig.text(
        0.5,
        0.015,
        "注：虚线以上为 4 路单一数值模式基线，虚线以下为 5 种多源融合策略（2024 训练 / 2025 验证 / 2026 测试）",
        ha="center",
        va="bottom",
        fontsize=9.2,
        color="#374151",
    )
    fig.suptitle("9 种方案 × 3 降水阈值（10/25/50 mm）消融性能全景对比（2026 测试年）", fontsize=13.0, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0.04, 1, 0.94])
    fig.savefig(out_dir / "ablation_heatmap.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def generate_all(input_path: Path, out_dir: Path) -> list[Path]:
    data = json.loads(input_path.read_text(encoding="utf-8"))
    blocks = _block_map(data)
    out_dir.mkdir(parents=True, exist_ok=True)
    plot_roc_comparison(blocks, out_dir)
    plot_pr_comparison(blocks, out_dir)
    plot_confusion_matrices(blocks, out_dir)
    plot_bootstrap_delta_f1(blocks, out_dir)
    plot_per_site_f1(blocks, out_dir)
    plot_ablation_heatmap(blocks, out_dir)
    return [
        out_dir / "roc_comparison.png",
        out_dir / "pr_comparison.png",
        out_dir / "confusion_matrices.png",
        out_dir / "bootstrap_delta_f1.png",
        out_dir / "per_site_f1.png",
        out_dir / "ablation_heatmap.png",
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="生成多算法消融实验 300 DPI 中文图集")
    parser.add_argument("--input", default="data/results/ablation_summary.json")
    parser.add_argument("--out-dir", default="docs/figures")
    args = parser.parse_args()

    outputs = generate_all(Path(args.input), Path(args.out_dir))
    for path in outputs:
        print(f"已生成 -> {path} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
