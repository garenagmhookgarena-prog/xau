#!/usr/bin/env python
"""Phase 2 - Batch 2 runner (work-order items 5-8).

Item 5: Cross-Metal & Multi-Currency SMT.  Real MT5 ``XAUUSDm`` bars are aligned
        (inner join on UTC time) with ``XAGUSDm``, ``USDJPYm`` and ``DXYm``; two
        causal SMT definitions (swing non-confirmation, ATR-normalised momentum
        divergence) plus a USD-side confirmation are tested against the Phase-1
        zone outcome ``bounce_2_atr``.  OOS = last 40% of touches by time, plus a
        5-fold expanding-window stability check.
Item 6: Market regime switching.  ADX(14) and Kaufman Efficiency Ratio(20) at
        the touch bar split the sample into TREND / RANGE / MIXED; zone
        alignment is with- vs counter-trend.  Contrasts are measured in pp with
        Wilson CI and a two-proportion z-test, on both M5 and M15.
Item 7: Draw on liquidity.  Causal EQH/EQL clusters (1-2-2 swing pivots within
        0.12xATR) and PDH/PDL (previous completed UTC day) supply the nearest
        opposite-side liquidity target; distance is bucketed in ATR and tested
        against ``bounce_2_atr`` / target reach.
Item 8: Live zone accuracy scoreboard.  ``--scoreboard`` runs the retrospective
        checker over the last N days of MT5 M5 bars (default 7 and 14 days).

Zone-Only research: no Entry/SL/TP/RR is produced, ``app/`` is never modified,
and every proxy is labelled.  All outputs go to ``phase2/results/``.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

PHASE2 = Path(__file__).resolve().parent
HUB = PHASE2.parent
sys.path.insert(0, str(HUB))
sys.path.insert(0, str(HUB / "vendor"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from hub import core, ict, models  # noqa: E402
from hub.core import diff_test, rate_stats, spearman, time_split  # noqa: E402

RESULTS = PHASE2 / "results"
CSVOUT = RESULTS / "csv"
SCORE_DIR = RESULTS / "scoreboard"

HORIZON = {"M5": 48, "M15": 32}
MAX_AGE = {"M5": 576, "M15": 192}

CSV_BARS = {"M5": 50000, "M15": 15000}
MT5_BARS = {"M5": 10000, "M15": 10000}
SYMBOLS = ["XAUUSDm", "XAGUSDm", "USDJPYm", "DXYm"]

SMT_SWING_MIN_ATR = 0.05
SMT_MOM_TH = 0.35
USD_MOM_TH = 0.30


# ---------------------------------------------------------------------------
# generic helpers (same conventions as the Batch-1 runner)
# ---------------------------------------------------------------------------
def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def jnum(x):
    if x is None:
        return None
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        x = float(x)
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    return x


def sanitize(obj):
    if isinstance(obj, dict):
        return {str(k): sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return sanitize(obj.tolist())
    return obj


def utc_iso(sec: int) -> str:
    return pd.to_datetime(int(sec), unit="s", utc=True).isoformat()


def group_summary(recs: list[dict]) -> dict:
    if not recs:
        return {"n": 0}
    return {
        "n": len(recs),
        "bounce_1r": rate_stats(r["bounce_1r"] for r in recs),
        "bounce_2r": rate_stats(r["bounce_2r"] for r in recs),
        "bounce_2_atr": rate_stats(r["bounce_2_atr"] for r in recs),
        "broke": rate_stats(r["broke"] for r in recs),
        "mfe_r": round(float(np.mean([r["mfe_r"] for r in recs])), 3),
        "mfe_atr": round(float(np.mean([r["mfe_atr"] for r in recs])), 3),
    }


def compare(recs_yes: list[dict], recs_no: list[dict], label: str) -> dict:
    yes, no = group_summary(recs_yes), group_summary(recs_no)
    out = {"label": label, "yes": yes, "no": no}
    if yes.get("n") and no.get("n"):
        out["diff_2atr"] = diff_test(yes["bounce_2_atr"]["k"], yes["bounce_2_atr"]["n"],
                                     no["bounce_2_atr"]["k"], no["bounce_2_atr"]["n"])
        out["diff_2r"] = diff_test(yes["bounce_2r"]["k"], yes["bounce_2r"]["n"],
                                   no["bounce_2r"]["k"], no["bounce_2r"]["n"])
        out["diff_broke"] = diff_test(yes["broke"]["k"], yes["broke"]["n"],
                                      no["broke"]["k"], no["broke"]["n"])
    return out


def split_by(recs: list[dict], key_fn) -> dict[str, list[dict]]:
    buckets: dict[str, list[dict]] = {}
    for r in recs:
        buckets.setdefault(str(key_fn(r)), []).append(r)
    return buckets


def wf_lift(recs: list[dict], flag_key: str, folds: int = 5) -> dict:
    """Expanding-window 5-fold stability of the flag's 2ATR lift."""
    ordered = sorted(recs, key=lambda r: r["touch_time"])
    n = len(ordered)
    edges = np.linspace(0, n, folds + 2).astype(int)
    rows = []
    for f in range(1, folds + 1):
        block = ordered[edges[f]:edges[f + 1]]
        yes = [r for r in block if r[flag_key]]
        no = [r for r in block if not r[flag_key]]
        row = {"fold": f, "n": len(block), "n_yes": len(yes), "n_no": len(no)}
        if len(yes) >= 10 and len(no) >= 10:
            ry = rate_stats(r["bounce_2_atr"] for r in yes)
            rn = rate_stats(r["bounce_2_atr"] for r in no)
            row.update({"pct_yes": ry["pct"], "pct_no": rn["pct"],
                        "lift_pp": round(ry["pct"] - rn["pct"], 1)})
            d = diff_test(ry["k"], ry["n"], rn["k"], rn["n"])
            row["p_value"] = d["p_value"]
        rows.append(row)
    lifts = [r["lift_pp"] for r in rows if r.get("lift_pp") is not None]
    return {
        "folds": rows,
        "n_valid_folds": len(lifts),
        "mean_lift_pp": round(float(np.mean(lifts)), 1) if lifts else None,
        "folds_positive": int(sum(1 for v in lifts if v > 0)),
    }


