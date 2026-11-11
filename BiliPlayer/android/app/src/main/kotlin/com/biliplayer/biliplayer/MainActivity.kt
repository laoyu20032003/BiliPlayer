package com.biliplayer.biliplayer

import com.biliplayer.biliplayer.login.BiliLoginPlugin
import com.biliplayer.biliplayer.player.BiliPlayerPlugin
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine

class MainActivity : FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        flutterEngine.plugins.add(BiliPlayerPlugin())
        flutterEngine.plugins.add(BiliLoginPlugin())
    }
}
