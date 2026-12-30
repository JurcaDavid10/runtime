# q8s.runtime

`q8s.runtime` provides common runtime, provenance, and experiment-tracking capabilities for quantum software.

The library provides a QDK-independent representation of quantum programs and their execution metadata, together with integrations for quantum development kits such as [Qiskit](https://www.ibm.com/quantum/qiskit), [UCC](https://ucc.readthedocs.io/en/latest/) and [Qrisp](https://www.qrisp.eu/index.html). This makes it possible to collect and analyse execution and compilation information consistently across different quantum software stacks.

## Installation

Install the core package using:

```bash
pip install q8s.runtime
```

Support for individual quantum development kits can be installed using the corresponding optional dependencies:

```bash
pip install "q8s.runtime[qiskit]"
pip install "q8s.runtime[qrisp]"
pip install "q8s.runtime[ucc]"
```

Multiple integrations can be installed together:

```bash
pip install "q8s.runtime[qiskit,qrisp,ucc]"
```

## Unified QARW profiling and resource estimation

QARW is a reusable quantum circuit and compiler resource
analysis workflow developed as a research extension of the
[Qubernetes runtime](https://github.com/qubernetes-dev/runtime).

It helps researchers investigate how circuit construction,
compiler configurations, hardware connectivity, logical
decomposition policies and physical modeling assumptions
influence quantum resource requirements.

QARW combines a general-purpose analysis framework with
specialized reversible cryptographic workloads and verified
scientific research evidence.

### What QARW provides

- Analysis of compatible user-provided Qiskit quantum circuits.
- OpenQASM 2 and trusted QPY circuit input.
- Validated JSON workflow configurations.
- Single-configuration compiler profiling.
- Controlled multi-configuration and multi-seed studies.
- Hardware-aware compilation and compiler bottleneck analysis.
- Logical Clifford+T resource estimation.
- Conditional physical surface-code resource estimation.
- Structured resource comparisons and provenance.
- Verified scientific reports, CSV and JSON artifacts,
  and automatically generated scientific figures.
- Deterministic MLflow publication planning, publication
  and verification.

The specialized research workloads include modular arithmetic,
elliptic-curve arithmetic, scalar multiplication,
toy elliptic-curve discrete logarithm circuits and
fault-tolerant resource estimation.

### Getting started

The QARW research implementation is maintained on the
`feature/crypto-resource-profiler` branch of the
[development repository](https://github.com/JurcaDavid10/runtime).

The following installation follows the dependency configuration
used by the independently validated quick-start workflow:

```bash
git clone --branch feature/crypto-resource-profiler --single-branch https://github.com/JurcaDavid10/runtime.git
cd runtime

python3.10 -m venv .venv
source .venv/bin/activate

python -m pip install ".[qiskit,matplotlib]" "qiskit==2.1.2"
python -m pip check

qarw --version
qarw --help
```

The current implementation uses the inherited runtime package
version `0.3.0`.

For the validated installation environment, complete execution
instructions and troubleshooting, see the
[QARW Quick-start Guide](docs/QARW_QUICKSTART.md).

### Command-line interface

| Command | Purpose |
| --- | --- |
| `qarw validate` | Validate a circuit and workflow request |
| `qarw profile` | Profile a single compilation configuration |
| `qarw study` | Execute a controlled multi-configuration study |
| `qarw resources` | Estimate logical and conditional physical resources |
| `qarw report` | Generate a verified scientific report and figures |
| `qarw verify-report` | Verify an existing scientific report |
| `qarw mlflow` | Plan, publish or verify an MLflow research snapshot |

Each command provides its own `--help` interface.

See the [QARW CLI Reference](docs/QARW_CLI.md) for
supported configuration schemas and command options.

### Example: analyzing a generic quantum circuit

The repository includes a general-purpose example that executes
a combined compiler and resource estimation study.

```bash
qarw study \
    --circuit examples/qarw_case_studies/generic_circuit/workload.qasm \
    --config examples/qarw_case_studies/generic_circuit/study.json \
    --output qarw-generic-study.json
```

The output filename must not already exist.

The validated example evaluates eight compiler configurations,
one logical resource profile and four physical modeling scenarios.

Its subsequent reporting workflow produces structured scientific
tables and six figures. An offline MLflow publication plan can
also be generated without connecting to a tracking server.

See the
[Results Interpretation Guide](docs/QARW_RESULTS_INTERPRETATION.md)
for the numerical results, scientific figures and their interpretation.

Additional reproducible workloads are described in the
[QARW Research Case Studies](docs/QARW_CASE_STUDIES.md).

### Representative scientific findings

QARW preserves research evidence across 25 benchmark families.
The consolidated research documentation identifies 20 representative
scientific findings supported by verified source artifacts.

| Research comparison | Representative result |
| --- | --- |
| Optimized modular addition over F17 | Compiled depth reduced from 3,307 to 1,664 (49.68%) |
| Optimized modular addition over F17 | CX count reduced from 1,794 to 1,050 (41.47%) |
| Dedicated modular squaring over F17 | Compiled depth reduced from 26,110 to 4,174 (84.01%) |
| Modular multiplication under matched logical lowering | Both architectures require 17,006 T gates despite differences in compiled resources |

The modular addition comparison uses optimization level 3
and five transpiler seeds. Its optimized architecture increases
circuit width from 10 to 13 qubits.

The squaring comparison concerns a dedicated small-field
lookup implementation with matched RCCX variants at
optimization level 3. It does not establish large-field
scalability.

These findings demonstrate that resource improvements depend
on the workload, comparison conditions and selected resource
metric. Lower compiled gate counts do not necessarily imply
lower logical or physical resource requirements.

See the
[Consolidated Research Findings](docs/QARW_CONSOLIDATED_RESEARCH_FINDINGS.md)
for the full numerical evidence and comparison conditions.

### Scope and limitations

QARW is a resource analysis workflow rather than a universal
quantum optimizer or a physical quantum execution platform.

The current implementation does not establish:

- Compatibility with arbitrary quantum circuit operations.
- Support for every quantum circuit format.
- Automatic optimization of arbitrary algorithms.
- Unrestricted scalability under limited classical memory.
- Production-scale elliptic-curve discrete logarithm feasibility.
- Actual quantum hardware execution performance.
- Universal superiority of a particular circuit architecture.

Physical resource estimates are conditional model projections,
not measured results from fault-tolerant quantum hardware.

See
[Limitations and Threats to Validity](docs/QARW_LIMITATIONS_AND_VALIDITY.md)
for the scientific and implementation boundaries.

### Documentation

#### Start here

| Document | Purpose |
| --- | --- |
| [Quick-start Guide](docs/QARW_QUICKSTART.md) | Installation and a tested end-to-end workflow |
| [Capabilities](docs/QARW_CAPABILITIES.md) | Supported analysis workflows and input requirements |
| [Results Interpretation](docs/QARW_RESULTS_INTERPRETATION.md) | Understanding generated metrics, comparisons and figures |
| [Research Case Studies](docs/QARW_CASE_STUDIES.md) | Reproducible generic and cryptographic examples |

#### Technical documentation

| Document | Purpose |
| --- | --- |
| [Project Architecture](docs/QARW_ARCHITECTURE.md) | Software components and their relationships |
| [CLI Reference](docs/QARW_CLI.md) | Command usage and configuration |
| [Unified Profiling API](docs/QARW_UNIFIED_PROFILING.md) | Compiler profiling and controlled studies |
| [Unified Resource Estimation](docs/QARW_UNIFIED_RESOURCES.md) | Logical and physical resource estimation |
| [Reporting and MLflow](docs/QARW_REPORTING_MLFLOW.md) | Scientific reports and verified experiment publication |

#### Scientific documentation

| Document | Purpose |
| --- | --- |
| [Research Inventory](docs/QARW_RESEARCH_INVENTORY.md) | Historical benchmark evidence and integrity indexing |
| [Consolidated Research Findings](docs/QARW_CONSOLIDATED_RESEARCH_FINDINGS.md) | Verified numerical findings and trade-offs |
| [Scientific Contributions](docs/QARW_SCIENTIFIC_CONTRIBUTIONS.md) | Research contributions and literature positioning |
| [Limitations and Threats to Validity](docs/QARW_LIMITATIONS_AND_VALIDITY.md) | Scientific interpretation boundaries |
| [Scientific Conclusions](docs/QARW_SCIENTIFIC_CONCLUSIONS.md) | Consolidated conclusions from the research |
| [Parameterized ECDLP Results](docs/PARAMETERIZED_ECDLP_RESEARCH_RESULTS.md) | Parameterized cryptographic resource analysis |
| [ECDLP Literature Benchmarking](docs/ECDLP_LITERATURE_BENCHMARKING.md) | Literature evidence and methodological comparability |

#### Software delivery

The
[QARW Final Software Delivery Guide](docs/QARW_FINAL_DELIVERY.md)
documents the validated software distribution, reproducibility
methodology, dependency environment, regression testing,
historical research integrity and MLflow verification.

The current QARW delivery constitutes a documented and validated
standalone research software checkpoint within its stated scope.

## Integrations

### Qiskit

The Qiskit integration provides adapters for Qiskit objects and automatic experiment tracking through MLflow.

#### MLflow autologging

Qiskit transpilation and execution can be automatically captured by enabling autologging:

```python
import mlflow
from mqt.bench import BenchmarkLevel, get_benchmark
from q8s.runtime.mlflow.qiskit import autolog

autolog()

from iqm.qiskit_iqm.fake_backends.fake_aphrodite import IQMFakeAphrodite
from qiskit.transpiler import generate_preset_pass_manager

mlflow.set_experiment("qiskit-transpilation")


with mlflow.start_run():
    qc = get_benchmark(
        benchmark="qft",
        level=BenchmarkLevel.ALG,
        circuit_size=30,
    )

    backend = IQMFakeAphrodite()

    manager = generate_preset_pass_manager(
        optimization_level=3, backend=backend, seed_transpiler=42
    )

    tqc = manager.run(qc)

    job = backend.run(tqc, shots=1024, memory=True)

    result = job.result()

    result.get_counts()
```

The integration can capture information about the transpilation process, including individual transpiler passes and their associated metadata.

### Qrisp

The Qrisp integration converts Qrisp programs into the common `q8s.runtime` representation, allowing provenance and experiment information produced by Qrisp workflows to be handled using the same model as Qiskit workflows.

```python
import mlflow

from q8s.runtime.mlflow.qrisp import autolog

autolog()

from qrisp import (
    PassManager,
    QuantumCircuit,
    combine_single_qubit_gates,
    commute_swaps,
    fuse_adjacents,
)

from q8s.runtime.mlflow.qrisp.autologging import get_context
from q8s.runtime.qprov.graphs import plot_transpilation_timeline

mlflow.set_experiment("qrisp-transpilation")

with mlflow.start_run():

    qc = QuantumCircuit(2)
    qc.cx(0, 1)
    qc.cx(0, 1)  # Self-inverse — will be cancelled
    qc.h(0)
    qc.h(0)  # Another self-inverse pair

    pm = PassManager()
    pm += fuse_adjacents
    pm += commute_swaps
    pm += combine_single_qubit_gates

    optimized_qc = pm.run(qc)
```

### UCC

The UCC integration tracks the underlying Qiskit transpilation stages used by UCC through MLflow.

Enable autologging before importing UCC's `compile` function, then compile within an active MLflow run:

```python
import mlflow

from q8s.runtime.mlflow.ucc import autolog

autolog()

from qiskit import QuantumCircuit
from ucc import compile

qc = QuantumCircuit(2)
qc.h(0)
qc.cx(0, 1)

mlflow.set_experiment("ucc-compilation")

with mlflow.start_run():
    result = compile(qc)
```

## Capabilities

### Provenance

`q8s.runtime` uses the **QProv provenance model** to describe the information associated with the lifecycle of a quantum program.

QProv organizes provenance information into four main categories:

| QProv category       | Description                                                       | Qiskit | Qrisp | UCC |
| -------------------- | ----------------------------------------------------------------- | :----: | :---: | :-: |
| **Quantum Circuit**  | Structure and characteristics of the quantum circuit              |   ◐    |   ◐   |  ◐  |
| **Quantum Computer** | Characteristics of the quantum computer or execution backend      |   -    |   -   |  -  |
| **Compilation**      | Transformation of a quantum circuit for a target quantum computer |   ◐    |   ◐   |  ◐  |
| **Execution**        | Information associated with executing the compiled circuit        |   -    |   -   |  -  |

The availability of individual provenance attributes depends on the QDK, backend, provider, and application.

UCC collects circuit and pass metadata through the Qiskit instrumentation described above. The detailed tables below describe the direct Qiskit and Qrisp integrations.

### Quantum Circuit

Quantum Circuit provenance describes the structure and characteristics of the quantum circuit being executed.

| QProv  | Provenance attribute | Qiskit | Qrisp |
| ------ | -------------------- | :----: | :---: |
| **Q1** | Gates                |   ✓    |   ✓   |
| **Q2** | Measurements         |   ✓    |   ✓   |
| **Q3** | Execution order      |   -    |   -   |
| **Q4** | Circuit width        |   ✓    |   ✓   |
| **Q5** | Circuit depth        |   ✓    |   ✓   |
| **Q6** | Circuit size         |   ✓    |   ✓   |
| **Q7** | Encoding             |   -    |   -   |

Circuit width represents the number of qubits used by the circuit, circuit depth describes the number of sequential operations required by the circuit, and circuit size describes its number of operations.

### Compilation

Compilation provenance describes how an abstract quantum circuit is transformed into a circuit that can be executed by a particular quantum computer.

| QProv  | Provenance attribute | Qiskit/UCC | Qrisp |
| ------ | -------------------- | :--------: | :---: |
| **C1** | Qubit assignments    |     ✓      |   ✓   |
| **C2** | Gate mappings        |     ✓      |   ✓   |
| **C3** | Optimisation goal    |     ✓      |   -   |
| **C4** | Random seed          |     ✓      |   -   |
| **C5** | Compilation time     |     ✓      |   ✓   |

In addition to the QProv compilation attributes, `q8s.runtime` toolkit collects **fine-grained compiler provenance**.

For each transpiler pass, the following information can be recorded:

| Compiler provenance | Description                                       | Qiskit/UCC | Qrisp |
| ------------------- | ------------------------------------------------- | :--------: | :---: |
| **Pass index**      | Position of the pass in the transpilation process |     ✓      |   ✓   |
| **Pass name**       | Transpiler pass name                              |     ✓      |   ✓   |
| **Stage**           | Stage of the staged pass manager                  |     ✓      |   -   |
| **Duration**        | Execution time of the pass                        |     ✓      |   ✓   |
| **Circuit depth**   | Circuit depth after the pass                      |     ✓      |   ✓   |
| **Circuit size**    | Circuit size after the pass                       |     ✓      |   ✓   |

This extends QProv's compilation provenance with information about the internal compilation process and enables reconstruction and visualization of a **transpilation timeline**.

**Legend:** ✓ supported · ◐ dependent on QDK/backend/application · — not currently collected

## References

The provenance model implemented by `q8s.runtime` is based on:

> Weder, B., Breitenbücher, U., Leymann, F., and Wild, K.
> _Integrating quantum computing into workflow modeling and execution._
> IET Quantum Communication.

See the QProv publication for the complete provenance model and definitions.

## License

`q8s.runtime` is licensed under the Apache License 2.0.
