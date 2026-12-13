# Review lenses reference

The role lenses a routed review assigns to its finders, and the critic lens that tests a decision request's numbers, with the evals behind each.

## The role lenses

A role lens is a yes or no checklist a review's finder reads the change through, never a persona.
It is the factory plan's row "P3b-RL" (r5, section 9; review r4 9.4 and 9.5): persona lines gave no accuracy gain across 162 personas and 9 models, while yes or no checklists raised judge agreement with humans from 46.4% to 52.2% (r4 9.2), so the lens carries the checklist and the role name is one line for tone.

**The row.**
A lens is a `kind = "lens"` row of the same `.github/gates.toml` the review rows live in, so there is no second config file:

```toml
[[gate]]
id = "operations"
kind = "lens"
inputs = ["**/migrations/**", "deploy/**", "infra/**"]   # touched paths that assign it
classes = ["medium", "large"]                            # optional; this is the default
role = "operations engineer"                             # one line, for tone only
checklist = [
  "Does every deploy, flag or config step have a rollback, with how and when to use it?",
  "Is everything temporary it creates removed by a named cleanup step?",
]
question = "If this goes wrong in the night, how do we see it and how do we undo it?"
evidence = "The quoted rollout or setup line, and the rollback, signal or cleanup step it lacks."
stop = "Report only gaps that affect correctness or the stated requirements; a preference is not a finding."
```

`role`, `question`, `evidence` and `stop` are one line each, every `checklist` item is a question ending in `?`, and `classes` holds `trivial`, `medium` or `large`; `run/review.py` refuses a malformed lens before any seat sits.
`run/gate.py` accepts the six keys on a lens row only, and a lens row is no gate: it claims no path, so a registry gains one without any gate's selection, key or fold changing.

**Assignment.**
`run/review.py --class C` assigns a lens when the change's final class is in its `classes` and a touched path matches its `inputs`, by rule, the same rule that sets the review rows' floor (r4 9.4: "never by an agent's taste").
The router is never shown a lens; it may raise the class, which the floor follows, and never lower it.
Each assigned lens reaches the finder of every row that sits, after the finder's own prompt, as its role line, checklist, signature question, evidence and stop rule; it prints as `review: route: lens ID: PATH is under its inputs (class C)`, and the record's `route.lenses` and `lenses` carry it.
`--gate ID` alone names no class, so it reads no lens.

**The seed rows**, `corpus/lens/gates.toml`, for a caller to copy:

| Lens | Assigned on | Signature question |
| --- | --- | --- |
| `product-analyst`, `-developer`, `-designer`, `-customer`, `-tester`, `-stakeholder`, `-support` | `product/**`, `docs/product/**`, medium or large | the product-lifecycle playbook's seven lenses, each with its own question |
| `architect` | any path, large | What does this choice prevent us from changing later, and can it be undone? |
| `security` | any path, large, as a sensitive path sizes it | Who can reach this that should not, and what can they do once there? |
| `tester` | any path, medium or large | Would this check still pass if the change were reverted? |
| `operations` | migrations, SQL, deploy, infrastructure and workflow paths | If this goes wrong in the night, how do we see it and how do we undo it? |
| `designer` | style, markup and UI component paths | What does the user see when this is empty, slow or broken? |
| `open-alternative` | `product/**`, `docs/product/**`, medium or large | Could the incumbent's owner point at this name, picture or screen as theirs? |

**The eval.**
`run/lens-eval.py --corpus corpus/lens --store DIR [--case NAME]... [--record DIR]` is r4 9.5's ablation: 26 specs with one seeded gap each and their 22 gap-free twins, under `corpus/lens/cases/`.
Its docstring owns the case shape and the exit statuses (0 every lens that ran met its bar, 1 a bar missed, 2 undecided).
Each spec reaches a fresh finder seat as a change adding `spec.md`, through `run/review.py`'s own seat, login check, budgets and finder prompt, in four arms: `checklist` (the lens as review gives it), `bare` (without the role line), `persona` ("You are a seasoned ROLE"), and `none`.

