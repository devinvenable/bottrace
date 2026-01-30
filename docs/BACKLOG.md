# Backlog

## Strict stdout/stderr separation for agent-friendly piping

**Priority:** Consider for v0.3+

**Problem:** Agents and Unix pipes work best when stdout is strictly data and stderr is commentary. Current implementation may mix concerns.

### Golden Rule

> STDOUT is data. STDERR is commentary.

### Proposed Behavior

**1. NDJSON/stdout mode (no --json-out):**
- STDOUT: NDJSON events only
- STDERR: progress, warnings, "writing to…", truncation notices, timing, summary

**2. JSON file mode (--json-out trace.json):**
- STDOUT: nothing (or stable one-line summary)
- STDERR: "wrote trace.json", counts, warnings

### Agent Discovery Patterns

**Pattern A (Unix-clean):** Emit nothing on stdout for file outputs
- Pros: never breaks pipes
- Cons: agent needs to know the path (fine if explicitly provided via flag)

**Pattern B (best for agents):** `--print-result` flag
```bash
bottrace run ... --json-out trace.json --print-result
# STDOUT: {"result_file":"trace.json","snapshots":3,"events":1204}
```
Deterministic discovery without compromising piping.

**Pattern C (shell-friendly):** `--print-path` flag
```bash
FILE=$(bottrace ... --json-out trace.json --print-path)
jq . "$FILE"
```

### Recommendation

1. Default: NDJSON mode → data to STDOUT, everything else to STDERR
2. Default: JSON file mode → write file, everything to STDERR, STDOUT empty
3. Add `--print-result` (JSON object) or `--print-path` (path only) for agent artifact discovery

### Flush Guarantees

- Always flush after writing each NDJSON line
- Never interleave progress messages on STDOUT
- For buffered JSON files, flush at snapshot boundaries

### Audit Checklist

- [ ] Review all `print()` calls - ensure correct stream
- [ ] Review `--verbose` output - should go to STDERR only
- [ ] Review NDJSON streaming - no progress on STDOUT
- [ ] Add `--print-result` or `--print-path` flag
- [ ] Document the stdout/stderr contract in README