# ---------------------------------------------------------------------------
# data loading
# ---------------------------------------------------------------------------
def load_aligned(tf: str, bars: int) -> pd.DataFrame | None:
    frames = {}
    for sym in SYMBOLS:
        df = core.load_mt5_cached(sym, tf, bars)
        if df is None or df.empty:
            log(f"  [warn] MT5 cache missing for {sym} {tf}")
            return None
        frames[sym] = df
    cols = ["time", "open", "high", "low", "close", "tick_volume"]
    base = frames["XAUUSDm"][cols].copy()
    base.columns = ["time"] + [f"xau_{c}" for c in cols[1:]]
    m = base
    for sym, pref in (("XAGUSDm", "xag"), ("USDJPYm", "jpy"), ("DXYm", "dxy")):
        d = frames[sym][cols].copy()
        d.columns = ["time"] + [f"{pref}_{c}" for c in cols[1:]]
        m = m.merge(d, on="time", how="inner")
    m = m.sort_values("time").drop_duplicates("time").reset_index(drop=True)
    m = core.add_time_features(m)
    log(f"  aligned {tf}: {len(m)} bars x 4 symbols, "
        f"{pd.to_datetime(int(m['time'].iloc[0]), unit='s', utc=True)} -> "
        f"{pd.to_datetime(int(m['time'].iloc[-1]), unit='s', utc=True)}")
    return m


def frame_from_aligned(m: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame({
        "time": m["time"].to_numpy(dtype=np.int64),
        "open": m["xau_open"].to_numpy(dtype=np.float64),
        "high": m["xau_high"].to_numpy(dtype=np.float64),
        "low": m["xau_low"].to_numpy(dtype=np.float64),
        "close": m["xau_close"].to_numpy(dtype=np.float64),
        "tick_volume": m["xau_tick_volume"].to_numpy(dtype=np.float64),
        "real_volume": 0.0,
        "spread": 0.0,
    })
    return core.add_time_features(df)


def scan(frame: pd.DataFrame, tf: str) -> tuple[list[dict], np.ndarray]:
    atr = core.compute_atr(frame, 14)
    recs = core.scan_touches(frame, atr, horizon=HORIZON[tf], max_age=MAX_AGE[tf])
    log(f"  {tf}: {len(frame)} bars -> {len(recs)} first-touch records")
    return recs, atr


# ---------------------------------------------------------------------------
# indicators (all causal: value at i uses bars <= i)
# ---------------------------------------------------------------------------
def adx14(df: pd.DataFrame) -> np.ndarray:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    up = np.diff(h, prepend=h[0])
    dn = -np.diff(l, prepend=l[0])
    plus_dm = np.where((up > dn) & (up > 0), up, 0.0)
    minus_dm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = np.maximum(h - l, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1))))
    tr[0] = h[0] - l[0]
    alpha = 1.0 / 14.0
    atr = pd.Series(tr).ewm(alpha=alpha, adjust=False).mean().to_numpy()
    pdm = pd.Series(plus_dm).ewm(alpha=alpha, adjust=False).mean().to_numpy()
    mdm = pd.Series(minus_dm).ewm(alpha=alpha, adjust=False).mean().to_numpy()
    pdi = 100.0 * pdm / np.maximum(atr, 1e-9)
    mdi = 100.0 * mdm / np.maximum(atr, 1e-9)
    dx = 100.0 * np.abs(pdi - mdi) / np.maximum(pdi + mdi, 1e-9)
    return pd.Series(dx).ewm(alpha=alpha, adjust=False).mean().to_numpy()


def efficiency_ratio(close: np.ndarray, n: int = 20) -> np.ndarray:
    c = np.asarray(close, dtype=np.float64)
    change = np.abs(c - np.roll(c, n))
    step = np.abs(np.diff(c, prepend=c[0]))
    vol = pd.Series(step).rolling(n, min_periods=n).sum().to_numpy()
    er = change / np.maximum(vol, 1e-9)
    er[:n] = 0.0
    return np.clip(er, 0.0, 1.0)


def _cluster_levels(values: list[float], tol: float, pick_max: bool) -> list[float]:
    if not values:
        return []
    vals = sorted(values)
    clusters: list[list[float]] = [[vals[0]]]
    for v in vals[1:]:
        if v - clusters[-1][-1] <= tol:
            clusters[-1].append(v)
        else:
            clusters.append([v])
    return [max(c) if pick_max else min(c) for c in clusters if len(c) >= 2]


