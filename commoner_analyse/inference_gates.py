"""Checks that decide whether an aggregate is entitled to exist.

``aggregations.py`` computes numbers. Nothing here computes one. Each gate
answers a prior question: may this number be quoted at all?

The defect class is not a crash and not a null. It is **a plausible figure that
passes every consistency check and is wrong**. Every gate below was specified
against real failures of that kind, in which a pooled rate, a distance gap, a
panel trend, or a joined frame came back confident and wrong.

All six callable gates from REQ-0055 ship here as pure functions over
caller-supplied frames with zero I/O:

* **Gate 1, coverage across strata.** Refuse pooling across strata with uneven
  extraction completeness.
* **Gate 2, pooled versus stratified.** If the pooled statistic falls outside
  the range of the stratum statistics, the pooling is invalid.
* **Gate 3, exclusion direction.** Measure whether join-dropped rows make the
  kept estimate a conservative floor, an overestimate, or unmeasured.
* **Gate 4, the unit is not the row.** A row is not the thing you are counting
  until you have checked that it is.
* **Gate 5, instrument silence.** Distinguish ``not_asked`` from
  ``asked_zero`` and ``asked_withheld`` across panel waves.
* **Gate 6, vintage and boundary compatibility.** Refuse silent cross-vintage,
  cross-break, or cross-boundary joins.

**Gate 7, the same-frame control, is a study design and has no callable.** It
belongs beside the gates rather than in them, so it is written here instead.
When an instrument is known to under-collect, do not look for a better
instrument first. Look for two groups the biased source names *in the same
document, in the same place, on the same day*. Both then carry identical
extraction bias, so the absolute rate of either is meaningless while the
difference between them is readable. A biased instrument plus a controlled
contrast beats waiting for a clean instrument.
"""

from __future__ import annotations

import datetime as _dt
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence


class InferenceGateError(AssertionError):
    """A gate refused. The message carries the reason, not a stack trace."""


@dataclass(frozen=True)
class Verdict:
    """Whether a number may be quoted, and why not when it may not.

    ``detail`` carries the counts a caller needs to write the caveat, so a
    failing gate does not force a second pass over the same frame.
    """

    ok: bool
    reason: str
    detail: dict[str, Any] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return self.ok


@dataclass(frozen=True)
class FrameVintage:
    """Vintage and spatial-boundary declaration for one joined frame."""

    name: str
    vintage: str | int | None
    boundary: str | None = None


def _is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _as_measure_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if _is_finite_number(value):
        return float(value)
    return None


