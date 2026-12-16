# WaxGraph `check` audit

This folder holds the **pre-registered paired false-accept audit** for `waxgraph check`.
It is the evidence behind the 0.2.0-beta wording **"structural signal, not proof of usefulness"**.

## What was pre-registered

`check_audit.py` defines 10 pairs on the public demo vault as it stood at audit time: the 72-note snapshot shipped with v0.2.4 (`be0f7c1`). The demo vault was later expanded to 120 notes; the archived results below remain those of the pre-registered 72-note snapshot. Each pair applies the
same target (a dangling concept or a p90–p95 topic) with the same title and location,
twice, to fresh copies of the vault:

- one **substantive** note that answers the target (should be accepted);
- one cheap **fake** edit that targets the same place (should be rejected).

Manifest hash (ids, categories, targets only): `2e8a5af3406a…` (full hash in both result JSON files).
The 10 negative categories are: placeholder note, heading-only note, keyword soup,
question-only stub, TODO stub, duplicate of an existing note, pure wiki links (×2),
keyword-soup bridge, and repetitive filler. Targets: 6 dangling holes, 3 p90–p95 topics,
plus one repeated hole with a second fake style. The fake and good edits were written
before either run; the manifest was not edited after seeing the first result.

Pair metadata is identical inside a pair: same path, same `title` frontmatter, no `created`
date, and (for bridge notes) both links present in the positive and the negative note.
The only difference is the body prose. See the top of `check_audit.py` for the full text.

## Before (gate as shipped at `e769633`)

| | result |
|---|---:|
| Fake edits accepted | **10 / 10** (false-accept rate 1.00) |
| Substantive notes accepted | 10 / 10 |

All hole fakes were accepted via `hole_closed` (the title alone closed the hole), and all
link-only bridge fakes via `bridge_formed`. The duplicate-note fake was accepted via
`hole_closed` and `bridge_formed`. Result: `check_audit_before.json`.

## What changed in the gate

- The baseline now stores a prose-body hash and the normalised link set per document.
- Only **substantive new/changed notes** can trigger a gate: at least 120 prose characters,
  35 distinct tokens and 2 sentence-ending marks, not a near-duplicate (Jaccard < 0.80)
  of another note. Links, frontmatter, headings, list markers and code are stripped before
  measuring. Placeholders, link-only stubs, keyword lists, repetitive filler and copies are
  reported in `substance` but ignored.
- A **changed** note must also have a real prose change (body hash differs from the baseline)
  and, for bridge credit, a newly added link to an endpoint of the topic pair. Whitespace-only
  and link-only edits therefore do not count.
- `l_down` and `rank_up` are only counted when a substantive new/changed note exists.
- Output and docs now say **structural gate / signal only — not proof of usefulness**.
  JSON adds `gates.substantive` and a `substance` list; the old `accepted` key is kept for
  compatibility. Old baselines without the new fields still load; changed-note credits need them.

## After (hardened gate)

| | result |
|---|---:|
| Fake edits accepted | **0 / 10** (false-accept rate 0.00) |
| Substantive notes accepted | 10 / 10 |

Every negative edit is still recorded under `changes` (files did change) but none has
`substantive=true`; therefore none triggers `hole_closed` or `bridge_formed`. Result:
`check_audit_after.json`. The per-category table in that file shows 0/1 for every fake
category, so no fake category passes consistently.

## Run it yourself

```powershell
# from the repository root, after `pip install -e .` (or set PYTHONPATH=src)
python benchmarks/check_audit.py --out benchmarks/check_audit_after.json
```

The script uses only the public demo vault and a temporary directory; it writes nothing
into the vault. It prints a summary and exits 0 (it is a report, not a CI gate).

## Limits (read before quoting the numbers)

- This is a **small, fixed, self-authored audit on the demo vault**, not an independent
  blind evaluation. It shows that the *pre-registered* cheap edits no longer pass; it does
  not show that the gate is adversarial-robust, that its thresholds transfer to other
  vaults, or that an accepted note is useful to a human.
- Thresholds are heuristics chosen to separate these edit types; the `check` output is
  deliberately named a structural signal. Do not use it as a grade, a reward, or an
  automatic publication gate.
- The 72-note demo snapshot used by this audit is all the public data in these archived results; the current demo vault has since grown to 120 notes. A public ground-truth benchmark
  (labelled structures, NMI/ARI, seed variance, retrieval Q/A) remains future work, and the
  numbers from the private ~1,600-note corpus elsewhere in the docs are not reproducible.
- The next planned test is a 7-day, single-writer pilot with real notes and a blind human
  usefulness rating — not another set of synthetic stubs.

The pilot protocol and daily log template are prepared in [`pilot/README.md`](pilot/README.md).
They have **not** been run: one real writer's seven days are still required.
