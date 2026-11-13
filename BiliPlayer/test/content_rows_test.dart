import 'dart:io';

import 'package:biliplayer/models/config.dart';
import 'package:biliplayer/ui/library_page.dart';
import 'package:biliplayer/ui/player_page.dart';
import 'package:biliplayer/ui/widgets.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'test_utils.dart';

void main() {
  testWidgets('目录内容按单列行显示（目录 + 视频）', (tester) async {
    final shared = sharedDirectory();
    final source = File('${shared.path}/fixtures/valid/full-tree.json').readAsStringSync();
    final config = LibraryConfig.decode(source);
    final album = config.root.findAlbum('alb_tech')!;

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: AlbumContentView(
            config: config,
            album: album,
            ancestors: const [],
            onOpenAlbum: (_) {},
            onOpenItem: (_) {},
          ),
        ),
      ),
    );

    expect(find.byType(ContentRow), findsNWidgets(album.albums.length + album.items.length));
    expect(find.text('编程'), findsOneWidget);
  });

  testWidgets('播放页包含进度条与全屏控制', (tester) async {
    debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
    try {
      final shared = sharedDirectory();
      final source = File('${shared.path}/fixtures/valid/full-tree.json').readAsStringSync();
      final config = LibraryConfig.decode(source);
      final items = config.root.albums.firstWhere((a) => a.items.isNotEmpty).items;

      await tester.pumpWidget(
        ProviderScope(
          child: MaterialApp(
            home: PlayerPage(config: config, queue: items, initialIndex: 0),
          ),
        ),
      );

      expect(find.byType(Slider), findsOneWidget);
      expect(find.byIcon(Icons.fullscreen), findsWidgets);
      expect(find.byIcon(Icons.play_arrow), findsWidgets);
    } finally {
      debugDefaultTargetPlatformOverride = null;
    }
  });
}
