"""Canonical comparator: step-by-step diff of two trace run records.

Canonicalisation = sorted keys + volatile fields stripped, so key order or
incidental metadata never counts as a behavioural diff. The isolation marker
checks every diff lands on an allowed field suffix (default: the SAVE10
discount/total fields), proving the seeded bug is the *only* divergence.
"""
VOLATILE = {"timestamp", "request_id", "trace_id", "duration_ms"}
ISOLATION_SUFFIXES = ("discount_cents", "total_cents")


def canonicalize(obj):
    if isinstance(obj, dict):
        return {k: canonicalize(v) for k, v in sorted(obj.items()) if k not in VOLATILE}
    if isinstance(obj, list):
        return [canonicalize(v) for v in obj]
    return obj


def _diff(a, b, path, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(set(a) | set(b)):
            _diff(a.get(key), b.get(key), f"{path}.{key}" if path else key, out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append({"path": path + ".length", "a": len(a), "b": len(b)})
        for i, (x, y) in enumerate(zip(a, b)):
            _diff(x, y, f"{path}[{i}]", out)
    elif a != b:
        out.append({"path": path, "a": a, "b": b})


def compare_runs(run_a, run_b, isolation_suffixes=ISOLATION_SUFFIXES):
    diffs = []
    steps_a, steps_b = run_a["steps"], run_b["steps"]
    if len(steps_a) != len(steps_b):
        diffs.append({"step": None, "step_name": None, "path": "steps.length",
                      "a": len(steps_a), "b": len(steps_b)})
    for sa, sb in zip(steps_a, steps_b):
        found = []
        _diff(canonicalize(sa["response"]), canonicalize(sb["response"]), "", found)
        diffs.extend({"step": sa["step"], "step_name": sa["name"], **d} for d in found)
    isolated = all(d["path"].endswith(isolation_suffixes) for d in diffs)
    return {
        "identical": not diffs,
        "diff_count": len(diffs),
        "first_divergence_step": diffs[0]["step"] if diffs else None,
        "first_divergence_name": diffs[0]["step_name"] if diffs else None,
        "seeded_diff_isolated": isolated,  # isolation marker
        "isolation_suffixes": list(isolation_suffixes),
        "diffs": diffs,
    }
