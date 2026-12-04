/// B 站只读接口：扫码登录、用户信息、稿件信息。
///
/// 只实现骨架需要的三个接口；WBI 签名已就绪，播放取流在 M3 接入。
library;

import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

import 'wbi.dart';

const String kUserAgent =
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36';

const Map<String, String> kBrowserHeaders = {
  'User-Agent': kUserAgent,
  'Referer': 'https://www.bilibili.com/',
  'Origin': 'https://www.bilibili.com',
  'Accept': 'application/json, text/plain, */*',
  'Accept-Language': 'zh-CN,zh;q=0.9',
};

class BiliException implements Exception {
  BiliException(this.message, {this.code});

  final String message;
  final int? code;

  @override
  String toString() => 'BiliException($code): $message';
}

class QrSession {
  const QrSession({required this.url, required this.key});

  final String url;
  final String key;
}

enum QrPollStatus { waiting, scanned, confirmed, expired }

class QrPollResult {
  const QrPollResult({required this.status, this.cookies, this.message});

  final QrPollStatus status;
  final Map<String, String>? cookies;
  final String? message;
}

class BiliProfile {
  const BiliProfile({
    required this.mid,
    required this.uname,
    this.face,
    this.vipStatus = 0,
    this.level = 0,
  });

  final int mid;
  final String uname;
  final String? face;
  final int vipStatus;
  final int level;
}

class WbiKeys {
  const WbiKeys({required this.imgKey, required this.subKey});

  final String imgKey;
  final String subKey;
}

class PlaySource {
  const PlaySource({
    required this.videoUrl,
    required this.audioUrl,
    required this.quality,
    required this.availableQualities,
    this.backupVideoUrl,
  });

  final String videoUrl;
  final String? audioUrl;
  final int quality;
  final List<int> availableQualities;
  final String? backupVideoUrl;
}

class VideoInfo {
  const VideoInfo({
    required this.bvid,
    required this.aid,
    required this.cid,
    required this.title,
    this.cover,
    this.durationSeconds,
    this.upName,
    this.upMid,
    this.publishedAt,
  });

  final String bvid;
  final int aid;
  final int cid;
  final String title;
  final String? cover;
  final int? durationSeconds;
  final String? upName;
  final int? upMid;
  final String? publishedAt;
}

class CollectionEntry {
  const CollectionEntry({
    required this.bvid,
    required this.aid,
    required this.title,
    this.cid,
    this.cover,
    this.durationSeconds,
    this.upName,
    this.upMid,
    this.publishedAt,
    this.partCount = 1,
  });

  final String bvid;
  final int aid;
  final String title;
  final int? cid;
  final String? cover;
  final int? durationSeconds;
  final String? upName;
  final int? upMid;
  final String? publishedAt;
  final int partCount;
}

class VideoPart {
  const VideoPart({required this.cid, required this.title, this.durationSeconds});

  final int cid;
  final String title;
  final int? durationSeconds;
}

class UserVideosPage {
  const UserVideosPage({
    required this.items,
    required this.total,
    required this.page,
    required this.pageSize,
  });

  final List<CollectionEntry> items;
  final int total;
  final int page;
  final int pageSize;

  int get totalPages => pageSize > 0 ? (total + pageSize - 1) ~/ pageSize : 0;
}

class BiliApi {
  BiliApi({Dio? dio})
      : _dio = dio ??
            Dio(
              BaseOptions(
                connectTimeout: const Duration(seconds: 10),
                receiveTimeout: const Duration(seconds: 15),
                headers: kBrowserHeaders,
                validateStatus: (status) => status != null && status < 500,
              ),
            );

  final Dio _dio;

  /// 申请登录二维码。
  Future<QrSession> requestQr() async {
    final fingerprint = await _fingerprintCookies();
    final data = await _get(
      'https://passport.bilibili.com/x/passport-login/web/qrcode/generate',
      query: {'source': 'main-fe'},
      cookies: fingerprint,
    );
    final map = _asMap(data);
    final url = map['url']?.toString() ?? '';
    final key = map['qrcode_key']?.toString() ?? '';
    if (url.isEmpty || key.isEmpty) {
      throw BiliException('二维码申请失败：响应缺少 url/qrcode_key');
    }
    return QrSession(url: url, key: key);
  }

