# Copyright 2026 Qubernetes Project
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# SPDX-License-Identifier: Apache-2.0


import contextvars
import json
import logging
import tempfile
import time
from importlib.metadata import version
from pathlib import Path
from typing import Callable

import matplotlib.pyplot as plt
import mlflow
import qiskit
from mlflow.tracking.fluent import ActiveRun
from mlflow.utils.autologging_utils import autologging_integration, safe_patch
from qiskit.circuit import QuantumCircuit
from qiskit.transpiler import StagedPassManager
from qiskit_aer import AerSimulator

from q8s.runtime.mlflow.qiskit.transpiler import (
    find_stage_by_id,
    process_staged_pass_manager,
)

from q8s.runtime.qprov.compiler_analysis import summarize_compiler_passes
from q8s.runtime.qprov.compiler_graphs import plot_compiler_bottlenecks
from q8s.runtime.qprov.graphs import (
    plot_transpilation_timeline,
    plot_resource_profiles,
)
from q8s.runtime.qprov.record import (
    CompilationProvenance,
    QProvRecord,
    QuantumCircuitProvenance,
    QuantumComputerProvenance,
)

from q8s.runtime.mlflow.qiskit.resource_profiler import analyze_dag

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)


def create_autolog(integration_name: str = "qiskit") -> Callable[..., None]:

    @autologging_integration(integration_name)
    def autolog(
        # log_passes=True,
        disable=False,
        silent=False,
        extra_tags=None,
    ) -> None:
        """Enables the Qiskit autologging integration.

        This function is idempotent and can be called multiple times. The integration
        will only be enabled once.
        """

        _patch_qiskit(
            integration_name=integration_name,
            disable=disable,
            silent=silent,
            extra_tags=extra_tags,
        )

    return autolog


