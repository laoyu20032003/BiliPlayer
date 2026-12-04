/// 播放库配置模型：album 目录树 + 叶子播放条目。
///
/// 与 `shared/schema/bilicfg-1.0.schema.json` 对齐。解析默认严格模式：
/// 未知字段、缺失必填、类型错误都会抛出 [ConfigFormatException]（E_SCHEMA）。
library;

import 'dart:convert';

class ConfigFormatException implements Exception {
  ConfigFormatException(this.code, this.pointer, this.message);

  final String code;
  final String pointer;
  final String message;

  @override
  String toString() => '[$code] $pointer: $message';
}

class ConfigIssue {
  const ConfigIssue(this.code, this.pointer, this.message);

  final String code;
  final String pointer;
  final String message;

  @override
  String toString() => '[$code] $pointer: $message';
}

class LibraryConfig {
  LibraryConfig({
    required this.schemaVersion,
    required this.meta,
    required this.branding,
    required this.root,
    required this.playback,
    required this.player,
    required this.features,
  });

  final String schemaVersion;
  final ConfigMeta meta;
  final Branding branding;
  final Album root;
  final PlaybackSettings playback;
  final PlayerSettings player;
  final FeatureFlags features;

  factory LibraryConfig.fromJson(Map<String, dynamic> json, {bool strict = true}) {
    _checkKeys(
      json,
      {'schemaVersion', 'meta', 'branding', 'library', 'playback', 'player', 'features'},
      r'$',
      strict,
    );
    final version = _string(json, 'schemaVersion', r'$.schemaVersion');
    if (!RegExp(r'^1\.[0-9]{1,2}$').hasMatch(version)) {
      throw ConfigFormatException('E_SCHEMA', r'$.schemaVersion', '不支持的 schemaVersion：$version');
    }
    final library = _map(json, 'library', r'$.library');
    _checkKeys(library, {'root'}, r'$.library', strict);
    final root = Album.fromJson(
      _map(library, 'root', r'$.library.root'),
      r'$.library.root',
      strict: strict,
    );
    return LibraryConfig(
      schemaVersion: version,
      meta: ConfigMeta.fromJson(_map(json, 'meta', r'$.meta'), r'$.meta', strict: strict),
      branding: json.containsKey('branding')
          ? Branding.fromJson(_map(json, 'branding', r'$.branding'), r'$.branding', strict: strict)
          : Branding.fallback,
      root: root,
      playback: json.containsKey('playback')
          ? PlaybackSettings.fromJson(_map(json, 'playback', r'$.playback'), r'$.playback', strict: strict)
          : PlaybackSettings.fallback,
      player: json.containsKey('player')
          ? PlayerSettings.fromJson(_map(json, 'player', r'$.player'), r'$.player', strict: strict)
          : PlayerSettings.fallback,
      features: json.containsKey('features')
          ? FeatureFlags.fromJson(_map(json, 'features', r'$.features'), r'$.features', strict: strict)
          : FeatureFlags.fallback,
    );
  }

  static LibraryConfig decode(String source, {bool strict = true}) {
    final dynamic raw;
    try {
      raw = jsonDecode(source);
    } on FormatException catch (e) {
      throw ConfigFormatException('E_SCHEMA', r'$', 'JSON 解析失败：${e.message}');
    }
    if (raw is! Map<String, dynamic>) {
      throw ConfigFormatException('E_SCHEMA', r'$', '配置根节点必须是对象');
    }
    return LibraryConfig.fromJson(raw, strict: strict);
  }
}

class ConfigMeta {
  ConfigMeta({
    required this.id,
    required this.name,
    required this.version,
    required this.updatedAt,
    this.description,
    this.author,
    this.locale,
  });

  final String id;
  final String name;
  final String version;
  final String updatedAt;
  final String? description;
  final String? author;
  final String? locale;

