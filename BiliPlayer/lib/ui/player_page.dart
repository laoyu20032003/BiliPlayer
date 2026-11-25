import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models/config.dart';
import '../play/native_player.dart';
import '../play/player_surface.dart';
import '../state/app_state.dart';
import '../state/watch_history.dart';
import 'widgets.dart';

class PlayerPage extends ConsumerStatefulWidget {
  const PlayerPage({
    super.key,
    required this.config,
    required this.queue,
    required this.initialIndex,
    this.historyAlbum,
    this.initialPositionMs = 0,
  });

  final LibraryConfig config;
  final List<PlayItem> queue;
  final int initialIndex;
  final Album? historyAlbum;
  final int initialPositionMs;

  @override
  ConsumerState<PlayerPage> createState() => _PlayerPageState();
}

class _PlayerPageState extends ConsumerState<PlayerPage>
    with WidgetsBindingObserver {
  late final NativePlayerController _native;
  // 全屏切换时保持同一个 AndroidView，避免销毁/重建 ExoPlayer 表面导致黑屏暂停。
  final GlobalKey _surfaceKey = GlobalKey();
  late int _index;
  bool _started = false;
  bool _loading = false;
  bool _handlingEnd = false;
  bool _fullscreen = false;
  String? _error;
  DateTime _lastHistorySave = DateTime.fromMillisecondsSinceEpoch(0);

  bool get _isAndroid =>
      !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  PlayItem? get _current => widget.queue.isEmpty ? null : widget.queue[_index];

  @override
  void initState() {
    super.initState();
    _index = widget.queue.isEmpty
        ? 0
        : widget.initialIndex.clamp(0, widget.queue.length - 1);
    WidgetsBinding.instance.addObserver(this);
    _native = NativePlayerController();
    if (_isAndroid) {
      _native.init();
      _native.addListener(_onNativeEvent);
    }
    if (_isAndroid && widget.config.player.autoplay) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _startPlayback();
      });
    }
  }

  @override
  void dispose() {
    _recordHistory();
    WidgetsBinding.instance.removeObserver(this);
    _native.removeListener(_onNativeEvent);
    _native.dispose();
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
    SystemChrome.setPreferredOrientations(const [DeviceOrientation.portraitUp]);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (widget.config.playback.backgroundAudio) return;
    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.hidden) {
      if (_started && _native.playing) {
        _native.pause();
      }
    }
  }

  Future<void> _setFullscreen(bool value) async {
    setState(() => _fullscreen = value);
    if (value) {
      await SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
      // 竖屏视频全屏时保持竖屏，横屏视频才转横屏
      final portrait = _native.isPortrait;
      await SystemChrome.setPreferredOrientations(portrait
          ? const [
              DeviceOrientation.portraitUp,
              DeviceOrientation.portraitDown,
            ]
          : const [
              DeviceOrientation.landscapeLeft,
              DeviceOrientation.landscapeRight,
            ]);
    } else {
      await SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
      await SystemChrome.setPreferredOrientations(
          const [DeviceOrientation.portraitUp]);
    }
  }

  void _onNativeEvent() {
    if (!mounted) return;
    final error = _native.error;
    setState(() {
      if (error != null) _error = error;
    });
    if (_started && _native.playing) {
      final now = DateTime.now();
      if (now.difference(_lastHistorySave).inSeconds >= 5) {
        _lastHistorySave = now;
        _recordHistory();
      }
    }
    if (_native.state == 'ended' && !_handlingEnd) {
      _handlingEnd = true;
      _autoNext().whenComplete(() => _handlingEnd = false);
    }
  }

  Future<void> _autoNext() async {
    if (!widget.config.playback.autoPlayNext) return;
    if (_index + 1 >= widget.queue.length) return;
    setState(() {
      _index += 1;
      _started = false;
      _error = null;
    });
    await _startPlayback();
  }

  void _select(int index) {
    if (index == _index || index < 0 || index >= widget.queue.length) return;
    _native.pause();
    _recordHistory();
    setState(() {
      _index = index;
      _started = false;
      _error = null;
    });
  }

  bool get _historyEnabled =>
      widget.config.features.history &&
      widget.historyAlbum != null &&
      widget.historyAlbum!.source != null;

  void _recordHistory({int? positionMs}) {
    if (!_historyEnabled) return;
    final album = widget.historyAlbum!;
    final item = _current;
    if (item == null || item.bvid == null) return;
    final position = positionMs ?? _native.positionMs;
    ref.read(watchHistoryProvider.notifier).upsert(
          WatchHistoryEntry(
            albumId: album.id,
            title: album.displayTitle,
            cover: album.cover,
            currentBvid: item.bvid!,
            currentCid: item.cid,
            episodeIndex: _index + 1,
            positionMs: position < 0 ? 0 : position,
            updatedAt: DateTime.now().toUtc().toIso8601String(),
          ),
        );
  }

  Future<void> _startPlayback() async {
    final item = _current;
    if (item == null) return;
    if (item.kind != 'video') {
      setState(() => _error = '当前只支持视频条目（${item.kind} 将在后续版本支持）');
      return;
    }
    if (!_isAndroid) {
      setState(() => _error = '内置播放内核仅在 Android 上可用');
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      if (item.localVideo != null) {
        // 本地视频：直接播放打包的 asset，不请求 B 站
        setState(() => _started = true);
        await _native.load(
          videoUrl: 'asset:///videos/${item.localVideo}',
          audioUrl: null,
          keepScreenOn: !widget.config.playback.backgroundAudio,
        );
        if (widget.initialPositionMs > 0) {
          await _native.seek(widget.initialPositionMs);
        }
        return;
      }
      final api = ref.read(biliApiProvider);
      final cookies = ref.read(authControllerProvider).cookies;
      var cid = item.cid;
      if (cid == null) {
        final info = await api.fetchVideo(item.bvid ?? 'av${item.aid}',
            cookies: cookies);
        cid = info.cid;
      }
      if (cid <= 0) {
        throw Exception('无法确定视频分 P（cid）');
      }
      final source = await api.fetchPlaySource(
        bvid: item.bvid,
        aid: item.aid,
        cid: cid,
        qn: widget.config.player.defaultQuality,
        cookies: cookies,
      );
      debugPrint(
        '[play] quality=${source.quality} accept=${source.availableQualities} '
        'videoHost=${Uri.tryParse(source.videoUrl)?.host}',
      );
      if (!mounted) return;
      setState(() => _started = true);
      await _native.load(
        videoUrl: source.videoUrl,
        audioUrl: source.audioUrl,
        keepScreenOn: !widget.config.playback.backgroundAudio,
      );
      if (widget.initialPositionMs > 0) {
        await _native.seek(widget.initialPositionMs);
      }
      _recordHistory(positionMs: widget.initialPositionMs);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final item = _current;
    final auth = ref.watch(authControllerProvider);
    if (item == null) {
      return const Scaffold(body: Center(child: EmptyState(message: '队列为空')));
    }
    if (_fullscreen) {
      return Scaffold(
        backgroundColor: Colors.black,
        body: Stack(
          fit: StackFit.expand,
          children: [
            _videoSurface(item),
            Positioned(
              left: 0,
              right: 0,
              top: 0,
              child: SafeArea(
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  decoration: const BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.topCenter,
                      end: Alignment.bottomCenter,
                      colors: [Colors.black54, Colors.transparent],
                    ),
                  ),
                  child: Row(
                    children: [
                      IconButton(
                        onPressed: () => _setFullscreen(false),
                        icon: const Icon(Icons.close, color: Colors.white),
                        tooltip: '退出全屏',
                      ),
                      Expanded(
                        child: Text(
                          item.displayTitle,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: theme.textTheme.bodyMedium
                              ?.copyWith(color: Colors.white),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            Positioned(
              left: 0,
              right: 0,
              bottom: 0,
              child: SafeArea(
                child: Container(
                  padding: const EdgeInsets.fromLTRB(8, 18, 8, 4),
                  decoration: const BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.bottomCenter,
                      end: Alignment.topCenter,
                      colors: [Colors.black87, Colors.transparent],
                    ),
                  ),
                  child: _controls(theme, overlay: true),
                ),
              ),
            ),
          ],
        ),
      );
    }
    return Scaffold(
      appBar: AppBar(
        title: const Text('播放'),
        actions: [
          Center(
            child: Padding(
              padding: const EdgeInsets.only(right: 8),
              child: Text(
                '${_index + 1}/${widget.queue.length}',
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ),
          ),
          IconButton(
            onPressed: () => _setFullscreen(true),
            icon: const Icon(Icons.fullscreen),
            tooltip: '全屏',
          ),
        ],
      ),
      body: Column(
        children: [
          AspectRatio(
            aspectRatio: 16 / 9,
            child: ClipRRect(
              borderRadius:
                  BorderRadius.circular(widget.config.branding.cornerRadius),
              child: _videoSurface(item),
            ),
          ),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
              children: [
                Text(
                  item.displayTitle,
                  style: theme.textTheme.titleMedium
                      ?.copyWith(fontWeight: FontWeight.w600),
                ),
                if (item.upName != null) ...[
                  const SizedBox(height: 6),
                  Text(
                    item.upName!,
                    style: theme.textTheme.bodySmall?.copyWith(
                      color: theme.colorScheme.onSurfaceVariant,
                    ),
                  ),
                ],
                if (_error != null) ...[
                  const SizedBox(height: 10),
                  Text(
                    _error!,
                    style: theme.textTheme.bodySmall
                        ?.copyWith(color: theme.colorScheme.error),
                  ),
                ],
                const SizedBox(height: 10),
                _controls(theme),
                if (!auth.isLoggedIn) ...[
                  const SizedBox(height: 16),
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: theme.colorScheme.surfaceContainerHighest,
                      borderRadius: BorderRadius.circular(
                          widget.config.branding.cornerRadius),
                    ),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(Icons.info_outline,
                            size: 18, color: theme.colorScheme.primary),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            'DASH 双轨已接入 ExoPlayer：游客通常最高 480P，'
                            '登录后可取更高清晰度。清晰度切换与弹幕在下一步接入。',
                            style: theme.textTheme.bodySmall,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 20),
                Text(
                  '队列（${widget.config.playback.order == 'breadthFirst' ? '广度优先' : '深度优先'}）',
                  style: theme.textTheme.titleSmall
                      ?.copyWith(fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 4),
                for (var i = 0; i < widget.queue.length; i++)
                  ListTile(
                    dense: true,
                    selected: i == _index,
                    contentPadding: EdgeInsets.zero,
                    leading: SizedBox(
                      width: 28,
                      child: Text(
                        '${i + 1}',
                        textAlign: TextAlign.center,
                        style: theme.textTheme.bodySmall,
                      ),
                    ),
                    title: Text(
                      widget.queue[i].displayTitle,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    onTap: () => _select(i),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _videoSurface(PlayItem item) {
    return Stack(
      fit: StackFit.expand,
      children: [
        PlayerSurface(key: _surfaceKey),
        if (!_started)
          _PreviewOverlay(
            item: item,
            loading: _loading,
            onPlay: _startPlayback,
          ),
      ],
    );
  }

  Widget _controls(ThemeData theme, {bool overlay = false}) {
    final foreground = overlay ? Colors.white : theme.colorScheme.onSurface;
    final muted = overlay ? Colors.white70 : theme.colorScheme.onSurfaceVariant;
    return AnimatedBuilder(
      animation: _native,
      builder: (context, _) {
        final duration = _native.durationMs.toDouble();
        final position = duration > 0
            ? _native.positionMs.toDouble().clamp(0.0, duration)
            : 0.0;
        return Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              children: [
                Text(formatDuration(_native.positionMs ~/ 1000),
                    style: theme.textTheme.labelSmall?.copyWith(color: muted)),
                Expanded(
                  child: Slider(
                    value: position,
                    max: duration > 0 ? duration : 1,
                    onChanged: duration > 0
                        ? (value) => _native.seek(value.round())
                        : null,
                  ),
                ),
                Text(formatDuration(_native.durationMs ~/ 1000),
                    style: theme.textTheme.labelSmall?.copyWith(color: muted)),
              ],
            ),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                IconButton(
                  onPressed: _index > 0 ? () => _select(_index - 1) : null,
                  icon: Icon(Icons.skip_previous, color: foreground),
                  tooltip: '上一个',
                ),
                const SizedBox(width: 8),
                IconButton.filled(
                  onPressed: _loading
                      ? null
                      : (_started
                          ? () =>
                              _native.playing ? _native.pause() : _native.play()
                          : _startPlayback),
                  icon: Icon(_started && _native.playing
                      ? Icons.pause
                      : Icons.play_arrow),
                  tooltip: _started ? (_native.playing ? '暂停' : '继续') : '播放',
                ),
                const SizedBox(width: 8),
                IconButton(
                  onPressed: _index < widget.queue.length - 1
                      ? () => _select(_index + 1)
                      : null,
                  icon: Icon(Icons.skip_next, color: foreground),
                  tooltip: '下一个',
                ),
                const SizedBox(width: 16),
                IconButton(
                  onPressed: () => _setFullscreen(!_fullscreen),
                  icon: Icon(
                    _fullscreen ? Icons.fullscreen_exit : Icons.fullscreen,
                    color: foreground,
                  ),
                  tooltip: _fullscreen ? '退出全屏' : '全屏',
                ),
              ],
            ),
          ],
        );
      },
    );
  }
}

class _PreviewOverlay extends StatelessWidget {
  const _PreviewOverlay({
    required this.item,
    required this.loading,
    required this.onPlay,
  });

  final PlayItem item;
  final bool loading;
  final VoidCallback onPlay;

  @override
  Widget build(BuildContext context) {
    return Stack(
      fit: StackFit.expand,
      children: [
        CoverImage(
            cover: item.cover, radius: 0, icon: Icons.play_circle_outline),
        Container(color: Colors.black38),
        Center(
          child: loading
              ? const CircularProgressIndicator()
              : IconButton.filled(
                  iconSize: 42,
                  onPressed: onPlay,
                  icon: const Icon(Icons.play_arrow),
                ),
        ),
      ],
    );
  }
}
