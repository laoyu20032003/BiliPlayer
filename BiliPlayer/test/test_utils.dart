import 'dart:io';

Directory sharedDirectory() {
  final candidates = <Directory>[
    Directory('../shared'),
    Directory('shared'),
    Directory('../../shared'),
  ];
  for (final candidate in candidates) {
    if (candidate.existsSync()) return candidate;
  }
  throw StateError('找不到 shared/ 目录，请在仓库内运行 flutter test');
}
