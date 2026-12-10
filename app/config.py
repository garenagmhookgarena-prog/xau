"""Configuration and logging setup for Advanced AI Market Zone Analyzer."""
from __future__ import annotations

import logging
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_CACHE_DIR = ROOT / "cache"
OUTPUT_DIR = ROOT / "outputs"
LOG_DIR = ROOT / "logs"

SYMBOL = "XAUUSDm"
POINT_VALUE = 0.001

TIMEFRAME_BARS: dict[str, int] = {
    "M5": 3000,
    "M15": 2000,
    "M30": 1500,
    "H1": 1500,
    "H4": 1000,
    "D1": 400,
}

TF_SECONDS: dict[str, int] = {
    "M5": 300,
    "M15": 900,
    "M30": 1800,
    "H1": 3600,
    "H4": 14400,
    "D1": 86400,
}

MIN_RECOMMENDED_SCORE = 60.0
MAX_ZONE_ATR_WIDTH = 1.50


def setup_logger(name: str = "mza") -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    fh = logging.FileHandler(LOG_DIR / "analyzer.log", encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger
