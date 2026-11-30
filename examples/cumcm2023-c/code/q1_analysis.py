from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np
from scipy.stats import rankdata, spearmanr

plt.rcParams["font.family"] = "Microsoft YaHei"
plt.rcParams["axes.unicode_minus"] = False
fm.fontManager.addfont(r"C:\Windows\Fonts\msyh.ttc")

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"

START = date(2020, 7, 1)
END = date(2023, 6, 30)
PACKAGE_RE = re.compile(r"(份|袋|盒|个|朵)")


def dates_between(start: date, end: date) -> list[date]:
    out = []
    d = start
    while d <= end:
        out.append(d)
        d += timedelta(days=1)
    return out


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def fmt(x: float) -> str:
    return "" if not np.isfinite(x) else f"{x:.8f}"


def corr(x: np.ndarray, y: np.ndarray) -> float:
    if np.std(x) == 0 or np.std(y) == 0:
        return float("nan")
    return float(spearmanr(x, y).statistic)


def rank_corr_matrix(values: np.ndarray) -> np.ndarray:
    ranked = np.apply_along_axis(rankdata, 0, values)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.corrcoef(ranked, rowvar=False)


def residualize(values: np.ndarray, dates: list[date]) -> np.ndarray:
    # Intercept + weekday dummies + month dummies + linear trend.
    weekday = np.array([d.weekday() for d in dates])
    month = np.array([d.month for d in dates])
    trend = np.linspace(-1.0, 1.0, len(dates))
    x = [np.ones(len(dates))]
    x.extend([(weekday == k).astype(float) for k in range(1, 7)])
    x.extend([(month == k).astype(float) for k in range(2, 13)])
    x.append(trend)
    design = np.column_stack(x)
    beta, *_ = np.linalg.lstsq(design, values, rcond=None)
    return values - design @ beta


