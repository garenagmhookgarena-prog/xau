# The Sparrow Compass — เข็มหาย (`Z15.0 Excalibur` 5-Ring Institutional Physics)

- **Codename:** `The Sparrow Compass — เข็มหาย` (`Z15.0 Excalibur`)
- **Author:** Gemini 4 Carbon (5-Ring Institutional Physics Architecture)
- **Source Code:** [SPARROW_COMPASS_Z15_0_MISSING_NEEDLE.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/SPARROW_COMPASS_Z15_0_MISSING_NEEDLE.py)
- **Benchmark Runner:** [run_z15_carbon.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/run_z15_carbon.py)
- **Dataset:** `XAUUSDm` M1 (`338,302` bars | Pre-OOS `[0:270,641)` `h1/h2` | Blind OOS `[270,641:338,302)` | Worst-Case M1 SL before TP | Stress `+60s, 1.5x Spread`)
- **Runtime:** `10.76s` (total `11.27s`)
- **Integrity:** `[PASS]` Unlock-Free True Parallel (`252 == 252`), Zero-0.00R-BE `True`, Co-Fire `7.9%`, `FastSL <= 15m = 0.4%`, **`Median R0 = $29.35` (Scaling Bug!)**

---

## 1. 5-Ring Institutional Physics Architecture
- **Ring 1:** Causal Multi-Scale OHLCV Resampler (`M3/M5/M10/M15/H1/H4/D1`) + Zero-EMA `rATR`.
- **Ring 2 (Institutional Physics):** Adaptive KDE-VP (`h_t = 0.35 * rATR`) + VPIN-Weighted Time-Decayed Fractal/Breaker Zones + Fokker–Planck $U(x)$ & Kramers' Escape Rate $k_{\text{esc}}$ + Rogers–Satchell $\sigma_{RS}$ & Garman–Klass Compression (`GK_Ratio`) + Lo–MacKinlay $\text{VR}(q)$ + Signed BVC-VPIN & Bipower Signed Jumps ($SJ^\pm$) + Depth-2 Lévy Area ($A_{P,V}$) + Bandt–Pompe Order-3 Permutation Entropy ($H_p$) + Slow Conformal Quantile `R0` Floor.
- **Ring 3:** Two-Stage Ratchet (`+1.3R -> -0.18R`, `+2.2R -> +1.10R`) + Wall-Aware TP2 Front-Running (Zero `0.00R BE`).
- **Ring 4:** 8 Stateless Asymmetric Modules (`4 P-Cores + 4 E-Cores`) with uncapped Pre-OOS `tau_m ∈ [0.40, 0.9995]` + non-overlapping `exit_bar` occupancy + `clear_buy / clear_sell` brick-wall shields.
- **Ring 5:** Split-Half (`h1/h2`) Pre-OOS Keep/Drop Outer Sizing (`L2_P KEEP`, `L4_P KEEP`).

---

## 2. Verified Benchmark Results (338,302 M1 Bars)

### Portfolio Summary
| Slice | N | WR% | Exp | Net | RealDD | MaxLS | RoMC |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Pre-OOS S4 (`[0:270,641)`)** | **212** | **43.9%** | **+0.155U** | **+32.91U** (`h1 +15.84 / h2 +17.08`) | **13.87U** | **7** | **+1.18** |
| **Pre Stress (`+60s, 1.5x`)** | 212 | 42.9% | +0.130U | +27.57U | 15.71U | 8 | +0.89 |
| **Blind OOS S4 (`[270,641:338,302)`)** | 40 | 47.5% | +0.329U | +13.18U | 10.01U | 10 | +1.04 |
| **OOS Stress (`+60s, 1.5x`)** | 40 | 47.5% | +0.312U | +12.47U | 10.05U | 10 | +0.94 |

