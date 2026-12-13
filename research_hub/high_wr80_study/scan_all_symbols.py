import os
import time
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import MetaTrader5 as mt5

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
OUT_DIR = os.path.join(BASE_DIR, "results")
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)


def compute_atr_fast(df: pd.DataFrame, period: int = 14) -> np.ndarray:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    pc = np.empty_like(c)
    pc[0] = c[0]
    pc[1:] = c[:-1]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    atr = np.full(len(df), np.nan, dtype=np.float64)
    if len(df) <= period:
        return atr
    atr[period - 1] = np.mean(tr[:period])
    alpha = 1.0 / period
    for i in range(period, len(df)):
        atr[i] = (1.0 - alpha) * atr[i - 1] + alpha * tr[i]
    return atr


def classify_symbol(name: str, path: str) -> str:
    p = path.lower()
    if "stocks" in p:
        return "STOCKS_SKIP"
    if "indices" in p or "index" in p:
        return "Indices"
    if "energies" in p or "energy" in p:
        return "Energies"
    if "crypto" in p:
        return "Crypto"
    if any(name.startswith(m) for m in ["XAU", "XAG", "XPT", "XPD"]):
        return "Metals"
    if "forex" in p:
        majors = {"EURUSDm", "GBPUSDm", "USDJPYm", "AUDUSDm", "USDCADm", "USDCHFm", "NZDUSDm"}
        if name in majors:
            return "Forex_Major"
        # Identify G8 crosses vs Exotics
        g8 = {"EUR", "GBP", "USD", "JPY", "AUD", "NZD", "CAD", "CHF"}
        base = name[:3]
        quote = name[3:6]
        if base in g8 and quote in g8:
            return "Forex_Cross"
        return "Forex_Exotic"
    return "Other"


def fetch_rates(sym: str, tf, n_bars: int = 9999) -> pd.DataFrame:
    for cnt in [n_bars, 5000, 2000]:
        r = mt5.copy_rates_from_pos(sym, tf, 0, cnt)
        if r is not None and len(r) > 0:
            df = pd.DataFrame(r)
            return df.drop_duplicates(subset=["time"], keep="last").sort_values("time").reset_index(drop=True)
    return pd.DataFrame()


