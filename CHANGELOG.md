# Changelog

All notable changes to `commoner-analyse` are recorded here. The
format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

The full GitHub release notes live at
<https://github.com/CommonerLLP/commoner-analyse/releases>; this file
is the single canonical timeline for `requirements.txt` consumers and for
researchers who pin a tag and want to know what they are pinning to.

## [Unreleased]

### Added

- **All six callable Inference Gates in `inference_gates.py` plus four CLI checks.**
  Added Gate 1 (`build_coverage_verdict`, `assert_coverage_valid`, `coverage_gate`),
  Gate 3 (`build_exclusion_verdict`, `assert_exclusion_bounded`, `exclusion_bias`),
  Gate 5 (`build_instrument_verdict`, `assert_variable_present`, `variable_presence`),
  and Gate 6 (`FrameVintage`, `build_vintage_verdict`, `assert_vintage_compatible`),
  with matching `check-coverage`, `check-exclusion`, `check-variable`, and
  `check-vintage` CLI commands. Tightened Gate 2 to reject non-finite and boolean
  values.

### Fixed

- **`unclassified_count` and `records_unclassified` now count unknown labels.**
  `write_mp_summary` and `write_ministry_summary` previously counted only literal
  `"UNCLASSIFIED"`, while `label_function` already mapped unknown labels to
  `"unclassified"`. An unknown label in `analysis_discourse.jsonl` therefore
  left `records_classified + records_unclassified` below `records_total`. Both
  summarisers now sum via `label_function(label) == "unclassified"`.

## [2.8.4] — 2026-12-30

### Changed

- **`commoner-probe` pin moves `0.26.0` to `0.35.0`.** No public surface of this
  package changes. The bump lets downstream consumers install `commoner-probe`
  `0.35.0` alongside this package without hitting `ResolutionImpossible`.

  Between `0.26.0` and `0.35.0`, probe hardened `http_client` (TLS chain
  handling, redirect checks, robots errors, HTML refusal), added Rajya Sabha
  term methods to `members`, switched digit checks in `parliament_qa_api` to
  `isdecimal()`, and marked non-bucket errors as partial runs in `runlog`.
  No production code in this package changes.

## [2.8.3] — 2026-11-16

### Changed

- **`commoner-probe` pin moves `0.20.0` to `0.26.0`.** No surface of this
  package changes. The bump lets downstream consumers that pin
  `commoner-probe` directly take `0.26.0` without hitting
  `ResolutionImpossible` against this package's exact pin.

  Between `0.20.0` and `0.26.0`, probe moved Rajya Sabha committee reports to
  the integration endpoint
  (`integration.rajyasabha.digital/committee-integration/api/v1/web/committee-reports`),
  which wraps each page in `{"success", "data", "message"}`. This package's
  committee crawl inherits that change unchanged. Its test fakes now route the
  new endpoint and its wrapper (`tests/test_committees.py`,
  `tests/test_smoke_fixture.py`). No production code changes.

## [2.8.2] — 2026-09-05

### Changed

- **`commoner-probe` pin moves `0.19.0` to `0.20.0`.** No surface of this
  package changes. `0.20.0` adds a `koha` subcommand and manifest, and fixes
  `unit_eligibility` extraction in `academia/parsers/iit_rolling.py` — this
  package imports neither.

  **Requested by academiaindia**, same shape as the `2.8.1` bump: it pins
  `commoner-probe` directly and would be blocked from `0.20.0` by this
  package's `==0.19.0`.

## [2.8.1] — 2026-08-23

### Changed

- **`commoner-probe` pin moves `0.18.0` to `0.19.0`.** No surface of this
  package changes. The bump exists so downstream consumers that pin
  `commoner-probe` directly can take `0.19.0` without hitting
  `ResolutionImpossible` against this package's exact pin.

  `0.19.0` adds `document_class` to academia manifest records and gives
  `parsers/generic.py` a document classifier. This package imports eight probe
  modules — `answers`, `assembly_portal`, `bills`, `committee_report_api`,
  `debates`, `members`, `parliament_qa_api` and `http_client` — and none of
  them is `academia`. It never calls `find_deadline`. So nothing in `0.19.0`
  reaches any number this package publishes.

  Verified rather than assumed: 544 passed and 1 skipped against `0.19.0`
  installed from PyPI, matching the `2.8.0` baseline exactly.

  **Requested by academiaindia**, which pins `commoner-probe` directly and was
  blocked from `0.19.0` by this package's `==0.18.0`. This is the third such
  block in one day. The structural question — whether a consumer should pin
  probe directly at all, or whether this package should widen `==` to a range
  — is recorded here and not decided here.

- `SCOPE.md` states the probe pin and now names `0.19.0`.

## [2.8.0] — 2026-08-23

### Added

- **Five CLI commands that assume no legislature.** `normalize-names`,
  `check-pooling`, `check-units`, `check-claims` and `merge-fragments`.

  Four modules here already knew nothing about a legislature: `names`,
  `inference_gates`, `staging` and `fragment_merge`. None appeared in the CLI,
  and exactly one Python import of this package exists across every sibling
  repository. The capability was unreachable in practice.

  An audit found what that cost. Ten files across five repositories strip
  honorifics by hand. Six of the seven files that compute a grouped rate carry
  no small-denominator guard at all.

  **Each check exits non-zero on a refusal.** A gate that only prints is a gate
  a pipeline ignores.

  **Each check also refuses input it cannot evaluate.** A gate that reports ok
  when it cannot evaluate is worse than no gate.

  `check-pooling` requires a finite pooled figure, finite strata and a finite
  tolerance. A `nan` compares false against both ends of a range, so it passed
  every bound check and printed bare `NaN` into the JSON.

  `check-units` and `check-claims` refuse an absent file, a malformed line and
  a file with no rows. The corpus reader answers all three with an empty list,
  which each command then reported as a clean pass.

- **`names.py` — canonical forms for a personal name, with no domain
  knowledge.** `normalize_name` and `slugify` move here from `entities.py`.
  Both are re-exported from `entities`, so no caller changes.

  **The part that matters is the token sort.** Indian records write a name in
  whatever order the clerk chose. `P V Joshi` and `Joshi P V` are one person.
  A normaliser that only lowercases and strips punctuation returns two keys,
  and a join then drops the row. Sorting the tokens collapses both to one key.

  Four separate implementations of this function exist across sibling repos,
  and one repo carries it twice. Three of the four stop at lowercase and
  punctuation. This one already had the sort, buried in a module about
  legislators, where nothing generic could reach it.

  `extra_honorifics` lets a caller extend the list rather than copy the
  function. The shipped list is South Asian, not parliamentary.

  First step under the rule that domain logic stays in a product repo and a
  standardisable method belongs here.

### Fixed

- **`crawl-bills` and `crawl-debates` never warned that they are deprecated
  acquisition commands.** The other three — `crawl`, `crawl-committees`,
  `neva-crawl` — have printed a notice with the exact `commoner-probe`
  replacement since the delegation landed. These two shipped without one, so
  they were the only path that told a caller nothing about where acquisition
  belongs. `SCOPE.md` says this repo holds zero acquisition code.

  Both now print the same notice. Nothing is removed and no behaviour changes.

- **A replacement command must be runnable.** `commoner-probe bills` and
  `commoner-probe debates` take no `--reset`, unlike `sansad`. The message
  therefore drops the flag for those two and says to delete the manifest by
  hand instead. `tests/test_acquisition_compat.py` now walks every acquisition
  command, builds its replacement, and checks each emitted flag against the
  installed probe's own `--help`. It fails when probe renames or drops a flag.