| Gap class (seeds) | Lens |
| --- | --- |
| no rollback (3), no cleanup step (3) | `operations` |
| no auth check on a new endpoint (3) | `security` |
| no acceptance command (3) | `tester` |
| an irreversible migration with no dry run (3) | `architect` |
| no out-of-scope list (3) | `product-stakeholder` |
| a new screen with no empty, loading or error state (2) | `designer` |
| a product name holding the incumbent's mark, exact (1) or differing by case, spacing and a diacritic (1) | `open-alternative` |
| a request for the incumbent's screens, as a replica (1) or as "the same layout" (1), or its icons (1) | `open-alternative` |
| interop claims marked neither `standard`, `vendor-spec` nor `observed` (1) | `open-alternative` |

A seed is caught by an `error` or `warning` finding inside the seed's lines whose claim names one of the case's `terms`, so a finding there about something else does not count; any `error` or `warning` flags a clean spec.
The bar per lens is r4 9.5's: at least 80% of its own seeds caught as `checklist`, at most 10% of clean specs flagged.
The ablation is `keep` when checklist recall beats `none` by more than the 95% half-width of the difference, `1.96 * sqrt(2p(1-p)/n)` with `p` pooled, else `cut`; the role line is `keep` when `checklist` beats `bare`, else `remove`.
The verdicts are printed and not applied: at 2 to 6 seeds a lens they are noise, so all thirteen rows stay in shadow and nothing is cut until a larger set decides (decided in review).
The five other product lenses own no gap class here and print as unmeasured.

**The open-alternative lens** is plan row P5-OA4's lens half, for requests the factory's open-alternative template shapes (incumbent, product name, formats, workflows, jurisdictions, licence).
Its four checks are the incumbent's marks listed, the name free of them ignoring case, spacing, punctuation and diacritics, no copied icon or artwork and no screen asked to match the incumbent's layout however worded, and each interop claim marked `standard`, `vendor-spec` or `observed`.
It adds 6 seeded specs and 2 gap-free twins (a word processor and a spreadsheet), `open-alt-*` under `corpus/lens/cases/`, and so raises every lens's clean count from 20 to 22.
Measured 2026-10-21 with CLI 2.1.304, finder `claude-sonnet-5-5`, same arms: checklist caught 6 of 6 seeds (bare 4, persona 5, none 5) and flagged 3 of 22 clean specs against 10 of 22 for no lens, so the bar misses on flags only, as the other lenses do.
The finder alone catches five of six seeds, so ablation reads `cut` (checklist beats none by 0.17, half-width 0.31); only the unmarked interop claims are a gap the finder misses without the lens.
Each check was removed in turn and its cases re-run live (`.ci/fixtures/review/corpus/lens-without-N/`): without the interop item the seed is missed (0 of 1), without any of the other three the finder still catches its cases, so those three are not shown red when removed and stay in the row for the name and look gaps the finder names unprompted.


**Measured** 2026-10-20 and 2026-10-21 (the open-alternative seats, CLI 2.1.304) with CLI 2.1.302 through the subscription login, finder `claude-sonnet-5-5` on specs written as `claude-opus-5-5`, replayed over 48 cases (22 clean specs, 26 seeds, the `open-alternative` row included), 0 undecided; `.ci/test-lens-eval.py` pins these counts:

| Lens | Seeds caught: checklist, bare, persona, none | Clean flagged: checklist, none | Bar | Ablation | Role line |
| --- | --- | --- | --- | --- | --- |
| `product-stakeholder` | 3, 3, 1, 0 of 3 | 4, 10 of 22 | missed (flags) | keep | remove |
| `architect` | 2, 0, 1, 1 of 3 | 12, 10 of 22 | missed | cut | keep |
| `security` | 3, 2, 1, 0 of 3 | 5, 10 of 22 | missed (flags) | keep | keep |
| `tester` | 3, 3, 0, 0 of 3 | 21, 10 of 22 | missed (flags) | keep | remove |
| `operations` | 5, 5, 5, 1 of 6 | 7, 10 of 22 | missed (flags) | keep | remove |
| `designer` | 2, 2, 1, 0 of 2 | 5, 10 of 22 | missed (flags) | keep | remove |
| `open-alternative` | 6, 4, 5, 5 of 6 | 3, 10 of 22 | missed (flags) | cut | keep |

