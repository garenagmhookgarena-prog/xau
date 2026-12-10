"""XAUUSD research hub package (Zone-Only, causal, research-only).

Modules
-------
core        : data loading (broker-time aware), causal zone scans, statistics
ict         : causal ICT state (OB / OTE / IFVG / Wyckoff) via the app engine
dxy         : real MT5 DXYm -> XAU S/R projection + tick-rule delta check
experiments : experiments 1-6
models      : experiment 7 (adaptive linear vs MLP vs HistGradientBoosting)
report      : Thai markdown report builder
"""

__all__ = ["core", "ict", "dxy", "experiments", "models", "report"]