  /// 获取 buvid3/buvid4 风控 Cookie，避免二维码申请被风控拒绝。
  Future<Map<String, String>> _fingerprintCookies() async {
    try {
      final response = await _dio.get<dynamic>(
        'https://api.bilibili.com/x/frontend/finger/spi',
      );
      final body = response.data;
      final data = (body is Map) ? Map<String, dynamic>.from(body) : <String, dynamic>{};
      final inner = (data['data'] is Map)
          ? Map<String, dynamic>.from(data['data'] as Map)
          : <String, dynamic>{};
      final now = (DateTime.now().millisecondsSinceEpoch ~/ 1000).toString();
      return {
        'buvid3': inner['b_3']?.toString() ?? '',
        'buvid4': inner['b_4']?.toString() ?? '',
        'b_nut': now,
        'b_lsid': '${_randomHex(32).toUpperCase()}$now',
        '_uuid': _randomHex(16).toUpperCase(),
      };
    } catch (_) {
      return const {};
    }
  }

  String _randomHex(int length) {
    const chars = '0123456789abcdef';
    final rand = Random();
    return List.generate(length, (_) => chars[rand.nextInt(chars.length)]).join();
  }

  /// 轮询扫码状态；成功时返回从回调 URL 解析出的 Cookie。
  Future<QrPollResult> pollQr(String qrcodeKey) async {
    final data = await _get(
      'https://passport.bilibili.com/x/passport-login/web/qrcode/poll',
      query: {'qrcode_key': qrcodeKey, 'source': 'main-fe'},
    );
    final map = _asMap(data);
    final code = _asInt(map['code']) ?? -1;
    switch (code) {
      case 0:
        final callback = map['url']?.toString() ?? '';
        final cookies = await resolveLoginCookies(callback);
        return QrPollResult(status: QrPollStatus.confirmed, cookies: cookies);
      case 86090:
        return const QrPollResult(status: QrPollStatus.scanned, message: '已扫码，请在手机上确认');
      case 86038:
        return const QrPollResult(status: QrPollStatus.expired, message: '二维码已失效');
      case 86101:
      default:
        return const QrPollResult(status: QrPollStatus.waiting);
    }
  }

  /// 登录成功后的回调 URL 现在只带 `ticket`，需要访问它、跟随跳转并收集
  /// 各跳的 Set-Cookie，才能拿到 SESSDATA/bili_jct 等凭据。
  Future<Map<String, String>> resolveLoginCookies(String callbackUrl) async {
    final direct = parseCookies(callbackUrl);
    if (direct.isNotEmpty) return direct;
    if (callbackUrl.isEmpty) return const {};
    final client = HttpClient();
    try {
      var uri = Uri.parse(callbackUrl);
      final cookies = <String, String>{};
      for (var hop = 0; hop < 6; hop++) {
        final request = await client.getUrl(uri);
        request.followRedirects = false;
        request.headers.set(HttpHeaders.userAgentHeader, kUserAgent);
        request.headers.set(HttpHeaders.refererHeader, 'https://www.bilibili.com/');
        final response = await request.close();
        for (final cookie in response.cookies) {
          if (cookie.value.isNotEmpty) {
            cookies.putIfAbsent(cookie.name, () => cookie.value);
          }
        }
        final location = response.headers.value(HttpHeaders.locationHeader);
        final redirect = response.isRedirect && location != null;
        await response.drain<void>();
        if (!redirect) break;
        uri = uri.resolve(location);
      }
      final selected = {
        for (final entry in cookies.entries)
          if (kLoginCookieNames.contains(entry.key)) entry.key: entry.value,
      };
      debugPrint('[auth] login cookies: ${selected.keys.join(",")}');
      return selected;
    } on Exception {
      return const {};
    } finally {
      client.close(force: true);
    }
  }

  /// 用 Cookie 校验登录态并取用户信息。
  Future<BiliProfile> fetchProfile(Map<String, String> cookies) async {
    final data = await _get(
      'https://api.bilibili.com/x/web-interface/nav',
      cookies: cookies,
    );
    final map = _asMap(data);
    if (map['isLogin'] != true) {
      throw BiliException('登录态无效', code: -101);
    }
    return BiliProfile(
      mid: _asInt(map['mid']) ?? 0,
      uname: map['uname']?.toString() ?? '',
      face: map['face']?.toString(),
      vipStatus: _asInt(map['vipStatus']) ?? 0,
      level: _asInt((map['level_info'] as Map?)?['current_level']) ?? 0,
    );
  }

