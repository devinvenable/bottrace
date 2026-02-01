# Research: sys.monitoring Backend for Python 3.12+ (PEP 669)

**Task**: 81
**Date**: 2026-02-01
**Status**: Complete - GO for implementation

## Executive Summary

sys.monitoring (PEP 669) provides a **3x performance improvement** over sys.settrace
for call tracing with equivalent functionality. Implementation is recommended for
Python 3.12+.

**Key finding**: The original hypothesis about C->Python call visibility was
partially incorrect. Both APIs capture callbacks from C builtins like sorted()
and map(). The sys.monitoring CALL event (call-site event) differs from PY_START
(function-entry event), which may explain edge cases.

## Test Environment

- Python 3.13.3
- Ubuntu Linux 6.14.0
- bottrace commit f29f733

## Findings

### 1. PY_START Behavior with C Callers

**Confirmed**: PY_START fires when Python bytecode execution begins, regardless
of caller (Python or C).

```
Test: sorted([3,1,2], key=lambda x: x)

sys.monitoring CALL events for <lambda>: 0   # Call-site event - no Python caller
sys.monitoring PY_START events for <lambda>: 3  # Entry event - fires for each call
```

Evidence: `scratchpad/test_monitoring_call_vs_pystart.py`

### 2. sys.settrace Behavior

**Finding**: sys.settrace 'call' events DO fire for most C->Python scenarios
in Python 3.13, including:
- sorted()/map() with key/callback functions
- ctypes CFUNCTYPE callbacks
- threading targets (with threading.settrace())

This contradicts the original assumption. The pygame issue may be specific to:
- SDL's particular callback mechanism
- Threading context not propagating settrace
- Older Python version behavior

Evidence: `scratchpad/test_settrace_comprehensive.py`

### 3. Performance Comparison

Benchmark: 17.7M function calls (recursive fibonacci)

| Backend                    | Time   | Overhead | vs settrace |
|---------------------------|--------|----------|-------------|
| Baseline (no tracing)     | 0.853s | 1.0x     | -           |
| sys.settrace (call only)  | 7.409s | 8.7x     | 1.0x        |
| sys.monitoring (PY_START) | 2.442s | 2.9x     | 3.0x faster |
| sys.monitoring (both)     | 4.095s | 4.8x     | 1.8x faster |

**Result**: sys.monitoring is **3x faster** for call-only tracing.

Evidence: `scratchpad/benchmark_overhead.py`

### 4. API Mapping for bottrace Features

| bottrace feature  | settrace event | sys.monitoring event | Notes                          |
|-------------------|----------------|----------------------|--------------------------------|
| --calls           | call           | PY_START             | Direct replacement             |
| --call-counts     | call           | PY_START             | Direct replacement             |
| --breakpoint      | line           | LINE                 | Equivalent behavior            |
| --on-exception    | exception      | RAISE / PY_UNWIND    | May need both for full coverage|
| --max-depth       | manual depth   | manual depth         | Same approach required         |

### 5. LINE Events for Breakpoints

Both APIs fire LINE events for C->Python calls identically. Breakpoint behavior
will be unchanged.

```
sorted() key callback LINE events:
- sys.monitoring: 6 events (2 lines × 3 calls)
- sys.settrace: 6 events (2 lines × 3 calls)
```

Evidence: `scratchpad/test_line_events.py`

### 6. Prototype Implementation

A working `MonitoringCallTracer` prototype demonstrates feasibility:
- Same interface as `CallTracer`
- Uses PY_START/PY_RETURN instead of settrace call/return
- Properly handles include/exclude prefixes
- Supports max_depth, count_calls, no_comprehensions

Evidence: `scratchpad/monitoring_tracer_prototype.py`

## Recommendation: GO

### Implementation Plan

1. **Add MonitoringTracer** (`src/bottrace/tracer.py`)
   - Mirror CallTracer interface
   - Use sys.monitoring PY_START/PY_RETURN
   - Add tool ID management

2. **Add MonitoringBreakpointTracer** (`src/bottrace/tracer.py`)
   - Mirror BreakpointTracer interface
   - Use sys.monitoring LINE event
   - Consider set_local_events() for targeted breakpoints

3. **Backend Selection** (`src/bottrace/runner.py`)
   - Auto-detect Python version: >=3.12 uses monitoring, <3.12 uses settrace
   - Optional `--backend` flag for explicit selection
   - Default to monitoring when available

4. **Testing**
   - Add Python 3.12+ specific tests
   - Verify feature parity across backends
   - Performance regression tests

### Caveats

1. **Tool ID Limit**: Only 6 concurrent tools (IDs 0-5). Use ID 2-5 to avoid
   conflicts with debuggers (0), coverage (1).

2. **Per-interpreter Events**: sys.monitoring events are per-interpreter, not
   per-thread. May need threading.settrace() for thread-local behavior.

3. **Code Object Caching**: Changing events may trigger de-optimization.
   Prefer setting events once at startup.

4. **Python <3.12**: Must maintain settrace backend for older Python.

## Files Changed

- This research document: `docs/research/sys-monitoring-pep669.md`

## References

- [PEP 669](https://peps.python.org/pep-0669/) - Low Impact Monitoring for CPython
- [Python docs: sys.monitoring](https://docs.python.org/3.12/library/sys.monitoring.html)
- Task 79: Documents --call-counts limitation with C callers (workaround: use breakpoints)
- Canon C006: architecture.core-tech = sys.settrace() (may need update)

## Test Scripts (in scratchpad)

All test scripts are preserved in the session scratchpad:
- `test_settrace_c_caller.py` - settrace behavior with C callers
- `test_monitoring_c_caller.py` - sys.monitoring PY_START/PY_RETURN tests
- `test_monitoring_call_vs_pystart.py` - CALL vs PY_START event comparison
- `test_ctypes_callback.py` - ctypes callback tracing
- `test_settrace_comprehensive.py` - comprehensive settrace validation
- `test_line_events.py` - LINE event comparison for breakpoints
- `benchmark_overhead.py` - performance benchmark
- `monitoring_tracer_prototype.py` - working prototype
