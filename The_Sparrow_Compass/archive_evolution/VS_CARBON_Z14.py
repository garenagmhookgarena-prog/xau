from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable, Literal, Mapping
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from numpy.typing import NDArray

RoleType = Literal["P", "E"]
TicketMode = Literal["FREE_RATCHET", "DOWNSHIFT_CLIP", "ELASTIC_CASH60"]


@dataclass(slots=True, frozen=True)
class ModuleIntent:
    module_id: str
    role: RoleType
    scope: str
    bar_idx: int
    side: int  # +1 for BUY, -1 for SELL
    entry_price: float
    sl_price: float
    risk_pts: float
    energy: float
    tau: float
    g_exp: float
    phi_vec: tuple[float, float, float, float, float]  # (loc, disp, decay, air, align)
    reason_tag: str


@dataclass(slots=True, frozen=True)
class ModuleSpec:
    module_id: str
    role: RoleType
    scope: str
    weights: tuple[float, float, float, float, float]
    target_pre_trades: int
    default_tau: float
    sl_atr_mult: float
    min_sl_pts: float
    max_sl_pts: float
    cooldown_bars: int
    eval_fn: Callable[[Mapping[str, Any], int], list[ModuleIntent]] | None = None


@dataclass(slots=True, frozen=True)
class CopilotTicket:
    ticket_id: str
    bar_idx: int
    timestamp_ns: int
    module_id: str
    role: RoleType
    scope: str
    side: int
    mode: TicketMode
    entry_price: float
    sl_price: float
    tp1_price: float
    tp1_clip_frac: float
    cushion_sl_price: float
    cushion_r: float
    tp2_price: float
    soft_size_u: float
    energy: float
    tau: float
    g_exp: float
    w_l2: float
    w_l3: float
    w_l4: float
    reason_tag: str


def parse_timestamps_ns(ts_raw: Any, n_bars: int) -> NDArray[np.int64]:
    if ts_raw is None:
        return np.arange(n_bars, dtype=np.int64) * 60_000_000_000
    arr = np.asarray(ts_raw)
    if np.issubdtype(arr.dtype, np.datetime64):
        return arr.astype("datetime64[ns]").astype(np.int64)
    if np.issubdtype(arr.dtype, np.number):
        vals = arr.astype(np.int64)
        med = int(np.median(np.abs(vals[: min(len(vals), 1024)]))) if len(vals) else 0
        if med < 10_000_000_000:
            return vals * 1_000_000_000
        if med < 10_000_000_000_000:
            return vals * 1_000_000
        if med < 10_000_000_000_000_000:
            return vals * 1_000
        return vals
    dt_arr = np.asarray(arr, dtype="datetime64[ns]")
    return dt_arr.astype(np.int64)


def _extract_m1_columns(m1_data: Any) -> dict[str, NDArray[Any]]:
    if isinstance(m1_data, Mapping):
        src = m1_data
        get_col = lambda k, alt=None: src[k] if k in src else (src[alt] if alt in src else None)
    elif hasattr(m1_data, "dtype") and getattr(m1_data.dtype, "names", None):
        names = set(m1_data.dtype.names)
        get_col = lambda k, alt=None: m1_data[k] if k in names else (m1_data[alt] if alt in names else None)
    elif hasattr(m1_data, "columns"):
        cols = set(m1_data.columns)
        get_col = lambda k, alt=None: m1_data[k].to_numpy() if k in cols else (
            m1_data[alt].to_numpy() if alt in cols else None
        )
    else:
        mat = np.asarray(m1_data, dtype=np.float64)
        if mat.ndim != 2 or mat.shape[1] < 5:
            raise ValueError("2D m1_data array requires at least [ts, open, high, low, close].")
        n = mat.shape[0]
        return {
            "ts_ns": parse_timestamps_ns(mat[:, 0], n),
            "open": np.ascontiguousarray(mat[:, 1], dtype=np.float64),
            "high": np.ascontiguousarray(mat[:, 2], dtype=np.float64),
            "low": np.ascontiguousarray(mat[:, 3], dtype=np.float64),
            "close": np.ascontiguousarray(mat[:, 4], dtype=np.float64),
            "volume": np.ascontiguousarray(mat[:, 5], dtype=np.float64) if mat.shape[1] > 5 else np.ones(n),
            "spread": np.ascontiguousarray(mat[:, 6], dtype=np.float64) if mat.shape[1] > 6 else np.full(n, 0.20),
        }

    close = np.ascontiguousarray(get_col("close", "c"), dtype=np.float64)
    n = close.shape[0]
    ts_col = get_col("timestamp", "time")
    if ts_col is None:
        ts_col = get_col("ts", "datetime")
    vol_col = get_col("tick_volume", "volume")
    spr_col = get_col("spread", "spr")
    return {
        "ts_ns": parse_timestamps_ns(ts_col, n),
        "open": np.ascontiguousarray(get_col("open", "o"), dtype=np.float64),
        "high": np.ascontiguousarray(get_col("high", "h"), dtype=np.float64),
        "low": np.ascontiguousarray(get_col("low", "l"), dtype=np.float64),
        "close": close,
        "volume": np.ascontiguousarray(vol_col, dtype=np.float64) if vol_col is not None else np.ones(n),
        "spread": np.ascontiguousarray(spr_col, dtype=np.float64) if spr_col is not None else np.full(n, 0.20),
    }


def fit_pre_oos_ramp(
    x: NDArray[np.float64],
    n_pre: int,
    q_low: float = 0.20,
    q_high: float = 0.85,
    invert: bool = False,
    neutral: float = 0.50,
) -> tuple[NDArray[np.float64], float, float]:
    pre_slice = x[: max(1, min(n_pre, x.shape[0]))]
    finite = pre_slice[np.isfinite(pre_slice)]
    if finite.size < 8:
        a, b = 0.0, 1.0
    else:
        a, b = (float(v) for v in np.quantile(finite, [q_low, q_high]))
        if b - a < 1e-9:
            b = a + 1e-6
    scaled = np.clip((x - a) / (b - a), 0.0, 1.0)
    if invert:
        scaled = 1.0 - scaled
    out = np.where(np.isfinite(x), scaled, neutral).astype(np.float64)
    return out, a, b


def rolling_median_mad_atr(
    high: NDArray[np.float64],
    low: NDArray[np.float64],
    close: NDArray[np.float64],
    window: int = 14,
) -> NDArray[np.float64]:
    n = close.shape[0]
    if n == 0:
        return np.empty(0, dtype=np.float64)
    prev_c = np.empty_like(close)
    prev_c[0] = close[0]
    prev_c[1:] = close[:-1]
    tr = np.maximum(high - low, np.maximum(np.abs(high - prev_c), np.abs(low - prev_c)))
    w = max(2, min(window, n))
    padded = np.empty(n + w - 1, dtype=np.float64)
    padded[: w - 1] = tr[0]
    padded[w - 1 :] = tr
    win_view = sliding_window_view(padded, w)
    med = np.median(win_view, axis=1)
    mad = np.median(np.abs(win_view - med[:, None]), axis=1)
    return np.maximum(med + 0.5 * 1.4826 * mad, 1e-4)


def _rolling_median_1d(x: NDArray[np.float64], window: int) -> NDArray[np.float64]:
    n = x.shape[0]
    if n == 0:
        return np.empty(0, dtype=np.float64)
    w = max(2, min(window, n))
    padded = np.empty(n + w - 1, dtype=np.float64)
    padded[: w - 1] = x[0]
    padded[w - 1 :] = x
    return np.median(sliding_window_view(padded, w), axis=1)


def resample_htf_causal(
    ts_ns: NDArray[np.int64],
    open_: NDArray[np.float64],
    high: NDArray[np.float64],
    low: NDArray[np.float64],
    close: NDArray[np.float64],
    volume: NDArray[np.float64],
    tf_sec: int,
) -> dict[str, NDArray[Any]]:
    n = close.shape[0]
    ts_sec = ts_ns // 1_000_000_000
    bucket_id = ts_sec // tf_sec
    change = np.empty(n, dtype=np.bool_)
    change[0] = True
    change[1:] = bucket_id[1:] != bucket_id[:-1]
    starts = np.flatnonzero(change)
    ends = np.empty_like(starts)
    ends[:-1] = starts[1:] - 1
    ends[-1] = n - 1

    exact_terminal = ((ts_sec[ends] + 60) % tf_sec) == 0
    raw_seal = np.where(exact_terminal, ends, ends + 1)
    valid = raw_seal < n
    starts = starts[valid]
    ends = ends[valid]
    seal_idx = raw_seal[valid]

    o_htf = open_[starts]
    c_htf = close[ends]
    h_htf = np.maximum.reduceat(high, starts)
    l_htf = np.minimum.reduceat(low, starts)
    v_htf = np.add.reduceat(volume, starts)
    return {
        "open": o_htf,
        "high": h_htf,
        "low": l_htf,
        "close": c_htf,
        "volume": v_htf,
        "seal_idx": seal_idx.astype(np.int64),
        "n_m1": np.int64(n),
    }


def _broadcast_htf_to_m1(
    htf_arr: NDArray[np.float64],
    seal_idx: NDArray[np.int64],
    n_m1: int,
    fill_value: float = np.nan,
) -> NDArray[np.float64]:
    if htf_arr.shape[0] == 0:
        return np.full((n_m1,) + htf_arr.shape[1:], fill_value, dtype=np.float64)
    m1_pos = np.arange(n_m1, dtype=np.int64)
    k_idx = np.searchsorted(seal_idx, m1_pos, side="right") - 1
    valid = k_idx >= 0
    k_safe = np.maximum(k_idx, 0)
    out = htf_arr[k_safe].astype(np.float64, copy=True)
    if not np.all(valid):
        out[~valid] = fill_value
    return out


