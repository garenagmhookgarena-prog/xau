"""Phase 4 core primitives — causal feature engineering, entry simulation & statistics.

Design contract
---------------
* Strictly causal: every gate is evaluated at the bar where it becomes known
  (``trigger_bar``); entry is the CLOSE of that bar.  No gate may read a bar
  after its own trigger bar.
* Two label families are kept side by side so Phase 1-3 numbers can be
  reproduced and compared against the new execution protocol:
    - ``touch-anchored``: outcome measured from the touch-bar reference price
      (the Phase 1-3 definition, base M5 38.3% / M15 39.1%).
    - ``entry-anchored``: outcome measured from the actual entry close after
      the confirmation delay (the Phase 4 trading protocol).
* Cost model: ``COST_USD`` per round trip ($0.24 spread + $0.06 slippage),
  converted to ATR with the ATR at the trigger bar.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parents[1]
if str(HUB_DIR) not in sys.path:
    sys.path.insert(0, str(HUB_DIR))

from hub import models  # noqa: E402
from hub.core import (  # noqa: E402
    CACHE,
    compute_atr,
    diff_test,
    load_csv,
    rate_stats,
    scan_touches,
    time_split,
    wilson,
)
from research_neural_net import _align_ref_asset, _auc, build_tensors  # noqa: E402
from research_sqzmom_macdl import compute_macdl, compute_sqzmom  # noqa: E402
from research_wyckoff_rsi import compute_rsi  # noqa: E402
from research_master_wyckoff_combo import build_htf_bos_flags  # noqa: E402

# ---------------------------------------------------------------------------
# configuration
# ---------------------------------------------------------------------------
TF_CFG: dict[str, dict[str, Any]] = {
    "M5": {"bars": 50000, "horizon": 48, "bar_sec": 300, "cooldown_bars": 3, "embargo_bars": 12},
    "M15": {"bars": 15000, "horizon": 32, "bar_sec": 900, "cooldown_bars": 2, "embargo_bars": 8},
}

COST_BASE = 0.30
COST_STRESS = (0.30, 0.60, 1.00)

# tuned SQZ/MACDL config from results/sqzmom_macdl_tuned.json (IS-selected)
TUNED = {
    "M5": {"fast": 8, "slow": 21, "sig": 5, "sqz_len": 20, "bb": 2.0, "kc": 1.5},
    "M15": {"fast": 8, "slow": 21, "sig": 5, "sqz_len": 20, "bb": 2.0, "kc": 1.5},
}

CONFIRM_BARS = 3          # max bars a trigger may take after the touch
SQUEEZE_WAIT = 11         # post-touch squeeze->explode window (bars ti+5..ti+11)


# ---------------------------------------------------------------------------
# data loading
# ---------------------------------------------------------------------------
def load_source(tf_name: str, source: str = "csv", bars: int | None = None) -> pd.DataFrame:
    cfg = TF_CFG[tf_name]
    n = int(bars or cfg["bars"])
    if source == "mt5_cache":
        p = CACHE / f"MT5_XAUUSDm_{tf_name}.csv"
        df = pd.read_csv(p)
        df["time"] = pd.to_numeric(df["time"], errors="coerce").astype("int64")
        df = df.sort_values("time").drop_duplicates("time").reset_index(drop=True).tail(n).reset_index(drop=True)
        return df
    return load_csv(tf_name, n)


# ---------------------------------------------------------------------------
# enrichment: labels + component gates (all causal)
# ---------------------------------------------------------------------------
def _forward_best(df: pd.DataFrame, atr: np.ndarray, ti: int, ref: float, is_dem: bool,
                  ext_h: int, zlo: float, zhi: float) -> tuple[float, int | None, int | None, int]:
    """Best favourable excursion (ATR) + bar index of +2/+4 ATR + bars scanned."""
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    a = max(float(atr[ti]), 0.1)
    best = 0.0
    b2 = b4 = None
    k_end = ti
    for k in range(ti + 1, min(n, ti + ext_h + 1)):
        k_end = k
        fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
        if fav > best:
            best = fav
        if b2 is None and best >= 2.0:
            b2 = k
        if b4 is None and best >= 4.0:
            b4 = k
        inv = (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a)
        if inv:
            break
    return best, b2, b4, k_end


def enrich(df: pd.DataFrame, atr: np.ndarray, recs: list[dict], tf_name: str) -> list[dict]:
    """Attach Phase-4 component gates + labels to every touch record (in place)."""
    cfg = TF_CFG[tf_name]
    tuned = TUNED[tf_name]
    horizon = int(cfg["horizon"])
    ext_h = horizon * 2

    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(len(df))
    t_sec = df["time"].to_numpy(dtype=np.int64)
    n = len(df)

    rsi = compute_rsi(c, 14)
    ema20 = pd.Series(c).ewm(span=20, adjust=False).mean().to_numpy()
    vol_ma = pd.Series(v).rolling(20, min_periods=1).mean().to_numpy()

    macdl, _macd, _sig = compute_macdl(c, tuned["fast"], tuned["slow"], tuned["sig"])
    sqz_on, sqz_off, sqz_val = compute_sqzmom(h, l, c, tuned["sqz_len"], tuned["bb"], tuned["kc"])
    ttm_sq = compute_sqzmom(h, l, c, 20, 2.0, 1.5)[0]
    tr = np.maximum(h - l, 1e-6)
    atr5 = pd.Series(tr).rolling(5, min_periods=1).mean().to_numpy()
    atr20 = pd.Series(tr).rolling(20, min_periods=1).mean().to_numpy()

    # Asian session high/low (causal, resets each UTC day; only valid after 07 UTC)
    utc_day = t_sec // 86400
    utc_hr = (t_sec % 86400) // 3600
    asia_hi = np.full(n, np.nan)
    asia_lo = np.full(n, np.nan)
    cur_d = utc_day[0]
    d_hi, d_lo = -1e18, 1e18
    for i in range(n):
        if utc_day[i] != cur_d:
            cur_d = utc_day[i]
            d_hi, d_lo = -1e18, 1e18
        if utc_hr[i] < 7:
            d_hi = max(d_hi, h[i])
            d_lo = min(d_lo, l[i])
        elif d_hi > -1e17:
            asia_hi[i] = d_hi
            asia_lo[i] = d_lo

    h4_dir, h4_seq = build_htf_bos_flags(df, tf_seconds=14400, max_bars_active=12)
    seen_h4_seq: set[int] = set()

    for r in recs:
        ti = int(r["touch_idx"])
        a = max(float(r["atr"]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        mid = 0.5 * (zlo + zhi)
        ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        broke_init = bool(r.get("broke_close", False))
        r["is_dem"] = bool(is_dem)
        r["ref"] = ref
        r["mid"] = mid

        # ---- touch-anchored labels (Phase 1-3 definitions, validation only) ----
        best_t, _b2, _b4, _ = _forward_best(df, atr, ti, ref, is_dem, ext_h, zlo, zhi)
        r["y2_touch"] = 1 if int(r.get("bounce_2_atr", 0)) == 1 else 0
        r["y4_touch"] = 1 if best_t >= 4.0 else 0
        r["best_touch_atr"] = round(best_t, 3)

        # ---- Wyckoff suite (research_master_wyckoff_combo definitions) ----
        spring = 0
        if ti >= 12 and not broke_init:
            if is_dem and ((l[ti] < np.min(l[ti - 12:ti])) or (l[ti] < zlo)) and c[ti] >= zlo:
                spring = 1
            elif (not is_dem) and ((h[ti] > np.max(h[ti - 12:ti])) or (h[ti] > zhi)) and c[ti] <= zhi:
                spring = 1
        r["wk_spring"] = spring

        rsi_div = 0
        if ti >= 30:
            if is_dem:
                ci = ti - 2 + int(np.argmin(l[ti - 2:ti + 1]))
                pi = (ti - 30) + int(np.argmin(l[ti - 30:ti - 3]))
                if l[ci] <= l[pi] + 0.15 * a and rsi[ci] >= rsi[pi] + 2.0 and rsi[pi] <= 45.0:
                    rsi_div = 1
            else:
                ci = ti - 2 + int(np.argmax(h[ti - 2:ti + 1]))
                pi = (ti - 30) + int(np.argmax(h[ti - 30:ti - 3]))
                if h[ci] >= h[pi] - 0.15 * a and rsi[ci] <= rsi[pi] - 2.0 and rsi[pi] >= 55.0:
                    rsi_div = 1
        r["rsi_div"] = rsi_div

        no_sup = 0
        if not broke_init:
            for k in range(ti, min(n, ti + 4)):
                if (is_dem and c[k] < zlo - 0.1 * a) or ((not is_dem) and c[k] > zhi + 0.1 * a):
                    break
                if (h[k] - l[k]) <= 0.7 * a and abs(c[k] - o[k]) <= 0.35 * a and v[k] <= 0.75 * max(vol_ma[k], 1.0):
                    no_sup = 1
                    break
        r["wk_nosup"] = no_sup
        r["wk_abs"] = 1 if (not broke_init and v[ti] >= 1.5 * max(vol_ma[ti], 1.0)
                            and abs(c[ti] - o[ti]) <= 0.45 * a) else 0

        flip_bar = -1
        if not broke_init:
            for k in range(ti + 1, min(n, ti + 4)):
                if (is_dem and c[k] < zlo - 0.1 * a) or ((not is_dem) and c[k] > zhi + 0.1 * a):
                    break
                if is_dem and ((rsi[k] - rsi[ti] >= 5.0) or (rsi[ti] < 50.0 <= rsi[k])):
                    flip_bar = k
                    break
                if (not is_dem) and ((rsi[ti] - rsi[k] >= 5.0) or (rsi[ti] > 50.0 >= rsi[k])):
                    flip_bar = k
                    break
        r["rsi_flip3"] = 1 if flip_bar != -1 else 0

        lps_bar = -1
        if not broke_init:
            sos_bar = -1
            for s in range(ti, min(n, ti + 5)):
                if (is_dem and c[s] < zlo - 0.1 * a) or ((not is_dem) and c[s] > zhi + 0.1 * a):
                    break
                bdir_s = (c[s] - o[s]) if is_dem else (o[s] - c[s])
                out_z = (c[s] > zhi) if is_dem else (c[s] < zlo)
                if bdir_s >= 0.8 * a and out_z:
                    sos_bar = s
                    break
            if sos_bar != -1:
                for p in range(sos_bar + 1, min(n, sos_bar + 6)):
                    if (is_dem and c[p] < zlo - 0.1 * a) or ((not is_dem) and c[p] > zhi + 0.1 * a):
                        break
                    pulled = (l[p] <= c[sos_bar] - 0.2 * a) if is_dem else (h[p] >= c[sos_bar] + 0.2 * a)
                    held = (c[p] >= mid) if is_dem else (c[p] <= mid)
                    if pulled and held and v[p] < v[sos_bar]:
                        lps_bar = p
                        break
        r["wk_lps"] = 1 if lps_bar != -1 else 0

        wk_base = (spring == 1 or rsi_div == 1 or no_sup == 1 or r["wk_abs"] == 1)
        r["wk_flip"] = 1 if (wk_base and r["rsi_flip3"] == 1) else 0
        r["master_wyckoff"] = 1 if (r["wk_flip"] == 1 or r["wk_lps"] == 1) else 0
        r["master_wyckoff_vshape"] = 0  # filled below
        r["master_wyckoff_h4"] = 0

        # ---- ATR compression / V-shape / session sweep ----
        comp = vshape = 0
        if ti >= 8:
            avg_rng = float(np.mean(h[ti - 8:ti] - l[ti - 8:ti])) / a
            net_disp = abs(c[ti - 1] - c[ti - 8]) / a
            if avg_rng <= 0.75 and net_disp < 1.5:
                comp = 1
            if net_disp >= 2.2 or avg_rng >= 1.3:
                vshape = 1
        r["comp"] = comp
        r["vshape"] = vshape
        r["master_wyckoff_vshape"] = 1 if (vshape == 1 and r["master_wyckoff"] == 1) else 0

        bdir = int(h4_dir[ti])
        bseq = int(h4_seq[ti])
        aligned = (is_dem and bdir == 1) or ((not is_dem) and bdir == -1)
        r["h4_bos_aligned"] = 1 if aligned else 0
        r["master_wyckoff_h4"] = 1 if (aligned and r["master_wyckoff"] == 1) else 0

        s_sweep = 0
        if not broke_init and 7 <= utc_hr[ti] <= 16 and not np.isnan(asia_lo[ti]):
            if is_dem and l[ti] < asia_lo[ti] and c[ti] >= asia_lo[ti]:
                s_sweep = 1
            elif (not is_dem) and h[ti] > asia_hi[ti] and c[ti] <= asia_hi[ti]:
                s_sweep = 1
        r["session_sweep"] = s_sweep

        # ---- Tuned SQZMOM_LB + MACDL triggers (bar ti..ti+3) ----
        ml_turn_b = ml_cross_b = sqz_turn_b = sqz_rel_b = -1
        had_sqz = ti >= tuned["sqz_len"] and bool(np.any(sqz_on[ti - 5:ti + 1]))
        if not broke_init and ti >= max(tuned["slow"], tuned["sqz_len"]) + 1:
            for k in range(ti, min(n, ti + CONFIRM_BARS + 1)):
                if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                    break
                if ml_turn_b == -1 and ((is_dem and macdl[k] > macdl[k - 1]) or ((not is_dem) and macdl[k] < macdl[k - 1])):
                    ml_turn_b = k
                if ml_cross_b == -1 and ((is_dem and macdl[k - 1] <= 0 < macdl[k]) or ((not is_dem) and macdl[k - 1] >= 0 > macdl[k])):
                    ml_cross_b = k
                if sqz_turn_b == -1 and ((is_dem and sqz_val[k] > sqz_val[k - 1]) or ((not is_dem) and sqz_val[k] < sqz_val[k - 1])):
                    sqz_turn_b = k
                if sqz_rel_b == -1 and had_sqz and sqz_off[k] and (
                    (is_dem and sqz_val[k] > sqz_val[k - 1]) or ((not is_dem) and sqz_val[k] < sqz_val[k - 1])
                ):
                    sqz_rel_b = k

        hm3 = (not broke_init and ti + 3 < n
               and all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 4)))
        fusion = (ml_turn_b != -1 and sqz_turn_b != -1)
        r["sqz_cross0"] = 1 if (ml_cross_b != -1 and sqz_turn_b != -1) else 0
        r["sqz_rel_fusion"] = 1 if (sqz_rel_b != -1 and ml_turn_b != -1) else 0
        r["sqz_fusion_hold3"] = 1 if (fusion and hm3) else 0
        r["sqz_master_tuned"] = 1 if (r["sqz_cross0"] or r["sqz_rel_fusion"] or r["sqz_fusion_hold3"]) else 0
        r["hold_mid3"] = 1 if hm3 else 0
        # trigger bar of the tuned fusion: latest of MACDL turn / SQZMOM turn / hold-3 check
        trig = [ti]
        if ml_turn_b != -1:
            trig.append(ml_turn_b)
        if sqz_turn_b != -1:
            trig.append(sqz_turn_b)
        if hm3:
            trig.append(ti + 3)
        r["sqz_trigger_bar"] = int(max(trig))

        # ---- Post-touch squeeze -> explosion (research_squeeze_explosion) ----
        post_sq = post_sq_exp = 0
        post_sq_trig = -1
        if not broke_init and ti + 6 < n:
            holds = all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 5))
            box_h = (float(np.max(h[ti + 1:ti + 5])) - float(np.min(l[ti + 1:ti + 5]))) / a
            if holds and (box_h <= 1.6 or bool(np.any(ttm_sq[ti + 1:ti + 5]))
                          or (atr5[ti + 4] / max(atr20[ti + 4], 1e-6)) <= 0.75):
                post_sq = 1
                box_hi = float(np.max(h[ti + 1:ti + 5]))
                box_lo = float(np.min(l[ti + 1:ti + 5]))
                for k in range(ti + 5, min(n, ti + SQUEEZE_WAIT + 1)):
                    if (is_dem and c[k] < zlo - 0.1 * a) or ((not is_dem) and c[k] > zhi + 0.1 * a):
                        break
                    bd = (c[k] - o[k]) if is_dem else (o[k] - c[k])
                    out = (c[k] > box_hi) if is_dem else (c[k] < box_lo)
                    if out and bd >= 0.6 * a and v[k] >= 1.2 * max(vol_ma[k], 1.0):
                        post_sq_exp = 1
                        post_sq_trig = k
                        break
        r["post_sq"] = post_sq
        r["sqz_explode"] = post_sq_exp
        r["sqz_explode_bar"] = int(post_sq_trig)

        # ---- Time-Decay stalls (Phase 3 definition) ----
        for N in (1, 3, 6, 12):
            still = not broke_init and (ti + N < n)
            if still:
                mx = 0.0
                for k in range(ti + 1, ti + N + 1):
                    if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                        still = False
                        break
                    mx = max(mx, ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a))
                r[f"stall_{N}"] = 1 if (still and mx < 1.0) else 0
                r[f"progress_{N}_atr"] = round(float(mx), 3)
            else:
                r[f"stall_{N}"] = 0
                r[f"progress_{N}_atr"] = 0.0

        # ---- HGB feature row ----
        r["_x"] = models.feature_row(r)

    return recs


# ---------------------------------------------------------------------------
# entry + exit simulation
# ---------------------------------------------------------------------------
def _trail_paths(df: pd.DataFrame, atr: np.ndarray, ema20: np.ndarray, ti: int, eb: int,
                 ep: float, sl_px: float, is_dem: bool, horizon: int) -> dict:
    """Simulate causal exits from entry bar ``eb`` at price ``ep``.

    Returns gross PnL in ATR for each exit rule plus the entry-anchored labels.
    Ordered conservatively inside each bar: stop is checked before targets.
    """
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    a = max(float(atr[ti]), 0.1)
    zlo, zhi = 0.0, 0.0  # invalidation handled by caller via passed sl / zone fields
    end = min(n - 1, eb + horizon)
    sign = 1.0 if is_dem else -1.0

    # gross ATR favourable / adverse path
    fav = np.empty(max(0, end - eb), dtype=np.float64)
    for j, k in enumerate(range(eb + 1, end + 1)):
        fav[j] = ((h[k] - ep) / a) if is_dem else ((ep - l[k]) / a)

    y2 = int(np.any(fav >= 2.0)) if fav.size else 0
    y4 = int(np.any(fav >= 4.0)) if fav.size else 0

    # --- exit 1: 50% +2ATR, 50% BE -> +4ATR (Phase 3 split) ---
    sl_dist = max(abs(ep - sl_px) / a, 0.5)
    hit2 = False
    val_split = None
    for j, k in enumerate(range(eb + 1, end + 1)):
        f = fav[j]
        adv_c = (c[k] < sl_px) if is_dem else (c[k] > sl_px)
        adv_s = (l[k] <= sl_px) if is_dem else (h[k] >= sl_px)
        if not hit2:
            if adv_s or adv_c:
                val_split = -sl_dist
                break
            if f >= 2.0:
                hit2 = True
                if f >= 4.0:
                    val_split = 3.0
                    break
        else:
            if f >= 4.0:
                val_split = 3.0
                break
            be = (l[k] <= ep) if is_dem else (h[k] >= ep)
            if be:
                val_split = 1.0
                break
    if val_split is None:
        end_px = c[end]
        rem = ((end_px - ep) / a) * sign
        val_split = (1.0 + 0.5 * max(0.0, rem)) if hit2 else rem

    # --- exit 2: fixed +2ATR / SL ---
    val_fix2 = None
    for j, k in enumerate(range(eb + 1, end + 1)):
        adv_s = (l[k] <= sl_px) if is_dem else (h[k] >= sl_px)
        if adv_s:
            val_fix2 = -sl_dist
            break
        if fav[j] >= 2.0:
            val_fix2 = 2.0
            break
    if val_fix2 is None:
        val_fix2 = ((c[end] - ep) / a) * sign

    # --- exit 3: EMA20 trail (causal: previous bar's EMA as the stop) ---
    stop = sl_px
    val_ema = None
    for j, k in enumerate(range(eb + 1, end + 1)):
        if (l[k] <= stop) if is_dem else (h[k] >= stop):
            px = min(o[k], stop) if is_dem else max(o[k], stop)
            val_ema = ((px - ep) / a) * sign
            break
        stop = max(stop, float(ema20[k])) if is_dem else min(stop, float(ema20[k]))
    if val_ema is None:
        val_ema = ((c[end] - ep) / a) * sign

    # --- exit 4: Chandelier ATR trail (high since entry - 3*ATR) ---
    stop = sl_px
    hh = ep
    ll = ep
    val_chand = None
    for j, k in enumerate(range(eb + 1, end + 1)):
        if (l[k] <= stop) if is_dem else (h[k] >= stop):
            px = min(o[k], stop) if is_dem else max(o[k], stop)
            val_chand = ((px - ep) / a) * sign
            break
        hh = max(hh, float(h[k]))
        ll = min(ll, float(l[k]))
        stop = max(stop, hh - 3.0 * a) if is_dem else min(stop, ll + 3.0 * a)
    if val_chand is None:
        val_chand = ((c[end] - ep) / a) * sign

    return {
        "ep": float(ep), "eb": int(eb), "sl_dist": float(sl_dist),
        "y2": y2, "y4": y4,
        "gross": {
            "split_be4": float(val_split),
            "fixed2": float(val_fix2),
            "ema20_trail": float(val_ema),
            "chand_atr3": float(val_chand),
        },
    }


def simulate_trade(df, atr, ema20, r: dict, entry_bar: int, exit_keys: tuple[str, ...],
                   horizon: int) -> dict:
    ti = int(r["touch_idx"])
    a = max(float(r["atr"]), 0.1)
    is_dem = bool(r["is_dem"])
    zlo, zhi = float(r["low"]), float(r["high"])
    eb = int(entry_bar)
    ep = float(df["close"].to_numpy(dtype=np.float64)[eb])
    sl_px = min(zlo - 0.1 * a, ep - 1.0 * a) if is_dem else max(zhi + 0.1 * a, ep + 1.0 * a)
    sim = _trail_paths(df, atr, ema20, ti, eb, ep, sl_px, is_dem, horizon)
    out = {
        "ti": ti, "eb": eb, "entry_time": int(df["time"].to_numpy(dtype=np.int64)[eb]),
        "touch_time": int(r["touch_time"]), "atr": a, "is_dem": is_dem,
        "y2": sim["y2"], "y4": sim["y4"], "sl_dist": sim["sl_dist"],
        "delay_bars": eb - ti,
        "progress_atr": (((float(df["high"].to_numpy()[eb]) - r["ref"]) / a) if is_dem
                         else ((r["ref"] - float(df["low"].to_numpy()[eb])) / a)),
        "gross": {k: sim["gross"][k] for k in exit_keys},
    }
    return out


def net_pnl(tr: dict, exit_key: str, cost_usd: float) -> float:
    return float(tr["gross"][exit_key]) - cost_usd / max(float(tr["atr"]), 1e-6)


# ---------------------------------------------------------------------------
# deduplication
# ---------------------------------------------------------------------------
def dedup_trades(trades: list[dict], cooldown_bars: int, bar_sec: int) -> list[dict]:
    """Directional cooldown: keep the first trade per direction inside the window."""
    keep: list[dict] = []
    last: dict[int, int] = {}
    for tr in sorted(trades, key=lambda x: x["entry_time"]):
        d = 1 if tr["is_dem"] else -1
        if d in last and tr["entry_time"] - last[d] < cooldown_bars * bar_sec:
            continue
        keep.append(tr)
        last[d] = tr["entry_time"]
    return keep


def merge_m15_over_m5(m15: list[dict], m5: list[dict], window_sec: int = 900) -> list[dict]:
    """M15 > M5 merge: drop an M5 trade if an M15 trade in the same direction is
    within ``window_sec`` (M15 owns the setup)."""
    out = list(m15)
    times = {}
    for tr in m15:
        times.setdefault(1 if tr["is_dem"] else -1, []).append(tr["entry_time"])
    for arr in times.values():
        arr.sort()
    for tr in m5:
        d = 1 if tr["is_dem"] else -1
        near = times.get(d, [])
        if any(abs(tr["entry_time"] - t) <= window_sec for t in near):
            continue
        out.append(tr)
    return sorted(out, key=lambda x: x["entry_time"])


# ---------------------------------------------------------------------------
# statistics
# ---------------------------------------------------------------------------
def expectancy_stats(pnls: np.ndarray, label: str = "strategy") -> dict:
    """Mean net ATR/trade + PF + MaxDD + bootstrap CI and one-sided p-value."""
    p = np.asarray(pnls, dtype=np.float64)
    n = int(p.size)
    if n == 0:
        return {"label": label, "n": 0}
    wins = float(p[p > 0].sum())
    losses = float(-p[p < 0].sum())
    eq = np.cumsum(p)
    peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
    mdd = float(np.max(peak - eq))
    rng = np.random.default_rng(42)
    reps = 2000
    means = np.empty(reps, dtype=np.float64)
    for i in range(reps):
        idx = rng.integers(0, n, size=n)
        means[i] = float(p[idx].mean())
    return {
        "label": label, "n": n,
        "mean_atr": round(float(p.mean()), 4),
        "median_atr": round(float(np.median(p)), 4),
        "std_atr": round(float(p.std(ddof=1)), 4) if n > 1 else 0.0,
        "win_pct": round(100.0 * float(np.mean(p > 0)), 1),
        "total_atr": round(float(p.sum()), 2),
        "pf": round(wins / losses, 3) if losses > 1e-9 else None,
        "max_dd_atr": round(mdd, 2),
        "mean_ci95": [round(float(np.quantile(means, 0.025)), 4),
                      round(float(np.quantile(means, 0.975)), 4)],
        "p_mean_gt0": round(float(np.mean(means <= 0.0)), 4),
    }


def bootstrap_worst_case(pnls: np.ndarray, block: int = 5, reps: int = 2000,
                         seed: int = 42) -> dict:
    """Stationary block bootstrap (block=5) -> worst-case return / MaxDD."""
    p = np.asarray(pnls, dtype=np.float64)
    n = int(p.size)
    if n < block + 1:
        return {"n": n, "reps": reps, "block": block, "available": False}
    rng = np.random.default_rng(seed)
    tots = np.empty(reps, dtype=np.float64)
    mdds = np.empty(reps, dtype=np.float64)
    for i in range(reps):
        starts = rng.integers(0, max(1, n - block + 1), size=max(1, n // block + 1))
        sample = np.concatenate([p[s:s + block] for s in starts])[:n]
        eq = np.cumsum(sample)
        peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
        tots[i] = float(eq[-1])
        mdds[i] = float(np.max(peak - eq))
    return {
        "n": n, "reps": reps, "block": block, "available": True,
        "median_total_atr": round(float(np.median(tots)), 2),
        "p05_total_atr": round(float(np.quantile(tots, 0.05)), 2),
        "p95_total_atr": round(float(np.quantile(tots, 0.95)), 2),
        "p95_max_dd_atr": round(float(np.quantile(mdds, 0.95)), 2),
        "median_max_dd_atr": round(float(np.median(mdds)), 2),
        "prob_negative": round(float(np.mean(tots < 0)), 3),
    }


def compare_rates(a: list[dict], b: list[dict], key: str = "y2") -> dict:
    """Two-proportion z-test: rate(a) vs rate(b) in percentage points."""
    ka = int(sum(r[key] for r in a))
    kb = int(sum(r[key] for r in b))
    d = diff_test(ka, len(a), kb, len(b))
    return {
        "yes": rate_stats([bool(r[key]) for r in a]),
        "no": rate_stats([bool(r[key]) for r in b]),
        "diff": d,
    }


# ---------------------------------------------------------------------------
# purged / embargoed walk-forward folds
# ---------------------------------------------------------------------------
def purged_folds(recs: list[dict], tf_name: str, folds: int = 5,
                 embargo_bars: int | None = None) -> list[dict]:
    """Expanding-window folds with purge (label overlap) + embargo (adjacency).

    ``recs`` must be sorted by touch time.  For fold ``f`` the training set keeps
    only records whose forward label window (``horizon*2`` bars) ends before the
    test block starts, i.e. ``touch_time <= test_start - (ext_h + embargo) * bar``.
    """
    cfg = TF_CFG[tf_name]
    bar = int(cfg["bar_sec"])
    ext_h = int(cfg["horizon"]) * 2
    emb = int(cfg["embargo_bars"] if embargo_bars is None else embargo_bars)
    n = len(recs)
    edges = np.linspace(0, n, folds + 2).astype(int)
    out = []
    for f in range(1, folds + 1):
        te = np.arange(edges[f], edges[f + 1])
        if te.size == 0:
            continue
        test_start = int(recs[te[0]]["touch_time"])
        cut_time = test_start - (ext_h + emb) * bar
        tr = np.asarray([i for i in range(edges[f]) if int(recs[i]["touch_time"]) <= cut_time], dtype=np.int64)
        # embargo: also drop test records sitting within ``emb`` bars of train end
        if tr.size:
            tr_end_time = int(recs[int(tr[-1])]["touch_time"])
            te = np.asarray([i for i in te if int(recs[i]["touch_time"]) - tr_end_time > emb * bar], dtype=np.int64)
        if tr.size < 50 or te.size < 10:
            continue
        out.append({
            "fold": f, "train_idx": tr, "test_idx": te,
            "train_n": int(tr.size), "test_n": int(te.size),
            "purged": int(edges[f] - tr.size),
            "test_start": test_start,
            "test_end": int(recs[int(te[-1])]["touch_time"]),
            "train_end": int(recs[int(tr[-1])]["touch_time"]),
        })
    return out


def first_thrust_bar(df, atr, r: dict, lo: int, hi: int, need_atr: float = 1.0) -> int | None:
    """Time-Decay Guard: first bar in [lo, hi] where the trade has already moved
    ``need_atr`` in favour without invalidating the zone.  ``None`` = stale setup.
    """
    ti = int(r["touch_idx"])
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    a = max(float(r["atr"]), 0.1)
    is_dem = bool(r["is_dem"])
    ref = float(r["ref"])
    zlo, zhi = float(r["low"]), float(r["high"])
    n = len(df)
    for k in range(max(lo, ti + 1), min(n - 2, hi + 1)):
        inv = (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a)
        if inv:
            return None
        fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
        if fav >= need_atr:
            return k
    return None


def utc_iso(epoch: int | None) -> str | None:
    if epoch is None:
        return None
    return pd.Timestamp(int(epoch), unit="s", tz="UTC").isoformat()
