import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models/config.dart';
import '../state/app_state.dart';
import '../state/collection_refresh.dart';
import '../bili/bili_api.dart' show CollectionEntry, VideoPart;
import 'history_page.dart';
import 'login_page.dart';
import 'navigation.dart';
import 'player_page.dart';
import 'search_page.dart';
import 'widgets.dart';

class LibraryPage extends ConsumerWidget {
  const LibraryPage({super.key, required this.config});

  final LibraryConfig config;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final total = config.root.totalItems;
    return Scaffold(
      appBar: AppBar(
        title: Text(config.root.displayTitle),
        actions: [
          if (config.features.history)
            IconButton(
              tooltip: '观看历史',
              icon: const Icon(Icons.history),
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => HistoryPage(config: config),
                ),
              ),
            ),
          if (config.features.librarySearch)
            IconButton(
              tooltip: '搜索播放库',
              icon: const Icon(Icons.search),
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => SearchPage(config: config, scope: config.root),
                ),
              ),
            ),
          PopupMenuButton<String>(
            tooltip: '配置',
            icon: const Icon(Icons.more_vert),
            onSelected: (value) {
              if (value == 'reload') {
                ref.invalidate(configProvider);
              } else {
                _showConfigInfo(context, ref);
              }
            },
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'info', child: Text('配置信息')),
              PopupMenuItem(value: 'reload', child: Text('重新加载配置')),
            ],
          ),
          const _AccountAction(),
        ],
      ),
      body: AlbumContentView(
        config: config,
        album: config.root,
        ancestors: const [],
        onOpenAlbum: (album) => _openAlbum(context, album),
        onOpenItem: (item) => openPlayer(context, config: config, scope: config.root, item: item),
      ),
      floatingActionButton: total == 0
          ? null
          : FloatingActionButton.extended(
              onPressed: () {
                final queue = config.root.flatten(order: config.playback.order);
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => PlayerPage(config: config, queue: queue, initialIndex: 0),
                  ),
                );
              },
              icon: const Icon(Icons.play_arrow),
              label: Text('播放全部 · $total'),
            ),
    );
  }

  Future<void> _showConfigInfo(BuildContext context, WidgetRef ref) async {
    final loaded = ref.read(configProvider).valueOrNull;
    final external = await ref.read(configRepositoryProvider).externalPath();
    if (!context.mounted) return;
    final lines = <String>[
      '来源：${loaded?.source ?? '未知'}',
      '当前文件：${loaded?.path ?? 'APK assets/default.bilicfg'}',
      '外置文件：${external ?? '不可用'}',
      if (loaded?.warning != null) '提示：${loaded!.warning}',
    ];
    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('配置信息'),
        content: SelectableText(lines.join('\n\n')),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('关闭'),
          ),
        ],
      ),
    );
  }

  void _openAlbum(BuildContext context, Album album) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => AlbumPage(
          config: config,
          album: album,
          ancestors: [config.root],
        ),
      ),
    );
  }
}

class AlbumPage extends ConsumerStatefulWidget {
  const AlbumPage({
    super.key,
    required this.config,
    required this.album,
    required this.ancestors,
  });

  final LibraryConfig config;
  final Album album;
  final List<Album> ancestors;

  @override
  ConsumerState<AlbumPage> createState() => _AlbumPageState();
}

class _AlbumPageState extends ConsumerState<AlbumPage> {
  bool _refreshing = false;
  String? _loadError;
  int _userPage = 1;
  int _userTotal = 0;
  List<CollectionEntry> _userItems = const [];
  bool _userLoading = false;
  bool _needLogin = false;
  static const int _userPageSize = 40;

