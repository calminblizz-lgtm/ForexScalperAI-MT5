package com.forexscalperai

import android.content.Context
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import org.json.JSONTokener
import java.net.HttpURLConnection
import java.net.URL

private val Navy = Color(0xFF0B1220)
private val Panel = Color(0xFF111C30)
private val Mint = Color(0xFF45D6C5)
private val Muted = Color(0xFF9AAFC4)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MaterialTheme(colorScheme = darkColorScheme(primary = Mint, background = Navy, surface = Panel)) { ForexApp() } }
    }
}

private fun request(base: String, path: String, method: String = "GET", body: JSONObject? = null): Any {
    val url = URL(base.trimEnd('/') + path)
    val conn = (url.openConnection() as HttpURLConnection).apply {
        requestMethod = method
        connectTimeout = 4000
        readTimeout = 7000
        setRequestProperty("Accept", "application/json")
        if (body != null) {
            doOutput = true
            setRequestProperty("Content-Type", "application/json")
            outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
        }
    }
    try {
        val code = conn.responseCode
        val stream = if (code in 200..299) conn.inputStream else conn.errorStream
        val text = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
        if (code !in 200..299) throw IllegalStateException("HTTP $code: $text")
        return if (text.isBlank()) JSONObject() else JSONTokener(text).nextValue()
    } finally { conn.disconnect() }
}