- **`crawl-debates` dropped five flags from its replacement command.**
  `--from-date`, `--to-date`, `--api-url`, `--download` and `--dry-run`
  reached the local crawler and never reached the printed replacement.

  **The worst case is `--dry-run`.** A caller who pasted the advertised
  command turned a planning run into a live acquisition. `--from-date` and
  `--to-date` widened the crawl instead. `commoner-probe debates` accepts all
  five under the same names, so each one now forwards.

  The old check only proved that an emitted flag is one probe accepts. It
  could not see a flag that was never emitted. A second check now walks every
  deprecated command and fails on any flag the replacement drops. The four
  flags with no probe equivalent stay listed, and the message still explains
  each one.

### Changed

- **No private sibling repository is named anywhere in this repository now.**
  This package is public and headed for PyPI. Four files that ship in the
  distribution named a private repo in a docstring: `staging.py`,
  `fragment_merge.py`, `tiers.py` and `export.py`. `SCOPE.md`,
  `CONTRIBUTING.md` and this file named private repos too, though none of the
  three ships in the distribution.

  Every reference now describes the consumer by role. A verified sdist build
  carries no such name.

  **Historical entries below were edited**, which a changelog normally must not
  do. The substance of every entry is unchanged. Only the name of a private
  repository is replaced by its role. The alternative left a public record
  advertising repositories that nobody outside this organisation can open.

- `build_glossary`'s docstring described a licensing firewall that the AGPL
  relicence removed on 2026-08-20. It now gives the real reasons a consumer
  stays at arm's length and records the licence as history.

- **Import three `commoner-probe` modules under their current names.**
  `commoner_probe.committees` becomes `commoner_probe.committee_report_api`,
  `commoner_probe.sansad` becomes `commoner_probe.parliament_qa_api`, and
  `commoner_probe.neva` becomes `commoner_probe.assembly_portal`. probe
  deprecated the old names, and it raises a `DeprecationWarning` on each. The
  suite ran with three of them and now runs with none.

  **No public surface changes here.** Only the module this package imports
  FROM changes. Every name this package re-exports stays exactly as it was.
  Verified against probe 0.16.0: each new module exposes an identical public
  surface to the module it replaces, so the swap is a pure alias.

  The four compat tests move with it, because they patched the old paths.

- **Pin `commoner-probe` at `==0.18.0`.** The previous pin was `==0.16.0`.
  The pin passed through `0.17.0` on the way, so this entry covers both.

  0.17.0 adds a `user_agent` field to the `academic-jobs` institution
  registry. It also builds the `Fetcher` per institution rather than per run.
  0.18.0 adds `closing_date_status` to `academic_job_posting`, and it fixes
  four deadline-reading defects.

  **Nothing in either release touches this package.** Both are `academic-jobs`
  work, and this package owns no acquisition code. This package imports eight
  probe modules: `answers`, `assembly_portal`, `bills`,
  `committee_report_api`, `debates`, `members`, `parliament_qa_api` and
  `http_client`. None of them changed.

  **A consuming repository asked for this bump.** An exact pin means a
  consumer cannot take a newer probe than the one this package declares. The
  suite runs with no new warning.

## [2.7.1] — 2026-08-20

### Fixed

- **This moves a published number, in one direction. Re-run
  `analyse-discourse` on any corpus, then re-read every evasion rate computed
  from it.** `FEDERAL_DEFLECTION`'s state-subject pattern required a copula:
  `\b(?:is|are)\s+(?:a|an)\s+[Ss]tate\s+[Ss]ubject\b`. Indian legislative
  English drops it. "Agriculture **being** a State subject, there is no
  investment..." matched nothing. The pattern now accepts `being`.

  **Measured by the requesting repo over 489,469 answered records (REQ-0072):** 34,632
  answers mention "State subject", 5,542 match the shipped copula pattern, and
  3,080 use the participle. Of those, 2,982 match no copula, and **518 carry no
  label from any tier at all**.

  **Two kinds of record move, and only the first is pure recall.** The 518
  unlabelled records gain `FEDERAL_DEFLECTION`, which raises both the evasive
  count and the classified denominator. The other 2,464 already carry a label
  from some other pattern, and `FEDERAL_DEFLECTION`'s 0.92 confidence outranks
  it. Where that old label was substantive, the evasion rate rises a second
  time. Where it was evasive, only the label distribution changes.

  **That precedence is not new and is not introduced here.** The copula form
  already outranks `ACCEPTED` and `REJECTED` today at the same confidence. The
  alternation makes the participle behave exactly as the copula does. Whether
  a state-subject clause should outrank a substantive disclosure is a separate
  question, and it applies to the shipped copula pattern first.

## [2.7.0] — 2026-08-20

### Changed

- **MINOR, not MAJOR, and that is a decision.** The org rule reads "removed →
  major", and dropping a Python version removes support. This release reads
  that rule as scoped to the API, not to packaging metadata. Three facts back
  it. `commoner-probe` made the same 3.10 to 3.11 move at its own **0.15.0**, a
  minor. Neither consumer runs 3.10. One builds on 3.11 and the other on
  3.12. And pip refuses the install rather than breaking at
  runtime, so a 3.10 consumer keeps the tag it already pins.

- **BREAKING: the minimum Python is now 3.11, and `commoner-probe` is pinned
  `==0.16.0`.** Install this on 3.10 and pip refuses it. The two changes are
  one change: probe raised its own floor to `>=3.11` at 0.15.0, so this repo
  could not take any probe release after `0.14.9` while it still claimed 3.10.
  The CI matrix drops its 3.10 leg. `README.md`, `CONTRIBUTING.md` and
  `SCOPE.md` drop the claim too.

  **This removes support, so the next release cannot be a patch.** Whether it
  is a minor or a major is a decision, not a default. Python 3.10 reaches end
  of life in October 2026.

- **Three modules still import probe names that 0.16.0 deprecates.**
  `committees.py:27` wants `commoner_probe.committee_report_api`,
  `sansad.py:34` wants `commoner_probe.parliament_qa_api`, and `neva.py:22`
  wants `commoner_probe.assembly_portal`. The suite passes with three
  `DeprecationWarning`s today. It breaks when probe removes the old names.
  Not fixed here, because renaming a re-export changes this package's own
  surface and belongs in its own change.

## [2.6.0] — 2026-08-20

### Added

- **`staging.py` and `fragment_merge.py` — the fleet-labelling ops REQ-0059
  asked for.** `stage` builds a reading file whose split flag can only be as
  true as the fields under it. `unsupported_claims` names any record whose flag
  is not borne out. `collect` merges labelling fragments **by key, never by
  position**, marks a disagreeing repeat as a conflict instead of letting the
  last file read win, and hands the caller the repeat counts. `reconcile` sorts
  each target key into accepted, partial, invented, conflicted, orphan or
  unlabelled. `Reconciliation.redo` is the input set for the next pass.

  Two changes from the source modules. `carried` is a parameter rather than a
  private constant, so the staging step is not tied to one record shape. And
  `Reconciliation.n_target` is `target_total` under the org naming rule.

