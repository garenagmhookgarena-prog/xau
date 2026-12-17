#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Thin verbatim runner for Carbon Z14 Natural-Flow Planetary Copilot on 338,302 M1 bars."""

import glob
import importlib.util
import os
import sys
import time
import numpy as np
import pandas as pd

t0 = time.time()
DATA_DIR = r"C:\ข้อมูลแท่ง\split_m1_under20mb"
files = sorted(glob.glob(os.path.join(DATA_DIR, "XAUUSDm_M1_2026-*.csv")))
df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
m1_data = {
    "timestamp": pd.to_datetime(df["time"], utc=True).dt.as_unit("ns").astype("int64").values,
    "open": df["open"].values.astype(np.float64),
    "high": df["high"].values.astype(np.float64),
    "low": df["low"].values.astype(np.float64),
    "close": df["close"].values.astype(np.float64),
    "tick_volume": np.maximum(1.0, df["tick_vol"].values.astype(np.float64)),
    "spread": np.clip(df["spread"].values.astype(np.float64), 0.05, 5.0),
}
del df
print(f"Loaded {len(m1_data['close']):,} M1 bars in {time.time()-t0:.2f}s. Running Carbon Z14 Natural-Flow...")

spec = importlib.util.spec_from_file_location("z14_carb", r"F:\XAUUSD_Research_Clean\03_Z9_Pro\VS_CARBON_Z14.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["z14_carb"] = mod
spec.loader.exec_module(mod)
mod.run_z14_s4_harness(m1_data, n_pre=270_641, print_report=True)
print(f"Total elapsed: {time.time()-t0:.2f}s")