# ---------------------------------------------------------------------------
# item 5 - cross-metal / multi-currency SMT
# ---------------------------------------------------------------------------
def annotate_smt(recs: list[dict], m: pd.DataFrame, atr: np.ndarray, tf: str) -> dict:
    k = 12 if tf == "M5" else 8
    L = 12 if tf == "M5" else 8
    xh = m["xau_high"].to_numpy(dtype=np.float64)
    xl = m["xau_low"].to_numpy(dtype=np.float64)
    xc = m["xau_close"].to_numpy(dtype=np.float64)
    gh = m["xag_high"].to_numpy(dtype=np.float64)
    gl = m["xag_low"].to_numpy(dtype=np.float64)
    gc = m["xag_close"].to_numpy(dtype=np.float64)
    jc = m["jpy_close"].to_numpy(dtype=np.float64)
    dc = m["dxy_close"].to_numpy(dtype=np.float64)
    atr_g = core.compute_atr(pd.DataFrame({"high": gh, "low": gl, "close": gc}), 14)
    atr_j = core.compute_atr(pd.DataFrame({"high": m["jpy_high"], "low": m["jpy_low"],
                                           "close": jc}), 14)
    atr_d = core.compute_atr(pd.DataFrame({"high": m["dxy_high"], "low": m["dxy_low"],
                                           "close": dc}), 14)

    for r in recs:
        i = int(r["touch_idx"])
        dem = r["type"] == "DEMAND"
        r.update({"smt_swing": False, "smt_mom": False, "smt_metal": False,
                  "usd_confirm": False, "smt_full": False, "smt_score": 0,
                  "smt_div": None, "smt_usd": None})
        if i < 2 * L or i < k:
            continue
        a = max(float(atr[i]), 1e-9)
        ag = max(float(atr_g[i]), 1e-9)
        aj = max(float(atr_j[i]), 1e-9)
        ad = max(float(atr_d[i]), 1e-9)

        pre = slice(i - 2 * L + 1, i - L + 1)
        cur = slice(i - L + 1, i + 1)
        if dem:
            xau_ext = float(xl[cur].min()) < float(xl[pre].min()) - SMT_SWING_MIN_ATR * a
            xag_ext = float(gl[cur].min()) < float(gl[pre].min()) - SMT_SWING_MIN_ATR * ag
        else:
            xau_ext = float(xh[cur].max()) > float(xh[pre].max()) + SMT_SWING_MIN_ATR * a
            xag_ext = float(gh[cur].max()) > float(gh[pre].max()) + SMT_SWING_MIN_ATR * ag
        swing = bool(xau_ext and not xag_ext)

        rx = (xc[i] - xc[i - k]) / a
        rg = (gc[i] - gc[i - k]) / ag
        div = rg - rx
        mom = bool(div >= SMT_MOM_TH if dem else div <= -SMT_MOM_TH)

        rd = (dc[i] - dc[i - k]) / ad
        rj = (jc[i] - jc[i - k]) / aj
        usd = 0.5 * (rd + rj)
        usd_ok = bool(usd <= -USD_MOM_TH if dem else usd >= USD_MOM_TH)

        metal = bool(swing or mom)
        r.update({
            "smt_swing": swing, "smt_mom": mom, "smt_metal": metal,
            "usd_confirm": usd_ok, "smt_full": bool(metal and usd_ok),
            "smt_score": int(swing) + int(mom) + int(usd_ok),
            "smt_div": round(float(div), 3), "smt_usd": round(float(usd), 3),
        })
    shares = {
        "smt_swing": round(100.0 * np.mean([r["smt_swing"] for r in recs]), 1),
        "smt_mom": round(100.0 * np.mean([r["smt_mom"] for r in recs]), 1),
        "smt_metal": round(100.0 * np.mean([r["smt_metal"] for r in recs]), 1),
        "usd_confirm": round(100.0 * np.mean([r["usd_confirm"] for r in recs]), 1),
        "smt_full": round(100.0 * np.mean([r["smt_full"] for r in recs]), 1),
    }
    return {"event_share_pct": shares, "k_bars": k, "swing_window": L,
            "mom_threshold_atr": SMT_MOM_TH, "usd_threshold_atr": USD_MOM_TH}


def analyse_smt(recs: list[dict], m: pd.DataFrame, atr: np.ndarray, tf: str) -> dict:
    diag = annotate_smt(recs, m, atr, tf)
    tr = sorted(recs, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)
    out = {"tf": tf, "n_records": len(recs), "n_oos": len(oos), **diag,
           "groups_full": {}, "groups_oos": {}, "walk_forward": {},
           "stratified": {}}

    def analyse(block: list[dict]) -> dict:
        res = {}
        flags = {
            "SMT_SWING": lambda r: r["smt_swing"],
            "SMT_MOM": lambda r: r["smt_mom"],
            "SMT_METAL": lambda r: r["smt_metal"],
            "USD_CONFIRM": lambda r: r["usd_confirm"],
            "SMT_FULL": lambda r: r["smt_full"],
        }
        for name, fn in flags.items():
            yes = [r for r in block if fn(r)]
            no = [r for r in block if not fn(r)]
            res[name] = compare(yes, no, name)
        res["SCORE_MONOTONIC"] = {
            str(s): group_summary([r for r in block if r["smt_score"] == s])
            for s in range(4)
        }
        return res

    out["groups_full"] = analyse(tr)
    out["groups_oos"] = analyse(oos)
    for name in ("SMT_METAL", "SMT_FULL", "USD_CONFIRM"):
        out["walk_forward"][name] = wf_lift(recs, {
            "SMT_METAL": "smt_metal", "SMT_FULL": "smt_full",
            "USD_CONFIRM": "usd_confirm"}[name])

    # incremental value: strip records already flagged by the live delta proxy
    clean = [r for r in recs if not (r["delta_surge"] or r["delta_flip2"] or r["delta_absorption"])]
    _c_is, clean_oos = time_split(sorted(clean, key=lambda r: r["touch_time"]), 0.4)
    for name, fn in {"SMT_METAL": lambda r: r["smt_metal"],
                     "SMT_FULL": lambda r: r["smt_full"]}.items():
        yes = [r for r in clean_oos if fn(r)]
        no = [r for r in clean_oos if not fn(r)]
        out["stratified"][name] = compare(yes, no, f"{name}_OOS_NO_DELTA_CONFLUENCE")
    out["stratified"]["n_clean_oos"] = len(clean_oos)

    for key in ("smt_div", "smt_usd"):
        vals = [(float(r[key]), 1.0 if r["bounce_2_atr"] else 0.0)
                for r in oos if r[key] is not None]
        if len(vals) > 30:
            arr = np.asarray(vals)
            rho = spearman(arr[:, 0], arr[:, 1])
            out[f"spearman_{key}_vs_2atr_oos"] = round(float(rho), 4)
    return out


