# bottrace Specification

> A Unix-composable, headless CLI debugging controller for Python

**Version:** 0.1 (v0)
**Status:** Draft

---

## 1. Overview

bottrace is a command-line tool that controls and automates Python debugging/tracing techniques so both humans and LLM agents can understand runtime behavior without IDEs or interactive debuggers.

### 1.1 Problem Statement

Modern Python codebases have outgrown static analysis. As systems become more dynamic, asynchronous, and layered, reasoning about execution by reading source code becomes impractical.

**Human developers** naturally switch to runtime debugging:
- Set breakpoints
- Inspect call stacks
- Observe runtime state
- Trace execution paths

**LLM agents** remain confined to static techniques:
- Grepping for symbols
- Reading source files
- Inferring call graphs heuristically

This leads to:
- Loss of execution context
- Hallucinated call paths
- Incorrect mental models of control flow

bottrace is especially useful for locating **where side effects occur** (state mutation, I/O, persistence), not just where functions are named or routed.

### 1.2 Solution

Provide a purpose-built CLI tool that:
- Encodes debugging expertise so agents don't need to "learn" debugging
- Emits structured, machine-parseable output
- Works headlessly in any environment (SSH, CI, containers)

---

## 2. Design Philosophy

### 2.1 Core Principles

| Principle | Description |
|-----------|-------------|
| **CLI-first** | No UI, no editor integration. Works over SSH, CI, containers. |
| **Unix composability** | Output is pipeable via `\|`, `grep`, `jq`, etc. |
| **Intent-based commands** | Each command does one coherent job. |
| **Controller, not debugger** | Wraps existing Python primitives, doesn't replace debuggers. |
| **Agent-friendly** | Deterministic output, explicit flags, no hidden state. |
| **Execution is authoritative** | Runtime traces are truth. Symbol names and structural similarity are secondary to observed call paths. |

### 2.2 Non-Goals

- IDE/editor integration
- Graphical or TUI interfaces
- Replacing full-featured debuggers or profilers
- Plugin or extension systems (in v0)
- Attaching to running processes (future)
- Static code analysis (AST scanning, import graphs, static call graphs)

### 2.3 Progressive Narrowing Workflow

bottrace is designed to be **run iteratively**, with narrowing between runs:

1. **Broad trace** - Run with project-only filtering to see the full picture
2. **Identify modules** - Note which modules/functions are relevant
3. **Narrow filters** - Rerun with tighter `--include/--exclude`
4. **Repeat** - Continue until execution surface is minimal

This iterative approach prevents agents from:
- Running one giant trace and drowning in output
- Parsing once and falling back to static reasoning
- Missing the progressive refinement that experts naturally do

---

## 3. Architecture

```
bottrace
 ├── runner
 │    └── executes target Python program
 ├── tracer
 │    └── sys.settrace-based instrumentation
 ├── inspector
 │    └── stack / locals / globals / exceptions
 ├── formatter
 │    └── text / JSON / line-oriented output
 └── controller
      └── maps CLI flags → debugging strategies
```

### 3.1 Core Technologies

| Component | Python API |
|-----------|------------|
| Execution tracing | `sys.settrace()` |
| State inspection | `inspect` module, frame objects |
| Stack dumps | `faulthandler` |
| Exception handling | `sys.excepthook` |

---

## 4. Target Users

1. **Human developers** working on Linux who want CLI debugging without an IDE
2. **LLM agents** (Claude, Codex, etc.) that can call shell tools and reason on output

---

## 5. Command Interface

### 5.1 Primary Command

```
bottrace run <script.py> [script_args...] [options]
```

### 5.2 Options

#### Tracing Options

| Flag | Description |
|------|-------------|
| `--calls` | Enable call/return tracing |
| `--call-counts` | Include aggregated call frequency per function (Note: Misses C → Python calls) |
| `--trace` | Enable line-level tracing (verbose) *(Planned — not yet implemented)* |
| `--max-depth N` | Limit trace depth to N levels |

#### Filtering Options

| Flag | Description |
|------|-------------|
| `--include PREFIX` | Only trace files matching prefix |
| `--exclude PREFIX` | Exclude files matching prefix |
| `--include-stdlib` | Include standard library in traces *(Planned — not yet implemented)* |
| `--include-all` | Trace everything (no filtering) *(Planned — not yet implemented)* |

#### Exception Options

| Flag | Description |
|------|-------------|
| `--on-exception snapshot` | Dump stack on uncaught exception |
| `--locals` | Include locals in exception snapshots (boolean flag) |

#### Bounding Options

| Flag | Description |
|------|-------------|
| `--timeout N` | Kill execution after N seconds |
| `--max-events N` | Stop tracing after N events |

#### Output Options

| Flag | Description |
|------|-------------|
| `--json` | Output as JSON *(Planned — not yet implemented)* |
| `--ndjson` | Output as newline-delimited JSON *(Planned — not yet implemented)* |

---

## 6. Output Format

### 6.1 Default (Line-Oriented Text)

Human-readable, one event per line:

```
CALL main app.py:10
CALL load_config app.py:5
RETURN load_config
CALL process app.py:15
RETURN process
RETURN main
```

### 6.2 Exception Output

```
EXCEPTION: KeyError: 'user_id'
STACK:
  main() app.py:42
  process_request() app.py:28
  get_user() app.py:15
```

