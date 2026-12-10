"""Unit tests for adaptive zone scoring (pure)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

from engines.zone_scoring import (
    grade_from_score,
    score_zone,
    score_zone_adaptive,
    score_zone_v2,
)


ZONE = {
    "type": "DEMAND", "timeframe": "M5", "time": 0,
    "has_sweep": True, "has_displacement": True, "has_mss": False,
    "has_ob": True, "has_fvg": False, "has_ifvg": False,
    "of_aligned": True, "vp_aligned": True,
    "sr_touches": 0, "strong_rejections": 0,
}
MTF = {"htf_aligned": True, "ltf_confirmed": False, "htf_confirmed": False}
STATUS = {"status": "FRESH", "touch_count": 0, "rejection_count": 0, "penetration_pct": 0.0}

FEATURES = {
    "a": {"weight": 2.0, "range": [-1.0, 1.0]},
    "b": {"weight": 3.0, "range": [0.0, 1.0]},
}


class TestGrade(unittest.TestCase):
    def test_grades(self):
        self.assertEqual(grade_from_score(95), "A+")
        self.assertEqual(grade_from_score(85), "A")
        self.assertEqual(grade_from_score(75), "B")
        self.assertEqual(grade_from_score(65), "C")
        self.assertEqual(grade_from_score(55), "D")


class TestBaselineUnchanged(unittest.TestCase):
    def test_baseline_score(self):
        r = score_zone(ZONE, MTF, STATUS, "HIGH")
        # has_sweep(10)+disp(10)+ob(10)+of(10)+vp(10)+htf(8)+tf M5(2)+fresh(8) = 68
        self.assertEqual(r["score"], 68.0)
        self.assertIn("high_bounce", r)
        self.assertIn("kill_zone", r)


class TestAdaptive(unittest.TestCase):
    def test_adjustment_math(self):
        base = score_zone(ZONE, MTF, STATUS, "HIGH")["score"]
        extra = {"a": 1.0, "b": 1.0}
        r = score_zone_adaptive(ZONE, MTF, STATUS, "HIGH", extra=extra, weights={"features": FEATURES})
        # 2*1 + 3*1 = +5
        self.assertAlmostEqual(r["score"], base + 5.0, places=1)
        self.assertEqual(r["base_score"], base)
        self.assertAlmostEqual(r["adaptive_adjustment"], 5.0, places=2)

    def test_clip_to_100(self):
        extra = {"a": 1.0, "b": 1.0}
        z = dict(ZONE)
        # push base high via many pillars
        z.update({"has_mss": True, "has_fvg": True, "strong_rejections": 3})
        r = score_zone_adaptive(z, MTF, STATUS, "HIGH", extra=extra, weights={"features": FEATURES})
        self.assertLessEqual(r["score"], 100.0)
        self.assertGreaterEqual(r["score"], 0.0)

    def test_value_clamped_to_range(self):
        extra = {"a": 99.0, "b": 1.0}  # a clamped to 1.0
        r = score_zone_adaptive(ZONE, MTF, STATUS, "HIGH", extra=extra, weights={"features": FEATURES})
        self.assertAlmostEqual(r["adaptive_adjustment"], 2.0 + 3.0, places=2)


class TestDispatcher(unittest.TestCase):
    def test_gating(self):
        wp = Path(__file__).resolve().parent / "_tmp_adaptive_weights.json"
        try:
            wp.write_text(json.dumps({"adaptive_active": False, "features": FEATURES}), encoding="utf-8")
            base = score_zone(ZONE, MTF, STATUS, "HIGH")["score"]
            r_off = score_zone_v2(ZONE, MTF, STATUS, "HIGH", extra={"a": 1.0, "b": 1.0}, weights_path=wp)
            self.assertEqual(r_off["score"], base)
            self.assertNotIn("adaptive_adjustment", r_off)

            wp.write_text(json.dumps({"adaptive_active": True, "features": FEATURES}), encoding="utf-8")
            r_on = score_zone_v2(ZONE, MTF, STATUS, "HIGH", extra={"a": 1.0, "b": 1.0}, weights_path=wp)
            self.assertIn("adaptive_adjustment", r_on)
            self.assertGreater(r_on["score"], base)
        finally:
            wp.unlink(missing_ok=True)

    def test_inactive_default_no_extra(self):
        # without extra features, dispatcher always falls back to baseline
        r = score_zone_v2(ZONE, MTF, STATUS, "HIGH")
        self.assertEqual(r["score"], score_zone(ZONE, MTF, STATUS, "HIGH")["score"])


if __name__ == "__main__":
    unittest.main()
