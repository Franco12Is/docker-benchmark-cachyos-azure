#!/usr/bin/env python3
"""Statistical analysis of Docker benchmark observations.

Input is one row per observation. This script never fabricates observations.
It recalculates descriptive statistics, Welch tests, Holm-adjusted p-values,
Fieller confidence intervals for relative mean change, and publication figures.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Iterable

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/source/Resultados_Docker_Local_Azure.csv"
DEFAULT_OUT = ROOT / "data/derived"
FIG_DIR = ROOT / "figures"
LOCAL = "Local-CachyOS"
AZURE = "Azure-Standard_B2ls_v2"
ENV_ORDER = [LOCAL, AZURE]
REQUIRED = {"environment", "benchmark", "metric", "unit", "repetition", "value"}
LOWER_IS_BETTER = ("latency", "jitter", "loss", "p99")


def holm_adjust(p_values: Iterable[float]) -> np.ndarray:
    """Holm-Bonferroni adjusted p-values, in input order."""
    p = np.asarray(list(p_values), dtype=float)
    if np.any(~np.isfinite(p)) or np.any((p < 0) | (p > 1)):
        raise ValueError("p-values must be finite and in [0, 1]")
    n = len(p)
    order = np.argsort(p)
    adjusted_sorted = np.maximum.accumulate((n - np.arange(n)) * p[order])
    adjusted_sorted = np.minimum(adjusted_sorted, 1.0)
    adjusted = np.empty(n, dtype=float)
    adjusted[order] = adjusted_sorted
    return adjusted


def load_records(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = REQUIRED - set(df.columns)
    if missing:
        raise ValueError(f"Colunas em falta: {sorted(missing)}")
    df = df.copy()
    for col in ["environment", "benchmark", "metric", "unit"]:
        df[col] = df[col].astype(str).str.strip()
    df["repetition"] = pd.to_numeric(df["repetition"], errors="raise")
    df["value"] = pd.to_numeric(df["value"], errors="raise")
    if df[list(REQUIRED)].isnull().any().any():
        raise ValueError("Existem valores omissos nas colunas obrigatórias.")
    if not np.isfinite(df["value"].to_numpy(dtype=float)).all():
        raise ValueError("A coluna value contém valores não finitos.")
    environments = set(df["environment"].unique())
    if environments != set(ENV_ORDER):
        raise ValueError(
            f"Ambientes esperados: {ENV_ORDER}; encontrados: {sorted(environments)}"
        )
    repetition_key = ["environment", "benchmark", "metric"]
    # Repetition numbers restart at 1 for each run. Include run_id when the
    # normalized parser supplied it, so multiple complete runs can be pooled.
    if "run_id" in df.columns:
        repetition_key.append("run_id")
    repetition_key.append("repetition")
    if df.duplicated(repetition_key).any():
        raise ValueError("Existem identificadores de repetição duplicados no mesmo ensaio.")
    counts = df.groupby(["environment", "benchmark", "metric", "unit"])["value"].count()
    if (counts < 2).any():
        raise ValueError("Cada grupo precisa de pelo menos duas observações.")
    # Ensure the same benchmark/metric/unit exists in both environments.
    per_env = df.groupby(["benchmark", "metric", "unit"])["environment"].nunique()
    if (per_env != 2).any():
        raise ValueError("Há métricas que não estão presentes nos dois ambientes.")
    return df.sort_values(["benchmark", "metric", "environment", "repetition"])


def summarize(records: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (benchmark, metric, unit, env), group in records.groupby(
        ["benchmark", "metric", "unit", "environment"], sort=True
    ):
        x = group["value"].to_numpy(dtype=float)
        n = len(x)
        mean = float(np.mean(x))
        sd = float(np.std(x, ddof=1))
        se = sd / math.sqrt(n)
        tcrit = float(stats.t.ppf(0.975, n - 1))
        rows.append({
            "benchmark": benchmark, "metric": metric, "unit": unit,
            "environment": env, "n": n, "n_replicates": n, "mean": mean,
            "sample_sd": sd, "standard_error": se,
            "ci95_mean_low": mean - tcrit * se,
            "ci95_mean_high": mean + tcrit * se,
            "minimum": float(np.min(x)), "maximum": float(np.max(x)),
        })
    return pd.DataFrame(rows)


def fieller_ratio_ci(azure: np.ndarray, local: np.ndarray, tcrit: float):
    """Fieller CI for ratio mean(Azure)/mean(Local); returns ratio limits.

    Uses a Welch-Satterthwaite t critical value as a small-sample approximation.
    If denominator uncertainty makes the interval unbounded, returns NaNs and
    marks it as unbounded in the caller.
    """
    ma, ml = float(np.mean(azure)), float(np.mean(local))
    va = float(np.var(azure, ddof=1) / len(azure))
    vl = float(np.var(local, ddof=1) / len(local))
    A = ml * ml - (tcrit * tcrit * vl)
    B = -2.0 * ma * ml
    C = ma * ma - (tcrit * tcrit * va)
    disc = B * B - 4.0 * A * C
    if A <= 0 or disc < 0:
        return (float("nan"), float("nan"), "unbounded_or_no_real_interval")
    root = math.sqrt(disc)
    lo = (-B - root) / (2.0 * A)
    hi = (-B + root) / (2.0 * A)
    return (min(lo, hi), max(lo, hi), "fieller_welch_approx")


def compare(records: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (benchmark, metric, unit), group in records.groupby(
        ["benchmark", "metric", "unit"], sort=True
    ):
        azure = group.loc[group.environment == AZURE, "value"].to_numpy(dtype=float)
        local = group.loc[group.environment == LOCAL, "value"].to_numpy(dtype=float)
        if len(azure) < 2 or len(local) < 2:
            raise ValueError(f"Amostra insuficiente: {benchmark}/{metric}")
        test = stats.ttest_ind(azure, local, equal_var=False, alternative="two-sided")
        na, nl = len(azure), len(local)
        va, vl = np.var(azure, ddof=1) / na, np.var(local, ddof=1) / nl
        se = math.sqrt(va + vl)
        df_welch = (va + vl) ** 2 / (va * va / (na - 1) + vl * vl / (nl - 1))
        tcrit = float(stats.t.ppf(0.975, df_welch))
        ma, ml = float(np.mean(azure)), float(np.mean(local))
        difference = ma - ml
        diff_low, diff_high = difference - tcrit * se, difference + tcrit * se
        delta = ((ma / ml) - 1.0) * 100.0 if ml != 0 else float("nan")
        ratio_low, ratio_high, ci_method = fieller_ratio_ci(azure, local, tcrit)
        delta_low = (ratio_low - 1.0) * 100.0 if np.isfinite(ratio_low) else float("nan")
        delta_high = (ratio_high - 1.0) * 100.0 if np.isfinite(ratio_high) else float("nan")
        lower_better = any(token in metric.lower() for token in LOWER_IS_BETTER)
        if math.isclose(ma, ml, rel_tol=1e-12, abs_tol=1e-15):
            favored = "Sem diferença na média"
        elif lower_better:
            favored = AZURE if ma < ml else LOCAL
        else:
            favored = AZURE if ma > ml else LOCAL
        rows.append({
            "benchmark": benchmark, "metric": metric, "unit": unit,
            "n_local": nl, "local_mean": ml,
            "local_sd": float(np.std(local, ddof=1)),
            "local_ci95_low": float(np.mean(local) - stats.t.ppf(0.975, nl-1) * np.std(local, ddof=1)/math.sqrt(nl)),
            "local_ci95_high": float(np.mean(local) + stats.t.ppf(0.975, nl-1) * np.std(local, ddof=1)/math.sqrt(nl)),
            "n_azure": na, "azure_mean": ma,
            "azure_sd": float(np.std(azure, ddof=1)),
            "azure_ci95_low": float(np.mean(azure) - stats.t.ppf(0.975, na-1) * np.std(azure, ddof=1)/math.sqrt(na)),
            "azure_ci95_high": float(np.mean(azure) + stats.t.ppf(0.975, na-1) * np.std(azure, ddof=1)/math.sqrt(na)),
            "mean_difference_azure_minus_local": difference,
            "difference_ci95_low": diff_low,
            "difference_ci95_high": diff_high,
            "delta_azure_vs_local_percent": delta,
            "delta_ci95_low_percent": delta_low,
            "delta_ci95_high_percent": delta_high,
            "delta_ci_method": ci_method,
            "welch_t": float(test.statistic), "welch_df": float(df_welch),
            "p_value_welch": float(test.pvalue),
            "favored_by_sample_mean": favored,
            "direction": "lower_is_better" if lower_better else "higher_is_better",
            "n_per_environment": min(nl, na),
        })
    result = pd.DataFrame(rows)
    result["p_value_holm"] = holm_adjust(result["p_value_welch"].to_numpy())
    result["significant_holm_0_05"] = result["p_value_holm"] < 0.05
    return result


def make_group_figure(summary: pd.DataFrame, comp: pd.DataFrame, benchmark: str,
                      filename: str, title: str, cols: int = 2):
    metrics = comp.loc[comp.benchmark == benchmark, "metric"].tolist()
    if not metrics:
        return
    rows = math.ceil(len(metrics) / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(7.1, max(2.6, rows * 2.45)), squeeze=False)
    for ax, metric in zip(axes.flat, metrics):
        sub = summary[(summary.benchmark == benchmark) & (summary.metric == metric)]
        x = np.arange(len(ENV_ORDER))
        means, lows, highs = [], [], []
        for env in ENV_ORDER:
            r = sub[sub.environment == env].iloc[0]
            means.append(r["mean"])
            lows.append(r["mean"] - r["ci95_mean_low"])
            highs.append(r["ci95_mean_high"] - r["mean"])
        ax.bar(x, means, width=0.56, yerr=np.array([lows, highs]), capsize=3)
        ax.set_xticks(x, ["Local", "Azure"], fontsize=8)
        unit = sub.iloc[0]["unit"]
        ax.set_title(metric.replace("_", " "), fontsize=9)
        ax.set_ylabel(unit, fontsize=8)
        ax.grid(axis="y", alpha=.22)
        ax.set_axisbelow(True)
    for ax in axes.flat[len(metrics):]:
        ax.axis("off")
    fig.suptitle(title + " - média e IC 95% da média", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, .95))
    fig.savefig(FIG_DIR / filename, dpi=220, bbox_inches="tight")
    plt.close(fig)


def make_delta_figure(comp: pd.DataFrame):
    ordered = comp.copy()
    ordered["sort_bench"] = ordered["benchmark"].map({
        "Geekbench 7.1.0": 0, "Sysbench Memory": 1, "IOzone 3.508": 2,
        "FIO": 3, "iPerf3": 4
    }).fillna(99)
    ordered = ordered.sort_values(["sort_bench", "metric"])
    y = np.arange(len(ordered))
    x = ordered["delta_azure_vs_local_percent"].to_numpy()
    lo = ordered["delta_ci95_low_percent"].to_numpy()
    hi = ordered["delta_ci95_high_percent"].to_numpy()
    fig, ax = plt.subplots(figsize=(10.5, 5.3))
    ax.axvline(0, color="black", linewidth=1)
    for idx, (_, row) in enumerate(ordered.iterrows()):
        if np.isfinite(lo[idx]) and np.isfinite(hi[idx]):
            color = "#2878B5" if row["favored_by_sample_mean"] == AZURE else "#D17A22"
            ax.errorbar(x[idx], y[idx], xerr=[[x[idx]-lo[idx]], [hi[idx]-x[idx]]],
                        fmt="o", capsize=2, color=color, markersize=4)
        else:
            ax.plot(x[idx], y[idx], "o", color="gray")
    labels = [f"{r.benchmark}: {r.metric.replace('_',' ')}" for r in ordered.itertuples()]
    ax.set_yticks(y, labels, fontsize=8.5)
    ax.invert_yaxis()
    from matplotlib.lines import Line2D
    legend_handles = [
        Line2D([0], [0], marker="o", color="#2878B5", linestyle="none",
               label="Azure favorecido na métrica"),
        Line2D([0], [0], marker="o", color="#D17A22", linestyle="none",
               label="Local favorecido na métrica"),
    ]
    ax.legend(handles=legend_handles, loc="lower right", fontsize=8, frameon=False)
    ax.set_xlabel("Variação relativa da média Azure face ao Local (%) (IC 95% Fieller)", fontsize=9)
    ax.set_title("Diferença relativa e incerteza por métrica", fontsize=11)
    ax.grid(axis="x", alpha=.25)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "delta_percentual_ic95.png", dpi=240, bbox_inches="tight")
    plt.close(fig)


def main():
    global FIG_DIR
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--figures", type=Path, default=FIG_DIR)
    args = parser.parse_args()
    FIG_DIR = args.figures
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    records = load_records(args.input)
    summary = summarize(records)
    comp = compare(records)
    summary.to_csv(args.out / "Resumo_recalculado.csv", index=False, float_format="%.9f")
    comp.to_csv(args.out / "Comparacao_estatistica.csv", index=False, float_format="%.9f")
    comp.to_csv(args.out / "Comparacao_recalculada.csv", index=False, float_format="%.9f")
    make_delta_figure(comp)
    make_group_figure(summary, comp, "Geekbench 7.1.0", "cpu_geekbench.png", "Geekbench 7.1.0")
    make_group_figure(summary, comp, "Sysbench Memory", "memory_sysbench.png", "Sysbench Memory")
    iozone_label = "IOzone" if (comp.benchmark == "IOzone").any() else "IOzone 3.508"
    make_group_figure(summary, comp, iozone_label, "disk_iozone.png", iozone_label)
    make_group_figure(summary, comp, "FIO", "disk_fio.png", "FIO")
    make_group_figure(summary, comp, "iPerf3", "network_iperf3.png", "iPerf3")
    print(f"Observações: {len(records)}")
    print(f"Métricas: {comp.shape[0]}")
    print(f"Ambientes: {', '.join(ENV_ORDER)}")
    print(f"Diferenças com p ajustado Holm < 0,05: {int(comp.significant_holm_0_05.sum())}/{len(comp)}")
    print(f"Tabelas gravadas em: {args.out}")
    print(f"Figuras gravadas em: {FIG_DIR}")


if __name__ == "__main__":
    main()
