import os
import shutil
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from high_wr_engine import (
    DATA_DIR, OUT_DIR, run_all_5_strategies, compute_metrics
)

ARTIFACT_DIR = r"C:\Users\ahhaz\.gemini\antigravity\brain\acb9323f-1db5-48dc-964f-ce177bf7900f"
os.makedirs(ARTIFACT_DIR, exist_ok=True)
plt.rcParams["figure.dpi"] = 140
plt.rcParams["axes.grid"] = True
plt.rcParams["grid.alpha"] = 0.25

# Deduplicate identical feed aliases so rankings represent distinct instruments
ALIAS_SKIP = {"USTEC_x100m", "US30_x10m", "US500_x100m", "BTCUSDTm", "XAUUSD247m"}


def main():
    univ = pd.read_csv(os.path.join(OUT_DIR, "universe_spread_atr.csv"))
    kept = univ[(univ["kept_for_backtest"] == True) & (~univ["symbol"].isin(ALIAS_SKIP))].copy()
    print(f"Running High-WR (>=80%) scan on {len(kept)} unique cost-efficient Exness symbols x 5 strategies x 2 LTFs...", flush=True)

    summary_rows = []
    session_opt_rows = []
    all_passing_trades = []
    total_trades_audited = 0

    for _, row in kept.iterrows():
        sym = row["symbol"]
        cat = row["category"]
        pt = float(row["point"])
        sp5_pct = float(row["spread_atr_m5_pct"])
        sp15_pct = float(row["spread_atr_m15_pct"])

        h1_path = os.path.join(DATA_DIR, f"{sym}_H1.pkl")
        df_h1 = pd.read_pickle(h1_path) if os.path.exists(h1_path) else None

        for ltf_name in ["M5", "M15"]:
            ltf_path = os.path.join(DATA_DIR, f"{sym}_{ltf_name}.pkl")
            if not os.path.exists(ltf_path):
                continue
            df_ltf = pd.read_pickle(ltf_path)
            res_dict = run_all_5_strategies(sym, df_ltf, df_h1, pt, ltf_name, split_ratio=0.65)

            for strat_name, tr in res_dict.items():
                if len(tr) > 0:
                    # Global intraday audit
                    same_day = ((tr["entry_time"] // 86400) == (tr["exit_time"] // 86400)).all()
                    before_roll = (tr["exit_utc_min"] < 21 * 60).all()
                    assert same_day and before_roll, f"Intraday violation: {sym} {ltf_name} {strat_name}"
                    total_trades_audited += len(tr)

                tr_is = tr[tr["split"] == "IS"] if len(tr) else tr
                tr_oos = tr[tr["split"] == "OOS"] if len(tr) else tr
                m_is = compute_metrics(tr_is)
                m_oos = compute_metrics(tr_oos)

                passed_strict = (
                    m_oos["trades"] >= 30
                    and pd.notna(m_oos["win_rate"]) and m_oos["win_rate"] >= 80.0
                    and pd.notna(m_oos["expectancy_r"]) and m_oos["expectancy_r"] > 0.0
                    and pd.notna(m_is["expectancy_r"]) and m_is["expectancy_r"] > 0.0
                )
                passed_oos_only = (
                    m_oos["trades"] >= 30
                    and pd.notna(m_oos["win_rate"]) and m_oos["win_rate"] >= 80.0
                    and pd.notna(m_oos["expectancy_r"]) and m_oos["expectancy_r"] > 0.0
                )

                summary_rows.append({
                    "ltf": ltf_name, "symbol": sym, "category": cat, "strategy": strat_name,
                    "spread_atr_pct": sp5_pct if ltf_name == "M5" else sp15_pct,
                    "IS_N": m_is["trades"], "IS_WR": m_is["win_rate"], "IS_AvgR": m_is["expectancy_r"],
                    "IS_PF": m_is["profit_factor"], "IS_MaxDD": m_is["max_dd_r"],
                    "OOS_N": m_oos["trades"], "OOS_WR": m_oos["win_rate"], "OOS_AvgR": m_oos["expectancy_r"],
                    "OOS_PF": m_oos["profit_factor"], "OOS_MaxDD": m_oos["max_dd_r"],
                    "pass_strict_is_oos": passed_strict,
                    "pass_oos_wr80_pos": passed_oos_only,
                })

                if passed_strict or passed_oos_only:
                    all_passing_trades.append(tr)

                # Causal IS-Derived Best Session Filter (select best session strictly on IS where IS_N >= 25, evaluate on OOS!)
                if len(tr_is) >= 30:
                    best_sess = None
                    best_is_exp = -999.0
                    for sess, grp_is in tr_is.groupby("session"):
                        if len(grp_is) >= 25:
                            ms = compute_metrics(grp_is)
                            if ms["win_rate"] >= 75.0 and ms["expectancy_r"] > best_is_exp:
                                best_is_exp = ms["expectancy_r"]
                                best_sess = sess
                    if best_sess is not None:
                        s_is = tr_is[tr_is["session"] == best_sess]
                        s_oos = tr_oos[tr_oos["session"] == best_sess]
                        ms_is = compute_metrics(s_is)
                        ms_oos = compute_metrics(s_oos)
                        if ms_oos["trades"] >= 30 and ms_oos["win_rate"] >= 80.0 and ms_oos["expectancy_r"] > 0 and ms_is["expectancy_r"] > 0:
                            session_opt_rows.append({
                                "ltf": ltf_name, "symbol": sym, "category": cat, "strategy": strat_name,
                                "is_selected_session": best_sess,
                                "spread_atr_pct": sp5_pct if ltf_name == "M5" else sp15_pct,
                                "IS_N": ms_is["trades"], "IS_WR": ms_is["win_rate"], "IS_AvgR": ms_is["expectancy_r"],
                                "IS_PF": ms_is["profit_factor"], "IS_MaxDD": ms_is["max_dd_r"],
                                "OOS_N": ms_oos["trades"], "OOS_WR": ms_oos["win_rate"], "OOS_AvgR": ms_oos["expectancy_r"],
                                "OOS_PF": ms_oos["profit_factor"], "OOS_MaxDD": ms_oos["max_dd_r"],
                            })

    df_sum = pd.DataFrame(summary_rows)
    df_sum.to_csv(os.path.join(OUT_DIR, "wr80_full_scan_400combos.csv"), index=False)

    df_pass_strict = df_sum[df_sum["pass_strict_is_oos"]].sort_values(["OOS_AvgR", "OOS_WR"], ascending=[False, False])
    df_pass_oos = df_sum[df_sum["pass_oos_wr80_pos"]].sort_values(["OOS_AvgR", "OOS_WR"], ascending=[False, False])
    df_pass_strict.to_csv(os.path.join(OUT_DIR, "wr80_winners_strict.csv"), index=False)

    print(f"\n[GLOBAL AUDIT] Total Trades Audited: {total_trades_audited:,} | Overnight Holds: 0 | Past 21:00 UTC Exits: 0")
    print(f"Total Combinations Tested: {len(df_sum)}")
    print(f"Passed OOS (N>=30, WR>=80%, AvgR>0): {len(df_pass_oos)}")
    print(f"Passed STRICT (IS AvgR>0 AND OOS N>=30, WR>=80%, AvgR>0): {len(df_pass_strict)}")

    print("\n=== STRICT WINNERS (IS AvgR > 0 AND OOS N >= 30, OOS WR >= 80%, OOS AvgR > 0) ===")
    if len(df_pass_strict) > 0:
        cols = ["ltf", "symbol", "category", "strategy", "spread_atr_pct", "IS_N", "IS_WR", "IS_AvgR", "IS_PF", "OOS_N", "OOS_WR", "OOS_AvgR", "OOS_PF", "OOS_MaxDD"]
        print(df_pass_strict[cols].head(30).to_string(index=False))
    else:
        print("NONE PASSED STRICT CRITERIA.")

    print("\n=== TOP 15 NEAR-MISSES (Highest OOS WR with OOS N >= 30 & OOS AvgR > 0) ===")
    near = df_sum[(df_sum["OOS_N"] >= 30) & (df_sum["OOS_AvgR"] > 0) & (df_sum["IS_AvgR"] > 0)].sort_values("OOS_WR", ascending=False)
    cols = ["ltf", "symbol", "category", "strategy", "spread_atr_pct", "IS_N", "IS_WR", "IS_AvgR", "IS_PF", "OOS_N", "OOS_WR", "OOS_AvgR", "OOS_PF", "OOS_MaxDD"]
    print(near[cols].head(15).to_string(index=False))

    if session_opt_rows:
        df_sopt = pd.DataFrame(session_opt_rows).sort_values("OOS_AvgR", ascending=False)
        df_sopt.to_csv(os.path.join(OUT_DIR, "wr80_session_filtered_winners.csv"), index=False)
        print(f"\n=== CAUSAL IS-SELECTED SESSION FILTER WINNERS (N={len(df_sopt)}) ===")
        print(df_sopt.head(15).to_string(index=False))
    else:
        print("\n=== CAUSAL IS-SELECTED SESSION FILTER WINNERS: 0 ===")

    # ======================== CHARTS ========================
    # Chart 1: Scatter plot of OOS Win Rate vs OOS Expectancy (all combos with OOS_N >= 30)
    sub30 = df_sum[df_sum["OOS_N"] >= 30].copy()
    fig, ax = plt.subplots(figsize=(10.5, 5.4))
    others = sub30[~sub30["pass_strict_is_oos"]]
    strict = sub30[sub30["pass_strict_is_oos"]]
    ax.scatter(others["OOS_WR"], others["OOS_AvgR"], alpha=0.40, s=28, color="#64748b", label=f"Did Not Pass Strict (N={len(others)})")
    if len(strict) > 0:
        ax.scatter(strict["OOS_WR"], strict["OOS_AvgR"], alpha=0.95, s=68, color="#16a34a", edgecolor="black", linewidth=0.8, zorder=5, label=f"STRICT WINNERS: IS>0 & OOS WR>=80%, AvgR>0 (N={len(strict)})")
        for _, r in strict.head(8).iterrows():
            ax.annotate(f"{r['symbol']} ({r['ltf']} {r['strategy'][:2]})", (r["OOS_WR"], r["OOS_AvgR"]),
                        textcoords="offset points", xytext=(5, 4), fontsize=7.5, fontweight="bold")
    ax.axvline(80.0, color="#2563eb", linestyle="--", linewidth=1.3, label="80% OOS Win Rate Target")
    ax.axhline(0.0, color="#dc2626", linestyle="--", linewidth=1.2, label="0.0R Breakeven Expectancy")
    ax.set_xlabel("Out-of-Sample Win Rate (%)")
    ax.set_ylabel("Out-of-Sample Expectancy (Avg R per Trade)")
    ax.set_title(f"All Exness Universe Scan (OOS N >= 30, Intraday 0% Swap): OOS Win Rate vs Expectancy")
    ax.legend(loc="lower right", fontsize=8.5)
    plt.tight_layout()
    p1 = os.path.join(ARTIFACT_DIR, "wr80_chart1_scatter.png")
    plt.savefig(p1)
    shutil.copy2(p1, os.path.join(OUT_DIR, "wr80_chart1_scatter.png"))
    plt.close()

    # Chart 2: Top Strict Winners Equity Curves (IS vs OOS)
    if len(df_pass_strict) > 0 and all_passing_trades:
        df_pass_tr = pd.concat(all_passing_trades, ignore_index=True)
        top_w = df_pass_strict.head(5)
        fig, ax = plt.subplots(figsize=(10.5, 5.0))
        palette = ["#16a34a", "#2563eb", "#d97706", "#9333ea", "#0891b2"]
        for i_w, (_, rw) in enumerate(top_w.iterrows()):
            tr_w = df_pass_tr[(df_pass_tr["symbol"] == rw["symbol"]) & (df_pass_tr["ltf"] == rw["ltf"]) & (df_pass_tr["strategy"] == rw["strategy"])].sort_values("entry_time").reset_index(drop=True)
            eq = np.cumsum(tr_w["r_mult"].to_numpy())
            oos_idx = int(np.argmax(tr_w["split"].to_numpy() == "OOS"))
            lbl = f"{rw['symbol']} {rw['ltf']} | {rw['strategy']} (OOS WR {rw['OOS_WR']:.1f}%, {rw['OOS_AvgR']:+.3f}R, PF {rw['OOS_PF']:.2f})"
            ax.plot(range(1, len(eq) + 1), eq, linewidth=2.0, color=palette[i_w % len(palette)], label=lbl)
            ax.scatter([oos_idx + 1], [eq[oos_idx]], color=palette[i_w % len(palette)], s=48, edgecolor="black", zorder=5)
        ax.axhline(0, color="black", linestyle=":", linewidth=0.9)
        ax.set_title("Top Strict High-WR (>=80%) Intraday Equity Curves (Dots = OOS Start)")
        ax.set_xlabel("Chronological Trade #")
        ax.set_ylabel("Cumulative R")
        ax.legend(fontsize=8, loc="upper left")
        plt.tight_layout()
        p2 = os.path.join(ARTIFACT_DIR, "wr80_chart2_top_equity.png")
        plt.savefig(p2)
        shutil.copy2(p2, os.path.join(OUT_DIR, "wr80_chart2_top_equity.png"))
        plt.close()

    print("\nSCAN & CHARTS COMPLETE.")


if __name__ == "__main__":
    main()
