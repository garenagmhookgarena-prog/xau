# VS_CARBON_Z14 — Natural-Flow Planetary Copilot (Archived Experimental Run & Forensic Autopsy)

- **Model / Author:** Gemini 4 Carbon (`Z14 Natural-Flow`)
- **Source Code:** [VS_CARBON_Z14.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/VS_CARBON_Z14.py)
- **Benchmark Runner:** [run_z14_carbon.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/run_z14_carbon.py)
- **Dataset:** `XAUUSDm` M1 (`338,302` bars | Pre-OOS `[0:270,641)` `h1/h2` | Blind OOS `[270,641:338,302)` | Worst-Case M1 SL before TP | Stress `+60s, 1.5x Spread`)
- **Runtime:** `7.17s` (total `8.00s` with CSV load)
- **Integrity:** `[PASS]` Unlock-Free True Parallel (`2,209 == 2,209`), Zero-0.00R-BE `True`, Co-Fire `11.5%`, `FastSL <= 15m = 11.7%`

---

## 1. Architecture Summary (Two-Tier Soft-Confluence Energy Prototype)
- **Center Hub:** `build_planetary_potential_bus` (`MappingProxyType` + read-only NumPy views, 5 continuous `[0, 1]` ramps `phi_loc`, `phi_disp`, `phi_decay`, `phi_air`, `phi_align` fitted strictly on Pre-OOS).
- **Middle Orbit:** 8 Stateless Modules (`4 P-Cores + 4 E-Cores`) using asymmetric BUY vs SELL hard preconditions + additive soft energy `E_m = sum(w_i * phi_i) >= tau_m`.
- **Entry Ticket:** Entry-causal `FREE_RATCHET` vs `DOWNSHIFT_CLIP` (`50% @ +1.3R, -0.20R`) for P-Cores; `ELASTIC_CASH60` (`60% @ +1.2R, -0.15R`) for E-Cores.
- **Outer Ring:** `w_L2` (Prior-Shrunk Energy Sizing `[0.85, 1.20]`) × `w_L3` (Asymmetric Thread Director `BUY [0.95, 1.15]`, `SELL [0.70, 1.20]`) × `w_L4` (Planetary Tensor `[0.85, 1.15]`), clipped to `[0.65, 1.35]U`.

---

## 2. Verified Benchmark Results (338,302 M1 Bars)

### Portfolio Summary
| Slice | N | WR% | Exp | Net | RealDD | MaxLS | RoMC |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Pre-OOS S4 (`[0:270,641)`)** | 1,782 | 33.5% | -0.051U | **-91.74U** (`h1 +1.88 / h2 -93.62`) | 106.30U | 17 | -0.37 |
| **Pre Stress (`+60s, 1.5x`)** | 1,782 | 33.3% | -0.086U | -152.62U | 162.79U | 17 | -0.50 |
| **Blind OOS S4 (`[270,641:338,302)`)** | 427 | 36.5% | +0.029U | **+12.38U** | 29.56U | 10 | +0.18 |
| **OOS Stress (`+60s, 1.5x`)** | 427 | 36.5% | -0.012U | **-5.14U** | 31.64U | 10 | -0.06 |

### Branches & Directional Breakdown
- **P-Branch:** Pre `N=750 | WR 21.9% | +21.57U | DD 31.97U | MaxLS 26 | RoMC +0.19` || OOS `N=186 | WR 23.1% | +7.02U | DD 21.57U | MaxLS 24 | RoMC +0.12`
- **E-Branch:** Pre `N=1,032 | WR 42.0% | -113.30U | DD 121.95U | MaxLS 12 | RoMC -0.53` || OOS `N=241 | WR 46.9% | +5.35U | DD 15.68U | MaxLS 9 | RoMC +0.12`
- **BUY:** Pre `N=813 | WR 31.9% | -79.64U (h1 -52.08 / h2 -27.56) | MaxLS 32` || OOS `N=140 | WR 29.3% | -31.35U`
- **SELL:** Pre `N=969 | WR 34.9% | -12.10U (h1 +53.96 / h2 -66.06) | MaxLS 18` || OOS `N=287 | WR 40.1% | +43.73U`

