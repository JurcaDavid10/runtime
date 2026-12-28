# ECDLP Literature Benchmarking and Resource Comparison

## 1. Purpose

Milestone 8.7.4 extends the QARW cryptographic resource
profiler with a structured methodology for incorporating
published quantum resource estimates.

The objectives are to:

- Establish a scientifically traceable literature dataset.
- Compare resource estimation methodologies.
- Distinguish logical and physical resource requirements.
- Identify differences in computational and hardware assumptions.
- Contextualize QARW's independently generated benchmark results.
- Prevent unsupported comparisons and extrapolations.

Published estimates remain distinct from QARW-generated
measurements, compositional estimates and conditional
physical projections.

## 2. Source selection methodology

Literature is selected according to its relevance to:

- Reversible elliptic curve arithmetic.
- Quantum elliptic curve discrete logarithm algorithms.
- Logical quantum resource estimation.
- Fault-tolerant quantum resource estimation.
- Hardware architecture and error correction assumptions.
- Resource trade-offs and recovery requirements.

Preference is given to identifiable primary scientific
sources with explicit resource estimation methodologies.

Peer-reviewed publications and preprints must be
distinguished.

The literature review is targeted rather than systematic
or exhaustive. Inclusion does not constitute independent
verification of every scientific claim made by a source.

Metadata review date: 2026-12-27.

## 3. Initial registered literature

### 3.1 Roetteler et al. (2017)

Quantum Resource Estimates for Computing Elliptic
Curve Discrete Logarithms.

Publication: ASIACRYPT 2017.

Publication DOI:
https://doi.org/10.1007/978-3-319-70697-9_9

Registered version:
https://arxiv.org/abs/1706.06752v3

Relevance:

- Reversible arithmetic.
- Prime-field elliptic curve operations.
- Logical qubit and Toffoli resource estimation.
- Historical reference methodology.

### 3.2 Haner et al. (2020)

Improved Quantum Circuits for Elliptic Curve
Discrete Logarithms.

Publication: PQCrypto 2020.

Publication DOI:
https://doi.org/10.1007/978-3-030-44223-1_23

Registered version:
https://arxiv.org/abs/2001.09580v1

Relevance:

- Optimized reversible modular arithmetic.
- Improved elliptic curve circuit constructions.
- Logical qubit, gate count and depth trade-offs.
- Resource estimation methodology.

### 3.3 Webber et al. (2022)

The Impact of Hardware Specifications on Reaching
Quantum Advantage in the Fault Tolerant Regime.

Publication: AVS Quantum Science.

Publication DOI:
https://doi.org/10.1116/5.0073075

Registered version:
https://arxiv.org/abs/2108.12371v3

Relevance:

- Conditional physical resource estimation.
- Hardware error assumptions.
- Quantum error correction and cycle times.
- Space-time trade-offs and factory architectures.

## 4. Extended literature coverage

The following sources were identified during the
coverage review and are candidates for subsequent
metadata registration and quantitative assessment.

They do not yet constitute validated resource observations.

| Candidate | Source | Proposed role |
| --- | --- | --- |
| Litinski (2023) | https://arxiv.org/abs/2306.08585v1 | Active-volume architectures and amortized resource costs |
| Garn and Kan (2025) | https://arxiv.org/abs/2503.02984v2 | Separate binary-field comparison category |
| Babbush et al. (2026) | https://arxiv.org/abs/2603.28846v2 | Updated logical and physical resource estimates |
| Chevignard et al. (2026) | https://doi.org/10.1007/978-3-032-25291-3_13 | Logical resource trade-offs and repeated executions |
| Schrottenloher (2026) | https://arxiv.org/abs/2606.02235v1 | Updated prime-field logical estimates |
| Luo et al. (2026) | https://arxiv.org/abs/2607.13816v3 | Space-efficient arithmetic and logical resource estimation |
| Haner et al. (2026) | https://arxiv.org/abs/2609.05625 | Trapped-ion resource estimation; version verification pending |

The Chevignard et al. EUROCRYPT publication is also
indexed at:

https://dblp.org/rec/conf/eurocrypt/ChevignardFS26.html

The DOI associated with the Garn and Kan publication is:

https://doi.org/10.1109/TQE.2025.3586541

The July 2026 paper by Luo et al. explicitly identifies
arXiv:2604.02311 as its superseded earlier preprint.
The earlier and later papers must not be treated as
independent contemporary estimates.

The trapped-ion candidate was identified through
abstract-level search evidence, but its exact source
version could not be independently accessed during
this coverage review.

The initial source registry remains unchanged until
the schema can correctly represent publication status,
non-arXiv sources, and source version provenance.

## 5. Source registry and integrity

The initial machine-readable registry is stored at:

    research_inputs/ecdlp_literature/sources.json

The registry implementation is:

    ecc_ecdlp_literature_registry.py

Its validation tests are:

    tests/test_ecc_ecdlp_literature_registry.py

The initial registry enforces structured metadata,
unique source identifiers, DOI consistency where
applicable to its existing records, version-pinned
arXiv identifiers, and explicit quantitative review status.

Registry validation establishes structural consistency.
It does not independently establish the factual
correctness of a publication or its resource estimates.

Quantitative observations will require explicit
source-level evidence beyond metadata validation.

## 6. Resource metric catalog

The metric catalog and comparison engine are implemented in:

    ecc_ecdlp_literature_metrics.py

The initial catalog contains nine logical metrics:

- Logical qubits.
- T-count.
- Toffoli count.
- CCZ count.
- CNOT count.
- Clifford gate count.
- T-depth.
- Toffoli depth.
- Circuit depth.

The catalog additionally contains three physical metrics:

- Total physical qubits.
- Runtime in seconds.
- Physical qubit-seconds.

Logical and physical resource levels are not
interchangeable.

Gate counts and gate depths are not interchangeable.

A Toffoli count is not automatically equivalent to
a T-count. Different decomposition conventions and
ancilla requirements must be considered separately.

## 7. Resource value semantics

Published quantities must retain their original
scientific interpretation.

The initial supported value categories are:

- Exact value.
- Estimate.
- Upper bound.
- Lower bound.
- Estimated upper bound.
- Estimated lower bound.
- Interval.

An estimated bound must not be reported as a
measured exact value.

An analytical asymptotic expression must not be
treated as a finite-size numerical result without
an explicit and documented evaluation methodology.

Unknown information must remain unknown rather
than being replaced with an assumed value.

## 8. Resource scope

Resource observations must distinguish:

- Individual arithmetic or algorithmic components.
- Complete single executions.
- Expected cumulative recovery costs.
- Recovery costs at a specified target confidence.

Published repeated-run, amortized and throughput
metrics require additional explicit scope definitions
before being admitted to the quantitative dataset.

Examples include:

- Reusing resources across multiple problem instances.
- Parallel evaluation of multiple independent instances.
- Average cost per recovered result.
- Fixed execution budgets.
- Steady-state throughput versus single-instance latency.

These quantities must not be relabeled as ordinary
single-execution resource costs.

## 9. Comparison context

Direct-comparison eligibility requires explicit,
compatible information about the following:

- Metric identifier.
- Metric definition and accounting convention.
- Value semantics.
- Resource scope.
- Computational workload.
- Field type.
- Field bit width.
- Curve or explicitly defined curve family.
- Execution contract.

Additional requirements apply where relevant:

- Gate basis for gate counts and circuit depth.
- Component identity for component-level observations.
- Physical assumptions for physical resource estimates.
- Recovery model for cumulative recovery estimates.
- Target confidence for confidence-qualified recovery.

Source identifiers and implementation architectures
may differ when the comparison methodology establishes
that the compared metrics and workload are compatible.

A shared identifier must represent reviewed semantic
equivalence, not merely a shared label.

## 10. Comparison decisions

The comparison engine returns one of three statuses.

### Comparable

The metric definitions and required context fields
are present and match.

This establishes eligibility for direct comparison,
subject to source evidence and normalization validation.

It does not independently establish the scientific
correctness of the observations.

### Contextual only

The metric identifiers match, but relevant assumptions
are missing or differ.

Such observations may be discussed together with
explicit qualifications.

Unqualified performance ratios, superiority claims
and direct rankings are not permitted.

### Incompatible

The observations describe different resource metrics.

They must remain separate unless a scientifically
justified derived metric is explicitly introduced.

No implicit resource conversion is permitted.

## 11. Physical resource comparison

Physical observations must document the assumptions
relevant to the underlying estimation model, including
where applicable:

- Quantum error correction code.
- Code distance selection.
- Physical gate and measurement error assumptions.
- Error correction cycle duration.
- Classical reaction time.
- Connectivity and communication constraints.
- Magic-state production and injection.
- Logical failure budget.
- Scheduling and parallelism.
- Physical qubit accounting.
- Runtime accounting.
- Recovery assumptions.

Different physical models may be relevant for a
contextual hardware comparison without being equivalent.

A conditional physical estimate is not evidence that
the corresponding hardware currently exists or that
the computation has been executed.

## 12. Recovery probability and confidence

The quantitative ingestion methodology must preserve
the distinction between:

- Logical algorithm success probability.
- Physical execution success probability.
- Cumulative recovery probability.
- Statistical confidence in an estimated probability.
- A specified target recovery confidence.

Statistical confidence and recovery probability
must not be treated as interchangeable.

Assumptions about independent executions or
conditional failure probabilities must be recorded
before cumulative resource estimates are derived.

## 13. Quantitative source evidence

Every accepted quantitative observation should
preserve, at minimum:

- Unique observation identifier.
- Registered source identifier.
- Exact reviewed source version.
- Section, table, equation or figure reference.
- Original reported value.
- Original reported unit.
- Normalized value and unit, where justified.
- Value semantics.
- Resource scope.
- Relevant workload and hardware assumptions.
- Evidence and review status.

Any derived quantity must remain distinguishable
from a directly reported quantity.

Unit normalization must be explicit, deterministic,
and reversible where applicable.

Metric conversion between different gate types
requires an independently justified underlying
resource model and is not part of ordinary unit
normalization.

## 14. Relationship to QARW-generated results

QARW's existing parameterized ECDLP benchmarks
cover experimentally tractable prime-field examples
with field widths from three to nine bits.

The project includes:

- Source-level arithmetic and circuit measurements.
- Verified compositional resource estimates.
- Logical resource estimates.
- Recovery probability analysis.
- Conditional fault-tolerant physical projections.
- Hardware sensitivity and factory trade-off analysis.

Published cryptographic-scale observations are an
independent evidence category.

They must not be represented as QARW-generated
256-bit circuit measurements.

Likewise, toy-scale results must not be extrapolated
to production cryptographic parameters without
a separately validated scaling methodology.

The purpose of the literature comparison is to
contextualize the existing research and compare
methodologies, assumptions, and resource trade-offs.

## 15. Validation checkpoint

The combined initial literature infrastructure
was validated on 2026-12-27.

Results:

| Validation item | Result |
| --- | ---: |
| Registered sources | 3 |
| Registered logical sources | 2 |
| Registered physical sources | 1 |
| Quantitative source reviews pending | 3 |
| Registered metrics | 12 |
| Logical metrics | 9 |
| Physical metrics | 3 |
| Regression tests passed | 36 |
| Subtests passed | 9 |
| Failed tests | 0 |

