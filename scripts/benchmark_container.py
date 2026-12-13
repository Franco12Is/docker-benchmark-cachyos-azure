#!/usr/bin/env python3
"""Run one repetition of Sysbench Memory, IOzone and FIO in the container."""
from __future__ import annotations
import json
import os
import re
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

RESULTS_ROOT = Path(os.getenv("RESULTS_DIR", "/results"))
DATA_ROOT = Path(os.getenv("DATA_DIR", "/bench-data"))
LABEL = os.getenv("LABEL", socket.gethostname())
RUN_ID = os.getenv("RUN_ID", datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
REPETITION = int(os.getenv("REPETITION", "1"))
SYSBENCH_TOTAL = os.getenv("SYSBENCH_TOTAL_SIZE", "10G")
SYSBENCH_BLOCK = os.getenv("SYSBENCH_BLOCK_SIZE", "1M")
IOZONE_SIZE = os.getenv("IOZONE_FILESIZE", "1G")
IOZONE_RECORD = os.getenv("IOZONE_RECORD_SIZE", "4k")
FIO_SIZE = os.getenv("FIO_FILESIZE", "1G")
FIO_RUNTIME = int(os.getenv("FIO_RUNTIME", "30"))
FIO_RAMP = int(os.getenv("FIO_RAMP_TIME", "5"))

RUN_DIR = RESULTS_ROOT / RUN_ID / f"rep-{REPETITION:02d}"
RUN_DIR.mkdir(parents=True, exist_ok=True)
DATA_ROOT.mkdir(parents=True, exist_ok=True)
METRICS: list[dict] = []


def run_command(command: list[str], output_path: Path) -> str:
    """Run a command, preserve stdout and stderr, and fail loudly."""
    result = subprocess.run(command, text=True, capture_output=True)
    output_path.write_text(result.stdout, encoding="utf-8")
    if result.stderr:
        output_path.with_suffix(output_path.suffix + ".stderr.txt").write_text(
            result.stderr, encoding="utf-8"
        )
    if result.returncode != 0:
        raise RuntimeError(
            f"Comando falhou ({result.returncode}): {' '.join(command)}; ver {output_path}"
        )
    return result.stdout


def add(benchmark: str, metric: str, unit: str, value: float):
    if value is None:
        return
    value = float(value)
    if value < 0 or value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"Valor inválido para {benchmark}/{metric}: {value}")
    METRICS.append({"benchmark": benchmark, "metric": metric, "unit": unit, "value": value})


def run_sysbench():
    for operation, metric in [("read", "read_seq"), ("write", "write_seq")]:
        path = RUN_DIR / f"sysbench_memory_{operation}.txt"
        cmd = [
            "sysbench", "memory", f"--memory-oper={operation}",
            "--memory-access-mode=seq", f"--memory-block-size={SYSBENCH_BLOCK}",
            f"--memory-total-size={SYSBENCH_TOTAL}", "--threads=1", "run",
        ]
        output = run_command(cmd, path)
        matches = re.findall(r"\(([0-9]+(?:\.[0-9]+)?)\s+MiB/sec\)", output)
        if not matches:
            raise ValueError(f"Não foi possível extrair MiB/sec de {path}")
        add("Sysbench Memory", metric, "MiB/s", float(matches[-1]))


def parse_iozone_table(output: str) -> dict[str, float]:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    header = None
    for i, line in enumerate(lines):
        tokens = re.split(r"\s+", line)
        lower = [t.lower() for t in tokens]
        if len(lower) >= 6 and lower[0] in {"kb", "kbytes"} and lower[1] in {"reclen", "record"}:
            header = (i, lower)
            break
    if header is None:
        raise ValueError("Cabeçalho tabular IOzone (KB/reclen/write/...) não encontrado")
    _, columns = header
    wanted = {"write", "rewrite", "read", "reread"}
    if not wanted.issubset(set(columns)):
        raise ValueError(f"Colunas IOzone inesperadas: {columns}")
    for line in lines[header[0] + 1:]:
        tokens = re.split(r"\s+", line)
        if len(tokens) < len(columns):
            continue
        try:
            # The selected test uses one file size and one record size.
            float(tokens[0]); float(tokens[1])
            values = {columns[j]: float(tokens[j]) for j in range(2, min(len(tokens), len(columns)))}
        except (ValueError, IndexError):
            continue
        if wanted.issubset(values):
            return values
    raise ValueError("Nenhuma linha numérica IOzone válida foi encontrada")


def run_iozone():
    data_file = DATA_ROOT / f"iozone_{RUN_ID}_rep{REPETITION:02d}.dat"
    path = RUN_DIR / "iozone.txt"
    cmd = [
        "iozone", "-e", "-I", "-R", "-r", IOZONE_RECORD,
        "-s", IOZONE_SIZE, "-i", "0", "-i", "1", "-f", str(data_file),
    ]
    try:
        output = run_command(cmd, path)
        result = parse_iozone_table(output)
        # IOzone reports Kbytes/sec; normalize to MiB/s (1024 KiB per MiB).
        for operation in ("write", "rewrite", "read", "reread"):
            add("IOzone", f"iozone_{operation}", "MiB/s", result[operation] / 1024.0)
    finally:
        try:
            data_file.unlink(missing_ok=True)
        except OSError:
            pass


