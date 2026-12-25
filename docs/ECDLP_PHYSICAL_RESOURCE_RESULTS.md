# QARW — Physical Fault-Tolerant Resource Estimation for Quantum ECDLP

## 1. Research objective

Milestone 8.6 extends the QARW cryptographic resource profiler
from logical quantum circuit resource analysis to conditional
physical fault-tolerant resource estimation.

The study investigates the relationship between:

- Logical qubit requirements.
- Clifford+T resource estimates.
- T-count and bounded T-depth.
- Surface-code distance.
- Physical qubit requirements.
- Magic-state production capacity.
- Modeled execution time.
- Physical space-time cost.
- Physical error rates and residual magic-state errors.

The analysis compares the baseline and optimized RCCX-based
ECDLP arithmetic architectures under explicitly controlled
physical resource assumptions.

## 2. Experimental scope

The underlying ECDLP workload uses the toy elliptic curve

    y^2 = x^3 + 2x + 2 over F_17

with:

- Generator G = (5, 1).
- Public point Q = (0, 6).
- Group order = 19.
- Reference discrete logarithm = 7.

The study uses 60 unique logical resource configurations.

Of these:

- 48 satisfy the logical resource estimation prerequisites.
- 12 are unavailable because of unmet rotation synthesis precision.

The logical workload estimates are based on validated component
compositions and must not be interpreted as measured execution
of complete fault-tolerant ECDLP circuits.

## 3. Physical resource estimation methodology

The physical estimator uses a conditional surface-code model
with explicit accounting for:

- Odd surface-code distances.
- Logical data patches and additional data patches.
- Magic-state factory patches.
- Magic-state production cycles.
- Logical patch failure contributions.
- Residual magic-state failure contributions.
- A configurable modeled failure budget.
- Serial non-overlapping gate and factory execution.

The estimator searches for the minimum supported odd code distance
satisfying the modeled failure budget.

Logical T-depth bounds are preserved as resource information.
They are not interpreted as an actual physical execution schedule.

Residual magic-state error is an externally supplied assumption.
Factory realizability at the assumed fidelity is not established.

The estimator distinguishes:

- OK: the scenario satisfies the modeled resource constraints.
- INFEASIBLE: the scenario cannot satisfy the modeled constraints.
- NOT_EVALUATED: the logical workload prerequisites are unmet.

An infeasible scenario is not proof that the workload is
physically impossible under every fault-tolerant architecture.

## 4. Reference physical scenarios

The reference assumptions are:

| Parameter | Value |
|---|---:|
| Physical error rate | 1e-3 |
| Surface-code threshold | 1e-2 |
| Logical error prefactor | 0.1 |
| Failure budget | 0.01 |
| Surface-code cycle time | 1 microsecond |
| Magic-state factories | 4 |
| Patches per factory | 11 |
| Factory steps | 11 |
| Additional data patches per logical qubit | 1 |
| Maximum code distance | 99 |

Two residual magic-state error assumptions are compared:

- Legacy magic-state error: 1e-7.
- Low magic-state error: 1e-10.

### Reference results

| Scenario | OK | INFEASIBLE | NOT_EVALUATED |
|---|---:|---:|---:|
| Legacy magic-state error | 0 | 48 | 12 |
| Low magic-state error | 48 | 0 | 12 |

Under the low residual magic-state error assumption, the feasible
reference configurations have the following resource ranges:

| Metric | Minimum | Maximum |
|---|---:|---:|
| Code distance | 23 | 25 |
| Physical qubits | 217742 | 284772 |
| Modeled serial runtime (seconds) | 288.416964 | 2319.785350 |

These values are conditional toy-curve projections, not measured
hardware requirements or estimates for production cryptocurrencies.

## 5. Architecture comparison

The following example uses:

- Scalar register widths k = 5 and ell = 5.
- CCX-chain decomposition policy.
- Rotation synthesis tolerance = 1e-3.
- Physical error rate = 1e-3.
- Residual magic-state error = 1e-10.
- Four magic-state factories.
- Cycle time = 1 microsecond.

| Architecture | Code distance | Physical qubits | Runtime (s) |
|---|---:|---:|---:|
| Baseline | 25 | 277278 | 2319.79 |
| Optimized RCCX | 25 | 284772 | 1843.72 |

For this selected configuration, the optimized architecture provides
approximately 20.52% lower modeled runtime while requiring
approximately 2.70% more physical qubits.

This improvement is configuration-dependent. Under the RCCX-chain
policy, the corresponding full-width architecture runtimes are
equal at the reported precision, while the optimized architecture
requires more physical qubits.

Therefore, the results do not establish universal superiority
of either architecture.

## 6. Magic-state factory scaling