Recorded source registry SHA-256:

82a5db3c87302500f2b9db2384381d988ac6faba43df66b99a7810591f76ecb4

No existing QARW circuit implementation, resource
estimator or historical benchmark output was changed
by this initial literature infrastructure.

## 16. Remaining implementation plan

The subsequent stages will address:

1. Extended publication and source-version support.
2. Structured quantitative observation ingestion.
3. Source evidence and normalization validation.
4. Logical resource methodology comparisons.
5. Conditional physical resource comparisons.
6. Comparative scientific reports and visualizations.
7. Verified, idempotent MLflow integration.
8. Final regression and scientific consistency checks.

The literature dataset must preserve the methodological
distinction between independently generated QARW
results and externally published scientific estimates.

## 17. Extended source registry

The version-two source registry is implemented in:

    ecc_ecdlp_literature_registry_v2.py

The extended metadata dataset is stored at:

    research_inputs/ecdlp_literature/sources_v2.json

The original version-one registry is retained unchanged.

Version-two validation requires preservation of the
legacy source records and the legacy SHA-256 fingerprint.

The extended schema separates formal publication
metadata from the selected source edition.

Supported editions include:

- Version-pinned arXiv entries.
- Publisher DOI editions.

A publisher DOI identifies a publication edition but
does not by itself establish immutable document bytes.

Source-document evidence fingerprints will be addressed
during quantitative observation ingestion.

### 17.1 Additional registered studies

| Source ID | Selected edition | Publication status |
| --- | --- | --- |
| litinski_2023 | 2306.08585v1 | Preprint |
| garn_kan_2025 | 2503.02984v2 | Published |
| babbush_2026 | 2603.28846v2 | Published |
| chevignard_2026 | 10.1007/978-3-032-25291-3_13 | Published |
| schrottenloher_2026 | 2606.02235v1 | Preprint |
| luo_2026 | 2607.13816v3 | Preprint |

Publication metadata for Babbush et al. was verified
against the PRX Quantum publication information:

https://doi.org/10.1103/j3xf-bw18

Publication metadata for Garn and Kan was verified
against the IEEE publication information:

https://doi.org/10.1109/TQE.2025.3586541

Publication metadata for Chevignard et al. was verified
against the EUROCRYPT 2026 publisher record:

https://doi.org/10.1007/978-3-032-25291-3_13

The preprint classification indicates that the registered
source has no verified formal publication metadata in
the current registry. It is not a permanent assertion
about the publication's future status.

### 17.2 Source supersession

The selected Luo et al. edition explicitly supersedes
arXiv:2604.02311.

The superseded identifier is retained as provenance
metadata but is excluded as an independent contemporary
resource estimation source.

The registry rejects simultaneous registration of a
listed superseded arXiv work and its successor.

### 17.3 Deferred candidate

The September 2026 trapped-ion resource estimation
study by Haner et al., arXiv:2609.05625, remains a
candidate for further review.

Its pinned primary-source edition was not directly
accessible during the metadata review.

It has therefore not been included in the current
validated registry.

### 17.4 Scientific interpretation

This extension establishes bibliographic provenance
and resource-level coverage.

All quantitative review statuses remain pending.

No published numerical resource estimate has yet
been admitted to the structured observation dataset.

Published resource claims will be evaluated against
the selected source edition, its assumptions, and
its explicitly reported observation semantics.

Binary-field observations will remain distinct from
prime-field comparisons.

## 18. Quantitative resource observation infrastructure

The structured observation implementation is located at:

    ecc_ecdlp_literature_observations.py

The initial observation dataset is stored at:

    research_inputs/ecdlp_literature/observations.json

Each observation preserves:

- Unique observation identity.
- Registered scientific source identity.
- Selected source edition.
- Source-specific scenario identity.
- Comparison context.
- Original reported numerical expression.
- Original resource unit label.
- Explicit numerical representation.
- Bound or interval semantics.
- Source evidence location.
- Evidence review status.
- Computational and hardware assumptions.
- Additional scientific qualifications.

The observation dataset is linked to the exact
version-two source registry through its SHA-256
fingerprint.

Duplicate observation identifiers and duplicate
resource observations within the same source
scenario are rejected.

### 18.1 Extended resource metrics

The initial metric catalog was extended with the
result throughput metric.

The current catalog contains:

- Nine logical resource metrics.
- Four physical resource metrics.
- Thirteen registered resource metrics in total.

Result throughput has the canonical unit of results
per second and is distinct from execution latency.

### 18.2 Extended execution scopes

The comparison context supports:

- Component-level resource requirements.
- Single-execution resource requirements.
- Expected cumulative recovery costs.
- Target-confidence recovery costs.
- Fixed execution budgets.
- Batch execution costs.
- Amortized per-result costs.
- Steady-state result throughput.

Additional comparison requirements apply to fixed
execution budgets, batch configurations, amortized
resource costs and throughput observations.

Missing or incompatible scope-specific assumptions
prevent unqualified direct comparisons.

### 18.3 Exact unit normalization

The normalization implementation is located at:

    ecc_ecdlp_literature_normalization.py

Reported numerical quantities are parsed using
decimal representations and normalized using exact
rational arithmetic.

Normalized values preserve their numerator and
denominator without floating-point rounding.

The normalization catalog supports seventeen unit
mappings across six canonical unit families:

- Qubits.
- Gates.
- Circuit layers.
- Seconds.
- Physical qubit-seconds.
- Results per second.

Unit normalization does not change the underlying
metric identity, value semantics or resource scope.

The implementation does not implicitly convert
Toffoli counts into T-counts, logical qubits into
physical qubits, or execution latency into throughput.

Normalization inputs are restricted to at most
1000 decimal digits and a decimal exponent magnitude
of at most 1000.

### 18.4 Observation comparison eligibility

Direct observation comparison requires:

- Compatible resource metric definitions.
- Compatible computational context.
- Compatible resource scope.
- Compatible bound semantics.
- Declared source-reviewed evidence.
- Successful exact unit normalization.
- Compatible scope-specific assumptions.

The observation-level comparison implementation
extends the initial context-only comparison engine.

Unknown or incompatible assumptions result in a
contextual-only decision.

Different resource metrics remain incompatible.

A comparable decision establishes eligibility for
matched resource analysis rather than independent
proof of scientific correctness.

### 18.5 Evidence limitations

The observation validator checks the structural
consistency of source references, selected editions,
evidence locations, review status and optional
source-document fingerprints.

A declared review status or document fingerprint
does not by itself prove that the corresponding
scientific evidence has been independently verified.

Actual source review and quantitative extraction
are performed in the subsequent implementation stage.

### 18.6 Validation checkpoint

The quantitative observation and normalization
infrastructure was validated on 2026-12-27.

| Validation item | Result |
| --- | ---: |
| Registered sources | 9 |
| Registered logical metrics | 9 |
| Registered physical metrics | 4 |
| Total registered metrics | 13 |
| Canonical unit families | 6 |
| Supported unit mappings | 17 |
| Extended scope contracts | 4 |
| Regression tests passed | 114 |
| Subtests passed | 18 |
| Failed tests | 0 |
| Published observations admitted | 0 |

Extended source registry SHA-256:

2933e8f59d2ec984f768ddff7f0fdaf5b2e528d7d84a0f0b6ee55516a307869f

Initial empty observation dataset SHA-256:

a15ce1db4bca883d745950f88c836ab4db1ca111b62b192446ca1d22fe8b40a8

The empty observation dataset is intentional.
No synthetic validation fixture constitutes
a published scientific resource observation.

The validation checkpoint establishes the
infrastructure for subsequent literature-based
resource extraction and scientific comparison.

## 19. Verified logical resource literature extraction

### 19.1 Roetteler et al. (2017)

Source edition: arXiv:1706.06752v3.

Evidence: Section 5, Table 2, page 21.

The reviewed extraction covers seven prime-field widths:

- 110 bits
- 160 bits
- 192 bits
- 224 bits
- 256 bits
- 384 bits
- 521 bits

For each field width, the dataset preserves three reported
logical resource metrics:

- Logical qubits.
- Toffoli gate count.
- Toffoli depth.

The total extraction contains 21 observations.

Reported rounded gate counts and depths retain their
original numerical precision and estimate semantics.

Individual curve identities are not inferred solely from
the field-width labels.

The published Toffoli-depth metric is not interpreted as
Clifford+T circuit depth or physical execution time.

### 19.2 Haner et al. (2020)

Source edition: arXiv:2001.09580v1.

Evidence: Section 6, Table 1, page 12.

The reviewed extraction covers three NIST prime-field
elliptic curves:

- P-256
- P-384
- P-521

Each curve includes three circuit optimization strategies:

- Low W: logical circuit width.
- Low T: T-gate count.
- Low D: overall circuit depth.

Five registered logical resource metrics are extracted
for each configuration:

- Logical qubits.
- Clifford gate count.
- T-gate count.
- T-depth.
- Overall circuit depth.

The total extraction contains nine configurations and
45 observations.

Published binary-exponent expressions are preserved
alongside exact decimal representations of those expressions.

Exact numerical representation does not imply that the
underlying published resource estimate is exact.

The estimates originate from Q# component resource
estimation and analytical composition.

The authors' extrapolation of lookup costs for window
sizes above 18 is recorded explicitly.

Adapted Roetteler comparison rows are excluded to avoid
mixing original observations with secondary estimates.

Measurement counts, aggregate gate counts, and fitted
asymptotic expressions are outside the current extraction
scope.

### 19.3 Scientific comparability limitations

The extracted observations represent published logical
resource estimates rather than QARW-generated benchmarks
or quantum hardware measurements.

Toffoli counts, T-gate counts, Toffoli depth, T-depth,
and overall circuit depth remain distinct resource metrics.

No unverified gate-basis conversion is performed.

Source-specific resource definitions are preserved.

Unknown execution-equivalence contracts are not inferred.

Consequently, matching field widths or metric labels alone
do not establish direct quantitative comparability.

No physical resource estimate, certified recovery
probability, or cumulative recovery cost is inferred
from these logical observations.

The source editions and evidence locations were reviewed,
but independent document-byte hashes are unavailable.

Observation-level source review records completion of the
selected extraction, not exhaustive review of each paper.

### 19.4 Ingestion and regression validation

| Validation | Result |
| --- | ---: |
| Roetteler observations | 21 |
| Haner observations | 45 |
| Total observations | 66 |
| Source-reviewed observations | 66 |
| Pending observations | 0 |
| Regression tests passed | 135 |
| Subtests passed | 18 |
| Failed tests | 0 |
| Roetteler repeat observations skipped | 21 |
| Haner repeat observations skipped | 45 |
| Duplicate observations created | 0 |

Registry SHA-256:

2933e8f59d2ec984f768ddff7f0fdaf5b2e528d7d84a0f0b6ee55516a307869f

Observation dataset SHA-256:

f4fbdd624aa264abce677d5de972b619face4ba837b38d3c6510f79f48eca756

Initial and repeat ingestion produced identical dataset
hashes for each respective extraction checkpoint.

The reusable ingestion layer validates complete datasets,
rejects conflicting and duplicate observations, preserves
existing records, and performs atomic dataset replacement
under the single-writer assumption.

