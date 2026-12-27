# ForkDiff

**Same trace, two forks, one diff.** ForkDiff replays one fixed HTTP trace
against two versions of a service forked from the same Virtax Point, then
canonical-compares every response to localise the first behavioural
divergence. Built for the Virtax hackathon; zero dependencies, Python 3.12
stdlib only.

> **Proof status: REAL VIRTAX RUN — PASS (2026-12-27).**
> GitHub Actions run [#10](https://github.com/Eren-dotcom/forkdiff-virtax/actions/runs/52114178568)
> on ubuntu-26.04 (kernel 7.0.0-1024-azure, `/dev/kvm` read/write) brought up a
> Virtax 0.1.23 single-node cluster, captured a Point from a warmed cart
> machine, forked three branches from it, replayed the identical trace on
> each, and passed every diff gate. Full measured IDs below. Local mode
> remains labelled `NOT VIRTAX PROOF`; the Actions run is the proof.

## The demo scenario

A deterministic guest-cart service in two versions:

- **v1 (correct):** `SAVE10` = 10% off subtotal.
- **v2 (seeded bug):** `SAVE10` computed at 20% — double-applied. The bug
  touches only `discount_cents` / `total_cents`; that restriction is the
  **isolation marker** the comparator verifies.

Trace (`traces/guest_cart_save10.json`): create guest → add 2× widget →
add 1× gadget → apply SAVE10 → view cart → checkout.
Subtotal 4500¢; v1 total **4050¢**, v2 total **3600¢**.

Determinism rules that make diffing meaningful: fixed catalogue, integer
cents, sequential IDs (`guest-0001`, `order-0001`), sorted items, and no
timestamps, random values, or version strings in traced responses.

## Quickstart (local mode — NOT Virtax proof)

```bash
python3 -m unittest discover -s tests -v   # 12 tests
python3 -m forkdiff local-run --out out    # v1 vs v2, writes out/{v1,v2,diff}.json
python3 -m forkdiff compare out/v1.json out/v2.json
python3 -m forkdiff host-check
python3 -m forkdiff virtax-plan            # dry-run plan, executes nothing
```

Verified local result (2026-12-27): **11/12 tests pass**; v1-vs-v1 diff = 0;
v1-vs-v2 = 6 diffs, first divergence at step 3 (`apply_save10`),
`seeded_diff_isolated: true`, every diff on `discount_cents`/`total_cents`
(450→900, 4050→3600 across coupon/view/checkout steps).


## Measured Virtax proof (2026-12-27, Actions run #10)

Run: https://github.com/Eren-dotcom/forkdiff-virtax/actions/runs/52114178568
(commit `ebbf4a7`, 1m50s, ubuntu-26.04, kernel `7.0.0-1024-azure`,
`/dev/kvm` `crw-rw-rw-`, Virtax 0.1.23 single-node cluster)

| Item | Measured value |
|---|---|
| Source machine | `mch_901a7599a2840de41010` (forkdiff-src, 10.64.0.2:8080, cart v1, warmed marker `forkdiff-warm-2026`) |
| Point captured | `pnt_6bd5789eef751c1685f4` (boot disk `dsk_b2b93a1dda64c2296bef`), ready |
| Branch v1a | `mch_b3c179b30c0c7ad3f9f9`, 10.64.0.3:8080, v1, `warmed=true`, 6 steps replayed |
| Branch v1b | `mch_3033735186e708f6f14b`, 10.64.0.4:8080, v1, `warmed=true`, 6 steps replayed |
| Branch v2 | `mch_128db070c3f989476ffd`, 10.64.0.5:8080, v2, `warmed=true`, 6 steps replayed |
| Control gate v1/v1 | **0 diffs** — identical responses from two forks of one Point |
| Regression gate v1/v2 | **6 diffs**, first divergence step 3 `apply_save10`, `seeded_diff_isolated=true`, suffixes `[discount_cents, total_cents]` |
| Seeded bug values | discount 450¢ vs 900¢, total 4050¢ vs 3600¢ (steps apply_save10/view_cart/checkout) |
| Branch isolation | marker file written only in v1a absent in v1b — isolation OK |
| Final log line | `FORKDIFF VIRTAX PROOF PASS` — label `REAL VIRTAX RUN (GitHub Actions single-node cluster)`; proof artifacts uploaded with the run |

`warmed=true` on every branch is the memory-fork evidence: the warm
in-memory marker set before Point capture survived into all three forks.

**Honest networking label:** public ingress ports were allocated and logged
for every machine (e.g. src `10.1.0.94:30637`) but were not reachable from
the host itself (hairpin; earlier runs failed on ingress curl). The reachable
path used was guest eth0 direct (`10.64.0.x:8080`), with
`vx machine exec` localhost `/healthz` evidence logged before probing.
The workflow (`.github/workflows/virtax-proof.yml` +
`scripts/virtax_proof.sh`) reproduces the whole run end to end.

## How it works

| Piece | File | Job |
|---|---|---|
| Cart service v1/v2 | `forkdiff/cart.py` | Pure `handle()` logic + stdlib HTTP server; `CART_VERSION=v1\|v2` |
| Trace runner | `forkdiff/trace.py` | Replay a JSON trace against any base URL, record status+body per step |
| Canonical comparator | `forkdiff/compare.py` | Sorted keys, volatile fields stripped, per-step diff paths, first divergence, isolation marker |
| Controller CLI | `forkdiff/controller.py` | `host-check`, `local-run`, `compare`, `virtax-plan`, `virtax-run` |
| Virtax adapter | `forkdiff/virtax_adapter.py` | Adapter interface + dry-run + gated HTTP skeleton, env-configured |

## Virtax host gate (local machine vs proof runner)

| Requirement | Why | This build machine (2026-12-27) |
|---|---|---|
| Linux kernel **6.17+** | Virtax host requirement | `7.0.0-58-generic` ✅ |
| **`/dev/kvm`** present, read/write | Hardware virtualisation for forking | **absent ❌** |

The local build machine still fails the KVM gate, so local output stays
`NOT VIRTAX PROOF`. The proof runner (GitHub Actions ubuntu-26.04) passes
both gates — kernel 7.0.0-1024-azure and `/dev/kvm` read/write — which is
where the measured run above executed. `host-check` exits non-zero until
both pass on whatever machine runs it.

## Real Virtax run (on a gated host)

```bash
export VIRTAX_API_URL=<Virtax API base URL on the host>
export VIRTAX_POINT_ID=<Point ID returned by Virtax at snapshot time>
export VIRTAX_API_KEY=<optional bearer key>   # never commit a real value
python3 -m forkdiff virtax-plan   # review the plan first
python3 -m forkdiff virtax-run    # host gate + env checked before anything runs
```

Rules baked into the adapter:

- **No fake Point IDs.** Missing env = refusal with the missing names listed.
- **No guessed endpoints.** The HTTP adapter stays locked until the endpoint
  mapping is verified against Virtax docs on the target host
  (`VIRTAX_ALLOW_UNVERIFIED_API=1` is the explicit, deliberate unlock).
- **Dry-run/local output is always labelled `NOT VIRTAX PROOF`.**

That checklist is satisfied by run #10 above: host gate PASS, Point ID as
issued by Virtax, three branch machine IDs, raw trace records per branch in
the uploaded artifacts, and the comparator diff — captured from the run,
not reconstructed.

## Limitations

- Local mode proves trace/comparator/controller logic only. The Actions
  proof shows fork fidelity for this workload (warmed state + identical
  v1/v1 responses); it is not a performance benchmark.
- Public ingress ports were not reachable from the proof host itself
  (hairpin); branches were reached on guest eth0 directly. External
  ingress reachability is not claimed.
- Comparator strips a fixed volatile-field list (`timestamp`, `request_id`,
  `trace_id`, `duration_ms`); extend it per service under test.
- Cart service is a demo workload, not a production store.
