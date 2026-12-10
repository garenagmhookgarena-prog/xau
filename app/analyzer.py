"""Main pipeline for Advanced AI Market Zone Analyzer (Zone-Only: NO Entry/SL/TP/RR)."""
from __future__ import annotations

import argparse
import csv
import json
import queue
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from config import MIN_RECOMMENDED_SCORE, OUTPUT_DIR, SYMBOL, setup_logger
from data_loader import DataQualityReport, fetch_mt5_multi_tf
from engines.ict_smc import analyze_ict_smc
from engines.ict_master_overlays import compute_ict_master_suite
from engines.llm_analyst import answer_zone_command, evaluate_zones_with_llm
from engines.market_structure import analyze_market_structure
from engines.multi_timeframe import check_mtf_confluence
from engines.order_flow import analyze_order_flow, compute_atr
from engines.support_resistance import analyze_support_resistance
from engines.trend_detector import analyze_multi_tf_trend
from engines.zone_clustering import cluster_zones
from engines.zone_scoring import apply_research_adjustments, load_adaptive_weights, score_zone, score_zone_v2
from engines.zone_status import evaluate_zone_status
from engines.wyckoff_signals import deduplicate_signals, evaluate_zone_signals
from engines.neural_scorer import score_zone_neural
from engines.intermarket_dxy import analyze_dxy_intermarket, dxy_zone_feature
from engines.oi_analyzer import detect_liquidity_walls, overlap_with_zones

log = setup_logger("mza.analyzer")
COMMON_FILES = Path.home() / "AppData" / "Roaming" / "MetaQuotes" / "Terminal" / "Common" / "Files"


def _zone_extra_features(
    zone: dict[str, Any],
    tf: str,
    intermarket: dict[str, Any],
    walls_by_tf: dict[str, list[dict[str, Any]]],
    atr_by_tf: dict[str, float],
) -> dict[str, float]:
    """Build presentation-time adaptive features for a zone (causal, Zone-Only).

    ``delta_flip2_surge`` and ``zone_depth`` are touch-time concepts; at zone
    presentation time they are set neutral (0.0). ``adaptive_benchmark.py`` uses
    their touch-time equivalents for the walk-forward OOS validation.
    """
    extra: dict[str, float] = {}
    extra["dxy_alignment"] = (
        dxy_zone_feature(intermarket, zone.get("type", "DEMAND"))["value"]
        if intermarket.get("available") else 0.0
    )
    atr = float(atr_by_tf.get(tf, 1.0) or 1.0)
    tol = 0.25 * atr
    overlap = False
    for w in walls_by_tf.get(tf, []):
        if (float(zone.get("low", 0.0)) - tol) <= w["price"] <= (float(zone.get("high", 0.0)) + tol):
            overlap = True
            break
    extra["liquidity_wall_overlap"] = 1.0 if overlap else 0.0
    z_time = int(zone.get("time", 0) or 0)
    if z_time > 0:
        hr = datetime.fromtimestamp(z_time, tz=timezone.utc).hour
        extra["session_kill_zone"] = 1.0 if (7 <= hr <= 11 or 12 <= hr <= 17) else 0.0
    else:
        extra["session_kill_zone"] = 0.0
    extra["delta_flip2_surge"] = 0.0
    extra["zone_depth"] = 0.0
    return extra


def _fetch_dxy_safe() -> dict[str, pd.DataFrame] | None:
    """Fetch real DXYm (best-effort). Returns None if unavailable (never fabricated)."""
    try:
        from engines.intermarket_dxy import fetch_dxy_multi_tf

        dxy_data, _ = fetch_dxy_multi_tf()
        return dxy_data
    except Exception as exc:  # noqa: BLE001 - graceful degradation
        log.warning("DXYm fetch failed (intermarket feature disabled): %s", exc)
        return None


