import math
import unittest

from commoner_analyse.inference_gates import (
    FrameVintage,
    InferenceGateError,
    assert_coverage_valid,
    assert_exclusion_bounded,
    assert_one_row_per_unit,
    assert_pooling_valid,
    assert_variable_present,
    assert_vintage_compatible,
    build_coverage_verdict,
    build_exclusion_verdict,
    build_instrument_verdict,
    build_pooling_verdict,
    build_unit_verdict,
    build_vintage_verdict,
    coverage_gate,
    exclusion_bias,
    variable_presence,
)


class CoverageGateTests(unittest.TestCase):

    def test_uneven_stratum_completeness_is_refused_with_qualifying_list(self):
        rows = [
            {"district": "East", "found": 95, "expected": 100},
            {"district": "West", "found": 20, "expected": 100},
        ]
        verdict = coverage_gate(rows, stratum_key="district", min_share=0.8)
        self.assertFalse(verdict.ok)
        self.assertEqual(verdict.detail["qualifying_strata"], ["East"])
        self.assertEqual(verdict.detail["failing_strata"], {"West": 0.2})
        self.assertEqual(verdict.detail["overall_share"], 0.575)

    def test_all_strata_above_threshold_passes(self):
        rows = [
            {"district": "East", "found": 90, "expected": 100},
            {"district": "West", "found": 82, "expected": 100},
        ]
        verdict = build_coverage_verdict(rows, stratum_key="district", min_share=0.8)
        self.assertTrue(verdict.ok)
        self.assertEqual(verdict.detail["qualifying_strata"], ["East", "West"])
        self.assertEqual(verdict.detail["failing_strata"], {})

    def test_max_spread_refuses_even_when_all_meet_min_share(self):
        rows = [
            {"district": "East", "found": 100, "expected": 100},
            {"district": "West", "found": 80, "expected": 100},
        ]
        verdict = build_coverage_verdict(
            rows, stratum_key="district", min_share=0.8, max_spread=0.1,
        )
        self.assertFalse(verdict.ok)
        self.assertIn("max_spread", verdict.reason)

    def test_found_greater_than_expected_refuses(self):
        rows = [{"district": "East", "found": 105, "expected": 100}]
        verdict = build_coverage_verdict(rows, stratum_key="district")
        self.assertFalse(verdict.ok)
        self.assertEqual(verdict.detail["over_complete_strata"], ["East"])

    def test_duplicate_and_missing_strata_and_empty_frame_refuse(self):
        self.assertFalse(build_coverage_verdict([], stratum_key="district").ok)
        dup = [
            {"district": "East", "found": 90, "expected": 100},
            {"district": "East", "found": 85, "expected": 100},
        ]
        self.assertEqual(build_coverage_verdict(dup, stratum_key="district").detail["duplicate_strata"], ["East"])
        missing = [{"found": 90, "expected": 100}]
        self.assertEqual(build_coverage_verdict(missing, stratum_key="district").detail["unattributed_total"], 1)

    def test_assert_raises_with_the_reason(self):
        rows = [{"district": "West", "found": 20, "expected": 100}]
        with self.assertRaises(InferenceGateError) as caught:
            assert_coverage_valid(rows, stratum_key="district", min_share=0.8)
        self.assertIn("West", str(caught.exception))