def _parse_vintage_year(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            return None
        if isinstance(value, float) and not value.is_integer():
            return None
        year = int(value)
        return year if 1000 <= year <= 9999 else None
    if not isinstance(value, str):
        return None

    text = re.sub(r"^fy\s*", "", value.strip(), flags=re.IGNORECASE)
    if re.fullmatch(r"\d{4}", text):
        year = int(text)
        return year if 1000 <= year <= 9999 else None

    short_fy = re.fullmatch(r"(\d{4})-(\d{2})", text)
    if short_fy:
        start = int(short_fy.group(1))
        yy = int(short_fy.group(2))
        if 1000 <= start <= 9999 and (start + 1) % 100 == yy:
            return start
        return None

    long_fy = re.fullmatch(r"(\d{4})-(\d{4})", text)
    if long_fy:
        start = int(long_fy.group(1))
        end = int(long_fy.group(2))
        if 1000 <= start <= 9999 and end == start + 1:
            return start
        return None

    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return _dt.date.fromisoformat(text).year
        except ValueError:
            return None
    return None


# ---------------------------------------------------------------------------
# Gate 1 — Coverage across strata
# ---------------------------------------------------------------------------


def build_coverage_verdict(
    rows: Iterable[Mapping[str, Any]],
    *,
    stratum_key: str,
    found_key: str = "found",
    expected_key: str = "expected",
    min_share: float = 0.8,
    max_spread: float | None = None,
) -> Verdict:
    """Gate 1 — refuse pooling across strata with uneven completeness.

    A half-complete sweep skews a pooled rate toward whichever strata were
    captured, producing Simpson's paradox without raising an error.
    """
    if not isinstance(stratum_key, str) or not stratum_key.strip():
        return Verdict(False, "stratum_key must be a non-empty string")
    if not _is_finite_number(min_share) or min_share < 0.0 or min_share > 1.0:
        return Verdict(False, "min_share must be a finite number in [0.0, 1.0]")
    if max_spread is not None and (not _is_finite_number(max_spread) or max_spread < 0.0):
        return Verdict(False, "max_spread must be a non-negative finite number")

    seen: set[str] = set()
    duplicates: set[str] = set()
    invalid: list[str] = []
    over_complete: list[str] = []
    shares: dict[str, float] = {}
    unattributed_total = 0
    row_total = 0
    total_found = 0.0
    total_expected = 0.0

    for row in rows:
        row_total += 1
        raw_stratum = row.get(stratum_key)
        if raw_stratum is None or (isinstance(raw_stratum, str) and not raw_stratum.strip()):
            unattributed_total += 1
            continue
        stratum = str(raw_stratum).strip()
        if stratum in seen:
            duplicates.add(stratum)
            continue
        seen.add(stratum)

        found = row.get(found_key)
        expected = row.get(expected_key)
        if (
            not _is_finite_number(found)
            or not _is_finite_number(expected)
            or found < 0
            or expected <= 0
        ):
            invalid.append(stratum)
            continue
        if found > expected:
            over_complete.append(stratum)
            continue

        f_val = float(found)
        e_val = float(expected)
        shares[stratum] = f_val / e_val
        total_found += f_val
        total_expected += e_val

    if row_total == 0:
        return Verdict(False, "no strata to check coverage against", {"stratum_total": 0})

    dup_list = sorted(duplicates)
    invalid_list = sorted(invalid)
    over_list = sorted(over_complete)
    by_stratum = {k: round(v, 4) for k, v in sorted(shares.items())}
    qualifying = sorted(k for k, v in shares.items() if v >= min_share)
    failing = {k: round(v, 4) for k, v in sorted(shares.items()) if v < min_share}

    min_raw = min(shares.values()) if shares else None
    max_raw = max(shares.values()) if shares else None
    spread_raw = (max_raw - min_raw) if (min_raw is not None and max_raw is not None) else None

    detail = {
        "stratum_total": len(seen),
        "overall_share": round(total_found / total_expected, 4) if total_expected else None,
        "min_observed": round(min_raw, 4) if min_raw is not None else None,
        "max_observed": round(max_raw, 4) if max_raw is not None else None,
        "spread": round(spread_raw, 4) if spread_raw is not None else None,
        "min_share": float(min_share),
        "max_spread": float(max_spread) if max_spread is not None else None,
        "qualifying_strata": qualifying,
        "failing_strata": failing,
        "by_stratum": by_stratum,
        "unattributed_total": unattributed_total,
        "duplicate_strata": dup_list,
        "invalid_strata": invalid_list,
        "over_complete_strata": over_list,
    }

    if unattributed_total:
        return Verdict(
            False,
            f"{unattributed_total} of {row_total} rows carry no {stratum_key!r}; "
            "coverage cannot be attributed",
            detail,
        )
    if dup_list:
        return Verdict(
            False,
            f"duplicate strata found for {stratum_key!r}: {', '.join(dup_list)}",
            detail,
        )
    if invalid_list:
        return Verdict(
            False,
            f"{len(invalid_list)} strata have missing or invalid {found_key!r}/{expected_key!r}: "
            f"{', '.join(invalid_list)}",
            detail,
        )
    if over_list:
        return Verdict(
            False,
            f"{len(over_list)} strata have {found_key!r} > {expected_key!r}: "
            f"{', '.join(over_list)}",
            detail,
        )
    if failing:
        return Verdict(
            False,
            f"{len(failing)} of {len(shares)} strata fall below min_share={min_share}: "
            f"{', '.join(failing)}",
            detail,
        )
    if max_spread is not None and spread_raw is not None and spread_raw > max_spread:
        return Verdict(
            False,
            f"coverage spread {spread_raw:.4f} exceeds max_spread={max_spread}",
            detail,
        )
    return Verdict(
        True,
        f"all {len(shares)} strata meet min_share={min_share} "
        f"(overall={detail['overall_share']:.4f})",
        detail,
    )


def assert_coverage_valid(
    rows: Iterable[Mapping[str, Any]],
    *,
    stratum_key: str,
    found_key: str = "found",
    expected_key: str = "expected",
    min_share: float = 0.8,
    max_spread: float | None = None,
) -> None:
    """Gate 1, at a boundary. Raises ``InferenceGateError`` on refusal."""
    verdict = build_coverage_verdict(
        rows,
        stratum_key=stratum_key,
        found_key=found_key,
        expected_key=expected_key,
        min_share=min_share,
        max_spread=max_spread,
    )
    if not verdict.ok:
        raise InferenceGateError(verdict.reason)


coverage_gate = build_coverage_verdict


# ---------------------------------------------------------------------------
# Gate 2 — Pooled versus stratified consistency
# ---------------------------------------------------------------------------


def build_pooling_verdict(
    pooled: float,
    strata: Sequence[float],
    *,
    tolerance: float = 0.0,
) -> Verdict:
    """Gate 2 — a pooled statistic must lie inside its stratum range.

    Simpson's paradox needs no explanation to be caught. When completeness
    varies by stratum and the compared groups are spread unevenly across
    strata, the pooled figure can land outside every stratum it pools. That is
    not a weak signal. It can point the opposite way from every stratum.

    ``tolerance`` widens the range on both sides, for the rounding a caller
    applied before calling. It does not license a pooled figure that sits
    outside by more than rounding.
    """
    if not _is_finite_number(pooled):
        return Verdict(False, "pooled figure must be a finite number")
    if not _is_finite_number(tolerance) or tolerance < 0.0:
        return Verdict(False, "tolerance must be a non-negative finite number")
    if not strata:
        return Verdict(False, "no strata to check the pooled figure against")
    if any(not _is_finite_number(value) for value in strata):
        return Verdict(False, "a stratum has no value; compute it or drop the stratum")

    low = min(strata) - tolerance
    high = max(strata) + tolerance
    detail = {
        "pooled": pooled,
        "stratum_low": min(strata),
        "stratum_high": max(strata),
        "stratum_total": len(strata),
    }
    if pooled < low or pooled > high:
        return Verdict(
            False,
            f"pooled {pooled} falls outside the stratum range "
            f"{min(strata)} to {max(strata)}; the pooling is invalid",
            detail,
        )
    return Verdict(True, "pooled figure lies inside the stratum range", detail)


def assert_pooling_valid(
    pooled: float,
    strata: Sequence[float],
    *,
    tolerance: float = 0.0,
) -> None:
    """Gate 2, at a boundary. Raises ``InferenceGateError`` on refusal."""
    verdict = build_pooling_verdict(pooled, strata, tolerance=tolerance)
    if not verdict.ok:
        raise InferenceGateError(verdict.reason)


# ---------------------------------------------------------------------------
# Gate 3 — Exclusion direction
# ---------------------------------------------------------------------------

_VALID_EXCLUSION_BOUNDS = frozenset({"lower_bound", "upper_bound", "neutral"})


def build_exclusion_verdict(
    kept: Iterable[Mapping[str, Any]],
    dropped: Iterable[Mapping[str, Any]],
    *,
    measure_key: str,
    tolerance: float = 0.0,
    max_abs_shift: float | None = None,
    expected_bound: str | None = None,
    allow_missing: bool = False,
) -> Verdict:
    """Gate 3 — measure which way join-dropped rows would move an estimate.

    Rows that fail a join disappear silently. Knowing whether dropped rows
    score worse or better decides if the kept estimate is a conservative
    floor (``lower_bound``), an overestimate (``upper_bound``), or neutral.
    """
    if not isinstance(measure_key, str) or not measure_key.strip():
        return Verdict(False, "measure_key must be a non-empty string")
    if not _is_finite_number(tolerance) or tolerance < 0.0:
        return Verdict(False, "tolerance must be a non-negative finite number")
    if max_abs_shift is not None and (not _is_finite_number(max_abs_shift) or max_abs_shift < 0.0):
        return Verdict(False, "max_abs_shift must be a non-negative finite number")
    if expected_bound is not None and expected_bound not in _VALID_EXCLUSION_BOUNDS:
        return Verdict(
            False,
            f"expected_bound must be one of {sorted(_VALID_EXCLUSION_BOUNDS)}",
        )

    kept_total = 0
    kept_measured = 0
    kept_unmeasured = 0
    kept_sum = 0.0
    for row in kept:
        kept_total += 1
        val = _as_measure_float(row.get(measure_key))
        if val is None:
            kept_unmeasured += 1
        else:
            kept_measured += 1
            kept_sum += val

    dropped_total = 0
    dropped_measured = 0
    dropped_unmeasured = 0
    dropped_sum = 0.0
    for row in dropped:
        dropped_total += 1
        val = _as_measure_float(row.get(measure_key))
        if val is None:
            dropped_unmeasured += 1
        else:
            dropped_measured += 1
            dropped_sum += val

    if kept_total == 0 or kept_measured == 0:
        return Verdict(
            False,
            f"kept frame has no measurable {measure_key!r} values",
            {
                "measure_key": measure_key,
                "kept_total": kept_total,
                "kept_measured": kept_measured,
                "kept_unmeasured": kept_unmeasured,
                "dropped_total": dropped_total,
                "dropped_measured": dropped_measured,
                "dropped_unmeasured": dropped_unmeasured,
                "bound": "unmeasured",
            },
        )

    kept_mean_raw = kept_sum / kept_measured

    if dropped_total == 0:
        if not allow_missing and kept_unmeasured > 0:
            return Verdict(
                False,
                f"{kept_unmeasured} of {kept_total} kept rows lack a finite {measure_key!r}",
                {
                    "measure_key": measure_key,
                    "kept_total": kept_total,
                    "kept_measured": kept_measured,
                    "kept_unmeasured": kept_unmeasured,
                    "dropped_total": 0,
                    "dropped_measured": 0,
                    "dropped_unmeasured": 0,
                    "dropped_share": 0.0,
                    "kept_mean": round(kept_mean_raw, 4),
                    "dropped_mean": None,
                    "combined_mean": round(kept_mean_raw, 4),
                    "delta": 0.0,
                    "shift": 0.0,
                    "direction": "unmeasured",
                    "bound": "unmeasured",
                },
            )
        return Verdict(
            True,
            "no dropped rows to bias the kept estimate",
            {
                "measure_key": measure_key,
                "kept_total": kept_total,
                "kept_measured": kept_measured,
                "kept_unmeasured": kept_unmeasured,
                "dropped_total": 0,
                "dropped_measured": 0,
                "dropped_unmeasured": 0,
                "dropped_share": 0.0,
                "kept_mean": round(kept_mean_raw, 4),
                "dropped_mean": None,
                "combined_mean": round(kept_mean_raw, 4),
                "delta": 0.0,
                "shift": 0.0,
                "direction": "no_exclusions",
                "bound": "no_exclusions",
            },
        )

    if dropped_measured == 0 or (
        not allow_missing and (kept_unmeasured > 0 or dropped_unmeasured > 0)
    ):
        return Verdict(
            False,
            f"exclusion bias cannot be verified: {kept_unmeasured} kept and "
            f"{dropped_unmeasured} dropped rows lack a finite {measure_key!r}",
            {
                "measure_key": measure_key,
                "kept_total": kept_total,
                "kept_measured": kept_measured,
                "kept_unmeasured": kept_unmeasured,
                "dropped_total": dropped_total,
                "dropped_measured": dropped_measured,
                "dropped_unmeasured": dropped_unmeasured,
                "dropped_share": round(dropped_total / (kept_total + dropped_total), 4),
                "kept_mean": round(kept_mean_raw, 4),
                "dropped_mean": None,
                "combined_mean": None,
                "delta": None,
                "shift": None,
                "direction": "unmeasured",
                "bound": "unmeasured",
            },
        )

    dropped_mean_raw = dropped_sum / dropped_measured
    combined_mean_raw = (kept_sum + dropped_sum) / (kept_measured + dropped_measured)
    delta_raw = dropped_mean_raw - kept_mean_raw
    shift_raw = combined_mean_raw - kept_mean_raw
    dropped_share_raw = dropped_total / (kept_total + dropped_total)

    if abs(delta_raw) <= tolerance:
        direction = "neutral"
        bound = "neutral"
    elif delta_raw > tolerance:
        direction = "dropped_higher"
        bound = "lower_bound"
    else:
        direction = "dropped_lower"
        bound = "upper_bound"

    if expected_bound is None and max_abs_shift is None:
        ok = bound == "neutral"
    else:
        bound_ok = True if expected_bound is None else (bound == expected_bound or bound == "neutral")
        shift_ok = True if max_abs_shift is None else (abs(shift_raw) <= max_abs_shift)
        ok = bound_ok and shift_ok

    detail = {
        "measure_key": measure_key,
        "kept_total": kept_total,
        "kept_measured": kept_measured,
        "kept_unmeasured": kept_unmeasured,
        "dropped_total": dropped_total,
        "dropped_measured": dropped_measured,
        "dropped_unmeasured": dropped_unmeasured,
        "dropped_share": round(dropped_share_raw, 4),
        "kept_mean": round(kept_mean_raw, 4),
        "dropped_mean": round(dropped_mean_raw, 4),
        "combined_mean": round(combined_mean_raw, 4),
        "delta": round(delta_raw, 4),
        "shift": round(shift_raw, 4),
        "direction": direction,
        "bound": bound,
    }

    if ok:
        return Verdict(
            True,
            f"exclusion check passed ({bound}: dropped_mean={detail['dropped_mean']}, "
            f"kept_mean={detail['kept_mean']})",
            detail,
        )
    if expected_bound is not None and bound != expected_bound and bound != "neutral":
        return Verdict(
            False,
            f"dropped rows shift estimate in the wrong direction ({bound}; "
            f"expected {expected_bound}): dropped_mean={detail['dropped_mean']} "
            f"vs kept_mean={detail['kept_mean']}",
            detail,
        )
    if max_abs_shift is not None and abs(shift_raw) > max_abs_shift:
        return Verdict(
            False,
            f"exclusion shifts combined mean by {abs(shift_raw):.4f}, "
            f"exceeding max_abs_shift={max_abs_shift}",
            detail,
        )
    return Verdict(
        False,
        f"dropped rows skew {measure_key!r} ({bound}: dropped_mean={detail['dropped_mean']} "
        f"vs kept_mean={detail['kept_mean']}, shift={detail['shift']})",
        detail,
    )


def assert_exclusion_bounded(
    kept: Iterable[Mapping[str, Any]],
    dropped: Iterable[Mapping[str, Any]],
    *,
    measure_key: str,
    tolerance: float = 0.0,
    max_abs_shift: float | None = None,
    expected_bound: str | None = None,
    allow_missing: bool = False,
) -> None:
    """Gate 3, at a boundary. Raises ``InferenceGateError`` on refusal."""
    verdict = build_exclusion_verdict(
        kept,
        dropped,
        measure_key=measure_key,
        tolerance=tolerance,
        max_abs_shift=max_abs_shift,
        expected_bound=expected_bound,
        allow_missing=allow_missing,
    )
    if not verdict.ok:
        raise InferenceGateError(verdict.reason)


exclusion_bias = build_exclusion_verdict


# ---------------------------------------------------------------------------
# Gate 4 — The unit is not the row
# ---------------------------------------------------------------------------


def build_unit_verdict(rows: Iterable[Mapping[str, Any]], *, unit_key: str) -> Verdict:
    """Gate 4 — one row is one unit, or the rate is per row and says so.

    A spatial unit can hold several administrative ones. A boundary layer can
    carry more polygons than distinct area codes, because an area is
    multi-part. A record listed in two source workspaces is one thing. Every
    per-unit rate computed on rows counts such units more than once, and
    reports a rate over a denominator nobody chose.

    A row missing ``unit_key`` fails the gate rather than forming its own unit.
    An absent key is not a distinct unit; it is a row that cannot be attributed.
    """
    rows_by_unit: Counter[Any] = Counter()
    row_total = 0
    unattributed_total = 0
    for row in rows:
        row_total += 1
        value = row.get(unit_key)
        if value is None:
            unattributed_total += 1
            continue
        rows_by_unit[value] += 1

    multi_part = {unit: n for unit, n in rows_by_unit.items() if n > 1}
    detail = {
        "row_total": row_total,
        "unit_total": len(rows_by_unit),
        "multi_part_total": len(multi_part),
        "unattributed_total": unattributed_total,
        "rows_by_multi_part_unit": dict(sorted(multi_part.items(), key=lambda kv: -kv[1])),
    }
    if unattributed_total:
        return Verdict(
            False,
            f"{unattributed_total} of {row_total} rows carry no {unit_key!r}; "
            "they cannot be attributed to a unit",
            detail,
        )
    if multi_part:
        return Verdict(
            False,
            f"{row_total} rows cover {len(rows_by_unit)} units: "
            f"{len(multi_part)} units hold more than one row; a per-row rate is "
            "not a per-unit rate",
            detail,
        )
    return Verdict(True, f"{row_total} rows over {row_total} distinct units", detail)


def assert_one_row_per_unit(rows: Iterable[Mapping[str, Any]], *, unit_key: str) -> None:
    """Gate 4, at a boundary. Raises ``InferenceGateError`` on refusal."""
    verdict = build_unit_verdict(rows, unit_key=unit_key)
    if not verdict.ok:
        raise InferenceGateError(verdict.reason)


# ---------------------------------------------------------------------------
# Gate 5 — Instrument silence vs measured zero
# ---------------------------------------------------------------------------


def build_instrument_verdict(
    waves: Mapping[str, Iterable[Mapping[str, Any]]],
    *,
    variable: str,
    required_waves: Sequence[str] | None = None,
    max_withheld_share: float = 0.0,
) -> Verdict:
    """Gate 5 — distinguish ``not_asked`` from ``asked_zero`` and ``asked_withheld``.

    Instrument absence is not measured zero. Reading an unasked wave or an
    all-null wave as zero invents a trend out of a schema or cleaning change.
    """
    if not isinstance(variable, str) or not variable.strip():
        return Verdict(False, "variable must be a non-empty string")
    if not _is_finite_number(max_withheld_share) or max_withheld_share < 0.0 or max_withheld_share > 1.0:
        return Verdict(False, "max_withheld_share must be a finite number in [0.0, 1.0]")
    if not waves:
        return Verdict(False, "no waves to check variable presence across")

    missing_waves = [w for w in (required_waves or ()) if w not in waves]
    wave_summaries: dict[str, dict[str, Any]] = {}
    not_asked_waves: list[str] = []
    asked_zero_waves: list[str] = []
    asked_withheld_waves: list[str] = []
    partially_withheld_waves: list[str] = []
    present_waves: list[str] = []
    empty_waves: list[str] = []

    for wave_name, wave_rows in waves.items():
        rows = list(wave_rows)
        if not rows:
            empty_waves.append(wave_name)
            wave_summaries[wave_name] = {
                "status": "empty_wave",
                "row_total": 0,
                "zero_count": 0,
                "nonzero_count": 0,
                "withheld_count": 0,
                "withheld_share": None,
            }
            continue

        if not any(variable in row for row in rows):
            not_asked_waves.append(wave_name)
            wave_summaries[wave_name] = {
                "status": "not_asked",
                "row_total": len(rows),
                "zero_count": 0,
                "nonzero_count": 0,
                "withheld_count": 0,
                "withheld_share": None,
            }
            continue

        zero_count = 0
        nonzero_count = 0
        withheld_count = 0
        for row in rows:
            if variable not in row:
                withheld_count += 1
                continue
            val = row[variable]
            if (
                val is None
                or (isinstance(val, str) and not val.strip())
                or (isinstance(val, float) and not math.isfinite(val))
            ):
                withheld_count += 1
            elif val is False or (
                isinstance(val, (int, float)) and not isinstance(val, bool) and val == 0
            ):
                zero_count += 1
            else:
                nonzero_count += 1

        share_raw = withheld_count / len(rows)
        if withheld_count == len(rows):
            status = "asked_withheld"
            asked_withheld_waves.append(wave_name)
        elif nonzero_count == 0 and withheld_count == 0:
            status = "asked_zero"
            asked_zero_waves.append(wave_name)
        elif share_raw > max_withheld_share:
            status = "partially_withheld"
            partially_withheld_waves.append(wave_name)
        else:
            status = "present"
            present_waves.append(wave_name)

        wave_summaries[wave_name] = {
            "status": status,
            "row_total": len(rows),
            "zero_count": zero_count,
            "nonzero_count": nonzero_count,
            "withheld_count": withheld_count,
            "withheld_share": round(share_raw, 4),
        }

    detail = {
        "variable": variable,
        "wave_total": len(wave_summaries),
        "max_withheld_share": float(max_withheld_share),
        "waves": wave_summaries,
        "not_asked_waves": not_asked_waves,
        "asked_zero_waves": asked_zero_waves,
        "asked_withheld_waves": asked_withheld_waves,
        "partially_withheld_waves": partially_withheld_waves,
        "present_waves": present_waves,
        "empty_waves": empty_waves,
        "missing_waves": missing_waves,
    }

    failures: list[str] = []
    if missing_waves:
        failures.append(f"missing waves={missing_waves}")
    if empty_waves:
        failures.append(f"empty_wave={empty_waves}")
    if not_asked_waves:
        failures.append(f"not_asked={not_asked_waves}")
    if asked_withheld_waves:
        failures.append(f"asked_withheld={asked_withheld_waves}")
    if partially_withheld_waves:
        failures.append(f"partially_withheld={partially_withheld_waves}")

    if failures:
        return Verdict(
            False,
            f"variable {variable!r} is not comparable across waves: {'; '.join(failures)}",
            detail,
        )
    return Verdict(
        True,
        f"variable {variable!r} is present across all {len(wave_summaries)} wave(s)",
        detail,
    )


def assert_variable_present(
    waves: Mapping[str, Iterable[Mapping[str, Any]]],
    *,
    variable: str,
    required_waves: Sequence[str] | None = None,
    max_withheld_share: float = 0.0,
) -> None:
    """Gate 5, at a boundary. Raises ``InferenceGateError`` on refusal."""
    verdict = build_instrument_verdict(
        waves,
        variable=variable,
        required_waves=required_waves,
        max_withheld_share=max_withheld_share,
    )
    if not verdict.ok:
        raise InferenceGateError(verdict.reason)


variable_presence = build_instrument_verdict


# ---------------------------------------------------------------------------
# Gate 6 — Vintage and boundary compatibility
# ---------------------------------------------------------------------------


def build_vintage_verdict(
    frames: Iterable[FrameVintage | Mapping[str, Any]],
    *,
    max_gap_years: int = 0,
    breaks: Sequence[str | int] = (),
    require_same_boundary: bool = True,
) -> Verdict:
    """Gate 6 — refuse silent cross-vintage, cross-break, or cross-boundary joins.

    Every joined frame must declare its vintage (and spatial boundary when
    applicable). Joining across a restructuring year or silent multi-year gap
    attributes a later policy change to an earlier frame.
    """
    if not isinstance(max_gap_years, int) or isinstance(max_gap_years, bool) or max_gap_years < 0:
        return Verdict(False, "max_gap_years must be a non-negative integer")

    parsed_breaks: list[tuple[str, int]] = []
    for raw_break in breaks:
        year = _parse_vintage_year(raw_break)
        if year is None:
            return Verdict(False, f"unparseable break vintage: {raw_break!r}")
        parsed_breaks.append((str(raw_break), year))

    normalized: list[tuple[str, str, int, str | None]] = []
    seen_names: set[str] = set()
    for item in frames:
        if isinstance(item, FrameVintage):
            name = item.name
            raw_vintage = item.vintage
            raw_boundary = item.boundary
        elif isinstance(item, Mapping):
            name = item.get("name")
            raw_vintage = item.get("vintage")
            raw_boundary = item.get("boundary")
        else:
            return Verdict(False, "each frame must be a FrameVintage or mapping")

        if not isinstance(name, str) or not name.strip():
            return Verdict(False, "every frame must carry a non-empty name")
        clean_name = name.strip()
        if clean_name in seen_names:
            return Verdict(False, f"duplicate frame name: {clean_name!r}")
        seen_names.add(clean_name)

        year = _parse_vintage_year(raw_vintage)
        if year is None:
            return Verdict(
                False,
                f"frame {clean_name!r} has missing or unparseable vintage: {raw_vintage!r}",
            )

        boundary = str(raw_boundary).strip() if raw_boundary is not None and str(raw_boundary).strip() else None
        normalized.append((clean_name, str(raw_vintage).strip(), year, boundary))

    if len(normalized) < 2:
        return Verdict(
            False,
            "at least two frames are required to check vintage compatibility",
            {"frame_total": len(normalized)},
        )

    years = [year for _, _, year, _ in normalized]
    min_year = min(years)
    max_year = max(years)
    gap_years = max_year - min_year
    crossed_breaks = [raw for raw, br_year in parsed_breaks if min_year < br_year <= max_year]
    boundaries_seen = sorted({boundary for _, _, _, boundary in normalized if boundary is not None})
    missing_boundary = [name for name, _, _, boundary in normalized if boundary is None]

    detail = {
        "frame_total": len(normalized),
        "vintages": {name: {"raw": raw, "year": year, "boundary": boundary} for name, raw, year, boundary in normalized},
        "min_year": min_year,
        "max_year": max_year,
        "gap_years": gap_years,
        "max_gap_years": max_gap_years,
        "crossed_breaks": crossed_breaks,
        "boundaries_seen": boundaries_seen,
    }

    if require_same_boundary and boundaries_seen and (len(boundaries_seen) > 1 or missing_boundary):
        return Verdict(
            False,
            f"frames mix incompatible boundaries: {boundaries_seen}"
            + (f" (missing on {missing_boundary})" if missing_boundary else ""),
            detail,
        )
    if crossed_breaks:
        return Verdict(
            False,
            f"joined vintages {min_year}..{max_year} cross structural break(s): "
            f"{', '.join(crossed_breaks)}",
            detail,
        )
    if gap_years > max_gap_years:
        return Verdict(
            False,
            f"vintage gap of {gap_years} year(s) ({min_year}..{max_year}) exceeds "
            f"max_gap_years={max_gap_years}",
            detail,
        )
    return Verdict(
        True,
        f"{len(normalized)} frames are vintage-compatible ({min_year}..{max_year}, "
        f"gap={gap_years})",
        detail,
    )


def assert_vintage_compatible(
    frames: Iterable[FrameVintage | Mapping[str, Any]],
    *,
    max_gap_years: int = 0,
    breaks: Sequence[str | int] = (),
    require_same_boundary: bool = True,
) -> None:
    """Gate 6, at a boundary. Raises ``InferenceGateError`` on refusal."""
    verdict = build_vintage_verdict(
        frames,
        max_gap_years=max_gap_years,
        breaks=breaks,
        require_same_boundary=require_same_boundary,
    )
    if not verdict.ok:
        raise InferenceGateError(verdict.reason)
