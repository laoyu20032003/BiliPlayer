import 'dart:io';

import 'package:biliplayer/models/config.dart';
import 'package:biliplayer/ui/library_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'test_utils.dart';

void main() {
  testWidgets('目录视图渲染子目录并响应点击', (tester) async {
    final shared = sharedDirectory();
    final source = File('${shared.path}/fixtures/valid/minimal.json').readAsStringSync();
    final config = LibraryConfig.decode(source);
    Album? opened;

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: AlbumContentView(
            config: config,
            album: config.root,
            ancestors: const [],
            onOpenAlbum: (album) => opened = album,
            onOpenItem: (_) {},
          ),
        ),
      ),
    );

    expect(find.text('示例目录'), findsOneWidget);
    expect(find.text('播放库'), findsNothing);

    await tester.tap(find.text('示例目录'));
    await tester.pump();
    expect(opened?.id, 'alb_demo');
  });
}