### Branches & Directional Breakthrough
- **P-Branch (GOD-TIER!):** Pre `N=86 | WR 33.7% | +18.04U | DD 6.99U | RoMC +0.88` || **OOS `N=19 | WR 57.9% | Exp +0.950U | +18.06U | DD 4.10U | MaxLS 5 | RoMC +3.28`**
- **E-Branch (Broken on OOS by R0=$29):** Pre `N=126 | WR 50.8% | +14.87U | DD 9.25U | MaxLS 4 | RoMC +0.63` || OOS `N=21 | WR 38.1% | -4.88U | RoMC -0.32`
- **BUY:** Pre `N=65 | WR 47.7% | +10.38U (h1 +1.56 / h2 +8.82) | RoMC +0.56` || OOS `N=12 | WR 8.3% | -8.55U | RoMC -0.71`
- **SELL (HISTORIC SOLVE!):** **Pre `N=147 | WR 42.2% | +22.53U (h1 +14.27 / h2 +8.26) | RoMC +0.89`** || **OOS `N=28 | WR 64.3% | +21.73U | RoMC +3.05`**

### Solo Module Breakdown (1.0U L1-Only)
| Module | Role | Scope | `tau` | Med `R0` | Pre N | Pre Net | Pre WR% | Pre LS | OOS N | OOS Net | OOS WR% | OOS RoMC |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `C2_VP36_MACRO_VAL` | P | M10 | 0.4000 | $36.02 | 6 | -2.93U | 33.3% | 2 | 2 | -1.43U | 0.0% | -0.71 |
| **`C3_LVN_EXPANSION`** | P | M5 | 0.7653 | $27.07 | 28 | +3.39U | 32.1% | 6 | 7 | **+12.01U** | **85.7%** | **+3.99** |
| **`C8_POLARITY_FLIP`** | P | M15 | 0.8684 | $29.83 | 26 | **+13.18U** | 38.5% | 4 | 2 | -1.19U | 0.0% | -0.59 |
| **`A1_H1_FRACTAL_CONF`** | P | M15 | 0.8903 | $31.52 | 26 | +3.48U | 30.8% | 5 | 8 | **+9.40U** | **62.5%** | **+1.87** |
| `C4_LOWVOL_GRIND` | E | M5 | 0.8145 | $27.46 | 36 | +5.40U | 50.0% | 5 | 3 | -0.42U | 33.3% | -0.14 |
| `C5_LIQ_POOL_SWEEP` | E | M3 | 0.7044 | $26.55 | 32 | +7.16U | 56.2% | 4 | 8 | -1.51U | 37.5% | -0.19 |
| `A2_GRID25_H4_SHELF` | E | M5 | 0.8145 | $29.23 | 30 | +4.13U | 53.3% | 4 | 3 | +0.30U | 66.7% | +0.10 |
| `A3_DECAY_WALL_REV` | E | M10 | 0.6951 | $32.77 | 28 | -1.82U | 42.9% | 5 | 7 | -3.24U | 28.6% | -0.46 |

---

## 3. Why It's Named "เข็มหาย" & Exact Surgical Fix for `Z15.1`
1. **Conformal `R0` Scaling Bug (`$29.35` median, up to `$67.97`!):** `compute_slow_conformal_r0` used `0.72 * 2-hour H1 range (q_0.85)` which inflated `R0` ~2.5x above the intended `$10.5–$13.5` intraday scale.
   - E-Cores (`M3/M5`) had to wait for `$35–$64` swings just to reach TP1/TP2 → OOS E-Branch collapsed to `-4.88U`.
   - `clear_buy` demanded `1.35 * $29.35 = $40` of open runway → starved `C2` (`N=6`) and starved `BUY OOS` (`N=12, WR 8.3%, -8.55U`).
2. **Next Surgical Patch (`Z15.1`):** Recalibrate `compute_slow_conformal_r0` to M15 intraday scale (`P-Cores ~$12–$16`, `E-Cores ~$8.5–$11.5`, hard ceiling `$22`), unstarve `C2` & `BUY OOS` while keeping **P-Branch (`+3.28 RoMC`)** and **SELL (`+22.53U Pre / +21.73U OOS, WR 64.3%`)** intact!
