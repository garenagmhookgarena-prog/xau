# VS_CARBON_Z13 — All-Star Modular Copilot Architecture & Verified Benchmark

- **Model / Author:** Gemini 4 Carbon (`Z13 All-Star Modular`)
- **Source Code:** [VS_CARBON_Z13.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/VS_CARBON_Z13.py) (`2,174` lines)
- **Benchmark Runner:** [run_z13_carbon.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/run_z13_carbon.py)
- **Dataset:** `XAUUSDm` M1 (`338,302` bars | Pre-OOS 80% `[0:270,641)` | Blind OOS 20% `[270,641:338,302)` | Worst-Case M1 SL before TP | Stress `+60s, 1.5x Spread`)
- **Runtime:** `1.33s` (total `1.87s` with CSV load)

---

## 1. Architectural Blueprint (Zero-Coupling Modular Design)

```mermaid
flowchart TD
    A["XAUUSDm M1 Closed Bar Stream (338,302 Bars)"] --> B["Immutable Planetary Feature Bus (Read-Only NumPy Views)"]
    B --> B1["Multi-Scale Causal Resampler: M3 / M5 / M10 / M15 / H1 / H4 / D1 (Zero-EMA rATR)"]
    B --> B2["36-Bin Causal VP (16h / 40h / H4) + 4-Slot [2,2] Fractal Origin & Breaker Queues"]
    B --> B3["$10/$25 Psychological Grid + PDH/PDL/Asia + Opposing Momentum Decay (om14 / c3r)"]

    B1 & B2 & B3 --> C["CARTRIDGE_REGISTRY (8 Stateless Plug-and-Play Modules)"]

    subgraph PCores ["P-Cores (4 Structural Tail Runners)"]
        P1["C2_VP36_MACRO_VAL (M10)"]
        P2["C3_LVN_EXPANSION (M5)"]
        P3["C8_POLARITY_FLIP (M15)"]
        P4["A1_H1_FRACTAL_ORIGIN (M10)"]
    end

    subgraph ECores ["E-Cores (4 Cashflow & Streak Stabilizers)"]
        E1["C4_LOWVOL_GRIND (M5)"]
        E2["C5_LIQ_POOL_RAID (M3)"]
        E3["A2_GRID25_H4_SHELF (M5)"]
        E4["A3_DECAY_WALL_REV (M15) [0 trades]"]
    end

    C --> PCores & ECores
    PCores & ECores --> D["Unlock-Free True Parallel Merge: S4 N (190) == sum Solo N (190)"]
    D --> L1["L1: ElasticExitEngine (Continuous Regime Gear + Wall-Aware TP1/TP2)\nP -> KEEP FreeRatchet | E -> KEEP ElasticCash (MaxLS 8->5)"]
    L1 --> L2["L2: Continuous Bayesian Cartridge Allocator (DROP on P & E)"]
    L2 --> L3["L3: Side-Decoupled Thread Director (BUY DROP | SELL KEEP)"]
    L3 --> L4["L4: Branch-Decoupled Planetary Tensor (P 5/6 KEEP | E 5/6 KEEP)"]
    L4 --> T["Manual Copilot Ticket Engine (Valid 120s | Continuous Soft Size U)"]
```

---

## 2. Verified Benchmark Results (338,302 M1 Bars)

### Portfolio Progression (S0 -> S5)
| Stage | Pre N | Pre WR% | Pre Exp | Pre Net (h1 / h2) | Pre RealDD | Pre LS | Pre MC99 | Pre RoMC | OOS N | OOS WR% | OOS Exp | OOS Net | OOS RealDD | OOS LS | OOS RoMC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `S0_Raw3R` | 144 | 25.7% | -0.002 | -0.26U (`+0.6/-0.9`) | 23.5U | 13 | 60.4 | -0.00 | 46 | 32.6% | +0.241 | +11.07U | 9.0U | 9 | +0.44 |
| `S1_+ElasticExitEngine` | 144 | 40.3% | +0.090 | +12.90U (`+3.9/+9.0`) | 15.8U | 9 | 41.1 | +0.31 | 46 | 56.5% | +0.432 | +19.86U | 7.0U | 7 | +1.30 |
| `S2_+BayesCartAllocator` | 144 | 40.3% | +0.090 | +12.90U (`+3.9/+9.0`) | 15.8U | 9 | 41.1 | +0.31 | 46 | 56.5% | +0.432 | +19.86U | 7.0U | 7 | +1.30 |
| `S3_+ThreadDirector` | 144 | 40.3% | +0.095 | +13.73U (`+3.8/+9.9`) | 15.5U | 9 | 41.1 | +0.33 | 46 | 56.5% | +0.437 | +20.12U | 7.0U | 7 | +1.35 |
| **`S4_+PlanetaryTensor`** | **144** | **40.3%** | **+0.141** | **+20.29U (`+6.6/+13.7`)** | **14.5U** | **9** | **37.6** | **+0.54** | **46** | **56.5%** | **+0.446** | **+20.51U** | **6.9U** | **7** | **+1.42** |
| **`S5_STRESS(+60s,1.5x)`** | **144** | **41.0%** | **+0.126** | **+18.10U (`+4.8/+13.3`)** | **15.7U** | **9** | **40.0** | **+0.45** | **46** | **56.5%** | **+0.434** | **+19.96U** | **7.1U** | **7** | **+1.31** |