### 6.3 With Locals

```
EXCEPTION: KeyError: 'user_id'
STACK:
  get_user() app.py:15
    request = {'path': '/api/user', 'headers': {...}}
    db = <Database connected=True>
```

### 6.4 Timeout Output

```
TIMEOUT after 5s - dumping stacks:
Thread MainThread:
  infinite_loop() slow.py:7
  main() slow.py:2
```

### 6.5 Call Counts Output

When `--call-counts` is used, a summary is appended:

```
CALL_COUNTS:
  validate_item    items/validator.py:12   10000
  process_batch    batch/runner.py:45      1
  log_event        util/logger.py:8        10000
```

### 6.6 Output Design Intent

Structured output modes (`--json`, `--ndjson`, future CSV) are intended to support **downstream analysis** (e.g., pandas, invariant checks), not just logging or inspection. The goal is verification workflows, not verbose debugging logs.

---

## 7. Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Success (target exited 0) |
| 1-124 | Target's exit code (passed through) |
| 124 | Timeout (matching Unix `timeout` command) |
| 125 | bottrace internal error (target didn't run) *(not yet implemented)* |
| 126 | Target script not executable *(not yet implemented)* |
| 127 | Target script not found *(not yet implemented)* |

> **Note:** Codes 125-127 follow git/xargs conventions for tool-level errors vs target errors. These are currently not distinguished from the target's exit code.

---

## 8. Constraints

### 8.1 Environment

- Must run on Ubuntu Linux
- Must run under Python 3.10+
- Must not require privileged access
- Must degrade gracefully under high tracing overhead

### 8.2 Security

- **Locals dumping can leak secrets**
- `--show-locals` must emit a warning
- Consider this opt-in, not default behavior

### 8.3 Performance

- Filter early (inside trace function) to minimize overhead
- Apply hard caps: max events, max runtime, max depth
- Stream output (don't buffer huge traces)

### 8.4 C-Extension Boundary Limitations

`bottrace` relies on `sys.settrace()`, which has a fundamental limitation regarding C-extensions:
- **Python → Python** calls trigger `CALL` events (tracked by `--calls` and `--call-counts`).
- **C → Python** calls (e.g., a `pygame` main loop calling a Python `render()` function, or `numpy` calling a Python callback) **do not** trigger `CALL` events.
- **LINE** events **do** fire correctly even when the function was called from C.

**Impact:** `--call-counts` and `--calls` will miss entries for Python functions called directly by C-extensions.

**Workaround:** Use `--breakpoint file:line` on the first line of the target Python function. Since `LINE` events still fire, `bottrace` can capture snapshots (and thus count occurrences) even when `CALL` events are missing.

---

## 9. v0 Scope

### 9.1 Included

- [x] CLI skeleton with `run` subcommand
- [x] Call/return tracing via `sys.settrace()`
- [x] **Call counts** - aggregate frequency per function (`--call-counts`)
- [x] Depth limiting (`--max-depth`)
- [x] Path-based filtering (`--include`, `--exclude`)
- [x] Exception snapshots (`--on-exception snapshot`)
- [x] Optional locals display (`--locals`)
- [x] Timeout handling (`--timeout`)
- [x] Event limiting (`--max-events`)
- [x] Smart defaults (exclude site-packages)

### 9.2 Excluded (Future)

- Line-level tracing with sampling
- JSON/NDJSON output modes
- Async task tracing
- Call graph export
- Pytest integration
- Attach to running process

---

## 10. Examples

### Basic Call Trace

```bash
bottrace run app.py --calls
```

### Depth-Limited Trace

```bash
bottrace run app.py --calls --max-depth 3
```

### Exception Debugging

```bash
bottrace run buggy.py --on-exception snapshot --locals
```

### Focused Trace (Exclude Dependencies)

```bash
bottrace run app.py --calls --exclude site-packages
```

### Bounded Execution

```bash
bottrace run slow.py --calls --timeout 10 --max-events 1000
```

### Pipe to grep

```bash
bottrace run app.py --calls | grep "process_request"
```

### Call Frequency Analysis

```bash
bottrace run app.py --calls --call-counts | tail -20
```

---

## 11. Validation Criteria

### 11.1 Human Workflow

A developer can run bottrace from terminal against a real repo and quickly see:
- What called what
- Where it failed
- A bounded trace without drowning

### 11.2 Agent Workflow

An LLM can be instructed to:
1. Run call trace
2. Narrow to specific module
3. Rerun with filters
4. Converge on root cause

Output must be stable enough to parse and reason about.

### 11.3 Practicality

- Works without IDE or UI automation
- Doesn't create huge files or overwhelm stdout by default
- Installable via `pip install -e .`

---

## 12. Implementation Phases

| Phase | Deliverable |
|-------|-------------|
| 0 | CLI skeleton, basic runner |
| 1 | Call tracing with depth/filtering |
| 2 | Exception snapshots with locals |
| 3 | Timeout and max-events bounds |
| 4 | Smart defaults, examples, tests |

---

## References

- [sys.settrace documentation](https://docs.python.org/3/library/sys.html#sys.settrace)
- [inspect module](https://docs.python.org/3/library/inspect.html)
- [faulthandler module](https://docs.python.org/3/library/faulthandler.html)
