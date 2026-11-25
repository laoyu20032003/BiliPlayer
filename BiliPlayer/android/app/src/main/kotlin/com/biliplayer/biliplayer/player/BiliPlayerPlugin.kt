package com.biliplayer.biliplayer.player

import android.content.Context
import android.graphics.Color
import android.os.Handler
import android.os.Looper
import android.view.View
import android.widget.FrameLayout
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.VideoSize
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.MergingMediaSource
import androidx.media3.exoplayer.source.ProgressiveMediaSource
import androidx.media3.ui.PlayerView
import io.flutter.embedding.engine.plugins.FlutterPlugin
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel
import io.flutter.plugin.common.StandardMessageCodec
import io.flutter.plugin.platform.PlatformView
import io.flutter.plugin.platform.PlatformViewFactory

private const val USER_AGENT =
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

/**
 * ExoPlayer 平台视图：接收一条视频轨 + 一条音频轨（B 站 DASH），
 * 用 MergingMediaSource 合成播放；控制与事件走 Method/EventChannel。
 */
class BiliPlayerPlugin : FlutterPlugin {
    companion object {
        internal var currentView: BiliPlayerPlatformView? = null
        private var eventSink: EventChannel.EventSink? = null

        internal fun sendEvent(type: String, positionMs: Long, durationMs: Long, playing: Boolean, message: String? = null, videoWidth: Int = 0, videoHeight: Int = 0) {
            val payload = hashMapOf<String, Any?>(
                "type" to type,
                "positionMs" to positionMs,
                "durationMs" to durationMs,
                "playing" to playing,
                "message" to message,
                "videoWidth" to videoWidth,
                "videoHeight" to videoHeight,
            )
            eventSink?.success(payload)
        }
    }

    private lateinit var methodChannel: MethodChannel
    private lateinit var eventChannel: EventChannel

    override fun onAttachedToEngine(binding: FlutterPlugin.FlutterPluginBinding) {
        binding.platformViewRegistry.registerViewFactory("biliplayer/player", BiliPlayerViewFactory())
        methodChannel = MethodChannel(binding.binaryMessenger, "biliplayer/player")
        methodChannel.setMethodCallHandler { call, result ->
            val view = currentView
            if (view == null) {
                result.error("NO_VIEW", "播放器视图尚未创建", null)
                return@setMethodCallHandler
            }
            when (call.method) {
                "load" -> {
                    @Suppress("UNCHECKED_CAST")
                    view.load(call.arguments as Map<String, Any?>)
                    result.success(null)
                }
                "play" -> {
                    view.play()
                    result.success(null)
                }
                "pause" -> {
                    view.pause()
                    result.success(null)
                }
                "seek" -> {
                    view.seek((call.arguments as? Number)?.toLong() ?: 0L)
                    result.success(null)
                }
                "setSpeed" -> {
                    view.setSpeed((call.arguments as? Number)?.toFloat() ?: 1f)
                    result.success(null)
                }
                else -> result.notImplemented()
            }
        }

        eventChannel = EventChannel(binding.binaryMessenger, "biliplayer/player_events")
        eventChannel.setStreamHandler(object : EventChannel.StreamHandler {
            override fun onListen(arguments: Any?, sink: EventChannel.EventSink?) {
                eventSink = sink
            }

            override fun onCancel(arguments: Any?) {
                eventSink = null
            }
        })
    }

    override fun onDetachedFromEngine(binding: FlutterPlugin.FlutterPluginBinding) {
        methodChannel.setMethodCallHandler(null)
        eventChannel.setStreamHandler(null)
        eventSink = null
    }
}

class BiliPlayerViewFactory : PlatformViewFactory(StandardMessageCodec.INSTANCE) {
    override fun create(context: Context, viewId: Int, args: Any?): PlatformView {
        val view = BiliPlayerPlatformView(context)
        BiliPlayerPlugin.currentView = view
        return view
    }
}

