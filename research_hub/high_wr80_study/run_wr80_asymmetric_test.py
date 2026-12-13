import os
import shutil
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from high_wr_engine import (
    DATA_DIR, OUT_DIR, NO_NEW_ENTRY_AFTER_UTC_MIN, FORCE_CLOSE_UTC_MIN,
    compute_atr, compute_ema, compute_rsi, clean_spread, get_session, compute_metrics
)

ARTIFACT_DIR = r"C:\Users\ahhaz\.gemini\antigravity\brain\acb9323f-1db5-48dc-964f-ce177bf7900f"
ALIAS_SKIP = {"USTEC_x100m", "US30_x10m", "US500_x100m", "BTCUSDTm", "XAUUSD247m"}


def sim_asym_trade(entry_idx, direction, risk_mult_atr, tp1_r, a_j, t, o, h, l, c, sp_price):
    n = len(t)
    if entry_idx >= n - 1:
        return None
    entry_ts = int(t[entry_idx])
    entry_day = entry_ts // 86400
    entry_min = int((entry_ts % 86400) // 60)
    if entry_min >= NO_NEW_ENTRY_AFTER_UTC_MIN:
        return None

    entry_sp = float(sp_price[entry_idx])
    slip = max(0.25 * entry_sp, 0.02 * a_j)
    risk = risk_mult_atr * a_j

    if direction == 1:
        entry_fill = float(o[entry_idx]) + entry_sp + slip
        sl_price = entry_fill - risk
        tp1_price = entry_fill + tp1_r * risk
        tp2_price = entry_fill + 1.50 * risk
    else:
        entry_fill = float(o[entry_idx]) - slip
        sl_price = entry_fill + risk
        tp1_price = entry_fill - tp1_r * risk
        tp2_price = entry_fill - 1.50 * risk

    tp1_hit = False
    locked_r = 0.0
    rem_w = 1.0
    exit_idx = entry_idx
    total_r = 0.0

    for m in range(entry_idx, n):
        ts_m = int(t[m])
        day_m = ts_m // 86400
        min_m = int((ts_m % 86400) // 60)
        sp_m = float(sp_price[m])

        if day_m != entry_day or min_m >= 21 * 60:
            prev_m = max(entry_idx, m - 1)
            exit_idx = prev_m
            sp_prev = float(sp_price[prev_m])
            ex_p = (float(c[prev_m]) - slip) if direction == 1 else (float(c[prev_m]) + sp_prev + slip)
            rem_r = ((ex_p - entry_fill) if direction == 1 else (entry_fill - ex_p)) / risk
            total_r = locked_r + rem_w * rem_r
            break

        if not tp1_hit:
            hit_sl = (l[m] <= sl_price) if direction == 1 else ((h[m] + sp_m) >= sl_price)
            hit_tp1 = (h[m] >= tp1_price) if direction == 1 else ((l[m] + sp_m) <= tp1_price)
            if hit_sl:
                ex_p = (sl_price - slip) if direction == 1 else (sl_price + slip)
                total_r = ((ex_p - entry_fill) if direction == 1 else (entry_fill - ex_p)) / risk
                exit_idx = m
                break
            elif hit_tp1:
                tp1_hit = True
                locked_r = 0.80 * tp1_r
                rem_w = 0.20
                sl_price = entry_fill  # Breakeven
        else:
            hit_be = (l[m] <= sl_price) if direction == 1 else ((h[m] + sp_m) >= sl_price)
            hit_tp2 = (h[m] >= tp2_price) if direction == 1 else ((l[m] + sp_m) <= tp2_price)
            if hit_be:
                ex_p = (sl_price - slip) if direction == 1 else (sl_price + slip)
                rem_r = ((ex_p - entry_fill) if direction == 1 else (entry_fill - ex_p)) / risk
                total_r = locked_r + rem_w * rem_r
                exit_idx = m
                break
            elif hit_tp2:
                total_r = locked_r + rem_w * 1.50
                exit_idx = m
                break

        if min_m >= FORCE_CLOSE_UTC_MIN or m == n - 1:
            exit_idx = m
            ex_p = (float(c[m]) - slip) if direction == 1 else (float(c[m]) + sp_m + slip)
            rem_r = ((ex_p - entry_fill) if direction == 1 else (entry_fill - ex_p)) / risk
            total_r = locked_r + rem_w * rem_r
            break

    return {
        "entry_time": entry_ts,
        "exit_time": int(t[exit_idx]),
        "exit_utc_min": int((int(t[exit_idx]) % 86400) // 60),
        "session": get_session(int((entry_ts // 3600) % 24)),
        "r_mult": float(total_r),
        "exit_idx": exit_idx,
    }


def run_symbol_asym(sym, df_ltf, df_h1, pt, ltf_name):
    t = df_ltf["time"].to_numpy(dtype=np.int64)
    o = df_ltf["open"].to_numpy(dtype=np.float64)
    h = df_ltf["high"].to_numpy(dtype=np.float64)
    l = df_ltf["low"].to_numpy(dtype=np.float64)
    c = df_ltf["close"].to_numpy(dtype=np.float64)
    sp = clean_spread(df_ltf, pt)
    n = len(df_ltf)
    split_time = int(t[int(n * 0.65)])

    atr = compute_atr(h, l, c, 14)
    rsi7 = compute_rsi(c, 7)
    days = t // 86400
    mins = (t % 86400) // 60

    h1_trend = np.zeros(n, dtype=np.int8)
    if df_h1 is not None and len(df_h1) > 60:
        h1_c = df_h1["close"].to_numpy(dtype=np.float64)
        h1_t_close = df_h1["time"].to_numpy(dtype=np.int64) + 3600
        h1_e20 = compute_ema(h1_c, 20)
        h1_e50 = compute_ema(h1_c, 50)
        idx_map = np.searchsorted(h1_t_close, t, side="right") - 1
        valid = idx_map >= 50
        v_idx = idx_map[valid]
        tr_arr = np.zeros(len(v_idx), dtype=np.int8)
        tr_arr[(h1_e20[v_idx] > h1_e50[v_idx]) & (h1_c[v_idx] > h1_e20[v_idx])] = 1
        tr_arr[(h1_e20[v_idx] < h1_e50[v_idx]) & (h1_c[v_idx] < h1_e20[v_idx])] = -1
        h1_trend[valid] = tr_arr

    pdh = np.full(n, np.nan)
    pdl = np.full(n, np.nan)
    cur_d, dh, dl, prev_dh, prev_dl = -1, -np.inf, np.inf, np.nan, np.nan
    for j in range(n):
        d_j = int(days[j])
        if d_j != cur_d:
            if cur_d != -1 and np.isfinite(dh):
                prev_dh, prev_dl = dh, dl
            cur_d, dh, dl = d_j, h[j], l[j]
        else:
            if h[j] > dh: dh = h[j]
            if l[j] < dl: dl = l[j]
        pdh[j], pdl[j] = prev_dh, prev_dl

    configs = [
        ("S3_BAL80_TP025R_BE", "S3", 2.8, 0.25),
        ("S3_BAL80_TP030R_BE", "S3", 2.6, 0.30),
        ("S4_H1DIP_TP025R_BE", "S4", 2.8, 0.25),
        ("S4_H1DIP_TP030R_BE", "S4", 2.6, 0.30),
        ("S2_SPRING_TP025R_BE", "S2", 2.8, 0.25),
    ]
    out = {}
    for cname, stype, sl_mult, tp1_r in configs:
        flat_until = 25
        tlist = []
        for j in range(25, n - 1):
            if j < flat_until:
                continue
            a_j = atr[j]
            if np.isnan(a_j) or a_j <= 0 or mins[j] >= NO_NEW_ENTRY_AFTER_UTC_MIN:
                continue
            d = 0
            if stype == "S3" and not np.isnan(pdh[j]):
                pd_rng = pdh[j] - pdl[j]
                if pd_rng >= 3.0 * a_j:
                    val, vah, mid = pdl[j] + 0.20 * pd_rng, pdl[j] + 0.80 * pd_rng, 0.5 * (pdh[j] + pdl[j])
                    if np.min(c[j - 6: j - 1]) < val and c[j - 1] > val and c[j] > val and c[j] < mid - 0.5 * a_j and c[j] > o[j]:
                        d = 1
                    elif np.max(c[j - 6: j - 1]) > vah and c[j - 1] < vah and c[j] < vah and c[j] > mid + 0.5 * a_j and c[j] < o[j]:
                        d = -1
            elif stype == "S4" and h1_trend[j] != 0 and not np.isnan(rsi7[j - 1]):
                if h1_trend[j] == 1 and min(rsi7[j - 1], rsi7[j]) <= 32.0 and c[j] > o[j] and c[j] > c[j - 1]:
                    d = 1
                elif h1_trend[j] == -1 and max(rsi7[j - 1], rsi7[j]) >= 68.0 and c[j] < o[j] and c[j] < c[j - 1]:
                    d = -1
            elif stype == "S2":
                rng_j = max(h[j] - l[j], 1e-12)
                lw = (min(o[j], c[j]) - l[j]) / rng_j
                uw = (h[j] - max(o[j], c[j])) / rng_j
                pl16, ph16 = np.min(l[j - 16: j]), np.max(h[j - 16: j])
                if l[j] < pl16 - 0.10 * a_j and c[j] > pl16 and c[j] > o[j] and lw >= 0.30:
                    d = 1
                elif h[j] > ph16 + 0.10 * a_j and c[j] < ph16 and c[j] < o[j] and uw >= 0.30:
                    d = -1

            if d != 0:
                res = sim_asym_trade(j + 1, d, sl_mult, tp1_r, a_j, t, o, h, l, c, sp)
                if res is not None:
                    res["symbol"], res["strategy"], res["ltf"] = sym, cname, ltf_name
                    res["split"] = "OOS" if res["entry_time"] >= split_time else "IS"
                    flat_until = res.pop("exit_idx") + 1
                    tlist.append(res)
        out[cname] = pd.DataFrame(tlist)
    return out


def main():
    univ = pd.read_csv(os.path.join(OUT_DIR, "universe_spread_atr.csv"))
    kept = univ[(univ["kept_for_backtest"] == True) & (~univ["symbol"].isin(ALIAS_SKIP))].copy()

    rows = []
    passing_dfs = []
    total_tr = 0

    for _, r in kept.iterrows():
        sym, cat, pt = r["symbol"], r["category"], float(r["point"])
        h1_p = os.path.join(DATA_DIR, f"{sym}_H1.pkl")
        df_h1 = pd.read_pickle(h1_p) if os.path.exists(h1_p) else None

        for ltf in ["M5", "M15"]:
            p = os.path.join(DATA_DIR, f"{sym}_{ltf}.pkl")
            if not os.path.exists(p):
                continue
            df_ltf = pd.read_pickle(p)
            res = run_symbol_asym(sym, df_ltf, df_h1, pt, ltf)
            sp_pct = float(r["spread_atr_m5_pct"] if ltf == "M5" else r["spread_atr_m15_pct"])

            for cname, tr in res.items():
                if len(tr) > 0:
                    assert ((tr["entry_time"] // 86400) == (tr["exit_time"] // 86400)).all()
                    assert (tr["exit_utc_min"] < 21 * 60).all()
                    total_tr += len(tr)
                m_is = compute_metrics(tr[tr["split"] == "IS"] if len(tr) else tr)
                m_oos = compute_metrics(tr[tr["split"] == "OOS"] if len(tr) else tr)

                strict = (
                    m_oos["trades"] >= 30
                    and pd.notna(m_oos["win_rate"]) and m_oos["win_rate"] >= 80.0
                    and pd.notna(m_oos["expectancy_r"]) and m_oos["expectancy_r"] > 0.0
                    and pd.notna(m_is["expectancy_r"]) and m_is["expectancy_r"] > 0.0
                )
                oos_only = (
                    m_oos["trades"] >= 30
                    and pd.notna(m_oos["win_rate"]) and m_oos["win_rate"] >= 80.0
                    and pd.notna(m_oos["expectancy_r"]) and m_oos["expectancy_r"] > 0.0
                )
                rows.append({
                    "ltf": ltf, "symbol": sym, "category": cat, "strategy": cname,
                    "spread_atr_pct": sp_pct,
                    "IS_N": m_is["trades"], "IS_WR": m_is["win_rate"], "IS_AvgR": m_is["expectancy_r"],
                    "IS_PF": m_is["profit_factor"], "IS_MaxDD": m_is["max_dd_r"],
                    "OOS_N": m_oos["trades"], "OOS_WR": m_oos["win_rate"], "OOS_AvgR": m_oos["expectancy_r"],
                    "OOS_PF": m_oos["profit_factor"], "OOS_MaxDD": m_oos["max_dd_r"],
                    "strict_pass": strict, "oos_only_pass": oos_only,
                })
                if strict:
                    passing_dfs.append(tr)

    df_res = pd.DataFrame(rows)
    df_res.to_csv(os.path.join(OUT_DIR, "wr80_asym_scan_400combos.csv"), index=False)
    df_strict = df_res[df_res["strict_pass"]].sort_values(["OOS_AvgR", "OOS_WR"], ascending=[False, False])
    df_strict.to_csv(os.path.join(OUT_DIR, "wr80_asym_strict_winners.csv"), index=False)

    print(f"[AUDIT] Total Trades: {total_tr:,} | 0 Overnight | 0 Past 21:00 UTC")
    print(f"Passed OOS (N>=30, WR>=80%, AvgR>0): {int(df_res['oos_only_pass'].sum())}")
    print(f"Passed STRICT (IS>0 AND OOS N>=30, WR>=80%, AvgR>0): {len(df_strict)}")
    cols = ["ltf", "symbol", "category", "strategy", "spread_atr_pct", "IS_N", "IS_WR", "IS_AvgR", "IS_PF", "OOS_N", "OOS_WR", "OOS_AvgR", "OOS_PF", "OOS_MaxDD"]
    if len(df_strict) > 0:
        print("\n=== STRICT WINNERS (IS AvgR > 0 AND OOS N >= 30, OOS WR >= 80%, OOS AvgR > 0) ===")
        print(df_strict[cols].to_string(index=False))

        # Plot Top 6 Strict Winners Equity Curves + Updated Scatter
        df_sub30 = df_res[df_res["OOS_N"] >= 30]
        fig, ax = plt.subplots(figsize=(10.5, 5.2))
        oth = df_sub30[~df_sub30["strict_pass"]]
        st = df_sub30[df_sub30["strict_pass"]]
        ax.scatter(oth["OOS_WR"], oth["OOS_AvgR"], alpha=0.35, s=26, color="#64748b", label=f"Other Combos (N={len(oth)})")
        ax.scatter(st["OOS_WR"], st["OOS_AvgR"], alpha=0.95, s=72, color="#16a34a", edgecolor="black", linewidth=0.8, zorder=5, label=f"STRICT WINNERS: IS>0 & OOS WR>=80%, AvgR>0 (N={len(st)})")
        for _, rw in st.head(10).iterrows():
            ax.annotate(f"{rw['symbol']} ({rw['ltf']} {rw['strategy'][:6]})", (rw["OOS_WR"], rw["OOS_AvgR"]),
                        textcoords="offset points", xytext=(5, 4), fontsize=7.5, fontweight="bold")
        ax.axvline(80.0, color="#2563eb", linestyle="--", linewidth=1.3, label="80% OOS Win Rate Target")
        ax.axhline(0.0, color="#dc2626", linestyle="--", linewidth=1.2, label="0.0R Breakeven")
        ax.set_xlabel("Out-of-Sample Win Rate (%)")
        ax.set_ylabel("Out-of-Sample Expectancy (Avg R)")
        ax.set_title("Asymmetric Partial TP1 (0.25R/0.30R + BE Runner): OOS Win Rate vs Expectancy (OOS N >= 30)")
        ax.legend(loc="lower left", fontsize=8.5)
        plt.tight_layout()
        p1 = os.path.join(ARTIFACT_DIR, "wr80_chart1_scatter.png")
        plt.savefig(p1)
        shutil.copy2(p1, os.path.join(OUT_DIR, "wr80_chart1_scatter.png"))
        plt.close()

        df_tr_pass = pd.concat(passing_dfs, ignore_index=True)
        fig, ax = plt.subplots(figsize=(10.5, 5.0))
        palette = ["#16a34a", "#2563eb", "#d97706", "#9333ea", "#0891b2", "#e11d48"]
        for i_w, (_, rw) in enumerate(df_strict.head(6).iterrows()):
            tr_w = df_tr_pass[(df_tr_pass["symbol"] == rw["symbol"]) & (df_tr_pass["ltf"] == rw["ltf"]) & (df_tr_pass["strategy"] == rw["strategy"])].sort_values("entry_time").reset_index(drop=True)
            eq = np.cumsum(tr_w["r_mult"].to_numpy())
            oos_idx = int(np.argmax(tr_w["split"].to_numpy() == "OOS"))
            lbl = f"{rw['symbol']} {rw['ltf']} | {rw['strategy']} (OOS WR {rw['OOS_WR']:.1f}%, {rw['OOS_AvgR']:+.3f}R, PF {rw['OOS_PF']:.2f})"
            ax.plot(range(1, len(eq) + 1), eq, linewidth=2.0, color=palette[i_w % len(palette)], label=lbl)
            ax.scatter([oos_idx + 1], [eq[oos_idx]], color=palette[i_w % len(palette)], s=48, edgecolor="black", zorder=5)
        ax.axhline(0, color="black", linestyle=":", linewidth=0.9)
        ax.set_title("Top Strict Winners (IS > 0 & OOS WR >= 80%, AvgR > 0, N >= 30) — Dots = OOS Start")
        ax.set_xlabel("Chronological Trade #")
        ax.set_ylabel("Cumulative R")
        ax.legend(fontsize=7.8, loc="upper left")
        plt.tight_layout()
        p2 = os.path.join(ARTIFACT_DIR, "wr80_chart2_top_equity.png")
        plt.savefig(p2)
        shutil.copy2(p2, os.path.join(OUT_DIR, "wr80_chart2_top_equity.png"))
        plt.close()


if __name__ == "__main__":
    main()
