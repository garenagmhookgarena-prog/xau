#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Z11.4 UNLOCK-FREE TRUE PARALLEL HYPERLOOP (XAUUSDm, M1 input) — Manual Copilot
Orthogonal planes (each builds its OWN fixed signal set; no plane can block another):
  P1 Continuation      : M15 efficiency-ratio trend + fresh leg + shallow pullback + M1 micro-break
  P2 Pullback Retest   : H1 BOS + FVG retest (Z11.2 logic) + in-plane anti-choke wall (>= 1.7R)
  P3 Liquidity Shelf   : $10/$25 grid sweep-reclaim + M15 wick cluster + H4 VP shelf
Coupling: soft continuous weights only (L2 inverse-tail parity, L3 coherent shadow CUSUM + soft brake,
          regime tensor, cross-plane confluence, H1 bias, soft crowding). Weights clip [0.25, 1.75].
Exit (1<->4): fixed-price manual plan, R0 >= 0.65 rATR_M15, RAW / TWO_STATE / LATE, robust split-half pick.
Rules: Zero-EMA, strictly causal, worst-case M1 (SL before TP), no directional bans,
       calibration strictly on Pre-OOS [0 : n_pre).
"""
from __future__ import annotations

import math
import sys
import time
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional, Tuple

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

np.seterr(all="ignore")

# =============================================================================
# 0. CONSTANTS
# =============================================================================
EPS = 1e-9
MAD_K = 1.4826
PRE_FRAC = 0.80
SEC_M15, SEC_H1, SEC_H4, SEC_D1 = 900, 3600, 14400, 86400
RATR_WIN_M1 = 120
RATR_WIN_HTF = 28
VOL_MED_WIN = 60
SESSION_START_UTC, SESSION_END_UTC = 7, 20
START_BAR = 250
BIG = 1 << 50
MIN_GAP_BARS = 30

# --- P1 Continuation ---
P1_ER_N = 16
P1_ER_MIN = 0.30
P1_LEG_W = 120          # M1 bars (8 x M15) for leg extreme
P1_BASE_W = 240         # M1 bars (16 x M15) for leg base
P1_PB_W = 15            # leg extreme must be 3..15 M1 bars old (fresh pullback)
P1_HI_AGE_MIN = 3
P1_IMPULSE_MIN = 2.0    # leg >= 2.0 x rATR_M15
P1_DEPTH_MIN, P1_DEPTH_MAX = 0.30, 1.20
P1_RETRACE_MAX = 0.50
P1_SL_BUF = 0.15

# --- P2 (Z11.2) ---
P2_FVG_K = 0.08
P2_LIFE_H1 = 24
# --- P3 (Z11.2) ---
GRID_STEP = 10.0
GRID_MAJOR = 25.0
P3_NEAR_K = 0.30
P3_VP_K = 0.12
P3_TOUCH_MIN = 5
P3_TOUCH_TOL_K = 0.12
P3_WIN_M15 = 64
P3_SWEEP_MIN_K = 0.05
P3_SWEEP_MAX_K = 0.80
H4_VP_WIN = 30
H4_VP_BINS = 40

# --- Exit / stress / walls ---
WALL_MIN_R = 1.70
FF_CLEAR_R = 3.0
STRESS_CHASE_R = 0.35
STRESS_MIN_R_FRAC = 0.50
EXIT_MODES = ("RAW", "TWO_STATE", "LATE")
DEFAULT_EXIT = {1: "TWO_STATE", 2: "LATE", 3: "TWO_STATE"}
PLANE_WALL = {1: False, 2: True, 3: False}
PLANE_ROLE = {1: "Continuation", 2: "PullbackRetest", 3: "LiquidityShelf"}
REASONS = ("SL", "LOCK", "TP", "TIME")

# --- Loop 3 ---
S_MAX, LAM_SHOCK, K_REF, DEAD_Q = 6.0, 0.95, 0.25, 0.85
DEAD_LO, DEAD_HI = 0.50, 0.60 * S_MAX

# --- Soft coupling / keep-drop ---
W_LO, W_HI = 0.25, 1.75
CONF_WIN, CONF_TAU = 90, 30.0
KEEP_MARGIN = 0.10
EXIT_SWITCH_MARGIN = 0.15

P_FEATS: Dict[int, List[Tuple[str, int, float]]] = {
    1: [("er", 1, 1.0), ("impulse", 1, 0.75), ("retr", 1, 0.75), ("clv", 1, 0.75),
        ("rho", 1, 0.5), ("mom", 1, 1.0), ("trig", 1, 0.5)],
    2: [("clv", 1, 1.0), ("kap", 1, 1.0), ("rho", 1, 0.75), ("strength", 1, 1.0), ("gmid", 1, 0.5)],
    3: [("touch", 1, 1.0), ("vpd", -1, 1.0), ("rho", 1, 1.0), ("clv", 1, 0.75),
        ("major", 1, 0.5), ("depthq", 1, 0.5)],
}


# =============================================================================
# 1. CONFIG
# =============================================================================
@dataclass
class L2Params:
    lam_w: float = 0.0
    lam_xi: float = 0.0


@dataclass
class L3Params:
    beta: float = 0.0
    brake: float = 0.0


@dataclass
class TensorParams:
    regime: float = 0.0
    conf: float = 0.0
    bias: float = 0.0
    crowd: float = 0.0


@dataclass
class Z11Flags:
    active_planes: Tuple[int, ...] = (1, 2, 3)
    exit_map: Optional[Dict[int, str]] = None   # None -> RAW 3R
    l2: L2Params = field(default_factory=L2Params)
    l3: L3Params = field(default_factory=L3Params)
    tensor: TensorParams = field(default_factory=TensorParams)
    stress_mode: bool = False


@dataclass
class Z11Calibration:
    q50_ratr_m15: float = 1.0
    years_pre: float = 1.0
    sp_ratio_max: float = 0.186
    er_ref: np.ndarray = field(default_factory=lambda: np.empty(0))
    ecdf: Dict[Tuple[int, str], np.ndarray] = field(default_factory=dict)
    theta0: Dict[int, float] = field(default_factory=lambda: {1: 0.0, 2: 0.0, 3: 0.0})
    target_per_year: Dict[int, float] = field(default_factory=lambda: {1: 120.0, 2: 70.0, 3: 100.0})
    clv_min: Dict[int, float] = field(default_factory=lambda: {1: 0.0, 2: 0.0, 3: 0.0})
    p2_kap_min: float = 0.0
    p3_rho_min: float = 0.0
    r_min: Dict[int, float] = field(default_factory=lambda: {1: 0.65, 2: 0.80, 3: 0.65})
    r_max: Dict[int, float] = field(default_factory=lambda: {1: 2.00, 2: 3.50, 3: 2.00})
    tp_R: Dict[int, float] = field(default_factory=lambda: {1: 3.0, 2: 3.0, 3: 2.5})
    be_trig: Dict[int, float] = field(default_factory=lambda: {1: 1.55, 2: 1.85, 3: 1.55})
    be_lock: float = 0.15
    trail_start: Dict[int, float] = field(default_factory=lambda: {1: 2.20, 2: 2.40, 3: 2.10})
    max_hold: Dict[int, int] = field(default_factory=lambda: {1: 480, 2: 2880, 3: 360})
    mu_anchor: Dict[Tuple[int, int], float] = field(default_factory=dict)
    sigma_r: Dict[Tuple[int, int], float] = field(default_factory=dict)
    theta_dead: Dict[Tuple[int, int], float] = field(default_factory=dict)
    w_plane: Dict[int, float] = field(default_factory=lambda: {1: 1.0, 2: 1.0, 3: 1.0})
    a_ref: Dict[int, float] = field(default_factory=lambda: {1: 0.1, 2: 0.1, 3: 0.1})
    exit_map: Dict[int, str] = field(default_factory=lambda: dict(DEFAULT_EXIT))
    flags_full: Optional[Z11Flags] = None
    diag: Dict[str, object] = field(default_factory=dict)

    def __post_init__(self):
        for p in (1, 2, 3):
            for d in (1, -1):
                self.mu_anchor.setdefault((p, d), 0.0)
                self.sigma_r.setdefault((p, d), 1.0)
                self.theta_dead.setdefault((p, d), 1.5)


# =============================================================================
# 2. CAUSAL HELPERS
# =============================================================================
def _lag(x, k: int = 1) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    out = np.full(x.shape[0], np.nan)
    if 0 < k < x.shape[0]:
        out[k:] = x[:-k]
    return out


def _ffill(x) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    if x.size == 0:
        return x
    idx = np.where(np.isfinite(x), np.arange(x.shape[0]), 0)
    np.maximum.accumulate(idx, out=idx)
    return x[idx]


def _map_prev(arr, prev_idx) -> np.ndarray:
    out = np.full(prev_idx.shape[0], np.nan)
    ok = prev_idx >= 0
    out[ok] = np.asarray(arr, dtype=np.float64)[prev_idx[ok]]
    return out


def _roll_max(x, w: int) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    out = np.full(len(x), np.nan)
    if len(x) >= w:
        out[w - 1:] = sliding_window_view(x, w).max(axis=1)
    return out


def _roll_min(x, w: int) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    out = np.full(len(x), np.nan)
    if len(x) >= w:
        out[w - 1:] = sliding_window_view(x, w).min(axis=1)
    return out


def _roll_arg(x, w: int, fn, chunk: int = 16384) -> np.ndarray:
    """Absolute index of argmax/argmin over x[t-w+1 .. t] (causal). -1 if undefined."""
    x = np.asarray(x, dtype=np.float64)
    n = x.shape[0]
    out = np.full(n, -1, dtype=np.int64)
    if n < w:
        return out
    win = sliding_window_view(x, w)
    for s in range(0, win.shape[0], chunk):
        blk = win[s:s + chunk]
        out[s + w - 1:s + w - 1 + blk.shape[0]] = fn(blk, axis=1) + np.arange(s, s + blk.shape[0])
    return out


def _min_since(x, start, maxw: int) -> np.ndarray:
    """min x[start..t] for start >= t-maxw+1 (causal)."""
    n = x.shape[0]
    tt = np.arange(n)
    out = np.full(n, np.inf)
    for k in range(maxw):
        src = tt - k
        m = (src >= start) & (src >= 0)
        out = np.where(m, np.minimum(out, x[np.maximum(src, 0)]), out)
    return out


def _max_since(x, start, maxw: int) -> np.ndarray:
    return -_min_since(-np.asarray(x, dtype=np.float64), start, maxw)


def _q(x, q: float, default: float) -> float:
    x = np.asarray(x, dtype=np.float64)
    x = x[np.isfinite(x)]
    return float(np.quantile(x, q)) if x.size else float(default)


def _to_epoch_seconds(ts) -> np.ndarray:
    a = np.asarray(ts)
    if np.issubdtype(a.dtype, np.datetime64):
        return a.astype("datetime64[s]").astype(np.int64)
    if a.dtype == object or a.dtype.kind in ("U", "S"):
        try:
            return np.asarray(a, dtype="datetime64[s]").astype(np.int64)
        except Exception:
            a = a.astype(np.float64)
    a = a.astype(np.float64)
    med = np.nanmedian(a)
    if med > 1e14:
        a = a / 1e9
    elif med > 1e11:
        a = a / 1e3
    return a.astype(np.int64)


def causal_rolling_median_mad(arr, window: int, chunk: int = 16384) -> Tuple[np.ndarray, np.ndarray]:
    x = np.asarray(arr, dtype=np.float64)
    n = x.shape[0]
    med = np.full(n, np.nan)
    mad = np.full(n, np.nan)
    if window < 1 or n < window:
        return med, mad
    win = sliding_window_view(x, window)
    for s in range(0, win.shape[0], chunk):
        blk = win[s:s + chunk]
        m = np.median(blk, axis=1)
        dv = np.median(np.abs(blk - m[:, None]), axis=1)
        a = s + window - 1
        med[a:a + m.shape[0]] = m
        mad[a:a + m.shape[0]] = dv
    return med, mad


def compute_true_range(high, low, close) -> np.ndarray:
    prev_c = np.r_[close[0], close[:-1]]
    return np.maximum(high, prev_c) - np.minimum(low, prev_c)


def _efficiency_ratio(C, n: int) -> Tuple[np.ndarray, np.ndarray]:
    C = np.asarray(C, dtype=np.float64)
    cs = np.cumsum(np.abs(np.diff(C, prepend=C[0])))
    den = cs - _lag(cs, n)
    num = C - _lag(C, n)
    return np.clip(np.abs(num) / (den + EPS), 0.0, 1.0), np.sign(num)


# =============================================================================
# 3. HTF BARS & STRUCTURE (completed bars only)
# =============================================================================
def build_causal_htf_bars(ts, o, h, l, c, v, period_sec) -> Dict:
    n = ts.shape[0]
    bucket = ts // period_sec
    change = np.empty(n, dtype=bool)
    change[0] = True
    change[1:] = bucket[1:] != bucket[:-1]
    starts = np.flatnonzero(change)
    ends = np.r_[starts[1:] - 1, n - 1]
    pos = np.cumsum(change) - 1
    return {
        "o": o[starts].astype(np.float64), "h": np.maximum.reduceat(h, starts),
        "l": np.minimum.reduceat(l, starts), "c": c[ends].astype(np.float64),
        "v": np.add.reduceat(v, starts), "t0": bucket[starts] * period_sec,
        "m1_pos": pos.astype(np.int64), "prev_idx": (pos - 1).astype(np.int64), "period": period_sec,
    }


def enrich_htf_structural_fields(htf: Dict, ratr_win: int = 28) -> None:
    H, L, C = htf["h"], htf["l"], htf["c"]
    nk = C.shape[0]
    med, mad = causal_rolling_median_mad(compute_true_range(H, L, C), ratr_win)
    ratr = med + MAD_K * mad
    htf["ratr"] = ratr
    fh = np.full(nk, np.nan)
    fl = np.full(nk, np.nan)
    if nk >= 5:
        j = np.arange(2, nk - 2)
        a = (H[j] > H[j - 1]) & (H[j] > H[j - 2]) & (H[j] >= H[j + 1]) & (H[j] >= H[j + 2])
        b = (L[j] < L[j - 1]) & (L[j] < L[j - 2]) & (L[j] <= L[j + 1]) & (L[j] <= L[j + 2])
        fh[j[a] + 2] = H[j[a]]   # [2,2] fractal confirmed 2 bars later
        fl[j[b] + 2] = L[j[b]]
    htf["last_fh"] = _ffill(fh)
    htf["last_fl"] = _ffill(fl)
    ref_h, ref_l, cp = _lag(htf["last_fh"], 1), _lag(htf["last_fl"], 1), _lag(C, 1)
    bos = np.zeros(nk, dtype=np.int8)
    bos[(C > ref_h) & (cp <= ref_h)] = 1
    bos[(C < ref_l) & (cp >= ref_l)] = -1
    htf["bos"] = bos
    htf["bias"] = np.nan_to_num(_ffill(np.where(bos != 0, bos.astype(np.float64), np.nan)), nan=0.0)
    htf["mom6"] = (C - _lag(C, 6)) / (ratr + EPS)


def compute_h4_vp_shelves(h4: dict, k_h4: int = H4_VP_WIN, n_bins: int = H4_VP_BINS) -> List[np.ndarray]:
    H, L, V = h4["h"], h4["l"], h4["v"]
    nk = H.shape[0]
    out: List[np.ndarray] = [np.empty(0) for _ in range(nk)]
    for k in range(k_h4 - 1, nk):
        hh, ll, vv = H[k - k_h4 + 1:k + 1], L[k - k_h4 + 1:k + 1], V[k - k_h4 + 1:k + 1]
        lo, hi = float(ll.min()), float(hh.max())
        if hi - lo <= EPS or vv.sum() <= 0:
            continue
        edges = np.linspace(lo, hi, n_bins + 1)
        ov = np.clip(np.minimum(hh[:, None], edges[None, 1:]) - np.maximum(ll[:, None], edges[None, :-1]), 0.0, None)
        prof = (ov / np.maximum(hh - ll, EPS)[:, None] * vv[:, None]).sum(axis=0)
        thr = np.quantile(prof, 0.70)
        left, right = np.r_[-np.inf, prof[:-1]], np.r_[prof[1:], -np.inf]
        pk = (prof >= left) & (prof >= right) & (prof >= thr) & (prof > 0)
        out[k] = (0.5 * (edges[:-1] + edges[1:]))[pk]
    return out


def compute_grid_touch_counts(m15_h, m15_l, k15, levels, tol, k_window: int = P3_WIN_M15, chunk: int = 20000) -> np.ndarray:
    out = np.zeros(levels.shape[0], dtype=np.int32)
    offs = np.arange(k_window)
    for s in range(0, levels.shape[0], chunk):
        kk = k15[s:s + chunk]
        G = levels[s:s + chunk][:, None]
        tt = tol[s:s + chunk][:, None]
        J = kk[:, None] - offs[None, :]
        valid = J >= 0
        Jc = np.where(valid, J, 0)
        hit = ((np.abs(m15_h[Jc] - G) <= tt) | (np.abs(m15_l[Jc] - G) <= tt)) & valid
        out[s:s + chunk] = hit.sum(axis=1)
    return out


# =============================================================================
# 4. PLANE CANDIDATES
# =============================================================================
def _empty_cands(names: List[str]) -> dict:
    z = np.empty(0)
    return {"bar": np.empty(0, np.int64), "d": np.empty(0, np.int8), "zone": np.empty(0, np.int64),
            "lo": z, "hi": z, "sl": z, "sl_alt": z, "a5": z, "sp_ratio": z, "f": {k: z for k in names}}


def _finalize_cands(store, idx, d, zone, lo, hi, sl, sl_alt, f) -> dict:
    a5 = np.where(d > 0, store["a5_long"][idx], store["a5_short"][idx])
    ok = np.isfinite(sl) & np.isfinite(a5)
    for v in f.values():
        ok &= np.isfinite(v)
    sel = np.flatnonzero(ok)[np.argsort(idx[ok], kind="stable")]
    return {"bar": idx[sel].astype(np.int64), "d": d[sel].astype(np.int8), "zone": zone[sel].astype(np.int64),
            "lo": lo[sel], "hi": hi[sel], "sl": sl[sel], "sl_alt": sl_alt[sel], "a5": a5[sel],
            "sp_ratio": store["sp_ratio"][idx[sel]], "f": {k: v[sel] for k, v in f.items()}}


def build_p1_candidates(store: dict) -> Tuple[dict, dict]:
    """P1 Continuation: trend efficiency + fresh impulse leg + shallow pullback + M1 micro-structure break."""
    h, l, c, r15, sess = store["h"], store["l"], store["c"], store["r15"], store["sess"]
    n = store["n"]
    tt = np.arange(n, dtype=np.int64)
    er, erd = store["er15"], store["erd15"]
    ihL = _roll_arg(h, P1_LEG_W, np.argmax)
    ilL = _roll_arg(l, P1_LEG_W, np.argmin)
    ihB = _roll_arg(h, P1_BASE_W, np.argmax)
    ilB = _roll_arg(l, P1_BASE_W, np.argmin)
    okw = (ihL >= 0) & (ilL >= 0) & (ihB >= 0) & (ilB >= 0)
    HH, LL = h[np.maximum(ihL, 0)], l[np.maximum(ilL, 0)]
    LLb, HHb = l[np.maximum(ilB, 0)], h[np.maximum(ihB, 0)]
    pbl = _min_since(l, ihL + 1, P1_PB_W)
    pbh = _max_since(h, ilL + 1, P1_PB_W)
    m3h, m3l = _lag(_roll_max(h, 3), 1), _lag(_roll_min(l, 3), 1)
    rr = r15
    base = okw & sess & np.isfinite(rr) & (rr > 0) & np.isfinite(er) & (er >= P1_ER_MIN)
    ageH, ageL = tt - ihL, tt - ilL
    legL, depL = HH - LLb, HH - pbl
    legS, depS = HHb - LL, pbh - LL
    longc = (base & (erd > 0) & (ihL > ilB) & (ageH >= P1_HI_AGE_MIN) & (ageH <= P1_PB_W)
             & (legL >= P1_IMPULSE_MIN * rr) & (depL >= P1_DEPTH_MIN * rr) & (depL <= P1_DEPTH_MAX * rr)
             & (depL <= P1_RETRACE_MAX * legL) & (c > m3h) & (c < HH - 0.05 * rr))
    shortc = (base & (erd < 0) & (ilL > ihB) & (ageL >= P1_HI_AGE_MIN) & (ageL <= P1_PB_W)
              & (legS >= P1_IMPULSE_MIN * rr) & (depS >= P1_DEPTH_MIN * rr) & (depS <= P1_DEPTH_MAX * rr)
              & (depS <= P1_RETRACE_MAX * legS) & (c < m3l) & (c > LL + 0.05 * rr))
    il, ish = np.flatnonzero(longc), np.flatnonzero(shortc)
    funnel = {"trend_session_bars": int(base.sum()), "long_cand": int(il.size), "short_cand": int(ish.size)}
    names = [f for f, _, _ in P_FEATS[1]]
    idx = np.r_[il, ish].astype(np.int64)
    if idx.size == 0:
        return _empty_cands(names), funnel
    d = np.r_[np.ones(il.size, np.int8), -np.ones(ish.size, np.int8)]
    dl = d > 0
    r = rr[idx]
    leg = np.where(dl, legL[idx], legS[idx])
    dep = np.where(dl, depL[idx], depS[idx])
    ext = np.where(dl, HH[idx], LL[idx])
    m3 = np.where(dl, m3h[idx], m3l[idx])
    pb = np.where(dl, pbl[idx], pbh[idx])
    f = {"er": er[idx], "impulse": leg / r, "retr": -np.abs(dep / (leg + EPS) - 0.30),
         "clv": d * store["clv"][idx], "rho": store["rho_vol"][idx],
         "mom": d * np.nan_to_num(store["h1_mom6"][idx], nan=0.0), "trig": d * (c[idx] - m3) / r}
    sl = np.where(dl, pb - P1_SL_BUF * r, pb + P1_SL_BUF * r)
    legid = np.where(dl, ihL[idx], ilL[idx]).astype(np.int64)
    zone = legid * 2 + dl.astype(np.int64)
    return _finalize_cands(store, idx, d, zone, ext, ext, sl, sl.copy(), f), funnel


def build_p2_candidates(store: dict) -> Tuple[dict, dict]:
    """P2 Pullback Retest: H1 BOS + FVG retest (Z11.2 logic)."""
    h1 = store["h1"]
    H, L = h1["h"], h1["l"]
    Rp = _lag(h1["ratr"], 1)
    bos = h1["bos"].astype(np.float64)
    bos_p = _lag(bos, 1)
    H2, L2, Hp, Lp = _lag(H, 2), _lag(L, 2), _lag(H, 1), _lag(L, 1)
    gap_up, gap_dn = L - H2, L2 - H
    fin = np.isfinite(Rp)
    up_ev = fin & ((bos == 1) | (bos_p == 1)) & (gap_up >= P2_FVG_K * Rp)
    dn_ev = fin & ((bos == -1) | (bos_p == -1)) & (gap_dn >= P2_FVG_K * Rp)
    i1h, l, h, c, r15, sess = store["i1h"], store["l"], store["h"], store["c"], store["r15"], store["sess"]
    R_i, R_d, R_z, R_lo, R_hi, R_p, R_s = [], [], [], [], [], [], []
    for k in np.flatnonzero(up_ev | dn_ev):
        if up_ev[k] and not dn_ev[k]:
            d = 1
        elif dn_ev[k] and not up_ev[k]:
            d = -1
        else:
            d = int(np.sign(bos[k]))
            if d == 0:
                continue
        if d == 1:
            lo, hi, prot, stg = H2[k], L[k], min(Lp[k], H2[k]), gap_up[k] / Rp[k]
        else:
            lo, hi, prot, stg = H[k], L2[k], max(Hp[k], L2[k]), gap_dn[k] / Rp[k]
        a = int(np.searchsorted(i1h, k, "left"))
        b = int(np.searchsorted(i1h, k + P2_LIFE_H1, "left"))
        if b <= a:
            continue
        cs, rs = c[a:b], r15[a:b]
        if d == 1:
            broken, touch = cs < lo - 0.30 * rs, (l[a:b] <= hi) & (cs >= lo)
        else:
            broken, touch = cs > hi + 0.30 * rs, (h[a:b] >= lo) & (cs <= hi)
        bi = np.flatnonzero(broken)
        cut = int(bi[0]) if bi.size else (b - a)
        sel = np.flatnonzero(touch[:cut] & sess[a:a + cut])
        if sel.size == 0:
            continue
        idx = a + sel
        R_i.append(idx); R_d.append(np.full(idx.size, d, np.int8)); R_z.append(np.full(idx.size, k, np.int64))
        R_lo.append(np.full(idx.size, lo)); R_hi.append(np.full(idx.size, hi))
        R_p.append(np.full(idx.size, prot)); R_s.append(np.full(idx.size, stg))
    funnel = {"h1_bos": int((h1["bos"] != 0).sum()), "fvg": int((up_ev | dn_ev).sum())}
    names = [f for f, _, _ in P_FEATS[2]]
    if not R_i:
        funnel["m1_in_zone"] = 0
        return _empty_cands(names), funnel
    idx = np.concatenate(R_i); d = np.concatenate(R_d); zone = np.concatenate(R_z)
    lo = np.concatenate(R_lo); hi = np.concatenate(R_hi); prot = np.concatenate(R_p); stg = np.concatenate(R_s)
    funnel["m1_in_zone"] = int(idx.size)
    f = {"clv": d * store["clv"][idx],
         "kap": np.where(d > 0, store["kap_long"][idx], store["kap_short"][idx]),
         "rho": store["rho_vol"][idx], "strength": stg,
         "gmid": -np.abs(np.log(np.maximum(store["gamma_vol"][idx], EPS)))}
    sl = np.where(d > 0, prot - 0.25 * r15[idx], prot + 0.25 * r15[idx])
    sl_alt = np.where(d > 0, lo - 0.30 * r15[idx], hi + 0.30 * r15[idx])
    return _finalize_cands(store, idx, d, zone, lo, hi, sl, sl_alt, f), funnel


def build_p3_candidates(store: dict) -> Tuple[dict, dict]:
    """P3 Magnetic Liquidity Shelf: grid sweep-reclaim + M15 wick cluster + H4 VP shelf."""
    l, h, c, r15, rH4 = store["l"], store["h"], store["c"], store["r15"], store["rH4"]
    i15, i4 = store["i15"], store["i4"]
    valid = store["sess"] & np.isfinite(r15) & np.isfinite(rH4) & (i4 >= 0) & (i15 >= 0)
    Gl = np.ceil(l / GRID_STEP) * GRID_STEP
    cl = valid & (l < Gl - P3_SWEEP_MIN_K * r15) & (c > Gl) & ((c - Gl) <= P3_NEAR_K * r15) & ((Gl - l) <= P3_SWEEP_MAX_K * r15)
    Gs = np.floor(h / GRID_STEP) * GRID_STEP
    cs = valid & (h > Gs + P3_SWEEP_MIN_K * r15) & (c < Gs) & ((Gs - c) <= P3_NEAR_K * r15) & ((h - Gs) <= P3_SWEEP_MAX_K * r15)
    il, ish = np.flatnonzero(cl), np.flatnonzero(cs)
    idx = np.r_[il, ish].astype(np.int64)
    d = np.r_[np.ones(il.size, np.int8), -np.ones(ish.size, np.int8)]
    G = np.r_[Gl[il], Gs[ish]]
    funnel = {"m1_sweep_reclaim_near": int(idx.size)}
    names = [f for f, _, _ in P_FEATS[3]]
    if idx.size == 0:
        funnel.update({"clus_touch5": 0, "vp_conf": 0})
        return _empty_cands(names), funnel
    m15 = store["m15"]
    touches = compute_grid_touch_counts(m15["h"], m15["l"], i15[idx], G, P3_TOUCH_TOL_K * r15[idx])
    m = touches >= P3_TOUCH_MIN
    funnel["clus_touch5"] = int(m.sum())
    idx, d, G, touches = idx[m], d[m], G[m], touches[m]
    k4 = i4[idx]
    vpd = np.full(idx.size, np.inf)
    if idx.size:
        order = np.argsort(k4, kind="stable")
        uk, st = np.unique(k4[order], return_index=True)
        en = np.r_[st[1:], order.size]
        shelves = store["h4_shelves"]
        for u, s0, s1 in zip(uk, st, en):
            sh = shelves[int(u)]
            if sh.size:
                rows = order[s0:s1]
                vpd[rows] = np.min(np.abs(sh[None, :] - G[rows, None]), axis=1)
    vpd = vpd / (rH4[idx] + EPS)
    m = vpd <= P3_VP_K
    funnel["vp_conf"] = int(m.sum())
    idx, d, G, touches, vpd, k4 = idx[m], d[m], G[m], touches[m], vpd[m], k4[m]
    if idx.size == 0:
        return _empty_cands(names), funnel
    depth = np.where(d > 0, (G - l[idx]) / r15[idx], (h[idx] - G) / r15[idx])
    major = (np.abs(G / GRID_MAJOR - np.round(G / GRID_MAJOR)) < 1e-6).astype(np.float64)
    f = {"touch": touches.astype(np.float64), "vpd": vpd, "rho": store["rho_vol"][idx],
         "clv": d * store["clv"][idx], "major": major, "depthq": -np.abs(depth - 0.25)}
    sl = np.where(d > 0, l[idx] - 0.20 * r15[idx], h[idx] + 0.20 * r15[idx])
    zone = (k4.astype(np.int64) * 2 + (d > 0).astype(np.int64)) * 10_000_000 + np.round(G * 10).astype(np.int64)
    return _finalize_cands(store, idx, d, zone, G.copy(), G.copy(), sl, sl.copy(), f), funnel


# =============================================================================
# 5. FEATURE STORE
# =============================================================================
def precompute_z11_causal_feature_store(m1_data: Dict) -> dict:
    ts = _to_epoch_seconds(m1_data["timestamp"])
    o = np.asarray(m1_data["open"], dtype=np.float64)
    h = np.asarray(m1_data["high"], dtype=np.float64)
    l = np.asarray(m1_data["low"], dtype=np.float64)
    c = np.asarray(m1_data["close"], dtype=np.float64)
    v = np.nan_to_num(np.asarray(m1_data["volume"], dtype=np.float64), nan=0.0)
    sp = np.asarray(m1_data["spread"], dtype=np.float64)
    okp = np.isfinite(sp) & (sp >= 0)
    sp = np.where(okp, sp, float(np.median(sp[okp])) if okp.any() else 0.26)
    if np.any(np.diff(ts) < 0):
        od = np.argsort(ts, kind="stable")
        ts, o, h, l, c, v, sp = ts[od], o[od], h[od], l[od], c[od], v[od], sp[od]
    h = np.maximum(h, np.maximum(o, c))
    l = np.minimum(l, np.minimum(o, c))
    n = c.size

    hour = ((ts // 3600) % 24).astype(np.int16)
    sess = (hour >= SESSION_START_UTC) & (hour < SESSION_END_UTC)
    med, mad = causal_rolling_median_mad(compute_true_range(h, l, c), RATR_WIN_M1)
    ratr_m1 = med + MAD_K * mad

    m15 = build_causal_htf_bars(ts, o, h, l, c, v, SEC_M15); enrich_htf_structural_fields(m15, RATR_WIN_HTF)
    h1 = build_causal_htf_bars(ts, o, h, l, c, v, SEC_H1); enrich_htf_structural_fields(h1, RATR_WIN_HTF)
    h4 = build_causal_htf_bars(ts, o, h, l, c, v, SEC_H4); enrich_htf_structural_fields(h4, RATR_WIN_HTF)
    d1 = build_causal_htf_bars(ts, o, h, l, c, v, SEC_D1); enrich_htf_structural_fields(d1, 20)
    i15, i1h, i4, iD = m15["prev_idx"], h1["prev_idx"], h4["prev_idx"], d1["prev_idx"]
    r15 = _map_prev(m15["ratr"], i15)
    rH1 = _map_prev(h1["ratr"], i1h)
    er_k, erd_k = _efficiency_ratio(m15["c"], P1_ER_N)

    rng_ = h - l
    clv = np.where(rng_ > EPS, ((c - l) - (h - c)) / (rng_ + EPS), 0.0)
    vmed, _ = causal_rolling_median_mad(v, VOL_MED_WIN)
    vmed_prev = _lag(vmed, 1)
    hi15, lo15 = _roll_max(h, 15), _roll_min(l, 15)
    den15 = hi15 - lo15 + EPS
    c5 = _lag(c, 5)

    store = {
        "n": n, "n_pre": int(n * PRE_FRAC), "ts": ts, "o": o, "h": h, "l": l, "c": c, "v": v, "sp": sp,
        "hour": hour, "sess": sess, "ratr_m1": ratr_m1, "r15": r15, "rH1": rH1,
        "rH4": _map_prev(h4["ratr"], i4), "rD1": _map_prev(d1["ratr"], iD),
        "m15": m15, "h1": h1, "h4": h4, "d1": d1, "i15": i15, "i1h": i1h, "i4": i4,
        "m15_fh": _map_prev(m15["last_fh"], i15), "m15_fl": _map_prev(m15["last_fl"], i15),
        "h1_fh": _map_prev(h1["last_fh"], i1h), "h1_fl": _map_prev(h1["last_fl"], i1h),
        "h1_bias": np.nan_to_num(_map_prev(h1["bias"], i1h), nan=0.0),
        "h1_mom6": _map_prev(h1["mom6"], i1h),
        "er15": _map_prev(er_k, i15), "erd15": np.nan_to_num(_map_prev(erd_k, i15), nan=0.0),
        "clv": clv, "rho_vol": np.where(vmed_prev > 0, v / (vmed_prev + EPS), np.nan),
        "kap_long": (c - lo15) / den15, "kap_short": (hi15 - c) / den15,
        "gamma_vol": 2.0 * r15 / (rH1 + EPS),
        "a5_long": np.maximum(-(c - c5) / (r15 + EPS), 0.0),
        "a5_short": np.maximum((c - c5) / (r15 + EPS), 0.0),
        "sp_ratio": sp / (ratr_m1 + EPS),
    }
    store["h4_shelves"] = compute_h4_vp_shelves(h4, H4_VP_WIN, H4_VP_BINS)
    store["cands"], store["funnel"] = {}, {}
    for p, fn in ((1, build_p1_candidates), (2, build_p2_candidates), (3, build_p3_candidates)):
        cd, fu = fn(store)
        store["cands"][p], store["funnel"][p] = cd, fu
    store["sim_cache"] = {}
    return store


# =============================================================================
# 6. IN-PLANE SCORING / RISK / WALLS / DEDUPE  (no cross-plane interaction)
# =============================================================================
def score_plane_candidates(cd: dict, cal: Z11Calibration, p: int) -> np.ndarray:
    n = cd["bar"].size
    num, den = np.zeros(n), 0.0
    for f, sgn, wt in P_FEATS[p]:
        ref = cal.ecdf.get((p, f), np.empty(0))
        rk = np.full(n, 0.5) if ref.size == 0 else np.searchsorted(ref, cd["f"][f], side="right") / ref.size
        if sgn < 0:
            rk = 1.0 - rk
        num += wt * rk
        den += wt
    return num / max(den, EPS)


def gate_plane_candidates(cd: dict, cal: Z11Calibration, p: int) -> np.ndarray:
    g = (cd["sp_ratio"] <= cal.sp_ratio_max) & (cd["f"]["clv"] >= cal.clv_min[p])
    if p == 2:
        g &= cd["f"]["kap"] >= cal.p2_kap_min
    elif p == 3:
        g &= cd["f"]["rho"] >= cal.p3_rho_min
    return g


def _prepare_plane(store: dict, cal: Z11Calibration, p: int) -> None:
    cd = store["cands"][p]
    nc = cd["bar"].size
    if nc == 0:
        for k in ("_entry", "_sl", "_R0", "_clear", "_score"):
            cd[k] = np.empty(0)
        for k in ("_risk", "_wallok", "_ff", "_gate"):
            cd[k] = np.empty(0, dtype=bool)
        return
    t = cd["bar"]
    d = cd["d"].astype(np.float64)
    r = store["r15"][t]
    entry = store["c"][t] + np.where(d > 0, store["sp"][t], 0.0)
    rok = np.isfinite(r) & (r > 0)

    def _try(slv):
        R = d * (entry - slv)
        ok = rok & np.isfinite(R) & (R > 0)
        Rf = np.maximum(R, cal.r_min[p] * r)          # SL never tighter than r_min (outside structure)
        ok &= Rf <= cal.r_max[p] * r
        return ok, entry - d * Rf, Rf

    ok1, s1, R1 = _try(cd["sl"])
    ok2, s2, R2 = _try(cd["sl_alt"])
    risk = ok1 | ok2
    sl = np.where(ok1, s1, s2)
    R0 = np.where(ok1, R1, R2)
    R0s = np.where(risk & (R0 > 0), R0, np.nan)

    def _wall(k_long: str, k_short: str) -> np.ndarray:
        w = np.where(d > 0, store[k_long][t], store[k_short][t])
        wR = d * (w - entry) / R0s
        return np.where(np.isfinite(wR) & (wR > 0.25), wR, np.inf)

    wh1 = _wall("h1_fh", "h1_fl")
    wm15 = _wall("m15_fh", "m15_fl")
    clear = np.minimum(np.minimum(wh1, wm15), 6.0)
    wallok = (wh1 >= WALL_MIN_R) if PLANE_WALL[p] else np.ones(nc, dtype=bool)
    ff = (clear >= FF_CLEAR_R) & (store["h1_bias"][t] == d)
    cd.update({"_entry": entry, "_sl": sl, "_R0": R0, "_risk": risk, "_wallok": wallok, "_clear": clear, "_ff": ff})
    cd["_gate"] = gate_plane_candidates(cd, cal, p) & risk & wallok
    cd["_score"] = score_plane_candidates(cd, cal, p)


def _dedupe_first_per_zone(bars, zones, dirs, keep_mask, min_gap: int) -> np.ndarray:
    idx = np.flatnonzero(keep_mask)
    if idx.size == 0:
        return idx
    _, first = np.unique(zones[idx], return_index=True)
    sel = idx[first]
    sel = sel[np.argsort(bars[sel], kind="stable")]
    out, last = [], {1: -10 ** 12, -1: -10 ** 12}
    for j in sel:
        dd = int(dirs[j])
        if bars[j] - last[dd] >= min_gap:
            out.append(j)
            last[dd] = bars[j]
    return np.asarray(out, dtype=np.int64)


def _calibrate_theta(store: dict, cal: Z11Calibration, p: int, n_pre: int) -> None:
    """Frequency cap (manual-copilot constraint), not an edge claim."""
    cd = store["cands"][p]
    fu = store["funnel"][p]
    if cd["bar"].size == 0:
        cal.theta0[p] = 1.0
        fu.update({"signals_pre": 0, "signals_per_year": 0.0})
        return
    m = cd["bar"] < n_pre
    bars, zones, dirs, gm, sm = cd["bar"][m], cd["zone"][m], cd["d"][m], cd["_gate"][m], cd["_score"][m]
    target = cal.target_per_year[p] * cal.years_pre
    if _dedupe_first_per_zone(bars, zones, dirs, gm, MIN_GAP_BARS).size <= target:
        theta = 0.0
    else:
        lo_t, hi_t = 0.0, 1.0
        for _ in range(40):
            mid = 0.5 * (lo_t + hi_t)
            if _dedupe_first_per_zone(bars, zones, dirs, gm & (sm >= mid), MIN_GAP_BARS).size > target:
                lo_t = mid
            else:
                hi_t = mid
        theta = hi_t
    cal.theta0[p] = float(theta)
    nsig = _dedupe_first_per_zone(bars, zones, dirs, gm & (sm >= theta), MIN_GAP_BARS).size
    fu.update({"cands_pre": int(m.sum()), "risk_ok_pre": int(cd["_risk"][m].sum()),
               "wall_ok_pre": int((cd["_risk"] & cd["_wallok"])[m].sum()), "gate_pre": int(gm.sum()),
               "escore_pre": int((gm & (sm >= theta)).sum()), "signals_pre": int(nsig),
               "signals_per_year": nsig / cal.years_pre})


def build_signal_book(store: dict, cal: Z11Calibration) -> None:
    keys_f = ("entry", "sl", "R0", "score", "a5", "bias", "clear", "er")
    B = {k: [] for k in ("bar", "plane", "dir", "zone", "ff") + keys_f}
    for p in (1, 2, 3):
        cd = store["cands"][p]
        if cd["bar"].size == 0:
            continue
        keep = cd["_gate"] & (cd["_score"] >= cal.theta0[p])
        sel = _dedupe_first_per_zone(cd["bar"], cd["zone"], cd["d"], keep, MIN_GAP_BARS)
        if sel.size == 0:
            continue
        t = cd["bar"][sel]
        B["bar"].append(t); B["plane"].append(np.full(sel.size, p, np.int8)); B["dir"].append(cd["d"][sel])
        B["zone"].append(np.int64(p) * np.int64(10 ** 13) + cd["zone"][sel]); B["ff"].append(cd["_ff"][sel])
        B["entry"].append(cd["_entry"][sel]); B["sl"].append(cd["_sl"][sel]); B["R0"].append(cd["_R0"][sel])
        B["score"].append(cd["_score"][sel]); B["a5"].append(cd["a5"][sel])
        B["bias"].append(store["h1_bias"][t]); B["clear"].append(cd["_clear"][sel]); B["er"].append(store["er15"][t])
    if not B["bar"]:
        store["book"] = {"bar": np.empty(0, np.int64), "plane": np.empty(0, np.int8), "dir": np.empty(0, np.int8),
                         "zone": np.empty(0, np.int64), "ff": np.empty(0, bool), "rho_reg": np.empty(0),
                         **{k: np.empty(0) for k in keys_f}}
        store["sim_cache"] = {}
        return
    book = {k: np.concatenate(v) for k, v in B.items()}
    o = np.argsort(book["bar"], kind="stable")
    book = {k: v[o] for k, v in book.items()}
    ref = cal.er_ref
    er = book["er"]
    if ref.size:
        rho = np.searchsorted(ref, np.nan_to_num(er, nan=0.0), side="right") / ref.size
        book["rho_reg"] = np.where(np.isfinite(er), rho, 0.5)
    else:
        book["rho_reg"] = np.full(er.size, 0.5)
    store["book"] = book
    store["sim_cache"] = {}


# =============================================================================
# 7. UNIFIED EXIT ENGINE (Loop 1 <-> 4): fixed-price manual plan, worst-case M1
# =============================================================================
def _exit_plan(cal: Z11Calibration, p: int, mode: str, ff: bool):
    if mode == "RAW":
        return 3.0, (), None
    if mode == "TWO_STATE":
        if ff:   # free-flight: clear path & aligned H1 field -> no early lock
            return 4.0, ((2.25, 1.15),), 2.25
        return cal.tp_R[p], ((1.50, 0.20), (2.10, 1.05)), 2.10
    return cal.tp_R[p], ((cal.be_trig[p], cal.be_lock),), cal.trail_start[p]   # LATE


def simulate_signal(store: dict, cal: Z11Calibration, j: int, mode: str, stress: bool):
    S = store["book"]
    n, n_pre = store["n"], store["n_pre"]
    t, p, d = int(S["bar"][j]), int(S["plane"][j]), int(S["dir"][j])
    seg_end = n_pre if t < n_pre else n          # Pre trades never see OOS bars
    o, h, l, c, sp = store["o"], store["h"], store["l"], store["c"], store["sp"]
    mult = 1.5 if stress else 1.0
    te = t + 1 if stress else t                  # +60s execution
    if te >= seg_end - 1:
        return None
    e_plan, sl0, Rp = float(S["entry"][j]), float(S["sl"][j]), float(S["R0"][j])
    r15t = float(store["r15"][t])
    if not (Rp > 0 and r15t > 0):
        return None
    if stress:
        fill = float(c[te]) + (float(sp[te]) * mult if d > 0 else 0.0)
        if d * (fill - e_plan) > STRESS_CHASE_R * Rp:      # manual rule: never chase
            return None
        R0 = d * (fill - sl0)
        if R0 < STRESS_MIN_R_FRAC * Rp:                    # filled too close to / through the stop
            return None
    else:
        fill, R0 = e_plan, Rp
    tpR, locks, trail = _exit_plan(cal, p, mode, bool(S["ff"][j]))
    tp_px = e_plan + d * tpR * Rp                          # price levels fixed at signal time
    a, b = te + 1, min(seg_end, te + 1 + cal.max_hold[p])
    if a >= b:
        return None
    hh, ll, oo, cc, ss = h[a:b], l[a:b], o[a:b], c[a:b], sp[a:b] * mult
    L = b - a
    fav = (hh - fill) / R0 if d > 0 else (fill - (ll + ss)) / R0
    mfe_prev = np.zeros(L)
    if L > 1:
        mfe_prev[1:] = np.maximum(np.maximum.accumulate(fav)[:-1], 0.0)
    sl_path = np.full(L, sl0)
    for trig, lk in locks:
        lv = fill + d * lk * R0
        hit = mfe_prev >= trig
        sl_path = np.where(hit, np.maximum(sl_path, lv) if d > 0 else np.minimum(sl_path, lv), sl_path)
    if trail is not None:                                   # HTF [2,2] fractal trail
        if p == 2:
            fr = (store["h1_fl"] if d > 0 else store["h1_fh"])[a - 1:b - 1]
        else:
            fr = (store["m15_fl"] if d > 0 else store["m15_fh"])[a - 1:b - 1]
        cand = fr - d * 0.10 * r15t
        act = (mfe_prev >= trail) & np.isfinite(cand)
        if d > 0:
            ok = act & (cand < c[a - 1:b - 1] - 0.05 * r15t)
            sl_path = np.where(ok, np.maximum(sl_path, cand), sl_path)
        else:
            ok = act & (cand > c[a - 1:b - 1] + sp[a - 1:b - 1] * mult + 0.05 * r15t)
            sl_path = np.where(ok, np.minimum(sl_path, cand), sl_path)
    sl_path = np.maximum.accumulate(sl_path) if d > 0 else np.minimum.accumulate(sl_path)
    if d > 0:
        slh, tph = ll <= sl_path, hh >= tp_px
    else:
        slh, tph = (hh + ss) >= sl_path, (ll + ss) <= tp_px
    i_sl = int(np.argmax(slh)) if slh.any() else L
    i_tp = int(np.argmax(tph)) if tph.any() else L
    if i_sl < L and i_sl <= i_tp:                           # worst-case: SL before TP in the same bar
        k = i_sl
        px = min(oo[k], sl_path[k]) if d > 0 else max(oo[k] + ss[k], sl_path[k])
        reason = 1 if d * (sl_path[k] - fill) >= 0 else 0
    elif i_tp < L:
        k, px, reason = i_tp, tp_px, 2
    else:
        k = L - 1
        px, reason = (cc[k] if d > 0 else cc[k] + ss[k]), 3
    R = d * (float(px) - fill) / R0
    pr = np.flatnonzero(d * (sl_path[:k + 1] - fill) >= 0)
    protect = a + int(pr[0]) if pr.size else BIG
    return te, a + k, protect, float(R), reason


def _sim_mode(store: dict, cal: Z11Calibration, mode: str, stress: bool) -> dict:
    key = (mode, bool(stress))
    cache = store["sim_cache"]
    if key in cache:
        return cache[key]
    ns = store["book"]["bar"].size
    out = {"valid": np.zeros(ns, bool), "entry": np.full(ns, -1, np.int64), "exit": np.full(ns, BIG, np.int64),
           "protect": np.full(ns, BIG, np.int64), "R": np.zeros(ns), "reason": np.full(ns, -1, np.int8)}
    for j in range(ns):
        r = simulate_signal(store, cal, j, mode, stress)
        if r is None:
            continue
        out["valid"][j] = True
        out["entry"][j], out["exit"][j], out["protect"][j], out["R"][j], out["reason"][j] = r
    cache[key] = out
    return out


def get_sim(store: dict, cal: Z11Calibration, exit_map: Dict[int, str], stress: bool) -> dict:
    S = store["book"]
    parts = {p: _sim_mode(store, cal, exit_map[p], stress) for p in (1, 2, 3)}
    out = {k: v.copy() for k, v in parts[1].items()}
    for p in (2, 3):
        m = S["plane"] == p
        for k in out:
            out[k][m] = parts[p][k][m]
    return out


# =============================================================================
# 8. UNLOCK-FREE PARALLEL ENGINE (every valid signal is traded; coupling = soft weights only)
# =============================================================================
def _regime_affinity(p: int, rho: float) -> float:
    if p == 1:
        a = 0.6 + 0.8 * rho                 # continuation likes efficient trend
    elif p == 2:
        a = 1.4 - 1.6 * abs(rho - 0.55)     # pullback retest likes moderate trend
    else:
        a = 1.4 - 0.8 * rho                 # liquidity shelf likes rotation
    return float(np.clip(a, 0.6, 1.4))


def run_z11_parallel_engine(store: dict, cal: Z11Calibration, flags: Z11Flags, seg_lo: int, seg_hi: int) -> List[dict]:
    S = store["book"]
    if S["bar"].size == 0:
        return []
    em = flags.exit_map or {1: "RAW", 2: "RAW", 3: "RAW"}
    sim = get_sim(store, cal, em, flags.stress_mode)
    act = np.isin(S["plane"], np.asarray(flags.active_planes, dtype=np.int8))
    cand = np.flatnonzero(act & sim["valid"] & (S["bar"] >= max(seg_lo, START_BAR)) & (S["bar"] < seg_hi))
    if cand.size == 0:
        return []
    l2, l3, tn = flags.l2, flags.l3, flags.tensor
    bars_c, planes_c, dirs_c = S["bar"][cand], S["plane"][cand], S["dir"][cand]
    shadow = cand[np.argsort(sim["exit"][cand], kind="stable")] if l3.beta > 0 else np.empty(0, np.int64)
    s_shock = {(p, d): 0.0 for p in (1, 2, 3) for d in (1, -1)}
    r15 = store["r15"]
    open_: List[dict] = []
    trades: List[dict] = []
    sptr = 0
    for ii in range(cand.size):
        j = int(cand[ii])
        t, p, d = int(bars_c[ii]), int(planes_c[ii]), int(dirs_c[ii])
        key = (p, d)
        while sptr < shadow.size and sim["exit"][shadow[sptr]] <= t:      # coherent shadow ledger (in-plane)
            k = int(shadow[sptr])
            kk = (int(S["plane"][k]), int(S["dir"][k]))
            z = (sim["R"][k] - cal.mu_anchor[kk]) / (cal.sigma_r[kk] + EPS)
            s_shock[kk] = min(S_MAX, max(0.0, LAM_SHOCK * s_shock[kk] - z - K_REF))
            sptr += 1
        if open_:
            open_ = [q for q in open_ if q["exit"] > t]
        w = 1.0
        # Loop 3 (soft)
        if l3.beta > 0:
            de = max(0.0, s_shock[key] - cal.theta_dead[key])
            w *= max(0.40, math.exp(-l3.beta * de))
        if l3.brake > 0:
            w *= max(0.50, math.exp(-l3.brake * max(0.0, float(S["a5"][j]) - cal.a_ref[p])))
        # Loop 2 (soft)
        if l2.lam_w > 0:
            w *= 1.0 + l2.lam_w * (cal.w_plane[p] - 1.0)
        if l2.lam_xi > 0:
            rr = r15[t]
            if np.isfinite(rr) and rr > 0:
                xi = rr / cal.q50_ratr_m15
                w *= float(np.clip(math.sqrt(1.0 / max(xi, EPS)), 0.70, 1.30)) ** l2.lam_xi
        # Cross-plane soft tensor
        if tn.regime > 0:
            w *= 1.0 + tn.regime * (_regime_affinity(p, float(S["rho_reg"][j])) - 1.0)
        if tn.conf > 0:
            lo = int(np.searchsorted(bars_c, t - CONF_WIN, "left"))
            hi = int(np.searchsorted(bars_c, t, "left"))
            if hi > lo:
                pp, dd = planes_c[lo:hi], dirs_c[lo:hi]
                kern = np.exp(-(t - bars_c[lo:hi]).astype(np.float64) / CONF_TAU) * (pp != p)
                same, opp = float(kern[dd == d].sum()), float(kern[dd == -d].sum())
                w *= float(np.clip(1.0 + tn.conf * (min(same, 1.0) - 0.5 * min(opp, 1.0)), 0.60, 1.40))
        if tn.bias > 0:
            b = S["bias"][j]
            w *= 1.0 + tn.bias * (1.0 if b == d else (-1.0 if b == -d else 0.0))
        if tn.crowd > 0:                                                  # soft global risk conservation
            E = sum(q["w"] for q in open_ if q["protect"] > t)
            w *= 1.0 / (1.0 + tn.crowd * max(0.0, E - 1.0))
        w = float(np.clip(w, W_LO, W_HI))
        R = float(sim["R"][j])
        q = {"exit": int(sim["exit"][j]), "protect": int(sim["protect"][j]), "w": w}
        open_.append(q)
        ff = bool(S["ff"][j])
        trades.append({"plane": p, "dir": d, "signal_bar": t, "entry_bar": int(sim["entry"][j]),
                       "exit_bar": int(sim["exit"][j]), "R": R, "w": w, "pnl_u": w * R,
                       "ff_state": ff, "ff_active": ff and em[p] == "TWO_STATE",
                       "reason": REASONS[int(sim["reason"][j])]})
    trades.sort(key=lambda x: x["exit_bar"])
    return trades


# =============================================================================
# 9. METRICS
# =============================================================================
def _metrics_from_pnl(pnl, seed: int = 42) -> dict:
    pnl = np.asarray(pnl, dtype=np.float64)
    if pnl.size == 0:
        return {"N": 0, "WR": 0.0, "Exp": 0.0, "Net": 0.0, "MC99": 0.0, "RoMC": 0.0}
    n_tr = pnl.size
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_tr, size=(2000, n_tr))
    paths = np.cumsum(pnl[idx], axis=1)
    peaks = np.maximum.accumulate(np.maximum(0.0, paths), axis=1)
    mc99 = float(np.quantile(np.max(peaks - paths, axis=1), 0.99))
    net = float(pnl.sum())
    return {"N": int(n_tr), "WR": 100.0 * float(np.mean(pnl > 0)), "Exp": float(pnl.mean()),
            "Net": net, "MC99": mc99, "RoMC": net / (mc99 + EPS)}


def compute_portfolio_metrics(trades: List[dict], norm: float = 1.0, seed: int = 42) -> dict:
    return _metrics_from_pnl([tr["pnl_u"] * norm for tr in trades], seed)


def _split_metrics(pnl, entry_bars, mid: int) -> dict:
    pnl = np.asarray(pnl, dtype=np.float64)
    eb = np.asarray(entry_bars)
    return {"full": _metrics_from_pnl(pnl), "h1": _metrics_from_pnl(pnl[eb < mid]),
            "h2": _metrics_from_pnl(pnl[eb >= mid])}


def _robust_better(m: dict, b: dict, margin: float) -> bool:
    return (m["full"]["N"] > 0 and m["full"]["RoMC"] >= b["full"]["RoMC"] + margin
            and m["h1"]["RoMC"] > b["h1"]["RoMC"] and m["h2"]["RoMC"] > b["h2"]["RoMC"])


# =============================================================================
# 10. PRE-OOS CALIBRATION + ROBUST KEEP/DROP
# =============================================================================
def _pre_eval(store, cal, flags, n_pre) -> dict:
    tr = run_z11_parallel_engine(store, cal, flags, START_BAR, n_pre)
    mid = (START_BAR + n_pre) // 2
    return _split_metrics([x["pnl_u"] for x in tr], [x["entry_bar"] for x in tr], mid)


def _greedy(store, cal, base, m_base, attr, grid, n_pre):
    best = None
    for prm in grid:
        f = replace(base, **{attr: prm})
        m = _pre_eval(store, cal, f, n_pre)
        if _robust_better(m, m_base, KEEP_MARGIN) and (best is None or m["full"]["RoMC"] > best[1]["full"]["RoMC"]):
            best = (f, m)
    if best is not None:
        return best[0], best[1], "KEEP"
    return base, m_base, "DROP"


def calibrate_z11_pre_oos(store: dict, n_pre: int, seed: int = 42) -> Z11Calibration:
    cal = Z11Calibration()
    store["n_pre"] = n_pre
    ts = store["ts"]
    cal.years_pre = max((ts[n_pre - 1] - ts[0]) / (365.25 * 86400.0), 1e-3)
    cal.q50_ratr_m15 = _q(store["r15"][:n_pre], 0.50, 1.0)
    cal.sp_ratio_max = _q(store["sp_ratio"][:n_pre], 0.95, 0.186)
    erv = store["er15"][:n_pre][store["sess"][:n_pre]]
    erv = np.sort(erv[np.isfinite(erv)])
    if erv.size > 20000:
        erv = erv[np.linspace(0, erv.size - 1, 20000).astype(np.int64)]
    cal.er_ref = erv

    for p in (1, 2, 3):
        cd = store["cands"][p]
        m = cd["bar"] < n_pre
        for f, _, _ in P_FEATS[p]:
            ref = np.sort(cd["f"][f][m])
            ref = ref[np.isfinite(ref)]
            if ref.size > 20000:
                ref = ref[np.linspace(0, ref.size - 1, 20000).astype(np.int64)]
            cal.ecdf[(p, f)] = ref
    c2, c3 = store["cands"][2], store["cands"][3]
    cal.p2_kap_min = _q(c2["f"]["kap"][c2["bar"] < n_pre], 0.20, 0.0)
    cal.p3_rho_min = _q(c3["f"]["rho"][c3["bar"] < n_pre], 0.35, 0.0)
    for p in (1, 2, 3):
        _prepare_plane(store, cal, p)
        _calibrate_theta(store, cal, p, n_pre)
    build_signal_book(store, cal)
    S = store["book"]
    pre_sig = (S["bar"] < n_pre) & (S["bar"] >= START_BAR)
    mid = (START_BAR + n_pre) // 2

    # (1 <-> 4) exit mode per plane: switch from default only if robustly better on both Pre halves
    table = {}
    for p in (1, 2, 3):
        res = {}
        for mode in EXIT_MODES:
            sim = _sim_mode(store, cal, mode, False)
            idx = np.flatnonzero(pre_sig & (S["plane"] == p) & sim["valid"])
            idx = idx[np.argsort(sim["exit"][idx], kind="stable")]
            res[mode] = _split_metrics(sim["R"][idx], sim["entry"][idx], mid)
        dflt, best = DEFAULT_EXIT[p], None
        for mode, r in res.items():
            if mode != dflt and _robust_better(r, res[dflt], EXIT_SWITCH_MARGIN):
                if best is None or r["full"]["RoMC"] > res[best]["full"]["RoMC"]:
                    best = mode
        cal.exit_map[p] = best if best else dflt
        table[p] = res
    cal.diag["exit_table"] = table

    # Loop-3 anchors + deadbands from the SAME exit engine (coherent)
    sim = get_sim(store, cal, cal.exit_map, False)
    mpre = pre_sig & sim["valid"] & (sim["exit"] < n_pre)
    for p in (1, 2, 3):
        Rp = sim["R"][mpre & (S["plane"] == p)]
        for d in (1, -1):
            Rpd = sim["R"][mpre & (S["plane"] == p) & (S["dir"] == d)]
            src = Rpd if Rpd.size >= 8 else Rp
            cal.mu_anchor[(p, d)] = float(np.mean(src)) if src.size >= 8 else 0.0
            cal.sigma_r[(p, d)] = max(float(np.std(src)), 0.5) if src.size >= 8 else 1.0
    rng = np.random.default_rng(seed)
    for p in (1, 2, 3):
        for d in (1, -1):
            key = (p, d)
            Rpd = sim["R"][mpre & (S["plane"] == p) & (S["dir"] == d)]
            if Rpd.size < 4:
                cal.theta_dead[key] = 1.5
                continue
            z = (Rpd - cal.mu_anchor[key]) / (cal.sigma_r[key] + EPS)
            z = z - z.mean()
            Lb, B = max(z.size, 60), 300
            samp = rng.choice(z, size=(B, Lb), replace=True)
            s = np.zeros(B)
            acc = np.empty((Lb, B))
            for jj in range(Lb):
                s = np.clip(LAM_SHOCK * s - samp[:, jj] - K_REF, 0.0, S_MAX)
                acc[jj] = s
            cal.theta_dead[key] = float(np.clip(np.quantile(acc, DEAD_Q), DEAD_LO, DEAD_HI))

    # L2 Inverse-Tail Risk Parity: w_p = clip(invDD_norm * clip(0.5 + 0.25 t_p, 0.25, 1.5), 0.25, 1.5)
    inv, g, pstat = {}, {}, {}
    for p in (1, 2, 3):
        idx = np.flatnonzero(mpre & (S["plane"] == p))
        R = sim["R"][idx[np.argsort(sim["exit"][idx], kind="stable")]]
        if R.size < 10:
            inv[p], g[p] = None, 0.5
            pstat[p] = (int(R.size), float("nan"), float("nan"), float("nan"))
            continue
        ex, sd = float(R.mean()), float(R.std()) + EPS
        tstat = ex / (sd / math.sqrt(R.size))
        g[p] = float(np.clip(0.5 + 0.25 * tstat, 0.25, 1.5))
        samp = rng.choice(R, size=(500, 50), replace=True)
        paths = np.cumsum(samp, axis=1)
        dd = float(np.quantile(np.max(np.maximum.accumulate(np.maximum(paths, 0.0), axis=1) - paths, axis=1), 0.99))
        inv[p] = 1.0 / max(dd, 1.0)
        pstat[p] = (int(R.size), ex, tstat, dd)
    vals = [x for x in inv.values() if x is not None]
    mean_inv = float(np.mean(vals)) if vals else 1.0
    for p in (1, 2, 3):
        base_w = (inv[p] / mean_inv) if inv[p] is not None else 1.0
        cal.w_plane[p] = float(np.clip(base_w * g[p], 0.25, 1.50))
    cal.diag["plane_stats"] = pstat

    for p in (1, 2, 3):
        cal.a_ref[p] = _q(S["a5"][pre_sig & (S["plane"] == p)], 0.50, 0.10)

    ac = {}
    for p in (1, 2, 3):
        idx = np.flatnonzero(mpre & (S["plane"] == p))
        R = sim["R"][idx[np.argsort(sim["exit"][idx], kind="stable")]]
        if R.size >= 12:
            rk = np.argsort(np.argsort(R)).astype(np.float64)
            ac[p] = float(np.corrcoef(rk[:-1], rk[1:])[0, 1])
        else:
            ac[p] = float("nan")
    cal.diag["lag1_rank_ac"] = ac

    # Robust keep/drop (soft loops only; N cannot change)
    base = Z11Flags(active_planes=(1, 2, 3), exit_map=dict(cal.exit_map))
    m_base = _pre_eval(store, cal, base, n_pre)
    dec = {"S1": m_base}
    l2_grid = [L2Params(lw, lx) for lw in (0.0, 0.5, 1.0) for lx in (0.0, 1.0)]
    base, m_base, k2 = _greedy(store, cal, base, m_base, "l2", l2_grid, n_pre)
    dec["L2"] = (k2, base.l2, m_base)
    l3_grid = [L3Params(b, br) for b in (0.0, 0.20, 0.35) for br in (0.0, 0.5)]
    base, m_base, k3 = _greedy(store, cal, base, m_base, "l3", l3_grid, n_pre)
    dec["L3"] = (k3, base.l3, m_base)
    tn_grid = [TensorParams(rg, cf, bs, cr) for rg in (0.0, 0.5, 1.0) for cf in (0.0, 0.15, 0.30)
               for bs in (0.0, 0.10) for cr in (0.0, 0.25, 0.50)]
    base, m_base, kt = _greedy(store, cal, base, m_base, "tensor", tn_grid, n_pre)
    dec["Tensor"] = (kt, base.tensor, m_base)
    cal.flags_full = base
    cal.diag["keep_drop"] = dec
    return cal


# =============================================================================
# 11. MANUAL COPILOT TICKETS
# =============================================================================
def z11_copilot_tickets(store: dict, cal: Z11Calibration, last_k: int = 5) -> List[dict]:
    S = store["book"]
    ns = S["bar"].size
    out = []
    for j in range(max(0, ns - last_k), ns):
        t, p, d = int(S["bar"][j]), int(S["plane"][j]), int(S["dir"][j])
        mode, ff = cal.exit_map[p], bool(S["ff"][j])
        tpR, locks, trail = _exit_plan(cal, p, mode, ff)
        e, sl, R0 = float(S["entry"][j]), float(S["sl"][j]), float(S["R0"][j])
        tk = {"time_utc": str(np.datetime64(int(store["ts"][t]), "s")), "plane": f"P{p}_{PLANE_ROLE[p]}",
              "side": "BUY" if d > 0 else "SELL", "entry": round(e, 2), "sl": round(sl, 2),
              "tp": round(e + d * tpR * R0, 2), "risk_usd": round(R0, 2), "exit_mode": mode,
              "free_flight": ff, "locks_R": locks, "trail_from_R": trail}
        out.append(tk)
        print(f"  {tk['time_utc']} | {tk['plane']:<18} | {tk['side']:<4} | Entry {tk['entry']:.2f} | SL {tk['sl']:.2f} "
              f"| TP {tk['tp']:.2f} | R=${tk['risk_usd']:.2f} | {mode}{' FF' if ff else ''} | locks {locks} | trail>={trail}")
    return out


# =============================================================================
# 12. ABLATION SUITE
# =============================================================================
def _print_pre_stats(store: dict, n_pre: int) -> None:
    qs = (0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
    print(f"=== Pre-OOS distribution check [0 : {n_pre}) (p10/p25/p50/p75/p90/p95) ===")
    for name, key in (("rATR_M1", "ratr_m1"), ("rATR_M15", "r15"), ("rATR_H1", "rH1"), ("rATR_H4", "rH4"),
                      ("rATR_D1", "rD1"), ("Spread", "sp"), ("Spread/rATR_M1", "sp_ratio")):
        vals = [_q(store[key][:n_pre], q, float("nan")) for q in qs]
        print(f"  {name:<15}: " + " / ".join(f"{v:.3f}" for v in vals))
    print()


def _fmt_funnel(fu: dict) -> str:
    return " -> ".join(f"{k}={v:.1f}" if isinstance(v, float) else f"{k}={v}" for k, v in fu.items())


def _fmt_split(m: dict) -> str:
    return f"full {m['full']['RoMC']:+.2f} (N={m['full']['N']}) | h1 {m['h1']['RoMC']:+.2f} | h2 {m['h2']['RoMC']:+.2f}"


def run_z11_ablation_suite(m1_data: Dict[str, np.ndarray]) -> dict:
    """Pre-OOS 80% calibration (robust keep/drop) -> stepwise ablation -> blind OOS 20%."""
    t0 = time.time()
    store = precompute_z11_causal_feature_store(m1_data)
    n = store["n"]
    n_pre = int(n * PRE_FRAC)
    print(f"Z11.4 | M1 bars={n:,} | Pre-OOS=[0:{n_pre:,}) | OOS=[{n_pre:,}:{n:,}) | feature store {time.time() - t0:.1f}s\n")
    _print_pre_stats(store, n_pre)

    cal = calibrate_z11_pre_oos(store, n_pre, seed=42)
    S = store["book"]
    print(f"=== Z11.4 PRE-OOS CALIBRATION (strictly [0 : {n_pre})) ===")
    print(f"Q50 rATR_M15={cal.q50_ratr_m15:.3f} | years_pre={cal.years_pre:.3f} | sp/rATR_M1 max={cal.sp_ratio_max:.4f}")
    print(f"theta0 (freq cap) P1/P2/P3 = {cal.theta0[1]:.4f} / {cal.theta0[2]:.4f} / {cal.theta0[3]:.4f}")
    print("Exit selection (Pre, unit R, robust split-half):")
    for p in (1, 2, 3):
        print(f"  P{p} {PLANE_ROLE[p]:<15} -> {cal.exit_map[p]}")
        for m, r in cal.diag["exit_table"][p].items():
            print(f"     {m:<9}: {_fmt_split(r)} | Exp={r['full']['Exp']:+.3f}")
    print("Inverse-Tail Parity (N, Exp, t, DD99_50):")
    for p in (1, 2, 3):
        N_, ex, ts_, dd = cal.diag["plane_stats"][p]
        print(f"  P{p}: N={N_} Exp={ex:+.3f} t={ts_:+.2f} DD99_50={dd:.2f} -> w={cal.w_plane[p]:.3f}")
    print(f"Deadbands : { {k: round(v, 3) for k, v in cal.theta_dead.items()} } (S_MAX={S_MAX})")
    print(f"Lag-1 rank AC of outcomes (L3 relevance): { {k: round(v, 3) for k, v in cal.diag['lag1_rank_ac'].items()} }")
    kd = cal.diag["keep_drop"]
    print(f"Keep/Drop (margin {KEEP_MARGIN}, both Pre halves must improve): S1 {_fmt_split(kd['S1'])}")
    for name in ("L2", "L3", "Tensor"):
        st, prm, m = kd[name]
        print(f"  {name:<6}: {st} {prm} -> {_fmt_split(m)}")
    print("\n=== Z11.4 SIGNAL FUNNEL (in-plane only) ===")
    for p in (1, 2, 3):
        print(f"  P{p} {PLANE_ROLE[p]}: {_fmt_funnel(store['funnel'][p])}")
    print(f"  Book: total={S['bar'].size} | P1/P2/P3 = {int((S['plane'] == 1).sum())}/{int((S['plane'] == 2).sum())}/{int((S['plane'] == 3).sum())}"
          f" | FF-state={int(S['ff'].sum())}\n")

    em = dict(cal.exit_map)
    full = cal.flags_full
    s1 = Z11Flags((1, 2, 3), exit_map=em)
    s2 = replace(s1, l2=full.l2)
    s3 = replace(s2, l3=full.l3)
    stages = [
        ("P1_Continuation_Solo", Z11Flags((1,), exit_map=em)),
        ("P2_PullbackRetest_Solo", Z11Flags((2,), exit_map=em)),
        ("P3_LiquidityShelf_Solo", Z11Flags((3,), exit_map=em)),
        ("S0_Parallel_Raw3R", Z11Flags((1, 2, 3), exit_map=None)),
        ("S1_+ExitMap_1to4", s1),
        ("S2_+InvTailParity_L2", s2),
        ("S3_+CoherentShadow_L3", s3),
        ("S4_Z11.4_FULL_SOFT_TENSOR", full),
        ("S5_Z11.4_STRESS_60s_1.5x", replace(full, stress_mode=True)),
        ("DIAG_AllSoftLoopsForced", Z11Flags((1, 2, 3), em, L2Params(1.0, 1.0), L3Params(0.35, 0.5),
                                             TensorParams(1.0, 0.30, 0.10, 0.50))),
    ]
    results, sigs = {}, {}
    for label, flags in stages:
        tr_pre = run_z11_parallel_engine(store, cal, flags, START_BAR, n_pre)
        tr_oos = run_z11_parallel_engine(store, cal, flags, n_pre, n)
        norm = 1.0 / max(float(np.mean([x["w"] for x in tr_pre])), EPS) if tr_pre else 1.0   # Pre-only scalar
        m_pre, m_oos = compute_portfolio_metrics(tr_pre, norm), compute_portfolio_metrics(tr_oos, norm)
        allt = tr_pre + tr_oos
        mix = {p: sum(1 for x in allt if x["plane"] == p) for p in (1, 2, 3)}
        rs = {r: sum(1 for x in allt if x["reason"] == r) for r in REASONS}
        net_p = {p: (sum(x["pnl_u"] * norm for x in tr_pre if x["plane"] == p),
                     sum(x["pnl_u"] * norm for x in tr_oos if x["plane"] == p)) for p in (1, 2, 3)}
        nffs, nffa = sum(1 for x in allt if x["ff_state"]), sum(1 for x in allt if x["ff_active"])
        print(f"[{label}] Mix P1/P2/P3={mix[1]}/{mix[2]}/{mix[3]} | Exits {rs} | FF state/active={nffs}/{nffa} | norm={norm:.3f}")
        print("  Net by plane Pre|OOS: " + " ; ".join(f"P{p} {a:+.2f}|{b:+.2f}" for p, (a, b) in net_p.items()))
        print(f"  Pre-OOS : N={m_pre['N']:4d} | WR={m_pre['WR']:5.1f}% | Exp={m_pre['Exp']:+.3f}U | Net={m_pre['Net']:+7.2f}U | MC99={m_pre['MC99']:6.2f}U | RoMC={m_pre['RoMC']:+.2f}")
        print(f"  BlindOOS: N={m_oos['N']:4d} | WR={m_oos['WR']:5.1f}% | Exp={m_oos['Exp']:+.3f}U | Net={m_oos['Net']:+7.2f}U | MC99={m_oos['MC99']:6.2f}U | RoMC={m_oos['RoMC']:+.2f}\n")
        results[label] = {"pre": m_pre, "oos": m_oos, "mix": mix, "norm": norm}
        sigs[label] = sorted((x["plane"], x["signal_bar"]) for x in allt)

    union = sorted(sigs["P1_Continuation_Solo"] + sigs["P2_PullbackRetest_Solo"] + sigs["P3_LiquidityShelf_Solo"])
    same_set = union == sigs["S4_Z11.4_FULL_SOFT_TENSOR"]
    n_const = len({len(sigs[k]) for k in ("S1_+ExitMap_1to4", "S2_+InvTailParity_L2",
                                          "S3_+CoherentShadow_L3", "S4_Z11.4_FULL_SOFT_TENSOR")}) == 1
    print("=== TRUE-PARALLEL INTEGRITY ===")
    print(f"  [{'PASS' if same_set else 'FAIL'}] S4 trade set == union of solo planes (no cross-plane blocking)")
    print(f"  [{'PASS' if n_const else 'FAIL'}] N constant across S1..S4 (loops are soft weights only)\n")

    f_, st = results["S4_Z11.4_FULL_SOFT_TENSOR"], results["S5_Z11.4_STRESS_60s_1.5x"]
    checks = [
        ("Pre N >= 220", f_["pre"]["N"] >= 220, f"{f_['pre']['N']}"),
        ("Pre RoMC >= 3.00", f_["pre"]["RoMC"] >= 3.00, f"{f_['pre']['RoMC']:+.2f}"),
        ("OOS N >= 55", f_["oos"]["N"] >= 55, f"{f_['oos']['N']}"),
        ("OOS Exp >= +0.22U", f_["oos"]["Exp"] >= 0.22, f"{f_['oos']['Exp']:+.3f}"),
        ("OOS MC99 <= 15U", f_["oos"]["MC99"] <= 15.0, f"{f_['oos']['MC99']:.2f}"),
        ("OOS RoMC >= 1.50", f_["oos"]["RoMC"] >= 1.50, f"{f_['oos']['RoMC']:+.2f}"),
        ("Stress OOS RoMC >= 1.20", st["oos"]["RoMC"] >= 1.20, f"{st['oos']['RoMC']:+.2f}"),
    ]
    print("=== Z11.4 TARGET CHECK ===")
    for name, ok, val in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:<26} -> {val}")
    print("\n=== MANUAL COPILOT: latest signals ===")
    z11_copilot_tickets(store, cal, 5)
    print(f"\nTotal runtime: {time.time() - t0:.1f}s")
    return results


# =============================================================================
# 13. ENTRY POINT
# =============================================================================
def load_m1_csv(path: str) -> Dict[str, np.ndarray]:
    import pandas as pd
    df = pd.read_csv(path)
    cols = {k.lower(): k for k in df.columns}
    out = {}
    for k in ("timestamp", "open", "high", "low", "close", "volume", "spread"):
        if k not in cols:
            raise KeyError(f"missing column '{k}'")
        out[k] = df[cols[k]].to_numpy()
    if out["timestamp"].dtype == object:
        out["timestamp"] = pd.to_datetime(out["timestamp"], utc=True).to_numpy()
    return out


def _make_synthetic_m1(n: int = 150_000, seed: int = 7) -> Dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    ts = 1_704_067_200 + 60 * np.arange(n, dtype=np.int64)
    hour = (ts // 3600) % 24
    vs = np.where((hour >= 13) & (hour < 21), 1.2, 0.9)
    c = 2050.0 + np.cumsum(rng.standard_t(4, n) * 0.55 * vs)
    o = np.r_[c[0], c[:-1]]
    wick = np.abs(rng.normal(0.0, 0.6, n)) * vs
    h = np.maximum(o, c) + wick * rng.random(n)
    l = np.minimum(o, c) - wick * rng.random(n)
    v = rng.poisson(180 * vs).astype(np.float64)
    sp = np.clip(rng.normal(0.26, 0.05, n), 0.12, 0.45)
    return {"timestamp": ts, "open": o, "high": h, "low": l, "close": c, "volume": v, "spread": sp}


if __name__ == "__main__":
    data = load_m1_csv(sys.argv[1]) if len(sys.argv) > 1 else _make_synthetic_m1()
    run_z11_ablation_suite(data)