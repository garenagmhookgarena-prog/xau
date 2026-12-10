# AGENTS.md — AI Coding Agent Instructions for XAUUSD AI Suite

Welcome! Before exploring or modifying any code in `F:\XAUUSD_AI_Suite\`, **read [`PROJECT_MASTER_GUIDE.md`](./PROJECT_MASTER_GUIDE.md) in full**.

## Quick Orientation
- **Application code**: `F:\XAUUSD_AI_Suite\app\`
  - Entry point / live server (`http://127.0.0.1:8765`): `app\standalone_app.py`
  - Web UI / TradingView-style Canvas terminal: `app\footprint_dashboard.py` (pre-Asym-1 backup: `app\footprint_dashboard.py.bak_pre_asym1`)
  - Backend engines: `app\engines\` (`wyckoff_signals.py`, `neural_scorer.py`, `zone_scoring.py`, `ict_master_overlays.py`, `ict_smc.py`, `intermarket_dxy.py`, `oi_analyzer.py`, `footprint.py`, `mt5_trader.py`, `llm_analyst.py`)
  - Trained models: `app\models\` (`zone_ts_nn_csv_m5.pt`, `zone_ts_nn_csv_m15.pt`, `zone_ts_nn_csv_m30.pt`, `hgb_bounce_2atr_m5/m15.joblib`, `adaptive_zone_weights.json`, `xauusd-zone-llm-q8_0.gguf`; trainer M30 = `app\train_m30_nn.py`)
  - TradingView Pine Script v5 indicators: `app\indicators\`
- **Causal Research & Backtesting**: `F:\XAUUSD_AI_Suite\research_hub\`
- **Historical Candle CSVs (1.4M+ M5 bars)**: `C:\ข้อมูลแท่ง\` (`XAUUSD_M5.csv`, `XAUUSD_M15.csv`, `XAUUSD_H1.csv`, `XAUUSD_H4.csv`, `XAUUSD_D1.csv`, `XAUUSD_M1.csv`)
- **Python Interpreter**: `F:\XAUUSD_AI_Suite\venv\Scripts\python.exe`

## Mandatory Guardrails
1. **Respond in Thai** (concise, direct, honest about backtest metrics).
2. **Zero Look-Ahead / Closed-Bar Only**: Never use future bars in signal detection, swing pivots, or backtests. Test new trading ideas causally in `research_hub\` on `C:\ข้อมูลแท่ง\` before touching `app\`.
3. **Never Break Manual Trading UI**: Preserve draggable `Entry / SL / TP` lines, shaded Risk/Reward (`RR`) measurement box, `Risk %` lot sizing, sub-pane modes (`Delta` | `MACD Leader` | `WT Pro`), purple `Liquidity Wall` lines, live candle countdown timer, and signal tier filters (`A+`, `A`, `B`, `Asym-1`).
4. **Keep Chart Clean by Default**: `Signals` and extra research overlays stay OFF (`false`) by default; use `#089981` (green) and `#f23645` (red) on `#131722` dark canvas (never yellow on chart signals). Do NOT use EMA to block counter-trend signals.
5. **Run Unit Tests After Every `app\` Edit** (must pass `62/62`):
   ```powershell
   Set-Location F:\XAUUSD_AI_Suite\app; F:\XAUUSD_AI_Suite\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
   ```
