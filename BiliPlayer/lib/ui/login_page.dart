import 'dart:async';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../bili/login_actions.dart';
import '../state/app_state.dart';

class LoginPage extends ConsumerStatefulWidget {
  const LoginPage({super.key});

  @override
  ConsumerState<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends ConsumerState<LoginPage> with WidgetsBindingObserver {
  static const int _qrLifetimeSeconds = 170;

  late final AuthController _auth;
  final GlobalKey _qrBoundaryKey = GlobalKey();
  Timer? _ticker;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _auth = ref.read(authControllerProvider.notifier);
    WidgetsBinding.instance.addObserver(this);
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) setState(() {});
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final status = ref.read(authControllerProvider).status;
      if (status == AuthStatus.loggedOut || status == AuthStatus.error) {
        _auth.startQr();
      }
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _ticker?.cancel();
    _auth.cancelQr();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // 从 B 站确认页返回时立即补一次轮询。
    if (state == AppLifecycleState.resumed) {
      _auth.pollNow();
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final auth = ref.watch(authControllerProvider);

    ref.listen<AuthState>(authControllerProvider, (previous, next) {
      if (next.isLoggedIn && previous?.isLoggedIn != true && mounted) {
        final messenger = ScaffoldMessenger.of(context);
        Navigator.of(context).maybePop();
        messenger.showSnackBar(
          SnackBar(content: Text('登录成功：${next.profile?.uname ?? ''}')),
        );
      }
    });

    final remaining = _remainingSeconds(auth);
    final expired = auth.hasQr && remaining <= 0;
    return Scaffold(
      appBar: AppBar(title: const Text('登录哔哩哔哩')),
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: auth.isLoggedIn
              ? _LoggedInView(auth: auth, onLogout: _logout)
              : _buildQrView(theme, auth, remaining, expired),
        ),
      ),
      bottomNavigationBar: auth.isLoggedIn
          ? null
          : Padding(
              padding: const EdgeInsets.all(16),
              child: Text(
                '登录仅用于读取内容，Cookie 保存在系统加密存储中，不会写入配置文件。',
                textAlign: TextAlign.center,
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ),
    );
  }

  Widget _buildQrView(ThemeData theme, AuthState auth, int remaining, bool expired) {
    final qr = auth.qr;
    final canAct = qr != null && !expired;
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Text('扫码登录', style: theme.textTheme.titleLarge),
        const SizedBox(height: 8),
        Text(
          '同一台手机：点下方「在哔哩哔哩中确认」，确认后返回即可自动登录。',
          textAlign: TextAlign.center,
          style: theme.textTheme.bodyMedium?.copyWith(
            color: theme.colorScheme.onSurfaceVariant,
          ),
        ),
        const SizedBox(height: 10),
        if (qr != null)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
            decoration: BoxDecoration(
              color: expired
                  ? theme.colorScheme.errorContainer
                  : theme.colorScheme.surfaceContainerHighest,
              borderRadius: BorderRadius.circular(20),
            ),
            child: Text(
              expired ? '二维码已失效' : '有效期 ${_mmss(remaining)}',
              style: theme.textTheme.labelMedium?.copyWith(
                color: expired ? theme.colorScheme.onErrorContainer : null,
              ),
            ),
          ),
        const SizedBox(height: 16),
        RepaintBoundary(
          key: _qrBoundaryKey,
          child: Container(
            width: 264,
            height: 264,
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(16),
            ),
            child: qr == null
                ? Icon(Icons.qr_code_2, size: 96, color: Colors.grey.shade400)
                : QrImageView(
                    data: qr.url,
                    version: QrVersions.auto,
                    size: 232,
                    padding: EdgeInsets.zero,
                    backgroundColor: Colors.white,
                  ),
          ),
        ),
        const SizedBox(height: 16),
        Text(
          _statusText(auth, expired),
          textAlign: TextAlign.center,
          style: theme.textTheme.bodyMedium?.copyWith(
            color: auth.status == AuthStatus.error
                ? theme.colorScheme.error
                : theme.colorScheme.onSurfaceVariant,
          ),
        ),
        const SizedBox(height: 16),
        FilledButton.icon(
          onPressed: canAct ? _openInBili : null,
          icon: const Icon(Icons.open_in_new),
          label: const Text('在哔哩哔哩中确认'),
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          alignment: WrapAlignment.center,
          children: [
            OutlinedButton.icon(
              onPressed: canAct && !_saving ? _saveQrToGallery : null,
              icon: _saving
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.download_outlined),
              label: const Text('保存二维码'),
            ),
            OutlinedButton.icon(
              onPressed: () => _auth.startQr(),
              icon: const Icon(Icons.refresh),
              label: const Text('刷新'),
            ),
            TextButton(
              onPressed: () => Navigator.of(context).maybePop(),
              child: const Text('稍后再说'),
            ),
          ],
        ),
      ],
    );
  }

  Future<void> _openInBili() async {
    final qr = ref.read(authControllerProvider).qr;
    if (qr == null) return;
    final messenger = ScaffoldMessenger.of(context);
    final opened = await LoginActions.openConfirmPage(qr.url);
    if (!mounted) return;
    messenger.showSnackBar(
      SnackBar(
        content: Text(
          opened ? '已跳转 B 站，点“确认”后返回本应用即可' : '未找到哔哩哔哩 App，请改用相册扫码',
        ),
      ),
    );
  }

  Future<void> _saveQrToGallery() async {
    if (_saving) return;
    setState(() => _saving = true);
    final messenger = ScaffoldMessenger.of(context);
    try {
      final boundary = _qrBoundaryKey.currentContext?.findRenderObject();
      if (boundary is! RenderRepaintBoundary) {
        throw Exception('二维码尚未渲染');
      }
      final image = await boundary.toImage(pixelRatio: 3);
      final data = await image.toByteData(format: ui.ImageByteFormat.png);
      if (data == null) throw Exception('PNG 导出失败');
      final name = 'biliplayer-login-${DateTime.now().millisecondsSinceEpoch}.png';
      final uri = await LoginActions.saveQrImage(data.buffer.asUint8List(), name: name);
      if (!mounted) return;
      messenger.showSnackBar(
        SnackBar(
          content: Text(uri == null ? '保存失败：请检查系统相册权限' : '已保存到相册 Pictures/BiliPlayer'),
        ),
      );
    } catch (e) {
      if (mounted) {
        messenger.showSnackBar(SnackBar(content: Text('保存失败：$e')));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _logout() async {
    await _auth.logout();
    await _auth.startQr();
  }

  int _remainingSeconds(AuthState auth) {
    final issued = auth.qrIssuedAt;
    if (issued == null) return 0;
    final left = _qrLifetimeSeconds - DateTime.now().difference(issued).inSeconds;
    return left < 0 ? 0 : left;
  }

  String _mmss(int seconds) =>
      '${(seconds ~/ 60).toString().padLeft(1, '0')}:${(seconds % 60).toString().padLeft(2, '0')}';

  String _statusText(AuthState auth, bool expired) {
    if (expired) return '二维码已失效，请点“刷新”重新获取';
    switch (auth.status) {
      case AuthStatus.requestingQr:
        return '正在申请二维码…';
      case AuthStatus.waitingScan:
        return '等待扫码或前往 B 站确认';
      case AuthStatus.scanned:
        return auth.message ?? '已扫码，请在手机上确认';
      case AuthStatus.error:
        return auth.message ?? '登录失败，请重试';
      case AuthStatus.loggedOut:
        return '已退出登录';
      case AuthStatus.loggedIn:
        return '已登录';
      case AuthStatus.unknown:
        return '正在恢复登录态…';
    }
  }
}

class _LoggedInView extends StatelessWidget {
  const _LoggedInView({required this.auth, required this.onLogout});

  final AuthState auth;
  final Future<void> Function() onLogout;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final profile = auth.profile;
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        CircleAvatar(
          radius: 40,
          backgroundImage: profile?.face != null && profile!.face!.isNotEmpty
              ? NetworkImage(profile.face!)
              : null,
          child: profile?.face == null
              ? Text(
                  (profile?.uname.isNotEmpty ?? false) ? profile!.uname.substring(0, 1) : '?',
                  style: theme.textTheme.headlineMedium,
                )
              : null,
        ),
        const SizedBox(height: 12),
        Text(profile?.uname ?? '', style: theme.textTheme.titleLarge),
        const SizedBox(height: 4),
        Text(
          'UID ${profile?.mid ?? '-'} · Lv${profile?.level ?? 0}',
          style: theme.textTheme.bodySmall?.copyWith(
            color: theme.colorScheme.onSurfaceVariant,
          ),
        ),
        if ((profile?.vipStatus ?? 0) > 0) ...[
          const SizedBox(height: 8),
          const Chip(label: Text('大会员'), avatar: Icon(Icons.workspace_premium, size: 16)),
        ],
        const SizedBox(height: 24),
        FilledButton.tonalIcon(
          onPressed: () => onLogout(),
          icon: const Icon(Icons.logout),
          label: const Text('退出登录'),
        ),
      ],
    );
  }
}
