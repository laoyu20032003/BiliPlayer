import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path_provider/path_provider.dart';

import '../bili/bili_api.dart';
import '../models/config.dart';

String collectionKey(Album album) =>
    '${album.id}:${album.source?.seasonId ?? 0}:${album.source?.updatedAt ?? ''}';

/// 把接口返回的分集合并到现有快照：同 bvid 保留原 id / displayName / cid。
List<PlayItem> mergeCollectionEntries(Album album, List<CollectionEntry> entries) {
  final existing = <String, PlayItem>{
    for (final item in album.items)
      if (item.bvid != null) item.bvid!: item,
  };
  final seen = <String>{};
  final result = <PlayItem>[];
  for (final entry in entries) {
    if (entry.bvid.isEmpty || !seen.add(entry.bvid)) continue;
    final old = existing[entry.bvid];
    final id = old?.id ??
        'vid_${sha1.convert(utf8.encode(entry.bvid)).toString().substring(0, 8)}';
    result.add(
      PlayItem(
        id: id,
        kind: 'video',
        title: entry.title.isNotEmpty ? entry.title : (old?.title ?? entry.bvid),
        displayName: old?.displayName,
        cover: entry.cover ?? old?.cover,
        durationSeconds: entry.durationSeconds ?? old?.durationSeconds,
        bvid: entry.bvid,
        aid: entry.aid > 0 ? entry.aid : old?.aid,
        cid: old?.cid,
        upName: entry.upName ?? old?.upName,
        upMid: entry.upMid ?? old?.upMid,
        publishedAt: entry.publishedAt ?? old?.publishedAt,
      ),
    );
  }
  return result;
}

class CollectionOverrides extends StateNotifier<Map<String, List<PlayItem>>> {
  CollectionOverrides() : super(const {}) {
    _ready = _load();
  }

  static const _fileName = 'collection_overrides.json';
  bool _saving = false;
  late final Future<void> _ready;

  /// 等本地缓存加载完成后再决定是否需要联网拉取。
  Future<void> get ready => _ready;

  Future<File?> _file() async {
    try {
      final directory = await getApplicationSupportDirectory();
      return File('${directory.path}${Platform.pathSeparator}$_fileName');
    } catch (_) {
      return null;
    }
  }

  Future<void> _load() async {
    final file = await _file();
    if (file == null || !await file.exists()) return;
    try {
      final raw = jsonDecode(await file.readAsString());
      if (raw is! Map) return;
      final loaded = <String, List<PlayItem>>{};
      raw.forEach((key, value) {
        if (value is! List) return;
        final items = <PlayItem>[];
        for (var i = 0; i < value.length; i++) {
          final entry = value[i];
          if (entry is! Map<String, dynamic>) continue;
          try {
            items.add(PlayItem.fromJson(entry, '$key/$i', strict: false));
          } catch (_) {
            // 单条损坏不影响其它缓存。
          }
        }
        if (items.isNotEmpty) loaded[key.toString()] = items;
      });
      if (mounted && loaded.isNotEmpty) {
        state = {...state, ...loaded};
      }
    } catch (_) {
      // 缓存损坏时静默忽略。
    }
  }

  Future<void> replace(String key, List<PlayItem> items) async {
    state = {...state, key: List.unmodifiable(items)};
    await _save();
  }

  Future<void> _save() async {
    if (_saving) return;
    _saving = true;
    final file = await _file();
    if (file == null) {
      _saving = false;
      return;
    }
    try {
      final payload = <String, dynamic>{
        for (final entry in state.entries)
          entry.key: [for (final item in entry.value) item.toJson()],
      };
      final temp = File('${file.path}.tmp');
      await temp.writeAsString(jsonEncode(payload), flush: true);
      if (await file.exists()) await file.delete();
      await temp.rename(file.path);
    } catch (_) {
      // 持久化失败不影响本次刷新。
    } finally {
      _saving = false;
    }
  }
}

final collectionOverridesProvider =
    StateNotifierProvider<CollectionOverrides, Map<String, List<PlayItem>>>(
  (ref) => CollectionOverrides(),
);
