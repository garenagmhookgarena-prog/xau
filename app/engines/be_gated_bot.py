"""BE-Gated Multi-Asset Intraday & Swing Bot (Per-Asset Dedicated Strategy Engine).

Architecture:
  - Per-Asset Dedicated Logic: each asset runs its own proven strategy, timeframe,
    session window, SL/TP rules, and EOD policy via STRATEGY_REGISTRY.
  - Portfolio BE Gate (magic=882027): total active un-BE'd risk <= 1 position.
    Once an open bot position reaches +1.0R, it executes Partial Close (default 50%,
    auto-fallback to BE-only when half-lot < volume_min) and moves SL to BE + 0.05R
    buffer, immediately unlocking the gate for other assets.
  - Mandatory Safety Guardrails:
      * DRY_RUN = True by default (zero MT5 order_send calls in dry-run mode)
      * Strictly Causal: evaluates ONLY closed bars (drops forming last bar)
      * No new intraday entries after 02:30 Thai time (19:30 UTC)
      * Mandatory Force Close at 03:25-03:30 Thai time (20:25-20:30 UTC) -> 0% Swap
      * Daily Loss Limit <= -2.0R auto-halts new entries until next Thai calendar day
      * Forbidden rules excluded: no EMA20/50 counter-trend block, no fixed $3 SL,
        no PAT1, no 30-minute time stop.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

try:
    import MetaTrader5 as mt5
except Exception:  # pragma: no cover - allows headless unit testing without MT5
    mt5 = None  # type: ignore[assignment]

from config import OUTPUT_DIR, setup_logger

log = setup_logger("mza.be_gated_bot")

BOT_MAGIC = 882027
THAI_TZ = timezone(timedelta(hours=7))

BOT_CFG_PATH = OUTPUT_DIR / "be_gated_bot_config.json"
BOT_STATE_PATH = OUTPUT_DIR / "be_gated_bot_state.json"
BOT_TRADES_LOG_PATH = OUTPUT_DIR / "be_gated_bot_trades.jsonl"

NO_NEW_ENTRY_AFTER_TH = (2, 30)   # 02:30 Thai (19:30 UTC)
FORCE_CLOSE_START_TH = (3, 25)    # 03:25 Thai (20:25 UTC) -> finish before 03:30
FORCE_CLOSE_END_TH = (4, 5)       # 04:05 Thai safety window


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------
@dataclass
class AssetProfile:
    symbol: str
    timeframe: str
    strategy: str
    enabled: bool = True
    rr_target: float = 2.0
    sl_atr_mult: float = 0.35
    session_start_th: int = 8    # Thai hour inclusive (0..23)
    session_end_th: int = 2      # Thai hour cutoff (wraps across midnight -> 02:30)
    force_close_eod: bool = True
    allow_be_runner_overnight: bool = False
    weekend_enabled: bool = False
    notes: str = ""


@dataclass
class TradeSignal:
    symbol: str
    timeframe: str
    strategy: str
    side: str               # "BUY" | "SELL"
    bar_time: int           # epoch seconds of the closed signal bar
    entry_price: float
    sl: float
    tp: float
    risk_price: float
    atr: float
    reason: str


@dataclass
class BotPosition:
    ticket: int
    symbol: str
    strategy: str
    side: str               # "BUY" | "SELL"
    volume: float
    initial_volume: float
    entry_price: float
    sl: float
    tp: float
    initial_risk_price: float
    risk_usd: float
    opened_at_iso: str
    be_triggered: bool = False
    partial_done: bool = False
    force_close_eod: bool = True
    allow_be_runner_overnight: bool = False
    is_dry_run: bool = True


def default_asset_profiles() -> list[dict[str, Any]]:
    """Per-Asset Dedicated Playbook proven via Strictly Causal IS/OOS research."""
    profiles = [
        AssetProfile(
            symbol="DE30m", timeframe="M5", strategy="PREVDAY_ASIA_SWEEP_MSS",
            enabled=True, rr_target=2.0, sl_atr_mult=0.35,
            session_start_th=13, session_end_th=2, force_close_eod=True,
            notes="DAX M5 PrevDay/Asia Sweep+MSS (OOS +0.218R, PF 1.54)",
        ),
        AssetProfile(
            symbol="USOILm", timeframe="M15", strategy="PREVDAY_ASIA_SWEEP_MSS",
            enabled=True, rr_target=2.0, sl_atr_mult=0.35,
            session_start_th=13, session_end_th=2, force_close_eod=True,
            allow_be_runner_overnight=False,
            notes="WTI M15 PrevDay/Asia Sweep+MSS (IS +0.141R / OOS +0.141R, PF 1.35)",
        ),
        AssetProfile(
            symbol="XAUUSDm", timeframe="M30", strategy="WYCKOFF80_VPOC",
            enabled=True, rr_target=1.6, sl_atr_mult=0.50,
            session_start_th=8, session_end_th=2, force_close_eod=True,
            notes="Gold M30 Wyckoff 80% VA Return->VPOC (IS +0.268R / OOS +0.186R, PF 1.44)",
        ),
        AssetProfile(
            symbol="EURUSDm", timeframe="H1", strategy="SWING_SWEEP_PAT2",
            enabled=True, rr_target=2.0, sl_atr_mult=0.50,
            session_start_th=8, session_end_th=2, force_close_eod=False,
            notes="EURUSD H1 Wider-SL Swing Sweep/PAT2 (OOS +0.259R, PF 1.64)",
        ),
        AssetProfile(
            symbol="BTCUSDm", timeframe="M15", strategy="H4_PAT_RETEST_MSS",
            enabled=True, rr_target=2.0, sl_atr_mult=0.35,
            session_start_th=8, session_end_th=2, force_close_eod=True,
            weekend_enabled=True,
            notes="BTC M15 H4 PAT2/3 Retest+MSS (24/7 Weekend, OOS +0.099R..+0.183R)",
        ),
        # Ready-to-enable optional assets (disabled by default for $300 safety)
        AssetProfile(
            symbol="USTECm", timeframe="M5", strategy="LIQ20_SWEEP_MSS",
            enabled=False, rr_target=2.0, sl_atr_mult=0.35,
            session_start_th=19, session_end_th=2, force_close_eod=True,
            notes="Nasdaq M5 20-bar Liq Sweep+MSS (NY Session)",
        ),
        AssetProfile(
            symbol="US500m", timeframe="M5", strategy="PREVDAY_ASIA_SWEEP_MSS",
            enabled=False, rr_target=2.0, sl_atr_mult=0.35,
            session_start_th=19, session_end_th=2, force_close_eod=True,
            notes="S&P500 M5 PrevDay/Asia Sweep+MSS (Optional)",
        ),
        AssetProfile(
            symbol="JP225m", timeframe="H1", strategy="SWING_SWEEP_PAT2",
            enabled=False, rr_target=2.0, sl_atr_mult=0.50,
            session_start_th=7, session_end_th=2, force_close_eod=False,
            notes="Nikkei H1 Swing (0% Swap, OOS +0.330R PF 1.93 — enable when equity >= $600)",
        ),
        AssetProfile(
            symbol="XCUUSDm", timeframe="H4", strategy="SWING_SWEEP_PAT2",
            enabled=False, rr_target=2.0, sl_atr_mult=0.50,
            session_start_th=0, session_end_th=23, force_close_eod=False,
            notes="Copper H4 Swing (OOS +0.177R, PF 1.44)",
        ),
    ]
    return [asdict(p) for p in profiles]


DEFAULT_BOT_CONFIG: dict[str, Any] = {
    "enabled": False,
    "dry_run": True,                 # MANDATORY: always starts in DRY_RUN = True
    "magic": BOT_MAGIC,
    "risk_pct": 1.0,                 # 1.0% of equity per trade (1R)
    "force_min_lot": True,           # Always allow volume_min (0.01) on small accounts
    "max_risk_usd_cap": 0.0,         # Optional hard USD cap per trade (0.0 = disabled)
    "be_trigger_r": 1.0,             # Trigger Partial + BE at +1.0R
    "be_buffer_r": 0.05,             # Lock +0.05R above/below entry on BE
    "partial_close_pct": 0.5,        # 50% partial close at +1.0R (auto-fallback to BE-only if < minLot)
    "daily_loss_limit_r": -2.0,      # Auto-halt bot for the day at <= -2.0R
    "count_manual_risk": False,      # False = BE Gate tracks bot magic 882027 only
    "dry_run_start_equity": 300.0,
    "assets": default_asset_profiles(),
}


def load_bot_config(path: Path = BOT_CFG_PATH) -> dict[str, Any]:
    cfg = json.loads(json.dumps(DEFAULT_BOT_CONFIG))
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
        except Exception as exc:
            log.warning("Failed to load bot config %s: %s", path, exc)
    return cfg


def save_bot_config(new_cfg: dict[str, Any], path: Path = BOT_CFG_PATH) -> dict[str, Any]:
    cfg = load_bot_config(path)
    for k, v in new_cfg.items():
        if k in DEFAULT_BOT_CONFIG:
            cfg[k] = v
    cfg["enabled"] = bool(cfg.get("enabled", False))
    cfg["dry_run"] = bool(cfg.get("dry_run", True))
    cfg["magic"] = int(cfg.get("magic", BOT_MAGIC))
    cfg["risk_pct"] = max(0.1, min(5.0, float(cfg.get("risk_pct", 1.0))))
    cfg["force_min_lot"] = bool(cfg.get("force_min_lot", True))
    cfg["max_risk_usd_cap"] = max(0.0, float(cfg.get("max_risk_usd_cap", 0.0)))
    cfg["be_trigger_r"] = max(0.5, float(cfg.get("be_trigger_r", 1.0)))
    cfg["be_buffer_r"] = max(0.0, float(cfg.get("be_buffer_r", 0.05)))
    cfg["partial_close_pct"] = max(0.0, min(0.9, float(cfg.get("partial_close_pct", 0.5))))
    cfg["daily_loss_limit_r"] = min(-0.5, float(cfg.get("daily_loss_limit_r", -2.0)))
    cfg["count_manual_risk"] = bool(cfg.get("count_manual_risk", False))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return cfg


# ---------------------------------------------------------------------------
# Time & Safety Guardrails (Thai Time UTC+7)
# ---------------------------------------------------------------------------
def to_thai_dt(now_utc: datetime | None = None) -> datetime:
    if now_utc is None:
        return datetime.now(THAI_TZ)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    return now_utc.astimezone(THAI_TZ)


def thai_trading_day_key(now_utc: datetime | None = None) -> str:
    """Trading day resets at 05:00 Thai time (after 03:30 force close & rollover)."""
    th = to_thai_dt(now_utc)
    if th.hour < 5:
        th = th - timedelta(days=1)
    return th.strftime("%Y-%m-%d")


def is_in_force_close_window(now_utc: datetime | None = None) -> bool:
    """True during 03:25..04:05 Thai time -> force close all intraday positions (0% Swap)."""
    th = to_thai_dt(now_utc)
    hm = (th.hour, th.minute)
    return FORCE_CLOSE_START_TH <= hm <= FORCE_CLOSE_END_TH


def is_new_entry_time_allowed(profile: AssetProfile, now_utc: datetime | None = None) -> tuple[bool, str]:
    """Enforce mandatory no-new-entry after 02:30 Thai (for intraday) and session hours."""
    th = to_thai_dt(now_utc)
    trading_dt = th - timedelta(hours=5)  # Friday NY session runs until Sat 04:00 Thai
    if trading_dt.weekday() >= 5 and not profile.weekend_enabled:
        return False, "weekend_closed"

    hm = (th.hour, th.minute)
    # Mandatory intraday cutoff: 02:30..04:59 Thai
    if profile.force_close_eod and (NO_NEW_ENTRY_AFTER_TH <= hm < (5, 0)):
        return False, "after_0230_thai_cutoff"

    # Full-day asset (e.g. H4 Swing with 0..23)
    if profile.session_start_th == 0 and profile.session_end_th == 23:
        return True, "ok"

    start_h = profile.session_start_th
    end_h = profile.session_end_th
    if start_h <= end_h:
        in_sess = start_h <= th.hour <= end_h
    else:
        # Wraps past midnight (e.g., 13:00 -> 02:30)
        in_sess = (th.hour >= start_h) or (th.hour < end_h) or (th.hour == end_h and th.minute < 30)

    if not in_sess:
        return False, f"outside_session_{start_h:02d}_{end_h:02d}_th"
    return True, "ok"


# ---------------------------------------------------------------------------
# Position Sizing & Partial Volume Logic
# ---------------------------------------------------------------------------
def calculate_lot_size(
    equity: float,
    risk_pct: float,
    risk_price: float,
    tick_size: float,
    tick_value: float,
    volume_min: float = 0.01,
    volume_step: float = 0.01,
    volume_max: float = 100.0,
    force_min_lot: bool = True,
    max_risk_usd_cap: float = 0.0,
) -> tuple[float, float, str]:
    """Return (lot, actual_risk_usd, reason). lot == 0.0 means skip trade."""
    if equity <= 0 or risk_price <= 0 or tick_size <= 0 or tick_value <= 0:
        return 0.0, 0.0, "invalid_sizing_inputs"

    usd_per_lot = (risk_price / tick_size) * tick_value
    if usd_per_lot <= 0:
        return 0.0, 0.0, "invalid_usd_per_lot"

    target_usd = equity * (risk_pct / 100.0)
    raw_lot = target_usd / usd_per_lot
    stepped = math.floor(raw_lot / volume_step) * volume_step

    if stepped < volume_min:
        if not force_min_lot:
            return 0.0, round(volume_min * usd_per_lot, 2), "below_min_lot"
        lot = volume_min
    else:
        lot = min(volume_max, stepped)

    lot = round(lot, 2)
    actual_risk_usd = round(lot * usd_per_lot, 2)
    if max_risk_usd_cap > 0.0 and actual_risk_usd > max_risk_usd_cap:
        return 0.0, actual_risk_usd, f"risk_usd_{actual_risk_usd:.2f}_exceeds_cap_{max_risk_usd_cap:.2f}"
    return lot, actual_risk_usd, "ok"


def compute_partial_close_volume(
    current_volume: float,
    partial_pct: float,
    volume_min: float = 0.01,
    volume_step: float = 0.01,
) -> float:
    """Compute partial close volume; returns 0.0 (auto-fallback to BE-only) if split violates volume_min."""
    if partial_pct <= 0.0 or current_volume < 2.0 * volume_min:
        return 0.0
    raw = current_volume * partial_pct
    close_vol = round(math.floor(raw / volume_step) * volume_step, 2)
    rem_vol = round(current_volume - close_vol, 2)
    if close_vol < volume_min or rem_vol < volume_min:
        return 0.0
    return close_vol


# ---------------------------------------------------------------------------
# Strictly Causal Per-Asset Signal Strategies
# ---------------------------------------------------------------------------
def _atr14(h: np.ndarray, l: np.ndarray) -> np.ndarray:
    rng = np.maximum(h - l, 1e-9)
    return pd.Series(rng).rolling(14).mean().values


def _extract_closed_ohlcv(df: pd.DataFrame, assume_last_closed: bool = False) -> pd.DataFrame:
    """Strictly causal guard: drop the currently forming candle unless explicitly closed."""
    if df is None or len(df) == 0:
        return pd.DataFrame()
    return df.copy() if assume_last_closed else df.iloc[:-1].copy()


def _validate_risk_bounds(
    risk: float, spread: float, atr: float, min_atr_mult: float = 0.5, max_atr_mult: float = 3.5
) -> bool:
    if atr <= 0 or not np.isfinite(atr):
        return False
    return max(spread * 1.5, min_atr_mult * atr) <= risk <= max_atr_mult * atr


def detect_h4_pat_signals(df_h4: pd.DataFrame, assume_last_closed: bool = False) -> list[dict[str, Any]]:
    """Strictly causal H4 PAT2 / PAT3-1,2,3 detector (PAT1 explicitly excluded)."""
    closed = _extract_closed_ohlcv(df_h4, assume_last_closed=assume_last_closed)
    if len(closed) < 18:
        return []
    o = closed["open"].values.astype(float)
    h = closed["high"].values.astype(float)
    l = closed["low"].values.astype(float)
    c = closed["close"].values.astype(float)
    t = closed["time"].values.astype(np.int64)
    atr = _atr14(h, l)

    sigs: list[dict[str, Any]] = []
    for i in range(15, len(closed)):
        a = float(atr[i])
        if not np.isfinite(a) or a <= 0:
            continue
        b0 = c[i] - o[i]
        b1 = c[i - 1] - o[i - 1]
        sig_dir = 0
        pat_name = ""
        # PAT2: 2-bar strong engulfing/reversal
        if b1 < 0 and b0 > 0 and c[i] > h[i - 1] and abs(b0) >= 0.45 * a:
            sig_dir, pat_name = 1, "H4_PAT2"
        elif b1 > 0 and b0 < 0 and c[i] < l[i - 1] and abs(b0) >= 0.45 * a:
            sig_dir, pat_name = -1, "H4_PAT2"
        # PAT3: 3-bar reversal breakout
        elif i >= 16 and (c[i - 2] < o[i - 2]) and b0 > 0 and c[i] > max(h[i - 1], h[i - 2]) and abs(b0) >= 0.40 * a:
            sig_dir, pat_name = 1, "H4_PAT3"
        elif i >= 16 and (c[i - 2] > o[i - 2]) and b0 < 0 and c[i] < min(l[i - 1], l[i - 2]) and abs(b0) >= 0.40 * a:
            sig_dir, pat_name = -1, "H4_PAT3"
        if sig_dir != 0:
            sigs.append({
                "ready_t": int(t[i]) + 4 * 3600,
                "dir": sig_dir,
                "pattern": pat_name,
                "zone_hi": float(h[i]),
                "zone_lo": float(l[i]),
                "atr": a,
            })
    return sigs


def eval_prevday_asia_sweep(
    profile: AssetProfile,
    df: pd.DataFrame,
    spread: float,
    df_h4: pd.DataFrame | None = None,
    assume_last_closed: bool = False,
) -> TradeSignal | None:
    """Strategy: Prev-Day / Asia (00:00-06:00 UTC) High-Low Sweep + Reclaim + MSS."""
    closed = _extract_closed_ohlcv(df, assume_last_closed=assume_last_closed)
    if len(closed) < 40:
        return None
    dt = pd.to_datetime(closed["time"], unit="s", utc=True)
    dates = dt.dt.date.values
    hrs = dt.dt.hour.values
    o = closed["open"].values.astype(float)
    h = closed["high"].values.astype(float)
    l = closed["low"].values.astype(float)
    c = closed["close"].values.astype(float)
    t_sec = closed["time"].values.astype(np.int64)
    atr = _atr14(h, l)

    i = len(closed) - 1
    a = float(atr[i])
    cur_date = dates[i]

    # Causal prev-day high/low and current-day Asia (00:00-06:00 UTC) high/low
    prev_mask = dates < cur_date
    levels_hi: list[float] = []
    levels_lo: list[float] = []
    if np.any(prev_mask):
        prev_day = dates[prev_mask][-1]
        pm = dates == prev_day
        levels_hi.append(float(np.max(h[pm])))
        levels_lo.append(float(np.min(l[pm])))
    asia_mask = (dates == cur_date) & (hrs < 6)
    if np.sum(asia_mask) >= 3 and hrs[i] >= 6:
        levels_hi.append(float(np.max(h[asia_mask])))
        levels_lo.append(float(np.min(l[asia_mask])))
    if not levels_hi:
        return None

    side = ""
    if any(l[i - 1] < lv and c[i - 1] > lv for lv in levels_lo) and c[i] > o[i] and c[i] > h[i - 1]:
        side = "BUY"
    elif any(h[i - 1] > lv and c[i - 1] < lv for lv in levels_hi) and c[i] < o[i] and c[i] < l[i - 1]:
        side = "SELL"
    if not side:
        return None

    entry = float(c[i]) + (spread if side == "BUY" else 0.0)
    sl = (min(l[i - 1], l[i]) - profile.sl_atr_mult * a) if side == "BUY" else (max(h[i - 1], h[i]) + profile.sl_atr_mult * a)
    risk = (entry - sl) if side == "BUY" else (sl - entry)
    if not _validate_risk_bounds(risk, spread, a):
        return None
    tp = entry + profile.rr_target * risk * (1 if side == "BUY" else -1)
    return TradeSignal(
        symbol=profile.symbol, timeframe=profile.timeframe, strategy=profile.strategy,
        side=side, bar_time=int(t_sec[i]), entry_price=entry, sl=sl, tp=tp,
        risk_price=risk, atr=a, reason="PrevDay/Asia Liquidity Sweep + Reclaim + MSS",
    )


def eval_liq20_sweep(
    profile: AssetProfile,
    df: pd.DataFrame,
    spread: float,
    df_h4: pd.DataFrame | None = None,
    assume_last_closed: bool = False,
) -> TradeSignal | None:
    """Strategy: 20-bar Structural High/Low Liquidity Sweep + Reclaim + MSS."""
    closed = _extract_closed_ohlcv(df, assume_last_closed=assume_last_closed)
    if len(closed) < 30:
        return None
    o = closed["open"].values.astype(float)
    h = closed["high"].values.astype(float)
    l = closed["low"].values.astype(float)
    c = closed["close"].values.astype(float)
    t_sec = closed["time"].values.astype(np.int64)
    atr = _atr14(h, l)

    i = len(closed) - 1
    a = float(atr[i])
    hi20 = float(np.max(h[i - 21 : i - 1]))
    lo20 = float(np.min(l[i - 21 : i - 1]))

    side = ""
    if l[i - 1] < lo20 and c[i - 1] > lo20 and c[i] > o[i] and c[i] > h[i - 1]:
        side = "BUY"
    elif h[i - 1] > hi20 and c[i - 1] < hi20 and c[i] < o[i] and c[i] < l[i - 1]:
        side = "SELL"
    if not side:
        return None

    entry = float(c[i]) + (spread if side == "BUY" else 0.0)
    sl = (min(l[i - 1], l[i]) - profile.sl_atr_mult * a) if side == "BUY" else (max(h[i - 1], h[i]) + profile.sl_atr_mult * a)
    risk = (entry - sl) if side == "BUY" else (sl - entry)
    if not _validate_risk_bounds(risk, spread, a):
        return None
    tp = entry + profile.rr_target * risk * (1 if side == "BUY" else -1)
    return TradeSignal(
        symbol=profile.symbol, timeframe=profile.timeframe, strategy=profile.strategy,
        side=side, bar_time=int(t_sec[i]), entry_price=entry, sl=sl, tp=tp,
        risk_price=risk, atr=a, reason="20-bar Liquidity Sweep + Reclaim + MSS",
    )


def eval_h4_pat_retest(
    profile: AssetProfile,
    df: pd.DataFrame,
    spread: float,
    df_h4: pd.DataFrame | None = None,
    assume_last_closed: bool = False,
) -> TradeSignal | None:
    """Strategy: H4 PAT2/PAT3 (no PAT1, expiry 1.2xATR) + First Retest + LTF MSS."""
    if df_h4 is None:
        return None
    sigs = detect_h4_pat_signals(df_h4, assume_last_closed=assume_last_closed)
    if not sigs:
        return None
    closed = _extract_closed_ohlcv(df, assume_last_closed=assume_last_closed)
    if len(closed) < 25:
        return None

    o = closed["open"].values.astype(float)
    h = closed["high"].values.astype(float)
    l = closed["low"].values.astype(float)
    c = closed["close"].values.astype(float)
    t_sec = closed["time"].values.astype(np.int64)
    atr = _atr14(h, l)

    i = len(closed) - 1
    cur_t = int(t_sec[i])
    valid_sigs = [s for s in sigs if s["ready_t"] <= cur_t]
    if not valid_sigs:
        return None
    sig = valid_sigs[-1]

    d = sig["dir"]
    zhi, zlo, hatr = sig["zone_hi"], sig["zone_lo"], sig["atr"]
    # Expiry (1.2x H4 ATR) or invalidation check
    if d == 1 and (c[i] > zhi + 1.2 * hatr or c[i] < zlo):
        return None
    if d == -1 and (c[i] < zlo - 1.2 * hatr or c[i] > zhi):
        return None

    in_zone = (l[i - 1] <= zhi and l[i - 1] >= zlo) if d == 1 else (h[i - 1] >= zlo and h[i - 1] <= zhi)
    confirm = (c[i] > o[i] and c[i] > h[i - 1]) if d == 1 else (c[i] < o[i] and c[i] < l[i - 1])
    if not (in_zone and confirm):
        return None

    a = float(atr[i])
    side = "BUY" if d == 1 else "SELL"
    entry = float(c[i]) + (spread if side == "BUY" else 0.0)
    sl = (min(l[i - 1], l[i]) - profile.sl_atr_mult * a) if side == "BUY" else (max(h[i - 1], h[i]) + profile.sl_atr_mult * a)
    risk = (entry - sl) if side == "BUY" else (sl - entry)
    if not _validate_risk_bounds(risk, spread, a):
        return None
    tp = entry + profile.rr_target * risk * d
    return TradeSignal(
        symbol=profile.symbol, timeframe=profile.timeframe, strategy=profile.strategy,
        side=side, bar_time=cur_t, entry_price=entry, sl=sl, tp=tp,
        risk_price=risk, atr=a, reason=f"{sig['pattern']} Retest + {profile.timeframe} MSS",
    )


def eval_wyckoff80_vpoc(
    profile: AssetProfile,
    df: pd.DataFrame,
    spread: float,
    df_h4: pd.DataFrame | None = None,
    assume_last_closed: bool = False,
) -> TradeSignal | None:
    """Strategy (Gold M30): Wyckoff 80% Rule — Prev-Day Value Area Return -> VPOC."""
    closed = _extract_closed_ohlcv(df, assume_last_closed=assume_last_closed)
    if len(closed) < 40:
        return None
    o = closed["open"].values.astype(float)
    h = closed["high"].values.astype(float)
    l = closed["low"].values.astype(float)
    c = closed["close"].values.astype(float)
    v = closed["tick_volume"].values.astype(float) if "tick_volume" in closed.columns else np.ones(len(closed))
    t_sec = closed["time"].values.astype(np.int64)
    days = t_sec // 86400
    atr = _atr14(h, l)

    i = len(closed) - 1
    cur_day = int(days[i])
    prev_days = days[days < cur_day]
    if len(prev_days) < 6:
        return None
    prev_day = int(prev_days[-1])
    pm = days == prev_day
    if np.sum(pm) < 6:
        return None

    # Compute causal prev-day VPOC / VAH / VAL (70% VA)
    ph, pl, pc, pv = h[pm], l[pm], c[pm], v[pm]
    lo, hi = float(np.min(pl)), float(np.max(ph))
    if hi <= lo:
        return None
    bins = 24
    edges = np.linspace(lo, hi, bins + 1)
    mids = 0.5 * (edges[:-1] + edges[1:])
    hist = np.zeros(bins, dtype=float)
    tp_arr = (ph + pl + pc) / 3.0
    b_idx = np.clip(np.searchsorted(edges, tp_arr, side="right") - 1, 0, bins - 1)
    for k in range(len(tp_arr)):
        hist[b_idx[k]] += float(max(pv[k], 1.0))
    poc_i = int(np.argmax(hist))
    target_v = 0.70 * float(hist.sum())
    acc = float(hist[poc_i])
    li, ri = poc_i, poc_i
    while acc < target_v and (li > 0 or ri < bins - 1):
        lv = hist[li - 1] if li > 0 else -1.0
        rv = hist[ri + 1] if ri < bins - 1 else -1.0
        if rv >= lv and ri < bins - 1:
            ri += 1
            acc += hist[ri]
        elif li > 0:
            li -= 1
            acc += hist[li]
        else:
            break
    vpoc, vah, val = float(mids[poc_i]), float(edges[ri + 1]), float(edges[li])

    side = ""
    if c[i - 1] < val and c[i] > val and c[i] < vpoc and c[i] > o[i]:
        side = "BUY"
    elif c[i - 1] > vah and c[i] < vah and c[i] > vpoc and c[i] < o[i]:
        side = "SELL"
    if not side:
        return None

    a = float(atr[i])
    entry = float(c[i]) + (spread if side == "BUY" else 0.0)
    sl = (min(l[i - 1], l[i]) - profile.sl_atr_mult * a) if side == "BUY" else (max(h[i - 1], h[i]) + profile.sl_atr_mult * a)
    risk = (entry - sl) if side == "BUY" else (sl - entry)
    reward = (vpoc - entry) if side == "BUY" else (entry - vpoc)
    if not _validate_risk_bounds(risk, spread, a, min_atr_mult=0.5, max_atr_mult=4.0):
        return None
    if reward / risk < 0.65:
        return None
    return TradeSignal(
        symbol=profile.symbol, timeframe=profile.timeframe, strategy=profile.strategy,
        side=side, bar_time=int(t_sec[i]), entry_price=entry, sl=sl, tp=vpoc,
        risk_price=risk, atr=a, reason="Wyckoff 80% Rule (VA Return -> Prev-Day VPOC)",
    )


def eval_swing_sweep_pat2(
    profile: AssetProfile,
    df: pd.DataFrame,
    spread: float,
    df_h4: pd.DataFrame | None = None,
    assume_last_closed: bool = False,
) -> TradeSignal | None:
    """Strategy (H1/H4 Wider-SL Swing): 20-bar Sweep+Reclaim+MSS or 10-bar Extreme PAT2."""
    closed = _extract_closed_ohlcv(df, assume_last_closed=assume_last_closed)
    if len(closed) < 30:
        return None
    o = closed["open"].values.astype(float)
    h = closed["high"].values.astype(float)
    l = closed["low"].values.astype(float)
    c = closed["close"].values.astype(float)
    t_sec = closed["time"].values.astype(np.int64)
    atr = _atr14(h, l)

    i = len(closed) - 1
    a = float(atr[i])
    if not np.isfinite(a) or a <= 0:
        return None
    hi20 = float(np.max(h[i - 21 : i - 1]))
    lo20 = float(np.min(l[i - 21 : i - 1]))

    side = ""
    reason = ""
    if l[i - 1] < lo20 and c[i - 1] > lo20 and c[i] > o[i] and c[i] > h[i - 1]:
        side, reason = "BUY", "Swing 20-bar Sweep + Reclaim + MSS"
    elif h[i - 1] > hi20 and c[i - 1] < hi20 and c[i] < o[i] and c[i] < l[i - 1]:
        side, reason = "SELL", "Swing 20-bar Sweep + Reclaim + MSS"
    elif l[i - 1] <= float(np.min(l[i - 11 : i])) and c[i - 1] < o[i - 1] and c[i] > o[i] and c[i] > h[i - 1] and (c[i] - o[i]) >= 0.55 * a:
        side, reason = "BUY", "Swing 10-bar Extreme PAT2"
    elif h[i - 1] >= float(np.max(h[i - 11 : i])) and c[i - 1] > o[i - 1] and c[i] < o[i] and c[i] < l[i - 1] and (o[i] - c[i]) >= 0.55 * a:
        side, reason = "SELL", "Swing 10-bar Extreme PAT2"
    if not side:
        return None

    entry = float(c[i]) + (spread if side == "BUY" else 0.0)
    sl = (float(np.min(l[i - 2 : i + 1])) - profile.sl_atr_mult * a) if side == "BUY" else (float(np.max(h[i - 2 : i + 1])) + profile.sl_atr_mult * a)
    risk = (entry - sl) if side == "BUY" else (sl - entry)
    if not _validate_risk_bounds(risk, spread, a, min_atr_mult=0.8, max_atr_mult=4.0):
        return None
    tp = entry + profile.rr_target * risk * (1 if side == "BUY" else -1)
    return TradeSignal(
        symbol=profile.symbol, timeframe=profile.timeframe, strategy=profile.strategy,
        side=side, bar_time=int(t_sec[i]), entry_price=entry, sl=sl, tp=tp,
        risk_price=risk, atr=a, reason=reason,
    )


StrategyFn = Callable[[AssetProfile, pd.DataFrame, float, pd.DataFrame | None, bool], TradeSignal | None]

STRATEGY_REGISTRY: dict[str, StrategyFn] = {
    "PREVDAY_ASIA_SWEEP_MSS": eval_prevday_asia_sweep,
    "LIQ20_SWEEP_MSS": eval_liq20_sweep,
    "H4_PAT_RETEST_MSS": eval_h4_pat_retest,
    "WYCKOFF80_VPOC": eval_wyckoff80_vpoc,
    "SWING_SWEEP_PAT2": eval_swing_sweep_pat2,
}


# ---------------------------------------------------------------------------
# BE Gate Portfolio Controller
# ---------------------------------------------------------------------------
def is_position_at_risk(pos: BotPosition) -> bool:
    """True if position SL has not yet been moved to Breakeven or better."""
    if pos.be_triggered:
        return False
    if pos.side == "BUY":
        return pos.sl <= 0.0 or pos.sl < pos.entry_price
    return pos.sl <= 0.0 or pos.sl > pos.entry_price


class BEGatedPortfolioBot:
    """Multi-Asset BE-Gated Bot supporting DRY_RUN simulation and LIVE MT5 execution."""

    def __init__(
        self,
        config: dict[str, Any] | None = None,
        state_path: Path = BOT_STATE_PATH,
        trades_log_path: Path = BOT_TRADES_LOG_PATH,
    ) -> None:
        self.config: dict[str, Any] = config if config is not None else load_bot_config()
        self.state_path = state_path
        self.trades_log_path = trades_log_path
        self.state: dict[str, Any] = self._load_state()

    def _default_state(self) -> dict[str, Any]:
        return {
            "trading_day": thai_trading_day_key(),
            "daily_realized_r": 0.0,
            "daily_realized_usd": 0.0,
            "daily_halted": False,
            "dry_run_equity": float(self.config.get("dry_run_start_equity", 300.0)),
            "next_dry_ticket": 900001,
            "positions": [],          # list[dict] serialized BotPosition (dry-run ledger)
            "last_bar_time": {},      # symbol -> epoch int of last acted bar
            "last_cycle_iso": "",
            "last_events": [],        # ring buffer of recent status events (max 30)
        }

    def _load_state(self) -> dict[str, Any]:
        st = self._default_state()
        if self.state_path.exists():
            try:
                raw = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    st.update(raw)
            except Exception as exc:
                log.warning("Failed to load bot state: %s", exc)
        return st

    def save_state(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=2, ensure_ascii=False), encoding="utf-8")

    def _record_event(self, msg: str, now_utc: datetime | None = None) -> None:
        ts = to_thai_dt(now_utc).strftime("%Y-%m-%d %H:%M:%S")
        ev = f"[{ts}] {msg}"
        events = list(self.state.get("last_events", []))
        events.append(ev)
        self.state["last_events"] = events[-30:]

    def _append_trade_log(self, rec: dict[str, Any]) -> None:
        self.trades_log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.trades_log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def roll_day_if_needed(self, now_utc: datetime | None = None) -> None:
        today = thai_trading_day_key(now_utc)
        if self.state.get("trading_day") != today:
            self.state["trading_day"] = today
            self.state["daily_realized_r"] = 0.0
            self.state["daily_realized_usd"] = 0.0
            self.state["daily_halted"] = False
            self._record_event(f"New trading day {today}: daily PnL & halt reset", now_utc)

    def get_open_positions(self) -> list[BotPosition]:
        return [BotPosition(**p) for p in self.state.get("positions", [])]

    def _set_open_positions(self, positions: list[BotPosition]) -> None:
        self.state["positions"] = [asdict(p) for p in positions]

    def be_gate_status(self, positions: list[BotPosition] | None = None) -> tuple[str, list[str]]:
        """Return ('LOCKED' | 'UNLOCKED', list of symbols currently holding active risk)."""
        pos_list = positions if positions is not None else self.get_open_positions()
        risky = [p.symbol for p in pos_list if is_position_at_risk(p)]
        return ("LOCKED", risky) if risky else ("UNLOCKED", [])

    def check_daily_loss_halt(self) -> bool:
        limit_r = float(self.config.get("daily_loss_limit_r", -2.0))
        if float(self.state.get("daily_realized_r", 0.0)) <= limit_r:
            self.state["daily_halted"] = True
        return bool(self.state.get("daily_halted", False))

    def _register_realized_pnl(self, r_delta: float, usd_delta: float, now_utc: datetime | None = None) -> None:
        self.state["daily_realized_r"] = round(float(self.state.get("daily_realized_r", 0.0)) + r_delta, 4)
        self.state["daily_realized_usd"] = round(float(self.state.get("daily_realized_usd", 0.0)) + usd_delta, 2)
        if bool(self.config.get("dry_run", True)):
            self.state["dry_run_equity"] = round(float(self.state.get("dry_run_equity", 300.0)) + usd_delta, 2)
        if self.check_daily_loss_halt():
            self._record_event(
                f"DAILY LOSS LIMIT HIT ({self.state['daily_realized_r']:+.2f}R) -> Bot halted for today",
                now_utc,
            )

    def manage_positions_step(
        self,
        quotes: dict[str, tuple[float, float]],
        symbol_specs: dict[str, dict[str, float]],
        now_utc: datetime | None = None,
    ) -> list[str]:
        """Manage open positions: SL/TP check (dry-run), +1.0R Partial+BE unlock, and 03:25 Thai Force Close."""
        actions: list[str] = []
        positions = self.get_open_positions()
        remaining: list[BotPosition] = []
        force_eod_now = is_in_force_close_window(now_utc)
        be_trigger_r = float(self.config.get("be_trigger_r", 1.0))
        be_buffer_r = float(self.config.get("be_buffer_r", 0.05))
        partial_pct = float(self.config.get("partial_close_pct", 0.5))

        for pos in positions:
            if pos.symbol not in quotes:
                remaining.append(pos)
                continue
            bid, ask = quotes[pos.symbol]
            spec = symbol_specs.get(pos.symbol, {})
            v_min = float(spec.get("volume_min", 0.01))
            v_step = float(spec.get("volume_step", 0.01))
            digits = int(spec.get("digits", 3))
            exit_px = bid if pos.side == "BUY" else ask

            # 1) Mandatory EOD Force Close before 03:30 Thai (0% Swap)
            should_eod_close = (
                force_eod_now
                and pos.force_close_eod
                and not (pos.be_triggered and pos.allow_be_runner_overnight)
            )
            if should_eod_close:
                r_mult = ((exit_px - pos.entry_price) / pos.initial_risk_price) if pos.side == "BUY" else ((pos.entry_price - exit_px) / pos.initial_risk_price)
                vol_ratio = pos.volume / max(pos.initial_volume, 1e-9)
                r_real = r_mult * vol_ratio
                usd_real = pos.risk_usd * r_real
                self._register_realized_pnl(r_real, usd_real, now_utc)
                self._append_trade_log({
                    "event": "EOD_FORCE_CLOSE", "symbol": pos.symbol, "ticket": pos.ticket,
                    "side": pos.side, "r": round(r_real, 3), "usd": round(usd_real, 2),
                    "dry_run": pos.is_dry_run, "time_th": to_thai_dt(now_utc).isoformat(),
                })
                msg = f"EOD_FORCE_CLOSE {pos.symbol} #{pos.ticket} ({r_real:+.2f}R / ${usd_real:+.2f})"
                self._record_event(msg, now_utc)
                actions.append(msg)
                continue

            # 2) Dry-run SL/TP exit check (Worst-case SL checked before TP)
            if pos.is_dry_run:
                hit_sl = (bid <= pos.sl) if pos.side == "BUY" else (ask >= pos.sl)
                hit_tp = (bid >= pos.tp) if pos.side == "BUY" else (ask <= pos.tp)
                if hit_sl or hit_tp:
                    fill_px = pos.sl if hit_sl else pos.tp
                    r_mult = ((fill_px - pos.entry_price) / pos.initial_risk_price) if pos.side == "BUY" else ((pos.entry_price - fill_px) / pos.initial_risk_price)
                    vol_ratio = pos.volume / max(pos.initial_volume, 1e-9)
                    r_real = r_mult * vol_ratio
                    usd_real = pos.risk_usd * r_real
                    self._register_realized_pnl(r_real, usd_real, now_utc)
                    ev_type = "SL_HIT" if hit_sl else "TP_HIT"
                    self._append_trade_log({
                        "event": ev_type, "symbol": pos.symbol, "ticket": pos.ticket,
                        "side": pos.side, "r": round(r_real, 3), "usd": round(usd_real, 2),
                        "dry_run": True, "time_th": to_thai_dt(now_utc).isoformat(),
                    })
                    msg = f"{ev_type} {pos.symbol} #{pos.ticket} ({r_real:+.2f}R / ${usd_real:+.2f})"
                    self._record_event(msg, now_utc)
                    actions.append(msg)
                    continue

            # 3) +1.0R BE Gate Trigger -> Partial Close (if >= 2*minLot) + Move SL to BE+buffer
            cur_r = ((exit_px - pos.entry_price) / pos.initial_risk_price) if pos.side == "BUY" else ((pos.entry_price - exit_px) / pos.initial_risk_price)
            if not pos.be_triggered and cur_r >= be_trigger_r:
                part_vol = compute_partial_close_volume(pos.volume, partial_pct, v_min, v_step)
                if part_vol > 0.0:
                    vol_ratio = part_vol / max(pos.initial_volume, 1e-9)
                    r_real = cur_r * vol_ratio
                    usd_real = pos.risk_usd * r_real
                    pos.volume = round(pos.volume - part_vol, 2)
                    pos.partial_done = True
                    self._register_realized_pnl(r_real, usd_real, now_utc)
                    self._append_trade_log({
                        "event": "PARTIAL_CLOSE", "symbol": pos.symbol, "ticket": pos.ticket,
                        "closed_vol": part_vol, "rem_vol": pos.volume,
                        "r": round(r_real, 3), "usd": round(usd_real, 2),
                        "dry_run": pos.is_dry_run, "time_th": to_thai_dt(now_utc).isoformat(),
                    })
                    actions.append(f"PARTIAL_CLOSE {pos.symbol} #{pos.ticket} vol={part_vol} (+{r_real:.2f}R)")

                # Move SL to BE + buffer -> unlocks BE Gate!
                be_sl = (
                    pos.entry_price + be_buffer_r * pos.initial_risk_price
                    if pos.side == "BUY"
                    else pos.entry_price - be_buffer_r * pos.initial_risk_price
                )
                pos.sl = round(be_sl, digits)
                pos.be_triggered = True
                mode_lbl = "PARTIAL+BE" if pos.partial_done else "BE_ONLY_FALLBACK"
                msg = f"{mode_lbl} {pos.symbol} #{pos.ticket} SL->{pos.sl} -> BE_GATE UNLOCKED"
                self._record_event(msg, now_utc)
                actions.append(msg)

            remaining.append(pos)

        self._set_open_positions(remaining)
        return actions

    def evaluate_and_execute(
        self,
        market_data: dict[str, dict[str, Any]],
        now_utc: datetime | None = None,
        live_executor: Callable[[TradeSignal, float, dict[str, float]], dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Run one deterministic bot cycle (purely testable with injected market_data).

        market_data[symbol] = {
            "df": pd.DataFrame (LTF OHLCV),
            "df_h4": pd.DataFrame | None,
            "bid": float, "ask": float,
            "spec": {"volume_min", "volume_step", "volume_max", "tick_size", "tick_value", "digits"},
            "assume_last_closed": bool (optional, default False),
        }
        """
        self.roll_day_if_needed(now_utc)
        self.state["last_cycle_iso"] = to_thai_dt(now_utc).isoformat()

        quotes = {s: (float(d["bid"]), float(d["ask"])) for s, d in market_data.items() if "bid" in d and "ask" in d}
        specs = {s: d.get("spec", {}) for s, d in market_data.items()}
        actions = self.manage_positions_step(quotes, specs, now_utc)

        gate_state, risky_syms = self.be_gate_status()
        halted = self.check_daily_loss_halt()

        opened: list[dict[str, Any]] = []
        skipped: list[dict[str, str]] = []

        if not bool(self.config.get("enabled", False)):
            self.save_state()
            return {"status": "DISABLED", "be_gate": gate_state, "risky_symbols": risky_syms, "actions": actions, "opened": opened, "skipped": skipped}

        if halted:
            self.save_state()
            return {"status": "DAILY_HALTED", "be_gate": gate_state, "risky_symbols": risky_syms, "actions": actions, "opened": opened, "skipped": skipped}

        for raw_prof in self.config.get("assets", []):
            profile = AssetProfile(**raw_prof)
            if not profile.enabled or profile.symbol not in market_data:
                continue

            # Re-check BE Gate before every candidate asset
            gate_state, risky_syms = self.be_gate_status()
            if gate_state == "LOCKED":
                skipped.append({"symbol": profile.symbol, "reason": f"be_gate_locked_by_{','.join(risky_syms)}"})
                continue

            # Avoid opening duplicate symbol if already open
            if any(p.symbol == profile.symbol for p in self.get_open_positions()):
                skipped.append({"symbol": profile.symbol, "reason": "symbol_already_open"})
                continue

            time_ok, time_reason = is_new_entry_time_allowed(profile, now_utc)
            if not time_ok:
                skipped.append({"symbol": profile.symbol, "reason": time_reason})
                continue

            strat_fn = STRATEGY_REGISTRY.get(profile.strategy)
            if strat_fn is None:
                skipped.append({"symbol": profile.symbol, "reason": f"unknown_strategy_{profile.strategy}"})
                continue

            md = market_data[profile.symbol]
            bid, ask = float(md["bid"]), float(md["ask"])
            spread = max(0.0, ask - bid)
            sig = strat_fn(
                profile, md["df"], spread, md.get("df_h4"), bool(md.get("assume_last_closed", False))
            )
            if sig is None:
                continue

            # Prevent duplicate entry on the same closed bar
            last_bt = int(self.state.get("last_bar_time", {}).get(profile.symbol, 0))
            if sig.bar_time <= last_bt:
                skipped.append({"symbol": profile.symbol, "reason": "bar_already_traded"})
                continue

            spec = md.get("spec", {})
            equity = float(self.state.get("dry_run_equity", 300.0)) if bool(self.config.get("dry_run", True)) else float(md.get("equity", 300.0))
            lot, risk_usd, size_reason = calculate_lot_size(
                equity=equity,
                risk_pct=float(self.config.get("risk_pct", 1.0)),
                risk_price=sig.risk_price,
                tick_size=float(spec.get("tick_size", 0.01)),
                tick_value=float(spec.get("tick_value", 1.0)),
                volume_min=float(spec.get("volume_min", 0.01)),
                volume_step=float(spec.get("volume_step", 0.01)),
                volume_max=float(spec.get("volume_max", 100.0)),
                force_min_lot=bool(self.config.get("force_min_lot", True)),
                max_risk_usd_cap=float(self.config.get("max_risk_usd_cap", 0.0)),
            )
            if lot <= 0.0:
                skipped.append({"symbol": profile.symbol, "reason": size_reason})
                continue

            digits = int(spec.get("digits", 3))
            is_dry = bool(self.config.get("dry_run", True))

            if is_dry:
                ticket = int(self.state.get("next_dry_ticket", 900001))
                self.state["next_dry_ticket"] = ticket + 1
                pos = BotPosition(
                    ticket=ticket, symbol=sig.symbol, strategy=sig.strategy, side=sig.side,
                    volume=lot, initial_volume=lot,
                    entry_price=round(sig.entry_price, digits),
                    sl=round(sig.sl, digits), tp=round(sig.tp, digits),
                    initial_risk_price=sig.risk_price, risk_usd=risk_usd,
                    opened_at_iso=to_thai_dt(now_utc).isoformat(),
                    force_close_eod=profile.force_close_eod,
                    allow_be_runner_overnight=profile.allow_be_runner_overnight,
                    is_dry_run=True,
                )
            else:
                if live_executor is None:
                    skipped.append({"symbol": profile.symbol, "reason": "no_live_executor"})
                    continue
                res = live_executor(sig, lot, spec)
                if not res.get("ok"):
                    skipped.append({"symbol": profile.symbol, "reason": f"mt5_error_{res.get('error', 'unknown')}"})
                    continue
                pos = BotPosition(
                    ticket=int(res["order"]), symbol=sig.symbol, strategy=sig.strategy, side=sig.side,
                    volume=lot, initial_volume=lot,
                    entry_price=round(float(res.get("price", sig.entry_price)), digits),
                    sl=round(sig.sl, digits), tp=round(sig.tp, digits),
                    initial_risk_price=sig.risk_price, risk_usd=risk_usd,
                    opened_at_iso=to_thai_dt(now_utc).isoformat(),
                    force_close_eod=profile.force_close_eod,
                    allow_be_runner_overnight=profile.allow_be_runner_overnight,
                    is_dry_run=False,
                )

            cur_positions = self.get_open_positions()
            cur_positions.append(pos)
            self._set_open_positions(cur_positions)
            self.state.setdefault("last_bar_time", {})[profile.symbol] = sig.bar_time

            rec = {
                "event": "OPEN_DRY" if is_dry else "OPEN_LIVE",
                "ticket": pos.ticket, "symbol": pos.symbol, "strategy": pos.strategy,
                "tf": profile.timeframe, "side": pos.side, "volume": pos.volume,
                "entry": pos.entry_price, "sl": pos.sl, "tp": pos.tp,
                "risk_usd": pos.risk_usd, "reason": sig.reason,
                "time_th": pos.opened_at_iso,
            }
            self._append_trade_log(rec)
            msg = f"{rec['event']} {pos.symbol} {pos.side} {pos.volume}L @ {pos.entry_price} (SL={pos.sl} TP={pos.tp} Risk=${pos.risk_usd:.2f}) -> BE_GATE LOCKED"
            self._record_event(msg, now_utc)
            actions.append(msg)
            opened.append(rec)

        gate_state, risky_syms = self.be_gate_status()
        self.save_state()
        return {
            "status": "RUNNING",
            "dry_run": bool(self.config.get("dry_run", True)),
            "be_gate": gate_state,
            "risky_symbols": risky_syms,
            "daily_realized_r": self.state["daily_realized_r"],
            "daily_realized_usd": self.state["daily_realized_usd"],
            "equity": self.state["dry_run_equity"],
            "actions": actions,
            "opened": opened,
            "skipped": skipped,
        }

    def get_dashboard_snapshot(self, now_utc: datetime | None = None) -> dict[str, Any]:
        """Summary payload ready for Dashboard [P1] bot control panel."""
        self.roll_day_if_needed(now_utc)
        gate_state, risky_syms = self.be_gate_status()
        return {
            "enabled": bool(self.config.get("enabled", False)),
            "dry_run": bool(self.config.get("dry_run", True)),
            "magic": int(self.config.get("magic", BOT_MAGIC)),
            "be_gate": gate_state,
            "risky_symbols": risky_syms,
            "daily_halted": self.check_daily_loss_halt(),
            "trading_day": self.state.get("trading_day"),
            "daily_realized_r": float(self.state.get("daily_realized_r", 0.0)),
            "daily_realized_usd": float(self.state.get("daily_realized_usd", 0.0)),
            "dry_run_equity": float(self.state.get("dry_run_equity", 300.0)),
            "partial_close_pct": float(self.config.get("partial_close_pct", 0.5)),
            "risk_pct": float(self.config.get("risk_pct", 1.0)),
            "open_positions": self.state.get("positions", []),
            "assets": self.config.get("assets", []),
            "last_events": self.state.get("last_events", [])[-10:],
            "last_cycle_iso": self.state.get("last_cycle_iso", ""),
        }
