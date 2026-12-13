import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.analyze_csv import load_records, compare, holm_adjust, LOCAL, AZURE  # noqa: E402
from scripts.benchmark_container import parse_iozone_table  # noqa: E402


class StatisticalAnalysisTests(unittest.TestCase):
    def test_source_has_160_observations_and_16_metrics(self):
        df = load_records(ROOT / "data/source/Resultados_Docker_Local_Azure.csv")
        self.assertEqual(len(df), 160)
        self.assertEqual(df[["benchmark", "metric"]].drop_duplicates().shape[0], 16)

    def test_welch_holm_yields_13_significant_metrics(self):
        df = load_records(ROOT / "data/source/Resultados_Docker_Local_Azure.csv")
        result = compare(df)
        self.assertEqual(int(result["significant_holm_0_05"].sum()), 13)
        udp = result[result.metric == "udp_throughput"].iloc[0]
        self.assertGreater(udp["p_value_holm"], 0.05)

    def test_holm_adjustment_is_monotone_in_sorted_p_values(self):
        import numpy as np
        adjusted = holm_adjust([0.04, 0.001, 0.02])
        self.assertTrue(np.all(adjusted >= np.array([0.04, 0.001, 0.02])))
        self.assertTrue(np.all(adjusted <= 1.0))

    def test_multiple_run_ids_can_reuse_repetition_numbers(self):
        rows = []
        for run_id in ("run-a", "run-b"):
            for environment, value in ((LOCAL, 10.0), (AZURE, 12.0)):
                rows.append({
                    "environment": environment,
                    "benchmark": "Synthetic",
                    "metric": "throughput",
                    "unit": "MiB/s",
                    "repetition": 1,
                    "value": value,
                    "run_id": run_id,
                })
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "multi-run.csv"
            pd.DataFrame(rows).to_csv(path, index=False)
            loaded = load_records(path)
            self.assertEqual(len(loaded), 4)

    def test_iozone_parser_extracts_selected_operation_columns(self):
        fixture = """
        Iozone: Performance Test of File I/O
        Output is in Kbytes/sec.
        KB reclen write rewrite read reread random random
        1048576 4 12000 15000 18000 19000 17000 16000
        """
        parsed = parse_iozone_table(fixture)
        self.assertEqual(parsed["write"], 12000)
        self.assertEqual(parsed["reread"], 19000)


class NormalizedParserTests(unittest.TestCase):
    def test_parse_results_exports_standard_metrics_json(self):
        import json
        from unittest.mock import patch
        from scripts import parse_results
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "run"
            root.mkdir()
            payload = {
                "schema_version": 1,
                "environment": LOCAL,
                "run_id": "unit-test",
                "repetition": 1,
                "timestamp_utc": "2026-12-13T00:00:00+00:00",
                "hostname": "test-host",
                "metrics": [{
                    "benchmark": "Sysbench Memory",
                    "metric": "read_seq",
                    "unit": "MiB/s",
                    "value": 123.4
                }]
            }
            (root / "metrics.json").write_text(json.dumps(payload), encoding="utf-8")
            output = Path(tmp) / "observations.csv"
            with patch.object(sys, "argv", ["parse_results.py", "--input", str(root), "--output", str(output)]):
                parse_results.main()
            result = pd.read_csv(output)
            self.assertEqual(len(result), 1)
            self.assertEqual(result.iloc[0]["environment"], LOCAL)
            self.assertAlmostEqual(result.iloc[0]["value"], 123.4)


if __name__ == "__main__":
    unittest.main()
