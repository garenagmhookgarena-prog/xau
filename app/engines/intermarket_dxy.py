"""Intermarket DXYm Engine (real ``DXYm`` symbol from MT5).

Computes, strictly on *closed bars only* (no look-ahead):
  * Rolling Pearson correlation (20/50/100 bars) of XAUUSDm vs DXYm returns
  * DXY Support/Resistance alignment relative to the current DXY position
  * SMT (Smart Money Technique) divergence between XAUUSDm and DXYm

Zone-Only: this module produces *context features only*. It never computes or
recommends Entry / SL / TP / RR. ``DXYm`` is a real MT5 symbol (not a proxy);
when unavailable the feature is disabled and clearly reported as unavailable
(never fabricated).
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from config import setup_logger

log = setup_logger("mza.dxy")

DXY_SYMBOL = "DXYm"
DXY_TF_BARS: dict[str, int] = {"M5": 3000, "M15": 2000, "M30": 1500, "H1": 1500}
CORR_WINDOWS: tuple[int, ...] = (20, 50, 100)
TF_SR_LOOKBACK: dict[str, int] = {"M5": 240, "M15": 96, "M30": 96, "H1": 72}


def rolling_correlation(a: Any, b: Any, window: int) -> np.ndarray:
    """Causal rolling Pearson correlation of *returns* over ``window`` closed bars.

    Output[i] uses only bars <= i. Returns an array aligned to ``a``/``b`` with
    ``np.nan`` for the first ``window`` bars. Returns are used (not prices) so
    the correlation is not driven by co-trending price levels.
    """
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if len(a) != len(b):
        raise ValueError("a and b must have equal length")
    if len(a) < window:
        return np.full(len(a), np.nan)
    sa = pd.Series(a)
    sb = pd.Series(b)
    ra = sa.pct_change()
    rb = sb.pct_change()
    return ra.rolling(window, min_periods=window).corr(rb).to_numpy(dtype=np.float64)


def _align(xau_df: pd.DataFrame, dxy_df: pd.DataFrame) -> pd.DataFrame:
    """Inner-join XAU and DXY bars on ``time`` and prefix columns."""
    req = ("time", "open", "high", "low", "close")
    for df, tag in ((xau_df, "xau"), (dxy_df, "dxy")):
        for c in req:
            if c not in df.columns:
                raise ValueError(f"{tag} dataframe missing column {c}")
    x = xau_df[list(req)].copy().rename(
        columns={c: f"xau_{c}" for c in req[1:]}
    )
    d = dxy_df[list(req)].copy().rename(
        columns={c: f"dxy_{c}" for c in req[1:]}
    )
    m = pd.merge(x, d, on="time", how="inner").sort_values("time").reset_index(drop=True)
    return m


def smt_divergence(m: pd.DataFrame, lookback: int = 20) -> dict[str, Any]:
    """Detect SMT divergence: XAU makes a higher high while DXYm makes a lower
    high (bullish XAU / dollar weakness), or the mirror for lower lows."""
    if len(m) < lookback:
        return {"type": None, "bias": "NEUTRAL", "note": "insufficient bars"}
    h = max(2, lookback // 2)
    prior = m.iloc[-lookback:-h]
    recent = m.iloc[-h:]
    xau_hh = float(recent["xau_high"].max()) > float(prior["xau_high"].max())
    dxy_hh = float(recent["dxy_high"].max()) > float(prior["dxy_high"].max())
    xau_ll = float(recent["xau_low"].min()) < float(prior["xau_low"].min())
    dxy_ll = float(recent["dxy_low"].min()) < float(prior["dxy_low"].min())

    if xau_hh and not dxy_hh:
        return {"type": "SMT_BULLISH_XAU", "bias": "BULLISH_XAU",
                "note": "XAU higher high + DXYm lower high (dollar weakness divergence)"}
    if xau_ll and not dxy_ll:
        return {"type": "SMT_BEARISH_XAU", "bias": "BEARISH_XAU",
                "note": "XAU lower low + DXYm higher low (dollar strength divergence)"}
    return {"type": None, "bias": "NEUTRAL", "note": "no SMT divergence in lookback"}


def dxy_sr_alignment(m: pd.DataFrame, lookback: int = 60) -> dict[str, Any]:
    """Locate DXYm within its recent range (0=at low/support, 1=at high/resistance)."""
    sub = m.tail(lookback)
    if sub.empty:
        return {"alignment": None, "position_pct": None, "note": "insufficient bars"}
    last = float(sub["dxy_close"].iloc[-1])
    hi = float(sub["dxy_high"].max())
    lo = float(sub["dxy_low"].min())
    rng = max(hi - lo, 1e-9)
    pos = (last - lo) / rng
    pct = round(100.0 * pos, 1)
    if pos >= 0.70:
        return {"alignment": "DXY_NEAR_RESISTANCE", "xau_bias_support": "BEARISH_XAU", "position_pct": pct}
    if pos <= 0.30:
        return {"alignment": "DXY_NEAR_SUPPORT", "xau_bias_support": "BULLISH_XAU", "position_pct": pct}
    return {"alignment": "DXY_MID_RANGE", "xau_bias_support": "NEUTRAL", "position_pct": pct}


def project_dxy_sr_to_xau(m: pd.DataFrame, lookback: int = 60) -> dict[str, Any]:
    """Convert DXYm Support/Resistance levels into equivalent XAUUSD price levels via causal return beta."""
    sub = m.tail(max(lookback, 20))
    if len(sub) < 20:
        return {"valid": False, "reason": "insufficient bars"}
    dxy_last = float(sub["dxy_close"].iloc[-1])
    xau_last = float(sub["xau_close"].iloc[-1])
    dxy_res = float(sub["dxy_high"].max())
    dxy_sup = float(sub["dxy_low"].min())
    rx = sub["xau_close"].pct_change().dropna().to_numpy(dtype=np.float64)
    rd = sub["dxy_close"].pct_change().dropna().to_numpy(dtype=np.float64)
    if len(rx) < 10 or np.std(rx) <= 1e-12 or np.std(rd) <= 1e-12:
        return {"valid": False, "reason": "zero variance"}
    cov = float(np.mean((rx - np.mean(rx)) * (rd - np.mean(rd))))
    var_d = float(np.var(rd))
    beta = cov / max(var_d, 1e-12)
    corr = float(np.corrcoef(rx, rd)[0, 1])
    if not (corr <= -0.20 and beta < 0):
        return {
            "valid": False,
            "dxy_sup": round(dxy_sup, 3),
            "dxy_res": round(dxy_res, 3),
            "dxy_last": round(dxy_last, 3),
            "beta": round(beta, 3),
            "corr": round(corr, 3),
            "reason": "weak/non-inverse correlation",
        }
    pct_to_res = (dxy_res - dxy_last) / max(dxy_last, 1e-9)
    pct_to_sup = (dxy_sup - dxy_last) / max(dxy_last, 1e-9)
    xau_sup_from_dxy_res = round(xau_last * (1.0 + beta * pct_to_res), 2)
    xau_res_from_dxy_sup = round(xau_last * (1.0 + beta * pct_to_sup), 2)
    return {
        "valid": True,
        "dxy_last": round(dxy_last, 3),
        "dxy_sup": round(dxy_sup, 3),
        "dxy_res": round(dxy_res, 3),
        "beta": round(beta, 3),
        "corr": round(corr, 3),
        "xau_sup_from_dxy_res": xau_sup_from_dxy_res,
        "xau_res_from_dxy_sup": xau_res_from_dxy_sup,
    }


def compute_dual_market_gap(m: pd.DataFrame, window: int = 20) -> dict[str, Any]:
    """Measure 2-market Z-score gap (Z_xau + Z_dxy) to detect DXY leading Gold."""
    if len(m) < max(window + 2, 52):
        return {"valid": False, "gap_z": 0.0, "z_xau": 0.0, "z_dxy": 0.0, "signal": "NEUTRAL"}
    sx = m["xau_close"].astype(float)
    sd = m["dxy_close"].astype(float)
    std_x = max(float(sx.rolling(window).std().iloc[-1]), 1e-6)
    std_d = max(float(sd.rolling(window).std().iloc[-1]), 1e-6)
    zx = (float(sx.iloc[-1]) - float(sx.rolling(window).mean().iloc[-1])) / std_x
    zd = (float(sd.iloc[-1]) - float(sd.rolling(window).mean().iloc[-1])) / std_d
    gap_z = zx + zd
    e50 = float(sx.ewm(span=50, adjust=False).mean().iloc[-1])
    above_ema50 = float(sx.iloc[-1]) > e50
    sig = "NEUTRAL"
    if gap_z <= -2.2 and above_ema50:
        sig = "BULLISH_CATCHUP"
    elif gap_z >= 2.2 and not above_ema50:
        sig = "BEARISH_CATCHUP"
    return {
        "valid": True,
        "gap_z": round(gap_z, 2),
        "z_xau": round(zx, 2),
        "z_dxy": round(zd, 2),
        "above_ema50": above_ema50,
        "signal": sig,
    }


def analyze_dxy_intermarket(
    xau_data: dict[str, pd.DataFrame],
    dxy_data: dict[str, pd.DataFrame] | None,
    corr_windows: tuple[int, ...] = CORR_WINDOWS,
) -> dict[str, Any]:
    """Aggregate DXYm intermarket features per timeframe (causal, closed bars)."""
    result: dict[str, Any] = {
        "symbol": DXY_SYMBOL,
        "available": False,
        "timeframes": {},
    }
    if not dxy_data:
        result["note"] = "DXYm unavailable (feature disabled; not fabricated)."
        return result

    for tf in ("H1", "M30", "M15", "M5"):
        if tf not in xau_data or tf not in dxy_data:
            continue
        xau_df = xau_data[tf]
        dxy_df = dxy_data[tf]
        if xau_df is None or dxy_df is None or xau_df.empty or dxy_df.empty:
            continue
        try:
            m = _align(xau_df, dxy_df)
        except ValueError:
            continue
        if len(m) < max(corr_windows) + 2:
            continue

        corrs: dict[str, float | None] = {}
        for w in corr_windows:
            c = rolling_correlation(m["xau_close"].to_numpy(), m["dxy_close"].to_numpy(), w)
            last = c[-1]
            corrs[f"corr_{w}"] = round(float(last), 3) if not np.isnan(last) else None

        lb = TF_SR_LOOKBACK.get(tf, 72)
        result["timeframes"][tf] = {
            "bars": int(len(m)),
            "correlations": corrs,
            "corr_now": corrs.get("corr_20"),
            "smt": smt_divergence(m),
            "sr_alignment": dxy_sr_alignment(m, lookback=lb),
            "xau_projection": project_dxy_sr_to_xau(m, lookback=lb),
            "dual_gap": compute_dual_market_gap(m),
        }

    result["available"] = bool(result["timeframes"])
    if not result["available"]:
        result["note"] = "DXYm data too short to compute intermarket features."
        return result

    # Primary read from H1, falling back to M30, M15 then M5
    primary = result["timeframes"].get("H1") or result["timeframes"].get("M30") or result["timeframes"].get("M15") or result["timeframes"].get("M5")
    result["primary_tf"] = next(
        (tf for tf in ("H1", "M30", "M15", "M5") if tf in result["timeframes"] and result["timeframes"][tf] is primary),
        "H1",
    )
    if "M30" in result["timeframes"]:
        result["m30_dual_gap"] = result["timeframes"]["M30"].get("dual_gap", {})
    return result


def dxy_zone_feature(intermarket: dict[str, Any], zone_type: str) -> dict[str, Any]:
    """Map the intermarket read to a numeric feature for a specific XAU zone side.

    Returns ``value`` in [-1, 1] where +1 strongly supports the zone side
    (DEMAND -> bullish XAU, SUPPLY -> bearish XAU) and -1 opposes it.
    """
    if not intermarket or not intermarket.get("available"):
        return {"value": 0.0, "reason": "DXYm unavailable"}
    primary = intermarket["timeframes"].get(intermarket.get("primary_tf", "H1"))
    if not primary:
        return {"value": 0.0, "reason": "no primary timeframe"}

    score = 0.0
    corr = primary.get("corr_now")
    if corr is not None:
        # XAU/USD vs USD index are typically inversely related; more negative
        # correlation strengthens the inverse (dollar-driven) relationship.
        score += -float(corr) * 0.5

    smt_bias = primary.get("smt", {}).get("bias")
    if zone_type == "DEMAND":
        if smt_bias == "BULLISH_XAU":
            score += 1.0
        elif smt_bias == "BEARISH_XAU":
            score -= 1.0
    elif zone_type == "SUPPLY":
        if smt_bias == "BEARISH_XAU":
            score += 1.0
        elif smt_bias == "BULLISH_XAU":
            score -= 1.0

    value = float(np.clip(score, -1.0, 1.0))
    return {
        "value": round(value, 3),
        "corr_now": corr,
        "smt_bias": smt_bias,
        "sr_alignment": primary.get("sr_alignment", {}).get("alignment"),
        "reason": f"corr={corr}, smt={smt_bias}",
    }


def fetch_dxy_multi_tf(tf_bars: dict[str, int] | None = None):
    """Fetch real DXYm bars from MT5 (M5/M15/H1) using the shared loader."""
    from data_loader import fetch_mt5_multi_tf

    return fetch_mt5_multi_tf(symbol=DXY_SYMBOL, tf_bars=tf_bars or DXY_TF_BARS)
