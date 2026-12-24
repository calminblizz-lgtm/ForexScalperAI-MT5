// ForexScalperAI Winlator Bridge EA
// Install in MT5: MQL5/Experts/ForexScalperAI_Bridge.mq5
#property strict
#property version "1.00"
#property description "HTTP bridge between ForexScalperAI and MT5 inside Winlator"
input string BackendBaseURL = "http://127.0.0.1:8765";
input string EA_ID = "winlator-mt5-01";
input int PollSeconds = 2;
input int HistoryBars = 3000;
input double MaxRiskPercent = 0.25;
input int MaxDeviationPoints = 20;
input ulong MagicNumber = 840051;
string last_command_id = "";

string JsonEscape(string s) { StringReplace(s,"\\","\\\\"); StringReplace(s,"\"","\\\""); return s; }
bool Http(string method,string path,string body,string &response) {
   char data[], result[]; string headers="Content-Type: application/json\r\n";
   StringToCharArray(body,data,0,WHOLE_ARRAY,CP_UTF8); if(ArraySize(data)>0) ArrayResize(data,ArraySize(data)-1);
   string response_headers;
   ResetLastError();
   int code=WebRequest(method,BackendBaseURL+path,headers,5000,data,result,response_headers);
   if(code==-1) { Print("Bridge WebRequest error ",GetLastError(),". Add backend URL to MT5 Tools > Options > Expert Advisors > Allow WebRequest."); return false; }
   response=CharArrayToString(result,0,-1,CP_UTF8);
   return code>=200 && code<300;
}
string Field(string src,string key) {
   string needle="\""+key+"\":";
   int p=StringFind(src,needle); if(p<0) return "";
   p+=StringLen(needle);
   while(p<StringLen(src) && (StringGetCharacter(src,p)==' ' || StringGetCharacter(src,p)=='\"')) p++;
   int e=p;
   while(e<StringLen(src) && StringGetCharacter(src,e)!='\"' && StringGetCharacter(src,e)!=',' && StringGetCharacter(src,e)!='}') e++;
   return StringSubstr(src,p,e-p);
}
bool SendHeartbeat() {
   string body=StringFormat("{\"login\":%I64d,\"server\":\"%s\",\"balance\":%.2f,\"equity\":%.2f,\"currency\":\"%s\",\"symbol\":\"%s\",\"bid\":%.8f,\"ask\":%.8f,\"point\":%.10f,\"digits\":%d,\"trade_allowed\":%s,\"account_trade_allowed\":%s,\"terminal_connected\":%s}",
      AccountInfoInteger(ACCOUNT_LOGIN),JsonEscape(AccountInfoString(ACCOUNT_SERVER)),AccountInfoDouble(ACCOUNT_BALANCE),AccountInfoDouble(ACCOUNT_EQUITY),
      JsonEscape(AccountInfoString(ACCOUNT_CURRENCY)),_Symbol,SymbolInfoDouble(_Symbol,SYMBOL_BID),SymbolInfoDouble(_Symbol,SYMBOL_ASK),
      SymbolInfoDouble(_Symbol,SYMBOL_POINT),(int)SymbolInfoInteger(_Symbol,SYMBOL_DIGITS),
      TerminalInfoInteger(TERMINAL_TRADE_ALLOWED)?"true":"false",AccountInfoInteger(ACCOUNT_TRADE_ALLOWED)?"true":"false",TerminalInfoInteger(TERMINAL_CONNECTED)?"true":"false");
   string response;
   return Http("POST","/api/bridge/heartbeat?ea_id="+EA_ID,body,response);
}
bool PublishHistory() {
   MqlRates rates[]; ArraySetAsSeries(rates,false);
   int n=CopyRates(_Symbol,_Period,1,HistoryBars,rates);
   if(n<100) { Print("Not enough completed bars: ",n); return false; }
   string body="{\"bars\":[";
   for(int i=0;i<n;i++) {
      if(i>0) body+=",";
      body+=StringFormat("{\"time\":%I64d,\"open\":%.10f,\"high\":%.10f,\"low\":%.10f,\"close\":%.10f,\"tick_volume\":%I64d}",
         rates[i].time,rates[i].open,rates[i].high,rates[i].low,rates[i].close,rates[i].tick_volume);
   }
   body+="]}";
   string response;
   return Http("POST","/api/bridge/history?ea_id="+EA_ID+"&symbol="+_Symbol+"&timeframe="+EnumToString(_Period),body,response);
}
bool ExecuteCommand(string cmd) {
   string id=Field(cmd,"id"), symbol=Field(cmd,"symbol"), side=Field(cmd,"direction");
   double risk=StringToDouble(Field(cmd,"risk_percent"));
   int sl_points=(int)StringToInteger(Field(cmd,"sl_points"));
   int tp_points=(int)StringToInteger(Field(cmd,"tp_points"));
   double max_spread=StringToDouble(Field(cmd,"max_spread_points"));
   double daily_limit=StringToDouble(Field(cmd,"daily_loss_percent"));
   int max_positions=(int)StringToInteger(Field(cmd,"max_positions_per_symbol"));
   if(id=="" || symbol=="" || (side!="BUY" && side!="SELL") || sl_points<=0 || tp_points<=0 || risk<=0 || risk>MaxRiskPercent) return false;
   if(!TerminalInfoInteger(TERMINAL_CONNECTED) || !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !MQLInfoInteger(MQL_TRADE_ALLOWED)) return false;
   if(!SymbolSelect(symbol,true)) return false;
   int open_count=0;
   for(int p=0;p<PositionsTotal();p++) { ulong ticket=PositionGetTicket(p); if(ticket>0 && PositionGetString(POSITION_SYMBOL)==symbol) open_count++; }
   if(max_positions>0 && open_count>=max_positions) return false;
   string daykey="FSAI_DAY_START_"+IntegerToString((int)AccountInfoInteger(ACCOUNT_LOGIN))+"_"+TimeToString(TimeCurrent(),TIME_DATE);
   if(!GlobalVariableCheck(daykey)) GlobalVariableSet(daykey,AccountInfoDouble(ACCOUNT_EQUITY));
   double day_start=GlobalVariableGet(daykey);
   if(daily_limit>0 && AccountInfoDouble(ACCOUNT_EQUITY)<=day_start*(1.0-daily_limit/100.0)) return false;
   MqlTick tick; if(!SymbolInfoTick(symbol,tick)) return false;
   double point=SymbolInfoDouble(symbol,SYMBOL_POINT), tick_size=SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE);
   double tick_value=SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_VALUE);
   double equity=AccountInfoDouble(ACCOUNT_EQUITY);
   if(point<=0 || max_spread<=0 || (tick.ask-tick.bid)/point>max_spread) return false;
   if(point<=0 || tick_size<=0 || tick_value<=0 || equity<=0) return false;
   double risk_cash=equity*risk/100.0;
   double loss_per_lot=(sl_points*point/tick_size)*tick_value;
   if(loss_per_lot<=0) return false;
   double step=SymbolInfoDouble(symbol,SYMBOL_VOLUME_STEP), vmin=SymbolInfoDouble(symbol,SYMBOL_VOLUME_MIN), vmax=SymbolInfoDouble(symbol,SYMBOL_VOLUME_MAX);
   if(step<=0) return false;
   double volume=MathFloor((risk_cash/loss_per_lot)/step)*step;
   if(volume<vmin) return false;
   volume=MathMin(volume,vmax);
   int digits=(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS);
   double price=(side=="BUY"?tick.ask:tick.bid);
   double sl=NormalizeDouble(price+(side=="BUY"?-1:1)*sl_points*point,digits);
   double tp=NormalizeDouble(price+(side=="BUY"?1:-1)*tp_points*point,digits);
   double minstop=SymbolInfoInteger(symbol,SYMBOL_TRADE_STOPS_LEVEL)*point;
   if(MathAbs(price-sl)<minstop || MathAbs(tp-price)<minstop) return false;
   MqlTradeRequest req={}; MqlTradeResult res={};
   req.action=TRADE_ACTION_DEAL; req.symbol=symbol; req.volume=volume; req.type=(side=="BUY"?ORDER_TYPE_BUY:ORDER_TYPE_SELL);
   req.price=price; req.sl=sl; req.tp=tp; req.deviation=MaxDeviationPoints; req.magic=MagicNumber;
   req.comment="ForexScalperAI "+id;
   long fill_flags=SymbolInfoInteger(symbol,SYMBOL_FILLING_MODE);
   if((fill_flags & SYMBOL_FILLING_IOC)==SYMBOL_FILLING_IOC) req.type_filling=ORDER_FILLING_IOC;
   else if((fill_flags & SYMBOL_FILLING_FOK)==SYMBOL_FILLING_FOK) req.type_filling=ORDER_FILLING_FOK;
   else req.type_filling=ORDER_FILLING_RETURN;
   bool sent=OrderSend(req,res);
   string ack=StringFormat("{\"id\":\"%s\",\"sent\":%s,\"retcode\":%u,\"order\":%I64u,\"deal\":%I64u,\"volume\":%.4f,\"price\":%.10f,\"comment\":\"%s\"}",
      id,sent?"true":"false",res.retcode,res.order,res.deal,res.volume,res.price,JsonEscape(res.comment));
   string response; Http("POST","/api/bridge/ack?ea_id="+EA_ID+"&command_id="+id,ack,response);
   last_command_id=id;
   return sent && (res.retcode==TRADE_RETCODE_DONE || res.retcode==TRADE_RETCODE_PLACED || res.retcode==TRADE_RETCODE_DONE_PARTIAL);
}
void Poll() {
   SendHeartbeat();
   static datetime last_history=0;
   if(TimeCurrent()-last_history>30) { PublishHistory(); last_history=TimeCurrent(); }
   string response;
   if(Http("GET","/api/bridge/next?ea_id="+EA_ID,"",response) && StringFind(response,"\"id\"")>=0)
      ExecuteCommand(response);
}
int OnInit() { EventSetTimer(MathMax(1,PollSeconds)); Print("ForexScalperAI bridge started. Configure WebRequest URL: ",BackendBaseURL); return INIT_SUCCEEDED; }
void OnTimer() { Poll(); }
void OnDeinit(const int reason) { EventKillTimer(); }