## 20. Verified physical and active-volume literature extraction

### 20.1 Webber et al. (2022)

Source edition: arXiv:2108.12371v3.

Evidence: Section 3.2, Figure 2, pages 13-14.

Four directly reported physical qubit estimates are extracted
for the modelled 256-bit ECDLP workload.

| Maximum runtime | Physical error rate | Physical qubits |
| --- | ---: | ---: |
| 10 minutes | 1e-3 | 1.9 billion |
| 1 hour | 1e-3 | 317 million |
| 1 day | 1e-3 | 13 million |
| 1 hour | 1e-4 | 33 million |

All four configurations use a one-microsecond code cycle.

The observations retain the authors' surface-code model,
AutoCCZ factory assumptions, logical resource inputs,
reaction-time model, and physical error assumptions.

The maximum runtime values are stored as scenario constraints
rather than measured execution durations.

The AutoCCZ estimation methodology is classified as heuristic
rather than a certified circuit-independent upper bound.

The adopted logical resource inputs are linked to the
depth-optimized Haner 2020 resource estimates.

No independent curve-specific equivalence or ECDLP recovery
probability is inferred.

Only directly reported physical qubit estimates are admitted.
Approximate coordinates obtained by graph digitization and
secondary comparisons are excluded.

### 20.2 Litinski (2023)

Source edition: arXiv:2306.08585v1.

Evidence: Figures 1 and 2, Sections 2.1-2.3.

The extraction covers three architecture configurations:

- Baseline architecture with two-dimensional local connectivity.
- Active-volume architecture with one simultaneous instance.
- Active-volume architecture with four simultaneous instances.

Fourteen hardware scenarios are included across superconducting
qubits, trapped ions, and photonic fusion-based architectures.

The extraction contains 24 observations:

| Resource metric | Observations |
| --- | ---: |
| Logical device qubits | 3 |
| Amortized Toffoli count | 1 |
| Total physical qubits | 6 |
| Amortized quantum time per result | 14 |

Logical device capacity is distinguished from the logical width
of an independently constructed quantum circuit.

Device footprints are retained for the complete configured
device and are not divided by the number of parallel results.

Time-per-result observations are classified as amortized
quantum computation estimates.

They do not represent measured execution durations,
initial-result latency, or complete classical and quantum
end-to-end processing time.

The unadjusted published Toffoli count is retained without
applying the separate runtime overhead adjustment.

The six potentially reaction-limited timing estimates marked
in Figure 1 retain explicit reaction-limit qualifications.

The physical error assumption is represented as a fraction
of the surface-code threshold. It is not interpreted as an
absolute physical error probability.

Photonic resource-state generation rates are preserved as
hardware metadata. They are not converted into physical qubit
counts.

Asymptotic expressions and unsupported active-volume resource
metrics remain outside the current observation extraction scope.

### 20.3 Cross-model scientific comparability

The Webber and Litinski studies employ distinct physical
resource estimation models and operational assumptions.

Webber reports heuristic AutoCCZ space-time trade-offs under
specified runtime constraints.

Litinski reports conditional device footprints and amortized
per-result costs under baseline and active-volume architectures.

Neither model is assumed to be equivalent to the serial
surface-code scenario model developed within QARW.

Direct cross-model quantitative comparisons require separately
reviewed equivalence of resource definitions, workload,
execution scope, and physical assumptions.

The current comparison framework therefore retains unmatched
configurations as contextual comparisons.

Document edition and evidence locations have been reviewed.
Independent document-byte hashes remain unavailable.

### 20.4 Cumulative extraction validation

| Source | Logical | Physical | Total |
| --- | ---: | ---: | ---: |
| Roetteler 2017 | 21 | 0 | 21 |
| Haner 2020 | 45 | 0 | 45 |
| Webber 2022 | 0 | 4 | 4 |
| Litinski 2023 | 4 | 20 | 24 |
| Total | 70 | 24 | 94 |

| Validation | Result |
| --- | ---: |
| Source-reviewed observations | 94 |
| Pending observations | 0 |
| Webber targeted tests passed | 10 |
| Litinski targeted tests passed | 12 |
| Complete literature regression tests passed | 157 |
| Subtests passed | 18 |
| Failed tests | 0 |
| Webber repeat observations skipped | 4 |
| Litinski repeat observations skipped | 24 |
| Duplicate observations created | 0 |

Registry SHA-256:

2933e8f59d2ec984f768ddff7f0fdaf5b2e528d7d84a0f0b6ee55516a307869f

Webber extraction checkpoint SHA-256:

803dd56cdba935f4d46065323ca1a96f837322f48585f5a753c34e831cbcf19b

Consolidated observation dataset SHA-256:

136e624908e42cd0cd21a5fc3ed6b1a8a604b7e3a0afcaaa75baa0bc317385a5

All previously admitted observations have been preserved.

Repeated ingestion is idempotent and reproduces the same
dataset SHA-256 at each extraction checkpoint.

## 21. Binary-field and contemporary ECDLP literature extraction

Milestones 8.7.4B.4.5 and 8.7.4B.4.6A extend the reviewed
literature dataset with Garn and Kan (2025) and Babbush
et al. (2026), respectively.

### 21.1 Garn and Kan (2025)

Source identifier: `garn_kan_2025`.

Pinned edition: arXiv:2503.02984v2.

Primary source:

https://arxiv.org/abs/2503.02984v2

The extraction covers binary-field ECDLP resource estimates
for field widths of 163, 233, 283, and 571 bits.

Quantitative observations were reviewed against the relevant
tables and associated methodological discussion.

| Observation category | Count |
|---|---:|
| Component gate counts | 16 |
| Complete point addition resources | 8 |
| Full phase estimation resources | 8 |
| Hybrid phase estimation resources | 8 |
| Physical device footprints | 4 |
| Matter-based runtime estimates | 16 |
| Photonic runtime estimates | 16 |
| Total logical observations | 40 |
| Total physical observations | 36 |
| Total observations | 76 |

The extraction preserves the distinction between full
and hybrid phase estimation configurations.

Component resource counts are not treated as complete ECDLP
execution costs. Binary-field arithmetic is not treated as
equivalent to prime-field arithmetic, even at matching
nominal field widths.

Physical runtime estimates preserve the source's averaging
convention and hardware-specific assumptions.

Shared matter-based device footprints are not duplicated
across hardware runtime configurations. Photonic interleaving
modules are not interpreted as physical qubit counts.

The source's error-rate assumptions expressed relative to an
error-correction threshold are not converted into absolute
physical error probabilities without additional evidence.

### 21.2 Babbush et al. (2026)

Source identifier: `babbush_2026`.

Pinned edition: arXiv:2603.28846v2.

Primary source:

https://arxiv.org/abs/2603.28846v2

The selected observations concern resource estimates for
256-bit prime-field ECDLP, including secp256k1.

Two logical circuit variants are represented separately:
a logical-qubit-optimized variant and a Toffoli-count-optimized
variant.

| Metric | Low-qubit variant | Low-gate variant |
|---|---:|---:|
| Logical qubits | <1200 | <1450 |
| Toffoli gates | <90000000 | <70000000 |
| Estimated full-execution runtime (minutes) | 23 | 18 |

The strict logical resource inequalities are preserved from
the revised abstract as estimated upper bounds rather than
exact circuit resource counts.

The physical dataset also includes one shared device-footprint
estimate of fewer than 500000 physical qubits.

This footprint is not duplicated as independently established
resource estimates for the two logical circuit variants.

The full-execution runtime estimates remain distinct from
latency estimates that assume precomputation.

The extraction contains four logical and three physical
observations.

The authors report zero-knowledge verification of underlying
point-addition circuit properties. This is recorded as
source-reported evidence rather than independent QARW
verification of a complete cryptographic-scale ECDLP circuit.

No undisclosed circuit implementations are reconstructed.

### 21.3 Scientific comparability restrictions

Neither source establishes direct numerical comparability
with the parameterized toy-curve workloads implemented in QARW.

Relevant restrictions include:

- Prime-field versus binary-field arithmetic.
- Different curve families and field widths.
- Component versus full-instance resource semantics.
- Exact counts versus approximate estimates and bounds.
- Single-instance versus averaged or amortized resource costs.
- Different physical error-correction and hardware models.
- Unknown or non-equivalent execution contracts.
- Missing independently established recovery-confidence guarantees.

Source-reviewed observations represent reviewed published
claims, not experimentally reproduced cryptographic-scale
quantum computations.

Document hashes are not asserted where the original document
bytes were not independently hashed.

The source registry's pending quantitative review status
remains distinct from review of the individual observations
admitted to the quantitative dataset.

### 21.4 Consolidated validation checkpoint

| Research source | Observations |
|---|---:|
| Roetteler et al. (2017) | 21 |
| Haner et al. (2020) | 45 |
| Webber et al. (2022) | 4 |
| Litinski (2023) | 24 |
| Garn and Kan (2025) | 76 |
| Babbush et al. (2026) | 7 |
| Total | 177 |

| Validation metric | Result |
|---|---:|
| Sources represented | 6 |
| Source-reviewed observations | 177 |
| Pending observations | 0 |
| Logical observations | 114 |
| Physical observations | 63 |
| Prime-field observations | 101 |
| Binary-field observations | 76 |
| Garn and Kan targeted tests passed | 13 |
| Babbush targeted tests passed | 13 |
| Complete literature regression tests passed | 183 |
| Additional subtests passed | 18 |
| Duplicate observations created on repeat ingestion | 0 |

Registry SHA-256:

2933e8f59d2ec984f768ddff7f0fdaf5b2e528d7d84a0f0b6ee55516a307869f

Garn and Kan extraction checkpoint SHA-256:

e78ff332d1c822400f796f4ecea6807722c003913bd03da95d52447368eec400

Consolidated observation dataset SHA-256:

b79ec210e7085cb3f84f0d66d02e749686dc8e612657fdb7abaed3e37ea25fe3

Both extraction procedures demonstrated idempotent ingestion
with unchanged dataset hashes on repeated execution.

## 22. Contemporary logical resource literature extraction

Milestones 8.7.4B.4.6C and 8.7.4B.4.6D extend the
quantitative literature dataset with Schrottenloher (2026)
and Luo et al. (2026).

### 22.1 Schrottenloher (2026)

Source identifier: `schrottenloher_2026`.

Pinned edition: arXiv:2606.02235v1.

Primary source:

https://arxiv.org/abs/2606.02235v1

The extraction covers the original author configurations
reported in Tables 1 and 2, distinguishing component resource
estimates from complete ECDLP execution estimates.

| Observation category | Count |
|---|---:|
| Point-addition logical width | 4 |
| Point-addition reported Toffoli metric | 4 |
| Full ECDLP logical width | 4 |
| Full ECDLP reported Toffoli metric | 4 |
| Total logical observations | 16 |
| Total physical observations | 0 |

Both space-optimized and gate-optimized configurations
are preserved.

The specialized secp256k1 configurations are represented
separately from generic prime-field circuit configurations.

No specific curve identifier or unsupported field width
is assigned to the generic prime-field observations.

Table 1 excludes additional windowing overhead, whereas
Table 2 incorporates the associated costs into the
whole-instance resource estimates.

