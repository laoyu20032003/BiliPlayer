import 'dart:convert';
import 'dart:io';

import 'package:biliplayer/bili/wbi.dart';
import 'package:flutter_test/flutter_test.dart';

import 'test_utils.dart';

void main() {
  final shared = sharedDirectory();

  test('WBI 签名与 Python 测试向量一致', () {
    final payload = jsonDecode(
      File('${shared.path}/contract/wbi-vectors.json').readAsStringSync(),
    ) as Map<String, dynamic>;
    final algorithm = payload['algorithm'] as Map<String, dynamic>;
    final imgKey = algorithm['imgKey'] as String;
    final subKey = algorithm['subKey'] as String;
    final expectedMixin = algorithm['expectedMixinKey'] as String;

    expect(WbiSigner.mixinKey(imgKey, subKey), expectedMixin);

    final vectors = payload['vectors'] as List<dynamic>;
    expect(vectors, isNotEmpty);
    for (final raw in vectors) {
      final vector = raw as Map<String, dynamic>;
      final signed = WbiSigner.sign(
        (vector['params'] as Map).cast<String, dynamic>(),
        imgKey: imgKey,
        subKey: subKey,
        wts: vector['wts'] as int,
      );
      expect(signed.query, vector['expectedQuery'], reason: '${vector['name']} query');
      expect(signed.wRid, vector['expectedWRid'], reason: '${vector['name']} w_rid');
    }
  });

  test('从 wbi_img URL 提取 key', () {
    expect(
      WbiSigner.keyFromUrl('https://i0.hdslb.com/bfs/wbi/7cd084941338484aae1ad9425b84077c.png'),
      '7cd084941338484aae1ad9425b84077c',
    );
  });
}
