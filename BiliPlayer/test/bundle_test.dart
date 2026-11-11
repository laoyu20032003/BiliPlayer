import 'dart:convert';
import 'dart:typed_data';

import 'package:archive/archive.dart';
import 'package:biliplayer/config/bundle.dart';
import 'package:crypto/crypto.dart';
import 'package:flutter_test/flutter_test.dart';

const String _minimalConfig = '''
{
  "schemaVersion": "1.0",
  "meta": {"id": "bundle-test", "name": "包测试", "version": "0.1.0", "updatedAt": "2026-11-11T07:30:00Z"},
  "library": {
    "root": {
      "id": "root",
      "title": "包测试库",
      "items": [
        {"id": "vid_1", "kind": "video", "title": "视频", "bvid": "BV1xx411c7mD"}
      ]
    }
  }
}
''';

Uint8List _buildBundle({
  String configJson = _minimalConfig,
  bool includeConfig = true,
  bool wrongSha = false,
}) {
  final configBytes = Uint8List.fromList(utf8.encode(configJson));
  final manifest = <String, dynamic>{
    'format': 'bilicfg',
    'formatVersion': 1,
    'schemaVersion': '1.0',
    'configFile': 'config.json',
    'bundleVersion': '0.1.0',
    'createdAt': '2026-11-11T07:30:00Z',
    'files': [
      {
        'path': 'config.json',
        'bytes': configBytes.length,
        'sha256': wrongSha ? ('0'.padRight(64, '0')) : sha256.convert(configBytes).toString(),
      }
    ],
  };
  final manifestBytes = Uint8List.fromList(utf8.encode(jsonEncode(manifest)));
  final archive = Archive()
    ..addFile(ArchiveFile('manifest.json', manifestBytes.length, manifestBytes));
  if (includeConfig) {
    archive.addFile(ArchiveFile('config.json', configBytes.length, configBytes));
  }
  final encoded = ZipEncoder().encode(archive);
  return Uint8List.fromList(encoded!);
}

void main() {
  test('合法的配置包可以解析', () {
    final result = ConfigBundle.decode(_buildBundle());
    expect(result.config.root.title, '包测试库');
    expect(result.bundleVersion, '0.1.0');
    expect(result.files, contains('config.json'));
  });

  test('sha256 不匹配时拒绝', () {
    expect(
      () => ConfigBundle.decode(_buildBundle(wrongSha: true)),
      throwsA(isA<BundleException>().having((e) => e.code, 'code', 'E_BUNDLE_CHECKSUM')),
    );
  });

  test('包内缺少配置时拒绝', () {
    expect(
      () => ConfigBundle.decode(_buildBundle(includeConfig: false)),
      throwsA(isA<BundleException>().having((e) => e.code, 'code', 'E_BUNDLE_MISSING')),
    );
  });

  test('配置语义错误时拒绝', () {
    const duplicate = '''
{
  "schemaVersion": "1.0",
  "meta": {"id": "dup", "name": "重复", "version": "0.1.0", "updatedAt": "2026-11-11T07:30:00Z"},
  "library": {"root": {"id": "root", "title": "库", "items": [
    {"id": "same", "kind": "video", "title": "A", "bvid": "BV1xx411c7mD"},
    {"id": "same", "kind": "video", "title": "B", "bvid": "BV1ab411c7xY"}
  ]}}
}
''';
    expect(
      () => ConfigBundle.decode(_buildBundle(configJson: duplicate)),
      throwsA(isA<BundleException>().having((e) => e.code, 'code', 'E_DUP_NODE_ID')),
    );
  });
}


