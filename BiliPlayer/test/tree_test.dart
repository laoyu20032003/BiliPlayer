import 'dart:io';

import 'package:biliplayer/models/config.dart';
import 'package:flutter_test/flutter_test.dart';

import 'test_utils.dart';

void main() {
  final shared = sharedDirectory();
  late LibraryConfig config;

  setUpAll(() {
    final source = File('${shared.path}/fixtures/valid/full-tree.json').readAsStringSync();
    config = LibraryConfig.decode(source);
  });

  test('深度优先遍历：先当前目录视频，再逐个子目录', () {
    final ids = config.root.flatten(order: 'depthFirst').map((item) => item.id).toList();
    expect(ids, [
      'vid_root_01',
      'vid_flutter_01',
      'vid_flutter_02',
      'vid_algo_01',
      'vid_hw_01',
      'vid_music_01',
    ]);
  });

  test('广度优先遍历', () {
    final ids = config.root.flatten(order: 'breadthFirst').map((item) => item.id).toList();
    expect(ids, [
      'vid_root_01',
      'vid_music_01',
      'vid_hw_01',
      'vid_flutter_01',
      'vid_flutter_02',
      'vid_algo_01',
    ]);
  });

  test('子树遍历与计数', () {
    final tech = config.root.findAlbum('alb_tech');
    expect(tech, isNotNull);
    expect(tech!.totalItems, 4);
    expect(
      tech.flatten().map((item) => item.id).toList(),
      ['vid_flutter_01', 'vid_flutter_02', 'vid_algo_01', 'vid_hw_01'],
    );
  });

  test('解析合集来源目录', () {
    final tech = config.root.findAlbum('alb_tech');
    expect(tech, isNotNull);
    expect(tech!.source, isNotNull);
    expect(tech.source!.kind, 'collection');
    expect(tech.source!.mid, 385339128);
    expect(tech.source!.seasonId, 1315379);
    expect(tech.displayTitle, "科技（自定义）");

    final flutter = config.root.findAlbum("alb_flutter");
    expect(flutter, isNotNull);
    expect(flutter!.items.first.displayTitle, "自定义：Flutter 布局");
    expect(flutter.items.first.title, "Flutter 布局从入门到精通");
  });

  test('路径查找（面包屑）', () {
    final path = config.root.pathTo('alb_flutter').map((album) => album.id).toList();
    expect(path, ['root', 'alb_tech', 'alb_programming', 'alb_flutter']);
    expect(config.root.pathTo('missing'), isEmpty);
  });

  test('默认播放设置', () {
    expect(config.playback.order, 'depthFirst');
    expect(config.playback.repeat, 'all');
    expect(config.player.defaultQuality, 80);
  });

  test('播放设置接受 backgroundAudio 字段', () {
    const source = '''
{
  "schemaVersion": "1.0",
  "meta": {"id": "t", "name": "t", "version": "1.0.0", "updatedAt": "2026-01-01T00:00:00Z"},
  "library": {"root": {"id": "root", "title": "r", "albums": [], "items": []}},
  "playback": {"backgroundAudio": true}
}
''';
    final parsed = LibraryConfig.decode(source);
    expect(parsed.playback.backgroundAudio, isTrue);
  });
}
