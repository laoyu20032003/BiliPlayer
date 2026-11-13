import 'dart:io';

import 'package:biliplayer/bili/bili_api.dart';
import 'package:biliplayer/models/config.dart';
import 'package:biliplayer/state/collection_refresh.dart';
import 'package:biliplayer/ui/library_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'test_utils.dart';

void main() {
  test('刷新合集时保留同 bvid 的 id/displayName，新视频生成 id', () {
    final album = Album(
      id: 'alb_col',
      title: '合集',
      source: const AlbumSource(kind: 'collection', mid: 1, seasonId: 2),
      items: [
        PlayItem(
          id: 'vid_old',
          kind: 'video',
          title: '旧标题',
          displayName: '我的名字',
          bvid: 'BV1xx411c7mD',
          cid: 123,
        ),
      ],
    );
    final entries = [
      const CollectionEntry(bvid: 'BV1xx411c7mD', aid: 1, title: '新标题'),
      const CollectionEntry(bvid: 'BV1ab411c7xY', aid: 2, title: '新增视频'),
    ];
    final items = mergeCollectionEntries(album, entries);
    expect(items, hasLength(2));
    expect(items[0].id, 'vid_old');
    expect(items[0].displayName, '我的名字');
    expect(items[0].title, '新标题');
    expect(items[0].cid, 123);
    expect(items[1].id, startsWith('vid_'));
    expect(items[1].id, isNot('vid_old'));
  });

  test('视频组按 bvid:cid 区分分 P，不塌缩为 1 条', () {
    final album = Album(
      id: 'alb_grp',
      title: '视频组',
      source: const AlbumSource(kind: 'videoGroup', bvid: 'BV1xx411c7mD', pages: 3),
      items: const [],
    );
    final entries = [
      const CollectionEntry(bvid: 'BV1xx411c7mD', aid: 0, title: 'P1', cid: 111),
      const CollectionEntry(bvid: 'BV1xx411c7mD', aid: 0, title: 'P2', cid: 222),
      const CollectionEntry(bvid: 'BV1xx411c7mD', aid: 0, title: 'P3', cid: 333),
    ];
    final items = mergeCollectionEntries(album, entries);
    expect(items, hasLength(3));
    expect(items.map((i) => i.cid).toList(), [111, 222, 333]);
  });

  testWidgets('合集目录显示刷新按钮', (tester) async {
    final shared = sharedDirectory();
    final config = LibraryConfig.decode(
      File('${shared.path}/fixtures/valid/full-tree.json').readAsStringSync(),
    );
    final album = config.root.findAlbum('alb_tech')!;
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          home: AlbumPage(
            config: config,
            album: album,
            ancestors: [config.root],
          ),
        ),
      ),
    );
    expect(find.byIcon(Icons.refresh), findsOneWidget);
  });
}