The source's reported Toffoli metric combines CCX, CCZ,
and AND operations. A source-specific metric definition
and gate basis identifier preserve this distinction.

The reported base-two gate-count exponents are retained
in their original representation. Approximate decimal
representations use three significant digits.

Comparison rows attributed to other research sources are
excluded from the extraction to avoid duplicate attribution.

The author's reported testing and resource estimates are
not treated as independent QARW reproduction or as proof
of a complete ECDLP recovery probability.

### 22.2 Luo et al. (2026)

Source identifier: `luo_2026`.

Pinned edition: arXiv:2607.13816v3.

Primary source:

https://arxiv.org/abs/2607.13816v3

The September 2026 revision explicitly supersedes
arXiv:2604.02311.

The extraction includes the original author estimates
reported in Table 2 for a space-optimized secp256k1
quantum ECDLP construction.

| Metric | Reported estimate |
|---|---:|
| Field width | 256 bits |
| Logical qubits | 835 |
| Toffoli gates | 2^30.88 |
| Approximate decimal Toffoli count | 1.98e9 |

Two logical observations are admitted.

The source uses affine-coordinate arithmetic, mid-circuit
measurements, classical feed-forward, and semiclassical
Fourier processing.

Arithmetic resource counts are obtained using blockwise
Qiskit circuit compilation. Complete ECDLP gate counts
are compositional estimates.

These estimates are not described as independently
compiled or executed full-scale circuits within QARW.

The original rounded base-two exponent is preserved
alongside its approximate decimal representation.

Asymptotic expressions and graphically approximated
component values are excluded from this extraction.

No circuit-depth, physical resource, or certified recovery
probability estimates are inferred.

### 22.3 Deferred publisher-edition extraction

Source identifier: `chevignard_2026`.

Pinned publisher DOI:

10.1007/978-3-032-25291-3_13

The quantitative extraction has been temporarily deferred
because the publisher's primary service was unavailable.

Different numerical estimates were encountered in the
accessible ePrint version and a reproduced publisher
abstract.

No quantitative observations are admitted for this source
until the relevant pinned edition has been verified.

The earlier ePrint version is not silently substituted
for the registered publisher edition.

This deferred source does not invalidate observations
already admitted from the other eight research sources.

### 22.4 Consolidated validation checkpoint

| Research source | Observations |
|---|---:|
| Roetteler et al. (2017) | 21 |
| Haner et al. (2020) | 45 |
| Webber et al. (2022) | 4 |
| Litinski (2023) | 24 |
| Garn and Kan (2025) | 76 |
| Babbush et al. (2026) | 7 |
| Schrottenloher (2026) | 16 |
| Luo et al. (2026) | 2 |
| Total | 195 |

| Validation metric | Result |
|---|---:|
| Registered sources | 9 |
| Sources with reviewed observations | 8 |
| Deferred sources | 1 |
| Total observations | 195 |
| Source-reviewed observations | 195 |
| Logical observations | 132 |
| Physical observations | 63 |
| Prime-field observations | 119 |
| Binary-field observations | 76 |
| Previously committed observations preserved | 177 |
| Newly admitted observations | 18 |
| Schrottenloher targeted tests passed | 10 |
| Luo targeted tests passed | 8 |
| Complete literature regression tests passed | 201 |
| Additional subtests passed | 18 |
| Duplicate observations created on repeat ingestion | 0 |

Registry SHA-256:

2933e8f59d2ec984f768ddff7f0fdaf5b2e528d7d84a0f0b6ee55516a307869f

Schrottenloher extraction checkpoint SHA-256:

62df4bcc544e379297e43c2e51f3bed6957360226576585c6b0fea4fd927cf45

Consolidated observation dataset SHA-256:

db843ab9cc9f63606626d568208de84d1a56f155b5946a87a3bbcf2df8e06486

Both extraction procedures demonstrated idempotent ingestion.

All eight extraction implementations reproduce their
corresponding stored observations. Previously committed
observations are preserved without modification.

The current dataset is suitable for subsequent conservative
comparison and normalization analysis, subject to the
source-specific definitions and methodological restrictions.

## 23. Consolidated literature normalization and provenance

Milestone 8.7.4B.5 implements deterministic consolidation,
normalization, coverage accounting, and artifact verification
for the reviewed ECDLP literature observations.

### 23.1 Consolidation methodology

The consolidation implementation is provided by:

`consolidate_ecc_ecdlp_literature.py`

It reuses the established source registry, observation
validation, metric catalog, and exact rational normalization
implementations.

The original observations are preserved without modification.

Each normalized record retains its corresponding complete
original observation, including source identity, edition,
metric context, reported values, evidence, assumptions,
and methodological notes.

Normalization preserves the distinction between exact values,
estimates, inequalities, and estimated resource bounds.

Exact rational conversion refers to the numerical conversion
of the admitted reported values. It does not imply that
an approximate source estimate becomes mathematically exact
as a statement about the underlying quantum circuit.

### 23.2 Generated artifacts

The consolidated artifacts are stored under:

`benchmark_outputs/ecc_ecdlp_literature/consolidated/`

| Artifact | Purpose |
|---|---|
| normalized_observations.json | Complete original and normalized observations |
| normalized_observations.csv | Tabular representation with preserved provenance |
| source_coverage.json | Coverage of all registered sources |
| source_coverage.csv | Tabular source coverage |
| summary_metrics.json | Consolidated coverage statistics |
| consolidation_manifest.json | Input, implementation, output and snapshot hashes |

All artifacts use deterministic serialization and stable
ordering. Generated timestamps and machine-specific
absolute paths are excluded from their contents.

Repeated generation preserves identical artifact bytes
when the inputs and implementations are unchanged.

Identical existing artifacts are not rewritten.

The read-only verification mode rebuilds the expected
artifact payloads and verifies existing contents without
modifying them.

### 23.3 Consolidated dataset coverage

| Resource metric | Observations |
|---|---:|
| Logical qubits | 42 |
| Toffoli count | 39 |
| Toffoli depth | 7 |
| T-count | 9 |
| T-depth | 9 |
| CNOT count | 8 |
| Clifford count | 9 |
| Circuit depth | 9 |
| Total physical qubits | 15 |
| Runtime | 48 |
| Total | 195 |

| Execution scope | Observations |
|---|---:|
| Single execution | 107 |
| Component | 32 |
| Batch execution | 9 |
| Amortized per result | 47 |

| Value semantics | Observations |
|---|---:|
| Exact | 35 |
| Estimate | 155 |
| Estimated upper bound | 5 |

All nine registered sources are included in the coverage
artifacts, including Chevignard et al. (2026), which has
no admitted observations pending publisher-edition
verification.

### 23.4 Scientific comparability restrictions

All 195 admitted observations currently have unspecified
execution contract identifiers.

Canonical units and matching metric identifiers do not
establish scientific equivalence between observations.

Null context values may indicate unknown information
or information that is inapplicable to a given scope
or resource metric.

The consolidation stage does not compute cross-source
resource ratios, rankings, performance improvements,
or architecture dominance claims.

The summary explicitly records that comparative analysis
has not yet been performed.

### 23.5 Snapshot provenance and verification

The consolidation manifest contains SHA-256 declarations
for three input artifacts, six implementation files, and
five generated data artifacts.

A deterministic snapshot identifier is calculated from
the canonical manifest payload before inclusion of the
snapshot identifier itself.

Individual artifact writes use atomic replacement.
The manifest is published after the data artifacts.

The snapshot is not a multi-file filesystem transaction
or a digitally signed authenticity guarantee.

The verification implementation rejects missing artifacts,
modified artifact contents, incorrect snapshot identifiers,
and unexpected manifest artifact declarations.

### 23.6 Reproduction

Generate the complete consolidated snapshot:

    python consolidate_ecc_ecdlp_literature.py

Verify the existing consolidated snapshot without writes:

    python consolidate_ecc_ecdlp_literature.py --verify-only

Execute the dedicated consolidation tests:

    python -m pytest -q tests/test_ecc_ecdlp_literature_consolidation.py

Execute the complete literature regression suite:

    python -m pytest -q tests/test_ecc_ecdlp_literature_*.py

### 23.7 Validation checkpoint

| Validation metric | Result |
|---|---:|
| Registered sources | 9 |
| Represented sources | 8 |
| Deferred sources | 1 |
| Original observations preserved | 195 |
| Successfully normalized observations | 195 |
| Verified rational unit conversions | 195 |
| Logical observations | 132 |
| Physical observations | 63 |
| Generated data artifacts | 5 |
| Generated provenance manifests | 1 |
| Verified input hashes | 3 |
| Verified implementation hashes | 6 |
| Verified output hashes | 5 |
| Dedicated consolidation tests passed | 14 |
| Complete literature regression tests passed | 215 |
| Additional subtests passed | 18 |
| Artifact writes during repeat generation | 0 |

Observation dataset SHA-256:

db843ab9cc9f63606626d568208de84d1a56f155b5946a87a3bbcf2df8e06486

Consolidated snapshot SHA-256:

87f7be3001e34c870be3e69c2c5b3e6a4bb548e13a349afc8eea571e576df521

The consolidated snapshot constitutes the reproducible
input checkpoint for subsequent literature comparability
analysis.

The source registry and original quantitative observation
dataset remain unchanged by the consolidation procedure.

## 24. Logical resource comparability analysis

Milestones 8.7.4C.1 and 8.7.4C.2 introduce deterministic
pairwise assessment of normalized logical ECDLP resource
observations.

### 24.1 Analysis implementation

The comparison engine is implemented in:

- analyze_ecc_ecdlp_literature_comparability.py
- tests/test_ecc_ecdlp_literature_comparability.py

The engine consumes the verified consolidated literature
dataset and uses the existing observation-level semantic
comparability assessment.

Before analysis, the consolidated input artifacts are
verified against the current source dataset and
implementation.

Only unordered pairs representing the same resource metric
are evaluated. Self-comparisons and different-metric
comparisons are excluded.

Each pair receives a deterministic identifier derived
from its canonically ordered observation identifiers.

The engine preserves:

- Original observation and source identities.
- Registered source editions.
- Scenario identifiers.
- Resource metric definitions.
- Field types and field widths.
- Execution scopes.
- Reported value semantics.
- Within-source or cross-source relationships.
- Comparability classifications and restriction reasons.

The engine performs contextual assessment only. It does
not calculate improvement ratios, percentage reductions,
dominance relationships or numerical rankings.

### 24.2 Logical observation coverage

| Resource metric | Observations | Assessed pairs |
|---|---:|---:|
| Logical qubits | 42 | 861 |
| Toffoli count | 39 | 741 |
| Toffoli depth | 7 | 21 |
| CNOT count | 8 | 28 |
| Circuit depth | 9 | 36 |
| Clifford count | 9 | 36 |
| T-count | 9 | 36 |
| T-depth | 9 | 36 |
| Total | 132 | 1795 |

### 24.3 Pairwise comparison results

| Measurement | Count |
|---|---:|
| Logical observations | 132 |
| Possible unordered pairs | 8646 |
| Assessed same-metric pairs | 1795 |
| Excluded different-metric pairs | 6851 |
| Within-source pairs | 588 |
| Cross-source pairs | 1207 |
| Directly comparable pairs | 0 |
| Contextual-only pairs | 1795 |
| Incompatible assessed pairs | 0 |
| Numerical comparisons calculated | 0 |
| Distinct restriction reasons | 19 |

