# QARW Limitations and Threats to Validity

## 1. Purpose and scope

This document defines the scientific and technical boundaries
of the current QARW project delivery.

QARW provides an integrated workflow for quantum circuit
construction, compiler profiling, logical resource estimation
and conditional physical resource estimation.

The documented results must be interpreted within the
workloads, configurations, validation methods, decomposition
policies and execution models used to obtain them.

This checkpoint establishes a completed QARW project scope.
It does not establish the completion of all possible
research extensions.

Supporting documentation:

- [Research inventory](QARW_RESEARCH_INVENTORY.md)
- [Consolidated research findings](QARW_CONSOLIDATED_RESEARCH_FINDINGS.md)
- [Scientific contributions](QARW_SCIENTIFIC_CONTRIBUTIONS.md)
- [Delivery validation record](qarw_delivery_validation.json)

## 2. Resource abstraction and construct validity

QARW distinguishes four principal resource abstraction levels.

| Level | Resource interpretation | Main limitation |
| --- | --- | --- |
| Source | Circuit construction and operation structure | Does not include compilation or physical execution overhead |
| Compiled | Resources after a selected compilation configuration | Depends on compiler, basis, topology and optimization policy |
| Logical | Clifford+T resources under specified decomposition policies | Does not determine physical execution requirements independently |
| Physical | Conditional fault-tolerant resource projections | Depends on the assumptions of the selected physical model |

Metrics from different resource levels must not be interpreted
as directly interchangeable.

A reduction in compiled depth does not necessarily imply
a proportional reduction in logical T-count or physical runtime.

For example, QARW-F06 and QARW-F10 demonstrate that compiled
architecture improvements can coexist with unchanged T-count
under matched logical lowering policies.

Mitigation:

- Preserve the resource level of every reported metric.
- Compare equivalent metrics under matched configurations.
- Document decomposition and estimation assumptions.
- Report qubit, gate-count and depth trade-offs separately.

## 3. Compiler and hardware-model validity

Compiled circuit resources depend on:

- Compiler implementation and version.
- Optimization level.
- Transpiler seed.
- Target gate basis.
- Connectivity and coupling constraints.
- Layout and routing decisions.

QARW-F07 and QARW-F08 demonstrate that topology and
gate-basis choices influence compilation overhead and
the observed compiler bottlenecks.

Compiler timing additionally depends on the classical
execution environment and system conditions.

Hardware-aware compilation does not constitute execution
on the corresponding quantum hardware.

A lower compiled gate count does not independently
establish improved fidelity, lower experimental runtime
or higher probability of successful execution.

Mitigation:

- Use multiple seeds where included in the benchmark design.
- Compare architectures using matched compiler configurations.
- Preserve topology and basis information.
- Separate compiler execution time from quantum execution time.
- Retain the original benchmark artifacts.

## 4. Cryptographic workload and scalability limitations

The fixed-field cryptographic workload uses a toy prime
field with modulus 17.

Parameterized arithmetic and elliptic-curve studies extend
the analysis to additional small prime fields, including
field widths from 3 to 9 bits in the parameterized
ECDLP logical study.

These experiments investigate reversible architecture
behavior, resource growth and methodological trade-offs.

They do not establish production-scale cryptographic
performance.

In particular, QARW-F04 and QARW-F05 demonstrate substantial
resource reductions for dedicated toy-field lookup-based
squaring and inversion.

These results depend on the implemented field size and
construction strategy.

A small-field lookup advantage does not establish an
asymptotic advantage over arithmetic-based implementations.

QARW-F16 and QARW-F17 extend the observed resource coverage,
but do not validate extrapolation to production-scale
elliptic-curve cryptography.

Mitigation:

- Explicitly identify field sizes and workload parameters.
- Distinguish fixed-field and parameterized implementations.
- Preserve architecture-specific construction assumptions.
- Avoid unsupported production-scale extrapolation.
- Avoid interpreting toy ECDLP recovery as evidence
  of a practical cryptographic attack.

## 5. Experimental coverage and selection limitations

Not every theoretically supported configuration could be
measured within the available classical resource budget.

QARW uses resource guards and configuration-status records
to distinguish successful measurements from configurations
that were not completed or attempted.

The scalar-multiplication coverage in QARW-F11 and the
double-scalar-multiplication coverage in QARW-F12 demonstrate
that compiler coverage can be narrower than construction
and logical resource coverage.

This can introduce selection effects: the configurations
that remain measurable are not necessarily representative
of every configuration in the intended study.

A configuration affected by a memory guard or execution
policy does not establish that the corresponding quantum
algorithm is invalid or impossible.

Mitigation:

- Preserve measured and unmeasured configuration statuses.
- Report the denominator of each coverage assessment.
- Avoid treating missing resources as zero-valued measurements.
- Compare only configurations with the required evidence.
- Distinguish observed measurements from analytical estimates.