  factory ConfigMeta.fromJson(Map<String, dynamic> json, String pointer, {bool strict = true}) {
    _checkKeys(
      json,
      {'id', 'name', 'description', 'author', 'version', 'createdAt', 'updatedAt', 'minPlayerVersion', 'locale', 'homepage'},
      pointer,
      strict,
    );
    return ConfigMeta(
      id: _string(json, 'id', '$pointer/id'),
      name: _string(json, 'name', '$pointer/name'),
      version: _string(json, 'version', '$pointer/version'),
      updatedAt: _string(json, 'updatedAt', '$pointer/updatedAt'),
      description: _optionalString(json, 'description', '$pointer/description'),
      author: _optionalString(json, 'author', '$pointer/author'),
      locale: _optionalString(json, 'locale', '$pointer/locale'),
    );
  }
}

class Branding {
  Branding({
    this.appName = 'BiliPlayer',
    this.logo,
    this.splashImage,
    this.splashDurationMs = 800,
    this.accentColor = '#FB7299',
    this.backgroundColor = '#121212',
    this.themeMode = 'dark',
    this.cornerRadius = 12,
    this.fontScale = 1.0,
    this.showBilibiliBranding = true,
  });

  final String appName;
  final String? logo;
  final String? splashImage;
  final int splashDurationMs;
  final String accentColor;
  final String backgroundColor;
  final String themeMode;
  final double cornerRadius;
  final double fontScale;
  final bool showBilibiliBranding;

  static final Branding fallback = Branding();

  factory Branding.fromJson(Map<String, dynamic> json, String pointer, {bool strict = true}) {
    _checkKeys(
      json,
      {
        'appName',
        'logo',
        'splashImage',
        'splashDurationMs',
        'accentColor',
        'backgroundColor',
        'themeMode',
        'cornerRadius',
        'fontScale',
        'showBilibiliBranding',
      },
      pointer,
      strict,
    );
    return Branding(
      appName: _optionalString(json, 'appName', '$pointer/appName') ?? 'BiliPlayer',
      logo: _optionalAssetRef(json, 'logo', '$pointer/logo'),
      splashImage: _optionalAssetRef(json, 'splashImage', '$pointer/splashImage'),
      splashDurationMs: _optionalInt(json, 'splashDurationMs', '$pointer/splashDurationMs') ?? 800,
      accentColor: _optionalString(json, 'accentColor', '$pointer/accentColor') ?? '#FB7299',
      backgroundColor: _optionalString(json, 'backgroundColor', '$pointer/backgroundColor') ?? '#121212',
      themeMode: _optionalString(json, 'themeMode', '$pointer/themeMode') ?? 'dark',
      cornerRadius: _optionalDouble(json, 'cornerRadius', '$pointer/cornerRadius') ?? 12,
      fontScale: _optionalDouble(json, 'fontScale', '$pointer/fontScale') ?? 1.0,
      showBilibiliBranding: _optionalBool(json, 'showBilibiliBranding', '$pointer/showBilibiliBranding') ?? true,
    );
  }
}

class AlbumLink {
  const AlbumLink({required this.target});

  final String target;

  factory AlbumLink.fromJson(Map<String, dynamic> json, String pointer, {bool strict = true}) {
    _checkKeys(json, {'target'}, pointer, strict);
    return AlbumLink(target: _string(json, 'target', '$pointer/target'));
  }
}

class Album {
  Album({
    required this.id,
    required this.title,
    this.displayName,
    this.description,
    this.cover,
    this.circularCover = false,
    this.cachedTotal,
    this.source,
    this.link,
    List<Album>? albums,
    List<PlayItem>? items,
  })  : albums = albums ?? const [],
        items = items ?? const [];

  final String id;
  final String title;
  final String? displayName;
  final String? description;
  final String? cover;
  final bool circularCover;
  final int? cachedTotal;
  final AlbumSource? source;
  final AlbumLink? link;
  final List<Album> albums;
  final List<PlayItem> items;

