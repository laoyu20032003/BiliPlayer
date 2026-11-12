/// 配置来源：优先外置 JSON，其次内置 `.bilicfg`，失败回退 `assets/config.json`。
library;

import 'dart:io';

import 'package:flutter/foundation.dart' show FlutterError, kIsWeb;
import 'package:flutter/services.dart';
import 'package:path_provider/path_provider.dart';

import '../models/config.dart';
import 'bundle.dart';

class LoadedConfig {
  const LoadedConfig({
    required this.config,
    required this.source,
    this.warning,
    this.path,
  });

  final LibraryConfig config;
  final String source;
  final String? warning;

  /// 外置配置文件路径；内置配置为 null。
  final String? path;
}

class ConfigRepository {
  ConfigRepository({Directory? externalDirectory})
      : _externalDirectory = externalDirectory;

  static const String bundleAsset = 'assets/default.bilicfg';
  static const String jsonAsset = 'assets/config.json';
  static const String externalFileName = 'MusicLibrary.json';
  /// 构建期通过 `--dart-define=CONFIG_ASSET=assets/configs/story.json` 指定内置配置。
  static const String configAssetOverride = String.fromEnvironment('CONFIG_ASSET');

  final Directory? _externalDirectory;

  /// 外置配置目录：Android 的 `Android/data/<包名>/files`。
  Future<Directory?> externalDirectory() async {
    if (_externalDirectory != null) {
      return _externalDirectory;
    }
    if (kIsWeb) {
      return null;
    }
    try {
      return await getExternalStorageDirectory();
    } catch (_) {
      return null;
    }
  }

  /// 外置配置的固定文件；目录不可用时返回 null。
  Future<File?> externalFile() async {
    final directory = await externalDirectory();
    if (directory == null) {
      return null;
    }
    await directory.create(recursive: true);
    return File('${directory.path}${Platform.pathSeparator}$externalFileName');
  }

  Future<String?> externalPath() async {
    final file = await externalFile();
    return file?.path;
  }

  Future<LoadedConfig> load() async {
    String? externalWarning;
    final external = await externalFile();
    if (external != null && await external.exists()) {
      try {
        final raw = await external.readAsString();
        final config = LibraryConfig.decode(raw);
        final issues = ConfigValidator.validate(config);
        if (issues.isNotEmpty) {
          throw ConfigFormatException(
            issues.first.code,
            issues.first.pointer,
            issues.first.message,
          );
        }
        return LoadedConfig(
          config: config,
          source: '外置配置',
          path: external.path,
        );
      } catch (e) {
        externalWarning = '外置配置无效（$e），已回退内置配置';
      }
    }

    final loaded = await _loadBundled();
    if (externalWarning == null) {
      return loaded;
    }
    return LoadedConfig(
      config: loaded.config,
      source: loaded.source,
      warning: externalWarning,
      path: loaded.path,
    );
  }

  Future<LoadedConfig> _loadBundled() async {
    if (configAssetOverride.isNotEmpty) {
      return _loadJsonAsset(configAssetOverride);
    }
    try {
      final data = await rootBundle.load(bundleAsset);
      final bytes = data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes);
      final bundle = ConfigBundle.decode(bytes);
      return LoadedConfig(
        config: bundle.config,
        source: '内置配置包 v${bundle.bundleVersion}',
      );
    } on FlutterError {
      return _fallback('未找到内置配置包');
    } on BundleException catch (e) {
      return _fallback('配置包校验失败（${e.code}）：${e.message}');
    }
  }

  Future<LoadedConfig> _loadJsonAsset(String assetPath) async {
    final raw = await rootBundle.loadString(assetPath);
    final config = LibraryConfig.decode(raw);
    final issues = ConfigValidator.validate(config);
    if (issues.isNotEmpty) {
      throw ConfigFormatException(issues.first.code, issues.first.pointer, issues.first.message);
    }
    return LoadedConfig(config: config, source: '内置配置');
  }

  Future<LoadedConfig> _fallback(String reason) async {
    final raw = await rootBundle.loadString(jsonAsset);
    final config = LibraryConfig.decode(raw);
    final issues = ConfigValidator.validate(config);
    if (issues.isNotEmpty) {
      throw ConfigFormatException(issues.first.code, issues.first.pointer, issues.first.message);
    }
    return LoadedConfig(
      config: config,
      source: '内置 JSON',
      warning: '$reason，已回退到 assets/config.json',
    );
  }
}
