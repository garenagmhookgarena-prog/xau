import os
import shutil
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from intraday_engine import (
    DATA_DIR, OUT_DIR, SYMBOLS,
    compute_atr, run_strategy_a, run_strategy_b, run_strategy_c, compute_metrics
)

ARTIFACT_DIR = r"C:\Users\ahhaz\.gemini\antigravity\brain\acb9323f-1db5-48dc-964f-ce177bf7900f"
os.makedirs(ARTIFACT_DIR, exist_ok=True)

plt.rcParams["figure.dpi"] = 140
plt.rcParams["axes.grid"] = True
plt.rcParams["grid.alpha"] = 0.25


def analyze_spread_vs_atr(meta: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for sym in SYMBOLS:
        pt = float(meta.loc[sym, "point"])
        df_m5 = pd.read_pickle(os.path.join(DATA_DIR, f"{sym}_M5.pkl"))
        df_m15 = pd.read_pickle(os.path.join(DATA_DIR, f"{sym}_M15.pkl"))

        atr5 = compute_atr(df_m5, 14)
        atr15 = compute_atr(df_m15, 14)

        sp5 = df_m5["spread"].to_numpy(dtype=np.float64)
        pos5 = sp5[sp5 > 0]
        med_sp_pts = float(np.median(pos5)) if len(pos5) else 0.0
        p90_sp_pts = float(np.percentile(pos5, 90)) if len(pos5) else 0.0
        sp_price = med_sp_pts * pt

        med_atr5 = float(np.nanmedian(atr5))
        med_atr15 = float(np.nanmedian(atr15))

        hrs = (df_m5["time"].to_numpy(dtype=np.int64) // 3600) % 24
        act_mask = (hrs >= 7) & (hrs < 20)
        act_sp = float(np.median(sp5[act_mask & (sp5 > 0)])) * pt
        act_atr5 = float(np.nanmedian(atr5[act_mask]))

        rows.append({
            "symbol": sym,
            "point": pt,
            "med_spread_pts": round(med_sp_pts, 1),
            "p90_spread_pts": round(p90_sp_pts, 1),
            "spread_atr_m5_pct": round((sp_price / med_atr5) * 100.0, 2),
            "active_spread_atr_m5_pct": round((act_sp / act_atr5) * 100.0, 2),
            "spread_atr_m15_pct": round((sp_price / med_atr15) * 100.0, 2),
        })

    df = pd.DataFrame(rows).sort_values("spread_atr_m5_pct", ascending=True).reset_index(drop=True)
    df.insert(0, "rank", range(1, len(df) + 1))
    return df


def main():
    meta = pd.read_csv(os.path.join(DATA_DIR, "symbols_meta.csv")).set_index("symbol")

    # 1. Spread vs ATR ranking
    df_spread = analyze_spread_vs_atr(meta)
    df_spread.to_csv(os.path.join(OUT_DIR, "spread_vs_atr_10assets.csv"), index=False)
    print("=== 1. SPREAD VS ATR COST EFFICIENCY RANKING (10 EXNESS SYMBOLS) ===")
    print(df_spread.to_string(index=False))

    # 2. Run all 3 strategies across 10 symbols x 2 LTFs (M5, M15)
    all_trades = []
    summary_rows = []

    for sym in SYMBOLS:
        pt = float(meta.loc[sym, "point"])
        df_h1 = pd.read_pickle(os.path.join(DATA_DIR, f"{sym}_H1.pkl"))
        df_h4 = pd.read_pickle(os.path.join(DATA_DIR, f"{sym}_H4.pkl"))
        df_d1 = pd.read_pickle(os.path.join(DATA_DIR, f"{sym}_D1.pkl"))

        for ltf_name in ["M5", "M15"]:
            df_ltf = pd.read_pickle(os.path.join(DATA_DIR, f"{sym}_{ltf_name}.pkl"))

            runs = [
                ("A_HTF_RETEST_MSS", run_strategy_a(sym, df_ltf, df_h1, df_h4, df_d1, pt, ltf_name)),
                ("B_LIQ_SWEEP_MSS", run_strategy_b(sym, df_ltf, pt, ltf_name)),
                ("C_SESSION_OPEN_BO", run_strategy_c(sym, df_ltf, pt, ltf_name)),
            ]

            for strat_name, tr in runs:
                if len(tr) > 0:
                    # Global Intraday Compliance Check
                    same_day = ((tr["entry_time"] // 86400) == (tr["exit_time"] // 86400)).all()
                    before_roll = (tr["exit_utc_min"] < 21 * 60).all()
                    assert same_day and before_roll, f"Intraday violation in {sym} {ltf_name} {strat_name}"
                    all_trades.append(tr)

                m_is = compute_metrics(tr[tr["split"] == "IS"] if len(tr) else tr)
                m_oos = compute_metrics(tr[tr["split"] == "OOS"] if len(tr) else tr)
                m_all = compute_metrics(tr)

                # Strict Edge Classification
                if m_oos["trades"] >= 10 and m_is["trades"] >= 10 and m_is["expectancy_r"] > 0 and m_oos["expectancy_r"] > 0:
                    verdict = "CANDIDATE_EDGE"
                elif m_oos["trades"] > 0 and m_is["trades"] > 0 and m_is["expectancy_r"] > 0 and m_oos["expectancy_r"] > 0:
                    verdict = "POSITIVE_SMALL_N"
                elif m_oos["trades"] > 0 and m_oos["expectancy_r"] > 0:
                    verdict = "OOS_ONLY_NO_IS_EDGE"
                else:
                    verdict = "NO_EDGE"

                summary_rows.append({
                    "ltf": ltf_name, "strategy": strat_name, "symbol": sym,
                    "IS_N": m_is["trades"], "IS_WR": m_is["win_rate"], "IS_AvgR": m_is["expectancy_r"],
                    "IS_PF": m_is["profit_factor"], "IS_MaxDD": m_is["max_dd_r"],
                    "OOS_N": m_oos["trades"], "OOS_WR": m_oos["win_rate"], "OOS_AvgR": m_oos["expectancy_r"],
                    "OOS_PF": m_oos["profit_factor"], "OOS_MaxDD": m_oos["max_dd_r"],
                    "EOD_Close_Pct": m_all["eod_close_pct"],
                    "verdict": verdict,
                })

    df_all = pd.concat(all_trades, ignore_index=True)
    df_sum = pd.DataFrame(summary_rows)
    df_all.to_csv(os.path.join(OUT_DIR, "all_intraday_trades.csv"), index=False)
    df_sum.to_csv(os.path.join(OUT_DIR, "intraday_summary_60combos.csv"), index=False)

    print(f"\n[GLOBAL AUDIT] Total Trades Simulated: {len(df_all)} | Overnight Holds: 0 | Past 21:00 UTC Exits: 0")

    # 3. Pooled Strategy Comparison (All 10 Symbols combined)
    print("\n=== 2. POOLED STRATEGY COMPARISON (ALL 10 ASSETS, RR 1:2.0, INTRADAY ONLY) ===")
    pooled_rows = []
    for ltf_name in ["M5", "M15"]:
        for strat in ["A_HTF_RETEST_MSS", "B_LIQ_SWEEP_MSS", "C_SESSION_OPEN_BO"]:
            sub = df_all[(df_all["ltf"] == ltf_name) & (df_all["strategy"] == strat)]
            m_is = compute_metrics(sub[sub["split"] == "IS"].sort_values("entry_time"))
            m_oos = compute_metrics(sub[sub["split"] == "OOS"].sort_values("entry_time"))
            pooled_rows.append({
                "ltf": ltf_name, "strategy": strat,
                "IS_N": m_is["trades"], "IS_WR": m_is["win_rate"], "IS_AvgR": m_is["expectancy_r"], "IS_PF": m_is["profit_factor"], "IS_DD": m_is["max_dd_r"],
                "OOS_N": m_oos["trades"], "OOS_WR": m_oos["win_rate"], "OOS_AvgR": m_oos["expectancy_r"], "OOS_PF": m_oos["profit_factor"], "OOS_DD": m_oos["max_dd_r"],
                "EOD%": m_oos["eod_close_pct"],
            })
    df_pooled = pd.DataFrame(pooled_rows)
    df_pooled.to_csv(os.path.join(OUT_DIR, "pooled_strategy_comparison.csv"), index=False)
    print(df_pooled.to_string(index=False))

    # 4. Top Asset x Strategy Pairs (Strictly Both IS > 0 AND OOS > 0)
    print("\n=== 3. ALL ASSET x STRATEGY PAIRS WITH POSITIVE IS AND POSITIVE OOS ===")
    winners = df_sum[(df_sum["IS_AvgR"] > 0) & (df_sum["OOS_AvgR"] > 0)].sort_values(["ltf", "OOS_AvgR"], ascending=[True, False])
    print(winners[["ltf", "strategy", "symbol", "IS_N", "IS_WR", "IS_AvgR", "IS_PF", "OOS_N", "OOS_WR", "OOS_AvgR", "OOS_PF", "OOS_MaxDD", "verdict"]].to_string(index=False))

    print("\n=== 4. FULL M15 TABLE (ALL 10 ASSETS x 3 STRATEGIES, SORTED BY OOS_AvgR) ===")
    m15_tbl = df_sum[df_sum["ltf"] == "M15"].sort_values("OOS_AvgR", ascending=False)
    print(m15_tbl[["strategy", "symbol", "IS_N", "IS_WR", "IS_AvgR", "IS_PF", "OOS_N", "OOS_WR", "OOS_AvgR", "OOS_PF", "OOS_MaxDD", "verdict"]].to_string(index=False))

    print("\n=== 5. FULL M5 TABLE (ALL 10 ASSETS x 3 STRATEGIES, SORTED BY OOS_AvgR) ===")
    m5_tbl = df_sum[df_sum["ltf"] == "M5"].sort_values("OOS_AvgR", ascending=False)
    print(m5_tbl[["strategy", "symbol", "IS_N", "IS_WR", "IS_AvgR", "IS_PF", "OOS_N", "OOS_WR", "OOS_AvgR", "OOS_PF", "OOS_MaxDD", "verdict"]].to_string(index=False))

    # 5. Best Session per Asset (using M15 pooled across strategies for strong N, plus M5)
    print("\n=== 6. BEST & AVOID SESSION PER ASSET (ALL INTRADAY TRADES, M15) ===")
    sess_rows = []
    for sym in SYMBOLS:
        sub15 = df_all[(df_all["symbol"] == sym) & (df_all["ltf"] == "M15")]
        s_stats = []
        for sess, grp in sub15.groupby("session"):
            if len(grp) >= 8:
                m = compute_metrics(grp)
                s_stats.append((sess, m["trades"], m["win_rate"], m["expectancy_r"], m["profit_factor"]))
        s_stats.sort(key=lambda x: x[3], reverse=True)
        best = s_stats[0] if s_stats else ("N/A", 0, 0, 0, 0)
        worst = s_stats[-1] if s_stats else ("N/A", 0, 0, 0, 0)
        sess_rows.append({
            "symbol": sym,
            "best_session": f"{best[0]} ({best[3]:+.3f}R, WR {best[2]:.1f}%, N={best[1]})",
            "avoid_session": f"{worst[0]} ({worst[3]:+.3f}R, WR {worst[2]:.1f}%, N={worst[1]})",
        })
    df_sess_out = pd.DataFrame(sess_rows)
    df_sess_out.to_csv(os.path.join(OUT_DIR, "best_session_per_asset.csv"), index=False)
    print(df_sess_out.to_string(index=False))

    # ======================== CHARTS ========================
    # Chart 1: 10-Asset Spread vs ATR (M5 & M15)
    fig, ax = plt.subplots(figsize=(10.5, 4.8))
    x = np.arange(len(df_spread))
    w = 0.36
    b1 = ax.bar(x - w/2, df_spread["spread_atr_m5_pct"], width=w, label="M5 Spread / ATR (%)", color="#2563eb")
    b2 = ax.bar(x + w/2, df_spread["spread_atr_m15_pct"], width=w, label="M15 Spread / ATR (%)", color="#10b981")
    ax.axhline(10.0, color="#ef4444", linestyle="--", linewidth=1.2, label="10% Efficiency Threshold")
    ax.set_xticks(x)
    ax.set_xticklabels(df_spread["symbol"], fontsize=9, fontweight="bold", rotation=20, ha="right")
    ax.set_ylabel("Median Spread as % of Median ATR(14)")
    ax.set_title("10 Exness Assets: Spread vs ATR Cost Efficiency (Intraday M5 & M15)")
    for rect in b1:
        hv = rect.get_height()
        ax.text(rect.get_x() + rect.get_width()/2, hv + 0.5, f"{hv:.1f}%", ha="center", va="bottom", fontsize=7.5)
    ax.legend()
    plt.tight_layout()
    p1 = os.path.join(ARTIFACT_DIR, "intraday_chart1_spread_10assets.png")
    plt.savefig(p1)
    shutil.copy2(p1, os.path.join(OUT_DIR, "intraday_chart1_spread_10assets.png"))
    plt.close()

    # Chart 2: Heatmap of OOS Expectancy (10 Assets x 3 Strategies) for M15 & M5
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2))
    strats = ["A_HTF_RETEST_MSS", "B_LIQ_SWEEP_MSS", "C_SESSION_OPEN_BO"]
    strat_labels = ["Strat A\n(HTF Retest+MSS)", "Strat B\n(Liq Sweep+MSS)", "Strat C\n(Session Open BO)"]
    for ax, ltf_name in zip(axes, ["M15", "M5"]):
        sub = df_sum[df_sum["ltf"] == ltf_name]
        mat = np.zeros((len(SYMBOLS), len(strats)))
        annot = [["" for _ in strats] for _ in SYMBOLS]
        for i, sym in enumerate(SYMBOLS):
            for j, st in enumerate(strats):
                row = sub[(sub["symbol"] == sym) & (sub["strategy"] == st)].iloc[0]
                v = row["OOS_AvgR"] if pd.notna(row["OOS_AvgR"]) else 0.0
                mat[i, j] = v
                star = " ★" if (row["IS_AvgR"] > 0 and v > 0) else ""
                annot[i][j] = f"{v:+.2f}R\n(N={int(row['OOS_N'])}){star}"
        im = ax.imshow(mat, cmap="RdYlGn", vmin=-0.5, vmax=0.5, aspect="auto")
        ax.set_xticks(range(len(strats)))
        ax.set_xticklabels(strat_labels, fontsize=8.5, fontweight="bold")
        ax.set_yticks(range(len(SYMBOLS)))
        ax.set_yticklabels(SYMBOLS, fontsize=9, fontweight="bold")
        ax.set_title(f"OOS Expectancy (Avg R) — {ltf_name} Intraday RR 1:2.0\n(★ = Positive in BOTH IS & OOS)")
        for i in range(len(SYMBOLS)):
            for j in range(len(strats)):
                ax.text(j, i, annot[i][j], ha="center", va="center", fontsize=7.5, color="black", fontweight="bold" if "★" in annot[i][j] else "normal")
        ax.grid(False)
    fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.85, label="OOS Expectancy (Avg R)")
    plt.suptitle("Strictly Causal Intraday (No Swap) — OOS Performance Matrix at RR 1:2.0", fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 0.92, 0.94])
    p2 = os.path.join(ARTIFACT_DIR, "intraday_chart2_oos_heatmap.png")
    plt.savefig(p2)
    shutil.copy2(p2, os.path.join(OUT_DIR, "intraday_chart2_oos_heatmap.png"))
    plt.close()

    # Chart 3: Top Candidate Edge Equity Curves (IS vs OOS) on M15
    top_cands = df_sum[(df_sum["ltf"] == "M15") & (df_sum["IS_AvgR"] > 0) & (df_sum["OOS_AvgR"] > 0)].sort_values("OOS_AvgR", ascending=False).head(4)
    if len(top_cands) > 0:
        fig, ax = plt.subplots(figsize=(10.5, 4.8))
        palette = ["#d97706", "#2563eb", "#16a34a", "#9333ea"]
        for idx_c, (_, row) in enumerate(top_cands.iterrows()):
            sub_tr = df_all[(df_all["ltf"] == "M15") & (df_all["symbol"] == row["symbol"]) & (df_all["strategy"] == row["strategy"])].sort_values("entry_time").reset_index(drop=True)
            eq = np.cumsum(sub_tr["r_mult"].to_numpy())
            oos_idx = int(np.argmax(sub_tr["split"].to_numpy() == "OOS"))
            lbl = f"{row['symbol']} | {row['strategy']} (IS {row['IS_AvgR']:+.2f}R / OOS {row['OOS_AvgR']:+.2f}R)"
            ax.plot(range(1, len(eq) + 1), eq, linewidth=2.0, color=palette[idx_c % len(palette)], label=lbl)
            ax.scatter([oos_idx + 1], [eq[oos_idx]], color=palette[idx_c % len(palette)], s=45, zorder=5, edgecolor="black")
        ax.axhline(0, color="black", linewidth=0.9, linestyle=":")
        ax.set_title("Top Candidate Intraday Edges (M15, RR 1:2.0, 0% Overnight Swap) — Dots = OOS Start")
        ax.set_xlabel("Chronological Trade #")
        ax.set_ylabel("Cumulative R")
        ax.legend(fontsize=8.5, loc="upper left")
        plt.tight_layout()
        p3 = os.path.join(ARTIFACT_DIR, "intraday_chart3_top_equity.png")
        plt.savefig(p3)
        shutil.copy2(p3, os.path.join(OUT_DIR, "intraday_chart3_top_equity.png"))
        plt.close()

    print("\nALL CHARTS AND CSVs SAVED.")


if __name__ == "__main__":
    main()
