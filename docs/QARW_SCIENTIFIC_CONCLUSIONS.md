# QARW Consolidated Scientific Conclusions

## 1. Purpose

This document consolidates the principal scientific
conclusions supported by the current QARW project.

The conclusions are derived from the verified research
inventory, benchmark artifacts, consolidated findings,
scientific contribution analysis and documented
limitations.

The scientific baseline is preserved at commit:

`e8662b89b5884550d4aa9292575c9da040c9cb95`

The consolidated research evidence covers 25 benchmark
families and contains 20 selected scientific findings
supported by 19 verified source artifacts.

This document does not introduce new experimental
measurements or claim results beyond the documented
evidence.

Supporting documentation:

- [Research inventory](QARW_RESEARCH_INVENTORY.md)
- [Consolidated research findings](QARW_CONSOLIDATED_RESEARCH_FINDINGS.md)
- [Scientific contributions](QARW_SCIENTIFIC_CONTRIBUTIONS.md)
- [Limitations and threats to validity](QARW_LIMITATIONS_AND_VALIDITY.md)

## 2. Research problem addressed

Quantum circuit resource analysis involves several
distinct abstraction levels.

Circuit construction choices influence source resources,
compiler behavior, logical fault-tolerant requirements
and conditional physical execution costs.

However, improvements observed at one abstraction level
do not necessarily produce equivalent improvements
at another level.

Architecture comparisons can additionally depend on
compilation targets, gate-decomposition policies,
hardware connectivity and physical execution assumptions.

QARW addresses the need to investigate these relationships
within an integrated and reproducible research workflow.

The project combines controlled cryptographic workloads
with reusable circuit analysis interfaces, structured
resource reports and experiment provenance.

## 3. Conclusion 1: Circuit architecture influences compiled resources

Controlled modular arithmetic benchmarks demonstrate
that circuit construction choices materially influence
compiled resource requirements.

Representative results for the fixed toy field F17,
at optimization level 3, include:

| Workload | Baseline depth | Alternative depth | Depth reduction |
| --- | ---: | ---: | ---: |
| Modular addition | 3,307 | 1,664 | 49.68% |
| Modular subtraction | 3,035 | 1,645 | 45.80% |
| Modular multiplication | 34,479 | 25,065 | 27.30% |
| Dedicated squaring | 26,110 | 4,174 | 84.01% |
| Dedicated inversion | 142,656 | 6,295 | 95.59% |

The first three comparisons concern the tested arithmetic
architecture alternatives.

The squaring and inversion comparisons concern their
respective specialized small-field implementations.

These results demonstrate that architecture selection
and operation-specific specialization can substantially
reduce compiled depth within the investigated workloads.

The magnitude of improvement is workload-dependent.

Some alternatives require additional qubits, while
selected dedicated constructions reduce both qubits
and compiled operations.

The large improvements obtained through toy-field
lookup-based specialization do not establish an
asymptotic advantage for production-scale fields.

Supporting findings:

- QARW-F01: Modular addition.
- QARW-F02: Modular subtraction.
- QARW-F03: Modular multiplication.
- QARW-F04: Dedicated modular squaring.
- QARW-F05: Dedicated modular inversion.

## 4. Conclusion 2: Resource improvement is a multi-level trade-off

Compiled resource reductions must not be interpreted
as automatic reductions in logical fault-tolerant costs.

In the matched logical multiplication comparison,
both architectures have a T-count of 17,006.

The alternative increases the logical qubit count
from 23 to 25 while slightly reducing T-depth.

The matched logical complete-addition comparison
similarly demonstrates unchanged T-count under its
selected relative-phase lowering policy.

These observations establish the importance of separating:

- Circuit architecture.
- Compiler transformation policy.
- Logical decomposition policy.
- Logical width and non-Clifford gate requirements.

A comparison that changes both the architecture and
the lowering policy measures their combined effect.

It does not independently isolate the improvement
attributable to either choice.

The preferred implementation therefore depends on
the resource metric and constraints of interest.

Supporting findings:

- QARW-F06: Matched logical multiplication.
- QARW-F10: Complete point addition with matched lowering.
- QARW-F13: Full-width toy ECDLP logical comparison.