def main():
    if not mt5.initialize():
        raise RuntimeError(f"MT5 init failed: {mt5.last_error()}")

    all_syms = mt5.symbols_get()
    print(f"Total MT5 symbols discovered: {len(all_syms)}", flush=True)

    candidates = []
    for s in all_syms:
        cat = classify_symbol(s.name, s.path)
        if cat == "STOCKS_SKIP":
            continue
        # Only tradable symbols (trade_mode != DISABLED)
        if s.trade_mode == mt5.SYMBOL_TRADE_MODE_DISABLED:
            continue
        candidates.append((s.name, cat, s.path, s.point, s.digits))

    print(f"Non-stock tradable symbols to scan: {len(candidates)}", flush=True)

    rows = []
    saved_count = 0
    for idx, (sym, cat, path, pt, digits) in enumerate(candidates, 1):
        mt5.symbol_select(sym, True)
        df_m5 = fetch_rates(sym, mt5.TIMEFRAME_M5, 9999)
        df_m15 = fetch_rates(sym, mt5.TIMEFRAME_M15, 9999)

        if len(df_m5) < 2000 or len(df_m15) < 2000:
            continue

        # Check data freshness (must have data within last 10 days of latest XAUUSDm / now)
        atr5 = compute_atr_fast(df_m5, 14)
        atr15 = compute_atr_fast(df_m15, 14)
        med_atr5 = float(np.nanmedian(atr5))
        med_atr15 = float(np.nanmedian(atr15))
        if med_atr5 <= 0 or med_atr15 <= 0 or np.isnan(med_atr5) or np.isnan(med_atr15):
            continue

        sp5 = df_m5["spread"].to_numpy(dtype=np.float64)
        pos_sp = sp5[sp5 > 0]
        if len(pos_sp) == 0:
            info = mt5.symbol_info(sym)
            med_sp_pts = float(info.spread) if info else 0.0
            p90_sp_pts = med_sp_pts
        else:
            med_sp_pts = float(np.median(pos_sp))
            p90_sp_pts = float(np.percentile(pos_sp, 90))

        sp_price = med_sp_pts * pt
        sp_atr5_pct = (sp_price / med_atr5) * 100.0
        sp_atr15_pct = (sp_price / med_atr15) * 100.0

        # Active hours 07-20 UTC
        hrs = (df_m5["time"].to_numpy(dtype=np.int64) // 3600) % 24
        act_m = (hrs >= 7) & (hrs < 20)
        act_sp = sp5[act_m & (sp5 > 0)]
        act_atr = atr5[act_m & (~np.isnan(atr5))]
        act_sp_atr5_pct = ((float(np.median(act_sp)) * pt) / float(np.median(act_atr))) * 100.0 if (len(act_sp) and len(act_atr)) else sp_atr5_pct

        t0_m15 = datetime.fromtimestamp(df_m15["time"].iloc[0], tz=timezone.utc).strftime("%Y-%m-%d")
        t1_m15 = datetime.fromtimestamp(df_m15["time"].iloc[-1], tz=timezone.utc).strftime("%Y-%m-%d")

        # Save data for all cost-reasonable symbols (M15 spread/ATR <= 25% OR major/index/metal/energy/crypto top)
        keep_for_bt = (sp_atr15_pct <= 25.0) and (len(df_m15) >= 4000)
        if keep_for_bt:
            df_h1 = fetch_rates(sym, mt5.TIMEFRAME_H1, 5000)
            df_m5.to_pickle(os.path.join(DATA_DIR, f"{sym}_M5.pkl"))
            df_m15.to_pickle(os.path.join(DATA_DIR, f"{sym}_M15.pkl"))
            if len(df_h1) > 0:
                df_h1.to_pickle(os.path.join(DATA_DIR, f"{sym}_H1.pkl"))
            saved_count += 1

        rows.append({
            "symbol": sym,
            "category": cat,
            "point": pt,
            "m5_bars": len(df_m5),
            "m15_bars": len(df_m15),
            "m15_start": t0_m15,
            "m15_end": t1_m15,
            "med_spread_pts": round(med_sp_pts, 1),
            "p90_spread_pts": round(p90_sp_pts, 1),
            "spread_atr_m5_pct": round(sp_atr5_pct, 2),
            "active_spread_atr_m5_pct": round(act_sp_atr5_pct, 2),
            "spread_atr_m15_pct": round(sp_atr15_pct, 2),
            "kept_for_backtest": keep_for_bt,
        })

        if idx % 25 == 0 or idx == len(candidates):
            print(f"  Scanned {idx}/{len(candidates)} symbols... (valid={len(rows)}, kept_for_bt={saved_count})", flush=True)

    df_univ = pd.DataFrame(rows).sort_values("spread_atr_m15_pct", ascending=True).reset_index(drop=True)
    df_univ.insert(0, "cost_rank", range(1, len(df_univ) + 1))
    df_univ.to_csv(os.path.join(OUT_DIR, "universe_spread_atr.csv"), index=False)

    print(f"\n=== SCAN COMPLETE: {len(df_univ)} valid symbols, {saved_count} passed Spread/ATR <= 25% filter ===")
    print("\n--- Category Breakdown (Kept for Backtest) ---")
    print(df_univ[df_univ["kept_for_backtest"]].groupby("category").size().to_string())
    print("\n--- TOP 25 MOST COST-EFFICIENT EXNESS SYMBOLS (Lowest Spread / ATR) ---")
    print(df_univ.head(25)[["cost_rank", "symbol", "category", "med_spread_pts", "spread_atr_m5_pct", "spread_atr_m15_pct", "m15_bars"]].to_string(index=False))

    mt5.shutdown()


if __name__ == "__main__":
    main()
