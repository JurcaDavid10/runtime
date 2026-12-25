import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

import benchmark_ecc_ecdlp_physical_resources as inputs
import benchmark_ecc_ecdlp_surface_code as surface
import benchmark_ecc_ecdlp_factory_tradeoffs as factory
import benchmark_ecc_ecdlp_hardware_sensitivity as sensitivity

import report_ecc_ecdlp_physical_resources as report


def fixture():
    rows = []

    for arch in report.ARCHITECTURES:
        for policy in report.POLICIES:

            rows.append({
                "job_id": (
                    f"{arch}_k5_ell5_{policy}_eps0.001"
                ),
                "architecture": arch,
                "mcx_policy": policy,
                "k_bits": 5,
                "ell_bits": 5,
                "epsilon_per_rotation": 0.001,
                "logical_status": "validated",
                "physical_input_status": "READY",
                "logical_qubits": (
                    87 if arch == "baseline" else 90
                ),
                "t_count": (
                    12_000_000
                    if arch == "baseline"
                    else 10_000_000
                ),
                "t_depth_lower_bound": 6_000_000,
                "t_depth_upper_bound": 6_100_000,
                "clifford_count": 15_000_000,
            })

    rows.append({
        **rows[0],
        "job_id": "unavailable",
        "epsilon_per_rotation": 0.0001,
        "logical_status": "unmet_precision",
        "physical_input_status": "UNAVAILABLE",
        "t_count": None,
        "t_depth_lower_bound": None,
        "t_depth_upper_bound": None,
        "clifford_count": None,
    })

    return rows


class TestPhysicalReports(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)
        self.logical = fixture()

        self.provenance = {
            "logical_source": {
                "fixture": "checksum"
            }
        }

        ref_dir = self.root / "reference_scenarios"

        surface.write_results(
            surface.run_scenarios(self.logical),
            surface.DEFAULT_SCENARIOS,
            self.provenance,
            ref_dir,
        )

        reference_hashes = {
            name: inputs.sha256(
                (ref_dir / name).read_bytes()
            )
            for name in (
                "experiment_manifest.json",
                "physical_resources.json",
                "physical_resources.csv",
            )
        }

        upstream = {
            **self.provenance,
            "reference_scenarios": reference_hashes,
        }

        fs = factory.make_scenarios()

        frows = factory.enrich_factory_metrics(
            surface.run_scenarios(self.logical, fs)
        )

        surface.write_results(
            frows,
            fs,
            upstream,
            self.root / "factory_tradeoffs",
            stage=factory.STAGE,
        )

        ss = sensitivity.make_scenarios()

        srows = sensitivity.enrich_sensitivity_metrics(
            surface.run_scenarios(self.logical, ss)
        )

        surface.write_results(
            srows,
            ss,
            upstream,
            self.root / "hardware_sensitivity",
            stage=sensitivity.STAGE,
        )

    def load(self):
        with patch.object(
            surface,
            "load_physical_inputs",
            return_value=(
                self.logical,
                self.provenance,
            ),
        ):
            return report.load_datasets(
                self.root, self.root
            )

    def test_coverage_and_matched_summary(self):
        datasets, hashes = self.load()

        summary = report.build_summary(datasets)

        self.assertEqual(
            summary["total_scenario_records"],
            5 * (2+6+27),
        )

        self.assertEqual(
            len(summary["reference_comparison"]), 4
        )

        self.assertEqual(
            len(summary["factory_comparison"]), 12
        )

        self.assertEqual(
            len(summary["physical_error_comparison"]), 6
        )

        self.assertEqual(
            len(summary["magic_error_feasibility"]), 3
        )

        self.assertEqual(
            len(hashes["physical_datasets"]), 3
        )

    def test_tampered_dataset_rejected(self):

        path = (
            self.root
            / "factory_tradeoffs"
            / "physical_resources.json"
        )

        path.write_bytes(
            path.read_bytes() + b"\n"
        )

        with self.assertRaisesRegex(
            ValueError, "SHA-256 mismatch"
        ):
            self.load()

    def test_report_artifact_integrity(self):
        datasets, hashes = self.load()

        summary = report.build_summary(datasets)

        out = self.root / "reports"

        manifest = report.write_report(
            summary, hashes, out
        )

        self.assertEqual(
            len(manifest["output_sha256"]), 9
        )

        for name, digest in manifest["output_sha256"].items():
            self.assertEqual(
                inputs.sha256(
                    (out / name).read_bytes()
                ),
                digest,
            )

        for name in report.PLOTS:
            self.assertTrue(
                (out / name).read_bytes().startswith(
                    b"\x89PNG"
                )
            )

        self.assertEqual(
            json.loads(
                (out / "summary_metrics.json").read_text()
            ),
            summary,
        )


if __name__ == "__main__":
    unittest.main()