class PoolingGateTests(unittest.TestCase):

    def test_a_pooled_figure_outside_every_stratum_is_refused(self):
        """The first case is the one the gate exists for: pooled below all strata."""
        broken = build_pooling_verdict(0.047, [0.44, 0.68])
        self.assertFalse(broken.ok)
        self.assertIn("outside the stratum range", broken.reason)

        sound = build_pooling_verdict(0.549, [0.418, 0.624, 0.671, 0.681])
        self.assertTrue(sound.ok)

    def test_pooled_on_the_boundary_passes(self):
        self.assertTrue(build_pooling_verdict(0.4, [0.4, 0.9]))
        self.assertTrue(build_pooling_verdict(0.9, [0.4, 0.9]))

    def test_tolerance_covers_rounding_not_a_real_gap(self):
        self.assertTrue(build_pooling_verdict(0.399, [0.4, 0.9], tolerance=0.01))
        self.assertFalse(build_pooling_verdict(0.2, [0.4, 0.9], tolerance=0.01))

    def test_empty_strata_refuse_rather_than_pass(self):
        verdict = build_pooling_verdict(0.5, [])
        self.assertFalse(verdict.ok)
        self.assertIn("no strata", verdict.reason)

    def test_a_null_or_non_finite_or_bool_value_refuses(self):
        self.assertFalse(build_pooling_verdict(0.5, [0.4, None]))
        self.assertFalse(build_pooling_verdict(math.nan, [0.4, 0.9]))
        self.assertFalse(build_pooling_verdict(0.5, [0.4, math.inf]))
        self.assertFalse(build_pooling_verdict(0.5, [0.4, 0.9], tolerance=-0.1))
        self.assertFalse(build_pooling_verdict(True, [0.0, 1.0]))

    def test_a_single_stratum_must_equal_the_pooled_figure(self):
        self.assertTrue(build_pooling_verdict(0.5, [0.5]))
        self.assertFalse(build_pooling_verdict(0.6, [0.5]))

    def test_assert_raises_with_the_reason(self):
        with self.assertRaises(InferenceGateError) as caught:
            assert_pooling_valid(0.047, [0.44, 0.68])
        self.assertIn("0.047", str(caught.exception))
        assert_pooling_valid(0.549, [0.418, 0.681])

    def test_verdict_is_falsy_when_it_refuses(self):
        self.assertFalse(bool(build_pooling_verdict(0.047, [0.44, 0.68])))
        self.assertTrue(bool(build_pooling_verdict(0.5, [0.4, 0.9])))


class ExclusionGateTests(unittest.TestCase):

    def test_reserved_forest_dropped_rows_mark_kept_estimate_as_lower_bound(self):
        """REQ-0055 §3: 40.9% dropped vs 6.0% kept means kept is a conservative floor."""
        kept = [{"beyond_1km": True}] * 6 + [{"beyond_1km": False}] * 94
        dropped = [{"beyond_1km": 1.0 if i < 409 else 0.0} for i in range(1000)]

        strict = exclusion_bias(kept, dropped, measure_key="beyond_1km")
        self.assertFalse(strict.ok)
        self.assertEqual(strict.detail["bound"], "lower_bound")
        self.assertEqual(strict.detail["direction"], "dropped_higher")
        self.assertAlmostEqual(strict.detail["kept_mean"], 0.06, places=4)
        self.assertAlmostEqual(strict.detail["dropped_mean"], 0.409, places=4)

        as_floor = build_exclusion_verdict(
            kept, dropped, measure_key="beyond_1km", expected_bound="lower_bound",
        )
        self.assertTrue(as_floor.ok)

        wrong_bound = build_exclusion_verdict(
            kept, dropped, measure_key="beyond_1km", expected_bound="upper_bound",
        )
        self.assertFalse(wrong_bound.ok)

    def test_max_abs_shift_gates_magnitude(self):
        kept = [{"score": 0.1}] * 10
        dropped = [{"score": 0.5}] * 10
        self.assertFalse(
            build_exclusion_verdict(kept, dropped, measure_key="score", max_abs_shift=0.1).ok
        )
        self.assertTrue(
            build_exclusion_verdict(kept, dropped, measure_key="score", max_abs_shift=0.25).ok
        )

    def test_empty_dropped_passes_as_no_exclusions(self):
        verdict = build_exclusion_verdict([{"score": 0.2}], [], measure_key="score")
        self.assertTrue(verdict.ok)
        self.assertEqual(verdict.detail["direction"], "no_exclusions")
        self.assertIsNone(verdict.detail["dropped_mean"])

    def test_unmeasured_dropped_rows_fail_closed(self):
        kept = [{"score": 0.2}]
        dropped = [{"other": 1}]
        verdict = build_exclusion_verdict(kept, dropped, measure_key="score")
        self.assertFalse(verdict.ok)
        self.assertEqual(verdict.detail["bound"], "unmeasured")

    def test_assert_raises_on_wrong_direction(self):
        with self.assertRaises(InferenceGateError):
            assert_exclusion_bounded(
                [{"score": 0.5}], [{"score": 0.1}], measure_key="score", expected_bound="lower_bound",
            )


