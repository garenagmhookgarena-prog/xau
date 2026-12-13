"""TradingView-Style Standalone Terminal:
Interactive Candlestick Chart + Thermal Liquidity Heatmap + Volume Profile +
Order Flow Footprint + Delta/CVD Sub-chart + Drawing Tools + AI Zone Analyst.
"""
from __future__ import annotations

import argparse
import csv
import json
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from config import OUTPUT_DIR, SYMBOL, setup_logger
from engines.atr_trade_guard import load_atr_guard_config, run_atr_guard_step, save_atr_guard_config
from engines.chart_data import fetch_tv_chart_bundle
from engines.footprint import fetch_live_footprint
from engines.llm_analyst import list_ollama_models
from engines.mt5_trader import close_or_cancel, get_account_and_orders, modify_position_or_order, send_manual_order
from engines.telegram_notifier import dispatch_telegram_signals, load_telegram_config, save_telegram_config
from engines.windows_notifier import load_mss_alert_config, notify_windows_async, save_mss_alert_config

log = setup_logger("mza.footprint_ui")
COMMON_FILES = Path.home() / "AppData" / "Roaming" / "MetaQuotes" / "Terminal" / "Common" / "Files"
MT5_LOCK = threading.Lock()

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="th">
<head>
<meta charset="utf-8">
<title>XAUUSDm Pro Terminal — TradingView + Heatmap + Footprint + AI</title>
<style>
  :root {
    --bg-root: #080b12;
    --bg-panel: #0d121d;
    --bg-elev: #131a29;
    --bg-hover: #1b2438;
    --bg-canvas: #0b0f19;
    --border-dim: rgba(148, 163, 184, 0.12);
    --border-mid: rgba(148, 163, 184, 0.22);
    --accent: #3b82f6;
    --accent-glow: rgba(59, 130, 246, 0.35);
    --gold: #f59e0b;
    --bull: #10b981;
    --bear: #f43f5e;
    --txt-hi: #f8fafc;
    --txt-md: #cbd5e1;
    --txt-lo: #7c8aa5;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  ::-webkit-scrollbar { width: 5px; height: 5px; }
  ::-webkit-scrollbar-track { background: var(--bg-root); }
  ::-webkit-scrollbar-thumb { background: #263147; border-radius: 99px; }
  ::-webkit-scrollbar-thumb:hover { background: #3b4b6b; }
  body { background: var(--bg-root); color: var(--txt-md); font-family: 'Inter', 'Plus Jakarta Sans', 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif; height: 100vh; display: flex; flex-direction: column; overflow: hidden; user-select: none; -webkit-font-smoothing: antialiased; }
  header { background: linear-gradient(180deg, rgba(19,26,41,0.96) 0%, rgba(12,17,28,0.98) 100%); backdrop-filter: blur(12px); border-bottom: 1px solid var(--border-dim); padding: 6px 12px; display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; box-shadow: 0 4px 20px rgba(0,0,0,0.42); z-index: 25; }
  .brand { display: flex; align-items: center; gap: 9px; }
  .brand h1 { font-size: 13.5px; font-weight: 800; color: var(--txt-hi); letter-spacing: 0.35px; display: flex; align-items: center; gap: 7px; }
  .brand h1::before { content: ''; width: 8px; height: 8px; border-radius: 50%; background: linear-gradient(135deg, #fbbf24, #f59e0b); box-shadow: 0 0 10px rgba(245,158,11,0.85); display: inline-block; }
  .price-pill { font-size: 13.5px; font-weight: 800; color: var(--txt-hi); font-variant-numeric: tabular-nums; background: linear-gradient(180deg, #172033 0%, #111827 100%); border: 1px solid var(--border-mid); padding: 3px 11px; border-radius: 8px; box-shadow: inset 0 1px 0 rgba(255,255,255,0.06), 0 2px 6px rgba(0,0,0,0.25); }
  .badge { font-size: 10.5px; padding: 3px 9px; border-radius: 99px; background: rgba(19,26,41,0.9); color: var(--txt-lo); border: 1px solid var(--border-dim); font-weight: 600; }
  .toolbar { display: flex; align-items: center; gap: 5px; font-size: 11.5px; flex-wrap: wrap; }
  .tb-group { display: inline-flex; align-items: center; gap: 2px; background: rgba(15,21,34,0.85); border: 1px solid var(--border-dim); border-radius: 8px; padding: 2px; }
  .tf-btn, .lyr-btn { background: transparent; color: var(--txt-lo); border: 1px solid transparent; border-radius: 6px; padding: 4px 8px; cursor: pointer; font-size: 11.5px; font-weight: 600; transition: all 0.15s cubic-bezier(0.16, 1, 0.3, 1); white-space: nowrap; }
  .tf-btn:hover, .lyr-btn:hover { background: var(--bg-hover); color: var(--txt-hi); }
  .tf-btn.active { background: linear-gradient(180deg, #3b82f6 0%, #2563eb 100%); color: #fff; border-color: rgba(96,165,250,0.5); box-shadow: 0 2px 10px var(--accent-glow); }
  .lyr-btn.active { background: rgba(59,130,246,0.16); color: #93c5fd; border-color: rgba(59,130,246,0.42); }
  .lyr-btn.heat.active { background: rgba(244,63,94,0.16); color: #fda4af; border-color: rgba(244,63,94,0.42); }
  .lyr-btn.vp-pro.active { background: rgba(245,158,11,0.18); color: #fcd34d; border-color: rgba(245,158,11,0.48); box-shadow: 0 0 10px rgba(245,158,11,0.16); }
  select, input { background: #121928; color: #e2e8f0; border: 1px solid var(--border-mid); border-radius: 7px; padding: 4px 7px; font-size: 11.5px; outline: none; transition: border-color 0.15s, box-shadow 0.15s; font-family: inherit; }
  select:focus, input:focus { border-color: var(--accent); box-shadow: 0 0 0 2px rgba(59,130,246,0.18); }
  .btn-green { background: linear-gradient(180deg, #10b981 0%, #059669 100%); color: #fff; border: 1px solid rgba(255,255,255,0.08); border-radius: 7px; padding: 4px 10px; cursor: pointer; font-weight: 600; font-size: 11.5px; transition: filter 0.14s, transform 0.08s, box-shadow 0.14s; box-shadow: 0 2px 6px rgba(0,0,0,0.25); white-space: nowrap; }
  .btn-green:hover { filter: brightness(1.1); }
  .btn-green:active { transform: translateY(1px); }

  .workspace { flex: 1; display: grid; grid-template-columns: 50px minmax(0, 1fr) 318px; min-height: 0; }
  .draw-bar { background: var(--bg-panel); border-right: 1px solid var(--border-dim); display: flex; flex-direction: column; align-items: center; padding: 8px 4px; gap: 3px; overflow-y: auto; }
  .draw-sep { width: 24px; height: 1px; background: var(--border-dim); margin: 4px 0; flex-shrink: 0; }
  .tool-btn { width: 38px; height: 35px; border-radius: 8px; border: 1px solid transparent; background: transparent; color: var(--txt-lo); cursor: pointer; font-size: 11px; font-weight: 700; display: flex; align-items: center; justify-content: center; flex-shrink: 0; transition: all 0.15s ease; position: relative; }
  .tool-btn svg { width: 17px; height: 17px; stroke: currentColor; fill: none; stroke-width: 1.75; stroke-linecap: round; stroke-linejoin: round; }
  .tool-btn:hover { background: var(--bg-hover); color: var(--txt-hi); }
  .tool-btn.active { background: rgba(59,130,246,0.2); color: #93c5fd; border-color: rgba(59,130,246,0.5); box-shadow: 0 0 12px rgba(59,130,246,0.18); }
  .tool-btn.toggle-on { background: rgba(245,158,11,0.18); color: #fcd34d; border-color: rgba(245,158,11,0.48); }

  .chart-area { position: relative; display: flex; flex-direction: column; min-width: 0; min-height: 0; background: var(--bg-canvas); }
  #replayBar { display: none; position: relative; z-index: 16; background: linear-gradient(90deg, rgba(24,31,49,0.98) 0%, rgba(17,23,37,0.98) 100%); border-bottom: 1px solid rgba(250,204,21,0.28); padding: 6px 12px; align-items: center; gap: 7px; font-size: 11.5px; flex-wrap: wrap; box-shadow: 0 4px 14px rgba(0,0,0,0.35); }
  #ohlcHud { position: absolute; top: 8px; left: 10px; z-index: 5; font-family: 'Inter', 'Segoe UI', sans-serif; font-variant-numeric: tabular-nums; font-size: 11.5px; color: #e2e8f0; background: rgba(11,15,25,0.82); backdrop-filter: blur(10px); border: 1px solid var(--border-dim); padding: 4px 11px; border-radius: 8px; pointer-events: none; box-shadow: 0 4px 12px rgba(0,0,0,0.28); transition: top 0.15s ease; }
  #tvQuickTrade { position: absolute; top: 38px; left: 10px; z-index: 6; display: flex; align-items: center; gap: 4px; background: rgba(13,18,29,0.88); backdrop-filter: blur(10px); border: 1px solid var(--border-dim); border-radius: 8px; padding: 3px 6px; font-size: 11px; box-shadow: 0 4px 14px rgba(0,0,0,0.32); transition: top 0.15s ease; }
  #stagedConfirmBar { display: none; position: absolute; top: 72px; left: 10px; z-index: 6; align-items: center; gap: 6px; background: rgba(19,26,41,0.95); backdrop-filter: blur(10px); border: 1px solid rgba(250,204,21,0.55); border-radius: 8px; padding: 5px 10px; font-size: 11px; box-shadow: 0 6px 18px rgba(0,0,0,0.45); transition: top 0.15s ease; }
  .chart-area.replay-on #ohlcHud { top: 48px; }
  .chart-area.replay-on #tvQuickTrade { top: 78px; }
  .chart-area.replay-on #stagedConfirmBar { top: 112px; }
  #mainCanvas { width: 100%; flex: 1; min-height: 180px; display: block; cursor: crosshair; background: var(--bg-canvas); }
  #paneSplitter { height: 5px; background: #111827; border-top: 1px solid var(--border-dim); border-bottom: 1px solid var(--border-dim); cursor: ns-resize; transition: background 0.15s; }
  #paneSplitter:hover { background: var(--accent); }
  .sub-pane { display: flex; flex-direction: column; background: var(--bg-canvas); }
  .sub-hdr { height: 26px; background: var(--bg-panel); border-bottom: 1px solid var(--border-dim); padding: 0 10px; display: flex; align-items: center; justify-content: space-between; font-size: 11px; color: var(--txt-lo); }
  #deltaCanvas { width: 100%; display: block; background: var(--bg-canvas); }

  .sidebar { background: var(--bg-panel); border-left: 1px solid var(--border-dim); display: flex; flex-direction: column; min-height: 0; min-width: 0; overflow-x: hidden; }
  .side-sec { padding: 11px 13px; border-bottom: 1px solid var(--border-dim); background: linear-gradient(180deg, rgba(255,255,255,0.012) 0%, transparent 100%); }
  .side-sec h2 { font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.75px; color: #94a3b8; margin-bottom: 7px; font-weight: 800; display: flex; align-items: center; gap: 5px; }
  .ai-text { font-size: 12px; color: #e2e8f0; line-height: 1.48; }
  .ai-reply { font-size: 11.5px; color: #93c5fd; margin-top: 6px; line-height: 1.45; background: rgba(59,130,246,0.08); border-radius: 6px; padding: 4px 7px; }
  .ai-reply:empty { display: none; }
  .cmd-box { display: flex; gap: 6px; margin-top: 8px; }
  .cmd-box input { flex: 1; }
  .zones-list { flex: 1; overflow-y: auto; padding: 10px 12px; display: flex; flex-direction: column; gap: 8px; }
  .zone-card { background: linear-gradient(145deg, #141c2c 0%, #101725 100%); border: 1px solid var(--border-dim); border-left-width: 3px; border-radius: 9px; padding: 9px 11px; font-size: 12px; cursor: pointer; transition: all 0.16s ease; box-shadow: 0 2px 8px rgba(0,0,0,0.2); }
  .zone-card:hover { border-color: rgba(148,163,184,0.32); background: linear-gradient(145deg, #192338 0%, #141c2d 100%); transform: translateY(-1px); box-shadow: 0 6px 14px rgba(0,0,0,0.32); }
  .zone-card.DEMAND { border-left-color: var(--bull); }
  .zone-card.SUPPLY { border-left-color: var(--bear); }
  .z-top { display: flex; justify-content: space-between; font-weight: 700; margin-bottom: 3px; color: var(--txt-hi); }
  .z-meta { font-size: 11px; color: var(--txt-lo); }
  .z-ai { font-size: 11px; color: #93c5fd; margin-top: 4px; }
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>XAUUSDm Pro Terminal</h1>
    <span class="price-pill" id="lastClose">---</span>
    <span class="badge" id="srcNote">Tick-Rule &amp; Density Proxy (MT5 CFD)</span>
  </div>
  <div class="toolbar">
    <div class="tb-group">
      <button class="tf-btn" onclick="setTf('M1', this)">M1</button>
      <button class="tf-btn active" onclick="setTf('M5', this)">M5</button>
      <button class="tf-btn" onclick="setTf('M15', this)">M15</button>
      <button class="tf-btn" onclick="setTf('M30', this)">M30</button>
      <button class="tf-btn" onclick="setTf('H1', this)">H1</button>
      <button class="tf-btn" onclick="setTf('H4', this)">H4</button>
      <button class="tf-btn" onclick="setTf('D1', this)">D1</button>
    </div>
    <button class="lyr-btn" id="btnReplay" onclick="toggleReplay()" style="color:#fcd34d;border-color:rgba(245,158,11,0.45);background:rgba(245,158,11,0.1);">⏪ Replay</button>
    <div class="tb-group">
      <button class="lyr-btn heat active" id="btnHeat" onclick="toggleLayer('heat', this)">Heatmap</button>
      <button class="lyr-btn active" id="btnZones" onclick="toggleLayer('zones', this)">Zones</button>
      <button class="lyr-btn" id="btnSignals" onclick="toggleLayer('signals', this)">Signals</button>
      <button class="lyr-btn" id="btnPaExh" onclick="toggleLayer('paExh', this)" title="เปิด/ปิด Price Action ที่จุดหมดแรง (2-Bar Pinbar / Inside Bar + EMA50/200 + ATR สีฟ้า)">PA</button>
      <button class="lyr-btn active" id="btnSqz200" onclick="toggleLayer('sqz200', this)" title="ไฮไลท์จุดระเบิด: เส้น EMA 20/50/200 บีบตัวชิดกันแล้วตัด 200 (Squeeze Break)">⚡ SQZ-200</button>
      <button class="lyr-btn" id="btnStruct" onclick="toggleLayer('struct', this)">Structure</button>
      <button class="lyr-btn" id="btnFp" onclick="toggleLayer('fp', this)">Footprint</button>
      <button class="lyr-btn" id="btnSpots" onclick="toggleLayer('spots', this)">+/- Spots</button>
    </div>
    <div class="tb-group" title="เช็กไส้ในของกรอบสะสม (Accumulation / AMD) ล่าสุดอันเดียว: แยกกวาดหลอก (LVN) vs พังจริง และลบบล็อกเก่าอัตโนมัติ">
      <button class="lyr-btn vp-pro active" id="btnVp" onclick="toggleLayer('vp', this)">📦 บล็อกเช็กกวาด/พัง</button>
      <button class="lyr-btn" onclick="activateFrvpTool()" title="ลากคลุมกรอบที่สนใจเอง 1 บล็อก (ลบบล็อกเก่าอัตโนมัติ)" style="color:#38bdf8;">🎯 ลากเช็กกรอบ</button>
      <button class="lyr-btn active" id="btnH4Sig" onclick="toggleLayer('h4sig', this)" title="กรอบ H4 SIG (POC + จุดรีเทส 60-61.8% + H6/H8/D1)" style="color:#fbbf24;">🧭 H4 SIG</button>
      <button class="lyr-btn active" id="btnMpFrames" onclick="toggleLayer('mpFrames', this)" title="กรอบวัน 07:00 (±$5) + กรอบ ATH + กรอบปลายไส้สัมผัสหลายจุด + จุดเช็ค H1" style="color:#fde047;">📏 กรอบวัน+ปลายไส้</button>
      <button class="lyr-btn" id="btnSigWin" onclick="openSigAlertWindow()" title="เปิดหน้าต่างแจ้งรายละเอียด H4 SIG พร้อมเสียง + ตั้งค่า Email / iCloud Mail" style="color:#38bdf8;">📢 หน้าต่าง SIG</button>
      <button class="lyr-btn" id="btnD1Sig" onclick="toggleLayer('d1sig', this)" title="กรอบ D1 SIG (5 รูปแบบ + แท่งนับ ภาพใหญ่รายวัน)" style="color:#c084fc;">🏛️ D1 SIG</button>
      <button class="lyr-btn" id="btnS1Rej" onclick="toggleS1Reject(this)" title="จับ S1 (1 วิ) MSS ยืนยันรีเจกชันใน AI Zone / H4 SIG" style="color:#4ade80;">⚡ S1 Reject</button>
      <button class="lyr-btn active" id="btnBlkAlert" onclick="toggleLayer('blkAlert', this)" title="เปิด/ปิด แจ้งเตือน Windows เมื่อกล่องสะสมเกิด SPRING / UTAD / พังจริง + MSS" style="color:#fbbf24;">🔔 เตือนกล่อง+MSS</button>
    </div>
    <div class="tb-group">
      <span style="color:var(--txt-lo);padding-left:5px;">Step</span>
      <select id="stepSel" onchange="loadChart()" style="border:none;background:transparent;padding:2px 4px;">
        <option value="0.25">0.25</option>
        <option value="0.5" selected>0.50</option>
        <option value="1.0">1.00</option>
        <option value="2.0">2.00</option>
      </select>
      <span style="color:var(--txt-lo);">FP</span>
      <select id="fpSel" onchange="loadChart(false)" style="border:none;background:transparent;padding:2px 4px;">
        <option value="300">300b</option>
        <option value="500" selected>500b</option>
        <option value="1000">1000b</option>
        <option value="1500">1500b</option>
      </select>
      <span style="color:var(--txt-lo);">Bars</span>
      <select id="barsSel" onchange="loadChart(true)" style="border:none;background:transparent;padding:2px 4px;">
        <option value="500">500</option>
        <option value="1500" selected>1500</option>
        <option value="3000">3000</option>
      </select>
    </div>
    <button class="btn-green" onclick="openIndModal()">+ Indicators</button>
    <button class="lyr-btn" id="btnCleanMode" onclick="toggleCleanMode()" title="โหมดกราฟสะอาด: ซ่อนเส้นรกๆ เหลือเฉพาะแท่งเทียน + โซน AI + ออเดอร์">✨ Clean</button>
    <button class="btn-green" style="background:linear-gradient(180deg,#0ea5e9,#0284c7);" onclick="openTgModal()" title="ตั้งค่าและส่งซิกแนล Buy/Sell Limit เข้า Telegram">✈ Telegram</button>
    <button class="lyr-btn active" id="btnMssAlert" onclick="toggleMssAlert()" title="เปิด/ปิดแจ้งเตือน MSS เด้งผ่าน Windows">🔔 MSS</button>
    <div class="tb-group">
      <button class="lyr-btn" onclick="zoomStep(0.8)" title="Zoom In">+</button>
      <button class="lyr-btn" onclick="zoomStep(1.25)" title="Zoom Out">−</button>
      <button class="lyr-btn active" id="btnAutoY" onclick="toggleAutoY()" title="Auto-fit Price Axis">Auto Y</button>
      <button class="lyr-btn" style="color:#c084fc;" onclick="zoomFootprint()">FP Zoom</button>
      <button class="lyr-btn" style="color:#60a5fa;" onclick="resetView()">Fit</button>
    </div>
    <button class="btn-green" style="background:linear-gradient(180deg,#dc2626,#991b1b);" onclick="clearDrawings()" title="ลบวัตถุที่วาดทั้งหมด">ลบเส้น</button>
    <input type="color" id="gridColPick" value="#2a2e39" onchange="setGridColor(this.value)" title="ปรับสีเส้นกริด" style="width:24px;height:24px;padding:1px;cursor:pointer;vertical-align:middle;">
    <input type="color" id="sigBuyColPick" value="#22d3ee" oninput="setSigColor('buy', this.value)" title="ปรับสีกรอบ H4 SIG BUY" style="width:24px;height:24px;padding:1px;cursor:pointer;vertical-align:middle;">
    <input type="color" id="sigSellColPick" value="#fb923c" oninput="setSigColor('sell', this.value)" title="ปรับสีกรอบ H4 SIG SELL" style="width:24px;height:24px;padding:1px;cursor:pointer;vertical-align:middle;">
    <input type="color" id="sig05ColPick" value="#facc15" oninput="setSigColor('grid05', this.value)" title="ปรับสีเส้น 0/5 ในกรอบ SIG" style="width:24px;height:24px;padding:1px;cursor:pointer;vertical-align:middle;">
    <button class="lyr-btn active" id="btnToggleSide" onclick="toggleSidebar()" title="พับ/เปิดหน้าต่างมุมขวา">◨</button>
  </div>
</header>

<!-- Indicators Modal -->
<div id="indModal" style="display:none;position:fixed;inset:0;background:rgba(8,11,18,0.72);backdrop-filter:blur(6px);z-index:50;align-items:center;justify-content:center;">
  <div style="background:#141926;border:1px solid #2b3448;border-radius:12px;width:520px;max-width:94vw;max-height:86vh;overflow-y:auto;padding:18px;box-shadow:0 20px 60px rgba(0,0,0,0.68);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
      <h3 style="font-size:14px;color:#f0b90b;">Indicators &amp; Custom Slot</h3>
      <button onclick="closeIndModal()" style="background:none;border:none;color:#9ca3af;font-size:16px;cursor:pointer;">✕</button>
    </div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;font-size:12px;margin-bottom:12px;">
      <label><input type="checkbox" id="ind-heat" checked onchange="syncIndCheck('heat', this.checked)"> Liquidity Heatmap</label>
      <label><input type="checkbox" id="ind-zones" checked onchange="syncIndCheck('zones', this.checked)"> Key Zones (AI)</label>
      <label><input type="checkbox" id="ind-struct" onchange="syncIndCheck('struct', this.checked)"> Market Structure</label>
      <label><input type="checkbox" id="ind-paExh" onchange="syncIndCheck('paExh', this.checked)"> Price Action (Exhaustion)</label>
      <label><input type="checkbox" id="ind-sqz200" checked onchange="syncIndCheck('sqz200', this.checked)"> Squeeze Break 200 (⚡)</label>
      <label><input type="checkbox" id="ind-vp" onchange="syncIndCheck('vp', this.checked)"> Volume Profile</label>
      <label><input type="checkbox" id="ind-fp" onchange="syncIndCheck('fp', this.checked)"> Order Flow Footprint</label>
      <label><input type="checkbox" id="ind-ema20" onchange="toggleBuiltIn('ema20', this.checked)"> EMA 20</label>
      <label><input type="checkbox" id="ind-ema50" onchange="toggleBuiltIn('ema50', this.checked)"> EMA 50</label>
      <label><input type="checkbox" id="ind-ema200" onchange="toggleBuiltIn('ema200', this.checked)"> EMA 200</label>
      <label><input type="checkbox" id="ind-bb" onchange="toggleBuiltIn('bb', this.checked)"> Bollinger Bands (20,2)</label>
      <label style="grid-column:span 2;"><input type="checkbox" id="ind-macdl" onchange="toggleBuiltIn('macdl', this.checked)"> MACD Leader [LazyBear] (Sub-pane)</label>
      <label style="grid-column:span 2;"><input type="checkbox" id="ind-wtpro" onchange="toggleBuiltIn('wtpro', this.checked)"> Wave Trend Pro + Squeeze (Sub-pane)</label>
      <label style="grid-column:span 2;"><input type="checkbox" id="ind-impmacd" onchange="toggleBuiltIn('impmacd', this.checked)"> Impulse MACD [LazyBear] (34,9) (Sub-pane)</label>
    </div>
    <div id="sigTierSettings" style="border-top:1px solid #2a2e39;padding:7px 0;margin-bottom:4px;font-size:11px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
      <span style="color:#089981;font-weight:600;">Signals (เลือกระดับ):</span>
      <label><input type="checkbox" id="sigTierAPlus" onchange="updateSigCfg()" checked> A+ (SNIPER)</label>
      <label><input type="checkbox" id="sigTierA" onchange="updateSigCfg()" checked> A (MASTER_WK)</label>
      <label><input type="checkbox" id="sigTierB" onchange="updateSigCfg()"> B (WATCH)</label>
      <label><input type="checkbox" id="sigZoneOnly" onchange="updateSigCfg()"> เฉพาะบนโซน</label>
      <label><input type="checkbox" id="sigAsymHoldMid3" onchange="updateSigCfg()" checked> Asym-1: สวนเทรนด์ต้องมี HoldMid3</label>
    </div>
    <div id="liqWallSettings" style="border-top:1px solid #2a2e39;padding:7px 0;margin-bottom:4px;font-size:11px;display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
      <label style="color:#c084fc;font-weight:600;"><input type="checkbox" id="lwShow" onchange="updateLwCfg()" checked> Liquidity Wall Lines (2 ฝั่ง)</label>
      สี <input type="color" id="lwCol" value="#a855f7" onchange="updateLwCfg()" style="width:20px;height:15px;border:none;background:none;vertical-align:middle;">
      หนา <input id="lwWidth" type="number" step="0.2" min="0.5" max="5" value="1.4" onchange="updateLwCfg()" style="width:38px;padding:1px 3px;">
      เส้น <select id="lwStyle" onchange="updateLwCfg()" style="padding:1px;font-size:10px;"><option value="dash">ประ</option><option value="solid">ทึบ</option><option value="dot">จุด</option></select>
      <label><input type="checkbox" id="lwTfM5" onchange="updateLwCfg()" checked> M5</label>
      <label><input type="checkbox" id="lwTfM15" onchange="updateLwCfg()" checked> M15</label>
      <label><input type="checkbox" id="lwTfH1" onchange="updateLwCfg()" checked> H1</label>
      <label><input type="checkbox" id="lwTfH4" onchange="updateLwCfg()" checked> H4</label>
    </div>
    <div id="wtProSettings" style="border-top:1px solid #2a2e39;padding:8px 0;margin-bottom:4px;font-size:11px;">
      <div style="color:#00E676;font-weight:600;margin-bottom:5px;">Wave Trend Pro + Squeeze (ตั้งค่าได้ทุกอย่าง)</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px 8px;align-items:center;">
        <div>WT Ch <input id="wtChLen" type="number" min="1" value="10" onchange="updateWtProCfg()" style="width:40px;padding:1px 3px;"> Avg <input id="wtAvgLen" type="number" min="1" value="21" onchange="updateWtProCfg()" style="width:40px;padding:1px 3px;"> Sig <input id="wtSigLen" type="number" min="1" value="4" onchange="updateWtProCfg()" style="width:36px;padding:1px 3px;"></div>
        <div>OB <input id="wtObLvl" type="number" value="60" onchange="updateWtProCfg()" style="width:42px;padding:1px 3px;"> OS <input id="wtOsLvl" type="number" value="-60" onchange="updateWtProCfg()" style="width:44px;padding:1px 3px;"> LB <input id="wtZoneLb" type="number" min="1" value="5" onchange="updateWtProCfg()" style="width:36px;padding:1px 3px;"></div>
        <div>OBx <input id="wtObExt" type="number" value="80" onchange="updateWtProCfg()" style="width:42px;padding:1px 3px;"> OSx <input id="wtOsExt" type="number" value="-80" onchange="updateWtProCfg()" style="width:44px;padding:1px 3px;"></div>
        <div>MinScore <input id="wtMinScore" type="number" min="1" max="7" value="4" onchange="updateWtProCfg()" style="width:36px;padding:1px 3px;"> Mom% <input id="wtMinMom" type="number" min="0" max="100" value="40" onchange="updateWtProCfg()" style="width:42px;padding:1px 3px;"></div>
        <div style="grid-column:span 2;">EMAs: ติ๊กเปิด/ปิด + ปรับความยาว/สี/ความหนา แยกทีละเส้นด้านล่าง</div>
        <label><input type="checkbox" id="wtShowEarly" onchange="updateWtProCfg()" checked> Early Signals</label>
        <label><input type="checkbox" id="wtShowConf" onchange="updateWtProCfg()" checked> Confirmed BUY/SELL</label>
        <label><input type="checkbox" id="wtInclCont" onchange="updateWtProCfg()" checked> Trend Continuation</label>
        <label><input type="checkbox" id="wtBlockCounter" onchange="updateWtProCfg()"> Block Strong Counter</label>
        <label><input type="checkbox" id="wtShowDiv" onchange="updateWtProCfg()" checked> Divergence</label>
        <div>PivL <input id="wtPivL" type="number" min="1" value="5" onchange="updateWtProCfg()" style="width:34px;padding:1px 3px;"> PivR <input id="wtPivR" type="number" min="1" value="5" onchange="updateWtProCfg()" style="width:34px;padding:1px 3px;"> <label><input type="checkbox" id="wtShowHid" onchange="updateWtProCfg()"> Hid</label></div>
        <div>DivMin <input id="wtRngMin" type="number" min="1" value="5" onchange="updateWtProCfg()" style="width:36px;padding:1px 3px;"> Max <input id="wtRngMax" type="number" min="5" value="60" onchange="updateWtProCfg()" style="width:38px;padding:1px 3px;"> Rec <input id="wtDivRecent" type="number" min="1" value="20" onchange="updateWtProCfg()" style="width:36px;padding:1px 3px;"></div>
        <div>SwLen <input id="wtSwLen" type="number" min="2" value="5" onchange="updateWtProCfg()" style="width:36px;padding:1px 3px;"> <label><input type="checkbox" id="wtShowSR" onchange="updateWtProCfg()" checked> S/R</label> <label><input type="checkbox" id="wtShowBos" onchange="updateWtProCfg()"> BOS/CHoCH</label></div>
        <div style="grid-column:span 2;"><label><input type="checkbox" id="wtShowRisk" onchange="updateWtProCfg()" checked> SL/TP</label> ATR <input id="wtAtrLen" type="number" min="1" value="14" onchange="updateWtProCfg()" style="width:36px;padding:1px 3px;"> SLx <input id="wtSlMult" type="number" step="0.1" min="0.1" value="1.5" onchange="updateWtProCfg()" style="width:40px;padding:1px 3px;"> TP1 <input id="wtTp1R" type="number" step="0.1" min="0.1" value="1.5" onchange="updateWtProCfg()" style="width:40px;padding:1px 3px;"> TP2 <input id="wtTp2R" type="number" step="0.1" min="0.1" value="3.0" onchange="updateWtProCfg()" style="width:40px;padding:1px 3px;"> <label><input type="checkbox" id="wtOnlyLatest" onchange="updateWtProCfg()" checked> Latest</label></div>
        <div style="grid-column:span 2;border-top:1px dashed #2a2e39;padding-top:4px;margin-top:2px;">
          <span style="color:#22d3ee;font-weight:600;">Squeeze (การบีบตัว):</span>
          <label><input type="checkbox" id="wtShowSqzDots" onchange="updateWtProCfg()" checked> จุดบีบตัว</label>
          <label><input type="checkbox" id="wtShowSqzHist" onchange="updateWtProCfg()" checked> SQZ Hist</label>
          <label><input type="checkbox" id="wtSqzGate" onchange="updateWtProCfg()"> ยิงเฉพาะหลุด Squeeze</label>
          <label><input type="checkbox" id="wtShowDash" onchange="updateWtProCfg()" checked> Dashboard</label>
        </div>
        <div style="grid-column:span 2;">BB <input id="wtSqzBB" type="number" min="1" value="20" onchange="updateWtProCfg()" style="width:36px;padding:1px 3px;"> / <input id="wtSqzBBMult" type="number" step="0.1" value="2.0" onchange="updateWtProCfg()" style="width:40px;padding:1px 3px;"> | KC <input id="wtSqzKC" type="number" min="1" value="20" onchange="updateWtProCfg()" style="width:36px;padding:1px 3px;"> / <input id="wtSqzKCMult" type="number" step="0.1" value="1.5" onchange="updateWtProCfg()" style="width:40px;padding:1px 3px;"></div>
        <div style="grid-column:span 2;border-top:1px dashed #2a2e39;padding-top:4px;margin-top:2px;">
          <span style="color:#f59e0b;font-weight:600;">ปรับเส้น &amp; สีละเอียด (EMAs / Wave / S&amp;R / Div / SL-TP / Squeeze):</span>
        </div>
        <div style="grid-column:span 2;display:grid;grid-template-columns:1fr 1fr;gap:3px 6px;align-items:center;">
          <div><label><input type="checkbox" id="wtEma1Show" onchange="updateWtProCfg()" checked> EMA1</label> <input id="wtLen1" type="number" min="1" value="20" onchange="updateWtProCfg()" style="width:36px;padding:1px 2px;"> <input type="color" id="wtEma1Col" value="#00E5FF" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> W <input id="wtEma1W" type="number" step="0.2" min="0.5" max="5" value="1.2" onchange="updateWtProCfg()" style="width:34px;padding:1px 2px;"> <select id="wtEma1St" onchange="updateWtProCfg()" style="padding:1px;font-size:10px;"><option value="solid">ทึบ</option><option value="dash">ประ</option><option value="dot">จุด</option></select></div>
          <div><label><input type="checkbox" id="wtEma2Show" onchange="updateWtProCfg()" checked> EMA2</label> <input id="wtLen2" type="number" min="1" value="50" onchange="updateWtProCfg()" style="width:36px;padding:1px 2px;"> <input type="color" id="wtEma2Col" value="#2979FF" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> W <input id="wtEma2W" type="number" step="0.2" min="0.5" max="5" value="1.2" onchange="updateWtProCfg()" style="width:34px;padding:1px 2px;"> <select id="wtEma2St" onchange="updateWtProCfg()" style="padding:1px;font-size:10px;"><option value="solid">ทึบ</option><option value="dash">ประ</option><option value="dot">จุด</option></select></div>
          <div><label><input type="checkbox" id="wtEma3Show" onchange="updateWtProCfg()" checked> EMA3</label> <input id="wtLen3" type="number" min="1" value="100" onchange="updateWtProCfg()" style="width:38px;padding:1px 2px;"> <input type="color" id="wtEma3Col" value="#FFB300" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> W <input id="wtEma3W" type="number" step="0.2" min="0.5" max="5" value="1.8" onchange="updateWtProCfg()" style="width:34px;padding:1px 2px;"> <select id="wtEma3St" onchange="updateWtProCfg()" style="padding:1px;font-size:10px;"><option value="solid">ทึบ</option><option value="dash">ประ</option><option value="dot">จุด</option></select></div>
          <div><label><input type="checkbox" id="wtEma4Show" onchange="updateWtProCfg()" checked> EMA4</label> <input id="wtLen4" type="number" min="1" value="200" onchange="updateWtProCfg()" style="width:38px;padding:1px 2px;"> <input type="color" id="wtEma4Col" value="#E040FB" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> W <input id="wtEma4W" type="number" step="0.2" min="0.5" max="5" value="2.0" onchange="updateWtProCfg()" style="width:34px;padding:1px 2px;"> <select id="wtEma4St" onchange="updateWtProCfg()" style="padding:1px;font-size:10px;"><option value="solid">ทึบ</option><option value="dash">ประ</option><option value="dot">จุด</option></select></div>
          <div>WT1 Bull <input type="color" id="wtBullCol" value="#00E676" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> Bear <input type="color" id="wtBearCol" value="#FF1744" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> W <input id="wt1W" type="number" step="0.2" min="0.5" max="5" value="2.0" onchange="updateWtProCfg()" style="width:36px;padding:1px 2px;"></div>
          <div>WT2 <input type="color" id="wt2Col" value="#cbd5e1" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> W <input id="wt2W" type="number" step="0.2" min="0.5" max="5" value="1.2" onchange="updateWtProCfg()" style="width:36px;padding:1px 2px;"> <label><input type="checkbox" id="wtShowMomHist" onchange="updateWtProCfg()" checked> Mom</label></div>
          <div>S/R Res <input type="color" id="wtSrResCol" value="#FF1744" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> Sup <input type="color" id="wtSrSupCol" value="#00E676" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> W <input id="wtSrW" type="number" step="0.2" min="0.5" max="5" value="1.0" onchange="updateWtProCfg()" style="width:34px;padding:1px 2px;"> <select id="wtSrSt" onchange="updateWtProCfg()" style="padding:1px;font-size:10px;"><option value="dot">จุด</option><option value="dash">ประ</option><option value="solid">ทึบ</option></select></div>
          <div>Div <input type="color" id="wtDivBullCol" value="#00E676" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;">/<input type="color" id="wtDivBearCol" value="#FF1744" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> W <input id="wtDivW" type="number" step="0.2" min="0.5" max="5" value="2.0" onchange="updateWtProCfg()" style="width:34px;padding:1px 2px;"> | Risk W <input id="wtRiskW" type="number" step="0.2" min="0.5" max="5" value="1.1" onchange="updateWtProCfg()" style="width:34px;padding:1px 2px;"></div>
          <div>SQZ จุดบีบ <input type="color" id="wtSqzOnCol" value="#22d3ee" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> คลาย <input type="color" id="wtSqzOffCol" value="#94a3b8" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> ขนาด <input id="wtSqzDotSize" type="number" step="0.1" min="0.5" max="2.5" value="1.0" onchange="updateWtProCfg()" style="width:36px;padding:1px 2px;"></div>
          <div>SL <input type="color" id="wtSlCol" value="#FF1744" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"> TP <input type="color" id="wtTpCol" value="#00E676" onchange="updateWtProCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"></div>
        </div>
      </div>
    </div>
    <div id="macdlSettings" style="border-top:1px solid #2a2e39;padding:8px 0;margin-bottom:4px;font-size:11px;display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
      <span style="color:#f0b90b;font-weight:600;">MACDL:</span>
      Fast <input id="macdlShort" type="number" min="1" value="8" onchange="updateMacdlCfg()" style="width:46px;padding:2px 4px;">
      Slow <input id="macdlLong" type="number" min="1" value="21" onchange="updateMacdlCfg()" style="width:46px;padding:2px 4px;">
      Sig <input id="macdlSig" type="number" min="1" value="5" onchange="updateMacdlCfg()" style="width:44px;padding:2px 4px;">
      <label><input type="checkbox" id="macdlSqzCoupled" onchange="updateMacdlCfg()" checked> SQZ Coupled</label>
      <label><input type="checkbox" id="macdlShowMACD" onchange="updateMacdlCfg()"> MACD</label>
      <label><input type="checkbox" id="macdlShowSignal" onchange="updateMacdlCfg()"> Signal</label>
    </div>
    <div id="ictMasterSettings" style="border-top:1px solid #2a2e39;padding:8px 0;margin-bottom:4px;font-size:11px;">
      <div style="color:#38bdf8;font-weight:600;margin-bottom:5px;">ICT Master Suite (ตั้งค่าแต่งได้)</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:5px;align-items:center;">
        <label><input type="checkbox" id="ictShowPD" onchange="updateIctCfg()"> PDH / PDL / 50% <input type="color" id="ictColPD" value="#b2b5be" onchange="updateIctCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"></label>
        <label><input type="checkbox" id="ictShowPW" onchange="updateIctCfg()"> PWH / PWL <input type="color" id="ictColPW" value="#42a5f5" onchange="updateIctCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"></label>
        <label><input type="checkbox" id="ictShowOpens" onchange="updateIctCfg()"> Day/08:30/09:30 <input type="color" id="ictColOpen" value="#ffca28" onchange="updateIctCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"></label>
        <label><input type="checkbox" id="ictShowADR" onchange="updateIctCfg()"> ADR High/Low <input type="color" id="ictColADR" value="#26c6da" onchange="updateIctCfg()" style="width:18px;height:14px;border:none;background:none;vertical-align:middle;"></label>
        <label><input type="checkbox" id="ictShowOTE" onchange="updateIctCfg()"> OTE 62–79% &amp; 50%</label>
        <label><input type="checkbox" id="ictShowWyckoff" onchange="updateIctCfg()"> Wyckoff Cycle</label>
        <label><input type="checkbox" id="ictShowFVG" onchange="updateIctCfg()"> FVG <input type="color" id="ictColFvgBull" value="#089981" onchange="updateIctCfg()" style="width:16px;height:14px;border:none;background:none;vertical-align:middle;"><input type="color" id="ictColFvgBear" value="#f23645" onchange="updateIctCfg()" style="width:16px;height:14px;border:none;background:none;vertical-align:middle;"></label>
        <label><input type="checkbox" id="ictShowIFVG" onchange="updateIctCfg()"> IFVG <input type="color" id="ictColIfvgBull" value="#00bcd4" onchange="updateIctCfg()" style="width:16px;height:14px;border:none;background:none;vertical-align:middle;"><input type="color" id="ictColIfvgBear" value="#ff9800" onchange="updateIctCfg()" style="width:16px;height:14px;border:none;background:none;vertical-align:middle;"></label>
        <div style="grid-column:span 2;display:flex;gap:8px;align-items:center;margin-top:2px;flex-wrap:wrap;">
          <label><input type="checkbox" id="ictShowOB" onchange="updateIctCfg()"> <span style="color:#f0b90b;">OB/iOB (ICT)</span></label>
          Bull <input type="color" id="ictColObBull" value="#10b981" onchange="updateIctCfg()" style="width:20px;height:15px;border:none;background:none;vertical-align:middle;">
          Bear <input type="color" id="ictColObBear" value="#ef4444" onchange="updateIctCfg()" style="width:20px;height:15px;border:none;background:none;vertical-align:middle;">
          โปร่งใส ICT OB <input type="range" id="ictObAlpha" min="3" max="50" value="12" oninput="updateIctCfg()" style="width:65px;">
        </div>
      </div>
    </div>
    <div style="border-top:1px solid #2a2e39;padding:8px 0;margin-bottom:4px;font-size:11px;">
      <div style="color:#089981;font-weight:600;margin-bottom:5px;">Research Indicators (เปิด/ปิดได้ ไม่รกกราฟ)</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:5px;">
        <label><input type="checkbox" id="resSqueezeBox" onchange="updateResIndCfg()"> Post-Sweep Squeeze Box</label>
        <label><input type="checkbox" id="resMidHold" onchange="updateResIndCfg()"> Midpoint Hold (3/3)</label>
        <label><input type="checkbox" id="resStallGuard" onchange="updateResIndCfg()"> London Fix &amp; Stall Guard</label>
        <label><input type="checkbox" id="resDangerBadge" onchange="updateResIndCfg()"> No-Trade Danger Filter</label>
      </div>
    </div>
    <div style="border-top:1px solid #2a2e39;padding-top:10px;">
      <div style="font-size:11px;color:#8b949e;margin-bottom:6px;">เพิ่มอินดิเคเตอร์เอง (ตัวอย่าง: <b>EMA(9)</b>, <b>SMA(21)</b>, <b>BB(20,2)</b>, <b>MACDL(12,26,9)</b>, <b>LINE(3620)</b>)</div>
      <div style="display:flex;gap:6px;">
        <input id="customIndInput" type="text" placeholder="เช่น EMA(14), SMA(100) หรือ MACDL(12,26,9)" style="flex:1;" onkeydown="if(event.key==='Enter')addCustomInd()">
        <button class="btn-green" onclick="addCustomInd()">Add</button>
      </div>
    <div id="customIndList" style="margin-top:8px;display:flex;flex-wrap:wrap;gap:5px;"></div>
    </div>
  </div>
</div>

<!-- Telegram Signal Modal -->
<div id="tgModal" style="display:none;position:fixed;inset:0;background:rgba(8,11,18,0.72);backdrop-filter:blur(6px);z-index:55;align-items:center;justify-content:center;">
  <div style="background:#141926;border:1px solid #2b3448;border-radius:12px;width:460px;max-width:94vw;padding:18px;box-shadow:0 20px 60px rgba(0,0,0,0.68);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
      <h3 style="font-size:14px;color:#38bdf8;">✈ Telegram Signal Broadcaster (Buy/Sell Limit + Auto SL/TP)</h3>
      <button onclick="closeTgModal()" style="background:none;border:none;color:#9ca3af;font-size:16px;cursor:pointer;">✕</button>
    </div>
    <div style="display:flex;flex-direction:column;gap:9px;font-size:12px;">
      <label style="display:flex;flex-direction:column;gap:3px;">
        <span style="color:#94a3b8;">Telegram Bot Token (จาก @BotFather):</span>
        <input id="tgToken" type="password" placeholder="123456789:AAH..." style="width:100%;">
      </label>
      <label style="display:flex;flex-direction:column;gap:3px;">
        <span style="color:#94a3b8;">Chat ID / Channel ID (เช่น -1001234567890):</span>
        <input id="tgChatId" type="text" placeholder="-100..." style="width:100%;">
      </label>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
        <label style="display:flex;flex-direction:column;gap:3px;">
          <span style="color:#94a3b8;">Min Score ส่งอัตโนมัติ:</span>
          <input id="tgMinScore" type="number" step="1" value="72">
        </label>
        <label style="display:flex;flex-direction:column;gap:3px;">
          <span style="color:#94a3b8;">SL Buffer (× ATR):</span>
          <input id="tgSlBuf" type="number" step="0.1" value="0.5">
        </label>
        <label style="display:flex;flex-direction:column;gap:3px;">
          <span style="color:#94a3b8;">TP1 (× ATR):</span>
          <input id="tgRr1" type="number" step="0.1" value="1.5">
        </label>
        <label style="display:flex;flex-direction:column;gap:3px;">
          <span style="color:#94a3b8;">TP2 (× ATR):</span>
          <input id="tgRr2" type="number" step="0.1" value="2.5">
        </label>
      </div>
      <label style="display:flex;align-items:center;gap:7px;margin-top:2px;cursor:pointer;">
        <input id="tgEnabled" type="checkbox">
        <span style="color:#34d399;font-weight:600;">เปิดส่งซิกแนลอัตโนมัติเมื่อเกิดโซนใหม่ (Auto-Send)</span>
      </label>
      <div id="tgStatus" style="min-height:18px;font-size:11.5px;color:#93c5fd;"></div>
      <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:4px;">
        <button class="btn-green" style="background:#2962ff;" onclick="saveTgConfig()">💾 บันทึกตั้งค่า</button>
        <button class="btn-green" style="background:#089981;" onclick="sendTgNow()">✈ ส่งซิกแนลตอนนี้ (Test)</button>
      </div>
    </div>
  </div>
</div>

<div class="workspace">
  <div class="draw-bar">
    <button class="tool-btn active" id="tool-cursor" title="Crosshair / Pan (Esc)" onclick="setTool('cursor', this)"><svg viewBox="0 0 24 24"><line x1="12" y1="3" x2="12" y2="21"/><line x1="3" y1="12" x2="21" y2="12"/><circle cx="12" cy="12" r="2.2"/></svg></button>
    <div class="draw-sep"></div>
    <button class="tool-btn" id="tool-trend" title="Trend Line (2 clicks)" onclick="setTool('trend', this)"><svg viewBox="0 0 24 24"><line x1="4" y1="19" x2="20" y2="5"/><circle cx="5" cy="18" r="2"/><circle cx="19" cy="6" r="2"/></svg></button>
    <button class="tool-btn" id="tool-hray" title="Horizontal Ray (1 click — extends right)" onclick="setTool('hray', this)"><svg viewBox="0 0 24 24"><circle cx="6" cy="12" r="2.2"/><line x1="8.2" y1="12" x2="21" y2="12"/><polyline points="17 8 21 12 17 16"/></svg></button>
    <button class="tool-btn" id="tool-hline" title="Horizontal Line (Full Width)" onclick="setTool('hline', this)"><svg viewBox="0 0 24 24"><line x1="3" y1="12" x2="21" y2="12"/><circle cx="12" cy="12" r="2.2"/></svg></button>
    <button class="tool-btn" id="tool-channel" title="Parallel Channel (2 clicks)" onclick="setTool('channel', this)"><svg viewBox="0 0 24 24"><line x1="3" y1="15" x2="17" y2="5"/><line x1="7" y1="19" x2="21" y2="9"/><line x1="5" y1="17" x2="19" y2="7" stroke-dasharray="2 2"/></svg></button>
    <div class="draw-sep"></div>
    <button class="tool-btn" id="tool-fib" title="Fib Retracement + ATH Ext (2 clicks)" onclick="setTool('fib', this)"><svg viewBox="0 0 24 24"><line x1="4" y1="5" x2="20" y2="5"/><line x1="4" y1="10" x2="20" y2="10" stroke-dasharray="2 2"/><line x1="4" y1="15" x2="20" y2="15" stroke-dasharray="2 2"/><line x1="4" y1="19" x2="20" y2="19"/></svg></button>
    <button class="tool-btn" id="tool-box" title="Rectangle Zone Box (2 clicks)" onclick="setTool('box', this)"><svg viewBox="0 0 24 24"><rect x="4" y="6" width="16" height="12" rx="1.5"/></svg></button>
    <button class="tool-btn" id="tool-vpfr" title="Fixed-Range Volume Profile Pro (คลิกแท่งเริ่ม -> แท่งจบ: VAH/VAL/VPOC + Delta Buy/Sell + b/P Shape)" onclick="setTool('vpfr', this)" style="color:#facc15;"><svg viewBox="0 0 24 24"><line x1="4" y1="3" x2="4" y2="21"/><rect x="4" y="5" width="7" height="2.5" fill="currentColor"/><rect x="4" y="9" width="13" height="2.5" fill="currentColor"/><rect x="4" y="13" width="16" height="3" fill="#38bdf8"/><rect x="4" y="17.5" width="9" height="2.5" fill="currentColor"/></svg></button>
    <button class="tool-btn" id="tool-longpos" title="Long Position RR Tool (2 clicks: Entry -> SL)" onclick="setTool('longpos', this)" style="color:#34d399;"><svg viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="9" fill="rgba(8,153,129,0.28)" stroke="#089981"/><rect x="4" y="13" width="16" height="7" fill="rgba(242,54,69,0.22)" stroke="#f23645"/><line x1="4" y1="13" x2="20" y2="13" stroke="#e2e8f0"/></svg></button>
    <button class="tool-btn" id="tool-shortpos" title="Short Position RR Tool (2 clicks: Entry -> SL)" onclick="setTool('shortpos', this)" style="color:#fb7185;"><svg viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="7" fill="rgba(242,54,69,0.22)" stroke="#f23645"/><rect x="4" y="11" width="16" height="9" fill="rgba(8,153,129,0.28)" stroke="#089981"/><line x1="4" y1="11" x2="20" y2="11" stroke="#e2e8f0"/></svg></button>
    <button class="tool-btn" id="tool-text" title="Text Callout Note (1 click)" onclick="setTool('text', this)"><svg viewBox="0 0 24 24"><polyline points="5 7 5 5 19 5 19 7"/><line x1="12" y1="5" x2="12" y2="19"/><line x1="9" y1="19" x2="15" y2="19"/></svg></button>
    <button class="tool-btn" id="tool-measure" title="Measure / Price &amp; Bar Ruler (2 clicks)" onclick="setTool('measure', this)"><svg viewBox="0 0 24 24"><path d="M4 16L16 4l4 4L8 20z"/><line x1="9" y1="11" x2="11" y2="13"/><line x1="12" y1="8" x2="14" y2="10"/></svg></button>
    <div class="draw-sep"></div>
    <button class="tool-btn" id="btnMagnet" title="Magnet Mode (Snap to Candle OHLC)" onclick="toggleMagnet()"><svg viewBox="0 0 24 24"><path d="M6 4v8a6 6 0 0 0 12 0V4"/><line x1="6" y1="8" x2="9" y2="8"/><line x1="15" y1="8" x2="18" y2="8"/></svg></button>
    <button class="tool-btn" id="btnHideDraw" title="Hide / Show All Drawings" onclick="toggleHideDrawings()"><svg viewBox="0 0 24 24"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/></svg></button>
    <button class="tool-btn" id="btnLockDraw" title="Lock Drawings (Prevent Delete)" onclick="toggleLockDrawings()"><svg viewBox="0 0 24 24"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg></button>
    <div class="draw-sep"></div>
    <button class="tool-btn" id="tool-erase" title="Delete clicked drawing (or Right-Click)" onclick="setTool('erase', this)" style="color:#fbbf24;"><svg viewBox="0 0 24 24"><path d="M20 20H7L3 16a2 2 0 0 1 0-2.8l9.2-9.2a2 2 0 0 1 2.8 0l5.8 5.8a2 2 0 0 1 0 2.8L13.5 20"/></svg></button>
    <button class="tool-btn" title="Undo last drawing" onclick="undoDrawing()" style="margin-top:auto;color:#93c5fd;"><svg viewBox="0 0 24 24"><polyline points="9 14 4 9 9 4"/><path d="M20 20v-7a4 4 0 0 0-4-4H4"/></svg></button>
    <button class="tool-btn" title="Clear All Drawings" onclick="clearDrawings()" style="color:#f87171;"><svg viewBox="0 0 24 24"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg></button>
  </div>

  <div class="chart-area" id="chartAreaBox">
    <div id="replayBar">
      <span style="color:#fbbf24;font-weight:800;letter-spacing:0.4px;">⏪ BAR REPLAY</span>
      <button class="lyr-btn" id="btnReplayCut" onclick="toggleReplayCut()" style="color:#38bdf8;border-color:rgba(56,189,248,0.4);" title="คลิกปุ่มนี้แล้วไปคลิกแท่งเทียนบนกราฟเพื่อเลือกจุดเริ่มต้นย้อนหลัง">✂ เลือกจุดตัดกราฟ</button>
      <div class="tb-group">
        <button class="tf-btn" onclick="replayJump(30)" title="ไปแท่งแรกสุด">|&lt;</button>
        <button class="tf-btn" onclick="replayStep(-1)" title="ถอยหลัง 1 แท่ง (←)">◀ -1</button>
        <button class="btn-green" id="btnPlayReplay" onclick="toggleReplayPlay()" style="padding:3px 11px;" title="เล่น/หยุด (Spacebar)">▶ Play</button>
        <button class="tf-btn" onclick="replayStep(1)" title="เดินหน้า 1 แท่ง (→)">+1 ▶</button>
        <button class="tf-btn" onclick="replayStep(5)" title="เดินหน้า 5 แท่ง">+5 ⏩</button>
      </div>
      <input id="replaySlider" type="range" min="20" max="100" value="100" oninput="onReplaySlide(this.value)" style="width:170px;accent-color:#fbbf24;">
      <span id="replayTimeTxt" style="color:#e2e8f0;font-variant-numeric:tabular-nums;font-weight:600;background:rgba(15,23,42,0.8);padding:2px 8px;border-radius:6px;border:1px solid var(--border-dim);">-</span>
      <span style="color:var(--txt-lo);">Speed</span>
      <select id="replaySpeed" onchange="onReplaySpeedChange()" style="padding:2px 5px;font-size:11px;">
        <option value="1000">1.0s</option>
        <option value="500" selected>0.5s</option>
        <option value="200">0.2s</option>
        <option value="80">0.08s</option>
      </select>
      <button class="lyr-btn" onclick="resetReplaySim()" title="รีเซ็ตเงินจำลองและออเดอร์ Sim ใหม่" style="border-color:var(--border-mid);">↺ รีเซ็ตพอร์ต</button>
      <span id="replayStats" style="color:#93c5fd;margin-left:auto;font-weight:600;font-variant-numeric:tabular-nums;">Sim Bal: $10,000.00 | Trades: 0 | Win: 0%</span>
      <button class="btn-green" onclick="toggleReplay()" style="background:linear-gradient(180deg,#dc2626,#991b1b);padding:3px 10px;">✕ ออกไป Live</button>
    </div>
    <div id="ohlcHud">Loading XAUUSDm...</div>
    <div id="tvQuickTrade">
      <button onclick="stageOrder('SELL')" style="background:linear-gradient(180deg,#f43f5e,#e11d48);color:#fff;border:none;border-radius:5px;padding:4px 9px;font-weight:700;cursor:pointer;">SELL <span id="qbBid">-</span></button>
      <input id="qbLot" type="number" step="0.01" min="0.01" value="0.01" onchange="document.getElementById('trLot').value=this.value" style="width:50px;text-align:center;padding:2px;">
      <button onclick="stageOrder('BUY')" style="background:linear-gradient(180deg,#10b981,#059669);color:#fff;border:none;border-radius:5px;padding:4px 9px;font-weight:700;cursor:pointer;">BUY <span id="qbAsk">-</span></button>
      <button onclick="stageOrder('BUY_LIMIT')" style="background:#0e7490;color:#fff;border:none;border-radius:5px;padding:4px 7px;font-weight:600;cursor:pointer;">B.LIM</button>
      <button onclick="stageOrder('SELL_LIMIT')" style="background:#b45309;color:#fff;border:none;border-radius:5px;padding:4px 7px;font-weight:600;cursor:pointer;">S.LIM</button>
    </div>
    <div id="stagedConfirmBar">
      <span id="stagedSummaryTxt" style="color:#facc15;font-weight:700;">ลากเส้น Entry / SL / TP บนกราฟ</span>
      <button onclick="confirmStagedOrder()" style="background:#16a34a;color:#fff;border:none;border-radius:4px;padding:3px 10px;font-weight:700;cursor:pointer;">✓ ยืนยัน</button>
      <button onclick="cancelStagedOrder()" style="background:#7f1d1d;color:#fca5a5;border:none;border-radius:4px;padding:3px 8px;font-weight:700;cursor:pointer;">✕ ยกเลิก</button>
    </div>
    <div id="tvChartMenu" style="display:none;position:fixed;z-index:60;background:#1e222d;border:1px solid #3b82f6;border-radius:6px;padding:4px;min-width:190px;box-shadow:0 10px 30px rgba(0,0,0,0.65);font-size:12px;"></div>
    <canvas id="mainCanvas"></canvas>
    <div id="atrStrip" style="height:36px;background:#10141f;border-top:1px solid #252b3b;position:relative;flex-shrink:0;" title="เส้นฟิลเตอร์ ATR(14) เทียบเกณฑ์ 1.25× (แดง = HIGH ATR งดรับมีด)">
      <canvas id="atrCanvas" style="width:100%;height:36px;display:block;"></canvas>
    </div>
    <div id="paneSplitter" title="ลากขึ้น-ลงเพื่อปรับขนาดหน้าต่างอินดี้"></div>
    <div class="sub-pane" id="subPane">
      <div class="sub-hdr">
        <div style="display:flex;align-items:center;gap:6px;min-width:0;overflow:hidden;">
          <button class="lyr-btn active" id="subMode-delta" onclick="setSubMode('delta')" style="padding:1px 7px;">Delta</button>
          <button class="lyr-btn" id="subMode-macdl" onclick="setSubMode('macdl')" style="padding:1px 7px;">MACD Leader</button>
          <button class="lyr-btn" id="subMode-wtpro" onclick="setSubMode('wtpro')" style="padding:1px 7px;">WT Pro</button>
          <button class="lyr-btn" id="subMode-impmacd" onclick="setSubMode('impmacd')" style="padding:1px 7px;">Impulse MACD</button>
          <button class="lyr-btn" id="subMode-mars60" onclick="setSubMode('mars60')" style="padding:1px 7px;color:#38bdf8;" title="MARS-60 v2.0 + 1s ATR Impulse/Entropy Oscillator [-100..+100]">⚡ MARS-60 v2</button>
          <span id="subHdrInfo" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">(Delta / CVD / Vol) — ลากขอบบนปรับขนาดได้</span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;">
          ซูมอินดี้:
          <button class="lyr-btn" onclick="zoomSubPane(1.2)" style="padding:1px 6px;">+</button>
          <button class="lyr-btn" onclick="zoomSubPane(0.83)" style="padding:1px 6px;">-</button>
          <button class="lyr-btn" onclick="resetSubZoom()" style="padding:1px 6px;">Reset</button>
          ขนาดตัวเลข:
          <select id="aoFontSel" onchange="scheduleRender()" style="padding:1px 4px;font-size:11px;">
            <option value="11">11px</option>
            <option value="13" selected>13px</option>
            <option value="15">15px</option>
            <option value="18">18px</option>
          </select>
          <button class="lyr-btn" onclick="toggleSubPane()" style="padding:1px 6px;">ซ่อน/แสดง</button>
        </div>
      </div>
      <canvas id="deltaCanvas"></canvas>
    </div>
  </div>

  <div class="sidebar">
    <div class="side-sec">
      <h2>Market Control (Buyers vs Sellers)</h2>
      <div style="display:flex;justify-content:space-between;font-size:12px;font-weight:700;margin-bottom:4px;">
        <span id="mcBuyerTxt" style="color:#4ade80;">Buyers 50%</span>
        <span id="mcBadge" style="color:#f0b90b;">BALANCED</span>
        <span id="mcSellerTxt" style="color:#f87171;">Sellers 50%</span>
      </div>
      <div style="height:8px;background:#ef4444;border-radius:4px;overflow:hidden;">
        <div id="mcBar" style="height:100%;width:50%;background:#10b981;transition:width 0.3s;"></div>
      </div>
    </div>
    <div class="side-sec">
      <h2>Manual Trade (<span id="tradeModeTxt" style="color:#4ade80;">MT5 LIVE</span>)</h2>
      <div id="accInfoTxt" style="font-size:11px;color:#9ca3af;margin-bottom:5px;">Bal: - | Eq: - | PnL: -</div>
      <div style="display:flex;align-items:center;gap:3px;margin-bottom:5px;font-size:11px;flex-wrap:wrap;">
        <span>Risk%:</span>
        <button class="tf-btn risk-btn" onclick="applyRiskPct(0.5, this)">0.5%</button>
        <button class="tf-btn risk-btn" onclick="applyRiskPct(1, this)">1%</button>
        <button class="tf-btn risk-btn" onclick="applyRiskPct(2, this)">2%</button>
        <button class="tf-btn risk-btn" onclick="applyRiskPct(3, this)">3%</button>
        <button class="tf-btn risk-btn" onclick="applyRiskPct(5, this)">5%</button>
        <input id="customRiskPct" type="number" step="0.5" min="0.1" placeholder="%" onchange="if(this.value>0)applyRiskPct(parseFloat(this.value), null)" style="width:42px;padding:2px 4px;font-size:11px;">
        <button class="tf-btn" onclick="spawnPlanSl()" style="margin-left:auto;background:#7f1d1d;color:#fca5a5;">วางเส้น SL</button>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px;margin-bottom:5px;font-size:11px;">
        <label>Lot <input id="trLot" type="number" step="0.01" min="0.01" value="0.01" style="width:100%;"></label>
        <label>Limit <input id="trLimit" type="number" step="0.01" placeholder="ราคา Limit" style="width:100%;"></label>
        <label>SL (บังคับ) <input id="trSl" type="number" step="0.01" placeholder="ต้องใส่ SL" style="width:100%;border-color:#ef4444;"></label>
        <label>TP <input id="trTp" type="number" step="0.01" placeholder="0 (Optional)" style="width:100%;"></label>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:5px;">
        <button class="btn-green" style="background:#089981;" onclick="stageOrder('BUY')">BUY</button>
        <button class="btn-green" style="background:#ef4444;" onclick="stageOrder('SELL')">SELL</button>
        <button class="btn-green" style="background:#0e7490;" onclick="stageOrder('BUY_LIMIT')">BUY LIMIT</button>
        <button class="btn-green" style="background:#b45309;" onclick="stageOrder('SELL_LIMIT')">SELL LIMIT</button>
      </div>
      <div style="display:flex;align-items:center;gap:4px;margin-top:6px;padding-top:6px;border-top:1px dashed #252b3b;flex-wrap:wrap;">
        <button id="btnAutoBe" class="lyr-btn" style="flex:1;padding:4px 6px;font-size:11px;border-color:#2c3448;" onclick="toggleAtrGuard('auto_be')" title="เมื่อกำไรถึง +1.0×ATR จะเลื่อน SL มาบังทุนอัตโนมัติ">🛡 Auto-BE: OFF</button>
        <button id="btnAtrTrail" class="lyr-btn" style="flex:1;padding:4px 6px;font-size:11px;border-color:#2c3448;" onclick="toggleAtrGuard('atr_trail')" title="Chandelier ATR Trailing: ขยับ SL ไล่ล็อกกำไรตามหลังราคาสูงสุด 2.0×ATR">📈 ATR Trail: OFF</button>
        <select id="atrGuardTf" onchange="setAtrGuardTf(this.value)" title="Timeframe ที่ใช้คำนวณ ATR สำหรับ Auto-BE / Trailing" style="padding:3px 4px;font-size:11px;">
          <option value="M5">ATR M5</option>
          <option value="M15" selected>ATR M15</option>
          <option value="H1">ATR H1</option>
        </select>
      </div>
      <div id="tradeStatusTxt" style="font-size:11px;color:#93c5fd;margin-top:4px;"></div>
      <div id="openOrdersList" style="max-height:135px;overflow-y:auto;margin-top:5px;display:flex;flex-direction:column;gap:4px;"></div>
    </div>
    <div class="side-sec">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
        <h2 style="margin:0;">AI Zone &amp; Trend</h2>
        <select id="modelSel" onchange="switchModel(this.value)" style="padding:2px 5px;font-size:11px;max-width:145px;"></select>
      </div>
      <div id="trendBadge" style="font-size:11px;font-weight:700;color:#facc15;margin-bottom:4px;">Trend: -</div>
      <div class="ai-text" id="aiSummary">Waiting for analyzer...</div>
      <div class="ai-reply" id="aiReply"></div>
      <div class="cmd-box">
        <input id="cmdInput" type="text" placeholder="คำสั่ง: model ..., tf M5, trend, refresh" onkeydown="if(event.key==='Enter')sendCmd()">
        <button class="btn-green" onclick="sendCmd()">Ask AI</button>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:6px;">
        <button class="lyr-btn" style="font-size:10.5px;padding:2px 6px;border-color:#2c3448;" onclick="askQuickAi('สภาวะตลาดตอนนี้เป็นยังไง จุดสำคัญอยู่ตรงไหน')">📍 สภาวะตลาด &amp; จุดสำคัญ</button>
        <button class="lyr-btn" style="font-size:10.5px;padding:2px 6px;border-color:#2c3448;" onclick="askQuickAi('โซนไหนน่าจับตาที่สุดตอนนี้')">🎯 โซนเด่นสุด</button>
        <button class="lyr-btn" style="font-size:10.5px;padding:2px 6px;border-color:#2c3448;" onclick="askQuickAi('D1 กับ M30 ตอนนี้ทิศทางตรงกันไหม')">🧭 D1 vs M30</button>
        <button class="lyr-btn" style="font-size:10.5px;padding:2px 6px;border-color:#2c3448;" onclick="askQuickAi('trend')">📊 สรุปเทรนด์</button>
        <button class="lyr-btn" style="font-size:10.5px;padding:2px 6px;border-color:#2c3448;" onclick="askQuickAi('refresh')">🔄 สแกนใหม่</button>
      </div>
    </div>
    <div class="side-sec">
      <h2>DXYm / Intermarket</h2>
      <div id="dxymStatus" class="ai-text">DXYm: -</div>
    </div>
    <div class="side-sec">
      <h2>Liquidity Wall (Proxy)</h2>
      <div id="liqWallInfo" class="ai-text">-</div>
    </div>
    <div class="side-sec" style="padding-bottom:5px;">
      <h2>Key Zones (<span id="structText">-</span>)</h2>
    </div>
    <div class="zones-list" id="zonesList"></div>
  </div>
</div>

<script>
let state = {
  tf: 'M5',
  bundle: null,
  llmCsv: {},
  layers: { heat: true, zones: true, signals: false, paExh: false, sqz200: true, struct: false, vpLines: false, vp: true, h4sig: true, mpFrames: true, d1sig: false, blkAlert: true, fp: false, spots: false },
  vpMode: 'accum_block',
  tool: 'cursor',
  viewStart: 0,
  viewCount: 65,
  mouseX: -1,
  mouseY: -1,
  subMouseY: -1,
  selectedDrawing: -1,
  gridCol: localStorage.getItem('mza_grid_col') || '#2a2e39',
  sigBuyCol: localStorage.getItem('mza_sig_buy_col') || '#22d3ee',
  sigSellCol: localStorage.getItem('mza_sig_sell_col') || '#fb923c',
  sig05Col: localStorage.getItem('mza_sig_05_col') || '#facc15',
  sidebarCollapsed: localStorage.getItem('mza_side_collapsed') === '1',
  dragging: false,
  dragAxisY: false,
  dragStartX: 0,
  dragStartY: 0,
  dragStartView: 0,
  dragStartLo: 0,
  dragStartHi: 0,
  autoScaleY: true,
  manualLo: 3500,
  manualHi: 3700,
  pendingPt: null,
  drawings: JSON.parse(localStorage.getItem('mza_drawings') || '[]'),
  yPad: 0,
  deltaH: 155,
  subHidden: false,
  subYZoom: 1.0,
  isFetching: false,
  rafPending: false,
  builtIn: JSON.parse(localStorage.getItem('mza_builtin') || '{"ema20":false,"ema50":false,"ema200":false,"bb":false,"macdl":false,"wtpro":false}'),
  macdlCfg: JSON.parse(localStorage.getItem('mza_macdl_cfg_v2') || '{"short":8,"long":21,"sig":5,"sqzCoupled":true,"showMACD":false,"showSignal":false}'),
  wtProCfg: JSON.parse(localStorage.getItem('mza_wtpro_cfg_v2') || '{"chLen":10,"avgLen":21,"sigLen":4,"obLvl":60,"obExt":80,"osLvl":-60,"osExt":-80,"zoneLb":5,"len1":20,"len2":50,"len3":100,"len4":200,"showEma":true,"showEarly":true,"showConf":true,"inclCont":true,"blockCounter":false,"minScore":4,"minMom":40,"showDiv":true,"pivL":5,"pivR":5,"rngMin":5,"rngMax":60,"showHid":false,"divRecent":20,"swLen":5,"showSR":true,"showBos":false,"showRisk":true,"atrLen":14,"slMult":1.5,"tp1R":1.5,"tp2R":3.0,"onlyLatest":true,"showDash":true,"showSqzDots":true,"showSqzHist":true,"sqzGate":false,"sqzBB":20,"sqzBBMult":2.0,"sqzKC":20,"sqzKCMult":1.5,"ema1Show":true,"ema1Col":"#00E5FF","ema1W":1.2,"ema1St":"solid","ema2Show":true,"ema2Col":"#2979FF","ema2W":1.2,"ema2St":"solid","ema3Show":true,"ema3Col":"#FFB300","ema3W":1.8,"ema3St":"solid","ema4Show":true,"ema4Col":"#E040FB","ema4W":2.0,"ema4St":"solid","wtBullCol":"#00E676","wtBearCol":"#FF1744","wt1W":2.0,"wt2Col":"#cbd5e1","wt2W":1.2,"showMomHist":true,"srResCol":"#FF1744","srSupCol":"#00E676","srW":1.0,"srSt":"dot","divBullCol":"#00E676","divBearCol":"#FF1744","divW":2.0,"riskW":1.1,"slCol":"#FF1744","tpCol":"#00E676","sqzOnCol":"#22d3ee","sqzOffCol":"#94a3b8","sqzDotSize":1.0}'),
  ictCfg: JSON.parse(localStorage.getItem('mza_ict_cfg_v2') || '{"showPD":true,"showPW":true,"showOpens":true,"showADR":false,"showOTE":true,"showWyckoff":false,"showFVG":true,"showIFVG":true,"showOB":true,"colPD":"#b2b5be","colPW":"#42a5f5","colOpen":"#ffca28","colADR":"#26c6da","colObBull":"#10b981","colObBear":"#ef4444","obAlpha":10,"colFvgBull":"#089981","colFvgBear":"#f23645","colIfvgBull":"#00bcd4","colIfvgBear":"#ff9800"}'),
  resIndCfg: JSON.parse(localStorage.getItem('mza_res_ind_cfg') || '{"squeezeBox":false,"midHold":false,"stallGuard":false,"dangerBadge":false}'),
  sigCfg: JSON.parse(localStorage.getItem('mza_sig_cfg_v2') || '{"tierAPlus":true,"tierA":true,"tierB":false,"zoneOnly":false,"asymHoldMid3":true}'),
  lwCfg: JSON.parse(localStorage.getItem('mza_lw_cfg_v2') || '{"show":true,"col":"#a855f7","width":1.4,"style":"dash","M5":true,"M15":true,"H1":true,"H4":true}'),
  sigHandles: [],
  subMode: localStorage.getItem('mza_sub_mode') || 'delta',
  customInds: JSON.parse(localStorage.getItem('mza_custom_inds') || '[]'),
  mt5Acc: { positions: [], orders: [] },
  tradeHandles: [],
  dragTrade: null,
  planSl: 0,
  riskPct: 0,
  stagedOrder: null,
  pendingOrderSide: null,
  ctxMenuPrice: 0,
  replay: { active: false, cutMode: false, idx: 0, timer: null, balance: 10000, closed: [], positions: [], pending: [], nextId: 1 },
};

function getCandles() {
  if (!state.bundle || !state.bundle.candles) return [];
  if (!state.replay.active) return state.bundle.candles;
  return state.bundle.candles.slice(0, Math.max(20, Math.min(state.bundle.candles.length, state.replay.idx + 1)));
}

function computeProVp(candles, iStart, iEnd, nBins = 32) {
  if (!candles || !candles.length) return null;
  const s = Math.max(0, Math.min(candles.length - 1, Math.round(Math.min(iStart, iEnd))));
  const e = Math.max(s, Math.min(candles.length - 1, Math.round(Math.max(iStart, iEnd))));
  if (e - s < 1) return null;
  let lo = Infinity, hi = -Infinity, netDelta = 0, totalVol = 0;
  for (let i = s; i <= e; i++) {
    const c = candles[i];
    if (c.low < lo) lo = c.low;
    if (c.high > hi) hi = c.high;
  }
  if (!isFinite(lo) || hi - lo < 0.25) return null;
  const step = (hi - lo) / nBins;
  const buyBins = new Float64Array(nBins);
  const sellBins = new Float64Array(nBins);
  const totBins = new Float64Array(nBins);
  for (let i = s; i <= e; i++) {
    const c = candles[i];
    const vol = Math.max(1, Number(c.vol) || 1);
    const dlt = Number(c.delta) || 0;
    netDelta += dlt;
    totalVol += vol;
    const buyV = Math.max(0, Math.min(vol, 0.5 * (vol + dlt)));
    const sellV = Math.max(0, vol - buyV);
    const b0 = Math.max(0, Math.min(nBins - 1, Math.floor((c.low - lo) / step)));
    const b1 = Math.max(b0, Math.min(nBins - 1, Math.floor((c.high - lo) / step)));
    const cnt = b1 - b0 + 1;
    const bShare = buyV / cnt, sShare = sellV / cnt, tShare = vol / cnt;
    for (let b = b0; b <= b1; b++) {
      buyBins[b] += bShare;
      sellBins[b] += sShare;
      totBins[b] += tShare;
    }
  }
  let pocIdx = 0, maxBin = 0;
  for (let b = 0; b < nBins; b++) {
    if (totBins[b] > maxBin) { maxBin = totBins[b]; pocIdx = b; }
  }
  if (maxBin <= 0) return null;
  const target = 0.682 * totalVol;
  let loB = pocIdx, hiB = pocIdx, acc = totBins[pocIdx];
  while (acc < target && (loB > 0 || hiB < nBins - 1)) {
    const lv = loB > 0 ? totBins[loB - 1] : -1;
    const hv = hiB < nBins - 1 ? totBins[hiB + 1] : -1;
    if (hv >= lv && hiB < nBins - 1) { hiB++; acc += totBins[hiB]; }
    else if (loB > 0) { loB--; acc += totBins[loB]; }
    else break;
  }
  const vpoc = lo + (pocIdx + 0.5) * step;
  const val = lo + loB * step;
  const vah = lo + (hiB + 1) * step;
  const pocPos = (vpoc - lo) / Math.max(hi - lo, 1e-6);
  let shape = 'D-Shape (Balance)', shapeTag = 'D-BALANCE', shapeCol = '#38bdf8';
  if (pocPos <= 0.43) { shape = 'b-Shape (Accum)'; shapeTag = 'b-ACCUM'; shapeCol = '#34d399'; }
  else if (pocPos >= 0.57) { shape = 'P-Shape (Distrib)'; shapeTag = 'P-DISTRIB'; shapeCol = '#fb7185'; }
  return {
    s, e, bars: e - s + 1, lo, hi, step, nBins,
    buyBins, sellBins, totBins, maxBin, totalVol, netDelta,
    pocIdx, loB, hiB, vpoc, val, vah, pocPos, shape, shapeTag, shapeCol
  };
}

function findLatestAccumBlock(candles) {
  const n = candles ? candles.length : 0;
  if (n < 20) return null;
  const atr = new Float64Array(n);
  let trSum = 0;
  for (let i = 0; i < n; i++) {
    const hi = candles[i].high, lo = candles[i].low;
    const tr = i === 0 ? (hi - lo) : Math.max(hi - lo, Math.abs(hi - candles[i - 1].close), Math.abs(lo - candles[i - 1].close));
    if (i < 14) { trSum += tr; atr[i] = Math.max(0.1, trSum / (i + 1)); }
    else { atr[i] = Math.max(0.1, (atr[i - 1] * 13 + tr) / 14); }
  }
  let active = null;
  const scanStart = Math.max(18, n - 240);
  const wins = [18, 14, 10];
  for (let i = scanStart; i < n; i++) {
    let found = null;
    for (let wi = 0; wi < wins.length; wi++) {
      const W = wins[wi];
      if (i - W < 4) continue;
      const s0 = i - W;
      let blo = Infinity, bhi = -Infinity, aSum = 0;
      for (let k = s0; k < i; k++) {
        if (candles[k].low < blo) blo = candles[k].low;
        if (candles[k].high > bhi) bhi = candles[k].high;
        aSum += atr[k];
      }
      const ai = aSum / W;
      const rng = bhi - blo;
      if (rng < 0.75 * ai || rng > 2.9 * ai) continue;
      if (Math.abs(candles[i - 1].close - candles[s0].open) > 0.62 * rng) continue;
      const mid = 0.5 * (blo + bhi);
      let crosses = 0;
      for (let k = s0; k < i; k++) {
        if (candles[k].low <= mid && candles[k].high >= mid) crosses++;
      }
      if (crosses < Math.max(3, Math.floor(W / 4))) continue;
      found = { s0, e0: i - 1, blo, bhi, ai };
      break;
    }
    if (found && (!active || found.s0 > active.coreEnd + 2)) {
      const { s0, e0, blo, bhi, ai } = found;
      const nBins = 14;
      const hist = new Float64Array(nBins);
      const span = Math.max(bhi - blo, 1e-6);
      for (let k = s0; k <= e0; k++) {
        const v = Math.max(1, Number(candles[k].vol) || 1);
        const b0 = Math.max(0, Math.min(nBins - 1, Math.floor(((candles[k].low - blo) / span) * nBins)));
        const b1 = Math.max(b0, Math.min(nBins - 1, Math.floor(((candles[k].high - blo) / span) * nBins)));
        const sh = v / (b1 - b0 + 1);
        for (let b = b0; b <= b1; b++) hist[b] += sh;
      }
      let pocB = 0, maxH = 0;
      for (let b = 0; b < nBins; b++) { if (hist[b] > maxH) { maxH = hist[b]; pocB = b; } }
      const poc = blo + ((pocB + 0.5) * span) / nBins;
      const pocDensity = maxH / Math.max(span / nBins, 1e-6);
      active = { s: s0, coreEnd: e0, e: e0, lo: blo, hi: bhi, atr: ai, poc, pocDensity };
    }
  }
  if (!active) return null;
  return _evaluateAccumBlockState(candles, active, active.coreEnd + 1, n - 1);
}

function analyzeManualAccumBlock(candles, i1, i2) {
  if (!candles || !candles.length) return null;
  const s = Math.max(0, Math.min(candles.length - 1, Math.round(Math.min(i1, i2))));
  const e = Math.max(s, Math.min(candles.length - 1, Math.round(Math.max(i1, i2))));
  if (e - s < 3) return null;
  const vp = computeProVp(candles, s, e, 24);
  if (!vp) return null;
  const coreSpan = Math.max(vp.vah - vp.val, 0.4);
  const pocDensity = vp.maxBin / Math.max(vp.step, 1e-6);
  const coreEnd = s + Math.max(2, Math.floor((e - s) * 0.65));
  const base = {
    s, coreEnd, e,
    lo: vp.val, hi: vp.vah,
    atr: Math.max(0.5, coreSpan * 0.45),
    poc: vp.vpoc, pocDensity
  };
  return _evaluateAccumBlockState(candles, base, coreEnd + 1, e);
}

function _evaluateAccumBlockState(candles, blk, checkStart, checkEnd) {
  const { lo: blo, hi: bhi, atr: ai } = blk;
  blk.e = checkEnd;
  let outUpVol = 0, outDnVol = 0, maxHi = bhi, minLo = blo;
  let closesAbove = 0, closesBelow = 0, sweepStart = checkEnd;
  for (let k = checkStart; k <= checkEnd; k++) {
    const ck = candles[k];
    if (maxHi <= bhi + 0.10 * ai && minLo >= blo - 0.10 * ai && ck.low >= blo - 0.10 * ai && ck.high <= bhi + 0.10 * ai) {
      blk.coreEnd = k;
      continue;
    }
    const rk = Math.max(ck.high - ck.low, 1e-6);
    if (ck.high > bhi) {
      if (maxHi === bhi && ck.high > bhi + 0.08 * ai) sweepStart = Math.min(sweepStart, k);
      maxHi = Math.max(maxHi, ck.high);
      outUpVol += Math.max(1, Number(ck.vol) || 1) * Math.min(1, (ck.high - Math.max(bhi, ck.low)) / rk);
    }
    if (ck.low < blo) {
      if (minLo === blo && ck.low < blo - 0.08 * ai) sweepStart = Math.min(sweepStart, k);
      minLo = Math.min(minLo, ck.low);
      outDnVol += Math.max(1, Number(ck.vol) || 1) * Math.min(1, (Math.min(blo, ck.high) - ck.low) / rk);
    }
    if (ck.close > bhi + 0.15 * ai) closesAbove++;
    else if (ck.close < blo - 0.15 * ai) closesBelow++;
  }
  const curC = candles[checkEnd].close;
  const upExt = maxHi - bhi, dnExt = blo - minLo;
  const upRatio = upExt > 0.08 * ai ? ((outUpVol / Math.max(upExt, 0.2)) / Math.max(blk.pocDensity, 1e-6)) : 0;
  const dnRatio = dnExt > 0.08 * ai ? ((outDnVol / Math.max(dnExt, 0.2)) / Math.max(blk.pocDensity, 1e-6)) : 0;
  const upPct = Math.min(99, Math.round(upRatio * 100));
  const dnPct = Math.min(99, Math.round(dnRatio * 100));

  // Soft, eye-friendly muted palette
  let stateTag = 'ACCUM', badge = `กรอบสะสม · POC ${blk.poc.toFixed(1)}`, col = 'rgba(125,211,252,0.42)', txtCol = '#bae6fd', fill = 'rgba(56,189,248,0.035)', sweepBox = null;
  if (dnExt > 0.08 * ai && dnExt >= upExt) {
    if (curC < blo - 0.18 * ai && (closesBelow >= 2 || dnRatio >= 0.38)) {
      stateTag = 'BREAK_DOWN';
      badge = `พังจริง/ย้ายฐานลง (${dnPct}%)`;
      col = 'rgba(148,163,184,0.34)'; txtCol = '#cbd5e1'; fill = 'rgba(148,163,184,0.03)';
      sweepBox = { s: sweepStart, e: checkEnd, lo: minLo, hi: blo, col: 'rgba(248,113,113,0.42)', fill: 'rgba(248,113,113,0.06)', lbl: 'BREAK DOWN' };
    } else if (curC >= blo - 0.05 * ai && dnRatio < 0.38) {
      stateTag = 'FAKE_SWEEP_LOW';
      badge = `กวาดหลอกล่าง · SPRING (${dnPct}%)`;
      col = 'rgba(52,211,153,0.48)'; txtCol = '#86efac'; fill = 'rgba(16,185,129,0.045)';
      sweepBox = { s: sweepStart, e: checkEnd, lo: minLo, hi: blo, col: 'rgba(52,211,153,0.52)', fill: 'rgba(16,185,129,0.09)', lbl: `LVN ${dnPct}%` };
    } else {
      stateTag = 'TESTING_LOW';
      badge = `กำลังแหย่ใต้กรอบ (${dnPct}%)`;
      col = 'rgba(253,224,71,0.38)'; txtCol = '#fef08a'; fill = 'rgba(250,204,21,0.035)';
      sweepBox = { s: sweepStart, e: checkEnd, lo: minLo, hi: blo, col: 'rgba(253,224,71,0.42)', fill: 'rgba(250,204,21,0.06)', lbl: 'TEST LOW' };
    }
  } else if (upExt > 0.08 * ai) {
    if (curC > bhi + 0.18 * ai && (closesAbove >= 2 || upRatio >= 0.38)) {
      stateTag = 'BREAK_UP';
      badge = `พังจริง/ย้ายฐานขึ้น (${upPct}%)`;
      col = 'rgba(148,163,184,0.34)'; txtCol = '#cbd5e1'; fill = 'rgba(148,163,184,0.03)';
      sweepBox = { s: sweepStart, e: checkEnd, lo: bhi, hi: maxHi, col: 'rgba(251,146,60,0.42)', fill: 'rgba(251,146,60,0.06)', lbl: 'BREAK UP' };
    } else if (curC <= bhi + 0.05 * ai && upRatio < 0.38) {
      stateTag = 'FAKE_SWEEP_HIGH';
      badge = `กวาดหลอกบน · UTAD (${upPct}%)`;
      col = 'rgba(251,113,133,0.48)'; txtCol = '#fda4af'; fill = 'rgba(244,63,94,0.045)';
      sweepBox = { s: sweepStart, e: checkEnd, lo: bhi, hi: maxHi, col: 'rgba(251,113,133,0.52)', fill: 'rgba(244,63,94,0.09)', lbl: `LVN ${upPct}%` };
    } else {
      stateTag = 'TESTING_HIGH';
      badge = `กำลังแหย่เหนือกรอบ (${upPct}%)`;
      col = 'rgba(253,224,71,0.38)'; txtCol = '#fef08a'; fill = 'rgba(250,204,21,0.035)';
      sweepBox = { s: sweepStart, e: checkEnd, lo: bhi, hi: maxHi, col: 'rgba(253,224,71,0.42)', fill: 'rgba(250,204,21,0.06)', lbl: 'TEST HIGH' };
    }
  }
  blk.state = stateTag; blk.badge = badge; blk.col = col; blk.txtCol = txtCol; blk.fill = fill;
  blk.sweepBox = sweepBox; blk.maxHi = maxHi; blk.minLo = minLo;
  return blk;
}

function drawAccumVerdictBlock(ctx, blk, xOf, yOf, colW, PW, CH, lo, hi, isPreview) {
  if (!blk || blk.maxHi < lo || blk.minLo > hi) return;
  const x1 = Math.max(0, xOf(blk.s) - colW * 0.45);
  const x2 = Math.min(PW, xOf(blk.e) + colW * 0.45);
  if (x2 <= 0 || x1 >= PW) return;
  const bw = Math.max(20, x2 - x1);
  const yTop = yOf(blk.hi), yBot = yOf(blk.lo), yPoc = yOf(blk.poc);
  const isBroken = blk.state === 'BREAK_DOWN' || blk.state === 'BREAK_UP';

  ctx.save();
  // 1. Main Accumulation Block (soft translucent fill + thin 1px muted border)
  ctx.fillStyle = blk.fill;
  ctx.fillRect(x1, yTop, bw, Math.max(3, yBot - yTop));
  ctx.strokeStyle = isPreview ? 'rgba(250,204,21,0.6)' : blk.col;
  ctx.lineWidth = 1.0;
  ctx.setLineDash((isPreview || isBroken) ? [4, 4] : []);
  ctx.strokeRect(x1, yTop, bw, Math.max(3, yBot - yTop));
  ctx.setLineDash([]);

  // 2. Subtle Internal Volume Core Line (POC)
  if (blk.poc >= lo && blk.poc <= hi) {
    ctx.strokeStyle = 'rgba(250, 204, 21, 0.42)';
    ctx.lineWidth = 1.0;
    ctx.setLineDash([3, 3]);
    ctx.beginPath(); ctx.moveTo(x1, yPoc); ctx.lineTo(x2, yPoc); ctx.stroke();
    ctx.setLineDash([]);
    ctx.font = '9.5px Consolas';
    ctx.fillStyle = 'rgba(253, 224, 71, 0.72)';
    ctx.fillText(`POC ${blk.poc.toFixed(1)}`, Math.min(PW - 68, x1 + 5), yPoc - 3);
  }

  // 3. Soft Excursion / Sweep Sub-Block
  if (blk.sweepBox) {
    const sb = blk.sweepBox;
    const sx1 = Math.max(x1, xOf(sb.s) - colW * 0.45);
    const sx2 = Math.min(PW, xOf(sb.e) + colW * 0.45);
    const sy1 = yOf(sb.hi), sy2 = yOf(sb.lo);
    const sw = Math.max(14, sx2 - sx1), sh = Math.max(3, sy2 - sy1);
    ctx.fillStyle = sb.fill;
    ctx.fillRect(sx1, sy1, sw, sh);
    ctx.strokeStyle = sb.col;
    ctx.lineWidth = 1.0;
    ctx.strokeRect(sx1, sy1, sw, sh);
    ctx.font = '9px Consolas';
    ctx.fillStyle = sb.col;
    const ly = sb.hi <= blk.lo + 1e-4 ? Math.min(CH - 6, sy2 + 10) : Math.max(12, sy1 - 3);
    ctx.fillText(sb.lbl, sx1 + 3, ly);
  }

  // 4. Clean, Soft Translucent Verdict Pill
  ctx.font = '600 10px Inter, Segoe UI, sans-serif';
  const pw = ctx.measureText(blk.badge).width + 12;
  const px = Math.min(PW - pw - 6, Math.max(6, x1));
  const py = Math.max(6, yTop - 20);
  ctx.fillStyle = 'rgba(11, 15, 25, 0.76)';
  ctx.strokeStyle = blk.col;
  ctx.lineWidth = 0.9;
  ctx.fillRect(px, py, pw, 17);
  ctx.strokeRect(px, py, pw, 17);
  ctx.fillStyle = blk.txtCol;
  ctx.fillText(blk.badge, px + 6, py + 12);
  ctx.restore();
}

function scheduleRender() {
  if (state.rafPending) return;
  state.rafPending = true;
  requestAnimationFrame(() => {
    state.rafPending = false;
    renderAll();
  });
}

function openIndModal() {
  document.getElementById('ind-heat').checked = state.layers.heat;
  document.getElementById('ind-zones').checked = state.layers.zones;
  document.getElementById('ind-struct').checked = state.layers.struct;
  const paChk = document.getElementById('ind-paExh'); if (paChk) paChk.checked = !!state.layers.paExh;
  const sqChk = document.getElementById('ind-sqz200'); if (sqChk) sqChk.checked = !!state.layers.sqz200;
  document.getElementById('ind-vp').checked = state.layers.vp;
  document.getElementById('ind-fp').checked = state.layers.fp;
  ['ema20','ema50','ema200','bb','macdl','wtpro','impmacd'].forEach(k => {
    const el = document.getElementById('ind-' + k);
    if (el) el.checked = !!state.builtIn[k];
  });
  const wc = state.wtProCfg || {};
  const setVal = (id, v) => { const e = document.getElementById(id); if (e) e.value = v; };
  const setChk = (id, v) => { const e = document.getElementById(id); if (e) e.checked = !!v; };
  setVal('wtChLen', wc.chLen ?? 10); setVal('wtAvgLen', wc.avgLen ?? 21); setVal('wtSigLen', wc.sigLen ?? 4);
  setVal('wtObLvl', wc.obLvl ?? 60); setVal('wtObExt', wc.obExt ?? 80); setVal('wtOsLvl', wc.osLvl ?? -60); setVal('wtOsExt', wc.osExt ?? -80); setVal('wtZoneLb', wc.zoneLb ?? 5);
  setVal('wtLen1', wc.len1 ?? 20); setVal('wtLen2', wc.len2 ?? 50); setVal('wtLen3', wc.len3 ?? 100); setVal('wtLen4', wc.len4 ?? 200);
  setChk('wtShowEma', wc.showEma !== false); setChk('wtShowEarly', wc.showEarly !== false); setChk('wtShowConf', wc.showConf !== false);
  setChk('wtInclCont', wc.inclCont !== false); setChk('wtBlockCounter', !!wc.blockCounter);
  setVal('wtMinScore', wc.minScore ?? 4); setVal('wtMinMom', wc.minMom ?? 40);
  setChk('wtShowDiv', wc.showDiv !== false); setVal('wtPivL', wc.pivL ?? 5); setVal('wtPivR', wc.pivR ?? 5); setChk('wtShowHid', !!wc.showHid);
  setVal('wtRngMin', wc.rngMin ?? 5); setVal('wtRngMax', wc.rngMax ?? 60); setVal('wtDivRecent', wc.divRecent ?? 20);
  setVal('wtSwLen', wc.swLen ?? 5); setChk('wtShowSR', wc.showSR !== false); setChk('wtShowBos', !!wc.showBos);
  setChk('wtShowRisk', wc.showRisk !== false); setVal('wtAtrLen', wc.atrLen ?? 14); setVal('wtSlMult', wc.slMult ?? 1.5);
  setVal('wtTp1R', wc.tp1R ?? 1.5); setVal('wtTp2R', wc.tp2R ?? 3.0); setChk('wtOnlyLatest', wc.onlyLatest !== false);
  setChk('wtShowDash', wc.showDash !== false); setChk('wtShowSqzDots', wc.showSqzDots !== false); setChk('wtShowSqzHist', wc.showSqzHist !== false);
  setChk('wtSqzGate', !!wc.sqzGate); setVal('wtSqzBB', wc.sqzBB ?? 20); setVal('wtSqzBBMult', wc.sqzBBMult ?? 2.0);
  setVal('wtSqzKC', wc.sqzKC ?? 20); setVal('wtSqzKCMult', wc.sqzKCMult ?? 1.5);
  setChk('wtEma1Show', wc.ema1Show !== false); setVal('wtEma1Col', wc.ema1Col || '#00E5FF'); setVal('wtEma1W', wc.ema1W ?? 1.2); setVal('wtEma1St', wc.ema1St || 'solid');
  setChk('wtEma2Show', wc.ema2Show !== false); setVal('wtEma2Col', wc.ema2Col || '#2979FF'); setVal('wtEma2W', wc.ema2W ?? 1.2); setVal('wtEma2St', wc.ema2St || 'solid');
  setChk('wtEma3Show', wc.ema3Show !== false); setVal('wtEma3Col', wc.ema3Col || '#FFB300'); setVal('wtEma3W', wc.ema3W ?? 1.8); setVal('wtEma3St', wc.ema3St || 'solid');
  setChk('wtEma4Show', wc.ema4Show !== false); setVal('wtEma4Col', wc.ema4Col || '#E040FB'); setVal('wtEma4W', wc.ema4W ?? 2.0); setVal('wtEma4St', wc.ema4St || 'solid');
  setVal('wtBullCol', wc.wtBullCol || '#00E676'); setVal('wtBearCol', wc.wtBearCol || '#FF1744'); setVal('wt1W', wc.wt1W ?? 2.0);
  setVal('wt2Col', wc.wt2Col || '#cbd5e1'); setVal('wt2W', wc.wt2W ?? 1.2); setChk('wtShowMomHist', wc.showMomHist !== false);
  setVal('wtSrResCol', wc.srResCol || '#FF1744'); setVal('wtSrSupCol', wc.srSupCol || '#00E676'); setVal('wtSrW', wc.srW ?? 1.0); setVal('wtSrSt', wc.srSt || 'dot');
  setVal('wtDivBullCol', wc.divBullCol || '#00E676'); setVal('wtDivBearCol', wc.divBearCol || '#FF1744'); setVal('wtDivW', wc.divW ?? 2.0);
  setVal('wtRiskW', wc.riskW ?? 1.1); setVal('wtSlCol', wc.slCol || '#FF1744'); setVal('wtTpCol', wc.tpCol || '#00E676');
  setVal('wtSqzOnCol', wc.sqzOnCol || '#22d3ee'); setVal('wtSqzOffCol', wc.sqzOffCol || '#94a3b8'); setVal('wtSqzDotSize', wc.sqzDotSize ?? 1.0);
  const sc = state.sigCfg || {};
  setChk('sigTierAPlus', sc.tierAPlus !== false);
  setChk('sigTierA', sc.tierA !== false);
  setChk('sigTierB', !!sc.tierB);
  setChk('sigZoneOnly', !!sc.zoneOnly);
  setChk('sigAsymHoldMid3', sc.asymHoldMid3 !== false);
  const lc = state.lwCfg || {};
  setChk('lwShow', lc.show !== false);
  setVal('lwCol', lc.col || '#a855f7');
  setVal('lwWidth', lc.width ?? 1.4);
  setVal('lwStyle', lc.style || 'dash');
  setChk('lwTfM5', lc.M5 !== false);
  setChk('lwTfM15', lc.M15 !== false);
  setChk('lwTfH1', lc.H1 !== false);
  setChk('lwTfH4', lc.H4 !== false);
  document.getElementById('macdlShort').value = state.macdlCfg.short || 8;
  document.getElementById('macdlLong').value = state.macdlCfg.long || 21;
  document.getElementById('macdlSig').value = state.macdlCfg.sig || 5;
  const sqzEl = document.getElementById('macdlSqzCoupled');
  if (sqzEl) sqzEl.checked = state.macdlCfg.sqzCoupled !== false;
  document.getElementById('macdlShowMACD').checked = !!state.macdlCfg.showMACD;
  document.getElementById('macdlShowSignal').checked = !!state.macdlCfg.showSignal;
  const ic = state.ictCfg || {};
  document.getElementById('ictShowPD').checked = ic.showPD !== false;
  document.getElementById('ictShowPW').checked = ic.showPW !== false;
  document.getElementById('ictShowOpens').checked = ic.showOpens !== false;
  document.getElementById('ictShowADR').checked = !!ic.showADR;
  document.getElementById('ictShowOTE').checked = ic.showOTE !== false;
  document.getElementById('ictShowWyckoff').checked = ic.showWyckoff !== false;
  document.getElementById('ictShowFVG').checked = ic.showFVG !== false;
  document.getElementById('ictShowIFVG').checked = ic.showIFVG !== false;
  document.getElementById('ictShowOB').checked = ic.showOB !== false;
  document.getElementById('ictColPD').value = ic.colPD || '#b2b5be';
  document.getElementById('ictColPW').value = ic.colPW || '#42a5f5';
  document.getElementById('ictColOpen').value = ic.colOpen || '#ffca28';
  document.getElementById('ictColADR').value = ic.colADR || '#26c6da';
  document.getElementById('ictColObBull').value = ic.colObBull || '#10b981';
  document.getElementById('ictColObBear').value = ic.colObBear || '#ef4444';
  document.getElementById('ictObAlpha').value = ic.obAlpha || 10;
  document.getElementById('ictColFvgBull').value = ic.colFvgBull || '#089981';
  document.getElementById('ictColFvgBear').value = ic.colFvgBear || '#f23645';
  document.getElementById('ictColIfvgBull').value = ic.colIfvgBull || '#00bcd4';
  document.getElementById('ictColIfvgBear').value = ic.colIfvgBear || '#ff9800';
  const rc = state.resIndCfg || {};
  document.getElementById('resSqueezeBox').checked = !!rc.squeezeBox;
  document.getElementById('resMidHold').checked = !!rc.midHold;
  document.getElementById('resStallGuard').checked = !!rc.stallGuard;
  document.getElementById('resDangerBadge').checked = !!rc.dangerBadge;
  renderCustomIndTags();
  document.getElementById('indModal').style.display = 'flex';
}
function closeIndModal() { document.getElementById('indModal').style.display = 'none'; }
function hexToRgba(hex, a) {
  const h = String(hex || '#10b981').replace('#', '');
  const n = parseInt(h.length === 3 ? h.split('').map(c => c + c).join('') : h, 16);
  const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
  return `rgba(${r},${g},${b},${a})`;
}
function updateIctCfg() {
  state.ictCfg = {
    showPD: document.getElementById('ictShowPD').checked,
    showPW: document.getElementById('ictShowPW').checked,
    showOpens: document.getElementById('ictShowOpens').checked,
    showADR: document.getElementById('ictShowADR').checked,
    showOTE: document.getElementById('ictShowOTE').checked,
    showWyckoff: document.getElementById('ictShowWyckoff').checked,
    showFVG: document.getElementById('ictShowFVG').checked,
    showIFVG: document.getElementById('ictShowIFVG').checked,
    showOB: document.getElementById('ictShowOB').checked,
    colPD: document.getElementById('ictColPD').value || '#b2b5be',
    colPW: document.getElementById('ictColPW').value || '#42a5f5',
    colOpen: document.getElementById('ictColOpen').value || '#ffca28',
    colADR: document.getElementById('ictColADR').value || '#26c6da',
    colObBull: document.getElementById('ictColObBull').value || '#10b981',
    colObBear: document.getElementById('ictColObBear').value || '#ef4444',
    obAlpha: parseInt(document.getElementById('ictObAlpha').value, 10) || 10,
    colFvgBull: document.getElementById('ictColFvgBull').value || '#089981',
    colFvgBear: document.getElementById('ictColFvgBear').value || '#f23645',
    colIfvgBull: document.getElementById('ictColIfvgBull').value || '#00bcd4',
    colIfvgBear: document.getElementById('ictColIfvgBear').value || '#ff9800',
  };
  localStorage.setItem('mza_ict_cfg_v2', JSON.stringify(state.ictCfg));
  scheduleRender();
}
function updateResIndCfg() {
  state.resIndCfg = {
    squeezeBox: document.getElementById('resSqueezeBox').checked,
    midHold: document.getElementById('resMidHold').checked,
    stallGuard: document.getElementById('resStallGuard').checked,
    dangerBadge: document.getElementById('resDangerBadge').checked,
  };
  localStorage.setItem('mza_res_ind_cfg', JSON.stringify(state.resIndCfg));
  scheduleRender();
}
function syncIndCheck(name, val) {
  state.layers[name] = val;
  const btnMap = { heat: 'btnHeat', zones: 'btnZones', struct: 'btnStruct', vp: 'btnVp', h4sig: 'btnH4Sig', mpFrames: 'btnMpFrames', d1sig: 'btnD1Sig', blkAlert: 'btnBlkAlert', fp: 'btnFp' };
  const btn = document.getElementById(btnMap[name]);
  if (btn) btn.classList.toggle('active', val);
  renderAll();
}
function syncSubModeUI() {
  const bDelta = document.getElementById('subMode-delta');
  const bMacdl = document.getElementById('subMode-macdl');
  const bWtPro = document.getElementById('subMode-wtpro');
  const bImp = document.getElementById('subMode-impmacd');
  const bMars = document.getElementById('subMode-mars60');
  if (bDelta) bDelta.classList.toggle('active', state.subMode === 'delta');
  if (bMacdl) bMacdl.classList.toggle('active', state.subMode === 'macdl');
  if (bWtPro) bWtPro.classList.toggle('active', state.subMode === 'wtpro');
  if (bImp) bImp.classList.toggle('active', state.subMode === 'impmacd');
  if (bMars) bMars.classList.toggle('active', state.subMode === 'mars60');
}
function setSubMode(mode) {
  state.subMode = (mode === 'macdl' || mode === 'wtpro' || mode === 'impmacd' || mode === 'mars60') ? mode : 'delta';
  localStorage.setItem('mza_sub_mode', state.subMode);
  if (state.subMode === 'macdl' || state.subMode === 'wtpro' || state.subMode === 'impmacd' || state.subMode === 'mars60') {
    if (state.subMode === 'macdl') state.builtIn.macdl = true;
    if (state.subMode === 'wtpro') state.builtIn.wtpro = true;
    if (state.subMode === 'impmacd') state.builtIn.impmacd = true;
    localStorage.setItem('mza_builtin', JSON.stringify(state.builtIn));
    if (state.subHidden) {
      state.subHidden = false;
      syncSubModeUI();
      resizeCanvases();
      return;
    }
  }
  syncSubModeUI();
  renderAll();
}
function updateLwCfg() {
  const gc = (id, d) => { const e = document.getElementById(id); return e ? !!e.checked : d; };
  const gs = (id, d) => { const e = document.getElementById(id); return e ? (e.value || d) : d; };
  const gf = (id, d) => { const e = document.getElementById(id); return e ? (parseFloat(e.value) || d) : d; };
  state.lwCfg = {
    show: gc('lwShow', true),
    col: gs('lwCol', '#a855f7'),
    width: Math.max(0.5, Math.min(5, gf('lwWidth', 1.4))),
    style: gs('lwStyle', 'dash'),
    M5: gc('lwTfM5', true),
    M15: gc('lwTfM15', true),
    H1: gc('lwTfH1', true),
    H4: gc('lwTfH4', true),
  };
  localStorage.setItem('mza_lw_cfg_v2', JSON.stringify(state.lwCfg));
  scheduleRender();
}
function updateSigCfg() {
  const gc = (id, d) => { const e = document.getElementById(id); return e ? !!e.checked : d; };
  state.sigCfg = {
    tierAPlus: gc('sigTierAPlus', true),
    tierA: gc('sigTierA', true),
    tierB: gc('sigTierB', false),
    zoneOnly: gc('sigZoneOnly', false),
    asymHoldMid3: gc('sigAsymHoldMid3', true),
  };
  localStorage.setItem('mza_sig_cfg_v2', JSON.stringify(state.sigCfg));
  scheduleRender();
}
function updateWtProCfg() {
  const gi = (id, d) => { const e = document.getElementById(id); return e ? (parseInt(e.value, 10) || d) : d; };
  const gf = (id, d) => { const e = document.getElementById(id); return e ? (parseFloat(e.value) || d) : d; };
  const gc = (id, d) => { const e = document.getElementById(id); return e ? !!e.checked : d; };
  const gs = (id, d) => { const e = document.getElementById(id); return e ? (e.value || d) : d; };
  state.wtProCfg = {
    chLen: Math.max(1, gi('wtChLen', 10)), avgLen: Math.max(1, gi('wtAvgLen', 21)), sigLen: Math.max(1, gi('wtSigLen', 4)),
    obLvl: gf('wtObLvl', 60), obExt: gf('wtObExt', 80), osLvl: gf('wtOsLvl', -60), osExt: gf('wtOsExt', -80), zoneLb: Math.max(1, gi('wtZoneLb', 5)),
    len1: Math.max(1, gi('wtLen1', 20)), len2: Math.max(1, gi('wtLen2', 50)), len3: Math.max(1, gi('wtLen3', 100)), len4: Math.max(1, gi('wtLen4', 200)),
    showEma: gc('wtShowEma', true), showEarly: gc('wtShowEarly', true), showConf: gc('wtShowConf', true),
    inclCont: gc('wtInclCont', true), blockCounter: gc('wtBlockCounter', false),
    minScore: Math.max(1, Math.min(7, gi('wtMinScore', 4))), minMom: Math.max(0, Math.min(100, gf('wtMinMom', 40))),
    showDiv: gc('wtShowDiv', true), pivL: Math.max(1, gi('wtPivL', 5)), pivR: Math.max(1, gi('wtPivR', 5)), showHid: gc('wtShowHid', false),
    rngMin: Math.max(1, gi('wtRngMin', 5)), rngMax: Math.max(5, gi('wtRngMax', 60)), divRecent: Math.max(1, gi('wtDivRecent', 20)),
    swLen: Math.max(2, gi('wtSwLen', 5)), showSR: gc('wtShowSR', true), showBos: gc('wtShowBos', false),
    showRisk: gc('wtShowRisk', true), atrLen: Math.max(1, gi('wtAtrLen', 14)), slMult: Math.max(0.1, gf('wtSlMult', 1.5)),
    tp1R: Math.max(0.1, gf('wtTp1R', 1.5)), tp2R: Math.max(0.1, gf('wtTp2R', 3.0)), onlyLatest: gc('wtOnlyLatest', true),
    showDash: gc('wtShowDash', true), showSqzDots: gc('wtShowSqzDots', true), showSqzHist: gc('wtShowSqzHist', true),
    sqzGate: gc('wtSqzGate', false), sqzBB: Math.max(1, gi('wtSqzBB', 20)), sqzBBMult: Math.max(0.1, gf('wtSqzBBMult', 2.0)),
    sqzKC: Math.max(1, gi('wtSqzKC', 20)), sqzKCMult: Math.max(0.1, gf('wtSqzKCMult', 1.5)),
    ema1Show: gc('wtEma1Show', true), ema1Col: gs('wtEma1Col', '#00E5FF'), ema1W: gf('wtEma1W', 1.2), ema1St: gs('wtEma1St', 'solid'),
    ema2Show: gc('wtEma2Show', true), ema2Col: gs('wtEma2Col', '#2979FF'), ema2W: gf('wtEma2W', 1.2), ema2St: gs('wtEma2St', 'solid'),
    ema3Show: gc('wtEma3Show', true), ema3Col: gs('wtEma3Col', '#FFB300'), ema3W: gf('wtEma3W', 1.8), ema3St: gs('wtEma3St', 'solid'),
    ema4Show: gc('wtEma4Show', true), ema4Col: gs('wtEma4Col', '#E040FB'), ema4W: gf('wtEma4W', 2.0), ema4St: gs('wtEma4St', 'solid'),
    wtBullCol: gs('wtBullCol', '#00E676'), wtBearCol: gs('wtBearCol', '#FF1744'), wt1W: gf('wt1W', 2.0),
    wt2Col: gs('wt2Col', '#cbd5e1'), wt2W: gf('wt2W', 1.2), showMomHist: gc('wtShowMomHist', true),
    srResCol: gs('wtSrResCol', '#FF1744'), srSupCol: gs('wtSrSupCol', '#00E676'), srW: gf('wtSrW', 1.0), srSt: gs('wtSrSt', 'dot'),
    divBullCol: gs('wtDivBullCol', '#00E676'), divBearCol: gs('wtDivBearCol', '#FF1744'), divW: gf('wtDivW', 2.0),
    riskW: gf('wtRiskW', 1.1), slCol: gs('wtSlCol', '#FF1744'), tpCol: gs('wtTpCol', '#00E676'),
    sqzOnCol: gs('wtSqzOnCol', '#22d3ee'), sqzOffCol: gs('wtSqzOffCol', '#94a3b8'), sqzDotSize: Math.max(0.5, gf('wtSqzDotSize', 1.0)),
  };
  state._wtProCache = null;
  localStorage.setItem('mza_wtpro_cfg_v2', JSON.stringify(state.wtProCfg));
  scheduleRender();
}
function updateMacdlCfg() {
  const sqzEl = document.getElementById('macdlSqzCoupled');
  state.macdlCfg = {
    short: Math.max(1, parseInt(document.getElementById('macdlShort').value, 10) || 8),
    long: Math.max(1, parseInt(document.getElementById('macdlLong').value, 10) || 21),
    sig: Math.max(1, parseInt(document.getElementById('macdlSig').value, 10) || 5),
    sqzCoupled: sqzEl ? !!sqzEl.checked : true,
    showMACD: !!document.getElementById('macdlShowMACD').checked,
    showSignal: !!document.getElementById('macdlShowSignal').checked,
  };
  localStorage.setItem('mza_macdl_cfg_v2', JSON.stringify(state.macdlCfg));
  scheduleRender();
}
function toggleBuiltIn(key, val) {
  state.builtIn[key] = val;
  localStorage.setItem('mza_builtin', JSON.stringify(state.builtIn));
  if (key === 'macdl') {
    if (val) { setSubMode('macdl'); return; }
    if (state.subMode === 'wtpro') {
    const wcfg = state.wtProCfg || {};
    const wt = calcWaveTrendPro(candles, wcfg);
    if (wt) {
      let maxAbsW = Math.max(100, Math.abs(wt.obExt), Math.abs(wt.osExt));
      for (let i = Math.max(0, s); i < e; i++) {
        if (isFinite(wt.wt1[i])) maxAbsW = Math.max(maxAbsW, Math.abs(wt.wt1[i]));
      }
      const yWt = v => midY - (v / maxAbsW) * (DH * 0.44) * state.subYZoom;

      // OB / OS Zone fills & lines
      dctx.save();
      dctx.beginPath(); dctx.rect(0, 0, PW, DH); dctx.clip();
      const yOB = yWt(wt.obLvl), yOBx = yWt(wt.obExt);
      const yOS = yWt(wt.osLvl), yOSx = yWt(wt.osExt);
      dctx.fillStyle = 'rgba(255,23,68,0.12)';
      dctx.fillRect(0, yOBx, PW, Math.max(1, yOB - yOBx));
      dctx.fillStyle = 'rgba(0,230,118,0.12)';
      dctx.fillRect(0, yOS, PW, Math.max(1, yOSx - yOS));
      const drawH = (y, col, dash) => {
        dctx.strokeStyle = col; dctx.lineWidth = 1; dctx.setLineDash(dash);
        dctx.beginPath(); dctx.moveTo(0, y); dctx.lineTo(PW, y); dctx.stroke();
      };
      drawH(yOB, 'rgba(255,23,68,0.45)', [4, 3]);
      drawH(yOS, 'rgba(0,230,118,0.45)', [4, 3]);
      drawH(midY, 'rgba(255,255,255,0.28)', []);
      dctx.setLineDash([]);

      // Optional SQZMOM Histogram scaled onto WT pane
      if (wcfg.showSqzHist !== false) {
        let maxSq = 1e-6;
        for (let i = Math.max(0, s); i < e; i++) maxSq = Math.max(maxSq, Math.abs(wt.sqz.sqzVal[i] || 0));
        const sqScale = (maxAbsW * 0.65) / maxSq;
        for (let i = Math.max(0, s); i < e; i++) {
          const sv = wt.sqz.sqzVal[i];
          const prevSv = i > 0 ? wt.sqz.sqzVal[i - 1] : sv;
          dctx.fillStyle = sv >= 0
            ? (sv >= prevSv ? 'rgba(8,153,129,0.28)' : 'rgba(8,153,129,0.14)')
            : (sv <= prevSv ? 'rgba(242,54,69,0.28)' : 'rgba(242,54,69,0.14)');
          const x = xOf(i), yv = yWt(sv * sqScale);
          dctx.fillRect(x - bodyW / 2, Math.min(midY, yv), bodyW, Math.max(1.5, Math.abs(yv - midY)));
        }
      }

      // WT Momentum Histogram (wt1 - wt2)
      if (wcfg.showMomHist !== false) {
        for (let i = Math.max(0, s); i < e; i++) {
          const hv = wt.hist[i], phv = i > 0 ? wt.hist[i - 1] : hv;
          dctx.fillStyle = hv >= 0
            ? (hv > phv ? 'rgba(0,230,118,0.55)' : 'rgba(0,230,118,0.22)')
            : (hv < phv ? 'rgba(255,23,68,0.55)' : 'rgba(255,23,68,0.22)');
          const x = xOf(i), yv = yWt(hv);
          dctx.fillRect(x - bodyW * 0.32, Math.min(midY, yv), Math.max(1.5, bodyW * 0.64), Math.max(1, Math.abs(yv - midY)));
        }
      }

      // Wave 2 (wt2)
      dctx.strokeStyle = wcfg.wt2Col || '#cbd5e1';
      dctx.lineWidth = wcfg.wt2W || 1.2;
      dctx.beginPath();
      let st2 = false;
      for (let i = Math.max(0, s); i < e; i++) {
        if (wt.wt2[i] === null) continue;
        const x = xOf(i), y = yWt(wt.wt2[i]);
        if (!st2) { dctx.moveTo(x, y); st2 = true; } else dctx.lineTo(x, y);
      }
      dctx.stroke();

      // Wave 1 (wt1) colored by wt1 >= wt2
      dctx.lineWidth = wcfg.wt1W || 2.0;
      for (let i = Math.max(1, s + 1); i < e; i++) {
        const w0 = wt.wt1[i - 1], w1 = wt.wt1[i], w2 = wt.wt2[i];
        dctx.strokeStyle = (w2 === null || w1 >= w2) ? (wcfg.wtBullCol || '#00E676') : (wcfg.wtBearCol || '#FF1744');
        dctx.beginPath(); dctx.moveTo(xOf(i - 1), yWt(w0)); dctx.lineTo(xOf(i), yWt(w1)); dctx.stroke();
      }

      // Divergence lines in WT pane
      if (wcfg.showDiv !== false) {
        wt.divLines.forEach(dl => {
          if (dl.x2 < s || dl.x1 >= e) return;
          dctx.strokeStyle = dl.bull ? (wcfg.divBullCol || '#00E676') : (wcfg.divBearCol || '#FF1744');
          dctx.lineWidth = dl.hid ? Math.max(0.8, (wcfg.divW || 2.0) * 0.65) : (wcfg.divW || 2.0);
          dctx.setLineDash(dl.hid ? [4, 3] : []);
          dctx.beginPath(); dctx.moveTo(xOf(dl.x1), yWt(dl.w1)); dctx.lineTo(xOf(dl.x2), yWt(dl.w2)); dctx.stroke();
        });
        dctx.setLineDash([]);
      }

      // Pane signal dots
      wt.signals.forEach(sg => {
        if (sg.idx < s || sg.idx >= e) return;
        if (sg.kind === 'EARLY_BUY' || sg.kind === 'EARLY_SELL') return;
        const isB = sg.kind === 'BUY' || sg.kind === 'STRONG_BUY';
        dctx.fillStyle = isB ? (wcfg.wtBullCol || '#00E676') : (wcfg.wtBearCol || '#FF1744');
        dctx.beginPath();
        dctx.arc(xOf(sg.idx), yWt(sg.wt2Val), 3.0, 0, Math.PI * 2);
        dctx.fill();
      });

      // High-Contrast Squeeze Dots on Zero Line
      if (wcfg.showSqzDots !== false) {
        const dScale = Math.max(0.5, wcfg.sqzDotSize || 1.0);
        const dotOnR = Math.max(2.0, Math.min(3.2, bodyW * 0.27)) * dScale;
        const dotOffR = Math.max(1.1, Math.min(1.8, bodyW * 0.16)) * dScale;
        for (let i = Math.max(0, s); i < e; i++) {
          const x = xOf(i);
          dctx.beginPath();
          dctx.arc(x, midY, wt.sqz.sqzOn[i] ? dotOnR : dotOffR, 0, Math.PI * 2);
          if (wt.sqz.sqzOn[i]) { dctx.fillStyle = wcfg.sqzOnCol || '#22d3ee'; dctx.fill(); }
          else if (wt.sqz.sqzOff[i]) { dctx.fillStyle = wcfg.sqzOffCol || '#94a3b8'; dctx.fill(); }
          else { dctx.fillStyle = '#3b82f6'; dctx.fill(); }
        }
      }
      dctx.restore();

      const refIdx = (state.hoverIdx !== null && state.hoverIdx >= 0 && state.hoverIdx < candles.length)
        ? state.hoverIdx : candles.length - 1;
      const sqTxt = wt.sqz.sqzOn[refIdx] ? 'SQZ: ON (จุดฟ้า)' : (wt.sqz.sqzOff[refIdx] ? 'SQZ: OFF (จุดเทา)' : 'SQZ: NEUT');
      if (subInfoEl) {
        const w1 = wt.wt1[refIdx], w2 = wt.wt2[refIdx];
        subInfoEl.textContent = `WT Pro (${wcfg.chLen||10},${wcfg.avgLen||21},${wcfg.sigLen||4})  WT1: ${isFinite(w1)?w1.toFixed(1):'-'} | WT2: ${w2!==null?w2.toFixed(1):'-'} | Mom: ${wt.momStr[refIdx].toFixed(0)}% | Score B:${wt.buyScoreArr[refIdx]}/5 S:${wt.sellScoreArr[refIdx]}/5  [${sqTxt}]`;
      }
      dctx.fillStyle = '#787b86';
      dctx.font = '10px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif';
      const scaleTop = maxAbsW / state.subYZoom;
      dctx.fillText(scaleTop.toFixed(0), PW + 8, 14);
      dctx.fillText('0', PW + 8, midY + 3);
      dctx.fillText((-scaleTop).toFixed(0), PW + 8, DH - 4);
    }
  } else if (state.subMode === 'mars60') {
    const nLen = candles.length;
    const winN = 10;
    const atrArr = new Float64Array(nLen);
    let trRoll = 0;
    for (let i = 0; i < nLen; i++) {
      const tr = i === 0 ? (candles[0].high - candles[0].low)
        : Math.max(
            candles[i].high - candles[i].low,
            Math.abs(candles[i].high - candles[i - 1].close),
            Math.abs(candles[i].low - candles[i - 1].close)
          );
      trRoll += tr;
      if (i >= 14) {
        const oldTr = i === 14 ? (candles[0].high - candles[0].low)
          : Math.max(
              candles[i - 14].high - candles[i - 14].low,
              Math.abs(candles[i - 14].high - candles[i - 15].close),
              Math.abs(candles[i - 14].low - candles[i - 15].close)
            );
        trRoll -= oldTr;
      }
      atrArr[i] = Math.max(1e-4, trRoll / Math.min(i + 1, 14));
    }

    const rawSc = new Float64Array(nLen);
    const smSc = new Float64Array(nLen);
    const histArr = new Float64Array(nLen);
    const impArr = new Float64Array(nLen);
    for (let i = 0; i < nLen; i++) {
      const wLo = Math.max(0, i - winN);
      const curAtr = atrArr[i];
      let wSum = 0, wBodyAtr = 0, wStepAtr = 0, wDirSign = 0;
      for (let k = wLo; k <= i; k++) {
        const wk = (k - wLo + 1); // Triangular fade-in weights (eliminates c0 anchor cliff)
        const ck = candles[k];
        const body = ck.close - ck.open;
        const effRng = Math.max(0.35 * curAtr, ck.high - ck.low);
        wBodyAtr += wk * (body / curAtr);
        const step = k > 0 ? (ck.close - candles[k - 1].close) : body;
        wStepAtr += wk * (step / curAtr);
        wDirSign += wk * (body / effRng);
        wSum += wk;
      }
      const avgImpulseAtr = (0.55 * wStepAtr + 0.45 * wBodyAtr) / Math.max(1, wSum);
      const dirEff = wDirSign / Math.max(1, wSum);
      const consistency = Math.abs(dirEff);
      const drive = (0.62 * avgImpulseAtr + 0.38 * dirEff) * (0.75 + 0.45 * consistency);
      const scaled = (drive / (1.0 + 0.32 * Math.abs(drive))) * 96.0;
      rawSc[i] = Math.max(-98, Math.min(98, scaled));
      histArr[i] = Math.max(-98, Math.min(98, dirEff * Math.min(1.25, 0.55 + 0.75 * Math.abs(avgImpulseAtr)) * 90.0));
      impArr[i] = avgImpulseAtr;
      // Causal 3-bar WMA [0.18, 0.30, 0.52] (no flat-top median plateaus)
      if (i >= 2) smSc[i] = 0.18 * rawSc[i - 2] + 0.30 * rawSc[i - 1] + 0.52 * rawSc[i];
      else if (i === 1) smSc[i] = 0.35 * rawSc[0] + 0.65 * rawSc[1];
      else smSc[i] = rawSc[0];
    }

    const midY = DH * 0.5;
    const yOfM = v => midY - (Math.max(-100, Math.min(100, v)) / 105.0) * (DH * 0.45) * state.subYZoom;
    // Noise Zone (-30..+30)
    dctx.fillStyle = 'rgba(100, 116, 139, 0.16)';
    const yTop30 = yOfM(30), yBot30 = yOfM(-30);
    dctx.fillRect(0, yTop30, PW, yBot30 - yTop30);
    // +90 / +65 / 0 / -65 / -90 lines
    [[90, 'rgba(16,185,129,0.22)', [2,4]], [65, '#10b981', [4,4]], [0, '#475569', []], [-65, '#ef4444', [4,4]], [-90, 'rgba(239,68,68,0.22)', [2,4]]].forEach(([lvl, col, dash]) => {
      dctx.save(); dctx.strokeStyle = col; dctx.lineWidth = 1; dctx.setLineDash(dash);
      const yy = yOfM(lvl); dctx.beginPath(); dctx.moveTo(0, yy); dctx.lineTo(PW, yy); dctx.stroke();
      dctx.restore();
    });
    const bw = Math.max(1.5, Math.min(8, colW * 0.6));
    // Aligned Histogram per candle (brighter on strong >|65| impulse)
    for (let i = Math.max(0, s); i < e; i++) {
      const xx = xOf(i), hv = histArr[i], yh = yOfM(hv);
      const isPunch = Math.abs(smSc[i]) >= 65;
      dctx.fillStyle = hv >= 0
        ? (isPunch ? 'rgba(16, 185, 129, 0.52)' : 'rgba(16, 185, 129, 0.30)')
        : (isPunch ? 'rgba(239, 68, 68, 0.52)' : 'rgba(239, 68, 68, 0.30)');
      dctx.fillRect(xx - bw * 0.5, Math.min(midY, yh), bw, Math.abs(yh - midY));
    }
    // Aligned MARS-60 v2 Core Line per candle
    dctx.strokeStyle = '#38bdf8'; dctx.lineWidth = 2.1;
    dctx.beginPath();
    let started = false;
    for (let i = Math.max(0, s); i < e; i++) {
      const xx = xOf(i), yy = yOfM(smSc[i]);
      if (!started) { dctx.moveTo(xx, yy); started = true; } else dctx.lineTo(xx, yy);
    }
    dctx.stroke();

    const refIdx = (state.hoverIdx !== null && state.hoverIdx >= 0 && state.hoverIdx < nLen)
      ? state.hoverIdx : Math.max(0, nLen - 1);
    const barSc = nLen > 0 ? smSc[refIdx] : 0;
    const barImp = nLen > 0 ? impArr[refIdx] : 0;
    // Live 1s MARS-60 v2 Status Badge (top-left)
    const m60 = (state.bundle && state.bundle.mars60) ? state.bundle.mars60 : null;
    const st = (m60 && m60.ok) ? m60.status : (barSc >= 65 ? 'PASS_BUY' : (barSc <= -65 ? 'PASS_SELL' : 'WAIT'));
    const sc = (m60 && m60.ok) ? Number(m60.score || 0).toFixed(1) : barSc.toFixed(1);
    const ent = (m60 && m60.ok) ? Number(m60.entropy || 1).toFixed(2) : '—';
    const spR = (m60 && m60.ok) ? Number(m60.spread_ratio || 1).toFixed(2) : '1.00';
    const stCol = st === 'PASS_BUY' ? '#10b981' : (st === 'PASS_SELL' ? '#ef4444' : (st === 'REJECT' ? '#f97316' : '#94a3b8'));
    dctx.fillStyle = stCol; dctx.font = 'bold 12px monospace';
    dctx.fillText(`MARS-60 v2: Bar ${barSc.toFixed(1)} (${barImp >= 0 ? '+' : ''}${barImp.toFixed(2)}ATR) | 1s:${sc} [${st}] · Ent:${ent} · Sp:${spR}x`, 10, 16);
    if (subInfoEl) {
      subInfoEl.textContent = `MARS-60 v2.0 (Zero-Cliff ATR Impulse)  Bar: ${barSc.toFixed(1)} | Imp: ${barImp >= 0 ? '+' : ''}${barImp.toFixed(2)} ATR | 1s Live: ${sc} [${st}]`;
    }
    dctx.fillStyle = '#64748b'; dctx.font = '10px monospace';
    dctx.fillText('+90', PW + 8, yOfM(90) + 3);
    dctx.fillStyle = '#10b981'; dctx.fillText('+65', PW + 8, yOfM(65) + 3);
    dctx.fillStyle = '#94a3b8'; dctx.fillText('  0', PW + 8, midY + 3);
    dctx.fillStyle = '#ef4444'; dctx.fillText('-65', PW + 8, yOfM(-65) + 3);
    dctx.fillStyle = '#64748b'; dctx.fillText('-90', PW + 8, yOfM(-90) + 3);
  } else if (state.subMode === 'impmacd') {
    const nLen = candles.length;
    const lenMA = 34, lenSig = 9;
    const hlc3 = candles.map(c => (c.high + c.low + c.close) / 3.0);
    const smmaArr = (arr, len) => {
      const out = new Float64Array(arr.length);
      out[0] = arr[0];
      for (let i = 1; i < arr.length; i++) out[i] = (out[i-1] * (len - 1) + arr[i]) / len;
      return out;
    };
    const hiS = smmaArr(candles.map(c => c.high), lenMA);
    const loS = smmaArr(candles.map(c => c.low), lenMA);
    const e1 = calcEMA(hlc3, lenMA);
    const e2 = calcEMA(e1, lenMA);
    const md = new Float64Array(nLen);
    for (let i = 0; i < nLen; i++) {
      const mi = 2 * e1[i] - e2[i];
      md[i] = mi > hiS[i] ? (mi - hiS[i]) : (mi < loS[i] ? (mi - loS[i]) : 0);
    }
    const sb = new Float64Array(nLen);
    let sSum = 0;
    for (let i = 0; i < nLen; i++) {
      sSum += md[i];
      if (i >= lenSig) sSum -= md[i - lenSig];
      sb[i] = sSum / Math.min(i + 1, lenSig);
    }
    let maxAbsI = 0.05;
    for (let i = Math.max(0, s); i < e; i++) {
      maxAbsI = Math.max(maxAbsI, Math.abs(md[i]), Math.abs(sb[i]));
    }
    const midY = DH * 0.5;
    const yOfI = v => midY - (v / maxAbsI) * (DH * 0.42) * state.subYZoom;
    dctx.strokeStyle = '#363a45'; dctx.lineWidth = 1;
    dctx.beginPath(); dctx.moveTo(0, midY); dctx.lineTo(PW, midY); dctx.stroke();

    // Histogram md (4-color LazyBear style: lime/green above, red/orange below)
    const bw = Math.max(2, colW * 0.68);
    for (let i = Math.max(0, s); i < e; i++) {
      const x = xOf(i), v = md[i], yv = yOfI(v);
      const isUp = candles[i].close >= candles[i].open;
      dctx.fillStyle = v > 0 ? (v >= (md[i-1]||0) ? '#22c55e' : '#15803d') : (v < 0 ? (v <= (md[i-1]||0) ? '#ef4444' : '#f97316') : '#475569');
      dctx.fillRect(x - bw / 2, Math.min(midY, yv), bw, Math.max(1.5, Math.abs(yv - midY)));
    }
    // Signal line sb
    dctx.strokeStyle = '#facc15'; dctx.lineWidth = 1.6;
    dctx.beginPath();
    for (let i = Math.max(0, s); i < e; i++) {
      const x = xOf(i), y = yOfI(sb[i]);
      if (i === Math.max(0, s)) dctx.moveTo(x, y); else dctx.lineTo(x, y);
    }
    dctx.stroke();

    const refIdx = Math.min(nLen - 1, Math.max(0, e - 1));
    const subInfoEl = document.getElementById('subHdrInfo');
    if (subInfoEl) {
      const vMd = md[refIdx], vSb = sb[refIdx];
      const stTxt = vMd === 0 ? '⏸ DEAD CHOP (0)' : (vMd > vSb ? '🟢 IMPULSE UP' : '🔴 IMPULSE DN');
      subInfoEl.textContent = `Impulse MACD (34,9) MD: ${vMd.toFixed(2)} | Sig: ${vSb.toFixed(2)} [${stTxt}]`;
    }
    dctx.fillStyle = '#787b86';
    dctx.font = '10px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif';
    const scT = maxAbsI / state.subYZoom;
    dctx.fillText(scT.toFixed(1), PW + 8, 14);
    dctx.fillText('0', PW + 8, midY + 3);
    dctx.fillText((-scT).toFixed(1), PW + 8, DH - 4);
  } else if (state.subMode === 'macdl') { setSubMode('delta'); return; }
  }
  if (key === 'wtpro') {
    if (val) { setSubMode('wtpro'); return; }
    if (state.subMode === 'wtpro') { setSubMode('delta'); return; }
  }
  if (key === 'impmacd') {
    if (val) { setSubMode('impmacd'); return; }
    if (state.subMode === 'impmacd') { setSubMode('delta'); return; }
  }
  renderAll();
}
function addCustomInd() {
  const inp = document.getElementById('customIndInput');
  const raw = inp.value.trim().toUpperCase();
  if (!raw) return;
  const m = raw.match(/^(EMA|SMA|BB|LINE|MACDL)\(([^)]+)\)$/);
  if (!m) { alert('รูปแบบ: EMA(14), SMA(50), BB(20,2), MACDL(12,26,9) หรือ LINE(3620)'); return; }
  if (m[1] === 'MACDL') {
    const parts = m[2].split(',').map(v => parseInt(v.trim(), 10));
    state.macdlCfg.short = Math.max(1, parts[0] || 12);
    state.macdlCfg.long = Math.max(1, parts[1] || 26);
    state.macdlCfg.sig = Math.max(1, parts[2] || 9);
    localStorage.setItem('mza_macdl_cfg', JSON.stringify(state.macdlCfg));
    inp.value = '';
    setSubMode('macdl');
    return;
  }
  const palette = ['#38bdf8','#f472b6','#a78bfa','#facc15','#34d399'];
  state.customInds.push({ raw, kind: m[1], arg: m[2], color: palette[state.customInds.length % palette.length] });
  localStorage.setItem('mza_custom_inds', JSON.stringify(state.customInds));
  inp.value = '';
  renderCustomIndTags();
  renderAll();
}
function removeCustomInd(idx) {
  state.customInds.splice(idx, 1);
  localStorage.setItem('mza_custom_inds', JSON.stringify(state.customInds));
  renderCustomIndTags();
  renderAll();
}
function renderCustomIndTags() {
  const box = document.getElementById('customIndList');
  box.innerHTML = state.customInds.map((c, i) =>
    `<span style="background:#1e222d;border:1px solid ${c.color};color:${c.color};padding:2px 7px;border-radius:12px;font-size:11px;display:inline-flex;align-items:center;gap:5px;">${c.raw} <b style="cursor:pointer;color:#f87171;" onclick="removeCustomInd(${i})">×</b></span>`
  ).join('');
}

function calcEMA(closes, period) {
  const k = 2 / (period + 1);
  const out = [];
  let prev = closes[0];
  for (let i = 0; i < closes.length; i++) {
    prev = i === 0 ? closes[i] : closes[i] * k + prev * (1 - k);
    out.push(prev);
  }
  return out;
}
function calcSMA(closes, period) {
  const out = [];
  let sum = 0;
  for (let i = 0; i < closes.length; i++) {
    sum += closes[i];
    if (i >= period) sum -= closes[i - period];
    out.push(i >= period - 1 ? sum / period : null);
  }
  return out;
}
function calcBB(closes, period, mult) {
  const sma = calcSMA(closes, period);
  const up = [], dn = [];
  for (let i = 0; i < closes.length; i++) {
    if (sma[i] === null) { up.push(null); dn.push(null); continue; }
    let sq = 0;
    for (let j = i - period + 1; j <= i; j++) sq += (closes[j] - sma[i]) ** 2;
    const sd = Math.sqrt(sq / period);
    up.push(sma[i] + mult * sd);
    dn.push(sma[i] - mult * sd);
  }
  return { mid: sma, up, dn };
}
function calcMACDLeader(closes, shortLength = 8, longLength = 21, sigLength = 5) {
  if (!closes || closes.length === 0) return { macdl: [], macd: [], signal: [] };
  const sema = calcEMA(closes, shortLength);
  const lema = calcEMA(closes, longLength);
  const diffS = closes.map((c, i) => c - sema[i]);
  const diffL = closes.map((c, i) => c - lema[i]);
  const emaDiffS = calcEMA(diffS, shortLength);
  const emaDiffL = calcEMA(diffL, longLength);
  const macdl = sema.map((v, i) => (v + emaDiffS[i]) - (lema[i] + emaDiffL[i]));
  const macd = sema.map((v, i) => v - lema[i]);
  const signal = calcSMA(macd, sigLength);
  return { macdl, macd, signal };
}
function calcLinreg0(arr, length) {
  const n = arr.length;
  const out = new Array(n).fill(0);
  if (n < length || length < 2) return out;
  const xm = (length - 1) * 0.5;
  let denom = 0;
  for (let x = 0; x < length; x++) denom += (x - xm) * (x - xm);
  for (let i = length - 1; i < n; i++) {
    let ym = 0;
    for (let x = 0; x < length; x++) ym += arr[i - length + 1 + x];
    ym /= length;
    let num = 0;
    for (let x = 0; x < length; x++) num += (x - xm) * (arr[i - length + 1 + x] - ym);
    const slope = num / denom;
    const intercept = ym - slope * xm;
    out[i] = intercept + slope * (length - 1);
  }
  return out;
}
function calcSqueezeState(candles, lengthBB = 20, multBB = 2.0, lengthKC = 20, multKC = 1.5) {
  const n = candles ? candles.length : 0;
  const sqzOn = new Array(n).fill(false);
  const sqzOff = new Array(n).fill(false);
  const sqzWeight = new Array(n).fill(1.0);
  const sqzVal = new Array(n).fill(0);
  if (n < 2) return { sqzOn, sqzOff, sqzWeight, sqzVal };
  const tr = new Array(n).fill(0);
  for (let i = 0; i < n; i++) {
    const h = candles[i].high, l = candles[i].low;
    if (i === 0) { tr[i] = h - l; }
    else {
      const pc = candles[i - 1].close;
      tr[i] = Math.max(h - l, Math.abs(h - pc), Math.abs(l - pc));
    }
  }
  const closes = candles.map(c => c.close);
  const bb = calcBB(closes, lengthBB, multBB);
  const maKC = calcSMA(closes, lengthKC);
  const rangema = calcSMA(tr, lengthKC);
  const detrend = new Array(n).fill(0);
  for (let i = 0; i < n; i++) {
    if (bb.up[i] !== null && bb.dn[i] !== null && maKC[i] !== null && rangema[i] !== null) {
      const kcHalf = Math.max(rangema[i] * multKC, 1e-6);
      const upperKC = maKC[i] + kcHalf;
      const lowerKC = maKC[i] - kcHalf;
      sqzOn[i] = (bb.dn[i] > lowerKC) && (bb.up[i] < upperKC);
      sqzOff[i] = (bb.dn[i] < lowerKC) && (bb.up[i] > upperKC);
      const dev = (bb.up[i] - bb.dn[i]) * 0.5;
      const ratio = dev / kcHalf;
      sqzWeight[i] = Math.min(Math.max(ratio, 0.25), 2.5);
    }
    const startK = Math.max(0, i - lengthKC + 1);
    let hh = -Infinity, ll = Infinity;
    for (let k = startK; k <= i; k++) {
      if (candles[k].high > hh) hh = candles[k].high;
      if (candles[k].low < ll) ll = candles[k].low;
    }
    const avgHL = 0.5 * (hh + ll);
    const avgAll = 0.5 * (avgHL + (maKC[i] !== null ? maKC[i] : closes[i]));
    detrend[i] = closes[i] - avgAll;
  }
  const lr = calcLinreg0(detrend, lengthKC);
  for (let i = 0; i < n; i++) sqzVal[i] = lr[i];
  return { sqzOn, sqzOff, sqzWeight, sqzVal };
}
function calcWaveTrendPro(candles, cfg) {
  const n = candles ? candles.length : 0;
  if (n < 5) return null;
  const key = `${n}_${candles[n-1].time}_${candles[n-1].close}_${JSON.stringify(cfg)}`;
  if (state._wtProCache && state._wtProCache.key === key) return state._wtProCache.data;

  const chLen = Math.max(1, cfg.chLen || 10);
  const avgLen = Math.max(1, cfg.avgLen || 21);
  const sigLen = Math.max(1, cfg.sigLen || 4);
  const obLvl = cfg.obLvl ?? 60, obExt = cfg.obExt ?? 80;
  const osLvl = cfg.osLvl ?? -60, osExt = cfg.osExt ?? -80;
  const zoneLb = Math.max(1, cfg.zoneLb || 5);

  const closes = candles.map(c => c.close);
  const ap = candles.map(c => (c.high + c.low + c.close) / 3.0);
  const esa = calcEMA(ap, chLen);
  const absDiff = ap.map((v, i) => Math.abs(v - esa[i]));
  const devi = calcEMA(absDiff, chLen);
  const ci = ap.map((v, i) => devi[i] === 0 ? 0.0 : (v - esa[i]) / (0.015 * devi[i]));
  const wt1 = calcEMA(ci, avgLen);
  const wt2 = calcSMA(wt1, sigLen);
  const hist = wt1.map((v, i) => wt2[i] !== null ? v - wt2[i] : 0.0);

  // Momentum strength % (relative to last 100 bars)
  const dWt = wt1.map((v, i) => i === 0 ? 0.0 : v - wt1[i - 1]);
  const momStr = new Array(n).fill(0);
  for (let i = 0; i < n; i++) {
    let mx = 0;
    for (let k = Math.max(0, i - 99); k <= i; k++) mx = Math.max(mx, Math.abs(dWt[k]));
    momStr[i] = mx === 0 ? 0 : (Math.abs(dWt[i]) / mx) * 100.0;
  }

  // EMAs & Trend Dir
  const ema1 = calcEMA(closes, cfg.len1 || 20);
  const ema2 = calcEMA(closes, cfg.len2 || 50);
  const ema3 = calcEMA(closes, cfg.len3 || 100);
  const ema4 = calcEMA(closes, cfg.len4 || 200);
  const trendDir = new Array(n).fill(0);
  for (let i = 0; i < n; i++) {
    const bullStack = ema1[i] > ema2[i] && ema2[i] > ema3[i] && ema3[i] > ema4[i];
    const bearStack = ema1[i] < ema2[i] && ema2[i] < ema3[i] && ema3[i] < ema4[i];
    const slopeUp = i >= 3 ? ema2[i] > ema2[i - 3] : false;
    const slopeDn = i >= 3 ? ema2[i] < ema2[i - 3] : false;
    if (bullStack && closes[i] > ema1[i] && slopeUp) trendDir[i] = 2;
    else if (closes[i] > ema2[i] && ema2[i] > ema4[i]) trendDir[i] = 1;
    else if (bearStack && closes[i] < ema1[i] && slopeDn) trendDir[i] = -2;
    else if (closes[i] < ema2[i] && ema2[i] < ema4[i]) trendDir[i] = -1;
  }
  let lastFlip = -1;
  for (let i = 1; i < n; i++) {
    if ((trendDir[i] > 0 && trendDir[i - 1] <= 0) || (trendDir[i] < 0 && trendDir[i - 1] >= 0)) lastFlip = i;
  }
  const flipAge = lastFlip >= 0 ? (n - 1 - lastFlip) : 999;
  const trendPhase = flipAge <= 10 ? 'Reversal (new)' : 'Continuation';

  // Market Structure (causal confirmed pivots)
  const swLen = Math.max(2, cfg.swLen || 5);
  const lastSH = new Array(n).fill(null);
  const lastSL = new Array(n).fill(null);
  const mStruct = new Array(n).fill(0);
  const bosEvents = [];
  let curSH = null, curSL = null, curMS = 0;
  for (let i = swLen * 2; i < n; i++) {
    const pIdx = i - swLen;
    let isPH = true, isPL = true;
    for (let k = pIdx - swLen; k <= pIdx + swLen; k++) {
      if (k === pIdx) continue;
      if (candles[k].high >= candles[pIdx].high) isPH = false;
      if (candles[k].low <= candles[pIdx].low) isPL = false;
    }
    if (isPH) curSH = candles[pIdx].high;
    if (isPL) curSL = candles[pIdx].low;
    lastSH[i] = curSH;
    lastSL[i] = curSL;
    const prevC = closes[i - 1], prevSH = lastSH[i - 1], prevSL = lastSL[i - 1];
    const bullBreak = curSH !== null && prevSH !== null && prevC <= prevSH && closes[i] > curSH;
    const bearBreak = curSL !== null && prevSL !== null && prevC >= prevSL && closes[i] < curSL;
    if (bullBreak) {
      const isCh = curMS === -1;
      curMS = 1;
      bosEvents.push({ idx: i, price: candles[i].low, text: isCh ? 'MSS' : 'BOS', bull: true });
    } else if (bearBreak) {
      const isCh = curMS === 1;
      curMS = -1;
      bosEvents.push({ idx: i, price: candles[i].high, text: isCh ? 'MSS' : 'BOS', bull: false });
    }
    mStruct[i] = curMS;
  }

  // Divergence (causal confirmed pivots on wt1)
  const pivL = Math.max(1, cfg.pivL || 5), pivR = Math.max(1, cfg.pivR || 5);
  const rngMin = Math.max(1, cfg.rngMin || 5), rngMax = Math.max(5, cfg.rngMax || 60);
  const divRecentBars = Math.max(1, cfg.divRecent || 20);
  const divLines = [];
  const divBullAt = new Array(n).fill(false);
  const divBearAt = new Array(n).fill(false);
  let prevPlWt = null, prevPlPx = null, prevPlBar = null;
  let prevPhWt = null, prevPhPx = null, prevPhBar = null;
  let lastBullDivBar = -999, lastBearDivBar = -999;
  const divBullRecent = new Array(n).fill(false);
  const divBearRecent = new Array(n).fill(false);

  for (let i = pivL + pivR; i < n; i++) {
    const pIdx = i - pivR;
    let isPL = true, isPH = true;
    for (let k = pIdx - pivL; k <= pIdx + pivR; k++) {
      if (k === pIdx) continue;
      if (wt1[k] <= wt1[pIdx]) isPL = false;
      if (wt1[k] >= wt1[pIdx]) isPH = false;
    }
    if (cfg.showDiv !== false && isPL) {
      const pxL = candles[pIdx].low;
      if (prevPlBar !== null) {
        const dist = pIdx - prevPlBar;
        if (dist >= rngMin && dist <= rngMax && wt1[pIdx] < 0 && prevPlWt < 0) {
          if (wt1[pIdx] > prevPlWt && pxL < prevPlPx) {
            divBullAt[i] = true; lastBullDivBar = i;
            divLines.push({ x1: prevPlBar, w1: prevPlWt, p1: prevPlPx, x2: pIdx, w2: wt1[pIdx], p2: pxL, bull: true, hid: false });
          } else if (cfg.showHid && wt1[pIdx] < prevPlWt && pxL > prevPlPx) {
            divBullAt[i] = true; lastBullDivBar = i;
            divLines.push({ x1: prevPlBar, w1: prevPlWt, p1: prevPlPx, x2: pIdx, w2: wt1[pIdx], p2: pxL, bull: true, hid: true });
          }
        }
      }
      prevPlWt = wt1[pIdx]; prevPlPx = pxL; prevPlBar = pIdx;
    }
    if (cfg.showDiv !== false && isPH) {
      const pxH = candles[pIdx].high;
      if (prevPhBar !== null) {
        const dist = pIdx - prevPhBar;
        if (dist >= rngMin && dist <= rngMax && wt1[pIdx] > 0 && prevPhWt > 0) {
          if (wt1[pIdx] < prevPhWt && pxH > prevPhPx) {
            divBearAt[i] = true; lastBearDivBar = i;
            divLines.push({ x1: prevPhBar, w1: prevPhWt, p1: prevPhPx, x2: pIdx, w2: wt1[pIdx], p2: pxH, bull: false, hid: false });
          } else if (cfg.showHid && wt1[pIdx] > prevPhWt && pxH < prevPhPx) {
            divBearAt[i] = true; lastBearDivBar = i;
            divLines.push({ x1: prevPhBar, w1: prevPhWt, p1: prevPhPx, x2: pIdx, w2: wt1[pIdx], p2: pxH, bull: false, hid: true });
          }
        }
      }
      prevPhWt = wt1[pIdx]; prevPhPx = pxH; prevPhBar = pIdx;
    }
    divBullRecent[i] = (i - lastBullDivBar) <= divRecentBars;
    divBearRecent[i] = (i - lastBearDivBar) <= divRecentBars;
  }

  // Squeeze State (BB/KC)
  const sqz = calcSqueezeState(candles, cfg.sqzBB || 20, cfg.sqzBBMult || 2.0, cfg.sqzKC || 20, cfg.sqzKCMult || 1.5);

  // ATR & Signals + Conservative Risk Tracker
  const atrLen = Math.max(1, cfg.atrLen || 14);
  const trArr = new Array(n).fill(0);
  for (let i = 0; i < n; i++) {
    const h = candles[i].high, l = candles[i].low;
    trArr[i] = i === 0 ? (h - l) : Math.max(h - l, Math.abs(h - candles[i-1].close), Math.abs(l - candles[i-1].close));
  }
  const atrArr = calcEMA(trArr, atrLen);

  const signals = []; // { idx, kind: 'BUY'|'SELL'|'STRONG_BUY'|'STRONG_SELL'|'EARLY_BUY'|'EARLY_SELL', wt2Val }
  const buyScoreArr = new Array(n).fill(0);
  const sellScoreArr = new Array(n).fill(0);
  let tradeDir = 0, tEntry = 0, tSL = 0, tTP1 = 0, tTP2 = 0, tp1Hit = false, wins = 0, losses = 0, lastSig = 'None';
  const trades = [];

  for (let i = 2; i < n; i++) {
    if (wt2[i] === null || wt2[i - 1] === null) continue;
    const crossUp = wt1[i - 1] <= wt2[i - 1] && wt1[i] > wt2[i];
    const crossDn = wt1[i - 1] >= wt2[i - 1] && wt1[i] < wt2[i];
    let minW = Infinity, maxW = -Infinity;
    for (let k = Math.max(0, i - zoneLb + 1); k <= i; k++) {
      if (wt1[k] < minW) minW = wt1[k];
      if (wt1[k] > maxW) maxW = wt1[k];
    }
    const recentOS = minW <= osLvl;
    const recentOB = maxW >= obLvl;
    const turnUp = wt1[i - 1] < wt1[i - 2] && wt1[i] > wt1[i - 1];
    const turnDn = wt1[i - 1] > wt1[i - 2] && wt1[i] < wt1[i - 1];
    const minMom = cfg.minMom ?? 40;
    const bullMom = wt1[i] > wt1[i - 1] && momStr[i] >= minMom;
    const bearMom = wt1[i] < wt1[i - 1] && momStr[i] >= minMom;

    const allowLong = !(cfg.blockCounter && trendDir[i] === -2);
    const allowShort = !(cfg.blockCounter && trendDir[i] === 2);
    const buyRev = crossUp && recentOS;
    const sellRev = crossDn && recentOB;
    const buyCont = (cfg.inclCont !== false) && crossUp && !recentOS && trendDir[i] > 0 && wt1[i] < 0;
    const sellCont = (cfg.inclCont !== false) && crossDn && !recentOB && trendDir[i] < 0 && wt1[i] > 0;

    let hadSqz5 = false;
    for (let k = Math.max(0, i - 5); k <= i; k++) if (sqz.sqzOn[k]) hadSqz5 = true;
    const sqzGateOk = !cfg.sqzGate || (sqz.sqzOff[i] && hadSqz5);

    const bSc = (trendDir[i] > 0 ? 1 : 0) + (mStruct[i] === 1 ? 1 : 0) + (bullMom ? 1 : 0) + (divBullRecent[i] ? 1 : 0) + (closes[i] > ema4[i] ? 1 : 0);
    const sSc = (trendDir[i] < 0 ? 1 : 0) + (mStruct[i] === -1 ? 1 : 0) + (bearMom ? 1 : 0) + (divBearRecent[i] ? 1 : 0) + (closes[i] < ema4[i] ? 1 : 0);
    buyScoreArr[i] = bSc;
    sellScoreArr[i] = sSc;

    const minSc = Math.max(1, Math.min(5, cfg.minScore ?? 4));
    const buyConf = (buyRev || buyCont) && allowLong && sqzGateOk;
    const sellConf = (sellRev || sellCont) && allowShort && sqzGateOk;
    const strongBuy = buyConf && bSc >= minSc;
    const strongSell = sellConf && sSc >= minSc;

    if (buyConf) signals.push({ idx: i, kind: strongBuy ? 'STRONG_BUY' : 'BUY', wt2Val: wt2[i] });
    else if (sellConf) signals.push({ idx: i, kind: strongSell ? 'STRONG_SELL' : 'SELL', wt2Val: wt2[i] });

    if (cfg.showEarly !== false && allowLong && turnUp && wt1[i - 1] <= osLvl && wt1[i] < wt2[i] && sqzGateOk) {
      signals.push({ idx: i, kind: 'EARLY_BUY', wt2Val: wt2[i] });
    }
    if (cfg.showEarly !== false && allowShort && turnDn && wt1[i - 1] >= obLvl && wt1[i] > wt2[i] && sqzGateOk) {
      signals.push({ idx: i, kind: 'EARLY_SELL', wt2Val: wt2[i] });
    }

    // Manage open trade
    if (tradeDir === 1) {
      if (candles[i].low <= tSL) { if (!tp1Hit) losses++; tradeDir = 0; }
      else {
        if (!tp1Hit && candles[i].high >= tTP1) { tp1Hit = true; wins++; tSL = tEntry; trades[trades.length - 1].sl = tSL; trades[trades.length - 1].be = true; }
        if (candles[i].high >= tTP2) tradeDir = 0;
      }
      if (trades.length) trades[trades.length - 1].x2 = i;
    } else if (tradeDir === -1) {
      if (candles[i].high >= tSL) { if (!tp1Hit) losses++; tradeDir = 0; }
      else {
        if (!tp1Hit && candles[i].low <= tTP1) { tp1Hit = true; wins++; tSL = tEntry; trades[trades.length - 1].sl = tSL; trades[trades.length - 1].be = true; }
        if (candles[i].low <= tTP2) tradeDir = 0;
      }
      if (trades.length) trades[trades.length - 1].x2 = i;
    }

    const goL = buyConf && tradeDir !== 1 && atrArr[i] > 0;
    const goS = sellConf && tradeDir !== -1 && atrArr[i] > 0;
    if (goL || goS) {
      const rD = (cfg.slMult || 1.5) * atrArr[i];
      tradeDir = goL ? 1 : -1;
      tEntry = closes[i];
      tSL = goL ? tEntry - rD : tEntry + rD;
      tTP1 = goL ? tEntry + rD * (cfg.tp1R || 1.5) : tEntry - rD * (cfg.tp1R || 1.5);
      tTP2 = goL ? tEntry + rD * (cfg.tp2R || 3.0) : tEntry - rD * (cfg.tp2R || 3.0);
      tp1Hit = false;
      const isStr = goL ? strongBuy : strongSell;
      const isRv = goL ? buyRev : sellRev;
      lastSig = `${isStr ? 'STRONG ' : ''}${goL ? 'BUY' : 'SELL'} (${isRv ? 'Rev' : 'Cont'})`;
      trades.push({ x1: i, x2: i, dir: tradeDir, entry: tEntry, sl: tSL, tp1: tTP1, tp2: tTP2, be: false });
    }
  }

  const res = {
    wt1, wt2, hist, momStr, ema1, ema2, ema3, ema4, trendDir, trendPhase,
    lastSH, lastSL, mStruct, bosEvents, divLines, divBullAt, divBearAt,
    divBullRecent, divBearRecent, sqz, signals, buyScoreArr, sellScoreArr,
    trades, wins, losses, lastSig, obLvl, obExt, osLvl, osExt,
  };
  state._wtProCache = { key, data: res };
  return res;
}

const mainC = document.getElementById('mainCanvas');
const deltaC = document.getElementById('deltaCanvas');
const ctx = mainC.getContext('2d');
const dctx = deltaC.getContext('2d');

function resizeCanvases() {
  const rect = mainC.parentElement.getBoundingClientRect();
  const rb = document.getElementById('replayBar');
  const replayH = (state.replay && state.replay.active && rb) ? (rb.offsetHeight || 38) : 0;
  // 80% Price Chart / 20% Delta Panel (adjustable via splitter)
  if (!state.customSplit) {
    state.deltaH = Math.max(85, Math.round((rect.height - replayH) * 0.20) - 27);
  }
  const atrStripH = 36;
  const subTotal = (state.subHidden ? 24 : (state.deltaH + 27)) + atrStripH + replayH;
  mainC.width = Math.max(300, rect.width);
  mainC.height = Math.max(180, rect.height - subTotal);
  const atrC = document.getElementById('atrCanvas');
  if (atrC) { atrC.width = mainC.width; atrC.height = atrStripH; }
  deltaC.width = mainC.width;
  deltaC.height = state.subHidden ? 0 : state.deltaH;
  deltaC.style.height = deltaC.height + 'px';
  scheduleRender();
}
function toggleSubPane() {
  state.subHidden = !state.subHidden;
  syncSubModeUI();
resizeCanvases();
}
function zoomSubPane(factor) {
  state.subYZoom = Math.max(0.4, Math.min(4.0, state.subYZoom * factor));
  scheduleRender();
}
function resetSubZoom() {
  state.subYZoom = 1.0;
  scheduleRender();
}
deltaC.addEventListener('wheel', ev => {
  ev.preventDefault();
  ev.stopPropagation();
  zoomSubPane(ev.deltaY < 0 ? 1.15 : 0.87);
}, { passive: false });
(function initSplitter() {
  const sp = document.getElementById('paneSplitter');
  let dragSp = false, startY = 0, startH = 135;
  sp.addEventListener('mousedown', ev => { dragSp = true; startY = ev.clientY; startH = state.deltaH; ev.preventDefault(); });
  window.addEventListener('mousemove', ev => {
    if (!dragSp) return;
    state.customSplit = true;
    state.deltaH = Math.max(60, Math.min(360, startH - (ev.clientY - startY)));
    state.subHidden = false;
    syncSubModeUI();
resizeCanvases();
  });
  window.addEventListener('mouseup', () => { dragSp = false; });
})();
window.addEventListener('resize', resizeCanvases);

function setTf(tf, btn) {
  state.tf = tf;
  document.querySelectorAll('.tf-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  loadChart(true);
}

function toggleLayer(name, btn) {
  state.layers[name] = !state.layers[name];
  btn.classList.toggle('active', state.layers[name]);
  if ((name === 'fp' || name === 'heat') && state.layers[name]) {
    loadChart(false);
  }
  renderAll();
}

let s1RejTimer = null;
let s1RejActive = false;
function toggleS1Reject(btn) {
  s1RejActive = !s1RejActive;
  if (btn) btn.classList.toggle('active', s1RejActive);
  let hud = document.getElementById('s1RejHud');
  if (!hud) {
    hud = document.createElement('div');
    hud.id = 's1RejHud';
    hud.style.cssText = 'position:fixed;top:54px;right:330px;z-index:900;display:none;min-width:255px;padding:9px 12px;border-radius:10px;font:500 12px Tahoma,sans-serif;box-shadow:0 6px 20px rgba(0,0,0,.5);backdrop-filter:blur(6px);pointer-events:none;line-height:1.45;';
    document.body.appendChild(hud);
  }
  if (!s1RejActive) {
    if (s1RejTimer) { clearInterval(s1RejTimer); s1RejTimer = null; }
    hud.style.display = 'none';
    return;
  }
  const pollS1 = async () => {
    if (!s1RejActive) return;
    try {
      const r = await fetch('/api/s1_reject');
      const d = await r.json();
      if (d && d.active) {
        const isBuy = d.direction === 'BUY';
        hud.style.background = isBuy ? 'rgba(14,38,30,0.94)' : 'rgba(46,18,22,0.94)';
        hud.style.border = isBuy ? '1.5px solid #4ade80' : '1.5px solid #f87171';
        hud.innerHTML =
          `<div style="font-weight:700;color:${isBuy ? '#4ade80' : '#f87171'};margin-bottom:3px;">⚡ S1 ${d.direction} REJECT (${d.source})</div>` +
          `<div style="color:#f1f5f9;">เข้า ~<b>${d.entry}</b> | SL ${d.sl} | TP(1:2) ${d.tp2}</div>` +
          `<div style="color:#94a3b8;font-size:11px;margin-top:2px;">S1 MSS: ${d.s1_mss || '-'} | Tick Buy: ${d.buy_pct ?? 50}%</div>`;
        hud.style.display = 'block';
      } else {
        const inZ = d && d.in_zone_label;
        const mssCol = d && d.s1_mss === 'BULL' ? '#4ade80' : (d && d.s1_mss === 'BEAR' ? '#f87171' : '#94a3b8');
        const mssTxt = d && d.s1_mss === 'BULL' ? '▲ Bullish MSS' : (d && d.s1_mss === 'BEAR' ? '▼ Bearish MSS' : '— รอ S1 MSS');
        hud.style.background = 'rgba(17,24,39,0.90)';
        hud.style.border = inZ ? '1.5px solid #fbbf24' : '1px solid rgba(100,116,139,0.45)';
        hud.innerHTML =
          `<div style="font-weight:700;color:#38bdf8;margin-bottom:3px;">⚡ S1 MSS MONITOR <span style="color:#64748b;font-weight:400;">(${d?.zones_count ?? 0} โซน)</span></div>` +
          `<div style="color:${inZ ? '#fbbf24' : '#cbd5e1'};">โซน: ${inZ ? inZ : `นอกโซน (ใกล้สุดห่าง $${d?.nearest_dist ?? '-'})`}</div>` +
          `<div style="color:#cbd5e1;">S1 ล่าสุด: <b style="color:${mssCol};">${mssTxt}</b> | Buy: <b>${d?.buy_pct ?? 50}%</b></div>`;
        hud.style.display = 'block';
      }
    } catch (e) {}
  };
  pollS1();
  s1RejTimer = setInterval(pollS1, 2000);
}

function setTool(t, btn) {
  state.tool = t;
  state.pendingPt = null;
  document.querySelectorAll('.tool-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
}

function toggleMagnet() {
  state.magnetMode = !state.magnetMode;
  const b = document.getElementById('btnMagnet');
  if (b) b.classList.toggle('toggle-on', !!state.magnetMode);
}

function toggleHideDrawings() {
  state.hideDrawings = !state.hideDrawings;
  const b = document.getElementById('btnHideDraw');
  if (b) b.classList.toggle('toggle-on', !!state.hideDrawings);
  renderAll();
}

function toggleLockDrawings() {
  state.lockDrawings = !state.lockDrawings;
  const b = document.getElementById('btnLockDraw');
  if (b) b.classList.toggle('toggle-on', !!state.lockDrawings);
}

function setVpMode(mode) {
  state.vpMode = mode || 'structure';
  localStorage.setItem('mza_vp_mode', state.vpMode);
  if (!state.layers.vp) {
    state.layers.vp = true;
    const b = document.getElementById('btnVp');
    if (b) b.classList.add('active');
  }
  scheduleRender();
}

function activateFrvpTool() {
  const btn = document.getElementById('tool-vpfr');
  setTool('vpfr', btn);
}

function snapDrawingPrice(idx, p) {
  if (!state.magnetMode || !state.bundle || !state.bundle.candles) return p;
  const candles = getCandles();
  const ci = Math.max(0, Math.min(candles.length - 1, Math.round(idx)));
  const c = candles[ci];
  if (!c) return p;
  const pts = [c.high, c.low, c.open, c.close];
  let best = p, bestD = Infinity;
  for (const v of pts) {
    const d = Math.abs(v - p);
    if (d < bestD) { bestD = d; best = v; }
  }
  return best;
}

function toggleCleanMode() {
  state.cleanMode = !state.cleanMode;
  const b = document.getElementById('btnCleanMode');
  if (b) b.classList.toggle('active', !!state.cleanMode);
  if (state.cleanMode) {
    state._prevLayers = { ...state.layers };
    state.layers.vpLines = false;
    state.layers.vp = false;
    state.layers.struct = false;
    state.layers.paExh = false;
    state.layers.sqz200 = false;
    state.layers.heat = false;
    state.layers.spots = false;
    if (state.ictCfg) {
      state._prevIct = { ...state.ictCfg };
      state.ictCfg.killzones = false;
      state.ictCfg.key_levels = false;
      state.ictCfg.struct = false;
      state.ictCfg.obs = false;
      state.ictCfg.fvgs = false;
    }
  } else {
    if (state._prevLayers) Object.assign(state.layers, state._prevLayers);
    if (state._prevIct && state.ictCfg) Object.assign(state.ictCfg, state._prevIct);
  }
  ['heat','zones','signals','paExh','sqz200','struct','vpLines','vp','fp','spots'].forEach(k => {
    const el = document.getElementById('btn' + k.charAt(0).toUpperCase() + k.slice(1));
    if (el) el.classList.toggle('active', !!state.layers[k]);
  });
  renderAll();
}

async function openTgModal() {
  const m = document.getElementById('tgModal');
  if (!m) return;
  m.style.display = 'flex';
  const st = document.getElementById('tgStatus');
  if (st) st.textContent = 'กำลังโหลดการตั้งค่า...';
  try {
    const r = await fetch('/api/telegram_config');
    const c = await r.json();
    document.getElementById('tgToken').value = c.bot_token || '';
    document.getElementById('tgChatId').value = c.chat_id || '';
    document.getElementById('tgMinScore').value = c.min_score ?? 72;
    document.getElementById('tgSlBuf').value = c.atr_sl_mult ?? 0.5;
    document.getElementById('tgRr1').value = c.atr_tp1_mult ?? 1.5;
    document.getElementById('tgRr2').value = c.atr_tp2_mult ?? 2.5;
    document.getElementById('tgEnabled').checked = !!c.enabled;
    if (st) st.textContent = c.enabled ? 'สถานะ: เปิดส่งอัตโนมัติอยู่' : 'สถานะ: ปิดอยู่ (กรอก Token/Chat ID แล้วกดบันทึก)';
  } catch (e) {
    if (st) st.textContent = 'โหลดตั้งค่าไม่สำเร็จ: ' + e;
  }
}

function closeTgModal() {
  const m = document.getElementById('tgModal');
  if (m) m.style.display = 'none';
}

async function saveTgConfig() {
  const st = document.getElementById('tgStatus');
  const payload = {
    bot_token: document.getElementById('tgToken').value.trim(),
    chat_id: document.getElementById('tgChatId').value.trim(),
    min_score: parseFloat(document.getElementById('tgMinScore').value) || 72,
    use_atr: true,
    atr_sl_mult: parseFloat(document.getElementById('tgSlBuf').value) || 0.5,
    atr_tp1_mult: parseFloat(document.getElementById('tgRr1').value) || 1.5,
    atr_tp2_mult: parseFloat(document.getElementById('tgRr2').value) || 2.5,
    enabled: document.getElementById('tgEnabled').checked,
  };
  try {
    const r = await fetch('/api/telegram_config', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
    });
    const d = await r.json();
    if (st) st.textContent = d.ok ? '✅ บันทึกการตั้งค่า Telegram เรียบร้อย' : ('❌ ' + (d.error || 'บันทึกไม่สำเร็จ'));
  } catch (e) {
    if (st) st.textContent = '❌ ' + e;
  }
}

async function syncMssAlertBtn() {
  try {
    const r = await fetch('/api/mss_alert_config');
    const cfg = await r.json();
    const btn = document.getElementById('btnMssAlert');
    if (btn) btn.classList.toggle('active', !!cfg.enabled);
  } catch (e) {}
}

async function toggleMssAlert() {
  const btn = document.getElementById('btnMssAlert');
  const next = btn ? !btn.classList.contains('active') : true;
  try {
    const r = await fetch('/api/mss_alert_config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled: next }),
    });
    const d = await r.json();
    if (btn) btn.classList.toggle('active', !!(d.config && d.config.enabled));
    if (next) {
      await fetch('/api/mss_notify_test', { method: 'POST' });
    }
  } catch (e) {}
}
setTimeout(syncMssAlertBtn, 800);

async function sendTgNow() {
  await saveTgConfig();
  const st = document.getElementById('tgStatus');
  if (st) st.textContent = '⏳ กำลังส่งซิกแนล Buy/Sell Limit เข้า Telegram...';
  try {
    const r = await fetch('/api/telegram_send_now', { method: 'POST' });
    const d = await r.json();
    if (d.ok) {
      if (st) st.textContent = `✅ ส่งซิกแนลสำเร็จ (${d.sent_count} โซน พร้อม Entry/SL/TP1/TP2)`;
    } else {
      if (st) st.textContent = '❌ ' + (d.error || d.reason || 'ส่งไม่สำเร็จ');
    }
  } catch (e) {
    if (st) st.textContent = '❌ ' + e;
  }
}

async function syncMssAlertBtn() {
  try {
    const r = await fetch('/api/mss_alert_config');
    const cfg = await r.json();
    const btn = document.getElementById('btnMssAlert');
    if (btn) btn.classList.toggle('active', !!cfg.enabled);
  } catch (e) {}
}

async function toggleMssAlert() {
  const btn = document.getElementById('btnMssAlert');
  const next = btn ? !btn.classList.contains('active') : true;
  try {
    const r = await fetch('/api/mss_alert_config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled: next }),
    });
    const d = await r.json();
    if (btn) btn.classList.toggle('active', !!(d.config && d.config.enabled));
    if (next) {
      await fetch('/api/mss_notify_test', { method: 'POST' });
    }
  } catch (e) {}
}
setTimeout(syncMssAlertBtn, 800);

function undoDrawing() {
  if (state.lockDrawings) return;
  if (!state.drawings.length) return;
  state.drawings.pop();
  localStorage.setItem('mza_drawings', JSON.stringify(state.drawings));
  renderAll();
}

function clearDrawings() {
  if (state.lockDrawings) return;
  state.drawings = [];
  state.pendingPt = null;
  localStorage.setItem('mza_drawings', '[]');
  renderAll();
}

function toggleAutoY() {
  state.autoScaleY = !state.autoScaleY;
  document.getElementById('btnAutoY').classList.toggle('active', state.autoScaleY);
  if (state.autoScaleY) state.yPad = 0;
  scheduleRender();
}

function zoomStep(factor) {
  const c = getCandles();
  if (!c.length) return;
  const n = c.length;
  const newCount = Math.max(12, Math.min(n, Math.round(state.viewCount * factor)));
  const rightEdge = state.viewStart + state.viewCount;
  state.viewCount = newCount;
  state.viewStart = Math.max(0, Math.min(n - 5, rightEdge - newCount));
  scheduleRender();
}

function zoomFootprint() {
  const c = getCandles();
  if (!c.length) return;
  const n = c.length;
  state.viewCount = Math.min(18, n);
  state.viewStart = Math.max(0, n - state.viewCount);
  state.autoScaleY = true;
  document.getElementById('btnAutoY').classList.add('active');
  state.yPad = 0;
  scheduleRender();
}

function resetView() {
  const c = getCandles();
  if (!c.length) return;
  const n = c.length;
  state.viewCount = Math.min(220, n);
  state.viewStart = Math.max(0, n - state.viewCount);
  state.autoScaleY = true;
  document.getElementById('btnAutoY').classList.add('active');
  state.yPad = 0;
  scheduleRender();
}

async function loadChart(reset = false) {
  if (state.replay.active && !reset) return;
  if (state.isFetching && !reset) return;
  state.isFetching = true;
  const step = document.getElementById('stepSel').value;
  const fpBars = state.layers.fp ? document.getElementById('fpSel').value : '0';
  const heatBars = state.layers.heat ? '60' : '0';
  const bars = document.getElementById('barsSel').value;
  try {
    const r = await fetch(`/api/chart?tf=${state.tf}&step=${step}&fp=${fpBars}&heat=${heatBars}&bars=${bars}`);
    const data = await r.json();
    if (data.error) { document.getElementById('ohlcHud').innerText = 'Error: ' + data.error; return; }
    const firstLoad = !state.bundle || reset;
    state.bundle = data.chart;
    state.llmCsv = data.llm_csv || {};
    if (state.replay.active) {
      const sl = document.getElementById('replaySlider');
      sl.max = state.bundle.candles.length - 1;
      state.replay.idx = Math.min(state.replay.idx, state.bundle.candles.length - 1);
    }
    document.getElementById('lastClose').innerText = Number(state.bundle.last_close).toFixed(2);
    document.getElementById('srcNote').innerText = state.bundle.source_note;
    if (firstLoad) resetView();
    renderMarketControl();
    renderSidebar();
    scheduleRender();
  } catch (e) {
    document.getElementById('ohlcHud').innerText = 'Connection error: ' + e;
  } finally {
    state.isFetching = false;
  }
}

function heatColor(v) {
  // Softer, translucent thermal gradient (blue -> cyan -> soft yellow -> soft orange)
  if (v < 0.35) {
    const t = v / 0.35;
    return `rgba(${Math.round(20 + t*20)}, ${Math.round(60 + t*120)}, ${Math.round(140 + t*70)}, ${(0.08 + v*0.24).toFixed(2)})`;
  } else if (v < 0.68) {
    const t = (v - 0.35) / 0.33;
    return `rgba(${Math.round(40 + t*190)}, ${Math.round(180 + t*35)}, ${Math.round(210 - t*150)}, ${(0.16 + v*0.22).toFixed(2)})`;
  } else {
    const t = (v - 0.68) / 0.32;
    return `rgba(245, ${Math.round(205 - t*120)}, ${Math.round(60 - t*30)}, ${(0.24 + v*0.24).toFixed(2)})`;
  }
}

function getPriceBounds() {
  const candles = getCandles();
  const s = Math.max(0, Math.floor(state.viewStart));
  const e = Math.min(candles.length, Math.ceil(state.viewStart + state.viewCount));
  if (!state.autoScaleY && state.manualHi > state.manualLo) {
    return { s, e, lo: state.manualLo, hi: state.manualHi };
  }
  let lo = Infinity, hi = -Infinity;
  for (let i = s; i < e; i++) {
    if (candles[i].low < lo) lo = candles[i].low;
    if (candles[i].high > hi) hi = candles[i].high;
  }
  if (!isFinite(lo)) { lo = 3500; hi = 3700; }
  const pad = Math.max((hi - lo) * 0.12, 2.0) + state.yPad;
  const outLo = lo - pad * 0.6, outHi = hi + pad * 0.6;
  state.manualLo = outLo;
  state.manualHi = outHi;
  return { s, e, lo: outLo, hi: outHi };
}

function renderAtrStrip(candles, s, e, PW, colW) {
  const atrC = document.getElementById('atrCanvas');
  if (!atrC || !candles || candles.length < 20) return;
  const ctx = atrC.getContext('2d');
  const W = atrC.width, H = atrC.height;
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = '#10141f';
  ctx.fillRect(0, 0, W, H);

  const n = candles.length;
  const tr = new Float64Array(n);
  const atr = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const hi = candles[i].high, lo = candles[i].low;
    tr[i] = i === 0 ? (hi - lo) : Math.max(hi - lo, Math.abs(hi - candles[i - 1].close), Math.abs(lo - candles[i - 1].close));
    if (i < 14) {
      let sm = 0; for (let k = 0; k <= i; k++) sm += tr[k];
      atr[i] = sm / (i + 1);
    } else {
      atr[i] = (atr[i - 1] * 13 + tr[i]) / 14;
    }
  }
  const thresh = new Float64Array(n);
  let rsum = 0;
  for (let i = 0; i < n; i++) {
    rsum += atr[i];
    if (i >= 50) rsum -= atr[i - 50];
    const ma = rsum / Math.min(i + 1, 50);
    thresh[i] = ma * 1.25;
  }

  let vmax = 0.001;
  for (let i = s; i < e; i++) {
    if (atr[i] > vmax) vmax = atr[i];
    if (thresh[i] > vmax) vmax = thresh[i];
  }
  vmax *= 1.15;
  const yOfA = v => H - 4 - (v / vmax) * (H - 8);
  const xOfI = i => (i - state.viewStart + 0.5) * colW;

  // Red fill where ATR > 1.25x filter line
  ctx.save();
  for (let i = Math.max(s + 1, 1); i < e; i++) {
    if (atr[i] > thresh[i]) {
      const x1 = xOfI(i - 1), x2 = xOfI(i);
      ctx.fillStyle = 'rgba(244,63,94,0.22)';
      ctx.fillRect(x1, yOfA(atr[i]), Math.max(1, x2 - x1), Math.max(1, yOfA(thresh[i]) - yOfA(atr[i])));
    }
  }
  // Dashed red 1.25x filter threshold line
  ctx.strokeStyle = 'rgba(244,63,94,0.75)';
  ctx.lineWidth = 1;
  ctx.setLineDash([4, 3]);
  ctx.beginPath();
  for (let i = s; i < e; i++) {
    const x = xOfI(i), y = yOfA(thresh[i]);
    if (i === s) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  }
  ctx.stroke();
  ctx.setLineDash([]);

  // ATR(14) curve (cyan when SAFE, bright red when > 1.25x)
  ctx.lineWidth = 1.6;
  for (let i = Math.max(s + 1, 1); i < e; i++) {
    ctx.strokeStyle = atr[i] > thresh[i] ? '#f43f5e' : '#38bdf8';
    ctx.beginPath();
    ctx.moveTo(xOfI(i - 1), yOfA(atr[i - 1]));
    ctx.lineTo(xOfI(i), yOfA(atr[i]));
    ctx.stroke();
  }

  // Live status badge
  const lastI = Math.min(n - 1, Math.max(0, e - 1));
  const curA = atr[lastI], curT = thresh[lastI];
  const ratio = curT > 0 ? (curA / (curT / 1.25)) : 1.0;
  const isHigh = curA > curT;
  const lbl = `ATR(14) $${curA.toFixed(2)} (${ratio.toFixed(2)}×) ${isHigh ? '🔴 HIGH ATR — งดรับมีด' : '🟢 SAFE'}`;
  ctx.font = 'bold 11px Segoe UI, sans-serif';
  const tw = ctx.measureText(lbl).width + 12;
  ctx.fillStyle = 'rgba(15,19,29,0.86)';
  ctx.fillRect(6, 4, tw, 17);
  ctx.fillStyle = isHigh ? '#fb7185' : '#34d399';
  ctx.fillText(lbl, 12, 16);
  ctx.restore();
}

function renderAll() {
  const candles = getCandles();
  if (!candles.length) return;
  const W = mainC.width, H = mainC.height;
  const R_AXIS = 68;
  const T_AXIS = 22;
  const CH = H - T_AXIS;
  const PW = Math.max(200, W - R_AXIS);
  const { s, e, lo, hi } = getPriceBounds();
  const visCount = Math.max(8, state.viewCount);
  const colW = PW / visCount;
  renderAtrStrip(candles, s, e, PW, colW);

  const yOf = p => CH - ((p - lo) / (hi - lo)) * CH;
  const pOf = y => lo + ((CH - y) / CH) * (hi - lo);
  const xOf = idx => (idx - state.viewStart + 0.5) * colW;
  const idxOf = x => state.viewStart + (x / colW) - 0.5;

  ctx.clearRect(0, 0, W, H);
  dctx.clearRect(0, 0, deltaC.width, deltaC.height);

  // Right Price Axis Ticks (clean canvas, no gridlines)
  ctx.save();
  const steps = 8;
  for (let i = 1; i < steps; i++) {
    const p = lo + ((hi - lo) * i) / steps;
    const y = Math.round(yOf(p)) + 0.5;
    ctx.fillStyle = '#787b86';
    ctx.font = '11px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif';
    ctx.fillText(p.toFixed(2), PW + 6, y + 4);
  }
  const barStep = Math.max(1, Math.ceil(85 / Math.max(colW, 1)));
  ctx.restore();

  // Right Price Axis Divider & Bottom X-Axis Time Labels
  ctx.fillStyle = '#131722';
  ctx.fillRect(0, CH, W, T_AXIS);
  ctx.strokeStyle = '#2a2e39';
  ctx.beginPath(); ctx.moveTo(0, Math.round(CH) + 0.5); ctx.lineTo(W, Math.round(CH) + 0.5); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(Math.round(PW) + 0.5, 0); ctx.lineTo(Math.round(PW) + 0.5, H); ctx.stroke();

  ctx.font = '11px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif';
  ctx.textAlign = 'center';
  for (let i = Math.max(0, s); i < e; i++) {
    if (i % barStep !== 0) continue;
    const x = xOf(i);
    if (x < 25 || x > PW - 25) continue;
    ctx.fillStyle = '#787b86';
    const lbl = candles[i].label ? candles[i].label.slice(6) : '';
    ctx.fillText(lbl, x, CH + 15);
  }
  ctx.textAlign = 'left';

  // 1. Zone-Style Horizontal Heatmap Bands (slim horizontal price-level bands, NOT flowing along candles)
  const hm = state.bundle.heatmap_vp;
  if (state.layers.heat && hm && hm.heat_bands) {
    hm.heat_bands.forEach((b, idx) => {
      if (b.high < lo || b.low > hi) return;
      const y1 = yOf(b.high);
      const y2 = yOf(b.low);
      const bh = Math.max(3, Math.min(14, y2 - y1));
      const ym = 0.5 * (y1 + y2) - bh * 0.5;
      const x1 = Math.max(0, xOf(b.start_idx));
      const x2 = PW;
      if (idx < 2 || b.strength >= 0.72) {
        const a = (0.12 + b.strength * 0.16).toFixed(2);
        ctx.fillStyle = `rgba(56, 189, 248, ${a})`;
      } else {
        const a = (0.06 + b.strength * 0.10).toFixed(2);
        ctx.fillStyle = `rgba(96, 165, 250, ${a})`;
      }
      ctx.fillRect(x1, ym, x2 - x1, bh);
    });
  }

  // 2. Key Zones Layer (Darker/more solid fill when overlapping Liquidity Wall)
  if (state.layers.zones && state.bundle.zones_data && state.bundle.zones_data.zones) {
    const lwPrices = [];
    const lwcZ = state.lwCfg || {};
    const lwBt = (state.bundle.zones_data.liquidity_wall && state.bundle.zones_data.liquidity_wall.by_timeframe) || {};
    ['M5', 'M15', 'H1', 'H4'].forEach(tf => {
      if (lwcZ[tf] === false) return;
      const t = lwBt[tf];
      if (t && Array.isArray(t.walls)) {
        t.walls.slice(0, 3).forEach(w => { const p = Number(w.price); if (isFinite(p)) lwPrices.push(p); });
      }
    });
    state.bundle.zones_data.zones.forEach(z => {
      if (z.status === 'WEAKENED' || z.status === 'INVALIDATED') return;
      if (z.high < lo || z.low > hi) return;
      const y1 = yOf(z.high), y2 = yOf(z.low);
      const boxH = Math.max(3, y2 - y1);
      const isDem = z.type === 'DEMAND';
      const hasLw = lwPrices.some(wp => wp >= z.low - 1.0 && wp <= z.high + 1.0);
      ctx.save();
      ctx.fillStyle = isDem
        ? (hasLw ? 'rgba(16,185,129,0.28)' : 'rgba(16,185,129,0.09)')
        : (hasLw ? 'rgba(239,68,68,0.28)' : 'rgba(239,68,68,0.09)');
      ctx.strokeStyle = isDem
        ? (hasLw ? 'rgba(16,185,129,0.88)' : 'rgba(16,185,129,0.38)')
        : (hasLw ? 'rgba(239,68,68,0.88)' : 'rgba(239,68,68,0.38)');
      ctx.lineWidth = hasLw ? 1.8 : 1.0;
      ctx.fillRect(0, y1, PW, boxH);
      ctx.strokeRect(0, y1, PW, boxH);

      const aiTxt = z.llm_verdict ? ` | ${z.llm_verdict}` : '';
      const hbTxt = z.high_bounce ? ' ★BOUNCE' : '';
      const lwTag = hasLw ? ' +LW' : '';
      const sigObj = z.signal || {};
      const rc = state.resIndCfg || {};
      const midTxt = (rc.midHold && sigObj.wyckoff_flags && sigObj.wyckoff_flags.holds_mid_3) ? ' | HOLD 3/3' : '';
      const dngTxt = (rc.dangerBadge && Array.isArray(sigObj.negative_filters) && sigObj.negative_filters.length) ? ` | ⚠ ${sigObj.negative_filters[0]}` : '';
      const stlTxt = (rc.stallGuard && sigObj.wyckoff_flags && sigObj.wyckoff_flags.time_decay_stall) ? ' | STALL' : '';
      if (rc.midHold) {
        const yMid = yOf(0.5 * (z.low + z.high));
        ctx.save();
        ctx.strokeStyle = 'rgba(209,212,220,0.35)';
        ctx.setLineDash([2, 3]);
        ctx.beginPath(); ctx.moveTo(0, yMid); ctx.lineTo(PW, yMid); ctx.stroke();
        ctx.restore();
      }
      const sigTxt = (state.layers.signals && z.signal && z.signal.has_signal) ? ` [${z.signal.signal_tier}: ${z.signal.signal_name}]` : '';
      const label = `${z.id} [${z.timeframe}] ${z.low.toFixed(1)}-${z.high.toFixed(1)} (${z.grade}${hbTxt}${lwTag})${sigTxt}${midTxt}${dngTxt}${stlTxt}${aiTxt}`;
      ctx.font = '10px Segoe UI';
      const tw = ctx.measureText(label).width + 10;
      const ly = Math.max(4, y1 + 2);
      ctx.fillStyle = 'rgba(19,23,32,0.72)';
      ctx.fillRect(6, ly, tw, 15);
      ctx.fillStyle = isDem ? 'rgba(52,211,153,0.85)' : 'rgba(248,113,113,0.85)';
      ctx.fillText(label, 11, ly + 11);
      ctx.restore();
    });
  }

  // 2a-lw. Liquidity Wall Lines (Purple, Adjustable, Both Sides)
  const lwc = state.lwCfg || {};
  if (lwc.show !== false && state.bundle && state.bundle.zones_data && state.bundle.zones_data.liquidity_wall) {
    const bt = state.bundle.zones_data.liquidity_wall.by_timeframe || {};
    const col = lwc.col || '#a855f7';
    const lwW = lwc.width ?? 1.4;
    const lwD = lwc.style === 'solid' ? [] : (lwc.style === 'dot' ? [2, 2] : [6, 4]);
    ['M5', 'M15', 'H1', 'H4'].forEach(tf => {
      if (lwc[tf] === false) return;
      const t = bt[tf];
      if (!t || !Array.isArray(t.walls)) return;
      t.walls.slice(0, 3).forEach(w => {
        const pr = Number(w.price);
        if (!isFinite(pr) || pr < lo || pr > hi) return;
        const y = Math.round(yOf(pr)) + 0.5;
        ctx.save();
        ctx.strokeStyle = col;
        ctx.lineWidth = lwW;
        ctx.setLineDash(lwD);
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(PW, y); ctx.stroke();
        ctx.setLineDash([]);
        ctx.font = 'bold 10px Segoe UI';
        ctx.fillStyle = col;
        ctx.fillText(`LW [${tf}] ${pr.toFixed(1)}`, PW - 105, y - 4);
        ctx.restore();
      });
    });
  }

  // 2b. Master Wyckoff / Sweep Signal Markers on Chart (Filterable by Tier A+/A/B + Hover Details)
  state.sigHandles = [];
  if (state.layers.signals && state.bundle) {
    const sc = state.sigCfg || { tierAPlus: true, tierA: true, tierB: false, zoneOnly: false };
    const zoneSigs = (state.bundle.zones_data && Array.isArray(state.bundle.zones_data.signals)) ? state.bundle.zones_data.signals : [];
    const histSigs = (!sc.zoneOnly && Array.isArray(state.bundle.chart_signals)) ? state.bundle.chart_signals : [];
    const seenSigKey = new Set();
    const allSigs = [...zoneSigs, ...histSigs];
    allSigs.forEach(sg => {
      if (!sg.has_signal || !sg.signal_time) return;
      const tier = String(sg.signal_tier || '');
      const isAp = tier.startsWith('A+');
      const isA = tier.startsWith('A ') || tier === 'A';
      const isB = tier.startsWith('B');
      if (isAp && sc.tierAPlus === false) return;
      if (isA && sc.tierA === false) return;
      if (isB && !sc.tierB) return;
      const sk = `${sg.type}_${sg.signal_time}`;
      if (seenSigKey.has(sk)) return;
      seenSigKey.add(sk);
      let idx = -1;
      for (let i = s; i < e; i++) {
        if (candles[i].time >= sg.signal_time) { idx = i; break; }
      }
      if (idx < s || idx >= e) return;
      const c = candles[idx];
      const isBuy = sg.type === 'DEMAND';
      if (sc.asymHoldMid3 !== false) {
        const ref20 = candles[Math.max(0, idx - 20)].close;
        const withTrend = isBuy ? (c.close > ref20) : (c.close < ref20);
        if (!withTrend) {
          let hm3 = !!(sg.wyckoff_flags && sg.wyckoff_flags.holds_mid_3);
          if (!hm3 && idx + 3 < candles.length) {
            const midPx = 0.5 * (c.high + c.low);
            hm3 = [1, 2, 3].every(k => isBuy ? (candles[idx + k].close >= midPx) : (candles[idx + k].close <= midPx));
          }
          if (!hm3) return;
        }
      }
      const x = xOf(idx);
      const y = isBuy ? Math.min(CH - 18, yOf(c.low) + 18) : Math.max(18, yOf(c.high) - 16);
      const col = isBuy ? '#089981' : '#f23645';
      ctx.save();
      ctx.fillStyle = col;
      ctx.font = isAp ? 'bold 13px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Segoe UI, sans-serif' : 'bold 11px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Segoe UI, sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(isBuy ? '▲' : '▼', x, y);
      ctx.restore();
      state.sigHandles.push({ x, y: isBuy ? y - 5 : y + 5, sg, isBuy });
    });
  }

  // 2b-PA. Price Action Exhaustion Signals (Toggleable via PA button / + Indicators)
  if (state.layers.paExh && candles.length > 205) {
    const n = candles.length;
    const e50 = new Float64Array(n), e200 = new Float64Array(n), atrA = new Float64Array(n), rsiA = new Float64Array(n);
    const k50 = 2 / 51, k200 = 2 / 201;
    let avgG = 0, avgL = 0;
    e50[0] = candles[0].close; e200[0] = candles[0].close; rsiA[0] = 50;
    for (let i = 0; i < n; i++) {
      const hi = candles[i].high, lo = candles[i].low, cl = candles[i].close;
      const tr = i === 0 ? (hi - lo) : Math.max(hi - lo, Math.abs(hi - candles[i-1].close), Math.abs(lo - candles[i-1].close));
      atrA[i] = i < 14 ? tr : (atrA[i-1] * 13 + tr) / 14;
      if (i > 0) {
        e50[i] = cl * k50 + e50[i-1] * (1 - k50);
        e200[i] = cl * k200 + e200[i-1] * (1 - k200);
        const df = cl - candles[i-1].close;
        const g = df > 0 ? df : 0, ls = df < 0 ? -df : 0;
        avgG = (avgG * 13 + g) / 14; avgL = (avgL * 13 + ls) / 14;
        rsiA[i] = avgL <= 1e-12 ? 100 : (100 - 100 / (1 + avgG / avgL));
      }
    }
    let atrSum = 0;
    let lastPaBar = -99;
    ctx.save();
    ctx.textAlign = 'center';
    for (let i = 0; i < n; i++) {
      atrSum += atrA[i];
      if (i >= 50) atrSum -= atrA[i-50];
      if (i < Math.max(205, s) || i >= e) continue;
      if (i - lastPaBar < 8) continue;
      const atrMa = atrSum / 50;
      const a = Math.max(atrA[i], 0.5);
      if (atrMa > 0 && (atrA[i] / atrMa) > 1.25) continue;
      const c = candles[i], c1 = candles[i-1], c2 = candles[i-2], c3 = candles[i-3];
      if ((c.high - c.low) > 1.6 * a) continue;
      const upTr = c.close > e50[i];
      const dnTr = c.close < e50[i];
      const rng1 = Math.max(c1.high - c1.low, 1e-6), b1 = Math.abs(c1.close - c1.open);
      const lw1 = Math.min(c1.open, c1.close) - c1.low, uw1 = c1.high - Math.max(c1.open, c1.close);
      const isPbBuy = upTr && lw1 / rng1 >= 0.45 && b1 / rng1 <= 0.42 && c.close > c1.high;
      const isPbSell = dnTr && uw1 / rng1 >= 0.45 && b1 / rng1 <= 0.42 && c.close < c1.low;
      const isIbBuy = upTr && c1.high <= c2.high && c1.low >= c2.low && c.close > c2.high;
      const isIbSell = dnTr && c1.high <= c2.high && c1.low >= c2.low && c.close < c2.low;
      if (!isPbBuy && !isPbSell && !isIbBuy && !isIbSell) continue;

      const isBuy = isPbBuy || isIbBuy;
      const rngI = Math.max(c.high - c.low, 1e-6);
      const strongClose = isBuy ? ((c.close - c.low) / rngI >= 0.55) : ((c.high - c.close) / rngI >= 0.55);
      const minRsi = Math.min(rsiA[i-1], rsiA[i-2], rsiA[i-3]);
      const maxRsi = Math.max(rsiA[i-1], rsiA[i-2], rsiA[i-3]);
      // Balanced pullback guard: never fire SELL at oversold bottom (<=32) or BUY at overbought top (>=68)
      const rsiExh = isBuy ? (minRsi <= 52 && rsiA[i] < 68) : (maxRsi >= 48 && rsiA[i] > 32);
      if (!rsiExh || !strongClose) continue;

      lastPaBar = i;
      const x = xOf(i);
      const y = isBuy ? Math.min(CH - 14, yOf(c.low) + 16) : Math.max(16, yOf(c.high) - 10);
      ctx.fillStyle = isBuy ? '#2dd4bf' : '#fb7185';
      ctx.font = 'bold 11px Segoe UI, sans-serif';
      const tag = (isPbBuy || isPbSell) ? 'PB' : 'IB';
      ctx.fillText(isBuy ? `▲ ${tag}` : `▼ ${tag}`, x, y);
    }
    ctx.restore();
  }

  // 2b-SQZ200. Squeeze Break 200 Highlighter (EMA 20/50/200 compressed then breaking 200)
  if (state.layers.sqz200 && candles.length > 205) {
    const n = candles.length;
    const e20 = new Float64Array(n), e50 = new Float64Array(n), e200 = new Float64Array(n), atrA = new Float64Array(n);
    const k20 = 2 / 21, k50 = 2 / 51, k200 = 2 / 201;
    e20[0] = e50[0] = e200[0] = candles[0].close;
    for (let i = 0; i < n; i++) {
      const hi = candles[i].high, lo = candles[i].low, cl = candles[i].close;
      const tr = i === 0 ? (hi - lo) : Math.max(hi - lo, Math.abs(hi - candles[i-1].close), Math.abs(lo - candles[i-1].close));
      atrA[i] = i < 14 ? tr : (atrA[i-1] * 13 + tr) / 14;
      if (i > 0) {
        e20[i] = cl * k20 + e20[i-1] * (1 - k20);
        e50[i] = cl * k50 + e50[i-1] * (1 - k50);
        e200[i] = cl * k200 + e200[i-1] * (1 - k200);
      }
    }
    let atrSum = 0, lastSqz = -99;
    ctx.save();
    for (let i = 0; i < n; i++) {
      atrSum += atrA[i];
      if (i >= 50) atrSum -= atrA[i - 50];
      if (i < Math.max(205, s) || i >= e) continue;
      if (i - lastSqz < 10) continue;
      const atrMa = atrSum / 50;
      const a = Math.max(atrA[i], 0.5);
      if (atrMa > 0 && (atrA[i] / atrMa) > 1.25) continue;
      const tight = Math.abs(e20[i] - e50[i]) <= 0.8 * a && Math.abs(e50[i] - e200[i]) <= 1.2 * a;
      if (!tight) continue;
      const c = candles[i];
      const rng = Math.max(c.high - c.low, 1e-6);
      const sqzBull = e20[i] > e50[i] && e50[i] > e200[i] && c.close > e20[i] && (c.close - c.open) > 0.5 * rng;
      const sqzBear = e20[i] < e50[i] && e50[i] < e200[i] && c.close < e20[i] && (c.open - c.close) > 0.5 * rng;
      if (!sqzBull && !sqzBear) continue;

      lastSqz = i;
      const x = xOf(i);
      const col = sqzBull ? '#facc15' : '#fb7185';
      const bgCol = sqzBull ? 'rgba(250, 204, 21, 0.14)' : 'rgba(251, 113, 133, 0.14)';
      // Subtle vertical highlight column + ⚡ SQZ-200 pill
      ctx.fillStyle = bgCol;
      ctx.fillRect(x - colW * 0.55, 0, colW * 1.1, CH);
      ctx.strokeStyle = col;
      ctx.lineWidth = 1.2;
      ctx.setLineDash([3, 3]);
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, CH); ctx.stroke();
      ctx.setLineDash([]);

      const lbl = sqzBull ? '⚡ SQZ-200 ▲' : '⚡ SQZ-200 ▼';
      ctx.font = 'bold 10.5px Segoe UI, sans-serif';
      const tw = ctx.measureText(lbl).width + 10;
      const py = sqzBull ? Math.min(CH - 24, yOf(c.low) + 14) : Math.max(8, yOf(c.high) - 26);
      ctx.fillStyle = 'rgba(15, 19, 29, 0.92)';
      ctx.fillRect(x - tw / 2, py, tw, 17);
      ctx.strokeStyle = col;
      ctx.strokeRect(x - tw / 2, py, tw, 17);
      ctx.fillStyle = col;
      ctx.textAlign = 'center';
      ctx.fillText(lbl, x, py + 12);
    }
    ctx.restore();
  }

  // 2c. Optional Research Indicators (OFF by default — toggle inside + Indicators)
  const rc = state.resIndCfg || {};
  // (Red vertical stallGuard film removed per user request to keep chart clean)
  if (rc.squeezeBox && candles.length >= 25) {
    ctx.save();
    for (let i = Math.max(20, s); i < e - 5; i++) {
      let minL = Infinity, maxH = -Infinity, avgR = 0;
      for (let k = i - 20; k < i; k++) {
        if (candles[k].low < minL) minL = candles[k].low;
        if (candles[k].high > maxH) maxH = candles[k].high;
        avgR += (candles[k].high - candles[k].low);
      }
      avgR = Math.max(avgR / 20.0, 0.1);
      const barR = Math.max(candles[i].high - candles[i].low, 1e-6);
      const lowWick = Math.min(candles[i].open, candles[i].close) - candles[i].low;
      const hiWick = candles[i].high - Math.max(candles[i].open, candles[i].close);
      const swBull = candles[i].low < minL && candles[i].close >= minL && (candles[i].close > candles[i].open || lowWick >= 0.35 * barR);
      const swBear = candles[i].high > maxH && candles[i].close <= maxH && (candles[i].close < candles[i].open || hiWick >= 0.35 * barR);
      if (!swBull && !swBear) continue;
      let bHi = -Infinity, bLo = Infinity, validHold = true;
      for (let k = i + 1; k <= i + 4; k++) {
        if (candles[k].high > bHi) bHi = candles[k].high;
        if (candles[k].low < bLo) bLo = candles[k].low;
        if (swBull && candles[k].close < candles[i].low) { validHold = false; break; }
        if (swBear && candles[k].close > candles[i].high) { validHold = false; break; }
      }
      if (validHold && (bHi - bLo) <= 1.4 * avgR && bHi >= lo && bLo <= hi) {
        const x1 = xOf(i + 1) - colW * 0.4, x2 = xOf(i + 4) + colW * 0.4;
        const y1 = yOf(bHi), y2 = yOf(bLo);
        ctx.strokeStyle = swBull ? '#089981' : '#f23645';
        ctx.fillStyle = swBull ? 'rgba(8,153,129,0.10)' : 'rgba(242,54,69,0.10)';
        ctx.setLineDash([3, 2]);
        ctx.fillRect(x1, y1, x2 - x1, y2 - y1);
        ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
        i += 4; // Non-overlapping: skip past this 4-bar box
      }
    }
    ctx.restore();
  }

  // 3. Single Active Accumulation / AMD Block (Sweep vs Real Break — Old Blocks Auto-Deleted)
  if (state.layers.vp) {
    const hasManualVp = !state.hideDrawings && state.drawings.some(d => d.type === 'vpfr');
    if (!hasManualVp) {
      const activeBlk = findLatestAccumBlock(candles);
      if (activeBlk) {
        drawAccumVerdictBlock(ctx, activeBlk, xOf, yOf, colW, PW, CH, lo, hi, false);
        // Trigger Windows alert when SPRING/UTAD/BREAK_UP/BREAK_DOWN aligns with a recent MSS (if toggle is ON)
        try {
          const blkAlerts = ['SPRING', 'UTAD', 'BREAK_UP', 'BREAK_DOWN'];
          if (state.layers.blkAlert && !state.replay.active && blkAlerts.includes(activeBlk.state) && state.bundle && Array.isArray(state.bundle.structure) && candles.length > 0) {
            const wantDir = (activeBlk.state === 'SPRING' || activeBlk.state === 'BREAK_UP') ? 'BULLISH' : 'BEARISH';
            const csRaw = Number.isFinite(activeBlk.coreStart) ? activeBlk.coreStart : (Number.isFinite(activeBlk.startIdx) ? activeBlk.startIdx : candles.length - 25);
            const csIdx = Math.max(0, Math.min(csRaw, candles.length - 1));
            const minT = candles[csIdx] ? candles[csIdx].time : 0;
            const hasMss = state.bundle.structure.some(ev =>
              String(ev.category || '').toUpperCase() === 'MSS' &&
              ev.direction === wantDir &&
              ev.time2 >= minT
            );
            const aKey = `${state.tf}_${activeBlk.state}_${csIdx}`;
            if (hasMss && window._lastUtadAlertKey !== aKey) {
              window._lastUtadAlertKey = aKey;
              fetch('/api/utad_spring_alert', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                  tf: state.tf,
                  kind: activeBlk.state,
                  direction: wantDir === 'BULLISH' ? 'BUY' : 'SELL',
                  poc: Number(activeBlk.poc || 0).toFixed(2),
                  price: Number(candles[candles.length - 1].close || 0).toFixed(2),
                }),
              }).catch(() => {});
            }
          }
        } catch (_e) {}
      }
    }
  }

  // 3b. Active H4 SIG & D1 SIG Zones (CONFIRMED closed SIG + POC + Retest 60-61.8% + SL/TP1)
  if (!window.openSigAlertWindow) {
    window.openSigAlertWindow = function() {
      fetch('/api/open_sig_window', { method: 'POST' }).catch(() => {});
    };
  }
  if (state.bundle && state.bundle.h4_sig && state.bundle.h4_sig.status === 'CONFIRMED') {
    const _st = state.bundle.h4_sig.sig_time;
    if (_st && window._lastExpandedH4SigTime && window._lastExpandedH4SigTime !== _st) {
      state.layers.h4sig = true;
      const b = document.getElementById('btnH4Sig');
      if (b) b.classList.add('active');
    }
    window._lastExpandedH4SigTime = _st;
  }
  const _drawSigZone = (hs, tfLabel, accentBuy, accentSell, yOff) => {
    if (!hs || hs.status !== 'CONFIRMED') return;
    const isBuy = hs.direction === 'BUY';
    let startIdx = candles.findIndex(c => c.time >= hs.sig_time);
    if (startIdx < 0) startIdx = s;
    const x1 = Math.max(0, xOf(startIdx));
    const x2 = PW;
    if (x2 <= x1 + 4) return;
    ctx.save();
    // Main zone box [post_wick, retest_50]
    if (hs.z_hi >= lo && hs.z_lo <= hi) {
      const yTop = yOf(Math.min(hi, hs.z_hi));
      const yBot = yOf(Math.max(lo, hs.z_lo));
      const boxH = Math.max(4, yBot - yTop);
      ctx.fillStyle = isBuy ? accentBuy.fill : accentSell.fill;
      ctx.strokeStyle = isBuy ? accentBuy.stroke : accentSell.stroke;
      ctx.lineWidth = 1.25;
      ctx.setLineDash([6, 4]);
      ctx.fillRect(x1, yTop, x2 - x1, boxH);
      ctx.strokeRect(x1, yTop, x2 - x1, boxH);

      // 0 / 5 Grid Lines strictly inside H4 SIG zone [z_lo .. z_hi] + Class A Left-Side Wick Target Highlight
      {
        const gStart = Math.ceil(hs.z_lo / 5.0) * 5.0;
        const gEnd = Math.floor(hs.z_hi / 5.0) * 5.0;
        const c05 = state.sig05Col || '#facc15';
        const main05 = Number.isFinite(hs.target_05_main) ? hs.target_05_main : null;
        const bak05 = Number.isFinite(hs.target_05_backup) ? hs.target_05_backup : null;
        for (let gp = gStart; gp <= gEnd + 1e-6; gp += 5.0) {
          if (gp < lo || gp > hi) continue;
          const yg = yOf(gp);
          const isMain = main05 !== null && Math.abs(gp - main05) <= 0.5;
          const isBak = bak05 !== null && Math.abs(gp - bak05) <= 0.5;
          ctx.strokeStyle = isMain ? _hexToRgba(c05, 0.98) : (isBak ? 'rgba(56,189,248,0.78)' : _hexToRgba(c05, 0.36));
          ctx.lineWidth = isMain ? 2.0 : (isBak ? 1.35 : 0.9);
          ctx.setLineDash(isMain ? [] : [4, 4]);
          ctx.beginPath(); ctx.moveTo(x1, yg); ctx.lineTo(x2, yg); ctx.stroke();
          ctx.setLineDash([]);
          ctx.font = isMain ? '700 10.5px Tahoma, sans-serif' : '600 9.5px Tahoma, sans-serif';
          ctx.fillStyle = isMain ? c05 : (isBak ? '#7dd3fc' : _hexToRgba(c05, 0.72));
          const gLbl = isMain
            ? `⭐ 0/5 หลัก ${gp.toFixed(0)} (ซ้าย ${hs.target_05_score || 0})`
            : (isBak ? `🔹 0/5 สำรอง ${gp.toFixed(0)}` : `0/5 · ${gp.toFixed(0)}`);
          ctx.fillText(gLbl, PW - (isMain ? 156 : (isBak ? 116 : 64)), yg - 3);
        }
      }

      // Highlighted 60% - 61.8% High-Low Expected Retest Band
      if (Number.isFinite(hs.retest_60) && Number.isFinite(hs.retest_618)) {
        const rHi = Math.max(hs.retest_60, hs.retest_618);
        const rLo = Math.min(hs.retest_60, hs.retest_618);
        if (rHi >= lo && rLo <= hi) {
          const yr1 = yOf(Math.min(hi, rHi));
          const yr2 = yOf(Math.max(lo, rLo));
          ctx.fillStyle = isBuy ? _hexToRgba(state.sigBuyCol || '#22d3ee', 0.22) : _hexToRgba(state.sigSellCol || '#fb923c', 0.22);
          ctx.fillRect(x1, yr1, x2 - x1, Math.max(3, yr2 - yr1));
          ctx.setLineDash([]);
          ctx.font = '600 10px Tahoma, sans-serif';
          ctx.fillStyle = isBuy ? (state.sigBuyCol || '#67e8f9') : (state.sigSellCol || '#fdba74');
          ctx.fillText(`🎯 รีเทส 60–61.8% (${hs.retest_60}–${hs.retest_618})`, x1 + 6, yr1 - 3);
        }
      }

      // 80% Deep Sweep Line (especially important for TIP POC = ปลายแท่งรอกวาด)
      if (Number.isFinite(hs.retest_80) && hs.poc_zone === 'TIP' && hs.retest_80 >= lo && hs.retest_80 <= hi) {
        const y80 = yOf(hs.retest_80);
        ctx.strokeStyle = 'rgba(251,191,36,0.75)';
        ctx.lineWidth = 1;
        ctx.setLineDash([3, 3]);
        ctx.beginPath(); ctx.moveTo(x1, y80); ctx.lineTo(x2, y80); ctx.stroke();
        ctx.setLineDash([]);
        ctx.font = '600 10px Tahoma, sans-serif';
        ctx.fillStyle = '#fde047';
        ctx.fillText(`⚡ รอกวาด 80% (${hs.retest_80})`, x1 + 6, y80 - 3);
      }

      // Internal POC line inside SIG candle
      if (Number.isFinite(hs.poc_price) && hs.poc_price >= lo && hs.poc_price <= hi) {
        const yPoc = yOf(hs.poc_price);
        ctx.strokeStyle = hs.poc_zone === 'BASE' ? '#34d399' : (hs.poc_zone === 'TIP' ? '#facc15' : '#f87171');
        ctx.lineWidth = 1.6;
        ctx.setLineDash([8, 3]);
        ctx.beginPath(); ctx.moveTo(x1, yPoc); ctx.lineTo(x2, yPoc); ctx.stroke();
        ctx.setLineDash([]);
        const pTag = hs.poc_zone === 'BASE' ? 'POC ใต้แท่ง (ฐานแน่น)' : (hs.poc_zone === 'TIP' ? 'POC ปลายแท่ง (รอกวาด)' : 'POC กลางแท่ง ⚠');
        ctx.font = '700 10.5px Tahoma, sans-serif';
        ctx.fillStyle = hs.poc_zone === 'BASE' ? '#6ee7b7' : (hs.poc_zone === 'TIP' ? '#fde047' : '#fca5a5');
        ctx.fillText(`★ ${pTag} @ ${hs.poc_price}`, x1 + 6, yPoc - 4);
      }

      // Post-wick invalidation line
      if (hs.post_wick >= lo && hs.post_wick <= hi) {
        const yInv = yOf(hs.post_wick);
        ctx.strokeStyle = 'rgba(251, 191, 36, 0.65)';
        ctx.lineWidth = 1;
        ctx.setLineDash([3, 3]);
        ctx.beginPath(); ctx.moveTo(x1, yInv); ctx.lineTo(x2, yInv); ctx.stroke();
      }

      // Top status badge
      ctx.setLineDash([]);
      const grTag = hs.grade ? `[${hs.grade}] ` : '';
      const locTag = hs.at_key_zone ? ' · ★ที่โซน' : (hs.at_05 ? ' · 0/5' : '');
      const htfTag = (hs.htf_note && hs.htf_note !== '-') ? ` · ${hs.htf_note}` : '';
      const d1Tag = hs.d1_note ? ` · ${hs.d1_note}` : '';
      const tag = `${grTag}${tfLabel} ${hs.direction} ${hs.sig_type}${locTag}${htfTag}${d1Tag}`;
      ctx.font = '600 11px Tahoma, sans-serif';
      const tw = ctx.measureText(tag).width + 14;
      const bx = Math.max(x1 + 4, PW - tw - 8);
      const by = Math.max(6, yTop - 20 + yOff);
      ctx.fillStyle = isBuy ? accentBuy.bg : accentSell.bg;
      ctx.strokeStyle = isBuy ? accentBuy.stroke : accentSell.stroke;
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.roundRect(bx, by, tw, 18, 4); ctx.fill(); ctx.stroke();
      ctx.fillStyle = isBuy ? accentBuy.txt : accentSell.txt;
      ctx.fillText(tag, bx + 7, by + 13);
    }

    // SL & TP1 (1:1.5 Partial 50% + BE) reference lines
    if (Number.isFinite(hs.sl_price) && hs.sl_price >= lo && hs.sl_price <= hi) {
      const ySl = yOf(hs.sl_price);
      ctx.strokeStyle = 'rgba(248,113,113,0.72)';
      ctx.lineWidth = 1.1;
      ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(x1, ySl); ctx.lineTo(x2, ySl); ctx.stroke();
      ctx.setLineDash([]);
      ctx.font = '600 10px Tahoma, sans-serif';
      ctx.fillStyle = '#fca5a5';
      ctx.fillText(`SL ${hs.sl_price}`, PW - 72, ySl - 3);
    }
    if (Number.isFinite(hs.tp1_price) && hs.tp1_price >= lo && hs.tp1_price <= hi) {
      const yTp = yOf(hs.tp1_price);
      ctx.strokeStyle = 'rgba(52,211,153,0.72)';
      ctx.lineWidth = 1.1;
      ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(x1, yTp); ctx.lineTo(x2, yTp); ctx.stroke();
      ctx.setLineDash([]);
      ctx.font = '600 10px Tahoma, sans-serif';
      ctx.fillStyle = '#6ee7b7';
      ctx.fillText(`TP1 (50%+BE) ${hs.tp1_price}`, PW - 138, yTp - 3);
    }
    ctx.restore();
  };
  if (state.layers.h4sig && state.bundle) {
    let h4Active = state.bundle.h4_sig;
    if (state.replay && state.replay.active && Array.isArray(state.bundle.h4_sig_list) && candles.length) {
      const curT = candles[candles.length - 1].time;
      h4Active = null;
      for (let k = state.bundle.h4_sig_list.length - 1; k >= 0; k--) {
        const item = state.bundle.h4_sig_list[k];
        if (item.active_from <= curT && curT < item.end_time) {
          h4Active = item;
          break;
        }
      }
    }
    if (h4Active) {
      const cb = state.sigBuyCol || '#22d3ee';
      const cs = state.sigSellCol || '#fb923c';
      _drawSigZone(
        h4Active, '🧭 H4',
        { fill: _hexToRgba(cb, 0.10), stroke: _hexToRgba(cb, 0.72), bg: 'rgba(14,24,34,0.92)', txt: cb },
        { fill: _hexToRgba(cs, 0.10), stroke: _hexToRgba(cs, 0.72), bg: 'rgba(34,20,14,0.92)', txt: cs },
        0
      );
    }
  }
  if (state.layers.d1sig && state.bundle && state.bundle.d1_sig) {
    _drawSigZone(
      state.bundle.d1_sig, '🏛️ D1',
      { fill: 'rgba(167,139,250,0.08)', stroke: 'rgba(167,139,250,0.60)', bg: 'rgba(34,24,54,0.90)', txt: '#ddd6fe' },
      { fill: 'rgba(244,114,182,0.08)', stroke: 'rgba(244,114,182,0.60)', bg: 'rgba(54,22,38,0.90)', txt: '#fbcfe8' },
      -20
    );
  }

  // 3c. Mae Pla Reference Frames: Daily Frame (07:00 ±$5) + ATH + Multi-Touch Wick Frames + H1 Check Point
  if (state.layers.mpFrames && state.bundle && state.bundle.maepla_frames) {
    const mf = state.bundle.maepla_frames;
    ctx.save();
    // 1) Daily Frame (07:00 Thai ±$5)
    if (mf.daily_frame) {
      const df = mf.daily_frame;
      let dfStartX = 0;
      const dIdx = candles.findIndex(c => c.time >= df.day_time);
      if (dIdx >= 0) dfStartX = Math.max(0, xOf(dIdx));
      const dfLines = [
        { p: df.upper, lbl: `กรอบวันบน ${df.upper.toFixed(0)}`, dash: [], col: 'rgba(250,204,21,0.72)' },
        { p: df.mid,   lbl: `กลางวัน 0/5 ${df.mid.toFixed(0)}`, dash: [5, 4], col: 'rgba(250,204,21,0.45)' },
        { p: df.lower, lbl: `กรอบวันล่าง ${df.lower.toFixed(0)}`, dash: [], col: 'rgba(250,204,21,0.72)' },
      ];
      dfLines.forEach(item => {
        if (item.p < lo || item.p > hi) return;
        const yy = yOf(item.p);
        ctx.strokeStyle = item.col;
        ctx.lineWidth = item.dash.length ? 1 : 1.3;
        ctx.setLineDash(item.dash);
        ctx.beginPath(); ctx.moveTo(dfStartX, yy); ctx.lineTo(PW, yy); ctx.stroke();
        ctx.setLineDash([]);
        ctx.font = '600 10px Tahoma, sans-serif';
        ctx.fillStyle = '#fde047';
        ctx.fillText(item.lbl, Math.max(dfStartX + 4, PW - 118), yy - 3);
      });
    }
    // 2) ATH Line (white dashed)
    if (Number.isFinite(mf.ath) && mf.ath >= lo && mf.ath <= hi) {
      const yAth = yOf(mf.ath);
      ctx.strokeStyle = 'rgba(248,250,252,0.78)';
      ctx.lineWidth = 1.25;
      ctx.setLineDash([5, 4]);
      ctx.beginPath(); ctx.moveTo(0, yAth); ctx.lineTo(PW, yAth); ctx.stroke();
      ctx.setLineDash([]);
      ctx.font = '700 11px Tahoma, sans-serif';
      ctx.fillStyle = '#f8fafc';
      ctx.fillText(`ATH ${mf.ath.toFixed(2)}`, PW - 92, yAth - 4);
    }
    // 3) Multi-Touch Wick-Tip Frames + orange highlight circles
    if (Array.isArray(mf.wick_frames)) {
      mf.wick_frames.forEach(wf => {
        if (!wf || wf.price < lo || wf.price > hi) return;
        const yw = yOf(wf.price);
        ctx.strokeStyle = 'rgba(203,213,225,0.55)';
        ctx.lineWidth = 1.1;
        ctx.setLineDash([]);
        ctx.beginPath(); ctx.moveTo(0, yw); ctx.lineTo(PW, yw); ctx.stroke();
        // Draw orange circles where visible candles touched this wick level
        if (Array.isArray(wf.touch_times)) {
          wf.touch_times.forEach(tt => {
            const ci = candles.findIndex(c => Math.abs(c.time - tt) <= 14400);
            if (ci >= s && ci <= e) {
              const cx = xOf(ci);
              ctx.beginPath();
              ctx.arc(cx, yw, 12, 0, Math.PI * 2);
              ctx.fillStyle = 'rgba(245,158,11,0.20)';
              ctx.strokeStyle = 'rgba(251,191,36,0.78)';
              ctx.lineWidth = 1.2;
              ctx.fill();
              ctx.stroke();
            }
          });
        }
        ctx.font = '600 10px Tahoma, sans-serif';
        ctx.fillStyle = '#e2e8f0';
        ctx.fillText(`กรอบปลายไส้ (${wf.touches} จุด) ${wf.price.toFixed(1)}`, PW - 165, yw - 4);
      });
    }
    // 4) H1 Check Point
    if (mf.h1_check && mf.h1_check.price >= lo && mf.h1_check.price <= hi) {
      const yh1 = yOf(mf.h1_check.price);
      const isBuyH1 = mf.h1_check.direction === 'BUY';
      ctx.strokeStyle = isBuyH1 ? 'rgba(52,211,153,0.72)' : 'rgba(248,113,113,0.72)';
      ctx.lineWidth = 1.15;
      ctx.setLineDash([]);
      ctx.beginPath(); ctx.moveTo(0, yh1); ctx.lineTo(PW, yh1); ctx.stroke();
      ctx.font = '600 10px Tahoma, sans-serif';
      ctx.fillStyle = isBuyH1 ? '#6ee7b7' : '#fca5a5';
      ctx.fillText(`${mf.h1_check.label || 'จุดเช็ค H1'} ${mf.h1_check.price.toFixed(1)}`, PW - 135, yh1 - 3);
    }
    // 5) H1 Minor Support / Resistance (แนวรับ-ต้านย่อย H1: ปลายไส้ H1 สัมผัส 7-14 จุด)
    if (Array.isArray(mf.h1_minor_sr)) {
      mf.h1_minor_sr.forEach(sr => {
        if (!sr || sr.price < lo || sr.price > hi) return;
        const ys = yOf(sr.price);
        const isRes = sr.kind === 'RES';
        ctx.strokeStyle = isRes ? 'rgba(244,114,182,0.58)' : 'rgba(56,189,248,0.58)';
        ctx.lineWidth = 1.0;
        ctx.setLineDash([2, 4]);
        ctx.beginPath(); ctx.moveTo(0, ys); ctx.lineTo(PW, ys); ctx.stroke();
        ctx.setLineDash([]);
        ctx.font = '600 9.5px Tahoma, sans-serif';
        ctx.fillStyle = isRes ? '#f9a8d4' : '#7dd3fc';
        const srLbl = `${isRes ? 'ต้านย่อย H1' : 'รับย่อย H1'} (${sr.touches} จุด) ${sr.price.toFixed(1)}`;
        ctx.fillText(srLbl, 8, ys - 3);
      });
    }
    ctx.restore();
  }

  // 3d. Compact 8-State Chart Cycle Pill (D1 + H4) at top-left when H4 SIG layer is active
  if (state.layers.h4sig && state.bundle && state.bundle.chart_cycle && state.bundle.chart_cycle.summary_th) {
    const cc = state.bundle.chart_cycle;
    const pillTxt = `🔄 วงจรกราฟ: ${cc.summary_th}`;
    ctx.save();
    ctx.font = '600 11px Tahoma, sans-serif';
    const ptw = Math.min(PW - 24, ctx.measureText(pillTxt).width + 18);
    ctx.fillStyle = 'rgba(11,16,23,0.88)';
    ctx.strokeStyle = 'rgba(56,189,248,0.55)';
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.roundRect(10, 32, ptw, 21, 5); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#bae6fd';
    ctx.fillText(pillTxt, 19, 46);
    ctx.restore();
  }

  // 4. Market Structure Layer (TradingView SMC style: 1 line + 1 centered label per swing level)
  if (state.layers.struct && state.bundle.structure) {
    const structPrio = { MSS: 4, CHOCH: 3, BOS: 2, SWEEP: 1 };
    const placedLines = [];
    const placedLabels = [];
    const lineEvents = [];
    const swingEvents = [];

    state.bundle.structure.forEach(ev => {
      if (ev.price < lo || ev.price > hi) return;
      if (ev.category === 'SWING') swingEvents.push(ev);
      else lineEvents.push(ev);
    });

    // Prioritize MSS > CHoCH > BOS > SWEEP so a single swing level never shows conflicting Bull/Bear labels
    lineEvents.sort((a, b) => (structPrio[String(b.category || '').toUpperCase()] || 0) - (structPrio[String(a.category || '').toUpperCase()] || 0));

    ctx.save();
    lineEvents.forEach(ev => {
      const y = yOf(ev.price);
      const bull = ev.direction === 'BULLISH' || ev.direction === 'LOW';
      const col = bull ? '#089981' : '#f23645';
      let idx2 = candles.findIndex(c => c.time >= ev.time2);
      if (idx2 < 0) idx2 = candles.length - 1;
      let idx1 = candles.findIndex(c => c.time >= ev.time1);
      if (idx1 < 0) idx1 = Math.max(0, idx2 - 12);
      if (idx2 < s || idx1 > e) return;

      const x1 = Math.max(0, xOf(idx1));
      const x2 = Math.min(PW, xOf(idx2));
      const xm = 0.5 * (x1 + x2);

      // Skip if a higher-priority line already claimed this same swing level & overlapping X span
      const dupLine = placedLines.some(p => Math.abs(p.y - y) < 10 && x1 <= p.x2 + 12 && x2 >= p.x1 - 12);
      if (dupLine) return;
      placedLines.push({ y, x1, x2 });

      // Draw TradingView-style horizontal break line
      ctx.strokeStyle = col;
      ctx.lineWidth = 1.1;
      ctx.setLineDash(ev.category === 'MSS' ? [] : [4, 3]);
      ctx.beginPath(); ctx.moveTo(x1, y); ctx.lineTo(x2, y); ctx.stroke();
      ctx.setLineDash([]);

      // Anti-overlap check for centered label
      const ly = bull ? y - 6 : y + 11;
      const collides = placedLabels.some(p => Math.abs(p.x - xm) < 56 && Math.abs(p.y - ly) < 18);
      if (collides) return;
      placedLabels.push({ x: xm, y: ly });

      const shortLbl = String(ev.label || '').replace(/\([^)]*\)/g, '').trim() || ev.category;
      ctx.font = 'bold 10px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Segoe UI, sans-serif';
      const tw = ctx.measureText(shortLbl).width + 8;
      ctx.fillStyle = 'rgba(19, 23, 34, 0.88)';
      ctx.fillRect(xm - tw * 0.5, ly - 9, tw, 12);
      ctx.fillStyle = col;
      ctx.textAlign = 'center';
      ctx.fillText(shortLbl, xm, ly);
    });

    swingEvents.forEach(ev => {
      const y = yOf(ev.price);
      const bull = ev.direction === 'BULLISH' || ev.direction === 'LOW';
      const col = bull ? '#089981' : '#f23645';
      const idx2 = candles.findIndex(c => c.time >= ev.time2);
      if (idx2 < s || idx2 > e) return;
      const x2 = xOf(idx2);
      const ly = bull ? y + 12 : y - 5;
      const collides = placedLabels.some(p => Math.abs(p.x - x2) < 24 && Math.abs(p.y - ly) < 12);
      if (collides) return;
      placedLabels.push({ x: x2, y: ly });
      ctx.fillStyle = col;
      ctx.font = 'bold 9px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Segoe UI, sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(ev.label, x2, ly);
    });
    ctx.restore();
  }

  // 5. TradingView Candlesticks (#089981 Bullish / #f23645 Bearish)
  const bodyW = Math.max(2, Math.min(colW * 0.68, 22));
  const showFpText = state.layers.fp && colW >= 26;
  for (let i = s; i < e; i++) {
    const c = candles[i];
    const x = xOf(i);
    const xSnap = Math.floor(x) + 0.5;
    const bull = c.close >= c.open;
    const clr = bull ? '#089981' : '#f23645';
    ctx.strokeStyle = clr;
    ctx.fillStyle = clr;
    ctx.lineWidth = 1;

    const yH = yOf(c.high), yL = yOf(c.low), yO = yOf(c.open), yC = yOf(c.close);
    ctx.beginPath(); ctx.moveTo(xSnap, yH); ctx.lineTo(xSnap, yL); ctx.stroke();
    const top = Math.min(yO, yC), bh = Math.max(1, Math.abs(yC - yO));
    if (showFpText && c.fp) {
      ctx.fillStyle = bull ? 'rgba(8,153,129,0.22)' : 'rgba(242,54,69,0.22)';
      ctx.fillRect(x - bodyW * 0.45, top, bodyW * 0.9, bh);
      ctx.strokeRect(x - bodyW * 0.45, top, bodyW * 0.9, bh);

      // Draw Bid | Ask | Delta footprint ladder
      const showDeltaCol = colW >= 54;
      ctx.font = colW >= 46 ? '10px Consolas, monospace' : '9px Consolas, monospace';
      (c.fp.levels || []).forEach(lv => {
        if (lv.vol === 0 || lv.price < lo || lv.price > hi) return;
        const yl = yOf(lv.price) + 3;
        if (lv.is_poc) {
          ctx.strokeStyle = '#facc15';
          ctx.lineWidth = 1.4;
          ctx.strokeRect(x - colW * 0.46, yl - 9, colW * 0.92, 11);
        }
        ctx.fillStyle = lv.sell_imb ? '#ff4d6d' : '#fca5a5';
        ctx.fillText(String(lv.bid), x - colW * 0.43, yl);
        ctx.fillStyle = lv.buy_imb ? '#00ff88' : '#86efac';
        ctx.fillText(String(lv.ask), x - (showDeltaCol ? colW * 0.12 : -2), yl);
        if (showDeltaCol) {
          if (Math.abs(lv.delta) >= 5) {
            ctx.fillStyle = lv.delta > 0 ? 'rgba(16,185,129,0.38)' : 'rgba(239,68,68,0.38)';
            ctx.fillRect(x + colW * 0.14, yl - 8, colW * 0.30, 10);
          }
          ctx.fillStyle = lv.delta >= 0 ? '#4ade80' : '#f87171';
          ctx.fillText((lv.delta >= 0 ? '+' : '') + lv.delta, x + colW * 0.16, yl);
        }
      });

      // Stacked Imbalance horizontal rays extending right
      (c.fp.stacked_imbs || []).forEach(si => {
        if (si.price < lo || si.price > hi) return;
        const yr = yOf(si.price);
        ctx.save();
        ctx.strokeStyle = si.side === 'BUY' ? '#22d3ee' : '#fb923c';
        ctx.lineWidth = 2.0;
        ctx.beginPath(); ctx.moveTo(x, yr); ctx.lineTo(PW, yr); ctx.stroke();
        ctx.fillStyle = ctx.strokeStyle;
        ctx.font = 'bold 9px Consolas';
        ctx.fillText(`${si.side}x${si.count}`, PW - 44, yr - 3);
        ctx.restore();
      });

      // Absorption / Delta Divergence badges
      (c.fp.signals || []).forEach(sig => {
        ctx.fillStyle = sig === 'ABS_BUY' ? '#22d3ee' : '#f43f5e';
        ctx.font = 'bold 9px Segoe UI';
        ctx.fillText(sig, x - 16, sig === 'ABS_BUY' ? yL + 12 : yH - 4);
      });
    } else {
      ctx.fillRect(x - bodyW / 2, top, bodyW, bh);
    }

    // Automatic '+' / '-' institutional hotspot markers (visible at any zoom)
    if (state.layers.spots && c.fp && c.fp.hotspots) {
      c.fp.hotspots.forEach(hs => {
        if (hs.price < lo || hs.price > hi) return;
        const yh = yOf(hs.price);
        const isPlus = hs.sign === '+';
        ctx.save();
        ctx.beginPath();
        ctx.arc(x, yh, hs.poc ? 7 : 5, 0, Math.PI * 2);
        ctx.fillStyle = isPlus ? 'rgba(16,185,129,0.90)' : 'rgba(239,68,68,0.90)';
        ctx.fill();
        ctx.strokeStyle = hs.poc ? '#facc15' : '#ffffff';
        ctx.lineWidth = hs.poc ? 1.6 : 0.8;
        ctx.stroke();
        ctx.fillStyle = '#ffffff';
        ctx.font = 'bold 10px Consolas';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(hs.sign, x, yh + 0.5);
        ctx.restore();
      });
    }
  }

  // 5b. Built-in & Custom Indicators Overlay
  const closesArr = candles.map(c => c.close);
  const dashArr = st => st === 'dash' ? [6, 4] : (st === 'dot' ? [2, 2] : []);
  const drawSeries = (arr, color, dash = [], lw = 1.4) => {
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = lw;
    ctx.setLineDash(dash);
    ctx.beginPath();
    let started = false;
    for (let i = s; i < e; i++) {
      if (arr[i] === null || arr[i] === undefined) continue;
      const x = xOf(i), y = yOf(arr[i]);
      if (!started) { ctx.moveTo(x, y); started = true; } else { ctx.lineTo(x, y); }
    }
    ctx.stroke();
    ctx.restore();
  };
  if (state.builtIn.ema20) drawSeries(calcEMA(closesArr, 20), '#38bdf8');
  if (state.builtIn.ema50) drawSeries(calcEMA(closesArr, 50), '#f59e0b');
  if (state.builtIn.ema200) drawSeries(calcEMA(closesArr, 200), '#e879f9');
  if (state.builtIn.bb) {
    const bb = calcBB(closesArr, 20, 2);
    drawSeries(bb.up, '#60a5fa', [3, 3]);
    drawSeries(bb.mid, '#93c5fd', [2, 2]);
    drawSeries(bb.dn, '#60a5fa', [3, 3]);
  }
  state.customInds.forEach(ci => {
    if (ci.kind === 'EMA') {
      const p = Math.max(2, parseInt(ci.arg, 10) || 14);
      drawSeries(calcEMA(closesArr, p), ci.color);
    } else if (ci.kind === 'SMA') {
      const p = Math.max(2, parseInt(ci.arg, 10) || 20);
      drawSeries(calcSMA(closesArr, p), ci.color);
    } else if (ci.kind === 'BB') {
      const parts = ci.arg.split(',');
      const p = Math.max(2, parseInt(parts[0], 10) || 20);
      const m = parseFloat(parts[1]) || 2;
      const bb = calcBB(closesArr, p, m);
      drawSeries(bb.up, ci.color, [3, 3]);
      drawSeries(bb.dn, ci.color, [3, 3]);
    } else if (ci.kind === 'LINE') {
      const pr = parseFloat(ci.arg);
      if (isFinite(pr)) {
        const y = yOf(pr);
        ctx.strokeStyle = ci.color;
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(PW, y); ctx.stroke();
      }
    }
  });

  // 5a-wt. Wave Trend Pro Main-Chart Overlays (EMAs, S/R, BOS, Div, Signals, SL/TP, Dashboard)
  if (state.subMode === 'wtpro' || state.builtIn.wtpro) {
    const wcfg = state.wtProCfg || {};
    const wt = calcWaveTrendPro(candles, wcfg);
    if (wt) {
      if (wcfg.ema1Show !== false) drawSeries(wt.ema1, wcfg.ema1Col || '#00E5FF', dashArr(wcfg.ema1St), wcfg.ema1W || 1.2);
      if (wcfg.ema2Show !== false) drawSeries(wt.ema2, wcfg.ema2Col || '#2979FF', dashArr(wcfg.ema2St), wcfg.ema2W || 1.2);
      if (wcfg.ema3Show !== false) drawSeries(wt.ema3, wcfg.ema3Col || '#FFB300', dashArr(wcfg.ema3St), wcfg.ema3W || 1.8);
      if (wcfg.ema4Show !== false) drawSeries(wt.ema4, wcfg.ema4Col || '#E040FB', dashArr(wcfg.ema4St), wcfg.ema4W || 2.0);
      if (wcfg.showSR !== false) {
        const srD = dashArr(wcfg.srSt || 'dot');
        drawSeries(wt.lastSH, wcfg.srResCol || '#FF1744', srD, wcfg.srW || 1.0);
        drawSeries(wt.lastSL, wcfg.srSupCol || '#00E676', srD, wcfg.srW || 1.0);
      }
      if (wcfg.showBos) {
        ctx.save();
        ctx.font = 'bold 9px Segoe UI';
        ctx.textAlign = 'center';
        wt.bosEvents.forEach(ev => {
          if (ev.idx < s || ev.idx >= e) return;
          const x = xOf(ev.idx), y = ev.bull ? yOf(ev.price) + 14 : yOf(ev.price) - 8;
          ctx.fillStyle = ev.bull ? '#00E676' : '#FF1744';
          ctx.fillText(ev.text, x, y);
        });
        ctx.restore();
      }
      if (wcfg.showDiv !== false) {
        ctx.save();
        wt.divLines.forEach(dl => {
          if (dl.x2 < s || dl.x1 >= e) return;
          ctx.strokeStyle = dl.bull ? (wcfg.divBullCol || '#00E676') : (wcfg.divBearCol || '#FF1744');
          ctx.lineWidth = dl.hid ? Math.max(0.8, (wcfg.divW || 2.0) * 0.65) : (wcfg.divW || 2.0);
          ctx.setLineDash(dl.hid ? [4, 3] : []);
          ctx.beginPath(); ctx.moveTo(xOf(dl.x1), yOf(dl.p1)); ctx.lineTo(xOf(dl.x2), yOf(dl.p2)); ctx.stroke();
        });
        ctx.restore();
      }
      // Signals on price chart
      ctx.save();
      ctx.textAlign = 'center';
      wt.signals.forEach(sg => {
        if (sg.idx < s || sg.idx >= e) return;
        const c = candles[sg.idx], x = xOf(sg.idx);
        if (sg.kind === 'EARLY_BUY' || sg.kind === 'EARLY_SELL') {
          if (wcfg.showEarly === false) return;
          const isB = sg.kind === 'EARLY_BUY';
          ctx.fillStyle = isB ? 'rgba(0,230,118,0.75)' : 'rgba(255,23,68,0.75)';
          ctx.font = '10px Segoe UI';
          ctx.fillText('◆', x, isB ? yOf(c.low) + 12 : yOf(c.high) - 6);
        } else if (wcfg.showConf !== false) {
          const isB = sg.kind === 'BUY' || sg.kind === 'STRONG_BUY';
          const isStr = sg.kind === 'STRONG_BUY' || sg.kind === 'STRONG_SELL';
          ctx.fillStyle = isB ? '#00E676' : '#FF1744';
          ctx.font = isStr ? 'bold 11px Segoe UI' : 'bold 10px Segoe UI';
          const y = isB ? Math.min(CH - 14, yOf(c.low) + 18) : Math.max(14, yOf(c.high) - 10);
          ctx.fillText(isB ? (isStr ? '▲ STRONG' : '▲ BUY') : (isStr ? '▼ STRONG' : '▼ SELL'), x, y);
        }
      });
      ctx.restore();
      // Risk SL / TP1 / TP2
      if (wcfg.showRisk !== false && wt.trades.length > 0) {
        const list = (wcfg.onlyLatest !== false) ? [wt.trades[wt.trades.length - 1]] : wt.trades;
        ctx.save();
        ctx.font = 'bold 9px Consolas';
        list.forEach(tr => {
          if (tr.x2 < s || tr.x1 >= e) return;
          const x1 = xOf(Math.max(s, tr.x1)), x2 = xOf(Math.min(e - 1, tr.x2));
          const drawLvl = (px, col, dash, lbl) => {
            const y = yOf(px);
            if (y < 0 || y > CH) return;
            ctx.strokeStyle = col; ctx.lineWidth = wcfg.riskW || 1.1; ctx.setLineDash(dash);
            ctx.beginPath(); ctx.moveTo(x1, y); ctx.lineTo(Math.max(x1 + 30, x2), y); ctx.stroke();
            ctx.fillStyle = col;
            ctx.fillText(`${lbl} ${px.toFixed(2)}`, Math.max(x1 + 32, x2) + 4, y + 3);
          };
          drawLvl(tr.entry, '#94a3b8', [2, 2], 'EN');
          drawLvl(tr.sl, wcfg.slCol || '#FF1744', [4, 3], tr.be ? 'BE' : 'SL');
          drawLvl(tr.tp1, wcfg.tpCol || '#00E676', [4, 3], 'TP1');
          drawLvl(tr.tp2, wcfg.tpCol || '#00E676', [], 'TP2');
        });
        ctx.restore();
      }
      // Compact WT Pro Dashboard (top-right inside main chart)
      if (wcfg.showDash !== false && PW > 260) {
        const li = candles.length - 1;
        const td = wt.trendDir[li];
        const tdTxt = td === 2 ? 'STRONG BULL' : td === 1 ? 'Bullish' : td === -2 ? 'STRONG BEAR' : td === -1 ? 'Bearish' : 'Neutral';
        const sqTxt = wt.sqz.sqzOn[li] ? 'SQZ ON ●' : (wt.sqz.sqzOff[li] ? 'SQZ OFF ○' : 'NEUT');
        const totT = wt.wins + wt.losses;
        const wrTxt = totT > 0 ? `${Math.round(wt.wins * 100 / totT)}% (${wt.wins}W/${wt.losses}L)` : 'n/a';
        const rows = [
          ['WT PRO', `${state.tf} | ${wt.trendPhase}`, '#f8fafc'],
          ['Trend', tdTxt, td > 0 ? '#00E676' : td < 0 ? '#FF1744' : '#94a3b8'],
          ['Struct', wt.mStruct[li] === 1 ? 'Bullish' : wt.mStruct[li] === -1 ? 'Bearish' : 'Neutral', wt.mStruct[li] === 1 ? '#00E676' : wt.mStruct[li] === -1 ? '#FF1744' : '#94a3b8'],
          ['Wave', `${wt.wt1[li].toFixed(1)} ${wt.wt1[li] >= (wt.wt2[li] || 0) ? '▲' : '▼'}`, wt.wt1[li] >= wt.obLvl ? '#FF1744' : wt.wt1[li] <= wt.osLvl ? '#00E676' : '#f8fafc'],
          ['Mom / SQZ', `${wt.momStr[li].toFixed(0)}% | ${sqTxt}`, wt.sqz.sqzOn[li] ? '#22d3ee' : '#94a3b8'],
          ['Score B|S', `${wt.buyScoreArr[li]}/5 | ${wt.sellScoreArr[li]}/5`, wt.buyScoreArr[li] >= wt.sellScoreArr[li] ? '#00E676' : '#FF1744'],
          ['Last / TP1', `${wt.lastSig} (${wrTxt})`, '#e2e8f0'],
        ];
        const dw = 208, rowH = 15, dh = rows.length * rowH + 6;
        const dx = PW - dw - 8, dy = 8;
        ctx.save();
        ctx.fillStyle = 'rgba(11,14,20,0.82)';
        ctx.strokeStyle = 'rgba(148,163,184,0.35)';
        ctx.lineWidth = 1;
        ctx.fillRect(dx, dy, dw, dh);
        ctx.strokeRect(dx, dy, dw, dh);
        ctx.font = '10px Segoe UI';
        rows.forEach((r, idx) => {
          const ry = dy + 13 + idx * rowH;
          ctx.fillStyle = idx === 0 ? '#94a3b8' : '#cbd5e1';
          ctx.fillText(r[0], dx + 6, ry);
          ctx.fillStyle = r[2];
          ctx.fillText(r[1], dx + 74, ry);
        });
        ctx.restore();
      }
    }
  }

  // 5b. Delta Pattern Badges (Δ SURGE / Δ FLIP2) — filtered to Zone touches or 10-bar Swing turns
  if (state.layers.spots && colW >= 2.5 && candles.length >= 25) {
    const activeZones = (state.bundle && state.bundle.zones) ? state.bundle.zones : [];
    ctx.save();
    ctx.font = 'bold 9px Consolas';
    ctx.textAlign = 'center';
    for (let i = Math.max(20, s); i < e; i++) {
      const c0 = candles[i];
      const d0 = Number(c0.delta || 0);
      const d1 = Number(candles[i - 1].delta || 0);
      const d2 = Number(candles[i - 2].delta || 0);
      const d3 = Number(candles[i - 3].delta || 0);
      let sumAbs = 0;
      let minLow10 = Infinity;
      let maxHigh10 = -Infinity;
      for (let k = i - 20; k < i; k++) sumAbs += Math.abs(Number(candles[k].delta || 0));
      for (let k = i - 10; k < i; k++) {
        if (candles[k].low < minLow10) minLow10 = candles[k].low;
        if (candles[k].high > maxHigh10) maxHigh10 = candles[k].high;
      }
      const avgAbs20 = Math.max(1, sumAbs / 20);

      const nearDemand = activeZones.some(z => z.type === 'DEMAND' && c0.low <= z.high + 0.5 && c0.high >= z.low - 0.5)
        || c0.low <= minLow10 + 0.2 || candles[i - 1].low <= minLow10 + 0.2;
      const nearSupply = activeZones.some(z => z.type === 'SUPPLY' && c0.high >= z.low - 0.5 && c0.low <= z.high + 0.5)
        || c0.high >= maxHigh10 - 0.2 || candles[i - 1].high >= maxHigh10 - 0.2;

      let badgeTxt = null;
      let isBullBadge = true;
      let bgBadge = '#0f766e';
      let fgBadge = '#99f6e4';
      const compact = colW < 7;

      if (nearDemand && d0 >= 1.5 * avgAbs20 && d1 < 0 && d2 < 0) {
        badgeTxt = compact ? '▲ΔS' : '▲Δ SURGE';
        isBullBadge = true;
        bgBadge = 'rgba(13,148,136,0.92)';
        fgBadge = '#ccfbf1';
      } else if (nearSupply && d0 <= -1.5 * avgAbs20 && d1 > 0 && d2 > 0) {
        badgeTxt = compact ? '▼ΔS' : '▼Δ SURGE';
        isBullBadge = false;
        bgBadge = 'rgba(194,65,12,0.92)';
        fgBadge = '#ffedd5';
      } else if (nearDemand && d0 > 0 && d1 > 0 && d2 < 0 && d3 < 0) {
        badgeTxt = compact ? '▲Δ2' : '▲Δ FLIP2';
        isBullBadge = true;
        bgBadge = 'rgba(6,95,70,0.88)';
        fgBadge = '#6ee7b7';
      } else if (nearSupply && d0 < 0 && d1 < 0 && d2 > 0 && d3 > 0) {
        badgeTxt = compact ? '▼Δ2' : '▼Δ FLIP2';
        isBullBadge = false;
        bgBadge = 'rgba(153,27,27,0.88)';
        fgBadge = '#fecaca';
      }

      if (badgeTxt) {
        const bx = xOf(i);
        const by = isBullBadge ? Math.min(CH - 14, yOf(c0.low) + 14) : Math.max(14, yOf(c0.high) - 14);
        const bw = ctx.measureText(badgeTxt).width + 6;
        ctx.fillStyle = bgBadge;
        ctx.fillRect(bx - bw / 2, by - 7, bw, 13);
        ctx.fillStyle = fgBadge;
        ctx.fillText(badgeTxt, bx, by + 2.5);
      }
    }
    ctx.restore();
  }

  // 6. User Drawings (H-Line, H-Ray, Trend, Channel, Box, Fib, Long/Short RR, Text, Measure)
  const drawItem = (d, preview = false) => {
    ctx.save();
    ctx.strokeStyle = preview ? '#93c5fd' : '#f0b90b';
    ctx.fillStyle = 'rgba(240,185,11,0.10)';
    ctx.lineWidth = 1.5;
    if (d.type === 'hline') {
      const y = yOf(d.p1);
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(PW, y); ctx.stroke();
      ctx.fillStyle = '#f0b90b'; ctx.font = '11px Consolas';
      ctx.fillText(d.p1.toFixed(2), PW - 55, y - 4);
    } else if (d.type === 'hray') {
      const x1 = xOf(d.i1), y = yOf(d.p1);
      ctx.beginPath(); ctx.moveTo(x1, y); ctx.lineTo(PW, y); ctx.stroke();
      ctx.fillStyle = preview ? '#93c5fd' : '#f0b90b';
      ctx.beginPath(); ctx.arc(x1, y, 3, 0, Math.PI * 2); ctx.fill();
      ctx.font = '11px Consolas';
      ctx.fillText(d.p1.toFixed(2), PW - 55, y - 4);
    } else if (d.type === 'trend') {
      ctx.beginPath(); ctx.moveTo(xOf(d.i1), yOf(d.p1)); ctx.lineTo(xOf(d.i2), yOf(d.p2)); ctx.stroke();
    } else if (d.type === 'channel') {
      const x1 = xOf(d.i1), y1 = yOf(d.p1), x2 = xOf(d.i2), y2 = yOf(d.p2);
      const off = d.offsetPx != null ? d.offsetPx : 42;
      ctx.fillStyle = 'rgba(41,98,255,0.12)';
      ctx.beginPath();
      ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.lineTo(x2, y2 - off); ctx.lineTo(x1, y1 - off);
      ctx.closePath(); ctx.fill();
      ctx.strokeStyle = preview ? '#93c5fd' : '#60a5fa';
      ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x1, y1 - off); ctx.lineTo(x2, y2 - off); ctx.stroke();
      ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(x1, y1 - off * 0.5); ctx.lineTo(x2, y2 - off * 0.5); ctx.stroke();
      ctx.setLineDash([]);
    } else if (d.type === 'longpos' || d.type === 'shortpos') {
      const isLong = d.type === 'longpos';
      const entry = d.p1;
      const risk = Math.max(Math.abs(d.p1 - d.p2), 0.5);
      const sl = isLong ? (entry - risk) : (entry + risk);
      const tp = isLong ? (entry + risk * 2.0) : (entry - risk * 2.0);
      const x1 = Math.min(xOf(d.i1), xOf(d.i2));
      const x2 = Math.max(xOf(d.i1), xOf(d.i2), x1 + 90);
      const w = x2 - x1;
      const yEn = yOf(entry), ySl = yOf(sl), yTp = yOf(tp);
      ctx.fillStyle = 'rgba(8,153,129,0.22)';
      ctx.fillRect(x1, Math.min(yEn, yTp), w, Math.abs(yTp - yEn));
      ctx.strokeStyle = '#089981';
      ctx.strokeRect(x1, Math.min(yEn, yTp), w, Math.abs(yTp - yEn));
      ctx.fillStyle = 'rgba(242,54,69,0.22)';
      ctx.fillRect(x1, Math.min(yEn, ySl), w, Math.abs(ySl - yEn));
      ctx.strokeStyle = '#f23645';
      ctx.strokeRect(x1, Math.min(yEn, ySl), w, Math.abs(ySl - yEn));
      ctx.strokeStyle = '#e2e8f0';
      ctx.beginPath(); ctx.moveTo(x1, yEn); ctx.lineTo(x2, yEn); ctx.stroke();
      ctx.font = 'bold 10.5px Consolas';
      const lbl = `${isLong ? 'LONG' : 'SHORT'} RR 1:2.0 | Risk ${risk.toFixed(2)} | TP ${tp.toFixed(2)} | SL ${sl.toFixed(2)}`;
      const tw = ctx.measureText(lbl).width + 10;
      ctx.fillStyle = 'rgba(15,23,42,0.9)';
      ctx.fillRect(x1 + 3, yEn - 17, tw, 15);
      ctx.fillStyle = isLong ? '#34d399' : '#fb7185';
      ctx.fillText(lbl, x1 + 8, yEn - 6);
    } else if (d.type === 'text') {
      const x1 = xOf(d.i1), y1 = yOf(d.p1);
      const txt = d.text || 'Note';
      ctx.font = 'bold 11.5px Segoe UI, sans-serif';
      const tw = ctx.measureText(txt).width + 14;
      ctx.fillStyle = 'rgba(20,25,38,0.92)';
      ctx.strokeStyle = '#f0b90b';
      ctx.lineWidth = 1.2;
      ctx.fillRect(x1, y1 - 12, tw, 22);
      ctx.strokeRect(x1, y1 - 12, tw, 22);
      ctx.fillStyle = '#f8fafc';
      ctx.fillText(txt, x1 + 7, y1 + 3);
    } else if (d.type === 'box') {
      const x1 = xOf(d.i1), y1 = yOf(d.p1), x2 = xOf(d.i2), y2 = yOf(d.p2);
      ctx.fillRect(Math.min(x1,x2), Math.min(y1,y2), Math.abs(x2-x1), Math.abs(y2-y1));
      ctx.strokeRect(Math.min(x1,x2), Math.min(y1,y2), Math.abs(x2-x1), Math.abs(y2-y1));
    } else if (d.type === 'measure') {
      const x1 = xOf(d.i1), y1 = yOf(d.p1), x2 = xOf(d.i2), y2 = yOf(d.p2);
      const diff = d.p2 - d.p1;
      const up = diff >= 0;
      const bars = Math.abs(Math.round(d.i2 - d.i1));
      const pct = (diff / Math.max(Math.abs(d.p1), 1e-6)) * 100;
      const pts = Math.round(diff * 100);
      ctx.fillStyle = up ? 'rgba(41,98,255,0.22)' : 'rgba(242,54,69,0.22)';
      ctx.strokeStyle = up ? '#3b82f6' : '#ef4444';
      ctx.fillRect(Math.min(x1,x2), Math.min(y1,y2), Math.abs(x2-x1), Math.abs(y2-y1));
      ctx.strokeRect(Math.min(x1,x2), Math.min(y1,y2), Math.abs(x2-x1), Math.abs(y2-y1));
      const txt = `${up?'+':''}${diff.toFixed(2)} (${up?'+':''}${pts} pts | ${pct.toFixed(2)}%) | ${bars} bars`;
      ctx.font = 'bold 11px Consolas';
      const tw = ctx.measureText(txt).width + 12;
      const bx = Math.min(x1,x2) + 4, by = up ? Math.min(y1,y2) - 22 : Math.max(y1,y2) + 4;
      ctx.fillStyle = up ? '#1d4ed8' : '#b91c1c';
      ctx.fillRect(bx, by, tw, 18);
      ctx.fillStyle = '#fff';
      ctx.fillText(txt, bx + 6, by + 13);
    } else if (d.type === 'vpfr') {
      const mBlk = analyzeManualAccumBlock(candles, d.i1, d.i2);
      if (mBlk) {
        drawAccumVerdictBlock(ctx, mBlk, xOf, yOf, colW, PW, CH, lo, hi, preview);
      } else {
        const ax = xOf(d.i1);
        ctx.strokeStyle = '#fbbf24';
        ctx.lineWidth = 1.5;
        ctx.setLineDash([4, 3]);
        ctx.beginPath(); ctx.moveTo(ax, 0); ctx.lineTo(ax, CH); ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = '#fbbf24';
        ctx.font = 'bold 11px Inter, Segoe UI, sans-serif';
        ctx.fillText('🎯 ลากหรือคลิกแท่งจบเพื่อสร้างบล็อกเช็กกวาด/พัง', Math.min(PW - 260, Math.max(8, ax + 8)), 26);
      }
    } else if (d.type === 'fib') {
      const lvls = [0, 0.382, 0.5, 0.618, 0.786, 1.0, 1.272, 1.618];
      const diff = d.p2 - d.p1;
      const x1 = Math.min(xOf(d.i1), xOf(d.i2)), x2 = Math.max(xOf(d.i1), xOf(d.i2)) + 80;
      ctx.font = '10px Consolas';
      lvls.forEach(r => {
        const pr = d.p1 + diff * r;
        const y = yOf(pr);
        ctx.strokeStyle = r > 1 ? '#fb923c' : '#60a5fa';
        ctx.beginPath(); ctx.moveTo(x1, y); ctx.lineTo(x2, y); ctx.stroke();
        ctx.fillStyle = ctx.strokeStyle;
        ctx.fillText(`${r.toFixed(3)} (${pr.toFixed(2)})`, x2 + 4, y + 3);
      });
    }
    ctx.restore();
  };
  if (!state.hideDrawings) {
    state.drawings.forEach((d, di) => {
      drawItem(d, false);
      if (di === state.selectedDrawing) {
        ctx.save();
        const pts = d.type === 'hline'
          ? [{ x: 40, y: yOf(d.p1) }, { x: PW - 40, y: yOf(d.p1) }]
          : (d.type === 'hray' || d.type === 'text')
          ? [{ x: xOf(d.i1), y: yOf(d.p1) }]
          : [{ x: xOf(d.i1), y: yOf(d.p1) }, { x: xOf(d.i2), y: yOf(d.p2) }];
        pts.forEach(pt => {
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, 4.5, 0, Math.PI * 2);
          ctx.fillStyle = '#ffffff';
          ctx.fill();
          ctx.strokeStyle = '#2962ff';
          ctx.lineWidth = 2;
          ctx.stroke();
        });
        ctx.restore();
      }
    });
  }
  if (state.pendingPt && state.mouseX >= 0) {
    drawItem({ type: state.tool, i1: state.pendingPt.i, p1: state.pendingPt.p, i2: idxOf(state.mouseX), p2: snapDrawingPrice(idxOf(state.mouseX), pOf(state.mouseY)) }, true);
  }

  // 6b. DXYm S/R Converted to XAUUSD Reference Lines
  if (state.intermarket && state.intermarket.available && state.intermarket.timeframes) {
    const imTfs = state.intermarket.timeframes;
    const imObj = imTfs[state.tf] || imTfs[state.intermarket.primary_tf || 'H1'];
    const proj = imObj && imObj.xau_projection;
    if (proj && proj.valid) {
      const drawDxyRef = (pr, clr, label) => {
        if (!pr || pr < lo || pr > hi) return;
        const y = yOf(pr);
        ctx.save();
        ctx.strokeStyle = clr;
        ctx.lineWidth = 1;
        ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(PW, y); ctx.stroke();
        ctx.setLineDash([]);
        ctx.font = 'bold 10px Consolas';
        const tw = ctx.measureText(label).width + 8;
        ctx.fillStyle = 'rgba(15,23,42,0.88)';
        ctx.fillRect(6, y - 8, tw, 15);
        ctx.fillStyle = clr;
        ctx.fillText(label, 10, y + 3);
        ctx.restore();
      };
      drawDxyRef(proj.xau_sup_from_dxy_res, '#22d3ee', `DXY Res ${proj.dxy_res} -> XAU รับ ${proj.xau_sup_from_dxy_res.toFixed(2)}`);
      drawDxyRef(proj.xau_res_from_dxy_sup, '#f472b6', `DXY Sup ${proj.dxy_sup} -> XAU ต้าน ${proj.xau_res_from_dxy_sup.toFixed(2)}`);
    }
  }

  // 6c. ICT Master Suite Overlays (PDH/PDL, PWH/PWL, True Day Open, ADR, OTE 62-79%, Wyckoff)
  const ict = state.bundle && state.bundle.ict_suite;
  const ic = state.ictCfg || {};
  if (ict) {
    const drawLv = (pr, clr, txt, dash = [5, 3]) => {
      if (pr == null || !isFinite(pr) || pr < lo || pr > hi) return;
      const y = yOf(pr);
      ctx.save();
      ctx.strokeStyle = clr;
      ctx.lineWidth = 1;
      ctx.setLineDash(dash);
      ctx.beginPath(); ctx.moveTo(Math.max(0, PW - 260), y); ctx.lineTo(PW, y); ctx.stroke();
      ctx.setLineDash([]);
      ctx.font = 'bold 9.5px Consolas';
      ctx.fillStyle = clr;
      ctx.textAlign = 'right';
      ctx.fillText(`${txt} ${Number(pr).toFixed(2)}`, PW - 4, y - 3);
      ctx.restore();
    };
    const kl = ict.key_levels || {};
    const drawGapList = (arr, isInv) => {
      if (!Array.isArray(arr)) return;
      arr.forEach(g => {
        if (g.top < lo || g.bot > hi) return;
        const y1 = yOf(Math.min(hi, g.top));
        const y2 = yOf(Math.max(lo, g.bot));
        const gh = Math.max(2, y2 - y1);
        let xStart = 0;
        if (g.start_time) {
          const idxG = candles.findIndex(c => c.time >= g.start_time);
          if (idxG >= 0) xStart = Math.max(0, xOf(idxG));
        }
        const clr = isInv
          ? (g.bull ? (ic.colIfvgBull || '#00bcd4') : (ic.colIfvgBear || '#ff9800'))
          : (g.bull ? (ic.colFvgBull || '#089981') : (ic.colFvgBear || '#f23645'));
        ctx.save();
        ctx.fillStyle = hexToRgba(clr, 0.14);
        ctx.strokeStyle = hexToRgba(clr, 0.45);
        ctx.lineWidth = 0.8;
        ctx.fillRect(xStart, y1, PW - xStart, gh);
        ctx.strokeRect(xStart, y1, PW - xStart, gh);
        ctx.font = 'bold 9px Consolas';
        ctx.fillStyle = clr;
        ctx.fillText(`${isInv ? 'IFVG' : 'FVG'} ${g.bull ? '▲' : '▼'}`, xStart + 4, y1 + Math.min(11, Math.max(9, gh - 2)));
        ctx.restore();
      });
    };
    if (ic.showFVG !== false) drawGapList(ict.fvgs, false);
    if (ic.showIFVG !== false) drawGapList(ict.ifvgs, true);
    if (ic.showOB !== false && Array.isArray(ict.obs)) {
      const obAlp = Math.max(0.03, Math.min(0.40, (ic.obAlpha || 10) / 100));
      ict.obs.forEach(ob => {
        if (ob.touches > 0 || (ob.mit_pct || 0) > 0) return;
        if (ob.top < lo || ob.bot > hi) return;
        const y1 = yOf(Math.min(hi, ob.top));
        const y2 = yOf(Math.max(lo, ob.bot));
        const bh = Math.max(3, y2 - y1);
        let xStart = 0;
        if (ob.start_time) {
          const idxO = candles.findIndex(c => c.time >= ob.start_time);
          if (idxO >= 0) xStart = Math.max(0, xOf(idxO));
        }
        const clr = ob.bull ? (ic.colObBull || '#10b981') : (ic.colObBear || '#ef4444');
        ctx.save();
        ctx.fillStyle = hexToRgba(clr, ob.is_int ? obAlp * 0.7 : obAlp);
        ctx.strokeStyle = hexToRgba(clr, ob.is_int ? 0.55 : 0.85);
        ctx.lineWidth = ob.is_int ? 1.0 : 1.6;
        if (ob.is_int) ctx.setLineDash([3, 3]);
        ctx.fillRect(xStart, y1, PW - xStart, bh);
        ctx.strokeRect(xStart, y1, PW - xStart, bh);
        ctx.setLineDash([]);
        ctx.font = 'bold 9.5px Consolas';
        ctx.fillStyle = clr;
        const tTag = ob.touches > 0 ? ` · T${ob.touches} ${ob.mit_pct}%` : '';
        ctx.fillText(`${ob.is_int ? 'iOB' : 'OB'} ${ob.grade} ${ob.score}${tTag}`, xStart + 4, y1 + Math.min(11, Math.max(9, bh - 2)));
        ctx.restore();
      });
    }
    if (ic.showPD !== false) {
      drawLv(kl.pdh, ic.colPD || '#b2b5be', 'PDH');
      drawLv(kl.pdl, ic.colPD || '#b2b5be', 'PDL');
      drawLv(kl.pd_eq, ic.colPD || '#b2b5be', 'PD 50%', [2, 3]);
    }
    if (ic.showPW !== false) {
      drawLv(kl.pwh, ic.colPW || '#42a5f5', 'PWH');
      drawLv(kl.pwl, ic.colPW || '#42a5f5', 'PWL');
    }
    if (ic.showOpens !== false) {
      drawLv(kl.true_day_open, ic.colOpen || '#ffca28', 'TDO 00:00', []);
      drawLv(kl.open_0830, ic.colOpen || '#ffca28', '08:30 NY', [2, 2]);
      drawLv(kl.open_0930, ic.colOpen || '#ffca28', '09:30 NY', [2, 2]);
    }
    if (ic.showADR) {
      drawLv(kl.adr_high, ic.colADR || '#26c6da', 'ADR Hi', [4, 4]);
      drawLv(kl.adr_low, ic.colADR || '#26c6da', 'ADR Lo', [4, 4]);
    }
    const dr = ict.dealing_range || {};
    if (ic.showOTE !== false && dr.valid) {
      const yTop = yOf(Math.min(hi, dr.ote_top));
      const yBot = yOf(Math.max(lo, dr.ote_bot));
      if (dr.ote_top >= lo && dr.ote_bot <= hi) {
        ctx.save();
        ctx.fillStyle = dr.leg_up ? 'rgba(8,153,129,0.11)' : 'rgba(242,54,69,0.11)';
        ctx.strokeStyle = dr.leg_up ? 'rgba(8,153,129,0.45)' : 'rgba(242,54,69,0.45)';
        const xLeft = Math.max(0, PW - 220);
        ctx.fillRect(xLeft, yTop, PW - xLeft, Math.max(2, yBot - yTop));
        ctx.strokeRect(xLeft, yTop, PW - xLeft, Math.max(2, yBot - yTop));
        ctx.font = 'bold 9.5px Consolas';
        ctx.fillStyle = dr.leg_up ? '#34d399' : '#f87171';
        ctx.fillText(`OTE 62-79% (${dr.pd_pct}%)`, xLeft + 4, yTop + 11);
        ctx.restore();
      }
      drawLv(dr.eq_50, '#94a3b8', 'EQ 50%', [4, 4]);
    }
    const wy = ict.wyckoff || {};
    if (ic.showWyckoff !== false) {
      if (wy.range_high != null && wy.range_low != null && (wy.state === 1 || wy.state === -1)) {
        const y1 = yOf(Math.min(hi, wy.range_high));
        const y2 = yOf(Math.max(lo, wy.range_low));
        if (wy.range_high >= lo && wy.range_low <= hi) {
          ctx.save();
          const wyClr = wy.state > 0 ? '#00bfa5' : '#ff7043';
          ctx.fillStyle = wy.state > 0 ? 'rgba(0,191,165,0.06)' : 'rgba(255,112,67,0.06)';
          ctx.strokeStyle = wyClr;
          ctx.lineWidth = 1;
          ctx.setLineDash([6, 3]);
          let xStart = 0;
          if (wy.start_time) {
            const idxW = candles.findIndex(c => c.time >= wy.start_time);
            if (idxW >= 0) xStart = Math.max(0, xOf(idxW));
          }
          ctx.fillRect(xStart, y1, PW - xStart, Math.max(2, y2 - y1));
          ctx.strokeRect(xStart, y1, PW - xStart, Math.max(2, y2 - y1));
          ctx.setLineDash([]);
          ctx.font = 'bold 10px Consolas';
          ctx.fillStyle = wyClr;
          ctx.fillText(`WYCKOFF: ${wy.cycle}`, xStart + 6, Math.max(12, y1 + 12));
          ctx.restore();
        }
      }
      if (Array.isArray(wy.events) && colW >= 2.5) {
        ctx.save();
        ctx.font = 'bold 9px Consolas';
        ctx.textAlign = 'center';
        wy.events.forEach(ev => {
          const idxE = candles.findIndex(c => c.time === ev.time);
          if (idxE < s || idxE >= e || idxE < 0) return;
          if (ev.price < lo || ev.price > hi) return;
          const ex = xOf(idxE);
          const ey = ev.bull ? Math.min(CH - 24, yOf(ev.price) + 22) : Math.max(24, yOf(ev.price) - 22);
          const tw = ctx.measureText(ev.tag).width + 6;
          ctx.fillStyle = ev.bull ? 'rgba(0,191,165,0.88)' : 'rgba(255,112,67,0.88)';
          ctx.fillRect(ex - tw / 2, ey - 6, tw, 12);
          ctx.fillStyle = '#ffffff';
          ctx.fillText(ev.tag, ex, ey + 3);
        });
        ctx.restore();
      }
    }
  }

  // 7. Last Price Line & Active Orders / Positions Overlay
  const curLast = candles[candles.length - 1].close;
  const yLast = yOf(curLast);
  ctx.strokeStyle = '#2962ff';
  ctx.setLineDash([2, 2]);
  ctx.beginPath(); ctx.moveTo(0, yLast); ctx.lineTo(PW, yLast); ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = '#2962ff';
  ctx.fillRect(PW, yLast - 9, R_AXIS, 18);
  ctx.fillStyle = '#fff';
  ctx.font = 'bold 11px Consolas';
  ctx.fillText(curLast.toFixed(2), PW + 5, yLast + 4);

  const actPositions = state.replay.active ? state.replay.positions : (state.mt5Acc.positions || []);
  const actOrders = state.replay.active ? state.replay.pending : (state.mt5Acc.orders || []);
  state.tradeHandles = [];

  const drawPillLine = (pr, clr, bgClr, txt, dragSpec, hasClose, hasSlTp) => {
    if (!pr || pr <= 0) return;
    const outAbove = pr > hi;
    const outBelow = pr < lo;
    const inRange = !outAbove && !outBelow;
    const yt = outAbove ? 12 : (outBelow ? CH - 12 : yOf(pr));
    const displayTxt = outAbove ? `▲ ${txt}` : (outBelow ? `▼ ${txt}` : txt);

    ctx.save();
    if (inRange) {
      ctx.strokeStyle = clr;
      ctx.lineWidth = (state.dragTrade && dragSpec && state.dragTrade.ticket === dragSpec.ticket && state.dragTrade.field === dragSpec.field) ? 2.2 : 1.3;
      ctx.setLineDash([5, 3]);
      ctx.beginPath(); ctx.moveTo(0, yt); ctx.lineTo(PW, yt); ctx.stroke();
      ctx.setLineDash([]);
    }

    ctx.font = 'bold 10px Consolas';
    const tw = ctx.measureText(displayTxt).width + 12;
    let rx = PW - tw - 6;
    if (hasClose) rx -= 20;
    if (hasSlTp) rx -= 64;

    // Main Pill
    ctx.fillStyle = bgClr;
    ctx.fillRect(rx, yt - 9, tw, 18);
    ctx.strokeStyle = clr;
    ctx.lineWidth = 1;
    ctx.strokeRect(rx, yt - 9, tw, 18);
    ctx.fillStyle = '#ffffff';
    ctx.fillText(displayTxt, rx + 6, yt + 3.5);
    if (dragSpec) {
      state.tradeHandles.push({ x1: rx, y1: yt - 10, x2: rx + tw, y2: yt + 10, action: 'drag', ...dragSpec });
    }

    let curX = rx + tw + 2;
    if (hasSlTp) {
      // +SL button
      ctx.fillStyle = '#7f1d1d';
      ctx.fillRect(curX, yt - 9, 28, 18);
      ctx.fillStyle = '#fca5a5';
      ctx.fillText('+SL', curX + 4, yt + 3.5);
      state.tradeHandles.push({ x1: curX, y1: yt - 10, x2: curX + 28, y2: yt + 10, action: 'add_sl', ...hasSlTp });
      curX += 30;
      // +TP button
      ctx.fillStyle = '#064e3b';
      ctx.fillRect(curX, yt - 9, 28, 18);
      ctx.fillStyle = '#6ee7b7';
      ctx.fillText('+TP', curX + 4, yt + 3.5);
      state.tradeHandles.push({ x1: curX, y1: yt - 10, x2: curX + 28, y2: yt + 10, action: 'add_tp', ...hasSlTp });
      curX += 30;
    }
    if (hasClose) {
      ctx.fillStyle = '#374151';
      ctx.fillRect(curX, yt - 9, 18, 18);
      ctx.fillStyle = '#f87171';
      ctx.fillText('✕', curX + 5, yt + 3.5);
      state.tradeHandles.push({ x1: curX, y1: yt - 10, x2: curX + 18, y2: yt + 10, action: 'close', ...hasClose });
    }
    ctx.restore();
  };

  actPositions.forEach(p => {
    const isB = p.type === 'BUY';
    const posClr = isB ? '#10b981' : '#ef4444';
    const posBg = isB ? '#065f46' : '#7f1d1d';
    const needSlTp = (p.sl <= 0 || p.tp <= 0) ? { ticket: p.ticket, is_order: false, price: p.price_open, sl: p.sl, tp: p.tp } : null;
    drawPillLine(
      p.price_open, posClr, posBg,
      `${p.type} ${p.volume}  ${p.profit >= 0 ? '+' : ''}$${p.profit.toFixed(2)}`,
      null,
      { ticket: p.ticket, is_order: false },
      needSlTp
    );
    const slPr = (state.dragTrade && state.dragTrade.ticket === p.ticket && state.dragTrade.field === 'sl') ? state.dragTrade.price : p.sl;
    const tpPr = (state.dragTrade && state.dragTrade.ticket === p.ticket && state.dragTrade.field === 'tp') ? state.dragTrade.price : p.tp;
    const riskDist = slPr > 0 ? Math.abs(p.price_open - slPr) : 0;
    const rewDist = tpPr > 0 ? Math.abs(tpPr - p.price_open) : 0;
    const rrTxt = (riskDist > 0.05 && rewDist > 0) ? ` | RR 1:${(rewDist / riskDist).toFixed(1)}` : '';
    if (slPr > 0) {
      const riskUsd = riskDist * (p.volume || 0.01) * 100.0;
      drawPillLine(slPr, '#f87171', '#7f1d1d', `SL ${slPr.toFixed(2)} (-$${riskUsd.toFixed(2)}) ↕`, { ticket: p.ticket, is_order: false, field: 'sl', sl: p.sl, tp: p.tp }, null, null);
    }
    if (tpPr > 0) {
      const rewUsd = rewDist * (p.volume || 0.01) * 100.0;
      drawPillLine(tpPr, '#34d399', '#065f46', `TP ${tpPr.toFixed(2)} (+$${rewUsd.toFixed(2)}${rrTxt}) ↕`, { ticket: p.ticket, is_order: false, field: 'tp', sl: p.sl, tp: p.tp }, null, null);
    }
  });

  // Also draw preview line if dragging a brand-new SL or TP from +SL/+TP button
  if (state.dragTrade && state.dragTrade.isNew) {
    const isSl = state.dragTrade.field === 'sl';
    drawPillLine(state.dragTrade.price, isSl ? '#f87171' : '#34d399', isSl ? '#7f1d1d' : '#065f46', `${isSl ? 'SL' : 'TP'} ${state.dragTrade.price.toFixed(2)}`, null, null, null);
  }

  actOrders.forEach(o => {
    const ordPr = (state.dragTrade && state.dragTrade.ticket === o.ticket && state.dragTrade.field === 'price') ? state.dragTrade.price : o.price_open;
    const needSlTp = (o.sl <= 0 || o.tp <= 0) ? { ticket: o.ticket, is_order: true, price: o.price_open, price_open: o.price_open, sl: o.sl, tp: o.tp } : null;
    drawPillLine(
      ordPr, '#38bdf8', '#0c4a6e',
      `${o.type} ${o.volume} @ ${ordPr.toFixed(2)} ↕`,
      { ticket: o.ticket, is_order: true, field: 'price', price_open: o.price_open, sl: o.sl, tp: o.tp },
      { ticket: o.ticket, is_order: true },
      needSlTp
    );
    const slPr = (state.dragTrade && state.dragTrade.ticket === o.ticket && state.dragTrade.field === 'sl') ? state.dragTrade.price : o.sl;
    const tpPr = (state.dragTrade && state.dragTrade.ticket === o.ticket && state.dragTrade.field === 'tp') ? state.dragTrade.price : o.tp;
    const riskDist = slPr > 0 ? Math.abs(ordPr - slPr) : 0;
    const rewDist = tpPr > 0 ? Math.abs(tpPr - ordPr) : 0;
    const rrTxt = (riskDist > 0.05 && rewDist > 0) ? ` | RR 1:${(rewDist / riskDist).toFixed(1)}` : '';
    if (slPr > 0) {
      const riskUsd = riskDist * (o.volume || 0.01) * 100.0;
      drawPillLine(slPr, '#f87171', '#7f1d1d', `SL ${slPr.toFixed(2)} (-$${riskUsd.toFixed(2)}) ↕`, { ticket: o.ticket, is_order: true, field: 'sl', price_open: o.price_open, sl: o.sl, tp: o.tp }, null, null);
    }
    if (tpPr > 0) {
      const rewUsd = rewDist * (o.volume || 0.01) * 100.0;
      drawPillLine(tpPr, '#34d399', '#065f46', `TP ${tpPr.toFixed(2)} (+$${rewUsd.toFixed(2)}${rrTxt}) ↕`, { ticket: o.ticket, is_order: true, field: 'tp', price_open: o.price_open, sl: o.sl, tp: o.tp }, null, null);
    }
  });

  // Staged Order Preview (Draggable Entry/Limit + SL + TP on chart before Confirm)
  if (state.stagedOrder) {
    const so = state.stagedOrder;
    const isBuySide = so.side === 'BUY' || so.side === 'BUY_LIMIT';
    const isLim = so.side === 'BUY_LIMIT' || so.side === 'SELL_LIMIT';
    const ePr = (state.dragTrade && state.dragTrade.field === 'staged_entry') ? state.dragTrade.price : (isLim ? so.entry : curLast);
    const sPr = (state.dragTrade && state.dragTrade.field === 'staged_sl') ? state.dragTrade.price : so.sl;
    const tPr = (state.dragTrade && state.dragTrade.field === 'staged_tp') ? state.dragTrade.price : so.tp;

    const lot = state.riskPct > 0 ? computeLotForSl(sPr, state.riskPct, ePr) : (parseFloat(document.getElementById('trLot').value) || 0.01);
    if (state.riskPct > 0) {
      document.getElementById('trLot').value = lot.toFixed(2);
      const qbLot = document.getElementById('qbLot');
      if (qbLot) qbLot.value = lot.toFixed(2);
    }
    const riskDist = Math.abs(ePr - sPr);
    const rewDist = Math.abs(tPr - ePr);
    const rrTxt = riskDist > 0.05 ? `1:${(rewDist / riskDist).toFixed(1)}` : '-';
    const riskUsd = riskDist * lot * 100.0;
    const rewUsd = rewDist * lot * 100.0;

    // Shaded Risk (Red) & Reward (Green) RR Measurement Box
    const yE = yOf(ePr), yS = yOf(sPr), yT = yOf(tPr);
    const boxX1 = Math.max(0, PW - 220), boxW = PW - boxX1;
    ctx.save();
    ctx.fillStyle = 'rgba(239, 68, 68, 0.12)';
    ctx.fillRect(boxX1, Math.min(yE, yS), boxW, Math.abs(yS - yE));
    ctx.fillStyle = 'rgba(16, 185, 129, 0.12)';
    ctx.fillRect(boxX1, Math.min(yE, yT), boxW, Math.abs(yT - yE));
    ctx.restore();

    drawPillLine(
      ePr, '#38bdf8', '#0c4a6e',
      `${so.side} ${lot.toFixed(2)} @ ${ePr.toFixed(2)}${isLim ? ' ↕' : ''}`,
      isLim ? { ticket: -888, is_order: true, field: 'staged_entry', price: ePr } : null,
      { ticket: -888, is_order: false },
      null
    );
    drawPillLine(
      sPr, '#f87171', '#7f1d1d',
      `SL ${sPr.toFixed(2)} (-$${riskUsd.toFixed(2)}${state.riskPct > 0 ? ' | ' + state.riskPct + '%' : ''}) ↕`,
      { ticket: -888, is_order: false, field: 'staged_sl', price: sPr },
      null,
      null
    );
    drawPillLine(
      tPr, '#34d399', '#065f46',
      `TP ${tPr.toFixed(2)} (+$${rewUsd.toFixed(2)} | RR ${rrTxt}) ↕`,
      { ticket: -888, is_order: false, field: 'staged_tp', price: tPr },
      null,
      null
    );
    const sumEl = document.getElementById('stagedSummaryTxt');
    if (sumEl) sumEl.innerText = `${so.side} | Lot ${lot.toFixed(2)} | SL ${sPr.toFixed(2)} | TP ${tPr.toFixed(2)} | RR ${rrTxt}`;
  } else {
    // Pre-order standalone PLAN SL line
    const planSlVal = (state.dragTrade && state.dragTrade.field === 'plan_sl') ? state.dragTrade.price : state.planSl;
    if (planSlVal > 0) {
      const lot = state.riskPct > 0 ? computeLotForSl(planSlVal, state.riskPct) : (parseFloat(document.getElementById('trLot').value) || 0.01);
      if (state.riskPct > 0) {
        document.getElementById('trLot').value = lot.toFixed(2);
        const qbLot = document.getElementById('qbLot');
        if (qbLot) qbLot.value = lot.toFixed(2);
      }
      const riskUsd = Math.abs(curLast - planSlVal) * lot * 100.0;
      const pctTag = state.riskPct > 0 ? ` | Risk ${state.riskPct}% -> Lot ${lot.toFixed(2)}` : ` (-$${riskUsd.toFixed(2)})`;
      drawPillLine(
        planSlVal, '#f59e0b', '#78350f',
        `PLAN SL ${planSlVal.toFixed(2)}${pctTag} ↕`,
        { ticket: -999, is_order: false, field: 'plan_sl', price: planSlVal },
        { ticket: -999, is_order: false, isPlanSl: true },
        null
      );
    }
  }

  // Update Quick Buy/Sell bar prices
  const qbBid = document.getElementById('qbBid');
  const qbAsk = document.getElementById('qbAsk');
  if (qbBid && qbAsk) {
    const bidP = (!state.replay.active && state.mt5Acc.bid) ? state.mt5Acc.bid : curLast;
    const askP = (!state.replay.active && state.mt5Acc.ask) ? state.mt5Acc.ask : curLast;
    qbBid.innerText = Number(bidP).toFixed(2);
    qbAsk.innerText = Number(askP).toFixed(2);
  }

  // 7b. Aggressive Delta Spike Callouts on main chart (gated by spots layer)
  if (state.layers.spots) {
    let maxBarAbsD = 1;
    for (let i = s; i < e; i++) maxBarAbsD = Math.max(maxBarAbsD, Math.abs(candles[i].delta));
    for (let i = s; i < e; i++) {
      const c = candles[i];
      if (Math.abs(c.delta) < maxBarAbsD * 0.45 || Math.abs(c.delta) < 30) continue;
      const x = xOf(i);
      const up = c.delta > 0;
      const yt = up ? Math.max(14, yOf(c.high) - 8) : Math.min(CH - 6, yOf(c.low) + 14);
      ctx.fillStyle = up ? '#22c55e' : '#ef4444';
      ctx.font = 'bold 11px Consolas';
      ctx.textAlign = 'center';
      ctx.fillText((up ? '+' : '') + c.delta, x, yt);
    }
    ctx.textAlign = 'left';
  }

  // 7c. TradingView Current Price Line & Colored Right-Axis Tag
  const lastCandle = candles[candles.length - 1];
  if (lastCandle && lastCandle.close >= lo && lastCandle.close <= hi) {
    const yNow = Math.round(yOf(lastCandle.close)) + 0.5;
    const isNowBull = lastCandle.close >= lastCandle.open;
    const nowCol = isNowBull ? '#089981' : '#f23645';
    ctx.save();
    ctx.strokeStyle = nowCol;
    ctx.lineWidth = 1;
    ctx.setLineDash([2, 2]);
    ctx.beginPath(); ctx.moveTo(0, yNow); ctx.lineTo(PW, yNow); ctx.stroke();
    ctx.setLineDash([]);
    const tfSecMap = { M1: 60, M5: 300, M15: 900, M30: 1800, H1: 3600, H4: 14400, D1: 86400 };
    const tfSec = tfSecMap[state.tf] || 300;
    const remSec = tfSec - (Math.floor(Date.now() / 1000) % tfSec);
    const hrs = Math.floor(remSec / 3600);
    const mins = Math.floor((remSec % 3600) / 60);
    const secs = remSec % 60;
    const pad2 = n => (n < 10 ? '0' + n : '' + n);
    const cdTxt = hrs > 0 ? `${pad2(hrs)}:${pad2(mins)}:${pad2(secs)}` : `${pad2(mins)}:${pad2(secs)}`;
    const boxY = Math.max(0, Math.min(CH - 30, yNow - 10));
    ctx.fillStyle = nowCol;
    ctx.fillRect(PW, boxY, R_AXIS, 30);
    ctx.fillStyle = '#ffffff';
    ctx.font = 'bold 11px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif';
    ctx.fillText(lastCandle.close.toFixed(2), PW + 5, boxY + 12);
    ctx.fillStyle = 'rgba(255,255,255,0.92)';
    ctx.font = '10px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif';
    ctx.fillText(cdTxt, PW + 5, boxY + 25);
    ctx.restore();
  }

  // 8. TradingView Crosshair (Synced across Main Chart + Indicator Sub-Pane)
  if (state.mouseX >= 0 && state.mouseX < PW) {
    const cx = Math.round(state.mouseX) + 0.5;
    ctx.strokeStyle = '#758696';
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 4]);
    ctx.beginPath(); ctx.moveTo(cx, 0); ctx.lineTo(cx, CH); ctx.stroke();
    if (state.mouseY >= 0 && state.mouseY < CH) {
      const cy = Math.round(state.mouseY) + 0.5;
      ctx.beginPath(); ctx.moveTo(0, cy); ctx.lineTo(PW, cy); ctx.stroke();
    }
    ctx.setLineDash([]);

    const ci = Math.min(candles.length - 1, Math.max(0, Math.round(idxOf(state.mouseX))));
    const mc = candles[ci];
    if (mc) {
      const mcCol = mc.close >= mc.open ? '#089981' : '#f23645';
      const chg = mc.close - mc.open;
      const chgPct = mc.open ? (chg / mc.open * 100) : 0;
      document.getElementById('ohlcHud').innerHTML =
        `<span style="font-weight:700;color:#d1d4dc;">${state.bundle.symbol || 'XAUUSDm'} · ${state.tf}</span>` +
        ` <span style="color:#787b86;">${mc.label}</span>` +
        ` &nbsp;O<span style="color:${mcCol};">${mc.open.toFixed(2)}</span>` +
        ` H<span style="color:${mcCol};">${mc.high.toFixed(2)}</span>` +
        ` L<span style="color:${mcCol};">${mc.low.toFixed(2)}</span>` +
        ` C<span style="color:${mcCol};">${mc.close.toFixed(2)}</span>` +
        ` <span style="color:${mcCol};">${chg >= 0 ? '+' : ''}${chg.toFixed(2)} (${chgPct >= 0 ? '+' : ''}${chgPct.toFixed(2)}%)</span>` +
        ` <span style="color:#787b86;">Vol ${mc.vol}</span>`;
      ctx.fillStyle = '#363a45';
      ctx.fillRect(state.mouseX - 36, CH + 2, 72, 18);
      ctx.fillStyle = '#d1d4dc';
      ctx.font = 'bold 10px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(mc.label, state.mouseX, CH + 14);
      ctx.textAlign = 'left';
    }
    if (state.mouseY >= 0 && state.mouseY < CH) {
      const mp = pOf(state.mouseY);
      ctx.fillStyle = '#363a45';
      ctx.fillRect(PW, state.mouseY - 9, R_AXIS, 18);
      ctx.fillStyle = '#d1d4dc';
      ctx.font = 'bold 11px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif';
      ctx.fillText(mp.toFixed(2), PW + 5, state.mouseY + 4);
    }
    // Replay Scissor Cut-Line Preview
    if (state.replay.active && state.replay.cutMode) {
      ctx.save();
      ctx.strokeStyle = '#fbbf24';
      ctx.lineWidth = 1.8;
      ctx.setLineDash([6, 4]);
      ctx.beginPath(); ctx.moveTo(cx, 0); ctx.lineTo(cx, CH); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = 'rgba(245, 158, 11, 0.14)';
      ctx.fillRect(cx, 0, Math.max(0, PW - cx), CH);
      ctx.font = 'bold 11px Inter, Segoe UI, sans-serif';
      const cutTxt = '✂ คลิกเพื่อตัดกราฟเริ่ม Replay ตรงแท่งนี้';
      const cw = ctx.measureText(cutTxt).width + 14;
      const cbx = Math.min(PW - cw - 6, Math.max(6, cx + 8));
      ctx.fillStyle = '#f59e0b';
      ctx.fillRect(cbx, 14, cw, 20);
      ctx.fillStyle = '#090d16';
      ctx.fillText(cutTxt, cbx + 7, 28);
      ctx.restore();
    }
    if (state.sigHandles && state.sigHandles.length > 0 && state.mouseY >= 0 && state.mouseY < CH) {
      const hit = state.sigHandles.find(h => Math.hypot(h.x - state.mouseX, h.y - state.mouseY) <= 14);
      if (hit) {
        const sg = hit.sg;
        const lines = [
          `${hit.isBuy ? 'BUY' : 'SELL'} | ${sg.signal_tier || 'SIGNAL'}`,
          `${sg.signal_name || ''}`,
        ];
        if (Array.isArray(sg.tags) && sg.tags.length) lines.push(sg.tags.slice(0, 4).join(', '));
        if (sg.exit_plan) {
          lines.push(`SL ${sg.exit_plan.sl_price} | TP1 ${sg.exit_plan.tp1_price} | TP2 ${sg.exit_plan.tp2_target_4atr}`);
        }
        ctx.save();
        ctx.font = '11px Segoe UI';
        const tw = Math.max(...lines.map(l => ctx.measureText(l).width)) + 16;
        const th = lines.length * 16 + 10;
        const tx = Math.min(PW - tw - 8, Math.max(8, hit.x + 12));
        const ty = Math.min(CH - th - 8, Math.max(8, hit.y - th / 2));
        ctx.fillStyle = 'rgba(15, 23, 42, 0.94)';
        ctx.strokeStyle = hit.isBuy ? '#089981' : '#f23645';
        ctx.lineWidth = 1.2;
        ctx.fillRect(tx, ty, tw, th);
        ctx.strokeRect(tx, ty, tw, th);
        lines.forEach((l, li) => {
          ctx.fillStyle = li === 0 ? (hit.isBuy ? '#34d399' : '#f87171') : '#e2e8f0';
          ctx.fillText(l, tx + 8, ty + 16 + li * 16);
        });
        ctx.restore();
      }
    }
  }

  // 9. Bottom Sub-Panel (Delta Histogram OR MACD Leader [LazyBear])
  const subInfoEl = document.getElementById('subHdrInfo');
  if (state.subHidden || deltaC.height <= 0) return;
  const DH = deltaC.height;
  const midY = DH * 0.50;

  if (state.subMode === 'wtpro') {
    const wcfg = state.wtProCfg || {};
    const wt = calcWaveTrendPro(candles, wcfg);
    if (wt) {
      let maxAbsW = Math.max(100, Math.abs(wt.obExt), Math.abs(wt.osExt));
      for (let i = Math.max(0, s); i < e; i++) {
        if (isFinite(wt.wt1[i])) maxAbsW = Math.max(maxAbsW, Math.abs(wt.wt1[i]));
      }
      const yWt = v => midY - (v / maxAbsW) * (DH * 0.44) * state.subYZoom;

      // OB / OS Zone fills & lines
      dctx.save();
      dctx.beginPath(); dctx.rect(0, 0, PW, DH); dctx.clip();
      const yOB = yWt(wt.obLvl), yOBx = yWt(wt.obExt);
      const yOS = yWt(wt.osLvl), yOSx = yWt(wt.osExt);
      dctx.fillStyle = 'rgba(255,23,68,0.12)';
      dctx.fillRect(0, yOBx, PW, Math.max(1, yOB - yOBx));
      dctx.fillStyle = 'rgba(0,230,118,0.12)';
      dctx.fillRect(0, yOS, PW, Math.max(1, yOSx - yOS));
      const drawH = (y, col, dash) => {
        dctx.strokeStyle = col; dctx.lineWidth = 1; dctx.setLineDash(dash);
        dctx.beginPath(); dctx.moveTo(0, y); dctx.lineTo(PW, y); dctx.stroke();
      };
      drawH(yOB, 'rgba(255,23,68,0.45)', [4, 3]);
      drawH(yOS, 'rgba(0,230,118,0.45)', [4, 3]);
      drawH(midY, 'rgba(255,255,255,0.28)', []);
      dctx.setLineDash([]);

      // Optional SQZMOM Histogram scaled onto WT pane
      if (wcfg.showSqzHist !== false) {
        let maxSq = 1e-6;
        for (let i = Math.max(0, s); i < e; i++) maxSq = Math.max(maxSq, Math.abs(wt.sqz.sqzVal[i] || 0));
        const sqScale = (maxAbsW * 0.65) / maxSq;
        for (let i = Math.max(0, s); i < e; i++) {
          const sv = wt.sqz.sqzVal[i];
          const prevSv = i > 0 ? wt.sqz.sqzVal[i - 1] : sv;
          dctx.fillStyle = sv >= 0
            ? (sv >= prevSv ? 'rgba(8,153,129,0.28)' : 'rgba(8,153,129,0.14)')
            : (sv <= prevSv ? 'rgba(242,54,69,0.28)' : 'rgba(242,54,69,0.14)');
          const x = xOf(i), yv = yWt(sv * sqScale);
          dctx.fillRect(x - bodyW / 2, Math.min(midY, yv), bodyW, Math.max(1.5, Math.abs(yv - midY)));
        }
      }

      // WT Momentum Histogram (wt1 - wt2)
      if (wcfg.showMomHist !== false) {
        for (let i = Math.max(0, s); i < e; i++) {
          const hv = wt.hist[i], phv = i > 0 ? wt.hist[i - 1] : hv;
          dctx.fillStyle = hv >= 0
            ? (hv > phv ? 'rgba(0,230,118,0.55)' : 'rgba(0,230,118,0.22)')
            : (hv < phv ? 'rgba(255,23,68,0.55)' : 'rgba(255,23,68,0.22)');
          const x = xOf(i), yv = yWt(hv);
          dctx.fillRect(x - bodyW * 0.32, Math.min(midY, yv), Math.max(1.5, bodyW * 0.64), Math.max(1, Math.abs(yv - midY)));
        }
      }

      // Wave 2 (wt2)
      dctx.strokeStyle = wcfg.wt2Col || '#cbd5e1';
      dctx.lineWidth = wcfg.wt2W || 1.2;
      dctx.beginPath();
      let st2 = false;
      for (let i = Math.max(0, s); i < e; i++) {
        if (wt.wt2[i] === null) continue;
        const x = xOf(i), y = yWt(wt.wt2[i]);
        if (!st2) { dctx.moveTo(x, y); st2 = true; } else dctx.lineTo(x, y);
      }
      dctx.stroke();

      // Wave 1 (wt1) colored by wt1 >= wt2
      dctx.lineWidth = wcfg.wt1W || 2.0;
      for (let i = Math.max(1, s + 1); i < e; i++) {
        const w0 = wt.wt1[i - 1], w1 = wt.wt1[i], w2 = wt.wt2[i];
        dctx.strokeStyle = (w2 === null || w1 >= w2) ? (wcfg.wtBullCol || '#00E676') : (wcfg.wtBearCol || '#FF1744');
        dctx.beginPath(); dctx.moveTo(xOf(i - 1), yWt(w0)); dctx.lineTo(xOf(i), yWt(w1)); dctx.stroke();
      }

      // Divergence lines in WT pane
      if (wcfg.showDiv !== false) {
        wt.divLines.forEach(dl => {
          if (dl.x2 < s || dl.x1 >= e) return;
          dctx.strokeStyle = dl.bull ? (wcfg.divBullCol || '#00E676') : (wcfg.divBearCol || '#FF1744');
          dctx.lineWidth = dl.hid ? Math.max(0.8, (wcfg.divW || 2.0) * 0.65) : (wcfg.divW || 2.0);
          dctx.setLineDash(dl.hid ? [4, 3] : []);
          dctx.beginPath(); dctx.moveTo(xOf(dl.x1), yWt(dl.w1)); dctx.lineTo(xOf(dl.x2), yWt(dl.w2)); dctx.stroke();
        });
        dctx.setLineDash([]);
      }

      // Pane signal dots
      wt.signals.forEach(sg => {
        if (sg.idx < s || sg.idx >= e) return;
        if (sg.kind === 'EARLY_BUY' || sg.kind === 'EARLY_SELL') return;
        const isB = sg.kind === 'BUY' || sg.kind === 'STRONG_BUY';
        dctx.fillStyle = isB ? (wcfg.wtBullCol || '#00E676') : (wcfg.wtBearCol || '#FF1744');
        dctx.beginPath();
        dctx.arc(xOf(sg.idx), yWt(sg.wt2Val), 3.0, 0, Math.PI * 2);
        dctx.fill();
      });

      // High-Contrast Squeeze Dots on Zero Line
      if (wcfg.showSqzDots !== false) {
        const dScale = Math.max(0.5, wcfg.sqzDotSize || 1.0);
        const dotOnR = Math.max(2.0, Math.min(3.2, bodyW * 0.27)) * dScale;
        const dotOffR = Math.max(1.1, Math.min(1.8, bodyW * 0.16)) * dScale;
        for (let i = Math.max(0, s); i < e; i++) {
          const x = xOf(i);
          dctx.beginPath();
          dctx.arc(x, midY, wt.sqz.sqzOn[i] ? dotOnR : dotOffR, 0, Math.PI * 2);
          if (wt.sqz.sqzOn[i]) { dctx.fillStyle = wcfg.sqzOnCol || '#22d3ee'; dctx.fill(); }
          else if (wt.sqz.sqzOff[i]) { dctx.fillStyle = wcfg.sqzOffCol || '#94a3b8'; dctx.fill(); }
          else { dctx.fillStyle = '#3b82f6'; dctx.fill(); }
        }
      }
      dctx.restore();

      const refIdx = (state.hoverIdx !== null && state.hoverIdx >= 0 && state.hoverIdx < candles.length)
        ? state.hoverIdx : candles.length - 1;
      const sqTxt = wt.sqz.sqzOn[refIdx] ? 'SQZ: ON (จุดฟ้า)' : (wt.sqz.sqzOff[refIdx] ? 'SQZ: OFF (จุดเทา)' : 'SQZ: NEUT');
      if (subInfoEl) {
        const w1 = wt.wt1[refIdx], w2 = wt.wt2[refIdx];
        subInfoEl.textContent = `WT Pro (${wcfg.chLen||10},${wcfg.avgLen||21},${wcfg.sigLen||4})  WT1: ${isFinite(w1)?w1.toFixed(1):'-'} | WT2: ${w2!==null?w2.toFixed(1):'-'} | Mom: ${wt.momStr[refIdx].toFixed(0)}% | Score B:${wt.buyScoreArr[refIdx]}/5 S:${wt.sellScoreArr[refIdx]}/5  [${sqTxt}]`;
      }
      dctx.fillStyle = '#787b86';
      dctx.font = '10px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif';
      const scaleTop = maxAbsW / state.subYZoom;
      dctx.fillText(scaleTop.toFixed(0), PW + 8, 14);
      dctx.fillText('0', PW + 8, midY + 3);
      dctx.fillText((-scaleTop).toFixed(0), PW + 8, DH - 4);
    }
  } else if (state.subMode === 'mars60') {
    const nLen = candles.length;
    const winN = 10;
    const atrArr = new Float64Array(nLen);
    let trRoll = 0;
    for (let i = 0; i < nLen; i++) {
      const tr = i === 0 ? (candles[0].high - candles[0].low)
        : Math.max(
            candles[i].high - candles[i].low,
            Math.abs(candles[i].high - candles[i - 1].close),
            Math.abs(candles[i].low - candles[i - 1].close)
          );
      trRoll += tr;
      if (i >= 14) {
        const oldTr = i === 14 ? (candles[0].high - candles[0].low)
          : Math.max(
              candles[i - 14].high - candles[i - 14].low,
              Math.abs(candles[i - 14].high - candles[i - 15].close),
              Math.abs(candles[i - 14].low - candles[i - 15].close)
            );
        trRoll -= oldTr;
      }
      atrArr[i] = Math.max(1e-4, trRoll / Math.min(i + 1, 14));
    }

    const rawSc = new Float64Array(nLen);
    const smSc = new Float64Array(nLen);
    const histArr = new Float64Array(nLen);
    const impArr = new Float64Array(nLen);
    for (let i = 0; i < nLen; i++) {
      const wLo = Math.max(0, i - winN);
      const curAtr = atrArr[i];
      let wSum = 0, wBodyAtr = 0, wStepAtr = 0, wDirSign = 0;
      for (let k = wLo; k <= i; k++) {
        const wk = (k - wLo + 1); // Triangular fade-in weights (eliminates c0 anchor cliff)
        const ck = candles[k];
        const body = ck.close - ck.open;
        const effRng = Math.max(0.35 * curAtr, ck.high - ck.low);
        wBodyAtr += wk * (body / curAtr);
        const step = k > 0 ? (ck.close - candles[k - 1].close) : body;
        wStepAtr += wk * (step / curAtr);
        wDirSign += wk * (body / effRng);
        wSum += wk;
      }
      const avgImpulseAtr = (0.55 * wStepAtr + 0.45 * wBodyAtr) / Math.max(1, wSum);
      const dirEff = wDirSign / Math.max(1, wSum);
      const consistency = Math.abs(dirEff);
      const drive = (0.62 * avgImpulseAtr + 0.38 * dirEff) * (0.75 + 0.45 * consistency);
      const scaled = (drive / (1.0 + 0.32 * Math.abs(drive))) * 96.0;
      rawSc[i] = Math.max(-98, Math.min(98, scaled));
      histArr[i] = Math.max(-98, Math.min(98, dirEff * Math.min(1.25, 0.55 + 0.75 * Math.abs(avgImpulseAtr)) * 90.0));
      impArr[i] = avgImpulseAtr;
      // Causal 3-bar WMA [0.18, 0.30, 0.52] (no flat-top median plateaus)
      if (i >= 2) smSc[i] = 0.18 * rawSc[i - 2] + 0.30 * rawSc[i - 1] + 0.52 * rawSc[i];
      else if (i === 1) smSc[i] = 0.35 * rawSc[0] + 0.65 * rawSc[1];
      else smSc[i] = rawSc[0];
    }

    const midY = DH * 0.5;
    const yOfM = v => midY - (Math.max(-100, Math.min(100, v)) / 105.0) * (DH * 0.45) * state.subYZoom;
    // Noise Zone (-30..+30)
    dctx.fillStyle = 'rgba(100, 116, 139, 0.16)';
    const yTop30 = yOfM(30), yBot30 = yOfM(-30);
    dctx.fillRect(0, yTop30, PW, yBot30 - yTop30);
    // +90 / +65 / 0 / -65 / -90 lines
    [[90, 'rgba(16,185,129,0.22)', [2,4]], [65, '#10b981', [4,4]], [0, '#475569', []], [-65, '#ef4444', [4,4]], [-90, 'rgba(239,68,68,0.22)', [2,4]]].forEach(([lvl, col, dash]) => {
      dctx.save(); dctx.strokeStyle = col; dctx.lineWidth = 1; dctx.setLineDash(dash);
      const yy = yOfM(lvl); dctx.beginPath(); dctx.moveTo(0, yy); dctx.lineTo(PW, yy); dctx.stroke();
      dctx.restore();
    });
    const bw = Math.max(1.5, Math.min(8, colW * 0.6));
    // Aligned Histogram per candle (brighter on strong >|65| impulse)
    for (let i = Math.max(0, s); i < e; i++) {
      const xx = xOf(i), hv = histArr[i], yh = yOfM(hv);
      const isPunch = Math.abs(smSc[i]) >= 65;
      dctx.fillStyle = hv >= 0
        ? (isPunch ? 'rgba(16, 185, 129, 0.52)' : 'rgba(16, 185, 129, 0.30)')
        : (isPunch ? 'rgba(239, 68, 68, 0.52)' : 'rgba(239, 68, 68, 0.30)');
      dctx.fillRect(xx - bw * 0.5, Math.min(midY, yh), bw, Math.abs(yh - midY));
    }
    // Aligned MARS-60 v2 Core Line per candle
    dctx.strokeStyle = '#38bdf8'; dctx.lineWidth = 2.1;
    dctx.beginPath();
    let started = false;
    for (let i = Math.max(0, s); i < e; i++) {
      const xx = xOf(i), yy = yOfM(smSc[i]);
      if (!started) { dctx.moveTo(xx, yy); started = true; } else dctx.lineTo(xx, yy);
    }
    dctx.stroke();

    const refIdx = (state.hoverIdx !== null && state.hoverIdx >= 0 && state.hoverIdx < nLen)
      ? state.hoverIdx : Math.max(0, nLen - 1);
    const barSc = nLen > 0 ? smSc[refIdx] : 0;
    const barImp = nLen > 0 ? impArr[refIdx] : 0;
    // Live 1s MARS-60 v2 Status Badge (top-left)
    const m60 = (state.bundle && state.bundle.mars60) ? state.bundle.mars60 : null;
    const st = (m60 && m60.ok) ? m60.status : (barSc >= 65 ? 'PASS_BUY' : (barSc <= -65 ? 'PASS_SELL' : 'WAIT'));
    const sc = (m60 && m60.ok) ? Number(m60.score || 0).toFixed(1) : barSc.toFixed(1);
    const ent = (m60 && m60.ok) ? Number(m60.entropy || 1).toFixed(2) : '—';
    const spR = (m60 && m60.ok) ? Number(m60.spread_ratio || 1).toFixed(2) : '1.00';
    const stCol = st === 'PASS_BUY' ? '#10b981' : (st === 'PASS_SELL' ? '#ef4444' : (st === 'REJECT' ? '#f97316' : '#94a3b8'));
    dctx.fillStyle = stCol; dctx.font = 'bold 12px monospace';
    dctx.fillText(`MARS-60 v2: Bar ${barSc.toFixed(1)} (${barImp >= 0 ? '+' : ''}${barImp.toFixed(2)}ATR) | 1s:${sc} [${st}] · Ent:${ent} · Sp:${spR}x`, 10, 16);
    if (subInfoEl) {
      subInfoEl.textContent = `MARS-60 v2.0 (Zero-Cliff ATR Impulse)  Bar: ${barSc.toFixed(1)} | Imp: ${barImp >= 0 ? '+' : ''}${barImp.toFixed(2)} ATR | 1s Live: ${sc} [${st}]`;
    }
    dctx.fillStyle = '#64748b'; dctx.font = '10px monospace';
    dctx.fillText('+90', PW + 8, yOfM(90) + 3);
    dctx.fillStyle = '#10b981'; dctx.fillText('+65', PW + 8, yOfM(65) + 3);
    dctx.fillStyle = '#94a3b8'; dctx.fillText('  0', PW + 8, midY + 3);
    dctx.fillStyle = '#ef4444'; dctx.fillText('-65', PW + 8, yOfM(-65) + 3);
    dctx.fillStyle = '#64748b'; dctx.fillText('-90', PW + 8, yOfM(-90) + 3);
  } else if (state.subMode === 'impmacd') {
    const nLen = candles.length;
    const lenMA = 34, lenSig = 9;
    const hlc3 = candles.map(c => (c.high + c.low + c.close) / 3.0);
    const smmaArr = (arr, len) => {
      const out = new Float64Array(arr.length);
      out[0] = arr[0];
      for (let i = 1; i < arr.length; i++) out[i] = (out[i-1] * (len - 1) + arr[i]) / len;
      return out;
    };
    const hiS = smmaArr(candles.map(c => c.high), lenMA);
    const loS = smmaArr(candles.map(c => c.low), lenMA);
    const e1 = calcEMA(hlc3, lenMA);
    const e2 = calcEMA(e1, lenMA);
    const md = new Float64Array(nLen);
    for (let i = 0; i < nLen; i++) {
      const mi = 2 * e1[i] - e2[i];
      md[i] = mi > hiS[i] ? (mi - hiS[i]) : (mi < loS[i] ? (mi - loS[i]) : 0);
    }
    const sb = new Float64Array(nLen);
    let sSum = 0;
    for (let i = 0; i < nLen; i++) {
      sSum += md[i];
      if (i >= lenSig) sSum -= md[i - lenSig];
      sb[i] = sSum / Math.min(i + 1, lenSig);
    }
    let maxAbsI = 0.05;
    for (let i = Math.max(0, s); i < e; i++) {
      maxAbsI = Math.max(maxAbsI, Math.abs(md[i]), Math.abs(sb[i]));
    }
    const midY = DH * 0.5;
    const yOfI = v => midY - (v / maxAbsI) * (DH * 0.42) * state.subYZoom;
    dctx.strokeStyle = '#363a45'; dctx.lineWidth = 1;
    dctx.beginPath(); dctx.moveTo(0, midY); dctx.lineTo(PW, midY); dctx.stroke();

    // Histogram md (4-color LazyBear style: lime/green above, red/orange below)
    const bw = Math.max(2, colW * 0.68);
    for (let i = Math.max(0, s); i < e; i++) {
      const x = xOf(i), v = md[i], yv = yOfI(v);
      const isUp = candles[i].close >= candles[i].open;
      dctx.fillStyle = v > 0 ? (v >= (md[i-1]||0) ? '#22c55e' : '#15803d') : (v < 0 ? (v <= (md[i-1]||0) ? '#ef4444' : '#f97316') : '#475569');
      dctx.fillRect(x - bw / 2, Math.min(midY, yv), bw, Math.max(1.5, Math.abs(yv - midY)));
    }
    // Signal line sb
    dctx.strokeStyle = '#facc15'; dctx.lineWidth = 1.6;
    dctx.beginPath();
    for (let i = Math.max(0, s); i < e; i++) {
      const x = xOf(i), y = yOfI(sb[i]);
      if (i === Math.max(0, s)) dctx.moveTo(x, y); else dctx.lineTo(x, y);
    }
    dctx.stroke();

    const refIdx = Math.min(nLen - 1, Math.max(0, e - 1));
    const subInfoEl = document.getElementById('subHdrInfo');
    if (subInfoEl) {
      const vMd = md[refIdx], vSb = sb[refIdx];
      const stTxt = vMd === 0 ? '⏸ DEAD CHOP (0)' : (vMd > vSb ? '🟢 IMPULSE UP' : '🔴 IMPULSE DN');
      subInfoEl.textContent = `Impulse MACD (34,9) MD: ${vMd.toFixed(2)} | Sig: ${vSb.toFixed(2)} [${stTxt}]`;
    }
    dctx.fillStyle = '#787b86';
    dctx.font = '10px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif';
    const scT = maxAbsI / state.subYZoom;
    dctx.fillText(scT.toFixed(1), PW + 8, 14);
    dctx.fillText('0', PW + 8, midY + 3);
    dctx.fillText((-scT).toFixed(1), PW + 8, DH - 4);
  } else if (state.subMode === 'macdl') {
    const cfg = state.macdlCfg || { short: 8, long: 21, sig: 5, sqzCoupled: true, showMACD: false, showSignal: false };
    const useCoupled = cfg.sqzCoupled !== false;
    const kcLen = (state.tf === 'M15') ? 14 : 20;
    const ml = calcMACDLeader(closesArr, cfg.short, cfg.long, cfg.sig);
    const sqz = calcSqueezeState(candles, 20, 2.0, kcLen, 1.5);
    const mlVals = useCoupled ? ml.macdl.map((v, i) => v * sqz.sqzWeight[i]) : ml.macdl;
    const mlSig = calcEMA(mlVals, cfg.sig);
    let maxAbsM = 1e-6;
    for (let i = Math.max(0, s); i < e; i++) {
      if (isFinite(sqz.sqzVal[i])) maxAbsM = Math.max(maxAbsM, Math.abs(sqz.sqzVal[i]));
      if (isFinite(mlVals[i])) maxAbsM = Math.max(maxAbsM, Math.abs(mlVals[i]));
      if (isFinite(mlSig[i])) maxAbsM = Math.max(maxAbsM, Math.abs(mlSig[i]));
      if (cfg.showMACD && isFinite(ml.macd[i])) maxAbsM = Math.max(maxAbsM, Math.abs(ml.macd[i]));
      if (cfg.showSignal && ml.signal[i] !== null && isFinite(ml.signal[i])) maxAbsM = Math.max(maxAbsM, Math.abs(ml.signal[i]));
    }
    const ySub = v => midY - (v / maxAbsM) * (DH * 0.42) * state.subYZoom;

    // hline(0)
    dctx.strokeStyle = 'rgba(255,255,255,0.28)';
    dctx.lineWidth = 1;
    dctx.beginPath(); dctx.moveTo(0, midY); dctx.lineTo(PW, midY); dctx.stroke();

    const drawSubLine = (arr, color, lw) => {
      dctx.save();
      dctx.beginPath();
      dctx.rect(0, 0, PW, DH);
      dctx.clip();
      dctx.strokeStyle = color;
      dctx.lineWidth = lw;
      dctx.beginPath();
      let started = false;
      for (let i = Math.max(0, s); i < e; i++) {
        const val = arr[i];
        if (val === null || val === undefined || !isFinite(val)) continue;
        const x = xOf(i), y = ySub(val);
        if (!started) { dctx.moveTo(x, y); started = true; } else { dctx.lineTo(x, y); }
      }
      dctx.stroke();
      dctx.restore();
    };

    // 1) Draw SQZMOM Histogram around 0 (matches Pine Script histColor)
    dctx.save();
    dctx.beginPath();
    dctx.rect(0, 0, PW, DH);
    dctx.clip();
    for (let i = Math.max(0, s); i < e; i++) {
      const val = sqz.sqzVal[i];
      if (val === null || val === undefined || !isFinite(val)) continue;
      const prevVal = i > 0 && isFinite(sqz.sqzVal[i - 1]) ? sqz.sqzVal[i - 1] : val;
      const rising = val > prevVal;
      const falling = val < prevVal;
      dctx.fillStyle = val > 0
        ? (rising ? 'rgba(8,153,129,0.55)' : 'rgba(8,153,129,0.25)')
        : (falling ? 'rgba(242,54,69,0.55)' : 'rgba(242,54,69,0.25)');
      const x = xOf(i);
      const bh = Math.abs((val / maxAbsM) * (DH * 0.42) * state.subYZoom);
      dctx.fillRect(x - bodyW / 2, val >= 0 ? midY - bh : midY, bodyW, Math.max(1.5, bh));
    }

    // 2) Draw Coupled Signal Line (Orange #ff9800)
    dctx.strokeStyle = 'rgba(255,152,0,0.85)';
    dctx.lineWidth = 1.3;
    dctx.beginPath();
    let sigStarted = false;
    for (let i = Math.max(0, s); i < e; i++) {
      const sv = mlSig[i];
      if (!isFinite(sv)) continue;
      const x = xOf(i), y = ySub(sv);
      if (!sigStarted) { dctx.moveTo(x, y); sigStarted = true; } else { dctx.lineTo(x, y); }
    }
    dctx.stroke();

    // 3) Draw Squeeze-Coupled MACD Leader Line (Gray=SQZ ON, Green=SQZ OFF Rising, Red=SQZ OFF Falling)
    dctx.lineWidth = 2.2;
    for (let i = Math.max(1, s + 1); i < e; i++) {
      const v0 = mlVals[i - 1], v1 = mlVals[i];
      if (!isFinite(v0) || !isFinite(v1)) continue;
      dctx.strokeStyle = sqz.sqzOn[i] ? '#787b86' : (v1 > v0 ? '#089981' : '#f23645');
      dctx.beginPath();
      dctx.moveTo(xOf(i - 1), ySub(v0));
      dctx.lineTo(xOf(i), ySub(v1));
      dctx.stroke();
    }

    // 4) Draw Crisp, High-Contrast Squeeze Dots on Zero Line (Cyan = SQZ ON, Dim Gray = SQZ OFF, Blue = NoSQZ)
    const dotOnR = Math.max(2.0, Math.min(3.0, bodyW * 0.27));
    const dotOffR = Math.max(1.1, Math.min(1.8, bodyW * 0.16));
    for (let i = Math.max(0, s); i < e; i++) {
      const x = xOf(i);
      const r = sqz.sqzOn[i] ? dotOnR : dotOffR;
      dctx.beginPath();
      dctx.arc(x, midY, r, 0, Math.PI * 2);
      if (sqz.sqzOn[i]) {
        dctx.fillStyle = '#22d3ee';
        dctx.fill();
      } else if (sqz.sqzOff[i]) {
        dctx.fillStyle = 'rgba(148,163,184,0.42)';
        dctx.fill();
      } else {
        dctx.fillStyle = '#3b82f6';
        dctx.fill();
      }
    }
    dctx.restore();

    if (cfg.showMACD) drawSubLine(ml.macd, '#22c55e', 1.4);
    if (cfg.showSignal) drawSubLine(ml.signal, '#ef4444', 1.4);

    const refIdx = (state.hoverIdx !== null && state.hoverIdx >= 0 && state.hoverIdx < candles.length)
      ? state.hoverIdx : candles.length - 1;
    const vL = mlVals[refIdx], vSq = sqz.sqzVal[refIdx], vM = ml.macd[refIdx], vS = mlSig[refIdx];
    const sqzTxt = sqz.sqzOn[refIdx] ? 'SQZ: ON (จุดฟ้า)' : (sqz.sqzOff[refIdx] ? 'SQZ: OFF (จุดเทา)' : 'SQZ: NEUT');
    if (subInfoEl && isFinite(vL)) {
      let txt = `(${cfg.short},${cfg.long},${cfg.sig}|KC:${kcLen})  MACDL: ${vL.toFixed(3)} | Sig: ${isFinite(vS)?vS.toFixed(3):'-'} | SQZ: ${isFinite(vSq)?vSq.toFixed(2):'-'}  [${sqzTxt}]`;
      if (cfg.showMACD && isFinite(vM)) txt += ` | MACD: ${vM.toFixed(3)}`;
      subInfoEl.textContent = txt;
    }

    dctx.fillStyle = '#787b86';
    dctx.font = '10px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif';
    const scaleTop = maxAbsM / state.subYZoom;
    dctx.fillText(scaleTop.toFixed(2), PW + 8, 14);
    dctx.fillText('0', PW + 8, midY + 3);
    dctx.fillText((-scaleTop).toFixed(2), PW + 8, DH - 4);
  } else {
    if (subInfoEl) subInfoEl.textContent = '(Delta / CVD / Vol) — ลากขอบบนปรับขนาดได้';
    let maxAbsD = 1;
    for (let i = Math.max(0, s); i < e; i++) {
      maxAbsD = Math.max(maxAbsD, Math.abs(candles[i].delta));
    }
    dctx.strokeStyle = 'rgba(255,255,255,0.14)';
    dctx.lineWidth = 1;
    dctx.beginPath(); dctx.moveTo(0, midY); dctx.lineTo(PW, midY); dctx.stroke();

    for (let i = Math.max(0, s); i < e; i++) {
      const d = candles[i].delta;
      const x = xOf(i);
      const bh = Math.min(DH * 0.45, (Math.abs(d) / maxAbsD) * (DH * 0.42) * state.subYZoom);
      dctx.fillStyle = d >= 0 ? '#14b8a6' : '#d97706';
      dctx.fillRect(x - bodyW / 2, d >= 0 ? midY - bh : midY, bodyW, Math.max(1.5, bh));
    }
    dctx.fillStyle = '#787b86';
    dctx.font = '10px -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, sans-serif';
    dctx.fillText(String(Math.round(maxAbsD)), PW + 8, 14);
    dctx.fillText('0', PW + 8, midY + 3);
  }
  dctx.strokeStyle = '#2a2e39';
  dctx.beginPath(); dctx.moveTo(Math.round(PW) + 0.5, 0); dctx.lineTo(Math.round(PW) + 0.5, DH); dctx.stroke();

  if (state.mouseX >= 0 && state.mouseX < PW) {
    const cx = Math.round(state.mouseX) + 0.5;
    dctx.save();
    dctx.strokeStyle = '#758696';
    dctx.lineWidth = 1;
    dctx.setLineDash([4, 4]);
    dctx.beginPath(); dctx.moveTo(cx, 0); dctx.lineTo(cx, DH); dctx.stroke();
    if (state.subMouseY >= 0 && state.subMouseY < DH) {
      const sy = Math.round(state.subMouseY) + 0.5;
      dctx.beginPath(); dctx.moveTo(0, sy); dctx.lineTo(PW, sy); dctx.stroke();
    }
    dctx.setLineDash([]);
    dctx.restore();
  }
}

function findDrawingAt(x, y) {
  const { lo, hi } = getPriceBounds();
  const H = mainC.height, PW = mainC.width - 68;
  const CH = H - 22;
  const yOf = p => CH - ((p - lo) / (hi - lo)) * CH;
  const colW = PW / Math.max(8, state.viewCount);
  const xOf = idx => (idx - state.viewStart + 0.5) * colW;
  for (let k = state.drawings.length - 1; k >= 0; k--) {
    const d = state.drawings[k];
    let hit = false;
    if (d.type === 'hline') {
      hit = Math.abs(y - yOf(d.p1)) <= 8;
    } else if (d.type === 'hray') {
      hit = x >= xOf(d.i1) - 6 && Math.abs(y - yOf(d.p1)) <= 8;
    } else if (d.type === 'text') {
      const tx = xOf(d.i1), ty = yOf(d.p1);
      hit = x >= tx - 4 && x <= tx + 160 && y >= ty - 16 && y <= ty + 14;
    } else if (d.type === 'vpfr') {
      const candles = getCandles();
      const fvp = computeProVp(candles, d.i1, d.i2, 16);
      if (fvp) {
        const x1 = Math.min(xOf(fvp.s), xOf(fvp.e)), x2 = Math.max(xOf(fvp.s), xOf(fvp.e), x1 + 60);
        const y1 = yOf(fvp.hi), y2 = yOf(fvp.lo);
        hit = x >= x1 - 6 && x <= x2 + 6 && y >= y1 - 22 && y <= y2 + 10;
      }
    } else if (d.type === 'box' || d.type === 'measure' || d.type === 'longpos' || d.type === 'shortpos') {
      const x1 = Math.min(xOf(d.i1), xOf(d.i2)), x2 = Math.max(xOf(d.i1), xOf(d.i2), x1 + 90);
      const y1 = Math.min(yOf(d.p1), yOf(d.p2)), y2 = Math.max(yOf(d.p1), yOf(d.p2));
      hit = x >= x1 - 6 && x <= x2 + 6 && y >= y1 - 30 && y <= y2 + 30;
    } else {
      const x1 = xOf(d.i1), y1 = yOf(d.p1), x2 = xOf(d.i2), y2 = yOf(d.p2);
      const dx = x2 - x1, dy = y2 - y1, len2 = dx*dx + dy*dy;
      if (len2 > 0) {
        const t = Math.max(0, Math.min(1, ((x - x1)*dx + (y - y1)*dy) / len2));
        const dist = Math.hypot(x - (x1 + t*dx), y - (y1 + t*dy));
        hit = dist <= 10;
      }
    }
    if (hit) return k;
  }
  return -1;
}

function deleteSelectedDrawing() {
  if (state.lockDrawings) return false;
  if (state.selectedDrawing < 0 || state.selectedDrawing >= state.drawings.length) return false;
  state.drawings.splice(state.selectedDrawing, 1);
  state.selectedDrawing = -1;
  localStorage.setItem('mza_drawings', JSON.stringify(state.drawings));
  renderAll();
  return true;
}

function deleteDrawingAt(x, y) {
  if (state.lockDrawings) return false;
  const k = findDrawingAt(x, y);
  if (k < 0) return false;
  state.drawings.splice(k, 1);
  if (state.selectedDrawing === k) state.selectedDrawing = -1;
  else if (state.selectedDrawing > k) state.selectedDrawing -= 1;
  localStorage.setItem('mza_drawings', JSON.stringify(state.drawings));
  renderAll();
  return true;
}

function closeChartMenu() {
  document.getElementById('tvChartMenu').style.display = 'none';
}
window.addEventListener('click', ev => {
  if (!ev.target.closest('#tvChartMenu')) closeChartMenu();
});

async function commitTradeDrag(dt) {
  if (!dt) return;
  const newPr = Math.round(dt.price * 100) / 100;
  if (dt.ticket === -888 && state.stagedOrder) {
    if (dt.field === 'staged_entry') {
      state.stagedOrder.entry = newPr;
      document.getElementById('trLimit').value = newPr.toFixed(2);
    } else if (dt.field === 'staged_sl') {
      state.stagedOrder.sl = newPr;
      document.getElementById('trSl').value = newPr.toFixed(2);
    } else if (dt.field === 'staged_tp') {
      state.stagedOrder.tp = newPr;
      document.getElementById('trTp').value = newPr.toFixed(2);
    }
    if (state.riskPct > 0) {
      const autoLot = computeLotForSl(state.stagedOrder.sl, state.riskPct, state.stagedOrder.entry);
      document.getElementById('trLot').value = autoLot.toFixed(2);
      const qbLot = document.getElementById('qbLot');
      if (qbLot) qbLot.value = autoLot.toFixed(2);
    }
    scheduleRender();
    return;
  }
  if (dt.field === 'plan_sl') {
    state.planSl = newPr;
    document.getElementById('trSl').value = newPr.toFixed(2);
    if (state.riskPct > 0) {
      const autoLot = computeLotForSl(newPr, state.riskPct);
      document.getElementById('trLot').value = autoLot.toFixed(2);
      const qbLot = document.getElementById('qbLot');
      if (qbLot) qbLot.value = autoLot.toFixed(2);
    }
    const stEl = document.getElementById('tradeStatusTxt');
    if (state.pendingOrderSide) {
      const sideToSend = state.pendingOrderSide;
      state.pendingOrderSide = null;
      stEl.innerText = `ยืนยัน SL ${newPr.toFixed(2)} (Lot ${document.getElementById('trLot').value}) -> กำลังเปิด ${sideToSend}...`;
      stEl.style.color = '#4ade80';
      await placeOrder(sideToSend);
      return;
    }
    stEl.innerText = `ตั้ง SL ที่ ${newPr.toFixed(2)} | Lot ${document.getElementById('trLot').value}`;
    stEl.style.color = '#facc15';
    scheduleRender();
    return;
  }
  if (state.replay.active) {
    if (dt.is_order) {
      const ord = state.replay.pending.find(o => o.ticket === dt.ticket);
      if (ord) {
        if (dt.field === 'price') ord.price_open = newPr;
        if (dt.field === 'sl') ord.sl = newPr;
        if (dt.field === 'tp') ord.tp = newPr;
      }
    } else {
      const pos = state.replay.positions.find(p => p.ticket === dt.ticket);
      if (pos) {
        if (dt.field === 'sl') pos.sl = newPr;
        if (dt.field === 'tp') pos.tp = newPr;
      }
    }
    renderTradeBox();
    scheduleRender();
    return;
  }

  const body = dt.is_order
    ? { ticket: dt.ticket, is_order: true, price: dt.field === 'price' ? newPr : (dt.price_open || dt.price || 0), sl: dt.field === 'sl' ? newPr : (dt.sl || 0), tp: dt.field === 'tp' ? newPr : (dt.tp || 0) }
    : { ticket: dt.ticket, is_order: false, sl: dt.field === 'sl' ? newPr : (dt.sl || 0), tp: dt.field === 'tp' ? newPr : (dt.tp || 0) };
  const r = await fetch('/api/modify', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body) });
  const res = await r.json();
  const stEl = document.getElementById('tradeStatusTxt');
  if (res.ok) {
    stEl.innerText = `Updated #${dt.ticket} -> ${newPr.toFixed(2)}`;
    stEl.style.color = '#4ade80';
  } else {
    stEl.innerText = `ERR: ${res.error || res.comment}`;
    stEl.style.color = '#f87171';
  }
  refreshPositions();
}

function menuPlaceLimit(side, price) {
  closeChartMenu();
  stageOrder(side, price);
}
function menuSetSlTp(field, price) {
  closeChartMenu();
  const actPositions = state.replay.active ? state.replay.positions : (state.mt5Acc.positions || []);
  if (!actPositions.length) return;
  const p = actPositions[0];
  commitTradeDrag({ ticket: p.ticket, is_order: false, field, price, sl: p.sl, tp: p.tp });
}

mainC.addEventListener('contextmenu', ev => {
  ev.preventDefault();
  if (!state.bundle) return;
  const rect = mainC.getBoundingClientRect();
  const x = ev.clientX - rect.left, y = ev.clientY - rect.top;
  if (deleteDrawingAt(x, y)) return;

  // Open TradingView On-Chart Order Menu at clicked price
  const CH = mainC.height - 22;
  const { lo, hi } = getPriceBounds();
  const p = Math.round((lo + ((CH - y) / CH) * (hi - lo)) * 100) / 100;
  const candles = getCandles();
  const curLast = candles.length ? candles[candles.length - 1].close : p;
  const actPositions = state.replay.active ? state.replay.positions : (state.mt5Acc.positions || []);

  const menu = document.getElementById('tvChartMenu');
  const itemStyle = 'display:block;width:100%;text-align:left;background:none;border:none;color:#e2e8f0;padding:6px 10px;cursor:pointer;border-radius:4px;';
  let html = `<div style="padding:4px 10px;font-size:11px;color:#93c5fd;border-bottom:1px solid #2a2e39;">ราคา ${p.toFixed(2)}</div>`;
  if (p < curLast) {
    html += `<button style="${itemStyle}" onmouseover="this.style.background='#2962ff33'" onmouseout="this.style.background='none'" onclick="menuPlaceLimit('BUY_LIMIT', ${p})">📈 Buy Limit @ ${p.toFixed(2)}</button>`;
  } else {
    html += `<button style="${itemStyle}" onmouseover="this.style.background='#2962ff33'" onmouseout="this.style.background='none'" onclick="menuPlaceLimit('SELL_LIMIT', ${p})">📉 Sell Limit @ ${p.toFixed(2)}</button>`;
  }
  html += `<button style="${itemStyle}" onmouseover="this.style.background='#08998133'" onmouseout="this.style.background='none'" onclick="closeChartMenu();placeOrder('BUY')">⚡ Buy Market Now</button>`;
  html += `<button style="${itemStyle}" onmouseover="this.style.background='#ef444433'" onmouseout="this.style.background='none'" onclick="closeChartMenu();placeOrder('SELL')">⚡ Sell Market Now</button>`;
  html += `<button style="${itemStyle}color:#facc15;" onmouseover="this.style.background='#78350f'" onmouseout="this.style.background='none'" onclick="closeChartMenu();setPlanSlAt(${p})">📍 วางเส้น SL ก่อนเทรด @ ${p.toFixed(2)}</button>`;
  if (actPositions.length > 0) {
    html += `<div style="border-top:1px solid #2a2e39;margin:2px 0;"></div>`;
    html += `<button style="${itemStyle}color:#fca5a5;" onmouseover="this.style.background='#7f1d1d'" onmouseout="this.style.background='none'" onclick="menuSetSlTp('sl', ${p})">🛑 Set SL @ ${p.toFixed(2)}</button>`;
    html += `<button style="${itemStyle}color:#6ee7b7;" onmouseover="this.style.background='#065f46'" onmouseout="this.style.background='none'" onclick="menuSetSlTp('tp', ${p})">🎯 Set TP @ ${p.toFixed(2)}</button>`;
  }
  menu.innerHTML = html;
  menu.style.left = Math.min(window.innerWidth - 210, ev.clientX) + 'px';
  menu.style.top = Math.min(window.innerHeight - 200, ev.clientY) + 'px';
  menu.style.display = 'block';
});

mainC.addEventListener('mousedown', ev => {
  if (ev.button !== 0 || !state.bundle) return;
  closeChartMenu();
  const rect = mainC.getBoundingClientRect();
  const x = ev.clientX - rect.left, y = ev.clientY - rect.top;
  const PW = mainC.width - 68;
  const { lo, hi } = getPriceBounds();
  const CH = mainC.height - 22;
  const p = lo + ((CH - y) / CH) * (hi - lo);
  const idx = state.viewStart + (x / (PW / Math.max(8, state.viewCount))) - 0.5;

  // Replay Cut-to-Bar click handler
  if (state.replay.active && state.replay.cutMode && x < PW) {
    const clickedBar = Math.max(20, Math.min(state.bundle.candles.length - 1, Math.round(idx)));
    state.replay.cutMode = false;
    const cBtn = document.getElementById('btnReplayCut');
    if (cBtn) cBtn.classList.remove('active');
    replayJump(clickedBar);
    return;
  }

  // Check TradingView on-chart order/SL/TP handles first
  for (let i = state.tradeHandles.length - 1; i >= 0; i--) {
    const h = state.tradeHandles[i];
    if (x >= h.x1 && x <= h.x2 && y >= h.y1 && y <= h.y2) {
      if (h.action === 'close') {
        closeTrade(h.ticket, h.is_order);
        return;
      }
      if (h.action === 'add_sl') {
        state.dragTrade = { ticket: h.ticket, is_order: false, field: 'sl', price: p, sl: h.sl, tp: h.tp, isNew: true };
        return;
      }
      if (h.action === 'add_tp') {
        state.dragTrade = { ticket: h.ticket, is_order: false, field: 'tp', price: p, sl: h.sl, tp: h.tp, isNew: true };
        return;
      }
      if (h.action === 'drag') {
        state.dragTrade = { ticket: h.ticket, is_order: h.is_order, field: h.field, price: p, sl: h.sl, tp: h.tp, isNew: false };
        return;
      }
    }
  }

  if (state.tool === 'erase') {
    deleteDrawingAt(x, y);
  } else if (state.tool === 'cursor') {
    const hitIdx = (x < mainC.width - 68) ? findDrawingAt(x, y) : -1;
    if (hitIdx >= 0) {
      state.selectedDrawing = hitIdx;
      renderAll();
      return;
    }
    state.selectedDrawing = -1;
    const bounds = getPriceBounds();
    state.dragging = true;
    state.dragAxisY = (x >= mainC.width - 68);
    state.dragStartX = x;
    state.dragStartY = y;
    state.dragStartView = state.viewStart;
    state.dragStartLo = bounds.lo;
    state.dragStartHi = bounds.hi;
  } else if (state.tool === 'hline') {
    const sp = snapDrawingPrice(idx, p);
    state.drawings.push({ type: 'hline', p1: sp });
    localStorage.setItem('mza_drawings', JSON.stringify(state.drawings));
    renderAll();
  } else if (state.tool === 'hray') {
    const sp = snapDrawingPrice(idx, p);
    state.drawings.push({ type: 'hray', i1: idx, p1: sp });
    localStorage.setItem('mza_drawings', JSON.stringify(state.drawings));
    renderAll();
  } else if (state.tool === 'text') {
    const note = prompt('ใส่ข้อความโน้ตบนกราฟ:', 'Key Zone');
    if (note && note.trim()) {
      const sp = snapDrawingPrice(idx, p);
      state.drawings.push({ type: 'text', i1: idx, p1: sp, text: note.trim() });
      localStorage.setItem('mza_drawings', JSON.stringify(state.drawings));
      renderAll();
    }
  } else {
    const sp = snapDrawingPrice(idx, p);
    if (!state.pendingPt) {
      state.pendingPt = { i: idx, p: sp, dragActive: true };
      renderAll();
    } else {
      if (state.tool === 'vpfr') state.drawings = state.drawings.filter(d => d.type !== 'vpfr');
      state.drawings.push({ type: state.tool, i1: state.pendingPt.i, p1: state.pendingPt.p, i2: idx, p2: sp });
      state.pendingPt = null;
      localStorage.setItem('mza_drawings', JSON.stringify(state.drawings));
      renderAll();
    }
  }
});

mainC.addEventListener('mousemove', ev => {
  const rect = mainC.getBoundingClientRect();
  state.mouseX = ev.clientX - rect.left;
  state.mouseY = ev.clientY - rect.top;
  state.subMouseY = -1;
  if (state.dragTrade && state.bundle) {
    const CH = mainC.height - 22;
    const { lo, hi } = getPriceBounds();
    state.dragTrade.price = lo + ((CH - state.mouseY) / CH) * (hi - lo);
    mainC.style.cursor = 'ns-resize';
    scheduleRender();
    return;
  }
  // Hover cursor hint over SL/TP/Limit handles
  const overHandle = state.tradeHandles.some(h => state.mouseX >= h.x1 && state.mouseX <= h.x2 && state.mouseY >= h.y1 && state.mouseY <= h.y2);
  mainC.style.cursor = overHandle ? 'pointer' : 'crosshair';
  if (state.dragging && state.bundle) {
    const PW = mainC.width - 68;
    if (state.dragAxisY) {
      // Dragging vertically on Price Axis zooms Y scale freely
      state.autoScaleY = false;
      document.getElementById('btnAutoY').classList.remove('active');
      const dy = state.mouseY - state.dragStartY;
      const mid = 0.5 * (state.dragStartLo + state.dragStartHi);
      const half = 0.5 * (state.dragStartHi - state.dragStartLo) * Math.max(0.25, Math.min(4.0, 1 + dy * 0.005));
      state.manualLo = mid - half;
      state.manualHi = mid + half;
    } else {
      // Free 2D Pan: X (left/right) and Y (up/down)
      const dxBars = ((state.mouseX - state.dragStartX) / PW) * state.viewCount;
      const curCandles = getCandles();
      const maxStart = Math.max(0, curCandles.length - 5);
      state.viewStart = Math.max(-10, Math.min(maxStart, state.dragStartView - dxBars));

      const dy = state.mouseY - state.dragStartY;
      if (Math.abs(dy) > 4) {
        state.autoScaleY = false;
        document.getElementById('btnAutoY').classList.remove('active');
        const dp = (dy / Math.max(mainC.height, 1)) * (state.dragStartHi - state.dragStartLo);
        state.manualLo = state.dragStartLo + dp;
        state.manualHi = state.dragStartHi + dp;
      }
    }
  }
  scheduleRender();
});

window.addEventListener('mouseup', () => {
  if (state.pendingPt && state.pendingPt.dragActive && state.bundle && state.mouseX >= 0) {
    const PW = mainC.width - 68;
    const CH = mainC.height - 22;
    const { lo, hi } = getPriceBounds();
    const curIdx = state.viewStart + (state.mouseX / (PW / Math.max(8, state.viewCount))) - 0.5;
    const curP = snapDrawingPrice(curIdx, lo + ((CH - state.mouseY) / CH) * (hi - lo));
    if (Math.abs(curIdx - state.pendingPt.i) >= 2.0 || (state.tool !== 'vpfr' && Math.hypot(curIdx - state.pendingPt.i, curP - state.pendingPt.p) >= 2.0)) {
      if (state.tool === 'vpfr') state.drawings = state.drawings.filter(d => d.type !== 'vpfr');
      state.drawings.push({ type: state.tool, i1: state.pendingPt.i, p1: state.pendingPt.p, i2: curIdx, p2: curP });
      state.pendingPt = null;
      localStorage.setItem('mza_drawings', JSON.stringify(state.drawings));
      renderAll();
    } else {
      state.pendingPt.dragActive = false;
    }
  }
  if (state.dragTrade) {
    const dt = state.dragTrade;
    state.dragTrade = null;
    mainC.style.cursor = 'crosshair';
    commitTradeDrag(dt);
  }
  state.dragging = false;
  state.dragAxisY = false;
});

mainC.addEventListener('mouseleave', () => {
  state.mouseX = -1;
  state.mouseY = -1;
  scheduleRender();
});

deltaC.addEventListener('mousemove', ev => {
  const rect = deltaC.getBoundingClientRect();
  state.mouseX = ev.clientX - rect.left;
  state.mouseY = -1;
  state.subMouseY = ev.clientY - rect.top;
  scheduleRender();
});

deltaC.addEventListener('mouseleave', () => {
  state.mouseX = -1;
  state.subMouseY = -1;
  scheduleRender();
});

window.addEventListener('keydown', ev => {
  const tag = (ev.target && ev.target.tagName) ? ev.target.tagName.toUpperCase() : '';
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
  if ((ev.key === 'Delete' || ev.key === 'Backspace') && state.selectedDrawing >= 0) {
    ev.preventDefault();
    deleteSelectedDrawing();
    return;
  }
  if (ev.key === 'Escape') {
    if (state.replay.cutMode) {
      state.replay.cutMode = false;
      const cBtn = document.getElementById('btnReplayCut');
      if (cBtn) cBtn.classList.remove('active');
      scheduleRender();
      return;
    }
    if (state.pendingPt) {
      state.pendingPt = null;
      scheduleRender();
      return;
    }
    if (state.selectedDrawing >= 0) {
      state.selectedDrawing = -1;
      renderAll();
      return;
    }
  }
  if (state.replay.active) {
    if (ev.code === 'Space') {
      ev.preventDefault();
      toggleReplayPlay();
    } else if (ev.key === 'ArrowRight') {
      ev.preventDefault();
      replayStep(1);
    } else if (ev.key === 'ArrowLeft') {
      ev.preventDefault();
      replayStep(-1);
    }
  }
});

function _hexToRgba(hex, alpha) {
  const h = String(hex || '#22d3ee').replace('#', '');
  const full = h.length === 3 ? h.split('').map(c => c + c).join('') : h;
  const n = parseInt(full, 16);
  if (!Number.isFinite(n)) return `rgba(34,211,238,${alpha})`;
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${alpha})`;
}

function setSigColor(kind, hex) {
  if (kind === 'buy') { state.sigBuyCol = hex || '#22d3ee'; localStorage.setItem('mza_sig_buy_col', state.sigBuyCol); }
  else if (kind === 'sell') { state.sigSellCol = hex || '#fb923c'; localStorage.setItem('mza_sig_sell_col', state.sigSellCol); }
  else if (kind === 'grid05') { state.sig05Col = hex || '#facc15'; localStorage.setItem('mza_sig_05_col', state.sig05Col); }
  scheduleRender();
}

function setGridColor(hex) {
  state.gridCol = hex || '#2a2e39';
  localStorage.setItem('mza_grid_col', state.gridCol);
  scheduleRender();
}

function applySidebarState() {
  const ws = document.querySelector('.workspace');
  const sb = document.querySelector('.sidebar');
  const btn = document.getElementById('btnToggleSide');
  if (ws && sb) {
    ws.style.gridTemplateColumns = state.sidebarCollapsed ? '50px minmax(0, 1fr) 0px' : '50px minmax(0, 1fr) 318px';
    sb.style.display = state.sidebarCollapsed ? 'none' : 'flex';
  }
  if (btn) btn.classList.toggle('active', !state.sidebarCollapsed);
}

function toggleSidebar() {
  state.sidebarCollapsed = !state.sidebarCollapsed;
  localStorage.setItem('mza_side_collapsed', state.sidebarCollapsed ? '1' : '0');
  applySidebarState();
  setTimeout(() => { if (typeof resizeCanvases === 'function') resizeCanvases(); scheduleRender(); }, 20);
}

document.addEventListener('DOMContentLoaded', () => {
  const gp = document.getElementById('gridColPick');
  if (gp) gp.value = state.gridCol;
  const sbp = document.getElementById('sigBuyColPick');
  if (sbp) sbp.value = state.sigBuyCol;
  const ssp = document.getElementById('sigSellColPick');
  if (ssp) ssp.value = state.sigSellCol;
  const s05 = document.getElementById('sig05ColPick');
  if (s05) s05.value = state.sig05Col;
  const vpm = document.getElementById('vpModeSel');
  if (vpm) vpm.value = state.vpMode || 'structure';
  applySidebarState();
});

mainC.addEventListener('wheel', ev => {
  ev.preventDefault();
  if (!state.bundle) return;
  const rect = mainC.getBoundingClientRect();
  const x = ev.clientX - rect.left;
  const PW = mainC.width - 68;

  if (x >= mainC.width - 68 || ev.shiftKey) {
    // Zoom Y price axis freely
    const bounds = getPriceBounds();
    state.autoScaleY = false;
    document.getElementById('btnAutoY').classList.remove('active');
    const factor = ev.deltaY > 0 ? 1.12 : 0.89;
    const mid = 0.5 * (bounds.lo + bounds.hi);
    const half = 0.5 * (bounds.hi - bounds.lo) * factor;
    state.manualLo = mid - half;
    state.manualHi = mid + half;
  } else {
    // Zoom X around mouse cursor
    const curCandles = getCandles();
    const nCur = Math.max(10, curCandles.length);
    const frac = Math.max(0, Math.min(1, x / PW));
    const anchorBar = state.viewStart + frac * state.viewCount;
    const factor = ev.deltaY > 0 ? 1.15 : 0.87;
    const newCount = Math.max(10, Math.min(nCur, state.viewCount * factor));
    state.viewCount = newCount;
    state.viewStart = Math.max(-10, Math.min(nCur - 5, anchorBar - frac * newCount));
  }
  scheduleRender();
}, { passive: false });

function renderMarketControl() {
  const candles = getCandles();
  if (!candles.length) return;
  const recent = candles.slice(-24);
  let buyD = 0, sellD = 0;
  recent.forEach(c => {
    if (c.delta >= 0) buyD += c.delta;
    else sellD += Math.abs(c.delta);
  });
  let score = 50;
  if (buyD + sellD > 0) score = (buyD / (buyD + sellD)) * 100;
  const poc = state.bundle.heatmap_vp ? state.bundle.heatmap_vp.poc : state.bundle.last_close;
  if (state.bundle.last_close > poc) score += 8;
  else if (state.bundle.last_close < poc) score -= 8;
  const struct = (state.bundle.zones_data && state.bundle.zones_data.market_structure) || '';
  if (struct.includes('H1:BULLISH')) score += 6;
  else if (struct.includes('H1:BEARISH')) score -= 6;

  const buyPct = Math.round(Math.max(10, Math.min(90, score)));
  const sellPct = 100 - buyPct;
  document.getElementById('mcBuyerTxt').innerText = `Buyers ${buyPct}%`;
  document.getElementById('mcSellerTxt').innerText = `Sellers ${sellPct}%`;
  document.getElementById('mcBar').style.width = `${buyPct}%`;
  const badge = document.getElementById('mcBadge');
  if (buyPct >= 56) { badge.innerText = 'BUYERS CONTROL'; badge.style.color = '#4ade80'; }
  else if (sellPct >= 56) { badge.innerText = 'SELLERS CONTROL'; badge.style.color = '#f87171'; }
  else { badge.innerText = 'BALANCED'; badge.style.color = '#f0b90b'; }
}

function renderSidebar() {
  const zdata = state.bundle.zones_data || {};
  document.getElementById('structText').innerText = zdata.market_structure || '-';
  const tr = zdata.trend || {};
  const tb = document.getElementById('trendBadge');
  if (tb && tr.summary) {
    tb.innerText = `Trend: ${tr.summary}`;
    tb.style.color = tr.regime && tr.regime.includes('UP') ? '#4ade80' : (tr.regime && tr.regime.includes('DOWN') ? '#f87171' : '#facc15');
  }

  const llm = zdata.llm_analysis || {};
  const model = state.llmCsv.model || llm.model || 'xauusd-zone-llm';
  const mSel = document.getElementById('modelSel');
  if (mSel && mSel.options.length > 0) {
    for (const opt of mSel.options) {
      if (opt.value === model) { mSel.value = model; break; }
    }
  }
  const bias = state.llmCsv.bias || llm.bias || 'NEUTRAL';
  const summary = state.llmCsv.summary || llm.summary || 'Run analyzer to populate AI summary.';
  const reply = state.llmCsv.reply || llm.reply || '';
  document.getElementById('aiSummary').innerText = `[${model} | ${bias}] ${summary}`;
  document.getElementById('aiReply').innerText = reply ? `Reply: ${reply}` : '';

  // DXYm / Intermarket (real DXYm; feature disabled when unavailable)
  const im = zdata.intermarket || {};
  state.intermarket = im;
  const dxEl = document.getElementById('dxymStatus');
  if (dxEl) {
    if (im.available) {
      const ptf = (im.timeframes && im.timeframes[state.tf]) ? state.tf : (im.primary_tf || 'H1');
      const tfObj = (im.timeframes && im.timeframes[ptf]) || {};
      const corrObj = tfObj.correlations || {};
      const corrTxt = 'corr20=' + (corrObj.corr_20 != null ? corrObj.corr_20 : '-') + ' corr50=' + (corrObj.corr_50 != null ? corrObj.corr_50 : '-');
      const smt = (tfObj.smt && tfObj.smt.bias) || 'NEUTRAL';
      const sr = (tfObj.sr_alignment && tfObj.sr_alignment.alignment) || '-';
      const proj = tfObj.xau_projection || {};
      let projHtml = '';
      if (proj.valid) {
        projHtml = '<br><span style="color:#22d3ee;">DXY ต้าน ' + proj.dxy_res + ' → XAU รับ ~' + Number(proj.xau_sup_from_dxy_res).toFixed(2) + '</span>'
          + '<br><span style="color:#f472b6;">DXY รับ ' + proj.dxy_sup + ' → XAU ต้าน ~' + Number(proj.xau_res_from_dxy_sup).toFixed(2) + '</span>'
          + ' <span style="color:#9ca3af;">(β=' + proj.beta + ')</span>';
      } else if (proj.dxy_sup != null && proj.dxy_res != null) {
        projHtml = '<br><span style="color:#9ca3af;">DXY S/R ' + proj.dxy_sup + '–' + proj.dxy_res + ' (ความสัมพันธ์อ่อน ไม่แปลงเป็น XAU)</span>';
      }
      const gapObj = im.m30_dual_gap || tfObj.dual_gap || {};
      let gapHtml = '';
      if (gapObj.valid) {
        const gSig = gapObj.signal === 'BULLISH_CATCHUP'
          ? '<span style="color:#34d399;font-weight:700;">🟢 DXY ร่วงนำ → ทองมีโอกาสดีดตาม</span>'
          : (gapObj.signal === 'BEARISH_CATCHUP'
            ? '<span style="color:#fb7185;font-weight:700;">🔴 DXY พุ่งนำ → ทองมีโอกาสร่วงตาม</span>'
            : '<span style="color:#94a3b8;">⚪ ปกติ (เกณฑ์ ±2.2)</span>');
        gapHtml = '<br><b>M30 2-Market Gap:</b> ' + gapObj.gap_z + ' (XAU ' + gapObj.z_xau + ' / DXY ' + gapObj.z_dxy + ') → ' + gSig;
      }
      dxEl.innerHTML = '<b>DXYm</b> [' + ptf + '] ' + corrTxt + '<br>SMT: ' + smt + ' | S/R: ' + sr + gapHtml + projHtml;
    } else {
      dxEl.innerHTML = '<b>DXYm</b>: unavailable (feature disabled)';
    }
  }

  // Liquidity Wall (tick-volume proxy, NOT real OI)
  const lw = zdata.liquidity_wall || {};
  const lwEl = document.getElementById('liqWallInfo');
  if (lwEl) {
    const bt = lw.by_timeframe || {};
    const ictS = state.bundle && state.bundle.ict_suite;
    const wyTxt = ictS && ictS.wyckoff ? ictS.wyckoff.cycle : '';
    const drTxt = (ictS && ictS.dealing_range && ictS.dealing_range.valid) ? `${ictS.dealing_range.zone} ${ictS.dealing_range.pd_pct}%` : '';
    if (wyTxt || drTxt) {
      const stEl = document.getElementById('structText');
      if (stEl) stEl.innerText = `${zdata.market_structure || '-'} | ${wyTxt}${drTxt ? ' | ' + drTxt : ''}`;
    }
    const lwParts = [];
    const tfs = ['H1', 'M15', 'M5', 'H4'];
    for (let ti = 0; ti < tfs.length; ti++) {
      const t = bt[tfs[ti]];
      if (t && t.walls && t.walls.length) {
        const prices = [];
        for (let wi = 0; wi < Math.min(t.walls.length, 3); wi++) {
          prices.push(Number(t.walls[wi].price).toFixed(1));
        }
        lwParts.push(tfs[ti] + ': ' + prices.join(', '));
      }
    }
    if (lwParts.length) {
      lwEl.innerHTML = '<b>Liquidity Wall</b> (' + (lw.source || 'proxy') + '):<br>' + lwParts.join('<br>');
    } else {
      lwEl.innerHTML = '<b>Liquidity Wall</b>: none (' + (lw.source || 'tick-volume proxy') + ')';
    }
  }

  const sigs = zdata.signals || [];
  const sigHeaderHtml = sigs.length
    ? sigs.map(sg => {
        const isBuy = sg.type === 'DEMAND';
        const col = isBuy ? '#089981' : '#f23645';
        const ep = sg.exit_plan || {};
        const exitTxt = ep.tp1_price ? ` | TP1(50%): ${ep.tp1_price} | ${ep.trail_mode}` : '';
        return `<div class="zone-card ${sg.type}" style="border-left:3px solid ${col};background:${isBuy ? 'rgba(8,153,129,0.08)' : 'rgba(242,54,69,0.08)'};">
          <div class="z-top"><span style="color:${col};font-weight:700;">⚡ ${sg.signal_tier} ${isBuy ? 'BUY' : 'SELL'} [${sg.timeframe}]</span><span>${sg.zone_id || ''}</span></div>
          <div class="z-meta">${sg.signal_name} | ${(sg.tags || []).slice(0, 4).join(', ')}${exitTxt}</div>
        </div>`;
      }).join('')
    : '<div class="zone-card" style="opacity:0.75;"><div class="z-meta">⚡ Master Signals: รอ Wyckoff Flip / Sweep Accum บนโซน</div></div>';

  const list = document.getElementById('zonesList');
  list.innerHTML = sigHeaderHtml + (zdata.zones || []).map(z => {
    const sig = z.signal || {};
    const sigCol = z.type === 'DEMAND' ? '#089981' : '#f23645';
    const sigBadge = sig.has_signal
      ? `<div class="z-meta" style="color:${sigCol};font-weight:600;">⚡ ${sig.signal_tier}: ${sig.signal_name} (${(sig.tags || []).slice(0, 3).join(', ')})</div>`
      : (sig.signal_tier === 'B (WATCH)' ? `<div class="z-meta" style="color:#93c5fd;">👀 ${sig.signal_tier}: ${(sig.tags || []).slice(0, 3).join(', ')}</div>` : '');
    return `
    <div class="zone-card ${z.type}">
      <div class="z-top"><span>${z.id} ${z.type} [${z.timeframe}] ${z.high_bounce ? '<b style="color:#facc15;">★BOUNCE</b>' : ''}</span><span>${z.score} (${z.grade})</span></div>
      <div class="z-meta">${z.low.toFixed(2)} – ${z.high.toFixed(2)} | ${z.status}${z.kill_zone ? ' | KZ' : ''}</div>
      ${sigBadge}
      ${z.llm_verdict ? `<div class="z-ai">AI: <b>${z.llm_verdict}</b> — ${z.llm_note || ''}</div>` : ''}
    </div>
  `;
  }).join('');
}

async function loadModels() {
  try {
    const r = await fetch('/api/models');
    const data = await r.json();
    const sel = document.getElementById('modelSel');
    if (sel && data.models) {
      sel.innerHTML = data.models.map(m => `<option value="${m}">${m}</option>`).join('');
    }
  } catch (e) {}
}

async function switchModel(name) {
  if (!name) return;
  document.getElementById('aiReply').innerText = `Switching model to ${name}...`;
  await fetch('/api/command', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({command: `model ${name}`}) });
  setTimeout(() => loadChart(false), 3000);
}

function askQuickAi(text) {
  const inp = document.getElementById('cmdInput');
  if (!inp) return;
  inp.value = text;
  sendCmd();
}

async function sendCmd() {
  const inp = document.getElementById('cmdInput');
  const cmd = inp.value.trim();
  if (!cmd) return;
  inp.value = '';
  const low = cmd.toLowerCase();
  if (low === 'replay') { if (!state.replay.active) toggleReplay(); return; }
  if (low === 'live') { if (state.replay.active) toggleReplay(); return; }
  if (low.startsWith('tf ')) {
    const t = low.split(/\s+/)[1].toUpperCase();
    const btn = Array.from(document.querySelectorAll('.tf-btn')).find(b => b.innerText.trim() === t);
    if (btn) { setTf(t, btn); return; }
  }
  document.getElementById('aiReply').innerText = `Sending "${cmd}"...`;
  await fetch('/api/command', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({command: cmd}) });
  setTimeout(() => loadChart(false), 2500);
}

// --- Backtest / Bar Replay Engine ---
function updateReplayHud() {
  if (!state.replay.active || !state.bundle || !state.bundle.candles.length) return;
  const total = state.bundle.candles.length;
  const idx = Math.max(0, Math.min(total - 1, state.replay.idx));
  const curC = state.bundle.candles[idx];
  const tEl = document.getElementById('replayTimeTxt');
  if (tEl && curC) {
    tEl.innerText = `${curC.label || ''} · แท่ง ${idx + 1}/${total}`;
  }
  const lcEl = document.getElementById('lastClose');
  if (lcEl && curC) {
    lcEl.innerText = Number(curC.close).toFixed(2);
  }
}

function toggleReplayCut() {
  if (!state.replay.active) return;
  state.replay.cutMode = !state.replay.cutMode;
  const btn = document.getElementById('btnReplayCut');
  if (btn) btn.classList.toggle('active', state.replay.cutMode);
  scheduleRender();
}

function resetReplaySim() {
  state.replay.balance = 10000;
  state.replay.closed = [];
  state.replay.positions = [];
  state.replay.pending = [];
  state.replay.nextId = 1;
  renderTradeBox();
  scheduleRender();
}

function onReplaySpeedChange() {
  if (state.replay.active && state.replay.timer) {
    clearInterval(state.replay.timer);
    state.replay.timer = null;
    toggleReplayPlay();
  }
}

function toggleReplay() {
  if (!state.bundle || !state.bundle.candles.length) return;
  state.replay.active = !state.replay.active;
  state.replay.cutMode = false;
  if (state.replay.timer) { clearInterval(state.replay.timer); state.replay.timer = null; }
  document.getElementById('btnPlayReplay').innerText = '▶ Play';
  const cBtn = document.getElementById('btnReplayCut');
  if (cBtn) cBtn.classList.remove('active');
  const bar = document.getElementById('replayBar');
  const btn = document.getElementById('btnReplay');
  const area = document.getElementById('chartAreaBox') || mainC.parentElement;
  if (state.replay.active) {
    bar.style.display = 'flex';
    btn.classList.add('active');
    if (area) area.classList.add('replay-on');
    document.getElementById('tradeModeTxt').innerText = 'BACKTEST SIM';
    document.getElementById('tradeModeTxt').style.color = '#facc15';
    const n = state.bundle.candles.length;
    const sl = document.getElementById('replaySlider');
    sl.min = 20; sl.max = n - 1;
    state.replay.idx = Math.max(20, n - 120);
    sl.value = state.replay.idx;
  } else {
    bar.style.display = 'none';
    btn.classList.remove('active');
    if (area) area.classList.remove('replay-on');
    document.getElementById('tradeModeTxt').innerText = 'MT5 LIVE';
    document.getElementById('tradeModeTxt').style.color = '#4ade80';
    if (state.bundle && state.bundle.last_close) {
      document.getElementById('lastClose').innerText = Number(state.bundle.last_close).toFixed(2);
    }
  }
  resizeCanvases();
  resetView();
  updateReplayHud();
  renderMarketControl();
  renderTradeBox();
}

function onReplaySlide(val) {
  const prevIdx = state.replay.idx;
  const nextIdx = parseInt(val, 10);
  if (nextIdx > prevIdx && nextIdx - prevIdx <= 30 && state.bundle) {
    for (let k = prevIdx + 1; k <= nextIdx; k++) {
      _simStepCandle(state.bundle.candles[k]);
    }
  }
  state.replay.idx = nextIdx;
  const c = getCandles();
  if (c.length) {
    state.viewStart = Math.max(0, c.length - state.viewCount);
  }
  updateReplayHud();
  renderMarketControl();
  renderTradeBox();
  scheduleRender();
}

function replayJump(idx) {
  if (!state.bundle || !state.bundle.candles.length) return;
  state.replay.idx = Math.max(20, Math.min(state.bundle.candles.length - 1, idx));
  document.getElementById('replaySlider').value = state.replay.idx;
  resetView();
  updateReplayHud();
  renderMarketControl();
  renderTradeBox();
}

function _simStepCandle(c) {
  // Check pending Buy Limit / Sell Limit fills
  for (let i = state.replay.pending.length - 1; i >= 0; i--) {
    const o = state.replay.pending[i];
    if ((o.type === 'BUY_LIMIT' && c.low <= o.price_open) || (o.type === 'SELL_LIMIT' && c.high >= o.price_open)) {
      state.replay.positions.push({
        ticket: o.ticket, type: o.type === 'BUY_LIMIT' ? 'BUY' : 'SELL',
        volume: o.volume, price_open: o.price_open, sl: o.sl, tp: o.tp, profit: 0
      });
      state.replay.pending.splice(i, 1);
    }
  }
  // Update PnL & check SL/TP
  for (let i = state.replay.positions.length - 1; i >= 0; i--) {
    const p = state.replay.positions[i];
    const mult = p.volume * 100.0; // XAUUSD 1 lot = 100 oz -> $100 per $1 move
    let closedPrice = null;
    if (p.type === 'BUY') {
      if (p.sl > 0 && c.low <= p.sl) closedPrice = p.sl;
      else if (p.tp > 0 && c.high >= p.tp) closedPrice = p.tp;
      else p.profit = (c.close - p.price_open) * mult;
      if (closedPrice !== null) p.profit = (closedPrice - p.price_open) * mult;
    } else {
      if (p.sl > 0 && c.high >= p.sl) closedPrice = p.sl;
      else if (p.tp > 0 && c.low <= p.tp) closedPrice = p.tp;
      else p.profit = (p.price_open - c.close) * mult;
      if (closedPrice !== null) p.profit = (p.price_open - closedPrice) * mult;
    }
    if (closedPrice !== null) {
      state.replay.balance += p.profit;
      state.replay.closed.push(p.profit);
      state.replay.positions.splice(i, 1);
    }
  }
}

function replayStep(delta) {
  if (!state.replay.active || !state.bundle) return;
  const maxIdx = state.bundle.candles.length - 1;
  const nextIdx = Math.max(20, Math.min(maxIdx, state.replay.idx + delta));
  if (delta > 0 && nextIdx > state.replay.idx) {
    for (let k = state.replay.idx + 1; k <= nextIdx; k++) {
      _simStepCandle(state.bundle.candles[k]);
    }
  }
  state.replay.idx = nextIdx;
  document.getElementById('replaySlider').value = nextIdx;
  const c = getCandles();
  state.viewStart = Math.max(0, c.length - state.viewCount);
  updateReplayHud();
  renderMarketControl();
  renderTradeBox();
  scheduleRender();
}

function toggleReplayPlay() {
  if (!state.replay.active) return;
  const btn = document.getElementById('btnPlayReplay');
  if (state.replay.timer) {
    clearInterval(state.replay.timer);
    state.replay.timer = null;
    btn.innerText = '▶ Play';
  } else {
    const ms = parseInt(document.getElementById('replaySpeed').value, 10) || 500;
    btn.innerText = '⏸ Pause';
    state.replay.timer = setInterval(() => {
      if (state.replay.idx >= state.bundle.candles.length - 1) {
        toggleReplayPlay();
        return;
      }
      replayStep(1);
    }, ms);
  }
}

// --- Manual Trade Execution (Live MT5 or Backtest Sim) ---
async function refreshPositions() {
  if (state.replay.active) { renderTradeBox(); return; }
  try {
    const r = await fetch('/api/positions');
    const data = await r.json();
    if (data.ok) {
      state.mt5Acc = data;
      renderTradeBox();
      scheduleRender();
    }
  } catch (e) {}
}

function renderTradeBox() {
  const accEl = document.getElementById('accInfoTxt');
  const listEl = document.getElementById('openOrdersList');
  const renderPosRow = (p) => {
    const pClr = p.profit >= 0 ? '#4ade80' : '#f87171';
    const curStr = p.price_current ? `→${Number(p.price_current).toFixed(2)}` : '';
    const slTpStr = `SL:${p.sl > 0 ? p.sl.toFixed(1) : '-'} TP:${p.tp > 0 ? p.tp.toFixed(1) : '-'}`;
    const canPartial = p.volume >= 0.02;
    const partialBtns = canPartial
      ? `<button onclick="closeTrade(${p.ticket}, false, 0.25)" style="background:#334155;color:#e2e8f0;border:none;border-radius:3px;padding:1px 4px;cursor:pointer;">25%</button><button onclick="closeTrade(${p.ticket}, false, 0.50)" style="background:#334155;color:#e2e8f0;border:none;border-radius:3px;padding:1px 4px;cursor:pointer;">50%</button>`
      : '';
    return `<div style="background:#1e222d;padding:4px 6px;border-radius:4px;font-size:11px;border-left:3px solid ${p.type==='BUY'?'#10b981':'#ef4444'};">
      <div style="display:flex;justify-content:space-between;font-weight:700;">
        <span>#${p.ticket} ${p.type} ${p.volume.toFixed(2)} @ ${p.price_open.toFixed(2)}${curStr}</span>
        <span style="color:${pClr};">${p.profit >= 0 ? '+' : ''}$${p.profit.toFixed(2)}</span>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-top:2px;color:#9ca3af;font-size:10px;">
        <span>${slTpStr}</span>
        <span style="display:flex;gap:3px;">${partialBtns}<button onclick="closeTrade(${p.ticket}, false, 1.0)" style="background:#b91c1c;color:#fff;border:none;border-radius:3px;padding:1px 5px;cursor:pointer;">Close</button></span>
      </div>
    </div>`;
  };
  const renderOrdRow = (o) => `<div style="display:flex;justify-content:space-between;align-items:center;background:#1e222d;padding:3px 6px;border-radius:4px;font-size:11px;border-left:3px solid #38bdf8;">
    <span>#${o.ticket} ${o.type} ${o.volume.toFixed(2)} @ ${o.price_open.toFixed(2)}</span>
    <button onclick="closeTrade(${o.ticket}, true, 1.0)" style="background:#475569;color:#fff;border:none;border-radius:3px;padding:1px 5px;cursor:pointer;">Cancel</button>
  </div>`;

  if (state.replay.active) {
    const fl = state.replay.positions.reduce((s, p) => s + p.profit, 0);
    const wins = state.replay.closed.filter(x => x > 0).length;
    const tot = state.replay.closed.length;
    const wr = tot > 0 ? Math.round((wins / tot) * 100) : 0;
    accEl.innerText = `Sim Bal: $${state.replay.balance.toFixed(2)} | Float: $${fl.toFixed(2)}`;
    document.getElementById('replayStats').innerText = `Sim Bal: $${state.replay.balance.toFixed(2)} | Trades: ${tot} | Win: ${wr}%`;
    listEl.innerHTML = [
      ...state.replay.positions.map(renderPosRow),
      ...state.replay.pending.map(renderOrdRow),
    ].join('');
    return;
  }

  const a = state.mt5Acc;
  if (!a || !a.ok) { accEl.innerText = 'MT5: connecting...'; return; }
  const algo = a.algo_enabled ? 'Algo:ON' : 'Algo:OFF';
  accEl.innerText = `Bal: $${a.balance.toFixed(2)} | Eq: $${a.equity.toFixed(2)} | PnL: $${a.profit.toFixed(2)} | ${algo}`;
  listEl.innerHTML = [
    ...(a.positions || []).map(renderPosRow),
    ...(a.orders || []).map(renderOrdRow),
  ].join('');
}

function setPlanSlAt(p) {
  state.planSl = Math.round(p * 100) / 100;
  document.getElementById('trSl').value = state.planSl.toFixed(2);
  const stEl = document.getElementById('tradeStatusTxt');
  stEl.innerText = `วางเส้น SL ที่ ${state.planSl.toFixed(2)} (ลากปรับบนกราฟได้)`;
  stEl.style.color = '#facc15';
  scheduleRender();
}

function computeLiveAtr14() {
  const c = getCandles();
  if (!c || c.length < 16) return 4.0;
  let sum = 0;
  const start = Math.max(1, c.length - 14);
  for (let i = start; i < c.length; i++) {
    const tr = Math.max(
      c[i].high - c[i].low,
      Math.abs(c[i].high - c[i - 1].close),
      Math.abs(c[i].low - c[i - 1].close)
    );
    sum += tr;
  }
  return Math.max(0.5, sum / Math.max(1, c.length - start));
}

function getAutoAtrSlDist() {
  const atr = computeLiveAtr14();
  const mult = (state.tf === 'M5' || state.tf === 'M1') ? 1.8 : 1.2;
  return Math.round(atr * mult * 100) / 100;
}

function spawnPlanSl() {
  const c = getCandles();
  if (!c.length) return;
  const cur = c[c.length - 1].close;
  setPlanSlAt(cur - getAutoAtrSlDist());
}

function computeLotForSl(slPrice, pct, customEntry = 0) {
  const bal = state.replay.active ? state.replay.balance : (state.mt5Acc.balance || 10000);
  const riskUsd = bal * (pct / 100.0);
  const c = getCandles();
  const cur = c.length ? c[c.length - 1].close : 0;
  const lim = parseFloat(document.getElementById('trLimit').value) || 0;
  const entry = customEntry > 0 ? customEntry : (state.stagedOrder ? state.stagedOrder.entry : (lim > 0 ? lim : cur));
  const dist = Math.max(0.25, Math.abs(entry - slPrice));
  return Math.max(0.01, Math.floor((riskUsd / (dist * 100.0)) * 100) / 100);
}

function stageOrder(side, customPrice = 0) {
  const c = getCandles();
  if (!c.length) return;
  const cur = c[c.length - 1].close;
  const isBuy = side === 'BUY' || side === 'BUY_LIMIT';
  const isLim = side === 'BUY_LIMIT' || side === 'SELL_LIMIT';
  const typedLim = parseFloat(document.getElementById('trLimit').value) || 0;
  const autoSlDist = getAutoAtrSlDist();
  const entry = customPrice > 0 ? customPrice : (isLim ? (typedLim > 0 ? typedLim : Math.round((isBuy ? cur - autoSlDist * 0.6 : cur + autoSlDist * 0.6) * 100) / 100) : cur);

  const typedSl = parseFloat(document.getElementById('trSl').value) || state.planSl || 0;
  const sl = (typedSl > 0 && ((isBuy && typedSl < entry) || (!isBuy && typedSl > entry)))
    ? typedSl
    : Math.round((isBuy ? entry - autoSlDist : entry + autoSlDist) * 100) / 100;

  const riskDist = Math.max(0.5, Math.abs(entry - sl));
  const typedTp = parseFloat(document.getElementById('trTp').value) || 0;
  const tp = (typedTp > 0 && ((isBuy && typedTp > entry) || (!isBuy && typedTp < entry)))
    ? typedTp
    : Math.round((isBuy ? entry + riskDist * 2.5 : entry - riskDist * 2.5) * 100) / 100;

  state.stagedOrder = { side, entry, sl, tp };
  if (isLim) document.getElementById('trLimit').value = entry.toFixed(2);
  document.getElementById('trSl').value = sl.toFixed(2);
  document.getElementById('trTp').value = tp.toFixed(2);
  if (state.riskPct > 0) {
    const lot = computeLotForSl(sl, state.riskPct, entry);
    document.getElementById('trLot').value = lot.toFixed(2);
    const qbLot = document.getElementById('qbLot');
    if (qbLot) qbLot.value = lot.toFixed(2);
  }
  document.getElementById('stagedConfirmBar').style.display = 'flex';
  const stEl = document.getElementById('tradeStatusTxt');
  stEl.innerText = `ลากเส้น ${side} / SL / TP บนกราฟ แล้วกด ✓ ยืนยัน`;
  stEl.style.color = '#facc15';
  scheduleRender();
}

function cancelStagedOrder() {
  state.stagedOrder = null;
  document.getElementById('stagedConfirmBar').style.display = 'none';
  document.getElementById('tradeStatusTxt').innerText = 'ยกเลิกคำสั่งเตรียมเปิดแล้ว';
  scheduleRender();
}

async function confirmStagedOrder() {
  if (!state.stagedOrder) return;
  const so = state.stagedOrder;
  const c = getCandles();
  const cur = c.length ? c[c.length - 1].close : so.entry;
  const isLim = so.side === 'BUY_LIMIT' || so.side === 'SELL_LIMIT';
  const entry = isLim ? so.entry : cur;
  const isBuy = so.side === 'BUY' || so.side === 'BUY_LIMIT';

  if ((isBuy && so.sl >= entry) || (!isBuy && so.sl <= entry)) {
    const stEl = document.getElementById('tradeStatusTxt');
    stEl.innerText = isBuy ? '⚠️ SL ของฝั่ง Buy ต้องอยู่ต่ำกว่าราคาเข้า' : '⚠️ SL ของฝั่ง Sell ต้องอยู่สูงกว่าราคาเข้า';
    stEl.style.color = '#ef4444';
    return;
  }
  if (isLim) document.getElementById('trLimit').value = entry.toFixed(2);
  document.getElementById('trSl').value = so.sl.toFixed(2);
  document.getElementById('trTp').value = so.tp.toFixed(2);
  const sideToSend = so.side;
  state.stagedOrder = null;
  document.getElementById('stagedConfirmBar').style.display = 'none';
  await placeOrder(sideToSend);
}

function applyRiskPct(pct, btnEl) {
  state.riskPct = pct;
  document.querySelectorAll('.risk-btn').forEach(b => b.classList.remove('active'));
  if (btnEl) btnEl.classList.add('active');

  const bal = state.replay.active ? state.replay.balance : (state.mt5Acc.balance || 10000);
  const riskUsd = bal * (pct / 100.0);
  const c = getCandles();
  const cur = c.length ? c[c.length - 1].close : 0;
  const lim = parseFloat(document.getElementById('trLimit').value) || 0;
  const entry = state.stagedOrder ? state.stagedOrder.entry : (lim > 0 ? lim : cur);
  let sl = state.stagedOrder ? state.stagedOrder.sl : (parseFloat(document.getElementById('trSl').value) || state.planSl || 0);
  const stEl = document.getElementById('tradeStatusTxt');

  // Always ensure PLAN SL line appears on chart so user can drag SL and auto-compute Lot = (Balance * %) / SL
  if (!state.stagedOrder && sl <= 0 && entry > 0) {
    sl = Math.round((entry - 5.0) * 100) / 100;
    state.planSl = sl;
    document.getElementById('trSl').value = sl.toFixed(2);
  }
  if (sl > 0 && entry > 0) {
    const lot = computeLotForSl(sl, pct, entry);
    document.getElementById('trLot').value = lot.toFixed(2);
    const qbLot = document.getElementById('qbLot');
    if (qbLot) qbLot.value = lot.toFixed(2);
    stEl.innerText = `Risk ${pct}% ($${riskUsd.toFixed(0)}) | ลากเส้น SL เพื่อปรับ Lot อัตโนมัติ (ตอนนี้ Lot ${lot.toFixed(2)})`;
    stEl.style.color = '#4ade80';
  }
  scheduleRender();
}

async function placeOrder(side) {
  const vol = parseFloat(document.getElementById('trLot').value) || 0.01;
  const lim = parseFloat(document.getElementById('trLimit').value) || 0;
  const sl = parseFloat(document.getElementById('trSl').value) || state.planSl || 0;
  const tp = parseFloat(document.getElementById('trTp').value) || 0;
  const stEl = document.getElementById('tradeStatusTxt');

  if (sl <= 0) {
    const c = getCandles();
    if ((side === 'BUY' || side === 'SELL') && c.length) {
      const cur = c[c.length - 1].close;
      state.pendingOrderSide = side;
      state.planSl = Math.round((side === 'BUY' ? cur - 5.0 : cur + 5.0) * 100) / 100;
      document.getElementById('trSl').value = state.planSl.toFixed(2);
      stEl.innerText = `🎯 ลากเส้น SL ของ ${side} บนกราฟแล้วปล่อยเมาส์ เพื่อส่งออเดอร์ทันที`;
      stEl.style.color = '#facc15';
      scheduleRender();
      return;
    }
    stEl.innerText = '⚠️ บังคับใส่ SL หรือกดวางเส้น SL / กด % Risk ก่อนส่งคำสั่ง';
    stEl.style.color = '#ef4444';
    document.getElementById('trSl').focus();
    return;
  }
  if ((side === 'BUY_LIMIT' || side === 'SELL_LIMIT') && lim <= 0) {
    stEl.innerText = 'กรุณากรอกราคา Limit ก่อนส่งคำสั่ง';
    stEl.style.color = '#f87171';
    return;
  }

  if (state.replay.active) {
    const c = getCandles();
    const curPrice = c[c.length - 1].close;
    const tid = state.replay.nextId++;
    if (side === 'BUY' || side === 'SELL') {
      state.replay.positions.push({ ticket: tid, type: side, volume: vol, price_open: curPrice, sl, tp, profit: 0 });
      stEl.innerText = `[SIM] ${side} ${vol} @ ${curPrice.toFixed(2)}`;
    } else {
      state.replay.pending.push({ ticket: tid, type: side, volume: vol, price_open: lim, sl, tp });
      stEl.innerText = `[SIM] ${side} ${vol} @ ${lim.toFixed(2)}`;
    }
    stEl.style.color = '#facc15';
    state.planSl = 0;
    document.getElementById('trSl').value = '';
    renderTradeBox();
    scheduleRender();
    return;
  }

  stEl.innerText = `Sending ${side}...`;
  stEl.style.color = '#93c5fd';
  const r = await fetch('/api/trade', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ side, volume: vol, limit_price: lim, sl, tp }),
  });
  const res = await r.json();
  if (res.ok) {
    stEl.innerText = `OK #${res.order} ${side} @ ${res.price}`;
    stEl.style.color = '#4ade80';
    state.planSl = 0;
    document.getElementById('trSl').value = '';
  } else {
    stEl.innerText = `ERR: ${res.error || res.comment}`;
    stEl.style.color = '#f87171';
  }
  refreshPositions();
}

async function closeTrade(ticket, isOrder, fraction = 1.0) {
  if (ticket === -888) {
    cancelStagedOrder();
    return;
  }
  if (ticket === -999) {
    state.planSl = 0;
    state.pendingOrderSide = null;
    document.getElementById('trSl').value = '';
    document.getElementById('tradeStatusTxt').innerText = 'ยกเลิกเส้น SL แล้ว';
    scheduleRender();
    return;
  }
  if (state.replay.active) {
    if (isOrder) {
      state.replay.pending = state.replay.pending.filter(o => o.ticket !== ticket);
    } else {
      const idx = state.replay.positions.findIndex(p => p.ticket === ticket);
      if (idx >= 0) {
        const p = state.replay.positions[idx];
        const frac = Math.min(1.0, Math.max(0.01, fraction));
        const closeVol = frac >= 0.99 ? p.volume : Math.min(p.volume, Math.max(0.01, Math.round(p.volume * frac * 100) / 100));
        const ratio = closeVol / Math.max(p.volume, 0.01);
        const realized = p.profit * ratio;
        state.replay.balance += realized;
        state.replay.closed.push(realized);
        if (closeVol >= p.volume - 0.001) {
          state.replay.positions.splice(idx, 1);
        } else {
          p.volume = Math.round((p.volume - closeVol) * 100) / 100;
          p.profit = Math.round((p.profit - realized) * 100) / 100;
        }
      }
    }
    renderTradeBox();
    scheduleRender();
    return;
  }

  let closeVol = 0;
  if (!isOrder && fraction < 0.99 && state.mt5Acc && state.mt5Acc.positions) {
    const pos = state.mt5Acc.positions.find(p => p.ticket === ticket);
    if (pos) {
      closeVol = Math.min(pos.volume, Math.max(0.01, Math.round(pos.volume * fraction * 100) / 100));
    }
  }
  await fetch('/api/close', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ ticket, is_order: isOrder, volume: closeVol }),
  });
  refreshPositions();
}

let atrGuardCfg = { auto_be: false, atr_trail: false, atr_tf: 'M15' };

function renderAtrGuardUI() {
  const bBe = document.getElementById('btnAutoBe');
  const bTr = document.getElementById('btnAtrTrail');
  const sel = document.getElementById('atrGuardTf');
  if (bBe) {
    const on = !!atrGuardCfg.auto_be;
    bBe.textContent = on ? '🛡 Auto-BE: ON' : '🛡 Auto-BE: OFF';
    bBe.style.background = on ? 'rgba(8,153,129,0.25)' : 'transparent';
    bBe.style.color = on ? '#34d399' : '#9ca3b5';
    bBe.style.borderColor = on ? '#089981' : '#2c3448';
  }
  if (bTr) {
    const on = !!atrGuardCfg.atr_trail;
    bTr.textContent = on ? '📈 ATR Trail: ON' : '📈 ATR Trail: OFF';
    bTr.style.background = on ? 'rgba(245,158,11,0.22)' : 'transparent';
    bTr.style.color = on ? '#fbbf24' : '#9ca3b5';
    bTr.style.borderColor = on ? '#d97706' : '#2c3448';
  }
  if (sel && atrGuardCfg.atr_tf) sel.value = atrGuardCfg.atr_tf;
}

async function loadAtrGuard() {
  try {
    const r = await fetch('/api/atr_guard');
    atrGuardCfg = await r.json();
    renderAtrGuardUI();
  } catch (e) {}
}

async function toggleAtrGuard(field) {
  atrGuardCfg[field] = !atrGuardCfg[field];
  renderAtrGuardUI();
  try {
    const r = await fetch('/api/atr_guard', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(atrGuardCfg)
    });
    const d = await r.json();
    if (d.config) { atrGuardCfg = d.config; renderAtrGuardUI(); }
    const stEl = document.getElementById('tradeStatusTxt');
    if (stEl) {
      stEl.innerText = `ATR Guard (${atrGuardCfg.atr_tf}): Auto-BE=${atrGuardCfg.auto_be ? 'ON' : 'OFF'} | Trail=${atrGuardCfg.atr_trail ? 'ON' : 'OFF'}`;
    }
  } catch (e) {}
}

async function setAtrGuardTf(tf) {
  atrGuardCfg.atr_tf = tf;
  try {
    const r = await fetch('/api/atr_guard', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(atrGuardCfg)
    });
    const d = await r.json();
    if (d.config) { atrGuardCfg = d.config; renderAtrGuardUI(); }
  } catch (e) {}
}

syncSubModeUI();
resizeCanvases();
loadModels();
loadAtrGuard();
loadChart(true);
refreshPositions();
setInterval(() => loadChart(false), 5000);
setInterval(() => refreshPositions(), 3000);
setInterval(() => { if (!state.replay.active && !state.dragTrade && state.bundle) scheduleRender(); }, 1000);
</script>
</body>
</html>
"""


def _read_llm_csv() -> dict[str, str]:
    lfile = COMMON_FILES / "mza_llm.csv"
    if not lfile.exists():
        lfile = OUTPUT_DIR / "mza_llm.csv"
    if lfile.exists():
        try:
            with lfile.open("r", encoding="utf-8") as f:
                rows = list(csv.DictReader(f, delimiter=";"))
                if rows:
                    return rows[0]
        except Exception:
            pass
    return {}


_TF_SIG_CACHE: dict[str, dict[str, Any]] = {}
_LAST_NOTIFIED_SIG: dict[str, tuple[int, str]] = {}
_LAST_SNIPER_ALERT: dict[str, int] = {}
_CHART_CACHE: dict[tuple, tuple[float, dict[str, Any]]] = {}
_S1_REJ_STATE: dict[str, Any] = {"ts": 0.0, "payload": None}


def _check_s1_reject(symbol: str) -> dict[str, Any]:
    """Detect S1 (1-second) MSS rejection inside active AI Zone or confirmed H4 SIG zone."""
    import time
    from datetime import datetime, timedelta, timezone
    import pandas as pd  # type: ignore

    now_ts = time.time()
    prev_p = _S1_REJ_STATE.get("payload")
    s1_mss_state = "NONE"
    buy_pct = 50
    in_zone_label = ""
    nearest_dist: float | None = None
    zones: list[tuple[str, float, float, str]] = []
    try:
        import MetaTrader5 as mt5  # type: ignore

        # Gather active zones (AI Zones from exact OUTPUT_DIR + confirmed H4 SIG)
        from engines.chart_data import OUTPUT_DIR as _CD_OUT
        zfile = _CD_OUT / "zones_output.json"
        if zfile.exists():
            try:
                zd = json.loads(zfile.read_text(encoding="utf-8"))
                for z in zd.get("zones", []):
                    if z.get("status") not in ("WEAKENED", "INVALIDATED"):
                        d = "BUY" if z.get("type") == "DEMAND" else "SELL"
                        zones.append((d, float(z["low"]), float(z["high"]), "AI Zone"))
            except Exception:
                pass
        h4s = _compute_active_tf_sig(symbol, "H4")
        if h4s and h4s.get("status") == "CONFIRMED":
            zones.append((str(h4s["direction"]), float(h4s["z_lo"]), float(h4s["z_hi"]), f"H4 {h4s['sig_type']}"))

        with MT5_LOCK:
            t_now = datetime.now(timezone.utc)
            ticks = mt5.copy_ticks_range(symbol, t_now - timedelta(seconds=210), t_now + timedelta(seconds=5), mt5.COPY_TICKS_ALL)
        if ticks is not None and len(ticks) >= 12:
            df = pd.DataFrame(ticks)
            df["dt"] = pd.to_datetime(df["time"], unit="s", utc=True)
            df["mid"] = 0.5 * (df["bid"] + df["ask"])
            # 15s tick direction proxy
            diffs = df["mid"].diff().dropna().tail(60)
            up_n = int((diffs > 0).sum())
            dn_n = int((diffs < 0).sum())
            if up_n + dn_n > 0:
                buy_pct = int(round(up_n / (up_n + dn_n) * 100))

            # Use 15-second candles (S15) with 6-bar lookback (90s structure) so MSS is not overly sensitive
            s1 = df.set_index("dt")["mid"].resample("15s").ohlc().dropna()
            if len(s1) >= 10:
                bar = s1.iloc[-2]
                prev6 = s1.iloc[-8:-2]
                atr = float((s1["high"] - s1["low"]).iloc[-10:-2].mean())
                b_lo, b_hi, b_cl, b_op = float(bar["low"]), float(bar["high"]), float(bar["close"]), float(bar["open"])
                body = abs(b_cl - b_op)

                # Compute nearest zone distance & whether inside a zone
                for (zd, zlo, zhi, src) in zones:
                    if b_lo <= zhi and b_hi >= zlo:
                        in_zone_label = f"อยู่ในโซน {zd} ({src})"
                        nearest_dist = 0.0
                        break
                    dist = min(abs(b_cl - zlo), abs(b_cl - zhi))
                    if nearest_dist is None or dist < nearest_dist:
                        nearest_dist = round(dist, 1)

                bull = atr > 0 and body > 0.65 * atr and b_cl > b_op and b_cl > float(prev6["high"].max())
                bear = atr > 0 and body > 0.65 * atr and b_cl < b_op and b_cl < float(prev6["low"].min())
                if bull:
                    s1_mss_state = "BULL"
                elif bear:
                    s1_mss_state = "BEAR"

                if bull or bear:
                    want = "BUY" if bull else "SELL"
                    for (zd, zlo, zhi, src) in zones:
                        if zd == want and b_lo <= zhi and b_hi >= zlo:
                            sl = round((zlo - 1.5) if want == "BUY" else (zhi + 1.5), 2)
                            risk = max(abs(b_cl - sl), 1.0)
                            tp2 = round((b_cl + 2.0 * risk) if want == "BUY" else (b_cl - 2.0 * risk), 2)
                            payload = {
                                "active": True, "direction": want, "source": src,
                                "entry": round(b_cl, 2), "sl": sl, "tp2": tp2,
                                "s1_mss": s1_mss_state, "buy_pct": buy_pct,
                            }
                            if now_ts - float(_S1_REJ_STATE.get("ts", 0.0)) >= 60.0:
                                notify_windows_async(
                                    f"⚡ S1 {want} REJECT ({src})",
                                    f"{symbol} เข้า ~{b_cl:.2f} | SL {sl:.2f} | TP(1:2) {tp2:.2f}",
                                )
                            _S1_REJ_STATE["ts"] = now_ts
                            _S1_REJ_STATE["payload"] = payload
                            return payload
    except Exception:
        pass
    if prev_p and (now_ts - float(_S1_REJ_STATE.get("ts", 0.0))) < 60.0:
        return prev_p
    return {
        "active": False,
        "zones_count": len(zones),
        "in_zone_label": in_zone_label,
        "nearest_dist": nearest_dist,
        "s1_mss": s1_mss_state,
        "buy_pct": buy_pct,
    }


def _open_sig_alert_window_async(url: str = "http://127.0.0.1:8765/sig_alert") -> None:
    """Launch Window 1 (compact SIG Alert Detail popup with sound) alongside the main chart window."""
    def _launch() -> None:
        import os as _os
        import subprocess as _sp
        import webbrowser as _wb
        from pathlib import Path as _Path
        profile_dir = _Path(__file__).resolve().parent / "cache" / "sig_alert_window_profile"
        profile_dir.mkdir(parents=True, exist_ok=True)
        candidates = [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        ]
        for exe in candidates:
            if _os.path.exists(exe):
                try:
                    _sp.Popen([
                        exe,
                        f"--app={url}",
                        f"--user-data-dir={profile_dir}",
                        "--window-size=500,740",
                        "--window-position=40,40",
                        "--no-first-run",
                    ])
                    return
                except Exception:
                    pass
        try:
            _wb.open(url)
        except Exception:
            pass
    threading.Thread(target=_launch, daemon=True).start()


def _compute_sig_internal_poc(
    mt5: Any, symbol: str, sig_time: int, bar_sec: int, lo_p: float, hi_p: float, sig_dir: str
) -> tuple[float, float, str, str, str]:
    """Compute strictly causal internal POC inside closed SIG bar from M15 (or M5) sub-bars."""
    rng_p = max(hi_p - lo_p, 1e-6)
    mid_p = (lo_p + hi_p) / 2.0
    try:
        from datetime import datetime as _dt, timezone as _tz
        sub_tf = mt5.TIMEFRAME_M15 if bar_sec <= 14400 else mt5.TIMEFRAME_H1
        t0 = _dt.fromtimestamp(sig_time, tz=_tz.utc)
        t1 = _dt.fromtimestamp(sig_time + bar_sec, tz=_tz.utc)
        sub_rates = mt5.copy_rates_range(symbol, sub_tf, t0, t1)
        if sub_rates is not None and len(sub_rates) >= 4:
            bins = [0.0] * 10
            for r in sub_rates:
                rt = int(r["time"])
                if rt < sig_time or rt >= sig_time + bar_sec:
                    continue
                typ = (float(r["high"]) + float(r["low"]) + float(r["close"])) / 3.0
                pos = ((typ - lo_p) / rng_p) if sig_dir == "BUY" else ((hi_p - typ) / rng_p)
                b = max(0, min(9, int(pos * 10.0)))
                bins[b] += float(r["tick_volume"])
            tot_v = sum(bins)
            if tot_v > 0:
                poc_bin = max(range(10), key=lambda k: bins[k])
                poc_pct = (poc_bin + 0.5) * 10.0  # 0%=base/post_wick, 100%=tip/close end
                poc_price = (lo_p + (poc_pct / 100.0) * rng_p) if sig_dir == "BUY" else (hi_p - (poc_pct / 100.0) * rng_p)
                if poc_pct < 35.0:
                    return (
                        round(poc_price, 2),
                        round(poc_pct, 1),
                        "BASE",
                        "ใต้แท่ง/ฐานแท่ง (ฐานแน่น · ผลักไกล)",
                        "ฐานแน่น แทบไม่กวาดไส้ ดักรับโซน 50%–60% ได้เลย ลุ้นผลักไกล (~2.25 ATR)",
                    )
                if poc_pct >= 65.0:
                    return (
                        round(poc_price, 2),
                        round(poc_pct, 1),
                        "TIP",
                        "ปลายแท่ง (รอกวาด 60–80% / ไส้)",
                        "ห้ามไล่ราคาปิด! รอกวาดลึก 60%–80% หรือแฉลบปลายไส้แล้วดึงกลับ (M5 MSS) ค่อยเข้า",
                    )
                return (
                    round(poc_price, 2),
                    round(poc_pct, 1),
                    "MID",
                    "กลางแท่ง (⚠ สู้กันไม่ขาด)",
                    "วอลุ่มกองกลางแท่ง (สถิติอ่อน) ต้องรอยืนยัน M5 MSS ชัดเจนก่อนเข้าเท่านั้น",
                )
    except Exception:
        pass
    return (round(mid_p, 2), 50.0, "MID", "กลางแท่ง (ข้อมูลย่อยไม่พอ)", "รอรีเทสโซน 60%–61.8% + M5 MSS")


def _compute_htf_confirm(mt5: Any, symbol: str, as_of_ts: int, sig_dir: str) -> tuple[int, bool, str]:
    """Strictly causal H6 / H8 / D1 confirmation using only closed HTF bars (close_time <= as_of_ts)."""
    tfs = [
        ("H6", mt5.TIMEFRAME_H6, 21600),
        ("H8", mt5.TIMEFRAME_H8, 28800),
        ("D1", mt5.TIMEFRAME_D1, 86400),
    ]
    sig_aligned: list[str] = []
    bias_aligned: list[str] = []
    for name, tf_c, sec in tfs:
        try:
            rr = mt5.copy_rates_from_pos(symbol, tf_c, 0, 28)
            if rr is None or len(rr) < 12:
                continue
            closed = [r for r in rr[:-1] if int(r["time"]) + sec <= as_of_ts]
            if len(closed) < 6:
                continue
            # 5-bar structure bias
            last5 = closed[-5:]
            mid5 = (max(float(r["high"]) for r in last5) + min(float(r["low"]) for r in last5)) / 2.0
            b_dir = "BUY" if float(closed[-1]["close"]) >= mid5 else "SELL"
            if b_dir == sig_dir:
                bias_aligned.append(name)
            # Active unbroken PAT2/PAT3 SIG in last 6 closed bars
            c_n = len(closed)
            for j in range(c_n - 1, max(c_n - 7, 2), -1):
                o0, h0, l0, c0 = float(closed[j]["open"]), float(closed[j]["high"]), float(closed[j]["low"]), float(closed[j]["close"])
                o1, c1 = float(closed[j - 1]["open"]), float(closed[j - 1]["close"])
                rng0 = max(h0 - l0, 1e-6)
                sd = ""
                if c1 < o1 and c0 > o0 and abs(c0 - o0) / rng0 >= 0.45 and c0 >= o1:
                    sd = "BUY"
                elif c1 > o1 and c0 < o0 and abs(c0 - o0) / rng0 >= 0.45 and c0 <= o1:
                    sd = "SELL"
                if sd:
                    pw = l0 if sd == "BUY" else h0
                    brk = any((sd == "BUY" and float(closed[k]["close"]) < pw) or (sd == "SELL" and float(closed[k]["close"]) > pw) for k in range(j + 1, c_n))
                    if not brk:
                        if sd == sig_dir:
                            sig_aligned.append(name)
                        break
        except Exception:
            continue
    all3_bias = len(bias_aligned) == 3
    if all3_bias:
        note = "🔥 H6+H8+D1 ตรงทางครบ 3 TF (ชุดใหญ่)"
    elif sig_aligned:
        note = f"✅ ตรงทาง {'+'.join(sig_aligned)}"
    elif bias_aligned:
        note = f"โครงสร้างตรง {'+'.join(bias_aligned)}"
    else:
        note = "สวน HTF (เก็บสั้นพอ)"
    return len(sig_aligned), all3_bias, note


def _select_left_wick_05_targets(
    mt5: Any, symbol: str, as_of_ts: int, lo_p: float, hi_p: float, sig_dir: str
) -> tuple[float, int, float | None]:
    """Class A Body-Collect 3-Part Target Selector: rank 0/5 lines inside SIG by Left-Side Wick Density (D1x4 + H1x1)."""
    rng_p = max(hi_p - lo_p, 1e-6)
    lo_b = (lo_p + 0.15 * rng_p) if sig_dir == "BUY" else (lo_p + 0.30 * rng_p)
    hi_b = (hi_p - 0.30 * rng_p) if sig_dir == "BUY" else (hi_p - 0.15 * rng_p)
    fallback = round((hi_p - 0.60 * rng_p) if sig_dir == "BUY" else (lo_p + 0.60 * rng_p), 2)
    try:
        r_d1 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_D1, 0, 70)
        r_h1 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H1, 0, 160)
        d1_cl = [r for r in (r_d1[:-1] if r_d1 is not None and len(r_d1) > 1 else []) if int(r["time"]) + 86400 <= as_of_ts][-60:]
        h1_cl = [r for r in (r_h1[:-1] if r_h1 is not None and len(r_h1) > 1 else []) if int(r["time"]) + 3600 <= as_of_ts][-120:]

        cands: list[tuple[int, float]] = []
        lv = round(lo_b / 5.0) * 5.0
        while lv <= hi_b + 1e-6:
            if lo_b <= lv <= hi_b:
                d1_hits = sum(1 for r in d1_cl if abs(float(r["low"]) - lv) <= 1.5 or abs(float(r["high"]) - lv) <= 1.5)
                h1_hits = sum(1 for r in h1_cl if abs(float(r["low"]) - lv) <= 1.5 or abs(float(r["high"]) - lv) <= 1.5)
                cands.append((4 * d1_hits + h1_hits, round(lv, 2)))
            lv += 5.0
        if cands:
            cands.sort(key=lambda x: x[0], reverse=True)
            main_sc, main_lv = cands[0]
            # Backup Re-entry level: deeper 0/5 line toward post_wick
            deeper = [lv for _sc, lv in cands[1:] if (lv < main_lv if sig_dir == "BUY" else lv > main_lv)]
            backup_lv = deeper[0] if deeper else (cands[1][1] if len(cands) > 1 else None)
            return main_lv, main_sc, backup_lv
    except Exception:
        pass
    return fallback, 0, None


def _compute_active_tf_sig(symbol: str, tf_name: str = "H4") -> dict[str, Any] | None:
    """Find latest H4/D1 SIG using verified Mae Pla patterns + internal POC + High-Low 60% retest + H6/H8/D1 confirm."""
    import time
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    now = time.time()
    cache_key = f"{symbol}:{tf_name}"
    cached = _TF_SIG_CACHE.get(cache_key)
    if cached and (now - float(cached.get("ts", 0.0))) < 30.0:
        return cached.get("data")
    result: dict[str, Any] | None = None
    try:
        import MetaTrader5 as mt5  # type: ignore

        tf_const = mt5.TIMEFRAME_D1 if tf_name == "D1" else mt5.TIMEFRAME_H4
        bar_sec = 86400 if tf_name == "D1" else 14400
        rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, 45)
        if rates is not None and len(rates) >= 22:
            # Closed bars only: 0 .. n-1 (index -1 is forming bar)
            n = len(rates) - 1
            o = [float(r["open"]) for r in rates[:n]]
            h = [float(r["high"]) for r in rates[:n]]
            l = [float(r["low"]) for r in rates[:n]]
            c = [float(r["close"]) for r in rates[:n]]
            t = [int(r["time"]) for r in rates[:n]]
            v = [float(r["tick_volume"]) for r in rates[:n]]
            rng = [max(h[k] - l[k], 1e-6) for k in range(n)]
            cur_close = float(rates[-1]["close"])

            # Scan closed bars from newest (n-1) down — draw zone immediately once SIG candle itself closes!
            for i in range(n - 1, 19, -1):
                atr = sum(rng[i - 10 : i]) / 10.0
                vol_ma = sum(v[i - 20 : i]) / 20.0
                vol_ratio = (v[i] / vol_ma) if vol_ma > 0 else 1.0
                rng_atr = rng[i] / max(atr, 1e-6)
                body = abs(c[i] - o[i])
                body_pct = body / rng[i]
                gap_prev = abs(o[i] - c[i - 1])

                sig_dir = ""
                sig_type = ""
                b2 = abs(c[i - 2] - o[i - 2])
                b1 = abs(c[i - 1] - o[i - 1])
                mid1 = (o[i - 1] + c[i - 1]) / 2.0
                mid0 = (o[i - 2] + c[i - 2]) / 2.0
                # PAT3-1 (Class A: >= 50% close of Red1/Green1)
                if c[i - 2] < o[i - 2] and b2 > 0.35 * atr and b1 <= 0.35 * rng[i - 1] and c[i] > o[i] and c[i] >= mid0:
                    sig_dir, sig_type = "BUY", "PAT3-1"
                elif c[i - 2] > o[i - 2] and b2 > 0.35 * atr and b1 <= 0.35 * rng[i - 1] and c[i] < o[i] and c[i] <= mid0:
                    sig_dir, sig_type = "SELL", "PAT3-1"
                # PAT3-2 skipped on H4 (empirically negative 8/8 filters in IS)
                elif tf_name == "D1" and c[i - 2] < o[i - 2] and c[i - 1] < o[i - 1] and c[i] > o[i] and c[i] >= mid0 and body >= 0.45 * atr:
                    sig_dir, sig_type = "BUY", "PAT3-2"
                elif tf_name == "D1" and c[i - 2] > o[i - 2] and c[i - 1] > o[i - 1] and c[i] < o[i] and c[i] <= mid0 and body >= 0.45 * atr:
                    sig_dir, sig_type = "SELL", "PAT3-2"
                # PAT3-3 (Class A: 2 bars combined close >= 50% of bar0)
                elif c[i - 2] < o[i - 2] and c[i - 1] > o[i - 1] and c[i - 1] < mid0 and c[i] > o[i] and c[i] >= mid0:
                    sig_dir, sig_type = "BUY", "PAT3-3"
                elif c[i - 2] > o[i - 2] and c[i - 1] < o[i - 1] and c[i - 1] > mid0 and c[i] < o[i] and c[i] <= mid0:
                    sig_dir, sig_type = "SELL", "PAT3-3"
                # PAT2 (Class A: 2-bar close >= 50% of prev bar body, gap <= 0.5 * ATR)
                elif c[i - 1] < o[i - 1] and c[i] > o[i] and body_pct >= 0.45 and gap_prev <= 0.5 * atr and c[i] >= mid1:
                    sig_dir, sig_type = "BUY", "PAT2"
                elif c[i - 1] > o[i - 1] and c[i] < o[i] and body_pct >= 0.45 and gap_prev <= 0.5 * atr and c[i] <= mid1:
                    sig_dir, sig_type = "SELL", "PAT2"
                # PAT1 on D1 (color-agnostic pinbar: wick >= 50% & >= 0.8 ATR)
                elif tf_name == "D1" and (min(o[i], c[i]) - l[i]) >= 0.50 * rng[i] and (min(o[i], c[i]) - l[i]) > (h[i] - max(o[i], c[i])) and rng[i] >= 0.8 * atr:
                    sig_dir, sig_type = "BUY", "PAT1"
                elif tf_name == "D1" and (h[i] - max(o[i], c[i])) >= 0.50 * rng[i] and (h[i] - max(o[i], c[i])) > (min(o[i], c[i]) - l[i]) and rng[i] >= 0.8 * atr:
                    sig_dir, sig_type = "SELL", "PAT1"
                if not sig_dir:
                    continue

                # High-Low Range Retest Levels + Class A Left-Side Wick 0/5 Target
                post_wick = l[i] if sig_dir == "BUY" else h[i]
                body_mid_sig = (o[i] + c[i]) / 2.0
                retest_50 = (h[i] - 0.50 * rng[i]) if sig_dir == "BUY" else (l[i] + 0.50 * rng[i])
                retest_60 = (h[i] - 0.60 * rng[i]) if sig_dir == "BUY" else (l[i] + 0.60 * rng[i])
                retest_618 = (h[i] - 0.618 * rng[i]) if sig_dir == "BUY" else (l[i] + 0.618 * rng[i])
                retest_80 = (h[i] - 0.80 * rng[i]) if sig_dir == "BUY" else (l[i] + 0.80 * rng[i])
                z_lo = post_wick if sig_dir == "BUY" else retest_50
                z_hi = retest_50 if sig_dir == "BUY" else post_wick

                target_05_main, target_05_score, target_05_backup = (
                    _select_left_wick_05_targets(mt5, symbol, t[i] + bar_sec, l[i], h[i], sig_dir)
                    if tf_name == "H4" else (round(retest_60, 2), 0, None)
                )

                # Class A: Post-SIG Wick Anchor = Low/High of bar i+1 once closed (with Body 50% "ซิกชนซิก" check!)
                anchor_price = post_wick
                body50_violated = False
                if i + 1 < n:
                    if (sig_dir == "BUY" and c[i + 1] < body_mid_sig) or (sig_dir == "SELL" and c[i + 1] > body_mid_sig):
                        body50_violated = True
                    else:
                        anchor_price = l[i + 1] if sig_dir == "BUY" else h[i + 1]

                # SL (Frame $3 + Structural Post-Wick) & Class A Cycle TP1/TP2 from anchor_price
                sl_frame_price = (target_05_main - 3.0) if sig_dir == "BUY" else (target_05_main + 3.0)
                sl_price = (post_wick - 0.15 * atr) if sig_dir == "BUY" else (post_wick + 0.15 * atr)
                cycle_t1_usd = 50.0 if tf_name == "D1" else 15.0    # D1 TP1 = 5,000 pts ($50), H4 TP1 = 1,500 pts ($15)
                cycle_target_usd = 100.0 if tf_name == "D1" else 30.0  # D1 TP2 = 10,000 pts ($100), H4 TP2 = 3,000 pts ($30)
                cycle_t1_price = (anchor_price + cycle_t1_usd) if sig_dir == "BUY" else (anchor_price - cycle_t1_usd)
                cycle_target_price = (anchor_price + cycle_target_usd) if sig_dir == "BUY" else (anchor_price - cycle_target_usd)
                tp1_price = cycle_t1_price
                tp2_price = cycle_target_price

                broken = body50_violated
                expired = False
                max_away_close = 0.0
                max_run_anchor = 0.0
                for k in range(i + 1, n):
                    if (sig_dir == "BUY" and c[k] < post_wick) or (sig_dir == "SELL" and c[k] > post_wick):
                        broken = True
                        break
                    away = (h[k] - c[i]) if sig_dir == "BUY" else (c[i] - l[k])
                    if away > max_away_close:
                        max_away_close = away
                    r_anc = (h[k] - anchor_price) if sig_dir == "BUY" else (anchor_price - l[k])
                    if r_anc > max_run_anchor:
                        max_run_anchor = r_anc
                if (sig_dir == "BUY" and cur_close < post_wick) or (sig_dir == "SELL" and cur_close > post_wick):
                    broken = True
                # For D1, skip broken SIGs so we keep tracking the latest active unbroken D1 cycle!
                if tf_name == "D1" and broken:
                    continue
                cur_away = (float(rates[-1]["high"]) - c[i]) if sig_dir == "BUY" else (c[i] - float(rates[-1]["low"]))
                cur_run_anc = (float(rates[-1]["high"]) - anchor_price) if sig_dir == "BUY" else (anchor_price - float(rates[-1]["low"]))
                cycle_run_usd = max(0.0, max(max_run_anchor, cur_run_anc))
                cycle_run_pts = int(round(cycle_run_usd * 100.0))
                cycle_rem_t1_pts = max(0, int(round((cycle_t1_usd - cycle_run_usd) * 100.0)))
                cycle_rem_pts = max(0, int(round((cycle_target_usd - cycle_run_usd) * 100.0)))
                cycle_hit_t1 = cycle_run_usd >= cycle_t1_usd
                cycle_exhausted = cycle_run_usd >= cycle_target_usd
                if max(max_away_close, cur_away) >= 1.2 * atr:
                    expired = True

                # Internal POC inside closed SIG bar + H6/H8/D1 causal confirmation
                poc_price, poc_pct, poc_zone, poc_label, entry_advice = _compute_sig_internal_poc(
                    mt5, symbol, t[i], bar_sec, l[i], h[i], sig_dir
                )
                htf_sig_cnt, htf_big_push, htf_note = (
                    _compute_htf_confirm(mt5, symbol, t[i] + bar_sec, sig_dir) if tf_name == "H4" else (0, False, "-")
                )

                # Quality grading per verified playbook
                thai_dt = _dt.fromtimestamp(t[i], tz=_tz.utc) + _td(hours=7)
                is_dead = thai_dt.hour in (3, 11)
                if (not is_dead) and (rng_atr >= 1.0 or sig_type == "PAT3-1") and vol_ratio >= 1.1 and (htf_sig_cnt >= 1 or poc_zone in ("BASE", "TIP")):
                    grade = "A+"
                elif (not is_dead) and (rng_atr >= 1.0 or sig_type == "PAT3-1") and poc_zone != "MID":
                    grade = "A"
                elif is_dead or poc_zone == "MID":
                    grade = "C"
                else:
                    grade = "B"

                # Check #3: did SIG wick touch a key AI Zone or 0/5 round level?
                at_key_zone = False
                try:
                    from engines.chart_data import OUTPUT_DIR as _CD_OUT2
                    zf2 = _CD_OUT2 / "zones_output.json"
                    if zf2.exists():
                        zd2 = json.loads(zf2.read_text(encoding="utf-8"))
                        want_zt = "DEMAND" if sig_dir == "BUY" else "SUPPLY"
                        for z in zd2.get("zones", []):
                            if z.get("status") not in ("WEAKENED", "INVALIDATED") and z.get("type") == want_zt:
                                if float(z["low"]) - 3.0 <= post_wick <= float(z["high"]) + 3.0:
                                    at_key_zone = True
                                    break
                except Exception:
                    pass
                rem5 = post_wick % 5.0
                at_05 = (rem5 <= 1.2) or (5.0 - rem5 <= 1.2)

                result = {
                    "symbol": symbol,
                    "tf": tf_name,
                    "direction": sig_dir,
                    "sig_type": sig_type,
                    "grade": grade,
                    "status": "BROKEN" if broken else ("EXPIRED" if expired else "CONFIRMED"),
                    "sig_time": t[i],
                    "sig_time_th": thai_dt.strftime("%Y-%m-%d %H:%M น."),
                    "active_from": t[i] + bar_sec,
                    "sig_open": round(o[i], 2),
                    "sig_high": round(h[i], 2),
                    "sig_low": round(l[i], 2),
                    "sig_close": round(c[i], 2),
                    "z_lo": round(z_lo, 2),
                    "z_hi": round(z_hi, 2),
                    "post_wick": round(post_wick, 2),
                    "anchor_price": round(anchor_price, 2),
                    "target_05_main": target_05_main,
                    "target_05_score": target_05_score,
                    "target_05_backup": target_05_backup,
                    "sl_frame_price": round(sl_frame_price, 2),
                    "retest_50": round(retest_50, 2),
                    "retest_60": round(retest_60, 2),
                    "retest_618": round(retest_618, 2),
                    "retest_80": round(retest_80, 2),
                    "sl_price": round(sl_price, 2),
                    "tp1_price": round(tp1_price, 2),
                    "tp2_price": round(tp2_price, 2),
                    "poc_price": poc_price,
                    "poc_pct": poc_pct,
                    "poc_zone": poc_zone,
                    "poc_label": poc_label,
                    "entry_advice": entry_advice,
                    "vol_ratio": round(vol_ratio, 2),
                    "rng_atr": round(rng_atr, 2),
                    "is_dead": is_dead,
                    "htf_note": htf_note,
                    "htf_big_push": htf_big_push,
                    "cycle_run_usd": round(cycle_run_usd, 2),
                    "cycle_run_pts": cycle_run_pts,
                    "cycle_t1_usd": cycle_t1_usd,
                    "cycle_t1_price": round(cycle_t1_price, 2),
                    "cycle_rem_t1_pts": cycle_rem_t1_pts,
                    "cycle_hit_t1": cycle_hit_t1,
                    "cycle_target_usd": cycle_target_usd,
                    "cycle_target_price": round(cycle_target_price, 2),
                    "cycle_rem_pts": cycle_rem_pts,
                    "cycle_exhausted": cycle_exhausted,
                    "at_key_zone": at_key_zone,
                    "at_05": at_05,
                }
                break
    except Exception:
        result = None
    _TF_SIG_CACHE[cache_key] = {"ts": now, "data": result}
    if result and result.get("status") == "CONFIRMED":
        sig_key = (int(result["sig_time"]), "CONFIRMED")
        prev_key = _LAST_NOTIFIED_SIG.get(cache_key)
        _LAST_NOTIFIED_SIG[cache_key] = sig_key
        if prev_key is not None and prev_key != sig_key:
            notify_windows_async(
                f"🧭 [{result['grade']}] {tf_name} {result['direction']} {result['sig_type']} · POC {result['poc_zone']}",
                f"{symbol} รีเทส 60–61.8%: {result['retest_60']}–{result['retest_618']} | POC: {result['poc_price']} ({result['poc_label']})",
            )
            try:
                from engines.email_notifier import send_sig_email_async
                send_sig_email_async(symbol, tf_name, result)
            except Exception:
                pass
            if tf_name == "H4":
                _open_sig_alert_window_async()
    return result


_H4_SIG_HIST_CACHE: dict[str, Any] = {"ts": 0.0, "data": []}


def _compute_h4_sig_history(symbol: str) -> list[dict[str, Any]]:
    """Return causal list of confirmed H4 SIGs (PAT2/PAT3) with end_time for Bar Replay."""
    import time
    now = time.time()
    if now - float(_H4_SIG_HIST_CACHE.get("ts", 0.0)) < 60.0 and _H4_SIG_HIST_CACHE.get("data"):
        return _H4_SIG_HIST_CACHE["data"]
    out: list[dict[str, Any]] = []
    try:
        import MetaTrader5 as mt5  # type: ignore
        rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H4, 0, 120)
        if rates is not None and len(rates) >= 20:
            n = len(rates) - 1
            o = [float(r["open"]) for r in rates[:n]]
            h = [float(r["high"]) for r in rates[:n]]
            l = [float(r["low"]) for r in rates[:n]]
            c = [float(r["close"]) for r in rates[:n]]
            t = [int(r["time"]) for r in rates[:n]]
            rng = [max(h[k] - l[k], 1e-6) for k in range(n)]
            for i in range(12, n):
                atr = sum(rng[i - 10 : i]) / 10.0
                body = abs(c[i] - o[i])
                bp = body / rng[i]
                gap = abs(o[i] - c[i - 1])
                b2, b1 = abs(c[i - 2] - o[i - 2]), abs(c[i - 1] - o[i - 1])
                sig_dir, sig_type = "", ""
                if c[i - 2] < o[i - 2] and b2 > 0.35 * atr and b1 <= 0.35 * rng[i - 1] and c[i] > o[i] and c[i] >= o[i - 2]:
                    sig_dir, sig_type = "BUY", "PAT3-1"
                elif c[i - 2] > o[i - 2] and b2 > 0.35 * atr and b1 <= 0.35 * rng[i - 1] and c[i] < o[i] and c[i] <= o[i - 2]:
                    sig_dir, sig_type = "SELL", "PAT3-1"
                elif c[i - 2] < o[i - 2] and c[i - 1] < o[i - 1] and c[i] > o[i] and c[i] >= o[i - 2] and body >= 0.45 * atr:
                    sig_dir, sig_type = "BUY", "PAT3-2"
                elif c[i - 2] > o[i - 2] and c[i - 1] > o[i - 1] and c[i] < o[i] and c[i] <= o[i - 2] and body >= 0.45 * atr:
                    sig_dir, sig_type = "SELL", "PAT3-2"
                elif c[i - 2] < o[i - 2] and c[i - 1] > o[i - 1] and c[i - 1] < o[i - 2] and c[i] > o[i] and c[i] >= o[i - 2]:
                    sig_dir, sig_type = "BUY", "PAT3-3"
                elif c[i - 2] > o[i - 2] and c[i - 1] < o[i - 1] and c[i - 1] > o[i - 2] and c[i] < o[i] and c[i] <= o[i - 2]:
                    sig_dir, sig_type = "SELL", "PAT3-3"
                elif c[i - 1] < o[i - 1] and c[i] > o[i] and bp >= 0.45 and gap <= 0.5 * atr and c[i] >= o[i - 1]:
                    sig_dir, sig_type = "BUY", "PAT2"
                elif c[i - 1] > o[i - 1] and c[i] < o[i] and bp >= 0.45 and gap <= 0.5 * atr and c[i] <= o[i - 1]:
                    sig_dir, sig_type = "SELL", "PAT2"
                if not sig_dir:
                    continue
                mid = (o[i] + c[i]) / 2.0
                pw = l[i] if sig_dir == "BUY" else h[i]
                z_lo, z_hi = (pw, mid) if sig_dir == "BUY" else (mid, pw)
                end_t = t[-1] + 86400 * 7
                for k in range(i + 1, n):
                    broken = (sig_dir == "BUY" and c[k] < pw) or (sig_dir == "SELL" and c[k] > pw)
                    away = (h[k] - c[i]) if sig_dir == "BUY" else (c[i] - l[k])
                    if broken or away >= 1.2 * atr:
                        end_t = t[k] + 14400
                        break
                out.append({
                    "direction": sig_dir,
                    "sig_type": sig_type,
                    "status": "CONFIRMED",
                    "sig_time": t[i],
                    "active_from": t[i] + 14400,
                    "end_time": end_t,
                    "z_lo": round(z_lo, 2),
                    "z_hi": round(z_hi, 2),
                    "post_wick": round(pw, 2),
                })
    except Exception:
        pass
    _H4_SIG_HIST_CACHE["ts"] = now
    _H4_SIG_HIST_CACHE["data"] = out
    return out


def _check_h4_m5_sniper_alert(symbol: str, h4_sig: dict[str, Any] | None, candles: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Fire Windows toast when latest CLOSED M5 bar triggers Engulfing/MSS inside CONFIRMED H4 SIG zone."""
    if not h4_sig or h4_sig.get("status") != "CONFIRMED" or len(candles) < 16:
        return None
    # Use latest CLOSED M5 bar (index -2; index -1 is currently forming)
    j = len(candles) - 2
    b = candles[j]
    prev = candles[j - 1]
    sig_dir = h4_sig["direction"]
    z_lo, z_hi = float(h4_sig["z_lo"]), float(h4_sig["z_hi"])

    # Check if price touched H4 SIG zone within last 3 closed M5 bars
    recent_lo = min(float(candles[k]["low"]) for k in range(j - 2, j + 1))
    recent_hi = max(float(candles[k]["high"]) for k in range(j - 2, j + 1))
    touched = (recent_lo <= z_hi and recent_hi >= z_lo)
    if not touched:
        return None

    o, h, l, c = float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"])
    po, pc = float(prev["open"]), float(prev["close"])
    body = abs(c - o)
    atr5 = sum(max(float(candles[k]["high"]) - float(candles[k]["low"]), 1e-6) for k in range(j - 10, j)) / 10.0

    prev5_hi = max(float(candles[k]["high"]) for k in range(j - 5, j))
    prev5_lo = min(float(candles[k]["low"]) for k in range(j - 5, j))

    trig_name = ""
    if sig_dir == "BUY":
        if c > o and c > prev5_hi and body > 0.5 * atr5:
            trig_name = "M5 MSS"
        elif pc < po and c > o and c >= po and body > 0.6 * atr5:
            trig_name = "M5 Engulfing"
    else:
        if c < o and c < prev5_lo and body > 0.5 * atr5:
            trig_name = "M5 MSS"
        elif pc > po and c < o and c <= po and body > 0.6 * atr5:
            trig_name = "M5 Engulfing"
    if not trig_name:
        # Class A Frame Brake on M5/M15: touch target 0/5 within Overlap $3 + color flip holding line!
        if h4_sig.get("d1_blocked"):
            return None
        lv_cands = [v for v in (h4_sig.get("target_05_main"), h4_sig.get("target_05_backup")) if v is not None]
        pb = candles[j - 1]
        for lv in lv_cands:
            lv_f = float(lv)
            if sig_dir == "BUY":
                touched = min(float(pb["low"]), float(b["low"])) <= lv_f + 0.35 and min(float(pb["low"]), float(b["low"])) >= lv_f - 3.0
                flipped = (c > o) and (c >= lv_f)
            else:
                touched = max(float(pb["high"]), float(b["high"])) >= lv_f - 0.35 and max(float(pb["high"]), float(b["high"])) <= lv_f + 3.0
                flipped = (c < o) and (c <= lv_f)
            if touched and flipped:
                trig_name = f"Frame Brake @ 0/5 ({lv_f:.0f})"
                break
    if not trig_name or h4_sig.get("d1_blocked"):
        return None

    if sig_dir == "BUY":
        sl = round(float(h4_sig.get("sl_frame_price") or (min(float(candles[k]["low"]) for k in range(j - 4, j + 1)) - 0.3 * atr5)), 2)
        tp2 = round(float(h4_sig.get("tp1_price") or (c + 15.0)), 2)
    else:
        sl = round(float(h4_sig.get("sl_frame_price") or (max(float(candles[k]["high"]) for k in range(j - 4, j + 1)) + 0.3 * atr5)), 2)
        tp2 = round(float(h4_sig.get("tp1_price") or (c - 15.0)), 2)

    bar_t = int(b["time"])
    if _LAST_SNIPER_ALERT.get(symbol) != bar_t:
        _LAST_SNIPER_ALERT[symbol] = bar_t
        notify_windows_async(
            f"🎯 จุดเข้า {sig_dir}: H4 {h4_sig['sig_type']} + {trig_name}",
            f"{symbol} เข้า ~{c:.2f} | SL กรอบ {sl:.2f} | TP1(1,500) {tp2:.2f}",
        )
        try:
            from engines.email_notifier import send_sig_email_async
            send_sig_email_async(symbol, f"H4+{trig_name}", h4_sig)
        except Exception:
            pass
        _open_sig_alert_window_async()
    return {"direction": sig_dir, "trigger": trig_name, "entry": round(c, 2), "sl": sl, "tp2": tp2, "time": bar_t}


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, obj: dict[str, Any], code: int = 200) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            raw = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if parsed.path == "/api/chart":
            qs = urllib.parse.parse_qs(parsed.query)
            tf = qs.get("tf", ["M5"])[0]
            bars = int(qs.get("bars", ["1500"])[0])
            fp_bars = int(qs.get("fp", ["500"])[0])
            step = float(qs.get("step", ["0.5"])[0])
            heat_bars = int(qs.get("heat", ["60"])[0])
            try:
                import time
                ckey = (SYMBOL, tf, bars, fp_bars, step, heat_bars)
                cached = _CHART_CACHE.get(ckey)
                now_ts = time.time()
                if cached and (now_ts - cached[0]) < 10.0:
                    bundle = cached[1]
                else:
                    with MT5_LOCK:
                        bundle = fetch_tv_chart_bundle(
                            SYMBOL, timeframe=tf, num_bars=bars, fp_bars=fp_bars, step=step, heat_bars=heat_bars
                        )
                        h4_s = _compute_active_tf_sig(SYMBOL, "H4")
                        d1_s = _compute_active_tf_sig(SYMBOL, "D1")
                        # Check #2: D1 5,000 / 10,000-pt ($50 / $100) Cycle Exhaustion Guard
                        if h4_s and h4_s.get("status") == "CONFIRMED" and d1_s and d1_s.get("status") != "BROKEN":
                            h4_s = dict(h4_s)
                            d1_run = int(d1_s.get("cycle_run_pts", 0))
                            d1_t1 = d1_s.get("cycle_t1_price", 0)
                            d1_t2 = d1_s.get("cycle_target_price", 0)
                            if h4_s["direction"] == d1_s["direction"]:
                                h4_s["d1_blocked"] = False
                                h4_s["d1_note"] = f"🔥 ตรงทาง D1 {d1_s['direction']} (วิ่ง {d1_run:,} จุด · เป้า 5k: {d1_t1} / 10k: {d1_t2})"
                            elif not d1_s.get("cycle_hit_t1", False):
                                h4_s["d1_blocked"] = True
                                h4_s["grade"] = "BLOCK"
                                h4_s["d1_note"] = f"🚫 ห้ามสวน D1 {d1_s['direction']} (เพิ่งวิ่ง {d1_run:,}/5,000 จุด · เป้า 5k: {d1_t1} / 10k: {d1_t2})"
                            elif not d1_s.get("cycle_exhausted", False):
                                h4_s["d1_blocked"] = False
                                h4_s["d1_note"] = f"⚠ D1 {d1_s['direction']} ถึง 5,000 จุดแล้ว ({d1_run:,} จุด) สวนสั้นได้ · เป้าเต็ม 10k: {d1_t2}"
                            else:
                                h4_s["d1_blocked"] = False
                                h4_s["d1_note"] = f"✅ D1 {d1_s['direction']} หมดแรงครบ 10,000 จุดแล้ว ({d1_run:,} จุด) สวนได้"
                        bundle["h4_sig"] = h4_s
                        bundle["h4_sig_list"] = _compute_h4_sig_history(SYMBOL)
                        bundle["d1_sig"] = d1_s
                        try:
                            from engines.maepla_frames import compute_maepla_frames
                            bundle["maepla_frames"] = compute_maepla_frames(SYMBOL)
                        except Exception:
                            bundle["maepla_frames"] = None
                        try:
                            from engines.chart_cycle import compute_mtf_chart_cycle
                            bundle["chart_cycle"] = compute_mtf_chart_cycle(SYMBOL)
                        except Exception:
                            bundle["chart_cycle"] = None
                        if tf in ("M5", "M15"):
                            bundle["sniper_signal"] = _check_h4_m5_sniper_alert(
                                SYMBOL, bundle["h4_sig"], bundle.get("candles") or []
                            )
                        try:
                            from engines.mars60_oscillator import compute_mars60_live
                            _c_list = bundle.get("candles") or []
                            _m5_h = float(_c_list[-2].get("high") or _c_list[-2].get("h")) if len(_c_list) >= 2 and isinstance(_c_list[-2], dict) else None
                            _m5_l = float(_c_list[-2].get("low") or _c_list[-2].get("l")) if len(_c_list) >= 2 and isinstance(_c_list[-2], dict) else None
                            bundle["mars60"] = compute_mars60_live(SYMBOL, m5_high=_m5_h, m5_low=_m5_l)
                        except Exception:
                            bundle["mars60"] = None
                    _CHART_CACHE[ckey] = (now_ts, bundle)
                self._send_json({"chart": bundle, "llm_csv": _read_llm_csv()})
            except Exception as e:
                self._send_json({"error": str(e)}, code=500)
            return

        if parsed.path == "/api/footprint":
            qs = urllib.parse.parse_qs(parsed.query)
            tf = qs.get("tf", ["M5"])[0]
            bars = int(qs.get("bars", ["14"])[0])
            step = float(qs.get("step", ["1.0"])[0])
            try:
                with MT5_LOCK:
                    fp = fetch_live_footprint(SYMBOL, timeframe=tf, num_bars=bars, step=step)
                self._send_json({"footprint": fp, "llm_csv": _read_llm_csv()})
            except Exception as e:
                self._send_json({"error": str(e)}, code=500)
            return

        if parsed.path == "/api/s1_reject":
            self._send_json(_check_s1_reject(SYMBOL))
            return

        if parsed.path == "/api/models":
            self._send_json({"models": list_ollama_models()})
            return

        if parsed.path == "/api/positions":
            with MT5_LOCK:
                try:
                    run_atr_guard_step(SYMBOL)
                except Exception:
                    pass
                res = get_account_and_orders(SYMBOL)
            self._send_json(res, code=200 if res.get("ok") else 500)
            return

        if parsed.path == "/api/atr_guard":
            self._send_json(load_atr_guard_config())
            return

        if parsed.path == "/api/telegram_config":
            self._send_json(load_telegram_config())
            return

        if parsed.path == "/sig_alert":
            from engines.sig_alert_page import SIG_ALERT_HTML
            raw = SIG_ALERT_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if parsed.path == "/api/sig_latest":
            try:
                with MT5_LOCK:
                    h4_s = _compute_active_tf_sig(SYMBOL, "H4")
                    d1_s = _compute_active_tf_sig(SYMBOL, "D1")
                    try:
                        from engines.chart_cycle import compute_mtf_chart_cycle
                        cc = compute_mtf_chart_cycle(SYMBOL)
                    except Exception:
                        cc = None
                if h4_s and h4_s.get("status") == "CONFIRMED" and d1_s and d1_s.get("status") != "BROKEN":
                    h4_s = dict(h4_s)
                    d1_run = int(d1_s.get("cycle_run_pts", 0))
                    d1_t1 = d1_s.get("cycle_t1_price", 0)
                    d1_t2 = d1_s.get("cycle_target_price", 0)
                    if h4_s["direction"] == d1_s["direction"]:
                        h4_s["d1_blocked"] = False
                        h4_s["d1_note"] = f"🔥 ตรงทาง D1 {d1_s['direction']} (วิ่ง {d1_run:,} จุด · เป้า 5k: {d1_t1} / 10k: {d1_t2})"
                    elif not d1_s.get("cycle_hit_t1", False):
                        h4_s["d1_blocked"] = True
                        h4_s["grade"] = "BLOCK"
                        h4_s["d1_note"] = f"🚫 ห้ามสวน D1 {d1_s['direction']} (เพิ่งวิ่ง {d1_run:,}/5,000 จุด · เป้า 5k: {d1_t1} / 10k: {d1_t2})"
                    elif not d1_s.get("cycle_exhausted", False):
                        h4_s["d1_blocked"] = False
                        h4_s["d1_note"] = f"⚠ D1 {d1_s['direction']} ถึง 5,000 จุดแล้ว ({d1_run:,} จุด) สวนสั้นได้ · เป้าเต็ม 10k: {d1_t2}"
                    else:
                        h4_s["d1_blocked"] = False
                        h4_s["d1_note"] = f"✅ D1 {d1_s['direction']} หมดแรงครบ 10,000 จุดแล้ว ({d1_run:,} จุด) สวนได้"
                self._send_json({"ok": True, "h4_sig": h4_s, "d1_sig": d1_s, "chart_cycle": cc})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=500)
            return

        if parsed.path == "/api/email_config":
            from engines.email_notifier import load_email_config
            self._send_json(load_email_config(mask_password=True))
            return

        if parsed.path == "/api/mss_alert_config":
            self._send_json(load_mss_alert_config())
            return

        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:
        if self.path == "/api/trade":
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8", errors="ignore")
            try:
                p = json.loads(body)
                with MT5_LOCK:
                    res = send_manual_order(
                        symbol=SYMBOL,
                        side=str(p.get("side", "")),
                        volume=float(p.get("volume", 0.01)),
                        limit_price=float(p.get("limit_price", 0)) or None,
                        sl=float(p.get("sl", 0)) or None,
                        tp=float(p.get("tp", 0)) or None,
                    )
                self._send_json(res)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=400)
            return

        if self.path == "/api/close":
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8", errors="ignore")
            try:
                p = json.loads(body)
                with MT5_LOCK:
                    res = close_or_cancel(
                        SYMBOL,
                        int(p["ticket"]),
                        bool(p.get("is_order", False)),
                        close_volume=float(p.get("volume", 0)) or None,
                    )
                self._send_json(res)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=400)
            return

        if self.path == "/api/modify":
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8", errors="ignore")
            try:
                p = json.loads(body)
                with MT5_LOCK:
                    res = modify_position_or_order(
                        symbol=SYMBOL,
                        ticket=int(p["ticket"]),
                        is_order=bool(p.get("is_order", False)),
                        price=float(p.get("price", 0)) or None,
                        sl=float(p.get("sl", 0)) or None,
                        tp=float(p.get("tp", 0)) or None,
                    )
                self._send_json(res)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=400)
            return

        if self.path == "/api/command":
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8", errors="ignore")
            try:
                cmd = json.loads(body).get("command", "").strip()
            except Exception:
                cmd = ""
            if cmd:
                COMMON_FILES.mkdir(parents=True, exist_ok=True)
                (COMMON_FILES / "mza_command.txt").write_text(cmd, encoding="utf-8")
            self._send_json({"ok": True, "command": cmd})
            return

        if self.path == "/api/atr_guard":
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8", errors="ignore")
            try:
                cfg = save_atr_guard_config(json.loads(body))
                self._send_json({"ok": True, "config": cfg})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=400)
            return

        if self.path == "/api/telegram_config":
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8", errors="ignore")
            try:
                cfg = save_telegram_config(json.loads(body))
                self._send_json({"ok": True, "config": cfg})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=400)
            return

        if self.path == "/api/telegram_send_now":
            try:
                zpath = OUTPUT_DIR / "zones.json"
                if not zpath.exists():
                    self._send_json({"ok": False, "error": "ยังไม่มีข้อมูลโซนใน zones.json"}, code=404)
                    return
                res = json.loads(zpath.read_text(encoding="utf-8"))
                out = dispatch_telegram_signals(res, force=True)
                self._send_json(out, code=200 if out.get("ok") else 400)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=500)
            return

        if self.path == "/api/utad_spring_alert":
            try:
                d = json.loads(body or "{}")
                kind = str(d.get("kind", "SPRING/UTAD"))
                side = str(d.get("direction", ""))
                tf_lbl = str(d.get("tf", "M5"))
                poc = str(d.get("poc", "-"))
                px = str(d.get("price", "-"))
                notify_windows_async(
                    f"🎯 {kind} + MSS ({side} · {tf_lbl})",
                    f"{SYMBOL} ราคา {px} | รอรีเทส POC {poc} (เป้า RR 1:1.5 - 1:2)",
                )
                self._send_json({"ok": True})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=500)
            return

        if self.path == "/api/mss_alert_config":
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8", errors="ignore")
            try:
                cfg = save_mss_alert_config(json.loads(body))
                self._send_json({"ok": True, "config": cfg})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=400)
            return

        if self.path == "/api/open_sig_window":
            _open_sig_alert_window_async()
            self._send_json({"ok": True})
            return

        if self.path == "/api/email_config":
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8", errors="ignore")
            try:
                from engines.email_notifier import save_email_config
                cfg = save_email_config(json.loads(body or "{}"))
                self._send_json({"ok": True, "config": cfg})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=400)
            return

        if self.path == "/api/email_test":
            try:
                from engines.email_notifier import format_sig_email, load_email_config, send_email_sync
                with MT5_LOCK:
                    h4_s = _compute_active_tf_sig(SYMBOL, "H4")
                if h4_s:
                    subj, txt = format_sig_email(SYMBOL, "H4", h4_s)
                    subj = "[TEST] " + subj
                else:
                    subj = f"[TEST] ทดสอบแจ้งเตือน H4 SIG · {SYMBOL}"
                    txt = "ระบบแจ้งเตือน Email / iCloud Mail ของ XAUUSD AI Suite พร้อมใช้งานแล้วครับ"
                ok, msg = send_email_sync(subj, txt, load_email_config(mask_password=False))
                self._send_json({"ok": ok, "message": msg}, code=200 if ok else 400)
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=500)
            return

        if self.path == "/api/mss_notify_test":
            notify_windows_async("MSS Alert พร้อมใช้งาน", "ระบบจะเด้งแจ้งเตือนผ่าน Windows ทันทีเมื่อเกิด MSS ใหม่", sound=True)
            self._send_json({"ok": True})
            return
        self.send_response(404)
        self.end_headers()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    url = f"http://127.0.0.1:{args.port}"
    log.info("TradingView-style Pro Chart running at %s", url)
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), DashboardHandler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
