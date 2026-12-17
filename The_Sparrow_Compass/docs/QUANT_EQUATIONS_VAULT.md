# Institutional Quantitative Equations Vault (Zero-EMA, Strictly Causal, OHLCV-Ready)

คลังสมการคณิตศาสตร์การเงินและฟิสิกส์ตลาดระดับสถาบัน (arXiv `q-fin.TR / q-fin.MF / cond-mat.stat-mech`, *Quantitative Finance*, *Annals of Applied Probability*) ที่คำนวณได้จากแท่ง **OHLCV M1+** โดยตรง ไม่ต้องใช้ EMA และไม่เกิด Lookahead Leakage

---

## หมวดที่ 1: โครงสร้างจุลภาคและความผันผวน (Microstructure & Volatility Physics)

### 1. Bulk Volume Classification (BVC) & VPIN — *Easley, López de Prado & O'Hara*
แยกวอลุ่มแท่ง OHLCV ออกเป็น **แรงซื้อสถาบัน ($V_\tau^B$)** และ **แรงขายสถาบัน ($V_\tau^S$)** โดยไม่ต้องมีข้อมูล Tick L2 แล้ววัดความเข้มข้นของ Order-Flow Toxicity:
$$V_\tau^B = V_\tau \cdot Z\left(\frac{\Delta P_\tau}{\sigma_{\Delta P}}\right), \qquad V_\tau^S = V_\tau - V_\tau^B, \qquad \text{VPIN} = \frac{\sum_{i=1}^{n} |V_{i,b} - V_{i,s}|}{n \cdot V} \in [0, 1]$$
- **จุดใช้ในระบบ:** แยกการทะลุจริงจากแรงขาย/ซื้อวงใน (Toxic Flow) ออกจากไส้หลอกรายย่อย — ใช้ยกระดับฟิสิกส์ขา `SELL` Breakdown และ `phi_decay`

### 2. Rogers-Satchell ($\sigma_{RS}^2$) & Yang-Zhang ($\sigma_{YZ}^2$) — *Drift-Independent Volatility*
วัดเนื้อความผันผวนบริสุทธิ์แบบ **ตัดแรงเทรนด์ออก (Drift-Independent)** ไม่ปนกันเหมือน True Range / ATR:
$$\sigma_{RS}^2 = \ln\left(\frac{H_t}{C_t}\right)\ln\left(\frac{H_t}{O_t}\right) + \ln\left(\frac{L_t}{C_t}\right)\ln\left(\frac{L_t}{O_t}\right)$$
$$\sigma_{YZ}^2 = \sigma_o^2 + k\sigma_c^2 + (1-k)\sigma_{RS}^2, \qquad k = \frac{0.34}{1.34 + \frac{N+1}{N-1}}$$
- **จุดใช้ในระบบ:** สร้างเกียร์ `g_exp` (`Drift / sigma_RS`) แยกเทรนด์สะอาด (`P-Core FreeRatchet`) ออกจากตลาดสวิงมั่ว (`Downshift Clip`)

### 3. Permutation Entropy ($H_p$) — *Bandt-Pompe Symbolic Complexity*
วัดระดับ **ความเป็นระเบียบ vs ความสุ่มมั่ว** จากลำดับแพทเทิร์นของราคา/ความผันผวนแบบ Non-Parametric:
$$H_p(m) = -\frac{1}{\ln(m!)} \sum_{g} p(\pi_g) \ln p(\pi_g) \in [0, 1]$$
- **จุดใช้ในระบบ:** $H_p \to 0$ (เป็นระเบียบ) เพิ่มขนาดไม้ P-Core | $H_p \to 1$ (ตลาดมั่ว) ลดขนาดไม้แบบนุ่มนวล (`w ∝ 1/H_p`) โดยไม่ล็อกไม้

### 4. Rough Volatility Local Hurst ($H$) & Hawkes Branching Ratio ($n^*$) — *Gatheral, Jaisson & Rosenbaum*
ความผันผวนระหว่างวันมีลักษณะหยาบ ($H \approx 0.1$) วัดผ่าน $q$-th order structure function ของ log-volatility และเกิดจากการกระตุ้นลูกโซ่ของบอท/Stop-Run ตามกระบวนการ Hawkes:
$$m(q, \Delta) = \frac{1}{N}\sum_{k=1}^{N}\left|\ln\sigma_{k\Delta} - \ln\sigma_{(k-1)\Delta}\right|^q \propto \Delta^{qH}$$
$$\lambda(t) = \mu + \int_0^t \phi(t - s)\, dN_s, \qquad n^* = \int_0^\infty \phi(u)\, du \in [0, 1)$$
- **$n^*$ ต่ำ (Exogenous Shock):** ข่าวมาโครจริง — ห้ามสวน
- **$n^* \to 1$ (Endogenous Cascade):** ลูกโซ่กวาด Stop-Loss ภายใน — รอหมดแรงแล้วดักกลับตัว (`C5 / A3`)

---

## หมวดที่ 2: คณิตศาสตร์เชิงลึกและฟิสิกส์สถิติ (Deep Math & Econophysics — ระดับสูงที่คนใช้น้อย)

