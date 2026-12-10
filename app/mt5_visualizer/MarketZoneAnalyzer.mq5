//+------------------------------------------------------------------+
//|                                          MarketZoneAnalyzer.mq5  |
//|  Draws Demand/Supply Zones (Score/Grade/TF/Status) & Market      |
//|  Structure (BOS, CHoCH, MSS, HH/HL/LH/LL, Sweeps) from Python    |
//+------------------------------------------------------------------+
#property copyright "Market Zone Analyzer"
#property version   "1.00"
#property indicator_chart_window
#property indicator_plots 0

input int    InpBrokerUtcOffsetHrs = 0;       // Broker server time minus UTC (hours)
input int    InpRefreshSeconds     = 5;       // Refresh interval (seconds)
input bool   InpShowCurrentTfOnly  = true;    // Show only current chart TF structure
input bool   InpFillZones          = false;   // Fill zone rectangles (false = clean border)
input bool   InpShowWeakened       = false;   // Show WEAKENED gray zones
input int    InpMaxZonesToDraw     = 8;       // Max zones to keep chart clean
input color  InpDemandColor        = clrSeaGreen;
input color  InpSupplyColor        = clrIndianRed;
input color  InpBullStructColor    = clrLimeGreen;
input color  InpBearStructColor    = clrTomato;

#define OBJ_PREFIX "MZA_D_"
#define UI_PREFIX  "MZA_UI_"

input bool   InpShowAiPanel        = true;    // Show AI Panel & Command Box

string CurrentTfStr()
{
   switch(_Period)
   {
      case PERIOD_M5:  return "M5";
      case PERIOD_M15: return "M15";
      case PERIOD_H1:  return "H1";
      case PERIOD_H4:  return "H4";
   }
   return "";
}

void DrawZones()
{
   int fh = FileOpen("mza_zones.csv", FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON, ';');
   if(fh == INVALID_HANDLE) return;

   bool header = false;
   int drawn = 0;
   datetime t_now = iTime(_Symbol, _Period, 0);
   datetime t_left = iTime(_Symbol, _Period, MathMin(80, iBars(_Symbol, _Period) - 1));
   datetime t_right = t_now + PeriodSeconds(_Period) * 18;

   while(!FileIsEnding(fh) && drawn < InpMaxZonesToDraw)
   {
      string zid = FileReadString(fh);
      if(zid == "") continue;
      string ztype = FileReadString(fh);
      string shigh = FileReadString(fh);
      string slow  = FileReadString(fh);
      string smid  = FileReadString(fh);
      string stf   = FileReadString(fh);
      string sscr  = FileReadString(fh);
      string sgrd     = FileReadString(fh);
      string sstat    = FileReadString(fh);
      string sconf    = FileReadString(fh);
      string sverdict = FileReadString(fh);
      string snote    = FileReadString(fh);

      if(!header) { header = true; if(zid == "id") continue; }
      if(sstat == "INVALIDATED") continue;
      if(!InpShowWeakened && sstat == "WEAKENED") continue;

      double zhi = StringToDouble(shigh);
      double zlo = StringToDouble(slow);
      if(zhi <= zlo) continue;

      bool is_dem = (ztype == "DEMAND");
      color clr = is_dem ? InpDemandColor : InpSupplyColor;
      if(sstat == "WEAKENED") clr = clrGray;

      string rid = OBJ_PREFIX + "Z_" + zid;
      ObjectCreate(0, rid, OBJ_RECTANGLE, 0, t_left, zhi, t_right, zlo);
      ObjectSetInteger(0, rid, OBJPROP_COLOR, clr);
      ObjectSetInteger(0, rid, OBJPROP_FILL, InpFillZones);
      ObjectSetInteger(0, rid, OBJPROP_STYLE, STYLE_SOLID);
      ObjectSetInteger(0, rid, OBJPROP_WIDTH, 2);
      ObjectSetInteger(0, rid, OBJPROP_BACK, true);

      string ai_tag = (sverdict != "") ? (" | AI:" + sverdict) : "";
      string lid = rid + "_L";
      ObjectCreate(0, lid, OBJ_TEXT, 0, t_right, is_dem ? zhi : zlo);
      ObjectSetString(0, lid, OBJPROP_TEXT,
         StringFormat("%s %s [%s] %s (%s) | %s%s | %.2f-%.2f", zid, ztype, stf, sscr, sgrd, sstat, ai_tag, zlo, zhi));
      ObjectSetInteger(0, lid, OBJPROP_COLOR, clr);
      ObjectSetInteger(0, lid, OBJPROP_FONTSIZE, 8);
      drawn++;
   }
   FileClose(fh);
}

