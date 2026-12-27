# ForkDiff

**Same trace, two forks, one diff.** ForkDiff replays one fixed HTTP trace
against two versions of a service forked from the same Virtax Point, then
canonical-compares every response to localise the first behavioural
divergence. Built for the Virtax hackathon; zero dependencies, Python 3.12
stdlib only.

> **Honest status: Virtax has NOT been run for this project yet.**
> Everything proven so far is local mode (fresh local processes), labelled
> `NOT VIRTAX PROOF` in every output. The build machine has no `/dev/kvm`
> (see host gate below), so no Point was captured, no fork was made, and no
> Point ID exists. Nothing in this repo invents one.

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
python3 -m unittest discover -s tests -v   # 11 tests
python3 -m forkdiff local-run --out out    # v1 vs v2, writes out/{v1,v2,diff}.json
python3 -m forkdiff compare out/v1.json out/v2.json
python3 -m forkdiff host-check
python3 -m forkdiff virtax-plan            # dry-run plan, executes nothing
```

Verified local result (2026-12-27): **11/11 tests pass**; v1-vs-v1 diff = 0;
v1-vs-v2 = 6 diffs, first divergence at step 3 (`apply_save10`),
`seeded_diff_isolated: true`, every diff on `discount_cents`/`total_cents`
(450→900, 4050→3600 across coupon/view/checkout steps).

## How it works

| Piece | File | Job |
|---|---|---|
| Cart service v1/v2 | `forkdiff/cart.py` | Pure `handle()` logic + stdlib HTTP server; `CART_VERSION=v1\|v2` |
| Trace runner | `forkdiff/trace.py` | Replay a JSON trace against any base URL, record status+body per step |
| Canonical comparator | `forkdiff/compare.py` | Sorted keys, volatile fields stripped, per-step diff paths, first divergence, isolation marker |
| Controller CLI | `forkdiff/controller.py` | `host-check`, `local-run`, `compare`, `virtax-plan`, `virtax-run` |
| Virtax adapter | `forkdiff/virtax_adapter.py` | Adapter interface + dry-run + gated HTTP skeleton, env-configured |

## Virtax host gate (required before any real fork)

| Requirement | Why | This build machine (2026-12-27) |
|---|---|---|
| Linux kernel **6.17+** | Virtax host requirement | `7.0.0-58-generic` ✅ |
| **`/dev/kvm`** present, read/write | Hardware virtualisation for forking | **absent ❌** |

`python3 -m forkdiff host-check` exits non-zero until both pass, and
`virtax-run` refuses to proceed while the gate fails. A bare-metal or
nested-virtualisation host with KVM is required for the real run.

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

Proof checklist for the real run: host-check PASS output, Point ID as issued
by Virtax, fork IDs for both branches, raw trace records from each branch,
comparator diff, and timestamps — captured from the host, not reconstructed.

## Limitations

- Local mode proves trace/comparator/controller logic only; it says nothing
  about Virtax fork fidelity or performance.
- Comparator strips a fixed volatile-field list (`timestamp`, `request_id`,
  `trace_id`, `duration_ms`); extend it per service under test.
- Cart service is a demo workload, not a production store.
