#!/usr/bin/env python3
"""Append standardized iPerf3 observations to one repetition metrics.json."""
import argparse
import json
from pathlib import Path


def load_json(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def end_summary(data: dict, prefer_received: bool = True) -> dict:
    end = data.get("end", {})
    keys = ["sum_received", "sum", "sum_sent"] if prefer_received else ["sum", "sum_sent", "sum_received"]
    for key in keys:
        value = end.get(key)
        if isinstance(value, dict) and ("bits_per_second" in value or "jitter_ms" in value):
            return value
    raise ValueError("Não foi encontrado um resumo de fim válido no JSON iPerf3")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--metrics", type=Path, required=True)
    p.add_argument("--tcp-forward", type=Path, required=True)
    p.add_argument("--tcp-reverse", type=Path, required=True)
    p.add_argument("--udp", type=Path, required=True)
    args = p.parse_args()
    payload = load_json(args.metrics)
    if payload.get("schema_version") != 1:
        raise ValueError("Versão de schema metrics.json não suportada")
    forward = end_summary(load_json(args.tcp_forward))
    reverse = end_summary(load_json(args.tcp_reverse))
    udp = end_summary(load_json(args.udp), prefer_received=False)
    entries = [
        {"benchmark": "iPerf3", "metric": "tcp_forward_throughput", "unit": "Mbit/s", "value": forward["bits_per_second"] / 1e6},
        {"benchmark": "iPerf3", "metric": "tcp_reverse_throughput", "unit": "Mbit/s", "value": reverse["bits_per_second"] / 1e6},
        {"benchmark": "iPerf3", "metric": "udp_throughput", "unit": "Mbit/s", "value": udp["bits_per_second"] / 1e6},
    ]
    if "jitter_ms" in udp:
        entries.append({"benchmark": "iPerf3", "metric": "udp_jitter", "unit": "ms", "value": udp["jitter_ms"]})
    if "lost_percent" in udp:
        entries.append({"benchmark": "iPerf3", "metric": "udp_loss", "unit": "%", "value": udp["lost_percent"]})
    payload.setdefault("metrics", []).extend(entries)
    args.metrics.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