### 5. Path Signatures & Lévy Area (Rough Path Theory) — *Terry Lyons (Oxford / arXiv 2024–2025)*
แปลงเส้นทางราคา-วอลุ่ม $(P_t, V_t)$ ในหน้าต่างย้อนหลังเป็นลำดับ Tensor ที่เก็บ **"ลำดับก่อน-หลัง (Lead-Lag Geometry)"** ได้ครบถ้วน โดยตัวที่ทรงพลังและคำนวณใน NumPy ได้ใน 3 บรรทัดคือ **Depth-2 Lévy Area**:
$$A_{P,V} = \frac{1}{2} \int_{t-W}^{t} \left( P_s \, dV_s - V_s \, dP_s \right)$$
- **ทำไมคนทั่วไปไม่เข้าใจแต่สถาบันใช้:** อินดิเคเตอร์ปกติไม่รู้ว่า *"วอลุ่มระเบิดก่อนลงกวาดโลว์"* หรือ *"ลงกวาดโลว์ก่อนแล้ววอลุ่มค่อยระเบิดตอนดึงกลับ"* แต่ **เครื่องหมายของ Lévy Area** แยก 2 เหตุการณ์นี้ขาดทันทีแบบ Zero-EMA!

### 6. 1D Wasserstein Distance ($W_1$ — Optimal Transport / Earth Mover's Distance) — *Horvath et al. (arXiv)*
วัด "ระยะทางขั้นต่ำในการย้ายการแจกแจง" ระหว่างหน้าต่างราคา/ผลตอบแทนปัจจุบันกับหน้าต่างก่อนหน้าแบบไม่ต้องสมมติกราฟระฆังคว่ำ (Non-Gaussian) ซึ่งใน 1 มิติมีสูตรปิดที่รันใน NumPy เร็วมาก:
$$W_1(\mu, \nu) = \int_{-\infty}^{\infty} |F_\mu(x) - F_\nu(x)| \, dx = \frac{1}{K} \sum_{k=1}^{K} \left| x_{(k)}^{\text{now}} - x_{(k)}^{\text{prev}} \right|$$
- **จุดใช้ในระบบ:** ตรวจจับการ **เปลี่ยนระบอบตลาด (Regime Shift)** เช่น จาก Sideway สู่ Panic Selloff หรือ Distribution ได้ไวกว่า Volatility ปกติ เพราะจับได้ทั้ง Fat-Tail และความเบ้ (Skewness) พร้อมกัน

### 7. Fokker-Planck Potential Well $U(x)$ & Kramers' Escape Rate — *Econophysics / Langevin Dynamics*
เชื่อม **Volume Profile** เข้ากับ **สมการฟิสิกส์การหลุดออกจากหลุมศักย์ (Potential Well)** โดยตรง! จากสมการ Fokker-Planck สถานะสมดุล $P(x) \propto \exp(-2U(x)/\sigma^2)$ จะได้ว่า:
$$U(x) = -\frac{\sigma^2}{2} \ln V_{\text{profile}}(x), \qquad k_{\text{escape}} \propto \exp\left(-\frac{2 \Delta U}{\sigma_{RS}^2}\right)$$
- **ความหมายเชิงลึกบนทองคำ XAUUSDm:**
  - **POC / HVN** = ก้นหลุมศักย์ (ราคาจะถูกดึงกลับเข้าหาสมดุล)
  - **LVN** = สันกำแพงศักย์ที่มีความสูง $\Delta U$
  - **Kramers' Escape Rate ($k_{\text{escape}}$)** คำนวณโอกาสที่ราคาจะ **"ทะลุหลุมศักย์พุ่งเป็นเทรนด์ (P-Core Breakout)"** เทียบกับ **"ติดอยู่ในหลุมเด้งไปมา (E-Core Mean-Reversion)"** ด้วยสมการฟิสิกส์แท้ตัวเดียว!

---

## หมวดที่ 3: เศรษฐมิติการกระโดด ทฤษฎีจุดเปลี่ยนเร็วที่สุด และโทโพโลยี (Jump Econometrics, Quickest Detection & TDA/RQA)

### 8. Bipower Variation ($BPV$), Realized Semivariance ($RS^\pm$) & Signed Jumps ($SJ^\pm$) — *Barndorff-Nielsen, Kinnebrock & Shephard (Oxford / Duke)*
แยกความผันผวนรวม $RV_t = \sum r_i^2$ ออกเป็น **"เนื้อเทรนด์ไหลต่อเนื่อง ($BPV_t$)"** กับ **"การกระโดดฉับพลันแยกฝั่งบวก/ลบ ($SJ_t^+, SJ_t^-$)"** แบบแม่นยำทางเศรษฐมิติ (Zero-EMA, คำนวณบนแท่ง M1 ใน 3 บรรทัด):
$$BPV_t = \frac{\pi}{2} \sum_{i=2}^{M} |r_{t,i}| |r_{t,i-1}|, \qquad RS_t^+ = \sum r_{t,i}^2 \mathbb{I}(r_{t,i}>0), \qquad RS_t^- = \sum r_{t,i}^2 \mathbb{I}(r_{t,i}<0)$$
$$SJ_t^+ = RS_t^+ - \frac{1}{2} BPV_t, \qquad SJ_t^- = RS_t^- - \frac{1}{2} BPV_t$$
- **ความสำคัญเฉพาะทองคำ (Gold Empirical Proof):** งานวิจัยพิสูจน์ว่าบนทองคำ **Negative Semivariance ($RS_t^-$) และ Negative Signed Jump ($SJ_t^-$)** มีแรงส่งต่อเนื่องและปฏิกิริยาอสมมาตรสูงกว่าฝั่งขึ้นอย่างมีนัยสำคัญ — ใช้เป็นตัวแยก "การเทขายสถาบันของจริง" สำหรับขา `SELL` ได้แม่นกว่าอินดิเคเตอร์ทุกตัว!