  @override
  void initState() {
    super.initState();
    if (widget.album.source != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (widget.album.source!.kind == 'user') {
          _loadUserPage(1);
        } else {
          _loadCollectionIfNeeded();
        }
      });
    }
  }

  Future<void> _loadUserPage(int page) async {
    final source = widget.album.source;
    final mid = source?.mid;
    if (mid == null || !mounted) return;
    final cookies = ref.read(authControllerProvider).cookies;
    if (cookies.isEmpty) {
      setState(() {
        _needLogin = true;
        _loadError = null;
        _userLoading = false;
      });
      return;
    }
    setState(() {
      _needLogin = false;
      _userLoading = true;
      _loadError = null;
    });
    try {
      final pageData = await ref.read(biliApiProvider).fetchUserVideos(
            mid: mid,
            page: page,
            pageSize: _userPageSize,
            cookies: cookies,
          );
      if (!mounted) return;
      setState(() {
        _userPage = page;
        _userTotal = pageData.total;
        _userItems = pageData.items;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _loadError = e.toString());
    } finally {
      if (mounted) setState(() => _userLoading = false);
    }
  }

  Future<void> _loadCollectionIfNeeded() async {
    final source = widget.album.source;
    if (source == null || !mounted) return;
    try {
      await ref.read(collectionOverridesProvider.notifier).ready;
    } catch (_) {
      // 缓存读取失败时继续走联网拉取。
    }
    if (!mounted) return;
    if (ref.read(collectionOverridesProvider)[collectionKey(widget.album)] == null) {
      await _refreshCollection(widget.album, silent: true);
    }
  }

  Widget _buildUserPage() {
    final theme = Theme.of(context);
    final album = widget.album;
    final totalPages = _userTotal <= 0
        ? 0
        : (_userTotal + _userPageSize - 1) ~/ _userPageSize;
    final hasPrev = _userPage > 1;
    final hasNext = _userTotal <= 0 || _userPage < totalPages;

    return Scaffold(
      appBar: AppBar(
        title: Text(album.displayTitle),
        actions: [
          IconButton(
            tooltip: '刷新本页',
            onPressed: () => _loadUserPage(_userPage),
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            child: Text(
              '共 $_userTotal 个视频 · 第 $_userPage / ${totalPages == 0 ? 1 : totalPages} 页',
              style: theme.textTheme.bodySmall?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
              ),
            ),
          ),
          Expanded(
            child: _needLogin
                ? Center(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Text('用户视频需要登录后才能查看'),
                        const SizedBox(height: 12),
                        FilledButton(
                          onPressed: () {
                            Navigator.of(context).push(
                              MaterialPageRoute<void>(
                                builder: (_) => const LoginPage(),
                              ),
                            );
                          },
                          child: const Text('去登录'),
                        ),
                      ],
                    ),
                  )
                : _loadError != null
                    ? Center(
                        child: Text(_loadError!, style: const TextStyle(color: Colors.red)),
                      )
                    : _userLoading && _userItems.isEmpty
                        ? const Center(child: CircularProgressIndicator())
                        : ListView.builder(
                            padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                            itemCount: _userItems.length,
                            itemBuilder: (context, index) {
                              final e = _userItems[index];
                              return ContentRow(
                                cover: e.cover,
                                title: e.title,
                                badge: widget.config.features.showDuration
                                    ? formatDuration(e.durationSeconds)
                                    : null,
                                onTap: () => _openUserItem(index),
                              );
                            },
                          ),
          ),
          SafeArea(
            top: false,
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                IconButton(
                  tooltip: '上一页',
                  onPressed: hasPrev ? () => _loadUserPage(_userPage - 1) : null,
                  icon: const Icon(Icons.chevron_left),
                ),
                Text('$_userPage / ${totalPages == 0 ? 1 : totalPages}'),
                IconButton(
                  tooltip: '下一页',
                  onPressed: hasNext ? () => _loadUserPage(_userPage + 1) : null,
                  icon: const Icon(Icons.chevron_right),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  void _openUserItem(int index) {
    final queue = <PlayItem>[
      for (final e in _userItems)
        PlayItem(
          id: 'vid_${e.bvid}',
          kind: 'video',
          title: e.title,
          cover: e.cover,
          durationSeconds: e.durationSeconds,
          bvid: e.bvid,
          aid: e.aid > 0 ? e.aid : null,
        ),
    ];
    if (queue.isEmpty) return;
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => PlayerPage(
          config: widget.config,
          queue: queue,
          initialIndex: index,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final source = widget.album.source;
    if (source?.kind == 'user') {
      return _buildUserPage();
    }
    final overrides = source == null
        ? const <String, List<PlayItem>>{}
        : ref.watch(collectionOverridesProvider);
    final cached = source == null ? null : overrides[collectionKey(widget.album)];
    final album = cached == null ? widget.album : widget.album.copyWith(items: cached);
    final total = album.totalItems;

    return Scaffold(
      appBar: AppBar(
        title: Text(album.displayTitle),
        actions: [
          if (widget.config.features.librarySearch)
            IconButton(
              tooltip: '在本目录搜索',
              icon: const Icon(Icons.search),
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => SearchPage(config: widget.config, scope: album),
                ),
              ),
            ),
          if (source != null)
            IconButton(
              tooltip: '刷新本合集',
              onPressed: _refreshing ? null : () => _refreshCollection(album),
              icon: _refreshing
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.refresh),
            ),
          if (total > 0)
            IconButton(
              tooltip: '播放本目录全部',
              icon: const Icon(Icons.play_circle_outline),
              onPressed: () {
                final queue = album.flatten(order: widget.config.playback.order);
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => PlayerPage(
                      config: widget.config,
                      queue: queue,
                      initialIndex: 0,
                    ),
                  ),
                );
              },
            ),
        ],
      ),
      body: _buildBody(album),
    );
  }

  Widget _buildBody(Album album) {
    final source = widget.album.source;
    if (source != null && album.items.isEmpty) {
      if (_refreshing) {
        return const Center(child: CircularProgressIndicator());
      }
      if (_loadError != null) {
        return Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text('合集加载失败', style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 8),
                Text(
                  _loadError!,
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                const SizedBox(height: 16),
                FilledButton(
                  onPressed: () => _refreshCollection(widget.album),
                  child: const Text('重试'),
                ),
              ],
            ),
          ),
        );
      }
    }
    return AlbumContentView(
      config: widget.config,
      album: album,
      ancestors: widget.ancestors,
      onOpenAlbum: (child) => Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => AlbumPage(
            config: widget.config,
            album: child,
            ancestors: [...widget.ancestors, album],
          ),
        ),
      ),
      onOpenItem: (item) {
        if (item.bvid != null && item.cid == null) {
          // 合集条目 / 视频组（多 P）：懒加载分 P
          _openLazyItem(item, album);
        } else {
          openPlayer(context, config: widget.config, scope: album, item: item);
        }
      },
    );
  }

  Future<void> _openLazyItem(PlayItem item, Album album) async {
    final bvid = item.bvid;
    if (bvid == null) return;
    List<VideoPart> parts;
    try {
      parts = await ref.read(biliApiProvider).fetchVideoParts(
            bvid,
            cookies: ref.read(authControllerProvider).cookies,
          );
    } catch (_) {
      parts = const [];
    }
    if (!mounted) return;
    if (parts.length > 1) {
      // 视频组：进分 P 列表
      Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => VideoPartsPage(
            config: widget.config,
            bvid: bvid,
            title: item.displayTitle,
            cover: item.cover,
          ),
        ),
      );
    } else {
      // 单 P：直接播放
      openPlayer(context, config: widget.config, scope: album, item: item);
    }
  }

  Future<void> _refreshCollection(Album album, {bool silent = false}) async {
    final source = widget.album.source;
    if (source == null || _refreshing) return;
    setState(() {
      _refreshing = true;
      _loadError = null;
    });
    try {
      final List<CollectionEntry> entries;
      if (source.kind == 'videoGroup') {
        entries = await ref.read(biliApiProvider).fetchVideoGroupEntries(
              source.bvid ?? '',
              cookies: ref.read(authControllerProvider).cookies,
            );
      } else {
        final mid = source.mid;
        final seasonId = source.seasonId;
        final seriesId = source.seriesId;
        if (mid == null || (seasonId == null && seriesId == null)) {
          throw Exception('合集缺少 mid/seasonId/seriesId');
        }
        entries = await ref.read(biliApiProvider).fetchCollectionEntries(
              mid: mid,
              seasonId: seasonId,
              seriesId: seriesId,
              cookies: ref.read(authControllerProvider).cookies,
            );
      }
      if (!mounted) return;
      final key = collectionKey(widget.album);
      final current = ref.read(collectionOverridesProvider)[key] ?? widget.album.items;
      final items = mergeCollectionEntries(
        widget.album.copyWith(items: current),
        entries,
      );
      if (items.isEmpty) {
        throw Exception('合集当前没有视频');
      }
      await ref.read(collectionOverridesProvider.notifier).replace(key, items);
      if (!mounted) return;
      if (!silent) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('合集已更新：${items.length} 个视频')),
        );
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _loadError = e.toString());
      if (!silent) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('合集加载失败：$e')),
        );
      }
    } finally {
      if (mounted) setState(() => _refreshing = false);
    }
  }
}

