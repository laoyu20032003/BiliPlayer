import 'dart:convert';
import 'dart:io';

import 'package:biliplayer/models/config.dart';
import 'package:flutter_test/flutter_test.dart';

import 'test_utils.dart';

void main() {
  final shared = sharedDirectory();

  test('与 Python 校验器共享同一批契约用例', () {
    final casesFile = File('${shared.path}/fixtures/cases.json');
    final payload = jsonDecode(casesFile.readAsStringSync()) as Map<String, dynamic>;
    final cases = payload['cases'] as List<dynamic>;
    expect(cases, isNotEmpty);

    for (final raw in cases) {
      final testCase = raw as Map<String, dynamic>;
      final path = '${shared.path}/fixtures/${testCase['path']}';
      final source = File(path).readAsStringSync();
      final expectedValid = testCase['valid'] as bool;
      final expectedRule = testCase['rule'] as String?;

      var valid = true;
      String? code;
      try {
        final config = LibraryConfig.decode(source);
        final issues = ConfigValidator.validate(config);
        if (issues.isNotEmpty) {
          valid = false;
          code = issues.first.code;
        }
      } on ConfigFormatException catch (e) {
        valid = false;
        code = e.code;
      }

      expect(valid, expectedValid, reason: '${testCase['path']} 的 valid 判定不一致');
      if (!valid && expectedRule != null) {
        expect(code, expectedRule, reason: '${testCase['path']} 的错误码不一致');
      }
    }
  });

  test('内置配置通过校验', () {
    final source = File('assets/config.json').readAsStringSync();
    final config = LibraryConfig.decode(source);
    expect(ConfigValidator.validate(config), isEmpty);
  });
}