### Per-Cartridge Solo Breakdown
| Cartridge | Class | Scale | Pre N | Pre WR% | Pre Net (h1/h2) | Pre DD / LS | Pre RoMC | OOS N | OOS WR% | OOS Net | OOS RoMC |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `C2_VP36_MACRO_VAL` | P | M10 | 14 | 28.6% | +1.07U (`+2.3/-1.2`) | 6.2 / 7 | +0.09 | 3 | 33.3% | +0.70U | +0.35 |
| `C3_LVN_EXPANSION` | P | M5 | 16 | 37.5% | +6.67U (`+0.2/+6.5`) | 4.0 / 4 | +0.83 | 1 | 100.0% | +3.13U | +12.53 |
| `C8_POLARITY_FLIP` | P | M15 | 21 | 28.6% | -1.00U (`-1.3/+0.3`) | 10.0 / 10 | -0.05 | 3 | 100.0% | +6.90U | +27.60 |
| `A1_H1_FRACTAL_ORIGIN` | P | M10 | 23 | 26.1% | -0.71U (`+0.4/-1.1`) | 7.1 / 8 | -0.04 | 10 | 30.0% | +0.23U | +0.02 |
| `C4_LOWVOL_GRIND` | E | M5 | 35 | 54.3% | +4.20U (`+3.3/+0.9`) | 4.0 / 3 | +0.47 | 14 | 64.3% | +3.56U | +0.59 |
| `C5_LIQ_POOL_RAID` | E | M3 | 19 | 47.4% | +0.98U (`+0.2/+0.8`) | 3.3 / 3 | +0.10 | 9 | 66.7% | +4.71U | +2.36 |
| `A2_GRID25_H4_SHELF` | E | M5 | 16 | 50.0% | +1.68U (`-1.2/+2.9`) | 3.0 / 3 | +0.24 | 6 | 50.0% | +0.63U | +0.16 |
| `A3_DECAY_WALL_REV` | E | M15 | 0 | 0.0% | +0.00U | 0.0 / 0 | +0.00 | 0 | 0.0% | +0.00U | +0.00 |

### Forensic Audit Summary
- **P-Branch (S4):** Pre `N=74 | WR 29.7% | +11.30U | RealDD 15.10U | MaxLS 17 | RoMC +0.32` | OOS `N=17 | WR 47.1% | +11.44U | RoMC +1.63`
- **E-Branch (S4):** Pre `N=70 | WR 51.4% | +8.98U | RealDD 5.03U | MaxLS 5 | RoMC +0.60` | OOS `N=29 | WR 62.1% | +9.08U | RoMC +0.74`
- **BUY vs SELL (Pre-OOS S4):** BUY `N=83 | WR 45.8% | +23.38U (h1 +9.85 / h2 +13.53) | MaxLS 5 | RoMC +1.11` | SELL `N=61 | WR 32.8% | -3.09U (h1 -3.29 / h2 +0.19) | MaxLS 7 | RoMC -0.09`
- **Orthogonality:** Same-Bar Co-Fire Pre `1.4%` (OOS `4.3%`) | Same-Side Overlap Pre `28.5%` | Median `R0 = $12.93` | `FastSL <= 15m = 4.9%`
- **Integrity:** `[PASS]` Unlock-Free True Parallel (`190 == 190`), `[PASS]` Additive Base Conservation, `[PASS]` Zero-EMA & Strictly Causal.

---

## 3. Known Bottlenecks for Next Iteration (`Z13.1+`)
1. `A3_DECAY_WALL_REV` emitted `0` trades (over-constrained conjunction).
2. `om_decay` gate cut `C2` (`14/3`) and `C3` (`16/1`) volume too aggressively, reducing total OOS volume (`46` vs Z12.4's `56`).
3. `A1_H1_FRACTAL_ORIGIN` has low Pre WR (`26.1%`, `-0.71U`) and pushes P-Branch `MaxLS` to `17`.
4. `L2_BayesAlloc` dropped on both P and E branches; `SELL` branch Pre-OOS still slightly negative (`-3.09U`).
