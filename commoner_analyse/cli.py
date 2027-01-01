from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from .acquisition_compat import warn_deprecated_acquisition
from .aggregations import write_ministry_summary, write_mp_summary
from .graph import build_graph
from .answers import extract_answers
from .atr_linkage import extract_atr_linkages
from .committees import CommitteeCrawler, resolve_committees
from .discourse import analyse_discourse
from .dossier import build_ministry_dossier, build_mp_dossier, build_question_refinement
from .export import build_glossary, build_summary, write_export
from .neva import NevaStateCrawler
from .sansad import SansadCrawler
from .textparse import parse_corpus
from .topics import load_topic
from .weighting import compute_weights


def _split_csv(value: str | None) -> list[str] | None:
    if not value:
        return None
    return [p.strip() for p in value.split(",") if p.strip()]


def parse_session_range(value: str) -> list[int]:
    out: list[int] = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start, end = [int(x.strip()) for x in part.split("-", 1)]
            out.extend(range(start, end + 1))
        else:
            out.append(int(part))
    return sorted(set(out))


def _build_resolver_if_requested(out_dir: Path, with_entities: bool, log):
    """Lazy-import to keep the CLI cold-start cheap when --with-entities is off."""
    if not with_entities:
        return None
    from .entities import EntityStore, populate_entity_store_from_mp_roster
    from .members import MPRoster
    from .resolver import Resolver
    store = EntityStore(out_dir)
    store.load()
    if not store.people:
        log("Entity store empty — fetching MP roster from sansad.in...")
        roster = MPRoster()
        try:
            roster.load_ls()
            roster.load_rs()
        except Exception as exc:  # noqa: BLE001
            log(f"Warning: MP roster fetch failed: {exc}; resolver will return 'unknown' for askers.")
        people_added, memberships_added = populate_entity_store_from_mp_roster(roster, store)
        log(f"Populated entity store: {people_added} people, {memberships_added} memberships.")
        store.save()
    else:
        log(f"Loaded existing entity store: {len(store.people)} people.")
    return Resolver(store)


def crawl_cmd(args: argparse.Namespace) -> None:
    warn_deprecated_acquisition("crawl", args)
    topic = load_topic(args.topic, classifier_override=args.classifier)
    out = Path(args.out)
    if args.reset and (out / "manifest.jsonl").exists():
        (out / "manifest.jsonl").unlink()
    if args.reset and (out / "crawl.log").exists():
        (out / "crawl.log").unlink()
    effective_mode = args.classifier or topic.classifier_config.get("mode") or "regex"
    out.mkdir(parents=True, exist_ok=True)
    resolver = _build_resolver_if_requested(out, getattr(args, "with_entities", False), print)
    crawler = SansadCrawler(
        topic,
        out,
        sleep=args.sleep,
        topic_path=args.topic,
        classifier_mode=effective_mode,
        resolver=resolver,
    )
    seen = crawler.load_seen()
    crawler.log(f"resume seen={len(seen)} topic={topic.name} download={not args.no_download}")
    added = 0
    if args.house in ("both", "ls"):
        added += crawler.crawl_ls(
            seen,
            from_date=args.from_date,
            to_date=args.to_date,
            qtype_filter=None if args.qtype == "both" else args.qtype,
            limit=args.limit,
            max_buckets=args.max_buckets,
            max_records=args.max_records,
            download=not args.no_download,
        )
    if args.house in ("both", "rs"):
        added += crawler.crawl_rs(
            seen,
            sessions=parse_session_range(args.sessions),
            from_date=args.from_date,
            to_date=args.to_date,
            qtype_filter=None if args.qtype == "both" else args.qtype,
            limit=args.limit,
            max_buckets=args.max_buckets,
            max_records=args.max_records,
            download=not args.no_download,
        )
    crawler.log(f"DONE added={added} total={len(seen)}")


def crawl_committees_cmd(args: argparse.Namespace) -> None:
    warn_deprecated_acquisition("crawl-committees", args)
    topic = load_topic(args.topic, classifier_override=args.classifier)
    out = Path(args.out)
    if args.reset and (out / "manifest.jsonl").exists():
        (out / "manifest.jsonl").unlink()
    if args.reset and (out / "crawl.log").exists():
        (out / "crawl.log").unlink()
    effective_mode = args.classifier or topic.classifier_config.get("mode") or "regex"
    crawler = CommitteeCrawler(
        topic,
        out,
        sleep=args.sleep,
        lok_sabha_no=args.lok_sabha_no,
        topic_path=args.topic,
        classifier_mode=effective_mode,
    )
    seen = crawler.load_seen()
    requested = _split_csv(args.committees)
    crawler.log(
        f"resume seen={len(seen)} topic={topic.name} ls={args.lok_sabha_no} "
        f"download={not args.no_download}"
    )
    added = 0
    if args.house in ("both", "ls"):
        added += crawler.crawl_ls(
            seen,
            committees=resolve_committees("ls", requested),
            from_date=args.from_date,
            to_date=args.to_date,
            max_records=args.max_records,
            download=not args.no_download,
        )
    if args.house in ("both", "rs"):
        added += crawler.crawl_rs(
            seen,
            committees=resolve_committees("rs", requested),
            from_date=args.from_date,
            to_date=args.to_date,
            max_records=args.max_records,
            download=not args.no_download,
        )
    if args.crawl_composition:
        if args.house in ("both", "ls"):
            crawler.crawl_composition("ls", resolve_committees("ls", requested))
        if args.house in ("both", "rs"):
            crawler.crawl_composition("rs", resolve_committees("rs", requested))
    crawler.log(f"DONE added={added} total={len(seen)}")


