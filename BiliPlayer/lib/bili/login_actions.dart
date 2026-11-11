import 'package:flutter/services.dart';

/// 登录页的 Android 原生能力：跳转 B 站确认页、保存二维码到相册。
class LoginActions {
  static const MethodChannel _channel = MethodChannel('biliplayer/login');

  static Future<bool> openConfirmPage(String url) async {
    try {
      return await _channel.invokeMethod<bool>('openConfirmPage', {'url': url}) ?? false;
    } on PlatformException {
      return false;
    }
  }

  static Future<String?> saveQrImage(Uint8List bytes, {required String name}) async {
    try {
      return await _channel.invokeMethod<String>('saveQrImage', {
        'bytes': bytes,
        'name': name,
      });
    } on PlatformException {
      return null;
    }
  }
}