void DrawStructure()
{
   int fh = FileOpen("mza_structure.csv", FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON, ';');
   if(fh == INVALID_HANDLE) return;

   bool header = false;
   long off = (long)InpBrokerUtcOffsetHrs * 3600;
   string cur_tf = CurrentTfStr();
   int idx = 0;

   while(!FileIsEnding(fh))
   {
      string stf  = FileReadString(fh);
      if(stf == "") continue;
      string scat = FileReadString(fh);
      string slbl = FileReadString(fh);
      string sdir = FileReadString(fh);
      string st1  = FileReadString(fh);
      string st2  = FileReadString(fh);
      string sprc = FileReadString(fh);

      if(!header) { header = true; if(stf == "tf") continue; }
      if(InpShowCurrentTfOnly && cur_tf != "" && stf != cur_tf) continue;

      datetime t1 = (datetime)(StringToInteger(st1) + off);
      datetime t2 = (datetime)(StringToInteger(st2) + off);
      double prc  = StringToDouble(sprc);
      bool bull   = (sdir == "BULLISH" || sdir == "LOW");
      color clr   = bull ? InpBullStructColor : InpBearStructColor;

      string oid = StringFormat("%sS_%d_%s", OBJ_PREFIX, idx++, scat);
      if(scat == "SWING")
      {
         ObjectCreate(0, oid, OBJ_TEXT, 0, t1, prc);
         ObjectSetString(0, oid, OBJPROP_TEXT, StringFormat("%s(%s)", slbl, stf));
         ObjectSetInteger(0, oid, OBJPROP_COLOR, clr);
         ObjectSetInteger(0, oid, OBJPROP_FONTSIZE, 8);
      }
      else
      {
         ObjectCreate(0, oid, OBJ_TREND, 0, t1, prc, t2, prc);
         ObjectSetInteger(0, oid, OBJPROP_COLOR, clr);
         ObjectSetInteger(0, oid, OBJPROP_RAY_RIGHT, false);
         ObjectSetInteger(0, oid, OBJPROP_STYLE, (scat == "MSS") ? STYLE_SOLID : STYLE_DASH);
         ObjectSetInteger(0, oid, OBJPROP_WIDTH, (scat == "MSS") ? 2 : 1);

         string tid = oid + "_T";
         ObjectCreate(0, tid, OBJ_TEXT, 0, t2, prc);
         ObjectSetString(0, tid, OBJPROP_TEXT, slbl);
         ObjectSetInteger(0, tid, OBJPROP_COLOR, clr);
         ObjectSetInteger(0, tid, OBJPROP_FONTSIZE, 8);
      }
   }
   FileClose(fh);
}

void CreateLabel(string name, int x, int y, string text, color clr, int fsize = 9)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fsize);
   ObjectSetString(0, name, OBJPROP_FONT, "Segoe UI");
   ObjectSetString(0, name, OBJPROP_TEXT, text);
}

void CreateCommandUI()
{
   if(!InpShowAiPanel) return;

   string bg = UI_PREFIX + "BG";
   if(ObjectFind(0, bg) < 0)
      ObjectCreate(0, bg, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, bg, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, bg, OBJPROP_XDISTANCE, 12);
   ObjectSetInteger(0, bg, OBJPROP_YDISTANCE, 24);
   ObjectSetInteger(0, bg, OBJPROP_XSIZE, 540);
   ObjectSetInteger(0, bg, OBJPROP_YSIZE, 114);
   ObjectSetInteger(0, bg, OBJPROP_BGCOLOR, C'20,24,33');
   ObjectSetInteger(0, bg, OBJPROP_BORDER_COLOR, C'64,74,96');
   ObjectSetInteger(0, bg, OBJPROP_BORDER_TYPE, BORDER_FLAT);

   CreateLabel(UI_PREFIX + "HDR", 22, 30, "AI Zone Model: waiting...", clrGold, 9);
   CreateLabel(UI_PREFIX + "SUM", 22, 50, "Summary: -", clrSilver, 8);
   CreateLabel(UI_PREFIX + "REP", 22, 68, "Reply: -", clrAqua, 8);

   string ed = UI_PREFIX + "EDIT";
   if(ObjectFind(0, ed) < 0)
   {
      ObjectCreate(0, ed, OBJ_EDIT, 0, 0, 0);
      ObjectSetString(0, ed, OBJPROP_TEXT, "");
   }
   ObjectSetInteger(0, ed, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, ed, OBJPROP_XDISTANCE, 22);
   ObjectSetInteger(0, ed, OBJPROP_YDISTANCE, 94);
   ObjectSetInteger(0, ed, OBJPROP_XSIZE, 430);
   ObjectSetInteger(0, ed, OBJPROP_YSIZE, 28);
   ObjectSetInteger(0, ed, OBJPROP_BGCOLOR, C'34,40,54');
   ObjectSetInteger(0, ed, OBJPROP_COLOR, clrWhite);
   ObjectSetInteger(0, ed, OBJPROP_BORDER_COLOR, C'90,105,135');
   ObjectSetInteger(0, ed, OBJPROP_FONTSIZE, 9);

   string btn = UI_PREFIX + "BTN";
   if(ObjectFind(0, btn) < 0)
      ObjectCreate(0, btn, OBJ_BUTTON, 0, 0, 0);
   ObjectSetInteger(0, btn, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, btn, OBJPROP_XDISTANCE, 460);
   ObjectSetInteger(0, btn, OBJPROP_YDISTANCE, 94);
   ObjectSetInteger(0, btn, OBJPROP_XSIZE, 80);
   ObjectSetInteger(0, btn, OBJPROP_YSIZE, 28);
   ObjectSetInteger(0, btn, OBJPROP_BGCOLOR, C'38,118,210');
   ObjectSetInteger(0, btn, OBJPROP_COLOR, clrWhite);
   ObjectSetInteger(0, btn, OBJPROP_FONTSIZE, 9);
   ObjectSetString(0, btn, OBJPROP_TEXT, "Ask AI");
}