### 9. Shiryaev–Roberts ($SR$) Quickest Change-Point Detector — *Shiryaev / Pepelyshev & Polunchenko (`arXiv:1509.01570`)*
สมการตรวจจับ **"จุดเปลี่ยนระบอบตลาดที่เร็วที่สุดตามทฤษฎีความน่าจะเป็น (Minimax-Optimal)"** เร็วกว่า CUSUM เพราะรวมอัตราส่วนความน่าจะเป็น (Likelihood Ratio $\Lambda_n$) ของทุกจุดเริ่มต้นที่เป็นไปได้แบบ Quasi-Bayesian:
$$R_n = (1 + R_{n-1}) \Lambda_n, \qquad \Lambda_n = \frac{f_1(X_n)}{f_0(X_n)}, \qquad \tau_A = \inf\{n : R_n \ge A\}$$
- **จุดใช้ในระบบ:** จับวินาทีที่ตลาดเปลี่ยนจาก *"บีบตัวเงียบ (Compression)"* → *"ระเบิดเทรนด์/เทขาย (Expansion/Cascade)"* ได้เร็วกว่าการรอแท่งทะลุแบบปกติ โดยไม่ต้องพึ่ง EMA หรือเส้นตัดกัน!

### 10. Recurrence Quantification Analysis ($RQA$: `DET` / `LAM`) & Topological Data Analysis (`TDA` Persistence) — *Gidea & Katz (`arXiv:1703.04385`) / `arXiv:2509.02020`*
สร้างเมทริกซ์การซ้ำรอย $R_{i,j}(\varepsilon) = \Theta(\varepsilon - \|\vec{x}_i - \vec{x}_j\|)$ ใน Phase Space แล้ววัด 2 ค่าที่บ่งบอก **"การเปลี่ยนเฟสทางฟิสิกส์ (Phase Transition)"** ก่อนระเบิดหรือถล่ม:
$$\text{DET} = \frac{\sum_{l=l_{\min}}^{N} l\, P(l)}{\sum_{l=1}^{N} l\, P(l)}, \qquad \text{LAM} = \frac{\sum_{v=v_{\min}}^{N} v\, P(v)}{\sum_{v=1}^{N} v\, P(v)}, \qquad \|\lambda_k\|_p = \left(\int |\lambda_k(t)|^p\, dt\right)^{1/p}$$
- **Laminarity (`LAM`):** สัดส่วนเส้นแนวตั้ง $P(v)$ ที่ราคาถูกตรึงอยู่ในสถานะบีบอัด/สะสมพลัง (Critical Slowing Down ก่อนระเบิด)
- **Determinism (`DET`):** สัดส่วนเส้นทแยง $P(l)$ ที่เส้นทางราคาเคลื่อนที่เป็นระเบียบเชิงโครงสร้าง (แยกตลาดมีเจ้ามือคุมเกมออกจาก Random Walk)
- **TDA Persistence ($L^p$-Norm):** ตรวจจับการเกิดห่วงโซ่โครงสร้าง (Loops) ใน Point Cloud ของราคา-วอลุ่มก่อนเกิด Liquidity Crunch

---

## หมวดที่ 4: ความคล่องตัวแฝงและแรงกระแทกตลาด (Hidden Liquidity & Market Friction from OHLCV)

### 11. Corwin–Schultz High-Low Spread Estimator — *Corwin & Schultz (2012, Journal of Finance)*
สกัด **"Effective Bid-Ask Spread แฝง (ความแห้งของสภาพคล่อง)"** ออกมาจากแค่ราคา High–Low ของแท่งเทียน โดยใช้สมบัติการขยายตัวของกรอบราคา 1 แท่งเทียบ 2 แท่งติดกัน:
$$\gamma_t = \left[\ln\frac{H_t}{L_t}\right]^2, \qquad \beta_t = \left[\ln\frac{\max(H_t,H_{t-1})}{\min(L_t,L_{t-1})}\right]^2$$
$$\alpha_t = \frac{\sqrt{2\beta_t} - \sqrt{\beta_t}}{3 - 2\sqrt{2}} - \sqrt{\frac{\gamma_t + \gamma_{t-1}}{3 - 2\sqrt{2}}}, \qquad S_{CS} = \frac{2(e^{\alpha_t} - 1)}{1 + e^{\alpha_t}}$$
- **จุดใช้ในระบบ:** แม้โบรกเกอร์จะโชว์ Spread ปลอม/คงที่ แต่ $S_{CS}$ เผยให้เห็น **"สภาวะสภาพคล่องจริงในตลาดกำลังแห้ง"** (ช่วยป้องกัน `FastSL <= 15m` และลดไซส์ตอนสภาพคล่องบาง)

### 12. Amihud Illiquidity Ratio & Roll Implicit Spread — *Amihud (2002) / Roll (1984)*
- **Amihud Illiquidity:** วัดแรงกระแทกของราคาต่อ 1 หน่วยวอลุ่ม (สูง = Order Book บางเฉียบ พร้อมเกิด Air-Pocket Flush!):
  $$\text{Amihud}_t = \frac{|R_t|}{\text{Volume}_t \times \text{Price}_t}$$
