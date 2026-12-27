# ForkDiff — submission draft

**One-liner:** Fork one Virtax Point into v1 and v2, replay the identical
HTTP trace on both, and get the exact step and field where behaviour first
diverges.

## Problem

"Works on my snapshot" is not a regression test. When a deploy changes
behaviour, teams diff logs by eye and guess which change did it. If you can
fork the exact pre-deploy state, you can run the old and new code against
the identical workload and let a comparator name the first divergence.

## What was built

- **Deterministic guest-cart service, v1 + v2** (stdlib Python, zero deps).
  v2 carries a seeded bug: `SAVE10` discounts 20% instead of 10%.
  Fixed catalogue, integer cents, sequential IDs, no timestamps/randomness
  in responses — replay is byte-stable.
- **Trace runner** replaying a fixed 6-step guest-cart trace against any
  base URL and recording status + body per step.
- **Canonical comparator**: sorted keys, volatile fields stripped, per-step
  diff paths, first-divergence localisation, and an isolation marker proving
  every diff sits on the seeded fields (`discount_cents`/`total_cents`).
- **Controller CLI** (`host-check`, `local-run`, `compare`, `virtax-plan`,
  `virtax-run`) with a Virtax adapter interface configured purely by env
  (`VIRTAX_API_URL`, `VIRTAX_POINT_ID`, optional `VIRTAX_API_KEY`).

## Verified proof (local mode)

- 11/11 unit tests pass (`python3 -m unittest discover -s tests`).
- v1 vs v1: **0 diffs** — the harness itself introduces no noise.
- v1 vs v2: **6 diffs**, first divergence step 3 (`apply_save10`),
  `seeded_diff_isolated: true`; totals 4050¢ (v1) vs 3600¢ (v2).
- Determinism: repeated runs produce identical records.

## Honest status — what is NOT claimed

**Virtax has not been run yet.** The build machine passes the kernel gate
(7.0.0 ≥ 6.17) but has **no `/dev/kvm`**, so no Point was captured and no
fork exists. Local/dry-run output is labelled `NOT VIRTAX PROOF` everywhere,
the adapter invents no Point IDs, refuses missing env, and keeps its HTTP
endpoint mapping locked until verified against Virtax docs on a real host.
The remaining step is mechanical: run `host-check` on a KVM host, capture a
Point, fork it twice, replay, diff — the controller already enforces that
order.

## Demo script (90 seconds)

1. `python3 -m forkdiff host-check` — show the gate, honest FAIL here.
2. `python3 -m forkdiff local-run` — 6 diffs, first divergence named,
   isolation marker true; stress the `NOT VIRTAX PROOF` label.
3. `python3 -m forkdiff virtax-plan` — the exact fork/replay/diff plan that
   runs unchanged on a KVM host once a real Point ID is supplied.
4. Tests: v1/v1 zero-diff is the control experiment.

## Next

Real-host run with captured proof artifacts; more traces (auth, payments);
volatile-field profiles per service; CI gate that fails a deploy when a
fork-diff shows an unapproved divergence.
