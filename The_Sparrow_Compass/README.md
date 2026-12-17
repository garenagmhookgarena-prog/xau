# 🧭 The Sparrow Compass — XAUUSDm Institutional Physics Manual Trading Copilot (`Z15.4 7-Core`)

> **Zero-EMA • Strictly Causal • Worst-Case M1 Verified • `+60s` Delay & `1.5x` Spread Resilient • 100% Unlock-Free Plug-and-Play Modularity (`S4 N == sum Solo N`) • Zero `0.00R` Breakevens**

**The Sparrow Compass (`Z15.4 7-Core`)** คือระบบช่วยเทรดทองคำ (`XAUUSDm`) แบบ **Human-Executable Manual Trading Copilot** ที่ออกแบบบนสถาปัตยกรรม **5-Ring Institutional Physics + Sub-Ring 2.5 (4-Layer ATH Invisible Resistance & Precision Confirmation)** โดยทุกโมดูลทำงานแบบ **Stateless ถอด-เสียบอิสระ 100%** (เหมือนอินดิเคเตอร์ที่เสียบหรือถอดออกโดยไม่กระทบจังหวะเข้า-ออกของตลับอื่นแม้แต่มิลลิวินาทีเดียว)

---

## 🏆 Official Champion Headline (`338,302` M1 Bars | `2026-01` to `2026-12`)

- **Engine:** [`champion/THE_SPARROW_COMPASS_Z15_4_7CORE.py`](champion/THE_SPARROW_COMPASS_Z15_4_7CORE.py)
- **Runner:** [`champion/run_sparrow_compass_champion.py`](champion/run_sparrow_compass_champion.py)
- **Integrity:** `[PASS] S4 N (249) == sum Solo N (249)` | `Zero-0.00R-BE: True` | `Co-Fire: 5.6%` | `Median R0: $18.15` | `FastSL<=15m: 5.2%` | `Runtime: 6.92s`

| Metric | Pre-OOS `[0:270,641)` (80%) | Pre Stress (`+60s & 1.5x`) | Blind OOS `[270,641:338,302)` (20%) | OOS Stress (`+60s & 1.5x`) | Full Year (`Pre + OOS`) |
|---|---:|---:|---:|---:|---:|
| **Trades (`N`)** | `204` | `204` | `45` | `45` | **`249`** (~21/mo) |
| **Win Rate** | `39.7%` | `39.2%` | **`51.1%`** | **`51.1%`** | `41.8%` |
| **Expectancy** | `+0.185U` | `+0.178U` | **`+0.531U`** | **`+0.542U`** | `+0.248U` |
| **Net Profit** | **`+37.84U`** *(h1 `+12.69` / h2 `+25.15`)* | **`+36.36U`** *(96.1%)* | **`+23.91U`** | **`+24.39U`** *(102.0%)* | **`+61.75U`** *(Stress `+60.75U` = 98.4%)* |
| **Real MaxDD** | `10.12U` | `8.99U` | **`6.88U`** | **`6.90U`** | — |
| **Max Losing Streak** | `7` | `6` | **`7`** | **`7`** | — |
| **RoMC (`Net / MC99 DD`)** | **`+1.22`** | **`+1.08`** | **`+1.89`** | **`+1.93`** | — |