- **Roll Implicit Spread:** วัด Bid-Ask Bounce จากความแปรปรวนร่วมติดลบของราคา 2 แท่งติดกัน ($s_{\text{Roll}} = 2\sqrt{-\text{Cov}(\Delta P_t, \Delta P_{t-1})}$) — ถ้า $\text{Cov} > 0$ แปลว่าตลาดกำลังไหลตามเทรนด์ (Momentum Regime) ไม่ใช่การเด้ง Bid-Ask!

---

## หมวดที่ 5: การสเกลข้ามไทม์เฟรมและสเปกตรัมแฟร็กทัล (Multi-Scale Scaling & Spectral Physics)

### 13. Lo–MacKinlay Variance Ratio ($\text{VR}(q)$) — *Lo & MacKinlay / Spectral Fejér Generalization*
เปรียบเทียบความแปรปรวนของผลตอบแทนระดับ $q$ แท่ง กับ $q$ เท่าของความแปรปรวน 1 แท่ง แบบ Zero-EMA:
$$\text{VR}(q) = \frac{\mathrm{Var}(P_t - P_{t-q})}{q \cdot \mathrm{Var}(P_t - P_{t-1})}$$
- **ความหมายตรงตัว (สุดคม!):**
  - **$\text{VR}(q) > 1$:** ตลาดมีแรงส่งต่อเนื่อง (**Trending / P-Core Regime**)
  - **$\text{VR}(q) < 1$:** ตลาดมีแรงดึงกลับเข้าสมดุล (**Mean-Reverting / E-Core Regime**)
  - **$\text{VR}(q) \approx 1$:** Random Walk (สุ่มมั่ว — ลดความเสี่ยง)

### 14. Multifractal Detrended Fluctuation Analysis (MF-DFA) & Hilbert–Huang Transform (HHT)
- **MF-DFA:** วัดความกว้างของสเปกตรัมแฟร็กทัล $\Delta\alpha = \alpha_{\max} - \alpha_{\min}$ จากฟังก์ชันความผันผวนข้ามสเกล $s$:
  $$F_q(s) = \left\{\frac{1}{N_s}\sum_{\nu=1}^{N_s}\left[\frac{1}{s}\sum_{i=1}^{s}\big(Y_{(\nu-1)s+i} - y_\nu(i)\big)^2\right]^{q/2}\right\}^{1/q} \sim s^{h(q)}$$
- **Hilbert–Huang Transform (EMD + Hilbert):** แยกคลื่นราคาเป็นโหมดอิสระ $c_k(t)$ แล้วหาความถี่ชั่วขณะ $\omega_k(t)$:
  $$X(t) = \sum_{k=1}^{n} c_k(t) + r_n(t), \qquad \omega_k(t) = \frac{d}{dt}\arctan\!\left(\frac{\mathcal{H}[c_k](t)}{c_k(t)}\right)$$

---

## หมวดที่ 6: ทฤษฎีการควบคุมแบบสโตแคสติกและการคุม Drawdown (Stochastic Control & Optimal Stopping)

### 15. Grossman–Zhou Optimal Drawdown Control — *Grossman & Zhou (1993, Mathematical Finance)*
สมการควบคุมสัดส่วนการลงทุนให้ได้ผลตอบแทนทบต้นสูงสุด **ภายใต้เงื่อนไขเหล็กว่าพอร์ตห้ามร่วงต่ำกว่าเพดาน Drawdown ($DD_{\max}$)** ผ่านสมการ HJB:
$$w_t^* \propto \frac{\mu - r}{\sigma^2} \cdot \left(\frac{W_t - (1 - DD_{\max}) M_t}{W_t}\right)$$
*(โดย $W_t$ คือ Equity ปัจจุบัน และ $M_t = \max_{s \le t} W_s$ คือ High-Water Mark)*
- **จุดใช้ในระบบ:** อัปเกรด **Outer Ring Thread Director / Soft Sizing** ให้ปรับขนาดไม้ตามระยะห่างจาก High-Water Mark แบบคณิตศาสตร์แท้ ไม่ใช่สูตรเดาสุ่ม (ช่วยดัน `RoMC` และกด `MC99` โดยไม่ล็อกไม้!)

### 16. Leung–Li Optimal Double Stopping (HJB Free-Boundary) — *Leung & Li (`arXiv:1411.5062`)*
คำนวณ **จุดเข้า–จุดออก–จุด Stop-Loss ที่เหมาะสมที่สุดเชิงคณิตศาสตร์** ภายใต้ต้นทุน Spread/Slippage $c$ สำหรับกระบวนการ Mean-Reversion ผ่าน Variational Inequality ของสมการ HJB:
$$\min\!\Big\{(\rho - \mathcal{L})V(x),\; V(x) - (x - c)\Big\} = 0, \qquad \mathcal{L}V = \theta(\mu - x)V'(x) + \frac{1}{2}\sigma^2 V''(x)$$
- **จุดใช้ในระบบ:** ใช้ออกแบบระยะ `TP1`, `Cushion SL (-0.15R..-0.20R)` และ `TP2` ของตลับสาย E-Core (`C4 / A2 / A3`) ให้สอดคล้องกับความเร็วในการดึงกลับ ($\theta$) และความผันผวน ($\sigma$) จริงของตลาด!

