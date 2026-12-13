#!/usr/bin/env python3
"""Convert standardized metrics.json files into a long-form observations CSV.

The parser only converts saved machine-readable outputs. It does not create,
interpolate, or estimate benchmark observations.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import pandas as pd

COLUMNS = ["environment", "benchmark", "metric", "unit", "repetition", "value",
           "run_id", "timestamp_utc", "hostname"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=Path("results/actual"),
                   help="Pasta onde procurar metrics.json")
    p.add_argument("--output", type=Path, default=Path("data/derived/Observacoes_recolhidas.csv"))
    args = p.parse_args()
    files = sorted(args.input.rglob("metrics.json"))
    if not files:
        raise SystemExit(f"Não foi encontrado metrics.json em {args.input}")
    rows = []
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("schema_version") != 1:
            raise ValueError(f"Schema não suportado em {path}")
        common = {
            "environment": payload["environment"],
            "repetition": int(payload["repetition"]),
            "run_id": payload.get("run_id", ""),
            "timestamp_utc": payload.get("timestamp_utc", ""),
            "hostname": payload.get("hostname", ""),
        }
        metrics = payload.get("metrics", [])
        if not metrics:
            raise ValueError(f"Nenhuma métrica em {path}")
        seen = set()
        for item in metrics:
            required = {"benchmark", "metric", "unit", "value"}
            if required - item.keys():
                raise ValueError(f"Métrica incompleta em {path}: {item}")
            key = (item["benchmark"], item["metric"], item["unit"])
            if key in seen:
                raise ValueError(f"Métrica duplicada na mesma repetição em {path}: {key}")
            seen.add(key)
            rows.append({**common, "benchmark": item["benchmark"],
                         "metric": item["metric"], "unit": item["unit"],
                         "value": float(item["value"])})
    df = pd.DataFrame(rows, columns=COLUMNS)
    if not df["value"].map(lambda v: pd.notna(v) and abs(v) != float("inf")).all():
        raise ValueError("Existem valores não finitos")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    df.sort_values(["environment", "benchmark", "metric", "run_id", "repetition"]).to_csv(
        args.output, index=False, float_format="%.9f"
    )
    print(f"Ficheiros lidos: {len(files)}")
    print(f"Observações exportadas: {len(df)}")
    print(f"CSV: {args.output}")


if __name__ == "__main__":
    main()
