# virtax hand-in — exact form answers (submit Jan 1–2, 2027; deadline Jan 3, 04:29 IST)

Form: https://virtax.dev/hackathon/submit — open until Jan 2, 23:59 CET.
Re-hand-in allowed; last one counts. Do NOT submit before final check Jan 1–2.

| Field | Answer |
|---|---|
| Team name | Tofik Hashmi (as registered — verify exact registered spelling on the form before submitting) |
| Your email | tofikhashmi2222@gmail.com |
| Code | https://github.com/Eren-dotcom/forkdiff-virtax |
| Video | <YouTube URL once uploaded — see demo/forkdiff-demo.mp4> |
| Demo (optional) | https://github.com/Eren-dotcom/forkdiff-virtax/actions/runs/52114178568 |
| What you built | see below |

## What you built (paste verbatim)

ForkDiff turns a Virtax Point into a regression test. It warms a service,
captures a Point, forks branches from that exact live state, replays one
identical HTTP trace on each branch, and canonical-compares every response to
name the first step and field where behaviour diverges. In the measured run
(Actions run #10, Virtax 0.1.23 single-node cluster) the source cart machine
was warmed, Point pnt_6bd5789eef751c1685f4 was captured, and three branches
were forked from it — all three reported warmed=true, proving pre-snapshot
in-memory state survived the fork. The v1/v1 control produced 0 diffs; the
v1/v2 run caught a seeded SAVE10 double-discount at step apply_save10
(discount 450 vs 900 cents, total 4050 vs 3600), isolated to exactly the
seeded fields, with branch-isolation verified. Under the hood it uses Virtax
Points and copy-on-write machine forks so both versions start from identical
memory and disk state — something containers or fixtures cannot reproduce.
One GitHub Actions workflow reproduces the whole proof end to end. Honest
limit: public ingress ports were unreachable from the proof host itself
(hairpin), so branches were reached on guest eth0 directly.

## Pre-submit checklist (Jan 1–2)

- [ ] Repo README shows measured proof + video link added
- [ ] Video public, ≤3:00, plays logged-out
- [ ] Discord #virtax-hackathon joined (mandatory), repo boxd-sh/virtax starred (done Dec 27)
- [ ] Team name matches registration exactly
- [ ] Submit, screenshot confirmation, re-check last-hand-in counts