---

## หมวดที่ 7: การจัดสรรพอร์ตออนไลน์ไร้สมมติฐานและขอบเขตความเสี่ยงไร้พารามิเตอร์ (OCO & Conformal Risk — เหนือกว่า `L2 BayesAlloc` & `rATR R0` เดิม!)

### 17. Online Convex Optimization: Exponentiated Gradient ($EG$) / Log-Barrier `FTRL` / Online Newton Step (`ONS`)
แก้ปัญหาที่ `L2 BayesAlloc` ใน `Z13` โดน `DROP` (เพราะสถิติ WR ย้อนหลังผันผวนใน N น้อยๆ) ด้วยอัลกอริทึมจัดสรรน้ำหนักตลับแบบ **Dynamic Regret Bounds** (ไม่ต้องสมมติว่าตลาดนิ่ง):
$$w_{t+1, i} = \frac{w_{t, i} \exp(\eta \, r_{t, i})}{\sum_j w_{t, j} \exp(\eta \, r_{t, j})} \qquad (\text{Exponentiated Gradient})$$
- **เหนือกว่าของเราตอนนี้ยังไง:** `FTRL (Follow the Regularized Leader)` + `Log-Barrier` ป้องกันน้ำหนักตลับตกเป็น `0` (คงกฎ Unlock-Free 100%) และ `ONS` ใช้เมทริกซ์ความแปรปรวนร่วมระหว่างตลับทำให้น้ำหนักปรับตัวเร็วกว่าค่าเฉลี่ย Bayesian เดิมมาก!

### 18. Conformal Prediction Fractional Kelly & Temporal Conformal Intervals (`TCP`) — *arXiv 2024–2025*
แก้จุดอ่อนของ `rATR` (ที่ใช้ตัวคูณคงที่ตั้ง `SL / R0`) ด้วย **Slow Rolling Conformal Quantile ($q_{1-\alpha}$)** แบบไร้สมมติฐานกราฟระฆังคว่ำ (Distribution-Free Finite-Sample Guarantee):
$$q_{1-\alpha, t} = \mathrm{Quantile}_{1-\alpha}\!\left(\{|y_s - \hat{y}_s|\}_{s=t-W}^{t-1}\right), \qquad w_t^{\text{Kelly}} = \operatorname{clip}\!\left(\lambda \frac{\hat{\mu}_t}{q_{1-\alpha, t}^2},\; w_{\min},\; w_{\max}\right)$$
- **เหนือกว่าของเราตอนนี้ยังไง:** งานวิจัยพิสูจน์ว่าการใช้ **Slow Rolling Conformal Quantile** แทนค่า `std/ATR` ปกติในการปรับขนาดไม้ Kelly และตั้ง `SL/R0` ช่วยกันอาการ Over-reaction ต่อแท่งข่าวหลอกและลด Max Drawdown ได้จริง

### 19. Permanent vs. Temporary Price Impact Decomposition — *Almgren–Chriss / Hasbrouck*
แยกแรงกระแทกของราคาต่ออัตราการเทรด $v_k = n_k / \tau$ ออกเป็น **ผลกระทบถาวร $g(v_k)$** และ **ผลกระทบชั่วคราว $h(v_k)$**:
$$S_k = S_{k-1} + \sigma \tau^{1/2}\xi_k - \tau g(v_k), \qquad \tilde{S}_k = S_k - h(v_k)$$
- **Permanent Impact ($g(v_k) \propto \gamma v_k$):** การเปลี่ยนจุดสมดุลราคาถาวร (สถาบันเปลี่ยนฝั่งจริง → **ตามเทรนด์ P-Core**)
- **Temporary Impact ($h(v_k) \propto \eta v_k$):** การกระชากชั่วคราวจากการกินสภาพคล่อง/กวาด Stop-Loss แล้วดีดกลับ (**สวนกลับ E-Core `C5 / A3`**)

---

## หมวดที่ 8: สมการเพิ่ม Win Rate เฉพาะทาง (การระเบิด, การกลับตัว, การหาโซน และการคัดกรอง)

### 20. Garman–Klass ($\sigma_{GK}$) Compression Ratio — *จับจังหวะ "ขดตัวก่อนระเบิด"*
แม่นกว่า True Range / rATR เดิม **5–7.4 เท่า** ในการวัดพลังงานที่ถูกอัดแน่น:
$$\sigma_{GK}^2 = \frac{1}{N}\sum_{t=1}^{N}\left[\frac{1}{2}\left(\ln\frac{H_t}{L_t}\right)^2 - (2\ln 2 - 1)\left(\ln\frac{C_t}{O_t}\right)^2\right], \qquad \text{GK\_Ratio}_t = \frac{\sigma_{GK,\text{short}}(t)}{\sigma_{GK,\text{long}}(t)}$$
- **เพิ่ม WR การระเบิด:** เมื่อ `GK_Ratio` บีบตัวลงต่ำกว่าเปอร์เซ็นไทล์ที่ 10–15 (Coil) แล้วเกิดแท่งขยายตัวพร้อม `BVC/VPIN` → อัตราพุ่งจริงสูงขึ้นมาก ลดการโดน Breakout หลอก (`C3 / C8`)

