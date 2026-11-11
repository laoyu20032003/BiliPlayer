import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'models/config.dart';
import 'state/app_state.dart';
import 'ui/library_page.dart';
import 'ui/theme.dart';

class BiliPlayerApp extends ConsumerWidget {
  const BiliPlayerApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final configAsync = ref.watch(configProvider);
    final branding = configAsync.valueOrNull?.config.branding ?? Branding.fallback;
    final rootTitle = configAsync.valueOrNull?.config.root.displayTitle ?? 'BiliPlayer';
    return MaterialApp(
      title: rootTitle,
      debugShowCheckedModeBanner: false,
      theme: buildAppTheme(branding),
      home: configAsync.when(
        data: (loaded) => LibraryPage(config: loaded.config),
        loading: () => const _SplashPage(),
        error: (error, stack) => _ConfigErrorPage(error: error),
      ),
    );
  }
}

class _SplashPage extends StatelessWidget {
  const _SplashPage();

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 72,
              height: 72,
              decoration: BoxDecoration(
                color: theme.colorScheme.primary,
                borderRadius: BorderRadius.circular(20),
              ),
              child: Icon(Icons.video_library_outlined, color: theme.colorScheme.onPrimary, size: 36),
            ),
            const SizedBox(height: 16),
            Text('BiliPlayer', style: theme.textTheme.titleLarge),
            const SizedBox(height: 20),
            const SizedBox(
              width: 20,
              height: 20,
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
          ],
        ),
      ),
    );
  }
}

class _ConfigErrorPage extends ConsumerWidget {
  const _ConfigErrorPage({required this.error});

  final Object error;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final theme = Theme.of(context);
    final message = error is ConfigFormatException
        ? (error as ConfigFormatException).toString()
        : error.toString();
    return Scaffold(
      appBar: AppBar(title: const Text('配置加载失败')),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.error_outline, size: 40, color: theme.colorScheme.error),
              const SizedBox(height: 12),
              Text(
                '内置配置文件无法解析，请检查 assets/config.json。',
                textAlign: TextAlign.center,
                style: theme.textTheme.bodyMedium,
              ),
              const SizedBox(height: 12),
              SelectableText(
                message,
                textAlign: TextAlign.center,
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(height: 20),
              FilledButton(
                onPressed: () => ref.invalidate(configProvider),
                child: const Text('重试'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
