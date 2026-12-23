package com.khorgos.monitor

import android.annotation.SuppressLint
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.appcompat.app.AppCompatActivity
import org.json.JSONObject
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private lateinit var dataEngine: KhorgosDataEngine
    private val ioExecutor = Executors.newSingleThreadExecutor()

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        dataEngine = KhorgosDataEngine(applicationContext)

        webView = WebView(this)
        setContentView(webView)

        val settings: WebSettings = webView.settings
        settings.javaScriptEnabled = true
        settings.domStorageEnabled = true
        settings.databaseEnabled = true
        settings.allowFileAccess = true
        settings.mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
        settings.cacheMode = WebSettings.LOAD_DEFAULT
        settings.useWideViewPort = true
        settings.loadWithOverviewMode = true

        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val url = request.url.toString()
                if (url.startsWith("http://") || url.startsWith("https://")) {
                    try {
                        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                    } catch (_: Exception) {
                    }
                    return true
                }
                return false
            }
        }

        webView.addJavascriptInterface(KhorgosBridge(), "KhorgosNative")
        webView.loadUrl("file:///android_asset/www/index.html")
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (webView.canGoBack()) {
            webView.goBack()
        } else {
            super.onBackPressed()
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        ioExecutor.shutdownNow()
    }

    inner class KhorgosBridge {

        @JavascriptInterface
        fun getCachedData(): String {
            return dataEngine.getCachedSnapshot()
        }

        @JavascriptInterface
        fun refreshAll() {
            ioExecutor.execute {
                try {
                    postProgress("手机直连抓取中（排号/班列/行情/气象/资讯）...")
                    val json = dataEngine.fetchAllLive()
                    val quoted = JSONObject.quote(json)
                    val msgQuoted = JSONObject.quote("已直连更新全部实时口岸数据")
                    runOnUiThread {
                        webView.evaluateJavascript("window.onNativeData($quoted, $msgQuoted);", null)
                    }
                } catch (e: Exception) {
                    val fallback = dataEngine.getCachedSnapshot()
                    val quoted = JSONObject.quote(fallback.ifEmpty { "{}" })
                    val msgQuoted = JSONObject.quote("部分源刷新超时，已展示最新可用数据")
                    runOnUiThread {
                        webView.evaluateJavascript("window.onNativeData($quoted, $msgQuoted);", null)
                    }
                }
            }
        }

        private fun postProgress(msg: String) {
            val q = JSONObject.quote(msg)
            runOnUiThread {
                webView.evaluateJavascript("window.onNativeProgress && window.onNativeProgress($q);", null)
            }
        }
    }
}