class AlbumContentView extends StatelessWidget {
  const AlbumContentView({
    super.key,
    required this.config,
    required this.album,
    required this.ancestors,
    required this.onOpenAlbum,
    required this.onOpenItem,
  });

  final LibraryConfig config;
  final Album album;
  final List<Album> ancestors;
  final ValueChanged<Album> onOpenAlbum;
  final ValueChanged<PlayItem> onOpenItem;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final children = <Widget>[
      if (config.features.breadcrumb && ancestors.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Text(
            [...ancestors.map((a) => a.displayTitle), album.displayTitle].join(' / '),
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
            ),
          ),
        ),
      if (album.description != null && album.description!.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: Text(
            album.description!,
            style: theme.textTheme.bodyMedium?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
            ),
          ),
        ),
      if (album.albums.isNotEmpty) ...[
        _SectionHeader(title: '目录', count: album.albums.length),
        for (final child in album.albums)
          ContentRow(
            cover: child.cover,
            coverIcon: child.link != null ? Icons.link : Icons.folder_outlined,
            circular: child.circularCover,
            title: child.displayTitle,
            description: child.link != null ? '连接 → ${_linkTargetTitle(child)}' : child.description,
            meta: _albumMeta(child),
            showChevron: child.link != null ? _linkTargetHasChildren(child) : true,
            onTap: () => _openChild(context, child),
          ),
        const SizedBox(height: 8),
      ],
      if (album.items.isNotEmpty) ...[
        _SectionHeader(title: '视频', count: album.items.length),
        for (final item in album.items)
          ContentRow(
            cover: item.cover ?? album.cover,
            title: item.displayTitle,
            badge: config.features.showDuration
                ? formatDuration(item.durationSeconds)
                : null,
            showChevron: item.partCount > 1,
            titleMaxLines: 3,
            onTap: () => onOpenItem(item),
          ),
      ],
      if (album.isEmpty) const EmptyState(message: '这个目录还没有内容'),
    ];

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 96),
      children: children,
    );
  }

  Album? _linkTarget(Album child) => config.root.findAlbum(child.link!.target);

  String _linkTargetTitle(Album child) =>
      _linkTarget(child)?.displayTitle ?? child.link!.target;

  /// 目录卡片右侧的视频数：link 目录显示目标目录的视频数（避免误显示「0 个视频」）。
  String _albumMeta(Album child) {
    if (child.link == null) return '${child.totalItems} 个视频';
    final target = _linkTarget(child);
    return target == null ? '连接' : '${target.totalItems} 个视频';
  }

  bool _linkTargetHasChildren(Album child) =>
      (_linkTarget(child)?.albums ?? const <Album>[]).isNotEmpty;

  void _openChild(BuildContext context, Album child) {
    if (child.link == null) {
      onOpenAlbum(child);
      return;
    }
    final target = _linkTarget(child);
    if (target == null) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('连接目标不存在')));
      return;
    }
    // 单层跳转：只跳到 target，不继续跟随 target 自身的 link
    onOpenAlbum(target);
  }
}