  String get displayTitle => (displayName != null && displayName!.isNotEmpty) ? displayName! : title;

  Album copyWith({
    String? title,
    String? displayName,
    String? description,
    String? cover,
    bool? circularCover,
    int? cachedTotal,
    List<PlayItem>? items,
  }) {
    return Album(
      id: id,
      title: title ?? this.title,
      displayName: displayName ?? this.displayName,
      description: description ?? this.description,
      cover: cover ?? this.cover,
      circularCover: circularCover ?? this.circularCover,
      cachedTotal: cachedTotal ?? this.cachedTotal,
      source: source,
      link: link,
      albums: albums,
      items: items ?? this.items,
    );
  }

  bool get isEmpty => albums.isEmpty && items.isEmpty;

  int get totalItems {
    final childTotal = albums.fold<int>(0, (sum, child) => sum + child.totalItems);
    if (source != null && albums.isEmpty) {
      // 叶子合集/视频组：内容运行时动态加载，取缓存的数量
      // collection 用 x-total（cachedTotal）；videoGroup 用 source.pages
      return cachedTotal ?? source!.pages ?? items.length;
    }
    return items.length + childTotal;
  }

  /// 本目录（含子目录）所有视频的总时长（秒）；合集取已加载分集的时长之和。
  int get totalDuration =>
      items.fold<int>(0, (sum, item) => sum + (item.durationSeconds ?? 0)) +
      albums.fold<int>(0, (sum, child) => sum + child.totalDuration);

  factory Album.fromJson(Map<String, dynamic> json, String pointer, {bool strict = true}) {
    _checkKeys(
      json,
      {'id', 'title', 'displayName', 'description', 'cover', 'circularCover', 'source', 'link', 'albums', 'items'},
      pointer,
      strict,
    );
    final albums = <Album>[];
    final rawAlbums = json['albums'];
    if (rawAlbums != null) {
      if (rawAlbums is! List) {
        throw ConfigFormatException('E_SCHEMA', '$pointer/albums', 'albums 必须是数组');
      }
      for (var i = 0; i < rawAlbums.length; i++) {
        final child = rawAlbums[i];
        if (child is! Map<String, dynamic>) {
          throw ConfigFormatException('E_SCHEMA', '$pointer/albums/$i', '专辑必须是对象');
        }
        albums.add(Album.fromJson(child, '$pointer/albums/$i', strict: strict));
      }
    }
    final items = <PlayItem>[];
    final rawItems = json['items'];
    if (rawItems != null) {
      if (rawItems is! List) {
        throw ConfigFormatException('E_SCHEMA', '$pointer/items', 'items 必须是数组');
      }
      for (var i = 0; i < rawItems.length; i++) {
        final child = rawItems[i];
        if (child is! Map<String, dynamic>) {
          throw ConfigFormatException('E_SCHEMA', '$pointer/items/$i', '条目必须是对象');
        }
        items.add(PlayItem.fromJson(child, '$pointer/items/$i', strict: strict));
      }
    }
    return Album(
      id: _string(json, 'id', '$pointer/id'),
      title: _string(json, 'title', '$pointer/title'),
      displayName: _optionalString(json, 'displayName', '$pointer/displayName'),
      description: _optionalString(json, 'description', '$pointer/description'),
      cover: _optionalAssetRef(json, 'cover', '$pointer/cover'),
      circularCover: json['circularCover'] == true,
      cachedTotal: _optionalInt(json, 'x-total', '$pointer/x-total'),
      source: json.containsKey('source')
          ? AlbumSource.fromJson(_map(json, 'source', '$pointer/source'), '$pointer/source', strict: strict)
          : null,
      link: json.containsKey('link')
          ? AlbumLink.fromJson(_map(json, 'link', '$pointer/link'), '$pointer/link', strict: strict)
          : null,
      albums: albums,
      items: items,
    );
  }

