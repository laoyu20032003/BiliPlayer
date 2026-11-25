/// 原生播放器（Android / media3 ExoPlayer）的 Flutter 控制层。
library;

import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

class NativePlayerController extends ChangeNotifier {
  static const MethodChannel _method = MethodChannel('biliplayer/player');
  static const EventChannel _events = EventChannel('biliplayer/player_events');

  StreamSubscription<dynamic>? _subscription;
  int positionMs = 0;
  int durationMs = 0;
  int videoWidth = 0;
  int videoHeight = 0;
  bool playing = false;
  String state = 'idle';
  String? error;

  /// 视频是否为竖屏（宽高都已知且高 > 宽）。
  bool get isPortrait => videoWidth > 0 && videoHeight > 0 && videoHeight > videoWidth;

  Future<void> init() async {
    _subscription ??= _events.receiveBroadcastStream().listen(_onEvent);
  }

  void _onEvent(dynamic raw) {
    if (raw is! Map) return;
    final type = raw['type']?.toString() ?? '';
    positionMs = (raw['positionMs'] as num?)?.toInt() ?? positionMs;
    durationMs = (raw['durationMs'] as num?)?.toInt() ?? durationMs;
    videoWidth = (raw['videoWidth'] as num?)?.toInt() ?? videoWidth;
    videoHeight = (raw['videoHeight'] as num?)?.toInt() ?? videoHeight;
    playing = raw['playing'] == true;
    state = type;
    if (type == 'error') {
      error = raw['message']?.toString() ?? '播放失败';
    } else if (type == 'ready') {
      error = null;
    }
    notifyListeners();
  }

  Future<void> load({
    required String videoUrl,
    String? audioUrl,
    int startPositionMs = 0,
    bool keepScreenOn = true,
  }) {
    return _method.invokeMethod<void>('load', <String, dynamic>{
      'videoUrl': videoUrl,
      'audioUrl': audioUrl,
      'startPositionMs': startPositionMs,
      'keepScreenOn': keepScreenOn,
    });
  }

  Future<void> play() => _method.invokeMethod<void>('play');

  Future<void> pause() => _method.invokeMethod<void>('pause');

  Future<void> seek(int positionMs) => _method.invokeMethod<void>('seek', positionMs);

  Future<void> setSpeed(double speed) => _method.invokeMethod<void>('setSpeed', speed);

  @override
  void dispose() {
    _subscription?.cancel();
    super.dispose();
  }
}
