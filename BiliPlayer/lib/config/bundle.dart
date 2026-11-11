/// `.bilicfg` 读取：ZIP → manifest → 逐文件 sha256 校验 → 配置。
library;

import 'dart:convert';
import 'dart:typed_data';

import 'package:archive/archive.dart';
import 'package:crypto/crypto.dart';

import '../models/config.dart';

class BundleException implements Exception {
  const BundleException(this.code, this.message);

  final String code;
  final String message;

  @override
  String toString() => '[$code] $message';
}

class BundleContents {
  const BundleContents({
    required this.config,
    required this.bundleVersion,
    required this.schemaVersion,
    required this.files,
  });

  final LibraryConfig config;
  final String bundleVersion;
  final String schemaVersion;
  final List<String> files;
}

class ConfigBundle {
  static const String manifestName = 'manifest.json';

  /// 解析并校验配置包。[bytes] 为整个 ZIP 内容。
  static BundleContents decode(Uint8List bytes) {
    final Archive archive;
    try {
      archive = ZipDecoder().decodeBytes(bytes, verify: true);
    } catch (e) {
      throw BundleException('E_BUNDLE_FORMAT', '不是有效的 ZIP：$e');
    }

    final manifestFile = archive.findFile(manifestName);
    if (manifestFile == null) {
      throw const BundleException('E_BUNDLE_MISSING', '缺少 manifest.json');
    }
    final Map<String, dynamic> manifest;
    try {
      final decoded = jsonDecode(utf8.decode(_read(manifestFile)));
      if (decoded is! Map<String, dynamic>) {
        throw const FormatException('manifest 必须是对象');
      }
      manifest = decoded;
    } on FormatException catch (e) {
      throw BundleException('E_BUNDLE_FORMAT', 'manifest 解析失败：${e.message}');
    }

    if (manifest['format'] != 'bilicfg') {
      throw const BundleException('E_BUNDLE_FORMAT', 'manifest.format 必须是 bilicfg');
    }
    if (manifest['formatVersion'] != 1) {
      throw BundleException(
        'E_BUNDLE_FORMAT',
        '不支持的包格式：${manifest['formatVersion']}',
      );
    }

    final configFile = manifest['configFile'];
    if (configFile is! String || configFile.isEmpty) {
      throw const BundleException('E_BUNDLE_MISSING', 'manifest 缺少 configFile');
    }

    final rawFiles = manifest['files'];
    if (rawFiles is! List || rawFiles.isEmpty) {
      throw const BundleException('E_BUNDLE_MISSING', 'manifest.files 为空');
    }

    final verified = <String, Uint8List>{};
    for (final raw in rawFiles) {
      if (raw is! Map) {
        throw const BundleException('E_BUNDLE_FORMAT', 'manifest.files 条目必须是对象');
      }
      final path = raw['path']?.toString() ?? '';
      final expectedBytes = raw['bytes'];
      final expectedSha = raw['sha256']?.toString().toLowerCase() ?? '';
      if (path.isEmpty || _isUnsafePath(path)) {
        throw BundleException('E_BUNDLE_FORMAT', '非法文件路径：$path');
      }
      if (expectedBytes is! int || expectedSha.isEmpty) {
        throw BundleException('E_BUNDLE_FORMAT', '$path 缺少 bytes/sha256');
      }
      final file = archive.findFile(path);
      if (file == null) {
        throw BundleException('E_BUNDLE_MISSING', '包内缺少文件：$path');
      }
      final data = _read(file);
      if (data.length != expectedBytes) {
        throw BundleException(
          'E_BUNDLE_CHECKSUM',
          '$path 大小不符：期望 $expectedBytes，实际 ${data.length}',
        );
      }
      if (sha256.convert(data).toString() != expectedSha) {
        throw BundleException('E_BUNDLE_CHECKSUM', '$path 的 sha256 不匹配');
      }
      verified[path] = data;
    }

    final configBytes = verified[configFile];
    if (configBytes == null) {
      throw BundleException('E_BUNDLE_MISSING', 'manifest.files 未包含 $configFile');
    }
    final LibraryConfig config;
    try {
      config = LibraryConfig.decode(utf8.decode(configBytes));
    } on ConfigFormatException catch (e) {
      throw BundleException(e.code, 'config.json 解析失败：${e.message}');
    } on FormatException catch (e) {
      throw BundleException('E_SCHEMA', 'config.json 不是 UTF-8：${e.message}');
    }

    final issues = ConfigValidator.validate(config);
    if (issues.isNotEmpty) {
      throw BundleException(issues.first.code, issues.first.message);
    }

    final manifestSchema = manifest['schemaVersion']?.toString();
    if (manifestSchema != null && manifestSchema != config.schemaVersion) {
      throw BundleException(
        'E_BUNDLE_FORMAT',
        'manifest.schemaVersion=$manifestSchema 与配置 ${config.schemaVersion} 不一致',
      );
    }

    return BundleContents(
      config: config,
      bundleVersion: manifest['bundleVersion']?.toString() ?? '0.0.0',
      schemaVersion: config.schemaVersion,
      files: verified.keys.toList(growable: false),
    );
  }

  static bool _isUnsafePath(String path) {
    if (path.startsWith('/') || path.contains('\\') || path.contains('..')) return true;
    return !RegExp(r'^[A-Za-z0-9._/-]+$').hasMatch(path);
  }

  static Uint8List _read(ArchiveFile file) {
    final content = file.content;
    if (content is Uint8List) return content;
    if (content is List<int>) return Uint8List.fromList(content);
    if (content is InputStream) {
      final builder = BytesBuilder(copy: false);
      while (true) {
        final byte = content.readByte();
        if (byte == -1) break;
        builder.addByte(byte);
      }
      return builder.takeBytes();
    }
    throw BundleException('E_BUNDLE_FORMAT', '无法读取 ${file.name}');
  }
}
