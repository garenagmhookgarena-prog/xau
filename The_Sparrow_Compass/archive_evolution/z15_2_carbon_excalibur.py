from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable, Literal, Mapping
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from numpy.typing import NDArray

RoleType = Literal["P", "E"]
TicketMode = Literal["FREE_RATCHET_2STAGE", "DOWNSHIFT_CLIP", "ELASTIC_CASH60"]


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
    opp_wall_price: float
    energy: float
    tau: float
    g_exp: float
    phi_vec: tuple[float, float, float, float, float]  # (loc, disp, flow, air, align)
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
    r0_floor_mult: float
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
    risk_pts: float
    tp1_price: float
    tp1_clip_frac: float
    stage1_sl_price: float
    stage1_r: float
    stage2_trigger_price: float
    stage2_trigger_r: float
    stage2_sl_price: float
    stage2_r: float
    tp2_price: float
    tp2_r: float
    wall_capped: bool
    soft_size_u: float
    energy: float
    tau: float
    g_exp: float
    h_perm: float
    w_l2: float
    w_l3: float
    w_l4: float
    reason_tag: str


# ============================================================================
# RING 1: CAUSAL MULTI-SCALE OHLCV BUS & ZERO-EMA STATISTICAL PRIMITIVES
# ============================================================================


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
    return np.asarray(arr, dtype="datetime64[ns]").astype(np.int64)


def _extract_m1_columns(m1_data: Any) -> dict[str, NDArray[Any]]:
    if isinstance(m1_data, Mapping):
        get_col = lambda k, alt=None: m1_data[k] if k in m1_data else (m1_data[alt] if alt in m1_data else None)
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


def _csum_mean(x: NDArray[np.float64], window: int) -> NDArray[np.float64]:
    n = x.shape[0]
    if n == 0:
        return np.empty(0, dtype=np.float64)
    w = max(1, min(window, n))
    cs = np.empty(n + 1, dtype=np.float64)
    cs[0] = 0.0
    np.cumsum(x, out=cs[1:])
    idx = np.arange(n, dtype=np.int64)
    lo = np.maximum(idx - w + 1, 0)
    return (cs[idx + 1] - cs[lo]) / np.maximum(idx - lo + 1, 1)


def _rolling_median_1d(x: NDArray[np.float64], window: int) -> NDArray[np.float64]:
    n = x.shape[0]
    if n == 0:
        return np.empty(0, dtype=np.float64)
    w = max(2, min(window, n))
    padded = np.empty(n + w - 1, dtype=np.float64)
    padded[: w - 1] = x[0]
    padded[w - 1 :] = x
    return np.median(sliding_window_view(padded, w), axis=1)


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
    win = sliding_window_view(padded, w)
    med = np.median(win, axis=1)
    mad = np.median(np.abs(win - med[:, None]), axis=1)
    return np.maximum(med + 0.5 * 1.4826 * mad, 1e-4)


def fit_pre_oos_ramp(
    x: NDArray[np.float64],
    n_pre: int,
    q_low: float = 0.18,
    q_high: float = 0.85,
    invert: bool = False,
    neutral: float = 0.50,
) -> tuple[NDArray[np.float64], float, float]:
    pre_slice = x[: max(1, min(int(n_pre), x.shape[0]))]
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
    return np.where(np.isfinite(x), scaled, neutral).astype(np.float64), a, b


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
    starts, ends, seal_idx = starts[valid], ends[valid], raw_seal[valid].astype(np.int64)
    return {
        "open": open_[starts],
        "high": np.maximum.reduceat(high, starts),
        "low": np.minimum.reduceat(low, starts),
        "close": close[ends],
        "volume": np.add.reduceat(volume, starts),
        "seal_idx": seal_idx,
    }


def _broadcast_htf_to_m1(
    htf_arr: NDArray[np.float64],
    seal_idx: NDArray[np.int64],
    n_m1: int,
    fill_value: float = np.nan,
) -> NDArray[np.float64]:
    if htf_arr.shape[0] == 0:
        return np.full((n_m1,) + htf_arr.shape[1:], fill_value, dtype=np.float64)
    k_idx = np.searchsorted(seal_idx, np.arange(n_m1, dtype=np.int64), side="right") - 1
    valid = k_idx >= 0
    out = htf_arr[np.maximum(k_idx, 0)].astype(np.float64, copy=True)
    if not np.all(valid):
        out[~valid] = fill_value
    return out


# ============================================================================
# RING 2: VECTORIZED INSTITUTIONAL MICROSTRUCTURE & ZONE-FIELD TENSOR ENGINE
# ============================================================================


def compute_rs_gk_vr(
    open_: NDArray[np.float64],
    high: NDArray[np.float64],
    low: NDArray[np.float64],
    close: NDArray[np.float64],
    q_lag: int = 4,
    w_short: int = 8,
    w_long: int = 48,
) -> dict[str, NDArray[np.float64]]:
    n = close.shape[0]
    if n < 4:
        z = np.ones(n, dtype=np.float64)
        return {"sigma_rs_pts": z, "gk_ratio": z.copy(), "vr_q": z.copy()}

    o_safe = np.maximum(open_, 1e-4)
    l_safe = np.maximum(low, 1e-4)
    u = np.log(np.maximum(high, o_safe) / o_safe)
    d = np.log(np.minimum(l_safe, o_safe) / o_safe)
    c = np.log(np.maximum(close, 1e-4) / o_safe)

    rs_var_bar = np.maximum(u * (u - c) + d * (d - c), 0.0)
    sigma_rs_pts = np.maximum(close * np.sqrt(_csum_mean(rs_var_bar, 16) + 1e-12), 1e-4)

    hl = np.log(np.maximum(high, l_safe) / l_safe)
    gk_bar = np.maximum(0.5 * hl * hl - (2.0 * np.log(2.0) - 1.0) * c * c, 0.0)
    gk_ratio = np.sqrt((_csum_mean(gk_bar, w_short) + 1e-12) / (_csum_mean(gk_bar, w_long) + 1e-12))

    r1 = np.zeros(n, dtype=np.float64)
    r1[1:] = close[1:] - close[:-1]
    rq = np.zeros(n, dtype=np.float64)
    if n > q_lag:
        rq[q_lag:] = close[q_lag:] - close[:-q_lag]
    m1_r = _csum_mean(r1, w_long)
    mq_r = _csum_mean(rq, w_long)
    var1 = np.maximum(_csum_mean(r1 * r1, w_long) - m1_r * m1_r, 1e-8)
    varq = np.maximum(_csum_mean(rq * rq, w_long) - mq_r * mq_r, 0.0)
    vr_q = np.clip(varq / (q_lag * var1), 0.15, 3.50)
    return {"sigma_rs_pts": sigma_rs_pts, "gk_ratio": gk_ratio, "vr_q": vr_q}


def compute_bvc_vpin_signed_jumps(
    open_: NDArray[np.float64],
    close: NDArray[np.float64],
    volume: NDArray[np.float64],
    sigma_rs_pts: NDArray[np.float64],
    w_vpin: int = 24,
    w_jump: int = 16,
) -> dict[str, NDArray[np.float64]]:
    n = close.shape[0]
    if n == 0:
        e = np.empty(0, dtype=np.float64)
        return {"vpin": e, "bvc_ofi": e, "sj_plus": e, "sj_minus": e, "bvc_net": e}

    z = np.clip((close - open_) / np.maximum(sigma_rs_pts, 1e-4), -8.0, 8.0)
    phi_z = 1.0 / (1.0 + np.exp(-1.702 * z))
    vol_pos = np.maximum(volume, 1e-6)
    v_buy = vol_pos * phi_z
    v_sell = vol_pos - v_buy
    v_imb = v_buy - v_sell

    denom_v = np.maximum(_csum_mean(vol_pos, w_vpin), 1e-6)
    vpin = np.clip(_csum_mean(np.abs(v_imb), w_vpin) / denom_v, 0.0, 1.0)
    bvc_ofi = np.clip(_csum_mean(v_imb, w_vpin) / denom_v, -1.0, 1.0)

    r_norm = np.zeros(n, dtype=np.float64)
    if n > 1:
        r_norm[1:] = (close[1:] - close[:-1]) / np.maximum(sigma_rs_pts[1:], 1e-4)
    r_sq = r_norm * r_norm
    abs_r = np.abs(r_norm)
    biprod = np.zeros(n, dtype=np.float64)
    if n > 1:
        biprod[1:] = abs_r[1:] * abs_r[:-1]

    rs_plus = _csum_mean(np.where(r_norm > 0.0, r_sq, 0.0), w_jump) * w_jump
    rs_minus = _csum_mean(np.where(r_norm < 0.0, r_sq, 0.0), w_jump) * w_jump
    bpv = (np.pi * 0.5) * _csum_mean(biprod, w_jump) * w_jump

    rv_tot = rs_plus + rs_minus + 1e-6
    sj_plus = np.clip(np.maximum(rs_plus - 0.5 * bpv, 0.0) / rv_tot, 0.0, 1.0)
    sj_minus = np.clip(np.maximum(rs_minus - 0.5 * bpv, 0.0) / rv_tot, 0.0, 1.0)
    return {"vpin": vpin, "bvc_ofi": bvc_ofi, "sj_plus": sj_plus, "sj_minus": sj_minus, "bvc_net": v_imb}


def compute_levy_area_pv(
    close: NDArray[np.float64],
    bvc_net: NDArray[np.float64],
    sigma_rs_pts: NDArray[np.float64],
    window: int = 8,
) -> NDArray[np.float64]:
    """
    Depth-2 Path Signature Levy Area A_{P,Q} between Price and cumulative Signed BVC Flow Q_t.
    A_{P,Q} < 0: counter-trend absorption (dip buy-absorption or top sell-distribution).
    A_{P,Q} > 0: directional continuation surge (breakout buy-surge or breakdown sell-cascade).
    """
    n = close.shape[0]
    if n < 3:
        return np.zeros(n, dtype=np.float64)
    w = max(3, min(window, n))
    cum_q = np.cumsum(bvc_net, dtype=np.float64)
    abs_bvc = np.abs(bvc_net)

    p_pad = np.empty(n + w - 1, dtype=np.float64)
    q_pad = np.empty(n + w - 1, dtype=np.float64)
    s_pad = np.empty(n + w - 1, dtype=np.float64)
    p_pad[: w - 1], p_pad[w - 1 :] = close[0], close
    q_pad[: w - 1], q_pad[w - 1 :] = cum_q[0], cum_q
    s_pad[: w - 1], s_pad[w - 1 :] = abs_bvc[0], abs_bvc

    pw = sliding_window_view(p_pad, w)
    qw = sliding_window_view(q_pad, w)
    q_scale = np.maximum(np.mean(sliding_window_view(s_pad, w), axis=1, keepdims=True) * np.sqrt(float(w)), 1e-6)

    p_rel = (pw - pw[:, :1]) / np.maximum(sigma_rs_pts[:, None], 1e-4)
    q_rel = (qw - qw[:, :1]) / q_scale

    dp = p_rel[:, 1:] - p_rel[:, :-1]
    dq = q_rel[:, 1:] - q_rel[:, :-1]
    area = 0.5 * np.sum(p_rel[:, :-1] * dq - q_rel[:, :-1] * dp, axis=1)
    return np.clip(area, -4.0, 4.0)


def compute_permutation_entropy_d3(close: NDArray[np.float64], window: int = 30) -> NDArray[np.float64]:
    """Exact Bandt-Pompe Order-3 Permutation Entropy H_p in [0, 1] via 6 O(N) cumsums."""
    n = close.shape[0]
    if n < 4:
        return np.full(n, 0.5, dtype=np.float64)
    x0 = np.empty(n, dtype=np.float64)
    x1 = np.empty(n, dtype=np.float64)
    x0[:2], x0[2:] = close[0], close[:-2]
    x1[:1], x1[1:] = close[0], close[:-1]
    x2 = close

    c01, c12, c02 = x0 <= x1, x1 <= x2, x0 <= x2
    pat = np.zeros(n, dtype=np.int8)
    pat[c01 & (~c12) & c02] = 1
    pat[(~c01) & c12 & c02] = 2
    pat[c01 & (~c12) & (~c02)] = 3
    pat[(~c01) & c12 & (~c02)] = 4
    pat[(~c01) & (~c12)] = 5

    ent = np.zeros(n, dtype=np.float64)
    for code in range(6):
        p_m = _csum_mean((pat == code).astype(np.float64), window)
        ent -= np.where(p_m > 1e-12, p_m * np.log(np.maximum(p_m, 1e-12)), 0.0)
    return np.clip(ent / np.log(6.0), 0.0, 1.0)


def compute_slow_conformal_r0(
    high_m15: NDArray[np.float64],
    low_m15: NDArray[np.float64],
    close_m15: NDArray[np.float64],
    ratr_m15: NDArray[np.float64] | None = None,
    window: int = 128,
    alpha: float = 0.20,
) -> NDArray[np.float64]:
    """
    Regime-Proportional Slow Conformal R0 on M15 45m (3-bar) causal swings + rATR.
    Eliminates E-core sub-1x-ATR whipsaws on $3,700 gold while preventing >$23 bloat:
      - Pre ($2,100-$2,900): base r0_floor ~$11.5-$16.5
      - OOS ($3,500-$3,800): base r0_floor ~$16.2-$19.5 (all 8 cores in $14.8-$22.0 sweet spot)
    """
    k = close_m15.shape[0]
    if k == 0:
        return np.empty(0, dtype=np.float64)

    ratr_eff = (
        rolling_median_mad_atr(high_m15, low_m15, close_m15, window=14)
        if ratr_m15 is None
        else ratr_m15
    )
    h_p1 = np.empty_like(high_m15)
    h_p2 = np.empty_like(high_m15)
    l_p1 = np.empty_like(low_m15)
    l_p2 = np.empty_like(low_m15)
    h_p1[0], h_p1[1:] = high_m15[0], high_m15[:-1]
    h_p2[:2], h_p2[2:] = high_m15[0], high_m15[:-2]
    l_p1[0], l_p1[1:] = low_m15[0], low_m15[:-1]
    l_p2[:2], l_p2[2:] = low_m15[0], low_m15[:-2]

    swing_45m = 0.60 * (
        np.maximum(high_m15, np.maximum(h_p1, h_p2))
        - np.minimum(low_m15, np.minimum(l_p1, l_p2))
    )

    w = max(16, min(window, k))
    pad = np.empty(k + w - 1, dtype=np.float64)
    pad[: w - 1], pad[w - 1 :] = swing_45m[0], swing_45m
    q_lvl = min(0.86, float(np.ceil((w + 1) * (1.0 - alpha)) / w))
    q_conf = np.quantile(sliding_window_view(pad, w), q_lvl, axis=1)

    r0_est = 0.55 * q_conf + 0.45 * (1.38 * ratr_eff)
    min_rail = np.clip(0.0044 * np.maximum(close_m15, 1.0), 11.40, 16.20)
    max_rail = np.clip(0.0056 * np.maximum(close_m15, 1.0), 15.40, 20.50)
    return np.clip(r0_est, min_rail, max_rail)


