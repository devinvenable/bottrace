# bottrace Use Cases

> Agent workflow patterns for runtime debugging

---

## Preamble Principles

These principles guide how agents should approach debugging tasks:

1. **Prefer runtime evidence over static inference** - Execution traces are authoritative; grep results are supplementary.

2. **Use bottrace first** - Map execution paths before grepping for symbols.

3. **Keep output bounded** - Always use depth/event/time caps to avoid drowning in output.

4. **Extend existing observability** - Do not invent new logging systems. Use what's already there.

5. **Prefer structured output for verification** - CSV and analyzable formats over verbose logs.

6. **Cite evidence** - Any conclusion must reference: bottrace output, logs, or structured analysis.

---

## Use Case 1: Runtime Feature Map

**Problem:** LLM isn't finding all code related to a feature (grep misses dynamic paths).

**Goal:** Identify all code paths actually executed during feature X.

### Agent Instructions

1. Determine the exact command that reproduces feature X headlessly
2. Run it under bottrace call-only tracing, restricted to project code
3. Output:
   - Primary call chain(s) from entrypoint → feature completion
   - Unique project files hit
   - Top 10 functions by call count (project-only)
4. Only after tracing, optionally grep within the traced files for feature keywords

### Evidence Required

- bottrace call trace summary
- List of files touched

### Example

```bash
# Step 1: Trace the feature
bottrace run manage.py migrate --calls --exclude site-packages > trace.txt

# Step 2: Extract unique files
grep "^CALL" trace.txt | awk '{print $3}' | cut -d: -f1 | sort -u

# Step 3: Get call counts
bottrace run manage.py migrate --calls --call-counts --exclude site-packages
```

---

## Use Case 2: Disambiguate Same-Named Symbols

**Problem:** Multiple modules define `FooHandler` - LLM doesn't know which one runs.

**Goal:** Prove which implementation is actually called at runtime.

### Agent Instructions

1. List ambiguous symbol candidates (same name across modules)
2. Run feature workflow under bottrace call trace (project-only)
3. Report:
   - Which specific `file:line` implementation actually executed
   - Which similarly named candidates did NOT execute
   - Minimal call path demonstrating the executed one

### Evidence Required

- bottrace lines showing `file:line` for the executed symbol

### Example

```bash
# Find candidates statically
grep -r "class FooHandler" --include="*.py"

# Prove which one executes
bottrace run app.py handle_foo --calls | grep FooHandler
# Output: CALL FooHandler handlers/v2/foo.py:42
```

---

## Use Case 3: Verify Decoupling

**Problem:** New class `NewThing` must not call into forbidden modules.

**Goal:** Confirm no forbidden dependencies at runtime.

### Agent Instructions

1. Collect the forbidden dependency list (modules/packages/classes)
2. Run a representative scenario that exercises `NewThing` under bottrace
3. Verify:
   - No calls into forbidden modules
   - No indirect coupling via registries/service locators
4. If any violation: output the shortest call path showing coupling

### Evidence Required

- bottrace call paths that include/exclude forbidden module prefixes

### Example

```bash
# NewThing must not touch legacy_db module
bottrace run test_new_thing.py --calls > trace.txt

# Check for violations
grep "legacy_db" trace.txt
# Empty output = pass
# Any output = violation, show call path
```

---

## Use Case 4: Verify Fixes Without Adding Logging

**Problem:** Agent keeps adding print statements to verify fixes.

**Goal:** Confirm fix works using existing observability + bottrace.

### Agent Instructions

1. Identify existing logging approach in repo (logger names, handlers, formats)
2. Run the scenario:
   - Collect existing logs
   - Use bottrace call-only trace focused on the suspected area
3. Define 2-5 concrete invariants/expectations
4. Conclude pass/fail based on those invariants

### Evidence Required

- Log excerpts + bottrace trace around the changed code

### Example

```bash
# Run with existing logging + bottrace
LOG_LEVEL=DEBUG bottrace run app.py process_order --calls \
  --include orders/ --max-depth 5 2>&1 | tee output.txt

# Verify invariant: process_payment called exactly once
grep "CALL process_payment" output.txt | wc -l
# Expected: 1
```

---

## Use Case 5: Model Verification (CSV + Analysis)

**Problem:** Physics/ML model correctness requires numerical verification.