def crawl_bills_cmd(args: argparse.Namespace) -> None:
    warn_deprecated_acquisition("crawl-bills", args)
    # Lazy import: commoner_probe.bills ships in the probe's new-data-sources release, newer
    # than the committee/Q-A surface. Importing here (not at module top) keeps the rest of the
    # CLI working against an older probe — same approach as members in the entity resolver.
    from .bills import BillsProbe

    out = Path(args.out)
    if args.reset and (out / "manifest.jsonl").exists():
        (out / "manifest.jsonl").unlink()
    houses = [args.house] if args.house != "both" else ["ls", "rs"]
    probe = BillsProbe(
        out,
        sleep=args.sleep,
        houses=houses,
        bill_type=args.bill_type,
        **({"api_url": args.api_url} if args.api_url else {}),
    )
    records = probe.probe(max_records=args.max_records, dry_run=args.dry_run)
    if args.dry_run:
        print(f"DONE bills (dry-run): {len(records)} planning record(s), nothing written")
    else:
        print(f"DONE bills added={len(records)} -> {out}/manifest.jsonl")


def crawl_debates_cmd(args: argparse.Namespace) -> None:
    warn_deprecated_acquisition("crawl-debates", args)
    from .debates import DebateProbe  # lazy — see crawl_bills_cmd

    out = Path(args.out)
    if args.reset and (out / "manifest.jsonl").exists():
        (out / "manifest.jsonl").unlink()
    loksabhas = [int(x) for x in (_split_csv(args.loksabhas) or ["18"])]
    sessions = [int(x) for x in (_split_csv(args.sessions) or [])] or None
    probe = DebateProbe(
        out,
        sleep=args.sleep,
        loksabhas=loksabhas,
        sessions=sessions,
        from_date=args.from_date,
        to_date=args.to_date,
        **({"api_url": args.api_url} if args.api_url else {}),
    )
    records = probe.probe(
        max_records=args.max_records,
        download=args.download,
        dry_run=args.dry_run,
    )
    if args.dry_run:
        print(f"DONE debates (dry-run): {len(records)} candidate record(s), nothing written")
    else:
        print(f"DONE debates added={len(records)} -> {out}/manifest.jsonl")


def extract_answers_cmd(args: argparse.Namespace) -> None:
    out = Path(args.out)
    if not (out / "manifest.jsonl").exists():
        raise SystemExit(f"no manifest at {out}/manifest.jsonl — run 'crawl' first")
    extract_answers(out, refresh=args.refresh, log_fn=print)


def analyse_discourse_cmd(args: argparse.Namespace) -> None:
    out = Path(args.out)
    if not (out / "answers.jsonl").exists():
        raise SystemExit(
            f"no answers.jsonl at {out}/answers.jsonl — run 'extract-answers' first"
        )
    analyse_discourse(
        out,
        refresh=args.refresh,
        log_fn=print,
        llm_tier=args.llm_tier,
        llm_endpoint=args.llm_endpoint,
        llm_model=args.llm_model,
        llm_timeout_s=args.llm_timeout,
        llm_api_key=args.llm_api_key,
        llm_allow_private=not args.llm_block_private,
    )


def analyse_weights_cmd(args: argparse.Namespace) -> None:
    out = Path(args.out)
    if not (out / "analysis_discourse.jsonl").exists():
        raise SystemExit(
            f"no analysis_discourse.jsonl at {out}/analysis_discourse.jsonl — "
            f"run 'analyse-discourse' first"
        )
    compute_weights(out, topic_profile_path=args.topic, shrinkage_n0=args.shrinkage_n0, log_fn=print)


def extract_atr_linkage_cmd(args: argparse.Namespace) -> None:
    out = Path(args.out)
    if not (out / "manifest.jsonl").exists():
        raise SystemExit(f"no manifest at {out}/manifest.jsonl — run 'crawl-committees' first")
    extract_atr_linkages(out, log_fn=print)


def mp_summary_cmd(args: argparse.Namespace) -> None:
    out = Path(args.out)
    if not (out / "manifest.jsonl").exists():
        raise SystemExit(f"no manifest at {out}/manifest.jsonl — run 'crawl' first")
    topic_path = Path(args.topic) if args.topic else None
    write_mp_summary(out, topic_profile_path=topic_path, log_fn=print)


def analyse_ministry_cmd(args: argparse.Namespace) -> None:
    out = Path(args.out)
    if not (out / "manifest.jsonl").exists():
        raise SystemExit(f"no manifest at {out}/manifest.jsonl — run 'crawl' / 'crawl-committees' first")
    if not (out / "analysis_discourse.jsonl").exists():
        raise SystemExit(
            f"no analysis_discourse.jsonl at {out}/analysis_discourse.jsonl — "
            f"run 'analyse-discourse' first"
        )
    topic_path = Path(args.topic) if args.topic else None
    write_ministry_summary(out, topic_profile_path=topic_path, log_fn=print)


def mp_dossier_cmd(args: argparse.Namespace) -> None:
    out = Path(args.out)
    if not (out / "manifest.jsonl").exists():
        raise SystemExit(f"no manifest at {out}/manifest.jsonl — run 'crawl' first")
    if not args.entity_id and not args.name:
        raise SystemExit("either --entity-id or --name is required")
    topic_path = Path(args.topic) if args.topic else None
    build_mp_dossier(
        out,
        entity_id=args.entity_id,
        name=args.name,
        topic_profile_path=topic_path,
        log_fn=print,
    )


def ministry_dossier_cmd(args: argparse.Namespace) -> None:
    out = Path(args.out)
    if not (out / "manifest.jsonl").exists():
        raise SystemExit(f"no manifest at {out}/manifest.jsonl — run 'crawl' first")
    if not args.ministry:
        raise SystemExit("--ministry is required")
    topic_path = Path(args.topic) if args.topic else None
    build_ministry_dossier(
        out,
        ministry=args.ministry,
        topic_profile_path=topic_path,
        log_fn=print,
    )


def question_refine_cmd(args: argparse.Namespace) -> None:
    out = Path(args.out)
    if not (out / "manifest.jsonl").exists():
        raise SystemExit(f"no manifest at {out}/manifest.jsonl — run 'crawl' first")
    if not args.query:
        raise SystemExit("--query is required")
    build_question_refinement(
        out,
        query=args.query,
        llm_tier=args.llm_tier,
        endpoint=args.llm_endpoint,
        model=args.llm_model,
        timeout_s=args.llm_timeout,
        api_key=args.llm_api_key,
        allow_private=not args.llm_block_private,
        max_precedents=args.max_precedents,
        log_fn=print,
    )


