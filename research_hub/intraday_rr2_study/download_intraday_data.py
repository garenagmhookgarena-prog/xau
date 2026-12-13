import os
import time
from datetime import datetime, timezone, timedelta
import pandas as pd
import MetaTrader5 as mt5

SYMBOLS = [
    "XAUUSDm", "USOILm",
    "USTECm", "US30m", "US500m",
    "BTCUSDm",
    "EURUSDm", "GBPUSDm", "USDJPYm", "GBPJPYm"
]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)


def fetch_last_n(symbol: str, timeframe, n_bars: int = 9999):
    for count in [n_bars, 9990, 5000]:
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
        if rates is not None and len(rates) > 0:
            df = pd.DataFrame(rates)
            return df.drop_duplicates(subset=["time"], keep="last").sort_values("time").reset_index(drop=True)
    return pd.DataFrame()


def fetch_range_chunked(symbol: str, timeframe, start_dt: datetime, end_dt: datetime, chunk_days: int = 180):
    chunks = []
    cur = start_dt
    while cur < end_dt:
        nxt = min(cur + timedelta(days=chunk_days), end_dt)
        rates = None
        for _ in range(3):
            rates = mt5.copy_rates_range(symbol, timeframe, cur, nxt)
            if rates is not None and len(rates) > 0:
                break
            time.sleep(0.2)
        if rates is not None and len(rates) > 0:
            chunks.append(pd.DataFrame(rates))
        cur = nxt
    if not chunks:
        return pd.DataFrame()
    df = pd.concat(chunks, ignore_index=True)
    return df.drop_duplicates(subset=["time"], keep="last").sort_values("time").reset_index(drop=True)


def main():
    if not mt5.initialize():
        raise RuntimeError(f"MT5 init failed: {mt5.last_error()}")

    end_dt = datetime.now(timezone.utc)
    start_2y = end_dt - timedelta(days=730)

    meta = []
    for sym in SYMBOLS:
        mt5.symbol_select(sym, True)
        info = mt5.symbol_info(sym)
        if info is None:
            print(f"[WARN] {sym} not found")
            continue

        df_m5 = fetch_last_n(sym, mt5.TIMEFRAME_M5, 9999)
        df_m15 = fetch_last_n(sym, mt5.TIMEFRAME_M15, 9999)
        df_h1 = fetch_last_n(sym, mt5.TIMEFRAME_H1, 9999)
        df_h4 = fetch_range_chunked(sym, mt5.TIMEFRAME_H4, start_2y, end_dt, 180)
        df_d1 = fetch_range_chunked(sym, mt5.TIMEFRAME_D1, start_2y, end_dt, 365)

        for tf_name, df in [("M5", df_m5), ("M15", df_m15), ("H1", df_h1), ("H4", df_h4), ("D1", df_d1)]:
            if len(df) > 0:
                df.to_pickle(os.path.join(DATA_DIR, f"{sym}_{tf_name}.pkl"))

        t0_m5 = datetime.fromtimestamp(df_m5["time"].iloc[0], tz=timezone.utc).strftime("%Y-%m-%d") if len(df_m5) else "N/A"
        t1_m5 = datetime.fromtimestamp(df_m5["time"].iloc[-1], tz=timezone.utc).strftime("%Y-%m-%d") if len(df_m5) else "N/A"
        t0_m15 = datetime.fromtimestamp(df_m15["time"].iloc[0], tz=timezone.utc).strftime("%Y-%m-%d") if len(df_m15) else "N/A"
        t1_m15 = datetime.fromtimestamp(df_m15["time"].iloc[-1], tz=timezone.utc).strftime("%Y-%m-%d") if len(df_m15) else "N/A"
        pos_sp = df_m5["spread"][df_m5["spread"] > 0]
        med_sp = float(pos_sp.median()) if len(pos_sp) else float(info.spread)

        meta.append({
            "symbol": sym,
            "point": info.point,
            "digits": info.digits,
            "m5_bars": len(df_m5), "m5_start": t0_m5, "m5_end": t1_m5,
            "m15_bars": len(df_m15), "m15_start": t0_m15, "m15_end": t1_m15,
            "h1_bars": len(df_h1), "h4_bars": len(df_h4), "d1_bars": len(df_d1),
            "med_spread_pts": med_sp,
        })
        print(f"{sym:8s} | M5={len(df_m5)} ({t0_m5}->{t1_m5}) | M15={len(df_m15)} ({t0_m15}->{t1_m15}) | H1={len(df_h1)} | H4={len(df_h4)} | med_sp={med_sp:.0f} pts", flush=True)

    pd.DataFrame(meta).to_csv(os.path.join(DATA_DIR, "symbols_meta.csv"), index=False)
    mt5.shutdown()
    print("DOWNLOAD COMPLETE.")


if __name__ == "__main__":
    main()