  /// 把子树摊平成播放队列。叶子顺序与目录展示顺序一致：
  /// 当前专辑的视频在前，然后依次进入子专辑。
  List<PlayItem> flatten({String order = 'depthFirst'}) {
    final result = <PlayItem>[];
    if (order == 'breadthFirst') {
      final queue = <Album>[this];
      while (queue.isNotEmpty) {
        final current = queue.removeAt(0);
        result.addAll(current.items);
        queue.addAll(current.albums);
      }
      return result;
    }
    result.addAll(items);
    for (final child in albums) {
      result.addAll(child.flatten(order: order));
    }
    return result;
  }

  Album? findAlbum(String albumId) {
    if (id == albumId) return this;
    for (final child in albums) {
      final found = child.findAlbum(albumId);
      if (found != null) return found;
    }
    return null;
  }

  /// 返回从根到目标专辑的路径（含目标）；找不到返回空。
  List<Album> pathTo(String albumId) {
    if (id == albumId) return [this];
    for (final child in albums) {
      final path = child.pathTo(albumId);
      if (path.isNotEmpty) return [this, ...path];
    }
    return const [];
  }
}

class AlbumSource {
  const AlbumSource({
    required this.kind,
    this.mid,
    this.seasonId,
    this.seriesId,
    this.bvid,
    this.pages,
    this.title,
    this.url,
    this.updatedAt,
  });

  final String kind;
  final int? mid;
  final int? seasonId;
  final int? seriesId;
  final String? bvid;
  final int? pages;
  final String? title;
  final String? url;
  final String? updatedAt;

  factory AlbumSource.fromJson(Map<String, dynamic> json, String pointer, {bool strict = true}) {
    _checkKeys(
      json,
      {'kind', 'mid', 'seasonId', 'seriesId', 'bvid', 'pages', 'title', 'url', 'updatedAt'},
      pointer,
      strict,
    );
    final kind = _optionalString(json, 'kind', '$pointer/kind') ?? '';
    if (kind == 'videoGroup') {
      final bvid = _optionalString(json, 'bvid', '$pointer/bvid');
      if (bvid == null) {
        throw ConfigFormatException('E_SCHEMA', pointer, 'videoGroup source 必须提供 bvid');
      }
      return AlbumSource(
        kind: kind,
        bvid: bvid,
        pages: _optionalInt(json, 'pages', '$pointer/pages'),
        title: _optionalString(json, 'title', '$pointer/title'),
        url: _optionalString(json, 'url', '$pointer/url'),
        updatedAt: _optionalString(json, 'updatedAt', '$pointer/updatedAt'),
      );
    }
    if (kind == 'user') {
      final mid = _optionalInt(json, 'mid', '$pointer/mid');
      if (mid == null) {
        throw ConfigFormatException('E_SCHEMA', pointer, 'user source 必须提供 mid');
      }
      return AlbumSource(
        kind: kind,
        mid: mid,
        title: _optionalString(json, 'title', '$pointer/title'),
        url: _optionalString(json, 'url', '$pointer/url'),
        updatedAt: _optionalString(json, 'updatedAt', '$pointer/updatedAt'),
      );
    }
    if (kind != 'collection') {
      throw ConfigFormatException('E_SCHEMA', '$pointer/kind', '未知来源类型：$kind');
    }
    final mid = _optionalInt(json, 'mid', '$pointer/mid');
    final seasonId = _optionalInt(json, 'seasonId', '$pointer/seasonId');
    final seriesId = _optionalInt(json, 'seriesId', '$pointer/seriesId');
    if (mid == null || (seasonId == null && seriesId == null)) {
      throw ConfigFormatException('E_SCHEMA', pointer, 'source 必须提供 mid 和 seasonId/seriesId');
    }
    return AlbumSource(
      kind: kind,
      mid: mid,
      seasonId: seasonId,
      seriesId: seriesId,
      title: _optionalString(json, 'title', '$pointer/title'),
      url: _optionalString(json, 'url', '$pointer/url'),
      updatedAt: _optionalString(json, 'updatedAt', '$pointer/updatedAt'),
    );
  }
}

