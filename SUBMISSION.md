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

## Verified proof (real Virtax run, 2026-12-27)

GitHub Actions run #10: https://github.com/Eren-dotcom/forkdiff-virtax/actions/runs/52114178568
(ubuntu-26.04, kernel 7.0.0-1024-azure, `/dev/kvm` rw, Virtax 0.1.23
single-node cluster, commit `ebbf4a7`, 1m50s)

- Source machine `mch_901a7599a2840de41010`, cart v1 warmed
  (marker `forkdiff-warm-2026`).
- Point captured: `pnt_6bd5789eef751c1685f4`.
- Three branches forked from that Point — v1a `mch_b3c179b30c0c7ad3f9f9`,
  v1b `mch_3033735186e708f6f14b`, v2 `mch_128db070c3f989476ffd` — every
  branch reported `warmed=true`: pre-snapshot in-memory state survived
  the fork.
- Control v1/v1: **0 diffs**. Regression v1/v2: **6 diffs**, first
  divergence step 3 `apply_save10`, `seeded_diff_isolated=true`,
  discount 450¢ vs 900¢, total 4050¢ vs 3600¢.
- Branch isolation: marker written only in v1a absent in v1b.
- Final line: `FORKDIFF VIRTAX PROOF PASS`; artifacts uploaded with run.

Local mode (same harness, fresh processes, labelled `NOT VIRTAX PROOF`):

- 12/12 unit tests pass (`python3 -m unittest discover -s tests`).
- v1 vs v1: **0 diffs** — the harness itself introduces no noise.
- v1 vs v2: **6 diffs**, first divergence step 3 (`apply_save10`),
  `seeded_diff_isolated: true`; totals 4050¢ (v1) vs 3600¢ (v2).
- Determinism: repeated runs produce identical records.

## Honest status — what is NOT claimed

Virtax **has** been run for real (proof above), on a GitHub Actions
ubuntu-26.04 runner acting as the single-node host — not on a dedicated
server, and not a performance benchmark. Public ingress ports were
allocated and logged but unreachable from the host itself (hairpin);
branches were reached on guest eth0 directly, with `vx machine exec`
health evidence. External ingress reachability is not claimed. The seeded
bug proves detection of that regression class, not arbitrary production
bugs. Local/dry-run output remains labelled `NOT VIRTAX PROOF`.

## Demo script (under 3 minutes)

1. Problem: eyeballing logs after a bad deploy.
2. Real run: cluster up, warmed source machine, Point
   `pnt_6bd5789eef751c1685f4` captured.
3. Three forks, all `warmed=true`; identical 6-step trace replayed.
4. Gates: v1/v1 = 0 diffs (control), v1/v2 = 6 diffs, first divergence
   `apply_save10`, 4050¢ vs 3600¢, isolation marker true.
5. Honest label: ingress hairpin, guest-eth0 path; repo + one workflow
   reproduces it.

## Next

More traces (auth, payments); volatile-field profiles per service; CI gate
that fails a deploy when a fork-diff shows an unapproved divergence;
external-ingress proof on a dedicated host.