# ---------------------------------------------------------------------------
# item 6 - market regime switching
# ---------------------------------------------------------------------------
def regime_of(adx_v: float, er_v: float) -> str:
    if adx_v >= 25.0 and er_v >= 0.30:
        return "TREND"
    if adx_v < 20.0 and er_v < 0.20:
        return "RANGE"
    return "MIXED"


def regime_of_adx_only(adx_v: float) -> str:
    if adx_v >= 25.0:
        return "TREND"
    if adx_v < 20.0:
        return "RANGE"
    return "MIXED"


def regime_of_er_only(er_v: float) -> str:
    if er_v >= 0.30:
        return "TREND"
    if er_v < 0.20:
        return "RANGE"
    return "MIXED"


def annotate_regime(recs: list[dict], df: pd.DataFrame) -> None:
    adx = adx14(df)
    er = efficiency_ratio(df["close"].to_numpy(dtype=np.float64), 20)
    for r in recs:
        i = int(r["touch_idx"])
        a, e = float(adx[i]), float(er[i])
        r["adx14"] = round(a, 1)
        r["er20"] = round(e, 3)
        r["regime"] = regime_of(a, e)
        r["regime_adx_only"] = regime_of_adx_only(a)
        r["regime_er_only"] = regime_of_er_only(e)
        trend = int(r["trend"])
        if trend == 0:
            r["align"] = "NEUTRAL"
        elif (r["type"] == "DEMAND" and trend == 1) or (r["type"] == "SUPPLY" and trend == -1):
            r["align"] = "WITH"
        else:
            r["align"] = "COUNTER"


def align_contrast(recs: list[dict]) -> dict:
    yes = [r for r in recs if r["align"] == "WITH"]
    no = [r for r in recs if r["align"] == "COUNTER"]
    return compare(yes, no, "WITH_vs_COUNTER")