class PlayItem {
  PlayItem({
    required this.id,
    required this.kind,
    required this.title,
    this.displayName,
    this.cover,
    this.localVideo,
    this.durationSeconds,
    this.bvid,
    this.aid,
    this.cid,
    this.epId,
    this.seasonId,
    this.roomId,
    this.upName,
    this.upMid,
    this.publishedAt,
    this.partCount = 1,
  });

  final String id;
  final String kind; // video | bangumi | live
  final String title;
  final String? displayName;
  final String? cover;
  final String? localVideo;
  final int? durationSeconds;
  final String? bvid;
  final int? aid;
  final int? cid;
  final int? epId;
  final int? seasonId;
  final int? roomId;
  final String? upName;
  final int? upMid;
  final String? publishedAt;
  final int partCount;

  String get displayTitle => (displayName != null && displayName!.isNotEmpty) ? displayName! : title;

  bool get isVideo => kind == 'video';

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'kind': kind,
      'title': title,
      if (displayName != null) 'displayName': displayName,
      if (cover != null) 'cover': cover,
      if (localVideo != null) 'localVideo': localVideo,
      if (durationSeconds != null) 'durationSeconds': durationSeconds,
      if (bvid != null) 'bvid': bvid,
      if (aid != null) 'aid': aid,
      if (cid != null) 'cid': cid,
      if (epId != null) 'epId': epId,
      if (seasonId != null) 'seasonId': seasonId,
      if (roomId != null) 'roomId': roomId,
      if (upName != null) 'upName': upName,
      if (upMid != null) 'upMid': upMid,
      if (publishedAt != null) 'publishedAt': publishedAt,
      if (partCount > 1) 'x-pages': partCount,
    };
  }

  String get targetLabel {
    if (bvid != null) return bvid!;
    if (epId != null) return 'ep$epId';
    if (roomId != null) return '房间 $roomId';
    if (aid != null) return 'av$aid';
    return '未绑定';
  }

  factory PlayItem.fromJson(Map<String, dynamic> json, String pointer, {bool strict = true}) {
    _checkKeys(
      json,
      {
        'id',
        'kind',
        'title',
        'displayName',
        'cover',
        'localVideo',
        'durationSeconds',
        'bvid',
        'aid',
        'cid',
        'epId',
        'seasonId',
        'roomId',
        'upName',
        'upMid',
        'publishedAt',
        'addedAt',
        'partCount',
      },
      pointer,
      strict,
    );
    final id = _string(json, 'id', '$pointer/id');
    final kind = _optionalString(json, 'kind', '$pointer/kind') ?? 'video';
    final title = _string(json, 'title', '$pointer/title');
    final bvid = _optionalString(json, 'bvid', '$pointer/bvid');
    final aid = _optionalInt(json, 'aid', '$pointer/aid');
    final epId = _optionalInt(json, 'epId', '$pointer/epId');
    final roomId = _optionalInt(json, 'roomId', '$pointer/roomId');
    final localVideo = _optionalString(json, 'localVideo', '$pointer/localVideo');

    switch (kind) {
      case 'video':
        if (bvid == null && aid == null && localVideo == null) {
          throw ConfigFormatException('E_SCHEMA', pointer, 'video 条目必须提供 bvid / aid / localVideo');
        }
      case 'bangumi':
        if (epId == null) {
          throw ConfigFormatException('E_SCHEMA', pointer, 'bangumi 条目必须提供 epId');
        }
      case 'live':
        if (roomId == null) {
          throw ConfigFormatException('E_SCHEMA', pointer, 'live 条目必须提供 roomId');
        }
      default:
        throw ConfigFormatException('E_SCHEMA', '$pointer/kind', '未知条目类型：$kind');
    }

    return PlayItem(
      id: id,
      kind: kind,
      title: title,
      displayName: _optionalString(json, 'displayName', '$pointer/displayName'),
      cover: _optionalAssetRef(json, 'cover', '$pointer/cover'),
      localVideo: localVideo,
      durationSeconds: _optionalInt(json, 'durationSeconds', '$pointer/durationSeconds'),
      bvid: bvid,
      aid: aid,
      cid: _optionalInt(json, 'cid', '$pointer/cid'),
      epId: epId,
      seasonId: _optionalInt(json, 'seasonId', '$pointer/seasonId'),
      roomId: roomId,
      upName: _optionalString(json, 'upName', '$pointer/upName'),
      upMid: _optionalInt(json, 'upMid', '$pointer/upMid'),
      publishedAt: _optionalString(json, 'publishedAt', '$pointer/publishedAt'),
      partCount: _optionalInt(json, 'x-pages', '$pointer/x-pages') ??
          _optionalInt(json, 'partCount', '$pointer/partCount') ??
          1,
    );
  }
}

