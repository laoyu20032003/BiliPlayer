/// WBI 签名：与 Python 端逐字节一致，测试向量见 shared/contract/wbi-vectors.json。
library;

import 'dart:convert';

import 'package:crypto/crypto.dart';

class SignedQuery {
  const SignedQuery({required this.query, required this.wRid, required this.mixinKey});

  final String query;
  final String wRid;
  final String mixinKey;

  String get fullQuery => '$query&w_rid=$wRid';
}

class WbiSigner {
  static const List<int> mixinKeyEncTab = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49,
    33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40,
    61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11,
    36, 20, 34, 44, 52,
  ];

  static const String _filteredChars = "!'()*";

  static String mixinKey(String imgKey, String subKey) {
    final origin = '$imgKey$subKey';
    final buffer = StringBuffer();
    for (final index in mixinKeyEncTab) {
      buffer.write(origin[index]);
    }
    return buffer.toString().substring(0, 32);
  }

  /// [params] 不含 wts；[wts] 仅测试时固定，运行时传 null 使用当前秒。
  static SignedQuery sign(
    Map<String, dynamic> params, {
    required String imgKey,
    required String subKey,
    int? wts,
  }) {
    final mixed = mixinKey(imgKey, subKey);
    final all = <String, String>{};
    params.forEach((key, value) {
      if (value != null) all[key] = value.toString();
    });
    all['wts'] = (wts ?? DateTime.now().millisecondsSinceEpoch ~/ 1000).toString();

    final keys = all.keys.toList()..sort();
    final parts = <String>[];
    for (final key in keys) {
      final value = all[key]!.replaceAll(RegExp(r"[!'()*]"), '');
      parts.add('${Uri.encodeQueryComponent(key)}=${Uri.encodeQueryComponent(value)}');
    }
    final query = parts.join('&');
    final digest = md5.convert(utf8.encode('$query$mixed')).toString();
    return SignedQuery(query: query, wRid: digest, mixinKey: mixed);
  }

  /// 从 nav 返回的 wbi_img URL 中取文件名（不含扩展名）。
  static String keyFromUrl(String url) {
    final name = url.split('/').last;
    final dot = name.lastIndexOf('.');
    return dot > 0 ? name.substring(0, dot) : name;
  }

  static bool isFilteredChar(String char) => _filteredChars.contains(char);
}