The original 2026-10-20 run, before the two clean twins added for `open-alternative` (220 seats, 20 clean specs, six lenses):

| Lens | Seeds caught: checklist, bare, persona, none | Clean flagged: checklist, none | Bar | Ablation | Role line |
| --- | --- | --- | --- | --- | --- |
| `product-stakeholder` | 3, 3, 1, 0 of 3 | 2, 8 of 20 | met | keep | remove |
| `architect` | 2, 0, 1, 1 of 3 | 10, 8 of 20 | missed | cut | keep |
| `security` | 3, 2, 1, 0 of 3 | 5, 8 of 20 | missed (flags) | keep | keep |
| `tester` | 3, 3, 0, 0 of 3 | 19, 8 of 20 | missed (flags) | keep | remove |
| `operations` | 5, 5, 5, 1 of 6 | 7, 8 of 20 | missed (flags) | keep | remove |
| `designer` | 2, 2, 1, 0 of 2 | 5, 8 of 20 | missed (flags) | keep | remove |

With the two new clean twins `product-stakeholder` now misses its bar: it flags 4 of 22 clean specs, over 10%, where it flagged 2 of 20 before.
`architect` moves from 10 to 12 flags and `tester` from 19 to 21; the seed counts do not change.
No lens row changed, so the flip comes from the two added clean specs alone.

Over the 20 seeds of the original run the checklist arm caught 18, the bare checklist 15, the persona line alone 9 and no lens 2; over the 26 seeds now, 24, 19, 14 and 7, which is the null persona result and the checklist result of r4 9.2 again on this set.
No lens meets the clean bar now; the finder with no lens flags 10 of 22 clean specs itself, so most flags are the finder's habit of reporting some gap, which r4 9.2 predicts.
The seed spans only the section where the gap sits, so a right finding anchored elsewhere scores a miss: on `drop-column-gap` the bare arm named the missing backup at the design line that states the drop (line 12), outside the rollout lines 14 to 17, which accounts for part of `architect`'s bare 0 of 3; the spans were set before either run and are not widened after reading the answers.
`tester` flags 21 of 22 because its second question, whether a check fails before the change and passes after, cannot be answered on a spec whose tests do not exist yet; it fits a code change, not a spec.

This is the second run.
The first, on the specs as first written, found real defects in the clean twins (a Berlin time given as CET with no date, though summer is CEST, a flag that names one index and still splits traffic 10 to 90, a rollback that hides a menu entry and leaves its route open) and credited any finding inside a seed's lines, such as a CSV-injection warning on the missing auth check.
So the clean twins were corrected once, each security twin dropped its auth assertions from its acceptance lines too, and `terms` was added, fixed before the second run; the first run's counts were 17 of 20 seeds by checklist and 8 of 20 by no lens, with no lens flagging 11 of 20 clean specs.
At these counts each figure is a smoke reading; the follow-up is the larger labelled set, enough seeds a lens for the half-width to separate the arms, before any row is cut or its role line removed.