### 21. Ornstein–Uhlenbeck Half-Life ($\tau_{1/2}$) & Mean-Reversion Speed ($\theta$) — *จับจังหวะ "กลับตัวแม่น"*
คำนวณความเร็วในการดึงกลับ ($\theta$) จากสมการถดถอย $X_t - X_{t-1} = c + (\phi - 1)X_{t-1} + \epsilon_t$:
$$\theta = -\frac{\ln(\phi)}{\Delta t}, \qquad \tau_{1/2} = \frac{\ln(2)}{\theta} \approx \frac{0.693}{\theta}$$
- **เพิ่ม WR การกลับตัว:**
  - ถ้า $\theta > 0$ และ $\tau_{1/2}$ สั้น (เช่น 3–12 แท่ง M15) → ตลาดมีแรงดึงกลับสูงมาก **เหมาะกับ `A3_DECAY_WALL_REV` / `C4` ดักกลับตัว**
  - ถ้า $\theta \le 0$ → ตลาดกำลังไหลเป็นเทรนด์ไม่ยอมกลับตัว **ห้ามสวนเด็ดขาด!** (ตัดไม้รับมีดทิ้งทันที)

### 22. Meta-Labeling & Precision Bet Sizing — *Marcos López de Prado (`AFML`)*
แยก **"ตัวหาทิศทาง (Primary Model / Recall)"** ออกจาก **"ตัวคัดความแม่นยำ (Secondary Meta-Model / Precision)"** แล้วแปลงความน่าจะเป็น $p_t \in [0.5, 1]$ เป็นขนาดไม้ต่อเนื่อง $m_t$ ผ่าน Standard Normal CDF ($Z$):
$$z_t = \frac{p_t - 0.5}{\sqrt{p_t(1 - p_t)}}, \qquad m_t = 2Z(z_t) - 1 \in [0, 1]$$
- ตลับเดิมยิงสัญญาณตามปกติ (`Recall`) แล้วใช้คะแนนความสอดคล้อง (`E_m` + `VPIN` + `OU Half-Life`) ทำหน้าที่เป็น **Soft Precision Weight** เพิ่มขนาดไม้เฉพาะจุดที่โอกาสชนะสูง

### 23. การหาโซนสถาบันขั้นสูง: Adaptive KDE-VP + Time-Decayed VPIN Zone Strength (เหนือกว่า 36-Bin + `[2,2]` Fractal)
1. **Adaptive Kernel Density Volume Profile (`KDE-VP`):** เกลี่ยความหนาแน่นวอลุ่มบนกริดราคาต่อเนื่องด้วย Bandwidth ที่ปรับตาม `rATR` ($h_t = c \cdot \text{rATR}_t$, เช่น $c \approx 0.35$) เพื่อหายอด **HVN (ก้นหลุม $U(x)$)** และหุบเหว **LVN (ทางด่วนราคา)** โดยไม่โดนขอบถังตัดขาด:
   $$\hat{f}_t(x) = \frac{\sum_{i=t-W}^{t} V_i \exp\!\left(-\frac{(x - \text{TP}_i)^2}{2 h_t^2}\right)}{\sqrt{2\pi}\, h_t \sum_{i=t-W}^{t} V_i}, \qquad \text{TP}_i = \frac{H_i + L_i + C_i}{3}$$
2. **Time-Decayed / Volume-Weighted VPIN Absorption Zone Strength:** ให้คะแนนความแกร่งของโซน $z$ ณ เวลา $t$ แบบต่อเนื่อง แทนการนับแท่ง `[2,2]` Fractal เปล่าๆ:
   $$S_{\text{zone}}(z, t) = \sum_{j \in \text{Touch}(z)} e^{-\lambda (t - t_j)} \cdot \left(1 + \frac{\text{WickReject}_j}{\text{Range}_j + \varepsilon}\right) \cdot \left(1 + \text{VPIN}_j \cdot \frac{V_j}{\text{Med}(V)}\right)$$
   *(โดย $\text{WickReject}_j = \min(O_j, C_j) - L_j$ สำหรับโซน Demand และ $H_j - \max(O_j, C_j)$ สำหรับโซน Supply)*

---

## หมวดที่ 9: สมการจับจุดเปลี่ยนระบอบ ภาวะฟองสบู่แตก และภาวะสุดโต่งหางยาว (BOCPD, LPPLS, EVT-GPD & Singularities)

### 24. Bayesian Online Changepoint Detection (`BOCPD`) — *Adams & MacKay (Cambridge) / Tsaknaki et al. (arXiv 2023–2024)*
คำนวณการแจกแจงความน่าจะเป็นของ **อายุระบอบปัจจุบัน (Run Length $r_t$)** แบบ Causal 100% ไร้ EMA ผ่านสมการ Recursive Message Passing:
$$P(r_t, x_{1:t}) = \sum_{r_{t-1}} P(r_t \mid r_{t-1})\, P(x_t \mid x_{1:t-1}^{(r_{t-1})})\, P(r_{t-1}, x_{1:t-1})$$
- **สัญญาณหน้างาน:** $p_{\text{break}, t} = P(r_t = 0 \mid x_{1:t})$ บอกโอกาสที่ตลาด **"เพิ่งเปลี่ยนระบอบสดๆ ร้อนๆ ณ แท่งนี้"** ส่วน $\mathbb{E}[r_t]$ บอกความเสถียรของเทรนด์ปัจจุบัน (จับจุดระเบิดและจุดจบเทรนด์เร็วกว่า Z-Score / rATR มาก!)