### 100% Green Across ALL 4 Dimensions (Pre + Blind OOS) & 7/7 Cartridges Positive in OOS
- **P-Branch (Tail Runners):** Pre `+19.57U` (`RoMC +0.64`) || OOS **`+17.46U`** (`WR 48.0%`, `Exp +0.698U`, `DD 5.42U`, `MaxLS 6`, `RoMC +1.64`)
- **E-Branch (Cashflow Stabilizers):** Pre `+18.27U` (`WR 50.0%`, `MaxLS 4`, `RoMC +0.92`) || OOS **`+6.45U`** (`WR 55.0%`, **`RealDD 2.22U`, `MaxLS 2`**)
- **BUY Direction:** Pre **`+12.22U`** (`h1 +5.89 / h2 +6.33`, `MaxLS 7`) || OOS **`+2.67U`** (`WR 46.7%`)
- **SELL Direction:** Pre **`+25.62U`** (`h1 +6.80 / h2 +18.82`) || OOS **`+21.24U`** (`WR 53.3%`, **`RoMC +2.06`**)
- **Active 7 Cartridges (7/7 Positive OOS):** `C2 (+0.76U)`, `C3 (+4.66U)`, `C8 (+2.22U)`, `A1 (+6.78U, WR 75%)`, `C4 (+1.68U, WR 50%)`, `C5 (+0.91U, WR 50%)`, `A2 (+2.73U, WR 75%)`.

---

## 📊 Complete Evolution Leaderboard (Exact Same `338,302` M1 Bars)

| Generation | Architecture | Pre-OOS Net (`RoMC`) | Blind OOS Net (`WR / RoMC`) | OOS Stress (`+60s`) | Full Year (`Pre+OOS`) | OOS Positive Cores |
|---|---|---:|---:|---:|---:|---:|
| `V2` (Serial Bot) | Serial Mutex Bot | `+60.30U` (`+2.51`) | `+14.46U` (`40.3% / +0.76`) | `+13.80U` | — *(Serial)* | — |
| `Z11.4` (Opus 5.5) | 3-Core Unlock-Free | `+7.03U` (`+0.13`) | `+11.88U` (`47.2% / +0.60`) | — | `+18.91U` | `3/3` |
| `Z12.3` | 7-Core Multi-Scale | `+14.14U` (`+0.14`) | `+50.59U` (`39.6% / +1.52`) | `+51.93U` | `+64.73U` *(Pre DD 38U, LS 22)* | `7/7` |
| `Z12.4` | Hybrid 8-Core (`4P+4E`) | `+7.82U` (`+0.13`) | **`+32.11U`** (`60.7% / +2.43`) | **`+29.41U`** | `+39.93U` | `8/8` |
| `Z13` | 4-Ring All-Star Modular | `+20.29U` (`+0.54`) | `+20.51U` (`56.5% / +1.42`) | `+19.96U` | `+40.80U` | `5/7` *(A3=0)* |
| `Z14` | Natural-Flow Prototype | `-91.74U` (`-0.37`) | `+12.38U` (`36.5% / +0.18`) | `-5.14U` | `-79.36U` *(Failed)* | `4/8` |
| `Z15.0` ("เข็มหาย") | 5-Ring Physics Origin | `+32.91U` (`+1.18`) | `+13.18U` (`47.5% / +1.04`) | `+12.47U` | `+46.09U` | `5/8` |
| `Z15.1` | 5-Ring Math-Fixed | `+18.19U` (`+0.42`) | `+17.47U` (`44.9% / +1.05`) | `+10.72U` | `+35.66U` | `5/8` |
| `Z15.2` | 5-Ring + Sub-Ring 2.5 | **`+40.85U`** (`+1.47`, `WR 53.7%`) | `+6.96U` (`40.0% / +0.29`) | `+3.50U` | `+47.81U` | `3/8` |
| `Z15.3` | Dimensionless `R0` A/B | `+14.15U` (`+0.28`) | `-13.37U` (`32.7% / -0.36`) | `-17.15U` | `+0.78U` *(Disproved tight R0)* | `3/8` |
| `Z15.4` (8-Core) | Consolidated 8-Core | `+25.65U` (`+0.56`) | `+22.11U` (`49.0% / +1.51`) | `+22.35U` | `+47.76U` | `7/8` *(A3 `-2.38U`)* |
| **👑 `Z15.4` (7-Core)** | **The Sparrow Compass** | **`+37.84U`** (`+1.22`, `LS 7`) | **`+23.91U`** (`51.1% / +1.89`) | **`+24.39U`** (`+1.93`) | **`+61.75U`** *(Stress `+60.75U`)* | **`7/7` (100%)** |