## 5. Conclusion 3: Compilation behavior depends on execution constraints

Hardware-aware compilation benchmarks demonstrate
that connectivity constraints influence circuit resources.

The optimized arithmetic architecture retains an
absolute CX-count advantage across the tested
connectivity configurations.

However, the magnitude of the advantage varies between
the unrestricted, linear, grid and heavy-hex cases.

Compiler profiling also demonstrates changes in the
dominant compiler stage under different configurations.

For the investigated baseline workload, constrained
linear connectivity produces a layout-dominated
bottleneck, while unrestricted compilation produces
an optimization-dominated bottleneck.

This demonstrates the value of combining final circuit
resource metrics with detailed compiler profiling.

A final gate count alone does not explain where
compilation overhead originates.

Hardware-aware compilation remains a compiler-level
experiment rather than a physical hardware execution.

Supporting findings:

- QARW-F07: Hardware-aware architecture comparison.
- QARW-F08: Compiler bottleneck changes.

## 6. Conclusion 4: Arithmetic improvements can be investigated in composed workloads

The research extends reversible arithmetic from
individual operations to complete elliptic-curve
computational structures.

The implemented workloads include point operations,
complete addition, scalar multiplication,
double-scalar multiplication and bounded ECDLP
circuit integration.

For complete point addition, the investigated
optimization-level-3 compiled depth decreases
from 1,192,484 to 790,362.

This demonstrates that meaningful architecture-level
differences can be observed in a substantially
larger composed workload.

However, larger circuits also introduce classical
construction and compilation constraints.

The scalar-multiplication and double-scalar-multiplication
studies demonstrate that direct compiler coverage
can be narrower than construction and logical
resource coverage.

Hierarchical composition provides an additional
method for investigating resource requirements
where direct expansion becomes expensive.

Compositional resource estimates and depth bounds
must retain their documented interpretations.

Supporting findings:

- QARW-F09: Complete elliptic-curve point addition.
- QARW-F11: Scalar multiplication coverage.
- QARW-F12: Double-scalar multiplication coverage.
- QARW-F14: Parameterized complete-addition composition.

## 7. Conclusion 5: Scalability requires explicit evidence and methodology

The parameterized arithmetic and ECDLP studies
extend the investigation beyond the original
fixed toy-field implementation.

The parameterized ECDLP logical coverage includes
4,128 configurations across the investigated
3-to-9-bit field-width range.

This establishes a broader empirical and analytical
resource dataset within the supported small-field domain.

The Fourier studies additionally demonstrate that
register-width selection introduces a trade-off
between per-run circuit resources and modeled
recovery requirements.

An increase in per-run resources may improve
the modeled probability of verified recovery
and reduce the required number of repetitions.

Therefore, minimizing an individual circuit
resource metric does not necessarily minimize
the modeled total cost of obtaining a verified result.

These conclusions are conditional on the selected
workload, idealized sampling methodology and
recovery assumptions.

The investigated parameter range does not establish
production-scale cryptographic feasibility.

Supporting findings:

- QARW-F15: Fourier register-width recovery trade-off.
- QARW-F16: Parameterized arithmetic resource coverage.
- QARW-F17: Parameterized ECDLP logical coverage.

## 8. Conclusion 6: Physical resource preferences depend on the objective

Conditional fault-tolerant resource estimation
demonstrates that logical resource requirements
do not uniquely determine physical execution costs.

Physical estimates depend on parameters including
error-correction assumptions, surface-code cycle
times and magic-state factory configurations.

The sensitivity studies demonstrate the influence
of hardware-model parameters on estimated resources.

Recovery scenario classification further distinguishes
configurations with model-based recovery certificates
from physically infeasible configurations or those
without a logical recovery certificate.

The factory-choice studies demonstrate that
configurations preferred for minimizing physical
qubits may differ from those preferred for minimizing
runtime or physical qubit-time consumption.

Consequently, a single configuration cannot be
assumed to be universally optimal independently
of the resource objective and model assumptions.

These are conditional physical resource projections,
not measurements from fault-tolerant quantum hardware.

