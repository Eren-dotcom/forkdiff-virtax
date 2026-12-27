"""ForkDiff controller CLI.

  python -m forkdiff host-check
  python -m forkdiff local-run [--trace traces/guest_cart_save10.json] [--out out]
  python -m forkdiff compare out/v1.json out/v2.json
  python -m forkdiff virtax-plan     # dry-run, NOT VIRTAX PROOF
  python -m forkdiff virtax-run      # real fork; refuses without env + host gate
"""
import argparse
import json
import os
import platform
import sys
from pathlib import Path

from .compare import compare_runs
from .trace import load_trace, run_local, run_trace
from .virtax_adapter import NOT_PROOF, DryRunAdapter, HttpVirtaxAdapter, VirtaxConfig

DEFAULT_TRACE = Path(__file__).resolve().parent.parent / "traces" / "guest_cart_save10.json"


def kernel_ok(release):
    parts = release.split("-")[0].split(".")
    try:
        major, minor = int(parts[0]), int(parts[1])
    except (ValueError, IndexError):
        return False
    return (major, minor) >= (6, 17)


def host_check(release=None, kvm_path="/dev/kvm"):
    release = release or platform.release()
    kvm = os.path.exists(kvm_path)
    kvm_rw = kvm and os.access(kvm_path, os.R_OK | os.W_OK)
    return {
        "kernel": release,
        "kernel_6_17_plus": kernel_ok(release),
        "dev_kvm_present": kvm,
        "dev_kvm_read_write": kvm_rw,
        "host_gate_pass": kernel_ok(release) and kvm_rw,
    }


def local_run(trace_path, out_dir):
    trace = load_trace(trace_path)
    run_v1, run_v2 = run_local("v1", trace), run_local("v2", trace)
    diff = compare_runs(run_v1, run_v2)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, payload in (("v1.json", run_v1), ("v2.json", run_v2), ("diff.json", diff)):
        (out / name).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(f"LOCAL MODE — {NOT_PROOF}: same trace replayed on fresh local v1/v2 processes")
    print(json.dumps({k: diff[k] for k in
                      ("identical", "diff_count", "first_divergence_step",
                       "first_divergence_name", "seeded_diff_isolated")}, indent=2))
    for d in diff["diffs"]:
        print(f"  step {d['step']} ({d['step_name']}) {d['path']}: v1={d['a']} v2={d['b']}")
    print(f"wrote {out}/v1.json {out}/v2.json {out}/diff.json")
    return diff


def main(argv=None):
    p = argparse.ArgumentParser(prog="forkdiff")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("host-check")
    lr = sub.add_parser("local-run")
    lr.add_argument("--trace", default=str(DEFAULT_TRACE))
    lr.add_argument("--out", default="out")
    cp = sub.add_parser("compare")
    cp.add_argument("a"); cp.add_argument("b")
    vp = sub.add_parser("virtax-plan")
    vp.add_argument("--trace", default=str(DEFAULT_TRACE))
    sub.add_parser("virtax-run")
    rp = sub.add_parser("replay")
    rp.add_argument("base_url"); rp.add_argument("--trace", default=str(DEFAULT_TRACE))
    rp.add_argument("--out", required=True)
    args = p.parse_args(argv)

    if args.cmd == "host-check":
        result = host_check()
        print(json.dumps(result, indent=2))
        return 0 if result["host_gate_pass"] else 1
    if args.cmd == "local-run":
        local_run(args.trace, args.out)
        return 0
    if args.cmd == "compare":
        diff = compare_runs(json.loads(Path(args.a).read_text()),
                            json.loads(Path(args.b).read_text()))
        print(json.dumps(diff, indent=2, sort_keys=True))
        return 0 if diff["identical"] else 1
    if args.cmd == "replay":
        record = run_trace(args.base_url, load_trace(args.trace))
        Path(args.out).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
        print(f"replayed {len(record['steps'])} steps against {args.base_url} -> {args.out}")
        return 0
    if args.cmd == "virtax-plan":
        plan = DryRunAdapter(VirtaxConfig.from_env()).plan(load_trace(args.trace)["name"])
        print(json.dumps(plan, indent=2))
        return 0
    if args.cmd == "virtax-run":
        gate = host_check()
        if not gate["host_gate_pass"]:
            print(f"REFUSED: host gate FAIL {gate} — Virtax needs kernel 6.17+ and "
                  f"read/write /dev/kvm. No Virtax run claimed.", file=sys.stderr)
            return 2
        try:
            adapter = HttpVirtaxAdapter(VirtaxConfig.from_env())
        except RuntimeError as e:
            print(f"REFUSED: {e}", file=sys.stderr)
            return 2
        print(json.dumps(adapter.plan("guest_cart_save10"), indent=2))
        print("Adapter ready; fork execution pending verified endpoint mapping on host.")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