**Goal:** Verify model via structured outputs that can be analyzed.

### Agent Instructions

1. Identify correctness signals/invariants:
   - Bounds
   - Drift limits
   - Conservation laws
   - Monotonicity
   - Tolerances
2. Prefer existing structured output. If none exists:
   - Add minimal CSV emission using existing project conventions
3. Run headless to generate CSV
4. Analyze with pandas:
   - Summaries
   - Max error/drift
   - Invariant violations with row indices
5. Output short verdict + failure location (if any)

### Evidence Required

- CSV file path + pandas-derived metrics

### Example

```python
import pandas as pd

df = pd.read_csv("simulation_output.csv")

# Check energy conservation (should be < 0.01% drift)
energy_drift = (df['total_energy'].max() - df['total_energy'].min()) / df['total_energy'].mean()
assert energy_drift < 0.0001, f"Energy drift {energy_drift:.4%} exceeds tolerance"

# Find first violation
violations = df[df['velocity'] < 0]
if len(violations):
    print(f"Negative velocity at rows: {violations.index.tolist()[:5]}")
```

---

## Use Case 6: Everyday Debugging Templates

### 6a: "Where is the wrong value introduced?"

**Goal:** Find the first frame where variable X deviates from expected.

```bash
# Set breakpoint at suspected location, watch the variable
bottrace run app.py \
  --breakpoint data_processing/transform.py:42 \
  --watch 'len(items)' \
  --watch 'current_value' \
  --verbose

# For structured analysis, output to JSON
bottrace run app.py \
  --breakpoint data_processing/transform.py:42 \
  --watch 'current_value' \
  --snapshots 10 \
  --json-out trace.json

# Then analyze
jq '.snapshots[] | {bp: .breakpoint, value: .watches[0].value}' trace.json
```

**Output needed:**
- Call path to deviation point
- `file:line` where value changed
- Local values at that frame (captured in snapshot)

---

### 6b: "Why is this called 10,000 times?"

**Goal:** Identify the loop or recursion causing excessive calls.

```bash
# Get call counts
bottrace run app.py --calls --call-counts --max-events 50000

# Output shows:
# CALL_COUNTS:
#   validate_item  items/validator.py:12  called 10000x
#   process_batch  batch/runner.py:45     called 1x
```

**Output needed:**
- Top caller chain causing repetition
- Loop origin (`file:line`)

---

### 6c: "Show me the end-to-end call stack for command Y"

**Goal:** Understand the full flow from entry to side effect.

```bash
# Depth-capped overview
bottrace run cli.py deploy --calls --max-depth 4

# Output:
# CALL main cli.py:10
#   CALL parse_args cli.py:15
#   CALL deploy commands/deploy.py:8
#     CALL connect_server deploy.py:20
#     CALL push_artifacts deploy.py:35
#     CALL verify_deployment deploy.py:50
```

**Output needed:**
- boot → dispatch → business logic → side effect chain

---

### 6d: "Why are my calls missing from --call-counts?" (C-Extension Boundary)

**Goal:** Count calls to a Python function that is triggered by a C-extension (e.g., `pygame` main loop, `numpy` callbacks, `grpc` handlers).

**Problem:** `sys.settrace()` does not fire `CALL` events when a C-extension calls into Python. `--calls` and `--call-counts` will show 0 calls even if the function is executing.

**Workaround:** Set a breakpoint on the first line of the Python function. `LINE` events *do* fire correctly regardless of whether the caller is Python or C. Use `--breakpoint` and count the snapshots.

```bash
# Example: Count how many times a game engine calls your render function
bottrace run game.py \
  --breakpoint engine/renderer.py:42 \
  --snapshots 1000 \
  --verbose
```

---

## Summary: What bottrace Must Support

| Use Case | Required Features |
|----------|-------------------|
| 1. Feature map | Call trace, file list, **call counts** |
| 2. Symbol disambiguation | Call trace with `file:line` |
| 3. Decoupling verification | Path filtering (`--include/--exclude`) |
| 4. Fix verification | Call trace + bounded output |
| 5. Model verification | Structured output (CSV future), analysis workflow |
| 6a. Value deviation | **Breakpoint snapshots** (`--breakpoint`, `--watch`, `--verbose`) |
| 6b. Excessive calls | **Call counts**, caller chain |
| 6c. End-to-end flow | Depth-limited trace |