### 25. Log-Periodic Power Law Singularity (`LPPLS`) — *Didier Sornette (ETH Zurich)*
สมการฟิสิกส์ระบบซับซ้อนที่จำลองการเร่งตัวแบบ Super-Exponential พร้อมคลื่นแกว่งความถี่เร่งตัวก่อนถึง **"จุดแตกหัก/จุดกลับตัววิกฤต ($t_c$)"**:
$$\ln p(t) = A + B(t_c - t)^m + C(t_c - t)^m \cos\big(\omega \ln(t_c - t) - \phi\big)$$
- **เหนือกว่าอินดิเคเตอร์กลับตัว:** จับจังหวะทองคำพุ่ง/ดิ่งแบบ Parabolic Climax ที่กำลังชนขีดจำกัดความตื่นตระหนก ($t \to t_c$) เพื่อดักกลับตัวระดับ High-WR

### 26. Extreme Value Theory (`EVT` — Peaks-Over-Threshold `POT` & Generalized Pareto Distribution `GPD`)
แทนที่จะใช้ Z-Score แบบสมมติกราฟระฆังคว่ำ (ซึ่งพังบนทองคำที่มีหางยาว Fat-Tail) ใช้ **GPD** จำลองเฉพาะเหตุการณ์ที่พุ่งทะลุเกณฑ์ $u$ ($Y = X - u \mid X > u$):
$$G_{\xi, \beta}(y) = 1 - \left(1 + \frac{\xi y}{\beta}\right)^{-1/\xi}$$
- **เหนือกว่า `z_h1` เดิม:** คำนวณความน่าจะเป็นที่แท้จริงของแท่งกระชากสุดโต่ง (Exhaustion Spike) แยก **"ภาวะเกินสมดุลสุดขีดพร้อมดีดกลับ (`A3 / C5`)"** ออกจากความผันผวนปกติได้แม่นกว่า Z-Score มาก

### 27. Wavelet Transform Modulus Maxima (`WTMM`) & Local Lipschitz / Hölder Exponent ($\alpha$)
"กล้องจุลทรรศน์ทางคณิตศาสตร์" ที่วัดระดับความเรียบ vs ความแหลมคม/จุดขาดตอน (Singularity) ของกราฟข้ามสเกล:
$$|W_s f(t)| \le A\, s^{\alpha(t)}$$
- **จุดใช้ในระบบ:** เมื่อค่า $\alpha(t)$ ยุบตัวฉับพลัน แปลว่ากราฟกำลังเปลี่ยนจากภาวะไหลเรียบเข้าสู่ **Singularity / Liquidity Shock / Breakout Ignition**

### 28. Singular Spectrum Analysis (`SSA`) — *Hankel Matrix SVD / Koopman HAVOK*
นำหน้าต่างราคา $x_{t-W+1:t}$ มาเรียงเป็นเมทริกซ์ **Hankel** ขนาด $L \times K$ ($X_{i,j} = x_{i+j-1}$) แล้วแยกองค์ประกอบด้วย SVD เพื่อคัดแยก **เทรนด์บริสุทธิ์ ($\sigma_1$)** / **คลื่นแกว่ง ($\sigma_2, \sigma_3$)** / **สัญญาณรบกวน ($\sigma_{r+1\dots L}$)** แบบไร้ EMA 100%:
$$\mathbf{X} = \mathbf{U}\mathbf{\Sigma}\mathbf{V}^\top = \sum_{i=1}^{d} \sigma_i \mathbf{u}_i \mathbf{v}_i^\top, \qquad \tilde{\mathbf{X}}_{\text{trend}} = \sum_{i=1}^{r} \sigma_i \mathbf{u}_i \mathbf{v}_i^\top$$

---

## หมวดที่ 10: สมการหาโซนสถาบันอัตโนมัติและพลศาสตร์ความหนาแน่นสภาพคล่อง (KDE Mean-Shift & Stoikov Density Field)

### 29. Volume-Weighted KDE ($\hat{f}(x)$) + Non-Parametric Mean-Shift Mode-Seeking ($\mu(x)$)
เหนือกว่า `36-Bin Volume Profile` แบบเดิม (ที่มีขอบถังแข็งๆ) ด้วยการสร้างฟังก์ชันความหนาแน่นต่อเนื่องถ่วงน้ำหนักด้วยวอลุ่ม แล้วใช้ **Mean-Shift Gradient Ascent** วิ่งหายอดความหนาแน่น (Support/Resistance Modes) อัตโนมัติโดยไม่ต้องกำหนดจำนวนโซนล่วงหน้า:
$$\hat{f}(x) = \frac{1}{\hat{W}h}\sum_{i=1}^{N} w_i K\!\left(\frac{x - x_i}{h}\right), \qquad \mu(x) = \frac{\sum_{i=1}^{N} x_i w_i g\!\left(\left\|\frac{x-x_i}{h}\right\|^2\right)}{\sum_{i=1}^{N} w_i g\!\left(\left\|\frac{x-x_i}{h}\right\|^2\right)} - x$$
- **ผลลัพธ์:** ได้พิกัด **โซนแนวรับ–แนวต้านและสระสภาพคล่องสถาบันที่คมระดับทศนิยม** และปรับตามโครงสร้างราคาจริงโดยอัตโนมัติ