def _patch_qiskit(
    integration_name: str,
    disable=False,
    silent=False,
    extra_tags=None,
):
    CONTEXT_NAME = integration_name + "_mlflow_autologging_context"

    _current_context: contextvars.ContextVar[QProvRecord] = contextvars.ContextVar(
        CONTEXT_NAME,
        default=QProvRecord(
            compilation=CompilationProvenance(
                compiler=integration_name, compiler_version=version(integration_name)
            )
        ),
    )

    def get_context() -> QProvRecord:
        ctx = _current_context.get()
        if ctx is None:
            raise RuntimeError("No active autolog context")
        return ctx

    def patched_staged_pass_manager_run(
        original: StagedPassManager.run,  # type: ignore[no-untyped-def]
        instance: StagedPassManager,
        *args,
        **kwargs,
    ):
        # Autologging must not interfere with ordinary offline
        # compilation or with a caller's profiling callback.
        if disable or mlflow.active_run() is None:
            return original(instance, *args, **kwargs)

        logger.info(
            "Qiskit autologging integration is enabled for StagedPassManager.run."
        )

        start = time.perf_counter()

        circuits = args[0] if args else kwargs["circuits"]
        circuit: QuantumCircuit = (
            circuits[0] if isinstance(circuits, list) else circuits
        )

        ctx = _current_context.get()
        if ctx is None or not isinstance(ctx, QProvRecord):
            raise RuntimeError(
                "No active autolog context. Please call transpile() first."
            )

        # Start each compilation with a fresh pass history.
        # Prevent passes from previous MLflow runs accumulating.
        ctx.compilation.passes.clear()


        ctx.circuit = QuantumCircuitProvenance(
            circuit_id=str(id(circuit)),
            name=circuit.name,
            num_qubits=circuit.num_qubits,
            depth=circuit.depth(),
            width=circuit.width(),
            size=circuit.size(),
            gate_counts=dict(circuit.count_ops()),
        )


        if not silent:
            logger.info("Logging Qiskit transpilation run to MLflow.")

        # Preserve the compiler callback supplied by the caller.
        # Qiskit accepts callback as either a positional or keyword argument.
        caller_callback = (
            args[2] if len(args) > 2 else kwargs.get("callback")
        )

        if caller_callback is None:
            combined_callback = callback
        else:
            def combined_callback(*callback_args, **callback_kwargs):
                callback(*callback_args, **callback_kwargs)
                return caller_callback(*callback_args, **callback_kwargs)

        if len(args) > 2:
            args = (*args[:2], combined_callback, *args[3:])
        else:
            kwargs["callback"] = combined_callback

        ctx.compilation.metadata["stages_pass_info"] = process_staged_pass_manager(
            instance
        )

        history = original(instance, *args, **kwargs)

        ctx.compilation.duration_s = time.perf_counter() - start

        return history

    safe_patch(
        integration_name,
        qiskit.transpiler.StagedPassManager,
        "run",
        patched_staged_pass_manager_run,
        manage_run=False,
        extra_tags=extra_tags,
    )

    logger.debug("patched StagedPassManager.run")

    def patched_generate_preset_pass_manager(
        original,  # type: ignore[no-untyped-def]
        *args,
        **kwargs,
    ):
        """Patch the generate_preset_pass_manager function to log the backend
        information to the QProvRecord."""

        # Creating a pass manager must also work outside MLflow.
        if disable or mlflow.active_run() is None:
            return original(*args, **kwargs)

        logger.info(
            "Qiskit autologging integration is enabled for generate_preset_pass_manager."
        )

        ctx = _current_context.get()

        if ctx is None or not isinstance(ctx, QProvRecord):
            raise RuntimeError(
                "No active autolog context. Please call transpile() first."
            )

        optimization_level = kwargs.get("optimization_level", None)

        if optimization_level is not None:
            ctx.compilation.optimization_level = optimization_level
            mlflow.log_param("optimization_level", optimization_level)

        seed_transpiler = kwargs.get("seed_transpiler", None)

        if seed_transpiler is not None:
            ctx.compilation.seed_transpiler = seed_transpiler
            mlflow.log_param("seed_transpiler", seed_transpiler)

        backend = kwargs.get("backend", None)

        if backend is not None:
            ctx.quantum_computer = QuantumComputerProvenance(
                provider="IQM",
                backend_name=backend.name,
                num_qubits=getattr(backend, "num_qubits", None),
            )
            mlflow.log_param("backend_name", backend.name)

        return original(*args, **kwargs)

    safe_patch(
        integration_name,
        qiskit.transpiler,
        "generate_preset_pass_manager",
        patched_generate_preset_pass_manager,
        manage_run=False,
        extra_tags=extra_tags,
    )

    logger.debug("Patched generate_preset_pass_manager")

    def patched_backend_run(original, self, *args, **kwargs):
        job = original(self, *args, **kwargs)

        job_cls = job.__class__

        def patched_result(original_result, job_self, *r_args, **r_kwargs):
            result = original_result(job_self, *r_args, **r_kwargs)

            # log result here
            try:
                result.get_counts()
                # print("counts:", counts)
                # mlflow.log_dict(counts, "qiskit/result_counts.json")
            except Exception:
                pass

            return result

        safe_patch(
            "qiskit",
            job_cls,
            "result",
            patched_result,
        )

        return job

    safe_patch(
        integration_name,
        AerSimulator,
        "run",
        patched_backend_run,
    )

    def patched_activerun_exit(original, *args, **kwargs):
        """Patch the __exit__ method of ActiveRun to log the QProvRecord to MLflow when
        the run ends."""
        ctx = _current_context.get()

        if ctx is None or not isinstance(ctx, QProvRecord):
            raise RuntimeError(
                "No active autolog context. Please call transpile() first."
            )

        log_to_mlflow(ctx)

        return original(*args, **kwargs)

    safe_patch(
        integration_name,
        ActiveRun,
        "__exit__",
        patched_activerun_exit,
        manage_run=False,
        extra_tags=extra_tags,
    )

    def callback(pass_, dag, time, property_set, count):
        """Callback function for logging pass information during transpilation."""
        name = pass_.__class__.__name__

        ctx = _current_context.get()

        if ctx is None or not isinstance(ctx, QProvRecord):
            raise RuntimeError(
                "No active autolog context. Please call transpile() first."
            )

        pass_metadata = {
            "depth": dag.depth(),
            "size": dag.size(),
            "stage": find_stage_by_id(
                ctx.compilation.metadata["stages_pass_info"], id(pass_)
            ),
        }
        pass_metadata["resource_profile"] = analyze_dag(dag)


        # Compare circuit resources with the previous compiler pass.
        previous_metadata = (
            ctx.compilation.passes[-1].pass_metadata
            if ctx.compilation.passes
            else {}
        )

        # Circuit depth and operation-count changes.
        for metric in ("depth", "size"):
            previous_value = previous_metadata.get(metric)
            current_value = pass_metadata[metric]

            pass_metadata[f"delta_{metric}"] = (
                current_value - previous_value
                if previous_value is not None
                else None
            )

        # Two-qubit resource changes.
        current_profile = pass_metadata["resource_profile"]
        previous_profile = previous_metadata.get("resource_profile")

        for metric in ("two_qubit_gate_count", "two_qubit_depth"):
            previous_value = (
                previous_profile.get(metric)
                if previous_profile is not None
                else None
            )
            current_value = current_profile.get(metric)

            pass_metadata[f"delta_{metric}"] = (
                current_value - previous_value
                if current_value is not None and previous_value is not None
                else None
            )

        # Changes in individual gate counts (CX, CZ, ECR, etc.).
        current_gates = current_profile.get("gate_counts")
        previous_gates = (
            previous_profile.get("gate_counts")
            if previous_profile is not None
            else None
        )

        if isinstance(current_gates, dict) and isinstance(previous_gates, dict):
            all_gates = set(current_gates) | set(previous_gates)

            pass_metadata["delta_gate_counts"] = {
                gate: current_gates.get(gate, 0) - previous_gates.get(gate, 0)
                for gate in sorted(all_gates)
                if current_gates.get(gate, 0) != previous_gates.get(gate, 0)
            }
        else:
            pass_metadata["delta_gate_counts"] = None



        ctx.compilation.add_pass(
            pass_name=name,
            pass_index=count,
            pass_duration_s=time,
            pass_metadata=pass_metadata,
        )