def analyze_snapshot(
    data: dict[str, pd.DataFrame],
    reports: dict[str, DataQualityReport],
    symbol: str = SYMBOL,
    min_score: float = MIN_RECOMMENDED_SCORE,
    dxy_data: dict[str, pd.DataFrame] | None = None,
    prev_zones: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run all engines causally on closed bars and return Zone-Only JSON + structure events."""
    of_by_tf: dict[str, dict] = {}
    sr_by_tf: dict[str, dict] = {}
    ms_by_tf: dict[str, dict] = {}
    ict_by_tf: dict[str, dict] = {}
    atr_by_tf: dict[str, float] = {}
    cands_by_tf: dict[str, list[dict]] = {}

    for tf in ("H4", "H1", "M30", "M15", "M5"):
        if tf not in data or data[tf].empty:
            continue
        df = data[tf]
        atr_by_tf[tf] = float(compute_atr(df, 14)[-1])
        of_res = analyze_order_flow(df, lookback=300)
        sr_res = analyze_support_resistance(df, of_res["volume_profile"], tf)
        ms_res = analyze_market_structure(df, tf)
        ict_res = analyze_ict_smc(df, ms_res, tf)

        of_by_tf[tf] = of_res
        sr_by_tf[tf] = sr_res
        ms_by_tf[tf] = ms_res
        ict_by_tf[tf] = ict_res

        vp = of_res["volume_profile"]
        of_events = of_res["events"]
        tf_cands: list[dict] = []

        # Convert ICT zones into unified candidate dicts
        for iz in ict_res["zones"]:
            mid = 0.5 * (iz["low"] + iz["high"])
            vp_al = (vp.val <= mid <= vp.vah) or any(abs(hv - mid) <= 0.6 * atr_by_tf[tf] for hv in vp.hvn_levels)
            of_al = any(
                (ev["price_low"] <= iz["high"] and ev["price_high"] >= iz["low"])
                for ev in of_events
            )
            ev_list = [iz["sub_type"]]
            if iz.get("has_displacement"):
                ev_list.append("DISPLACEMENT")
            if iz.get("has_sweep"):
                ev_list.append("LIQUIDITY_SWEEP")
            if iz.get("has_mss"):
                ev_list.append("MSS")
            if vp_al:
                ev_list.append("VOLUME_PROFILE")
            if of_al:
                ev_list.append("ORDER_FLOW")

            tf_cands.append({
                "type": iz["type"],
                "sub_type": iz["sub_type"],
                "timeframe": tf,
                "time": iz["time"],
                "low": iz["low"],
                "high": iz["high"],
                "evidence": ev_list,
                "supporting_algorithms": ["ICT_SMC"] + (["VOLUME_PROFILE"] if vp_al else []) + (["ORDER_FLOW"] if of_al else []),
                "has_ob": iz["sub_type"] in ("ORDER_BLOCK", "BREAKER", "MITIGATION"),
                "has_fvg": iz["sub_type"] == "FVG",
                "has_ifvg": iz["sub_type"] == "IFVG",
                "has_sweep": iz.get("has_sweep", False),
                "has_displacement": iz.get("has_displacement", False),
                "has_mss": iz.get("has_mss", False),
                "sr_touches": 0,
                "strong_rejections": 0,
                "vp_aligned": vp_al,
                "of_aligned": of_al,
            })

        # Convert S/R dynamic zones into unified candidate dicts
        for sz in sr_res["zones"]:
            mid = sz["midpoint"]
            vp_al = any("VP_" in tg for tg in sz["tags"]) or (vp.val <= mid <= vp.vah)
            of_al = any(
                (ev["price_low"] <= sz["high"] and ev["price_high"] >= sz["low"])
                for ev in of_events
            )
            tf_cands.append({
                "type": sz["type"],
                "sub_type": "SR_DYNAMIC",
                "timeframe": tf,
                "time": int(df["time"].iloc[max(0, len(df) - 120)]),
                "low": sz["low"],
                "high": sz["high"],
                "evidence": sz["tags"] + (["ORDER_FLOW"] if of_al else []),
                "supporting_algorithms": ["DYNAMIC_SR"] + (["VOLUME_PROFILE"] if vp_al else []) + (["ORDER_FLOW"] if of_al else []),
                "has_ob": False,
                "has_fvg": False,
                "has_ifvg": False,
                "has_sweep": False,
                "has_displacement": False,
                "has_mss": False,
                "sr_touches": sz["touches"],
                "strong_rejections": sz["strong_rejections"],
                "vp_aligned": vp_al,
                "of_aligned": of_al,
            })

        cands_by_tf[tf] = tf_cands

    all_cands = [z for tf_list in cands_by_tf.values() for z in tf_list]
    clustered = cluster_zones(all_cands, atr_by_tf)

    # Intermarket (real DXYm) + Liquidity-Wall proxy + ICT Master Suite per TF (causal, Zone-Only)
    intermarket = analyze_dxy_intermarket(data, dxy_data)
    walls_by_tf: dict[str, list[dict[str, Any]]] = {}
    ict_by_tf: dict[str, dict[str, Any]] = {}
    for tf in ("H4", "H1", "M30", "M15", "M5"):
        if tf in data and not data[tf].empty:
            lw_lb = 600 if tf == "M5" else 300
            lw_bins = 50 if tf == "M5" else 40
            walls_by_tf[tf] = detect_liquidity_walls(data[tf], lookback=lw_lb, n_bins=lw_bins, strength_mult=1.5)
            ict_by_tf[tf] = compute_ict_master_suite(data[tf])

    d1_regime: dict[str, Any] = {"available": False}
    if "D1" in data and not data["D1"].empty and len(data["D1"]) >= 20:
        d1_df = data["D1"]
        d1_c = d1_df["close"].to_numpy(dtype=float)
        d1_e20 = float(pd.Series(d1_c).ewm(span=20, adjust=False).mean().iloc[-1])
        d1_e50 = float(pd.Series(d1_c).ewm(span=50, adjust=False).mean().iloc[-1])
        d1_atr_val = float(compute_atr(d1_df, 14)[-1])
        d1_bias = "BULLISH" if d1_e20 > d1_e50 else "BEARISH"
        d1_regime = {
            "available": True,
            "bias": d1_bias,
            "ema20": round(d1_e20, 2),
            "ema50": round(d1_e50, 2),
            "pdh": round(float(d1_df["high"].iloc[-1]), 2),
            "pdl": round(float(d1_df["low"].iloc[-1]), 2),
            "d1_close": round(float(d1_c[-1]), 2),
            "d1_atr": round(d1_atr_val, 2),
        }

    final_zones: list[dict[str, Any]] = []
    d_cnt = s_cnt = 0
    invalidated_24h_by_tf: dict[str, int] = {}
    for cl in clustered:
        tf_c = cl["timeframe"]
        if tf_c in data and not data[tf_c].empty:
            st_chk = evaluate_zone_status(data[tf_c], cl["low"], cl["high"], cl["type"], cl["time"])
            if st_chk["status"] == "INVALIDATED":
                last_t = int(data[tf_c]["time"].iloc[-1])
                if last_t - int(cl.get("time", 0) or 0) <= 86400:
                    invalidated_24h_by_tf[tf_c] = invalidated_24h_by_tf.get(tf_c, 0) + 1

    for cl in clustered:
        tf = cl["timeframe"]
        df_tf = data[tf]
        st_info = evaluate_zone_status(df_tf, cl["low"], cl["high"], cl["type"], cl["time"])
        if st_info["status"] == "INVALIDATED":
            continue
        mtf_info = check_mtf_confluence(cl["low"], cl["high"], cl["type"], tf, ms_by_tf, cands_by_tf)
        if mtf_info["ltf_confirmed"] or mtf_info["htf_confirmed"]:
            cl["supporting_algorithms"].append("MULTI_TIMEFRAME")
            cl["evidence"].append(f"MTF_{','.join(mtf_info['supporting_tfs'])}")

        # Fuse ICT Master Suite signals (OB/iOB, IFVG, OTE 62-79%, Wyckoff, DXY->XAU S/R) with existing zone
        ict_tf = ict_by_tf.get(tf, {})
        is_dem = cl["type"] == "DEMAND"
        atr_tf = float(atr_by_tf.get(tf, 1.0) or 1.0)
        ict_bonus = 0.0
        for ob in ict_tf.get("obs", []):
            if ob["bull"] == is_dem and ob["bot"] <= cl["high"] and ob["top"] >= cl["low"]:
                cl["has_ob"] = True
                tag = f"ICT_{'iOB' if ob.get('is_int') else 'OB'}({ob.get('grade', 'B')})"
                if tag not in cl["evidence"]:
                    cl["evidence"].append(tag)
                ict_bonus = max(ict_bonus, 2.0 if ob.get("is_int") else 3.5)
        for ig in ict_tf.get("ifvgs", []):
            if ig["bull"] == is_dem and ig["bot"] <= cl["high"] and ig["top"] >= cl["low"]:
                cl["has_ifvg"] = True
                if "ICT_IFVG" not in cl["evidence"]:
                    cl["evidence"].append("ICT_IFVG")
                ict_bonus += 1.5
                break
        dr = ict_tf.get("dealing_range", {})
        if dr.get("valid") and ((is_dem and dr.get("leg_up")) or ((not is_dem) and (not dr.get("leg_up")))):
            if dr["ote_bot"] <= cl["high"] and dr["ote_top"] >= cl["low"]:
                if "OTE_62_79" not in cl["evidence"]:
                    cl["evidence"].append("OTE_62_79")
                ict_bonus += 2.5
        wy = ict_tf.get("wyckoff", {})
        wy_st = int(wy.get("state", 0) or 0)
        if (is_dem and wy_st in (1, 2)) or ((not is_dem) and wy_st in (-1, -2)):
            wtag = f"WYCKOFF({wy.get('cycle', '')})"
            if wtag not in cl["evidence"]:
                cl["evidence"].append(wtag)
            ict_bonus += 1.5
        im_tf = (intermarket.get("timeframes") or {}).get(tf, {})
        proj = im_tf.get("xau_projection", {})
        if proj.get("valid"):
            target_px = proj.get("xau_sup_from_dxy_res") if is_dem else proj.get("xau_res_from_dxy_sup")
            if target_px is not None and (cl["low"] - 0.5 * atr_tf) <= float(target_px) <= (cl["high"] + 0.5 * atr_tf):
                if "DXY_SR_PROJ" not in cl["evidence"]:
                    cl["evidence"].append("DXY_SR_PROJ")
                ict_bonus += 2.0

        conf = reports[tf].confidence if tf in reports else "MEDIUM"
        extra = _zone_extra_features(cl, tf, intermarket, walls_by_tf, atr_by_tf)
        sc_info = score_zone_v2(cl, mtf_info, st_info, conf, extra=extra)
        if ict_bonus > 0.0:
            from engines.zone_scoring import grade_from_score
            fused_sc = round(min(100.0, sc_info["score"] + min(8.0, ict_bonus)), 1)
            sc_info["score"] = fused_sc
            sc_info["grade"] = grade_from_score(fused_sc)

        nested_h4 = any(
            hz["type"] == cl["type"] and hz["low"] <= cl["high"] and hz["high"] >= cl["low"]
            for hz in cands_by_tf.get("H4", [])
        )
        if nested_h4 and "NESTED_H4" not in cl["evidence"]:
            cl["evidence"].append("NESTED_H4")
        sig_info = evaluate_zone_signals(
            df_tf,
            cl,
            h4_df=data.get("H4"),
            cascade_count=invalidated_24h_by_tf.get(tf, 0),
        )
        for stag in sig_info.get("tags", []):
            if stag not in cl["evidence"]:
                cl["evidence"].append(stag)
        nn_info = score_zone_neural(
            df_tf,
            cl,
            touch_idx=sig_info.get("touch_idx"),
            dxy_df=(dxy_data or {}).get(tf),
        )
        if nn_info.get("nn_available") and nn_info.get("nn_prob_bounce", 0.0) >= 0.55 and "NN_HIGH_BOUNCE" not in cl["evidence"]:
            cl["evidence"].append("NN_HIGH_BOUNCE")
        sc_info = apply_research_adjustments(sc_info, sig_info=sig_info, nested_h4=nested_h4, nn_info=nn_info)
        if tf == "M30" and d1_regime.get("available"):
            if (cl["type"] == "DEMAND" and d1_regime["bias"] == "BULLISH") or (cl["type"] == "SUPPLY" and d1_regime["bias"] == "BEARISH"):
                from engines.zone_scoring import grade_from_score
                sc_info["score"] = round(min(100.0, sc_info["score"] + 3.0), 1)
                sc_info["grade"] = grade_from_score(sc_info["score"])
                if "D1_ALIGNED" not in cl["evidence"]:
                    cl["evidence"].append("D1_ALIGNED")
        if (cl["high"] - cl["low"]) < 0.8:
            continue
        # Keep M5 candidates available as fallback S/R even if score < min_score
        if sc_info["score"] < min_score and tf != "M5":
            continue

        if cl["type"] == "DEMAND":
            d_cnt += 1
            zid = f"D{d_cnt:03d}"
        else:
            s_cnt += 1
            zid = f"S{s_cnt:03d}"

        final_zones.append({
            "id": zid,
            "type": cl["type"],
            "high": cl["high"],
            "low": cl["low"],
            "midpoint": cl["midpoint"],
            "timeframe": tf,
            "time": int(cl.get("time", 0) or 0),
            "atr": round(float(atr_by_tf.get(tf, 0.0)), 3),
            "score": sc_info["score"],
            "grade": sc_info["grade"],
            "status": st_info["status"],
            "high_bounce": sc_info.get("high_bounce", False),
            "kill_zone": sc_info.get("kill_zone", False),
            "evidence": sorted(set(cl["evidence"])),
            "supporting_algorithms": sorted(set(cl["supporting_algorithms"])),
            "confidence": sc_info["confidence"],
            "signal": sig_info,
        })

    last_close = float(data["M5"]["close"].iloc[-1]) if "M5" in data else float(data["M15"]["close"].iloc[-1])

    # Enforce directional validity: DEMAND must be below/at current price; SUPPLY must be above/at current price
    final_zones = [
        z for z in final_zones
        if (z["type"] == "DEMAND" and z["low"] <= last_close + 0.5)
        or (z["type"] == "SUPPLY" and z["high"] >= last_close - 0.5)
    ]

    # Rank strictly by High-Bounce qualification + quality score + freshness
    status_bonus = {"FRESH": 8.0, "TESTED": 5.0, "MITIGATED": 0.0, "WEAKENED": -18.0}

    def _rank_key(z: dict[str, Any]) -> tuple[int, float, float]:
        hb = 1 if z.get("high_bounce") else 0
        return (hb, z["score"] + status_bonus.get(z["status"], 0.0), -abs(z["midpoint"] - last_close))

    final_zones.sort(key=_rank_key, reverse=True)

    # Cross-side Non-Maximum Suppression: keep distinct, well-spaced key zones
    # Guarantee M5 always has at least 1 DEMAND (Support) and 1 SUPPLY (Resistance) zone
    demands: list[dict[str, Any]] = []
    supplies: list[dict[str, Any]] = []
    picked_all: list[dict[str, Any]] = []

    def _try_pick(z: dict[str, Any]) -> bool:
        for p in picked_all:
            gap = 8.0 if p["type"] == z["type"] else 2.0
            if (z["low"] <= p["high"] + gap) and (z["high"] >= p["low"] - gap):
                return False
        picked_all.append(z)
        if z["type"] == "DEMAND":
            demands.append(z)
        else:
            supplies.append(z)
        return True

    # 0) Sticky Zone Persistence: lock high-score zones (>=75 / A / A+) until INVALIDATED,
    #    and keep other previous zones unless a new candidate beats them by >= +6.0 score.
    if prev_zones:
        sticky_high: list[dict[str, Any]] = []
        sticky_mid: list[dict[str, Any]] = []
        for pz in prev_zones:
            ptf = pz.get("timeframe", "M5")
            if ptf not in data or data[ptf].empty:
                continue
            p_type = pz.get("type", "DEMAND")
            p_low = float(pz.get("low", 0.0))
            p_high = float(pz.get("high", 0.0))
            if p_type == "DEMAND" and p_low > last_close + 0.5:
                continue
            if p_type == "SUPPLY" and p_high < last_close - 0.5:
                continue
            p_time = int(pz.get("time", 0) or 0)
            # If legacy zone lacks origin time, only evaluate against the most recent closed bars
            df_eval = data[ptf] if p_time > 0 else data[ptf].tail(3)
            st_live = evaluate_zone_status(df_eval, p_low, p_high, p_type, p_time)
            if st_live["status"] == "INVALIDATED":
                continue
            kept = dict(pz)
            kept["status"] = st_live["status"]
            if float(kept.get("score", 0.0)) >= 70.0 or kept.get("grade") in ("A+", "A", "B"):
                kept["locked"] = True
                sticky_high.append(kept)
            else:
                sticky_mid.append(kept)

        for sz in sorted(sticky_high, key=lambda x: float(x.get("score", 0.0)), reverse=True):
            if sz["type"] == "DEMAND" and len(demands) >= 4:
                continue
            if sz["type"] == "SUPPLY" and len(supplies) >= 4:
                continue
            _try_pick(sz)

        for sz in sorted(sticky_mid, key=lambda x: float(x.get("score", 0.0)), reverse=True):
            if sz["type"] == "DEMAND" and len(demands) >= 4:
                continue
            if sz["type"] == "SUPPLY" and len(supplies) >= 4:
                continue
            # Only replace if a fresh candidate within NMS gap beats this zone by >= +6.0 points
            beaten = any(
                c["type"] == sz["type"]
                and (c["low"] <= sz["high"] + 8.0 and c["high"] >= sz["low"] - 8.0)
                and float(c.get("score", 0.0)) >= float(sz.get("score", 0.0)) + 6.0
                for c in final_zones
            )
            if not beaten:
                _try_pick(sz)

    # 1) Pick top active (non-WEAKENED) M5 DEMAND & M5 SUPPLY first so M5 always has visible Support & Resistance
    m5_zones = [z for z in final_zones if z["timeframe"] == "M5"]
    m5_active = [z for z in m5_zones if z["status"] not in ("WEAKENED", "INVALIDATED")]
    for z in [x for x in m5_active if x["type"] == "DEMAND"] + [x for x in m5_zones if x["type"] == "DEMAND"]:
        if _try_pick(z):
            break
    for z in [x for x in m5_active if x["type"] == "SUPPLY"] + [x for x in m5_zones if x["type"] == "SUPPLY"]:
        if _try_pick(z):
            break

    # 2) Fill remaining slots from high-scoring zones (>= min_score) across all TFs
    for z in final_zones:
        if z["score"] < min_score:
            continue
        if z["type"] == "DEMAND" and len(demands) >= 4:
            continue
        if z["type"] == "SUPPLY" and len(supplies) >= 4:
            continue
        _try_pick(z)
        if len(demands) >= 4 and len(supplies) >= 4:
            break

    balanced_zones = sorted(demands + supplies, key=lambda z: z["score"], reverse=True)

    h4_bias = ms_by_tf.get("H4", {}).get("bias", "RANGING")
    h1_bias = ms_by_tf.get("H1", {}).get("bias", "RANGING")
    d1_tag = f"D1:{d1_regime['bias']} | " if d1_regime.get("available") else ""
    mkt_struct = f"{d1_tag}H4:{h4_bias} | H1:{h1_bias}"
    trend_info = analyze_multi_tf_trend(data, ms_by_tf)

    # Liquidity Wall (proxy) report with overlap against the final zones
    liq_wall: dict[str, Any] = {
        "source": "TICK_VOLUME_PROXY",
        "is_proxy": True,
        "disclosure": "Liquidity Walls derived from MT5 tick-volume profile (NOT real exchange OI).",
        "by_timeframe": {},
    }
    for tf in ("H4", "H1", "M30", "M15", "M5"):
        if tf not in walls_by_tf:
            continue
        walls = overlap_with_zones(walls_by_tf[tf], balanced_zones, atr=atr_by_tf.get(tf, 1.0))
        liq_wall["by_timeframe"][tf] = {"source": "TICK_VOLUME_PROXY", "is_proxy": True, "walls": walls[:7]}

    adaptive_weights = load_adaptive_weights()
    adaptive_active = bool(adaptive_weights and adaptive_weights.get("adaptive_active"))

    raw_signals = []
    for z in balanced_zones:
        sig = z.get("signal") or {}
        if sig.get("has_signal"):
            raw_signals.append({
                "zone_id": z["id"],
                "type": z["type"],
                "timeframe": z["timeframe"],
                "low": z["low"],
                "high": z["high"],
                "score": z["score"],
                "grade": z["grade"],
                **sig,
            })
    master_signals = deduplicate_signals(raw_signals, cooldown_sec=900)

    return {
        "symbol": symbol,
        "d1_regime": d1_regime,
        "analysis_time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "market_structure": mkt_struct,
        "trend": trend_info,
        "last_close": round(last_close, 3),
        "volume_source_note": "Tick Volume Proxy (MT5 CFD real Bid/Ask volume unavailable)",
        "intermarket": intermarket,
        "liquidity_wall": liq_wall,
        "adaptive": {"active": adaptive_active},
        "zones": balanced_zones,
        "signals": master_signals,
        "_structure_by_tf": ms_by_tf,
    }


def export_for_mt5(result: dict[str, Any], copy_common: bool = True) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # 1. Clean JSON (exact Section 9 format without internal _structure_by_tf)
    public_json = {k: v for k, v in result.items() if not k.startswith("_")}
    (OUTPUT_DIR / "zones_output.json").write_text(json.dumps(public_json, indent=2), encoding="utf-8")

    # 2. CSV for MT5 Indicator (Zones + Market Structure)
    zone_rows = [
        {
            "id": z["id"], "type": z["type"], "high": z["high"], "low": z["low"],
            "midpoint": z["midpoint"], "timeframe": z["timeframe"], "score": z["score"],
            "grade": z["grade"], "status": z["status"], "confidence": z["confidence"],
            "llm_verdict": z.get("llm_verdict", ""),
            "llm_note": str(z.get("llm_note", "")).replace(";", ",").replace("\n", " "),
        }
        for z in result["zones"]
    ]
    llm_info = result.get("llm_analysis", {})
    llm_rows = [
        {
            "model": llm_info.get("model", ""),
            "status": llm_info.get("status", "OFF"),
            "bias": llm_info.get("bias", "NEUTRAL"),
            "summary": str(llm_info.get("summary", "")).replace(";", ",").replace("\n", " "),
            "reply": str(llm_info.get("reply", "")).replace(";", ",").replace("\n", " "),
        }
    ]
    struct_rows = []
    for tf, ms in result.get("_structure_by_tf", {}).items():
        for sw in ms.get("external_swings", []):
            struct_rows.append({"tf": tf, "category": "SWING", "label": sw["label"], "direction": sw["kind"], "time1": sw["time"], "time2": sw["time"], "price": sw["price"]})
        for ev in ms.get("events", []):
            struct_rows.append({"tf": tf, "category": ev["type"], "label": f"{ev['type']}({tf})", "direction": ev["direction"], "time1": ev["swing_time"], "time2": ev["break_time"], "price": ev["level"]})
        for sp in ms.get("sweeps", []):
            struct_rows.append({"tf": tf, "category": "SWEEP", "label": f"SWEEP({tf})", "direction": sp["direction"], "time1": sp["swing_time"], "time2": sp["time"], "price": sp["level"]})

    targets = [OUTPUT_DIR]
    if copy_common:
        COMMON_FILES.mkdir(parents=True, exist_ok=True)
        targets.append(COMMON_FILES)

    for folder in targets:
        with (folder / "mza_zones.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(
                f,
                fieldnames=["id", "type", "high", "low", "midpoint", "timeframe", "score", "grade", "status", "confidence", "llm_verdict", "llm_note"],
                delimiter=";",
            )
            w.writeheader()
            w.writerows(zone_rows)
        with (folder / "mza_structure.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["tf", "category", "label", "direction", "time1", "time2", "price"], delimiter=";")
            w.writeheader()
            w.writerows(struct_rows)
        with (folder / "mza_llm.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["model", "status", "bias", "summary", "reply"], delimiter=";")
            w.writeheader()
            w.writerows(llm_rows)


def _start_console_reader(cmd_q: queue.Queue[str]) -> None:
    def _reader() -> None:
        while True:
            try:
                line = sys.stdin.readline()
                if not line:
                    break
                txt = line.strip()
                if txt:
                    cmd_q.put(txt)
            except Exception:
                break

    t = threading.Thread(target=_reader, daemon=True)
    t.start()


def _pop_pending_command(cmd_q: queue.Queue[str]) -> str:
    cmd_file = COMMON_FILES / "mza_command.txt"
    if cmd_file.exists():
        try:
            txt = cmd_file.read_text(encoding="utf-8", errors="ignore").strip()
            cmd_file.unlink(missing_ok=True)
            if txt:
                return txt
        except Exception:
            pass
    try:
        return cmd_q.get_nowait()
    except queue.Empty:
        return ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=int, default=30)
    ap.add_argument("--min-score", type=float, default=MIN_RECOMMENDED_SCORE)
    ap.add_argument("--llm-model", default="xauusd-zone-llm", help="Ollama LLM model (empty to disable)")
    args = ap.parse_args()

    cmd_q: queue.Queue[str] = queue.Queue()
    if not args.once:
        _start_console_reader(cmd_q)
        log.info("Command box ready (MT5 chart or console): type 'refresh', 'model <name>', 'minscore <n>', or any Zone-Only question.")

    last_reply = ""
    while True:
        data, reports = fetch_mt5_multi_tf(SYMBOL)
        dxy_data = _fetch_dxy_safe()
        res = analyze_snapshot(data, reports, SYMBOL, min_score=args.min_score, dxy_data=dxy_data)
        if args.llm_model:
            llm_out = evaluate_zones_with_llm(
                res["zones"], res["market_structure"], res["last_close"],
                model=args.llm_model, trend_info=res.get("trend"),
            )
            res["llm_analysis"] = {
                "model": llm_out["llm_model"],
                "status": llm_out["llm_status"],
                "bias": llm_out.get("llm_bias", "NEUTRAL"),
                "summary": llm_out.get("llm_summary", ""),
                "reply": last_reply,
            }
            reviews = llm_out.get("zone_reviews", {})
            for z in res["zones"]:
                rev = reviews.get(z["id"], {})
                if rev:
                    z["llm_verdict"] = rev.get("verdict", "")
                    z["llm_note"] = rev.get("note", "")

        export_for_mt5(res, copy_common=True)
        n_dem = sum(1 for z in res["zones"] if z["type"] == "DEMAND")
        n_sup = sum(1 for z in res["zones"] if z["type"] == "SUPPLY")
        log.info("Analyzed %s: %d zones (DEMAND=%d, SUPPLY=%d, score >= %.0f), structure=%s", SYMBOL, len(res["zones"]), n_dem, n_sup, args.min_score, res["market_structure"])
        if args.once:
            print(json.dumps({k: v for k, v in res.items() if not k.startswith("_")}, ensure_ascii=False, indent=2))
            break

        # Poll every 1s for commands from MT5 chart or console
        for _ in range(max(1, args.interval)):
            cmd = _pop_pending_command(cmd_q)
            if cmd:
                low = cmd.lower()
                log.info("Command received: %s", cmd)
                if low in ("refresh", "scan", "reload"):
                    last_reply = "รีเฟรชโซนเรียบร้อย"
                    break
                elif low.startswith("model "):
                    new_model = cmd.split(None, 1)[1].strip()
                    args.llm_model = new_model
                    last_reply = f"เปลี่ยนโมเดลเป็น {new_model}"
                    break
                elif low.startswith("minscore "):
                    try:
                        args.min_score = float(cmd.split(None, 1)[1].strip())
                        last_reply = f"ตั้งค่า minscore = {args.min_score:.0f}"
                        break
                    except ValueError:
                        last_reply = "รูปแบบคำสั่งไม่ถูกต้อง (ตัวอย่าง: minscore 65)"
                else:
                    ans = answer_zone_command(
                        cmd, res["zones"], res["market_structure"], res["last_close"],
                        model=args.llm_model, trend_info=res.get("trend"),
                    )
                    last_reply = f"[{cmd}] {ans}"
                    res.setdefault("llm_analysis", {})["reply"] = last_reply
                    export_for_mt5(res, copy_common=True)
                    log.info("AI Reply: %s", last_reply)
            time.sleep(1)


if __name__ == "__main__":
    main()
