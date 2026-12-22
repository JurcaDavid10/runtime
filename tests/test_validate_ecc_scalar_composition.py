"""Tests for independent scalar composition and dependency transfers."""

import contextlib
from dataclasses import dataclass
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from benchmark_memory_guard import GIB, GuardLimits
import validate_ecc_scalar_composition as model


def transfer(width, events):
    result = model.new_transfer(width)
    for wires, weight in events:
        model.add_event(result, wires, weight)
    return result


def direct_schedule(frontier, events):
    """Independent scalar recurrence for comparison against the matrix."""
    frontier = list(frontier)
    for wires, weight in events:
        layer = max(frontier[q] for q in wires) + weight
        for q in wires:
            frontier[q] = layer
    return frontier


class TestTransfers(unittest.TestCase):
    def test_identity(self):
        matrix = model.new_transfer(3)
        frontier = np.array([4.0, 7.0, 2.0, 100.0])
        model.apply_transfer(matrix, frontier, [2, 0, 1])
        np.testing.assert_array_equal(frontier, [4, 7, 2, 100])

    def test_nonzero_incoming_and_wire_mapping(self):
        events = [((0,), 1), ((0, 2), 0), ((1, 2), 1), ((0, 1, 2), 0)]
        matrix = transfer(3, events)
        mapping = [3, 0, 2]
        original = [9, 100, 4, 2]
        frontier = np.array(original, dtype=float)
        model.apply_transfer(matrix, frontier, mapping)
        mapped = [(tuple(mapping[q] for q in wires), weight) for wires, weight in events]
        np.testing.assert_array_equal(frontier, direct_schedule(original, mapped))

    def test_serial_sum_is_not_generally_exact(self):
        matrix = transfer(2, [((0,), 1), ((1,), 1)])
        frontier = np.array([0.0, 0.0, 0.0])
        model.apply_transfer(matrix, frontier, [0, 1])
        model.apply_transfer(matrix, frontier, [1, 2])
        np.testing.assert_array_equal(frontier, [1, 2, 1])
        # Two independent controls on disjoint wires can overlap entirely.
        frontier[:] = 0
        matrix = transfer(2, [((1,), 1)])
        model.apply_transfer(matrix, frontier, [0, 1])
        model.apply_transfer(matrix, frontier, [0, 2])
        self.assertEqual(int(max(frontier)), 1)
        self.assertEqual(2 * model.zero_depth(matrix), 2)

    def test_duplicate_mapping_rejected(self):
        with self.assertRaisesRegex(ValueError, "mapping"):
            model.apply_transfer(model.new_transfer(2), np.zeros(2), [0, 0])


def fake_component():
    """Two arithmetic wires, one local control, one lowering scratch wire."""
    source_events = [((1,), 1), ((0, 2), 1)]
    lowered_events = [((1,), 1), ((0, 3), 1), ((2, 3), 1), ((0, 3), 1)]
    t_events = [((1,), 0), ((0, 3), 0), ((3,), 1), ((2, 3), 0), ((2,), 1), ((0, 3), 0)]
    component = {
        "job_id": "baseline_ccx_chain",
        "architecture": "baseline", "mcx_policy": "ccx_chain",
        "arithmetic_width": 2, "added_clean_ancillas": 1,
        "addend_offset": 0, "point_bits": 2, "encoded_addends": [1, 2, 3, 0, 1],
        "source_operations": 2, "lowered_operations": 4,
        "source_gate_counts": {"x": 1, "cx": 1},
        "gate_counts": {"x": 1, "cx": 3, "t": 2},
        "t_count": 2, "clifford_count": 4, "magic_states": 2,
    }
    matrices = (
        transfer(3, source_events), transfer(4, lowered_events), transfer(4, t_events),
    )
    return component, matrices, (source_events, lowered_events, t_events)


