import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../bili/bili_api.dart';
import '../models/config.dart';
import '../state/app_state.dart';
import '../state/collection_refresh.dart';
import '../state/watch_history.dart';
import 'player_page.dart';
import 'widgets.dart';

class HistoryPage extends ConsumerWidget {
  const HistoryPage({super.key, required this.config});

  final LibraryConfig config;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final entries = ref.watch(watchHistoryProvider);
    return Scaffold(
      appBar: AppBar(
        title: const Text('观看历史'),
        actions: [
          if (entries.isNotEmpty)
            TextButton(
              onPressed: () => _confirmClear(context, ref),
              child: const Text('清空'),
            ),
        ],
      ),
      body: entries.isEmpty
          ? const EmptyState(message: '还没有观看记录')
          : ListView.separated(
              itemCount: entries.length,
              separatorBuilder: (_, __) => const Divider(height: 1),
              itemBuilder: (context, index) {
                final entry = entries[index];
                return ListTile(
                  leading: SizedBox(
                    width: 72,
                    child: CoverImage(cover: entry.cover, radius: 6),
                  ),
                  title: Text(
                    entry.title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  subtitle: Text(
                    '第 ${entry.episodeIndex ?? 1} 集 · ${formatDuration(entry.positionMs ~/ 1000)}',
                  ),
                  onTap: () => _resume(context, ref, entry),
                  onLongPress: () =>
                      ref.read(watchHistoryProvider.notifier).remove(entry.albumId),
                );
              },
            ),
    );
  }

  Future<void> _confirmClear(BuildContext context, WidgetRef ref) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('清空观看历史'),
        content: const Text('确定清空全部观看历史？此操作不可撤销。'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('取消'),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('清空'),
          ),
        ],
      ),
    );
    if (ok == true) ref.read(watchHistoryProvider.notifier).clear();
  }

  Future<void> _resume(
    BuildContext context,
    WidgetRef ref,
    WatchHistoryEntry entry,
  ) async {
    final album = config.root.findAlbum(entry.albumId);
    if (album == null || album.source == null) {
      _toast(context, '找不到该目录，可能已删除');
      return;
    }
    final api = ref.read(biliApiProvider);
    final cookies = ref.read(authControllerProvider).cookies;
    final List<CollectionEntry> entries;
    try {
      if (album.source!.kind == 'videoGroup') {
        entries = await api.fetchVideoGroupEntries(
          album.source!.bvid ?? '',
          cookies: cookies,
        );
      } else {
        entries = await api.fetchCollectionEntries(
          mid: album.source!.mid!,
          seasonId: album.source!.seasonId,
          seriesId: album.source!.seriesId,
          cookies: cookies,
        );
      }
    } catch (e) {
      if (context.mounted) _toast(context, '加载失败：$e');
      return;
    }
    final items = mergeCollectionEntries(album.copyWith(items: const []), entries);
    if (items.isEmpty) {
      if (context.mounted) _toast(context, '合集当前没有视频');
      return;
    }
    var index = -1;
    if (album.source!.kind == 'videoGroup') {
      index = items.indexWhere((i) => i.cid == entry.currentCid);
    } else {
      index = items.indexWhere((i) => i.bvid == entry.currentBvid);
    }
    if (index < 0) index = 0;
    if (!context.mounted) return;
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => PlayerPage(
          config: config,
          queue: items,
          initialIndex: index,
          historyAlbum: album,
          initialPositionMs: entry.positionMs,
        ),
      ),
    );
  }

  void _toast(BuildContext context, String message) {
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }
}
