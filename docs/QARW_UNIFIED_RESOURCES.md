# Unified QARW Resource Estimation

## 1. Overview

Milestone 9.4 integrates existing logical fault-tolerant
and conditional surface-code resource estimators into
the unified QARW research framework.

The implementation reuses the established numerical
estimators without modifying their historical models,
benchmark datasets or scientific manifests.

Three distinct analysis layers are supported:

- Hardware-aware compiler profiling.
- Exact logical Clifford+T resource estimation.
- Conditional physical surface-code resource estimation.

These layers have separate metric semantics and must
not be interpreted as interchangeable measurements.

## 2. Logical resource estimation

The public Python API provides:

    from q8s.runtime.qarw import (
        LogicalResourceConfig,
        estimate_logical_resources,
    )

    logical = estimate_logical_resources(
        circuit,
        LogicalResourceConfig(
            max_decomposition_levels=32,
        ),
    )

The estimator reports:

- Allocated logical qubits.
- T-count.
- Dependency-aware T-depth.
- Clifford count.
- Logical magic-state demand.
- Expanded primitive gate counts.

The provided circuit is not transpiled or executed.

Supported primitive gate types and composite gate
definitions are validated before invoking the existing
logical resource estimator.

Unsupported rotations, unresolved parameters, classical
dependencies and unsupported operations are rejected.

The default recursive decomposition limit is 32,
with accepted integer values from 1 through 128.

T-depth is dependency-aware and is not globally
optimized. Arbitrary rotation synthesis is outside
the current unified estimation scope.

Logical qubit counts include all allocated circuit
qubits. Composite definitions are treated as their
declared implementations, without establishing
equivalence to an independently specified target.

## 3. Physical resource estimation

A single conditional physical scenario can be evaluated:

    from q8s.runtime.qarw import (
        SurfaceCodeAssumptions,
        estimate_physical_resources,
    )

    physical = estimate_physical_resources(
        logical,
        SurfaceCodeAssumptions(
            physical_error_rate=1e-3,
            factories=4,
        ),
    )

Physical scenarios use the existing
surface_code_serial_scenario_v1 model.

The dependency-aware logical T-depth is supplied as
an equal lower and upper input value. This does not
establish an optimized execution schedule.

The model reports conditional physical qubits,
code distance, patch accounting, active factories,
factory batches, modeled cycles, modeled runtime,
idealized T-layer time and failure-budget accounting.

## 4. Surface-code assumptions

The existing validated assumption fields are:

| Field | Default |
|---|---:|
| physical_error_rate | 0.001 |
| failure_budget | 0.01 |
| cycle_time_us | 1.0 |
| factories | 4 |
| factory_patches | 11 |
| factory_steps | 11 |
| residual_magic_error | 1e-7 |
| extra_data_patches_per_qubit | 1 |
| threshold | 0.01 |
| prefactor | 0.1 |
| max_distance | 99 |

Cycle time is expressed in microseconds.

The physical error rate must be positive and below
the assumed threshold.

The maximum code distance must be an odd integer
of at least three.

Configured factory availability is distinct from
active factory count, which is determined by the
existing model.

Residual magic-state error is exogenous and is not
derived from an independently established physical
factory design.

## 5. Multi-scenario physical estimation

The public API supports an ordered set of scenarios:

    from q8s.runtime.qarw import (
        estimate_physical_scenarios,
        SurfaceCodeAssumptions,
    )

    study = estimate_physical_scenarios(
        logical,
        [
            SurfaceCodeAssumptions(factories=1),
            SurfaceCodeAssumptions(factories=4),
            SurfaceCodeAssumptions(factories=0),
        ],
    )

The default study limit is 64 scenarios.

Equivalent duplicate assumptions are rejected after
normalization. Scenario order is preserved.

The scenario limit is configurable and does not
constitute a circuit memory or runtime guard.

Valid but infeasible scenarios are retained with
explicit diagnostic information.

Current infeasibility reason codes include:

- no_magic_factory
- magic_budget_exhausted
- distance_limit_exceeded

Infeasible scenarios do not receive fabricated
physical-qubit counts or runtime estimates.

Invalid logical input records or invalid assumptions
raise errors rather than becoming infeasible scenarios.

## 6. Unified workflow API

The unified workflow supports compiler profiling,
resource estimation or both within one request.

    from q8s.runtime.qarw import (
        parse_workflow_request,
        run_workflow_request,
    )

    request = parse_workflow_request({
        "schema_version": 1,
        "kind": "profile",
        "configuration": {
            "optimization_level": 2,
            "basis_gates": ["u", "cx"],
            "seed_transpiler": 42,
        },
        "resources": {
            "logical": {
                "max_decomposition_levels": 32,
            },
            "physical_scenarios": [
                {"factories": 1},
                {"factories": 4},
            ],
        },
    })

    result = run_workflow_request(
        circuit,
        request,
    )

    print(result.to_json())

Logical estimation operates on the original supplied
circuit, independently of compiler basis, optimization
level, topology, layout and seed.

When included in a compiler study, logical estimation
is performed once rather than once per compilation.

Invalid logical estimation inputs fail before
combined workflow compilation begins.

The original ProfilingRequest and dedicated profiling
parser remain available for backward compatibility.