class UnitGateTests(unittest.TestCase):

    def test_multi_part_units_refuse_and_report_the_denominator(self):
        """More rows than units: a multi-part unit contributes two rows."""
        rows = [
            {"shrid2": "a"}, {"shrid2": "a"}, {"shrid2": "b"}, {"shrid2": "c"},
        ]
        verdict = build_unit_verdict(rows, unit_key="shrid2")
        self.assertFalse(verdict.ok)
        self.assertEqual(verdict.detail["row_total"], 4)
        self.assertEqual(verdict.detail["unit_total"], 3)
        self.assertEqual(verdict.detail["multi_part_total"], 1)
        self.assertEqual(verdict.detail["rows_by_multi_part_unit"], {"a": 2})

    def test_one_row_per_unit_passes(self):
        rows = [{"shrid2": "a"}, {"shrid2": "b"}]
        verdict = build_unit_verdict(rows, unit_key="shrid2")
        self.assertTrue(verdict.ok)
        self.assertEqual(verdict.detail["unit_total"], 2)

    def test_a_row_without_the_key_is_unattributed_not_its_own_unit(self):
        rows = [{"shrid2": "a"}, {"village": "no key here"}]
        verdict = build_unit_verdict(rows, unit_key="shrid2")
        self.assertFalse(verdict.ok)
        self.assertEqual(verdict.detail["unattributed_total"], 1)
        self.assertEqual(verdict.detail["unit_total"], 1)
        self.assertIn("cannot be attributed", verdict.reason)

    def test_empty_frame_passes_with_zero_units(self):
        verdict = build_unit_verdict([], unit_key="shrid2")
        self.assertTrue(verdict.ok)
        self.assertEqual(verdict.detail["row_total"], 0)

    def test_assert_raises_with_the_reason(self):
        with self.assertRaises(InferenceGateError) as caught:
            assert_one_row_per_unit([{"k": "a"}, {"k": "a"}], unit_key="k")
        self.assertIn("more than one row", str(caught.exception))
        assert_one_row_per_unit([{"k": "a"}, {"k": "b"}], unit_key="k")

    def test_it_consumes_a_generator_once(self):
        rows = ({"k": str(i)} for i in range(3))
        self.assertTrue(build_unit_verdict(rows, unit_key="k"))


class InstrumentGateTests(unittest.TestCase):

    def test_shrug_not_asked_waves_refuse_and_classify_distinction(self):
        """REQ-0055 §5: pc11_vd_pub_lib exists only in 2011, not in 1991 or 2001."""
        waves = {
            "1991": [{"village": "v1", "pop": 100}],
            "2001": [{"village": "v1", "pop": 120}],
            "2011": [{"village": "v1", "pc11_vd_pub_lib": 1}],
        }
        verdict = variable_presence(waves, variable="pc11_vd_pub_lib")
        self.assertFalse(verdict.ok)
        self.assertEqual(verdict.detail["not_asked_waves"], ["1991", "2001"])
        self.assertEqual(verdict.detail["present_waves"], ["2011"])
        self.assertEqual(verdict.detail["waves"]["1991"]["status"], "not_asked")

    def test_asked_zero_passes_while_asked_withheld_refuses(self):
        zero_panel = {
            "2011": [{"village": "v1", "lib": 0}, {"village": "v2", "lib": 0}],
            "2021": [{"village": "v1", "lib": 1}, {"village": "v2", "lib": 0}],
        }
        ok_verdict = build_instrument_verdict(zero_panel, variable="lib")
        self.assertTrue(ok_verdict.ok)
        self.assertEqual(ok_verdict.detail["asked_zero_waves"], ["2011"])
        self.assertEqual(ok_verdict.detail["present_waves"], ["2021"])

        withheld_panel = {
            "2011": [{"village": "v1", "lib": None}, {"village": "v2", "lib": ""}],
            "2021": [{"village": "v1", "lib": 1}, {"village": "v2", "lib": 0}],
        }
        bad_verdict = build_instrument_verdict(withheld_panel, variable="lib")
        self.assertFalse(bad_verdict.ok)
        self.assertEqual(bad_verdict.detail["asked_withheld_waves"], ["2011"])

    def test_required_waves_and_max_withheld_share(self):
        waves = {
            "2021": [{"lib": 1}, {"lib": None}, {"lib": 0}, {"lib": 1}],
        }
        self.assertFalse(
            build_instrument_verdict(waves, variable="lib", max_withheld_share=0.1).ok
        )
        self.assertTrue(
            build_instrument_verdict(waves, variable="lib", max_withheld_share=0.25).ok
        )
        missing = build_instrument_verdict(
            waves, variable="lib", required_waves=["2011", "2021"], max_withheld_share=0.25,
        )
        self.assertFalse(missing.ok)
        self.assertEqual(missing.detail["missing_waves"], ["2011"])

    def test_assert_raises_on_not_asked(self):
        with self.assertRaises(InferenceGateError):
            assert_variable_present({"2001": [{"pop": 1}]}, variable="pub_lib")