- **`inference_gates.py` — two of the seven checks REQ-0055 asked for.**
  `build_pooling_verdict` / `assert_pooling_valid` refuse a pooled statistic
  that falls outside the range of its strata. That is Simpson's paradox caught
  without knowing why coverage varies. `build_unit_verdict` /
  `assert_one_row_per_unit` refuse a per-unit rate computed over rows that are
  not units, and report the denominator the caller actually has. Each returns
  a `Verdict` carrying `ok`, a `reason` and the counts needed to write the
  caveat. Gates 1, 3, 5 and 6 are **not** stubbed. They need dataset context
  this repo does not hold, and a stub that always passes reads as a check that
  ran. Gate 7 is a study design and is documented in the module docstring.
  Nothing here computes a number and no existing output changes.

### Fixed

- **This moves a published value: `ministryDiscourse[].ratePublishable` was
  `null` for any export built from a `ministry_summary_qa.jsonl` written
  before 2.4.0. It is now `false`.** Re-run `export` on any corpus whose
  ministry summary predates 2.4.0, and re-read any downstream verdict taken
  from that field. A legacy file carries no `tiers_seen` and no
  `rate_publishable`, so the export read an absent key and published a real
  `evasionRateClassified` beside a null verdict — the exact gap the tier guard
  exists to close. `build_ministry_discourse` now recomputes the verdict from
  `tiers_seen` with `tiers.rate_publishable`, which fails closed on an empty
  or unregistered tier set. No field is added, renamed or removed.

## [2.5.0] — 2026-08-20

### Changed

- **Licence: PolyForm Noncommercial 1.0.0 → AGPL-3.0-or-later.** This changes
  what every user may do with the package, and it is not an API change. Read
  it before you upgrade a pin. Commercial use is now permitted. Anyone who
  runs a modified version as a network service must publish their changes.
  `LICENSE`, `pyproject.toml`, `CITATION.cff`, `README.md`, `CONTRIBUTING.md`
  and `SCOPE.md` all move together.
- **The change removes a licensing firewall inside CommonerLLP.** Three AGPL
  sibling repos consume this package. The noncommercial licence forbade
  linking, so one sibling calls the CLI from a checkout and passes
  files both ways. It may now depend on the package and import it.

### Added

- **The tier guard now reaches the public export.** `v2.4.0` put `tiers_seen`
  and `rate_publishable` on the summary JSONL rows, but `export`'s
  `discourseSummary` still published `evasionRateClassified` with no
  publishability verdict — and the export is what a downstream site actually
  reads. Both `discourseSummary` and each `ministryDiscourse` entry now carry
  `tiersSeen` and `ratePublishable`. Additive; no existing field changes.

  As in the summary rows, an `UNCLASSIFIED` row does not contribute its tier.
  It is on neither side of the rate, so counting it would mark the rate
  unpublishable over a tier that never touched it.

### Fixed

- **Both User-Agent strings said `commoner-analyse/2.2.0` while the package
  shipped 2.4.0.** Every NeVA request identified the wrong release to the
  portals. Both `http_client.py` and `neva.py` now derive the string from
  `__version__`. `tests/test_docs_sync.py` gained two checks: no module may
  hardcode a version that differs from `__version__`, and `NEVA_UA` must match.
  The `http_client.py` string was the fallback used only when `commoner-probe`
  is absent, and probe is a hard dependency — so that one was latent, not live.
  `neva.py`'s was live.

- **`CITATION.cff` claimed version `2.2.0` while the package shipped `2.4.0`.**
  Anyone citing this package in a paper, an article or a filing recorded a
  version two releases behind, and a wrong version in a published citation is
  not recoverable. Codex flagged it on the `v2.3.0` release PR; it shipped
  anyway, because nothing tested it. `tests/test_docs_sync.py` now holds
  `CITATION.cff`'s version to `__version__`, alongside `pyproject.toml`, the
  README install pins and the changelog entry.

## [2.4.0] — 2026-08-17

Two live defects, found while porting a guard against a third. All three are
the same failure: a hand-copied vocabulary drifts wherever it was pasted, and
no behaviour test can see it, because every copy is internally consistent.

Minor rather than patch: `tiers.py` is a new public module and the summary
rows gain two fields. **Both fixes move published numbers**, and they move them
toward the correct value — re-run `mp-dossier`, `ministry-dossier` and
`analyse-weights` on any corpus carrying the affected labels.

### Fixed

- **Every dossier under-counted evasion.** `dossier.py` kept its own copy of
  the substantive/evasive split, and the copy drifted. It never took three of
  the four Instrumented Discourse Tier v2 labels that `aggregations.py` gained
  on 2026-07-06 — `FEDERAL_DEFLECTION`, `STRUCTURAL_REFUSAL` and
  `REPRESENTATIONAL_SILENCE`. A dossier therefore counted all three as
  *unclassified* rather than *evasive*, while `mp_summary.jsonl` and
  `ministry_summary_*.jsonl` counted them correctly on the same corpus. The two
  surfaces disagreed, and neither said so.

  This is the 2.2.0 bug a second time, in the copy nobody looked at. `dossier.py`
  now imports the split from `aggregations.py`, which is its single source.

- **Every MP weight was computed over an incomplete split.** `weighting.py`
  held a *third* copy, under a comment claiming the vocabulary was locked. It
  was missing `FACTUAL_DISCLOSURE` from the substantive side and all four
  Instrumented Discourse Tier v2 labels from the evasive side. Five labels
  therefore counted toward **neither** term of
  `raw_weight = (substantive - evasive) / total`, and toward neither term of
  `effective_n`. So a weight lost real signal in both directions, and the
  smaller `effective_n` made Bayesian shrinkage pull harder toward the party
  prior than the evidence warranted. `SUBSTANTIVE_LABELS` and `EVASIVE_LABELS`
  are now aliases of the single source, so both names keep working.

  **Weights move for any corpus containing those five labels.** They move
  toward the correct value.

  `tests/test_tiers.py::test_the_substantive_evasive_split_has_one_source`
  walks the package with `ast` and fails if any module defines the split
  again. It matches on the label *contents*, not the variable name, because
  `weighting.py`'s copy was called something else and a name-bound check would
  not have found it. No behaviour test could catch either copy — each was
  internally consistent.

### Added

- **`tiers.py` — tier capability and the outcome-rate guard** (REQ-0058, from
  a sibling repo). A classification tier can be structurally incapable of reaching
  one label family. Averaging such a tier with a tier that reads the whole
  answer moves the rate, plausibly and silently. The requesting repo measured 11.3
  points of it. `TIER_CAPABILITY` records what each tier can reach,
  `two_sided()` and `rate_publishable()` answer the question, and
  `outcome_rate()` refuses a one-sided tier, an unregistered tier, a
  below-confidence row, a top-confidence refusal, and a tie that disagrees on
  the family — reporting each drop by reason rather than hiding it.

  **This repo has no such bias today.** Both registered tiers reach both
  families, so no current row is dropped for one-sidedness. The guard is here
  because the repo publishes a rate over a `classifier` field it never read,
  and because the third tier is the one that costs. The registry also carries
  the `regex_v1` / `llm_discourse_v1` keys, which older corpora still hold.

- **`tiers_seen` and `rate_publishable` on every summary row.**
  `mp_summary.jsonl`, `ministry_summary_qa.jsonl` and
  `ministry_summary_committee.jsonl` now report which tiers produced the labels
  behind a rate, and whether that rate may be published. Additive. No existing
  field or count changes.

  A record the classifier left unclassified is in neither side of the rate, so
  its tier is not counted. Counting it would put a sentinel in `tiers_seen` and
  read `rate_publishable: false` on a rate no unknown tier touched — and a
  record with no discourse row is the normal case, because `analyse-discourse`
  reads `answers.jsonl` and skips a record whose answer text is empty.

