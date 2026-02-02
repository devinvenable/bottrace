# Research: sys.monitoring Backend for Python 3.12+ (PEP 669)

**Task**: 81 | **Status**: Complete - GO for implementation | **Archive**: R0

## Key Findings [Canonical]

- sys.monitoring is 3x faster than settrace for call tracing [C26]
- PY_START fires for all Python function entries regardless of caller [C27]
- Tool ID limit: only 6 IDs (0-5), use 2-5 to avoid debugger/coverage conflicts [C28]

## Decision

**D5: sys-monitoring-go** - Use sys.monitoring as default backend for Python 3.12+
- Constraint: Maintain settrace backend for Python <3.12

## API Mapping

| bottrace feature  | settrace event | sys.monitoring event |
|-------------------|----------------|----------------------|
| --calls           | call           | PY_START             |
| --call-counts     | call           | PY_START             |
| --breakpoint      | line           | LINE                 |
| --on-exception    | exception      | RAISE / PY_UNWIND    |

## Caveats

1. Only 6 tool IDs available (use 2-5)
2. Events are per-interpreter, not per-thread
3. Changing events may trigger de-optimization

## References

- [PEP 669](https://peps.python.org/pep-0669/)
- [Python docs: sys.monitoring](https://docs.python.org/3.12/library/sys.monitoring.html)
- Benchmark: 17.7M calls - settrace 7.4s, monitoring 2.4s

---
*Full research archived in canon. See R0 for complete summary.*