def log_to_mlflow(record: QProvRecord):
    """Logs the QProvRecord to MLflow."""

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        transpilation_timeline = tmp / "transpilation_timeline.png"

        qprov_file = tmp / "qprov_record.json"
        qprov_file.write_text(record.to_json(indent=2, sort_keys=True))

        fig = plot_transpilation_timeline(list(record.compilation.passes))
        fig.savefig(transpilation_timeline, bbox_inches="tight")
        # Generate and save custom resource profile graphs.
        resource_figures = plot_resource_profiles(
            record.compilation.passes
        )

        if resource_figures:
            resource_dir = tmp / "resource_visualizations"
            resource_dir.mkdir(exist_ok=True)

            for metric_name, resource_fig in resource_figures.items():
                output_file = resource_dir / f"{metric_name}.png"

                resource_fig.savefig(
                    output_file,
                    dpi=160,
                    bbox_inches="tight",
                )

                plt.close(resource_fig)

        plt.close(fig)
        # Generate detailed compiler bottleneck reports.
        compiler_passes = list(record.compilation.passes)

        compiler_summary = summarize_compiler_passes(compiler_passes)
        compiler_figures = plot_compiler_bottlenecks(compiler_passes)

        compiler_dir = tmp / "compiler_bottlenecks"
        compiler_dir.mkdir(exist_ok=True)

        summary_file = compiler_dir / "summary.json"
        summary_file.write_text(
            json.dumps(compiler_summary, indent=2, sort_keys=True),
            encoding="utf-8",
        )

        for figure_name, figure in compiler_figures.items():
            output_file = compiler_dir / f"{figure_name}.png"

            try:
                figure.savefig(
                    output_file,
                    dpi=160,
                    bbox_inches="tight",
                )
            finally:
                plt.close(figure)

        run = mlflow.active_run()
        if run is None:
            raise RuntimeError("No active MLflow run. Please start a run first.")

        passes = sorted(record.compilation.passes, key=lambda p: p.pass_index)

        mlflow.log_metric("passes_count", len(passes))
        mlflow.log_metric("transpilation_duration", record.compilation.duration_s)
        mlflow.log_metric(
            "circuit_depth",
            passes[-1].pass_metadata.get("depth", 0) if passes else 0,
        )
        mlflow.log_metric(
            "circuit_size", passes[-1].pass_metadata.get("size", 0) if passes else 0
        )

        mlflow.log_artifacts(tmp)