The factory study evaluates:

    1, 2, 4, 8, 16 and 32 factories

while holding the remaining reference hardware assumptions fixed.

The study contains 360 physical scenario records:

- 288 OK.
- 72 NOT_EVALUATED.
- 0 INFEASIBLE.

The four-factory configuration reproduces the corresponding
reference scenario.

### Selected full-width CCX-chain comparison

| Factories | Baseline qubits | Baseline time (s) | Optimized qubits | Optimized time (s) |
|---:|---:|---:|---:|---:|
| 1 | 271002 | 6628.63 | 279744 | 5221.48 |
| 2 | 247302 | 3592.40 | 254796 | 2840.72 |
| 4 | 277278 | 2319.79 | 284772 | 1843.72 |
| 8 | 337230 | 1683.48 | 344724 | 1345.22 |
| 16 | 457134 | 1365.33 | 464628 | 1095.97 |
| 32 | 696942 | 1206.25 | 704436 | 971.35 |

The results demonstrate a modeled space-time trade-off.

Increasing the number of factories reduces magic-state production
time, but generally increases the physical qubit footprint.

The one-factory configuration is dominated by the two-factory
configuration in both selected architecture examples.

Among the tested factory counts, eight factories minimize modeled
qubit-seconds for these two selected logical configurations:

| Architecture | Qubit-seconds |
|---|---:|
| Baseline | 567719833.94 |
| Optimized RCCX | 463730868.90 |

This corresponds to approximately 18.32% lower modeled space-time
cost for the optimized architecture in this specific comparison.

The optimal factory count is workload-dependent and model-dependent.

## 7. Hardware sensitivity analysis

The hardware sensitivity study evaluates the Cartesian product of:

- Physical error rates: 1e-4, 1e-3 and 3e-3.
- Residual magic-state errors: 1e-7, 1e-9 and 1e-10.
- Cycle times: 0.1, 1 and 10 microseconds.

The factory count is fixed at four.

This produces 27 hardware scenarios and 1620 resource records:

- 738 OK.
- 558 INFEASIBLE.
- 324 NOT_EVALUATED.

For each fixed physical error rate and cycle time, the 48 eligible
logical configurations have the following feasibility outcomes:

| Residual magic-state error | Feasible configurations |
|---|---:|
| 1e-7 | 0 / 48 |
| 1e-9 | 34 / 48 |
| 1e-10 | 48 / 48 |

### Physical error rate comparison

The following results use the selected full-width CCX-chain workload,
four factories, residual magic-state error 1e-10 and a cycle time
of 1 microsecond.

| Physical error | Architecture | Distance | Physical qubits | Runtime (s) |
|---|---|---:|---:|---:|
| 1e-4 | Baseline | 13 | 74814 | 1206.29 |
| 1e-4 | Optimized RCCX | 13 | 76836 | 958.74 |
| 1e-3 | Baseline | 25 | 277278 | 2319.79 |
| 1e-3 | Optimized RCCX | 25 | 284772 | 1843.72 |
| 3e-3 | Baseline | 51 | 1154622 | 4732.36 |
| 3e-3 | Optimized RCCX | 49 | 1094628 | 3613.69 |

The model predicts that increasing physical error rates can
substantially increase code distance and physical qubit requirements.

The study also verifies 540 cycle-time invariance groups.

Within the model, changing only cycle time scales execution duration
linearly without changing feasibility, code distance or physical
qubit requirements.

## 8. Consolidated experimental results

| Study | Records | OK | INFEASIBLE | NOT_EVALUATED |
|---|---:|---:|---:|---:|
| Reference scenarios | 120 | 48 | 48 | 24 |
| Factory trade-offs | 360 | 288 | 0 | 72 |
| Hardware sensitivity | 1620 | 738 | 558 | 324 |
| Total | 2100 | 1074 | 606 | 420 |

The total includes repeated logical configurations under different
physical assumptions and overlapping control scenarios.

It does not represent 2100 distinct quantum circuits.

## 9. Artifacts and visualizations

Physical resource artifacts are stored below:

    benchmark_outputs/ecc_ecdlp/physical_resources/

The study includes:

- Integrity-verified logical inputs.
- Reference physical resource scenarios.
- Magic-state factory trade-offs.
- Hardware sensitivity results.
- Comparative reports.
- MLflow import verification receipts.

The comparative reports include:

- scenario_coverage.png
- architecture_tradeoffs.png
- factory_scaling.png
- factory_pareto_space_time.png
- physical_error_sensitivity.png
- magic_error_feasibility.png
- cycle_time_scaling.png
- summary_metrics.json
- physical_resource_report.md
- report_manifest.json

Experiment manifests provide artifact checksums and record
scenario assumptions and provenance.