def build_graph_cmd(args: argparse.Namespace) -> None:
    out = Path(args.out)
    if not out.is_dir():
        raise SystemExit(f"output directory does not exist: {out}")
    db_path = Path(args.db) if args.db else None
    build_graph(out, db_path=db_path, log_fn=print)


def parse_cmd(args: argparse.Namespace) -> None:
    topic = load_topic(args.topic, classifier_override=args.classifier)
    rows = parse_corpus(topic, Path(args.out), refresh_text=args.refresh_text)
    print(f"wrote analysis records={len(rows)}")


def export_cmd(args: argparse.Namespace) -> None:
    topic = load_topic(args.topic, classifier_override=args.classifier)
    out = Path(args.out)
    data = build_summary(topic, out, max_questions=args.max_questions)
    export_path = Path(args.export_path) if args.export_path else out / ("summary.js" if args.format == "js" else "summary.json")
    write_export(data, export_path, fmt=args.format, js_global=args.js_global)
    print(f"wrote {export_path}")


def export_glossary_cmd(args: argparse.Namespace) -> None:
    data = build_glossary()
    export_path = Path(args.export_path)
    write_export(data, export_path, fmt=args.format, js_global=args.js_global)
    print(f"wrote {export_path} ({len(data['labels'])} labels)")


def neva_crawl_cmd(args: argparse.Namespace) -> None:
    warn_deprecated_acquisition("neva-crawl", args)
    assembly_nos = [int(x.strip()) for x in args.assemblies.split(",") if x.strip()]
    crawler = NevaStateCrawler(
        args.portal,
        args.state_code,
        Path(args.out),
        sleep=args.sleep,
    )
    crawler.run(
        assembly_nos,
        download=not args.no_download,
        fetch_member_details=not args.no_member_details,
        sessions_limit=args.sessions_limit,
    )


# ---------------------------------------------------------------------------
# Domain-free commands.
#
# Everything above this line assumes a legislature. These five do not. They
# exist because an audit found the capability sitting here, importable only,
# while sibling repos rebuilt it: ten files across five repos strip honorifics
# by hand, and six of seven files that compute a grouped rate carry no
# small-denominator guard at all.
#
# A capability nobody can reach from a shell is a capability nobody uses.
# ---------------------------------------------------------------------------


def _finite(text: str) -> float:
    """Return the float in `text`, refusing nan and the infinities.

    A gate that cannot evaluate its input must not report ok. `nan` compares
    false against both ends of a range, so it passes every bound check, and
    `json.dumps` writes it as bare `NaN`, which no JSON parser must accept.
    """
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"{text!r} is not a finite number")
    return value


def _read_gate_rows(path: Path, *, allow_empty: bool = False) -> list[dict]:
    """Read a JSONL gate input, refusing anything the gate cannot evaluate.

    `textparse.read_jsonl` answers an absent file with an empty list and drops
    a malformed line without a word. Both are right for a corpus reader and
    wrong for a gate: a typo in the path then reads as a clean corpus, and the
    one overclaiming record can be the line that failed to parse.
    """
    if not path.exists():
        raise SystemExit(f"no such file: {path}")
    rows: list[dict] = []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise SystemExit(f"{path}:{number}: malformed JSON: {error}")
            if not isinstance(row, dict):
                raise SystemExit(f"{path}:{number}: line is not a JSON object")
            rows.append(row)
    if not rows and not allow_empty:
        raise SystemExit(f"{path}: no rows to check")
    return rows


def normalize_names_cmd(args: argparse.Namespace) -> None:
    from .names import normalize_name, slugify

    extra = _split_csv(args.extra_honorifics) or None
    render = slugify if args.slug else normalize_name
    source = Path(args.file).read_text().splitlines() if args.file else sys.stdin.read().splitlines()
    for line in source:
        if line.strip():
            print(render(line, extra_honorifics=extra))


def check_pooling_cmd(args: argparse.Namespace) -> None:
    from .inference_gates import build_pooling_verdict

    for flag, value in (("--pooled", args.pooled), ("--tolerance", args.tolerance)):
        if not math.isfinite(value):
            raise SystemExit(f"check-pooling: {flag} is not a finite number")
    try:
        strata = [_finite(x) for x in _split_csv(args.strata) or []]
    except ValueError as error:
        raise SystemExit(f"check-pooling: --strata: {error}")
    if not strata:
        raise SystemExit("check-pooling: --strata names no value")
    verdict = build_pooling_verdict(args.pooled, strata, tolerance=args.tolerance)
    print(json.dumps({"ok": verdict.ok, "reason": verdict.reason, **verdict.detail}, indent=2))
    if not verdict.ok:
        raise SystemExit(1)


def check_units_cmd(args: argparse.Namespace) -> None:
    from .inference_gates import build_unit_verdict

    verdict = build_unit_verdict(_read_gate_rows(Path(args.file)), unit_key=args.unit_key)
    print(json.dumps({"ok": verdict.ok, "reason": verdict.reason, **verdict.detail}, indent=2))
    if not verdict.ok:
        raise SystemExit(1)


def _emit_verdict(verdict) -> None:
    print(json.dumps({"ok": verdict.ok, "reason": verdict.reason, **verdict.detail}, indent=2))
    if not verdict.ok:
        raise SystemExit(1)


def check_coverage_cmd(args: argparse.Namespace) -> None:
    from .inference_gates import build_coverage_verdict

    if not math.isfinite(args.min_share) or args.min_share < 0.0 or args.min_share > 1.0:
        raise SystemExit("check-coverage: --min-share must be a finite number in [0.0, 1.0]")
    if args.max_spread is not None and (not math.isfinite(args.max_spread) or args.max_spread < 0.0):
        raise SystemExit("check-coverage: --max-spread must be a non-negative finite number")
    rows = _read_gate_rows(Path(args.file))
    verdict = build_coverage_verdict(
        rows,
        stratum_key=args.stratum_key,
        found_key=args.found_key,
        expected_key=args.expected_key,
        min_share=args.min_share,
        max_spread=args.max_spread,
    )
    _emit_verdict(verdict)


