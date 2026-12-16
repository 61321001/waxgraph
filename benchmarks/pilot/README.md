# 7-day single-writer pilot (not yet run)

Status: **prepared, awaiting one real writer.** No results are claimed. This is the next
test after the paired `check` audit; its purpose is to find out whether a real writer acts
on `analyse` prescriptions and whether the resulting notes are judged useful.

## Who / what

- One real writer, one existing or newly curated sub-vault of **50–150 notes**.
- The writer owns the notes. Nothing is generated or edited by an evaluator during the week.
- Keep a copy of the vault before D1 so the week can be inspected afterwards.
- Record the start time when the writer begins installing; stop the clock at the first
  prescription they could actually act on (target ≤ 15 minutes).

## Protocol (pre-registered before D1)

1. **D1 — baseline.** Freeze a baseline with the released CLI:
   `waxgraph analyse <vault> --save`
   (previous baseline, if any, is overwritten; note this in the log).
   The writer reads the D1 checkup and top 5 prescriptions once; they do not write yet.
2. **D1–D5 — daily loop.** Each day, spend at most 10–20 minutes on **at most one**
   top-5 prescription. The writer may choose "no action today". After the session, fill one
   row of `daily_log_template.csv`: date, prescription id(s) offered, chosen id, whether
   they acted (`yes`/`no`), minutes, the note path(s) written/edited, and the reason if not.
   Reasons are free text and should be recorded even when they are "not useful", "too vague",
   "no time", or "already knew this".
3. **D7 — check + blind usefulness review.** Run `waxgraph check <vault>` and archive its
   output (it is a structural signal, not the success criterion). Independently, a reader
   who did not watch the week rates each note written because of a prescription:
   `useful to keep` / `not useful` / `cannot judge`. Where possible use a second rater and
   record disagreement. Do not let the writer's self-rating be the only blind judgement.
4. Store the filled log, baseline pointer, D7 output and ratings with the pilot record.

The daily template also has fields for "was the prescription worth opening?" and exact
prescription IDs so each action (or non-action) can be traced back to a chosen suggestion.

## Success thresholds (hypotheses, fixed before seeing data)

| Outcome | Threshold |
|---|---|
| Writer took action on at least 3 of 5 days | yes |
| Of the notes written in response, at least 2 of 3 are rated useful to keep | yes |
| Install → first prescription they could act on | ≤ 15 minutes |
| `check` direction vs blind usefulness | recorded and compared; **not** a success gate |
| Structural signal accepted after a prescription | recorded only; never used as proof of usefulness |

If most prescriptions are not acted on, change the prescription or stop — do not add
features. If the writer only uses `scan`/map/`search`, drop `analyse`/`check`. The paired
audit (`../README.md`) is not a substitute for this pilot: it uses synthetic edits on the
demo vault with no human usefulness rating.

## Files

- `daily_log_template.csv` — copy to `daily_log.csv` inside the private pilot record.
- `../check_audit.py` — the earlier synthetic false-accept audit (demo vault only).

The pilot needs no new code and no LLM keys. It has not been started as of the 0.2.0-beta
release; one real writer's seven days are required before any success claim is made.
