/// 应用级 provider：配置加载、登录会话。
library;

import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../bili/bili_api.dart';
import '../config/repository.dart';

// ---------------------------------------------------------------------------
// 会话存储
// ---------------------------------------------------------------------------

abstract class SessionStore {
  Future<Map<String, String>> read();
  Future<void> write(Map<String, String> cookies);
  Future<void> clear();
}

class SecureSessionStore implements SessionStore {
  SecureSessionStore([FlutterSecureStorage? storage])
      : _storage = storage ?? const FlutterSecureStorage();

  static const String _key = 'biliplayer.cookies.v1';
  final FlutterSecureStorage _storage;

  @override
  Future<Map<String, String>> read() async {
    final raw = await _storage.read(key: _key);
    if (raw == null || raw.isEmpty) return const {};
    final decoded = jsonDecode(raw);
    if (decoded is! Map) return const {};
    return decoded.map((key, value) => MapEntry(key.toString(), value.toString()));
  }

  @override
  Future<void> write(Map<String, String> cookies) =>
      _storage.write(key: _key, value: jsonEncode(cookies));

  @override
  Future<void> clear() => _storage.delete(key: _key);
}

class MemorySessionStore implements SessionStore {
  Map<String, String> _cookies = const {};

  @override
  Future<Map<String, String>> read() async => Map.of(_cookies);

  @override
  Future<void> write(Map<String, String> cookies) async => _cookies = Map.of(cookies);

  @override
  Future<void> clear() async => _cookies = const {};
}

// ---------------------------------------------------------------------------
// 登录状态
// ---------------------------------------------------------------------------

enum AuthStatus { unknown, loggedOut, requestingQr, waitingScan, scanned, loggedIn, error }

class AuthState {
  const AuthState({
    this.status = AuthStatus.unknown,
    this.qr,
    this.profile,
    this.cookies = const {},
    this.message,
    this.qrIssuedAt,
  });

  final AuthStatus status;
  final QrSession? qr;
  final BiliProfile? profile;
  final Map<String, String> cookies;
  final String? message;
  final DateTime? qrIssuedAt;

  bool get isLoggedIn => status == AuthStatus.loggedIn && profile != null;
  bool get hasQr => qr != null;

  bool get qrExpired {
    final issued = qrIssuedAt;
    if (issued == null) return false;
    return DateTime.now().difference(issued) > const Duration(seconds: 175);
  }

  AuthState copyWith({
    AuthStatus? status,
    QrSession? qr,
    BiliProfile? profile,
    Map<String, String>? cookies,
    String? message,
    DateTime? qrIssuedAt,
    bool clearQr = false,
    bool clearMessage = false,
  }) {
    return AuthState(
      status: status ?? this.status,
      qr: clearQr ? null : (qr ?? this.qr),
      profile: profile ?? this.profile,
      cookies: cookies ?? this.cookies,
      message: clearMessage ? null : (message ?? this.message),
      qrIssuedAt: qrIssuedAt ?? this.qrIssuedAt,
    );
  }
}

class AuthController extends StateNotifier<AuthState> {
  AuthController(this._api, this._store) : super(const AuthState()) {
    unawaited(restore());
  }

  final BiliApi _api;
  final SessionStore _store;
  Timer? _timer;
  bool _polling = false;

  Future<void> restore() async {
    final cookies = await _store.read();
    if (cookies.isEmpty) {
      state = const AuthState(status: AuthStatus.loggedOut);
      return;
    }
    try {
      final profile = await _api.fetchProfile(cookies);
      state = AuthState(status: AuthStatus.loggedIn, profile: profile, cookies: cookies);
    } on BiliException catch (e) {
      if (e.code == -101) {
        await _store.clear();
        state = const AuthState(status: AuthStatus.loggedOut, message: '登录已过期，请重新扫码');
      } else {
        state = AuthState(status: AuthStatus.loggedOut, cookies: cookies, message: e.message);
      }
    }
  }

  Future<void> startQr() async {
    _timer?.cancel();
    state = const AuthState(status: AuthStatus.requestingQr);
    try {
      final session = await _api.requestQr();
      state = AuthState(
        status: AuthStatus.waitingScan,
        qr: session,
        qrIssuedAt: DateTime.now(),
      );
      _timer = Timer.periodic(const Duration(seconds: 2), (_) => unawaited(_poll(session.key)));
    } catch (e) {
      state = AuthState(status: AuthStatus.error, message: '二维码申请失败：$e');
    }
  }

  /// 回到前台时立即补一次轮询，避免后台期间错过确认结果。
  Future<void> pollNow() async {
    final key = state.qr?.key;
    if (key != null && !state.isLoggedIn) {
      await _poll(key);
    }
  }

  Future<void> _poll(String key) async {
    if (_polling) return;
    _polling = true;
    try {
      final result = await _api.pollQr(key);
      switch (result.status) {
        case QrPollStatus.waiting:
          break;
        case QrPollStatus.scanned:
          state = state.copyWith(status: AuthStatus.scanned, message: result.message);
        case QrPollStatus.expired:
          _timer?.cancel();
          state = const AuthState(
            status: AuthStatus.error,
            message: '二维码已失效，请刷新后重试',
          );
        case QrPollStatus.confirmed:
          _timer?.cancel();
          final cookies = result.cookies ?? const <String, String>{};
          if (cookies.isEmpty) {
            state = state.copyWith(
              status: AuthStatus.error,
              message: '登录成功但未解析到 Cookie，请刷新二维码重试',
            );
            return;
          }
          try {
            await _store.write(cookies);
          } catch (e) {
            // 保存失败不阻断本次登录，但会失去重启后的登录态。
            debugPrint('[auth] 凭据保存失败：$e');
          }
          try {
            final profile = await _api.fetchProfile(cookies);
            state = AuthState(
              status: AuthStatus.loggedIn,
              profile: profile,
              cookies: cookies,
              qrIssuedAt: state.qrIssuedAt,
            );
          } on BiliException catch (e) {
            state = AuthState(
              status: AuthStatus.error,
              cookies: cookies,
              message: '已拿到凭据，但读取用户信息失败：${e.message}',
            );
          }
      }
    } catch (e) {
      _timer?.cancel();
      state = state.copyWith(status: AuthStatus.error, message: '登录失败：$e');
    } finally {
      _polling = false;
    }
  }

  void cancelQr() {
    _timer?.cancel();
    if (!state.isLoggedIn) {
      state = const AuthState(status: AuthStatus.loggedOut);
    }
  }

  Future<void> logout() async {
    _timer?.cancel();
    await _store.clear();
    state = const AuthState(status: AuthStatus.loggedOut);
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }
}

// ---------------------------------------------------------------------------
// providers
// ---------------------------------------------------------------------------

final biliApiProvider = Provider<BiliApi>((ref) => BiliApi());

final sessionStoreProvider = Provider<SessionStore>((ref) => SecureSessionStore());

final authControllerProvider = StateNotifierProvider<AuthController, AuthState>((ref) {
  return AuthController(ref.watch(biliApiProvider), ref.watch(sessionStoreProvider));
});

final configRepositoryProvider = Provider<ConfigRepository>((ref) => ConfigRepository());

final configProvider = FutureProvider<LoadedConfig>((ref) async {
  final loaded = await ref.watch(configRepositoryProvider).load();
  if (loaded.warning != null) {
    // 诊断用：配置包不可用时回退到 JSON，不阻塞启动。
    // ignore: avoid_print
    print('[config] ${loaded.warning}');
  }
  return loaded;
});
