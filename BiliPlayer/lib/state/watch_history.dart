import 'dart:convert';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path_provider/path_provider.dart';

/// 一条观看历史 = 一部评书（合集/视频组）当前的「第几集 + 几分几秒」。
class WatchHistoryEntry {
  const WatchHistoryEntry({
    required this.albumId,
    required this.title,
    this.cover,
    required this.currentBvid,
    this.currentCid,
    this.episodeIndex,
    required this.positionMs,
    required this.updatedAt,
  });

  final String albumId;
  final String title;
  final String? cover;
  final String currentBvid;
  final int? currentCid;
  final int? episodeIndex;
  final int positionMs;
  final String updatedAt;

  WatchHistoryEntry copyWith({
    String? currentBvid,
    int? currentCid,
    int? episodeIndex,
    int? positionMs,
    String? updatedAt,
  }) {
    return WatchHistoryEntry(
      albumId: albumId,
      title: title,
      cover: cover,
      currentBvid: currentBvid ?? this.currentBvid,
      currentCid: currentCid ?? this.currentCid,
      episodeIndex: episodeIndex ?? this.episodeIndex,
      positionMs: positionMs ?? this.positionMs,
      updatedAt: updatedAt ?? this.updatedAt,
    );
  }

  Map<String, dynamic> toJson() => {
        'albumId': albumId,
        'title': title,
        if (cover != null) 'cover': cover,
        'currentBvid': currentBvid,
        if (currentCid != null) 'currentCid': currentCid,
        if (episodeIndex != null) 'episodeIndex': episodeIndex,
        'positionMs': positionMs,
        'updatedAt': updatedAt,
      };

  factory WatchHistoryEntry.fromJson(Map<String, dynamic> json) {
    return WatchHistoryEntry(
      albumId: json['albumId']?.toString() ?? '',
      title: json['title']?.toString() ?? '',
      cover: json['cover']?.toString(),
      currentBvid: json['currentBvid']?.toString() ?? '',
      currentCid: json['currentCid'] is int ? json['currentCid'] as int : null,
      episodeIndex:
          json['episodeIndex'] is int ? json['episodeIndex'] as int : null,
      positionMs: json['positionMs'] is int ? json['positionMs'] as int : 0,
      updatedAt: json['updatedAt']?.toString() ?? '',
    );
  }
}

class WatchHistoryState extends StateNotifier<List<WatchHistoryEntry>> {
  WatchHistoryState() : super(const []) {
    _ready = _load();
  }

  static const _fileName = 'watch_history.json';
  static const _maxEntries = 500;
  bool _saving = false;
  late final Future<void> _ready;

  /// 等本地缓存加载完成。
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
      final entries = raw['entries'];
      if (entries is! List) return;
      final loaded = <WatchHistoryEntry>[];
      for (final e in entries) {
        if (e is! Map) continue;
        try {
          final entry = WatchHistoryEntry.fromJson(Map<String, dynamic>.from(e));
          if (entry.albumId.isNotEmpty) loaded.add(entry);
        } catch (_) {
          // 单条损坏不影响其它。
        }
      }
      if (mounted && loaded.isNotEmpty) state = loaded;
    } catch (_) {
      // 缓存损坏时静默忽略。
    }
  }

  /// 插入/更新一条（同 albumId 只保留最新），超出上限淘汰最旧。
  void upsert(WatchHistoryEntry entry) {
    final rest = state.where((e) => e.albumId != entry.albumId).toList();
    state = [entry, ...rest];
    if (state.length > _maxEntries) {
      state = state.sublist(0, _maxEntries);
    }
    _save();
  }

  void remove(String albumId) {
    state = state.where((e) => e.albumId != albumId).toList();
    _save();
  }

  void clear() {
    state = const [];
    _save();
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
        'version': 1,
        'entries': [for (final e in state) e.toJson()],
      };
      final temp = File('${file.path}.tmp');
      await temp.writeAsString(jsonEncode(payload), flush: true);
      if (await file.exists()) await file.delete();
      await temp.rename(file.path);
    } catch (_) {
      // 持久化失败不影响本次记录。
    } finally {
      _saving = false;
    }
  }
}

final watchHistoryProvider =
    StateNotifierProvider<WatchHistoryState, List<WatchHistoryEntry>>(
  (ref) => WatchHistoryState(),
);