void UpdateLlmPanel()
{
   if(!InpShowAiPanel) return;
   int fh = FileOpen("mza_llm.csv", FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON, ';');
   if(fh == INVALID_HANDLE) return;

   bool header = false;
   while(!FileIsEnding(fh))
   {
      string smodel  = FileReadString(fh);
      if(smodel == "") continue;
      string sstat   = FileReadString(fh);
      string sbias   = FileReadString(fh);
      string ssum    = FileReadString(fh);
      string sreply  = FileReadString(fh);

      if(!header) { header = true; if(smodel == "model") continue; }

      color bclr = (sbias == "BULLISH") ? InpBullStructColor : ((sbias == "BEARISH") ? InpBearStructColor : clrGold);
      ObjectSetString(0, UI_PREFIX + "HDR", OBJPROP_TEXT,
         StringFormat("AI: %s [%s] | Bias: %s", smodel, sstat, sbias));
      ObjectSetInteger(0, UI_PREFIX + "HDR", OBJPROP_COLOR, bclr);
      ObjectSetString(0, UI_PREFIX + "SUM", OBJPROP_TEXT, StringSubstr(ssum, 0, 95));
      if(sreply != "")
         ObjectSetString(0, UI_PREFIX + "REP", OBJPROP_TEXT, "AI: " + StringSubstr(sreply, 0, 95));
      break;
   }
   FileClose(fh);
}

void SendCommandToPython(string cmd)
{
   StringTrimLeft(cmd);
   StringTrimRight(cmd);
   if(cmd == "") return;

   int fh = FileOpen("mza_command.txt", FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(fh != INVALID_HANDLE)
   {
      FileWriteString(fh, cmd);
      FileClose(fh);
      ObjectSetString(0, UI_PREFIX + "EDIT", OBJPROP_TEXT, "");
      ObjectSetString(0, UI_PREFIX + "REP", OBJPROP_TEXT, "AI: processing '" + cmd + "'...");
      ChartRedraw(0);
   }
}

void RefreshAll()
{
   ObjectsDeleteAll(0, OBJ_PREFIX);
   DrawZones();
   DrawStructure();
   CreateCommandUI();
   UpdateLlmPanel();
   ChartRedraw(0);
}

int OnInit()
{
   ObjectsDeleteAll(0, "MZA_");
   EventSetTimer(MathMax(2, InpRefreshSeconds));
   RefreshAll();
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   ObjectsDeleteAll(0, OBJ_PREFIX);
   ObjectsDeleteAll(0, UI_PREFIX);
}

void OnTimer() { RefreshAll(); }

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
{
   if(!InpShowAiPanel) return;
   if(id == CHARTEVENT_OBJECT_CLICK && sparam == UI_PREFIX + "BTN")
   {
      string cmd = ObjectGetString(0, UI_PREFIX + "EDIT", OBJPROP_TEXT);
      SendCommandToPython(cmd);
      ObjectSetInteger(0, UI_PREFIX + "BTN", OBJPROP_STATE, false);
      ChartRedraw(0);
   }
   else if(id == CHARTEVENT_OBJECT_ENDEDIT && sparam == UI_PREFIX + "EDIT")
   {
      string cmd = ObjectGetString(0, UI_PREFIX + "EDIT", OBJPROP_TEXT);
      SendCommandToPython(cmd);
   }
}

int OnCalculate(const int rates_total, const int prev_calculated, const datetime &time[],
                const double &open[], const double &high[], const double &low[], const double &close[],
                const long &tick_volume[], const long &volume[], const int &spread[])
{
   return(rates_total);
}
//+------------------------------------------------------------------+
