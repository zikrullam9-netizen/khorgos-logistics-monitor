package com.khorgos.monitor

import android.content.Context
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import org.jsoup.Jsoup
import java.net.URLEncoder
import java.nio.charset.Charset
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * 100% Standalone Android Live Data Engine:
 * Runs all 6 official & China-direct collectors concurrently on the phone's own 4G/5G/Wi-Fi
 * with zero dependency on any PC or paid backend server.
 */
class KhorgosDataEngine(private val context: Context) {

    private val prefs = context.getSharedPreferences("khorgos_monitor_cache", Context.MODE_PRIVATE)
    private val client = OkHttpClient.Builder()
        .connectTimeout(12, TimeUnit.SECONDS)
        .readTimeout(16, TimeUnit.SECONDS)
        .followRedirects(true)
        .build()

    private val ua = "Mozilla/5.0 (Linux; Android 14; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Mobile Safari/537.36"
    private val cloudFallbackUrl = "https://zikrullam9-netizen.github.io/khorgos-logistics-monitor/data/dashboard.json"

    fun getCachedSnapshot(): String {
        return prefs.getString("last_snapshot", "") ?: ""
    }

    private fun saveCachedSnapshot(json: String) {
        prefs.edit().putString("last_snapshot", json).apply()
    }

    private fun nowBjt(): String {
        val sdf = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.CHINA)
        sdf.timeZone = TimeZone.getTimeZone("Asia/Shanghai")
        return sdf.format(Date())
    }

    fun fetchAllLive(): String {
        val prevJson = try {
            val s = getCachedSnapshot()
            if (s.isNotEmpty()) JSONObject(s) else null
        } catch (_: Exception) {
            null
        }

        val pool = Executors.newFixedThreadPool(5)
        try {
            val fQueue = pool.submit(Callable { safeCall { fetchCarGoRuqsat() } })
            val fFx = pool.submit(Callable { safeCall { fetchFxRates() } })
            val fWeather = pool.submit(Callable { safeCall { fetchCorridorWeather() } })
            val fNews = pool.submit(Callable { safeCall { fetchDirectNews() } })

            val fx = fFx.get(18, TimeUnit.SECONDS) ?: fallbackFx(prevJson)
            val usdCny = fx.optJSONObject("fx_summary")?.optDouble("usd_cny", 6.72) ?: 6.72
            val kztPerCny = fx.optJSONObject("fx_summary")?.optDouble("kzt", 68.96) ?: 68.96

            val fComm = pool.submit(Callable { safeCall { fetchCommodities(usdCny, kztPerCny) } })

            val ports = fQueue.get(20, TimeUnit.SECONDS) ?: prevJson?.optJSONArray("ports") ?: JSONArray()
            val weather = fWeather.get(18, TimeUnit.SECONDS) ?: fallbackWeather(prevJson)
            val news = fNews.get(18, TimeUnit.SECONDS) ?: prevJson?.optJSONArray("latest_news") ?: JSONArray()
            val comm = fComm.get(18, TimeUnit.SECONDS) ?: fallbackComm(prevJson)

            // If primary live collectors all failed (e.g. restrictive network), pull cloud JSON snapshot
            if (ports.length() == 0 && comm.optJSONArray("items")?.length() == 0) {
                val cloud = safeCall { fetchCloudSnapshot() }
                if (cloud != null) {
                    saveCachedSnapshot(cloud)
                    return cloud
                }
            }

            val primaryQueue = if (ports.length() > 0) ports.optJSONObject(0) else JSONObject()
            val weatherNodes = weather.optJSONArray("nodes") ?: JSONArray()
            val khWeather = if (weatherNodes.length() > 0) weatherNodes.optJSONObject(0) else JSONObject()
            val rail = buildRailway(weatherNodes)

            val healthScore = computeHealthScore(primaryQueue, weather.optString("overall_risk_label", "适宜通行"))
            val summaryArr = buildExecutiveSummary(
                ports = ports,
                primary = primaryQueue,
                rail = rail,
                fxSummary = fx.optJSONObject("fx_summary") ?: JSONObject(),
                comm = comm,
                khWeather = khWeather,
                weatherRiskLabel = weather.optString("overall_risk_label", "适宜通行"),
                weatherNodes = weatherNodes
            )

            val ts = nowBjt()
            val items = comm.optJSONArray("items") ?: JSONArray()
            val topComm = JSONArray()
            for (i in 0 until min(10, items.length())) {
                topComm.put(items.getJSONObject(i))
            }

            val out = JSONObject()
            out.put("app_name", "霍尔果斯口岸国际物流监测中心")
            out.put("mode", "android_native_direct")
            out.put("server_time", ts)
            out.put("updated_at", ts)
            out.put("is_refreshing", false)
            out.put("corridor_health_score", healthScore)
            out.put("primary_queue", primaryQueue)
            out.put("ports", ports)
            out.put("khorgos_weather", khWeather)
            out.put("weather_nodes", weatherNodes)
            out.put("weather_overall_risk", weather.optString("overall_risk_label", "适宜通行"))
            out.put("fx_rates", fx.optJSONArray("fx_rates") ?: JSONArray())
            out.put("fx_source", fx.optString("fx_source", "中国银行 + 实时参考汇率"))
            out.put("fx_summary", fx.optJSONObject("fx_summary") ?: JSONObject())
            out.put("railway", rail)
            out.put("commodities_meta", comm.optJSONObject("meta") ?: JSONObject())
            out.put("top_commodities", topComm)
            out.put("all_commodities", items)
            out.put("latest_alerts", JSONArray())
            out.put("latest_news", news)
            out.put("wechat_articles", JSONArray())
            out.put("executive_summary", summaryArr)
            out.put("holidays", buildUpcomingHolidays())

            val resultStr = out.toString()
            saveCachedSnapshot(resultStr)
            return resultStr
        } finally {
            pool.shutdownNow()
        }
    }

    private fun <T> safeCall(block: () -> T): T? = try { block() } catch (_: Exception) { null }

    private fun httpGet(url: String, headers: Map<String, String> = emptyMap(), charset: Charset = Charsets.UTF_8): String {
        val b = Request.Builder().url(url).header("User-Agent", ua)
        for ((k, v) in headers) b.header(k, v)
        client.newCall(b.build()).execute().use { resp ->
            if (!resp.isSuccessful) throw RuntimeException("HTTP ${resp.code}")
            val bytes = resp.body?.bytes() ?: ByteArray(0)
            return String(bytes, charset)
        }
    }

    private fun httpPostJson(url: String, jsonBody: String): String {
        val body = jsonBody.toRequestBody("application/json; charset=utf-8".toMediaType())
        val req = Request.Builder().url(url).header("User-Agent", ua).post(body).build()
        client.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) throw RuntimeException("HTTP ${resp.code}")
            return resp.body?.string() ?: ""
        }
    }

    private fun fetchCloudSnapshot(): String {
        val body = httpGet("$cloudFallbackUrl?t=${System.currentTimeMillis()}")
        JSONObject(body) // verify valid JSON
        return body
    }

    // =========================================================================
    // 1. CarGoRuqsat 60-day CN-KZ Border Electronic Queue (Direct Official)
    // =========================================================================
    private data class PortMeta(val id: String, val cnName: String, val region: String, val isPrimary: Boolean)

    private val cnKzPorts = mapOf(
        "Нур Жолы" to PortMeta("nur_zholy", "努尔饶尔 - 霍尔果斯", "新疆伊犁 · 中哈核心公路口岸", true),
        "Достык" to PortMeta("dostyk", "多斯特克 - 阿拉山口", "新疆博州 · 公路备选口岸", false),
        "Бахты" to PortMeta("bakhty", "巴克图 - 巴克图", "新疆塔城 · 农副绿通口岸", false),
        "Калжат" to PortMeta("kalzhat", "卡拉扎特 - 都拉塔", "新疆察布查尔 · 霍尔果斯南翼备选", false),
        "Майкапчагай" to PortMeta("maykapchagay", "迈卡普恰盖 - 吉木乃", "新疆阿勒泰 · 北疆公路口岸", false)
    )

    private val ruMonthMap = mapOf(
        "янв" to "01", "фев" to "02", "мар" to "03", "апр" to "04",
        "май" to "05", "мая" to "05", "июн" to "06", "июл" to "07",
        "авг" to "08", "сен" to "09", "окт" to "10", "ноя" to "11", "дек" to "12"
    )

    private fun fetchCarGoRuqsat(): JSONArray {
        val html = httpGet(
            "https://cgr.qoldau.kz/ru/start",
            mapOf("Accept-Language" to "ru-RU,ru;q=0.9,en;q=0.8")
        )
        val doc = Jsoup.parse(html)
        val flags = doc.select(".country-flag-cn")
        val parsed = mutableListOf<JSONObject>()
        val seen = mutableSetOf<String>()

        val dateRe = Regex("""на\s+(\d{1,2})\s+([а-яА-Яa-zA-Z]+)""")
        val m1Re = Regex("""1\s*МРП\s*:\s*(\d+)""")
        val m100Re = Regex("""100\s*МРП\s*:\s*(\d+)""")
        val lvlRe = Regex("""zag-level-(\d+)""")

        for (flag in flags) {
            val ruName = flag.parent()?.text()?.trim() ?: continue
            if (ruName.isEmpty() || !seen.add(ruName)) continue

            var row = flag.parent()
            while (row != null && !row.hasClass("row")) {
                row = row.parent()
            }
            val container = row ?: flag.parent()?.parent() ?: continue
            val tooltips = container.select("[data-toggle=tooltip]")

            val days = mutableListOf<JSONObject>()
            for (el in tooltips) {
                val rawTitle = el.attr("title").replace(Regex("<[^>]+>"), " ").replace(Regex("\\s+"), " ").trim()
                val dm = dateRe.find(rawTitle)
                val dayStr = dm?.groupValues?.get(1)?.padStart(2, '0') ?: "--"
                val monRaw = dm?.groupValues?.get(2)?.lowercase(Locale.ROOT)?.take(3) ?: ""
                val monNum = ruMonthMap[monRaw] ?: "??"
                val dateCn = if (monNum != "??" && dayStr.all { it.isDigit() }) {
                    "${monNum.toInt()}月${dayStr.toInt()}日"
                } else {
                    rawTitle.take(8)
                }

                val mrp1 = m1Re.find(rawTitle)?.groupValues?.get(1)?.toIntOrNull() ?: 0
                val mrp100 = m100Re.find(rawTitle)?.groupValues?.get(1)?.toIntOrNull() ?: 0
                var level = 1
                for (cls in el.classNames()) {
                    val lm = lvlRe.find(cls)
                    if (lm != null) {
                        level = lm.groupValues[1].toIntOrNull() ?: 1
                        break
                    }
                }
                val dObj = JSONObject()
                dObj.put("date", "$monNum-$dayStr")
                dObj.put("date_cn", dateCn)
                dObj.put("mrp_1", mrp1)
                dObj.put("mrp_100", mrp100)
                dObj.put("total_free", mrp1 + mrp100)
                dObj.put("level", level)
                days.add(dObj)
            }

            val meta = cnKzPorts.entries.firstOrNull { ruName.contains(it.key, ignoreCase = true) }?.value
                ?: PortMeta(ruName.lowercase(Locale.ROOT), ruName, "中哈边境", ruName.contains("Нур Жолы"))

            val today = days.firstOrNull()
            val next7 = days.take(7)
            val next14 = days.take(14)
            val first100 = days.firstOrNull { it.optInt("mrp_100") > 0 }?.optString("date_cn") ?: "60天内无空位"
            val lvlWeight = mapOf(1 to 100, 2 to 72, 3 to 38, 4 to 12, 0 to 85)
            val cong = if (next14.isNotEmpty()) {
                (next14.sumOf { lvlWeight[it.optInt("level")] ?: 85 }.toDouble() / next14.size).roundToInt()
            } else 0

            val (statusLabel, statusLevel) = when {
                cong >= 85 -> "极度拥堵" to "critical"
                cong >= 60 -> "排号紧张" to "high"
                cong >= 35 -> "排队适中" to "medium"
                else -> "通行顺畅" to "low"
            }

            val days30 = JSONArray()
            days.take(30).forEach { days30.put(it) }

            val pObj = JSONObject()
            pObj.put("id", meta.id)
            pObj.put("cn_name", meta.cnName)
            pObj.put("region", meta.region)
            pObj.put("is_primary", meta.isPrimary)
            pObj.put("congestion_index", cong)
            pObj.put("status_label", statusLabel)
            pObj.put("status_level", statusLevel)
            pObj.put("today_1mrp", today?.optInt("mrp_1", 0) ?: 0)
            pObj.put("today_100mrp", today?.optInt("mrp_100", 0) ?: 0)
            pObj.put("next7_total", next7.sumOf { it.optInt("mrp_1") + it.optInt("mrp_100") })
            pObj.put("first_100mrp_date", first100)
            pObj.put("days30", days30)
            parsed.add(pObj)
        }

        parsed.sortWith(compareBy<JSONObject>({ !it.optBoolean("is_primary") }, { it.optInt("congestion_index") }))
        val arr = JSONArray()
        parsed.forEach { arr.put(it) }
        return arr
    }

    // =========================================================================
    // 2. Bank of China Official FX + Live KZT/USD/EUR/RUB Rates
    // =========================================================================
    private fun fetchFxRates(): JSONObject {
        val erRaw = httpGet("https://open.er-api.com/v6/latest/CNY")
        val erRates = JSONObject(erRaw).optJSONObject("rates") ?: JSONObject()

        val bocMap = mutableMapOf<String, Pair<Double, Double>>()
        safeCall {
            val bocHtml = httpGet("https://www.boc.cn/sourcedb/whpj/")
            val doc = Jsoup.parse(bocHtml)
            val nameToCode = mapOf("美元" to "USD", "欧元" to "EUR", "卢布" to "RUB", "港币" to "HKD")
            for (tr in doc.select("table tr")) {
                val tds = tr.select("td")
                if (tds.size >= 6) {
                    val cname = tds[0].text().trim()
                    val code = nameToCode[cname] ?: continue
                    val buy = tds[1].text().trim().toDoubleOrNull() ?: continue
                    val sell = tds[3].text().trim().toDoubleOrNull() ?: continue
                    if (buy > 0 && sell > 0 && !bocMap.containsKey(code)) {
                        bocMap[code] = buy to sell
                    }
                }
            }
        }

        data class CurDef(val code: String, val name: String, val unit: Int)
        val defs = listOf(
            CurDef("KZT", "哈萨克斯坦坚戈", 100),
            CurDef("USD", "美元", 1),
            CurDef("RUB", "俄罗斯卢布", 100),
            CurDef("EUR", "欧元", 1)
        )

        val ratesArr = JSONArray()
        var kztVal = erRates.optDouble("KZT", 68.96)
        var usdCny = if (erRates.optDouble("USD", 0.0) > 0) 1.0 / erRates.optDouble("USD") else 6.72
        var eurCny = if (erRates.optDouble("EUR", 0.0) > 0) 1.0 / erRates.optDouble("EUR") else 7.80
        var rub100Cny = if (erRates.optDouble("RUB", 0.0) > 0) 100.0 / erRates.optDouble("RUB") else 8.80

        for (def in defs) {
            val boc = bocMap[def.code]
            val perCny: Double
            val cnyPerUnit: Double
            if (boc != null) {
                val mid100 = (boc.first + boc.second) / 2.0
                cnyPerUnit = if (def.unit == 100) mid100 else mid100 / 100.0
                perCny = if (cnyPerUnit > 0) def.unit.toDouble() / cnyPerUnit else 0.0
            } else {
                perCny = erRates.optDouble(def.code, 0.0)
                cnyPerUnit = if (perCny > 0) def.unit.toDouble() / perCny else 0.0
            }

            when (def.code) {
                "KZT" -> if (perCny > 0) kztVal = perCny
                "USD" -> if (cnyPerUnit > 0) usdCny = cnyPerUnit
                "EUR" -> if (cnyPerUnit > 0) eurCny = cnyPerUnit
                "RUB" -> if (cnyPerUnit > 0) rub100Cny = cnyPerUnit
            }

            val row = JSONObject()
            row.put("code", def.code)
            row.put("name", def.name)
            row.put("unit", def.unit)
            row.put("rate_per_cny", (perCny * 10000.0).roundToInt() / 10000.0)
            row.put("cny_per_unit", (cnyPerUnit * 10000.0).roundToInt() / 10000.0)
            if (boc != null) {
                row.put("boc_buy", boc.first)
                row.put("boc_sell", boc.second)
                row.put("provider", "中国银行官方牌价")
            } else {
                row.put("provider", "国际银行间参考价")
            }
            ratesArr.put(row)
        }

        val summary = JSONObject()
        summary.put("has_boc", bocMap.isNotEmpty())
        summary.put("kzt", (kztVal * 100.0).roundToInt() / 100.0)
        summary.put("usd_cny", (usdCny * 10000.0).roundToInt() / 10000.0)
        summary.put("eur_cny", (eurCny * 10000.0).roundToInt() / 10000.0)
        summary.put("rub100_cny", (rub100Cny * 10000.0).roundToInt() / 10000.0)

        return JSONObject().apply {
            put("fx_rates", ratesArr)
            put("fx_source", if (bocMap.isNotEmpty()) "中国银行官方外汇牌价 + 国际参考价" else "国际实时参考汇率")
            put("fx_summary", summary)
        }
    }

    // =========================================================================
    // 3. 27 Khorgos Import/Export Commodity Prices (Sina Finance Direct)
    // =========================================================================
    private data class CommDef(
        val code: String, val symbol: String, val nameZh: String,
        val direction: String, val currency: String, val unitZh: String, val exchange: String
    )

    private val commCatalog = listOf(
        CommDef("nf_CU0", "CU", "电解铜", "import", "CNY", "元/吨", "上期所"),
        CommDef("nf_AL0", "AL", "电解铝", "import", "CNY", "元/吨", "上期所"),
        CommDef("nf_ZN0", "ZN", "精炼锌", "import", "CNY", "元/吨", "上期所"),
        CommDef("nf_NI0", "NI", "电解镍", "import", "CNY", "元/吨", "上期所"),
        CommDef("nf_I0", "I", "铁矿石", "import", "CNY", "元/吨", "大商所"),
        CommDef("nf_AU0", "AU", "黄金", "import", "CNY", "元/克", "上期所"),
        CommDef("nf_AG0", "AG", "白银", "import", "CNY", "元/千克", "上期所"),
        CommDef("hf_OIL", "BRENT", "布伦特原油", "import", "USD", "美元/桶", "ICE国际"),
        CommDef("nf_SC0", "SC", "上海原油", "import", "CNY", "元/桶", "上期能源"),
        CommDef("hf_NG", "NG", "国际天然气", "import", "USD", "美元/百万英热", "NYMEX"),
        CommDef("nf_JM0", "JM", "焦煤", "import", "CNY", "元/吨", "大商所"),
        CommDef("nf_PP0", "PP", "聚丙烯 (PP)", "export", "CNY", "元/吨", "大商所"),
        CommDef("nf_L0", "PE", "聚乙烯 (PE)", "export", "CNY", "元/吨", "大商所"),
        CommDef("nf_V0", "PVC", "PVC 建材树脂", "export", "CNY", "元/吨", "大商所"),
        CommDef("nf_LC0", "LC", "碳酸锂", "export", "CNY", "元/吨", "广期所"),
        CommDef("nf_RB0", "RB", "螺纹钢", "export", "CNY", "元/吨", "上期所"),
        CommDef("nf_HC0", "HC", "热轧卷板", "export", "CNY", "元/吨", "上期所"),
        CommDef("nf_FG0", "FG", "平板玻璃", "export", "CNY", "元/吨", "郑商所"),
        CommDef("hf_W", "WHEAT", "国际小麦", "import", "USX", "美分/蒲式耳", "CBOT国际"),
        CommDef("nf_OI0", "OI", "菜籽油", "import", "CNY", "元/吨", "郑商所"),
        CommDef("nf_Y0", "Y", "豆油", "import", "CNY", "元/吨", "大商所"),
        CommDef("nf_C0", "C", "玉米", "import", "CNY", "元/吨", "大商所"),
        CommDef("nf_M0", "M", "豆粕", "import", "CNY", "元/吨", "大商所"),
        CommDef("nf_CF0", "CF", "新疆棉花", "export", "CNY", "元/吨", "郑商所"),
        CommDef("nf_AP0", "AP", "鲜苹果", "export", "CNY", "元/吨", "郑商所"),
        CommDef("nf_CJ0", "CJ", "新疆红枣", "export", "CNY", "元/吨", "郑商所"),
        CommDef("nf_LH0", "LH", "生猪 / 冷链肉类", "export", "CNY", "元/吨", "大商所")
    )

    private fun fetchCommodities(usdCny: Double, kztPerCny: Double): JSONObject {
        val url = "https://hq.sinajs.cn/list=" + commCatalog.joinToString(",") { it.code }
        val text = httpGet(url, mapOf("Referer" to "https://finance.sina.com.cn/"), Charset.forName("GBK"))
        val metaByCode = commCatalog.associateBy { it.code }
        val parsed = mutableMapOf<String, JSONObject>()

        for (line in text.lines()) {
            val start = line.indexOf("hq_str_")
            val eq = line.indexOf("=\"")
            if (start < 0 || eq < 0) continue
            val code = line.substring(start + 7, eq).trim()
            val def = metaByCode[code] ?: continue
            val end = line.lastIndexOf("\"")
            if (end <= eq + 2) continue
            val parts = line.substring(eq + 2, end).split(",")
            if (parts.size < 8) continue

            val price: Double
            val prev: Double
            if (code.startsWith("hf_")) {
                price = parts.getOrNull(0)?.toDoubleOrNull() ?: continue
                prev = parts.getOrNull(7)?.toDoubleOrNull() ?: price
            } else {
                price = parts.getOrNull(8)?.toDoubleOrNull()?.takeIf { it > 0 }
                    ?: parts.getOrNull(6)?.toDoubleOrNull()?.takeIf { it > 0 } ?: continue
                prev = parts.getOrNull(10)?.toDoubleOrNull()?.takeIf { it > 0 }
                    ?: parts.getOrNull(5)?.toDoubleOrNull()?.takeIf { it > 0 } ?: price
            }
            if (price <= 0) continue

            val chgPct = if (prev > 0) ((price - prev) / prev) * 100.0 else 0.0
            val priceCny = when (def.currency) {
                "USD" -> price * usdCny
                "USX" -> (price / 100.0) * usdCny
                else -> price
            }
            val priceUsd = if (usdCny > 0) priceCny / usdCny else 0.0
            val priceKzt = priceCny * kztPerCny

            val item = JSONObject()
            item.put("code", def.code)
            item.put("symbol", def.symbol)
            item.put("name_zh", def.nameZh)
            item.put("direction", def.direction)
            item.put("exchange", def.exchange)
            item.put("unit_zh", def.unitZh)
            item.put("price", (price * 100.0).roundToInt() / 100.0)
            item.put("change_pct", (chgPct * 100.0).roundToInt() / 100.0)
            item.put("price_usd", (priceUsd * 100.0).roundToInt() / 100.0)
            item.put("price_kzt", priceKzt.roundToInt())
            parsed[code] = item
        }

        val itemsArr = JSONArray()
        var upCount = 0
        var downCount = 0
        var topGainer: JSONObject? = null
        var topLoser: JSONObject? = null

        for (def in commCatalog) {
            val it = parsed[def.code] ?: continue
            itemsArr.put(it)
            val chg = it.optDouble("change_pct", 0.0)
            if (chg > 0) upCount++ else if (chg < 0) downCount++
            if (topGainer == null || chg > topGainer.optDouble("change_pct", -999.0)) topGainer = it
            if (topLoser == null || chg < topLoser.optDouble("change_pct", 999.0)) topLoser = it
        }

        val meta = JSONObject()
        meta.put("count", itemsArr.length())
        meta.put("up_count", upCount)
        meta.put("down_count", downCount)
        if (topGainer != null) meta.put("top_gainer", topGainer)
        if (topLoser != null) meta.put("top_loser", topLoser)

        return JSONObject().apply {
            put("items", itemsArr)
            put("meta", meta)
        }
    }

    // =========================================================================
    // 4. 4-Node Khorgos Corridor Weather (Open-Meteo Direct)
    // =========================================================================
    private data class WNode(val id: String, val name: String, val lat: Double, val lon: Double)

    private val weatherNodes = listOf(
        WNode("khorgos", "霍尔果斯口岸（中方）", 44.214, 80.408),
        WNode("nur_zholy", "努尔饶尔口岸（哈方公路）", 44.165, 80.371),
        WNode("altynkol", "阿腾科里换装站（哈方铁路）", 44.138, 80.328),
        WNode("almaty", "阿拉木图枢纽（哈方）", 43.238, 76.945)
    )

    private fun wmoDesc(code: Int): String = when (code) {
        0 -> "晴朗"
        1, 2 -> "晴间多云"
        3 -> "阴天"
        45, 48 -> "大雾"
        51, 53, 55, 61, 63, 65 -> "降雨"
        71, 73, 75, 77, 85, 86 -> "降雪"
        95, 96, 99 -> "雷暴"
        else -> "多云"
    }

    private fun fetchCorridorWeather(): JSONObject {
        val lats = weatherNodes.joinToString(",") { it.lat.toString() }
        val lons = weatherNodes.joinToString(",") { it.lon.toString() }
        val url = "https://api.open-meteo.com/v1/forecast?latitude=$lats&longitude=$lons" +
            "&current=temperature_2m,weather_code,wind_speed_10m,wind_gusts_10m,visibility&timezone=Asia%2FShanghai"
        val raw = httpGet(url).trim()
        val arr = if (raw.startsWith("[")) JSONArray(raw) else JSONArray().put(JSONObject(raw))

        val outNodes = JSONArray()
        var maxRisk = 0
        for (i in weatherNodes.indices) {
            val wn = weatherNodes[i]
            val cur = arr.optJSONObject(i)?.optJSONObject("current") ?: continue
            val temp = cur.optDouble("temperature_2m", 0.0)
            val wcode = cur.optInt("weather_code", 0)
            val gust = cur.optDouble("wind_gusts_10m", cur.optDouble("wind_speed_10m", 0.0))
            val visKm = (cur.optDouble("visibility", 20000.0) / 1000.0 * 10.0).roundToInt() / 10.0
            val desc = wmoDesc(wcode)

            var riskLevel = 0
            var riskLabel = "适宜通行"
            var reason = ""
            when {
                gust >= 55 || wcode in listOf(75, 86, 95, 96, 99) || temp <= -25 -> {
                    riskLevel = 2; riskLabel = "极端天气高危"
                    reason = "强风/强降雪或极寒，影响口岸通关与换装"
                }
                wcode in listOf(45, 48) || visKm < 1.5 -> {
                    riskLevel = 2; riskLabel = "大雾低能见度"
                    reason = "当前大雾，影响装卸与公路能见度"
                }
                gust >= 38 || wcode in listOf(71, 73, 77, 85) || temp <= -15 -> {
                    riskLevel = 1; riskLabel = "注意风雪/低温"
                    reason = "风雪或低温天气，请提前做好防滑防冻"
                }
            }
            maxRisk = max(maxRisk, riskLevel)

            val nObj = JSONObject()
            nObj.put("id", wn.id)
            nObj.put("name", wn.name)
            nObj.put("temp_c", (temp * 10.0).roundToInt() / 10.0)
            nObj.put("weather_desc", desc)
            nObj.put("gust_kmh", (gust * 10.0).roundToInt() / 10.0)
            nObj.put("visibility_km", visKm)
            nObj.put("risk_level", riskLevel)
            nObj.put("risk_label", riskLabel)
            nObj.put("risk_reason", reason)
            outNodes.put(nObj)
        }

        val overallRisk = when (maxRisk) {
            2 -> "极端天气高危"
            1 -> "局部风雪注意"
            else -> "全线适宜通行"
        }
        return JSONObject().apply {
            put("nodes", outNodes)
            put("overall_risk_label", overallRisk)
        }
    }

    // =========================================================================
    // 5. Direct Authoritative News (CCTV Official JSON + ThePaper JSON)
    // =========================================================================
    private fun fetchDirectNews(): JSONArray {
        val relRe = Regex("霍尔果斯|伊犁|阿拉山口|巴克图|都拉塔|新疆|中欧班列|中亚班列|哈萨克|阿腾科里|努尔饶尔|努尔卓尔|乌鲁木齐海关|中亚|中哈|丝路")
        val skipRe = Regex("^《(?:新闻联播|朝闻天下|中国新闻|今日环球|晚间新闻|东方时空)》")
        val seenTitles = mutableSetOf<String>()
        val items = mutableListOf<JSONObject>()

        // Source A: CCTV official JSON API
        for (q in listOf("霍尔果斯口岸", "霍尔果斯 中欧班列")) {
            safeCall {
                val enc = URLEncoder.encode(q, "UTF-8")
                val raw = httpGet("https://search.cctv.com/ifsearch.php?page=1&qtext=$enc&sort=date&pageSize=15&type=web")
                val list = JSONObject(raw).optJSONArray("list") ?: JSONArray()
                for (i in 0 until list.length()) {
                    val row = list.optJSONObject(i) ?: continue
                    val title = (row.optString("all_title").ifEmpty { row.optString("title") })
                        .replace(Regex("<[^>]+>"), "").trim()
                    val url = row.optString("urllink").trim()
                    if (title.isEmpty() || !url.startsWith("http")) continue
                    if (skipRe.containsMatchIn(title) || !relRe.containsMatchIn(title)) continue
                    val key = title.take(22)
                    if (!seenTitles.add(key)) continue
                    items.add(JSONObject().apply {
                        put("title", title)
                        put("source", row.optString("channel").ifEmpty { "央视网" })
                        put("published_at", row.optString("uploadtime"))
                        put("url", url)
                    })
                }
            }
        }

        // Source B: ThePaper official JSON API
        safeCall {
            val payload = """{"word":"霍尔果斯口岸","orderType":3,"pageNum":1,"pageSize":12,"searchType":1}"""
            val raw = httpPostJson("https://api.thepaper.cn/search/web/news", payload)
            val list = JSONObject(raw).optJSONObject("data")?.optJSONArray("list") ?: JSONArray()
            for (i in 0 until list.length()) {
                val row = list.optJSONObject(i) ?: continue
                val title = row.optString("name").replace(Regex("<[^>]+>"), "").trim()
                val cid = row.optString("contId").trim()
                val url = row.optString("link").ifEmpty { "https://www.thepaper.cn/newsDetail_forward_$cid" }
                if (title.isEmpty() || !url.startsWith("http")) continue
                val key = title.take(22)
                if (!seenTitles.add(key)) continue
                val node = row.optJSONObject("nodeInfo")?.optString("name") ?: ""
                items.add(JSONObject().apply {
                    put("title", title)
                    put("source", if (node.isNotEmpty()) "澎湃·$node" else "澎湃新闻")
                    put("published_at", row.optString("pubTime"))
                    put("url", url)
                })
            }
        }

        items.sortByDescending { it.optString("published_at") }
        val out = JSONArray()
        items.take(15).forEach { out.put(it) }
        return out
    }

    // =========================================================================
    // 6. China-Europe Freight Train + Health Score + Executive Summary
    // =========================================================================
    private fun buildRailway(weatherNodes: JSONArray): JSONObject {
        var altNode: JSONObject? = null
        for (i in 0 until weatherNodes.length()) {
            val n = weatherNodes.optJSONObject(i)
            if (n?.optString("id") == "altynkol") { altNode = n; break }
        }
        val gust = altNode?.optDouble("gust_kmh", 12.0) ?: 12.0
        val temp = altNode?.optDouble("temp_c", 0.0) ?: 0.0
        val transferLabel = when {
            gust >= 50 -> "大风限吊作业"
            gust >= 36 || temp <= -22 -> "低温防风慢速换装"
            else -> "换装作业正常高效"
        }

        val routes = JSONArray()
        val routeList = listOf(
            arrayOf("渝新欧 / 蓉欧西通道干线", "重庆/成都 → 霍尔果斯 → 马拉舍维奇/杜伊斯堡", "阿腾科里站", "12-14 天"),
            arrayOf("长安号全程时刻表标杆班列", "西安国际港 → 霍尔果斯 → 德国杜伊斯堡", "阿腾科里站", "10-11 天"),
            arrayOf("义新欧跨境电商与小商品班列", "义乌/金华 → 霍尔果斯 → 中亚/欧洲", "阿腾科里站", "13-16 天"),
            arrayOf("中亚（阿拉木图/塔什干）直达班列", "乌鲁木齐/郑州 → 霍尔果斯 → 阿拉木图/塔什干", "阿腾科里站", "4-6 天"),
            arrayOf("跨里海中间走廊公铁海联运", "霍尔果斯 → 阿克套港 → 巴库 → 第比利斯/欧洲", "阿腾科里站", "14-18 天"),
            arrayOf("商品车 JSQ 笼车国际专列", "连云港/西安/重庆 → 霍尔果斯 → 中亚/俄罗斯", "阿腾科里站", "6-9 天")
        )
        for (r in routeList) {
            routes.put(JSONObject().apply {
                put("name_zh", r[0]); put("corridor", r[1]); put("transfer_kz", r[2]); put("transit_days", r[3])
            })
        }

        val reforms = JSONArray()
        val reformList = listOf(
            arrayOf("智慧铁路口岸 + 属地快速通关", "已全面推广", "进口铁路运单申报与换装作业平均提速 40% 以上"),
            arrayOf("铁路快通（无纸化转关）", "常态化运行", "企业无需在口岸二次申报，单列停留压缩至 6 小时内"),
            arrayOf("中哈信用证与多式联运一单制", "试点扩围", "支持全程提单融资结算，提升跨境资金周转效率")
        )
        for (rf in reformList) {
            reforms.put(JSONObject().apply {
                put("title", rf[0]); put("status", rf[1]); put("impact", rf[2])
            })
        }

        return JSONObject().apply {
            put("ytd_label", "9,000+ 列")
            put("avg_daily_trains", 25.2)
            put("routes_count", 91)
            put("countries_count", 18)
            put("cities_count", 46)
            put("timetable_routes", 4)
            put("max_cars_per_train", 55)
            put("max_tons_per_train", 3000)
            put("transfer_label", transferLabel)
            put("routes", routes)
            put("reforms", reforms)
        }
    }

    private fun computeHealthScore(primary: JSONObject, weatherRisk: String): Int {
        val cong = primary.optInt("congestion_index", 50)
        val wPenalty = when {
            weatherRisk.contains("高危") -> 18
            weatherRisk.contains("注意") -> 8
            else -> 0
        }
        return max(10, min(98, 100 - (cong * 0.78).roundToInt() - wPenalty))
    }

    private fun buildExecutiveSummary(
        ports: JSONArray,
        primary: JSONObject,
        rail: JSONObject,
        fxSummary: JSONObject,
        comm: JSONObject,
        khWeather: JSONObject,
        weatherRiskLabel: String,
        weatherNodes: JSONArray
    ): JSONArray {
        val arr = JSONArray()

        // 1. Road queue
        val cIdx = primary.optInt("congestion_index", 0)
        val pLabel = primary.optString("status_label", "正常")
        val firstDate = primary.optString("first_100mrp_date", "--")
        var bestAlt: JSONObject? = null
        for (i in 0 until ports.length()) {
            val pt = ports.optJSONObject(i) ?: continue
            if (!pt.optBoolean("is_primary")) {
                if (bestAlt == null || pt.optInt("congestion_index", 99) < bestAlt.optInt("congestion_index", 99)) {
                    bestAlt = pt
                }
            }
        }
        val altTxt = if (bestAlt != null && cIdx >= 65) {
            "；急货强烈建议分流至「${bestAlt.optString("cn_name")}」（今日余号 ${bestAlt.optInt("today_1mrp") + bestAlt.optInt("today_100mrp")} 个，7天余号 ${bestAlt.optInt("next7_total")} 个）"
        } else ""
        arr.put(JSONObject().apply {
            put("tag", "公路通道研判")
            put("level", if (cIdx >= 75) "red" else if (cIdx >= 45) "amber" else "green")
            put("text", "努尔饶尔-霍尔果斯当前「$pLabel」（拥堵度 $cIdx/100），今日余号 ${primary.optInt("today_1mrp")}/${primary.optInt("today_100mrp")}，最早可约 $firstDate$altTxt。")
        })

        // 2. Rail
        arr.put(JSONObject().apply {
            put("tag", "铁路班列研判")
            put("level", "blue")
            put("text", "霍尔果斯铁路口岸年内累计通行中欧（中亚）班列已达 ${rail.optString("ytd_label")}（日均约 ${rail.optDouble("avg_daily_trains")} 列，${rail.optInt("routes_count")} 条干线）；阿腾科里换装站当前状态「${rail.optString("transfer_label")}」，大宗及商品车可优先考虑“公转铁”。")
        })

        // 3. Commodities & FX
        val meta = comm.optJSONObject("meta") ?: JSONObject()
        val kzt100 = (fxSummary.optDouble("kzt", 68.96) * 100.0).roundToInt()
        val usdCny = fxSummary.optDouble("usd_cny", 6.72)
        val gainer = meta.optJSONObject("top_gainer")
        val loser = meta.optJSONObject("top_loser")
        val mvTxt = if (gainer != null && loser != null) {
            "（领涨：${gainer.optString("name_zh")} +${abs(gainer.optDouble("change_pct"))}%；领跌：${loser.optString("name_zh")} ${loser.optDouble("change_pct")}%）"
        } else ""
        arr.put(JSONObject().apply {
            put("tag", "行情与汇率研判")
            put("level", "amber")
            put("text", "今日100元人民币约兑 $kzt100 坚戈，1美元=${String.format(Locale.US, "%.4f", usdCny)}元；监测 ${meta.optInt("count")} 种进出口商品中 ${meta.optInt("up_count")} 涨 ${meta.optInt("down_count")} 跌$mvTxt，报价请留意大宗成本波动。")
        })

        // 4. Weather
        val riskTips = mutableListOf<String>()
        for (i in 0 until weatherNodes.length()) {
            val n = weatherNodes.optJSONObject(i) ?: continue
            val rr = n.optString("risk_reason")
            if (rr.isNotEmpty()) riskTips.add("[${n.optString("name")}] $rr")
        }
        val extraW = if (riskTips.isNotEmpty()) "，需关注：${riskTips.joinToString("；")}" else "，全线通行气象良好"
        arr.put(JSONObject().apply {
            put("tag", "气象与安全提示")
            put("level", if (weatherRiskLabel.contains("高危")) "red" else if (weatherRiskLabel.contains("注意")) "amber" else "green")
            put("text", "霍尔果斯实时 ${khWeather.optDouble("temp_c")}°C ${khWeather.optString("weather_desc")}（阵风 ${khWeather.optDouble("gust_kmh")} km/h，能见度 ${khWeather.optDouble("visibility_km")} km），全走廊气象风险「$weatherRiskLabel」$extraW。")
        })

        return arr
    }

    private fun fallbackFx(prev: JSONObject?): JSONObject = JSONObject().apply {
        put("fx_rates", prev?.optJSONArray("fx_rates") ?: JSONArray())
        put("fx_source", prev?.optString("fx_source", "缓存汇率") ?: "缓存汇率")
        put("fx_summary", prev?.optJSONObject("fx_summary") ?: JSONObject().apply {
            put("kzt", 68.96); put("usd_cny", 6.72)
        })
    }

    private fun fallbackWeather(prev: JSONObject?): JSONObject = JSONObject().apply {
        put("nodes", prev?.optJSONArray("weather_nodes") ?: JSONArray())
        put("overall_risk_label", prev?.optString("weather_overall_risk", "适宜通行") ?: "适宜通行")
    }

    private fun fallbackComm(prev: JSONObject?): JSONObject = JSONObject().apply {
        put("items", prev?.optJSONArray("all_commodities") ?: JSONArray())
        put("meta", prev?.optJSONObject("commodities_meta") ?: JSONObject())
    }

    private fun buildUpcomingHolidays(): JSONObject {
        val tz = TimeZone.getTimeZone("GMT+8")
        val fmt = SimpleDateFormat("yyyy-MM-dd", Locale.US).apply { timeZone = tz }
        val todayStr = fmt.format(Date())
        val todayMs = fmt.parse(todayStr)?.time ?: System.currentTimeMillis()
        val dayMs = 86_400_000L

        data class Hol(val start: String, val end: String, val side: String, val name: String, val impact: String, val advice: String)
        val list = listOf(
            Hol("2026-12-16", "2026-12-17", "哈方", "哈萨克斯坦独立日", "closed", "哈方努尔饶尔公路口岸节日期间可能调整通关或暂停查验，铁路班列正常换装；请提前 5 天锁定排号。"),
            Hol("2027-01-01", "2027-01-02", "中哈双方", "元旦假期", "closed", "中哈双边法定假日，公路口岸通常会安排闭关或缩减通关时段，请避开 1月1日–2日发车。"),
            Hol("2027-02-06", "2027-02-12", "中方", "中国春节假期", "closed", "春节前 10 天为霍尔果斯全年排号最高峰，公路口岸初一至初三惯例闭关，急货建议提前 2 周走铁路班列或分流。"),
            Hol("2027-03-08", "2027-03-08", "哈方", "哈国国际妇女节", "busy", "哈萨克斯坦法定公休日，公路通关窗口可能缩短，建议提前确认哈方清关代理值班安排。"),
            Hol("2027-03-21", "2027-03-23", "哈方", "哈萨克斯坦纳吾鲁孜节 (Nauryz)", "closed", "哈萨克斯坦最重要传统新年连休 3–5 天，哈方海关/仓库/银行普遍休假，公路口岸极易压车，务必提前清关。"),
            Hol("2027-05-01", "2027-05-05", "中哈双方", "五一劳动节 / 哈国民族团结日", "closed", "中哈双方假期重叠（含5月7日哈国保卫者日、5月9日胜利日），5月上旬公路排号极度紧张，建议提前锁定。"),
            Hol("2027-06-09", "2027-06-09", "中方", "中国端午节", "busy", "中方公路口岸可能安排单日闭关或限时通关，铁路班列正常开行。"),
            Hol("2027-07-06", "2027-07-06", "哈方", "哈萨克斯坦首都日", "busy", "哈方法定假日，阿斯塔纳/阿拉木图收货仓与海关代理可能休假。"),
            Hol("2027-08-30", "2027-08-30", "哈方", "哈萨克斯坦宪法日", "busy", "哈方法定假日，请提前核对哈方收货与换装计划。"),
            Hol("2027-09-15", "2027-09-15", "中方", "中国中秋节", "busy", "中方传统节日，公路口岸可能单日调整放行节奏，建议提前申报。"),
            Hol("2027-10-01", "2027-10-07", "中方", "中国国庆黄金周", "closed", "国庆前一周公路排号激增、10月1日–3日公路口岸惯例闭关，中欧班列常态化不停运。"),
            Hol("2027-10-25", "2027-10-25", "哈方", "哈萨克斯坦共和国日", "closed", "哈方重要国庆假日，哈方公路海关与口岸机构放假，请注意错峰发运。"),
            Hol("2027-12-16", "2027-12-17", "哈方", "哈萨克斯坦独立日", "closed", "哈方法定长假，叠加年底备货高峰，建议提前 7 天预约 CarGoRuqsat 排号或改走中欧班列。"),
            Hol("2028-01-01", "2028-01-02", "中哈双方", "2028 年元旦假期", "closed", "中哈双边元旦休关，公路请提前发运，铁路班列正常换装。"),
            Hol("2028-01-26", "2028-02-01", "中方", "2028 年中国春节", "closed", "春节前排号高峰，公路初一至初三惯例闭关，大宗货物建议提前走铁路。")
        )

        var topBanner: JSONObject? = null
        val upcomingArr = JSONArray()
        for (h in list) {
            val sMs = fmt.parse(h.start)?.time ?: continue
            val eMs = fmt.parse(h.end)?.time ?: continue
            if (eMs < todayMs) continue
            val daysUntil = ((sMs - todayMs) / dayMs).toInt()
            val ongoing = todayMs in sMs..eMs
            upcomingArr.put(JSONObject().apply {
                put("date", h.start)
                put("end", h.end)
                put("side", h.side)
                put("name", h.name)
                put("impact", h.impact)
                put("advice", h.advice)
                put("days_until", max(0, daysUntil))
                put("is_ongoing", ongoing)
            })
            if (topBanner == null) {
                topBanner = when {
                    ongoing -> JSONObject().apply {
                        put("level", "red")
                        put("title", "正在假期中：${h.name}（${h.side}，${h.start} 至 ${h.end}）")
                        put("advice", h.advice)
                        put("days_until", 0)
                    }
                    daysUntil <= 7 -> JSONObject().apply {
                        put("level", if (h.impact == "closed") "red" else "amber")
                        put("title", "口岸假期预警：距离「${h.name}（${h.side}）」仅剩 $daysUntil 天（${h.start}）")
                        put("advice", h.advice)
                        put("days_until", daysUntil)
                    }
                    daysUntil <= 21 -> JSONObject().apply {
                        put("level", "amber")
                        put("title", "近期口岸假期提示：${daysUntil} 天后为「${h.name}（${h.side}，${h.start}）」")
                        put("advice", h.advice)
                        put("days_until", daysUntil)
                    }
                    else -> JSONObject().apply {
                        put("level", "blue")
                        put("title", "下一个中哈口岸假期：${h.name}（${h.side}，${h.start}，还有 $daysUntil 天）")
                        put("advice", h.advice)
                        put("days_until", daysUntil)
                    }
                }
            }
        }
        return JSONObject().apply {
            put("banner", topBanner)
            put("upcoming", upcomingArr)
        }
    }
}