class TestPredictions(unittest.TestCase):
    def test_prefixes_match_explicit_streaming_schedule(self):
        component, matrices, events = fake_component()
        rows = model.predict_prefixes(component, *matrices)
        self.assertEqual([row["scalar_bits"] for row in rows], list(model.WIDTHS))
        expected_x = 0
        for n, row in enumerate(rows, 1):
            encoded = component["encoded_addends"][n - 1]
            expected_x += 2 * encoded.bit_count()
            self.assertEqual(row["constant_x_operations"], expected_x)
            self.assertEqual(row["source_qubits"], n + 2)
            self.assertEqual(row["logical_qubits"], n + 3)
            self.assertEqual(row["source_operations"], 2 * n + expected_x)
            self.assertEqual(row["lowered_operations"], 4 * n + expected_x)
            self.assertEqual(row["t_count"], 2 * n)
            self.assertEqual(row["clifford_count"], 4 * n + expected_x)
            self.assertEqual(row["magic_states"], 2 * n)
            self.assertEqual(row["source_gate_counts"], {"cx": n, "x": n + expected_x})
            self.assertEqual(row["gate_counts"], {"cx": 3*n, "t": 2*n, "x": n + expected_x})
            for k, metric in enumerate(("source_depth", "lowered_depth", "t_depth")):
                frontier = [0] * (2 + n + int(k != 0))
                for i, mask in enumerate(component["encoded_addends"][:n]):
                    toggles = [q for q in range(2) if mask & (1 << q)]
                    if k != 2:
                        frontier = direct_schedule(frontier, [((q,), 1) for q in toggles])
                    mapping = [0, 1, 2+i] + ([2+n] if k else [])
                    mapped = [(tuple(mapping[q] for q in qs), w) for qs, w in events[k]]
                    frontier = direct_schedule(frontier, mapped)
                    if k != 2:
                        frontier = direct_schedule(frontier, [((q,), 1) for q in toggles])
                self.assertEqual(row[metric], max(frontier))

    def test_comparison_does_not_hide_mismatches(self):
        comp, matrices, _ = fake_component()
        row = model.predict_prefixes(comp, *matrices)[-1]
        comparison = model.compare_prediction(row, row)
        self.assertEqual(comparison["prediction_status"], "exact_match")
        self.assertEqual(comparison["matched_metric_count"], len(model.METRICS))
        measured = {**row, "t_depth": row["t_depth"] + 1,
                    "gate_counts": {**row["gate_counts"], "tdg": 1}}
        comparison = model.compare_prediction(row, measured)
        self.assertEqual(comparison["prediction_status"], "mismatch")
        self.assertEqual(comparison["error_t_depth"], 1)
        self.assertFalse(comparison["match_gate_counts"])
        self.assertEqual(comparison["matched_metric_count"], len(model.METRICS) - 2)

    def test_wrong_configuration_rejected(self):
        comp, matrices, _ = fake_component()
        row = model.predict_prefixes(comp, *matrices)[0]
        with self.assertRaisesRegex(ValueError, "incompatible"):
            model.compare_prediction(row, {**row, "scalar_bits": 2})

    def test_bad_addend_rejected(self):
        comp, matrices, _ = fake_component()
        comp["encoded_addends"] = [4]
        with self.assertRaisesRegex(ValueError, "encoding"):
            model.predict_prefixes(comp, *matrices)