class _SectionHeader extends StatelessWidget {
  const _SectionHeader({required this.title, required this.count});

  final String title;
  final int count;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Row(
        children: [
          Text(title, style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600)),
          const SizedBox(width: 6),
          Text(
            '$count',
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
            ),
          ),
        ],
      ),
    );
  }
}

class _AccountAction extends ConsumerWidget {
  const _AccountAction();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authControllerProvider);
    final profile = auth.profile;
    return IconButton(
      tooltip: auth.isLoggedIn ? profile?.uname ?? '已登录' : '登录',
      onPressed: () => Navigator.of(context).push(
        MaterialPageRoute<void>(builder: (_) => const LoginPage()),
      ),
      icon: auth.isLoggedIn && profile?.face != null && profile!.face!.isNotEmpty
          ? CircleAvatar(radius: 14, backgroundImage: NetworkImage(profile.face!))
          : const Icon(Icons.account_circle_outlined),
    );
  }
}

/// 视频组（多 P 视频）的分 P 列表页；单 P 也会显示一条。
class VideoPartsPage extends ConsumerStatefulWidget {
  const VideoPartsPage({
    super.key,
    required this.config,
    required this.bvid,
    required this.title,
    this.cover,
  });

  final LibraryConfig config;
  final String bvid;
  final String title;
  final String? cover;