class VintageGateTests(unittest.TestCase):

    def test_silent_multi_year_gap_refuses(self):
        frames = [
            FrameVintage("enrolment", "2020-21"),
            FrameVintage("policy", "2024-25"),
        ]
        verdict = build_vintage_verdict(frames)
        self.assertFalse(verdict.ok)
        self.assertEqual(verdict.detail["gap_years"], 4)

    def test_structural_break_refuses_even_within_max_gap(self):
        """REQ-0055 §6: 2021-22 pre-restructuring vs 2022-23 post-restructuring."""
        frames = [
            {"name": "geoserver_enrolment", "vintage": "2021-22"},
            {"name": "udise_restructured", "vintage": "2022-23"},
        ]
        verdict = build_vintage_verdict(frames, max_gap_years=1, breaks=["2022-23"])
        self.assertFalse(verdict.ok)
        self.assertEqual(verdict.detail["crossed_breaks"], ["2022-23"])

    def test_mismatched_boundaries_refuse(self):
        frames = [
            FrameVintage("census", "2011", boundary="lgd_2011"),
            FrameVintage("shrug", "2011", boundary="census_2011"),
        ]
        verdict = build_vintage_verdict(frames)
        self.assertFalse(verdict.ok)
        self.assertEqual(verdict.detail["boundaries_seen"], ["census_2011", "lgd_2011"])

        allowed = build_vintage_verdict(frames, require_same_boundary=False)
        self.assertTrue(allowed.ok)

    def test_mixed_declared_and_missing_boundary_refuses(self):
        frames = [
            FrameVintage("a", 2024, boundary="dist_2024"),
            FrameVintage("b", 2024, boundary=None),
        ]
        self.assertFalse(build_vintage_verdict(frames).ok)

    def test_matching_formats_pass(self):
        frames = [
            FrameVintage("a", 2024, boundary="lgd_2024"),
            FrameVintage("b", "2024-05-01", boundary="lgd_2024"),
            FrameVintage("c", "FY 2024-25", boundary="lgd_2024"),
        ]
        verdict = build_vintage_verdict(frames)
        self.assertTrue(verdict.ok)
        self.assertEqual(verdict.detail["gap_years"], 0)
        assert_vintage_compatible(frames)

    def test_invalid_or_missing_vintage_or_single_frame_refuses(self):
        self.assertFalse(build_vintage_verdict([FrameVintage("only", 2024)]).ok)
        self.assertFalse(
            build_vintage_verdict([FrameVintage("a", None), FrameVintage("b", 2024)]).ok
        )
        self.assertFalse(
            build_vintage_verdict([FrameVintage("a", "2024-26"), FrameVintage("b", 2024)]).ok
        )
        with self.assertRaises(InferenceGateError):
            assert_vintage_compatible([FrameVintage("a", 2020), FrameVintage("b", 2024)])


if __name__ == "__main__":
    unittest.main()
