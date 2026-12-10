"""Unit tests for build_llm_dataset_v2 (Zone-Only schema + split)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

import numpy as np
import pandas as pd

import build_llm_dataset_v2 as bv2

ROOT = Path(__file__).resolve().parents[1]
TRAIN_V2 = ROOT / "datasets" / "zone_llm_train_v2.jsonl"
TEST_V2 = ROOT / "datasets" / "zone_llm_test_v2.jsonl"
FORBIDDEN_KEYS = ("entry", "stop_loss", "sl", "take_profit", "tp", "risk_reward", "rr")


def _validate_line(line: str):
    msgs = json.loads(line)
    assert isinstance(msgs, list) and len(msgs) == 3, "not a 3-message list"
    roles = [m["role"] for m in msgs]
    assert roles == ["system", "user", "assistant"], f"bad roles {roles}"
    user = json.loads(msgs[1]["content"])
    asst = json.loads(msgs[2]["content"])
    assert set(user.keys()) == bv2.EXPECTED_USER_KEYS, f"user keys {sorted(user.keys())}"
    assert set(asst.keys()) <= {"verdict", "note"}, f"assistant keys {sorted(asst.keys())}"
    assert asst["verdict"] in ("STRONG", "WATCH", "WEAK")
    for payload in (user, asst):
        for k in payload:
            kl = k.lower()
            assert not any(f in kl for f in FORBIDDEN_KEYS), f"forbidden key {k}"
    return msgs


class TestMapTouchRecord(unittest.TestCase):
    def _df(self, n=80):
        rng = np.random.default_rng(0)
        c = 3000 + np.cumsum(rng.normal(0, 0.3, n))
        return pd.DataFrame({
            "time": np.arange(n) * 300 + 1700000000,
            "open": c, "high": c + 0.5, "low": c - 0.5, "close": c,
            "tick_volume": rng.integers(100, 2000, n),
        })

    def _rec(self, df):
        return {
            "type": "DEMAND", "sub_type": "FVG", "low": 2999.0, "high": 3001.0,
            "width_atr": 0.5, "depth": 0.2, "trend": "BULLISH", "sweep": False,
            "has_displacement": True, "touch_idx": 40,
            "touch_time": int(df["time"].iloc[40]),
            "time": int(df["time"].iloc[20]), "mfe_r": 2.0, "broke": False,
        }

    def test_strong_label_and_schema(self):
        df = self._df()
        item = bv2.map_touch_record(self._rec(df), "M5", df)
        self.assertIsNotNone(item)
        msgs = _validate_line(json.dumps(item["messages"]))
        asst = json.loads(msgs[2]["content"])
        self.assertEqual(asst["verdict"], "STRONG")  # mfe 2.0, not broke

    def test_weak_label_when_broke(self):
        df = self._df()
        rec = self._rec(df)
        rec["broke"] = True
        rec["mfe_r"] = 0.1
        item = bv2.map_touch_record(rec, "M5", df)
        asst = json.loads(item["messages"][2]["content"])
        self.assertEqual(asst["verdict"], "WEAK")

    def test_status_coerced_out_of_invalidated(self):
        df = self._df()
        rec = self._rec(df)
        item = bv2.map_touch_record(rec, "M5", df)
        user = json.loads(item["messages"][1]["content"])
        self.assertIn(user["status"], bv2.VALID_STATUS)
        self.assertNotEqual(user["status"], "INVALIDATED")


class TestGeneratedV2Files(unittest.TestCase):
    def test_files_exist_and_zone_only(self):
        self.assertTrue(TRAIN_V2.exists(), "train_v2 missing — run build_llm_dataset_v2.py")
        self.assertTrue(TEST_V2.exists(), "test_v2 missing — run build_llm_dataset_v2.py")
        total = 0
        for p in (TRAIN_V2, TEST_V2):
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    _validate_line(line)
                    total += 1
        self.assertGreater(total, 1000)

    def test_split_ratio(self):
        def n_lines(p):
            with open(p, "r", encoding="utf-8") as f:
                return sum(1 for _ in f)
        n_train = n_lines(TRAIN_V2)
        n_test = n_lines(TEST_V2)
        ratio = n_train / max(1, n_train + n_test)
        self.assertGreater(ratio, 0.75)
        self.assertLess(ratio, 0.85)


if __name__ == "__main__":
    unittest.main()
