import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

/// ExoPlayer 的 AndroidView 宿主。非 Android 平台显示占位。
class PlayerSurface extends StatelessWidget {
  const PlayerSurface({super.key});

  @override
  Widget build(BuildContext context) {
    final isAndroid = !kIsWeb && defaultTargetPlatform == TargetPlatform.android;
    if (!isAndroid) {
      return Container(
        color: Colors.black,
        alignment: Alignment.center,
        child: const Text('当前平台不支持内置播放', style: TextStyle(color: Colors.white70)),
      );
    }
    return const AndroidView(
      viewType: 'biliplayer/player',
      creationParams: <String, dynamic>{},
      creationParamsCodec: StandardMessageCodec(),
    );
  }
}