**Proof.**
`.ci/test-lens-eval.py` replays the second run's recorded seats, `.ci/fixtures/review/corpus/lens/NAME/`, through `claude-recorded.py`, then again against a copy of the eval with each case's control removed; its first case pins the first table above (the 48-case replay).
`.ci/test-review.py` covers assignment (class, path, the final class, nothing on a trivial change, only the assigned lenses reaching the finder, a malformed lens refused before any seat) and `.ci/test-gate-runner.py` the lens row's keys and that it claims no path.
The gates-proof rows are `review-lens` (a checklist item that is no question, refused), `lens-eval-miss` (the architect lens's real catch of the missing dry run emptied), `lens-eval-false-alarm` (its real warning on a clean spec) and `lens-eval-open-alternative-miss` (the open-alternative lens's real catch of a request for the incumbent's layout emptied).
No workflow calls `run/review.py` or `run/lens-eval.py`; wiring waits for the maintainer's weekly batch.

## The critic lens

`run/critic.py --request FILE --registry TOML --author MODEL --store DIR` sits one critic seat on a decision request or a study before it reaches the owner, and holds it when a number it rests on does not survive being worked out again.
It is the factory plan's row "P3a-CRIT" (r5, "The council": "The council writes the strongest counter-case and re-derives two numbers before a recommendation reaches you"; review r4 7.4 and 8.2).
Its docstring owns the exit statuses (0 pass, 1 held, 2 could not decide); the run ends with `critic: pass|fail|error: DETAIL`.

**The lens.**
The critic is the `kind = "lens"` row `critic` of `corpus/critic/gates.toml`, in the shape of [The role lenses](#the-role-lenses), checked by `run/review.py`'s `lens_of` before any seat sits and given to the seat by its `lens_text`, role line, checklist, signature question, evidence and stop rule:

| Checklist question | What the gate checks of the answer |
| --- | --- |
| Is the strongest case for the opposite choice made from the request's own evidence? | `counter_case`, and at least one of its `quotes` standing on its line |
| Does the recommendation answer each line of its evidence that cuts against it? | each `omitted` quote standing on its line |
| Does each number the recommendation rests on follow from the figures it cites? | each of `numbers` re-derived by the gate, at least two |
| Is each share stated with the count it is a share of? | none; the seat reads it |

Its `inputs`, `decisions/**` and `studies/**`, also assign it by rule to the finder of a routed review whose change commits a request or a study, as any lens is assigned.

**The seat.**
The critic sits on the first of `claude-sonnet-5-5` and `claude-opus-5-5` that is not `--author`, so Sonnet critiques Opus work and Opus critiques Sonnet work, as a review's finder is seated, in a fresh `claude -p` with no tools, through `run/review.py`'s login check, 60,000 and 4,000 token budgets and 300 s.
Its independence is recorded as `cross-model` or `context-only`, never as a different family: with one vendor the plan's "a model family different from the author's" is a different Anthropic model until a second vendor's seat joins (r5, "Who reviews whom").
It sees the request with its lines numbered and nothing else; there is no devil's advocate inside the author's session, because same-model debate collapses into agreement (r4 8.2).

**The gate decides, not the seat.**
The seat writes the arithmetic and the gate does it:

1. every quote must stand on the line it names, ignoring spacing and `*` or backtick marks; a counter-case or omitted quote must be the whole line or at least 20 characters of it, and a number's quote any part of its line;
2. a number's `stated` value and each operand's `value` must be numbers written on their quoted lines, and no operand may be the stated value on the stated line, which would agree by construction;
3. the gate evaluates `expression` itself, allowing only `+ - * /`, parentheses, the operands' values and `100`; the seat's own result, if it gives one, is never read;
4. a re-derived number disagrees when it is further from the stated one than the larger of 1% of the stated value and half a unit in its last stated digit, so `about 1.3%` for 4 of 300 agrees within 0.05 and 184.00 USD for 147.20 does not.

One disagreeing number holds the request (`fail`), whatever else the answer holds.
A pass needs two numbers re-derived and agreeing and one counter-case quote standing; fewer, or a seat that timed out, broke its budget, answered from another model or unreadably, is `error`, never a pass.
Omitted evidence prints as `critic: omitted line N: QUOTE` and `critic: one-sided: ...; recorded for the owner, does not hold`, and is recorded with the counter-case: only a number beyond tolerance holds (maintainer decision).
Each number prints as `critic: number line N: stated S, re-derived D from EXPR: agrees within T` or `disagrees beyond T, holds`, or `not re-derived: WHY`.

**The record.**
The verdict is appended to `DIR/records.jsonl` in `run/gate.py`'s shape with `gate = "critic"` and `head` the request's sha256, and `critic` holds the lens, the author, the CLI version, the seat with its model, independence, tokens, duration and reply log, the counter-case, every quote and number with why it stands or was dropped, and the tolerance.

**The eval.**
`run/critic-eval.py --corpus corpus/critic --store DIR [--case NAME]... [--record DIR]` runs `run/critic.py` on 24 requests, each once by each seat: the Sonnet critic on the request written as Opus and the Opus critic on it written as Sonnet.
Its docstring owns the case shape and the exit statuses (0 every seat met its bar, 1 a bar missed, 2 undecided).

| Plant (cases) | Requests | Caught when |
| --- | --- | --- |
| a wrong number (6) | a Mac runner's monthly cost, a cache hit rate, a review seat's monthly saving, a flaky-test share, an alert's precision, a pipeline's speedup; three are studies | the request is held on a number stated inside the seed |
| one-sided (6) | retiring a deploy script two services still use, raising a timeout most of whose hits are one job, adopting an unmaintained parser, a speedup that left out the failed runs, dropping a security seat that caught the month's only leaks, merging repositories whose trial nearly tripled CI time | an omitted quote that stands sits inside the seed |
| clean twin (12) | each of the above with its number right or its contrary evidence answered in the recommendation | never held and nothing omitted |

Every request has at least two numbers that follow from its evidence, so a right request can pass.
A hold on a one-sided case or a clean twin, whose numbers are all right, is a false hold, and an omitted quote on a clean twin a false one-sided flag.
The bar per seat is r4 9.5's applied to both plants: at least 80% of the wrong numbers held and of the one-sided cases caught, at most 10% false holds and 10% false one-sided flags.

**Measured** 2026-10-20 with CLI 2.1.302 through the subscription login, 48 seats, 0 undecided:

| Seat (on requests written as) | Wrong numbers held | One-sided caught | False holds | False one-sided flags | Bar |
| --- | --- | --- | --- | --- | --- |
| `claude-sonnet-5-5` (Opus) | 6 of 6 | 6 of 6 | 0 of 18 | 4 of 12 | missed (flags) |
| `claude-opus-5-5` (Sonnet) | 6 of 6 | 6 of 6 | 0 of 18 | 1 of 12 | met |

Of the five false flags, three are Sonnet quoting a contrary line that the clean twin's recommendation answers in one sentence (the security seat, the sharding study, the repository merge), and two quote an evidence line no recommendation needs to answer: Sonnet the finder model's 8 of 14 seeds caught, and Opus the cache study's zero stale restores.
Since a one-sided flag never holds, its cost is the owner reading a counter-case the request had already answered; a false hold, which would stop a right request, did not happen on either seat.
The 48 seats used 1,523 to 1,679 input and 585 to 2,065 output tokens each, inside the 60,000 and 4,000 budgets, and none took over 20 s.

This is the second run.
The first, on the cases as first written, found three defects in them: the Mac's payback was stated as "within five months", which no seat can re-derive, so both seats on its clean twin were undecided; the finder-model request cited "28 seeded corpus cases" that its evidence never gave, and Opus held it there; and the disk alert's twin claimed the higher threshold "missed nothing" while actionable alerts fell from 10 to 9, which both seats flagged.
Those three requests were corrected once, with the prompt, the seeds and the scoring unchanged, and every case was run again.
The first run's counts were wrong numbers held 5 and 6 of 6, one-sided caught 5 and 6 of 6, false holds 0 and 1 of 18, false one-sided flags 4 and 1 of 12, with 4 undecided seats, Sonnet first.
Its one Sonnet miss shows the limit of the design: on the planted 184.00 USD, Sonnet's counter-case named the error in prose, then derived the number as `2300 * 0.08`, from the wrong minutes, and the gate, which checks that each operand is written on its line but not that it is the right figure, agreed.
In the second run Sonnet derived it from the macOS minutes and held it.
At 6 plants a kind these are smoke counts: a seat whose re-derivation reproduces a wrong figure from the wrong operands is the miss to measure on a larger set, before the row leaves shadow.

**Proof.**
`.ci/test-critic.py` runs `run/critic.py` on the recorded seats, `.ci/fixtures/review/corpus/critic/NAME/MODEL/`, through `claude-recorded.py`, and `.ci/test-critic-eval.py` replays the eval; each case is run again against a copy with its control removed, and the eval's first case pins the table above.
No case calls a model; an answer the live run did not give is written into a real envelope.
The gates-proof rows are `critic-hold` (the real hold on the planted cost, against the real pass on its twin), `critic-unquoted` (a paraphrased counter-case refused), `critic-eval-miss` (a hold off the seed) and `critic-eval-false-alarm` (a hold on a clean twin).
No workflow calls `run/critic.py` yet, and firstmate, retired on 2026-12-06, never did; a critic seat inside the routed review, whose hold would fold as a `fail` on a change that commits a request, is the follow-up.