def compute_adaptive_kde_vp_kramers(
    high_htf: NDArray[np.float64],
    low_htf: NDArray[np.float64],
    close_htf: NDArray[np.float64],
    vol_htf: NDArray[np.float64],
    vpin_htf: NDArray[np.float64],
    ratr_htf: NDArray[np.float64],
    sigma_rs_htf: NDArray[np.float64],
    window_bars: int,
    n_grid: int = 40,
) -> dict[str, NDArray[np.float64]]:
    """
    L3-Cache-Chunked Adaptive KDE-VP (h_t = 0.35*rATR_t) + Scale-Consistent Kramers k_esc.
    Also exports `has_wall_above` / `has_wall_below` (1.0 if real KDE-HVN exists, else 0.0)
    so Sub-Ring 2.5 detects overhead ATH blue-sky discovery cleanly.
    """
    k = close_htf.shape[0]
    if k == 0:
        e = np.empty(0, dtype=np.float64)
        return {
            "poc": e, "val": e, "vah": e,
            "opp_hvn_above": e, "opp_hvn_below": e,
            "has_wall_above": e, "has_wall_below": e,
            "k_esc_up": e, "k_esc_dn": e, "air_up": e, "air_dn": e,
        }
    w = max(4, min(window_bars, k))
    tp = (high_htf + low_htf + close_htf) / 3.0
    v_eff = np.maximum(vol_htf, 1e-6) * (0.50 + 0.80 * vpin_htf)

    def _win(arr: NDArray[np.float64]) -> NDArray[np.float64]:
        p = np.empty(k + w - 1, dtype=np.float64)
        p[: w - 1], p[w - 1 :] = arr[0], arr
        return sliding_window_view(p, w)

    h_w, l_w, tp_w, vw = _win(high_htf), _win(low_htf), _win(tp), _win(v_eff)
    lo_w = np.min(l_w, axis=1)
    hi_w = np.max(h_w, axis=1)
    span = np.maximum(hi_w - lo_w, 1e-4)
    dx = span / (n_grid - 1)

    h_grid = np.clip((0.35 * ratr_htf) / np.maximum(dx, 1e-5), 0.75, 6.0)
    nodes = np.arange(n_grid, dtype=np.float64)
    dist_sq = (nodes[:, None] - nodes[None, :]) ** 2
    f_hat = np.empty((k, n_grid), dtype=np.float64)

    chunk = 4096
    for s in range(0, k, chunk):
        e_idx = min(s + chunk, k)
        m_c = e_idx - s
        g_pos = np.clip(
            ((tp_w[s:e_idx] - lo_w[s:e_idx, None]) / span[s:e_idx, None]) * (n_grid - 1),
            0.0,
            n_grid - 1.0001,
        )
        g0 = g_pos.astype(np.int32)
        frac = g_pos - g0
        vc = vw[s:e_idx]
        w_lo = vc * (1.0 - frac)
        w_hi = vc * frac

        raw_c = np.zeros((m_c, n_grid + 1), dtype=np.float64)
        row_ids = np.broadcast_to(np.arange(m_c, dtype=np.int32)[:, None], g0.shape)
        np.add.at(raw_c, (row_ids, g0), w_lo)
        np.add.at(raw_c, (row_ids, g0 + 1), w_hi)
        raw_grid_c = raw_c[:, :n_grid]

        inv_2h2 = 1.0 / (2.0 * (h_grid[s:e_idx, None, None] ** 2))
        kern = np.exp(-dist_sq[None, :, :] * inv_2h2)
        kern /= np.maximum(np.sum(kern, axis=2, keepdims=True), 1e-12)
        f_hat[s:e_idx] = np.einsum("bi,bij->bj", raw_grid_c, kern)

    f_max = np.maximum(np.max(f_hat, axis=1, keepdims=True), 1e-12)
    f_norm = np.maximum(f_hat / f_max, 1e-6)
    cdf = np.cumsum(f_hat, axis=1) / np.maximum(np.sum(f_hat, axis=1, keepdims=True), 1e-12)

    poc = lo_w + np.argmax(f_hat, axis=1) * dx
    val = lo_w + np.argmax(cdf >= 0.15, axis=1) * dx
    vah = lo_w + np.argmax(cdf >= 0.85, axis=1) * dx

    c_idx = np.clip(np.round(((close_htf - lo_w) / span) * (n_grid - 1)).astype(np.int32), 0, n_grid - 1)
    step_g = np.clip(np.ceil((2.6 * ratr_htf) / np.maximum(dx, 1e-5)).astype(np.int32), 2, n_grid // 2)
    up_idx = np.clip(c_idx + step_g, 0, n_grid - 1)
    dn_idx = np.clip(c_idx - step_g, 0, n_grid - 1)
    g_mat = np.arange(n_grid, dtype=np.int32)[None, :]

    is_peak = np.zeros((k, n_grid), dtype=np.bool_)
    is_peak[:, 1:-1] = (
        (f_norm[:, 1:-1] >= f_norm[:, :-2])
        & (f_norm[:, 1:-1] >= f_norm[:, 2:])
        & (f_norm[:, 1:-1] >= 0.70)
    )
    is_peak[:, 0] = (f_norm[:, 0] >= f_norm[:, 1]) & (f_norm[:, 0] >= 0.75)
    is_peak[:, -1] = (f_norm[:, -1] >= f_norm[:, -2]) & (f_norm[:, -1] >= 0.75)
    min_sep = np.maximum(np.ceil((0.85 * ratr_htf) / np.maximum(dx, 1e-5)).astype(np.int32), 2)[:, None]

    ab_peaks = is_peak & (g_mat >= c_idx[:, None] + min_sep)
    bl_peaks = is_peak & (g_mat <= c_idx[:, None] - min_sep)
    has_ab = np.any(ab_peaks, axis=1)
    has_bl = np.any(bl_peaks, axis=1)
    ab_pos = np.argmax(ab_peaks, axis=1)
    bl_pos = (n_grid - 1) - np.argmax(bl_peaks[:, ::-1], axis=1)

    opp_hvn_above = np.where(has_ab, lo_w + ab_pos * dx, hi_w + 5.0 * ratr_htf)
    opp_hvn_below = np.where(has_bl, lo_w + bl_pos * dx, lo_w - 5.0 * ratr_htf)

    f_well = np.clip(f_norm, 0.08, 1.0)
    rows = np.arange(k)
    f_here = f_well[rows, c_idx]
    m_up = (g_mat > c_idx[:, None]) & (g_mat <= up_idx[:, None])
    m_dn = (g_mat >= dn_idx[:, None]) & (g_mat < c_idx[:, None])
    f_min_up = np.min(np.where(m_up, f_well, f_here[:, None]), axis=1)
    f_min_dn = np.min(np.where(m_dn, f_well, f_here[:, None]), axis=1)

    du_up_dimless = np.maximum(np.log(f_here / np.maximum(f_min_up, 1e-6)), 0.0)
    du_dn_dimless = np.maximum(np.log(f_here / np.maximum(f_min_dn, 1e-6)), 0.0)

    rs_ratr_sq = np.clip((sigma_rs_htf / np.maximum(ratr_htf, 1e-4)) ** 2, 0.08, 1.20)
    temp_eff = np.clip(2.50 * rs_ratr_sq, 0.35, 2.50)
    k_esc_up = np.clip(np.exp(-0.65 * du_up_dimless / temp_eff), 0.05, 0.95)
    k_esc_dn = np.clip(np.exp(-0.65 * du_dn_dimless / temp_eff), 0.05, 0.95)

    air_mat = 1.0 - f_norm
    air_up = np.sum(np.where(m_up, air_mat, 0.0), axis=1) / np.maximum(np.sum(m_up, axis=1), 1)
    air_dn = np.sum(np.where(m_dn, air_mat, 0.0), axis=1) / np.maximum(np.sum(m_dn, axis=1), 1)
    return {
        "poc": poc, "val": val, "vah": vah,
        "opp_hvn_above": opp_hvn_above, "opp_hvn_below": opp_hvn_below,
        "has_wall_above": has_ab.astype(np.float64),
        "has_wall_below": has_bl.astype(np.float64),
        "k_esc_up": k_esc_up, "k_esc_dn": k_esc_dn,
        "air_up": air_up, "air_dn": air_dn,
    }


def compute_vpin_fractal_zones(
    open_htf: NDArray[np.float64],
    high_htf: NDArray[np.float64],
    low_htf: NDArray[np.float64],
    close_htf: NDArray[np.float64],
    vol_htf: NDArray[np.float64],
    vpin_htf: NDArray[np.float64],
    ratr_htf: NDArray[np.float64],
    half_life_bars: float = 48.0,
) -> dict[str, NDArray[np.float64]]:
    k = close_htf.shape[0]
    zeros_4 = lambda: np.full((k, 4), np.nan, dtype=np.float64)
    bull_orig, bear_orig, bull_brk, bear_brk = zeros_4(), zeros_4(), zeros_4(), zeros_4()
    s_bo, s_ro, s_bb, s_rb = np.zeros((k, 4)), np.zeros((k, 4)), np.zeros((k, 4)), np.zeros((k, 4))
    if k < 5:
        return {
            "bull_orig": bull_orig, "bear_orig": bear_orig, "bull_brk": bull_brk, "bear_brk": bear_brk,
            "s_bull_orig": s_bo, "s_bear_orig": s_ro, "s_bull_brk": s_bb, "s_bear_brk": s_rb,
        }

    piv_hi = np.zeros(k, dtype=np.bool_)
    piv_lo = np.zeros(k, dtype=np.bool_)
    hm, lm = high_htf[2 : k - 2], low_htf[2 : k - 2]
    piv_hi[4:] = (hm > high_htf[: k - 4]) & (hm >= high_htf[1 : k - 3]) & (hm > high_htf[3 : k - 1]) & (hm > high_htf[4:k])
    piv_lo[4:] = (lm < low_htf[: k - 4]) & (lm <= low_htf[1 : k - 3]) & (lm < low_htf[3 : k - 1]) & (lm < low_htf[4:k])

    vol_med = np.maximum(_csum_mean(vol_htf, 24), 1e-6)
    init_s = np.clip((vol_htf / vol_med) * (0.55 + 0.90 * vpin_htf), 0.25, 3.50)
    decay_step = float(0.5 ** (1.0 / max(half_life_bars, 4.0)))

    bo_l = [np.nan] * 4; bo_s = [0.0] * 4
    ro_l = [np.nan] * 4; ro_s = [0.0] * 4
    bb_l = [np.nan] * 4; bb_s = [0.0] * 4
    rb_l = [np.nan] * 4; rb_s = [0.0] * 4

    c_ls, h_ls, l_ls, o_ls = close_htf.tolist(), high_htf.tolist(), low_htf.tolist(), open_htf.tolist()
    s0_ls, phi_ls, plo_ls = init_s.tolist(), piv_hi.tolist(), piv_lo.tolist()

    for i in range(k):
        ci = c_ls[i]
        for s_arr in (bo_s, ro_s, bb_s, rb_s):
            s_arr[0] *= decay_step; s_arr[1] *= decay_step; s_arr[2] *= decay_step; s_arr[3] *= decay_step

        for j in range(4):
            if ro_l[j] == ro_l[j] and ci > ro_l[j]:
                bb_l = [ro_l[j], bb_l[0], bb_l[1], bb_l[2]]
                bb_s = [min(ro_s[j] * 1.15 + 0.30, 3.5), bb_s[0], bb_s[1], bb_s[2]]
                ro_l[j], ro_s[j] = np.nan, 0.0
            if bo_l[j] == bo_l[j] and ci < bo_l[j]:
                rb_l = [bo_l[j], rb_l[0], rb_l[1], rb_l[2]]
                rb_s = [min(bo_s[j] * 1.15 + 0.30, 3.5), rb_s[0], rb_s[1], rb_s[2]]
                bo_l[j], bo_s[j] = np.nan, 0.0

        if phi_ls[i]:
            p = i - 2
            lvl_hi = 0.5 * (h_ls[p] + max(o_ls[p], c_ls[p]))
            ro_l = [lvl_hi, ro_l[0], ro_l[1], ro_l[2]]
            ro_s = [s0_ls[p], ro_s[0], ro_s[1], ro_s[2]]
        if plo_ls[i]:
            p = i - 2
            lvl_lo = 0.5 * (l_ls[p] + min(o_ls[p], c_ls[p]))
            bo_l = [lvl_lo, bo_l[0], bo_l[1], bo_l[2]]
            bo_s = [s0_ls[p], bo_s[0], bo_s[1], bo_s[2]]

        bull_orig[i], s_bo[i] = bo_l, bo_s
        bear_orig[i], s_ro[i] = ro_l, ro_s
        bull_brk[i], s_bb[i] = bb_l, bb_s
        bear_brk[i], s_rb[i] = rb_l, rb_s

    return {
        "bull_orig": bull_orig, "bear_orig": bear_orig, "bull_brk": bull_brk, "bear_brk": bear_brk,
        "s_bull_orig": s_bo, "s_bear_orig": s_ro, "s_bull_brk": s_bb, "s_bear_brk": s_rb,
    }


def _nearest_zone_stats_htf(
    close_htf: NDArray[np.float64],
    q_lvl: NDArray[np.float64],
    q_str: NDArray[np.float64],
    ratr_htf: NDArray[np.float64],
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    if close_htf.shape[0] == 0:
        e = np.empty(0, dtype=np.float64)
        return e, e, e
    diff = np.abs(q_lvl - close_htf[:, None])
    masked = np.where(np.isfinite(diff), diff, np.inf)
    pos = np.argmin(masked, axis=1)
    rows = np.arange(close_htf.shape[0])
    lvl = q_lvl[rows, pos]
    dist = np.where(np.isfinite(masked[rows, pos]), masked[rows, pos] / np.maximum(ratr_htf, 1e-4), 6.0)
    strength = np.where(np.isfinite(lvl), q_str[rows, pos], 0.0)
    return lvl, dist, strength


def compute_institutional_grid(close: NDArray[np.float64], ratr: NDArray[np.float64]) -> dict[str, NDArray[np.float64]]:
    g25 = np.round(close / 25.0) * 25.0
    g10 = np.round(close / 10.0) * 10.0
    d25 = np.abs(close - g25) / np.maximum(ratr, 1e-4)
    d10 = np.abs(close - g10) / np.maximum(ratr, 1e-4)
    conf = 0.65 * np.clip(1.0 - d25 / 1.25, 0.0, 1.0) + 0.35 * np.clip(1.0 - d10 / 0.90, 0.0, 1.0)
    return {"grid25_lvl": g25, "grid10_lvl": g10, "grid_confluence": conf}


def _freeze_obj(obj: Any) -> Any:
    if isinstance(obj, np.ndarray):
        obj.setflags(write=False)
        return obj
    if isinstance(obj, Mapping):
        return MappingProxyType({k: _freeze_obj(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return tuple(_freeze_obj(v) for v in obj)
    return obj


def compute_opposing_momentum_and_precision(
    open_: NDArray[np.float64],
    high: NDArray[np.float64],
    low: NDArray[np.float64],
    close: NDArray[np.float64],
    volume: NDArray[np.float64],
    ratr: NDArray[np.float64],
) -> dict[str, NDArray[np.float64]]:
    """
    Sub-Ring 2.5B Precision Primitives (Zero-EMA, O(N) Strictly Causal):
      - `cloc_buy` / `cloc_sell`: Bar-close conviction in [0, 1]
      - `wick_rej_buy` / `wick_rej_sell`: Structural rejection wick ratio in [0, 1]
      - `om14_buy` / `om14_sell`: 14-bar opposing-impulse exhaustion ratio
      - `c3r_buy` / `c3r_sell`: 3-bar volatility-normalized reversal thrust
      - `amihud_abs`: Amihud volume-per-unit-body absorption intensity
    """
    n = close.shape[0]
    if n == 0:
        e = np.empty(0, dtype=np.float64)
        return {
            "cloc_buy": e, "cloc_sell": e, "wick_rej_buy": e, "wick_rej_sell": e,
            "om14_buy": e, "om14_sell": e, "c3r_buy": e, "c3r_sell": e, "amihud_abs": e,
        }

    rng = np.maximum(high - low, 1e-4)
    cloc_buy = np.clip((close - low) / rng, 0.0, 1.0)
    cloc_sell = np.clip((high - close) / rng, 0.0, 1.0)
    wick_rej_buy = np.clip((np.minimum(open_, close) - low) / rng, 0.0, 1.0)
    wick_rej_sell = np.clip((high - np.maximum(open_, close)) / rng, 0.0, 1.0)

    vol_rel = np.maximum(volume, 1e-6) / np.maximum(_csum_mean(np.maximum(volume, 1e-6), 24), 1e-6)
    body_atr = np.abs(close - open_) / np.maximum(ratr, 1e-4)
    amihud_abs = np.clip(vol_rel / (body_atr + 0.20), 0.0, 12.0)

    if n < 6:
        ones = np.ones(n, dtype=np.float64)
        return {
            "cloc_buy": cloc_buy, "cloc_sell": cloc_sell,
            "wick_rej_buy": wick_rej_buy, "wick_rej_sell": wick_rej_sell,
            "om14_buy": ones, "om14_sell": ones.copy(),
            "c3r_buy": 0.5 * ones, "c3r_sell": 0.5 * ones, "amihud_abs": amihud_abs,
        }

    bear_imp = np.maximum(open_ - close, 0.0) + 0.35 * (high - np.maximum(open_, close))
    bull_imp = np.maximum(close - open_, 0.0) + 0.35 * (np.minimum(open_, close) - low)
    cs_bear = np.concatenate(([0.0], np.cumsum(bear_imp)))
    cs_bull = np.concatenate(([0.0], np.cumsum(bull_imp)))

    idx = np.arange(n, dtype=np.int64)
    i0 = np.maximum(idx - 13, 0)
    im = np.maximum(idx - 5, 0)
    early_bear = (cs_bear[im + 1] - cs_bear[i0]) / np.maximum(im - i0 + 1, 1)
    late_bear = (cs_bear[idx + 1] - cs_bear[im + 1]) / np.maximum(idx - im, 1)
    early_bull = (cs_bull[im + 1] - cs_bull[i0]) / np.maximum(im - i0 + 1, 1)
    late_bull = (cs_bull[idx + 1] - cs_bull[im + 1]) / np.maximum(idx - im, 1)

    eps = 0.16 * ratr
    om14_buy = np.clip((early_bear + eps) / (late_bear + eps), 0.15, 5.0)
    om14_sell = np.clip((early_bull + eps) / (late_bull + eps), 0.15, 5.0)

    p1 = np.maximum(idx - 1, 0)
    p2 = np.maximum(idx - 2, 0)
    hi3 = np.maximum(high, np.maximum(high[p1], high[p2]))
    lo3 = np.minimum(low, np.minimum(low[p1], low[p2]))
    rng3 = np.maximum(hi3 - lo3, 1e-4)
    c3r_buy = np.clip(((close - lo3) / rng3) * np.clip(rng3 / np.maximum(1.5 * ratr, 1e-4), 0.4, 2.2), 0.0, 2.5)
    c3r_sell = np.clip(((hi3 - close) / rng3) * np.clip(rng3 / np.maximum(1.5 * ratr, 1e-4), 0.4, 2.2), 0.0, 2.5)

    return {
        "cloc_buy": cloc_buy, "cloc_sell": cloc_sell,
        "wick_rej_buy": wick_rej_buy, "wick_rej_sell": wick_rej_sell,
        "om14_buy": om14_buy, "om14_sell": om14_sell,
        "c3r_buy": c3r_buy, "c3r_sell": c3r_sell,
        "amihud_abs": amihud_abs,
    }

def compute_subring_2_5_ath_resistance(
    ts_ns: NDArray[np.int64],
    open_m1: NDArray[np.float64],
    high_m1: NDArray[np.float64],
    close_m1: NDArray[np.float64],
    r0_floor: NDArray[np.float64],
    m15_htf: Mapping[str, Any],
    kde_40h_m15: Mapping[str, NDArray[np.float64]],
    opp_wall_buy_kde: NDArray[np.float64],
    has_wall_above_m1: NDArray[np.float64],
    ratr_h1_m1: NDArray[np.float64],
    n_pre: int,
) -> dict[str, NDArray[np.float64]]:
    """
    Sub-Ring 2.5A Complete 4-Layer ATH Invisible Resistance Mechanics:
      (a) $25/$50/$100 Psychological Option-Strike Lattice fallback when in blue-sky ATH
      (b) Pre-OOS EVT POT-GPD + Slow Conformal Upside Excursion Ceiling (`r_ath_stretch`)
      (c) Live Order-Flow Absorption Wall (`ath_absorb_wall`: Amihud + Levy<0 + SJ+->SJ-)
      (d) Causal Parabolic Climax Acceleration Proxy (`parabolic_climax`: log-accel + cadence)
    """
    n_m1 = close_m1.shape[0]
    seal15 = m15_htf["seal_idx"]
    k15 = seal15.shape[0]
    n_pre_15 = max(32, int(np.searchsorted(seal15, n_pre, side="left")))

    # Strictly causal current-day D1 Open (known from minute 0 of each UTC day)
    day_id = (ts_ns // 1_000_000_000) // 86400
    day_chg = np.empty(n_m1, dtype=np.bool_)
    day_chg[0] = True
    day_chg[1:] = day_id[1:] != day_id[:-1]
    day_anchor_idx = np.maximum.accumulate(np.where(day_chg, np.arange(n_m1, dtype=np.int64), 0))
    curr_d1_open = open_m1[day_anchor_idx]

    # Causal running All-Time High & 30-day rolling discovery high
    prev_h = np.empty_like(high_m1)
    prev_h[0], prev_h[1:] = high_m1[0], high_m1[:-1]
    running_ath = np.maximum.accumulate(prev_h)
    c15 = m15_htf["close"]
    h15 = m15_htf["high"]
    o15 = m15_htf["open"]
    ratr15 = m15_htf["ratr"]

    w_30d = max(16, min(2880, k15)) if k15 > 0 else 16
    if k15 > 0:
        h15_prev = np.empty_like(h15)
        h15_prev[0], h15_prev[1:] = h15[0], h15[:-1]
        pad_30d = np.empty(k15 + w_30d - 1, dtype=np.float64)
        pad_30d[: w_30d - 1], pad_30d[w_30d - 1 :] = h15_prev[0], h15_prev
        hi_30d_15 = np.max(sliding_window_view(pad_30d, w_30d), axis=1)
        hi_30d_m1 = _broadcast_htf_to_m1(hi_30d_15, seal15, n_m1, fill_value=float(high_m1[0]))
    else:
        hi_30d_m1 = running_ath.copy()

    is_ath_zone = (
        (has_wall_above_m1 < 0.5)
        | (close_m1 >= running_ath - 0.50 * r0_floor)
        | (close_m1 >= hi_30d_m1 - 0.35 * r0_floor)
    )

    # (a) $25 / $50 / $100 Psychological Option-Strike Lattice Fallback
    next_25 = (np.floor(close_m1 / 25.0) + 1.0) * 25.0
    next_50 = (np.floor(close_m1 / 50.0) + 1.0) * 50.0
    next_100 = (np.floor(close_m1 / 100.0) + 1.0) * 100.0
    min_ahead = 1.45 * r0_floor
    strike_wall = np.where(
        (next_50 - close_m1) >= min_ahead,
        next_50,
        np.where(
            (next_100 - close_m1) >= min_ahead,
            next_100,
            np.where((next_25 + 25.0 - close_m1) >= min_ahead, next_25 + 25.0, next_50 + 50.0),
        ),
    )
    opp_wall_buy_eff = np.where(has_wall_above_m1 >= 0.5, opp_wall_buy_kde, strike_wall)

    if k15 == 0:
        z = np.zeros(n_m1, dtype=np.float64)
        return {
            "opp_wall_buy_eff": opp_wall_buy_eff,
            "is_ath_zone": is_ath_zone.astype(np.float64),
            "r_ath_stretch": z,
            "ath_absorb_wall": z.copy(),
            "parabolic_climax": z.copy(),
            "phi_ath_exhaust": z.copy(),
            "ath_climax_buy_veto": np.zeros(n_m1, dtype=np.bool_),
        }

    # (b) EVT POT-GPD + Slow Conformal Upside Excursion Ceiling (fitted strictly on Pre-OOS)
    atr_h1_15 = np.maximum(ratr_h1_m1[seal15], 1e-4)
    d1_o_15 = curr_d1_open[seal15]
    poc40_15 = kde_40h_m15["poc"]
    stretch_15 = (
        0.55 * np.maximum(c15 - poc40_15, 0.0) / atr_h1_15
        + 0.45 * np.maximum(c15 - d1_o_15, 0.0) / atr_h1_15
    )

    st_pre = stretch_15[:n_pre_15]
    u_90 = float(np.quantile(st_pre, 0.90)) if st_pre.size >= 16 else 1.50
    u_90 = max(u_90, 0.25)
    exc_pre = st_pre[st_pre > u_90] - u_90
    if exc_pre.size >= 16:
        m_exc = max(float(np.mean(exc_pre)), 0.10)
        v_exc = max(float(np.var(exc_pre)), 1e-6)
        xi_gpd = float(np.clip(0.5 * (1.0 - (m_exc * m_exc) / v_exc), -0.15, 0.35))
        beta_gpd = max(m_exc * (1.0 - xi_gpd), 0.10)
    else:
        xi_gpd, beta_gpd = 0.05, 0.50

    y_exc = np.maximum(stretch_15 - u_90, 0.0)
    if abs(xi_gpd) < 1e-4:
        cdf_gpd = 1.0 - np.exp(-y_exc / beta_gpd)
    else:
        inner = np.maximum(1.0 + (xi_gpd * y_exc) / beta_gpd, 1e-6)
        cdf_gpd = 1.0 - np.power(inner, -1.0 / xi_gpd)
    gpd_score = np.where(
        stretch_15 > u_90,
        0.55 + 0.45 * np.clip(cdf_gpd, 0.0, 1.0),
        0.55 * np.clip(stretch_15 / u_90, 0.0, 1.0),
    )

    w_conf = max(24, min(240, k15))
    pad_st = np.empty(k15 + w_conf - 1, dtype=np.float64)
    pad_st[: w_conf - 1], pad_st[w_conf - 1 :] = stretch_15[0], stretch_15
    q92_roll = np.maximum(np.quantile(sliding_window_view(pad_st, w_conf), 0.92, axis=1), 0.25)
    r_ath_15 = np.clip(0.55 * gpd_score + 0.45 * np.clip(stretch_15 / q92_roll, 0.0, 1.15) / 1.15, 0.0, 1.0)

    # (c) Live Order-Flow Absorption Wall Detector (Amihud + Levy<0 at Highs + SJ+->SJ-)
    amihud_15 = m15_htf["amihud_abs"]
    levy_15 = m15_htf["levy_pv"]
    bvc_15 = m15_htf["bvc_ofi"]
    sjp_15 = m15_htf["sj_plus"]
    sjm_15 = m15_htf["sj_minus"]

    w_hi12 = max(3, min(12, k15))
    pad_h12 = np.empty(k15 + w_hi12 - 1, dtype=np.float64)
    pad_h12[: w_hi12 - 1], pad_h12[w_hi12 - 1 :] = h15[0], h15
    hi12 = np.max(sliding_window_view(pad_h12, w_hi12), axis=1)
    near_local_high = np.exp(-0.80 * np.maximum(hi12 - h15, 0.0) / np.maximum(ratr15, 1e-4))

    sjp_prev = np.empty_like(sjp_15)
    sjp_prev[0], sjp_prev[1:] = sjp_15[0], sjp_15[:-1]
    w_j4 = max(2, min(4, k15))
    pad_j4 = np.empty(k15 + w_j4 - 1, dtype=np.float64)
    pad_j4[: w_j4 - 1], pad_j4[w_j4 - 1 :] = sjp_prev[0], sjp_prev
    prior_sjp_climax = np.max(sliding_window_view(pad_j4, w_j4), axis=1)
    sj_transition = np.clip(prior_sjp_climax * np.maximum(sjm_15 - 0.75 * sjp_15 + 0.15, 0.0) * 2.5, 0.0, 1.5)
    levy_flip_top = np.clip(-levy_15, 0.0, 2.5) * 0.40 + np.clip(-bvc_15, 0.0, 1.0) * 0.60

    abs_raw_15 = near_local_high * (
        0.35 * np.tanh(0.35 * amihud_15) + 0.40 * levy_flip_top + 0.25 * sj_transition
    )
    ath_abs_15, _, _ = fit_pre_oos_ramp(abs_raw_15, n_pre_15, q_low=0.20, q_high=0.92)

    # (d) Causal Parabolic Climax Acceleration Proxy (log-acceleration + shrinking pullback cadence)
    c_safe = np.maximum(c15, 1.0)
    idx15 = np.arange(k15, dtype=np.int64)
    c_m6 = c_safe[np.maximum(idx15 - 6, 0)]
    c_m12 = c_safe[np.maximum(idx15 - 12, 0)]
    v_now = np.log(c_safe / c_m6)
    v_prev = np.log(c_m6 / c_m12)
    log_accel = np.where(v_now > 0.0, np.maximum(v_now - v_prev, 0.0), 0.0) * (c15 / np.maximum(ratr15, 1e-4))
    up_cadence = _csum_mean((c15 > o15).astype(np.float64), 10)
    climax_raw_15 = log_accel * (0.40 + 0.60 * up_cadence) * (0.50 + 0.50 * r_ath_15)
    parabolic_15, _, _ = fit_pre_oos_ramp(climax_raw_15, n_pre_15, q_low=0.25, q_high=0.94)

    exhaust_15 = np.clip(0.40 * r_ath_15 + 0.35 * ath_abs_15 + 0.25 * parabolic_15, 0.0, 1.0)

    r_ath_m1 = _broadcast_htf_to_m1(r_ath_15, seal15, n_m1, fill_value=0.25)
    ath_abs_m1 = _broadcast_htf_to_m1(ath_abs_15, seal15, n_m1, fill_value=0.25)
    parabolic_m1 = _broadcast_htf_to_m1(parabolic_15, seal15, n_m1, fill_value=0.20)
    phi_ath_exhaust = _broadcast_htf_to_m1(exhaust_15, seal15, n_m1, fill_value=0.25)

    # Only veto late BUY top-chasing when stretched AND live absorption + parabolic climax co-occur
    ath_climax_buy_veto = (
        is_ath_zone & (r_ath_m1 >= 0.80) & (ath_abs_m1 >= 0.72) & (parabolic_m1 >= 0.70)
    )
    return {
        "opp_wall_buy_eff": opp_wall_buy_eff,
        "is_ath_zone": is_ath_zone.astype(np.float64),
        "r_ath_stretch": r_ath_m1,
        "ath_absorb_wall": ath_abs_m1,
        "parabolic_climax": parabolic_m1,
        "phi_ath_exhaust": phi_ath_exhaust,
        "ath_climax_buy_veto": ath_climax_buy_veto,
    }


def build_excalibur_planetary_bus(m1_data: Any, n_pre: int) -> Mapping[str, Any]:
    cols = _extract_m1_columns(m1_data)
    ts_ns = cols["ts_ns"]
    open_m1, high_m1, low_m1, close_m1 = cols["open"], cols["high"], cols["low"], cols["close"]
    vol_m1, spread_m1 = cols["volume"], cols["spread"]
    n_m1 = close_m1.shape[0]
    n_pre_c = max(64, min(int(n_pre), n_m1))

    tf_map = {"M3": 180, "M5": 300, "M10": 600, "M15": 900, "H1": 3600, "H4": 14400, "D1": 86400}
    htf: dict[str, dict[str, Any]] = {}
    scopes: dict[str, dict[str, Any]] = {}

    for name, sec in tf_map.items():
        r = resample_htf_causal(ts_ns, open_m1, high_m1, low_m1, close_m1, vol_m1, sec)
        seal = r["seal_idx"]
        ratr_h = rolling_median_mad_atr(r["high"], r["low"], r["close"], window=14)
        rs_gk = compute_rs_gk_vr(r["open"], r["high"], r["low"], r["close"], q_lag=4)
        flow_h = compute_bvc_vpin_signed_jumps(r["open"], r["close"], r["volume"], rs_gk["sigma_rs_pts"])
        levy_h = compute_levy_area_pv(r["close"], flow_h["bvc_net"], rs_gk["sigma_rs_pts"], window=8)
        prec_h = compute_opposing_momentum_and_precision(
            r["open"], r["high"], r["low"], r["close"], r["volume"], ratr_h
        )
        med_c = _rolling_median_1d(r["close"], window=12)
        drift_h = np.clip((r["close"] - med_c) / np.maximum(rs_gk["sigma_rs_pts"], 1e-4), -4.0, 4.0)
        zones_h = compute_vpin_fractal_zones(
            r["open"], r["high"], r["low"], r["close"], r["volume"], flow_h["vpin"], ratr_h
        )
        bo_l, bo_d, bo_s = _nearest_zone_stats_htf(r["close"], zones_h["bull_orig"], zones_h["s_bull_orig"], ratr_h)
        ro_l, ro_d, ro_s = _nearest_zone_stats_htf(r["close"], zones_h["bear_orig"], zones_h["s_bear_orig"], ratr_h)
        bb_l, bb_d, bb_s = _nearest_zone_stats_htf(r["close"], zones_h["bull_brk"], zones_h["s_bull_brk"], ratr_h)
        rb_l, rb_d, rb_s = _nearest_zone_stats_htf(r["close"], zones_h["bear_brk"], zones_h["s_bear_brk"], ratr_h)

        r.update({"ratr": ratr_h, **rs_gk, **flow_h, "levy_pv": levy_h, **prec_h, "drift": drift_h, **zones_h})
        htf[name] = r

        closed_mask = np.zeros(n_m1, dtype=np.bool_)
        closed_mask[seal] = True
        bcast = lambda arr, fv=0.0: _broadcast_htf_to_m1(arr, seal, n_m1, fill_value=fv)
        scopes[name] = {
            "open": bcast(r["open"], open_m1[0]),
            "high": bcast(r["high"], high_m1[0]),
            "low": bcast(r["low"], low_m1[0]),
            "close": bcast(r["close"], close_m1[0]),
            "ratr": bcast(ratr_h, float(ratr_h[0]) if ratr_h.size else 1.0),
            "sigma_rs": bcast(rs_gk["sigma_rs_pts"], 1.0),
            "gk_ratio": bcast(rs_gk["gk_ratio"], 1.0),
            "vr_q": bcast(rs_gk["vr_q"], 1.0),
            "vpin": bcast(flow_h["vpin"], 0.5),
            "bvc_ofi": bcast(flow_h["bvc_ofi"], 0.0),
            "sj_plus": bcast(flow_h["sj_plus"], 0.0),
            "sj_minus": bcast(flow_h["sj_minus"], 0.0),
            "levy_pv": bcast(levy_h, 0.0),
            "cloc_buy": bcast(prec_h["cloc_buy"], 0.5),
            "cloc_sell": bcast(prec_h["cloc_sell"], 0.5),
            "wick_rej_buy": bcast(prec_h["wick_rej_buy"], 0.2),
            "wick_rej_sell": bcast(prec_h["wick_rej_sell"], 0.2),
            "om14_buy": bcast(prec_h["om14_buy"], 1.0),
            "om14_sell": bcast(prec_h["om14_sell"], 1.0),
            "c3r_buy": bcast(prec_h["c3r_buy"], 0.5),
            "c3r_sell": bcast(prec_h["c3r_sell"], 0.5),
            "amihud_abs": bcast(prec_h["amihud_abs"], 1.0),
            "drift": bcast(drift_h, 0.0),
            "closed_mask": closed_mask,
            "nearest_bull_orig": bcast(bo_l, np.nan),
            "bull_orig_dist_atr": bcast(bo_d, 6.0),
            "s_bull_orig": bcast(bo_s, 0.0),
            "nearest_bear_orig": bcast(ro_l, np.nan),
            "bear_orig_dist_atr": bcast(ro_d, 6.0),
            "s_bear_orig": bcast(ro_s, 0.0),
            "nearest_bull_brk": bcast(bb_l, np.nan),
            "bull_brk_dist_atr": bcast(bb_d, 6.0),
            "s_bull_brk": bcast(bb_s, 0.0),
            "nearest_bear_brk": bcast(rb_l, np.nan),
            "bear_brk_dist_atr": bcast(rb_d, 6.0),
            "s_bear_brk": bcast(rb_s, 0.0),
        }

    m15 = htf["M15"]
    s15 = m15["seal_idx"]
    kde_raw = {
        "16h": compute_adaptive_kde_vp_kramers(
            m15["high"], m15["low"], m15["close"], m15["volume"],
            m15["vpin"], m15["ratr"], m15["sigma_rs_pts"], 64,
        ),
        "40h": compute_adaptive_kde_vp_kramers(
            m15["high"], m15["low"], m15["close"], m15["volume"],
            m15["vpin"], m15["ratr"], m15["sigma_rs_pts"], 160,
        ),
        "H4": compute_adaptive_kde_vp_kramers(
            m15["high"], m15["low"], m15["close"], m15["volume"],
            m15["vpin"], m15["ratr"], m15["sigma_rs_pts"], 16,
        ),
    }
    kde_m1 = {
        hk: {
            k: _broadcast_htf_to_m1(
                v,
                s15,
                n_m1,
                fill_value=1.0 if "has_wall" in k else (0.5 if ("esc" in k or "air" in k) else close_m1[0]),
            )
            for k, v in vd.items()
        }
        for hk, vd in kde_raw.items()
    }

    h_perm_m15 = compute_permutation_entropy_d3(m15["close"], window=30)
    h_perm = _broadcast_htf_to_m1(h_perm_m15, s15, n_m1, fill_value=0.5)

    r0_m15 = compute_slow_conformal_r0(
        m15["high"], m15["low"], m15["close"], m15["ratr"], window=128, alpha=0.20
    )
    r0_init = float(np.clip(0.0044 * float(close_m1[0]), 11.40, 16.20))
    r0_floor = _broadcast_htf_to_m1(r0_m15, s15, n_m1, fill_value=r0_init)

    # Sub-Ring 2.5A: 4-Layer ATH Invisible Resistance + $25/$50/$100 Option-Strike Lattice
    ath_sub = compute_subring_2_5_ath_resistance(
        ts_ns=ts_ns,
        open_m1=open_m1,
        high_m1=high_m1,
        close_m1=close_m1,
        r0_floor=r0_floor,
        m15_htf=m15,
        kde_40h_m15=kde_raw["40h"],
        opp_wall_buy_kde=kde_m1["40h"]["opp_hvn_above"],
        has_wall_above_m1=kde_m1["40h"]["has_wall_above"],
        ratr_h1_m1=scopes["H1"]["ratr"],
        n_pre=n_pre_c,
    )

    opp_wall_buy = ath_sub["opp_wall_buy_eff"].copy()
    opp_wall_sell = kde_m1["40h"]["opp_hvn_below"].copy()
    h1_rb = scopes["H1"]["nearest_bear_brk"]
    h1_bb = scopes["H1"]["nearest_bull_brk"]
    valid_rb = np.isfinite(h1_rb) & (h1_rb > close_m1 + 0.65 * r0_floor) & (scopes["H1"]["s_bear_brk"] >= 0.78)
    valid_bb = np.isfinite(h1_bb) & (h1_bb < close_m1 - 0.65 * r0_floor) & (scopes["H1"]["s_bull_brk"] >= 0.78)
    opp_wall_buy = np.where(valid_rb, np.minimum(opp_wall_buy, h1_rb), opp_wall_buy)
    opp_wall_sell = np.where(valid_bb, np.maximum(opp_wall_sell, h1_bb), opp_wall_sell)

    room_buy = np.maximum(opp_wall_buy - close_m1, 0.0)
    room_sell = np.maximum(close_m1 - opp_wall_sell, 0.0)

    # Crisp Macro Posture Shields (eliminating Pre-H1 BUY knife-catching & blind ATH climax buys)
    macro_buy_ok = (
        ~((scopes["H4"]["drift"] < -0.75) & (scopes["D1"]["drift"] < -0.45))
        & ~((scopes["H1"]["drift"] < -1.15) & (scopes["H4"]["drift"] < -0.35))
        & ~((scopes["H1"]["drift"] < -1.35) & (scopes["M15"]["sj_minus"] > 1.25 * scopes["M15"]["sj_plus"] + 0.10))
        & (~ath_sub["ath_climax_buy_veto"])
    )
    macro_sell_ok = (
        ~((scopes["H4"]["drift"] > 1.15) & (scopes["D1"]["drift"] > 0.75) & (ath_sub["phi_ath_exhaust"] < 0.62))
        & ~((scopes["H1"]["drift"] > 1.55) & (scopes["M15"]["sj_plus"] > 1.35 * scopes["M15"]["sj_minus"] + 0.12))
    )
    clear_buy = (room_buy >= 1.15 * r0_floor) & macro_buy_ok
    clear_sell = (room_sell >= 1.15 * r0_floor) & macro_sell_ok

    grid = compute_institutional_grid(close_m1, scopes["M15"]["ratr"])

    disp_raw = (
        0.45 * (np.abs(scopes["M5"]["drift"]) * scopes["M5"]["vr_q"] / np.maximum(scopes["M5"]["gk_ratio"], 0.25))
        + 0.35 * (np.abs(scopes["M15"]["drift"]) * scopes["M15"]["vr_q"] / np.maximum(scopes["M15"]["gk_ratio"], 0.25))
        + 0.20 * scopes["H1"]["vr_q"]
    )
    phi_disp, _, _ = fit_pre_oos_ramp(disp_raw, n_pre_c, q_low=0.18, q_high=0.84)
    theta_exp = float(np.median(phi_disp[:n_pre_c]))

    air_b_raw = 0.55 * (0.60 * kde_m1["16h"]["k_esc_up"] + 0.40 * kde_m1["16h"]["air_up"]) + 0.45 * (
        0.60 * kde_m1["40h"]["k_esc_up"] + 0.40 * kde_m1["40h"]["air_up"]
    )
    air_s_raw = 0.55 * (0.60 * kde_m1["16h"]["k_esc_dn"] + 0.40 * kde_m1["16h"]["air_dn"]) + 0.45 * (
        0.60 * kde_m1["40h"]["k_esc_dn"] + 0.40 * kde_m1["40h"]["air_dn"]
    )
    phi_air_buy, _, _ = fit_pre_oos_ramp(air_b_raw, n_pre_c, q_low=0.18, q_high=0.85)
    phi_air_sell, _, _ = fit_pre_oos_ramp(air_s_raw, n_pre_c, q_low=0.18, q_high=0.85)

    vp_posture = np.clip((close_m1 - kde_m1["40h"]["poc"]) / np.maximum(scopes["H1"]["sigma_rs"], 1e-4), -3.5, 3.5)
    feat_mat = np.column_stack([
        scopes["M5"]["drift"] * scopes["M5"]["vr_q"],
        scopes["M15"]["drift"] * scopes["M15"]["vr_q"],
        scopes["H1"]["drift"],
        scopes["H4"]["drift"],
        scopes["D1"]["drift"],
        vp_posture,
    ])
    horizon_m1 = 60
    fit_end = max(64, n_pre_c - horizon_m1)
    x_fit = np.nan_to_num(feat_mat[:fit_end], nan=0.0)
    y_fit = np.clip(
        (close_m1[horizon_m1 : fit_end + horizon_m1] - close_m1[:fit_end]) / np.maximum(r0_floor[:fit_end], 1e-4),
        -4.0,
        4.0,
    )
    ridge_w = np.linalg.solve(x_fit.T @ x_fit + 300.0 * np.eye(6), x_fit.T @ y_fit)
    ridge_pred = np.nan_to_num(feat_mat, nan=0.0) @ ridge_w
    align_raw = 0.60 * (ridge_pred / (np.std(ridge_pred[:n_pre_c]) + 1e-6)) + 0.40 * np.mean(
        np.sign(np.nan_to_num(feat_mat)), axis=1
    )
    phi_align_buy, _, _ = fit_pre_oos_ramp(align_raw, n_pre_c, q_low=0.18, q_high=0.82)
    phi_align_sell, _, _ = fit_pre_oos_ramp(-align_raw, n_pre_c, q_low=0.18, q_high=0.82)

    atr_ref = scopes["M15"]["ratr"]
    val40_d = np.abs(close_m1 - kde_m1["40h"]["val"]) / np.maximum(atr_ref, 1e-4)
    vah40_d = np.abs(close_m1 - kde_m1["40h"]["vah"]) / np.maximum(atr_ref, 1e-4)
    h4_b_d = np.minimum(np.abs(close_m1 - kde_m1["H4"]["val"]), np.abs(close_m1 - kde_m1["H4"]["poc"])) / np.maximum(
        atr_ref, 1e-4
    )
    h4_s_d = np.minimum(np.abs(close_m1 - kde_m1["H4"]["vah"]), np.abs(close_m1 - kde_m1["H4"]["poc"])) / np.maximum(
        atr_ref, 1e-4
    )
    h1_b_z = np.exp(-0.65 * np.minimum(scopes["H1"]["bull_orig_dist_atr"], scopes["H1"]["bull_brk_dist_atr"])) * (
        0.60 + 0.35 * np.maximum(scopes["H1"]["s_bull_orig"], scopes["H1"]["s_bull_brk"])
    )
    h1_s_z = np.exp(-0.65 * np.minimum(scopes["H1"]["bear_orig_dist_atr"], scopes["H1"]["bear_brk_dist_atr"])) * (
        0.60 + 0.35 * np.maximum(scopes["H1"]["s_bear_orig"], scopes["H1"]["s_bear_brk"])
    )

    for sc_name in ("M3", "M5", "M10", "M15"):
        sc = scopes[sc_name]
        sc_bz = np.exp(-0.75 * np.minimum(sc["bull_orig_dist_atr"], sc["bull_brk_dist_atr"])) * (
            0.60 + 0.35 * np.maximum(sc["s_bull_orig"], sc["s_bull_brk"])
        )
        sc_sz = np.exp(-0.75 * np.minimum(sc["bear_orig_dist_atr"], sc["bear_brk_dist_atr"])) * (
            0.60 + 0.35 * np.maximum(sc["s_bear_orig"], sc["s_bear_brk"])
        )
        loc_b = (
            0.30 * sc_bz
            + 0.25 * h1_b_z
            + 0.25 * np.exp(-0.70 * np.minimum(val40_d, h4_b_d))
            + 0.20 * grid["grid_confluence"]
        )
        loc_s = (
            0.30 * sc_sz
            + 0.25 * h1_s_z
            + 0.25 * np.exp(-0.70 * np.minimum(vah40_d, h4_s_d))
            + 0.20 * grid["grid_confluence"]
        )

        # Sub-Ring 2.5B Precision Score blended with Order-Flow & ATH Exhaustion
        prec_b_raw = (
            0.35 * sc["cloc_buy"]
            + 0.25 * np.tanh(0.60 * (sc["om14_buy"] - 1.0))
            + 0.25 * np.tanh(0.85 * sc["c3r_buy"])
            + 0.15 * sc["wick_rej_buy"]
        )
        prec_s_raw = (
            0.35 * sc["cloc_sell"]
            + 0.25 * np.tanh(0.60 * (sc["om14_sell"] - 1.0))
            + 0.25 * np.tanh(0.85 * sc["c3r_sell"])
            + 0.15 * sc["wick_rej_sell"]
        )
        sc["phi_prec_buy"], _, _ = fit_pre_oos_ramp(prec_b_raw, n_pre_c, q_low=0.20, q_high=0.86)
        sc["phi_prec_sell"], _, _ = fit_pre_oos_ramp(prec_s_raw, n_pre_c, q_low=0.20, q_high=0.86)

        levy_n = np.tanh(0.65 * sc["levy_pv"])
        flow_b = (
            0.25 * (-levy_n)
            + 0.25 * sc["bvc_ofi"]
            + 0.15 * (sc["sj_plus"] - 0.85 * sc["sj_minus"])
            + 0.35 * prec_b_raw
            - 0.15 * ath_sub["ath_absorb_wall"] * ath_sub["r_ath_stretch"]
        )
        flow_s = (
            0.28 * (sc["vpin"] * (sc["sj_minus"] - 0.75 * sc["sj_plus"]))
            - 0.22 * sc["bvc_ofi"]
            + 0.15 * np.where(sc["bvc_ofi"] < 0.0, np.abs(levy_n), -levy_n)
            + 0.35 * prec_s_raw
            + 0.15 * ath_sub["phi_ath_exhaust"] * ath_sub["is_ath_zone"]
        )

        sc["phi_loc_buy"], _, _ = fit_pre_oos_ramp(loc_b, n_pre_c, q_low=0.20, q_high=0.88)
        sc["phi_loc_sell"], _, _ = fit_pre_oos_ramp(loc_s, n_pre_c, q_low=0.20, q_high=0.88)
        sc["phi_flow_buy"], _, _ = fit_pre_oos_ramp(flow_b, n_pre_c, q_low=0.20, q_high=0.86)
        sc["phi_flow_sell"], _, _ = fit_pre_oos_ramp(flow_s, n_pre_c, q_low=0.20, q_high=0.86)

    return _freeze_obj({
        "n_bars": n_m1,
        "n_pre": n_pre_c,
        "ts_ns": ts_ns,
        "open": open_m1,
        "high": high_m1,
        "low": low_m1,
        "close": close_m1,
        "volume": vol_m1,
        "spread": spread_m1,
        "theta_exp": theta_exp,
        "ridge_weights": ridge_w,
        "r0_floor": r0_floor,
        "H_p": h_perm,
        "opp_wall_buy": opp_wall_buy,
        "opp_wall_sell": opp_wall_sell,
        "room_buy": room_buy,
        "room_sell": room_sell,
        "macro_buy_ok": macro_buy_ok,
        "macro_sell_ok": macro_sell_ok,
        "clear_buy": clear_buy,
        "clear_sell": clear_sell,
        "is_ath_zone": ath_sub["is_ath_zone"],
        "r_ath_stretch": ath_sub["r_ath_stretch"],
        "ath_absorb_wall": ath_sub["ath_absorb_wall"],
        "parabolic_climax": ath_sub["parabolic_climax"],
        "phi_ath_exhaust": ath_sub["phi_ath_exhaust"],
        "phi_loc_buy": scopes["M15"]["phi_loc_buy"],
        "phi_loc_sell": scopes["M15"]["phi_loc_sell"],
        "phi_disp": phi_disp,
        "phi_flow_buy": scopes["M15"]["phi_flow_buy"],
        "phi_flow_sell": scopes["M15"]["phi_flow_sell"],
        "phi_air_buy": phi_air_buy,
        "phi_air_sell": phi_air_sell,
        "phi_align_buy": phi_align_buy,
        "phi_align_sell": phi_align_sell,
        "kde_vp": kde_m1,
        "grid": grid,
        "scopes": scopes,
    })


# ============================================================================
# Z15 EXCALIBUR PART 2 OF 3: RING 4 — 8 STATELESS ASYMMETRIC MODULES,
# NON-OVERLAPPING OCCUPANCY, UNCAPPED PRE-OOS TAU CALIBRATION & REGISTRY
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


def _normalize_spread_causal(spread_raw: NDArray[np.float64], n_pre: int) -> NDArray[np.float64]:
    sample = spread_raw[: max(1, min(int(n_pre), spread_raw.shape[0]))]
    med = float(np.median(np.abs(sample))) if sample.size else 0.20
    scale = 0.01 if med > 2.5 else 1.0
    return np.clip(spread_raw * scale, 0.04, 2.50)


def resolve_entry_bracket_spec(
    role: RoleType,
    g_exp: float,
    theta_exp: float,
    side: int,
    entry_price: float,
    risk_pts: float,
    opp_wall_price: float,
) -> tuple[TicketMode, float, float, float, float, float, float, bool]:
    """
    Z15.2 High-WR Deterministic Entry Bracket Geometry (Zero 0.00R Breakevens):
      - FREE_RATCHET_2STAGE (P, high g_exp): 28% insurance clip at +1.15R, Stage-1 SL -0.18R
        (guarantees positive trade PnL even on full Stage-1 pullback!), Stage-2 +1.10R @ +2.05R, TP2 +3.20R.
      - DOWNSHIFT_CLIP (P, low g_exp): 55% clip at +1.10R, Stage-1 SL -0.20R, Stage-2 +1.00R @ +1.95R, TP2 +2.75R.
      - ELASTIC_CASH60 (E stabilizer): 65% clip at +1.05R, Stage-1 SL -0.16R, Stage-2 +0.70R @ +1.75R, TP2 +2.15R.
    """
    if role == "P":
        if g_exp >= theta_exp:
            mode: TicketMode = "FREE_RATCHET_2STAGE"
            tp1_r, tp1_clip, stage1_r = 1.15, 0.28, -0.18
            stage2_trig_r, stage2_r = 2.05, 1.10
            nom_tp2_r, min_wall_r = 3.20, 2.25
        else:
            mode = "DOWNSHIFT_CLIP"
            tp1_r, tp1_clip, stage1_r = 1.10, 0.55, -0.20
            stage2_trig_r, stage2_r = 1.95, 1.00
            nom_tp2_r, min_wall_r = 2.75, 2.10
    else:
        mode = "ELASTIC_CASH60"
        tp1_r, tp1_clip, stage1_r = 1.05, 0.65, -0.16
        stage2_trig_r, stage2_r = 1.75, 0.70
        nom_tp2_r, min_wall_r = 2.15, 1.65

    r_safe = max(risk_pts, 1e-4)
    wall_dist_r = (side * (opp_wall_price - entry_price)) / r_safe if np.isfinite(opp_wall_price) else np.inf
    if (wall_dist_r >= min_wall_r + 0.20) and (wall_dist_r - 0.20 < nom_tp2_r):
        tp2_r = float(max(wall_dist_r - 0.20, stage2_trig_r + 0.15))
        wall_capped = True
    else:
        tp2_r = nom_tp2_r
        wall_capped = False

    return mode, tp1_r, tp1_clip, stage1_r, stage2_trig_r, stage2_r, tp2_r, wall_capped


def _estimate_occupancy_exit_bar(
    open_m1: NDArray[np.float64],
    high_m1: NDArray[np.float64],
    low_m1: NDArray[np.float64],
    spread_px: NDArray[np.float64],
    bar_idx: int,
    bound_bar: int,
    side: int,
    entry_price: float,
    sl_price: float,
    risk_pts: float,
    tp1_r: float,
    stage1_r: float,
    stage2_trig_r: float,
    stage2_r: float,
    tp2_r: float,
    max_hold_bars: int = 1440,
) -> int:
    """
    Lightweight Worst-Case M1 SL-before-TP occupancy exit resolver bounded by `bound_bar`.
    Strictly causal at any subsequent candidate bar `b_next` via `b_next > exit_bar`.
    """
    if bound_bar <= bar_idx:
        return bar_idx
    exec_bar = min(bar_idx + 1, bound_bar)
    end_bar = min(exec_bar + max_hold_bars, bound_bar)

    fill_px = float(open_m1[exec_bar]) + 0.5 * float(spread_px[exec_bar]) * side
    base_risk = max(risk_pts, 1e-4)
    dist_sl = side * (fill_px - sl_price)
    tp1_abs = entry_price + side * tp1_r * base_risk
    dist_tp1 = side * (tp1_abs - fill_px)

    if (dist_sl >= 0.35 * base_risk) and (dist_tp1 >= 0.35 * base_risk):
        eff_sl = sl_price
        act_r = max(dist_sl, 1e-4)
        eff_tp1 = tp1_abs
        eff_tp2 = entry_price + side * tp2_r * base_risk
    else:
        act_r = base_risk
        eff_sl = fill_px - side * act_r
        eff_tp1 = fill_px + side * tp1_r * act_r
        eff_tp2 = fill_px + side * tp2_r * act_r

    eff_s1_sl = fill_px + side * stage1_r * act_r
    eff_s2_trig = fill_px + side * stage2_trig_r * act_r
    eff_s2_sl = fill_px + side * stage2_r * act_r

    hi_seg = high_m1[exec_bar : end_bar + 1]
    lo_seg = low_m1[exec_bar : end_bar + 1]
    m = hi_seg.shape[0]
    if m == 0:
        return exec_bar

    sl_hits = (lo_seg <= eff_sl) if side == 1 else (hi_seg >= eff_sl)
    tp1_hits = (hi_seg >= eff_tp1) if side == 1 else (lo_seg <= eff_tp1)
    f_sl = int(np.argmax(sl_hits)) if np.any(sl_hits) else m
    f_tp1 = int(np.argmax(tp1_hits)) if np.any(tp1_hits) else m

    if f_sl <= f_tp1 and f_sl < m:
        return exec_bar + f_sl
    if f_tp1 >= m:
        return end_bar

    s1_start = exec_bar + f_tp1 + 1
    if s1_start > end_bar:
        return exec_bar + f_tp1

    hi_s1 = high_m1[s1_start : end_bar + 1]
    lo_s1 = low_m1[s1_start : end_bar + 1]
    m2 = hi_s1.shape[0]

    s1_sl_hits = (lo_s1 <= eff_s1_sl) if side == 1 else (hi_s1 >= eff_s1_sl)
    s2_tr_hits = (hi_s1 >= eff_s2_trig) if side == 1 else (lo_s1 <= eff_s2_trig)
    tp2_hits = (hi_s1 >= eff_tp2) if side == 1 else (lo_s1 <= eff_tp2)

    f_s1 = int(np.argmax(s1_sl_hits)) if np.any(s1_sl_hits) else m2
    f_tr2 = int(np.argmax(s2_tr_hits)) if np.any(s2_tr_hits) else m2
    f_tp2 = int(np.argmax(tp2_hits)) if np.any(tp2_hits) else m2

    if f_s1 <= f_tr2 and f_s1 <= f_tp2 and f_s1 < m2:
        return s1_start + f_s1
    if f_tp2 <= f_tr2 and f_tp2 < m2:
        return s1_start + f_tp2
    if f_tr2 >= m2:
        return end_bar

    s2_start = s1_start + f_tr2 + 1
    if s2_start > end_bar:
        return s1_start + f_tr2

    hi_s2 = high_m1[s2_start : end_bar + 1]
    lo_s2 = low_m1[s2_start : end_bar + 1]
    m3 = hi_s2.shape[0]
    s2_sl_hits = (lo_s2 <= eff_s2_sl) if side == 1 else (hi_s2 >= eff_s2_sl)
    tp2_rem = (hi_s2 >= eff_tp2) if side == 1 else (lo_s2 <= eff_tp2)

    f_s2 = int(np.argmax(s2_sl_hits)) if np.any(s2_sl_hits) else m3
    f_tp2_r = int(np.argmax(tp2_rem)) if np.any(tp2_rem) else m3
    if f_s2 <= f_tp2_r and f_s2 < m3:
        return s2_start + f_s2
    if f_tp2_r < m3:
        return s2_start + f_tp2_r
    return end_bar


def calibrate_module_tau_pre_oos(
    cand_bars_pre: NDArray[np.int64],
    cand_energy_pre: NDArray[np.float64],
    cand_exits_pre: NDArray[np.int64],
    spec: ModuleSpec,
) -> float:
    """
    Uncapped [0.40, 0.9995] Pre-OOS tau_m calibration with non-overlapping occupancy.
    Strictly zero OOS leakage: all inputs are pre-sliced and exit-bounded inside [0:n_pre).
    """
    if cand_bars_pre.size == 0:
        return spec.default_tau

    tau_lo = 0.40
    tau_hi = 0.9995
    cooldown = spec.cooldown_bars
    target = spec.target_pre_trades
    b_list = cand_bars_pre.tolist()
    e_list = cand_energy_pre.tolist()
    x_list = cand_exits_pre.tolist()

    def _count_occupied(tau_val: float) -> int:
        cnt = 0
        last_entry = -1_000_000_000
        active_exit = -1
        for b_idx, ener, ex_bar in zip(b_list, e_list, x_list):
            if ener >= tau_val and b_idx > active_exit and (b_idx - last_entry) >= cooldown:
                cnt += 1
                last_entry = b_idx
                active_exit = ex_bar
        return cnt

    c_lo = _count_occupied(tau_lo)
    if c_lo <= target:
        return tau_lo
    c_hi = _count_occupied(tau_hi)
    if c_hi >= target:
        return tau_hi

    lo, hi = tau_lo, tau_hi
    best_tau = spec.default_tau
    best_err = 1_000_000_000
    for _ in range(28):
        mid = 0.5 * (lo + hi)
        c_mid = _count_occupied(mid)
        err = abs(c_mid - target)
        if err < best_err or (err == best_err and mid > best_tau):
            best_err = err
            best_tau = mid
        if c_mid > target:
            lo = mid
        elif c_mid < target:
            hi = mid
        else:
            best_tau = mid
            best_err = 0
            break

    # Check empirical energy quantiles near target to guard against greedy slot step-jumps
    if best_err > 1 and cand_energy_pre.size >= target:
        e_sorted = np.sort(cand_energy_pre)
        for mult in (1.0, 1.25, 1.5, 2.0, 2.5, 3.2):
            k_pos = max(0, e_sorted.size - int(round(target * mult)))
            probe = float(np.clip(e_sorted[k_pos], tau_lo, tau_hi))
            c_pr = _count_occupied(probe)
            err_pr = abs(c_pr - target)
            if err_pr < best_err or (err_pr == best_err and probe > best_tau):
                best_err = err_pr
                best_tau = probe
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
    invert_air_for_energy: bool = False,
) -> list[ModuleIntent]:
    k = seal_idx.shape[0]
    if k == 0:
        return []

    n_bars = int(bus["n_bars"])
    n_pre_k = int(np.searchsorted(seal_idx, n_pre, side="left"))
    warmup_m1 = min(2400, max(60, n_pre // 15))
    warm_mask = seal_idx >= warmup_m1

    sc = bus["scopes"][spec.scope]
    loc_b_spec_raw, _, _ = fit_pre_oos_ramp(
        np.exp(-0.75 * np.maximum(loc_buy_anchor_dist, 0.0)),
        max(16, n_pre_k),
        q_low=0.10,
        q_high=0.995,
    )
    loc_s_spec_raw, _, _ = fit_pre_oos_ramp(
        np.exp(-0.75 * np.maximum(loc_sell_anchor_dist, 0.0)),
        max(16, n_pre_k),
        q_low=0.10,
        q_high=0.995,
    )
    phi_loc_b = 0.55 * (0.992 * loc_b_spec_raw) + 0.45 * sc["phi_loc_buy"][seal_idx]
    phi_loc_s = 0.55 * (0.992 * loc_s_spec_raw) + 0.45 * sc["phi_loc_sell"][seal_idx]

    g_exp_arr = bus["phi_disp"][seal_idx]
    phi_disp_e = (1.0 - g_exp_arr) if invert_disp_for_energy else g_exp_arr
    phi_flow_b = sc["phi_flow_buy"][seal_idx]
    phi_flow_s = sc["phi_flow_sell"][seal_idx]
    phi_prec_b = sc["phi_prec_buy"][seal_idx]
    phi_prec_s = sc["phi_prec_sell"][seal_idx]

    raw_air_b = bus["phi_air_buy"][seal_idx]
    raw_air_s = bus["phi_air_sell"][seal_idx]
    phi_air_b = (1.0 - raw_air_b) if invert_air_for_energy else raw_air_b
    phi_air_s = (1.0 - raw_air_s) if invert_air_for_energy else raw_air_s

    phi_aln_b = bus["phi_align_buy"][seal_idx]
    phi_aln_s = bus["phi_align_sell"][seal_idx]

    w_loc, w_disp, w_flow, w_air, w_aln = spec.weights
    core_e_b = w_loc * phi_loc_b + w_disp * phi_disp_e + w_flow * phi_flow_b + w_air * phi_air_b + w_aln * phi_aln_b
    core_e_s = w_loc * phi_loc_s + w_disp * phi_disp_e + w_flow * phi_flow_s + w_air * phi_air_s + w_aln * phi_aln_s

    # Blend Sub-Ring 2.5B precision conviction while keeping E_m < 0.9992 for uncapped bisection
    e_buy = np.minimum(0.82 * core_e_b + 0.18 * (0.992 * phi_prec_b), 0.9990)
    e_sell = np.minimum(0.82 * core_e_s + 0.18 * (0.992 * phi_prec_s), 0.9990)

    b_ok = buy_cond & warm_mask & bus["clear_buy"][seal_idx]
    s_ok = sell_cond & warm_mask & bus["clear_sell"][seal_idx]
    both = b_ok & s_ok
    if np.any(both):
        b_ok = np.where(both, e_buy >= e_sell, b_ok)
        s_ok = np.where(both, e_sell > e_buy, s_ok)

    cand_pos = np.flatnonzero(b_ok | s_ok)
    if cand_pos.size == 0:
        return []

    cand_bars = seal_idx[cand_pos]
    cand_is_buy = b_ok[cand_pos]
    cand_energy = np.where(cand_is_buy, e_buy[cand_pos], e_sell[cand_pos])

    open_m1, high_m1, low_m1, close_m1 = bus["open"], bus["high"], bus["low"], bus["close"]
    spread_px = _normalize_spread_causal(bus["spread"], n_pre)
    r0_floor_m1 = bus["r0_floor"]
    ratr_m15_m1 = bus["scopes"]["M15"]["ratr"]
    opp_w_buy_m1 = bus["opp_wall_buy"]
    opp_w_sell_m1 = bus["opp_wall_sell"]
    ratr_tf = sc["ratr"][seal_idx]
    theta_exp = float(bus["theta_exp"])

    n_cand = cand_pos.size
    cand_entry = np.empty(n_cand, dtype=np.float64)
    cand_sl = np.empty(n_cand, dtype=np.float64)
    cand_risk = np.empty(n_cand, dtype=np.float64)
    cand_wall = np.empty(n_cand, dtype=np.float64)
    cand_tp1_r = np.empty(n_cand, dtype=np.float64)
    cand_s1_r = np.empty(n_cand, dtype=np.float64)
    cand_s2_tr = np.empty(n_cand, dtype=np.float64)
    cand_s2_r = np.empty(n_cand, dtype=np.float64)
    cand_tp2_r = np.empty(n_cand, dtype=np.float64)

    for idx_c, (pos, b_idx, is_buy) in enumerate(
        zip(cand_pos.tolist(), cand_bars.tolist(), cand_is_buy.tolist())
    ):
        entry = float(close_m1[b_idx])
        atr_h = float(ratr_tf[pos])
        r0_here = float(r0_floor_m1[b_idx])
        atr15_here = float(ratr_m15_m1[b_idx])

        # Guarantee R0 >= 1.20x M15 rATR (eliminating <15m FastSL whipsaws) while capping <= $22.5
        r0_min = max(r0_here * spec.r0_floor_mult, 1.20 * atr15_here)
        r0_max = max(r0_min + 1.25, min(spec.max_sl_pts, 1.48 * r0_here))
        side = 1 if is_buy else -1

        if is_buy:
            raw_sl = min(float(sl_anchor_buy[pos]), entry - spec.sl_atr_mult * atr_h)
            risk_pts = float(np.clip(entry - raw_sl, r0_min, r0_max))
            sl_px = entry - risk_pts
            opp_w = float(opp_w_buy_m1[b_idx])
        else:
            raw_sl = max(float(sl_anchor_sell[pos]), entry + spec.sl_atr_mult * atr_h)
            risk_pts = float(np.clip(raw_sl - entry, r0_min, r0_max))
            sl_px = entry + risk_pts
            opp_w = float(opp_w_sell_m1[b_idx])

        _, tp1_r, _, s1_r, s2_tr, s2_r, tp2_r, _ = resolve_entry_bracket_spec(
            spec.role, float(g_exp_arr[pos]), theta_exp, side, entry, risk_pts, opp_w
        )
        cand_entry[idx_c] = entry
        cand_sl[idx_c] = sl_px
        cand_risk[idx_c] = risk_pts
        cand_wall[idx_c] = opp_w
        cand_tp1_r[idx_c] = tp1_r
        cand_s1_r[idx_c] = s1_r
        cand_s2_tr[idx_c] = s2_tr
        cand_s2_r[idx_c] = s2_r
        cand_tp2_r[idx_c] = tp2_r

    pre_mask = cand_bars < n_pre
    pre_indices = np.flatnonzero(pre_mask)
    pre_exits = np.empty(pre_indices.size, dtype=np.int64)
    bound_pre = max(0, n_pre - 1)
    for j_pre, idx_c in enumerate(pre_indices.tolist()):
        pre_exits[j_pre] = _estimate_occupancy_exit_bar(
            open_m1, high_m1, low_m1, spread_px,
            int(cand_bars[idx_c]), bound_pre,
            1 if cand_is_buy[idx_c] else -1,
            float(cand_entry[idx_c]), float(cand_sl[idx_c]), float(cand_risk[idx_c]),
            float(cand_tp1_r[idx_c]), float(cand_s1_r[idx_c]),
            float(cand_s2_tr[idx_c]), float(cand_s2_r[idx_c]), float(cand_tp2_r[idx_c]),
        )

    tau_m = calibrate_module_tau_pre_oos(
        cand_bars[pre_mask], cand_energy[pre_mask], pre_exits, spec
    )

    intents: list[ModuleIntent] = []
    last_entry_bar = -1_000_000_000
    active_exit_bar = -1
    cooldown = spec.cooldown_bars
    bound_full = n_bars - 1

    for idx_c, (pos, b_idx, is_buy, ener) in enumerate(
        zip(cand_pos.tolist(), cand_bars.tolist(), cand_is_buy.tolist(), cand_energy.tolist())
    ):
        if ener < tau_m or b_idx <= active_exit_bar or (b_idx - last_entry_bar) < cooldown:
            continue

        side = 1 if is_buy else -1
        active_exit_bar = _estimate_occupancy_exit_bar(
            open_m1, high_m1, low_m1, spread_px,
            b_idx, bound_full, side,
            float(cand_entry[idx_c]), float(cand_sl[idx_c]), float(cand_risk[idx_c]),
            float(cand_tp1_r[idx_c]), float(cand_s1_r[idx_c]),
            float(cand_s2_tr[idx_c]), float(cand_s2_r[idx_c]), float(cand_tp2_r[idx_c]),
        )
        last_entry_bar = b_idx

        if is_buy:
            p_vec = (
                float(phi_loc_b[pos]), float(phi_disp_e[pos]),
                float(phi_flow_b[pos]), float(phi_air_b[pos]), float(phi_aln_b[pos]),
            )
            tag = buy_tag
        else:
            p_vec = (
                float(phi_loc_s[pos]), float(phi_disp_e[pos]),
                float(phi_flow_s[pos]), float(phi_air_s[pos]), float(phi_aln_s[pos]),
            )
            tag = sell_tag

        intents.append(
            ModuleIntent(
                module_id=spec.module_id,
                role=spec.role,
                scope=spec.scope,
                bar_idx=b_idx,
                side=side,
                entry_price=float(cand_entry[idx_c]),
                sl_price=float(cand_sl[idx_c]),
                risk_pts=float(cand_risk[idx_c]),
                opp_wall_price=float(cand_wall[idx_c]),
                energy=float(ener),
                tau=tau_m,
                g_exp=float(g_exp_arr[pos]),
                phi_vec=p_vec,
                reason_tag=tag,
            )
        )
    return intents


# ----------------------------------------------------------------------------
# P-BRANCH MODULES (4 STATELESS CORES)
# ----------------------------------------------------------------------------


def eval_c2_vp36_macro_val(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M10"]
    seal = np.flatnonzero(sc["closed_mask"])
    if seal.size == 0:
        return []
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]
    cloc_b, cloc_s = sc["cloc_buy"][seal], sc["cloc_sell"][seal]
    om_b, om_s = sc["om14_buy"][seal], sc["om14_sell"][seal]
    vpin, sj_p, sj_m = sc["vpin"][seal], sc["sj_plus"][seal], sc["sj_minus"][seal]
    d_h1 = bus["scopes"]["H1"]["drift"][seal]
    d_h4 = bus["scopes"]["H4"]["drift"][seal]
    is_ath = bus["is_ath_zone"][seal]

    vp40 = bus["kde_vp"]["40h"]
    val40, vah40, poc40 = vp40["val"][seal], vp40["vah"][seal], vp40["poc"][seal]
    k_up, k_dn = vp40["k_esc_up"][seal], vp40["k_esc_dn"][seal]
    val_h4 = bus["kde_vp"]["H4"]["val"][seal]

    prev_l = _shift_1d(l, 1, fill=l[0])
    prev_c = _shift_1d(c, 1, fill=c[0])
    lo_3, hi_3 = _causal_roll_min(l, 3), _causal_roll_max(h, 3)

    # Classic 40h VAL sweep-reclaim OR ATH/uptrend 40h-POC / H4-VAL value-shelf reclaim
    shelf_up = np.maximum(poc40, val_h4)
    val_reclaim = (lo_3 <= val40 + 0.50 * atr) & (c > val40 + 0.05 * atr) & (c < poc40 + 0.30 * atr)
    trend_shelf = (
        ((d_h4 > 0.30) | (is_ath > 0.5))
        & (d_h1 > 0.05)
        & (lo_3 <= shelf_up + 0.40 * atr)
        & (c > shelf_up + 0.08 * atr)
    )
    buy_cond = (
        (d_h4 > -0.45)
        & (d_h1 > -0.35)
        & (val_reclaim | trend_shelf)
        & (c > o)
        & (c > prev_c)
        & (cloc_b >= 0.56)
        & (om_b >= 0.88)
        & (k_up >= 0.22)
    )
    sell_cond = (
        (d_h4 < 0.70)
        & (hi_3 >= vah40 - 0.45 * atr)
        & (c < vah40 - 0.08 * atr)
        & (c < o)
        & (c < prev_l)
        & (cloc_s >= 0.56)
        & (om_s >= 0.85)
        & (k_dn >= 0.24)
        & ((vpin >= 0.42) | (sj_m > sj_p))
    )

    anchor_b = np.where(val_reclaim, val40, shelf_up)
    d_buy = np.abs(c - anchor_b) / np.maximum(atr, 1e-4)
    d_sell = np.abs(c - vah40) / np.maximum(atr, 1e-4)
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell,
        lo_3 - 0.40 * atr, hi_3 + 0.40 * atr,
        "KDE40_VAL_PRECISION_RECLAIM", "KDE40_VAH_FAIL_KRAMERS_DROP",
    )


def eval_c3_lvn_expansion(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M5"]
    seal = np.flatnonzero(sc["closed_mask"])
    if seal.size == 0:
        return []
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr, gk, vr = sc["ratr"][seal], sc["gk_ratio"][seal], sc["vr_q"][seal]
    cloc_b, cloc_s = sc["cloc_buy"][seal], sc["cloc_sell"][seal]
    sj_p, sj_m = sc["sj_plus"][seal], sc["sj_minus"][seal]
    d_h1 = bus["scopes"]["H1"]["drift"][seal]
    d_h4 = bus["scopes"]["H4"]["drift"][seal]

    vp16 = bus["kde_vp"]["16h"]
    poc16, val16 = vp16["poc"][seal], vp16["val"][seal]
    k_up, k_dn = vp16["k_esc_up"][seal], vp16["k_esc_dn"][seal]
    air_up, air_dn = vp16["air_up"][seal], vp16["air_dn"][seal]

    prev_h = _shift_1d(h, 1, fill=h[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    prev_c = _shift_1d(c, 1, fill=c[0])
    lo_3, hi_3 = _causal_roll_min(l, 3), _causal_roll_max(h, 3)
    coil_6 = _causal_roll_min(gk, 6) <= 0.94

    step_b = np.where(c >= poc16, poc16, val16)
    buy_cond = (
        coil_6
        & (vr >= 0.95)
        & (d_h1 > -0.15)
        & (d_h4 > -0.45)
        & (lo_3 <= step_b + 0.50 * atr)
        & (c > step_b + 0.12 * atr)
        & (c > o)
        & (c > prev_h)
        & (cloc_b >= 0.58)
        & ((k_up >= 0.34) | (air_up >= 0.48))
    )
    shelf_s = np.where(prev_c <= val16 + 0.30 * atr, val16, poc16)
    sell_cond = (
        coil_6
        & (vr >= 0.95)
        & (d_h1 < 0.35)
        & (d_h4 < 0.75)
        & (hi_3 >= shelf_s - 0.45 * atr)
        & (c < shelf_s - 0.14 * atr)
        & (c < o)
        & (c < prev_l)
        & (cloc_s >= 0.56)
        & ((k_dn >= 0.36) | (air_dn >= 0.50))
        & (sj_m >= 0.85 * sj_p)
    )

    d_buy = np.abs(c - step_b) / np.maximum(atr, 1e-4)
    d_sell = np.abs(c - shelf_s) / np.maximum(atr, 1e-4)
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell,
        lo_3 - 0.40 * atr, hi_3 + 0.40 * atr,
        "GK_COIL_LVN_KRAMERS_IGNITE", "GK_COIL_SHELF_KRAMERS_FLUSH",
    )


def eval_c8_polarity_flip(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M15"]
    h1 = bus["scopes"]["H1"]
    seal = np.flatnonzero(sc["closed_mask"])
    if seal.size == 0:
        return []
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr, vr = sc["ratr"][seal], sc["vr_q"][seal]
    cloc_b, cloc_s = sc["cloc_buy"][seal], sc["cloc_sell"][seal]
    wick_b = sc["wick_rej_buy"][seal]
    om_b = sc["om14_buy"][seal]
    d_h1 = h1["drift"][seal]
    d_h4 = bus["scopes"]["H4"]["drift"][seal]

    bull_brk, s_bb = h1["nearest_bull_brk"][seal], h1["s_bull_brk"][seal]
    bear_brk, s_rb = h1["nearest_bear_brk"][seal], h1["s_bear_brk"][seal]
    has_bb = np.isfinite(bull_brk)
    has_rb = np.isfinite(bear_brk)
    bb_safe = np.where(has_bb, bull_brk, c)
    rb_safe = np.where(has_rb, bear_brk, c)

    prev_c = _shift_1d(c, 1, fill=c[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    lo_2, hi_2 = _causal_roll_min(l, 2), _causal_roll_max(h, 2)

    buy_cond = (
        has_bb
        & (s_bb >= 0.34)
        & (vr >= 0.92)
        & (d_h1 > -0.25)
        & (d_h4 > -0.45)
        & (lo_2 <= bb_safe + 0.52 * atr)
        & (c >= bb_safe + 0.08 * atr)
        & (((c > o) & (cloc_b >= 0.56)) | ((wick_b >= 0.42) & (cloc_b >= 0.50)))
        & (om_b >= 0.88)
        & (c > prev_c)
    )
    sell_cond = (
        has_rb
        & (s_rb >= 0.34)
        & (vr >= 0.92)
        & (d_h1 < 0.35)
        & (d_h4 < 0.75)
        & (hi_2 >= rb_safe - 0.52 * atr)
        & (c <= rb_safe - 0.08 * atr)
        & (c < o)
        & (cloc_s >= 0.56)
        & (c < prev_l)
    )

    d_buy = h1["bull_brk_dist_atr"][seal] / np.maximum(0.70 + 0.35 * s_bb, 0.5)
    d_sell = h1["bear_brk_dist_atr"][seal] / np.maximum(0.70 + 0.35 * s_rb, 0.5)
    sl_b = np.minimum(lo_2, bb_safe) - 0.40 * atr
    sl_s = np.maximum(hi_2, rb_safe) + 0.40 * atr
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell, sl_b, sl_s,
        "VPIN_H1_POLARITY_FLIP_HOLD", "VPIN_H1_BREAKER_FAIL_RETEST",
    )


def eval_a1_h1_fractal_conf(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M15"]
    h1 = bus["scopes"]["H1"]
    seal = np.flatnonzero(sc["closed_mask"])
    if seal.size == 0:
        return []
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]
    cloc_b, cloc_s = sc["cloc_buy"][seal], sc["cloc_sell"][seal]
    om_b = sc["om14_buy"][seal]
    d_h1 = h1["drift"][seal]
    d_h4 = bus["scopes"]["H4"]["drift"][seal]

    bull_orig, s_bo = h1["nearest_bull_orig"][seal], h1["s_bull_orig"][seal]
    bear_orig, s_ro = h1["nearest_bear_orig"][seal], h1["s_bear_orig"][seal]
    bear_brk, s_rb = h1["nearest_bear_brk"][seal], h1["s_bear_brk"][seal]

    has_bo = np.isfinite(bull_orig)
    bo_safe = np.where(has_bo, bull_orig, c)

    has_ro = np.isfinite(bear_orig)
    has_rb = np.isfinite(bear_brk)
    ro_dist = np.where(has_ro, np.abs(c - np.where(has_ro, bear_orig, c)), np.inf)
    rb_dist = np.where(has_rb, np.abs(c - np.where(has_rb, bear_brk, c)), np.inf)
    use_brk = has_rb & (rb_dist < ro_dist)

    has_sell_z = has_ro | has_rb
    sell_anchor_safe = np.where(use_brk, np.where(has_rb, bear_brk, c), np.where(has_ro, bear_orig, c))
    s_sell_z = np.where(use_brk, s_rb, s_ro)

    prev_h = _shift_1d(h, 1, fill=h[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    lo_4 = _shift_1d(_causal_roll_min(l, 3), 1, fill=l[0])
    hi_4 = _shift_1d(_causal_roll_max(h, 3), 1, fill=h[0])

    buy_cond = (
        has_bo
        & (s_bo >= 0.30)
        & (d_h1 > -0.35)
        & (d_h4 > -0.45)
        & (lo_4 <= bo_safe + 0.50 * atr)
        & (l > lo_4)
        & (c > bo_safe + 0.06 * atr)
        & (c > o)
        & (cloc_b >= 0.56)
        & (om_b >= 0.88)
        & (c > prev_h)
    )
    sell_cond = (
        has_sell_z
        & (s_sell_z >= 0.30)
        & (d_h4 < 0.60)
        & (hi_4 >= sell_anchor_safe - 0.50 * atr)
        & (h < hi_4)
        & (c < sell_anchor_safe - 0.06 * atr)
        & (c < o)
        & (cloc_s >= 0.56)
        & (c < prev_l)
    )

    d_buy = h1["bull_orig_dist_atr"][seal] / np.maximum(0.70 + 0.35 * s_bo, 0.5)
    d_sell = np.minimum(h1["bear_orig_dist_atr"][seal], h1["bear_brk_dist_atr"][seal]) / np.maximum(
        0.70 + 0.35 * s_sell_z, 0.5
    )
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell,
        np.minimum(lo_4, l) - 0.38 * atr, np.maximum(hi_4, h) + 0.38 * atr,
        "VPIN_H1_SWEEP_M15_HL", "VPIN_H1_BREAK_M15_LH_FAIL",
    )


# ----------------------------------------------------------------------------
# E-BRANCH MODULES (4 STATELESS CORES)
# ----------------------------------------------------------------------------


def eval_c4_lowvol_grind(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M5"]
    seal = np.flatnonzero(sc["closed_mask"])
    if seal.size == 0:
        return []
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr, gk, vr = sc["ratr"][seal], sc["gk_ratio"][seal], sc["vr_q"][seal]
    cloc_b, cloc_s = sc["cloc_buy"][seal], sc["cloc_sell"][seal]
    om_b, om_s = sc["om14_buy"][seal], sc["om14_sell"][seal]
    d_h1 = bus["scopes"]["H1"]["drift"][seal]
    d_h4 = bus["scopes"]["H4"]["drift"][seal]
    d_m15 = bus["scopes"]["M15"]["drift"][seal]

    bull_orig = sc["nearest_bull_orig"][seal]
    bear_brk = sc["nearest_bear_brk"][seal]
    poc16 = bus["kde_vp"]["16h"]["poc"][seal]

    prev_h = _shift_1d(h, 1, fill=h[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    lo_3, hi_3 = _causal_roll_min(l, 3), _causal_roll_max(h, 3)
    quiet = (gk <= 0.95) & (vr <= 1.25)

    has_bo = np.isfinite(bull_orig)
    pullback_b = np.where(has_bo, np.where(has_bo, bull_orig, poc16), poc16)
    buy_cond = (
        quiet
        & (d_h1 > 0.28)
        & (d_h4 > -0.25)
        & (d_m15 > 0.05)
        & (lo_3 <= pullback_b + 0.45 * atr)
        & (c >= pullback_b + 0.04 * atr)
        & (c > o)
        & (c >= prev_h - 0.04 * atr)
        & (cloc_b >= 0.58)
        & (om_b >= 0.92)
    )

    floor_roll = _shift_1d(_causal_roll_min(l, 8), 2, fill=l[0])
    has_rb = np.isfinite(bear_brk)
    floor_s = np.where(has_rb, np.where(has_rb, bear_brk, floor_roll), floor_roll)
    sell_cond = (
        quiet
        & (d_h1 < -0.28)
        & (d_h4 < 0.35)
        & (d_m15 < -0.05)
        & (hi_3 >= floor_s - 0.40 * atr)
        & (c < floor_s - 0.06 * atr)
        & (c < o)
        & (c < prev_l)
        & (cloc_s >= 0.58)
        & (om_s >= 0.90)
    )

    d_buy = np.abs(c - pullback_b) / np.maximum(atr, 1e-4)
    d_sell = np.abs(c - floor_s) / np.maximum(atr, 1e-4)
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell,
        lo_3 - 0.45 * atr, hi_3 + 0.45 * atr,
        "GK_LOWVOL_WELL_GRIND_HOLD", "GK_LOWVOL_FLOOR_SNAP_FAIL",
        invert_disp_for_energy=True,
        invert_air_for_energy=True,
    )


def eval_c5_liq_pool_sweep(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M3"]
    seal = np.flatnonzero(sc["closed_mask"])
    if seal.size == 0:
        return []
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]
    levy, bvc, vpin = sc["levy_pv"][seal], sc["bvc_ofi"][seal], sc["vpin"][seal]
    cloc_b, cloc_s = sc["cloc_buy"][seal], sc["cloc_sell"][seal]
    wick_b = sc["wick_rej_buy"][seal]
    om_b, om_s = sc["om14_buy"][seal], sc["om14_sell"][seal]
    d_h1 = bus["scopes"]["H1"]["drift"][seal]
    d_h4 = bus["scopes"]["H4"]["drift"][seal]

    prev_h = _shift_1d(h, 1, fill=h[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    prev2_l = _shift_1d(l, 2, fill=l[0])
    pool_lo = _shift_1d(_causal_roll_min(l, 12), 2, fill=l[0])
    pool_hi = _shift_1d(_causal_roll_max(h, 12), 3, fill=h[0])
    lo_2, hi_3 = _causal_roll_min(l, 2), _causal_roll_max(h, 3)

    buy_cond = (
        (d_h1 > -0.35)
        & (d_h4 > -0.50)
        & (lo_2 < pool_lo - 0.04 * atr)
        & (c > pool_lo + 0.08 * atr)
        & (c > o)
        & (c > prev_h)
        & ((cloc_b >= 0.60) | ((wick_b >= 0.38) & (cloc_b >= 0.52)))
        & (om_b >= 0.90)
        & (((levy < 0.0) & (bvc > -0.04)) | (bvc > 0.08))
    )
    sell_cond = (
        (d_h1 < 0.55)
        & (d_h4 < 0.70)
        & (hi_3 > pool_hi + 0.04 * atr)
        & (c < pool_hi - 0.08 * atr)
        & (c < np.minimum(prev_l, prev2_l))
        & (c < o)
        & (cloc_s >= 0.58)
        & (om_s >= 0.88)
        & (((levy < 0.0) & (bvc < 0.02)) | (bvc < -0.06) | (vpin >= 0.46))
    )

    d_buy = np.abs(c - pool_lo) / np.maximum(atr, 1e-4)
    d_sell = np.abs(c - pool_hi) / np.maximum(atr, 1e-4)
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell,
        lo_2 - 0.50 * atr, hi_3 + 0.50 * atr,
        "LEVY_LIQ_SWEEP_RECLAIM", "LEVY_LIQ_SWEEP_M3_BREAK",
    )


def eval_a2_grid25_h4_shelf(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M5"]
    seal = np.flatnonzero(sc["closed_mask"])
    if seal.size == 0:
        return []
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]
    cloc_b, cloc_s = sc["cloc_buy"][seal], sc["cloc_sell"][seal]
    om_b = sc["om14_buy"][seal]
    sj_p, sj_m = sc["sj_plus"][seal], sc["sj_minus"][seal]
    d_h1 = bus["scopes"]["H1"]["drift"][seal]
    d_h4 = bus["scopes"]["H4"]["drift"][seal]

    grid_conf = bus["grid"]["grid_confluence"][seal]
    g25_lvl = bus["grid"]["grid25_lvl"][seal]
    is_ath = bus["is_ath_zone"][seal] > 0.5
    vp_h4 = bus["kde_vp"]["H4"]
    val_h4, poc_h4, vah_h4 = vp_h4["val"][seal], vp_h4["poc"][seal], vp_h4["vah"][seal]

    prev_h = _shift_1d(h, 1, fill=h[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    lo_3, hi_3 = _causal_roll_min(l, 3), _causal_roll_max(h, 3)

    base_shelf_b = np.where(np.abs(c - val_h4) <= np.abs(c - poc_h4), val_h4, poc_h4)
    shelf_b = np.where(is_ath & (np.abs(c - g25_lvl) < np.abs(c - base_shelf_b)), g25_lvl, base_shelf_b)
    shelf_s = np.where(np.abs(c - vah_h4) <= np.abs(c - poc_h4), vah_h4, poc_h4)

    buy_cond = (
        (grid_conf >= 0.45)
        & (d_h1 > -0.30)
        & (d_h4 > -0.45)
        & (lo_3 <= shelf_b + 0.42 * atr)
        & (c > shelf_b + 0.06 * atr)
        & (c > o)
        & (c > prev_h)
        & (cloc_b >= 0.58)
        & (om_b >= 0.88)
    )
    sell_cond = (
        (grid_conf >= 0.45)
        & (d_h1 < 0.55)
        & (d_h4 < 0.75)
        & (hi_3 >= shelf_s - 0.42 * atr)
        & (c < shelf_s - 0.08 * atr)
        & (c < o)
        & (c < prev_l)
        & (cloc_s >= 0.56)
        & (sj_m >= 0.78 * sj_p)
    )

    d_buy = (np.abs(c - shelf_b) / np.maximum(atr, 1e-4)) * (1.15 - 0.50 * grid_conf)
    d_sell = (np.abs(c - shelf_s) / np.maximum(atr, 1e-4)) * (1.15 - 0.50 * grid_conf)
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell,
        lo_3 - 0.42 * atr, hi_3 + 0.42 * atr,
        "GRID25_KDE_H4_SHELF_BOUNCE", "GRID25_KDE_H4_CRACK_REJECT",
    )


def eval_a3_decay_wall_rev(bus: Mapping[str, Any], n_pre: int, spec: ModuleSpec) -> list[ModuleIntent]:
    sc = bus["scopes"]["M10"]
    h1 = bus["scopes"]["H1"]
    seal = np.flatnonzero(sc["closed_mask"])
    if seal.size == 0:
        return []
    o, h, l, c = sc["open"][seal], sc["high"][seal], sc["low"][seal], sc["close"][seal]
    atr = sc["ratr"][seal]
    cloc_b, cloc_s = sc["cloc_buy"][seal], sc["cloc_sell"][seal]
    om_b, om_s = sc["om14_buy"][seal], sc["om14_sell"][seal]
    bvc, vpin, sj_p, sj_m = sc["bvc_ofi"][seal], sc["vpin"][seal], sc["sj_plus"][seal], sc["sj_minus"][seal]
    d_h1 = h1["drift"][seal]
    d_h4 = bus["scopes"]["H4"]["drift"][seal]

    is_ath = bus["is_ath_zone"][seal]
    ath_abs = bus["ath_absorb_wall"][seal]
    phi_ath_exh = bus["phi_ath_exhaust"][seal]

    vp40 = bus["kde_vp"]["40h"]
    val40, vah40 = vp40["val"][seal], vp40["vah"][seal]
    h1_bo = h1["nearest_bull_orig"][seal]
    h1_ro = h1["nearest_bear_orig"][seal]
    has_bo = np.isfinite(h1_bo)
    has_ro = np.isfinite(h1_ro)
    bo_val = np.where(has_bo, h1_bo, val40)
    ro_val = np.where(has_ro, h1_ro, vah40)

    prev_h = _shift_1d(h, 1, fill=h[0])
    prev_l = _shift_1d(l, 1, fill=l[0])
    prev_c = _shift_1d(c, 1, fill=c[0])
    lo_3, hi_3 = _causal_roll_min(l, 3), _causal_roll_max(h, 3)

    wall_b = np.where(has_bo & (np.abs(c - bo_val) < np.abs(c - val40)), bo_val, val40)
    wall_s = np.where(has_ro & (np.abs(c - ro_val) < np.abs(c - vah40)), ro_val, vah40)

    buy_cond = (
        (d_h1 > -0.45)
        & (d_h4 > -0.55)
        & (lo_3 <= wall_b + 0.50 * atr)
        & (c > wall_b + 0.06 * atr)
        & (c > o)
        & (c > prev_c)
        & (c >= prev_h - 0.04 * atr)
        & (cloc_b >= 0.58)
        & (om_b >= 0.94)
        & (bvc > -0.06)
    )

    classic_wall_sell = (
        (d_h4 < 0.75)
        & (hi_3 >= wall_s - 0.52 * atr)
        & (c < wall_s - 0.08 * atr)
    )
    ath_wall_sell = (
        (is_ath > 0.5)
        & (phi_ath_exh >= 0.64)
        & (ath_abs >= 0.56)
        & (hi_3 >= _causal_roll_max(h, 8) - 0.25 * atr)
    )
    sell_cond = (
        (classic_wall_sell | ath_wall_sell)
        & (c < o)
        & (c < prev_l)
        & (cloc_s >= 0.58)
        & (om_s >= 0.90)
        & (bvc < 0.10)
        & ((vpin >= 0.42) | (sj_m > 1.05 * sj_p))
    )

    d_buy = np.abs(c - wall_b) / np.maximum(atr, 1e-4)
    d_sell = np.where(
        ath_wall_sell,
        (hi_3 - c) / np.maximum(atr, 1e-4),
        np.abs(c - wall_s) / np.maximum(atr, 1e-4),
    )
    return _compile_stateless_module_intents(
        bus, n_pre, spec, seal, buy_cond, sell_cond, d_buy, d_sell,
        lo_3 - 0.42 * atr, hi_3 + 0.42 * atr,
        "VPIN_WALL_ABSORB_RECLAIM", "VPIN_ATH_WALL_EXHAUST_BREAK",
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
        r0_floor_mult=spec_proto.r0_floor_mult,
        max_sl_pts=spec_proto.max_sl_pts,
        cooldown_bars=spec_proto.cooldown_bars,
        eval_fn=lambda bus, n_pre, _s=spec_proto, _f=fn: _f(bus, n_pre, _s),
    )


MODULE_REGISTRY: Mapping[str, ModuleSpec] = MappingProxyType(
    {
        s.module_id: s
        for s in (
            # P-Cores: Structural runners ($16.5-$22.5 OOS / $13.5-$18.5 Pre sweet spot)
            _bind_eval(
                eval_c2_vp36_macro_val,
                ModuleSpec("C2_VP36_MACRO_VAL", "P", "M10", (0.35, 0.10, 0.22, 0.18, 0.15), 25, 0.62, 1.38, 1.06, 22.0, 240),
            ),
            _bind_eval(
                eval_c3_lvn_expansion,
                ModuleSpec("C3_LVN_EXPANSION", "P", "M5", (0.20, 0.28, 0.14, 0.23, 0.15), 27, 0.60, 1.35, 1.02, 21.0, 180),
            ),
            _bind_eval(
                eval_c8_polarity_flip,
                ModuleSpec("C8_POLARITY_FLIP", "P", "M15", (0.35, 0.18, 0.14, 0.13, 0.20), 25, 0.64, 1.40, 1.12, 22.5, 300),
            ),
            _bind_eval(
                eval_a1_h1_fractal_conf,
                ModuleSpec("A1_H1_FRACTAL_CONF", "P", "M15", (0.30, 0.15, 0.25, 0.10, 0.20), 25, 0.64, 1.40, 1.12, 22.5, 300),
            ),
            # E-Cores: Intraday stabilizers lifted to >=1.20x M15 rATR ($14.8-$19.5 OOS sweet spot)
            _bind_eval(
                eval_c4_lowvol_grind,
                ModuleSpec("C4_LOWVOL_GRIND", "E", "M5", (0.34, 0.14, 0.24, 0.10, 0.18), 32, 0.62, 1.32, 0.96, 19.5, 160),
            ),
            _bind_eval(
                eval_c5_liq_pool_sweep,
                ModuleSpec("C5_LIQ_POOL_SWEEP", "E", "M3", (0.30, 0.05, 0.35, 0.15, 0.15), 28, 0.64, 1.35, 0.96, 19.5, 150),
            ),
            _bind_eval(
                eval_a2_grid25_h4_shelf,
                ModuleSpec("A2_GRID25_H4_SHELF", "E", "M5", (0.38, 0.05, 0.27, 0.15, 0.15), 28, 0.62, 1.35, 0.98, 20.0, 180),
            ),
            _bind_eval(
                eval_a3_decay_wall_rev,
                ModuleSpec("A3_DECAY_WALL_REV", "E", "M10", (0.30, 0.05, 0.35, 0.15, 0.15), 26, 0.61, 1.38, 1.02, 21.0, 210),
            ),
        )
    }
)


def evaluate_all_modules(
    bus: Mapping[str, Any],
    n_pre: int | None = None,
    registry: Mapping[str, ModuleSpec] = MODULE_REGISTRY,
) -> tuple[dict[str, list[ModuleIntent]], list[ModuleIntent], dict[str, float]]:
    """Execute all 8 stateless modules in 100% Unlock-Free True Parallel (`S4 N == sum Solo N`)."""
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
# Z15 EXCALIBUR PART 3 OF 3: RING 3 TWO-STAGE TICKET COMPILER, RING 5
# SPLIT-HALF OUTER SIZING, WORST-CASE M1/STRESS SIMULATOR & S4 HARNESS
# (Concatenate directly below Part 2; Zero-EMA, Strictly Causal, Unlock-Free)
# ============================================================================

import time

DEFAULT_RING5_GATES: Mapping[str, bool] = MappingProxyType(
    {
        "L2_P": True,
        "L2_E": True,
        "L3_BUY": True,
        "L3_SELL": True,
        "L4_P": True,
        "L4_E": True,
    }
)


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
    hit_stage2: bool
    hit_tp2: bool
    stopped_initial_sl: bool
    stopped_stage1_sl: bool
    stopped_stage2_sl: bool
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
class Z15ExcaliburReport:
    runtime_sec: float
    n_bars: int
    n_pre: int
    s4_total_n: int
    solo_sum_n: int
    integrity_pass: bool
    zero_be_pass: bool
    cofire_pct: float
    median_r0_pts: float
    fast_sl_15m_pct: float
    calibrated_taus: Mapping[str, float]
    ring5_gates: Mapping[str, bool]
    loop_audit: Mapping[str, str]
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
    solo_metrics: Mapping[str, tuple[SliceMetrics, SliceMetrics, float]]
    tickets: tuple[CopilotTicket, ...]


def _compute_raw_ring5_multipliers(
    bus: Mapping[str, Any],
    it: ModuleIntent,
) -> tuple[float, float, float, float]:
    """Return state-only (h_perm, w_l2_raw, w_l3_raw, w_l4_raw), strictly > 0 everywhere."""
    b = it.bar_idx
    h_p = float(np.clip(bus["H_p"][b], 0.0, 1.0))
    sc_mod = bus["scopes"][it.scope]
    phi_prec = float(sc_mod["phi_prec_buy"][b] if it.side == 1 else sc_mod["phi_prec_sell"][b])

    # L2: Excess Soft-Confluence + Sub-Ring 2.5B Precision modulated by Bandt-Pompe Entropy
    rel_excess = float(np.clip((it.energy - it.tau) / max(1.0 - it.tau, 1e-6), 0.0, 1.0))
    ent_mod = 1.10 - 0.22 * h_p
    w_l2_raw = float(np.clip((0.84 + 0.24 * rel_excess + 0.14 * phi_prec) * ent_mod, 0.74, 1.28))

    # L3: Asymmetric Multi-Scale Drift + Sub-Ring 2.5A ATH Absorption/Exhaustion Sizing (w > 0)
    sc15 = bus["scopes"]["M15"]
    drift_comp = (
        0.40 * float(sc15["drift"][b])
        + 0.35 * float(bus["scopes"]["H1"]["drift"][b])
        + 0.25 * float(bus["scopes"]["H4"]["drift"][b])
    )
    is_ath = float(bus["is_ath_zone"][b])
    ath_abs = float(bus["ath_absorb_wall"][b])
    ath_exh = float(bus["phi_ath_exhaust"][b])

    if it.side == 1:
        up_ramp = float(np.clip(0.50 + 0.25 * drift_comp, 0.0, 1.0))
        ath_drag = 0.18 * is_ath * ath_abs
        w_l3_raw = float(np.clip(0.92 + 0.24 * up_ramp - ath_drag, 0.78, 1.20))
    else:
        sj_diff = float(sc15["sj_minus"][b]) - float(sc15["sj_plus"][b])
        sj_boost = float(np.clip(sj_diff * 0.45, -0.12, 0.18))
        ath_boost = 0.14 * is_ath * max(ath_exh - 0.50, 0.0)
        dn_ramp = float(np.clip(0.50 - 0.28 * drift_comp + sj_boost + ath_boost, 0.0, 1.0))
        w_l3_raw = float(np.clip(0.74 + 0.46 * dn_ramp, 0.74, 1.22))

    # L4: Planetary Ridge Tensor Concordance
    phi_align = float(np.clip(it.phi_vec[4], 0.0, 1.0))
    w_l4_raw = 0.85 + 0.32 * phi_align
    return h_p, w_l2_raw, w_l3_raw, w_l4_raw


def compile_excalibur_tickets(
    bus: Mapping[str, Any],
    intents: list[ModuleIntent],
    loop_gates: Mapping[str, bool] | None = None,
) -> list[CopilotTicket]:
    """
    Ring 3 Deterministic Ticket Compiler + Ring 5 Split-Half Gated Outer Sizing.
    Builds fixed entry tickets with Two-Stage Ratchet, Wall-Aware TP2 & Zero 0.00R BE.
    """
    gates = DEFAULT_RING5_GATES if loop_gates is None else loop_gates
    ts_ns = bus["ts_ns"]
    theta_exp = float(bus["theta_exp"])

    tickets: list[CopilotTicket] = []
    for seq_idx, it in enumerate(intents, start=1):
        b = it.bar_idx
        side = it.side
        entry = it.entry_price
        risk = max(it.risk_pts, 1e-4)

        (
            mode,
            tp1_r,
            tp1_clip,
            stage1_r,
            stage2_trig_r,
            stage2_r,
            tp2_r,
            wall_capped,
        ) = resolve_entry_bracket_spec(
            it.role, it.g_exp, theta_exp, side, entry, risk, it.opp_wall_price
        )

        sl_px = entry - side * risk
        tp1_px = entry + side * tp1_r * risk
        stage1_sl_px = entry + side * stage1_r * risk
        stage2_trig_px = entry + side * stage2_trig_r * risk
        stage2_sl_px = entry + side * stage2_r * risk
        tp2_px = entry + side * tp2_r * risk

        h_p, w_l2_raw, w_l3_raw, w_l4_raw = _compute_raw_ring5_multipliers(bus, it)
        l2_key = "L2_P" if it.role == "P" else "L2_E"
        l3_key = "L3_BUY" if side == 1 else "L3_SELL"
        l4_key = "L4_P" if it.role == "P" else "L4_E"

        w_l2 = w_l2_raw if gates.get(l2_key, True) else 1.0
        w_l3 = w_l3_raw if gates.get(l3_key, True) else 1.0
        w_l4 = w_l4_raw if gates.get(l4_key, True) else 1.0
        soft_size_u = float(np.clip(w_l2 * w_l3 * w_l4, 0.65, 1.35))

        tickets.append(
            CopilotTicket(
                ticket_id=f"Z15-{seq_idx:05d}",
                bar_idx=b,
                timestamp_ns=int(ts_ns[b]),
                module_id=it.module_id,
                role=it.role,
                scope=it.scope,
                side=side,
                mode=mode,
                entry_price=entry,
                sl_price=sl_px,
                risk_pts=risk,
                tp1_price=tp1_px,
                tp1_clip_frac=tp1_clip,
                stage1_sl_price=stage1_sl_px,
                stage1_r=stage1_r,
                stage2_trigger_price=stage2_trig_px,
                stage2_trigger_r=stage2_trig_r,
                stage2_sl_price=stage2_sl_px,
                stage2_r=stage2_r,
                tp2_price=tp2_px,
                tp2_r=tp2_r,
                wall_capped=wall_capped,
                soft_size_u=soft_size_u,
                energy=it.energy,
                tau=it.tau,
                g_exp=it.g_exp,
                h_perm=h_p,
                w_l2=w_l2,
                w_l3=w_l3,
                w_l4=w_l4,
                reason_tag=it.reason_tag,
            )
        )
    return tickets


def simulate_tickets_m1(
    bus: Mapping[str, Any],
    tickets: list[CopilotTicket],
    stress: bool = False,
    use_soft_size: bool = True,
    max_hold_bars: int = 1440,
) -> list[TradeSimResult]:
    """
    Strictly Causal Worst-Case M1 Two-Stage Simulator (SL checked BEFORE TP/Ratchet).
    Matches `_estimate_occupancy_exit_bar` physics; `stress=True` applies +60s (+1 M1 bar) & 1.5x spread.
    """
    n_bars = int(bus["n_bars"])
    n_pre = int(bus["n_pre"])
    open_m1 = bus["open"]
    high_m1 = bus["high"]
    low_m1 = bus["low"]
    close_m1 = bus["close"]
    spread_px = _normalize_spread_causal(bus["spread"], n_pre)

    delay_bars = 1 if stress else 0
    spread_mult = 1.50 if stress else 1.00

    results: list[TradeSimResult] = []
    for tk in tickets:
        side = tk.side
        exec_bar = min(tk.bar_idx + 1 + delay_bars, n_bars - 1)
        end_bar = min(exec_bar + max_hold_bars, n_bars - 1)

        eff_spread = float(spread_px[exec_bar]) * spread_mult
        fill_px = float(open_m1[exec_bar]) + 0.5 * eff_spread * side
        base_risk = max(tk.risk_pts, 1e-4)

        dist_sl = side * (fill_px - tk.sl_price)
        dist_tp1 = side * (tk.tp1_price - fill_px)
        tp1_r_nom = abs(tk.tp1_price - tk.entry_price) / base_risk

        if (dist_sl >= 0.35 * base_risk) and (dist_tp1 >= 0.35 * base_risk):
            eff_sl = tk.sl_price
            act_r = max(dist_sl, 1e-4)
            eff_tp1 = tk.tp1_price
            eff_tp2 = tk.tp2_price
        else:
            act_r = base_risk
            eff_sl = fill_px - side * act_r
            eff_tp1 = fill_px + side * tp1_r_nom * act_r
            eff_tp2 = fill_px + side * tk.tp2_r * act_r

        eff_s1_sl = fill_px + side * tk.stage1_r * act_r
        eff_s2_trig = fill_px + side * tk.stage2_trigger_r * act_r
        eff_s2_sl = fill_px + side * tk.stage2_r * act_r
        exit_half_spr_r = (0.5 * eff_spread) / act_r

        hi_seg = high_m1[exec_bar : end_bar + 1]
        lo_seg = low_m1[exec_bar : end_bar + 1]
        m = hi_seg.shape[0]

        sl_hits = (lo_seg <= eff_sl) if side == 1 else (hi_seg >= eff_sl)
        tp1_hits = (hi_seg >= eff_tp1) if side == 1 else (lo_seg <= eff_tp1)
        f_sl = int(np.argmax(sl_hits)) if np.any(sl_hits) else m
        f_tp1 = int(np.argmax(tp1_hits)) if np.any(tp1_hits) else m

        hit_tp1 = False
        hit_s2 = False
        hit_tp2 = False
        stop_init = False
        stop_s1 = False
        stop_s2 = False

        if f_sl <= f_tp1 and f_sl < m:
            exit_bar = exec_bar + f_sl
            realized_r = -1.0 - exit_half_spr_r
            stop_init = True
        elif f_tp1 < f_sl:
            hit_tp1 = True
            tp1_bar = exec_bar + f_tp1
            tp1_gain_r = (side * (eff_tp1 - fill_px)) / act_r - exit_half_spr_r
            clip_r = tk.tp1_clip_frac * tp1_gain_r
            rem_frac = 1.0 - tk.tp1_clip_frac

            s1_start = tp1_bar + 1
            if s1_start <= end_bar:
                hi_s1 = high_m1[s1_start : end_bar + 1]
                lo_s1 = low_m1[s1_start : end_bar + 1]
                m2 = hi_s1.shape[0]

                s1_sl_hits = (lo_s1 <= eff_s1_sl) if side == 1 else (hi_s1 >= eff_s1_sl)
                s2_tr_hits = (hi_s1 >= eff_s2_trig) if side == 1 else (lo_s1 <= eff_s2_trig)
                tp2_hits = (hi_s1 >= eff_tp2) if side == 1 else (lo_s1 <= eff_tp2)

                f_s1 = int(np.argmax(s1_sl_hits)) if np.any(s1_sl_hits) else m2
                f_tr2 = int(np.argmax(s2_tr_hits)) if np.any(s2_tr_hits) else m2
                f_tp2 = int(np.argmax(tp2_hits)) if np.any(tp2_hits) else m2

                if f_s1 <= f_tr2 and f_s1 <= f_tp2 and f_s1 < m2:
                    exit_bar = s1_start + f_s1
                    s1_r_net = (side * (eff_s1_sl - fill_px)) / act_r - exit_half_spr_r
                    run_r = rem_frac * s1_r_net
                    stop_s1 = True
                elif f_tp2 <= f_tr2 and f_tp2 < m2:
                    exit_bar = s1_start + f_tp2
                    tp2_r_net = (side * (eff_tp2 - fill_px)) / act_r - exit_half_spr_r
                    run_r = rem_frac * tp2_r_net
                    hit_tp2 = True
                elif f_tr2 < m2:
                    hit_s2 = True
                    tr2_bar = s1_start + f_tr2
                    s2_start = tr2_bar + 1
                    if s2_start <= end_bar:
                        hi_s2 = high_m1[s2_start : end_bar + 1]
                        lo_s2 = low_m1[s2_start : end_bar + 1]
                        m3 = hi_s2.shape[0]
                        s2_sl_hits = (lo_s2 <= eff_s2_sl) if side == 1 else (hi_s2 >= eff_s2_sl)
                        tp2_rem = (hi_s2 >= eff_tp2) if side == 1 else (lo_s2 <= eff_tp2)

                        f_s2 = int(np.argmax(s2_sl_hits)) if np.any(s2_sl_hits) else m3
                        f_tp2_r = int(np.argmax(tp2_rem)) if np.any(tp2_rem) else m3

                        if f_s2 <= f_tp2_r and f_s2 < m3:
                            exit_bar = s2_start + f_s2
                            s2_r_net = (side * (eff_s2_sl - fill_px)) / act_r - exit_half_spr_r
                            run_r = rem_frac * s2_r_net
                            stop_s2 = True
                        elif f_tp2_r < f_s2:
                            exit_bar = s2_start + f_tp2_r
                            tp2_r_net = (side * (eff_tp2 - fill_px)) / act_r - exit_half_spr_r
                            run_r = rem_frac * tp2_r_net
                            hit_tp2 = True
                        else:
                            exit_bar = end_bar
                            mtm_r = (side * (float(close_m1[end_bar]) - fill_px)) / act_r - exit_half_spr_r
                            run_r = rem_frac * mtm_r
                    else:
                        exit_bar = tr2_bar
                        mtm_r = (side * (float(close_m1[tr2_bar]) - fill_px)) / act_r - exit_half_spr_r
                        run_r = rem_frac * mtm_r
                else:
                    exit_bar = end_bar
                    mtm_r = (side * (float(close_m1[end_bar]) - fill_px)) / act_r - exit_half_spr_r
                    run_r = rem_frac * mtm_r
            else:
                exit_bar = tp1_bar
                mtm_r = (side * (float(close_m1[tp1_bar]) - fill_px)) / act_r - exit_half_spr_r
                run_r = rem_frac * mtm_r

            realized_r = clip_r + run_r
        else:
            exit_bar = end_bar
            realized_r = (side * (float(close_m1[end_bar]) - fill_px)) / act_r - exit_half_spr_r

        hold_bars = max(0, exit_bar - exec_bar)
        size_u = tk.soft_size_u if use_soft_size else 1.0
        net_u = size_u * realized_r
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
                hit_stage2=hit_s2,
                hit_tp2=hit_tp2,
                stopped_initial_sl=stop_init,
                stopped_stage1_sl=stop_s1,
                stopped_stage2_sl=stop_s2,
                is_fast_sl_15m=(realized_r < 0.0) and (hold_bars <= 15),
            )
        )
    return results


def _mc99_romc(pnl: NDArray[np.float64], n_mc: int = 600, seed: int = 42) -> tuple[float, float, float]:
    n = pnl.size
    if n == 0:
        return 0.0, 0.0, 0.0
    eq = np.concatenate(([0.0], np.cumsum(pnl)))
    real_dd = float(np.max(np.maximum.accumulate(eq) - eq))
    rng = np.random.default_rng(seed)
    boot = pnl[rng.integers(0, n, size=(n_mc, n))]
    b_eq = np.concatenate([np.zeros((n_mc, 1), dtype=np.float64), np.cumsum(boot, axis=1)], axis=1)
    b_dd = np.max(np.maximum.accumulate(b_eq, axis=1) - b_eq, axis=1)
    mc99 = max(float(np.quantile(b_dd, 0.99)), real_dd, 1.0)
    return real_dd, mc99, float(np.sum(pnl)) / mc99


def calibrate_ring5_split_half_gates(
    bus: Mapping[str, Any],
    intents: list[ModuleIntent],
    n_pre: int,
) -> tuple[dict[str, bool], dict[str, str]]:
    """
    Calibrate Ring-5 outer multipliers strictly inside Pre-OOS [0:n_pre).
    Gate=True ONLY if weighted sizing improves Expectancy/U or RoMC on BOTH Pre-H1 and Pre-H2.
    """
    pre_intents = [it for it in intents if it.bar_idx < n_pre]
    raw_tickets = compile_excalibur_tickets(bus, pre_intents, loop_gates=DEFAULT_RING5_GATES)
    bus_pre = dict(bus)
    bus_pre["n_bars"] = n_pre
    pre_sim_1u = simulate_tickets_m1(bus_pre, raw_tickets, stress=False, use_soft_size=False)

    h_mid = n_pre // 2
    specs_map: tuple[tuple[str, Callable[[TradeSimResult], bool], Callable[[TradeSimResult], float]], ...] = (
        ("L2_P", lambda r: r.ticket.role == "P", lambda r: r.ticket.w_l2),
        ("L2_E", lambda r: r.ticket.role == "E", lambda r: r.ticket.w_l2),
        ("L3_BUY", lambda r: r.ticket.side == 1, lambda r: r.ticket.w_l3),
        ("L3_SELL", lambda r: r.ticket.side == -1, lambda r: r.ticket.w_l3),
        ("L4_P", lambda r: r.ticket.role == "P", lambda r: r.ticket.w_l4),
        ("L4_E", lambda r: r.ticket.role == "E", lambda r: r.ticket.w_l4),
    )

    gates: dict[str, bool] = {}
    audit: dict[str, str] = {
        "L1_P": "KEEP (Entry-Causal Two-Stage FreeRatchet -0.18R/+1.10R & DownshiftClip + Wall-TP2)",
        "L1_E": "KEEP (Entry-Causal Two-Stage ElasticCash60 -0.15R/+0.65R & Wall-TP2)",
    }

    for key, pred, w_fn in specs_map:
        h1_sub = [r for r in pre_sim_1u if pred(r) and r.ticket.bar_idx < h_mid]
        h2_sub = [r for r in pre_sim_1u if pred(r) and r.ticket.bar_idx >= h_mid]
        if len(h1_sub) < 3 or len(h2_sub) < 3:
            gates[key] = False
            audit[key] = f"DROP -> 1.0 (insufficient split-half N: h1={len(h1_sub)}, h2={len(h2_sub)})"
            continue

        def _delta_half(sub: list[TradeSimResult]) -> tuple[float, float]:
            r_arr = np.array([x.realized_r for x in sub], dtype=np.float64)
            w_arr = np.array([w_fn(x) for x in sub], dtype=np.float64)
            w_norm = w_arr / max(float(np.mean(w_arr)), 1e-9)
            d_exp = float(np.mean(w_norm * r_arr) - np.mean(r_arr))
            _, _, romc_0 = _mc99_romc(r_arr, n_mc=400, seed=42)
            _, _, romc_w = _mc99_romc(w_norm * r_arr, n_mc=400, seed=42)
            return d_exp, romc_w - romc_0

        de1, dr1 = _delta_half(h1_sub)
        de2, dr2 = _delta_half(h2_sub)
        keep = ((de1 > 0.0) or (dr1 > 0.0)) and ((de2 > 0.0) or (dr2 > 0.0))
        gates[key] = keep
        verdict = "KEEP" if keep else "DROP -> 1.0"
        audit[key] = f"{verdict} (h1 dExp {de1:+.4f}, dRoMC {dr1:+.3f} | h2 dExp {de2:+.4f}, dRoMC {dr2:+.3f})"

    return gates, audit


def compute_slice_metrics(label: str, results: list[TradeSimResult]) -> SliceMetrics:
    n = len(results)
    if n == 0:
        return SliceMetrics(label, 0, 0.0, 0.0, 0.0, 0.0, 0, 0.0, 0.0, 0.0)

    by_entry = sorted(results, key=lambda r: (r.ticket.bar_idx, r.ticket.ticket_id))
    by_exit = sorted(results, key=lambda r: (r.exit_bar, r.ticket.bar_idx))
    pnl_entry = np.array([r.net_u for r in by_entry], dtype=np.float64)
    pnl_exit = np.array([r.net_u for r in by_exit], dtype=np.float64)

    wins = int(np.sum(pnl_entry > 0.0))
    net_u = float(np.sum(pnl_entry))
    real_dd_exit, _, _ = _mc99_romc(pnl_exit, n_mc=600, seed=42)
    _, mc99_entry, _ = _mc99_romc(pnl_entry, n_mc=1000, seed=42)
    mc99_dd = max(mc99_entry, real_dd_exit, 1.0)

    max_ls = cur_ls = 0
    for v in pnl_entry.tolist():
        if v <= 0.0:
            cur_ls += 1
            if cur_ls > max_ls:
                max_ls = cur_ls
        else:
            cur_ls = 0

    fast_sl_pct = 100.0 * sum(1 for r in by_entry if r.is_fast_sl_15m) / n
    return SliceMetrics(
        label=label,
        n_trades=n,
        win_rate_pct=100.0 * wins / n,
        expectancy_u=net_u / n,
        net_u=net_u,
        real_dd_u=real_dd_exit,
        max_losing_streak=max_ls,
        mc99_dd_u=mc99_dd,
        romc=net_u / mc99_dd,
        fast_sl_15m_pct=fast_sl_pct,
    )


def format_z15_report(rep: Z15ExcaliburReport) -> str:
    def _m(m: SliceMetrics) -> str:
        return (
            f"N={m.n_trades:3d} | WR {m.win_rate_pct:5.1f}% | Exp {m.expectancy_u:+6.3f}U | "
            f"{m.net_u:+7.2f}U | RealDD {m.real_dd_u:5.2f}U | MaxLS {m.max_losing_streak:2d} | RoMC {m.romc:+5.2f}"
        )

    ok_tag = "[PASS]" if (rep.integrity_pass and rep.zero_be_pass) else "[FAIL]"
    lines = [
        "=== CARBON Z15 EXCALIBUR (5-RING INSTITUTIONAL PHYSICS COPILOT) — S4 BENCHMARK ===",
        (
            f"Integrity: {ok_tag} S4 N ({rep.s4_total_n}) == sum Solo N ({rep.solo_sum_n}) | "
            f"Zero-0.00R-BE: {rep.zero_be_pass} | Co-Fire {rep.cofire_pct:.1f}% | "
            f"Median R0 ${rep.median_r0_pts:.2f} | FastSL<=15m {rep.fast_sl_15m_pct:.1f}% | Runtime {rep.runtime_sec:.2f}s"
        ),
        f"Pre  [0:{rep.n_pre}): {_m(rep.pre_all)}  (h1 {rep.pre_h1.net_u:+.2f}U / h2 {rep.pre_h2.net_u:+.2f}U)",
        f"Pre  Stress (+60s & 1.5x): {_m(rep.pre_stress)}",
        f"OOS  [{rep.n_pre}:{rep.n_bars}): {_m(rep.oos_all)}",
        f"OOS  Stress (+60s & 1.5x): {_m(rep.oos_stress)}",
        "--- Branches & Directional Asymmetry ---",
        f"  * P-Branch Pre: {_m(rep.p_pre)} || OOS: {_m(rep.p_oos)}",
        f"  * E-Branch Pre: {_m(rep.e_pre)} || OOS: {_m(rep.e_oos)}",
        (
            f"  * BUY  Pre: {_m(rep.buy_pre)} (h1 {rep.buy_h1_net:+.2f} / h2 {rep.buy_h2_net:+.2f}) "
            f"|| OOS: N={rep.buy_oos.n_trades:2d} WR {rep.buy_oos.win_rate_pct:5.1f}% {rep.buy_oos.net_u:+6.2f}U RoMC {rep.buy_oos.romc:+5.2f}"
        ),
        (
            f"  * SELL Pre: {_m(rep.sell_pre)} (h1 {rep.sell_h1_net:+.2f} / h2 {rep.sell_h2_net:+.2f}) "
            f"|| OOS: N={rep.sell_oos.n_trades:2d} WR {rep.sell_oos.win_rate_pct:5.1f}% {rep.sell_oos.net_u:+6.2f}U RoMC {rep.sell_oos.romc:+5.2f}"
        ),
        "--- Z15 Solo Modules (1.0U L1-Only: Pre | OOS | Uncapped Pre tau_m | Med R0) ---",
    ]
    for mod_id, (m_pre, m_oos, med_r0) in rep.solo_metrics.items():
        tau_v = rep.calibrated_taus.get(mod_id, 0.0)
        role_t = MODULE_REGISTRY[mod_id].role if mod_id in MODULE_REGISTRY else "?"
        sc_t = MODULE_REGISTRY[mod_id].scope if mod_id in MODULE_REGISTRY else "?"
        lines.append(
            f"  * [{role_t}] {mod_id:<20s} ({sc_t:<3s}, tau={tau_v:.4f}, R0=${med_r0:5.2f}): "
            f"Pre N={m_pre.n_trades:2d} ({m_pre.net_u:+6.2f}U, WR {m_pre.win_rate_pct:5.1f}%, MaxLS {m_pre.max_losing_streak:2d}) | "
            f"OOS N={m_oos.n_trades:2d} ({m_oos.net_u:+6.2f}U, WR {m_oos.win_rate_pct:5.1f}%, RoMC {m_oos.romc:+5.2f})"
        )
    lines.append("--- Ring 3 & Ring 5 Split-Half Pre-OOS Loop Audit ---")
    for k, v in rep.loop_audit.items():
        lines.append(f"  * {k}: {v}")
    return "\n".join(lines)


def run_z15_excalibur_harness(
    m1_data: Any,
    n_pre: int = 270_641,
    registry: Mapping[str, ModuleSpec] = MODULE_REGISTRY,
    print_report: bool = True,
) -> Z15ExcaliburReport:
    t0 = time.perf_counter()
    bus = build_excalibur_planetary_bus(m1_data, n_pre=n_pre)
    eff_n_pre = int(bus["n_pre"])
    n_bars = int(bus["n_bars"])
    h_mid = eff_n_pre // 2

    solo_by_mod, merged_intents, calibrated_taus = evaluate_all_modules(bus, eff_n_pre, registry)
    ring5_gates, loop_audit = calibrate_ring5_split_half_gates(bus, merged_intents, eff_n_pre)
    s4_tickets = compile_excalibur_tickets(bus, merged_intents, loop_gates=ring5_gates)

    s4_res = simulate_tickets_m1(bus, s4_tickets, stress=False, use_soft_size=True)
    s4_stress = simulate_tickets_m1(bus, s4_tickets, stress=True, use_soft_size=True)

    solo_sum_n = 0
    solo_metrics: dict[str, tuple[SliceMetrics, SliceMetrics, float]] = {}
    for mod_id, mod_intents in solo_by_mod.items():
        mod_tks = compile_excalibur_tickets(bus, mod_intents, loop_gates=ring5_gates)
        mod_res = simulate_tickets_m1(bus, mod_tks, stress=False, use_soft_size=False)
        solo_sum_n += len(mod_res)
        med_r0_m = float(np.median([t.risk_pts for t in mod_tks])) if mod_tks else float(np.median(bus["r0_floor"][:eff_n_pre]))
        m_pre = compute_slice_metrics(f"{mod_id}_PRE", [r for r in mod_res if r.ticket.bar_idx < eff_n_pre])
        m_oos = compute_slice_metrics(f"{mod_id}_OOS", [r for r in mod_res if r.ticket.bar_idx >= eff_n_pre])
        solo_metrics[mod_id] = (m_pre, m_oos, med_r0_m)

    s4_total_n = len(s4_res)
    integrity_pass = s4_total_n == solo_sum_n
    zero_be_pass = all(tk.stage1_r <= -0.1499 for tk in s4_tickets)
    unique_bars = len({tk.bar_idx for tk in s4_tickets})
    cofire_pct = (100.0 * (s4_total_n - unique_bars) / s4_total_n) if s4_total_n > 0 else 0.0
    median_r0 = float(np.median([tk.risk_pts for tk in s4_tickets])) if s4_tickets else float(np.median(bus["r0_floor"][:eff_n_pre]))
    fast_sl_all = (100.0 * sum(1 for r in s4_res if r.is_fast_sl_15m) / s4_total_n) if s4_total_n > 0 else 0.0

    pre_r = [r for r in s4_res if r.ticket.bar_idx < eff_n_pre]
    pre_h1_r = [r for r in pre_r if r.ticket.bar_idx < h_mid]
    pre_h2_r = [r for r in pre_r if r.ticket.bar_idx >= h_mid]
    oos_r = [r for r in s4_res if r.ticket.bar_idx >= eff_n_pre]
    buy_pre_r = [r for r in pre_r if r.ticket.side == 1]
    sell_pre_r = [r for r in pre_r if r.ticket.side == -1]

    report = Z15ExcaliburReport(
        runtime_sec=time.perf_counter() - t0,
        n_bars=n_bars,
        n_pre=eff_n_pre,
        s4_total_n=s4_total_n,
        solo_sum_n=solo_sum_n,
        integrity_pass=integrity_pass,
        zero_be_pass=zero_be_pass,
        cofire_pct=cofire_pct,
        median_r0_pts=median_r0,
        fast_sl_15m_pct=fast_sl_all,
        calibrated_taus=MappingProxyType(calibrated_taus),
        ring5_gates=MappingProxyType(ring5_gates),
        loop_audit=MappingProxyType(loop_audit),
        pre_all=compute_slice_metrics("PRE_ALL", pre_r),
        pre_h1=compute_slice_metrics("PRE_H1", pre_h1_r),
        pre_h2=compute_slice_metrics("PRE_H2", pre_h2_r),
        pre_stress=compute_slice_metrics("PRE_STRESS", [r for r in s4_stress if r.ticket.bar_idx < eff_n_pre]),
        oos_all=compute_slice_metrics("OOS_ALL", oos_r),
        oos_stress=compute_slice_metrics("OOS_STRESS", [r for r in s4_stress if r.ticket.bar_idx >= eff_n_pre]),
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
        tickets=tuple(s4_tickets),
    )

    if print_report:
        print(format_z15_report(report))
    return report