  @override
  ConsumerState<VideoPartsPage> createState() => _VideoPartsPageState();
}

class _VideoPartsPageState extends ConsumerState<VideoPartsPage> {
  List<VideoPart>? _parts;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _parts = null;
      _error = null;
    });
    try {
      final parts = await ref.read(biliApiProvider).fetchVideoParts(
            widget.bvid,
            cookies: ref.read(authControllerProvider).cookies,
          );
      if (!mounted) return;
      setState(() => _parts = parts);
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString());
    }
  }

  void _play(int index) {
    final parts = _parts ?? const <VideoPart>[];
    if (parts.isEmpty) return;
    final queue = <PlayItem>[
      for (final part in parts)
        PlayItem(
          id: 'vid_part_${part.cid}',
          kind: 'video',
          title: part.title,
          cover: widget.cover,
          durationSeconds: part.durationSeconds,
          bvid: widget.bvid,
          cid: part.cid,
        ),
    ];
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => PlayerPage(
          config: widget.config,
          queue: queue,
          initialIndex: index,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final parts = _parts;
    return Scaffold(
      appBar: AppBar(title: Text(widget.title)),
      body: _error != null
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text('加载失败', style: theme.textTheme.titleMedium),
                    const SizedBox(height: 8),
                    Text(
                      _error!,
                      textAlign: TextAlign.center,
                      style: theme.textTheme.bodySmall,
                    ),
                    const SizedBox(height: 16),
                    FilledButton(onPressed: _load, child: const Text('重试')),
                  ],
                ),
              ),
            )
          : parts == null
              ? const Center(child: CircularProgressIndicator())
              : ListView.builder(
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
                  itemCount: parts.length,
                  itemBuilder: (context, index) {
                    final part = parts[index];
                    return ContentRow(
                      cover: widget.cover,
                      title: part.title,
                      badge: formatDuration(part.durationSeconds),
                      showChevron: false,
                      titleMaxLines: 3,
                      onTap: () => _play(index),
                    );
                  },
                ),
    );
  }
}
