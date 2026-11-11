import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models/config.dart';
import '../state/app_state.dart';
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

class AlbumPage extends StatelessWidget {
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
  Widget build(BuildContext context) {
    final total = album.totalItems;
    return Scaffold(
      appBar: AppBar(
        title: Text(album.displayTitle),
        actions: [
          if (config.features.librarySearch)
            IconButton(
              tooltip: '在本目录搜索',
              icon: const Icon(Icons.search),
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => SearchPage(config: config, scope: album),
                ),
              ),
            ),
          if (total > 0)
            IconButton(
              tooltip: '播放本目录全部',
              icon: const Icon(Icons.play_circle_outline),
              onPressed: () {
                final queue = album.flatten(order: config.playback.order);
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => PlayerPage(config: config, queue: queue, initialIndex: 0),
                  ),
                );
              },
            ),
        ],
      ),
      body: AlbumContentView(
        config: config,
        album: album,
        ancestors: ancestors,
        onOpenAlbum: (child) => Navigator.of(context).push(
          MaterialPageRoute<void>(
            builder: (_) => AlbumPage(
              config: config,
              album: child,
              ancestors: [...ancestors, album],
            ),
          ),
        ),
        onOpenItem: (item) => openPlayer(context, config: config, scope: album, item: item),
      ),
    );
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
            coverIcon: Icons.folder_outlined,
            title: child.displayTitle,
            description: child.description,
            meta: '${child.totalItems} 个视频',
            badge: '${child.totalItems}',
            onTap: () => onOpenAlbum(child),
          ),
        const SizedBox(height: 8),
      ],
      if (album.items.isNotEmpty) ...[
        _SectionHeader(title: '视频', count: album.items.length),
        for (final item in album.items)
          ContentRow(
            cover: item.cover,
            title: item.displayTitle,
            description: config.features.showUpName ? item.upName : null,
            meta: [
              if (config.features.showDuration) formatDuration(item.durationSeconds),
              item.targetLabel,
            ].where((part) => part.isNotEmpty).join(' · '),
            badge: config.features.showDuration ? formatDuration(item.durationSeconds) : null,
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