## 6. Hierarchical resource estimation limitations

Large reversible circuits can become expensive to construct,
expand and compile directly using classical computing resources.

Some QARW studies therefore use verified hierarchical
composition and compact circuit representations.

This methodology supports resource accounting without
requiring every larger circuit to be fully expanded.

However, hierarchical or compositional depth bounds must
not be interpreted as exact scheduled circuit depths.

QARW-F14 demonstrates the resource benefits of selected
compact complete-addition constructions and their
comparison with directly measurable configurations.

Such verification supports the specified composition
methodology but does not independently establish complete
functional equivalence for every possible parameter value.

Mitigation:

- Distinguish direct measurements from hierarchical estimates.
- Identify upper and lower bounds explicitly.
- Validate compositions against directly measurable cases.
- Preserve component-level evidence and provenance.
- Avoid claiming exact depth where only bounds are available.

## 7. Functional correctness and internal validity

QARW contains functional correctness tests, arithmetic
reference comparisons, inverse round-trip validation and
phase-aware validation for relevant circuit constructions.

These checks reduce the risk of interpreting an incorrect
circuit as a valid resource improvement.

Relative-phase constructions require particular care,
because agreement on classical output values alone does
not establish quantum phase equivalence.

The existing validation is bounded by the implemented
tests, supported inputs and selected parameterizations.

Passing the validation suite is not equivalent to a formal
proof of correctness for arbitrary circuits and field sizes.

Mitigation:

- Use independent classical reference computations.
- Validate representative and exhaustive domains where feasible.
- Apply phase-aware checks where required.
- Validate inverse operations and workspace restoration.
- Retain regression tests when extending circuit architectures.

## 8. Logical fault-tolerant estimation limitations

Logical resource estimates depend on the selected
gate-decomposition and lowering policies.

Different valid decompositions may produce different
logical qubit counts, T-counts and T-depths.

QARW-F06, QARW-F10 and QARW-F13 illustrate the importance
of identifying the architecture and decomposition policy
used in each comparison.

When both architecture and lowering policy differ, an
observed resource improvement cannot be attributed
exclusively to architecture selection.

Rotation synthesis additionally introduces
precision-dependent resource requirements.

Logical T-depth bounds must not be presented as exact
scheduled execution durations.

Mitigation:

- Compare matched lowering policies when isolating
  architecture effects.
- Record rotation-synthesis precision assumptions.
- Preserve exact counts and analytical bounds separately.
- Avoid interpreting logical gate counts as physical
  execution measurements.

See [Unified resource estimation](QARW_UNIFIED_RESOURCES.md).

## 9. ECDLP Fourier sampling and recovery limitations

QARW integrates reversible elliptic-curve oracle
constructions, Fourier transformations and classical
candidate-recovery methodology.

The recovery analysis is performed within the supported
toy-field and idealized sampling assumptions.

Conditional scalar-state and reference-distribution
sampling must be distinguished from full arithmetic
statevector simulation and physical quantum execution.

QARW-F15 demonstrates that changing Fourier-register
width can affect modeled recovery probability,
per-run resources and estimated repetition costs.

These quantities describe the selected model and
recovery procedure.

They do not establish equivalent success probabilities
under arbitrary physical noise or hardware conditions.

Mitigation:

- Identify the sampling method used for each experiment.
- Report the Fourier register configuration.
- Distinguish observed sampling outcomes from modeled
  repetition requirements.
- Verify recovered candidates against the classical
  elliptic-curve reference.
- Avoid presenting idealized probabilities as measured
  hardware success probabilities.

## 10. Physical fault-tolerant modeling limitations

The physical resource analysis uses conditional
surface-code scenarios.

The resulting estimates depend on assumptions including:

- Physical error rates and error-correction parameters.
- Surface-code cycle times.
- Logical failure budgets.
- Residual magic-state error assumptions.
- Factory configurations and production throughput.
- The selected execution and scheduling model.

The implemented serial scenario model does not represent
a complete hardware-level execution schedule.

Residual magic-state error assumptions are model inputs,
not independently measured properties of a real factory.

Rotation-synthesis precision and logical depth bounds
must retain their separate interpretations.

QARW-F18 demonstrates cycle-time sensitivity.

QARW-F19 distinguishes recovery scenario classifications,
including physically infeasible configurations and
configurations without a logical recovery certificate.

QARW-F20 demonstrates that preferred factory configurations
depend on the selected optimization objective.

A certified scenario is certified within the specified
model and assumptions. It is not a guarantee of
successful real-world quantum execution.

Mitigation:

- Preserve model names and configuration assumptions.
- Report scenario classifications explicitly.
- Perform sensitivity analysis across selected parameters.
- Separate qubit, runtime and space-time objectives.
- Avoid treating conditional physical estimates as
  empirical quantum hardware measurements.

## 11. Literature comparison and external validity