- **`aggregations.label_function()`** — the public name for the split, so
  `dossier.py` and `export.py` read it rather than copying it. `_classify_label`
  stays as an alias.

## [2.3.0] — 2026-08-17

Twenty commits since `v2.2.0`, none of them released. Downstream pins to a tag,
so every fix below stayed invisible to the two pinned consumers
since 2026-07-08. That is the reason for the release; the size of the surface
is the reason it takes the minor slot rather than the patch slot.

### Added

- **`roster.py` — grounded committee-roster extraction.** A new importable
  module. An LLM (via `langextract`, the `llm` extra) only spots person
  entities and vacancy markers with char-level spans. Everything structural —
  house, section, ordering — is derived deterministically from span position
  against the section headers, never from an LLM attribute, because small local
  models flip a section label mid-list while their spans stay exact. An
  ungrounded extraction (`char_interval is None`) is dropped and counted; that
  channel is where few-shot leakage and invented names arrive. Not wired into
  the CLI yet.
- **The `llm` extra now installs something.** It was an empty list; it is now
  `langextract>=1.6`.
- **`scripts/langextract_pilot.py`** — the pilot behind `roster.py`, with a
  model override and per-model output files, so two models can be compared on
  one report.
- **`allow_private` in a topic profile's `classifier` block.** Set it `false`
  to reject loopback, private and link-local hosts. See the SSRF fix below.

### Changed