def check_exclusion_cmd(args: argparse.Namespace) -> None:
    from .inference_gates import build_exclusion_verdict

    if not math.isfinite(args.tolerance) or args.tolerance < 0.0:
        raise SystemExit("check-exclusion: --tolerance must be a non-negative finite number")
    if args.max_abs_shift is not None and (
        not math.isfinite(args.max_abs_shift) or args.max_abs_shift < 0.0
    ):
        raise SystemExit("check-exclusion: --max-abs-shift must be a non-negative finite number")
    kept = _read_gate_rows(Path(args.kept))
    dropped = _read_gate_rows(Path(args.dropped), allow_empty=True)
    verdict = build_exclusion_verdict(
        kept,
        dropped,
        measure_key=args.measure_key,
        tolerance=args.tolerance,
        max_abs_shift=args.max_abs_shift,
        expected_bound=args.expected_bound,
        allow_missing=args.allow_missing,
    )
    _emit_verdict(verdict)


def check_variable_cmd(args: argparse.Namespace) -> None:
    from .inference_gates import build_instrument_verdict

    if not math.isfinite(args.max_withheld_share) or args.max_withheld_share < 0.0 or args.max_withheld_share > 1.0:
        raise SystemExit("check-variable: --max-withheld-share must be a finite number in [0.0, 1.0]")
    if args.file and args.wave:
        raise SystemExit("check-variable: pass FILE with --wave-key or --wave NAME=FILE, not both")
    if not args.file and not args.wave:
        raise SystemExit("check-variable: pass FILE with --wave-key or at least one --wave NAME=FILE")

    waves: dict[str, list[dict]] = {}
    if args.file:
        if not args.wave_key or not args.wave_key.strip():
            raise SystemExit("check-variable: --wave-key is required when passing FILE")
        rows = _read_gate_rows(Path(args.file))
        for idx, row in enumerate(rows, start=1):
            wave_val = row.get(args.wave_key)
            if wave_val is None or (isinstance(wave_val, str) and not wave_val.strip()):
                raise SystemExit(
                    f"check-variable: {args.file}: row {idx} lacks a non-empty {args.wave_key!r}"
                )
            waves.setdefault(str(wave_val).strip(), []).append(row)
    else:
        for spec in args.wave:
            name, sep, path_str = spec.partition("=")
            if not sep or not name.strip() or not path_str.strip():
                raise SystemExit(f"check-variable: invalid --wave {spec!r}; expected NAME=FILE")
            wave_name = name.strip()
            if wave_name in waves:
                raise SystemExit(f"check-variable: duplicate --wave {wave_name!r}")
            waves[wave_name] = _read_gate_rows(Path(path_str.strip()), allow_empty=True)

    verdict = build_instrument_verdict(
        waves,
        variable=args.variable,
        required_waves=_split_csv(args.required_waves),
        max_withheld_share=args.max_withheld_share,
    )
    _emit_verdict(verdict)


def check_vintage_cmd(args: argparse.Namespace) -> None:
    from .inference_gates import FrameVintage, build_vintage_verdict

    if args.max_gap_years < 0:
        raise SystemExit("check-vintage: --max-gap-years must be a non-negative integer")
    if args.file and args.frame:
        raise SystemExit("check-vintage: pass FILE or --frame NAME=VINTAGE[@BOUNDARY], not both")
    if not args.file and not args.frame:
        raise SystemExit("check-vintage: pass FILE or repeated --frame NAME=VINTAGE[@BOUNDARY]")

    frames: list[FrameVintage | dict] = []
    if args.file:
        frames = _read_gate_rows(Path(args.file))
    else:
        for spec in args.frame:
            name, sep, rest = spec.partition("=")
            if not sep or not name.strip() or not rest.strip():
                raise SystemExit(
                    f"check-vintage: invalid --frame {spec!r}; expected NAME=VINTAGE[@BOUNDARY]"
                )
            boundary: str | None = None
            vintage = rest.strip()
            if "@" in vintage:
                vintage_part, _, boundary_part = vintage.partition("@")
                if not vintage_part.strip() or not boundary_part.strip():
                    raise SystemExit(
                        f"check-vintage: invalid --frame {spec!r}; expected NAME=VINTAGE[@BOUNDARY]"
                    )
                vintage = vintage_part.strip()
                boundary = boundary_part.strip()
            frames.append(FrameVintage(name=name.strip(), vintage=vintage, boundary=boundary))

    verdict = build_vintage_verdict(
        frames,
        max_gap_years=args.max_gap_years,
        breaks=_split_csv(args.breaks) or (),
        require_same_boundary=not args.allow_different_boundaries,
    )
    _emit_verdict(verdict)


def check_claims_cmd(args: argparse.Namespace) -> None:
    from .staging import unsupported_claims

    bad = unsupported_claims(_read_gate_rows(Path(args.file)))
    print(json.dumps({"ok": not bad, "unsupported": bad, "count": len(bad)}, indent=2))
    if bad:
        raise SystemExit(1)


