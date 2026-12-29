# QARW Research Case Studies

These examples demonstrate complete, reproducible QARW
scientific research workflows.

Run from the root of the runtime repository:

    python -m examples.qarw_case_studies.run \
        --output-dir benchmark_outputs/qarw_case_studies/demo

The output directory must not already exist.

Available case selections:

- generic: user-supplied OpenQASM 2 circuit.
- arithmetic: exact CCX chain and clean RCCX modulo-17 adders.
- ecc: controlled reversible toy elliptic-curve point negation.
- all: all four workloads, the default selection.

Use --no-figures to disable figure rendering.

The runner operates offline. Scientific reports are verified
and MLflow publication plans are generated, but no live
publication is performed automatically.

See the [complete research case study documentation](../../docs/QARW_CASE_STUDIES.md)
for methodology, results, limitations and explicit MLflow
publication instructions.

Run the automated regression suite:

    python -m pytest -q tests/test_qarw_case_studies.py
