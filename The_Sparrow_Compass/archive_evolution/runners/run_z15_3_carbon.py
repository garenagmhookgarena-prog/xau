#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Thin verbatim runner for Carbon Z15.3 Excalibur (Dimensionless Volatility-Adaptive R0) on 338,302 M1 bars."""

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
print(f"Loaded {len(m1_data['close']):,} M1 bars in {time.time()-t0:.2f}s. Running Carbon Z15.3 Excalibur...")

spec = importlib.util.spec_from_file_location("z15_3_carb", r"F:\XAUUSD_Research_Clean\03_Z9_Pro\z15_3_carbon_excalibur.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["z15_3_carb"] = mod
spec.loader.exec_module(mod)
rep = mod.run_z15_excalibur_harness(m1_data, n_pre=270_641, print_report=True)
print("--- LATEST 5 MANUAL COPILOT TICKETS ---")
for tk in rep.tickets[-5:]:
    side_str = "BUY " if tk.side == 1 else "SELL"
    ts_str = str(np.datetime64(tk.timestamp_ns, "ns").astype("datetime64[s]")).replace("T", " ") + " UTC"
    print(
        f"  [{ts_str}] [{tk.role}] {tk.module_id:<20s}({tk.scope:<3s}) [{tk.mode:<19s}] | {side_str} @ {tk.entry_price:7.2f} "
        f"| SL={tk.sl_price:7.2f} (R0=${tk.risk_pts:5.2f}) | TP1={tk.tp1_price:7.2f}({int(round(tk.tp1_clip_frac*100))}%) "
        f"-> S1={tk.stage1_sl_price:7.2f} | S2@{tk.stage2_trigger_price:7.2f}->{tk.stage2_sl_price:7.2f} "
        f"| TP2={tk.tp2_price:7.2f}({tk.tp2_r:.2f}R{'*WALL' if tk.wall_capped else ''}) | Size={tk.soft_size_u:.2f}U"
    )
print(f"Total elapsed: {time.time()-t0:.2f}s")