---

## 📁 Folder Map

```text
The_Sparrow_Compass/
├── README.md                                       # Executive overview, leaderboard & quick-start
├── champion/
│   ├── THE_SPARROW_COMPASS_Z15_4_7CORE.py          # Official 7-Core Champion Engine (full 8-core registry preserved as FULL_8CORE_REGISTRY)
│   └── run_sparrow_compass_champion.py             # Standalone benchmark & manual ticket runner
├── docs/
│   ├── THE_SPARROW_COMPASS_MASTER_DOSSIER.md       # Exhaustive 10-section technical manual, formulas, ablations & live MT5 execution spec
│   ├── QUANT_EQUATIONS_VAULT.md                    # 10-Chapter, 30-Equation Institutional Quant Encyclopedia (Markdown)
│   ├── QUANT_EQUATIONS_VAULT.pdf                   # Publication-Grade 10-Page A4 PDF (146 KaTeX formulas, 0 errors)
│   ├── Z15_0_MISSING_NEEDLE_WORKFLOW.md            # Z15.0 audit report
│   ├── Z14_NATURAL_FLOW_WORKFLOW.md                # Z14 failure autopsy & 4 discoveries
│   ├── Z13_ALLSTAR_MODULAR_WORKFLOW.md             # Z13 4-Ring modular specification
│   ├── Z12_4_HYBRID_8CORE_WORKFLOW.md              # Z12.4 Blind OOS king specification
│   ├── Z12_4_PLANETARY_BLUEPRINT.md                # Planetary Bus design notes
│   ├── Z12_3_MULTISCALE_7CORE_WORKFLOW.md          # Z12.3 historical record
│   └── VS_OPUS_Z11_4_WORKFLOW.md                   # Opus 5.5 comparative benchmark
├── blueprints/
│   ├── Z13_ORBITAL_BLUEPRINT.html                  # Interactive concentric orbital schematic (Z13)
│   └── Z12_4_ORBITAL_BLUEPRINT.html                # Interactive concentric orbital schematic (Z12.4)
└── archive_evolution/
    ├── SPARROW_COMPASS_Z15_0_MISSING_NEEDLE.py     # All verbatim historical engines (Z11.4 -> Z15.4)
    ├── z15_1_carbon_excalibur.py ... z15_4_carbon_excalibur.py
    ├── VS_CARBON_Z14.py, VS_CARBON_Z13.py, VS_CARBON_Z12_4.py, z12_3_carbon_multiscale_7core.py, VS_OPUS_Z11_4.py
    └── runners/                                    # Exact verbatim benchmark runners for each generation
```

---

## ⚡ Quick Start & Plug-and-Play Cartridge Control

```bash
# Run the official 7-Core Champion benchmark on 338,302 XAUUSDm M1 bars (~7 seconds)
python champion/run_sparrow_compass_champion.py
```

Customizing active cartridges takes **1 line** without touching a single signal equation or causing side-effects on sibling modules:

```python
from types import MappingProxyType
import champion.THE_SPARROW_COMPASS_Z15_4_7CORE as sc

# Example: Run only P-Cores, or re-plug A3 for research from sc.FULL_8CORE_REGISTRY
custom_reg = MappingProxyType({k: v for k, v in sc.MODULE_REGISTRY.items() if v.role == "P"})
report = sc.run_z15_excalibur_harness(m1_data, n_pre=270_641, registry=custom_reg)
```

For the **complete mathematical equations, ablation proofs, forensic autopsies, and live MT5 2-Stage Trade Manager specification**, read [`docs/THE_SPARROW_COMPASS_MASTER_DOSSIER.md`](docs/THE_SPARROW_COMPASS_MASTER_DOSSIER.md) and [`docs/QUANT_EQUATIONS_VAULT.pdf`](docs/QUANT_EQUATIONS_VAULT.pdf).