def compute_causal_vp36(
    high_htf: NDArray[np.float64],
    low_htf: NDArray[np.float64],
    close_htf: NDArray[np.float64],
    vol_htf: NDArray[np.float64],
    ratr_htf: NDArray[np.float64],
    window_bars: int,
    n_bins: int = 36,
) -> dict[str, NDArray[np.float64]]:
    k = close_htf.shape[0]
    if k == 0:
        empty = np.empty(0, dtype=np.float64)
        return {
            "poc": empty, "val": empty, "vah": empty,
            "lvn_above": empty, "lvn_below": empty,
            "air_up": empty, "air_dn": empty,
        }
    w = max(4, min(window_bars, k))
    tp = (high_htf + low_htf + close_htf) / 3.0

    def _pad(arr: NDArray[np.float64]) -> NDArray[np.float64]:
        p = np.empty(k + w - 1, dtype=np.float64)
        p[: w - 1] = arr[0]
        p[w - 1 :] = arr
        return sliding_window_view(p, w)

    h_win = _pad(high_htf)
    l_win = _pad(low_htf)
    tp_win = _pad(tp)
    v_win = np.maximum(_pad(vol_htf), 1e-6)

    lo_w = np.min(l_win, axis=1)
    hi_w = np.max(h_win, axis=1)
    span = np.maximum(hi_w - lo_w, 1e-4)
    bin_w = span / n_bins

    rel = (tp_win - lo_w[:, None]) / span[:, None]
    b_idx = np.clip(np.floor(rel * n_bins).astype(np.int32), 0, n_bins - 1)
    hist = np.empty((k, n_bins), dtype=np.float64)
    for b in range(n_bins):
        hist[:, b] = np.sum(np.where(b_idx == b, v_win, 0.0), axis=1)

    poc_bin = np.argmax(hist, axis=1)
    cdf = np.cumsum(hist, axis=1) / np.maximum(np.sum(hist, axis=1, keepdims=True), 1e-9)
    val_bin = np.argmax(cdf >= 0.15, axis=1)
    vah_bin = np.argmax(cdf >= 0.85, axis=1)

    poc = lo_w + (poc_bin + 0.5) * bin_w
    val = lo_w + (val_bin + 0.5) * bin_w
    vah = lo_w + (vah_bin + 0.5) * bin_w

    c_bin = np.clip(np.floor(((close_htf - lo_w) / span) * n_bins).astype(np.int32), 0, n_bins - 1)
    step_bins = np.clip(np.ceil((2.5 * ratr_htf) / np.maximum(bin_w, 1e-5)).astype(np.int32), 2, n_bins // 2)
    up_bin = np.clip(c_bin + step_bins, 0, n_bins - 1)
    dn_bin = np.clip(c_bin - step_bins, 0, n_bins - 1)

    air_mat = 1.0 - (hist / np.maximum(np.max(hist, axis=1, keepdims=True), 1e-9))
    grid = np.arange(n_bins, dtype=np.int32)[None, :]

    mask_up = (grid > c_bin[:, None]) & (grid <= up_bin[:, None])
    mask_dn = (grid >= dn_bin[:, None]) & (grid < c_bin[:, None])
    air_up = np.sum(np.where(mask_up, air_mat, 0.0), axis=1) / np.maximum(np.sum(mask_up, axis=1), 1)
    air_dn = np.sum(np.where(mask_dn, air_mat, 0.0), axis=1) / np.maximum(np.sum(mask_dn, axis=1), 1)

    above_hist = np.where(grid > c_bin[:, None], hist, np.inf)
    below_hist = np.where(grid < c_bin[:, None], hist, np.inf)
    lvn_ab_bin = np.argmin(above_hist, axis=1)
    lvn_bl_bin = np.argmin(below_hist, axis=1)
    lvn_above = np.where(c_bin < n_bins - 1, lo_w + (lvn_ab_bin + 0.5) * bin_w, hi_w + ratr_htf)
    lvn_below = np.where(c_bin > 0, lo_w + (lvn_bl_bin + 0.5) * bin_w, lo_w - ratr_htf)

    return {
        "poc": poc, "val": val, "vah": vah,
        "lvn_above": lvn_above, "lvn_below": lvn_below,
        "air_up": air_up, "air_dn": air_dn,
    }


def compute_fractal_breaker_queues(
    open_htf: NDArray[np.float64],
    high_htf: NDArray[np.float64],
    low_htf: NDArray[np.float64],
    close_htf: NDArray[np.float64],
) -> dict[str, NDArray[np.float64]]:
    k = close_htf.shape[0]
    bull_orig = np.full((k, 4), np.nan, dtype=np.float64)
    bear_orig = np.full((k, 4), np.nan, dtype=np.float64)
    bull_brk = np.full((k, 4), np.nan, dtype=np.float64)
    bear_brk = np.full((k, 4), np.nan, dtype=np.float64)
    if k < 5:
        return {"bull_orig": bull_orig, "bear_orig": bear_orig, "bull_brk": bull_brk, "bear_brk": bear_brk}

    piv_hi = np.zeros(k, dtype=np.bool_)
    piv_lo = np.zeros(k, dtype=np.bool_)
    h_mid = high_htf[2 : k - 2]
    l_mid = low_htf[2 : k - 2]
    # [2,2] pivot at index (i - 2) is strictly confirmed ONLY at bar close i
    piv_hi[4:] = (
        (h_mid > high_htf[0 : k - 4])
        & (h_mid >= high_htf[1 : k - 3])
        & (h_mid > high_htf[3 : k - 1])
        & (h_mid > high_htf[4:k])
    )
    piv_lo[4:] = (
        (l_mid < low_htf[0 : k - 4])
        & (l_mid <= low_htf[1 : k - 3])
        & (l_mid < low_htf[3 : k - 1])
        & (l_mid < low_htf[4:k])
    )

    bo0 = bo1 = bo2 = bo3 = np.nan
    ro0 = ro1 = ro2 = ro3 = np.nan
    bb0 = bb1 = bb2 = bb3 = np.nan
    rb0 = rb1 = rb2 = rb3 = np.nan

    c_list = close_htf.tolist()
    h_list = high_htf.tolist()
    l_list = low_htf.tolist()
    o_list = open_htf.tolist()
    phi_list = piv_hi.tolist()
    plo_list = piv_lo.tolist()

    for i in range(k):
        ci = c_list[i]
        # Polarity flips: breaking an active origin converts it into a 4-slot breaker
        for slot_val in (ro0, ro1, ro2, ro3):
            if slot_val == slot_val and ci > slot_val:
                bb0, bb1, bb2, bb3 = slot_val, bb0, bb1, bb2
                if ro0 == slot_val: ro0 = np.nan
                elif ro1 == slot_val: ro1 = np.nan
                elif ro2 == slot_val: ro2 = np.nan
                elif ro3 == slot_val: ro3 = np.nan
        for slot_val in (bo0, bo1, bo2, bo3):
            if slot_val == slot_val and ci < slot_val:
                rb0, rb1, rb2, rb3 = slot_val, rb0, rb1, rb2
                if bo0 == slot_val: bo0 = np.nan
                elif bo1 == slot_val: bo1 = np.nan
                elif bo2 == slot_val: bo2 = np.nan
                elif bo3 == slot_val: bo3 = np.nan

        if phi_list[i]:
            p = i - 2
            lvl_hi = 0.5 * (h_list[p] + max(o_list[p], c_list[p]))
            ro0, ro1, ro2, ro3 = lvl_hi, ro0, ro1, ro2
        if plo_list[i]:
            p = i - 2
            lvl_lo = 0.5 * (l_list[p] + min(o_list[p], c_list[p]))
            bo0, bo1, bo2, bo3 = lvl_lo, bo0, bo1, bo2

        bull_orig[i] = (bo0, bo1, bo2, bo3)
        bear_orig[i] = (ro0, ro1, ro2, ro3)
        bull_brk[i] = (bb0, bb1, bb2, bb3)
        bear_brk[i] = (rb0, rb1, rb2, rb3)

    return {"bull_orig": bull_orig, "bear_orig": bear_orig, "bull_brk": bull_brk, "bear_brk": bear_brk}


def compute_opposing_momentum_decay(
    open_: NDArray[np.float64],
    high: NDArray[np.float64],
    low: NDArray[np.float64],
    close: NDArray[np.float64],
    ratr: NDArray[np.float64],
) -> dict[str, NDArray[np.float64]]:
    n = close.shape[0]
    if n < 14:
        z = np.full(n, 0.5, dtype=np.float64)
        return {"om14_buy": z, "om14_sell": z.copy(), "c3r_buy": z.copy(), "c3r_sell": z.copy()}

    bear_imp = np.maximum(open_ - close, 0.0) + 0.35 * (high - np.maximum(open_, close))
    bull_imp = np.maximum(close - open_, 0.0) + 0.35 * (np.minimum(open_, close) - low)

    cs_bear = np.concatenate(([0.0], np.cumsum(bear_imp)))
    cs_bull = np.concatenate(([0.0], np.cumsum(bull_imp)))
    idx = np.arange(n, dtype=np.int64)
    i0 = np.maximum(idx - 13, 0)
    im = np.maximum(idx - 6, 0)

    early_bear = (cs_bear[im + 1] - cs_bear[i0]) / np.maximum(im - i0 + 1, 1)
    late_bear = (cs_bear[idx + 1] - cs_bear[im + 1]) / np.maximum(idx - im, 1)
    early_bull = (cs_bull[im + 1] - cs_bull[i0]) / np.maximum(im - i0 + 1, 1)
    late_bull = (cs_bull[idx + 1] - cs_bull[im + 1]) / np.maximum(idx - im, 1)

    eps = 0.15 * ratr
    om14_buy = (early_bear + eps) / (late_bear + eps)
    om14_sell = (early_bull + eps) / (late_bull + eps)

    p3 = np.maximum(idx - 2, 0)
    rng3 = np.maximum.reduce([high, high[np.maximum(idx - 1, 0)], high[p3]]) - np.minimum.reduce(
        [low, low[np.maximum(idx - 1, 0)], low[p3]]
    )
    c3r_buy = ((close - low[p3]) / np.maximum(rng3, 1e-4)) * (ratr / np.maximum(rng3 / 2.2, 0.25 * ratr))
    c3r_sell = ((high[p3] - close) / np.maximum(rng3, 1e-4)) * (ratr / np.maximum(rng3 / 2.2, 0.25 * ratr))
    return {"om14_buy": om14_buy, "om14_sell": om14_sell, "c3r_buy": c3r_buy, "c3r_sell": c3r_sell}


def compute_institutional_grid(
    close: NDArray[np.float64],
    ratr: NDArray[np.float64],
) -> dict[str, NDArray[np.float64]]:
    grid25_lvl = np.round(close / 25.0) * 25.0
    grid10_lvl = np.round(close / 10.0) * 10.0
    d25 = np.abs(close - grid25_lvl) / np.maximum(ratr, 1e-4)
    d10 = np.abs(close - grid10_lvl) / np.maximum(ratr, 1e-4)
    conf = 0.65 * np.clip(1.0 - d25 / 1.25, 0.0, 1.0) + 0.35 * np.clip(1.0 - d10 / 0.90, 0.0, 1.0)
    return {
        "grid25_lvl": grid25_lvl,
        "grid10_lvl": grid10_lvl,
        "grid25_dist_atr": d25,
        "grid10_dist_atr": d10,
        "grid_confluence": conf,
    }


def _nearest_queue_dist_atr(
    price: NDArray[np.float64],
    queue_m1: NDArray[np.float64],
    ratr: NDArray[np.float64],
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    diff = np.abs(queue_m1 - price[:, None])
    masked = np.where(np.isfinite(diff), diff, np.inf)
    best_pos = np.argmin(masked, axis=1)
    rows = np.arange(price.shape[0])
    best_lvl = queue_m1[rows, best_pos]
    best_dist = masked[rows, best_pos] / np.maximum(ratr, 1e-4)
    best_dist = np.where(np.isfinite(best_dist), best_dist, 6.0)
    return best_lvl, best_dist


def _freeze_obj(obj: Any) -> Any:
    if isinstance(obj, np.ndarray):
        obj.setflags(write=False)
        return obj
    if isinstance(obj, Mapping):
        return MappingProxyType({k: _freeze_obj(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return tuple(_freeze_obj(v) for v in obj)
    return obj


def build_planetary_potential_bus(m1_data: Any, n_pre: int) -> Mapping[str, Any]:
    cols = _extract_m1_columns(m1_data)
    ts_ns = cols["ts_ns"]
    open_m1, high_m1, low_m1, close_m1 = cols["open"], cols["high"], cols["low"], cols["close"]
    vol_m1, spread_m1 = cols["volume"], cols["spread"]
    n_m1 = close_m1.shape[0]
    n_pre_clamped = max(64, min(int(n_pre), n_m1))

    ratr_m1 = rolling_median_mad_atr(high_m1, low_m1, close_m1, window=14)
    tf_map = {"M3": 180, "M5": 300, "M10": 600, "M15": 900, "H1": 3600, "H4": 14400, "D1": 86400}

    htf_raw: dict[str, dict[str, NDArray[Any]]] = {}
    scopes: dict[str, dict[str, Any]] = {}
    for name, sec in tf_map.items():
        r = resample_htf_causal(ts_ns, open_m1, high_m1, low_m1, close_m1, vol_m1, sec)
        ratr_h = rolling_median_mad_atr(r["high"], r["low"], r["close"], window=14)
        med_h = _rolling_median_1d(r["close"], window=12)
        drift_h = np.clip((r["close"] - med_h) / np.maximum(ratr_h, 1e-4), -3.5, 3.5)
        om_h = compute_opposing_momentum_decay(r["open"], r["high"], r["low"], r["close"], ratr_h)
        fq_h = compute_fractal_breaker_queues(r["open"], r["high"], r["low"], r["close"])
        r["ratr"] = ratr_h
        htf_raw[name] = r

        seal = r["seal_idx"]
        closed_mask = np.zeros(n_m1, dtype=np.bool_)
        closed_mask[seal] = True
        bo_m1 = _broadcast_htf_to_m1(fq_h["bull_orig"], seal, n_m1)
        ro_m1 = _broadcast_htf_to_m1(fq_h["bear_orig"], seal, n_m1)
        bb_m1 = _broadcast_htf_to_m1(fq_h["bull_brk"], seal, n_m1)
        rb_m1 = _broadcast_htf_to_m1(fq_h["bear_brk"], seal, n_m1)
        ratr_m1_tf = _broadcast_htf_to_m1(ratr_h, seal, n_m1, fill_value=float(ratr_m1[0]))
        bo_lvl, bo_d = _nearest_queue_dist_atr(close_m1, bo_m1, ratr_m1_tf)
        ro_lvl, ro_d = _nearest_queue_dist_atr(close_m1, ro_m1, ratr_m1_tf)
        bb_lvl, bb_d = _nearest_queue_dist_atr(close_m1, bb_m1, ratr_m1_tf)
        rb_lvl, rb_d = _nearest_queue_dist_atr(close_m1, rb_m1, ratr_m1_tf)

        scopes[name] = {
            "open": _broadcast_htf_to_m1(r["open"], seal, n_m1, fill_value=open_m1[0]),
            "high": _broadcast_htf_to_m1(r["high"], seal, n_m1, fill_value=high_m1[0]),
            "low": _broadcast_htf_to_m1(r["low"], seal, n_m1, fill_value=low_m1[0]),
            "close": _broadcast_htf_to_m1(r["close"], seal, n_m1, fill_value=close_m1[0]),
            "ratr": ratr_m1_tf,
            "drift": _broadcast_htf_to_m1(drift_h, seal, n_m1, fill_value=0.0),
            "closed_mask": closed_mask,
            "om14_buy": _broadcast_htf_to_m1(om_h["om14_buy"], seal, n_m1, fill_value=1.0),
            "om14_sell": _broadcast_htf_to_m1(om_h["om14_sell"], seal, n_m1, fill_value=1.0),
            "c3r_buy": _broadcast_htf_to_m1(om_h["c3r_buy"], seal, n_m1, fill_value=0.5),
            "c3r_sell": _broadcast_htf_to_m1(om_h["c3r_sell"], seal, n_m1, fill_value=0.5),
            "bull_orig": bo_m1, "bear_orig": ro_m1, "bull_brk": bb_m1, "bear_brk": rb_m1,
            "nearest_bull_orig": bo_lvl, "bull_orig_dist_atr": bo_d,
            "nearest_bear_orig": ro_lvl, "bear_orig_dist_atr": ro_d,
            "nearest_bull_brk": bb_lvl, "bull_brk_dist_atr": bb_d,
            "nearest_bear_brk": rb_lvl, "bear_brk_dist_atr": rb_d,
        }

    m15_r = htf_raw["M15"]
    vp_raw = {
        "16h": compute_causal_vp36(m15_r["high"], m15_r["low"], m15_r["close"], m15_r["volume"], m15_r["ratr"], 64),
        "40h": compute_causal_vp36(m15_r["high"], m15_r["low"], m15_r["close"], m15_r["volume"], m15_r["ratr"], 160),
        "H4": compute_causal_vp36(m15_r["high"], m15_r["low"], m15_r["close"], m15_r["volume"], m15_r["ratr"], 16),
    }
    vp_m1: dict[str, dict[str, NDArray[np.float64]]] = {}
    for horizon_key, vd in vp_raw.items():
        vp_m1[horizon_key] = {
            k: _broadcast_htf_to_m1(v, m15_r["seal_idx"], n_m1, fill_value=close_m1[0] if "air" not in k else 0.5)
            for k, v in vd.items()
        }

    grid = compute_institutional_grid(close_m1, scopes["M15"]["ratr"])

    # 1) phi_disp (g_exp) & Pre-OOS median theta_exp
    disp_raw = (
        0.45 * (scopes["M5"]["ratr"] / np.maximum(_rolling_median_1d(scopes["M5"]["ratr"], 120), 1e-4))
        + 0.35 * (scopes["M15"]["ratr"] / np.maximum(_rolling_median_1d(scopes["M15"]["ratr"], 240), 1e-4))
        + 0.20 * (scopes["H1"]["ratr"] / np.maximum(_rolling_median_1d(scopes["H1"]["ratr"], 360), 1e-4))
    )
    phi_disp, _, _ = fit_pre_oos_ramp(disp_raw, n_pre_clamped, q_low=0.18, q_high=0.82)
    theta_exp = float(np.median(phi_disp[:n_pre_clamped]))

    # 2) phi_air (LVN runway along TP trajectory)
    air_buy_raw = 0.55 * vp_m1["16h"]["air_up"] + 0.45 * vp_m1["40h"]["air_up"]
    air_sell_raw = 0.55 * vp_m1["16h"]["air_dn"] + 0.45 * vp_m1["40h"]["air_dn"]
    phi_air_buy, _, _ = fit_pre_oos_ramp(air_buy_raw, n_pre_clamped, q_low=0.20, q_high=0.85)
    phi_air_sell, _, _ = fit_pre_oos_ramp(air_sell_raw, n_pre_clamped, q_low=0.20, q_high=0.85)

    # 3) phi_align (6-feature Planetary Ridge Tensor fitted strictly inside Pre-OOS)
    vp_posture = np.clip((close_m1 - vp_m1["40h"]["poc"]) / np.maximum(scopes["H1"]["ratr"], 1e-4), -3.0, 3.0)
    feat_mat = np.column_stack([
        scopes["M5"]["drift"], scopes["M15"]["drift"], scopes["H1"]["drift"],
        scopes["H4"]["drift"], scopes["D1"]["drift"], vp_posture,
    ])
    horizon_m1 = 60
    fit_end = max(64, n_pre_clamped - horizon_m1)
    x_fit = np.nan_to_num(feat_mat[:fit_end], nan=0.0)
    y_fit = np.clip(
        (close_m1[horizon_m1 : fit_end + horizon_m1] - close_m1[:fit_end])
        / np.maximum(scopes["H1"]["ratr"][:fit_end], 1e-4),
        -4.0,
        4.0,
    )
    ridge_w = np.linalg.solve(x_fit.T @ x_fit + 250.0 * np.eye(6), x_fit.T @ y_fit)
    ridge_pred = np.nan_to_num(feat_mat, nan=0.0) @ ridge_w
    sign_conc = np.mean(np.sign(np.nan_to_num(feat_mat, nan=0.0)), axis=1)
    align_score = 0.55 * (ridge_pred / (np.std(ridge_pred[:n_pre_clamped]) + 1e-6)) + 0.45 * sign_conc
    phi_align_buy, _, _ = fit_pre_oos_ramp(align_score, n_pre_clamped, q_low=0.18, q_high=0.82)
    phi_align_sell, _, _ = fit_pre_oos_ramp(-align_score, n_pre_clamped, q_low=0.18, q_high=0.82)

    # 4) Scope-level phi_loc & phi_decay for M3, M5, M10, M15 + top-level defaults
    atr_ref = scopes["M15"]["ratr"]
    val40_d = np.abs(close_m1 - vp_m1["40h"]["val"]) / np.maximum(atr_ref, 1e-4)
    vah40_d = np.abs(close_m1 - vp_m1["40h"]["vah"]) / np.maximum(atr_ref, 1e-4)
    h4_sh_b = np.minimum(np.abs(close_m1 - vp_m1["H4"]["val"]), np.abs(close_m1 - vp_m1["H4"]["poc"])) / np.maximum(atr_ref, 1e-4)
    h4_sh_s = np.minimum(np.abs(close_m1 - vp_m1["H4"]["vah"]), np.abs(close_m1 - vp_m1["H4"]["poc"])) / np.maximum(atr_ref, 1e-4)
    h1_b_d = np.minimum(scopes["H1"]["bull_orig_dist_atr"], scopes["H1"]["bull_brk_dist_atr"])
    h1_s_d = np.minimum(scopes["H1"]["bear_orig_dist_atr"], scopes["H1"]["bear_brk_dist_atr"])

    for sc_name in ("M3", "M5", "M10", "M15"):
        sc = scopes[sc_name]
        sc_b_d = np.minimum(sc["bull_orig_dist_atr"], sc["bull_brk_dist_atr"])
        sc_s_d = np.minimum(sc["bear_orig_dist_atr"], sc["bear_brk_dist_atr"])
        loc_b_raw = (
            0.30 * np.exp(-0.75 * sc_b_d)
            + 0.25 * np.exp(-0.65 * h1_b_d)
            + 0.25 * np.exp(-0.70 * np.minimum(val40_d, h4_sh_b))
            + 0.20 * grid["grid_confluence"]
        )
        loc_s_raw = (
            0.30 * np.exp(-0.75 * sc_s_d)
            + 0.25 * np.exp(-0.65 * h1_s_d)
            + 0.25 * np.exp(-0.70 * np.minimum(vah40_d, h4_sh_s))
            + 0.20 * grid["grid_confluence"]
        )
        dec_b_raw = 0.65 * sc["om14_buy"] + 0.35 * sc["c3r_buy"]
        dec_s_raw = 0.65 * sc["om14_sell"] + 0.35 * sc["c3r_sell"]
        sc["phi_loc_buy"], _, _ = fit_pre_oos_ramp(loc_b_raw, n_pre_clamped, q_low=0.20, q_high=0.88)
        sc["phi_loc_sell"], _, _ = fit_pre_oos_ramp(loc_s_raw, n_pre_clamped, q_low=0.20, q_high=0.88)
        sc["phi_decay_buy"], _, _ = fit_pre_oos_ramp(dec_b_raw, n_pre_clamped, q_low=0.20, q_high=0.85)
        sc["phi_decay_sell"], _, _ = fit_pre_oos_ramp(dec_s_raw, n_pre_clamped, q_low=0.20, q_high=0.85)

    bus = {
        "n_bars": n_m1,
        "n_pre": n_pre_clamped,
        "ts_ns": ts_ns,
        "open": open_m1,
        "high": high_m1,
        "low": low_m1,
        "close": close_m1,
        "volume": vol_m1,
        "spread": spread_m1,
        "ratr_m1": ratr_m1,
        "theta_exp": theta_exp,
        "ridge_weights": ridge_w,
        "phi_loc_buy": scopes["M15"]["phi_loc_buy"],
        "phi_loc_sell": scopes["M15"]["phi_loc_sell"],
        "phi_disp": phi_disp,
        "phi_decay_buy": scopes["M15"]["phi_decay_buy"],
        "phi_decay_sell": scopes["M15"]["phi_decay_sell"],
        "phi_air_buy": phi_air_buy,
        "phi_air_sell": phi_air_sell,
        "phi_align_buy": phi_align_buy,
        "phi_align_sell": phi_align_sell,
        "vp36": vp_m1,
        "grid": grid,
        "scopes": scopes,
    }
    return _freeze_obj(bus)


# ============================================================================
# Z14 PART 2 OF 3: 8 STATELESS ASYMMETRIC MODULES & MODULE_REGISTRY
# (Concatenate directly below Part 1; Zero-EMA, Strictly Causal, Unlock-Free)
# ============================================================================


def _shift_1d(arr: NDArray[np.float64], lag: int = 1, fill: float = np.nan) -> NDArray[np.float64]:
    n = arr.shape[0]
    out = np.full(n, fill, dtype=np.float64)
    if 0 < lag < n:
        out[lag:] = arr[:-lag]
    elif lag <= 0:
        return arr.copy()
    return out


def _causal_roll_min(arr: NDArray[np.float64], window: int) -> NDArray[np.float64]:
    n = arr.shape[0]
    if n == 0:
        return np.empty(0, dtype=np.float64)
    w = max(2, min(window, n))
    padded = np.empty(n + w - 1, dtype=np.float64)
    padded[: w - 1] = arr[0]
    padded[w - 1 :] = arr
    return np.min(sliding_window_view(padded, w), axis=1)


def _causal_roll_max(arr: NDArray[np.float64], window: int) -> NDArray[np.float64]:
    n = arr.shape[0]
    if n == 0:
        return np.empty(0, dtype=np.float64)
    w = max(2, min(window, n))
    padded = np.empty(n + w - 1, dtype=np.float64)
    padded[: w - 1] = arr[0]
    padded[w - 1 :] = arr
    return np.max(sliding_window_view(padded, w), axis=1)


def calibrate_module_tau_pre_oos(
    cand_bars: NDArray[np.int64],
    cand_energy: NDArray[np.float64],
    n_pre: int,
    spec: ModuleSpec,
) -> float:
    """Calibrate soft-energy threshold tau_m strictly inside Pre-OOS [0:n_pre)."""
    pre_mask = cand_bars < n_pre
    bars_pre = cand_bars[pre_mask]
    ener_pre = cand_energy[pre_mask]
    if bars_pre.size == 0:
        return spec.default_tau

    tau_lo = max(0.44, spec.default_tau - 0.12)
    tau_hi = min(0.88, spec.default_tau + 0.18)
    cooldown = spec.cooldown_bars
    target = spec.target_pre_trades

    def _count_spaced(tau_val: float) -> int:
        cnt = 0
        last_bar = -1_000_000_000
        for b_idx, e_val in zip(bars_pre.tolist(), ener_pre.tolist()):
            if e_val >= tau_val and (b_idx - last_bar) >= cooldown:
                cnt += 1
                last_bar = b_idx
        return cnt

    if _count_spaced(tau_lo) <= target:
        return tau_lo
    if _count_spaced(tau_hi) >= target:
        return tau_hi

    lo, hi = tau_lo, tau_hi
    best_tau = spec.default_tau
    best_err = 1_000_000_000
    for _ in range(18):
        mid = 0.5 * (lo + hi)
        c_mid = _count_spaced(mid)
        err = abs(c_mid - target)
        if err < best_err:
            best_err = err
            best_tau = mid
        if c_mid > target:
            lo = mid
        elif c_mid < target:
            hi = mid
        else:
            return float(mid)
    return float(best_tau)


def _compile_stateless_module_intents(
    bus: Mapping[str, Any],
    n_pre: int,
    spec: ModuleSpec,
    seal_idx: NDArray[np.int64],
    buy_cond: NDArray[np.bool_],
    sell_cond: NDArray[np.bool_],
    loc_buy_anchor_dist: NDArray[np.float64],
    loc_sell_anchor_dist: NDArray[np.float64],
    sl_anchor_buy: NDArray[np.float64],
    sl_anchor_sell: NDArray[np.float64],
    buy_tag: str,
    sell_tag: str,
    invert_disp_for_energy: bool = False,
) -> list[ModuleIntent]:
    k = seal_idx.shape[0]
    if k == 0:
        return []

    n_pre_k = int(np.searchsorted(seal_idx, n_pre, side="left"))
    warmup_m1 = min(2400, max(60, n_pre // 15))
    warm_mask = seal_idx >= warmup_m1

    sc = bus["scopes"][spec.scope]
    loc_b_spec, _, _ = fit_pre_oos_ramp(
        np.exp(-0.80 * np.maximum(loc_buy_anchor_dist, 0.0)),
        max(16, n_pre_k),
        q_low=0.15,
        q_high=0.88,
    )
    loc_s_spec, _, _ = fit_pre_oos_ramp(
        np.exp(-0.80 * np.maximum(loc_sell_anchor_dist, 0.0)),
        max(16, n_pre_k),
        q_low=0.15,
        q_high=0.88,
    )

    phi_loc_b = 0.55 * loc_b_spec + 0.45 * sc["phi_loc_buy"][seal_idx]
    phi_loc_s = 0.55 * loc_s_spec + 0.45 * sc["phi_loc_sell"][seal_idx]
    g_exp_arr = bus["phi_disp"][seal_idx]
    phi_disp_e = (1.0 - g_exp_arr) if invert_disp_for_energy else g_exp_arr
    phi_dec_b = sc["phi_decay_buy"][seal_idx]
    phi_dec_s = sc["phi_decay_sell"][seal_idx]
    phi_air_b = bus["phi_air_buy"][seal_idx]
    phi_air_s = bus["phi_air_sell"][seal_idx]
    phi_aln_b = bus["phi_align_buy"][seal_idx]
    phi_aln_s = bus["phi_align_sell"][seal_idx]

    w_loc, w_disp, w_dec, w_air, w_aln = spec.weights
    e_buy = w_loc * phi_loc_b + w_disp * phi_disp_e + w_dec * phi_dec_b + w_air * phi_air_b + w_aln * phi_aln_b
    e_sell = w_loc * phi_loc_s + w_disp * phi_disp_e + w_dec * phi_dec_s + w_air * phi_air_s + w_aln * phi_aln_s

    b_ok = buy_cond & warm_mask
    s_ok = sell_cond & warm_mask
    both = b_ok & s_ok
    if np.any(both):
        b_ok = np.where(both, e_buy >= e_sell, b_ok)
        s_ok = np.where(both, e_sell > e_buy, s_ok)

    active = b_ok | s_ok
    cand_pos = np.flatnonzero(active)
    if cand_pos.size == 0:
        return []

    cand_bars = seal_idx[cand_pos]
    cand_is_buy = b_ok[cand_pos]
    cand_energy = np.where(cand_is_buy, e_buy[cand_pos], e_sell[cand_pos])

    tau_m = calibrate_module_tau_pre_oos(cand_bars, cand_energy, n_pre, spec)

    close_m1 = bus["close"]
    ratr_tf = sc["ratr"][seal_idx]
    intents: list[ModuleIntent] = []
    last_fire_bar = -1_000_000_000
    cooldown = spec.cooldown_bars

    for pos, b_idx, is_buy, ener in zip(
        cand_pos.tolist(), cand_bars.tolist(), cand_is_buy.tolist(), cand_energy.tolist()
    ):
        if ener < tau_m or (b_idx - last_fire_bar) < cooldown:
            continue
        last_fire_bar = b_idx
        entry = float(close_m1[b_idx])
        atr_here = float(ratr_tf[pos])
        dyn_min_sl = max(spec.min_sl_pts, 0.55 * atr_here)
        dyn_max_sl = max(spec.max_sl_pts, 2.80 * atr_here)

        if is_buy:
            side = 1
            raw_sl = min(float(sl_anchor_buy[pos]), entry - spec.sl_atr_mult * atr_here)
            risk_pts = float(np.clip(entry - raw_sl, dyn_min_sl, dyn_max_sl))
            sl_px = entry - risk_pts
            p_vec = (
                float(phi_loc_b[pos]),
                float(phi_disp_e[pos]),
                float(phi_dec_b[pos]),
                float(phi_air_b[pos]),
                float(phi_aln_b[pos]),
            )
            tag = buy_tag
        else:
            side = -1
            raw_sl = max(float(sl_anchor_sell[pos]), entry + spec.sl_atr_mult * atr_here)
            risk_pts = float(np.clip(raw_sl - entry, dyn_min_sl, dyn_max_sl))
            sl_px = entry + risk_pts
            p_vec = (
                float(phi_loc_s[pos]),
                float(phi_disp_e[pos]),
                float(phi_dec_s[pos]),
                float(phi_air_s[pos]),
                float(phi_aln_s[pos]),
            )
            tag = sell_tag

        intents.append(
            ModuleIntent(
                module_id=spec.module_id,
                role=spec.role,
                scope=spec.scope,
                bar_idx=b_idx,
                side=side,
                entry_price=entry,
                sl_price=sl_px,
                risk_pts=risk_pts,
                energy=float(ener),
                tau=tau_m,
                g_exp=float(g_exp_arr[pos]),
                phi_vec=p_vec,
                reason_tag=tag,
            )
        )
    return intents


# ----------------------------------------------------------------------------
# P-BRANCH MODULES (4 CORES)
# ----------------------------------------------------------------------------


def eval_c2_vp36_macro_val(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M10"]
    seal = np.flatnonzero(sc["closed_mask"])
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]
    vp40 = bus["vp36"]["40h"]
    val40, vah40, poc40 = vp40["val"][seal], vp40["vah"][seal], vp40["poc"][seal]
    air_dn = vp40["air_dn"][seal]

    prev_l = _shift_1d(l, 1, fill=l[0])
    prev_h = _shift_1d(h, 1, fill=h[0])
    hi_3 = _causal_roll_max(h, 3)
    lo_3 = _causal_roll_min(l, 3)

    # BUY: 36h/40h VAL sweep-reclaim with upside room toward POC
    buy_cond = (
        (np.minimum(l, prev_l) <= val40 + 0.35 * atr)
        & (c > val40 + 0.04 * atr)
        & (c > o)
        & (c < poc40 + 0.15 * atr)
    )
    # SELL: VAH failed-reclaim breaking prior M10 low into LVN air-pocket
    sell_cond = (
        (hi_3 >= vah40 - 0.30 * atr)
        & (c < vah40 - 0.08 * atr)
        & (c < o)
        & (c < prev_l)
        & (air_dn >= 0.42)
    )

    d_buy = np.abs(c - val40) / np.maximum(atr, 1e-4)
    d_sell = np.abs(c - vah40) / np.maximum(atr, 1e-4)
    sl_b = lo_3 - 0.35 * atr
    sl_s = hi_3 + 0.35 * atr
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell, sl_b, sl_s,
        "VP40_VAL_SWEEP_RECLAIM", "VP40_VAH_FAIL_RECLAIM_LVN",
    )


def eval_c3_lvn_expansion(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M5"]
    seal = np.flatnonzero(sc["closed_mask"])
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]
    vp16 = bus["vp36"]["16h"]
    poc16, val16 = vp16["poc"][seal], vp16["val"][seal]
    lvn_bl, lvn_ab = vp16["lvn_below"][seal], vp16["lvn_above"][seal]
    air_up, air_dn = vp16["air_up"][seal], vp16["air_dn"][seal]

    prev_h = _shift_1d(h, 1, fill=h[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    prev_c = _shift_1d(c, 1, fill=c[0])
    lo_3 = _causal_roll_min(l, 3)
    hi_3 = _causal_roll_max(h, 3)

    step_anchor_b = np.where(c >= poc16, poc16, lvn_bl)
    # BUY: LVN / POC step-hold expansion upward
    buy_cond = (
        (lo_3 <= step_anchor_b + 0.45 * atr)
        & (c > step_anchor_b + 0.12 * atr)
        & (c > o)
        & (c > prev_h)
        & (air_up >= 0.48)
    )
    shelf_s = np.where(prev_c <= val16 + 0.25 * atr, val16, poc16)
    # SELL: Shelf-break flush into LVN pocket below
    sell_cond = (
        (hi_3 >= shelf_s - 0.30 * atr)
        & (c < shelf_s - 0.15 * atr)
        & (c < o)
        & (c < prev_l)
        & (air_dn >= 0.50)
    )

    d_buy = np.minimum(np.abs(c - step_anchor_b), np.abs(c - lvn_ab)) / np.maximum(atr, 1e-4)
    d_sell = np.abs(c - shelf_s) / np.maximum(atr, 1e-4)
    sl_b = lo_3 - 0.30 * atr
    sl_s = hi_3 + 0.30 * atr
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell, sl_b, sl_s,
        "LVN16_STEP_HOLD_EXP", "SHELF_BREAK_LVN_FLUSH",
    )


def eval_c8_polarity_flip(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M15"]
    h1 = bus["scopes"]["H1"]
    seal = np.flatnonzero(sc["closed_mask"])
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]
    bull_brk = h1["nearest_bull_brk"][seal]
    bear_brk = h1["nearest_bear_brk"][seal]

    prev_c = _shift_1d(c, 1, fill=c[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    lo_2 = _causal_roll_min(l, 2)
    hi_2 = _causal_roll_max(h, 2)
    rng = np.maximum(h - l, 1e-4)
    lower_wick = (np.minimum(o, c) - l) / rng

    # BUY: Retest of flipped H1 bull breaker from above + hold
    buy_cond = (
        np.isfinite(bull_brk)
        & (lo_2 <= bull_brk + 0.50 * atr)
        & (c >= bull_brk + 0.06 * atr)
        & ((c > o) | (lower_wick >= 0.38))
        & (c > prev_c)
    )
    # SELL: Broken H1 support failed-retest from below + breakdown
    sell_cond = (
        np.isfinite(bear_brk)
        & (hi_2 >= bear_brk - 0.50 * atr)
        & (c <= bear_brk - 0.08 * atr)
        & (c < o)
        & (c < prev_l)
    )

    d_buy = h1["bull_brk_dist_atr"][seal]
    d_sell = h1["bear_brk_dist_atr"][seal]
    sl_b = np.minimum(lo_2, bull_brk) - 0.35 * atr
    sl_s = np.maximum(hi_2, bear_brk) + 0.35 * atr
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell, sl_b, sl_s,
        "H1_POLARITY_FLIP_HOLD", "H1_BROKEN_SUPP_FAIL_RETEST",
    )


def eval_a1_h1_fractal_conf(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M15"]
    h1 = bus["scopes"]["H1"]
    seal = np.flatnonzero(sc["closed_mask"])
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]
    bull_orig = h1["nearest_bull_orig"][seal]
    bear_orig = h1["nearest_bear_orig"][seal]
    bear_brk = h1["nearest_bear_brk"][seal]

    prev_h = _shift_1d(h, 1, fill=h[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    lo_4 = _shift_1d(_causal_roll_min(l, 3), 1, fill=l[0])
    hi_4 = _shift_1d(_causal_roll_max(h, 3), 1, fill=h[0])

    # BUY: H1 fractal origin sweep + M15 higher-low structural confirmation
    buy_cond = (
        np.isfinite(bull_orig)
        & (lo_4 <= bull_orig + 0.45 * atr)
        & (l > lo_4)
        & (c > bull_orig + 0.05 * atr)
        & (c > o)
        & (c > prev_h)
    )
    sell_anchor = np.where(np.isfinite(bear_brk) & (np.abs(c - bear_brk) < np.abs(c - bear_orig)), bear_brk, bear_orig)
    # SELL: H1 break / origin test + M15 lower-high failed-reclaim
    sell_cond = (
        np.isfinite(sell_anchor)
        & (hi_4 >= sell_anchor - 0.45 * atr)
        & (h < hi_4)
        & (c < sell_anchor - 0.06 * atr)
        & (c < o)
        & (c < prev_l)
    )

    d_buy = h1["bull_orig_dist_atr"][seal]
    d_sell = np.minimum(h1["bear_orig_dist_atr"][seal], h1["bear_brk_dist_atr"][seal])
    sl_b = np.minimum(lo_4, l) - 0.30 * atr
    sl_s = np.maximum(hi_4, h) + 0.30 * atr
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell, sl_b, sl_s,
        "H1_SWEEP_M15_HL_CONF", "H1_BREAK_M15_FAIL_RECLAIM",
    )


# ----------------------------------------------------------------------------
# E-BRANCH MODULES (4 CORES)
# ----------------------------------------------------------------------------


def eval_c4_lowvol_grind(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M5"]
    h1_drift = bus["scopes"]["H1"]["drift"]
    m15_drift = bus["scopes"]["M15"]["drift"]
    seal = np.flatnonzero(sc["closed_mask"])
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]
    d_h1, d_m15 = h1_drift[seal], m15_drift[seal]

    bull_orig = sc["nearest_bull_orig"][seal]
    bear_brk = sc["nearest_bear_brk"][seal]
    poc16 = bus["vp36"]["16h"]["poc"][seal]

    prev_c = _shift_1d(c, 1, fill=c[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    lo_3 = _causal_roll_min(l, 3)
    hi_3 = _causal_roll_max(h, 3)
    rng = h - l
    compressed = rng <= 1.40 * atr

    pullback_b = np.where(np.isfinite(bull_orig), bull_orig, poc16)
    # BUY: Low-vol compression pullback hold inside steady upward drift
    buy_cond = (
        compressed
        & (d_h1 > 0.12)
        & (d_m15 > -0.05)
        & (lo_3 <= pullback_b + 0.50 * atr)
        & (c >= pullback_b)
        & (c > o)
        & (c > prev_c)
    )
    floor_s = np.where(np.isfinite(bear_brk), bear_brk, _shift_1d(_causal_roll_min(l, 8), 2, fill=l[0]))
    # SELL: Compression floor snap + failed micro-retest
    sell_cond = (
        compressed
        & (d_h1 < -0.12)
        & (d_m15 < 0.05)
        & (hi_3 >= floor_s - 0.40 * atr)
        & (c < floor_s - 0.05 * atr)
        & (c < o)
        & (c < prev_l)
    )

    d_buy = np.abs(c - pullback_b) / np.maximum(atr, 1e-4)
    d_sell = np.abs(c - floor_s) / np.maximum(atr, 1e-4)
    sl_b = lo_3 - 0.35 * atr
    sl_s = hi_3 + 0.35 * atr
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell, sl_b, sl_s,
        "LOWVOL_GRIND_PULLBACK_HOLD", "LOWVOL_FLOOR_SNAP_RETEST_FAIL",
        invert_disp_for_energy=True,
    )


def eval_c5_liq_pool_sweep(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M3"]
    seal = np.flatnonzero(sc["closed_mask"])
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]

    prev_h = _shift_1d(h, 1, fill=h[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    prev2_l = _shift_1d(l, 2, fill=l[0])
    pool_lo = _shift_1d(_causal_roll_min(l, 12), 2, fill=l[0])
    pool_hi = _shift_1d(_causal_roll_max(h, 12), 3, fill=h[0])
    lo_2 = _causal_roll_min(l, 2)
    hi_3 = _causal_roll_max(h, 3)

    # BUY: Liquidity pool low sweep + decisive M3 reclaim
    buy_cond = (
        (lo_2 < pool_lo - 0.04 * atr)
        & (c > pool_lo + 0.06 * atr)
        & (c > o)
        & (c > prev_h)
    )
    # SELL: Liquidity high sweep within last 3 bars + confirmed M3 structure break
    sell_cond = (
        (hi_3 > pool_hi + 0.04 * atr)
        & (c < pool_hi - 0.08 * atr)
        & (c < np.minimum(prev_l, prev2_l))
        & (c < o)
    )

    d_buy = np.abs(c - pool_lo) / np.maximum(atr, 1e-4)
    d_sell = np.abs(c - pool_hi) / np.maximum(atr, 1e-4)
    sl_b = lo_2 - 0.40 * atr
    sl_s = hi_3 + 0.40 * atr
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell, sl_b, sl_s,
        "LIQ_POOL_SWEEP_RECLAIM", "LIQ_SWEEP_M3_STRUCT_BREAK",
    )


def eval_a2_grid25_h4_shelf(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M5"]
    seal = np.flatnonzero(sc["closed_mask"])
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]

    grid_conf = bus["grid"]["grid_confluence"][seal]
    vp_h4 = bus["vp36"]["H4"]
    val_h4, poc_h4, vah_h4 = vp_h4["val"][seal], vp_h4["poc"][seal], vp_h4["vah"][seal]

    prev_h = _shift_1d(h, 1, fill=h[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    lo_3 = _causal_roll_min(l, 3)
    hi_3 = _causal_roll_max(h, 3)

    shelf_b = np.where(np.abs(c - val_h4) <= np.abs(c - poc_h4), val_h4, poc_h4)
    shelf_s = np.where(np.abs(c - vah_h4) <= np.abs(c - poc_h4), vah_h4, poc_h4)

    # BUY: $25/$10 Grid confluence + H4 VP shelf bounce
    buy_cond = (
        (grid_conf >= 0.40)
        & (lo_3 <= shelf_b + 0.40 * atr)
        & (c > shelf_b + 0.05 * atr)
        & (c > o)
        & (c > prev_h)
    )
    # SELL: $25/$10 Grid confluence + H4 shelf crack & reject
    sell_cond = (
        (grid_conf >= 0.40)
        & (hi_3 >= shelf_s - 0.40 * atr)
        & (c < shelf_s - 0.08 * atr)
        & (c < o)
        & (c < prev_l)
    )

    d_buy = (np.abs(c - shelf_b) / np.maximum(atr, 1e-4)) * (1.15 - 0.50 * grid_conf)
    d_sell = (np.abs(c - shelf_s) / np.maximum(atr, 1e-4)) * (1.15 - 0.50 * grid_conf)
    sl_b = lo_3 - 0.35 * atr
    sl_s = hi_3 + 0.35 * atr
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell, sl_b, sl_s,
        "GRID25_H4_SHELF_BOUNCE", "GRID25_H4_SHELF_CRACK_REJECT",
    )


def eval_a3_decay_wall_rev(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M10"]
    h1 = bus["scopes"]["H1"]
    seal = np.flatnonzero(sc["closed_mask"])
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]

    vp40 = bus["vp36"]["40h"]
    val40, vah40 = vp40["val"][seal], vp40["vah"][seal]
    h1_bo = h1["nearest_bull_orig"][seal]
    h1_ro = h1["nearest_bear_orig"][seal]

    prev_h = _shift_1d(h, 1, fill=h[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    lo_3 = _causal_roll_min(l, 3)
    hi_3 = _causal_roll_max(h, 3)

    wall_b = np.where(np.isfinite(h1_bo) & (np.abs(c - h1_bo) < np.abs(c - val40)), h1_bo, val40)
    wall_s = np.where(np.isfinite(h1_ro) & (np.abs(c - h1_ro) < np.abs(c - vah40)), h1_ro, vah40)

    # BUY: Exhausted sell climax absorbed at H1/40h wall (soft om14 handled via 0.35 decay weight)
    buy_cond = (
        (lo_3 <= wall_b + 0.55 * atr)
        & (c > wall_b + 0.04 * atr)
        & (c > o)
        & (c >= prev_h - 0.08 * atr)
    )
    # SELL: Rally exhaustion at H1/40h wall + confirmed M10 structural break
    sell_cond = (
        (hi_3 >= wall_s - 0.55 * atr)
        & (c < wall_s - 0.08 * atr)
        & (c < o)
        & (c < prev_l)
    )

    d_buy = np.abs(c - wall_b) / np.maximum(atr, 1e-4)
    d_sell = np.abs(c - wall_s) / np.maximum(atr, 1e-4)
    sl_b = lo_3 - 0.35 * atr
    sl_s = hi_3 + 0.35 * atr
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell, sl_b, sl_s,
        "DECAY_SELL_WALL_ABSORB", "DECAY_BUY_WALL_M10_BREAK",
    )


def _bind_eval(
    fn: Callable[[Mapping[str, Any], int, ModuleSpec], list[ModuleIntent]],
    spec_proto: ModuleSpec,
) -> ModuleSpec:
    return ModuleSpec(
        module_id=spec_proto.module_id,
        role=spec_proto.role,
        scope=spec_proto.scope,
        weights=spec_proto.weights,
        target_pre_trades=spec_proto.target_pre_trades,
        default_tau=spec_proto.default_tau,
        sl_atr_mult=spec_proto.sl_atr_mult,
        min_sl_pts=spec_proto.min_sl_pts,
        max_sl_pts=spec_proto.max_sl_pts,
        cooldown_bars=spec_proto.cooldown_bars,
        eval_fn=lambda bus, n_pre, _s=spec_proto, _f=fn: _f(bus, n_pre, _s),
    )


MODULE_REGISTRY: Mapping[str, ModuleSpec] = MappingProxyType(
    {
        s.module_id: s
        for s in (
            _bind_eval(
                eval_c2_vp36_macro_val,
                ModuleSpec(
                    module_id="C2_VP36_MACRO_VAL",
                    role="P",
                    scope="M10",
                    weights=(0.35, 0.10, 0.20, 0.20, 0.15),
                    target_pre_trades=26,
                    default_tau=0.58,
                    sl_atr_mult=1.35,
                    min_sl_pts=3.0,
                    max_sl_pts=16.0,
                    cooldown_bars=240,
                ),
            ),
            _bind_eval(
                eval_c3_lvn_expansion,
                ModuleSpec(
                    module_id="C3_LVN_EXPANSION",
                    role="P",
                    scope="M5",
                    weights=(0.20, 0.30, 0.05, 0.30, 0.15),
                    target_pre_trades=30,
                    default_tau=0.56,
                    sl_atr_mult=1.30,
                    min_sl_pts=2.6,
                    max_sl_pts=14.0,
                    cooldown_bars=180,
                ),
            ),
            _bind_eval(
                eval_c8_polarity_flip,
                ModuleSpec(
                    module_id="C8_POLARITY_FLIP",
                    role="P",
                    scope="M15",
                    weights=(0.35, 0.25, 0.05, 0.15, 0.20),
                    target_pre_trades=26,
                    default_tau=0.62,
                    sl_atr_mult=1.35,
                    min_sl_pts=3.2,
                    max_sl_pts=18.0,
                    cooldown_bars=300,
                ),
            ),
            _bind_eval(
                eval_a1_h1_fractal_conf,
                ModuleSpec(
                    module_id="A1_H1_FRACTAL_CONF",
                    role="P",
                    scope="M15",
                    weights=(0.30, 0.20, 0.25, 0.05, 0.20),
                    target_pre_trades=26,
                    default_tau=0.64,
                    sl_atr_mult=1.40,
                    min_sl_pts=3.2,
                    max_sl_pts=18.0,
                    cooldown_bars=300,
                ),
            ),
            _bind_eval(
                eval_c4_lowvol_grind,
                ModuleSpec(
                    module_id="C4_LOWVOL_GRIND",
                    role="E",
                    scope="M5",
                    weights=(0.35, 0.15, 0.20, 0.05, 0.25),
                    target_pre_trades=40,
                    default_tau=0.60,
                    sl_atr_mult=1.25,
                    min_sl_pts=2.4,
                    max_sl_pts=12.0,
                    cooldown_bars=150,
                ),
            ),
            _bind_eval(
                eval_c5_liq_pool_sweep,
                ModuleSpec(
                    module_id="C5_LIQ_POOL_SWEEP",
                    role="E",
                    scope="M3",
                    weights=(0.35, 0.05, 0.30, 0.15, 0.15),
                    target_pre_trades=34,
                    default_tau=0.62,
                    sl_atr_mult=1.30,
                    min_sl_pts=2.4,
                    max_sl_pts=11.0,
                    cooldown_bars=135,
                ),
            ),
            _bind_eval(
                eval_a2_grid25_h4_shelf,
                ModuleSpec(
                    module_id="A2_GRID25_H4_SHELF",
                    role="E",
                    scope="M5",
                    weights=(0.40, 0.05, 0.25, 0.15, 0.15),
                    target_pre_trades=30,
                    default_tau=0.60,
                    sl_atr_mult=1.30,
                    min_sl_pts=2.6,
                    max_sl_pts=13.0,
                    cooldown_bars=180,
                ),
            ),
            _bind_eval(
                eval_a3_decay_wall_rev,
                ModuleSpec(
                    module_id="A3_DECAY_WALL_REV",
                    role="E",
                    scope="M10",
                    weights=(0.30, 0.05, 0.35, 0.15, 0.15),
                    target_pre_trades=28,
                    default_tau=0.57,
                    sl_atr_mult=1.35,
                    min_sl_pts=2.8,
                    max_sl_pts=15.0,
                    cooldown_bars=210,
                ),
            ),
        )
    }
)


def evaluate_all_modules(
    bus: Mapping[str, Any],
    n_pre: int | None = None,
    registry: Mapping[str, ModuleSpec] = MODULE_REGISTRY,
) -> tuple[dict[str, list[ModuleIntent]], list[ModuleIntent], dict[str, float]]:
    """Run all 8 stateless modules independently (100% Unlock-Free True Parallel)."""
    eff_n_pre = int(bus["n_pre"]) if n_pre is None else int(n_pre)
    solo_by_module: dict[str, list[ModuleIntent]] = {}
    calibrated_taus: dict[str, float] = {}
    merged: list[ModuleIntent] = []

    for mod_id, spec in registry.items():
        if spec.eval_fn is None:
            raise ValueError(f"ModuleSpec {mod_id} has no bound eval_fn.")
        intents = spec.eval_fn(bus, eff_n_pre)
        solo_by_module[mod_id] = intents
        calibrated_taus[mod_id] = intents[0].tau if intents else spec.default_tau
        merged.extend(intents)

    merged.sort(key=lambda it: (it.bar_idx, it.module_id))
    return solo_by_module, merged, calibrated_taus


# ============================================================================
# Z14 PART 3 OF 3: DETERMINISTIC TICKET COMPILER, M1/STRESS SIMULATOR & S4 HUB
# (Concatenate directly below Part 2; Zero-EMA, Strictly Causal, Unlock-Free)
# ============================================================================

import time


@dataclass(slots=True, frozen=True)
class TradeSimResult:
    ticket: CopilotTicket
    exec_bar: int
    exit_bar: int
    hold_bars: int
    fill_price: float
    realized_r: float
    net_u: float
    hit_tp1: bool
    hit_tp2: bool
    stopped_initial_sl: bool
    stopped_cushion_sl: bool
    is_fast_sl_15m: bool


@dataclass(slots=True, frozen=True)
class SliceMetrics:
    label: str
    n_trades: int
    win_rate_pct: float
    expectancy_u: float
    net_u: float
    real_dd_u: float
    max_losing_streak: int
    mc99_dd_u: float
    romc: float
    fast_sl_15m_pct: float


@dataclass(slots=True, frozen=True)
class Z14AuditReport:
    runtime_sec: float
    n_bars: int
    n_pre: int
    s4_total_n: int
    solo_sum_n: int
    integrity_pass: bool
    zero_be_pass: bool
    cofire_pct: float
    fast_sl_15m_pct: float
    calibrated_taus: Mapping[str, float]
    pre_all: SliceMetrics
    pre_h1: SliceMetrics
    pre_h2: SliceMetrics
    pre_stress: SliceMetrics
    oos_all: SliceMetrics
    oos_stress: SliceMetrics
    p_pre: SliceMetrics
    p_oos: SliceMetrics
    e_pre: SliceMetrics
    e_oos: SliceMetrics
    buy_pre: SliceMetrics
    buy_h1_net: float
    buy_h2_net: float
    buy_oos: SliceMetrics
    sell_pre: SliceMetrics
    sell_h1_net: float
    sell_h2_net: float
    sell_oos: SliceMetrics
    solo_metrics: Mapping[str, tuple[SliceMetrics, SliceMetrics]]
    loop_audit: Mapping[str, str]
    tickets: tuple[CopilotTicket, ...]


def compile_copilot_tickets(
    bus: Mapping[str, Any],
    intents: list[ModuleIntent],
) -> list[CopilotTicket]:
    """
    Deterministic Entry Ticket Compiler + 100% Unlock-Free Outer Ring (w > 0 always).
    Decides FreeRatchet vs DownshiftClip causally AT ENTRY via g_exp vs Pre-OOS theta_exp.
    Zero 0.00R breakevens exist anywhere in Z14.
    """
    ts_ns = bus["ts_ns"]
    theta_exp = float(bus["theta_exp"])
    d_m15 = bus["scopes"]["M15"]["drift"]
    d_h1 = bus["scopes"]["H1"]["drift"]
    d_h4 = bus["scopes"]["H4"]["drift"]

    tickets: list[CopilotTicket] = []
    for seq_idx, it in enumerate(intents, start=1):
        b = it.bar_idx
        side = it.side
        entry = it.entry_price
        risk = max(it.risk_pts, 1e-4)

        if it.role == "P":
            if it.g_exp >= theta_exp:
                mode: TicketMode = "FREE_RATCHET"
                tp1_r = 1.30
                tp1_clip = 0.00
                cushion_r = -0.18
                tp2_r = 3.20
            else:
                mode = "DOWNSHIFT_CLIP"
                tp1_r = 1.30
                tp1_clip = 0.50
                cushion_r = -0.20
                tp2_r = 2.80
        else:
            mode = "ELASTIC_CASH60"
            tp1_r = 1.20
            tp1_clip = 0.60
            cushion_r = -0.15
            tp2_r = 2.20

        sl_px = entry - side * risk
        tp1_px = entry + side * tp1_r * risk
        cushion_sl_px = entry + side * cushion_r * risk
        tp2_px = entry + side * tp2_r * risk

        # L2 Prior-Shrunk Confluence Sizing: [0.85, 1.20]
        rel_excess = float(np.clip((it.energy - it.tau) / max(1.0 - it.tau, 1e-6), 0.0, 1.0))
        w_l2 = 0.85 + 0.35 * rel_excess

        # L3 Asymmetric Unlock-Free Thread Director: BUY [0.95, 1.15], SELL [0.70, 1.20]
        drift_comp = 0.45 * float(d_m15[b]) + 0.35 * float(d_h1[b]) + 0.20 * float(d_h4[b])
        if side == 1:
            up_ramp = float(np.clip(0.50 + 0.25 * drift_comp, 0.0, 1.0))
            w_l3 = 0.95 + 0.20 * up_ramp
        else:
            dn_ramp = float(np.clip(0.50 - 0.30 * drift_comp, 0.0, 1.0))
            w_l3 = 0.70 + 0.50 * dn_ramp

        # L4 Planetary Ridge Tensor Concordance: [0.85, 1.15]
        phi_align = float(np.clip(it.phi_vec[4], 0.0, 1.0))
        w_l4 = 0.85 + 0.30 * phi_align

        soft_size_u = float(np.clip(w_l2 * w_l3 * w_l4, 0.65, 1.35))

        tickets.append(
            CopilotTicket(
                ticket_id=f"Z14-{seq_idx:05d}",
                bar_idx=b,
                timestamp_ns=int(ts_ns[b]),
                module_id=it.module_id,
                role=it.role,
                scope=it.scope,
                side=side,
                mode=mode,
                entry_price=entry,
                sl_price=sl_px,
                tp1_price=tp1_px,
                tp1_clip_frac=tp1_clip,
                cushion_sl_price=cushion_sl_px,
                cushion_r=cushion_r,
                tp2_price=tp2_px,
                soft_size_u=soft_size_u,
                energy=it.energy,
                tau=it.tau,
                g_exp=it.g_exp,
                w_l2=w_l2,
                w_l3=w_l3,
                w_l4=w_l4,
                reason_tag=it.reason_tag,
            )
        )
    return tickets


def _normalize_spread_price(spread_raw: NDArray[np.float64], n_pre: int) -> NDArray[np.float64]:
    sample = spread_raw[: max(1, min(n_pre, spread_raw.shape[0]))]
    med = float(np.median(np.abs(sample))) if sample.size else 0.20
    # Convert MT5 integer points (e.g. 18 -> $0.18) automatically if needed
    scale = 0.01 if med > 2.5 else 1.0
    return np.clip(spread_raw * scale, 0.04, 2.50)


def simulate_tickets_m1(
    bus: Mapping[str, Any],
    tickets: list[CopilotTicket],
    stress: bool = False,
    use_soft_size: bool = True,
    max_hold_bars: int = 1440,
) -> list[TradeSimResult]:
    """
    Strictly Causal M1 Simulator with Worst-Case Intra-Bar SL-Before-TP Physics.
    stress=True applies +60s human execution delay (+1 M1 bar) and 1.5x spread.
    """
    n_bars = int(bus["n_bars"])
    n_pre = int(bus["n_pre"])
    open_m1 = bus["open"]
    high_m1 = bus["high"]
    low_m1 = bus["low"]
    close_m1 = bus["close"]
    spread_px = _normalize_spread_price(bus["spread"], n_pre)

    delay_bars = 1 if stress else 0
    spread_mult = 1.50 if stress else 1.00

    results: list[TradeSimResult] = []
    for tk in tickets:
        side = tk.side
        exec_bar = min(tk.bar_idx + 1 + delay_bars, n_bars - 1)
        end_bar = min(exec_bar + max_hold_bars, n_bars - 1)

        eff_spread = float(spread_px[exec_bar]) * spread_mult
        fill_px = float(open_m1[exec_bar]) + 0.5 * eff_spread * side
        base_risk = max(abs(tk.entry_price - tk.sl_price), 1e-4)

        # Keep structural anchors when delayed fill remains inside valid structural zone;
        # otherwise re-anchor the deterministic R-bracket at fill_px to avoid 0R/free-TP artifacts.
        dist_to_sl = side * (fill_px - tk.sl_price)
        dist_to_tp1 = side * (tk.tp1_price - fill_px)
        if (dist_to_sl >= 0.35 * base_risk) and (dist_to_tp1 >= 0.35 * base_risk):
            eff_sl = tk.sl_price
            actual_risk = max(dist_to_sl, 1e-4)
            eff_tp1 = tk.tp1_price
            eff_tp2 = tk.tp2_price
            eff_cushion = fill_px + side * tk.cushion_r * actual_risk
        else:
            actual_risk = base_risk
            tp1_r_nom = abs(tk.tp1_price - tk.entry_price) / base_risk
            tp2_r_nom = abs(tk.tp2_price - tk.entry_price) / base_risk
            eff_sl = fill_px - side * actual_risk
            eff_tp1 = fill_px + side * tp1_r_nom * actual_risk
            eff_cushion = fill_px + side * tk.cushion_r * actual_risk
            eff_tp2 = fill_px + side * tp2_r_nom * actual_risk

        exit_half_spr_r = (0.5 * eff_spread) / actual_risk
        hi_seg = high_m1[exec_bar : end_bar + 1]
        lo_seg = low_m1[exec_bar : end_bar + 1]
        m = hi_seg.shape[0]

        if side == 1:
            sl_hits = lo_seg <= eff_sl
            tp1_hits = hi_seg >= eff_tp1
        else:
            sl_hits = hi_seg >= eff_sl
            tp1_hits = lo_seg <= eff_tp1

        first_sl = int(np.argmax(sl_hits)) if np.any(sl_hits) else m
        first_tp1 = int(np.argmax(tp1_hits)) if np.any(tp1_hits) else m

        hit_tp1 = False
        hit_tp2 = False
        stopped_init = False
        stopped_cush = False

        # Worst-Case M1 SL before TP: ties go strictly to SL
        if first_sl <= first_tp1 and first_sl < m:
            exit_bar = exec_bar + first_sl
            realized_r = -1.0 - exit_half_spr_r
            stopped_init = True
        elif first_tp1 < first_sl:
            hit_tp1 = True
            tp1_bar = exec_bar + first_tp1
            tp1_gain_r = (side * (eff_tp1 - fill_px)) / actual_risk - exit_half_spr_r
            clip_r = tk.tp1_clip_frac * tp1_gain_r
            rem_frac = 1.0 - tk.tp1_clip_frac

            s1_start = tp1_bar + 1
            if s1_start <= end_bar:
                hi_s1 = high_m1[s1_start : end_bar + 1]
                lo_s1 = low_m1[s1_start : end_bar + 1]
                m2 = hi_s1.shape[0]
                if side == 1:
                    cush_hits = lo_s1 <= eff_cushion
                    tp2_hits = hi_s1 >= eff_tp2
                else:
                    cush_hits = hi_s1 >= eff_cushion
                    tp2_hits = lo_s1 <= eff_tp2

                first_cush = int(np.argmax(cush_hits)) if np.any(cush_hits) else m2
                first_tp2 = int(np.argmax(tp2_hits)) if np.any(tp2_hits) else m2

                if first_cush <= first_tp2 and first_cush < m2:
                    exit_bar = s1_start + first_cush
                    cush_r_net = (side * (eff_cushion - fill_px)) / actual_risk - exit_half_spr_r
                    run_r = rem_frac * cush_r_net
                    stopped_cush = True
                elif first_tp2 < first_cush:
                    exit_bar = s1_start + first_tp2
                    tp2_r_net = (side * (eff_tp2 - fill_px)) / actual_risk - exit_half_spr_r
                    run_r = rem_frac * tp2_r_net
                    hit_tp2 = True
                else:
                    exit_bar = end_bar
                    mtm_r = (side * (float(close_m1[end_bar]) - fill_px)) / actual_risk - exit_half_spr_r
                    run_r = rem_frac * mtm_r
            else:
                exit_bar = tp1_bar
                mtm_r = (side * (float(close_m1[tp1_bar]) - fill_px)) / actual_risk - exit_half_spr_r
                run_r = rem_frac * mtm_r

            realized_r = clip_r + run_r
        else:
            exit_bar = end_bar
            realized_r = (side * (float(close_m1[end_bar]) - fill_px)) / actual_risk - exit_half_spr_r

        hold_bars = max(0, exit_bar - exec_bar)
        size_u = tk.soft_size_u if use_soft_size else 1.0
        net_u = size_u * realized_r
        is_fast_sl = (realized_r < 0.0) and (hold_bars <= 15)

        results.append(
            TradeSimResult(
                ticket=tk,
                exec_bar=exec_bar,
                exit_bar=exit_bar,
                hold_bars=hold_bars,
                fill_price=fill_px,
                realized_r=float(realized_r),
                net_u=float(net_u),
                hit_tp1=hit_tp1,
                hit_tp2=hit_tp2,
                stopped_initial_sl=stopped_init,
                stopped_cushion_sl=stopped_cush,
                is_fast_sl_15m=is_fast_sl,
            )
        )
    return results


def compute_slice_metrics(
    label: str,
    results: list[TradeSimResult],
    n_mc: int = 1000,
    seed: int = 42,
) -> SliceMetrics:
    n = len(results)
    if n == 0:
        return SliceMetrics(label, 0, 0.0, 0.0, 0.0, 0.0, 0, 0.0, 0.0, 0.0)

    by_entry = sorted(results, key=lambda r: (r.ticket.bar_idx, r.ticket.ticket_id))
    by_exit = sorted(results, key=lambda r: (r.exit_bar, r.ticket.bar_idx))

    pnl_entry = np.array([r.net_u for r in by_entry], dtype=np.float64)
    pnl_exit = np.array([r.net_u for r in by_exit], dtype=np.float64)

    wins = int(np.sum(pnl_entry > 0.0))
    wr_pct = 100.0 * wins / n
    net_u = float(np.sum(pnl_entry))
    exp_u = net_u / n

    eq = np.concatenate(([0.0], np.cumsum(pnl_exit)))
    peaks = np.maximum.accumulate(eq)
    real_dd = float(np.max(peaks - eq))

    max_ls = 0
    cur_ls = 0
    for val in pnl_entry.tolist():
        if val <= 0.0:
            cur_ls += 1
            if cur_ls > max_ls:
                max_ls = cur_ls
        else:
            cur_ls = 0

    rng = np.random.default_rng(seed)
    boot_idx = rng.integers(0, n, size=(n_mc, n))
    boot_pnl = pnl_entry[boot_idx]
    boot_eq = np.concatenate([np.zeros((n_mc, 1), dtype=np.float64), np.cumsum(boot_pnl, axis=1)], axis=1)
    boot_pk = np.maximum.accumulate(boot_eq, axis=1)
    boot_dd = np.max(boot_pk - boot_eq, axis=1)
    mc99_dd = max(float(np.quantile(boot_dd, 0.99)), real_dd, 1.0)
    romc = net_u / mc99_dd

    fast_sl_cnt = sum(1 for r in by_entry if r.is_fast_sl_15m)
    fast_sl_pct = 100.0 * fast_sl_cnt / n

    return SliceMetrics(
        label=label,
        n_trades=n,
        win_rate_pct=wr_pct,
        expectancy_u=exp_u,
        net_u=net_u,
        real_dd_u=real_dd,
        max_losing_streak=max_ls,
        mc99_dd_u=mc99_dd,
        romc=romc,
        fast_sl_15m_pct=fast_sl_pct,
    )


def audit_motherboard_loops(
    base_results: list[TradeSimResult],
    n_pre: int,
) -> dict[str, str]:
    """Evaluate Pre-OOS expectancy/RoMC lift of L2, L3, and L4 on top of L1."""
    pre_res = [r for r in base_results if r.ticket.bar_idx < n_pre]
    if not pre_res:
        return {
            "L1_P": "KEEP (Hybrid FreeRatchet + DownshiftClip)",
            "L1_E": "KEEP (ElasticCash60 -0.15R)",
            "L2_ConfluenceAlloc": "NEUTRAL",
            "L3_ThreadDir": "NEUTRAL",
            "L4_Tensor": "NEUTRAL",
        }

    r_vec = np.array([r.realized_r for r in pre_res], dtype=np.float64)
    w2 = np.array([r.ticket.w_l2 for r in pre_res], dtype=np.float64)
    w3 = np.array([r.ticket.w_l3 for r in pre_res], dtype=np.float64)
    w4 = np.array([r.ticket.w_l4 for r in pre_res], dtype=np.float64)

    def _edge_ratio(weights: NDArray[np.float64]) -> float:
        base_mean = float(np.mean(r_vec))
        w_mean = float(np.sum(weights * r_vec) / max(np.sum(weights), 1e-9))
        return w_mean - base_mean

    d2 = _edge_ratio(w2)
    d3 = _edge_ratio(w3)
    d4 = _edge_ratio(w4)
    return {
        "L1_P": "KEEP (Entry-Causal FreeRatchet / DownshiftClip, -0.18R/-0.20R)",
        "L1_E": "KEEP (Entry-Causal ElasticCash60, -0.15R)",
        "L2_ConfluenceAlloc": f"{'KEEP' if d2 >= -1e-4 else 'REVIEW'} (dExp/U {d2:+.4f})",
        "L3_ThreadDir": f"{'KEEP' if d3 >= -1e-4 else 'REVIEW'} (dExp/U {d3:+.4f}, 100% Unlock-Free)",
        "L4_Tensor": f"{'KEEP' if d4 >= -1e-4 else 'REVIEW'} (dExp/U {d4:+.4f})",
    }


def format_z14_report(rep: Z14AuditReport) -> str:
    def _fmt_m(m: SliceMetrics) -> str:
        return (
            f"N={m.n_trades:3d} | WR {m.win_rate_pct:5.1f}% | Exp {m.expectancy_u:+6.3f}U | "
            f"{m.net_u:+7.2f}U | RealDD {m.real_dd_u:5.2f}U | MaxLS {m.max_losing_streak:2d} | RoMC {m.romc:+5.2f}"
        )

    status = "[PASS]" if (rep.integrity_pass and rep.zero_be_pass) else "[FAIL]"
    lines = [
        "=== CARBON Z14 NATURAL-FLOW PLANETARY COPILOT — S4 INTEGRITY & BENCHMARK ===",
        (
            f"Integrity: {status} S4 N ({rep.s4_total_n}) == sum Solo N ({rep.solo_sum_n}) | "
            f"Zero-0.00R-BE: {rep.zero_be_pass} | Co-Fire {rep.cofire_pct:.1f}% | "
            f"FastSL<=15m {rep.fast_sl_15m_pct:.1f}% | Runtime {rep.runtime_sec:.2f}s"
        ),
        f"Pre  [0:{rep.n_pre}): {_fmt_m(rep.pre_all)}  (h1 {rep.pre_h1.net_u:+.2f}U / h2 {rep.pre_h2.net_u:+.2f}U)",
        f"Pre  Stress (+60s & 1.5x): {_fmt_m(rep.pre_stress)}",
        f"OOS  [{rep.n_pre}:{rep.n_bars}): {_fmt_m(rep.oos_all)}",
        f"OOS  Stress (+60s & 1.5x): {_fmt_m(rep.oos_stress)}",
        "--- Branches & Directional Asymmetry ---",
        f"  * P-Branch Pre: {_fmt_m(rep.p_pre)} || OOS: {_fmt_m(rep.p_oos)}",
        f"  * E-Branch Pre: {_fmt_m(rep.e_pre)} || OOS: {_fmt_m(rep.e_oos)}",
        (
            f"  * BUY  Pre: {_fmt_m(rep.buy_pre)} (h1 {rep.buy_h1_net:+.2f} / h2 {rep.buy_h2_net:+.2f}) "
            f"|| OOS: N={rep.buy_oos.n_trades:2d} WR {rep.buy_oos.win_rate_pct:5.1f}% {rep.buy_oos.net_u:+6.2f}U"
        ),
        (
            f"  * SELL Pre: {_fmt_m(rep.sell_pre)} (h1 {rep.sell_h1_net:+.2f} / h2 {rep.sell_h2_net:+.2f}) "
            f"|| OOS: N={rep.sell_oos.n_trades:2d} WR {rep.sell_oos.win_rate_pct:5.1f}% {rep.sell_oos.net_u:+6.2f}U"
        ),
        "--- Z14 Solo Modules (1.0U L1-Only: Pre | OOS | Pre-Calibrated tau) ---",
    ]
    for mod_id, (m_pre, m_oos) in rep.solo_metrics.items():
        tau_v = rep.calibrated_taus.get(mod_id, 0.0)
        role_tag = MODULE_REGISTRY[mod_id].role if mod_id in MODULE_REGISTRY else "?"
        sc_tag = MODULE_REGISTRY[mod_id].scope if mod_id in MODULE_REGISTRY else "?"
        lines.append(
            f"  * [{role_tag}] {mod_id:<20s} ({sc_tag:<3s}, tau={tau_v:.3f}): "
            f"Pre N={m_pre.n_trades:2d} ({m_pre.net_u:+6.2f}U, WR {m_pre.win_rate_pct:5.1f}%, MaxLS {m_pre.max_losing_streak:2d}) | "
            f"OOS N={m_oos.n_trades:2d} ({m_oos.net_u:+6.2f}U, WR {m_oos.win_rate_pct:5.1f}%, RoMC {m_oos.romc:+5.2f})"
        )
    lines.append("--- Motherboard Loops ---")
    for k, v in rep.loop_audit.items():
        lines.append(f"  * {k}: {v}")
    return "\n".join(lines)


def run_z14_s4_harness(
    m1_data: Any,
    n_pre: int = 270_641,
    registry: Mapping[str, ModuleSpec] = MODULE_REGISTRY,
    print_report: bool = True,
) -> Z14AuditReport:
    t0 = time.perf_counter()
    bus = build_planetary_potential_bus(m1_data, n_pre=n_pre)
    eff_n_pre = int(bus["n_pre"])
    n_bars = int(bus["n_bars"])
    h_mid = eff_n_pre // 2

    solo_by_mod, merged_intents, calibrated_taus = evaluate_all_modules(bus, eff_n_pre, registry)
    s4_tickets = compile_copilot_tickets(bus, merged_intents)

    # S4 True Parallel simulation (Normal + Stress)
    s4_res = simulate_tickets_m1(bus, s4_tickets, stress=False, use_soft_size=True)
    s4_stress = simulate_tickets_m1(bus, s4_tickets, stress=True, use_soft_size=True)

    # Solo 1.0U runs & exact unlock-free integrity check
    solo_sum_n = 0
    solo_metrics: dict[str, tuple[SliceMetrics, SliceMetrics]] = {}
    for mod_id, mod_intents in solo_by_mod.items():
        mod_tickets = compile_copilot_tickets(bus, mod_intents)
        mod_res = simulate_tickets_m1(bus, mod_tickets, stress=False, use_soft_size=False)
        solo_sum_n += len(mod_res)
        m_pre = compute_slice_metrics(f"{mod_id}_PRE", [r for r in mod_res if r.ticket.bar_idx < eff_n_pre])
        m_oos = compute_slice_metrics(f"{mod_id}_OOS", [r for r in mod_res if r.ticket.bar_idx >= eff_n_pre])
        solo_metrics[mod_id] = (m_pre, m_oos)

    s4_total_n = len(s4_res)
    integrity_pass = s4_total_n == solo_sum_n
    zero_be_pass = all(tk.cushion_r <= -0.1499 for tk in s4_tickets)

    unique_bars = len({tk.bar_idx for tk in s4_tickets})
    cofire_pct = (100.0 * (s4_total_n - unique_bars) / s4_total_n) if s4_total_n > 0 else 0.0
    fast_sl_all = (100.0 * sum(1 for r in s4_res if r.is_fast_sl_15m) / s4_total_n) if s4_total_n > 0 else 0.0

    pre_r = [r for r in s4_res if r.ticket.bar_idx < eff_n_pre]
    pre_h1_r = [r for r in pre_r if r.ticket.bar_idx < h_mid]
    pre_h2_r = [r for r in pre_r if r.ticket.bar_idx >= h_mid]
    oos_r = [r for r in s4_res if r.ticket.bar_idx >= eff_n_pre]

    pre_str_r = [r for r in s4_stress if r.ticket.bar_idx < eff_n_pre]
    oos_str_r = [r for r in s4_stress if r.ticket.bar_idx >= eff_n_pre]

    buy_pre_r = [r for r in pre_r if r.ticket.side == 1]
    sell_pre_r = [r for r in pre_r if r.ticket.side == -1]

    runtime_sec = time.perf_counter() - t0
    report = Z14AuditReport(
        runtime_sec=runtime_sec,
        n_bars=n_bars,
        n_pre=eff_n_pre,
        s4_total_n=s4_total_n,
        solo_sum_n=solo_sum_n,
        integrity_pass=integrity_pass,
        zero_be_pass=zero_be_pass,
        cofire_pct=cofire_pct,
        fast_sl_15m_pct=fast_sl_all,
        calibrated_taus=MappingProxyType(calibrated_taus),
        pre_all=compute_slice_metrics("PRE_ALL", pre_r),
        pre_h1=compute_slice_metrics("PRE_H1", pre_h1_r),
        pre_h2=compute_slice_metrics("PRE_H2", pre_h2_r),
        pre_stress=compute_slice_metrics("PRE_STRESS", pre_str_r),
        oos_all=compute_slice_metrics("OOS_ALL", oos_r),
        oos_stress=compute_slice_metrics("OOS_STRESS", oos_str_r),
        p_pre=compute_slice_metrics("P_PRE", [r for r in pre_r if r.ticket.role == "P"]),
        p_oos=compute_slice_metrics("P_OOS", [r for r in oos_r if r.ticket.role == "P"]),
        e_pre=compute_slice_metrics("E_PRE", [r for r in pre_r if r.ticket.role == "E"]),
        e_oos=compute_slice_metrics("E_OOS", [r for r in oos_r if r.ticket.role == "E"]),
        buy_pre=compute_slice_metrics("BUY_PRE", buy_pre_r),
        buy_h1_net=float(sum(r.net_u for r in buy_pre_r if r.ticket.bar_idx < h_mid)),
        buy_h2_net=float(sum(r.net_u for r in buy_pre_r if r.ticket.bar_idx >= h_mid)),
        buy_oos=compute_slice_metrics("BUY_OOS", [r for r in oos_r if r.ticket.side == 1]),
        sell_pre=compute_slice_metrics("SELL_PRE", sell_pre_r),
        sell_h1_net=float(sum(r.net_u for r in sell_pre_r if r.ticket.bar_idx < h_mid)),
        sell_h2_net=float(sum(r.net_u for r in sell_pre_r if r.ticket.bar_idx >= h_mid)),
        sell_oos=compute_slice_metrics("SELL_OOS", [r for r in oos_r if r.ticket.side == -1]),
        solo_metrics=MappingProxyType(solo_metrics),
        loop_audit=MappingProxyType(audit_motherboard_loops(s4_res, eff_n_pre)),
        tickets=tuple(s4_tickets),
    )

    if print_report:
        print(format_z14_report(report))
    return report