Different-metric pairs are excluded before assessment
rather than counted as incompatible assessed pairs.

All actual logical observation pairs are classified as
contextual-only under the current conservative comparison
policy.

This result does not imply that the published estimates
are invalid. It indicates that the available evidence
does not establish the contextual equivalence required
for unrestricted numerical comparison.

### 24.4 Methodological restrictions

| Restriction reason | Affected pairs |
|---|---:|
| missing:execution_contract_id | 1795 |
| missing:curve_id | 1510 |
| different:definition_id | 1431 |
| different:field_bits | 1260 |
| different:value_kind | 785 |
| different:scope | 755 |
| different:field_type | 740 |
| missing:component_id | 640 |
| different:gate_basis_id | 501 |
| different:resource_relation | 386 |
| missing:field_bits | 304 |
| different:curve_id | 198 |
| different:component_id | 128 |
| missing:assumptions.batch_execution_policy | 117 |
| missing:assumptions.batch_instance_count | 117 |
| missing:assumptions.amortization_basis | 38 |
| missing:assumptions.result_definition | 38 |
| different:assumptions.batch_execution_policy | 2 |
| different:assumptions.batch_instance_count | 2 |

Restriction counts are non-exclusive. Individual
observation pairs may have multiple restriction reasons.

Missing contextual identifiers represent information
that is not established by the structured observations.
They must not be interpreted as evidence that the
underlying publications necessarily omit that information.

In particular, identical field widths or identical
resource metric names do not establish equivalent
circuits, workloads or execution contracts.

### 24.5 Reproducible analysis artifacts

The logical comparison artifacts are stored under:

benchmark_outputs/ecc_ecdlp_literature/logical_comparability/

- pairwise_assessments.json
- pairwise_assessments.csv
- comparability_summary.json
- comparability_manifest.json

The analysis manifest records the parent consolidation
snapshot, parent manifest digest, implementation digest,
artifact SHA-256 digests and artifact sizes.

Generate the comparison snapshot with:

    python analyze_ecc_ecdlp_literature_comparability.py \
        --resource-level logical

Verify an existing snapshot without rewriting artifacts:

    python analyze_ecc_ecdlp_literature_comparability.py \
        --resource-level logical \
        --verify-only

### 24.6 Validation

| Validation measurement | Result |
|---|---:|
| Dedicated comparison-engine tests passed | 18 |
| Complete literature regression tests passed | 233 |
| Additional subtests passed | 18 |
| Independently verified logical pair records | 1795 |
| Verified comparison output artifacts | 3 |
| Verified parent consolidation output artifacts | 5 |
| Comparison files rewritten on repeat generation | 0 |
| Comparison files rewritten during verification | 0 |
| Consolidation files rewritten during verification | 0 |

Dedicated tests cover complete pair coverage, canonical
identifiers, comparison symmetry, semantic consistency,
source relationships, restriction counts, deterministic
serialization, manifest integrity and idempotent
publication.

Synthetic equivalent execution contracts demonstrate
that directly comparable classifications are supported.

Synthetic differing execution contracts demonstrate
that the corresponding comparison restrictions are
preserved.

These synthetic fixtures do not modify the published
observation dataset and do not establish actual
equivalence between literature execution contracts.

The engine also supports physical resource assessment.
Physical comparison artifacts and detailed methodological
analysis are reserved for the subsequent physical
resource comparison milestone.

### 24.7 Verified snapshot identifiers

Observation dataset SHA-256:

db843ab9cc9f63606626d568208de84d1a56f155b5946a87a3bbcf2df8e06486

Parent consolidated snapshot SHA-256:

87f7be3001e34c870be3e69c2c5b3e6a4bb548e13a349afc8eea571e576df521

Logical comparability snapshot SHA-256:

ed9d2bcc0628748676664bc6b726b1c3072e4408232cf38af7e9113547118834

Logical comparability manifest SHA-256:

3a43b27a26b34f8df66eab1176610226ed3652497fe935220c3536dc7425d9f8

The verified logical comparison snapshot provides the
input checkpoint for subsequent descriptive logical
resource trade-off analysis.

The source registry, published observation dataset and
consolidated normalization artifacts remain unchanged.

## 25. Descriptive logical resource trade-off analysis

Milestone 8.7.4C.3 introduces deterministic scenario-level
aggregation of normalized logical ECDLP resource observations
and descriptive assessment of reported architecture variants.

### 25.1 Implementation

The analysis is implemented in:

- analyze_ecc_ecdlp_literature_tradeoffs.py
- tests/test_ecc_ecdlp_literature_tradeoffs.py

The module independently verifies the current consolidated
literature snapshot and the logical pairwise comparability
snapshot before constructing resource profiles.

Each profile groups observations according to:

- Source identity and registered edition.
- Reported scenario identity.
- Field type and field width.
- Curve identity.
- Execution scope.
- Workload identity.
- Component identity.

Original quantitative observations and normalized values
are preserved exactly within the generated profiles.

Profile association does not establish execution-contract
equivalence between observations or scenarios.

Unknown context fields remain unknown. Duplicate metric
identifiers are retained and explicitly marked rather than
silently resolved.

Profiles with ambiguous duplicate metrics are excluded from
candidate variant comparisons.

### 25.2 Resource profile coverage

| Literature source | Logical profiles |
|---|---:|
| Roetteler et al. (2017) | 7 |
| Haner et al. (2020) | 9 |
| Litinski (2023) | 4 |
| Garn and Kan (2025) | 20 |
| Babbush et al. (2026) | 2 |
| Schrottenloher (2026) | 8 |
| Luo (2026) | 1 |
| Total | 51 |

All 132 logical observations are preserved across the
51 resource profiles.

Webber et al. contribute physical observations only and
are therefore excluded from this logical analysis.

| Profile execution scope | Count |
|---|---:|
| Single execution | 31 |
| Component | 16 |
| Batch execution | 3 |
| Amortized per result | 1 |
| Total | 51 |

| Observation count per profile | Profile count |
|---|---:|
| 1 | 4 |
| 2 | 31 |
| 3 | 7 |
| 5 | 9 |

The dataset contains six distinct combinations of logical
resource metrics.

Thirty-nine profiles contain both logical qubit requirements
and at least one gate-count metric. Sixteen profiles contain
both logical qubit requirements and a depth metric.

No actual profile contains duplicate metric identifiers.

### 25.3 Candidate variant comparisons

Candidate comparisons are restricted to scenarios from the
same source and edition with matching profile grouping fields
other than scenario identity.

Candidate selection additionally requires shared logical
qubit coverage and at least one shared gate-count or depth
metric.

Matching grouping fields establish candidate association,
not scientific equivalence.

All metric-level classifications and restriction reasons
are inherited from the verified pairwise comparability engine.

| Literature source | Variant groups | Candidate pairs |
|---|---:|---:|
| Haner et al. (2020) | 3 | 9 |
| Garn and Kan (2025) | 4 | 4 |
| Babbush et al. (2026) | 1 | 1 |
| Schrottenloher (2026) | 4 | 4 |
| Total | 12 | 18 |

| Assessment measurement | Count |
|---|---:|
| Candidate scenario pairs | 18 |
| Candidate metric assessments | 63 |
| Directly comparable metric assessments | 0 |
| Contextual-only metric assessments | 63 |
| Incompatible metric assessments | 0 |
| Numerical comparisons calculated | 0 |
| Dominance assessments calculated | 0 |
| Cross-source rankings calculated | 0 |

### 25.4 Descriptive scientific findings

The following examples reproduce selected reported
observations from the previously source-reviewed dataset.

They are presented as descriptive literature findings,
not independent circuit-resource measurements
or unrestricted numerical comparisons.

#### Prime-field resource scaling

The Roetteler et al. Table 2 profiles contain logical
qubit requirements, approximate Toffoli counts and
approximate Toffoli depths for seven field widths
between 110 and 521 bits.

The reported endpoints are:

| Field width | Logical qubits | Approximate Toffoli count | Approximate Toffoli depth |
|---:|---:|---:|---:|
| 110 | 1014 | 9.44e9 | 8.66e9 |
| 521 | 4719 | 1.14e12 | 1.05e12 |

These resource vectors document the reported increase in
circuit resources across the selected field widths.

No scaling law is fitted or extrapolated by this analysis.

#### Width, T-count and depth optimization

Haner et al. report multiple optimization objectives
for NIST P-256, P-384 and P-521.

The P-256 profiles illustrate distinct resource objectives:

| Reported variant | Logical qubits | Approximate T-count | Approximate T-depth |
|---|---:|---:|---:|
| Low width | 2124 | 1.72 * 2^32 | 1.98 * 2^30 |
| Low T-count | 2619 | 1.08 * 2^31 | 1.44 * 2^29 |
| Low depth | 2871 | 1.34 * 2^32 | 1.12 * 2^24 |

The reported values illustrate why logical qubit
requirements, gate counts and depth must be considered
as distinct resource objectives.

The original approximate count and depth semantics are
preserved. These profiles do not establish physical
runtime or recovery-cost equivalence.

#### Binary-field arithmetic and phase-estimation variants

Garn and Kan contribute distinct binary-field arithmetic,
point-addition and phase-estimation resource profiles.

Component-level arithmetic observations are separated
from the reported full and hybrid phase-estimation variants.

For the 163-bit binary-field example:

| Reported phase-estimation variant | Logical qubits | Approximate Toffoli count |
|---|---:|---:|
| Full | 2126 | 2.05e6 |
| Hybrid | 2126 | 1.42e6 |

The observed width equality and differing reported gate
estimates are retained as source-specific descriptive
findings.

The analysis does not calculate gate-count reductions or
assume equivalent complete ECDLP execution contracts.

Binary-field observations are not merged with prime-field
resource profiles.

#### Contemporary width and gate-count objectives

Babbush et al. report separate estimated logical resource
upper bounds for secp256k1:

| Reported variant | Estimated logical qubit upper bound | Estimated Toffoli upper bound |
|---|---:|---:|
| Low qubits | <1200 | <90000000 |
| Low gates | <1450 | <70000000 |

Strict inequality relations are retained in the original
and normalized resource representations.

These estimates must not be interpreted as exact
resource counts or used to establish Pareto dominance.

Schrottenloher reports curve-specific and generic
prime-field variants, including separate point-addition
and complete ECDLP estimates.

For the secp256k1 complete ECDLP profiles:

| Reported variant | Logical qubits | Approximate reported Toffoli count |
|---|---:|---:|
| Low qubits | 1208 | 2^26.11 |
| Low gates | 1462 | 2^25.78 |

The source-specific combined CCX, CCZ and AND gate
semantics are retained. The reported counts are not
automatically interpreted as equivalent pure CCX counts.

Luo contributes a separate space-optimized secp256k1
profile with an estimated 835 logical qubits and
an approximate Toffoli count of 2^30.88.

No cross-source ranking is derived from these examples.

#### Execution-aware device and gate accounting

Litinski contributes logical device footprint observations
with batch-execution scope and a separate gate-count
observation with amortized-per-result scope.