The reporting stage verifies its source data integrity before
generating consolidated results.

## 10. MLflow integration

Experiment:

    QARW-ECC-ECDLP-Physical-Resources

The validated import contains:

- 2 reference scenario runs.
- 6 factory scaling runs.
- 27 hardware sensitivity runs.
- 1 consolidated study summary run.

Total: 36 runs.

The initial import created 36 runs.
The repeated import created no additional runs and skipped all 36.

Both imports verified:

- 36 configuration artifacts.
- 25 snapshot artifacts.

Validated snapshot:

    ea9ed522b281d1181075877f88e6f6d5874bd8c7563d075081a7bf56e13c1572

Original experiment ID:

    600194927140297232

Original summary run ID:

    76be57755fcf4666b090483db9f1cfc7

MLflow identifiers are specific to the original tracking store.
The snapshot hash identifies the validated study contents.

## 11. Reproducibility

Repository:

    https://github.com/JurcaDavid10/runtime

Branch:

    feature/crypto-resource-profiler

Validated implementation commit:

    c23efa8

The physical resource study can be reproduced from the committed
logical datasets, scenario assumptions, benchmark entry points
and experiment manifests.

The main entry points are:

    benchmark_ecc_ecdlp_surface_code.py
    benchmark_ecc_ecdlp_factory_tradeoffs.py
    benchmark_ecc_ecdlp_hardware_sensitivity.py
    report_ecc_ecdlp_physical_resources.py
    import_ecc_ecdlp_physical_mlflow.py

Use the CLI help for each entry point to inspect its supported
arguments and output directory configuration.

Regenerate the stages in dependency order:

1. Integrity-verified logical inputs.
2. Reference physical scenarios.
3. Factory trade-offs.
4. Hardware sensitivity.
5. Consolidated reports.
6. MLflow import and artifact verification.

The original logical-input integration can be identified in
commit 022be06.

With the local MLflow tracking server running, the verified
import command is:

    python import_ecc_ecdlp_physical_mlflow.py \
        --tracking-uri http://127.0.0.1:5002 \
        --receipt benchmark_outputs/ecc_ecdlp/physical_resources/mlflow_import/verification_receipt.json

Repeating an import into the same validated tracking store should
not create duplicate runs for the same study snapshot.

## 12. Final regression validation

Validation performed on 2026-12-25.

Environment:

- macOS on Apple Silicon.
- Apple M2.
- 16 GB RAM.
- Python 3.10.22.

Command:

    python -m pytest -q --ignore-glob='*qrisp*'

Results:

- 718 tests passed.
- 35 subtests passed.
- 2 tests skipped.
- 0 test failures.
- 1 dependency deprecation warning.
- Execution time: 1874.08 seconds (31 minutes and 14 seconds).

The regression excludes Qrisp-specific tests.
The two additional skip reasons were not included in the recorded
terminal output.

The recorded warning concerns the OpenTelemetry logs API.

Git whitespace validation also completed successfully.

## 13. Implementation history

| Commit | Contribution |
|---|---|
| 9457c64 | Bounded ECDLP surface-code resource estimation |
| 022be06 | Integrity-verified logical dataset integration |
| f5723b7 | Physical resource reference scenarios |
| ba372de | Magic-state factory trade-offs |
| 9683f9d | Hardware sensitivity analysis |
| 21bca6e | Comparative reports and visualizations |
| c23efa8 | Idempotent MLflow integration and artifact verification |

## 14. Scientific limitations

The results must be interpreted within the following boundaries:

- The workload uses a toy elliptic curve over F_17.
- Physical resource results are model-based projections.
- Logical resource estimates use validated component compositions.
- No complete physical fault-tolerant ECDLP execution was performed.
- Residual magic-state error is externally specified.
- Factory realizability at the assumed fidelity is not established.
- The serial model does not fully represent routing, measurement,
  injection and scheduling overheads.
- Rotation synthesis approximation is separate from the modeled
  patch and magic-state failure budget.
- T-depth bounds are not actual physical schedules.
- Architecture comparisons depend on the decomposition policy,
  workload and hardware assumptions.
- No direct extrapolation to secp256k1 or other production
  cryptographic curves is established by this study.

## 15. Conclusion

Milestone 8.6 establishes an integrated, reproducible framework
for conditional physical fault-tolerant resource estimation of
toy-curve quantum ECDLP workloads.

The framework connects logical resource profiling, surface-code
estimation, magic-state factory analysis, hardware sensitivity,
comparative visualizations and experiment tracking.

It demonstrates how quantum arithmetic architecture choices and
physical hardware assumptions affect modeled feasibility,
execution time, physical qubit requirements and space-time cost.

The results provide a validated foundation for subsequent
cryptographic workload scaling research.