- **`commoner-probe` is pinned exactly, and the pin moved `0.8.0` → `0.14.3`**
  across nine releases (#70–#76 and their predecessors), with Dependabot
  watching it. The org rule requires `==` on a runtime dependency; the old
  `>=0.7.0` floor let a consumer resolve a probe this repo had never been run
  against. These bumps reached `main` without changelog entries. This entry is
  the record.

  **Not taken: `0.14.4` and `0.14.5`.** Those two silently dropped question and
  answer text when enumerating a Lok Sabha session before August 2015.
  `commoner-probe` `0.14.6` fixes it. This repo never pinned either, so no run
  from here is affected. Moving the pin to `0.14.6` is a separate change and is
  not in this release.

- **Consolidated the duplicated LLM HTTP layer.** `discourse.py`'s and
  `dossier.py`'s near-identical SSRF-guarded endpoint validation, API-key
  resolution, chat-completions POST, and tolerant JSON parsing now live once,
  in `llm_client.py`.

### Fixed

- **Topic classifier's `llm` mode (`classifiers/llm.py`) had no SSRF guard.**
  Unlike the discourse-tier and ministry-query LLM paths, its endpoint POST
  accepted any URL unchecked and used the old greedy-regex JSON fallback.
  Now routes through `llm_client.py`; a topic profile's `classifier` block
  can set `"allow_private": false` to reject loopback/private/link-local
  hosts, matching the other two paths.

- **`graph.py` classifications/atr_linkages could accumulate duplicate rows.**
  Neither table had a unique constraint on its record-key column, so
  `INSERT OR REPLACE` degraded to a plain insert on rebuild; a changed corpus
  could also leave stale rows for records removed from the JSONL pipeline
  outputs. Added `UNIQUE` constraints and a full-clear-before-reload pass.
- **`dossier.py`'s `_resolve_display_identity` mixed up co-askers on joint
  questions.** It tallied every asker's name/entity_id on a record instead of
  only the asker matching the target MP, so a joint question's co-asker could
  pollute an MP's own display-name/entity_id resolution.
- **`analyse-ministry` silently produced all-UNCLASSIFIED summaries** when run
  before `analyse-discourse` — it only checked `manifest.jsonl` existed, not
  `analysis_discourse.jsonl`. Now fails fast with a clear message.
- **`write_ministry_summary`'s `records_total` and `label_distribution` used
  different units** when a record_key had more than one discourse row —
  `records_total` counted once per manifest record, `label_distribution` once
  per discourse row. Deduplicated discourse rows to one per key (matching
  `write_mp_summary` and the `graph.py` uniqueness invariant above).
- **Discourse voice-detection over-matched.** `_VOICE_ACTIVE_RE` counted bare
  auxiliaries (`has`/`have`/`had`/`will`/`shall`) as active even when forming
  a passive perfect/future ("has been noted"), double-counting text that
  `_VOICE_PASSIVE_PATTERNS` already caught. Separately, the ministry/department
  name span's `[A-Z]` gate was neutered by the pattern's own `re.IGNORECASE`
  flag, letting it swallow unrelated capitalized words following the agent
  mention. Fixed both; extracted the shared agent pattern to avoid a second
  copy drifting the same way.
- **Entity resolver ignored `date` context** despite documenting it as a valid
  disambiguation key — Article 101(1) means a person sits in at most one House
  at a time, so matching `house` against ANY historical membership (not the one
  active on the record's date) could tie two different people who each held
  that house at some point. `_membership_score` now also scores membership
  windows against `context["date"]`.
- **`CONTRIBUTING.md` said Python 3.11/3.12/3.13 required**, excluding 3.10
  even though `pyproject.toml` and CI both support it.

## [2.2.0] — 2026-07-06

### Added

- **`export` now merges discourse/ministry summaries when present.** `build_summary()`
  adds `discourseSummary` (corpus-wide evasion-rate rollup) and `ministryDiscourse`
  (per-ministry rollup from `ministry_summary_qa.jsonl`) to its output whenever
  `analyse-discourse`/`analyse-ministry` have been run for the corpus — omitted
  entirely (not zeroed) otherwise. Lets a consumer's
  `build_parliament_libraries.py` drop their local re-derivation of the same numbers.
- **`commoner-analyse export-glossary`** — writes the discourse label taxonomy
  (label, description, substantive/evasive/unclassified function) as a
  standalone, corpus-independent JSON/JS artifact. For consumers like
  a sibling that reads generated data across a licensing boundary rather
  than importing this package, so their copy of the taxonomy can't silently
  drift the way a hand-copied one did.

### Fixed

- **Evasion-rate undercounting for the "Instrumented Discourse Tier v2" labels.**
  `CONSTITUTIONAL_DEFAULT`, `FEDERAL_DEFLECTION`, `STRUCTURAL_REFUSAL`, and
  `REPRESENTATIONAL_SILENCE` were added to the discourse taxonomy in that
  release but never added to `aggregations.py`'s evasive/substantive
  classification, so every evasion-rate calculation (`mp_summary.jsonl`,
  `ministry_summary_qa.jsonl`, `ministry_summary_committee.jsonl`, and now
  `export`'s `discourseSummary`) silently treated them as unclassified
  instead of evasive. Found while building the glossary export above.

## [2.1.0] — 2026-07-06

**Identity migration — `sansad-semantic-crawler` is now `commoner-analyse`.**
The repo's actual role has been domain analysis over commoner-probe's
acquired records since acquisition delegation began, and the name now
reflects that — this package is the adapter layer for analysing everything
`commoner-probe` acquires (Sansad Q&A, committees, NeVA state assemblies,
bills, debates, and more as commoner-probe's acquisition surface grows), not
a Sansad-specific tool. Package name, import path (`sansad_semantic_crawler`
→ `commoner_analyse`), CLI entry point (`sansad-crawl` → `commoner-analyse`),
and repository URL all changed together in this release. No compatibility
shim for the old name is provided — pin `commoner-analyse` going forward.
(Versioned `2.1.0`, continuing this repo's existing tag lineage, rather than
resetting to `0.1.0` — this repo already has real historical tags at every
`0.x`/`1.x`/`2.0.0` value from its pre-rename life, so a literal "fresh
0.1.0" would have collided with and risked overwriting that history.)

### Changed

- **NeVA state-assembly acquisition delegated to `commoner-probe`
  (`commoner-probe>=0.7.0` required).** `commoner_probe.neva.StateAssemblyCrawler`
  is now the single source of truth for NeVA acquisition (questions, unlisted
  questions, members, papers laid); the local re-implementation has
  been removed in favor of a thin compatibility wrapper (`NevaStateCrawler`),
  matching the pattern already used for Sansad Q&A and committee acquisition.

## [2.0.0] — 2026-06-25

### Changed

- **BREAKING — acquisition is delegated to the published `commoner-probe`
  package, now a required dependency (`commoner-probe>=0.5.1`).** The former
  "zero required third-party dependencies" guarantee no longer holds: there is
  no stdlib-only crawl path. Question (LS/RS), committee-report,
  answer-extraction, and member-roster acquisition now live in `commoner-probe`
  as the single source of truth; `commoner-analyse` keeps only its
  semantic-classification layer. For questions that layer runs at acquisition
  time via the probe's `record_filter_fn` (new in commoner-probe 0.5.1), so
  `--max-records` and the per-run/per-bucket counts reflect topic-matching rows.
  Consumers that pin a tag must ensure `commoner-probe>=0.5.1` is installed.

### Added

- **`sansad-crawl crawl-bills` and `sansad-crawl crawl-debates`** — acquire
  Parliament bill and debate records, delegating to `commoner-probe`.
- **Voice and agency analysis** (`discourse.py`, `aggregations.py`): additive
  surface-analysis fields on `analysis_discourse.jsonl` — `voice`,
  `passive_ratio`, `agent_named`, and `agent_terms` — plus aggregate ministry /
  committee summary fields `mean_passive_ratio` and `agent_named_rate`. This
  extends the discourse layer from *what* the response does to *how* it is
  phrased.

### Removed

- The local fallback crawlers (`_LocalSansadCrawler`, `_LocalCommitteeCrawler`)
  and the duplicated acquisition helpers, constants, and committee catalogs —
  all now sourced from `commoner-probe`.

## [1.1.0] — 2026-05-11

### Added

- **SQLite graph layer** (`graph.py`, `sansad-crawl build-graph`): zero-dependency
  read index over the JSONL pipeline outputs (`answers.jsonl`,
  `analysis_discourse.jsonl`, `entities/people.jsonl`, `atr_linkage.jsonl`).
  SHA-256 hash-based idempotency — rebuild is skipped if inputs are unchanged.
  Schema: `entities`, `memberships`, `questions`, `classifications`,
  `atr_linkages`, `_meta`. Indexed on `ministry`, `asker_key`, `house`,
  `label`, `entity name`. (#34)

- **Regex_v2 coverage expansion** (`discourse.py`): 12 new patterns mined from
  Azad corpus UNCLASSIFIED records. Coverage on the Azad
  (affirmative-action) corpus: 28% → 91.4%. New patterns across `ABSORBED`,
  `FEDERAL_DEFLECTION`, `SUBSTITUTED`, and `SCOPE_NARROWED` labels.
  12 new test cases added. (#33)

- **Security policy** (`SECURITY.md`): disclosure process, supported-version
  policy, and package security scope for the public repo. (#39)

### Tests

381 passing, 1 skipped (up from 355 at v1.0.0).

### Pull requests

- [#33] feat: Regex_v2 coverage expansion
- [#34] feat: SQLite graph layer
- [#39] chore: add SECURITY.md

## [1.0.0] — 2026-05-10

### Changed

- **Schema change:** Renamed `political_function` field to `audit_description` in `analysis_discourse.jsonl` to align with the systemic audit framing.
- **Terminological Reframing:** Retired "Technical Sovereignty" in favor of "Analytical Debt" and "Technical Maturity".
- **Toning Down Performance:** Reframed "Reconstructive Audit" to "Systemic Audit" and removed performative ambedkarite language from code comments and dossier headers.

### Added

- **v1.0.0 Synthesis:** Technical completion of ATR Linkage Engine and functional instrumentation of Constitutional Audit Pipeline.

### What ships: The Audit Pipeline

| Feature | Function | Strategic Purpose |
| :--- | :--- | :--- |
| **Constitutional Defaults** | Proactive detection of Article 16 compliance gaps | Identifying data omission in 'Mission Mode' |
| **Instrumented Discourse** | Verbatim regex tier for bureaucratic evasion | Internalizing technical debt in elite prose |
| **ATR Linkage Engine** | Bidirectional mapping of committee recommendations | Breaking the executive's 'Loop of Opacity' |
| **Ministry Dossiers** | Automated 'Audit Reports' for institutional review | Dismantling the barriers to data access |
| **Structural Agent Toolkit** | Five specialized skills for structural/spatial audit | Grounding automation in a rigorous analytical framework |

### Instrumented Discourse: v2 Regex Tier

The discourse classifier has been refined to identify internal institutional patterns. The v2 regex tier achieves high analytical coverage by internalizing 200+ LLM-tier findings.

| Label | Detection Pattern | Audit Function |
| :--- | :--- | :--- |
| `CONSTITUTIONAL_DEFAULT` | Mission Mode aggregates, PFMS totals | Identification of representation data omission |
| `FEDERAL_DEFLECTION` | 'State Subject' jurisdictional dodges | Mapping the blockade on national accountability |
| `STRUCTURAL_REFUSAL` | Blunt 'No scheme/No approval' responses | Capturing the refusal to establish social democratic infrastructure |
| `REPRESENTATIONAL_SILENCE` | Statistical reciting ignoring Article 16 | Auditing the omission of categorical data |

### Live Audit Coverage

As a proof-of-concept, the v1.0.0 pipeline was applied to the **Education Committee Recruitment ATRs** (n=283 interaction pairs).

- **Data Omission Rate:** Identified **9 specific instances** of `CONSTITUTIONAL_DEFAULT` where statistical substitutions (PFMS) were used to mask faculty reservation gaps.
- **Evasion Patterns:** Detected a pervasive pattern of **`FEDERAL_DEFLECTION`** (12%) and **`SUBSTITUTED`** metrics (5%) used to neutralize parliamentary inquiry.

### Tests

Quality assurance for v1.0.0 involved an exhaustive audit of the representational standards.

- **Total Passing Tests:** 355
- **New Coverage:** Added 42 tests covering ATR structural extraction, verbatim fidelity of multi-part rejections, and the interdependent constraints in the dossier renderer.

### Compatibility

Backward compatible. Schema-additive: existing Q/A and metadata fields remain unchanged.

### Pull requests

- [#29] chore: gitignore root-level private docs (guardrails)
- [#30] feat: instrument discourse classifier for v1.0.0
- [#31] feat: add structural audit scripts and refined ATR engine

## [0.6.6] — 2026-05-09

### Added — structured Q/A sub-fields

`split_qa()` has emitted full `question_text` / `answer_text` halves
since v0.5.0; this release adds *structured* sub-fields stripped of
PDF boilerplate so embedding-based search has clean text to index in
v0.7.0.

Five new additive sub-fields on Q/A records in `answers.jsonl`:

- `question_subject` — the all-caps topic line (e.g. `"ANNUAL INCOME OF SHGS"`)
- `question_stem` — `"Will the Minister of X be pleased to state:"`
- `question_body` — the (a) / (b) / (c) / (d) sub-questions
- `answer_minister_name` — extracted from the `(NAME)` paren in the
  answer prelude
- `answer_body` — answer text with the minister-name preamble stripped

Each parser is best-effort. When its anchor isn't found, the field is
**omitted** from `to_record()` rather than emitted as an empty-string
placeholder that would lie about presence. Legacy `question_text` and
`answer_text` are unchanged.

On a representative LS Q/A corpus, `answer_minister_name` extracts cleanly on the large majority of PDFs; `question_subject` and `question_stem` extract on the subset of PDFs that follow the canonical "Will the Minister of X be pleased to state:" form. PDFs that depart from this form fall through with the relevant fields omitted, rather than emitted as empty placeholders.

### Tests

313 tests passing (up from 299). 14 new tests in `tests/test_qa_structured_parse.py`.

### Compatibility

Backward compatible. Schema-additive: existing fields unchanged.

### Pull requests

- [#27] feat(v0.6.5): structured Q/A sub-fields

## [0.6.4] — 2026-05-09

### Added — research-assistant CLI trio

Three new CLI subcommands that turn ad-hoc demo queries into reproducible
artifacts. Each is small, reads existing JSONL outputs, carries
`topic_hash` provenance, and is independently useful.

- **`extract-atr-linkage`** — for every Action Taken Report in
  `manifest.jsonl`, parses the title to find the original report it
  cites; writes `atr_linkage.jsonl`. Handles three real-corpus title
  variants (digit-at-anchor, word-at-anchor like
  `"Three Hundred And Sixty Sixth Report"`, and the older
  `"Report No. N"` form). Anchored matching against
  `"contained in the"` is required because the ATR's own number
  appears earlier in the title than the referenced one. Output rows
  carry `references_report_no` plus the computed
  `references_report_key` for direct join into `manifest.jsonl`. The
  anchored matcher recovers a substantial majority of ATRs that a
  naive regex misses.
- **`mp-summary`** — aggregates per-MP question count, ministries
  asked, and response-label distribution. Keys by stable `entity_id`
  when the resolver was used; falls back to a name-based key. Each
  row carries party, state, house, `substantive_count`,
  `evasive_count`, and `evasion_rate_classified`. Skips committee
  records (no single asker). Output: `mp_summary.jsonl`.
- **`analyse-ministry`** — aggregates per-ministry (Q/A channel) and
  per-committee (committee channel) response patterns. Two output
  files: `ministry_summary_qa.jsonl` and
  `ministry_summary_committee.jsonl`. Each row carries a
  `per_evasion_label_share` field — what fraction of evasive
  responses are DEFLECTED vs DATA_WITHHELD vs SUBSTITUTED — i.e. the
  *grammar* of evasion, not just its rate. Committee rows also
  itemise `rejected_recommendation_keys` so a researcher can trace
  specific recommendations the ministry refused.

### Why this matters

These three turn the crawler into a reusable research instrument.
With a corpus on disk, a researcher can run `mp-summary` to aggregate
question counts and response-label distributions per MP, then
`analyse-ministry` to identify ministries with structural evasion
patterns, then `extract-atr-linkage` to follow specific recommendations
through their committee → ATR life cycle. All three subcommands
operate on existing JSONL — no re-crawl required.

### Tests

299 tests passing (up from 267). 19 new tests pinning anchor
priority, words-form number conversion, entity_id vs name fallback,
evasion-rate edge cases, and qa / committee output separation.

### Compatibility

Backward compatible. New CLI subcommands; nothing existing changes.

### Pull requests

- [#25] feat: research-assistant CLI trio

## [0.6.3] — 2026-05-09

### Added

- **Four-way committee `report_type` taxonomy.** Pre-v0.6.3 the
  classifier was binary (`action_taken` vs `original`); everything
  non-ATR was lumped into one bucket and downstream every numbered
  observation got tagged `dfg_recommendation` regardless of source.
  Now `_report_type()` returns one of:
  - `action_taken` — government's response to earlier
    recommendations
  - `demands_for_grants` — annual ministry-level budget scrutiny
  - `bill` — clause-by-clause legislative review
  - `subject` — own-initiative policy investigation
  - `other` — title doesn't match any pattern (intentionally
    distinct from `subject` so the absence of a classifier is
    visible to consumers)
- **`source_report_type` field on extracted observation records.**
  `answers.jsonl` records now carry the manifest's `report_type`
  forward, so consumers can filter observations by their true
  source (DFG vs Bill vs Subject vs Other) rather than treating all
  non-ATR records as DFG.
- **`REPORT_TYPE_*` public constants + `REPORT_TYPES_KNOWN` frozenset**
  exported from `committees.py` as a single source of truth for
  downstream import.

### Why this matters

India's 24 Departmentally Related Standing Committees produce four
functionally distinct kinds of report. Conflating them loses the
distinction between budget accountability, legislative scrutiny, and
own-initiative policy investigation — which are different forms of
legislative control over the executive. Researchers studying any one
of these dimensions need a clean filter.

On a representative committee-report corpus, all five categories
appear, with `action_taken` and `demands_for_grants` typically the
two largest buckets, `subject` and `bill` smaller, and a residual
`other` for programme-name titles ("Pradhan Mantri Gram Sadak Yojana",
etc.) that don't match any of the four pattern groups. Specific
distributions vary by which committees and time window are crawled.

### Compatibility

- **Backward compatible.** Existing manifests with
  `report_type='original'` continue to dispatch correctly through
  `extract-answers` (legacy value treated as non-ATR observations).
- Callers filtering on `report_type == 'action_taken'` are unchanged.
- Callers filtering on `report_type == 'original'` should bump to
  the finer-grained values — that filter was never correct anyway
  since it lumped three distinct categories.

### Tests

267 tests passing (up from 243). 24 new tests in
`tests/test_report_type.py` covering all 4 categories with real
sansad.in title fixtures, priority-order pinning, and false-positive
guards (`billion`/`billboard` don't match the Bill pattern).

### Pull requests

- [#23] feat: four-way committee report_type taxonomy

## [0.6.2] — 2026-05-09

Security follow-up to v0.6.1 addressing two findings from automated
review of PR #19.

### Fixed (security)

- **P1 (high) — `--llm-block-private` was bypassable via DNS.**
  `_validate_llm_endpoint` previously only blocked IP literals and a
  hardcoded set of loopback names. A hostname (e.g.
  `metadata.attacker.example` resolving to `169.254.169.254`, or
  `internal.corp.local` resolving to `10.0.0.5`) was waved through.
  Now when `allow_private=False`, we resolve the hostname via
  `socket.getaddrinfo` and reject if any returned address is private,
  loopback, link-local, multicast, reserved, or unspecified. DNS
  resolution failures also refuse (rather than fall through and let
  urllib resolve, which would bypass the policy). DNS resolution is
  skipped when `allow_private=True` so the local-Ollama zero-config
  path pays no latency cost.
- **P2 (medium) — `_parse_llm_json` greedy regex broke on multi-object
  responses.** v0.6.1's `\{.*\}` fix for nested objects created a
  regression: a response with the answer plus a trailing example
  (`{"label": "X"} ... {"label": "EXAMPLE"}`) matched from first `{`
  to last `}` and `json.loads` choked. Replaced with
  `json.JSONDecoder().raw_decode()` which walks JSON grammar and
  returns the first valid value, ignoring trailing content.

### Changed

- Style: `tests/test_security_hardening.py` switched from mixed
  `import unittest` + `from unittest import mock` to
  `import unittest.mock as mock`.
- `discourse.py` `except ValueError: pass` got an explanatory comment.

### Tests

243 tests (up from 232).

### Compatibility

Backward compatible. No CLI surface change; no schema change.
Recommended for any deployment using `--llm-tier --llm-block-private`,
since the P1 fix closes the DNS bypass that made the flag
incomplete.

### Pull requests

- [#21] fix: resolve hostnames + balanced JSON parse in LLM tier

## [0.6.1] — 2026-05-09

Security patch release. Addresses six findings (three high, three
medium) from a post-v0.6.0 security review of the LLM tier (introduced
in v0.6.0) and the legacy crawler download paths.

### Fixed (security)

- **H1: SSRF / local-file disclosure in LLM endpoint** —
  `classify_response_llm()` now validates the endpoint scheme against
  an HTTP(S) allowlist before dispatching. Previously `file://`,
  `ftp://`, `gopher://` and other urllib-supported schemes were
  reachable, so a malicious topic-config endpoint string could read
  local files via `urlopen` and have the bytes parsed as JSON. New
  `--llm-block-private` CLI flag rejects loopback / private /
  link-local hosts for hardened deployments.
- **H2: `_REDACT_KEYS` was an exact-name match against
  `{api_key, authorization, token}`.** Anything else (`apiKey`,
  `OPENAI_API_KEY`, `secret`, `client_secret`, `access_token`,
  `bearer_token`, `password`, `credential`) was written verbatim to
  `_runs.jsonl`, which sister projects pin and redistribute. Replaced
  with substring-based `_is_secret_key` check.
- **H3: hardcoded `Authorization: Bearer local`** in
  `_discourse_http_post`. Now accepts an `api_key` parameter with
  `env:VAR_NAME` indirection (matching the convention in
  `classifiers/llm.py`) and only sends the `Authorization` header
  when a key is supplied. New `--llm-api-key` CLI flag.
- **M1: PDF dest_path traversal** — sansad.in API field values
  (`reportNo`, `uuid`, `qslno`) were interpolated raw into f-strings
  building filenames. A malicious upstream returning `../../evil`
  for one of these would have caused `write_pdf` to write outside
  the intended `pdfs/` directory. New `safe_filename_segment()`
  helper applied at all four PDF filename construction sites.
- **M2: `_parse_llm_json` fallback regex broke on nested objects.**
  Changed `\{[^{}]*\}` → `\{.*\}` (matching `classifiers/llm.py`).
- **M4: exception text leaked into public output.** The
  `audit_description` field in `analysis_discourse.jsonl` was
  embedding `f"LLM tier failed: {str(exc)[:80]}"`. Combined with H1
  this would have leaked SSRF response fragments into the public
  corpus. Now emits a categorical message only.

### Added

- `tests/test_security_hardening.py` — 11 regression tests pinning
  each finding above against future drift.
- `safe_filename_segment()` helper exported from `base.py` for any
  future consumer that needs to write paths from upstream API data.
- `--llm-api-key` CLI flag on `analyse-discourse` (supports
  `env:VAR_NAME` indirection).
- `--llm-block-private` CLI flag on `analyse-discourse` for hardened
  deployments that should never call out to private/loopback hosts.

### Documented

8 architecture findings surfaced by the same review pass have been
filed for follow-up in v0.7.0 (channel-as-string fragility, `regex_v1`
name collision, weighting LLM-row stratification, duplicate HTTP layer
between `discourse.py` and `classifiers/llm.py`, hand-pinned
`TOOL_VERSION`, naive datetime, missing `topic_hash` in
`analysis_discourse.jsonl`, `export.py` blindness to discourse layer).

### Tests

232 tests (up from 221).

### Compatibility

- **Backward compatible.** All v0.6.0 CLI flags continue to work
  unchanged; new flags default to current behaviour.
- **Schema-additive:** new error reasons in `audit_description` are
  shorter/categorical but the field type and presence are unchanged.
- **Consumers** pinning `@v0.6.0` continue to work. Bumping to
  `@v0.6.1` is recommended for any deployment that uses the
  `--llm-tier`, since H1/H2/H3 affect the security boundary of the
  LLM tier specifically.

### Pull requests

- [#19] fix: security hardening for LLM tier + crawler download paths

## [0.6.0] — 2026-05-09

### Added

- **LLM second-pass discourse classifier.** Opt-in `--llm-tier` flag on
  `analyse-discourse` escalates `UNCLASSIFIED` records from the regex
  tier to any OpenAI/Ollama-compatible chat-completions endpoint.
  Defaults: `http://localhost:11434/v1` with model `qwen2.5:7b`.
  New CLI flags: `--llm-tier`, `--llm-endpoint`, `--llm-model`,
  `--llm-timeout`. Falls back to `UNCLASSIFIED` (with an error note in
  `audit_description`) on any network or parse failure — never raises.
- **9th discourse label `FACTUAL_DISCLOSURE`.** Direct factual
  recitation without evasion, new commitment, or withholding. LLM-tier
  only; the regex tier does not fire this label.
- **`LLM_CLASSIFIER_VERSION = 'llm_discourse_v1'`** stamped on every
  LLM-tier output for traceability against the regex-tier
  `regex_v1`.
- **`AnalysisStats` gains `llm_classified` and `llm_unresolved`**
  counters.
- **Public `DISCOURSE_LABEL_DESCRIPTIONS`** dict exposes all 9 label
  descriptions for notebooks and external tooling.
- `tests/test_discourse_llm.py` (22 tests) covering the LLM-tier
  classifier, label taxonomy, and corpus-dispatcher integration.
- `tests/test_url_encoding.py` (5 tests) covering the new
  `_encode_url_path` helper.
- `CONTRIBUTING.md` Development setup section explaining the macOS
  Homebrew + Python 3.14 / pytest install pitfall and naming Python
  3.13 as the canonical interpreter for the test suite.

### Fixed

- **Committee PDF URLs are now percent-encoded before HTTP request.**
  sansad.in's committee endpoints embed committee names with literal
  spaces in the path (e.g.
  `/lsscommittee/Rural Development and Panchayati Raj/...`). Both
  `urllib` and `requests` reject URLs with raw spaces; every committee
  PDF download was silently failing with `URL can't contain control
  characters`. Adds `_encode_url_path` helper that percent-encodes
  path/query while staying idempotent on already-encoded URLs.
- **`commoner_analyse.__version__` returns `'0.6.0'`.** Was
  reporting `'0.2.0'` since the 0.3.0 release — the constant in
  `__init__.py` was never bumped.

### Compatibility

- **Backward compatible.** All v0.5.0 APIs and CLI flags continue to
  work unchanged. The LLM tier is opt-in (default off); existing
  callers see no behaviour change.
- **No new required dependencies.** The LLM tier uses stdlib `urllib`
  to talk to OpenAI/Ollama-compatible endpoints — no SDK pulled in.
- **Schema additions only.** `analysis_discourse.jsonl` records may now
  carry `classifier: 'llm_discourse_v1'` and `label:
  'FACTUAL_DISCLOSURE'` (only when LLM tier is enabled).
- **Consumers** pinning `@v0.5.0` (two sibling repos)
  remain compatible. Bump to `@v0.6.0` is opt-in.

### Tests

221 tests (up from 178 in v0.5.0).

### Pull requests

- [#14] feat: LLM second-pass discourse tier
- [#15] docs: document Python 3.13 as canonical test interpreter on macOS
- [#16] fix: percent-encode PDF URLs before HTTP request
- [#17] chore: bump to 0.6.0

## [0.5.0] — 2026-05-09

### Added

- **End-to-end pipeline** from sansad.in to derived political weights:
  `crawl → extract-answers → analyse-discourse → analyse-weights`.
- **Stable entity scaffolding.** `entities/people.jsonl` plus four
  temporal sidecars: `mp_memberships`, `committee_memberships`,
  `ministerial_appointments`, `bureaucratic_postings`. Resolver
  chokepoint maps free-text names to `PERSON_<hash>_<slug>` entity_ids
  with `ambiguous-with-candidates` semantics — never auto-creates
  placeholder entities. Bureaucrat resolution returns
  `status: "deferred"`; schema is reserved.
- **Phase 1 — answer-text extraction.** New `extract-answers` CLI
  parses Q/A and committee report PDFs into structured pairs. Three
  extractors dispatched per `kind`/`report_type`: Q/A →
  `(question, answer)`; ATR → `[(rec_no, recommendation, response),
  ...]`; DFG → `[(rec_no, recommendation), ...]`.
- **Phase 2 — surface discourse classifier.** `analyse-discourse`
  classifies every ministry response by its political function using
  eight locked labels: `ACCEPTED` / `REJECTED` / `SUBSTITUTED` /
  `DEFLECTED` / `ABSORBED` / `DATA_WITHHELD` / `SCOPE_NARROWED` /
  `CIRCULAR_REFERENCE`. Channel-aware priority: Q/A prefers
  `DATA_WITHHELD`/`SCOPE_NARROWED`; committee responses prefer
  `CIRCULAR_REFERENCE`.
- **Phase 4 — Bayesian weighting engine.** `analyse-weights` aggregates
  per-`(person, topic)` and per-`(party, topic)` weights in `[-1, 1]`.
  Bayesian shrinkage toward party prior (`n0=10` default,
  configurable), confidence-weighted aggregation, full provenance
  lineage in every `basis` block.
- **`exclude_patterns` on `tag_rules`** — disambiguation via
  containment-based suppression (an include match is suppressed only
  if some exclude span fully contains it).
- **Per-bucket telemetry in `_runs.jsonl`.** Each `(query, ministry)`
  or `(session, ministry)` bucket records `raw_returned`,
  `after_date_filter`, `kept`, `skipped_seen`, `elapsed_ms`, `error`.
  Empty-result crawls are now debuggable.
- **`--with-entities` flag** on `crawl` triggers MP roster fetch and
  entity-store population. Records carry `asker_entity_ids`,
  `responder_entity_id`, `responder_role_at_event`,
  `language_classified`.
- New CLI subcommands: `extract-answers`, `analyse-discourse`,
  `analyse-weights`.

### Changed

- Suite goes 84 → 178 tests.

### Compatibility

- **Backward compatible.** Existing pinned consumers continue to work
  without code changes — all new fields are additive; existing fields
  unchanged.

## [0.4.0] — 2026-05-08

### Added

- **Automated MP party/state enrichment** for question manifests.
- **Automated committee composition rosters** with API + PDF/LLM
  fallback.
- **Refactored `BaseCrawler`** architecture for shared crawler I/O.

### Changed

- `SansadCrawler.__init__` gains optional `topic_path` and
  `classifier_mode` kwargs (defaulted, backwards-compatible).

## [0.3.0] — 2026-05-08

### Added

- **`crawl-committees` CLI** for LS + RS Department-Related Standing
  Committee reports under the existing topic-profile contract.
- **Per-record provenance.** Every crawl invocation writes one row to
  `_runs.jsonl` containing the topic-profile content hash, classifier
  mode, scope, and errors. Records carry a `run_id` linking back to the
  invocation.
- **`presented_via` and `report_type`** form-as-data fields on
  committee records.
- **`language_classified` on every record** (questions and
  committees) — names the English-only analytic scope honestly.
- **Frozen smoke fixture** under `examples/corpora/committees-smoke/`
  distinguishes parser drift from upstream API drift in tests.

### Compatibility

- All new fields are additive; existing fields unchanged.

## [0.2.0] — 2026-05-06

### Added

- **Pluggable classifiers**: regex (default, back-compat), embeddings
  (sentence-transformers anchor similarity), llm (OpenAI-compatible
  chat-completions JSON tagging), and ensemble (combine modes via
  union / intersection / weighted).
- **Optional pip extras**: `[embeddings]`, `[llm]`, `[all]`. The
  package never ships model weights; users supply their own runtime
  (Ollama, vLLM, llama.cpp server, mlx-lm, transformers, or any hosted
  service that speaks the OpenAI Chat Completions API).
- **Topic-profile schema gains an optional `classifier` block.**
  Profiles that omit it continue to use regex mode; v0.1.0 profiles
  remain valid without modification.

## [0.1.0] — 2026-05-04

### Added

- Initial release. Configuration-driven crawler for Indian Parliament
  question corpora (Lok Sabha + Rajya Sabha).
- Topic-profile contract: search groups, ministry filters, regex tag
  rules.
- `crawl`, `parse`, `export` CLI subcommands.
- `manifest.jsonl` and `analysis.jsonl` canonical schemas.
- Resume-safe crawling via per-record stable keys.

[Unreleased]: https://github.com/CommonerLLP/commoner-analyse/compare/v2.4.0...HEAD
[2.4.0]: https://github.com/CommonerLLP/commoner-analyse/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/CommonerLLP/commoner-analyse/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/CommonerLLP/commoner-analyse/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/CommonerLLP/commoner-analyse/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/CommonerLLP/commoner-analyse/compare/v1.1.0...v2.0.0
[1.1.0]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v1.1.0
[1.0.0]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v1.0.0
[0.6.6]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v0.6.6
[0.6.5]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v0.6.5
[0.6.4]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v0.6.4
[0.6.3]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v0.6.3
[0.6.2]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v0.6.2
[0.6.1]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v0.6.1
[0.6.0]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v0.6.0
[0.5.0]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v0.5.0
[0.4.0]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v0.4.0
[0.3.0]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v0.3.0
[0.2.0]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v0.2.0
[0.1.0]: https://github.com/CommonerLLP/commoner-analyse/releases/tag/v0.1.0

[#14]: https://github.com/CommonerLLP/commoner-analyse/pull/14
[#15]: https://github.com/CommonerLLP/commoner-analyse/pull/15
[#16]: https://github.com/CommonerLLP/commoner-analyse/pull/16
[#17]: https://github.com/CommonerLLP/commoner-analyse/pull/17
[#19]: https://github.com/CommonerLLP/commoner-analyse/pull/19
[#21]: https://github.com/CommonerLLP/commoner-analyse/pull/21
[#23]: https://github.com/CommonerLLP/commoner-analyse/pull/23
[#25]: https://github.com/CommonerLLP/commoner-analyse/pull/25
[#27]: https://github.com/CommonerLLP/commoner-analyse/pull/27