class PlaybackSettings {
  PlaybackSettings({
    this.order = 'depthFirst',
    this.repeat = 'off',
    this.shuffle = false,
    this.autoPlayNext = true,
    this.resume = true,
    this.backgroundAudio = false,
  });

  final String order;
  final String repeat;
  final bool shuffle;
  final bool autoPlayNext;
  final bool resume;
  final bool backgroundAudio;

  static final PlaybackSettings fallback = PlaybackSettings();

  factory PlaybackSettings.fromJson(Map<String, dynamic> json, String pointer, {bool strict = true}) {
    _checkKeys(json, {'order', 'repeat', 'shuffle', 'autoPlayNext', 'resume', 'backgroundAudio'}, pointer, strict);
    return PlaybackSettings(
      order: _optionalString(json, 'order', '$pointer/order') ?? 'depthFirst',
      repeat: _optionalString(json, 'repeat', '$pointer/repeat') ?? 'off',
      shuffle: _optionalBool(json, 'shuffle', '$pointer/shuffle') ?? false,
      autoPlayNext: _optionalBool(json, 'autoPlayNext', '$pointer/autoPlayNext') ?? true,
      resume: _optionalBool(json, 'resume', '$pointer/resume') ?? true,
      backgroundAudio: _optionalBool(json, 'backgroundAudio', '$pointer/backgroundAudio') ?? false,
    );
  }
}

class PlayerSettings {
  PlayerSettings({
    this.qualityPreference = 'highest',
    this.defaultQuality = 80,
    this.autoplay = true,
    this.seekStepSeconds = 10,
    this.longPressSpeed = 2.0,
    this.screenOrientation = 'auto',
    this.danmakuEnabled = true,
    this.danmakuOpacity = 0.85,
    this.danmakuFontScale = 1.0,
    this.danmakuSpeed = 1.0,
    this.danmakuDisplayArea = 0.5,
    this.danmakuTypes = const ['scroll', 'top', 'bottom'],
    this.blockKeywords = const [],
  });

  final String qualityPreference;
  final int defaultQuality;
  final bool autoplay;
  final int seekStepSeconds;
  final double longPressSpeed;
  final String screenOrientation;
  final bool danmakuEnabled;
  final double danmakuOpacity;
  final double danmakuFontScale;
  final double danmakuSpeed;
  final double danmakuDisplayArea;
  final List<String> danmakuTypes;
  final List<String> blockKeywords;

  static final PlayerSettings fallback = PlayerSettings();