def _clat_ns(section: dict) -> float | None:
    clat = section.get("clat_ns") or section.get("lat_ns") or {}
    value = clat.get("mean")
    return float(value) if value is not None else None


def _p99_ns(section: dict) -> float | None:
    clat = section.get("clat_ns") or section.get("lat_ns") or {}
    percentiles = clat.get("percentile", {})
    for key, value in percentiles.items():
        try:
            if abs(float(key) - 99.0) < 0.0001:
                return float(value)
        except (TypeError, ValueError):
            continue
    return None


def run_fio():
    data_file = DATA_ROOT / f"fio_{RUN_ID}_rep{REPETITION:02d}.bin"
    path = RUN_DIR / "fio.json"
    cmd = [
        "fio", f"--name=dockerbench_{REPETITION}", f"--filename={data_file}",
        f"--size={FIO_SIZE}", "--bs=4k", "--rw=randrw", "--rwmixread=70",
        "--direct=1", "--ioengine=libaio", "--iodepth=32", "--numjobs=1",
        "--time_based", f"--runtime={FIO_RUNTIME}", f"--ramp_time={FIO_RAMP}",
        "--group_reporting", "--lat_percentiles=1", "--output-format=json",
    ]
    try:
        output = run_command(cmd, path)
        # Prefer the output file if FIO generated it; older versions may print to stdout.
        try:
            report = json.loads(output)
        except json.JSONDecodeError:
            report = json.loads(path.read_text(encoding="utf-8"))
        jobs = report.get("jobs", [])
        if not jobs:
            raise ValueError("FIO JSON não contém jobs")
        job = jobs[0]
        read = job.get("read", {})
        write = job.get("write", {})
        for direction, section in [("read", read), ("write", write)]:
            if not section:
                continue
            add("FIO", f"fio_{direction}_iops", "IOPS", section.get("iops", 0))
            add("FIO", f"fio_{direction}_throughput", "MiB/s", section.get("bw_bytes", 0) / (1024**2))
            mean = _clat_ns(section)
            p99 = _p99_ns(section)
            if mean is not None:
                add("FIO", f"fio_{direction}_mean_clat", "ms", mean / 1_000_000.0)
            if p99 is not None:
                add("FIO", f"fio_{direction}_p99_clat", "ms", p99 / 1_000_000.0)
        if read or write:
            add("FIO", "fio_total_iops", "IOPS", read.get("iops", 0) + write.get("iops", 0))
            add("FIO", "fio_total_throughput", "MiB/s",
                (read.get("bw_bytes", 0) + write.get("bw_bytes", 0)) / (1024**2))
    finally:
        try:
            data_file.unlink(missing_ok=True)
        except OSError:
            pass


def tool_versions() -> dict[str, str]:
    commands = {
        "sysbench": ["sysbench", "--version"],
        "fio": ["fio", "--version"],
        "iozone": ["iozone", "-v"],
        "iperf3": ["iperf3", "--version"],
    }
    versions = {}
    for name, command in commands.items():
        result = subprocess.run(command, text=True, capture_output=True)
        text = (result.stdout or result.stderr).strip().splitlines()
        versions[name] = text[0] if text else f"exit={result.returncode}"
    return versions


def main():
    if len(sys.argv) > 1 and sys.argv[1] in {"-h", "--help"}:
        print("Executa uma repetição de Sysbench Memory, IOzone e FIO no container.")
        return
    started = datetime.now(timezone.utc).isoformat()
    run_sysbench()
    run_iozone()
    run_fio()
    payload = {
        "schema_version": 1,
        "environment": LABEL,
        "run_id": RUN_ID,
        "repetition": REPETITION,
        "timestamp_utc": started,
        "hostname": socket.gethostname(),
        "tool_versions": tool_versions(),
        "parameters": {
            "sysbench_total_size": SYSBENCH_TOTAL,
            "sysbench_block_size": SYSBENCH_BLOCK,
            "iozone_file_size": IOZONE_SIZE,
            "iozone_record_size": IOZONE_RECORD,
            "fio_file_size": FIO_SIZE,
            "fio_runtime_seconds": FIO_RUNTIME,
            "fio_ramp_seconds": FIO_RAMP,
            "fio_block_size": "4k",
            "fio_pattern": "randrw 70% read / 30% write",
            "fio_iodepth": 32,
        },
        "metrics": METRICS,
    }
    out = RUN_DIR / "metrics.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Repetição {REPETITION} concluída: {out}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        sys.exit(1)