def heatmap(ax, matrix: np.ndarray, labels: list[str], title: str, vmin=-1, vmax=1):
    image = ax.imshow(matrix, cmap="coolwarm", vmin=vmin, vmax=vmax, aspect="auto")
    ax.set_xticks(range(len(labels)), labels, rotation=45, ha="right", fontsize=8)
    ax.set_yticks(range(len(labels)), labels, fontsize=8)
    ax.set_title(title)
    for i in range(len(labels)):
        for j in range(len(labels)):
            if np.isfinite(matrix[i, j]):
                ax.text(j, i, f"{matrix[i, j]:.2f}", ha="center", va="center", fontsize=7)
    return image


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    FIGURES.mkdir(exist_ok=True)

    item_rows = read_csv(DATA / "附件1.csv")
    items = {r["单品编码"]: r for r in item_rows}
    item_ids = list(items)
    categories = sorted({r["分类名称"] for r in item_rows})
    item_category = {code: r["分类名称"] for code, r in items.items()}
    item_name = {code: r["单品名称"] for code, r in items.items()}
    item_package = {code: bool(PACKAGE_RE.search(r["单品名称"] or "")) for code, r in items.items()}

    all_dates = dates_between(START, END)
    sales_rows = read_csv(DATA / "附件2.csv")
    daily_item = defaultdict(float)
    daily_item_rows = defaultdict(int)
    seen_dates = set()
    for r in sales_rows:
        d = datetime.strptime(r["销售日期"].split(" ")[0], "%Y-%m-%d").date()
        seen_dates.add(d)
        code = r["单品编码"]
        qty = float(r["销量(千克)"])
        daily_item[(d, code)] += qty
        daily_item_rows[(d, code)] += 1
    missing_dates = sorted(set(all_dates) - seen_dates)
    valid_dates = [d for d in all_dates if d in seen_dates]
    date_index = {d: i for i, d in enumerate(valid_dates)}

    values = np.zeros((len(valid_dates), len(item_ids)), dtype=float)
    item_index = {code: i for i, code in enumerate(item_ids)}
    for (d, code), qty in daily_item.items():
        if d in date_index and code in item_index:
            values[date_index[d], item_index[code]] = qty

    category_values = np.zeros((len(valid_dates), len(categories)), dtype=float)
    category_index = {name: i for i, name in enumerate(categories)}
    for j, code in enumerate(item_ids):
        category_values[:, category_index[item_category[code]]] += values[:, j]

    raw_item_corr = rank_corr_matrix(values)
    raw_category_corr = rank_corr_matrix(category_values)
    adjusted_item = residualize(values, valid_dates)
    adjusted_category = residualize(category_values, valid_dates)
    adjusted_item_corr = np.corrcoef(adjusted_item, rowvar=False)
    adjusted_category_corr = np.corrcoef(adjusted_category, rowvar=False)

    # Summary statistics at item and category level.
    item_summary = []
    for j, code in enumerate(item_ids):
        x = values[:, j]
        positive = x[x > 0]
        item_summary.append({
            "单品编码": code,
            "单品名称": item_name[code],
            "分类名称": item_category[code],
            "包装商品标记": int(item_package[code]),
            "有效天数": len(valid_dates),
            "有销量天数": int(np.count_nonzero(x)),
            "零销量比例": fmt(float(np.mean(x == 0))),
            "日均净销量": fmt(float(np.mean(x))),
            "日销量中位数": fmt(float(np.median(x))),
            "非零日均销量": fmt(float(np.mean(positive)) if len(positive) else float("nan")),
            "日销量标准差": fmt(float(np.std(x, ddof=1))),
            "日销量P90": fmt(float(np.quantile(x, 0.90))),
            "日销量P95": fmt(float(np.quantile(x, 0.95))),
            "总净销量": fmt(float(np.sum(x))),
        })
    category_summary = []
    for k, name in enumerate(categories):
        x = category_values[:, k]
        category_summary.append({
            "分类名称": name,
            "有效天数": len(valid_dates),
            "有销量天数": int(np.count_nonzero(x)),
            "零销量比例": fmt(float(np.mean(x == 0))),
            "日均净销量": fmt(float(np.mean(x))),
            "日销量中位数": fmt(float(np.median(x))),
            "日销量标准差": fmt(float(np.std(x, ddof=1))),
            "日销量P90": fmt(float(np.quantile(x, 0.90))),
            "日销量P95": fmt(float(np.quantile(x, 0.95))),
            "总净销量": fmt(float(np.sum(x))),
        })

    write_csv(RESULTS / "q1_item_summary.csv", list(item_summary[0]), item_summary)
    write_csv(RESULTS / "q1_category_summary.csv", list(category_summary[0]), category_summary)

    category_corr_rows = []
    for i, a in enumerate(categories):
        for j, b in enumerate(categories):
            category_corr_rows.append({
                "品类A": a,
                "品类B": b,
                "原始Spearman": fmt(float(raw_category_corr[i, j])),
                "季节调整后Pearson": fmt(float(adjusted_category_corr[i, j])),
            })
    write_csv(RESULTS / "q1_category_correlations.csv", list(category_corr_rows[0]), category_corr_rows)

    def pair_rows(matrix: np.ndarray, metric: str, top_n: int = 30):
        pairs = []
        for i in range(len(item_ids)):
            for j in range(i + 1, len(item_ids)):
                value = matrix[i, j]
                if np.isfinite(value):
                    pairs.append((abs(value), value, i, j))
        pairs.sort(reverse=True)
        return [{
            "排名": rank,
            "单品A编码": item_ids[i],
            "单品A名称": item_name[item_ids[i]],
            "单品A品类": item_category[item_ids[i]],
            "单品B编码": item_ids[j],
            "单品B名称": item_name[item_ids[j]],
            "单品B品类": item_category[item_ids[j]],
            metric: fmt(float(value)),
        } for rank, (_, value, i, j) in enumerate(pairs[:top_n], 1)]

    raw_pairs = pair_rows(raw_item_corr, "原始Spearman")
    adjusted_pairs = pair_rows(adjusted_item_corr, "季节调整后Pearson")
    write_csv(RESULTS / "q1_top_item_pairs_raw.csv", list(raw_pairs[0]), raw_pairs)
    write_csv(RESULTS / "q1_top_item_pairs_adjusted.csv", list(adjusted_pairs[0]), adjusted_pairs)

    lag_rows = []
    for i, a in enumerate(categories):
        for j in range(i + 1, len(categories)):
            b = categories[j]
            candidates = []
            for lag in range(1, 8):
                # Positive lag: A on day t and B on day t+lag.
                value = corr(adjusted_category[:-lag, i], adjusted_category[lag:, j])
                candidates.append((abs(value), value, lag))
            _, value, lag = max(candidates)
            lag_rows.append({
                "品类A": a,
                "品类B": b,
                "最佳正滞后天数": lag,
                "季节调整后最大绝对滞后相关": fmt(float(value)),
            })
    write_csv(RESULTS / "q1_category_lag_correlations.csv", list(lag_rows[0]), lag_rows)

    # Figure 1: category distributions.
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.boxplot([category_values[:, k] for k in range(len(categories))], tick_labels=categories, showfliers=False)
    ax.set_title("问题1：各品类日净销量分布（有效日期）")
    ax.set_ylabel("日净销量（千克）")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIGURES / "q1_category_distributions.png", dpi=180)
    plt.close(fig)

    # Figure 2: raw and adjusted category heatmaps.
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))
    heatmap(axes[0], raw_category_corr, categories, "原始 Spearman 相关")
    heatmap(axes[1], adjusted_category_corr, categories, "控制星期、月份、趋势后的相关")
    fig.suptitle("问题1：品类关联关系")
    fig.tight_layout()
    fig.savefig(FIGURES / "q1_category_correlation_heatmaps.png", dpi=180)
    plt.close(fig)

    # Figure 3: top adjusted item pairs as a compact heatmap.
    selected = []
    for row in adjusted_pairs[:12]:
        selected.extend([row["单品A编码"], row["单品B编码"]])
    selected = list(dict.fromkeys(selected))[:18]
    selected_idx = [item_index[x] for x in selected]
    selected_labels = [item_name[x][:12] for x in selected]
    selected_matrix = adjusted_item_corr[np.ix_(selected_idx, selected_idx)]
    fig, ax = plt.subplots(figsize=(11, 9))
    heatmap(ax, selected_matrix, selected_labels, "季节调整后单品关联（高绝对相关单品集合）")
    fig.tight_layout()
    fig.savefig(FIGURES / "q1_top_item_adjusted_heatmap.png", dpi=180)
    plt.close(fig)

    # A small JSON result is convenient for evidence registration and review.
    upper = raw_category_corr[np.triu_indices(len(categories), k=1)]
    adjusted_upper = adjusted_category_corr[np.triu_indices(len(categories), k=1)]
    metrics = {
        "data_rows_attachment2": len(sales_rows),
        "all_dates": len(all_dates),
        "valid_dates": len(valid_dates),
        "missing_dates": [d.isoformat() for d in missing_dates],
        "items_in_catalog": len(item_ids),
        "items_with_positive_sales": int(np.sum(np.sum(values, axis=0) != 0)),
        "categories": categories,
        "category_raw_spearman_min": float(np.min(upper)),
        "category_raw_spearman_max": float(np.max(upper)),
        "category_adjusted_corr_min": float(np.min(adjusted_upper)),
        "category_adjusted_corr_max": float(np.max(adjusted_upper)),
        "top_raw_item_pair": raw_pairs[0],
        "top_adjusted_item_pair": adjusted_pairs[0],
    }
    with (RESULTS / "q1_key_metrics.json").open("w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print("Wrote q1 results and figures.")


if __name__ == "__main__":
    main()