Published quantum resource estimates can differ in:

- Algorithm and circuit construction.
- Cryptographic field and problem size.
- Resource-counting conventions.
- Decomposition and synthesis policies.
- Error-correction assumptions.
- Hardware and factory models.
- Runtime and depth definitions.

These differences restrict direct numerical comparisons.

The consolidated QARW literature analysis distinguishes
contextual evidence from directly comparable evidence.

The QARW-specific logical literature comparisons are
classified as contextual-only under the implemented
comparability methodology.

The current evidence therefore does not support a
numerical superiority ranking of QARW against the
reviewed production-scale ECDLP implementations.

Mitigation:

- Preserve the original source and metric semantics.
- Classify comparisons before interpreting numerical values.
- Document differences in workload and estimation assumptions.
- Avoid unsupported comparative performance claims.
- Distinguish literature context from experimental baselines.

See [ECDLP literature benchmarking](ECDLP_LITERATURE_BENCHMARKING.md).

## 12. Reproducibility and environment limitations

QARW integrates deterministic configuration records,
benchmark manifests, resource reports, regression tests
and MLflow experiment tracking.

Historical research artifacts are preserved through
the verified research inventory and SHA-256 evidence index.

Nevertheless, exact reproduction may depend on:

- Python and external package versions.
- Qiskit compiler behavior.
- Operating system and classical hardware.
- Available memory and execution budget.
- Optional dependencies and supported SDKs.
- MLflow tracking and artifact-store availability.

The preserved results were obtained across the recorded
development and benchmarking environments.

The delivery validation record defines the scope of
the verified scientific reproduction, historical artifact
integrity, MLflow publication verification and software checks.

It does not imply that every historical benchmark was
rerun during the final delivery validation.

Mitigation:

- Preserve environment and configuration metadata.
- Retain original benchmark results and manifests.
- Use explicit seeds where applicable.
- Validate artifact integrity before scientific reuse.
- Document the exact scope of reproduction checks.
- Distinguish local MLflow verification from availability
  of an external tracking deployment.

## 13. General-purpose workflow limitations

The unified QARW profiling workflow is not restricted
to its predefined cryptographic workloads.

Supported user-provided quantum circuits can be analyzed
through the public interfaces.

However, compiler compatibility does not imply that
every circuit is supported by every logical estimator
or physical estimation workflow.

Some circuit operations may require additional
decomposition, synthesis or compatibility handling.

The workflow does not automatically optimize arbitrary
quantum algorithms or guarantee an optimal circuit.

Mitigation:

- Document supported inputs and analysis capabilities.
- Validate circuit and configuration compatibility.
- Retain explicit resource-estimation policies.
- Report unsupported operations rather than silently
  assigning invalid resource estimates.

See [QARW CLI documentation](QARW_CLI.md).

## 14. Consolidated threats to validity

| Threat category | Principal concern | Existing mitigation | Remaining limitation |
| --- | --- | --- | --- |
| Construct validity | Incorrect interpretation of resource metrics | Explicit resource levels and metric semantics | Metrics remain model-dependent |
| Internal validity | Incorrect circuit behavior or confounded comparisons | Functional and phase-aware tests; matched configurations | Validation has bounded coverage |
| External validity | Generalization beyond tested workloads | Parameterized studies and literature context | Production-scale applicability remains unvalidated |
| Conclusion validity | Overinterpretation of measured or modeled results | Multi-seed studies, coverage reporting and explicit bounds | Not all configurations have equivalent evidence |
| Reproducibility | Environment and dependency differences | Manifests, hashes, tests and provenance | Exact reproduction can require substantial resources |

These threats define the interpretation boundaries of
the current scientific findings.

They do not invalidate properly scoped results.

## 15. Opportunities for further development

Potential extensions beyond the current QARW delivery include:

- Broader parameterized cryptographic workloads.
- Improved scalable reversible arithmetic architectures.
- Additional circuit optimizations and decomposition policies.
- More extensive compiler and architecture comparisons.
- Improved analytical scaling methodology.
- More detailed fault-tolerant scheduling and factory models.
- Hardware-oriented validation where resources permit.
- Broader compatibility with user-provided circuits.
- Integration with complementary quantum research projects.

These extensions are future research opportunities,
not completed capabilities of the current delivery.

## 16. Scientific interpretation boundary

The current QARW project establishes a validated,
reproducible and extensible quantum resource analysis
workflow within its documented scope.

Its contributions include controlled resource comparisons,
reversible cryptographic workload implementations,
compiler behavior analysis, logical resource estimation,
conditional physical modeling and provenance-preserving
research reporting.

The current evidence does not establish production-scale
cryptographic feasibility, universal architecture superiority,
unrestricted circuit compatibility or actual execution
performance on fault-tolerant quantum hardware.

Scientific claims must remain consistent with the
documented evidence, validation coverage and assumptions.