  /// 用 BV 号/AV 号取稿件信息；未登录也可用。
  Future<VideoInfo> fetchVideo(String id, {Map<String, String>? cookies}) async {
    final normalized = id.trim();
    final query = <String, dynamic>{};
    if (RegExp(r'^BV[0-9A-Za-z]{10}$').hasMatch(normalized)) {
      query['bvid'] = normalized;
    } else if (RegExp(r'^(av)?\d+$', caseSensitive: false).hasMatch(normalized)) {
      query['aid'] = normalized.toLowerCase().replaceFirst('av', '');
    } else {
      throw BiliException('无法识别的视频 ID：$id');
    }
    final data = await _get(
      'https://api.bilibili.com/x/web-interface/view',
      query: query,
      cookies: cookies,
    );
    final map = _asMap(data);
    final pages = map['pages'];
    final firstPage = pages is List && pages.isNotEmpty ? pages.first as Map : null;
    return VideoInfo(
      bvid: map['bvid']?.toString() ?? '',
      aid: _asInt(map['aid']) ?? 0,
      cid: _asInt(firstPage?['cid']) ?? _asInt(map['cid']) ?? 0,
      title: map['title']?.toString() ?? '',
      cover: map['pic']?.toString(),
      durationSeconds: _asInt(map['duration']),
      upName: (map['owner'] as Map?)?['name']?.toString(),
      upMid: _asInt((map['owner'] as Map?)?['mid']),
      publishedAt: _asInt(map['pubdate']) == null
          ? null
          : DateTime.fromMillisecondsSinceEpoch((_asInt(map['pubdate']) ?? 0) * 1000, isUtc: true)
              .toIso8601String(),
    );
  }

  /// 取频道合集 / 视频列表（系列）当前的分集列表（不含分 P 详情）。
  /// [seasonId] 非空走合集接口，[seriesId] 非空走系列接口。
  Future<List<CollectionEntry>> fetchCollectionEntries({
    required int mid,
    int? seasonId,
    int? seriesId,
    Map<String, String>? cookies,
    int maxItems = 5000,
  }) async {
    final isSeries = seriesId != null;
    final url = isSeries
        ? 'https://api.bilibili.com/x/series/archives'
        : 'https://api.bilibili.com/x/polymer/web-space/seasons_archives_list';
    final entries = <CollectionEntry>[];
    final seen = <String>{};
    var page = 1;
    var total = 0;

    while (entries.length < maxItems) {
      final query = <String, dynamic>{
        'mid': mid,
      };
      if (isSeries) {
        query['series_id'] = seriesId;
        query['pn'] = page;
        query['ps'] = 100;
      } else {
        query['season_id'] = seasonId;
        query['sort_reverse'] = 'false';
        query['page_num'] = page;
        query['page_size'] = 100;
      }
      final data = await _get(url, query: query, cookies: cookies);
      final map = _asMap(data);
      final meta = _asMap(map['meta'] ?? const <String, dynamic>{});
      final pageInfo = _asMap(map['page'] ?? const <String, dynamic>{});
      total = _asInt(pageInfo['total']) ?? _asInt(meta['total']) ?? total;
      final archives = map['archives'];
      if (archives is! List) break;

      for (final raw in archives) {
        if (entries.length >= maxItems) break;
        final archive = _asMap(raw);
        final bvid = archive['bvid']?.toString() ?? '';
        if (bvid.isEmpty || !seen.add(bvid)) continue;
        final cover = archive['pic']?.toString();
        final pubdate = _asInt(archive['pubdate']);
        entries.add(
          CollectionEntry(
            bvid: bvid,
            aid: _asInt(archive['aid']) ?? 0,
            title: archive['title']?.toString() ?? '',
            cover: cover != null && cover.startsWith('http://')
                ? 'https://${cover.substring(7)}'
                : cover,
            durationSeconds: _asInt(archive['duration']),
            upName: isSeries ? null : meta['name']?.toString(),
            upMid: _asInt(archive['upMid']) ?? (isSeries ? null : _asInt(meta['mid'])),
            publishedAt: pubdate == null
                ? null
                : DateTime.fromMillisecondsSinceEpoch(pubdate * 1000, isUtc: true)
                    .toIso8601String(),
          ),
        );
      }
      if (archives.isEmpty || (total > 0 && entries.length >= total)) break;
      page += 1;
    }

    // 用 view 接口一次性取分 P 数量，标记多 P（视频组）条目，前端据此显示 ">"。
    if (entries.isNotEmpty) {
      final partCounts = await _collectionPartCounts(entries.first.bvid, cookies);
      if (partCounts.isNotEmpty) {
        for (var i = 0; i < entries.length; i++) {
          final count = partCounts[entries[i].bvid];
          if (count == null || count <= 1) continue;
          final e = entries[i];
          entries[i] = CollectionEntry(
            bvid: e.bvid,
            aid: e.aid,
            title: e.title,
            cover: e.cover,
            durationSeconds: e.durationSeconds,
            upName: e.upName,
            upMid: e.upMid,
            publishedAt: e.publishedAt,
            partCount: count,
          );
        }
      }
    }
    return entries;
  }

