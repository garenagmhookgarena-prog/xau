# DEEPSEEK WORK ORDER — PHASE 4 (Quant, Neural Ensemble, SQZMOM+MACDL & Execution)

> **Scope:** `F:\XAUUSD_AI_Suite\research_hub\` (Strictly Causal, Zero Look-Ahead, Walk-Forward OOS).
> **Rule:** Do NOT modify `F:\XAUUSD_AI_Suite\app\` during Phase 4 research. Write all reports/artifacts under `phase4\results\`.

---

## 0. Verified Baseline & Phase 1–3 + Latest Discoveries (Do NOT Re-test)
- **Data:** `C:\ข้อมูลแท่ง\XAUUSD_M5.csv` (50k bars), `XAUUSD_M15.csv` (15k bars), plus `cache\MT5_*.csv` (10k aligned bars of `XAUUSDm`, `DXYm`, `XAGUSDm`, `USDJPYm`).
- **Base OOS:** `bounce_2_atr` = **38.3%** (M5) / **39.1%** (M15); `trend >= 4xATR` = **22.9%** (M5) / **25.3%** (M15).
- **Phase 3 Winners:** `hgb_bounce_2atr_m5/m15.joblib` (AUC `0.6780`/`0.6856`), `Nested H4` (`+5.1`/`+19.4 pp`), `FAKEY_3BAR`, `SNAP_1`, `CASCADE_SAFE`, Negative Filter `TL_SWEPT` (`-13.5`/`-15.5 pp`).
- **Master Wyckoff & Standing Firm:** `Master Wyckoff` (`76.9%` M5 / `80.2%` M15), `Wk LPS` (`82.4%` / `86.0%`), `HOLDS_MID_3` (`85.2%` / `88.2%` of `>=4xATR` trends). Cut `Secondary Test (ST)` (`-8.1`/`-13.4 pp`).
- **Squeeze & Time-Decay:** `Post-Touch Squeeze->Explode` (`95.8%`/`95.7%`, `>=4xATR` `77.9%`/`85.1%`, 5/5 WF); `Time-Decay` stalling `<1xATR` for 6–12 bars drops trend rate to `13.7% -> 3.4%`; `London Fix 15-16 UTC` weakest (`23.9%` M15).
- **Neural Net (`research_neural_net.py`):** `ZoneTimeSeriesNet` (`zone_ts_nn_csv_m5/m15.pt`) — M5 `AUC 0.7114` (Top-10% `72.3%`), M15 `AUC 0.7192` (Top-10% `80.9%`).
- **Tuned `SQZMOM_LB + MACDL` (`results/sqzmom_macdl_tuned.json`):** `MACDL(8,21,5) + SQZMOM(20,2.0,1.5) + HoldMid3` = **78.7%** M5 (`+1.297 ATR`, PF 5.96) / **79.9%** M15 (`+1.507 ATR`, PF 7.29); `MACDL Cross 0 + SQZ(14,2.0,1.5)` M15 = **87.5%** (`Rem+2ATR 75.0%`, `+2.040 ATR`, PF 16.37).

---

## Phase 4 Computation Tasks

### Task 1 — Unified Master Stack Incremental Ablation & Purged Walk-Forward
- Combine: `ZoneTimeSeriesNet` + `HGB bounce_2_atr` + `Master Wyckoff` + `Tuned SQZMOM_LB + MACDL(8,21,5)` + `Squeeze->Explode` + `Time-Decay Guard`.
- Use **Purged & Embargoed 5-Fold Walk-Forward CV** with **Average Uniqueness Sample Weights** (`research_quant_heavy.py`).
- Deduplicate overlapping signals (`15–60 min` directional cooldown + M15>M5 merge) and compute Net Expectancy after `$0.30` cost (`$0.24` spread + `$0.06` slippage) + Stress Test at `$0.60` & `$1.00`.

### Task 2 — Kalman Fair-Value Residual + Liquidity Vacuum Field
- Run `research_quant_heavy.py` (`kalman_resid` and `vacuum`) across both M5 & M15.
- Measure **incremental lift** when adding `Kalman Residual (XAU vs XAG/DXY)` and `Liquidity Vacuum >= 3xATR` on top of `Master Wyckoff` & `SQZMOM+MACDL`.

### Task 3 — Split Conformal Abstain Gate & Dynamic Fractional Kelly Sizing
- Calibrate **Split Conformal Prediction** on `ZoneTimeSeriesNet` (`val` calibration slice) to abstain on high-uncertainty signals.
- Optimize **Fractional Kelly Sizing (`0.25R .. 1.50R`)** by Signal Tier (`A+ SNIPER` vs `A MASTER_WK`) and `P_nn_trend4`, comparing **EMA20 Trail** vs **Chandelier ATR Trail** vs **BE->+4ATR**.
- Run **2,000-Run Stationary Block Bootstrap** (`block=5`) to verify 5% Worst-Case Return and 95% Worst-Case Max Drawdown.

### Task 4 — Real Tick-Orderflow Extension (`phase2/tick_delta/`)
- When `>= 30` daily tick-delta files exist in `phase2/tick_delta/data/`, compute real **Tick Absorption Ratio** and **Adverse Selection (Limit at zone edge vs Market after Flip/LPS)**. If `< 30` days exist, explicitly report sample count and defer OOS claims.

### Task 5 — Deliverables
- Save machine-readable summary to `phase4\results\phase4_summary.json`.
- Write Thai master report to `phase4\results\PHASE4_FINAL_REPORT_TH.md` with exact OOS tables, p-values/confidence intervals, and GO/NO-GO recommendation per component.
