package com.biliplayer.biliplayer.login

import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import io.flutter.embedding.engine.plugins.FlutterPlugin
import io.flutter.plugin.common.MethodChannel

/**
 * 登录辅助：
 * - openConfirmPage：把二维码 URL 直接交给哔哩哔哩 App 的确认页（单手机场景，无需扫码）。
 * - saveQrImage：把二维码 PNG 写入相册，供另一台设备扫码。
 */
class BiliLoginPlugin : FlutterPlugin {
    private lateinit var context: Context
    private lateinit var channel: MethodChannel

    override fun onAttachedToEngine(binding: FlutterPlugin.FlutterPluginBinding) {
        context = binding.applicationContext
        channel = MethodChannel(binding.binaryMessenger, "biliplayer/login")
        channel.setMethodCallHandler { call, result ->
            when (call.method) {
                "openConfirmPage" -> {
                    val url = call.argument<String>("url")
                    if (url.isNullOrEmpty()) {
                        result.error("BAD_ARGS", "url 为空", null)
                    } else {
                        result.success(openBiliApp(url))
                    }
                }
                "saveQrImage" -> {
                    val bytes = call.argument<ByteArray>("bytes")
                    val name = call.argument<String>("name") ?: "biliplayer-login.png"
                    if (bytes == null || bytes.isEmpty()) {
                        result.error("BAD_ARGS", "image 为空", null)
                    } else {
                        result.success(saveImage(bytes, name))
                    }
                }
                else -> result.notImplemented()
            }
        }
    }

    override fun onDetachedFromEngine(binding: FlutterPlugin.FlutterPluginBinding) {
        channel.setMethodCallHandler(null)
    }

    private fun openBiliApp(url: String): Boolean {
        val base = Intent(Intent.ACTION_VIEW, Uri.parse(url))
            .addCategory(Intent.CATEGORY_BROWSABLE)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val targeted = Intent(base).setPackage("tv.danmaku.bili")
        return try {
            context.startActivity(targeted)
            true
        } catch (e: Exception) {
            try {
                context.startActivity(base)
                true
            } catch (e2: Exception) {
                false
            }
        }
    }

    private fun saveImage(bytes: ByteArray, name: String): String? {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
            return null
        }
        val values = ContentValues().apply {
            put(MediaStore.Images.Media.DISPLAY_NAME, name)
            put(MediaStore.Images.Media.MIME_TYPE, "image/png")
            put(
                MediaStore.Images.Media.RELATIVE_PATH,
                "${Environment.DIRECTORY_PICTURES}/BiliPlayer",
            )
            put(MediaStore.Images.Media.IS_PENDING, 1)
        }
        val resolver = context.contentResolver
        val uri = resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values) ?: return null
        return try {
            resolver.openOutputStream(uri)?.use { it.write(bytes) }
            values.clear()
            values.put(MediaStore.Images.Media.IS_PENDING, 0)
            resolver.update(uri, values, null, null)
            uri.toString()
        } catch (e: Exception) {
            resolver.delete(uri, null, null)
            null
        }
    }
}