  Future<Map<String, int>> _collectionPartCounts(
    String bvid,
    Map<String, String>? cookies,
  ) async {
    try {
      final data = await _get(
        'https://api.bilibili.com/x/web-interface/view',
        query: {'bvid': bvid},
        cookies: cookies,
      );
      final map = _asMap(data);
      final ugc = _asMap(map['ugc_season']);
      final sections = ugc['sections'];
      if (sections is! List) return const {};
      final result = <String, int>{};
      for (final sec in sections) {
        if (sec is! Map) continue;
        final episodes = sec['episodes'];
        if (episodes is! List) continue;
        for (final ep in episodes) {
          if (ep is! Map) continue;
          final b = ep['bvid']?.toString() ?? '';
          final pages = ep['pages'];
          if (b.isNotEmpty && pages is List) {
            result[b] = pages.length;
          }
        }
      }
      return result;
    } catch (_) {
      return const {};
    }
  }

  /// 取一个视频的全部分 P（含 cid / 标题 / 时长），用于「视频组」展开。
  Future<List<VideoPart>> fetchVideoParts(String id, {Map<String, String>? cookies}) async {
    final normalized = id.trim();
    final query = <String, dynamic>{};
    if (RegExp(r'^BV[0-9A-Za-z]{10}$').hasMatch(normalized)) {
      query['bvid'] = normalized;
    } else if (RegExp(r'^(av)?\d+$', caseSensitive: false).hasMatch(normalized)) {
      query['aid'] = normalized.toLowerCase().replaceFirst('av', '');
    } else {
      throw BiliException('无法识别的视频 ID：$id');
    }
    final data = await _get(
      'https://api.bilibili.com/x/web-interface/view',
      query: query,
      cookies: cookies,
    );
    final map = _asMap(data);
    final pages = map['pages'];
    if (pages is! List) return const [];
    final result = <VideoPart>[];
    for (var i = 0; i < pages.length; i++) {
      final page = pages[i];
      if (page is! Map) continue;
      final part = page['part']?.toString() ?? '';
      final cid = _asInt(page['cid']) ?? 0;
      if (cid <= 0) continue;
      final title = part.isNotEmpty ? part : 'P${i + 1}';
      result.add(
        VideoPart(
          cid: cid,
          title: title,
          durationSeconds: _asInt(page['duration']),
        ),
      );
    }
    return result;
  }

  /// 取一个「视频组」的全部分 P，作为合集条目（同一 bvid、不同 cid）。
  Future<List<CollectionEntry>> fetchVideoGroupEntries(
    String bvid, {
    Map<String, String>? cookies,
  }) async {
    final parts = await fetchVideoParts(bvid, cookies: cookies);
    return [
      for (final part in parts)
        CollectionEntry(
          bvid: bvid,
          aid: 0,
          title: part.title,
          cid: part.cid,
          durationSeconds: part.durationSeconds,
        ),
    ];
  }

  Future<dynamic> _get(
    String url, {
    Map<String, dynamic>? query,
    Map<String, String>? cookies,
  }) async {
    final envelope = await _getEnvelope(url, query: query, cookies: cookies);
    final code = _asInt(envelope['code']) ?? -1;
    if (code != 0) {
      throw BiliException(envelope['message']?.toString() ?? '请求失败', code: code);
    }
    return envelope['data'];
  }

  Future<Map<String, dynamic>> _getEnvelope(
    String url, {
    Map<String, dynamic>? query,
    Map<String, String>? cookies,
  }) async {
    try {
      final response = await _dio.get<dynamic>(
        url,
        queryParameters: query,
        options: Options(
          headers: {
            if (cookies != null && cookies.isNotEmpty) 'Cookie': encodeCookieHeader(cookies),
          },
        ),
      );
      final body = response.data;
      if (body is Map<String, dynamic>) return body;
      if (body is String) return jsonDecode(body) as Map<String, dynamic>;
      throw BiliException('响应格式异常');
    } on DioException catch (e) {
      throw BiliException('网络错误：${e.type.name}');
    }
  }