class TestController(unittest.TestCase):
    def test_full_plan_and_deduplication(self):
        self.assertEqual(len(model.make_plan()), 4)
        self.assertEqual(len(model.make_plan(["baseline", "baseline"], ["ccx_chain"])), 1)

    def test_plan_only_does_not_read_reference_or_spawn(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "not-created"
            with patch.object(model, "load_logical_reference") as load:
                with patch.object(model, "run_guarded") as guard:
                    with contextlib.redirect_stdout(io.StringIO()) as buffer:
                        rc = model.main(["--plan-only", "--output-dir", str(path)])
            self.assertEqual(rc, 0)
            self.assertEqual(len(json.loads(buffer.getvalue())["jobs"]), 4)
            self.assertFalse(path.exists())
            load.assert_not_called()
            guard.assert_not_called()

    def test_existing_directory_protected(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(model, "load_logical_reference") as load:
                with self.assertRaises(FileExistsError):
                    model.run_experiment(model.make_plan(), Path(temp), "ref", "construction",
                                         GuardLimits(), 60)
            load.assert_not_called()

    def test_missing_reference_does_not_create_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "out"
            with patch.object(model, "load_logical_reference", side_effect=ValueError("missing")):
                with self.assertRaisesRegex(ValueError, "missing"):
                    model.run_experiment(model.make_plan(), output, "ref", "construction",
                                         GuardLimits(), 60)
            self.assertFalse(output.exists())

    def test_guard_abort_is_not_counted_as_prediction(self):
        @dataclass
        class Guard:
            status: str = "aborted_memory_guard"
            return_code: int = -9
            elapsed_seconds: float = 0.1
            peak_rss_bytes: int = 6 * GIB + 1
            minimum_available_bytes: int = 3 * GIB
            reason: str = "test guard"
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "out"
            with patch.object(model, "load_logical_reference", return_value=({}, {})):
                with patch.object(model, "run_guarded", return_value=Guard()):
                    with contextlib.redirect_stdout(io.StringIO()):
                        rc = model.run_experiment(model.make_plan(["baseline"], ["ccx_chain"]),
                                                  output, "ref", "construction", GuardLimits(), 60)
            manifest = json.loads((output / "experiment_manifest.json").read_text())
            self.assertEqual(rc, 1)
            self.assertEqual(manifest["component_count"], 0)
            self.assertEqual(manifest["predictions_compared"], 0)
            self.assertEqual(manifest["status_counts"], {"aborted_memory_guard": 1})
            self.assertEqual(json.loads((output / "composition_predictions.json").read_text()), [])

    def test_worker_validation_checks_all_widths_and_metadata(self):
        comp, matrices, _ = fake_component()
        comp.update(
            method=model.METHOD, decomposition_method=model.DECOMPOSITION_METHOD,
            qiskit_version="test", field_modulus=17, curve_order=19, base_point=[5, 1],
            source_qubits=3, source_depth=model.zero_depth(matrices[0]),
            lowered_qubits=4, lowered_depth=model.zero_depth(matrices[1]),
            logical_qubits=4, t_depth=model.zero_depth(matrices[2]),
        )
        rows = model.predict_prefixes(comp, *matrices)
        references = {
            row["job_id"]: {**row, **{key: comp[key] for key in
                ("qiskit_version", "field_modulus", "curve_order", "base_point")}}
            for row in rows
        }
        job = model.make_plan(["baseline"], ["ccx_chain"])[0]
        job.update(
            status="completed",
            guard_status="completed",
            return_code=0,
            elapsed_seconds=1.0,
            result_file="jobs/test/result.json",
        )
        _, validated = model.validate_worker_result(
            {"component": comp, "predictions": rows}, job, references,
        )
        self.assertEqual(len(validated), 5)
        self.assertTrue(all(row["prediction_status"] == "exact_match" for row in validated))
        with self.assertRaisesRegex(ValueError, "widths"):
            model.validate_worker_result(
                {"component": comp, "predictions": rows[:-1]}, job, references,
            )
        comp["qiskit_version"] = "other"
        with self.assertRaisesRegex(ValueError, "metadata mismatch"):
            model.validate_worker_result(
                {"component": comp, "predictions": rows}, job, references,
            )


@unittest.skipUnless(importlib.util.find_spec("qiskit"), "Qiskit not installed")
class TestActualQiskitComposition(unittest.TestCase):
    def test_real_circuit_prefixes_both_policies(self):
        from qiskit import QuantumCircuit
        from qiskit.circuit.library import MCXGate, RCCXGate
        from benchmark_fault_tolerant import lower_controlled_x, estimate_fault_tolerant_resources
        from q8s.runtime.qprov.fault_tolerant_resources import (
            CLIFFORD_GATES, T_GATES, UNSUPPORTED_ROTATIONS,
        )

        # Four arithmetic wires + one final control, including open MCX
        # and a preexisting relative-phase Toffoli with inverse.
        translator = QuantumCircuit(5)
        translator.x(1)
        translator.append(MCXGate(3, ctrl_state=5), [0, 1, 4, 2])
        translator.cswap(4, 2, 3)
        translator.append(RCCXGate(), [0, 2, 3])
        translator.append(RCCXGate().inverse(), [0, 2, 3])
        translator.h(1)
        masks = [1, 2, 3, 0, 1]
        for policy in model.POLICIES:
            with self.subTest(policy=policy):
                metrics, *matrices = model.profile_translator(
                    translator, policy, lower_controlled_x, estimate_fault_tolerant_resources,
                    CLIFFORD_GATES, T_GATES, UNSUPPORTED_ROTATIONS,
                )
                component = {
                    **metrics, "architecture": "baseline", "mcx_policy": policy,
                    "job_id": f"baseline_{policy}", "arithmetic_width": 4,
                    "addend_offset": 0, "point_bits": 2, "encoded_addends": masks,
                }
                for n, predicted in enumerate(model.predict_prefixes(component, *matrices), 1):
                    full = QuantumCircuit(4 + n)
                    for bit, mask in enumerate(masks[:n]):
                        toggles = [q for q in range(2) if mask & (1 << q)]
                        for q in toggles:
                            full.x(q)
                        full.compose(translator, qubits=[0, 1, 2, 3, 4+bit], inplace=True)
                        for q in toggles:
                            full.x(q)
                    lowered = lower_controlled_x(full, policy)
                    logical = estimate_fault_tolerant_resources(lowered)
                    expected = {
                        "source_qubits": full.num_qubits,
                        "source_depth": full.depth(),
                        "source_operations": full.size(),
                        "source_gate_counts": dict(full.count_ops()),
                        "lowered_qubits": lowered.num_qubits,
                        "lowered_depth": lowered.depth(),
                        "lowered_operations": lowered.size(),
                        "added_clean_ancillas": lowered.num_qubits - full.num_qubits,
                        **{key: getattr(logical, key) for key in
                           ("logical_qubits", "t_count", "t_depth", "clifford_count",
                            "magic_states", "gate_counts")},
                    }
                    for key in model.METRICS:
                        self.assertEqual(predicted[key], expected[key], (n, policy, key))

    def test_unsupported_rotation_rejected(self):
        from qiskit import QuantumCircuit
        from q8s.runtime.qprov.fault_tolerant_resources import (
            CLIFFORD_GATES, T_GATES, UNSUPPORTED_ROTATIONS,
        )
        circuit = QuantumCircuit(1)
        circuit.rz(0.1, 0)
        with self.assertRaisesRegex(ValueError, "exactly expand"):
            model.logical_transfer(circuit, CLIFFORD_GATES, T_GATES, UNSUPPORTED_ROTATIONS)


if __name__ == "__main__":
    unittest.main()
