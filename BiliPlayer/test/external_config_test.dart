import 'dart:io';

import 'package:biliplayer/config/repository.dart';
import 'package:flutter_test/flutter_test.dart';

import 'test_utils.dart';

void main() {
  test('外置 config.json 优先于内置配置', () async {
    final shared = sharedDirectory();
    final temp = await Directory.systemTemp.createTemp('biliplayer-config');
    final target = File('${temp.path}${Platform.pathSeparator}${ConfigRepository.externalFileName}');
    await target.writeAsString(
      File('${shared.path}/fixtures/valid/minimal.json').readAsStringSync(),
    );

    final loaded = await ConfigRepository(externalDirectory: temp).load();
    expect(loaded.source, '外置配置');
    expect(loaded.path, target.path);
    expect(loaded.config.root.findAlbum('alb_demo'), isNotNull);

    await temp.delete(recursive: true);
  });
}