  /// WBI key 在 nav 的 data 里；未登录时 envelope.code=-101，但 data 仍可用。
  Future<WbiKeys> fetchWbiKeys({Map<String, String>? cookies}) async {
    final envelope = await _getEnvelope(
      'https://api.bilibili.com/x/web-interface/nav',
      cookies: cookies,
    );
    final data = envelope['data'];
    if (data is! Map) {
      throw BiliException('nav 缺少 WBI 信息', code: _asInt(envelope['code']));
    }
    final wbi = data['wbi_img'];
    if (wbi is! Map) {
      throw BiliException('nav 缺少 wbi_img', code: _asInt(envelope['code']));
    }
    final img = WbiSigner.keyFromUrl(wbi['img_url']?.toString() ?? '');
    final sub = WbiSigner.keyFromUrl(wbi['sub_url']?.toString() ?? '');
    if (img.isEmpty || sub.isEmpty) {
      throw BiliException('WBI key 为空');
    }
    return WbiKeys(imgKey: img, subKey: sub);
  }

  /// 取用户全部投稿视频（分页）。
  Future<UserVideosPage> fetchUserVideos({
    required int mid,
    int page = 1,
    int pageSize = 40,
    Map<String, String>? cookies,
  }) async {
    final keys = await fetchWbiKeys(cookies: cookies);
    final params = <String, dynamic>{
      'mid': mid,
      'ps': pageSize,
      'pn': page,
      'order': 'pubdate',
    };
    final signed = WbiSigner.sign(params, imgKey: keys.imgKey, subKey: keys.subKey);

    // arc/search 需要空间 Referer + 风控 Cookie（buvid3/buvid4），否则 -412。
    final finger = await _fingerprintCookies();
    final merged = <String, String>{...finger, ...?cookies};
    final response = await _dio.get<dynamic>(
      'https://api.bilibili.com/x/space/wbi/arc/search?${signed.fullQuery}',
      options: Options(
        headers: {
          ...kBrowserHeaders,
          'Referer': 'https://space.bilibili.com/',
          if (merged.isNotEmpty) 'Cookie': encodeCookieHeader(merged),
        },
      ),
    );
    final body = response.data;
    if (body is! Map) throw BiliException('响应格式异常');
    final code = _asInt(body['code']) ?? -1;
    if (code != 0) {
      throw BiliException(body['message']?.toString() ?? '请求失败', code: code);
    }
    final root = _asMap(body['data']);
    final list = _asMap(root['list'] ?? const <String, dynamic>{});
    final vlist = (list['vlist'] as List?) ?? const [];
    final items = <CollectionEntry>[];
    final seen = <String>{};
    for (final raw in vlist.whereType<Map>()) {
      final bvid = raw['bvid']?.toString() ?? '';
      if (bvid.isEmpty || !seen.add(bvid)) continue;
      final cover = raw['pic']?.toString();
      items.add(
        CollectionEntry(
          bvid: bvid,
          aid: _asInt(raw['aid']) ?? 0,
          title: raw['title']?.toString() ?? '',
          cover: cover != null && cover.startsWith('http://')
              ? 'https://${cover.substring(7)}'
              : cover,
          durationSeconds: _asInt(raw['duration']) ?? _asInt(raw['length']),
          upName: raw['author']?.toString(),
          upMid: mid,
        ),
      );
    }
    final pageInfo = _asMap(root['page'] ?? const <String, dynamic>{});
    final total = _asInt(pageInfo['count']) ?? 0;
    return UserVideosPage(items: items, total: total, page: page, pageSize: pageSize);
  }