  factory PlayerSettings.fromJson(Map<String, dynamic> json, String pointer, {bool strict = true}) {
    _checkKeys(
      json,
      {
        'qualityPreference',
        'defaultQuality',
        'autoplay',
        'seekStepSeconds',
        'longPressSpeed',
        'screenOrientation',
        'gestures',
        'danmaku',
      },
      pointer,
      strict,
    );
    final danmaku = json['danmaku'] is Map<String, dynamic>
        ? json['danmaku'] as Map<String, dynamic>
        : const <String, dynamic>{};
    if (json.containsKey('danmaku') && json['danmaku'] is! Map<String, dynamic>) {
      throw ConfigFormatException('E_SCHEMA', '$pointer/danmaku', 'danmaku 必须是对象');
    }
    _checkKeys(
      danmaku,
      {'enabled', 'opacity', 'fontScale', 'speed', 'displayArea', 'types', 'blockKeywords'},
      '$pointer/danmaku',
      strict,
    );
    final types = danmaku['types'];
    final parsedTypes = types is List ? types.map((e) => e.toString()).toList(growable: false) : const ['scroll', 'top', 'bottom'];
    final keywords = danmaku['blockKeywords'];
    final parsedKeywords = keywords is List ? keywords.map((e) => e.toString()).toList(growable: false) : const <String>[];
    return PlayerSettings(
      qualityPreference: _optionalString(json, 'qualityPreference', '$pointer/qualityPreference') ?? 'highest',
      defaultQuality: _optionalInt(json, 'defaultQuality', '$pointer/defaultQuality') ?? 80,
      autoplay: _optionalBool(json, 'autoplay', '$pointer/autoplay') ?? true,
      seekStepSeconds: _optionalInt(json, 'seekStepSeconds', '$pointer/seekStepSeconds') ?? 10,
      longPressSpeed: _optionalDouble(json, 'longPressSpeed', '$pointer/longPressSpeed') ?? 2.0,
      screenOrientation: _optionalString(json, 'screenOrientation', '$pointer/screenOrientation') ?? 'auto',
      danmakuEnabled: _optionalBool(danmaku, 'enabled', '$pointer/danmaku/enabled') ?? true,
      danmakuOpacity: _optionalDouble(danmaku, 'opacity', '$pointer/danmaku/opacity') ?? 0.85,
      danmakuFontScale: _optionalDouble(danmaku, 'fontScale', '$pointer/danmaku/fontScale') ?? 1.0,
      danmakuSpeed: _optionalDouble(danmaku, 'speed', '$pointer/danmaku/speed') ?? 1.0,
      danmakuDisplayArea: _optionalDouble(danmaku, 'displayArea', '$pointer/danmaku/displayArea') ?? 0.5,
      danmakuTypes: parsedTypes,
      blockKeywords: parsedKeywords,
    );
  }
}

class FeatureFlags {
  FeatureFlags({
    this.librarySearch = true,
    this.history = true,
    this.breadcrumb = true,
    this.showUpName = true,
    this.showDuration = true,
  });

  final bool librarySearch;
  final bool history;
  final bool breadcrumb;
  final bool showUpName;
  final bool showDuration;

  static final FeatureFlags fallback = FeatureFlags();

  factory FeatureFlags.fromJson(Map<String, dynamic> json, String pointer, {bool strict = true}) {
    _checkKeys(
      json,
      {'librarySearch', 'history', 'breadcrumb', 'showUpName', 'showDuration'},
      pointer,
      strict,
    );
    return FeatureFlags(
      librarySearch: _optionalBool(json, 'librarySearch', '$pointer/librarySearch') ?? true,
      history: _optionalBool(json, 'history', '$pointer/history') ?? true,
      breadcrumb: _optionalBool(json, 'breadcrumb', '$pointer/breadcrumb') ?? true,
      showUpName: _optionalBool(json, 'showUpName', '$pointer/showUpName') ?? true,
      showDuration: _optionalBool(json, 'showDuration', '$pointer/showDuration') ?? true,
    );
  }
}

class ConfigValidator {
  static const int maxDepth = 6;
  static const int maxNodes = 6000;

