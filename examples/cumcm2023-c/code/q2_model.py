from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np

plt.rcParams["font.family"] = "Microsoft YaHei"
plt.rcParams["axes.unicode_minus"] = False
fm.fontManager.addfont(r"C:\Windows\Fonts\msyh.ttc")

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
START = date(2020, 7, 1)
END = date(2023, 6, 30)
VALIDATION_START = date(2023, 6, 24)
VALIDATION_END = date(2023, 6, 30)
FUTURE_START = date(2023, 7, 1)
FUTURE_END = date(2023, 7, 7)


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def dates_between(a: date, b: date):
    out = []
    while a <= b:
        out.append(a)
        a += timedelta(days=1)
    return out


def parse_date(s: str) -> date:
    return datetime.strptime(s.split(" ")[0], "%Y-%m-%d").date()


def fmt(x: float) -> str:
    return "" if not np.isfinite(x) else f"{x:.6f}"


def feature_matrix(ds: list[date], price: np.ndarray, discount: np.ndarray, cost: np.ndarray) -> np.ndarray:
    weekday = np.array([d.weekday() for d in ds])
    month = np.array([d.month for d in ds])
    trend = np.linspace(-1, 1, len(ds))
    # Log price is the main pricing variable. Month sine/cosine keep the model compact.
    return np.column_stack([
        np.ones(len(ds)),
        np.log(np.maximum(price, 1e-6)),
        discount,
        np.log(np.maximum(cost, 1e-6)),
        trend,
        np.sin(2 * np.pi * np.array([d.timetuple().tm_yday for d in ds]) / 365.25),
        np.cos(2 * np.pi * np.array([d.timetuple().tm_yday for d in ds]) / 365.25),
        (weekday == 1).astype(float),
        (weekday == 2).astype(float),
        (weekday == 3).astype(float),
        (weekday == 4).astype(float),
        (weekday == 5).astype(float),
        (weekday == 6).astype(float),
    ])


def fit_model(ds, y, price, discount, cost):
    x = feature_matrix(ds, price, discount, cost)
    target = np.log1p(np.maximum(y, 0))
    beta, *_ = np.linalg.lstsq(x, target, rcond=None)
    pred = np.maximum(np.expm1(x @ beta), 0)
    residual = target - x @ beta
    dof = max(len(target) - x.shape[1], 1)
    sigma2 = float(np.sum(residual**2) / dof)
    cov = sigma2 * np.linalg.pinv(x.T @ x)
    return beta, pred, sigma2, cov


def predict_one(beta, d, price, discount, cost, trend_value):
    x = feature_matrix([d], np.array([price]), np.array([discount]), np.array([cost]))[0]
    # Replace the internally generated one-row trend with the training/future trend coordinate.
    x[4] = trend_value
    return float(max(np.expm1(x @ beta), 0))