### 30. Density-Gradient Modified Stoikov Liquidity Intensity — *Avellaneda–Stoikov Extended Field*
เชื่อมความชันของความหนาแน่นโซน KDE ($\frac{\partial \hat{f}(x)}{\partial x}$) เข้ากับความเข้มข้นในการเกิดออเดอร์และราคาดุลยภาพ (Reservation Price):
$$r(s, q, t) = s - q\gamma\sigma^2(T-t), \qquad \lambda(\delta) = \bar{\lambda}\exp\!\left(-\beta\!\left(\delta + \frac{\partial \hat{f}(x)}{\partial x}\right)\right)$$
- **จุดใช้ในระบบ:** คำนวณความต่างทางฟิสิกส์เมื่อราคาวิ่งเข้าชน **"กำแพงความหนาแน่นสูง (KDE Peak → แรงต้าน/ดีดกลับ)"** เทียบกับตอนหลุดเข้า **"สุญญากาศความหนาแน่น ($\partial \hat{f}/\partial x < 0$ → ไหลทะลุแรง)"**

---

## ตารางสรุปสารานุกรม 30 สมการ: ตัวไหนแก้ปัญหาอะไรในระบบเทรดของเรา?

| ปัญหาในระบบเทรด | สมการระดับสถาบันที่แก้ตรงจุดที่สุด | ความยากในการเขียน NumPy | สถานะ |
|---|---|---|---|
| แยกเทรนด์สะอาด vs สวิงมั่ว (`g_exp`) | **#2 Rogers-Satchell ($\sigma_{RS}$)** + **#13 Lo-MacKinlay $\text{VR}(q)$** | ง่ายมาก (3–5 บรรทัด) | พร้อมเสียบ Z14+ |
| แยกแรงขายสถาบันจริง vs ไส้หลอก (`SELL`) | **#1 BVC + VPIN** + **#8 Bipower Signed Jumps ($SJ^-$)** | ง่าย (5–10 บรรทัด) | พร้อมเสียบ Z14+ |
| วัดความมั่วของตลาดเพื่อลดไซส์ไม่ล็อกไม้ | **#3 Permutation Entropy ($H_p$)** | ง่าย (10 บรรทัด) | พร้อมเสียบ Z14+ |
| แปลง 36-Bin VP เป็นโอกาสทะลุ vs ติดหลุม | **#7 Fokker-Planck & Kramers' Escape Rate** | ง่าย (5 บรรทัด) | พร้อมเสียบ Z14.5 |
| จับลำดับก่อน-หลัง (กวาดโลว์ vs วอลุ่มเข้า) | **#5 Path Signatures (Lévy Area $A_{P,V}$)** | ง่าย (3 บรรทัด) | พร้อมเสียบ Z14.5 |
| จับจุดเปลี่ยนระบอบตลาดเร็วที่สุด | **#9 Shiryaev–Roberts ($SR$)** + **#24 BOCPD ($r_t$)** + **#6 1D Wasserstein ($W_1$)** | ปานกลาง | Z15 Experimental |
| ตรวจจับสภาพคล่องแห้ง / Air-Pocket | **#11 Corwin–Schultz Spread** + **#12 Amihud Illiquidity** + **#19 Perm/Temp Impact** | ง่ายมาก (5 บรรทัด) | พร้อมเสียบ Z14+ |
| จับการขดตัวก่อนระเบิด (Breakout WR+) | **#20 Garman–Klass ($\sigma_{GK}$) Ratio** + **#27 WTMM Lipschitz ($\alpha$)** | ง่าย–ปานกลาง | พร้อมเสียบ Z14+ |
| จับจุดกลับตัวสุดโต่ง (Reversal WR+) | **#21 OU Half-Life ($\tau_{1/2}$)** + **#26 EVT POT-GPD** + **#25 LPPLS ($t_c$)** | ง่าย–สูง | พร้อมเสียบ Z14+ |
| หาโซนสถาบันอัตโนมัติ (เหนือกว่า 36-Bin) | **#23/#29 Volume-Weighted KDE + Mean-Shift** + **#30 Stoikov Density Field** | ปานกลาง | พร้อมเสียบ Z14.5 |
| คัดความแม่นยำ & จัดสรรน้ำหนักตลับ (`L2`) | **#22 Meta-Labeling** + **#17 Log-Barrier FTRL / EG / ONS** | ง่าย–ปานกลาง | พร้อมเสียบ Z14+ |
| ตั้งกรอบ SL/R0 & คุม DD แบบไร้พารามิเตอร์ | **#18 Conformal Prediction Kelly (`TCP`)** + **#15 Grossman–Zhou DD Control** | ง่าย | พร้อมเสียบ Outer Ring |
| แยกโครงสร้างเทรนด์บริสุทธิ์ไร้ EMA | **#28 Singular Spectrum Analysis (`SSA` Hankel SVD)** | ปานกลาง | Z15 Research |
| ออกแบบระยะ TP/SL เชิงคณิตศาสตร์ | **#16 Leung–Li Optimal Stopping (HJB)** | สูง (Offline Calibration) | Z15 Research |
| แยกข่าวมาโคร vs Stop-Run / Phase Transition | **#4 Hawkes ($n^*$) / Local Hurst** + **#10 RQA (`DET/LAM`)** + **#14 MF-DFA** | ปานกลาง–สูง | Z15 Research |