class BiliPlayerPlatformView(context: Context) : PlatformView {
    private val container = FrameLayout(context)
    private val player: ExoPlayer = ExoPlayer.Builder(context).build()
    private val playerView = PlayerView(context).apply {
        useController = false
        setShutterBackgroundColor(Color.BLACK)
        this.player = this@BiliPlayerPlatformView.player
    }
    private var keepScreenOnWhenPlaying = true
    private var videoWidth = 0
    private var videoHeight = 0
    private val handler = Handler(Looper.getMainLooper())
    private val ticker = object : Runnable {
        override fun run() {
            emit("position")
            handler.postDelayed(this, 500L)
        }
    }

    init {
        container.addView(
            playerView,
            FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT),
        )
        player.setAudioAttributes(
            AudioAttributes.Builder()
                .setUsage(C.USAGE_MEDIA)
                .setContentType(C.AUDIO_CONTENT_TYPE_MOVIE)
                .build(),
            true,
        )
        player.setHandleAudioBecomingNoisy(true)
        player.addListener(object : Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                when (playbackState) {
                    Player.STATE_READY -> emit("ready")
                    Player.STATE_BUFFERING -> emit("buffering")
                    Player.STATE_ENDED -> emit("ended")
                }
            }

            override fun onIsPlayingChanged(isPlaying: Boolean) {
                container.keepScreenOn = isPlaying && keepScreenOnWhenPlaying
                emit("state")
            }

            override fun onPlayerError(error: PlaybackException) {
                emit("error", error.message ?: error.errorCodeName)
            }

            override fun onVideoSizeChanged(videoSize: VideoSize) {
                videoWidth = videoSize.width
                videoHeight = videoSize.height
                emit("videoSize")
            }
        })
        handler.post(ticker)
    }

    fun load(args: Map<String, Any?>) {
        val videoUrl = args["videoUrl"] as? String ?: throw IllegalArgumentException("videoUrl 为空")
        val audioUrl = args["audioUrl"] as? String
        val startPosition = (args["startPositionMs"] as? Number)?.toLong() ?: 0L
        keepScreenOnWhenPlaying = args["keepScreenOn"] as? Boolean ?: true
        player.setWakeMode(if (keepScreenOnWhenPlaying) C.WAKE_MODE_NONE else C.WAKE_MODE_NETWORK)
        val headers = mapOf(
            "Referer" to "https://www.bilibili.com/",
            "Origin" to "https://www.bilibili.com",
            "User-Agent" to USER_AGENT,
        )
        val httpFactory = DefaultHttpDataSource.Factory()
            .setDefaultRequestProperties(headers)
            .setAllowCrossProtocolRedirects(true)
            .setUserAgent(USER_AGENT)
        // DefaultDataSource 在 http 之外，还支持 asset:/// 与 file://（本地视频）
        val dataSourceFactory = DefaultDataSource.Factory(container.context, httpFactory)

        val videoSource = ProgressiveMediaSource.Factory(dataSourceFactory)
            .createMediaSource(MediaItem.fromUri(videoUrl))
        val source = if (audioUrl != null) {
            val audioSource = ProgressiveMediaSource.Factory(dataSourceFactory)
                .createMediaSource(MediaItem.fromUri(audioUrl))
            MergingMediaSource(videoSource, audioSource)
        } else {
            videoSource
        }
        player.setMediaSource(source, startPosition)
        player.prepare()
        player.playWhenReady = true
    }

    fun play() {
        // 播完后（STATE_ENDED）再点播放：回到起点重播，而不是停在结尾
        if (player.playbackState == Player.STATE_ENDED) {
            player.seekTo(0)
        }
        player.play()
    }

    fun pause() {
        player.pause()
    }

    fun seek(positionMs: Long) {
        player.seekTo(positionMs)
    }

    fun setSpeed(speed: Float) {
        player.setPlaybackSpeed(speed)
    }

    override fun getView(): View = container

    override fun dispose() {
        handler.removeCallbacks(ticker)
        container.keepScreenOn = false
        player.release()
        if (BiliPlayerPlugin.currentView === this) {
            BiliPlayerPlugin.currentView = null
        }
    }

    private fun emit(type: String, message: String? = null) {
        val duration = player.duration
        BiliPlayerPlugin.sendEvent(
            type = type,
            positionMs = player.currentPosition.coerceAtLeast(0L),
            durationMs = if (duration > 0) duration else 0L,
            playing = player.isPlaying,
            message = message,
            videoWidth = videoWidth,
            videoHeight = videoHeight,
        )
    }
}
