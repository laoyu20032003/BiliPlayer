import 'package:flutter/material.dart';

import '../models/config.dart';
import 'player_page.dart';

/// 以 [scope] 子树的遍历结果作为播放队列，打开 [item]。
void openPlayer(
  BuildContext context, {
  required LibraryConfig config,
  required Album scope,
  required PlayItem item,
}) {
  final queue = scope.flatten(order: config.playback.order);
  var index = queue.indexWhere((candidate) => candidate.id == item.id);
  if (index < 0) {
    final fallback = queue.indexWhere((candidate) => candidate.bvid == item.bvid);
    index = fallback < 0 ? 0 : fallback;
  }
  Navigator.of(context).push(
    MaterialPageRoute<void>(
      builder: (_) => PlayerPage(
        config: config,
        queue: queue,
        initialIndex: index,
        historyAlbum: scope,
      ),
    ),
  );
}