def analyse_regime(recs: list[dict], df: pd.DataFrame, tf: str) -> dict:
    annotate_regime(recs, df)
    tr = sorted(recs, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def build(block: list[dict], regime_key: str = "regime") -> dict:
        res = {"regimes": {}, "contrasts": {}, "align_x_regime": {}}
        by_reg = split_by(block, lambda r: r[regime_key])
        for reg in ("TREND", "RANGE", "MIXED"):
            sub = by_reg.get(reg, [])
            res["regimes"][reg] = {
                "n": len(sub),
                "all": group_summary(sub),
                "with": group_summary([r for r in sub if r["align"] == "WITH"]),
                "counter": group_summary([r for r in sub if r["align"] == "COUNTER"]),
                "contrast": compare([r for r in sub if r["align"] == "WITH"],
                                    [r for r in sub if r["align"] == "COUNTER"],
                                    f"WITH_vs_COUNTER_{reg}"),
            }
        for reg_a, reg_b in (("TREND", "RANGE"),):
            res["align_x_regime"][f"WITH_{reg_a}_vs_{reg_b}"] = compare(
                [r for r in block if r["align"] == "WITH" and r[regime_key] == reg_a],
                [r for r in block if r["align"] == "WITH" and r[regime_key] == reg_b],
                f"WITH_{reg_a}_vs_{reg_b}")
            res["align_x_regime"][f"COUNTER_{reg_a}_vs_{reg_b}"] = compare(
                [r for r in block if r["align"] == "COUNTER" and r[regime_key] == reg_a],
                [r for r in block if r["align"] == "COUNTER" and r[regime_key] == reg_b],
                f"COUNTER_{reg_a}_vs_{reg_b}")
        res["align_all"] = align_contrast(block)
        return res

    out = {
        "tf": tf, "n_records": len(recs), "n_oos": len(oos),
        "thresholds": {"trend": "ADX14>=25 AND ER20>=0.30",
                       "range": "ADX14<20 AND ER20<0.20"},
        "full": build(tr), "oos": build(oos),
        "sensitivity": {},
        "share_regime_pct": {k: round(100.0 * len(v) / len(recs), 1)
                             for k, v in split_by(recs, lambda r: r["regime"]).items()},
        "share_align_pct": {k: round(100.0 * len(v) / len(recs), 1)
                            for k, v in split_by(recs, lambda r: r["align"]).items()},
    }
    for name, key in (("ADX_ONLY", "regime_adx_only"), ("ER_ONLY", "regime_er_only")):
        sens_trend = [r for r in recs if r[key] == "TREND" and r["align"] == "WITH"]
        sens_counter = [r for r in recs if r[key] == "TREND" and r["align"] == "COUNTER"]
        out["sensitivity"][name] = {
            "trend_with_vs_counter": compare(sens_trend, sens_counter, f"{name}_TREND_WITH_vs_COUNTER"),
            "n_trend_with": len(sens_trend), "n_trend_counter": len(sens_counter),
        }
    return out


# ---------------------------------------------------------------------------
# item 7 - draw on liquidity
# ---------------------------------------------------------------------------
def prior_day_levels(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    t = df["time"].to_numpy(dtype=np.int64)
    day = t // 86400
    g = pd.DataFrame({"day": day, "high": df["high"].to_numpy(dtype=np.float64),
                      "low": df["low"].to_numpy(dtype=np.float64)}).groupby("day").agg(
        dh=("high", "max"), dl=("low", "min"))
    keys = g.index.to_numpy()
    pos = np.searchsorted(keys, day, side="left") - 1
    safe = np.clip(pos, 0, len(keys) - 1)
    pdh = np.where(pos >= 0, g["dh"].to_numpy()[safe], np.nan)
    pdl = np.where(pos >= 0, g["dl"].to_numpy()[safe], np.nan)
    return pdh.astype(np.float64), pdl.astype(np.float64)


def draw_target(df: pd.DataFrame, i: int, atr_i: float, dem: bool, look: int,
                pdh: np.ndarray, pdl: np.ndarray, zlo: float, zhi: float) -> dict:
    """Nearest opposite-side liquidity above a demand zone / below a supply zone."""
    hs = df["high"].to_numpy(dtype=np.float64)
    ls = df["low"].to_numpy(dtype=np.float64)
    lo = max(1, i - look)
    tol = 0.12 * max(atr_i, 1e-9)
    piv_h: list[float] = []
    piv_l: list[float] = []
    for j in range(lo, i - 1):
        if hs[j] >= hs[j - 1] and hs[j] >= hs[j + 1]:
            piv_h.append(float(hs[j]))
        if ls[j] <= ls[j - 1] and ls[j] <= ls[j + 1]:
            piv_l.append(float(ls[j]))
    eqh = _cluster_levels(piv_h, tol, pick_max=True)
    eql = _cluster_levels(piv_l, tol, pick_max=False)

    if dem:
        cands = [(lv, "EQH") for lv in eqh if lv > zhi + 0.02 * atr_i]
        if pdh[i] == pdh[i] and pdh[i] > zhi + 0.02 * atr_i:
            cands.append((float(pdh[i]), "PDH"))
        if not cands:
            return {"valid": False}
        target, source = min(cands, key=lambda x: x[0])
        dist = (target - zhi) / max(atr_i, 1e-9)
    else:
        cands = [(lv, "EQL") for lv in eql if lv < zlo - 0.02 * atr_i]
        if pdl[i] == pdl[i] and pdl[i] < zlo - 0.02 * atr_i:
            cands.append((float(pdl[i]), "PDL"))
        if not cands:
            return {"valid": False}
        target, source = max(cands, key=lambda x: x[0])
        dist = (zlo - target) / max(atr_i, 1e-9)
    return {"valid": True, "target": round(float(target), 3), "source": source,
            "dist_atr": round(float(max(dist, 0.0)), 3),
            "n_eq_levels": len(eqh) + len(eql)}


def forward_reach(df: pd.DataFrame, i: int, target: float, dem: bool, horizon: int,
                  atr: np.ndarray, zlo: float, zhi: float) -> bool:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    for f in range(i + 1, min(n, i + 1 + horizon)):
        if dem:
            if c[f] < zlo - 0.2 * atr[f]:
                return False
            if h[f] >= target:
                return True
        else:
            if c[f] > zhi + 0.2 * atr[f]:
                return False
            if l[f] <= target:
                return True
    return False


def dist_bucket(d: float) -> str:
    if d < 1.0:
        return "<1 ATR"
    if d < 2.0:
        return "1-2 ATR"
    if d < 3.0:
        return "2-3 ATR"
    if d < 5.0:
        return "3-5 ATR"
    return ">=5 ATR"


def analyse_draw(recs: list[dict], df: pd.DataFrame, atr: np.ndarray, tf: str) -> dict:
    look = 120 if tf == "M5" else 64
    pdh, pdl = prior_day_levels(df)
    for r in recs:
        i = int(r["touch_idx"])
        dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        tgt = draw_target(df, i, float(atr[i]), dem, look, pdh, pdl, zlo, zhi)
        r.update({"draw_valid": bool(tgt.get("valid")),
                  "draw_dist_atr": tgt.get("dist_atr"),
                  "draw_source": tgt.get("source"),
                  "draw_target": tgt.get("target"),
                  "draw_n_levels": tgt.get("n_eq_levels", 0),
                  "draw_reached": False})
        if not tgt.get("valid"):
            continue
        r["draw_reached"] = bool(forward_reach(df, i, float(tgt["target"]), dem,
                                               HORIZON[tf], atr, zlo, zhi))
        r["draw_bucket"] = dist_bucket(float(r["draw_dist_atr"]))

    valid = [r for r in recs if r["draw_valid"]]
    tr = sorted(valid, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def build(block: list[dict]) -> dict:
        buckets = split_by(block, lambda r: r["draw_bucket"])
        order = ["<1 ATR", "1-2 ATR", "2-3 ATR", "3-5 ATR", ">=5 ATR"]
        res = {"buckets": {}}
        for b in order:
            sub = buckets.get(b, [])
            res["buckets"][b] = {
                "n": len(sub),
                "bounce_2_atr": rate_stats(r["bounce_2_atr"] for r in sub) if sub else {"n": 0},
                "bounce_2r": rate_stats(r["bounce_2r"] for r in sub) if sub else {"n": 0},
                "reach_target": rate_stats(r["draw_reached"] for r in sub) if sub else {"n": 0},
            }
        res["near_vs_far"] = compare(
            [r for r in block if r["draw_dist_atr"] < 2.0],
            [r for r in block if r["draw_dist_atr"] >= 3.0],
            "DRAW_LT2ATR_vs_GE3ATR")
        res["within_2atr_vs_beyond"] = compare(
            [r for r in block if r["draw_dist_atr"] < 2.0],
            [r for r in block if r["draw_dist_atr"] >= 2.0],
            "DRAW_LT2ATR_vs_GE2ATR")
        res["by_source"] = {
            src: {
                "n": len(sub),
                "bounce_2_atr": rate_stats(r["bounce_2_atr"] for r in sub),
                "reach_target": rate_stats(r["draw_reached"] for r in sub),
            }
            for src, sub in split_by(block, lambda r: r["draw_source"]).items()
        }
        res["stratified"] = {}
        for reg in ("TREND", "RANGE", "MIXED"):
            sub = [r for r in block if r.get("regime") == reg]
            res["stratified"][f"NEAR_vs_FAR_{reg}"] = compare(
                [r for r in sub if r["draw_dist_atr"] < 2.0],
                [r for r in sub if r["draw_dist_atr"] >= 3.0],
                f"DRAW_LT2_vs_GE3_{reg}")
        for al in ("WITH", "COUNTER"):
            sub = [r for r in block if r.get("align") == al]
            res["stratified"][f"NEAR_vs_FAR_{al}"] = compare(
                [r for r in sub if r["draw_dist_atr"] < 2.0],
                [r for r in sub if r["draw_dist_atr"] >= 3.0],
                f"DRAW_LT2_vs_GE3_{al}")
        return res

    out = {
        "tf": tf, "n_records": len(recs), "n_valid_draw": len(valid),
        "valid_pct": round(100.0 * len(valid) / len(recs), 1) if recs else None,
        "n_oos": len(oos),
        "full": build(tr), "oos": build(oos),
        "spearman_dist_vs_2atr_full": round(float(spearman(
            [r["draw_dist_atr"] for r in tr],
            [1.0 if r["bounce_2_atr"] else 0.0 for r in tr])), 4),
        "spearman_dist_vs_2atr_oos": round(float(spearman(
            [r["draw_dist_atr"] for r in oos],
            [1.0 if r["bounce_2_atr"] else 0.0 for r in oos])), 4),
        "mean_dist_atr": round(float(np.mean([r["draw_dist_atr"] for r in valid])), 2),
    }
    return out


# ---------------------------------------------------------------------------
# item 8 - live zone accuracy scoreboard
# ---------------------------------------------------------------------------
def grade_of(score: float) -> str:
    """Production cut-offs (app/engines/zone_scoring.py): <60 is excluded live."""
    if score >= 90:
        return "A+"
    if score >= 80:
        return "A"
    if score >= 70:
        return "B"
    if score >= 60:
        return "C"
    return "EXCLUDED"


def annotate_grade(recs: list[dict], tf: str) -> None:
    weights = models.load_adaptive_weights(models.WEIGHTS_PATH)
    for r in recs:
        s = models.adaptive_score(r, tf, weights)
        r["live_score"] = round(float(s), 1)
        r["grade"] = grade_of(float(s))


def run_scoreboard(tf: str = "M5", days: int = 7, bars: int = 10000,
                   write: bool = True) -> dict:
    df = core.load_mt5_cached("XAUUSDm", tf, bars)
    if df is None or df.empty:
        return {"available": False, "reason": "MT5 XAUUSDm cache unavailable"}
    df = df.sort_values("time").reset_index(drop=True)
    end_t = int(df["time"].iloc[-1])
    start_t = end_t - int(days) * 86400
    atr = core.compute_atr(df, 14)
    recs = core.scan_touches(df, atr, horizon=HORIZON[tf], max_age=MAX_AGE[tf])
    window = [r for r in recs if int(r["touch_time"]) >= start_t]
    prev = [r for r in recs if start_t - int(days) * 86400 <= int(r["touch_time"]) < start_t]
    ctx = ict.ICTContext(df, stride=96 if tf == "M5" else 32)
    ctx.annotate(window)
    ctx.annotate(prev)

    tail_bars = HORIZON[tf]
    win_df = df[df["time"] >= start_t]
    window_bars = int(len(win_df))
    trading_days = int(len(np.unique(win_df["time"].to_numpy(np.int64) // 86400)))
    prev_bars = int((df["time"] >= start_t - int(days) * 86400).sum()) - window_bars

    def pack(block: list[dict]) -> dict:
        scores = np.asarray([r["live_score"] for r in block], dtype=np.float64) if block else np.asarray([])
        if block:
            thr = float(np.quantile(scores, 0.80))
            top = [r for r, s in zip(block, scores) if s >= thr]
            rest = [r for r, s in zip(block, scores) if s < thr]
        else:
            top, rest = [], []
        by_day = {}
        for r in block:
            day = utc_iso(int(r["touch_time"]))[:10]
            by_day.setdefault(day, []).append(r)
        return {
            "n": len(block),
            "bounce_1r": rate_stats(r["bounce_1r"] for r in block),
            "bounce_2r": rate_stats(r["bounce_2r"] for r in block),
            "bounce_2_atr": rate_stats(r["bounce_2_atr"] for r in block),
            "broke": rate_stats(r["broke"] for r in block),
            "score_mean": round(float(np.mean([r["live_score"] for r in block])), 1) if block else None,
            "top20": {"n": len(top), "bounce_2_atr": rate_stats(r["bounce_2_atr"] for r in top)},
            "rest": {"n": len(rest), "bounce_2_atr": rate_stats(r["bounce_2_atr"] for r in rest)},
            "top20_lift": diff_test(sum(r["bounce_2_atr"] for r in top), len(top),
                                    sum(r["bounce_2_atr"] for r in rest), len(rest)) if top and rest else {},
            "by_day": {d: {"n": len(v),
                           "bounce_2_atr": rate_stats(x["bounce_2_atr"] for x in v)}
                       for d, v in sorted(by_day.items())},
            "by_type": {k: {"n": len(v), "bounce_2_atr": rate_stats(x["bounce_2_atr"] for x in v)}
                        for k, v in split_by(block, lambda r: r["type"]).items()},
            "by_session": {k: {"n": len(v), "bounce_2_atr": rate_stats(x["bounce_2_atr"] for x in v)}
                           for k, v in split_by(block, lambda r: r["session_ny"]).items()},
            "by_grade": {k: {"n": len(v), "bounce_2_atr": rate_stats(x["bounce_2_atr"] for x in v)}
                         for k, v in split_by(block, lambda r: r["grade"]).items()},
        }

    annotate_grade(window, tf)
    annotate_grade(prev, tf)
    cur, base = pack(window), pack(prev)
    drift = diff_test(cur["bounce_2_atr"]["k"], cur["bounce_2_atr"]["n"],
                      base["bounce_2_atr"]["k"], base["bounce_2_atr"]["n"]) if window and prev else {}
    out = {
        "available": True,
        "tf": tf,
        "days": days,
        "window_utc": {"start": utc_iso(start_t), "end": utc_iso(end_t)},
        "window_bars": window_bars,
        "tail_bars_unscored": tail_bars,
        "data_health": {
            "trading_days": trading_days,
            "avg_bars_per_trading_day": round(window_bars / max(trading_days, 1), 1),
            "previous_window_bars": prev_bars,
            "bars_vs_previous_pct": round(100.0 * window_bars / prev_bars, 1) if prev_bars else None,
            "note": "forex is closed on weekends, so a 7-calendar-day window holds ~5 trading days",
        },
        "zones": cur,
        "previous_window": base,
        "drift_vs_previous": drift,
        "rule": "closed-bar causal zones; only first touch per zone; outcome horizon fully inside data; "
                "grade = production adaptive score (A+>=90, A>=80, B>=65, C<65)",
    }
    if write:
        SCORE_DIR.mkdir(parents=True, exist_ok=True)
        (SCORE_DIR / f"scoreboard_{tf}_{days}d.json").write_text(
            json.dumps(sanitize(out), ensure_ascii=False, indent=2), encoding="utf-8")
        csv_rows = []
        for grade, g in cur["by_grade"].items():
            csv_rows.append({"metric": "grade", "value": grade, "n": g["n"],
                             "pct": g["bounce_2_atr"]["pct"],
                             "ci_lo": g["bounce_2_atr"]["ci_lo"], "ci_hi": g["bounce_2_atr"]["ci_hi"]})
        for sess, g in cur["by_session"].items():
            csv_rows.append({"metric": "session", "value": sess, "n": g["n"],
                             "pct": g["bounce_2_atr"]["pct"],
                             "ci_lo": g["bounce_2_atr"]["ci_lo"], "ci_hi": g["bounce_2_atr"]["ci_hi"]})
        pd.DataFrame(csv_rows).to_csv(SCORE_DIR / f"scoreboard_{tf}_{days}d.csv", index=False)
    return out


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scoreboard", action="store_true",
                    help="only run the live accuracy scoreboard")
    ap.add_argument("--days", type=str, default="", help="scoreboard window(s), comma separated")
    ap.add_argument("--tf", type=str, default="M5")
    args = ap.parse_args()

    if args.scoreboard:
        days_list = [int(x) for x in str(args.days).split(",") if x.strip()] if args.days else [7, 14]
        for d in days_list:
            res = run_scoreboard(args.tf, d)
            print(f"[scoreboard] {args.tf} {d}d: n={res.get('zones', {}).get('n')} "
                  f"2ATR={res.get('zones', {}).get('bounce_2_atr', {}).get('pct')}%")
        return

    RESULTS.mkdir(parents=True, exist_ok=True)
    CSVOUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    payload: dict = {
        "batch": 2,
        "work_order": "DEEPSEEK_WORK_ORDER_PHASE2.md items 5-8",
        "generated_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "method": {
            "timezone": "broker EET/EEST -> UTC via hub.core.server_to_utc (EU DST)",
            "causality": "zones use bars <= k; labels use bars > touch; invalidation wins same-bar",
            "oos": "chronological 60% IS / 40% OOS by touch time + 5-fold expanding window",
            "target": "bounce_2_atr = +2xATR(14) before close-invalidation; bounce_2r also reported",
            "stats": "Wilson 95% CI, two-proportion z-test, Spearman",
            "app_modified": False,
        },
        "data": {},
    }

    # ---- items 6 & 7: long CSV history (M5 50k / M15 15k) ----
    csv_sets = {}
    for tf, bars in CSV_BARS.items():
        log(f"loading CSV {tf} ({bars} bars) for items 6-7 ...")
        df = core.load_csv(tf, bars)
        recs, atr = scan(df, tf)
        csv_sets[tf] = (df, recs, atr)
        payload["data"][f"csv_{tf}"] = {
            "n_bars": len(df), "n_records": len(recs),
            "start_utc": utc_iso(int(df["time"].iloc[0])),
            "end_utc": utc_iso(int(df["time"].iloc[-1])),
        }

    log("item 6: regime switching ...")
    payload["item6"] = {}
    for tf, (df, recs, atr) in csv_sets.items():
        payload["item6"][tf] = analyse_regime(recs, df, tf)
        log(f"  {tf}: TREND n={payload['item6'][tf]['full']['regimes']['TREND']['n']} "
            f"RANGE n={payload['item6'][tf]['full']['regimes']['RANGE']['n']}")

    log("item 7: draw on liquidity ...")
    payload["item7"] = {}
    for tf, (df, recs, atr) in csv_sets.items():
        payload["item7"][tf] = analyse_draw(recs, df, atr, tf)
        log(f"  {tf}: valid draw {payload['item7'][tf]['valid_pct']}% of {len(recs)} zones")

    # ---- item 5: MT5 aligned cross-asset ----
    log("item 5: cross-metal / multi-currency SMT ...")
    payload["item5"] = {}
    for tf, bars in MT5_BARS.items():
        m = load_aligned(tf, bars)
        if m is None:
            payload["item5"][tf] = {"available": False, "reason": "MT5 alignment unavailable"}
            continue
        df = frame_from_aligned(m)
        recs, atr = scan(df, tf)
        payload["item5"][tf] = analyse_smt(recs, m, atr, tf)
        payload["item5"][tf]["n_bars"] = len(m)
        payload["item5"][tf]["start_utc"] = utc_iso(int(m["time"].iloc[0]))
        payload["item5"][tf]["end_utc"] = utc_iso(int(m["time"].iloc[-1]))
        payload["data"][f"mt5_{tf}"] = {
            "symbols": SYMBOLS, "n_bars_aligned": len(m),
            "start_utc": utc_iso(int(m["time"].iloc[0])),
            "end_utc": utc_iso(int(m["time"].iloc[-1])),
        }
        log(f"  {tf}: n={len(recs)} SMT_METAL={payload['item5'][tf]['event_share_pct']['smt_metal']}% "
            f"SMT_FULL={payload['item5'][tf]['event_share_pct']['smt_full']}%")

    # ---- item 8: scoreboard ----
    log("item 8: live zone accuracy scoreboard ...")
    payload["item8"] = {
        "design": {
            "purpose": "retrospective 7-14 day accuracy check of the live zone system",
            "window": "last N UTC days of MT5 M5 bars, zones rebuilt with the same causal rules",
            "metrics": ["bounce_2_atr", "bounce_2r", "invalidation", "by grade", "by session",
                        "drift vs previous equal-length window"],
            "honest_proxy": "recomputes zone quality from bars; it is NOT a replay of historical "
                            "live predictions because the live log does not exist yet",
            "live_logging_spec": [
                "append every emitted zone to data/live/zone_predictions.csv with: zone_id, "
                "created_utc, tf, type, low, high, grade, score, model_prob, session",
                "append resolved outcomes to data/live/zone_outcomes.csv with: zone_id, "
                "touch_utc, resolved_utc, mfe_atr, mae_atr, bounce_2_atr, bounced_2r, invalidated",
                "scoreboard joins the two files on zone_id (no recomputation for audited metrics)",
            ],
            "cli": "python phase2/run_phase2_batch2.py --scoreboard --days 7,14 --tf M5",
        },
        "windows": {},
    }
    for d in (7, 14):
        payload["item8"]["windows"][f"{d}d"] = run_scoreboard("M5", d)
        z = payload["item8"]["windows"][f"{d}d"].get("zones", {})
        log(f"  7/14d {d}d: n={z.get('n')} 2ATR={z.get('bounce_2_atr', {}).get('pct')}%")

    # ---- CSV evidence tables ----
    rows5 = []
    for tf, res in payload["item5"].items():
        if not isinstance(res, dict) or not res.get("available", True):
            continue
        for sample in ("groups_full", "groups_oos"):
            for name, g in res.get(sample, {}).items():
                if name == "SCORE_MONOTONIC":
                    continue
                for side in ("yes", "no"):
                    gg = g.get(side, {})
                    if gg.get("n"):
                        rows5.append({"tf": tf, "sample": sample, "group": name, "side": side,
                                      "n": gg["n"], "pct_2atr": gg["bounce_2_atr"]["pct"],
                                      "ci_lo": gg["bounce_2_atr"]["ci_lo"],
                                      "ci_hi": gg["bounce_2_atr"]["ci_hi"]})
    if rows5:
        pd.DataFrame(rows5).to_csv(CSVOUT / "batch2_item5_smt_groups.csv", index=False)

    rows6 = []
    for tf, res in payload["item6"].items():
        for sample in ("full", "oos"):
            for reg, g in res[sample]["regimes"].items():
                for side in ("with", "counter", "all"):
                    gg = g[side]
                    if gg.get("n"):
                        rows6.append({"tf": tf, "sample": sample, "regime": reg, "align": side,
                                      "n": gg["n"], "pct_2atr": gg["bounce_2_atr"]["pct"],
                                      "ci_lo": gg["bounce_2_atr"]["ci_lo"],
                                      "ci_hi": gg["bounce_2_atr"]["ci_hi"]})
    if rows6:
        pd.DataFrame(rows6).to_csv(CSVOUT / "batch2_item6_regime_groups.csv", index=False)

    rows7 = []
    for tf, res in payload["item7"].items():
        for sample in ("full", "oos"):
            for b, g in res[sample]["buckets"].items():
                if g.get("n"):
                    rows7.append({"tf": tf, "sample": sample, "bucket": b, "n": g["n"],
                                  "pct_2atr": g["bounce_2_atr"]["pct"],
                                  "ci_lo": g["bounce_2_atr"]["ci_lo"],
                                  "ci_hi": g["bounce_2_atr"]["ci_hi"],
                                  "reach_pct": g["reach_target"]["pct"]})
    if rows7:
        pd.DataFrame(rows7).to_csv(CSVOUT / "batch2_item7_draw_buckets.csv", index=False)

    out_path = RESULTS / "phase2_batch_2.json"
    out_path.write_text(json.dumps(sanitize(payload), ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"wrote {out_path}")
    log(f"finished in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