Supporting findings:

- QARW-F18: Surface-code cycle-time sensitivity.
- QARW-F19: Physical-recovery scenario classification.
- QARW-F20: Objective-dependent magic-state factory choices.

## 9. Literature positioning

The consolidated literature analysis provides
scientific context for interpreting QARW's
cryptographic resource studies.

Differences in field sizes, circuit constructions,
resource definitions, lowering policies and
physical execution assumptions restrict direct
numerical comparison.

The implemented QARW-specific logical literature
comparison classifies the reviewed source-level
comparisons as contextual-only.

Accordingly, the current evidence does not establish
that QARW numerically outperforms published
production-scale ECDLP implementations.

The scientific value of the current comparison
methodology lies in preserving metric semantics,
identifying comparability limitations and providing
a structured foundation for future matched studies.

See [ECDLP literature benchmarking](ECDLP_LITERATURE_BENCHMARKING.md).

## 10. Practical and methodological contribution

QARW is developed as a research extension of the
Qubernetes runtime.

Its contribution is not limited to the predefined
cryptographic circuits.

The integrated workflow enables supported
user-provided quantum circuits to be investigated
through reusable analysis interfaces.

The workflow combines:

- Circuit and configuration loading.
- Controlled compiler profiling.
- Hardware-aware resource comparisons.
- Logical resource estimation.
- Conditional physical resource estimation.
- Structured resource reports.
- Scientific provenance and artifact validation.
- MLflow experiment publication and verification.

The practical contribution is the integration of
these capabilities into a consistent workflow for
investigating quantum circuit resource trade-offs.

The existing cryptographic workloads provide
substantial research examples demonstrating
the methodology.

Compatibility remains dependent on the circuit
operations and the selected analysis or estimator.

Documentation:

- [QARW CLI](QARW_CLI.md)
- [Unified compiler profiling](QARW_UNIFIED_PROFILING.md)
- [Unified resource estimation](QARW_UNIFIED_RESOURCES.md)

## 11. Validation and reproducibility

The scientific conclusions are supported by preserved
benchmark outputs, configuration records, manifests,
regression tests and experiment tracking.

The research inventory provides a SHA-256 evidence
index across the preserved research artifacts.

The delivery validation record documents the verified
scope of software testing, scientific reproduction,
historical artifact integrity and MLflow publication.

These mechanisms strengthen traceability and support
independent inspection of the documented results.

They do not imply that every historical experiment
was repeated during the delivery validation, or
that all results are independent of their recorded
execution environments.

See [Delivery validation record](qarw_delivery_validation.json).

## 12. Open research questions

The present research establishes several directions
for subsequent investigation:

- How do the investigated arithmetic architectures
  behave at substantially larger field sizes?
- Which improvements remain effective under
  different logical decomposition policies?
- How can analytical composition methods be extended
  while retaining strong correctness validation?
- How can larger circuit workloads be investigated
  with reduced classical memory requirements?
- How do alternative fault-tolerant scheduling and
  factory models influence resource preferences?
- Under which matched conditions can QARW results
  be directly compared with published estimates?
- How can the workflow support a wider range of
  quantum algorithms and complementary research tools?

These questions represent opportunities for future
development rather than requirements that must
already be satisfied by the current QARW delivery.

## 13. Overall scientific conclusion

The current QARW research establishes that meaningful
quantum resource analysis requires workload-specific,
configuration-aware and abstraction-aware comparisons.

The investigated reversible cryptographic workloads
demonstrate measurable architecture improvements,
qubit-operation trade-offs and changes in compiler
behavior.

The logical studies demonstrate that compiled circuit
improvements do not necessarily translate into
equivalent non-Clifford resource reductions.

The parameterized and physical studies demonstrate
the importance of distinguishing measured resources,
compositional estimates, analytical bounds and
conditional execution models.

QARW integrates these investigations into a
validated and reproducible analysis workflow
within its documented scope.

The project therefore provides both a practical
quantum resource analysis tool and an extensible
foundation for further scientific research.

Its current conclusions remain bounded by the
investigated workloads, configurations, validation
coverage and physical modeling assumptions.