## 7. Standalone command-line resource estimation

Create a versioned resources.json configuration:

    {
      "schema_version": 1,
      "kind": "resources",
      "resources": {
        "logical": {
          "max_decomposition_levels": 32
        },
        "physical_scenarios": [
          {
            "physical_error_rate": 0.001,
            "factories": 1
          },
          {
            "physical_error_rate": 0.001,
            "factories": 4
          },
          {
            "physical_error_rate": 0.0001,
            "factories": 4
          }
        ],
        "max_scenarios": 64
      }
    }

Execute:

    qarw resources \
        --circuit workload.qpy \
        --config resources.json \
        --output resources_result.json

An empty resources object requests logical estimation
with default settings.

Omitting physical_scenarios or providing an empty
physical scenario list requests logical estimation only.

The same resources object may be included in an
existing profile or study request.

Standalone resource results appear in the CLI result
field. Combined requests retain their original
compiler result and add a resources field.

An evaluated but infeasible physical scenario does not
constitute an operational failure. Its status and
diagnostic information are retained in the output.

## 8. Provenance and deterministic identities

The CLI preserves the source circuit file SHA-256,
filename, format and byte count.

Physical scenario identities are derived from the
normalized assumptions, logical input report digest
and physical model identifier.

Physical study identities also preserve scenario order.

The logical input report digest identifies the
structured resource report. It does not uniquely
identify the underlying quantum circuit.

The normalized request is preserved in CLI outputs.

Resource reports are deterministically serialized
under the validated software environment.

Compiler timing, timestamps and compiler provenance
record identifiers are not inherently deterministic.

## 9. Scientific limitations

Physical results are conditional model projections,
not measured hardware properties.

The surface-code model uses serial, non-overlapping
gate and factory cycles.

The model does not establish hardware-specific routing,
factory yield, injection circuitry or a calibrated
execution schedule.

Idealized T-layer time is not a full modeled execution
runtime.

No arbitrary rotation synthesis or physical quantum
circuit execution is performed.

The CLI validate command checks file loading,
configuration structure and basic compatibility.
It does not establish recursive logical gate
admissibility or evaluate physical feasibility.

The integration does not introduce cryptographic-scale
performance claims, unsupported cross-source rankings
or production-scale attack predictions.

No explicit MLflow study publication is performed
as part of this milestone.

## 10. Verified reference demonstration

The reference circuit contains three allocated qubits,
one Hadamard, one Toffoli and one additional T gate.

Logical results:

| Metric | Value |
|---|---:|
| Logical qubits | 3 |
| T-count | 8 |
| T-depth | 5 |
| Clifford count | 9 |
| Magic states | 8 |

Conditional physical results:

| Physical error | Configured factories | Distance | Physical qubits | Modeled runtime (s) |
|---|---:|---:|---:|---:|
| 0.001 | 1 | 11 | 4338 | 0.001155 |
| 0.001 | 4 | 11 | 13014 | 0.000429 |
| 0.0001 | 4 | 5 | 2646 | 0.000195 |
| 0.001 | 0 | INFEASIBLE | Not estimated | Not estimated |

The fourth scenario preserves the no_magic_factory
diagnostic.

Verified physical study SHA-256 identity:

1da2fd1daf9a0da97b9db7aefd68cd7e9ca8d3016adae2ec7938205b8516a339

Identical resource reports were verified across
standalone, combined profile and combined study
workflows, and across QPY and OpenQASM 2 inputs.

## 11. Integration validation

New dedicated tests introduced in Milestone 9.4:

- Logical resource estimation: 64 passed.
- Physical resource estimation: 42 passed.
- Unified workflow and CLI: 51 passed.

Total new dedicated tests: 157 passed.

Complete unified QARW integration suite:

- 324 passed.
- Zero failures.
- One existing dependency deprecation warning.

Additional historical compiler and resource
estimation compatibility suite:

- 35 passed.
- 25 subtests passed.
- Zero failures.

The two scoped regression suites contain a total
of 359 passing tests and 25 passing subtests.

The distributable q8s.runtime 0.3.0 wheel was built,
installed into temporary storage and independently
verified using the existing development dependencies.

All 14 QARW package modules and the qarw console-script
entry point were verified.

The installed wheel reproduced the reference logical
and physical results, completed four compiler
configurations and preserved output overwrite
protection.

A fresh dependency environment and a full repository
regression are outside this milestone's validation.

The existing logical and physical estimator modules,
historical scientific datasets and literature
benchmarking snapshot remain unchanged.

The verified literature MLflow import plan remains
unchanged and contains 118 runs and 59 research
artifacts.

Milestone 9.4 is complete within this documented scope.

## Scientific reporting and publication integration

Milestone 9.5 integrates the verified logical and
physical resource results with deterministic scientific
reporting, controlled physical scenario comparisons,
scientific visualizations and explicit MLflow publication.

The unified reporting workflow preserves the distinction
between compiler observations, logical resource estimates
and conditional physical resource projections.

Infeasible physical scenarios retain their original
diagnostic information and do not receive fabricated
numerical resource values.

See [Scientific Reporting and Verified MLflow Publication](QARW_REPORTING_MLFLOW.md)
for the current integrated report and publication workflow.