The baseline and active-volume device footprints of
6000 and 24000 logical qubits are not interpreted as
per-result qubit requirements.

The reported approximate 109 million Toffoli gates
per result are not treated as an equivalent
single-execution gate count.

Preserving execution scope prevents invalid construction
of resource vectors from incompatible accounting units.

### 25.5 Reproducible analysis artifacts

The generated artifacts are stored under:

benchmark_outputs/ecc_ecdlp_literature/logical_tradeoffs/

- resource_profiles.json
- resource_profiles.csv
- variant_comparisons.json
- variant_comparisons.csv
- tradeoff_summary.json
- tradeoff_manifest.json

Both JSON and CSV exports preserve the structured
observation records and inherited assessment information.

The manifest records both parent snapshot identifiers,
both parent manifest digests, the implementation digest,
output artifact digests and output artifact sizes.

Generate the snapshot with:

    python analyze_ecc_ecdlp_literature_tradeoffs.py

Verify the snapshot without rewriting artifacts:

    python analyze_ecc_ecdlp_literature_tradeoffs.py \
        --verify-only

### 25.6 Validation

| Validation measurement | Result |
|---|---:|
| Dedicated trade-off engine tests passed | 19 |
| Complete literature regression tests passed | 252 |
| Additional subtests passed | 18 |
| Independently verified logical observations | 132 |
| Independently verified resource profiles | 51 |
| Independently verified scenario pairs | 18 |
| Independently verified metric assessments | 63 |
| Independently verified output artifacts | 5 |
| Independently verified implementation digests | 1 |
| Files rewritten during repeat generation | 0 |
| Files rewritten during read-only verification | 0 |

The dedicated tests verify exact observation preservation,
profile identities, contextual consistency, ambiguous
metric handling, candidate coverage, parent assessment
semantics, strict bound preservation and deterministic
serialization.

Synthetic ambiguous profiles are retained but excluded
from candidate variant comparisons.

Synthetic records do not modify the source-reviewed
literature observation dataset.

Input-order independence, missing-assessment rejection
and mismatched-parent-snapshot rejection are verified.

The independent verification confirms that all 63
candidate metric assessments preserve the corresponding
previously verified pairwise assessment records.

### 25.7 Verified snapshot identifiers

Consolidated snapshot SHA-256:

87f7be3001e34c870be3e69c2b5b3e6a4bb548e13a349afc8eea571e576df521

Logical comparability snapshot SHA-256:

ed9d2bcc0628748676664bc6b726b1c3072e4408232cf38af7e9113547118834

Logical resource trade-off snapshot SHA-256:

4cbd73d7f445be234858c541210e4b43ca2a1b8ae4b2f041a9828ce1e9376af7

Logical resource trade-off manifest SHA-256:

a3a065f2a6461dd21bc640679b9416eb97faf24cc551c83eb17cddc0635f679d

The verified resource profiles provide the input checkpoint
for subsequent scientific comparison between QARW-generated
logical resource estimates and published ECDLP literature.

All parent research artifacts remain unchanged.

## 26. QARW versus published ECDLP literature

Milestone 8.7.4C.4 introduces a reproducible methodological
comparison between QARW-generated logical resource estimates
and the structured published ECDLP literature dataset.

### 26.1 Implementation and evidence separation

The comparison is implemented in:

- compare_qarw_ecdlp_literature.py
- tests/test_ecc_ecdlp_literature_qarw_comparison.py

The initial QARW logical artifact audit located 60 tracked
artifacts and seven manifests and verified 53 declared
output hashes.

The comparison independently verifies the relevant QARW
end-to-end logical resource and consolidated report outputs.

It also verifies the literature consolidation,
pairwise comparability and logical trade-off snapshots
before constructing source-level comparison records.

QARW-generated evidence and published literature observations
remain separate throughout the analysis.

### 26.2 Evidence coverage

| Measurement | Count |
|---|---:|
| QARW logical configurations | 4128 |
| QARW full-width configurations | 432 |
| QARW prime fields | 9 |
| Published logical literature sources | 7 |
| Published logical resource profiles | 51 |
| Published logical observations | 132 |

QARW evaluates toy prime-field elliptic curves with field
widths between three and nine bits.

The published logical observations describe larger field
widths between 110 and 571 bits where widths are specified.
Eight literature observations have unknown field widths.

Configuration counts and published observation counts
represent different units of evidence and are not directly
comparable measures of study quality.

### 26.3 QARW-generated logical resource ranges

| Metric | Minimum | Maximum |
|---|---:|---:|
| Logical qubits | 67 | 279 |
| T-count | 282818 | 1483980246 |
| Clifford count | 366797 | 1715157357 |
| T-depth lower bound | 4041 | 5455810 |
| T-depth upper bound | 174616 | 846761114 |

These values describe the independently implemented QARW
reference workloads.

They are unsimplified logical resource estimates and bounds,
not physical hardware measurements or production-scale
ECDLP resource predictions.

### 26.4 Methodological comparison

| Dimension | QARW | Published literature |
|---|---|---|
| Workload | Toy prime-field curves | Source-specific prime and binary fields |
| Evidence | Implemented and calibrated resource models | Published analytical and computational estimates |
| Arithmetic | Explicit reversible arithmetic implementations | Source-specific arithmetic architectures |
| Metric accounting | Clifford+T counts and depth bounds | Source-specific gate bases and resource definitions |
| Optimization | Matched controlled policy comparisons | Reported architecture variants and optimization objectives |
| Recovery | Conditional probability and confidence bounds | Source-specific execution and recovery assumptions |
| Traceability | Dataset hashes, tests and experiment artifacts | Pinned editions and source-linked observations |

Shared resource metric labels are distinguished from
established numerical metric equivalence.

The QARW T-depth lower and upper bounds are not treated as
equivalent to published estimated T-depth values.

Component-level, single-execution, batch and amortized
resource accounting remain separate.

### 26.5 Comparison coverage and restrictions

| Measurement | Count |
|---|---:|
| Literature observations sharing QARW metric labels | 60 |
| Literature observations with related T-depth semantics | 9 |
| Literature observations with unknown field width | 8 |
| Literature observations with known shared field domains | 0 |
| Contextual literature source comparisons | 7 |
| Numerical comparisons calculated | 0 |
| Cross-source rankings calculated | 0 |
| Production-scale predictions calculated | 0 |

The shared metric labels are logical qubits, T-count
and Clifford count.

The absence of known shared field domains reflects this
specific dataset and does not establish that the wider
research literature contains no relevant reference
workloads.

Neither identical metric names nor shared field widths
alone establish equivalent execution contracts.

Synthetic shared-domain tests demonstrate that matching
field type and field width do not automatically authorize
numerical comparison.

### 26.6 Scientific contribution and limitations

QARW provides an independently implemented and traceable
experimental framework for studying reversible arithmetic,
logical resource accounting, circuit optimization
and conditional recovery costs on reference ECDLP workloads.

The published literature supplies broader scientific
context for alternative circuit architectures and
cryptographic-scale resource-estimation approaches.

This comparison establishes methodological relevance
without claiming that QARW reproduces the resource costs
of published cryptographic-scale circuits.

No fitted extrapolation from QARW's toy-field experiments
to production elliptic curves is performed.

The current results do not establish production cryptographic
attack costs, practical hardware feasibility or security
thresholds for deployed cryptocurrencies.

### 26.7 Full-width coverage correction

During initial comparison generation, an incorrect Boolean
interpretation of the full_scalar_width field was detected
by the full-width coverage consistency check.

The field contains the required integer scalar register
width rather than a Boolean full-width indicator.

The corrected selection requires both scalar register
widths to equal the recorded full scalar width.

All 432 derived full-width configuration identifiers
were verified to match the previous full-width scaling
dataset exactly.

A dedicated regression test preserves this distinction.

The correction modifies only the new comparison engine.
All previously established QARW and literature research
artifacts remain unchanged.

### 26.8 Reproducible artifacts

The comparison generates:

benchmark_outputs/ecc_ecdlp_literature/qarw_comparison/

- methodology_comparison.json
- methodology_comparison.csv
- comparison_summary.json
- qarw_literature_comparison_report.md
- comparison_manifest.json

The manifest records verified QARW input manifests and
output digests, literature parent snapshot identifiers,
the comparison implementation digest and output hashes.

Generate the comparison with:

    python compare_qarw_ecdlp_literature.py

Verify the snapshot without rewriting artifacts:

    python compare_qarw_ecdlp_literature.py --verify-only

### 26.9 Validation

| Validation measurement | Result |
|---|---:|
| Dedicated QARW literature comparison tests passed | 17 |
| Complete literature regression tests passed | 269 |
| Additional subtests passed | 18 |
| Verified full-width QARW configuration identifiers | 432 |
| Generated comparison files | 5 |
| Files rewritten during repeat generation | 0 |
| Files rewritten during read-only verification | 0 |

Tests cover full-width selection, resource ranges, malformed
resource records, source and observation coverage, metric
semantics, field-domain accounting, deterministic exports,
manifest integrity and tampered artifact rejection.

All seven source-level comparisons remain contextual-only.

Verified comparison snapshot SHA-256:

8575cdc8a37752a57a391c1ae75805c7f1e8fb3d5eee8bdab02fdc62519db94d

This snapshot completes the logical literature comparison
phase and provides the methodological input checkpoint for
the subsequent physical resource and hardware comparison
phase.

No physical literature comparison artifacts are generated
as part of this milestone.

## 27. Physical resource and hardware comparisons

### 27.1 Purpose

Milestone 8.7.4D extends the literature benchmarking framework
from logical circuit resources to published physical resource
estimates and source-specific hardware assumptions.

The implementation preserves distinctions between workload
domains, physical footprints, execution times, amortized
resource costs, runtime constraints and conservative
recovery-adjusted resource bounds.

### 27.2 Physical literature coverage

| Measurement | Count |
|---|---:|
| Physical literature sources | 4 |
| Physical observations | 63 |
| Source-specific physical profiles | 57 |
| Runtime observations | 48 |
| Physical qubit observations | 15 |
| Amortized-per-result observations | 46 |
| Single-execution observations | 11 |
| Batch-execution observations | 6 |

The physical literature dataset covers Babbush, Garn and Kan,
Litinski, and Webber.

Published physical resource observations retain their original
source evidence, edition identifiers, resource definitions,
reported relations and hardware assumptions.

Missing assumptions are distinguished from explicitly
unknown assumptions.

### 27.3 Physical comparability

The physical comparison engine evaluates all unordered
same-metric observation pairs.

| Comparison status | Count |
|---|---:|
| Total pairwise assessments | 1233 |
| Contextual-only assessments | 1229 |
| Controlled within-source numerical contrasts | 4 |
| Cross-source numerical rankings | 0 |
| Production-scale predictions | 0 |

Numerical contrasts are authorized only for explicitly
restricted source-specific comparisons.

Identical metric labels do not establish equivalent
physical architectures, execution contracts or recovery
semantics.

### 27.4 Controlled Webber hardware contrasts

The four authorized numerical contrasts use the same
source-referenced logical resource input from Haner.

The source-specific logical resource reference is:

    haner_2020_p256_low_d

The comparison preserves the source's approximate reported
point values and calculates descriptive ratios.