  static List<ConfigIssue> validate(LibraryConfig config) {
    final issues = <ConfigIssue>[];
    final seen = <String, String>{};
    var nodes = 0;
    var depthReported = false;
    var nodesReported = false;

    void checkNode(String id, String pointer) {
      final first = seen[id];
      if (first != null) {
        issues.add(ConfigIssue('E_DUP_NODE_ID', '$pointer/id', '节点 id 重复：$id（首次出现于 $first）'));
      } else {
        seen[id] = pointer;
      }
    }

    void walk(Album album, int depth, String pointer) {
      nodes++;
      if (nodes > maxNodes && !nodesReported) {
        nodesReported = true;
        issues.add(ConfigIssue('E_TOO_MANY_NODES', pointer, '节点总数超过上限 $maxNodes'));
      }
      checkNode(album.id, pointer);
      if (depth > maxDepth && !depthReported) {
        depthReported = true;
        issues.add(ConfigIssue('E_TOO_DEEP', pointer, '目录层级超过上限 $maxDepth（当前 $depth）'));
      }
      for (var i = 0; i < album.items.length; i++) {
        nodes++;
        checkNode(album.items[i].id, '$pointer/items/$i');
      }
      for (var i = 0; i < album.albums.length; i++) {
        walk(album.albums[i], depth + 1, '$pointer/albums/$i');
      }
    }

    walk(config.root, 1, r'$.library.root');
    return issues;
  }
}

// ---------------------------------------------------------------------------
// JSON 读取辅助
// ---------------------------------------------------------------------------

void _checkKeys(Map<String, dynamic> json, Set<String> allowed, String pointer, bool strict) {
  if (!strict) return;
  for (final key in json.keys) {
    if (allowed.contains(key) || key.startsWith('x-')) continue;
    throw ConfigFormatException('E_SCHEMA', pointer, '不认识的字段：$key');
  }
}

Map<String, dynamic> _map(Map<String, dynamic> json, String key, String pointer) {
  final value = json[key];
  if (value is Map<String, dynamic>) return value;
  if (value is Map) return Map<String, dynamic>.from(value);
  throw ConfigFormatException('E_SCHEMA', pointer, '$key 必须是对象');
}

String _string(Map<String, dynamic> json, String key, String pointer) {
  final value = json[key];
  if (value is String && value.isNotEmpty) return value;
  throw ConfigFormatException('E_SCHEMA', pointer, '$key 必须是非空字符串');
}

String? _optionalString(Map<String, dynamic> json, String key, String pointer) {
  final value = json[key];
  if (value == null) return null;
  if (value is String) return value;
  throw ConfigFormatException('E_SCHEMA', pointer, '$key 必须是字符串');
}

int? _optionalInt(Map<String, dynamic> json, String key, String pointer) {
  final value = json[key];
  if (value == null) return null;
  if (value is int) return value;
  if (value is num) return value.toInt();
  throw ConfigFormatException('E_SCHEMA', pointer, '$key 必须是整数');
}

double? _optionalDouble(Map<String, dynamic> json, String key, String pointer) {
  final value = json[key];
  if (value == null) return null;
  if (value is num) return value.toDouble();
  throw ConfigFormatException('E_SCHEMA', pointer, '$key 必须是数字');
}

final RegExp _assetRefPattern = RegExp(
  r'^(https://[^\s"<>]+|asset://assets/(?!.*\.\.)[A-Za-z0-9._/-]+)$',
);

String? _optionalAssetRef(Map<String, dynamic> json, String key, String pointer) {
  final value = _optionalString(json, key, pointer);
  if (value == null || value.isEmpty) return value;
  if (!_assetRefPattern.hasMatch(value)) {
    throw ConfigFormatException('E_SCHEMA', pointer, '$key 必须是 https 或 asset://assets/ 资源引用');
  }
  return value;
}

bool? _optionalBool(Map<String, dynamic> json, String key, String pointer) {
  final value = json[key];
  if (value == null) return null;
  if (value is bool) return value;
  throw ConfigFormatException('E_SCHEMA', pointer, '$key 必须是布尔值');
}