def merge_fragments_cmd(args: argparse.Namespace) -> None:
    from .fragment_merge import collect, reconcile
    from .textparse import read_jsonl

    fragments = [read_jsonl(Path(f)) for f in args.fragments]
    rows, repeats = collect(fragments)
    target = {r["key"]: r.get("letters", []) for r in read_jsonl(Path(args.target))}
    result = reconcile(target, rows)
    print(result.summary(), file=sys.stderr)
    if repeats:
        print(f"repeated keys: {json.dumps(repeats)}", file=sys.stderr)
    payload = {
        "accepted": result.accepted,
        "unlabelled": list(result.unlabelled),
        "partial": {k: list(v) for k, v in result.partial.items()},
        "invented": {k: list(v) for k, v in result.invented.items()},
        "conflicted": list(result.conflicted),
        "orphan": list(result.orphan),
        "redo": list(result.redo),
        "repeatedKeys": repeats,
    }
    if args.out:
        Path(args.out).write_text(json.dumps(payload, indent=2))
    else:
        print(json.dumps(payload, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="commoner-analyse")
    sub = parser.add_subparsers(dest="command", required=True)

    crawl = sub.add_parser("crawl")
    crawl.add_argument("--topic", required=True, help="Path to topic profile JSON")
    crawl.add_argument("--classifier", choices=["regex", "embeddings", "llm", "ensemble"], help="Override profile classifier mode")
    crawl.add_argument("--out", required=True, help="Output corpus directory")
    crawl.add_argument("--house", choices=["both", "ls", "rs"], default="both")
    crawl.add_argument("--from-date")
    crawl.add_argument("--to-date")
    crawl.add_argument(
        "--qtype",
        choices=["both", "starred", "unstarred"],
        default="both",
        help="Filter to starred or unstarred questions at crawl time.",
    )
    crawl.add_argument("--sessions", default="1-267", help="Rajya Sabha sessions, e.g. 230-267")
    crawl.add_argument("--limit", type=int, help="Max raw API records per bucket")
    crawl.add_argument("--max-buckets", type=int, help="Smoke-test brake: first N search/ministry buckets")
    crawl.add_argument("--max-records", type=int, help="Smoke-test brake: stop after N new records per house crawl")
    crawl.add_argument("--sleep", type=float, default=0.25)
    crawl.add_argument("--no-download", action="store_true")
    crawl.add_argument("--reset", action="store_true")
    crawl.add_argument(
        "--with-entities",
        action="store_true",
        help=(
            "Resolve asker names to stable entity_ids. First run fetches MP "
            "rosters from sansad.in and populates entities/people.jsonl + "
            "entities/mp_memberships.jsonl; subsequent runs reuse the local "
            "store. Without this flag, asker_entity_ids on every record are "
            "all None (schema commitment intact, resolution skipped)."
        ),
    )
    crawl.set_defaults(func=crawl_cmd)

    cc = sub.add_parser("crawl-committees", help="Crawl standing-committee reports")
    cc.add_argument("--topic", required=True, help="Path to topic profile JSON")
    cc.add_argument("--classifier", choices=["regex", "embeddings", "llm", "ensemble"], help="Override profile classifier mode")
    cc.add_argument("--out", required=True, help="Output corpus directory")
    cc.add_argument("--house", choices=["both", "ls", "rs"], default="both")
    cc.add_argument("--committees", help="Comma-separated committee slugs; default = all for the chosen house(s)")
    cc.add_argument("--lok-sabha-no", type=int, default=18, help="Lok Sabha number for LS reports (default 18)")
    cc.add_argument("--from-date")
    cc.add_argument("--to-date")
    cc.add_argument("--max-records", type=int, help="Smoke-test brake: stop after N new records per house crawl")
    cc.add_argument("--sleep", type=float, default=0.25)
    cc.add_argument("--no-download", action="store_true")
    cc.add_argument("--crawl-composition", action="store_true", help="Fetch and save committee member lists")
    cc.add_argument("--reset", action="store_true")
    cc.set_defaults(func=crawl_committees_cmd)

    cb = sub.add_parser(
        "crawl-bills",
        help="Crawl sansad.in bills/legislation (acquisition delegated to commoner-probe)",
    )
    cb.add_argument("--out", required=True, help="Output corpus directory")
    cb.add_argument("--house", choices=["both", "ls", "rs"], default="both")
    cb.add_argument(
        "--bill-type",
        default="",
        help="Filter by bill type, e.g. 'Government' or 'Private Member'; default = all types",
    )
    cb.add_argument("--max-records", type=int, help="Smoke-test brake: stop after N new records per house")
    cb.add_argument("--api-url", help="Override the bills API base URL")
    cb.add_argument("--sleep", type=float, default=0.5)
    cb.add_argument("--reset", action="store_true")
    cb.add_argument("--dry-run", action="store_true", help="Emit one planning record per house without fetching")
    cb.set_defaults(func=crawl_bills_cmd)

    cd = sub.add_parser(
        "crawl-debates",
        help="Crawl Lok Sabha per-day floor-debate transcript PDFs (delegated to commoner-probe)",
    )
    cd.add_argument("--out", required=True, help="Output corpus directory")
    cd.add_argument("--loksabhas", default="18", help="Comma-separated Lok Sabha numbers, e.g. 17,18")
    cd.add_argument("--sessions", help="Comma-separated session numbers; default = all")
    cd.add_argument("--from-date", help="ISO date lower bound (YYYY-MM-DD)")
    cd.add_argument("--to-date", help="ISO date upper bound (YYYY-MM-DD)")
    cd.add_argument("--max-records", type=int, help="Smoke-test brake: stop after N new records per Lok Sabha")
    cd.add_argument("--download", action="store_true", help="Download each day's transcript PDF (+ sha256)")
    cd.add_argument("--api-url", help="Override the debate API base URL")
    cd.add_argument("--sleep", type=float, default=0.5)
    cd.add_argument("--reset", action="store_true")
    cd.add_argument("--dry-run", action="store_true", help="List candidate sitting dates without fetching per-day PDFs")
    cd.set_defaults(func=crawl_debates_cmd)

    extract = sub.add_parser(
        "extract-answers",
        help="Extract structured (question/answer) and (recommendation/response) pairs from PDFs into answers.jsonl",
    )
    extract.add_argument("--out", required=True, help="Corpus directory containing manifest.jsonl + downloaded PDFs")
    extract.add_argument("--refresh", action="store_true", help="Force re-extraction even if answers.jsonl exists")
    extract.set_defaults(func=extract_answers_cmd)

    analyse = sub.add_parser(
        "analyse-discourse",
        help=(
            "Classify ministry responses by political function "
            "(ACCEPTED/DEFLECTED/ABSORBED/REJECTED/SUBSTITUTED/DATA_WITHHELD/"
            "SCOPE_NARROWED/CIRCULAR_REFERENCE/FACTUAL_DISCLOSURE) into "
            "analysis_discourse.jsonl. Use --llm-tier to pass UNCLASSIFIED "
            "records to a local Ollama model as a second-pass classifier."
        ),
    )
    analyse.add_argument("--out", required=True, help="Corpus directory containing answers.jsonl")
    analyse.add_argument("--refresh", action="store_true")
    analyse.add_argument(
        "--llm-tier",
        action="store_true",
        help=(
            "Enable LLM second-pass for UNCLASSIFIED records. Requires a "
            "running Ollama instance at --llm-endpoint (default "
            "http://localhost:11434/v1)."
        ),
    )
    analyse.add_argument(
        "--llm-endpoint",
        default="http://localhost:11434/v1",
        help="OpenAI-compatible chat completions base URL (default: Ollama localhost).",
    )
    analyse.add_argument(
        "--llm-model",
        default="qwen2.5:7b",
        help="Model name for the LLM tier (default: qwen2.5:7b).",
    )
    analyse.add_argument(
        "--llm-timeout",
        type=float,
        default=30.0,
        help="HTTP timeout in seconds for each LLM request (default: 30).",
    )
    analyse.add_argument(
        "--llm-api-key",
        default=None,
        help=(
            "Bearer token for the LLM endpoint. Use 'env:VAR_NAME' to read "
            "from an environment variable (recommended). Default: no auth "
            "header sent (correct for local Ollama)."
        ),
    )
    analyse.add_argument(
        "--llm-block-private",
        action="store_true",
        help=(
            "Reject loopback / private / link-local LLM endpoint hosts. "
            "Use this for hardened deployments where the LLM tier should "
            "only call out to public/managed endpoints. Default: allowed "
            "so local Ollama works zero-config."
        ),
    )
    analyse.set_defaults(func=analyse_discourse_cmd)

    weights = sub.add_parser(
        "analyse-weights",
        help=(
            "Compute per-person and per-party weights from "
            "analysis_discourse.jsonl + entities/. Writes "
            "weights/{person,party}_topic.jsonl with full lineage."
        ),
    )
    weights.add_argument("--out", required=True, help="Corpus directory")
    weights.add_argument("--topic", required=True, help="Topic profile JSON (for topic_hash provenance)")
    weights.add_argument(
        "--shrinkage-n0",
        type=float,
        default=10.0,
        help=(
            "Bayesian shrinkage strength: pseudo-count of the party prior "
            "in the posterior. Default 10. Higher = more conservative for "
            "small samples (more pull toward party average). 0 = no shrinkage."
        ),
    )
    weights.set_defaults(func=analyse_weights_cmd)

    atr_link = sub.add_parser(
        "extract-atr-linkage",
        help=(
            "For every Action Taken Report in manifest.jsonl, parse the title "
            "to find the original report it cites. Writes atr_linkage.jsonl with "
            "atr_no -> referenced_report_no mappings."
        ),
    )
    atr_link.add_argument("--out", required=True, help="Corpus directory containing manifest.jsonl")
    atr_link.set_defaults(func=extract_atr_linkage_cmd)

    bg = sub.add_parser(
        "build-graph",
        help=(
            "Ingest pipeline outputs (answers.jsonl, analysis_discourse.jsonl, "
            "entities/people.jsonl, atr_linkage.jsonl) into a single SQLite "
            "database for fast cross-file queries. Writes graph.db by default. "
            "Rebuild is skipped automatically if inputs haven't changed."
        ),
    )
    bg.add_argument("--out", required=True, help="Corpus directory containing pipeline outputs")
    bg.add_argument("--db", help="Path for the SQLite database (default: <out>/graph.db)")
    bg.set_defaults(func=build_graph_cmd)

    mp_sum = sub.add_parser(
        "mp-summary",
        help=(
            "Aggregate per-MP question count + ministries asked + response-label "
            "distribution from manifest.jsonl + analysis_discourse.jsonl. "
            "Writes mp_summary.jsonl."
        ),
    )
    mp_sum.add_argument("--out", required=True, help="Corpus directory")
    mp_sum.add_argument(
        "--topic",
        help="Topic profile JSON (for topic_hash provenance on each row).",
    )
    mp_sum.set_defaults(func=mp_summary_cmd)

    min_sum = sub.add_parser(
        "analyse-ministry",
        help=(
            "Aggregate per-ministry (Q/A) and per-committee (committee reports) "
            "response patterns: total records, label distribution, evasion rate, "
            "per-evasion-label share, and rejected recommendation keys. "
            "Writes ministry_summary_qa.jsonl + ministry_summary_committee.jsonl."
        ),
    )
    min_sum.add_argument("--out", required=True, help="Corpus directory")
    min_sum.add_argument(
        "--topic",
        help="Topic profile JSON (for topic_hash provenance on each row).",
    )
    min_sum.set_defaults(func=analyse_ministry_cmd)

    dossier = sub.add_parser(
        "mp-dossier",
        help=(
            "Generate a Markdown briefing for a single MP — every question "
            "they asked in the corpus, grouped by topic, with response-label "
            "distribution and excerpts of evasion text. Reads structured "
            "fields from answers.jsonl (v0.6.5+) and discourse labels from "
            "analysis_discourse.jsonl. Output: mp_dossiers/<slug>.md"
        ),
    )
    dossier.add_argument("--out", required=True, help="Corpus directory")
    dossier.add_argument(
        "--entity-id",
        help="Stable entity_id from entities/people.jsonl (preferred when known).",
    )
    dossier.add_argument(
        "--name",
        help="Loose-match MP name (case-insensitive substring; surname-aware).",
    )
    dossier.add_argument(
        "--topic",
        help="Topic profile JSON (recorded in dossier provenance).",
    )
    dossier.set_defaults(func=mp_dossier_cmd)

    ministry_dossier = sub.add_parser(
        "ministry-dossier",
        help=(
            "Generate a Markdown briefing for one ministry — every QA record "
            "addressed to that ministry in the corpus, grouped by topic, "
            "with question-type counts, answering-minister distribution, and "
            "response-label excerpts. Output: ministry_dossiers/<slug>.md"
        ),
    )
    ministry_dossier.add_argument("--out", required=True, help="Corpus directory")
    ministry_dossier.add_argument(
        "--ministry",
        required=True,
        help="Ministry name or loose fragment (case-insensitive substring match).",
    )
    ministry_dossier.add_argument(
        "--topic",
        help="Topic profile JSON (recorded in dossier provenance).",
    )
    ministry_dossier.set_defaults(func=ministry_dossier_cmd)

    question_refine = sub.add_parser(
        "question-refine",
        help=(
            "Refine a rough parliamentary research prompt into a structured "
            "draft with parsed facets, answer-style risk, and corpus precedents. "
            "Writes question_refinements/<slug>.md and .json."
        ),
    )
    question_refine.add_argument("--out", required=True, help="Corpus directory")
    question_refine.add_argument("--query", required=True, help="Free-text research prompt")
    question_refine.add_argument(
        "--max-precedents",
        type=int,
        default=5,
        help="Maximum precedents to surface in the refinement bundle.",
    )
    question_refine.add_argument(
        "--llm-tier",
        action="store_true",
        help="Enable LLM fallback for ambiguous facet parsing.",
    )
    question_refine.add_argument(
        "--llm-endpoint",
        default="http://localhost:11434/v1",
        help="OpenAI-compatible chat completions base URL (default: Ollama localhost).",
    )
    question_refine.add_argument(
        "--llm-model",
        default="qwen2.5:7b",
        help="Model name for the LLM tier (default: qwen2.5:7b).",
    )
    question_refine.add_argument(
        "--llm-timeout",
        type=float,
        default=30.0,
        help="HTTP timeout in seconds for each LLM request (default: 30).",
    )
    question_refine.add_argument(
        "--llm-api-key",
        default=None,
        help=(
            "Bearer token for the LLM endpoint. Use 'env:VAR_NAME' to read "
            "from an environment variable (recommended). Default: no auth "
            "header sent (correct for local Ollama)."
        ),
    )
    question_refine.add_argument(
        "--llm-block-private",
        action="store_true",
        help=(
            "Reject loopback / private / link-local LLM endpoint hosts. "
            "Use this for hardened deployments where the LLM tier should "
            "only call out to public/managed endpoints. Default: allowed "
            "so local Ollama works zero-config."
        ),
    )
    question_refine.set_defaults(func=question_refine_cmd)

    parse = sub.add_parser("parse")
    parse.add_argument("--topic", required=True)
    parse.add_argument("--classifier", choices=["regex", "embeddings", "llm", "ensemble"], help="Override profile classifier mode")
    parse.add_argument("--out", required=True)
    parse.add_argument("--refresh-text", action="store_true")
    parse.set_defaults(func=parse_cmd)

    export = sub.add_parser("export")
    export.add_argument("--topic", required=True)
    export.add_argument("--classifier", choices=["regex", "embeddings", "llm", "ensemble"], help="Override profile classifier mode")
    export.add_argument("--out", required=True)
    export.add_argument("--format", choices=["json", "js"], default="json")
    export.add_argument("--export-path")
    export.add_argument("--js-global", default="SANSAD_TOPIC_DATA")
    export.add_argument("--max-questions", type=int, default=25)
    export.set_defaults(func=export_cmd)

    export_glossary = sub.add_parser(
        "export-glossary",
        help=(
            "Write the discourse label taxonomy (label, description, "
            "substantive/evasive/unclassified function) as a standalone "
            "JSON/JS artifact, corpus-independent, for consumers across a "
            "licensing boundary that can't import this package directly."
        ),
    )
    export_glossary.add_argument("--export-path", required=True)
    export_glossary.add_argument("--format", choices=["json", "js"], default="json")
    export_glossary.add_argument("--js-global", default="COMMONER_ANALYSE_DISCOURSE_GLOSSARY")
    export_glossary.set_defaults(func=export_glossary_cmd)

    neva = sub.add_parser(
        "neva-crawl",
        help=(
            "Crawl a NeVA (National e-Vidhan Application) state assembly portal. "
            "Fetches questions, members, and papers to be laid."
        ),
    )
    neva.add_argument("--portal", required=True, help="Portal subdomain, e.g. 'gujarat'")
    neva.add_argument("--state-code", required=True, help="CMS two-letter code, e.g. 'GJ'")
    neva.add_argument("--assemblies", required=True, help="Comma-separated assembly numbers, e.g. '15' or '14,15'")
    neva.add_argument("--out", required=True, help="Output directory")
    neva.add_argument("--sleep", type=float, default=0.5, help="Seconds between requests (default 0.5)")
    neva.add_argument("--no-download", action="store_true", help="Skip PDF downloads")
    neva.add_argument("--no-member-details", action="store_true", help="Skip per-member detail page fetches")
    neva.add_argument("--sessions-limit", type=int, help="Smoke-test: stop after N sessions per assembly")
    neva.set_defaults(func=neva_crawl_cmd)

    # --- domain-free commands (see the block above the handlers) ---

    nn = sub.add_parser(
        "normalize-names",
        help="Canonical name keys, one per line, from a file or stdin",
        description=(
            "Reads one name per line and writes its canonical form. The token "
            "sort makes the key order-independent, so 'P V Joshi' and "
            "'Joshi P V' collapse to one key and a join stops dropping rows."
        ),
    )
    nn.add_argument("--file", help="Input file, one name per line (default: stdin)")
    nn.add_argument("--slug", action="store_true", help="Emit a URL-safe slug, preserving word order")
    nn.add_argument("--extra-honorifics", help="Comma-separated extra honorifics to strip")
    nn.set_defaults(func=normalize_names_cmd)

    cp = sub.add_parser(
        "check-pooling",
        help="Refuse a pooled statistic that falls outside its stratum range",
        description=(
            "Inference gate 2. If the pooled figure sits outside the range of "
            "the stratum figures, the pooling is invalid. Exits non-zero on a "
            "refusal, so a pipeline stops instead of publishing."
        ),
    )
    cp.add_argument("--pooled", type=float, required=True)
    cp.add_argument("--strata", required=True, help="Comma-separated stratum values")
    cp.add_argument("--tolerance", type=float, default=0.0, help="Widen the range for rounding only")
    cp.set_defaults(func=check_pooling_cmd)

    cu = sub.add_parser(
        "check-units",
        help="Refuse a per-unit rate computed over rows that are not units",
        description=(
            "Inference gate 4. Reports rows, distinct units, multi-part units "
            "and unattributed rows. Exits non-zero on a refusal."
        ),
    )
    cu.add_argument("file", help="JSONL file, one row per line")
    cu.add_argument("--unit-key", required=True, help="Field naming the unit, e.g. 'shrid2'")
    cu.set_defaults(func=check_units_cmd)

    ccov = sub.add_parser(
        "check-coverage",
        help="Refuse pooling across strata with uneven extraction completeness",
        description=(
            "Inference gate 1. Refuses if any stratum falls below --min-share, "
            "spread exceeds --max-spread, or stratum counts are missing/invalid. "
            "Exits non-zero on a refusal."
        ),
    )
    ccov.add_argument("file", help="JSONL file of per-stratum completeness rows")
    ccov.add_argument("--stratum-key", required=True, help="Field naming the stratum, e.g. 'district'")
    ccov.add_argument("--found-key", default="found", help="Field with observed count (default: found)")
    ccov.add_argument("--expected-key", default="expected", help="Field with expected count (default: expected)")
    ccov.add_argument("--min-share", type=float, default=0.8, help="Minimum found/expected share per stratum (default: 0.8)")
    ccov.add_argument("--max-spread", type=float, default=None, help="Maximum allowed spread across strata")
    ccov.set_defaults(func=check_coverage_cmd)

    cexc = sub.add_parser(
        "check-exclusion",
        help="Measure whether join-dropped rows bias the kept estimate",
        description=(
            "Inference gate 3. Compares kept vs join-dropped rows on --measure-key "
            "and reports whether kept is a lower_bound, upper_bound, or neutral. "
            "Exits non-zero on refusal."
        ),
    )
    cexc.add_argument("--kept", required=True, help="JSONL file of kept rows")
    cexc.add_argument("--dropped", required=True, help="JSONL file of join-dropped rows")
    cexc.add_argument("--measure-key", required=True, help="Numeric or boolean outcome field")
    cexc.add_argument("--tolerance", type=float, default=0.0, help="Deadband around zero mean delta (default: 0.0)")
    cexc.add_argument("--max-abs-shift", type=float, default=None, help="Maximum allowed |combined_mean - kept_mean|")
    cexc.add_argument(
        "--expected-bound",
        choices=("lower_bound", "upper_bound", "neutral"),
        default=None,
        help="Expected direction of bias (lower_bound, upper_bound, or neutral)",
    )
    cexc.add_argument("--allow-missing", action="store_true", help="Allow unmeasured rows if at least one row is measured")
    cexc.set_defaults(func=check_exclusion_cmd)

    cvar = sub.add_parser(
        "check-variable",
        help="Distinguish not_asked from asked_zero and asked_withheld across waves",
        description=(
            "Inference gate 5. Reads a stacked JSONL file with --wave-key or "
            "repeated --wave NAME=FILE pairs, and refuses when a variable is "
            "not_asked or withheld above --max-withheld-share."
        ),
    )
    cvar.add_argument("file", nargs="?", help="Optional stacked JSONL file (requires --wave-key)")
    cvar.add_argument("--variable", required=True, help="Variable name to audit across waves")
    cvar.add_argument("--wave-key", help="Field naming the wave in FILE")
    cvar.add_argument("--wave", action="append", default=[], help="Wave input as NAME=FILE (repeatable)")
    cvar.add_argument("--required-waves", help="Comma-separated wave names that must all be present")
    cvar.add_argument("--max-withheld-share", type=float, default=0.0, help="Maximum allowed withheld share per wave (default: 0.0)")
    cvar.set_defaults(func=check_variable_cmd)

    cvin = sub.add_parser(
        "check-vintage",
        help="Refuse silent cross-vintage, cross-break, or cross-boundary joins",
        description=(
            "Inference gate 6. Reads a JSONL file of {name, vintage[, boundary]} rows "
            "or repeated --frame NAME=VINTAGE[@BOUNDARY] flags. Exits non-zero on refusal."
        ),
    )
    cvin.add_argument("file", nargs="?", help="Optional JSONL file of frame vintage records")
    cvin.add_argument("--frame", action="append", default=[], help="Frame spec as NAME=VINTAGE[@BOUNDARY] (repeatable)")
    cvin.add_argument("--max-gap-years", type=int, default=0, help="Maximum allowed gap in years (default: 0)")
    cvin.add_argument("--breaks", help="Comma-separated structural-break years/vintages")
    cvin.add_argument("--allow-different-boundaries", action="store_true", help="Do not require matching boundary labels")
    cvin.set_defaults(func=check_vintage_cmd)

    ck = sub.add_parser(
        "check-claims",
        help="Name any staged record whose split flag its fields do not support",
        description=(
            "Run against a staging file before reading it. A file that claims "
            "a split it cannot show is worse than one admitting it has only "
            "the full text. Exits non-zero when any record overclaims."
        ),
    )
    ck.add_argument("file", help="Staging JSONL file")
    ck.set_defaults(func=check_claims_cmd)

    mf = sub.add_parser(
        "merge-fragments",
        help="Reconcile labelling fragments by key, never by position",
        description=(
            "Merges fragment files a fleet of workers wrote back. A "
            "disagreeing repeat becomes a conflict rather than letting the "
            "last file read win. Sorts every target key into accepted, "
            "partial, invented, conflicted, orphan or unlabelled."
        ),
    )
    mf.add_argument("fragments", nargs="+", help="Fragment JSONL files")
    mf.add_argument("--target", required=True, help="JSONL of {key, letters[]} recomputed from the corpus")
    mf.add_argument("--out", help="Write the reconciliation here (default: stdout)")
    mf.set_defaults(func=merge_fragments_cmd)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)
