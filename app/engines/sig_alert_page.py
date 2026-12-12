"""Standalone HTML page for Window 1: H4 SIG Alert Detail Popup (with Sound & Email/iCloud settings)."""
from __future__ import annotations

SIG_ALERT_HTML = r"""<!DOCTYPE html>
<html lang="th">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>📢 H4 SIG Alert — XAUUSDm</title>
<style>
  :root {
    --bg: #0b1017; --card: #121924; --border: #233044;
    --txt: #e6edf3; --muted: #8b9bb4;
    --buy: #22d3ee; --sell: #fb923c;
    --ok: #10b981; --warn: #f59e0b; --bad: #ef4444;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 12px; background: var(--bg); color: var(--txt);
    font-family: 'Segoe UI', Tahoma, sans-serif; font-size: 13px;
  }
  .hdr {
    display: flex; align-items: center; justify-content: space-between;
    padding: 10px 12px; border-radius: 10px; background: var(--card);
    border: 1px solid var(--border); margin-bottom: 10px;
  }
  .hdr-title { font-size: 15px; font-weight: 700; display: flex; align-items: center; gap: 8px; }
  .badge {
    padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700;
    background: #1e293b; color: #94a3b8;
  }
  .badge.buy { background: rgba(34,211,238,0.18); color: #67e8f9; border: 1px solid rgba(34,211,238,0.5); }
  .badge.sell { background: rgba(251,146,60,0.18); color: #fdba74; border: 1px solid rgba(251,146,60,0.5); }
  .badge.aplus { background: rgba(16,185,129,0.22); color: #6ee7b7; border: 1px solid rgba(16,185,129,0.6); }
  .badge.warn { background: rgba(245,158,11,0.22); color: #fcd34d; border: 1px solid rgba(245,158,11,0.6); }
  .badge.bad { background: rgba(239,68,68,0.22); color: #fca5a5; border: 1px solid rgba(239,68,68,0.6); }
  .card {
    background: var(--card); border: 1px solid var(--border);
    border-radius: 10px; padding: 11px 12px; margin-bottom: 10px;
  }
  .card-title { font-size: 12px; font-weight: 700; color: var(--muted); margin-bottom: 8px; letter-spacing: 0.3px; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .kv {
    background: #0d141e; border: 1px solid #1b2638; border-radius: 8px;
    padding: 7px 9px;
  }
  .kv.hl { border-color: rgba(34,211,238,0.55); background: rgba(34,211,238,0.08); }
  .kv.poc { border-color: rgba(250,204,21,0.55); background: rgba(250,204,21,0.08); }
  .kv .k { font-size: 11px; color: var(--muted); }
  .kv .v { font-size: 15px; font-weight: 700; margin-top: 2px; }
  .advice {
    margin-top: 8px; padding: 8px 10px; border-radius: 8px; font-size: 12.5px; line-height: 1.45;
    background: rgba(245,158,11,0.12); border-left: 3px solid #f59e0b; color: #fde68a;
  }
  .advice.base { background: rgba(16,185,129,0.12); border-left-color: #10b981; color: #a7f3d0; }
  .advice.mid { background: rgba(239,68,68,0.12); border-left-color: #ef4444; color: #fecaca; }
  .btn-row { display: flex; gap: 6px; flex-wrap: wrap; }
  button {
    cursor: pointer; border: 1px solid var(--border); background: #182334; color: var(--txt);
    border-radius: 7px; padding: 6px 10px; font-size: 12px; font-weight: 600;
  }
  button:hover { background: #22324a; }
  button.primary { background: #0e7490; border-color: #06b6d4; color: #fff; }
  button.primary:hover { background: #0891b2; }
  .field { margin-bottom: 7px; }
  .field label { display: block; font-size: 11px; color: var(--muted); margin-bottom: 3px; }
  .field input, .field select {
    width: 100%; padding: 6px 8px; border-radius: 6px; border: 1px solid var(--border);
    background: #0d141e; color: var(--txt); font-size: 12px;
  }
  .status-msg { font-size: 11.5px; margin-top: 6px; color: #93c5fd; min-height: 16px; }
  details summary { cursor: pointer; font-weight: 700; color: #93c5fd; font-size: 12.5px; }
</style>
</head>
<body>
  <div class="hdr">
    <div class="hdr-title">
      <span>📢 แจ้งเตือน H4 SIG</span>
      <span id="dirBadge" class="badge">กำลังโหลด...</span>
      <span id="gradeBadge" class="badge">-</span>
    </div>
    <div class="btn-row">
      <button onclick="playChime()" title="ทดสอบเสียงแจ้งเตือน">🔊 เสียง</button>
      <button onclick="fetchSig(true)" title="รีเฟรชข้อมูล">🔄</button>
    </div>
  </div>

  <div id="mainContent">
    <div class="card">กำลังดึงข้อมูล H4 SIG ล่าสุดจาก MT5...</div>
  </div>

  <div class="card">
    <details id="emailBox">
      <summary>📧 ตั้งค่าส่งแจ้งเตือน Email / iCloud Mail</summary>
      <div style="margin-top:10px;">
        <div class="field">
          <label><input type="checkbox" id="emEnabled" style="width:auto;margin-right:6px;" />เปิดส่งแจ้งเตือนอัตโนมัติเมื่อเกิด H4 SIG ใหม่</label>
        </div>
        <div class="field">
          <label>ผู้ให้บริการ (Provider)</label>
          <select id="emProvider" onchange="onProvChange()">
            <option value="icloud">iCloud Mail (smtp.mail.me.com:587)</option>
            <option value="gmail">Gmail (smtp.gmail.com:587)</option>
            <option value="custom">Custom SMTP</option>
          </select>
        </div>
        <div class="grid2">
          <div class="field"><label>SMTP Host</label><input id="emHost" placeholder="smtp.mail.me.com" /></div>
          <div class="field"><label>Port</label><input id="emPort" type="number" value="587" /></div>
        </div>
        <div class="field"><label>อีเมลผู้ส่ง (Apple ID / iCloud หรือ Gmail)</label><input id="emUser" placeholder="name@icloud.com" /></div>
        <div class="field"><label>App-Specific Password (สร้างจาก appleid.apple.com หรือ Google)</label><input id="emPass" type="password" placeholder="xxxx-xxxx-xxxx-xxxx" /></div>
        <div class="field"><label>อีเมลผู้รับ (เว้นว่าง = ส่งเข้าอีเมลตัวเอง)</label><input id="emTo" placeholder="name@icloud.com" /></div>
        <div class="btn-row" style="margin-top:8px;">
          <button class="primary" onclick="saveEmailCfg()">💾 บันทึกการตั้งค่า</button>
          <button onclick="testEmail()">📨 ทดสอบส่งอีเมล</button>
        </div>
        <div id="emStatus" class="status-msg"></div>
      </div>
    </details>
  </div>

<script>
let lastSigTime = 0;

function playChime() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const ctx = new AudioCtx();
    const notes = [880, 1174.66, 1567.98];
    notes.forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(freq, ctx.currentTime + idx * 0.14);
      gain.gain.setValueAtTime(0.001, ctx.currentTime + idx * 0.14);
      gain.gain.exponentialRampToValueAtTime(0.22, ctx.currentTime + idx * 0.14 + 0.03);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + idx * 0.14 + 0.35);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + idx * 0.14);
      osc.stop(ctx.currentTime + idx * 0.14 + 0.36);
    });
  } catch (e) {}
}

function renderSig(s) {
  const dirEl = document.getElementById('dirBadge');
  const grEl = document.getElementById('gradeBadge');
  const box = document.getElementById('mainContent');
  if (!s) {
    dirEl.className = 'badge'; dirEl.textContent = 'ยังไม่มี SIG';
    grEl.className = 'badge'; grEl.textContent = '-';
    box.innerHTML = '<div class="card">ยังไม่มี H4 SIG ที่ยืนยันในขณะนี้ (ระบบกำลังเฝ้าดูอัตโนมัติทุก 5 วินาที)</div>';
    return;
  }
  const isBuy = s.direction === 'BUY';
  dirEl.className = 'badge ' + (isBuy ? 'buy' : 'sell');
  dirEl.textContent = `${s.symbol || 'XAUUSDm'} ${s.direction} ${s.sig_type || ''}`;
  grEl.className = 'badge ' + (s.grade === 'A+' || s.grade === 'A' ? 'aplus' : (s.grade === 'C' ? 'bad' : 'warn'));
  grEl.textContent = `เกรด ${s.grade || '-'} · ${s.status || ''}`;

  const pocCls = s.poc_zone === 'BASE' ? 'base' : (s.poc_zone === 'MID' ? 'mid' : '');
  const pocBadgeCls = s.poc_zone === 'BASE' ? 'aplus' : (s.poc_zone === 'TIP' ? 'warn' : 'bad');
  const d1Banner = s.d1_note ? `
    <div class="card" style="border-color:${s.d1_blocked ? '#ef4444' : '#10b981'};background:${s.d1_blocked ? 'rgba(239,68,68,0.14)' : 'rgba(16,185,129,0.10)'};">
      <div style="font-size:13px;font-weight:700;color:${s.d1_blocked ? '#fca5a5' : '#6ee7b7'};">${s.d1_note}</div>
      <div style="font-size:11.5px;color:var(--muted);margin-top:3px;">กฎวงจร D1: &lt; 5,000 จุด ห้ามสวนเด็ดขาด · ถึง 5,000 จุด ($50) พักตัวสวนสั้นได้ · ครบ 10,000 จุด ($100) หมดแรงเต็มรอบ</div>
    </div>` : '';

  box.innerHTML = d1Banner + `
    <div class="card">
      <div class="card-title">📊 ตำแหน่งวอลุ่มภายในแท่ง SIG (POC) & โครงสร้าง HTF</div>
      <div class="grid2">
        <div class="kv poc">
          <div class="k">POC ในแท่ง SIG (${s.poc_pct ?? '-'}% จากฐานไส้)</div>
          <div class="v" style="color:#fde047;">${s.poc_price ?? '-'}</div>
          <div style="margin-top:4px;"><span class="badge ${pocBadgeCls}">${s.poc_label || '-'}</span></div>
        </div>
        <div class="kv">
          <div class="k">ยืนยัน HTF (H6 / H8 / D1)</div>
          <div class="v" style="font-size:13px;color:#93c5fd;">${s.htf_note || '-'}</div>
          <div class="k" style="margin-top:4px;">Vol: <b>${s.vol_ratio ?? '-'}x</b> · ขนาด: <b>${s.rng_atr ?? '-'} ATR</b></div>
        </div>
      </div>
      <div class="advice ${pocCls}">
        <b>💡 แนวทางเข้า:</b> ${s.entry_advice || '-'}
      </div>
    </div>

    <div class="card">
      <div class="card-title">🎯 จุดคาดการณ์รีเทส (High–Low Range) · เวลาแท่ง ${s.sig_time_th || '-'}</div>
      <div class="grid2">
        <div class="kv hl">
          <div class="k">⭐ โซนรีเทสหลัก (60% – 61.8%)</div>
          <div class="v" style="color:${isBuy ? '#67e8f9' : '#fdba74'};">${s.retest_60 ?? '-'} – ${s.retest_618 ?? '-'}</div>
        </div>
        <div class="kv">
          <div class="k">รีเทส 50% (ขอบบนโซน)</div>
          <div class="v">${s.retest_50 ?? '-'}</div>
        </div>
        <div class="kv">
          <div class="k">รอกวาดลึก 80% (สำหรับ POC ปลายแท่ง)</div>
          <div class="v" style="color:#fcd34d;">${s.retest_80 ?? '-'}</div>
        </div>
        <div class="kv">
          <div class="k">ปลายไส้แนวพังกรอบ (Invalidation)</div>
          <div class="v" style="color:#fca5a5;">${s.post_wick ?? '-'}</div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-title">🛡️ แผนบริหารไม้กันขายหมู (SL / Partial 50% + BE + Trail H4)</div>
      <div class="grid2">
        <div class="kv">
          <div class="k">Stop Loss (ปลายไส้ ± 0.15 ATR)</div>
          <div class="v" style="color:#f87171;">${s.sl_price ?? '-'}</div>
        </div>
        <div class="kv">
          <div class="k">TP1 (RR 1:1.5 · ปิด 50% + กันทุน BE)</div>
          <div class="v" style="color:#34d399;">${s.tp1_price ?? '-'}</div>
        </div>
      </div>
      <div class="kv" style="margin-top:8px;">
        <div class="k">TP2 (RR 1:2.0 = ${s.tp2_price ?? '-'}) · <b>อีก 50% ที่เหลือปล่อยรัน Trailing SL ตาม Low/High ของ 2 แท่ง H4 ล่าสุด</b></div>
      </div>
    </div>
  `;
}

async function fetchSig(forceSound) {
  try {
    const r = await fetch('/api/sig_latest');
    const j = await r.json();
    const s = j.h4_sig || null;
    renderSig(s);
    if (s && s.sig_time && (s.sig_time !== lastSigTime || forceSound)) {
      const isNew = lastSigTime !== 0 && s.sig_time !== lastSigTime;
      lastSigTime = s.sig_time;
      if (isNew || forceSound) playChime();
    }
  } catch (e) {}
}

function onProvChange() {
  const p = document.getElementById('emProvider').value;
  if (p === 'icloud') { document.getElementById('emHost').value = 'smtp.mail.me.com'; document.getElementById('emPort').value = 587; }
  else if (p === 'gmail') { document.getElementById('emHost').value = 'smtp.gmail.com'; document.getElementById('emPort').value = 587; }
}

async function loadEmailCfg() {
  try {
    const r = await fetch('/api/email_config');
    const c = await r.json();
    document.getElementById('emEnabled').checked = !!c.enabled;
    document.getElementById('emProvider').value = c.provider || 'icloud';
    document.getElementById('emHost').value = c.smtp_host || 'smtp.mail.me.com';
    document.getElementById('emPort').value = c.smtp_port || 587;
    document.getElementById('emUser').value = c.username || '';
    document.getElementById('emPass').value = c.app_password || '';
    document.getElementById('emTo').value = c.to_email || '';
  } catch (e) {}
}

async function saveEmailCfg() {
  const st = document.getElementById('emStatus');
  st.textContent = 'กำลังบันทึก...';
  const payload = {
    enabled: document.getElementById('emEnabled').checked,
    provider: document.getElementById('emProvider').value,
    smtp_host: document.getElementById('emHost').value,
    smtp_port: Number(document.getElementById('emPort').value || 587),
    username: document.getElementById('emUser').value,
    app_password: document.getElementById('emPass').value,
    to_email: document.getElementById('emTo').value,
  };
  const r = await fetch('/api/email_config', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload) });
  const j = await r.json();
  st.textContent = j.ok ? '✅ บันทึกตั้งค่าอีเมล/iCloud เรียบร้อยแล้ว' : ('❌ ' + (j.error || 'ผิดพลาด'));
}

async function testEmail() {
  const st = document.getElementById('emStatus');
  st.textContent = 'กำลังทดสอบส่งอีเมล...';
  const r = await fetch('/api/email_test', { method: 'POST', headers: {'Content-Type':'application/json'}, body: '{}' });
  const j = await r.json();
  st.textContent = j.ok ? ('✅ ' + j.message) : ('❌ ' + (j.error || j.message || 'ส่งไม่สำเร็จ'));
}

loadEmailCfg();
fetchSig(true);
setInterval(() => fetchSig(false), 5000);
</script>
</body>
</html>
"""