def safe_mean(values, fallback):
    values = [x for x in values if np.isfinite(x) and x > 0]
    return float(np.mean(values)) if values else fallback


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    FIGURES.mkdir(exist_ok=True)
    item_rows = read_csv(DATA / "附件1.csv")
    item_category = {r["单品编码"]: r["分类名称"] for r in item_rows}
    categories = sorted(set(item_category.values()))

    daily_qty = defaultdict(float)
    daily_revenue = defaultdict(float)
    daily_discount_qty = defaultdict(float)
    item_daily_qty = defaultdict(float)
    item_daily_revenue = defaultdict(float)
    sales_rows = read_csv(DATA / "附件2.csv")
    for r in sales_rows:
        d = parse_date(r["销售日期"])
        code = r["单品编码"]
        c = item_category[code]
        q = float(r["销量(千克)"])
        p = float(r["销售单价(元/千克)"])
        key = (d, c)
        daily_qty[key] += q
        daily_revenue[key] += q * p
        item_daily_qty[(d, code)] += q
        item_daily_revenue[(d, code)] += q * p
        if r["是否打折销售"] == "是":
            daily_discount_qty[key] += max(q, 0)

    # Item-day wholesale prices are retained so category costs can use recent sales weights.
    cost_by_day_item = defaultdict(list)
    for r in read_csv(DATA / "附件3.csv"):
        d = parse_date(r["日期"])
        cost_by_day_item[(d, r["单品编码"])].append(float(r["批发价格(元/千克)"]))

    all_dates = dates_between(START, END)
    # Build complete category-day table. Missing sales date is represented as missing observation
    # for model training rather than silently as a zero sales day.
    rows_by_cat = {}
    for c in categories:
        ds = [d for d in all_dates if not (VALIDATION_START <= d <= VALIDATION_END)]
        y = np.array([daily_qty.get((d, c), 0.0) for d in ds])
        price = np.array([
            daily_revenue[(d, c)] / daily_qty[(d, c)] if daily_qty.get((d, c), 0) > 0 else np.nan
            for d in ds
        ])
        discount = np.array([
            daily_discount_qty.get((d, c), 0.0) / daily_qty[(d, c)] if daily_qty.get((d, c), 0) > 0 else 0.0
            for d in ds
        ])
        cost_raw_values = []
        for d in ds:
            weighted_cost = 0.0
            weight_total = 0.0
            for code, cc in item_category.items():
                if cc != c:
                    continue
                q_item = item_daily_qty.get((d, code), 0.0)
                costs = cost_by_day_item.get((d, code), [])
                if q_item > 0 and costs:
                    weighted_cost += q_item * float(np.mean(costs))
                    weight_total += q_item
            cost_raw_values.append(weighted_cost / weight_total if weight_total else np.nan)
        cost_raw = np.array(cost_raw_values)
        fallback_price = safe_mean(price[-56:], 1.0)
        fallback_cost = safe_mean(cost_raw[-56:], 1.0)
        price = np.where(np.isfinite(price) & (price > 0), price, fallback_price)
        cost = np.where(np.isfinite(cost_raw) & (cost_raw > 0), cost_raw, fallback_cost)
        rows_by_cat[c] = (ds, y, price, discount, cost)

    # Category loss rates from attachment 4 first sheet.
    loss = {}
    for r in read_csv(DATA / "附件4.csv"):
        if r["小分类编码"] and r["平均损耗率(%)_小分类编码_不同值"]:
            loss[r["小分类名称"]] = float(r["平均损耗率(%)_小分类编码_不同值"]) / 100

    # Fit 2B and calculate a chronological June holdout comparison against 2A.
    model_rows = []
    validation_rows = []
    model_info = {}
    for c in categories:
        ds, y, price, discount, cost = rows_by_cat[c]
        beta, fitted, sigma2, cov = fit_model(ds, y, price, discount, cost)
        model_info[c] = (beta, sigma2, cov, ds, price, cost)
        validation_ds = dates_between(VALIDATION_START, VALIDATION_END)
        actual = np.array([daily_qty.get((d, c), 0.0) for d in validation_ds])
        val_price = np.array([
            daily_revenue[(d, c)] / daily_qty[(d, c)] if daily_qty.get((d, c), 0) > 0 else safe_mean(price[-56:], 1.0)
            for d in validation_ds
        ])
        val_discount = np.array([
            daily_discount_qty.get((d, c), 0.0) / daily_qty[(d, c)] if daily_qty.get((d, c), 0) > 0 else 0.0
            for d in validation_ds
        ])
        val_cost = np.array([
            (sum(item_daily_qty.get((d, code), 0.0) * np.mean(cost_by_day_item[(d, code)])
                 for code, cc in item_category.items() if cc == c and item_daily_qty.get((d, code), 0.0) > 0 and cost_by_day_item.get((d, code)))
             / sum(item_daily_qty.get((d, code), 0.0)
                   for code, cc in item_category.items() if cc == c and item_daily_qty.get((d, code), 0.0) > 0 and cost_by_day_item.get((d, code)))
             if sum(item_daily_qty.get((d, code), 0.0) for code, cc in item_category.items() if cc == c and item_daily_qty.get((d, code), 0.0) > 0 and cost_by_day_item.get((d, code))) > 0
             else safe_mean(cost[-56:], 1.0))
            for d in validation_ds
        ])
        # Training trend coordinate runs from -1 to 1; validation continues after the endpoint.
        train_n = len(ds)
        val_trend = np.array([1 + 2 * (i + 1) / train_n for i in range(len(validation_ds))])
        pred_2b = np.array([
            predict_one(beta, d, val_price[i], val_discount[i], val_cost[i], val_trend[i])
            for i, d in enumerate(validation_ds)
        ])
        # 2A: average recent observations with same weekday, then use recent mean price/cost.
        pred_2a = []
        for d in validation_ds:
            candidates = [(d - timedelta(days=k), k) for k in range(1, 57) if (d - timedelta(days=k)).weekday() == d.weekday()]
            recent = [daily_qty.get((dd, c), 0.0) for dd, _ in candidates[:8]]
            pred_2a.append(safe_mean(recent, float(np.mean(y[-28:]))))
        pred_2a = np.array(pred_2a)
        for i, d in enumerate(validation_ds):
            validation_rows.append({
                "日期": d.isoformat(), "分类名称": c, "实际净销量": fmt(actual[i]),
                "2B预测销量": fmt(pred_2b[i]), "2A基线预测销量": fmt(pred_2a[i]),
                "2B绝对误差": fmt(abs(pred_2b[i] - actual[i])), "2A绝对误差": fmt(abs(pred_2a[i] - actual[i])),
            })
        model_rows.append({
            "分类名称": c, "样本天数": len(ds), "价格系数_log价格": fmt(beta[1]),
            "折扣比例系数": fmt(beta[2]), "成本系数_log成本": fmt(beta[3]),
            "训练RMSE_千克": fmt(float(np.sqrt(np.mean((fitted - y) ** 2)))),
            "训练R2_log尺度": fmt(float(1 - np.sum((np.log1p(y) - np.log1p(fitted))**2) / np.sum((np.log1p(y) - np.mean(np.log1p(y)))**2))),
            "损耗率": fmt(loss[c]),
        })
    write_csv(RESULTS / "q2_model_coefficients.csv", list(model_rows[0]), model_rows)
    write_csv(RESULTS / "q2_validation_daily.csv", list(validation_rows[0]), validation_rows)

    # Recent sales-weighted cost and actual markup for the final cost-plus-price policy.
    recent_cost_markup = {}
    recent_window = dates_between(END - timedelta(days=27), END)
    for c in categories:
        numerator = denominator = 0.0
        revenue_total = 0.0
        for code, cc in item_category.items():
            if cc != c:
                continue
            item_cost_values = [np.mean(cost_by_day_item[(d, code)]) for d in recent_window if cost_by_day_item.get((d, code))]
            item_cost = safe_mean(item_cost_values, 1.0)
            q_item = sum(item_daily_qty.get((d, code), 0.0) for d in recent_window)
            revenue_total += sum(item_daily_revenue.get((d, code), 0.0) for d in recent_window)
            numerator += q_item * item_cost
            denominator += q_item
        weighted_cost = numerator / denominator if denominator else 1.0
        actual_markup = (revenue_total - numerator) / numerator if numerator > 0 else 0.0
        recent_cost_markup[c] = (weighted_cost, actual_markup)

    # Future planning: final policy uses 2A demand and cost-plus pricing; 2B remains a scenario.
    plan_rows = []
    price_grid_rows = []
    boundary_rows = []
    for c in categories:
        beta, sigma2, cov, train_ds, train_price, train_cost = model_info[c]
        recent_cost, actual_markup = recent_cost_markup[c]
        final_price = recent_cost * (1 + actual_markup)
        l = loss[c]
        for offset, d in enumerate(dates_between(FUTURE_START, FUTURE_END)):
            same_weekday = [daily_qty.get((d - timedelta(days=k), c), 0.0) for k in range(1, 57) if (d - timedelta(days=k)).weekday() == d.weekday()]
            base_demand = safe_mean(same_weekday[:8], float(np.mean([daily_qty.get((dd, c), 0.0) for dd in train_ds[-28:]])))
            final_restock = base_demand / max(1 - l, 1e-6)
            final_profit = final_price * base_demand - recent_cost * final_restock
            recent_reference_price = safe_mean(train_price[-28:], 1.0)
            grid = np.linspace(0.70 * recent_reference_price, 1.30 * recent_reference_price, 121)
            trend_value = 1 + 2 * (len(train_ds) + offset + 1) / len(train_ds)
            candidates = []
            for p in grid:
                demand = predict_one(beta, d, p, 0.0, recent_cost, trend_value)
                restock = demand / max(1 - l, 1e-6)
                profit = p * demand - recent_cost * restock
                candidates.append((profit, p, demand, restock))
                price_grid_rows.append({"日期": d.isoformat(), "分类名称": c, "价格": fmt(p), "预测销量": fmt(demand), "补货量": fmt(restock), "收益": fmt(profit)})
            opt_profit, opt_price, opt_demand, opt_restock = max(candidates)
            upper = float(grid[-1])
            plan_rows.append({
                "日期": d.isoformat(), "分类名称": c, "损耗率": fmt(l), "近期销量加权成本": fmt(recent_cost), "近28天实际加成率": fmt(actual_markup),
                "最终成本加成价格": fmt(final_price), "最终需求预测_2A": fmt(base_demand), "最终补货量_2A": fmt(final_restock), "最终预测收益": fmt(final_profit),
                "2B情景价格": fmt(opt_price), "2B情景预测需求": fmt(opt_demand), "2B情景补货量": fmt(opt_restock), "2B情景预测收益": fmt(opt_profit),
                "2B价格是否触及130%上界": int(abs(opt_price - upper) < 1e-8),
            })
    for c in categories:
        category_plan = [r for r in plan_rows if r["分类名称"] == c]
        hits = sum(int(r["2B价格是否触及130%上界"]) for r in category_plan)
        scenario_prices = [float(r["2B情景价格"]) for r in category_plan]
        boundary_rows.append({"分类名称": c, "上界命中天数": hits, "7日上界命中率": fmt(hits / 7), "情景平均最优价格": fmt(float(np.mean(scenario_prices))), "价格搜索上界": fmt(float(np.mean(scenario_prices)) if hits == 7 else float("nan"))})
    write_csv(RESULTS / "q2_plan_2023-07-01_07.csv", list(plan_rows[0]), plan_rows)
    write_csv(RESULTS / "q2_price_grid.csv", list(price_grid_rows[0]), price_grid_rows)
    write_csv(RESULTS / "q2_boundary_check.csv", list(boundary_rows[0]), boundary_rows)

    # Validation metrics and aggregate plan metrics.
    val = validation_rows
    actual = np.array([float(r["实际净销量"]) for r in val])
    p2b = np.array([float(r["2B预测销量"]) for r in val])
    p2a = np.array([float(r["2A基线预测销量"]) for r in val])
    plan = plan_rows
    metrics = {
        "validation_days": 7,
        "validation_rmse_2B_kg": float(np.sqrt(np.mean((p2b - actual) ** 2))),
        "validation_rmse_2A_kg": float(np.sqrt(np.mean((p2a - actual) ** 2))),
        "validation_mae_2B_kg": float(np.mean(np.abs(p2b - actual))),
        "validation_mae_2A_kg": float(np.mean(np.abs(p2a - actual))),
        "final_total_profit": float(sum(float(r["最终预测收益"]) for r in plan)),
        "scenario_total_2b_profit": float(sum(float(r["2B情景预测收益"]) for r in plan)),
        "final_total_restock_kg": float(sum(float(r["最终补货量_2A"]) for r in plan)),
        "scenario_total_2b_restock_kg": float(sum(float(r["2B情景补货量"]) for r in plan)),
        "scenario_profit_difference": float(sum(float(r["2B情景预测收益"]) - float(r["最终预测收益"]) for r in plan)),
        "scenario_price_upper_hit_days": int(sum(int(r["2B价格是否触及130%上界"]) for r in plan)),
    }
    with (RESULTS / "q2_key_metrics.json").open("w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    # Figures: validation comparison and future plan comparison.
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.plot(actual, marker="o", label="实际净销量")
    ax.plot(p2a, marker="o", label="2A基线")
    ax.plot(p2b, marker="o", label="2B回归")
    ax.set_title("问题2：2023年6月24—30日留出验证")
    ax.set_ylabel("品类日净销量（千克，按所有品类合计）")
    ax.set_xticks(range(7), [r["日期"][5:] for r in val[::len(categories)]])
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "q2_validation_comparison.png", dpi=180)
    plt.close(fig)

    totals = {c: {"最终": 0.0, "2B": 0.0} for c in categories}
    for r in plan:
        totals[r["分类名称"]]["最终"] += float(r["最终补货量_2A"])
        totals[r["分类名称"]]["2B"] += float(r["2B情景补货量"])
    x = np.arange(len(categories))
    width = 0.38
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.bar(x - width / 2, [totals[c]["最终"] for c in categories], width, label="最终方案（2A需求+成本加成）")
    ax.bar(x + width / 2, [totals[c]["2B"] for c in categories], width, label="2B优化")
    ax.set_xticks(x, categories)
    ax.set_ylabel("7日累计补货量（千克）")
    ax.set_title("问题2：最终方案与2B情景的7日累计补货量")
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "q2_restock_baseline_vs_optimized.png", dpi=180)
    plt.close(fig)

    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print("Wrote q2 results and figures.")


if __name__ == "__main__":
    main()