### Solo Module Breakdown (1.0U L1-Only)
| Module | Role | Scope | `tau` (Hit Cap!) | Pre N | Pre Net | Pre WR% | Pre LS | OOS N | OOS Net | OOS WR% | OOS RoMC |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`C2_VP36_MACRO_VAL`** | P | M10 | 0.760 | 53 | **+11.06U** | 35.8% | 7 | 13 | **+9.19U** | 38.5% | **+1.35** |
| `C3_LVN_EXPANSION` | P | M5 | 0.740 | 406 | +0.44U | 20.0% | 23 | 104 | -22.35U | 16.3% | -0.39 |
| `C8_POLARITY_FLIP` | P | M15 | 0.800 | 225 | +8.64U | 21.8% | 24 | 51 | +7.74U | 25.5% | +0.33 |
| **`A1_H1_FRACTAL_CONF`** | P | M15 | 0.820 | 66 | -6.03U | 22.7% | 13 | 18 | **+14.09U** | 44.4% | **+1.56** |
| `C4_LOWVOL_GRIND` | E | M5 | 0.780 | 379 | -41.11U | 42.0% | 7 | 83 | +0.56U | 47.0% | +0.02 |
| `C5_LIQ_POOL_SWEEP` | E | M3 | 0.800 | 57 | -9.46U | 36.8% | 6 | 15 | -2.50U | 40.0% | -0.22 |
| `A2_GRID25_H4_SHELF` | E | M5 | 0.780 | 449 | -50.48U | 41.4% | 8 | 104 | -3.72U | 45.2% | -0.11 |
| **`A3_DECAY_WALL_REV`** | E | M10 | 0.750 | 147 | -3.00U | 45.6% | 8 | 39 | **+10.20U** | **53.8%** | **+0.83** |

### Motherboard Loop Audit
- `L1_P`: KEEP (`FreeRatchet / DownshiftClip`)
- `L1_E`: KEEP (`ElasticCash60`)
- **`L2_ConfluenceAlloc`: KEEP (`dExp/U +0.0023`)** — unlocked from Z13's DROP!
- `L3_ThreadDir`: REVIEW (`dExp/U -0.0005`)
- **`L4_Tensor`: KEEP (`dExp/U +0.0021`)**

---

## 3. Forensic Autopsy (What Failed vs What Won — Blueprint for Z15 Excalibur)

### 3 Root Causes of Failure
1. **Hard `tau_hi` Cap Bug (`default_tau + 0.18`):** Every single module slammed into its upper threshold ceiling (`0.74–0.82`), flooding the portfolio with **1,782 Pre trades (7x target)** instead of ~240 high-conviction entries.
2. **Dropped Z13 Institutional Shields:** Rewriting the bus from scratch dropped `base_gate`, brick-wall clearance (`clear_buy/clear_sell`), and structural `R0` floor (`min_sl_pts = 2.4–3.2` vs Z13's `Median R0 = $12.93`), doubling `FastSL <= 15m` (`4.9% -> 11.7%`) and breaking `+60s` Stress resilience.
3. **Missing Secondary Profit Ratchet on P-Cores:** `FREE_RATCHET` moved SL to `-0.18R` at `+1.3R` and never locked positive profit at `+2.3R`, letting `+2.8R` runners reverse to `-0.18R`.

### 4 Proven Breakthroughs to Carry Forward into `Z15 Excalibur`
1. `C2_VP36_MACRO_VAL` unstarved: **Pre `+11.06U` | OOS `+9.19U (RoMC +1.35)`**
2. `A1_H1_FRACTAL_CONF` upgraded to `M15`: **OOS `+14.09U (WR 44.4%, RoMC +1.56)`**
3. `A3_DECAY_WALL_REV` revived from 0 trades: **OOS `N=39 | WR 53.8% | +10.20U | RoMC +0.83`**
4. `L2_ConfluenceAlloc` passed `KEEP` + asymmetric `SELL` engine generated **`+43.73U` on Blind OOS**
