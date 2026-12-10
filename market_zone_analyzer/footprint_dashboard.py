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
from engines.chart_data import fetch_tv_chart_bundle
from engines.footprint import fetch_live_footprint
from engines.llm_analyst import list_ollama_models
from engines.mt5_trader import close_or_cancel, get_account_and_orders, modify_position_or_order, send_manual_order

log = setup_logger("mza.footprint_ui")
COMMON_FILES = Path.home() / "AppData" / "Roaming" / "MetaQuotes" / "Terminal" / "Common" / "Files"
MT5_LOCK = threading.Lock()

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="th">
<head>
<meta charset="utf-8">
<title>XAUUSDm Pro Terminal — TradingView + Heatmap + Footprint + AI</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: #0b0e14; color: #d1d4dc; font-family: 'Segoe UI', Tahoma, sans-serif; height: 100vh; display: flex; flex-direction: column; overflow: hidden; user-select: none; }
  header { background: #131722; border-bottom: 1px solid #2a2e39; padding: 6px 12px; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
  .brand { display: flex; align-items: center; gap: 10px; }
  .brand h1 { font-size: 14px; font-weight: 700; color: #f0b90b; }
  .price-pill { font-size: 15px; font-weight: 700; color: #2962ff; font-family: Consolas, monospace; background: #1e222d; padding: 2px 8px; border-radius: 4px; }
  .badge { font-size: 11px; padding: 2px 8px; border-radius: 10px; background: #1e222d; color: #8ab4f8; border: 1px solid #2962ff44; }
  .toolbar { display: flex; align-items: center; gap: 6px; font-size: 12px; flex-wrap: wrap; }
  .tf-btn, .lyr-btn { background: #1e222d; color: #b2b5be; border: 1px solid #2a2e39; border-radius: 4px; padding: 4px 8px; cursor: pointer; font-size: 11px; font-weight: 600; }
  .tf-btn.active { background: #2962ff; color: #fff; border-color: #2962ff; }
  .lyr-btn.active { background: #1b3a2b; color: #4ade80; border-color: #2ea043; }
  .lyr-btn.heat.active { background: #3b1d2a; color: #fb923c; border-color: #ea580c; }
  select, input { background: #1e222d; color: #d1d4dc; border: 1px solid #2a2e39; border-radius: 4px; padding: 4px 7px; font-size: 12px; }
  .btn-green { background: #089981; color: #fff; border: none; border-radius: 4px; padding: 5px 10px; cursor: pointer; font-weight: 600; font-size: 12px; }

  .workspace { flex: 1; display: grid; grid-template-columns: 44px 1fr 330px; min-height: 0; }
  .draw-bar { background: #131722; border-right: 1px solid #2a2e39; display: flex; flex-direction: column; align-items: center; padding: 8px 4px; gap: 6px; }
  .tool-btn { width: 34px; height: 34px; border-radius: 6px; border: 1px solid transparent; background: transparent; color: #9ca3af; cursor: pointer; font-size: 11px; font-weight: 700; display: flex; align-items: center; justify-content: center; }
  .tool-btn:hover { background: #1e222d; color: #fff; }
  .tool-btn.active { background: #2962ff33; color: #60a5fa; border-color: #2962ff; }

  .chart-area { position: relative; display: flex; flex-direction: column; min-width: 0; min-height: 0; background: #131720; }
  #ohlcHud { position: absolute; top: 8px; left: 10px; z-index: 5; font-family: Consolas, monospace; font-size: 11px; color: #d1d4dc; background: rgba(19,23,32,0.82); padding: 4px 8px; border-radius: 4px; pointer-events: none; }
  #mainCanvas { width: 100%; flex: 1; min-height: 180px; display: block; cursor: crosshair; background: #131720; }
  #paneSplitter { height: 5px; background: #1b202b; border-top: 1px solid #2a2e39; border-bottom: 1px solid #2a2e39; cursor: ns-resize; }
  #paneSplitter:hover { background: #00e5ff; }
  .sub-pane { display: flex; flex-direction: column; background: #131720; }
  .sub-hdr { height: 22px; background: #161b24; border-bottom: 1px solid #242936; padding: 0 10px; display: flex; align-items: center; justify-content: space-between; font-size: 11px; color: #9ca3af; }
  #deltaCanvas { width: 100%; display: block; background: #131720; }

  .sidebar { background: #131722; border-left: 1px solid #2a2e39; display: flex; flex-direction: column; min-height: 0; }
  .side-sec { padding: 9px 11px; border-bottom: 1px solid #2a2e39; }
  .side-sec h2 { font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; color: #787b86; margin-bottom: 5px; }
  .ai-text { font-size: 12px; color: #d1d4dc; line-height: 1.4; }
  .ai-reply { font-size: 12px; color: #60a5fa; margin-top: 4px; line-height: 1.35; }
  .cmd-box { display: flex; gap: 5px; margin-top: 6px; }
  .cmd-box input { flex: 1; }
  .zones-list { flex: 1; overflow-y: auto; padding: 8px 10px; display: flex; flex-direction: column; gap: 6px; }
  .zone-card { background: #0b0e14; border: 1px solid #2a2e39; border-left-width: 4px; border-radius: 5px; padding: 7px 9px; font-size: 12px; cursor: pointer; }
  .zone-card:hover { border-color: #4b5563; }
  .zone-card.DEMAND { border-left-color: #089981; }
  .zone-card.SUPPLY { border-left-color: #f23645; }
  .z-top { display: flex; justify-content: space-between; font-weight: 700; margin-bottom: 2px; }
  .z-meta { font-size: 11px; color: #8b949e; }
  .z-ai { font-size: 11px; color: #79c0ff; margin-top: 3px; }
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>XAUUSDm Pro Chart</h1>
    <span class="price-pill" id="lastClose">---</span>
    <span class="badge" id="srcNote">Tick-Rule &amp; Density Proxy (MT5 CFD)</span>
  </div>
  <div class="toolbar">
    <button class="tf-btn" onclick="setTf('M1', this)">M1</button>
    <button class="tf-btn active" onclick="setTf('M5', this)">M5</button>
    <button class="tf-btn" onclick="setTf('M15', this)">M15</button>
    <button class="tf-btn" onclick="setTf('H1', this)">H1</button>
    <button class="tf-btn" onclick="setTf('H4', this)">H4</button>
    <span style="color:#2a2e39">|</span>
    <button class="lyr-btn" id="btnReplay" onclick="toggleReplay()" style="color:#facc15;border-color:#ca8a04;">Backtest / Replay</button>
    <span style="color:#2a2e39">|</span>
    <button class="lyr-btn heat active" id="btnHeat" onclick="toggleLayer('heat', this)">Heatmap</button>
    <button class="lyr-btn active" id="btnZones" onclick="toggleLayer('zones', this)">Zones</button>
    <button class="lyr-btn active" id="btnStruct" onclick="toggleLayer('struct', this)">Structure</button>
    <button class="lyr-btn active" id="btnVpLines" onclick="toggleLayer('vpLines', this)">VP Lines</button>
    <button class="lyr-btn" id="btnVp" onclick="toggleLayer('vp', this)">VP Bars</button>
    <button class="lyr-btn active" id="btnFp" onclick="toggleLayer('fp', this)">Footprint</button>
    <button class="lyr-btn active" id="btnSpots" onclick="toggleLayer('spots', this)">+/- Spots</button>
    <span style="color:#2a2e39">|</span>
    Step:
    <select id="stepSel" onchange="loadChart()">
      <option value="0.25">0.25</option>
      <option value="0.5" selected>0.50</option>
      <option value="1.0">1.00</option>
      <option value="2.0">2.00</option>
    </select>
    FP:
    <select id="fpSel" onchange="loadChart(false)">
      <option value="300">300b</option>
      <option value="500" selected>500b</option>
      <option value="1000">1000b</option>
      <option value="1500">1500b</option>
    </select>
    Bars:
    <select id="barsSel" onchange="loadChart(true)">
      <option value="500">500</option>
      <option value="1500" selected>1500</option>
      <option value="3000">3000</option>
    </select>
    <button class="btn-green" onclick="openIndModal()">+ Indicators</button>
    <button class="btn-green" style="background:#374151" onclick="zoomStep(0.8)" title="Zoom In">+</button>
    <button class="btn-green" style="background:#374151" onclick="zoomStep(1.25)" title="Zoom Out">-</button>
    <button class="lyr-btn active" id="btnAutoY" onclick="toggleAutoY()" title="Auto-fit Price Axis">Auto Y</button>
    <button class="btn-green" style="background:#7c3aed" onclick="zoomFootprint()">FP Zoom</button>
    <button class="btn-green" style="background:#2962ff" onclick="resetView()">Fit</button>
    <button class="btn-green" style="background:#b91c1c" onclick="clearDrawings()" title="ลบวัตถุที่วาดทั้งหมด">ลบเส้นทั้งหมด</button>
  </div>
</header>

<!-- Indicators Modal -->
<div id="indModal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,0.65);z-index:50;align-items:center;justify-content:center;">
  <div style="background:#131722;border:1px solid #2a2e39;border-radius:8px;width:420px;max-width:94vw;padding:16px;box-shadow:0 12px 40px rgba(0,0,0,0.6);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
      <h3 style="font-size:14px;color:#f0b90b;">Indicators &amp; Custom Slot</h3>
      <button onclick="closeIndModal()" style="background:none;border:none;color:#9ca3af;font-size:16px;cursor:pointer;">✕</button>
    </div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;font-size:12px;margin-bottom:12px;">
      <label><input type="checkbox" id="ind-heat" checked onchange="syncIndCheck('heat', this.checked)"> Liquidity Heatmap</label>
      <label><input type="checkbox" id="ind-zones" checked onchange="syncIndCheck('zones', this.checked)"> Key Zones (AI)</label>
      <label><input type="checkbox" id="ind-struct" checked onchange="syncIndCheck('struct', this.checked)"> Market Structure</label>
      <label><input type="checkbox" id="ind-vp" checked onchange="syncIndCheck('vp', this.checked)"> Volume Profile</label>
      <label><input type="checkbox" id="ind-fp" checked onchange="syncIndCheck('fp', this.checked)"> Order Flow Footprint</label>
      <label><input type="checkbox" id="ind-ema20" onchange="toggleBuiltIn('ema20', this.checked)"> EMA 20</label>
      <label><input type="checkbox" id="ind-ema50" onchange="toggleBuiltIn('ema50', this.checked)"> EMA 50</label>
      <label><input type="checkbox" id="ind-ema200" onchange="toggleBuiltIn('ema200', this.checked)"> EMA 200</label>
      <label><input type="checkbox" id="ind-bb" onchange="toggleBuiltIn('bb', this.checked)"> Bollinger Bands (20,2)</label>
      <label style="grid-column:span 2;"><input type="checkbox" id="ind-macdl" onchange="toggleBuiltIn('macdl', this.checked)"> MACD Leader [LazyBear] (Sub-pane)</label>
    </div>
    <div id="macdlSettings" style="border-top:1px solid #2a2e39;padding:8px 0;margin-bottom:4px;font-size:11px;display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
      <span style="color:#f0b90b;font-weight:600;">MACDL:</span>
      Fast <input id="macdlShort" type="number" min="1" value="12" onchange="updateMacdlCfg()" style="width:46px;padding:2px 4px;">
      Slow <input id="macdlLong" type="number" min="1" value="26" onchange="updateMacdlCfg()" style="width:46px;padding:2px 4px;">
      Sig <input id="macdlSig" type="number" min="1" value="9" onchange="updateMacdlCfg()" style="width:44px;padding:2px 4px;">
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

<div class="workspace">
  <div class="draw-bar">
    <button class="tool-btn active" id="tool-cursor" title="Crosshair / Pan" onclick="setTool('cursor', this)">+</button>
    <button class="tool-btn" id="tool-measure" title="Measure / Ruler (2 clicks)" onclick="setTool('measure', this)">📏</button>
    <button class="tool-btn" id="tool-hline" title="Horizontal Line" onclick="setTool('hline', this)">—</button>
    <button class="tool-btn" id="tool-trend" title="Trendline (2 clicks)" onclick="setTool('trend', this)">／</button>
    <button class="tool-btn" id="tool-box" title="Rectangle Box (2 clicks)" onclick="setTool('box', this)">▭</button>
    <button class="tool-btn" id="tool-fib" title="Fib Retracement + ATH Ext (2 clicks)" onclick="setTool('fib', this)">Fib</button>
    <button class="tool-btn" id="tool-erase" title="Delete clicked drawing (or Right-Click)" onclick="setTool('erase', this)" style="color:#fbbf24;">⌫</button>
    <button class="tool-btn" title="Undo last drawing" onclick="undoDrawing()" style="margin-top:auto;color:#93c5fd;">↶</button>
    <button class="tool-btn" title="Clear All Drawings" onclick="clearDrawings()" style="color:#f87171;">✕</button>
  </div>

  <div class="chart-area">
    <div id="replayBar" style="display:none;background:#1a2030;border-bottom:1px solid #2a2e39;padding:5px 10px;align-items:center;gap:8px;font-size:11px;flex-wrap:wrap;">
      <b style="color:#facc15;">BACKTEST REPLAY</b>
      <button class="tf-btn" onclick="replayJump(20)">|&lt;</button>
      <button class="tf-btn" onclick="replayStep(-1)">&lt;</button>
      <button class="btn-green" id="btnPlayReplay" onclick="toggleReplayPlay()" style="padding:3px 9px;">▶ Play</button>
      <button class="tf-btn" onclick="replayStep(1)">&gt;</button>
      <input id="replaySlider" type="range" min="20" max="100" value="100" oninput="onReplaySlide(this.value)" style="width:160px;">
      Speed:
      <select id="replaySpeed" style="padding:2px 4px;font-size:11px;">
        <option value="1000">1.0s</option>
        <option value="500" selected>0.5s</option>
        <option value="200">0.2s</option>
      </select>
      <span id="replayStats" style="color:#93c5fd;margin-left:auto;">Sim Bal: $10,000.00 | Trades: 0 | Win: 0%</span>
      <button class="tf-btn" onclick="toggleReplay()" style="background:#b91c1c;color:#fff;">Live</button>
    </div>
    <div id="ohlcHud">Loading XAUUSDm...</div>
    <div id="tvQuickTrade" style="position:absolute;top:34px;left:10px;z-index:6;display:flex;align-items:center;gap:4px;background:rgba(19,23,34,0.88);border:1px solid #2a2e39;border-radius:5px;padding:3px 5px;font-size:11px;">
      <button onclick="stageOrder('SELL')" style="background:#ef4444;color:#fff;border:none;border-radius:3px;padding:3px 8px;font-weight:700;cursor:pointer;">SELL <span id="qbBid">-</span></button>
      <input id="qbLot" type="number" step="0.01" min="0.01" value="0.01" onchange="document.getElementById('trLot').value=this.value" style="width:48px;text-align:center;padding:2px;">
      <button onclick="stageOrder('BUY')" style="background:#089981;color:#fff;border:none;border-radius:3px;padding:3px 8px;font-weight:700;cursor:pointer;">BUY <span id="qbAsk">-</span></button>
      <button onclick="stageOrder('BUY_LIMIT')" style="background:#0e7490;color:#fff;border:none;border-radius:3px;padding:3px 6px;font-weight:600;cursor:pointer;">B.LIM</button>
      <button onclick="stageOrder('SELL_LIMIT')" style="background:#b45309;color:#fff;border:none;border-radius:3px;padding:3px 6px;font-weight:600;cursor:pointer;">S.LIM</button>
    </div>
    <div id="stagedConfirmBar" style="display:none;position:absolute;top:68px;left:10px;z-index:6;align-items:center;gap:6px;background:rgba(20,27,45,0.95);border:1px solid #facc15;border-radius:5px;padding:4px 8px;font-size:11px;">
      <span id="stagedSummaryTxt" style="color:#facc15;font-weight:700;">ลากเส้น Entry / SL / TP บนกราฟ</span>
      <button onclick="confirmStagedOrder()" style="background:#16a34a;color:#fff;border:none;border-radius:4px;padding:3px 10px;font-weight:700;cursor:pointer;">✓ ยืนยัน</button>
      <button onclick="cancelStagedOrder()" style="background:#7f1d1d;color:#fca5a5;border:none;border-radius:4px;padding:3px 8px;font-weight:700;cursor:pointer;">✕ ยกเลิก</button>
    </div>
    <div id="tvChartMenu" style="display:none;position:fixed;z-index:60;background:#1e222d;border:1px solid #3b82f6;border-radius:6px;padding:4px;min-width:190px;box-shadow:0 10px 30px rgba(0,0,0,0.65);font-size:12px;"></div>
    <canvas id="mainCanvas"></canvas>
    <div id="paneSplitter" title="ลากขึ้น-ลงเพื่อปรับขนาดหน้าต่างอินดี้"></div>
    <div class="sub-pane" id="subPane">
      <div class="sub-hdr">
        <div style="display:flex;align-items:center;gap:6px;min-width:0;overflow:hidden;">
          <button class="lyr-btn active" id="subMode-delta" onclick="setSubMode('delta')" style="padding:1px 7px;">Delta</button>
          <button class="lyr-btn" id="subMode-macdl" onclick="setSubMode('macdl')" style="padding:1px 7px;">MACD Leader</button>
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
  layers: { heat: true, zones: true, struct: true, vpLines: true, vp: false, fp: true, spots: true },
  tool: 'cursor',
  viewStart: 0,
  viewCount: 65,
  mouseX: -1,
  mouseY: -1,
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
  builtIn: JSON.parse(localStorage.getItem('mza_builtin') || '{"ema20":false,"ema50":false,"ema200":false,"bb":false,"macdl":false}'),
  macdlCfg: JSON.parse(localStorage.getItem('mza_macdl_cfg') || '{"short":12,"long":26,"sig":9,"showMACD":false,"showSignal":false}'),
  ictCfg: JSON.parse(localStorage.getItem('mza_ict_cfg') || '{"showPD":true,"showPW":true,"showOpens":true,"showADR":false,"showOTE":true,"showWyckoff":true,"showFVG":true,"showIFVG":true,"showOB":true,"colPD":"#b2b5be","colPW":"#42a5f5","colOpen":"#ffca28","colADR":"#26c6da","colObBull":"#10b981","colObBear":"#ef4444","obAlpha":10,"colFvgBull":"#089981","colFvgBear":"#f23645","colIfvgBull":"#00bcd4","colIfvgBear":"#ff9800"}'),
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
  replay: { active: false, idx: 0, timer: null, balance: 10000, closed: [], positions: [], pending: [], nextId: 1 },
};

function getCandles() {
  if (!state.bundle || !state.bundle.candles) return [];
  if (!state.replay.active) return state.bundle.candles;
  return state.bundle.candles.slice(0, Math.max(20, Math.min(state.bundle.candles.length, state.replay.idx + 1)));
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
  document.getElementById('ind-vp').checked = state.layers.vp;
  document.getElementById('ind-fp').checked = state.layers.fp;
  ['ema20','ema50','ema200','bb','macdl'].forEach(k => {
    const el = document.getElementById('ind-' + k);
    if (el) el.checked = !!state.builtIn[k];
  });
  document.getElementById('macdlShort').value = state.macdlCfg.short || 12;
  document.getElementById('macdlLong').value = state.macdlCfg.long || 26;
  document.getElementById('macdlSig').value = state.macdlCfg.sig || 9;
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
  localStorage.setItem('mza_ict_cfg', JSON.stringify(state.ictCfg));
  scheduleRender();
}
function syncIndCheck(name, val) {
  state.layers[name] = val;
  const btnMap = { heat: 'btnHeat', zones: 'btnZones', struct: 'btnStruct', vp: 'btnVp', fp: 'btnFp' };
  const btn = document.getElementById(btnMap[name]);
  if (btn) btn.classList.toggle('active', val);
  renderAll();
}
function syncSubModeUI() {
  const bDelta = document.getElementById('subMode-delta');
  const bMacdl = document.getElementById('subMode-macdl');
  if (bDelta) bDelta.classList.toggle('active', state.subMode === 'delta');
  if (bMacdl) bMacdl.classList.toggle('active', state.subMode === 'macdl');
}
function setSubMode(mode) {
  state.subMode = mode === 'macdl' ? 'macdl' : 'delta';
  localStorage.setItem('mza_sub_mode', state.subMode);
  if (state.subMode === 'macdl') {
    state.builtIn.macdl = true;
    localStorage.setItem('mza_builtin', JSON.stringify(state.builtIn));
    if (state.subHidden) {
      state.subHidden = false;
      syncSubModeUI();
      syncSubModeUI();
resizeCanvases();
      return;
    }
  }
  syncSubModeUI();
  renderAll();
}
function updateMacdlCfg() {
  state.macdlCfg = {
    short: Math.max(1, parseInt(document.getElementById('macdlShort').value, 10) || 12),
    long: Math.max(1, parseInt(document.getElementById('macdlLong').value, 10) || 26),
    sig: Math.max(1, parseInt(document.getElementById('macdlSig').value, 10) || 9),
    showMACD: !!document.getElementById('macdlShowMACD').checked,
    showSignal: !!document.getElementById('macdlShowSignal').checked,
  };
  localStorage.setItem('mza_macdl_cfg', JSON.stringify(state.macdlCfg));
  scheduleRender();
}
function toggleBuiltIn(key, val) {
  state.builtIn[key] = val;
  localStorage.setItem('mza_builtin', JSON.stringify(state.builtIn));
  if (key === 'macdl') {
    if (val) { setSubMode('macdl'); return; }
    if (state.subMode === 'macdl') { setSubMode('delta'); return; }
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
function calcMACDLeader(closes, shortLength = 12, longLength = 26, sigLength = 9) {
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

const mainC = document.getElementById('mainCanvas');
const deltaC = document.getElementById('deltaCanvas');
const ctx = mainC.getContext('2d');
const dctx = deltaC.getContext('2d');

function resizeCanvases() {
  const rect = mainC.parentElement.getBoundingClientRect();
  // 80% Price Chart / 20% Delta Panel (adjustable via splitter)
  if (!state.customSplit) {
    state.deltaH = Math.max(85, Math.round(rect.height * 0.20) - 27);
  }
  const subTotal = state.subHidden ? 22 : (state.deltaH + 27);
  mainC.width = Math.max(300, rect.width);
  mainC.height = Math.max(200, rect.height - subTotal);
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
  renderAll();
}

function setTool(t, btn) {
  state.tool = t;
  state.pendingPt = null;
  document.querySelectorAll('.tool-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
}

function undoDrawing() {
  if (!state.drawings.length) return;
  state.drawings.pop();
  localStorage.setItem('mza_drawings', JSON.stringify(state.drawings));
  renderAll();
}

function clearDrawings() {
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
  if (!state.bundle) return;
  const n = state.bundle.candles.length;
  const newCount = Math.max(12, Math.min(n, Math.round(state.viewCount * factor)));
  const rightEdge = state.viewStart + state.viewCount;
  state.viewCount = newCount;
  state.viewStart = Math.max(0, Math.min(n - 5, rightEdge - newCount));
  scheduleRender();
}

function zoomFootprint() {
  if (!state.bundle) return;
  const n = state.bundle.candles.length;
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
  const fpBars = document.getElementById('fpSel').value;
  const bars = document.getElementById('barsSel').value;
  try {
    const r = await fetch(`/api/chart?tf=${state.tf}&step=${step}&fp=${fpBars}&bars=${bars}`);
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

  const yOf = p => CH - ((p - lo) / (hi - lo)) * CH;
  const pOf = y => lo + ((CH - y) / CH) * (hi - lo);
  const xOf = idx => (idx - state.viewStart + 0.5) * colW;
  const idxOf = x => state.viewStart + (x / colW) - 0.5;

  ctx.clearRect(0, 0, W, H);
  dctx.clearRect(0, 0, deltaC.width, deltaC.height);

  // Horizontal thin grid lines only (no vertical grid lines)
  ctx.strokeStyle = 'rgba(255,255,255,0.05)';
  ctx.lineWidth = 1;
  const steps = 8;
  for (let i = 1; i < steps; i++) {
    const p = lo + ((hi - lo) * i) / steps;
    const y = yOf(p);
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(PW, y); ctx.stroke();
    ctx.fillStyle = '#9ca3af';
    ctx.font = '11px Consolas, monospace';
    ctx.fillText(p.toFixed(0), PW + 8, y + 4);
  }

  // Bottom X-Axis Time Labels (no vertical grid lines)
  ctx.fillStyle = '#131720';
  ctx.fillRect(0, CH, W, T_AXIS);
  ctx.strokeStyle = 'rgba(255,255,255,0.08)';
  ctx.beginPath(); ctx.moveTo(0, CH); ctx.lineTo(W, CH); ctx.stroke();
  const barStep = Math.max(1, Math.ceil(75 / Math.max(colW, 1)));
  ctx.font = '10px Consolas, monospace';
  ctx.textAlign = 'center';
  for (let i = Math.max(0, s); i < e; i++) {
    if (i % barStep !== 0) continue;
    const x = xOf(i);
    if (x < 25 || x > PW - 25) continue;
    ctx.fillStyle = '#9ca3af';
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

  // 2. Key Zones Layer (Slim, soft colors blended harmoniously with #131720 background)
  if (state.layers.zones && state.bundle.zones_data && state.bundle.zones_data.zones) {
    state.bundle.zones_data.zones.forEach(z => {
      if (z.status === 'WEAKENED' || z.status === 'INVALIDATED') return;
      if (z.high < lo || z.low > hi) return;
      const y1 = yOf(z.high), y2 = yOf(z.low);
      const boxH = Math.max(3, y2 - y1);
      const isDem = z.type === 'DEMAND';
      ctx.save();
      ctx.fillStyle = isDem ? 'rgba(16,185,129,0.09)' : 'rgba(239,68,68,0.09)';
      ctx.strokeStyle = isDem ? 'rgba(16,185,129,0.38)' : 'rgba(239,68,68,0.38)';
      ctx.lineWidth = 1.0;
      ctx.fillRect(0, y1, PW, boxH);
      ctx.strokeRect(0, y1, PW, boxH);

      const aiTxt = z.llm_verdict ? ` | ${z.llm_verdict}` : '';
      const hbTxt = z.high_bounce ? ' ★BOUNCE' : '';
      const label = `${z.id} [${z.timeframe}] ${z.low.toFixed(1)}-${z.high.toFixed(1)} (${z.grade}${hbTxt})${aiTxt}`;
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

  // 3. Volume Profile Layer: VP Bars (optional, OFF by default) + VP Lines (POC/VAH/VAL dashed lines)
  if (state.layers.vp && hm && hm.vp) {
    const maxBarW = 90;
    const binH = Math.max(2, (hm.step / (hi - lo)) * CH);
    hm.vp.forEach(b => {
      if (b.price < lo || b.price > hi) return;
      const w = b.norm * maxBarW;
      const y = yOf(b.price + hm.step * 0.5);
      const isPoc = Math.abs(b.price - hm.poc) < 0.01;
      ctx.fillStyle = isPoc ? 'rgba(240,185,11,0.55)' : 'rgba(96,165,250,0.28)';
      ctx.fillRect(PW - w, y, w, Math.max(1.5, binH - 0.5));
    });
  }
  if (state.layers.vpLines && hm) {
    const drawVpLine = (pr, clr, lbl) => {
      if (!pr || pr < lo || pr > hi) return;
      const y = yOf(pr);
      ctx.strokeStyle = clr;
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(PW, y); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = clr;
      ctx.font = '10px Consolas';
      ctx.fillText(`${lbl} ${pr.toFixed(1)}`, PW - 76, y - 3);
    };
    drawVpLine(hm.poc, '#f0b90b', 'POC');
    drawVpLine(hm.vah, 'rgba(148,163,184,0.65)', 'VAH');
    drawVpLine(hm.val, 'rgba(148,163,184,0.65)', 'VAL');
  }

  // 4. Market Structure Layer
  if (state.layers.struct && state.bundle.structure) {
    const tsMap = new Map();
    candles.forEach((c, idx) => tsMap.set(c.time, idx));
    state.bundle.structure.forEach(ev => {
      if (ev.price < lo || ev.price > hi) return;
      const y = yOf(ev.price);
      const bull = ev.direction === 'BULLISH' || ev.direction === 'LOW';
      ctx.fillStyle = bull ? '#4ade80' : '#f87171';
      ctx.strokeStyle = ctx.fillStyle;
      ctx.font = '10px Segoe UI';
      // Find closest bar
      let idx2 = candles.findIndex(c => c.time >= ev.time2);
      if (idx2 < 0) idx2 = candles.length - 1;
      if (idx2 >= s && idx2 <= e) {
        const x2 = xOf(idx2);
        if (ev.category === 'SWING') {
          ctx.fillText(ev.label, x2 - 8, bull ? y + 12 : y - 5);
        } else {
          let idx1 = candles.findIndex(c => c.time >= ev.time1);
          if (idx1 < 0) idx1 = Math.max(0, idx2 - 12);
          ctx.setLineDash(ev.category === 'MSS' ? [] : [3, 3]);
          ctx.beginPath(); ctx.moveTo(xOf(idx1), y); ctx.lineTo(x2, y); ctx.stroke();
          ctx.setLineDash([]);
          ctx.fillText(ev.label, x2 + 3, y - 3);
        }
      }
    });
  }

  // 5. Candlesticks (Bullish = White, Bearish = Gray for crisp contrast over Cyan Heatmap)
  const bodyW = Math.max(2, Math.min(colW * 0.65, 22));
  const showFpText = state.layers.fp && colW >= 26;
  for (let i = s; i < e; i++) {
    const c = candles[i];
    const x = xOf(i);
    const bull = c.close >= c.open;
    const clr = bull ? '#ffffff' : '#8b949e';
    ctx.strokeStyle = clr;
    ctx.fillStyle = clr;
    ctx.lineWidth = 1.2;

    const yH = yOf(c.high), yL = yOf(c.low), yO = yOf(c.open), yC = yOf(c.close);
    ctx.beginPath(); ctx.moveTo(x, yH); ctx.lineTo(x, yL); ctx.stroke();
    const top = Math.min(yO, yC), bh = Math.max(1.5, Math.abs(yC - yO));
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
  const drawSeries = (arr, color, dash = []) => {
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.4;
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

  // 5b. Delta Pattern Badges (Δ SURGE / Δ FLIP2) — filtered to Zone touches or 10-bar Swing turns
  if (colW >= 2.5 && candles.length >= 25) {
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

  // 6. User Drawings (H-Line, Trend, Box, Fib + ATH Ext)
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
    } else if (d.type === 'trend') {
      ctx.beginPath(); ctx.moveTo(xOf(d.i1), yOf(d.p1)); ctx.lineTo(xOf(d.i2), yOf(d.p2)); ctx.stroke();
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
  state.drawings.forEach(d => drawItem(d, false));
  if (state.pendingPt && state.mouseX >= 0) {
    drawItem({ type: state.tool, i1: state.pendingPt.i, p1: state.pendingPt.p, i2: idxOf(state.mouseX), p2: pOf(state.mouseY) }, true);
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

  // 7b. Aggressive Delta Spike Callouts on main chart (like -192, +128 in reference)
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

  // 8. Crosshair & OHLC + Time HUD
  if (state.mouseX >= 0 && state.mouseX < PW && state.mouseY >= 0 && state.mouseY < CH) {
    ctx.strokeStyle = 'rgba(209,212,220,0.35)';
    ctx.setLineDash([4, 4]);
    ctx.beginPath(); ctx.moveTo(state.mouseX, 0); ctx.lineTo(state.mouseX, CH); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, state.mouseY); ctx.lineTo(PW, state.mouseY); ctx.stroke();
    ctx.setLineDash([]);

    const ci = Math.min(candles.length - 1, Math.max(0, Math.round(idxOf(state.mouseX))));
    const mc = candles[ci];
    if (mc) {
      document.getElementById('ohlcHud').innerText =
        `${state.tf} ${mc.label} | O:${mc.open.toFixed(2)} H:${mc.high.toFixed(2)} L:${mc.low.toFixed(2)} C:${mc.close.toFixed(2)} | Vol:${mc.vol} | Delta:${mc.delta >= 0 ? '+' : ''}${mc.delta} | CVD:${mc.cvd >= 0 ? '+' : ''}${mc.cvd}`;
      ctx.fillStyle = '#374151';
      ctx.fillRect(state.mouseX - 36, CH + 2, 72, 18);
      ctx.fillStyle = '#fff';
      ctx.font = 'bold 10px Consolas';
      ctx.textAlign = 'center';
      ctx.fillText(mc.label, state.mouseX, CH + 14);
      ctx.textAlign = 'left';
    }
    const mp = pOf(state.mouseY);
    ctx.fillStyle = '#374151';
    ctx.fillRect(PW, state.mouseY - 9, R_AXIS, 18);
    ctx.fillStyle = '#fff';
    ctx.font = '11px Consolas';
    ctx.fillText(mp.toFixed(2), PW + 5, state.mouseY + 4);
  }

  // 9. Bottom Sub-Panel (Delta Histogram OR MACD Leader [LazyBear])
  const subInfoEl = document.getElementById('subHdrInfo');
  if (state.subHidden || deltaC.height <= 0) return;
  const DH = deltaC.height;
  const midY = DH * 0.50;

  if (state.subMode === 'macdl') {
    const cfg = state.macdlCfg || { short: 12, long: 26, sig: 9, showMACD: false, showSignal: false };
    const ml = calcMACDLeader(closesArr, cfg.short, cfg.long, cfg.sig);
    let maxAbsM = 1e-6;
    for (let i = Math.max(0, s); i < e; i++) {
      if (isFinite(ml.macdl[i])) maxAbsM = Math.max(maxAbsM, Math.abs(ml.macdl[i]));
      if (cfg.showMACD && isFinite(ml.macd[i])) maxAbsM = Math.max(maxAbsM, Math.abs(ml.macd[i]));
      if (cfg.showSignal && ml.signal[i] !== null && isFinite(ml.signal[i])) maxAbsM = Math.max(maxAbsM, Math.abs(ml.signal[i]));
    }
    const ySub = v => midY - (v / maxAbsM) * (DH * 0.42) * state.subYZoom;

    // hline(0)
    dctx.strokeStyle = 'rgba(255,255,255,0.22)';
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

    // Draw MACD Leader as Histogram around 0
    dctx.save();
    dctx.beginPath();
    dctx.rect(0, 0, PW, DH);
    dctx.clip();
    for (let i = Math.max(0, s); i < e; i++) {
      const val = ml.macdl[i];
      if (val === null || val === undefined || !isFinite(val)) continue;
      const prevVal = i > 0 && isFinite(ml.macdl[i - 1]) ? ml.macdl[i - 1] : val;
      const rising = val >= prevVal;
      dctx.fillStyle = val >= 0
        ? (rising ? '#26a69a' : 'rgba(38,166,154,0.52)')
        : (rising ? 'rgba(239,83,80,0.52)' : '#ef5350');
      const x = xOf(i);
      const bh = Math.abs((val / maxAbsM) * (DH * 0.42) * state.subYZoom);
      dctx.fillRect(x - bodyW / 2, val >= 0 ? midY - bh : midY, bodyW, Math.max(1.5, bh));
    }
    dctx.restore();

    if (cfg.showMACD) drawSubLine(ml.macd, '#22c55e', 1.4);
    if (cfg.showSignal) drawSubLine(ml.signal, '#ef4444', 1.4);

    const refIdx = (state.hoverIdx !== null && state.hoverIdx >= 0 && state.hoverIdx < candles.length)
      ? state.hoverIdx : candles.length - 1;
    const vL = ml.macdl[refIdx], vM = ml.macd[refIdx], vS = ml.signal[refIdx];
    if (subInfoEl && isFinite(vL)) {
      let txt = `(${cfg.short},${cfg.long},${cfg.sig})  MACDL: ${vL.toFixed(3)}`;
      if (cfg.showMACD && isFinite(vM)) txt += ` | MACD: ${vM.toFixed(3)}`;
      if (cfg.showSignal && vS !== null && isFinite(vS)) txt += ` | Sig: ${vS.toFixed(3)}`;
      subInfoEl.textContent = txt;
    }

    dctx.fillStyle = '#9ca3af';
    dctx.font = '10px Consolas';
    const scaleTop = maxAbsM / state.subYZoom;
    dctx.fillText(scaleTop.toFixed(2), PW + 8, 14);
    dctx.fillText('0', PW + 8, midY + 3);
    dctx.fillText((-scaleTop).toFixed(2), PW + 8, DH - 4);
    return;
  }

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
  dctx.fillStyle = '#9ca3af';
  dctx.font = '10px Consolas';
  dctx.fillText(String(Math.round(maxAbsD)), PW + 8, 14);
  dctx.fillText('0', PW + 8, midY + 3);
}

function deleteDrawingAt(x, y) {
  const { lo, hi } = getPriceBounds();
  const H = mainC.height, PW = mainC.width - 72;
  const CH = H - 22;
  const yOf = p => CH - ((p - lo) / (hi - lo)) * CH;
  const colW = PW / Math.max(8, state.viewCount);
  const xOf = idx => (idx - state.viewStart + 0.5) * colW;
  for (let k = state.drawings.length - 1; k >= 0; k--) {
    const d = state.drawings[k];
    let hit = false;
    if (d.type === 'hline') {
      hit = Math.abs(y - yOf(d.p1)) <= 8;
    } else if (d.type === 'box' || d.type === 'measure') {
      const x1 = Math.min(xOf(d.i1), xOf(d.i2)), x2 = Math.max(xOf(d.i1), xOf(d.i2));
      const y1 = Math.min(yOf(d.p1), yOf(d.p2)), y2 = Math.max(yOf(d.p1), yOf(d.p2));
      hit = x >= x1 - 6 && x <= x2 + 6 && y >= y1 - 6 && y <= y2 + 6;
    } else {
      const x1 = xOf(d.i1), y1 = yOf(d.p1), x2 = xOf(d.i2), y2 = yOf(d.p2);
      const dx = x2 - x1, dy = y2 - y1, len2 = dx*dx + dy*dy;
      if (len2 > 0) {
        const t = Math.max(0, Math.min(1, ((x - x1)*dx + (y - y1)*dy) / len2));
        const dist = Math.hypot(x - (x1 + t*dx), y - (y1 + t*dy));
        hit = dist <= 10;
      }
    }
    if (hit) {
      state.drawings.splice(k, 1);
      localStorage.setItem('mza_drawings', JSON.stringify(state.drawings));
      renderAll();
      return true;
    }
  }
  return false;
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
    const bounds = getPriceBounds();
    state.dragging = true;
    state.dragAxisY = (x >= mainC.width - 68);
    state.dragStartX = x;
    state.dragStartY = y;
    state.dragStartView = state.viewStart;
    state.dragStartLo = bounds.lo;
    state.dragStartHi = bounds.hi;
  } else if (state.tool === 'hline') {
    state.drawings.push({ type: 'hline', p1: p });
    localStorage.setItem('mza_drawings', JSON.stringify(state.drawings));
    renderAll();
  } else {
    if (!state.pendingPt) {
      state.pendingPt = { i: idx, p };
    } else {
      state.drawings.push({ type: state.tool, i1: state.pendingPt.i, p1: state.pendingPt.p, i2: idx, p2: p });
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
      const maxStart = Math.max(0, state.bundle.candles.length - 5);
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
  if (state.dragTrade) {
    const dt = state.dragTrade;
    state.dragTrade = null;
    mainC.style.cursor = 'crosshair';
    commitTradeDrag(dt);
  }
  state.dragging = false;
  state.dragAxisY = false;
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
    const frac = Math.max(0, Math.min(1, x / PW));
    const anchorBar = state.viewStart + frac * state.viewCount;
    const factor = ev.deltaY > 0 ? 1.15 : 0.87;
    const newCount = Math.max(10, Math.min(state.bundle.candles.length, state.viewCount * factor));
    state.viewCount = newCount;
    state.viewStart = Math.max(-10, Math.min(state.bundle.candles.length - 5, anchorBar - frac * newCount));
  }
  scheduleRender();
}, { passive: false });

function renderMarketControl() {
  if (!state.bundle || !state.bundle.candles.length) return;
  const candles = state.bundle.candles;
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
  const model = state.llmCsv.model || llm.model || 'qwen3.5:4b';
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
      dxEl.innerHTML = '<b>DXYm</b> [' + ptf + '] ' + corrTxt + '<br>SMT: ' + smt + ' | S/R: ' + sr + projHtml;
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

  const list = document.getElementById('zonesList');
  list.innerHTML = (zdata.zones || []).map(z => `
    <div class="zone-card ${z.type}">
      <div class="z-top"><span>${z.id} ${z.type} [${z.timeframe}] ${z.high_bounce ? '<b style="color:#facc15;">★BOUNCE</b>' : ''}</span><span>${z.score} (${z.grade})</span></div>
      <div class="z-meta">${z.low.toFixed(2)} – ${z.high.toFixed(2)} | ${z.status}${z.kill_zone ? ' | KZ' : ''}</div>
      ${z.llm_verdict ? `<div class="z-ai">AI: <b>${z.llm_verdict}</b> — ${z.llm_note || ''}</div>` : ''}
    </div>
  `).join('');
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
function toggleReplay() {
  if (!state.bundle || !state.bundle.candles.length) return;
  state.replay.active = !state.replay.active;
  if (state.replay.timer) { clearInterval(state.replay.timer); state.replay.timer = null; }
  document.getElementById('btnPlayReplay').innerText = '▶ Play';
  const bar = document.getElementById('replayBar');
  const btn = document.getElementById('btnReplay');
  if (state.replay.active) {
    bar.style.display = 'flex';
    btn.classList.add('active');
    document.getElementById('tradeModeTxt').innerText = 'BACKTEST SIM';
    document.getElementById('tradeModeTxt').style.color = '#facc15';
    const n = state.bundle.candles.length;
    const sl = document.getElementById('replaySlider');
    sl.min = 20; sl.max = n - 1;
    state.replay.idx = Math.max(20, n - 80);
    sl.value = state.replay.idx;
  } else {
    bar.style.display = 'none';
    btn.classList.remove('active');
    document.getElementById('tradeModeTxt').innerText = 'MT5 LIVE';
    document.getElementById('tradeModeTxt').style.color = '#4ade80';
  }
  resetView();
  renderTradeBox();
}

function onReplaySlide(val) {
  state.replay.idx = parseInt(val, 10);
  const c = getCandles();
  if (c.length) {
    state.viewStart = Math.max(0, c.length - state.viewCount);
  }
  renderTradeBox();
  scheduleRender();
}

function replayJump(idx) {
  state.replay.idx = Math.max(20, Math.min(state.bundle.candles.length - 1, idx));
  document.getElementById('replaySlider').value = state.replay.idx;
  resetView();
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

function spawnPlanSl() {
  const c = getCandles();
  if (!c.length) return;
  const cur = c[c.length - 1].close;
  setPlanSlAt(cur - 5.0);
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
  const entry = customPrice > 0 ? customPrice : (isLim ? (typedLim > 0 ? typedLim : Math.round((isBuy ? cur - 4.0 : cur + 4.0) * 100) / 100) : cur);

  const typedSl = parseFloat(document.getElementById('trSl').value) || state.planSl || 0;
  const sl = (typedSl > 0 && ((isBuy && typedSl < entry) || (!isBuy && typedSl > entry)))
    ? typedSl
    : Math.round((isBuy ? entry - 5.0 : entry + 5.0) * 100) / 100;

  const typedTp = parseFloat(document.getElementById('trTp').value) || 0;
  const tp = (typedTp > 0 && ((isBuy && typedTp > entry) || (!isBuy && typedTp < entry)))
    ? typedTp
    : Math.round((isBuy ? entry + 15.0 : entry - 15.0) * 100) / 100;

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

syncSubModeUI();
resizeCanvases();
loadModels();
loadChart(true);
refreshPositions();
setInterval(() => loadChart(false), 5000);
setInterval(() => refreshPositions(), 3000);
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


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, obj: dict[str, Any], code: int = 200) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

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
                with MT5_LOCK:
                    bundle = fetch_tv_chart_bundle(
                        SYMBOL, timeframe=tf, num_bars=bars, fp_bars=fp_bars, step=step, heat_bars=heat_bars
                    )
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

        if parsed.path == "/api/models":
            self._send_json({"models": list_ollama_models()})
            return

        if parsed.path == "/api/positions":
            with MT5_LOCK:
                res = get_account_and_orders(SYMBOL)
            self._send_json(res, code=200 if res.get("ok") else 500)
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