| Controlled contrast | Reported physical qubits | Approximate right/left ratio |
|---|---|---:|
| One day to one hour at physical error rate 1e-3 | 13M to 317M | 24.38 |
| One day to ten minutes at physical error rate 1e-3 | 13M to 1.9B | 146.15 |
| One hour to ten minutes at physical error rate 1e-3 | 317M to 1.9B | 5.99 |
| Physical error rate 1e-3 to 1e-4 at fixed one-hour constraint | 317M to 33M | 0.104 |

The remaining physical error rate contrast corresponds to
an approximately 89.6 percent reduction in the reported
physical footprint under the source-specific assumptions.

These ratios describe published approximate estimates.
They do not independently establish physical hardware
performance or measured improvements.

Comparisons that change both the maximum runtime constraint
and physical error rate remain contextual-only.

### 27.5 QARW physical reference coverage

The independently developed QARW physical resource analysis
provides 432 full-width reference configurations covering
nine toy prime-field moduli and field widths from 3 to 9 bits.

The physical model is:

    surface_code_serial_scenario_v1

All 432 selected configurations use the reference scenario:

    magic_1e-12

| Physical resource | Minimum | Maximum |
|---|---:|---:|
| Total physical qubits | 200830 | 1129548 |
| Serial runtime, seconds | 98.791785 | 203065.161604 |
| Code distance | 23 | 31 |
| Conditional recovery probability lower bound | 0.078048 | 0.806594 |
| Shots upper bound at 99 percent confidence | 3 | 57 |
| Recovery runtime upper bound, seconds | 605.962255 | 10746208.931558 |

All 432 reference configurations possess finite conservative
recovery resource bounds.

Physical runtime, T-count and qubit-second accounting were
verified against the associated repeated-execution costs.

The confidence arithmetic was independently checked for
all 432 finite shot bounds under the adopted conditional
repeated-execution probability model.

These checks do not establish independent execution
behavior on physical quantum hardware.

### 27.6 QARW versus published physical resource estimates

| Literature source | Observations | Field domain |
|---|---:|---|
| Babbush | 3 | Prime, 256-bit |
| Garn and Kan | 36 | Binary, 163 to 571-bit |
| Litinski | 20 | Prime, 256-bit |
| Webber | 4 | Prime, 256-bit |

All four source comparisons remain contextual-only.

The QARW reference workloads and the published physical
resource observations have no known shared field domains
within the selected datasets.

Differences in hardware models, scheduling, physical error
assumptions, recovery probability semantics, state reuse
and amortization prevent numerical metric equivalence.

No QARW-to-literature numerical ratios, cross-source rankings
or cryptographic-scale resource predictions are calculated.

### 27.7 Reproducible physical comparison artifacts

The physical comparison pipeline generates artifacts under:

    benchmark_outputs/ecc_ecdlp_literature/physical_comparison/

Exported datasets:

- physical_profiles.csv
- physical_profiles.json
- physical_pairwise_assessments.csv
- physical_pairwise_assessments.json
- controlled_physical_contrasts.csv
- controlled_physical_contrasts.json
- qarw_physical_source_comparisons.csv
- qarw_physical_source_comparisons.json
- qarw_physical_summary.json
- physical_comparison_summary.json
- physical_literature_report.md
- physical_comparison_manifest.json

The manifest records verified parent manifests from the
literature consolidation, QARW physical resource report
and previous QARW logical literature comparison.

It also records implementation source hashes, output
artifact hashes, dataset counts and a snapshot digest.

Generate the physical comparison using:

    python analyze_ecc_ecdlp_literature_physical.py

Verify the snapshot without rewriting artifacts using:

    python analyze_ecc_ecdlp_literature_physical.py --verify-only

### 27.8 Validation

| Validation measurement | Result |
|---|---:|
| Dedicated physical literature tests passed | 56 |
| Complete literature regression tests passed | 325 |
| Additional subtests passed | 18 |
| Verified conditional recovery confidence calculations | 432 |
| Permanent physical comparison artifacts | 12 |
| Artifacts rewritten during repeat generation | 0 |
| Artifacts rewritten during read-only verification | 0 |

Validation covers observation identity, metric selection,
resource scopes, source-specific controlled comparisons,
approximate point-value semantics, input manifest integrity,
physical resource accounting, conservative confidence
arithmetic, deterministic exports, artifact tampering and
publication idempotence.

The previous logical literature comparison snapshot
remains unchanged.

Verified physical comparison snapshot SHA-256:

42a0a96ff9b3b1160d6453f610c0cb4df09d283f192a2e3155a804118a0974ef

This snapshot completes the physical resource and hardware
comparison phase and provides the verified methodological
input for the consolidated scientific reporting and
visualization phase.

## 28. Consolidated scientific reporting and visualizations

### 28.1 Purpose

Milestone 8.7.4E integrates the logical and physical
literature benchmarking datasets into a consolidated
scientific reporting and visualization framework.

The implementation verifies five parent research
manifests and independently checks the consistency of
source coverage, observation identities, resource
profiles, pairwise assessments and controlled contrasts.

### 28.2 Consolidated research coverage

| Measurement | Count |
|---|---:|
| Registered literature sources | 9 |
| Represented literature sources | 8 |
| Total literature observations | 195 |
| Logical observations | 132 |
| Physical observations | 63 |
| Logical resource profiles | 51 |
| Physical resource profiles | 57 |
| Logical pairwise assessments | 1795 |
| Physical pairwise assessments | 1233 |
| Logical architecture variant pairs | 18 |
| Logical variant metric assessments | 63 |
| Controlled numerical physical contrasts | 4 |

The registered Chevignard source remains visible in the
source coverage inventory without admitted quantitative
observations.

The consolidated reporting implementation preserves the
distinction between absent quantitative evidence and
established resource estimates.

### 28.3 Consolidated QARW reference coverage

| Measurement | Count |
|---|---:|
| QARW logical configurations | 4128 |
| Finite conservative logical recovery bounds | 3568 |
| Full-width reference configurations | 432 |
| Finite physical recovery cost bounds | 432 |

Logical and physical reference configuration counts are
not summed as independent workload configurations.

The physical reference results correspond to the
selected full-width QARW cohort.

### 28.4 Analytical reporting datasets

Seven deterministic analytical datasets are generated.

| Dataset | Records |
|---|---:|
| Scientific source coverage | 9 |
| Scientific field domain coverage | 33 |
| Logical reported resources | 132 |
| Logical variant evidence | 63 |
| Controlled hardware evidence | 4 |
| Hardware assumption coverage | 100 |
| QARW reference field resource ranges | 9 |

All datasets are exported in CSV and JSON formats.

The logical variant evidence preserves reported values,
resource definitions, source editions, observation
references and comparison restrictions.

Controlled hardware evidence retains original
approximate point-value semantics and source-specific
reported numerical ratios.

### 28.5 Scientific visualizations

Nine scientific visualizations are generated:

- literature_source_coverage.png
- workload_field_domains.png
- comparison_restrictions.png
- logical_variant_evidence.png
- logical_reported_profiles.png
- controlled_hardware_contrasts.png
- qarw_physical_resource_scaling.png
- qarw_execution_recovery.png
- hardware_assumption_coverage.png

The visualizations are generated programmatically from
verified analytical datasets, using Matplotlib.

The field-domain visualization distinguishes the QARW
toy prime-field reference workloads from published
prime-field and binary-field workload domains.

The logical architecture plots present descriptive
reported source-specific resource profiles without
claiming numerical improvement ratios or dominance.

The physical hardware comparison visualization presents
the four previously authorized within-source Webber
contrasts under matched logical resource inputs.

QARW physical scaling plots display medians and
configuration resource ranges. These ranges are not
statistical confidence intervals.

The execution and recovery visualization separates
median single-execution runtime from median conservative
99 percent confidence recovery runtime cost bounds.

Separate medians are not interpreted as matched
configuration-level performance ratios.

Hardware assumption coverage preserves the distinction
between reported, missing and explicitly unknown values
in the analytical datasets.

### 28.6 Scientific conclusions

The consolidated report establishes the methodological
relevance of independently developed QARW logical
and physical resource estimation models.

It does not establish numerical equivalence between
toy-field reference experiments and published
cryptographic-scale ECDLP resource predictions.

All QARW-to-literature comparisons remain contextual-only.

No cross-source performance rankings, production-scale
extrapolations or practical cryptographic attack costs
are calculated.

The recovery bounds remain conditional on the adopted
probability and physical resource models.

### 28.7 Reproducible scientific reporting artifacts

The consolidated scientific report and related artifacts
are generated under:

    benchmark_outputs/ecc_ecdlp_literature/scientific_reports/

The output includes:

- Seven analytical datasets in CSV and JSON formats.
- One consolidated scientific Markdown report.
- One scientific report summary.
- Nine scientific visualizations.
- One scientific report provenance manifest.

The manifest records parent manifest hashes,
implementation source hashes, output artifact hashes,
dataset counts, figure descriptions and rendering
library versions.

Generate the report using:

    python report_ecc_ecdlp_literature.py

Verify the report snapshot without rewriting artifacts:

    python report_ecc_ecdlp_literature.py --verify-only

### 28.8 Validation

| Validation measurement | Result |
|---|---:|
| Dedicated scientific reporting tests passed | 25 |
| Complete literature regression tests passed | 350 |
| Additional subtests passed | 18 |
| Verified parent research manifests | 5 |
| Exported analytical datasets | 7 |
| Scientific visualizations | 9 |
| Permanent scientific report artifacts | 26 |
| Artifacts rewritten during repeat generation | 0 |
| Artifacts rewritten during read-only verification | 0 |

The reproducibility checks include deterministic CSV
and JSON exports, identical PNG visualization payloads,
manifest integrity, artifact tampering detection,
publication idempotence and read-only verification.

PNG reproducibility is established for the recorded
Matplotlib 3.10.9 and NumPy 2.2.6 rendering environment.
Byte-identical rendering across different operating
systems and rendering-library versions is not assumed.

Verified scientific report snapshot SHA-256:

884dd7aa27293977b9556a6cbc9231e8ce962aca259916ef0199018d320a69d7

This snapshot completes the consolidated scientific
reporting and visualization phase and provides the
verified input checkpoint for the subsequent literature
benchmarking MLflow integration milestone.

## Milestone 8.7.4F — Verified MLflow integration

The consolidated ECDLP literature benchmarking framework
is integrated with MLflow through a deterministic,
provenance-preserving and idempotent publication workflow.

### Implementation

- ecc_ecdlp_literature_mlflow_plan.py
- import_ecc_ecdlp_literature_mlflow.py
- tests/test_ecc_ecdlp_literature_mlflow_plan.py
- tests/test_import_ecc_ecdlp_literature_mlflow.py

The offline publication plan preserves normalized literature
observations, source coverage, logical and physical resource
profiles, metric definitions, resource scopes, comparison
restrictions and scientific provenance.

Inequality bounds and approximate published estimates retain
their distinct semantics. MLflow publication does not introduce
cross-source rankings, unsupported numerical comparisons or
production-scale QARW predictions.

### Experiment coverage

Experiment name:

QARW-ECC-ECDLP-Literature-Benchmarking

Verified local MLflow experiment ID:

687117834620094818

Verified local summary run ID:

e6a48c5bb31e432ab0bc287122169ed1

| Run category | Run count |
|---|---:|
| Literature source coverage | 9 |
| Logical resource profiles | 51 |
| Physical resource profiles | 57 |
| Consolidated scientific summary | 1 |
| Total | 118 |

All 118 published runs have FINISHED status.

### Publication and artifact verification

| Operation | Created | Reused |
|---|---:|---:|
| Initial publication | 118 | 0 |
| Repeated publication | 0 | 118 |
| Read-only verification | 0 | 118 |

Each verification operation confirmed:

- 118 configuration artifacts.
- 176 additional artifacts.
- 294 total verified run artifacts.
- Identical scientific snapshot identity.
- Identical deterministic import plan identity.
- Identical consolidated summary run identity.

Independent MLflow artifact retrieval additionally verified
all 59 consolidated research artifacts, including all nine
scientific figures, against their original local SHA-256 hashes.

### Scientific snapshot identity

Verified scientific snapshot SHA-256:

884dd7aa27293977b9556a6cbc9231e8ce962aca259916ef0199018d320a69d7

Verified deterministic import plan SHA-256:

306636a6eb27dc331a11ac386a1da084a4753d7ee623d85ccec9048a54c82728

The local MLflow experiment and run identifiers document the
verified publication on the development machine. They are not
required to reproduce the scientific snapshot in another
MLflow environment.

### Validation

Dedicated MLflow integration tests:

- 20 tests passed.

Complete literature benchmarking regression suite:

- 370 tests passed.
- 18 subtests passed.
- Zero failures.
- One dependency deprecation warning.

Validation covers deterministic publication planning,
observation preservation, metric semantics, source coverage,
artifact integrity, tampering detection, path traversal
rejection, isolated MLflow publication, publication idempotence
and read-only verification.

Local MLflow publication receipts and tracking storage are
environment-specific operational artifacts and are excluded
from the version-controlled scientific snapshot.

This milestone completes the verified MLflow integration phase
and establishes the checkpoint for final scientific validation
and literature benchmarking closure.

## Milestone 8.7.4G.2 — Deferred source disposition

### Chevignard et al. (2026)

Source ID: chevignard_2026

Publication:

Reducing the Number of Qubits in Quantum Discrete
Logarithms on Elliptic Curves.

Authors: Clemence Chevignard, Pierre-Alain Fouque
and Andre Schrottenloher.

Venue: EUROCRYPT 2026.

Registered publisher edition:

https://doi.org/10.1007/978-3-032-25291-3_13

Related preprint:

https://eprint.iacr.org/2026/280

Final source review date: 2026-12-28.

The publication is relevant to logical ECDLP resource
estimation, alternative arithmetic architectures, logical
qubit minimization and repeated-execution resource costs.

A supplementary literature review identified discrepancies
between accessible copies of the article, including differences
in the reported 256-bit logical qubit and Toffoli estimates.

The exact correspondence between these copies and the
registered publisher edition was not independently
established during this review.

Accessible copies consulted:

- https://www.incoherentqubit.com/pdfs/iacr_2026_280_highlighted.pdf
- https://eprint.iacr.asia/2026/280.pdf

These copies are not substituted for the registered publisher
edition and their numerical values are not admitted into the
verified benchmarking dataset.

### Final disposition for the current snapshot

- Publication metadata retained.
- Registered publisher edition retained.
- Quantitative review status remains pending.
- Admitted numerical observations: zero.
- Source coverage status remains no_observations.
- No inferred or substituted numerical estimates.
- No changes to existing scientific datasets or MLflow runs.

The exclusion is an explicit evidence admission decision,
rather than an assertion that the publication lacks numerical
resource estimates.

Future quantitative inclusion requires verification of the
authoritative edition, precise resource definitions,
per-execution and aggregate recovery scopes, and complete
observation-level provenance.

Such inclusion would constitute a new scientific snapshot
and require regeneration and validation of dependent artifacts.

The present literature corpus is a curated and verified
benchmarking dataset, not an exhaustive systematic review
of every published ECDLP resource estimation study.

The deferred source review is therefore closed for the
current benchmarking snapshot, while its quantitative
evidence remains eligible for future admission.

## Milestone 8.7.4G.3 — Final scientific conclusions

The consolidated scientific audit confirms that the
benchmarking framework preserves the methodological
distinction between published evidence, independently
constructed QARW reference workloads and conditional
fault-tolerant resource projections.

### Final literature coverage

- Registered literature sources: 9.
- Sources with admitted numerical observations: 8.
- Normalized literature observations: 195.
- Logical observations: 132.
- Physical observations: 63.
- Logical resource profiles: 51.
- Physical resource profiles: 57.
- Logical pairwise assessments: 1795.
- Physical pairwise assessments: 1233.
- Logical architecture variant groups: 12.
- Logical architecture variant pairs: 18.
- Logical architecture metric assessments: 63.

### Comparison semantics

All 1795 logical pairwise assessments remain contextual.
All 63 logical architecture variant metric assessments
remain contextual.

Of the 1233 physical pairwise assessments:

- 1229 remain contextual.
- Four authorize source-specific numerical contrasts.
- Three contrasts isolate maximum runtime constraints.
- One contrast isolates the physical error rate.

These four contrasts describe relationships between
approximate published resource estimates under matched
source-specific assumptions.

They are not independently reproduced hardware measurements,
universal scaling laws or cross-source performance rankings.

All seven QARW logical source comparisons and all four
QARW physical source comparisons remain contextual-only.

### QARW reference resource analysis

- Logical configurations: 4128.
- Logical configurations with finite conservative recovery
  bounds: 3568.
- Full-width reference configurations: 432.
- Full-width physical configurations with finite recovery
  bounds: 432.
- Physical recovery target confidence: 99 percent.
- Physical model: surface_code_serial_scenario_v1.

The physical dataset corresponds to the selected full-width
logical reference cohort and must not be added to the
logical configuration count as independent workloads.

The remaining logical configurations without finite
recovery bounds are not assigned invented recovery costs.

Logical and physical resource ranges retain their respective
configuration scopes and model assumptions.

### Scientific limitations

The QARW workloads operate on bounded reference prime
fields of 3 to 9 bits.

No known field-domain overlap is established between the
QARW reference workloads and admitted published logical
or physical literature observations.

Shared resource metric labels do not establish numerical
equivalence.

Logical gate definitions, circuit scopes, resource levels,
hardware assumptions, amortization, execution counts and
recovery probabilities must remain explicit.

Conditional recovery bounds do not guarantee successful
execution on deployed quantum hardware.

The physical resource projections are scenario-model
outputs, not measured physical hardware performance.

The framework does not establish:

- Numerical superiority of QARW over published algorithms.
- Cross-source performance rankings.
- Universal fault-tolerant hardware requirements.
- Production-scale ECDLP attack resource predictions.
- Practical cryptocurrency private-key recovery costs.
- Guaranteed attack execution times.

### Scientific contribution

The principal contribution is a reproducible and
provenance-preserving framework for constructing,
profiling, estimating, organizing and comparing quantum
cryptographic resources under explicit methodological
and scientific validity restrictions.

The framework supports descriptive analysis of published
resource trade-offs, controlled source-specific physical
comparisons and independently constructed QARW reference
resource studies.

It distinguishes measured circuit properties, constructed
logical estimates, conditional physical resource models
and published literature observations.

The resulting scientific snapshot is suitable for supporting
a dissertation investigation of quantum cryptographic
resource estimation, provided its stated workload,
evidence and modeling limitations are preserved.

The scientific audit introduced no changes to the previously
verified datasets, visualizations, manifests or MLflow
publication snapshot.

## Milestone 8.7.4G.4 — Final project-wide regression

Final regression validation was performed on
2026-12-28 using the Apple Silicon macOS development
environment with Python 3.10.22.

Regression command:

    /usr/bin/time -l python -m pytest -q \
        --ignore=tests/test_qrisp_autologging.py \
        --durations=15

### Regression results

- Tests passed: 1932.
- Subtests passed: 244.
- Tests skipped: 2.
- Test failures: 0.
- Dependency deprecation warnings: 1.
- Pytest execution time: 5449.05 seconds.
- Total wall-clock time: 5458.47 seconds.
- Maximum resident set size: 9812983808 bytes.
- Reported peak memory footprint: 21067808416 bytes.

The Qrisp autologging test file was explicitly excluded
because the optional Qrisp dependency is unavailable in
the current development environment.

The two additional pytest skips are retained in the
reported test results. Their individual reasons were not
included in the captured regression summary.

No optimized RCCX test exclusions or test-name
deselection filters were applied.

The regression included parameterized modular arithmetic,
reversible elliptic curve point operations, scalar and
double-scalar multiplication, real ECDLP arithmetic oracles,
logical and physical resource estimation, literature
benchmarking, provenance validation and MLflow integration.

The previously verified dedicated literature regression
suite contained 370 passing tests and 18 passing subtests.

The complete supported project regression finished
without test failures.

## Milestone 8.7.4G.5 — Final scientific checkpoint

The ECDLP literature benchmarking framework is complete
within its defined research scope.

### Final verified research inventory

- Nine registered literature sources.
- Eight numerically represented literature sources.
- One explicitly deferred quantitative source.
- 195 normalized published resource observations.
- 108 logical and physical literature resource profiles.
- 3028 logical and physical pairwise assessments.
- Four authorized source-specific physical contrasts.
- Seven consolidated analytical datasets.
- Nine scientific visualizations.
- Six verified scientific manifests.
- 59 version-controlled research artifacts.
- 118 verified MLflow runs.
- 294 verified MLflow run artifacts.

### Reproducibility identities

Consolidated literature snapshot SHA-256:

87f7be3001e34c870be3e69c2c5b3e6a4bb548e13a349afc8eea571e576df521

Logical comparability snapshot SHA-256:

ed9d2bcc0628748676664bc6b726b1c3072e4408232cf38af7e9113547118834

Logical architecture trade-off snapshot SHA-256:

4cbd73d7f445be234858c541210e4b43ca2a1b8ae4b2f041a9828ce1e9376af7

QARW logical comparison snapshot SHA-256:

8575cdc8a37752a57a391c1ae75805c7f1e8fb3d5eee8bdab02fdc62519db94d

Physical comparison snapshot SHA-256:

42a0a96ff9b3b1160d6453f610c0cb4df09d283f192a2e3155a804118a0974ef

Consolidated scientific snapshot SHA-256:

884dd7aa27293977b9556a6cbc9231e8ce962aca259916ef0199018d320a69d7

Deterministic MLflow import plan SHA-256:

306636a6eb27dc331a11ac386a1da084a4753d7ee623d85ccec9048a54c82728

### Final disposition

All seven literature benchmarking phases are complete
within the documented research and evidence admission scope.

The final validation phase introduces no changes to the
verified numerical datasets, scientific figures, existing
manifests or published MLflow snapshot.

The framework preserves explicit distinctions between
published resource estimates, measured circuit properties,
logical resource models and conditional physical resource
projections.

No unsupported cross-source numerical ranking or
production-scale QARW attack prediction is established.

The completed framework provides a reproducible scientific
foundation for dissertation analysis of quantum elliptic
curve cryptographic resource estimation, subject to its
documented methodological and workload limitations.