  /// 取 DASH 播放地址：优先 AVC，清晰度不超过 qn。
  Future<PlaySource> fetchPlaySource({
    String? bvid,
    int? aid,
    required int cid,
    required int qn,
    Map<String, String>? cookies,
  }) async {
    if (bvid == null && aid == null) {
      throw BiliException('缺少 bvid/aid');
    }
    final keys = await fetchWbiKeys(cookies: cookies);
    final params = <String, dynamic>{
      if (bvid != null) 'bvid': bvid,
      if (aid != null) 'aid': aid,
      'cid': cid,
      'qn': qn,
      'fnval': 4048,
      'fourk': 1,
    };
    final signed = WbiSigner.sign(params, imgKey: keys.imgKey, subKey: keys.subKey);
    final data = await _get(
      'https://api.bilibili.com/x/player/wbi/playurl?${signed.fullQuery}',
      cookies: cookies,
    );
    if (data is! Map) throw BiliException('playurl 响应异常');
    final dash = data['dash'];
    if (dash is! Map) throw BiliException('该稿件没有 DASH 流（可能需要登录）');

    final rawVideos = (dash['video'] as List?) ?? const [];
    final videos = rawVideos.whereType<Map>().toList(growable: false);
    final rawAudios = (dash['audio'] as List?) ?? const [];
    final audios = rawAudios.whereType<Map>().toList(growable: false);
    if (videos.isEmpty) throw BiliException('没有可用的视频轨');

    Map? chosen;
    for (final codec in const [7, 12, 13]) {
      final candidates = videos
          .where((v) => _asInt(v['codecid']) == codec && (_asInt(v['id']) ?? 0) <= qn)
          .toList()
        ..sort((a, b) => (_asInt(b['id']) ?? 0).compareTo(_asInt(a['id']) ?? 0));
      if (candidates.isNotEmpty) {
        chosen = candidates.first;
        break;
      }
    }
    chosen ??= videos.first;

    Map? audio;
    for (final candidate in audios) {
      if (audio == null ||
          (_asInt(candidate['bandwidth']) ?? 0) > (_asInt(audio['bandwidth']) ?? 0)) {
        audio = candidate;
      }
    }

    final videoUrl = (chosen['baseUrl'] ?? chosen['base_url'])?.toString();
    if (videoUrl == null || videoUrl.isEmpty) throw BiliException('视频轨地址为空');
    final audioUrl = audio == null ? null : (audio['baseUrl'] ?? audio['base_url'])?.toString();
    final backups = (chosen['backupUrl'] ?? chosen['backup_url']) as List?;
    final qualities = ((data['accept_quality'] as List?) ?? const [])
        .map((value) => _asInt(value) ?? 0)
        .where((value) => value > 0)
        .toList(growable: false);

    return PlaySource(
      videoUrl: videoUrl,
      audioUrl: audioUrl,
      quality: _asInt(data['quality']) ?? qn,
      availableQualities: qualities,
      backupVideoUrl: backups != null && backups.isNotEmpty ? backups.first.toString() : null,
    );
  }

  static Map<String, dynamic> _asMap(dynamic value) {
    if (value is Map<String, dynamic>) return value;
    if (value is Map) return Map<String, dynamic>.from(value);
    throw BiliException('响应 data 不是对象');
  }

  static int? _asInt(dynamic value) {
    if (value is int) return value;
    if (value is num) return value.toInt();
    if (value is String) return int.tryParse(value);
    return null;
  }
}

/// 从扫码回调 URL 的 query 中提取 Cookie。
/// 只保留登录相关键，忽略 gourl 等参数。
const Set<String> kLoginCookieNames = {
  'SESSDATA',
  'bili_jct',
  'DedeUserID',
  'DedeUserID__ckMd5',
  'sid',
  'buvid3',
  'buvid4',
  'b_nut',
};

Map<String, String> parseCookies(String callbackUrl) {
  if (callbackUrl.isEmpty) return const {};
  const allowed = kLoginCookieNames;
  var query = '';
  final question = callbackUrl.indexOf('?');
  final hash = callbackUrl.indexOf('#');
  if (question >= 0) {
    final end = hash > question ? hash : callbackUrl.length;
    query = callbackUrl.substring(question + 1, end);
  } else if (hash >= 0) {
    query = callbackUrl.substring(hash + 1);
  } else {
    query = callbackUrl;
  }
  final result = <String, String>{};
  for (final part in query.split(RegExp(r'[&;]'))) {
    final eq = part.indexOf('=');
    if (eq <= 0) continue;
    final String key;
    final String value;
    try {
      key = Uri.decodeComponent(part.substring(0, eq)).trim();
      value = Uri.decodeComponent(part.substring(eq + 1));
    } on ArgumentError {
      continue;
    }
    if (allowed.contains(key)) result[key] = value;
  }
  return result;
}

String encodeCookieHeader(Map<String, String> cookies) =>
    cookies.entries.map((e) => '${e.key}=${e.value}').join('; ');