@Composable
private fun ForexApp() {
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences("forexscalperai", Context.MODE_PRIVATE) }
    var baseUrl by remember { mutableStateOf(prefs.getString("backend", "http://127.0.0.1:8765") ?: "http://127.0.0.1:8765") }
    var symbol by remember { mutableStateOf("XAUUSDm") }
    var timeframe by remember { mutableStateOf("M5") }
    var bars by remember { mutableStateOf("10000") }
    var risk by remember { mutableStateOf("0.25") }
    var daily by remember { mutableStateOf("2") }
    var spread by remember { mutableStateOf("50") }
    var sl by remember { mutableStateOf("300") }
    var tp by remember { mutableStateOf("300") }
    var maxPos by remember { mutableStateOf("1") }
    var confirmed by remember { mutableStateOf(false) }
    var mt5 by remember { mutableStateOf("Not checked") }
    var trading by remember { mutableStateOf("Not checked") }
    var strategies by remember { mutableStateOf("No strategies loaded") }
    var research by remember { mutableStateOf("Choose your broker symbol and timeframe.") }
    var message by remember { mutableStateOf("Backend not checked yet") }
    var busy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    fun runTask(block: suspend () -> Unit) {
        if (busy) return
        scope.launch { busy = true; try { block() } catch (e: Exception) { message = e.message ?: "Request failed" } finally { busy = false } }
    }
    suspend fun refresh() {
        val result = withContext(Dispatchers.IO) {
            val m = request(baseUrl, "/api/mt5/status")
            val t = request(baseUrl, "/api/trading/status")
            val s = request(baseUrl, "/api/strategies")
            Triple(m, t, s)
        }
        mt5 = pretty(result.first)
        trading = pretty(result.second)
        strategies = pretty(result.third)
        message = "Connected to backend API"
    }
    LaunchedEffect(Unit) {
        while (true) {
            try { refresh() } catch (e: Exception) { message = e.message ?: "Backend unavailable" }
            delay(15000)
        }
    }

    Surface(color = Navy, modifier = Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("ForexScalperAI", style = MaterialTheme.typography.headlineMedium, color = Mint, fontWeight = FontWeight.Bold)
            Text("Native Android trading workstation · MT5 Winlator bridge", color = Muted)
            Card(colors = CardDefaults.cardColors(containerColor = Panel)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Backend connection", style = MaterialTheme.typography.titleLarge)
                    OutlinedTextField(value = baseUrl, onValueChange = { baseUrl = it; prefs.edit().putString("backend", it).apply() }, label = { Text("Termux backend URL") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    Button(onClick = { runTask { refresh() } }, enabled = !busy, modifier = Modifier.fillMaxWidth()) { Text(if (busy) "Working…" else "Refresh connection") }
                    Text(message, color = Muted)
                }
            }
            InfoCard("MT5 connection", mt5)
            Card(colors = CardDefaults.cardColors(containerColor = Panel)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Historical research", style = MaterialTheme.typography.titleLarge)
                    OutlinedTextField(symbol, { symbol = it }, label = { Text("Exact broker symbol") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    Text("Timeframe", color = Muted)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("M1","M5","M15","H1","H4","D1").forEach { tf -> FilterChip(selected = timeframe == tf, onClick = { timeframe = tf }, label = { Text(tf) }) }
                    }
                    NumberField("Historical bars", bars, { bars = it })
                    Button(onClick = { runTask {
                        val result = withContext(Dispatchers.IO) {
                            request(baseUrl, "/api/research/discover", "POST", JSONObject().put("symbol", symbol.trim()).put("timeframe", timeframe).put("bars", bars.toIntOrNull() ?: 10000))
                        }
                        research = pretty(result)
                        refresh()
                    } }, enabled = !busy && symbol.isNotBlank(), modifier = Modifier.fillMaxWidth()) { Text("Load history & discover strategies") }
                    Text(research, color = Muted)
                }
            }
            InfoCard("Discovered strategies", strategies)
            Card(colors = CardDefaults.cardColors(containerColor = Panel)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Automatic execution authorization", style = MaterialTheme.typography.titleLarge)
                    Text("Requires a verified MT5 account. All backend and broker risk interlocks remain mandatory. Use a demo account for validation.", color = Muted)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        NumberField("Risk %", risk, { risk = it }, Modifier.weight(1f))
                        NumberField("Daily loss %", daily, { daily = it }, Modifier.weight(1f))
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        NumberField("Max spread points", spread, { spread = it }, Modifier.weight(1f))
                        NumberField("Stop loss points", sl, { sl = it }, Modifier.weight(1f))
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        NumberField("Take profit points", tp, { tp = it }, Modifier.weight(1f))
                        NumberField("Max positions", maxPos, { maxPos = it }, Modifier.weight(1f))
                    }
                    Row {
                        Checkbox(checked = confirmed, onCheckedChange = { confirmed = it })
                        Text("I verified the connected MT5 account and authorize automatic execution", color = Muted, modifier = Modifier.padding(top = 12.dp))
                    }
                    Button(onClick = { runTask {
                        val result = withContext(Dispatchers.IO) {
                            request(baseUrl, "/api/trading/authorize", "POST",
                                JSONObject().put("confirm_demo_or_live_account", confirmed)
                                    .put("risk_percent", risk.toDouble()).put("daily_loss_percent", daily.toDouble())
                                    .put("max_spread_points", spread.toDouble()).put("stop_loss_points", sl.toInt())
                                    .put("take_profit_points", tp.toInt()).put("max_positions_per_symbol", maxPos.toInt()))
                        }
                        trading = pretty(result)
                        message = "Authorization request accepted by backend"
                    } }, enabled = !busy, modifier = Modifier.fillMaxWidth()) { Text("Authorize automatic execution") }
                    Button(onClick = { runTask {
                        val result = withContext(Dispatchers.IO) { request(baseUrl, "/api/trading/emergency-stop", "POST", JSONObject()) }
                        trading = result.toString(2)
                        message = "Emergency stop requested"
                    } }, enabled = !busy, colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFB83A46)), modifier = Modifier.fillMaxWidth()) { Text("EMERGENCY STOP") }
                    InfoText(trading)
                }
            }
            Text("ForexScalperAI · Backend controls trading; Android app is the operator interface.", color = Muted, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun pretty(value: Any): String = when (value) { is JSONObject -> value.toString(2); is JSONArray -> value.toString(2); else -> value.toString() }

@Composable
private fun InfoCard(title: String, value: String) {
    Card(colors = CardDefaults.cardColors(containerColor = Panel)) {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(title, style = MaterialTheme.typography.titleLarge)
            InfoText(value)
        }
    }
}
@Composable
private fun InfoText(value: String) {
    Text(value, color = Muted, style = MaterialTheme.typography.bodySmall)
}
@Composable
private fun NumberField(label: String, value: String, onValue: (String) -> Unit, modifier: Modifier = Modifier.fillMaxWidth()) {
    OutlinedTextField(value = value, onValueChange = onValue, label = { Text(label) }, singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal), modifier = modifier)
}
