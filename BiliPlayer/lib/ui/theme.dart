import 'package:flutter/material.dart';

import '../models/config.dart';

Color parseHexColor(String value, {Color fallback = const Color(0xFFFB7299)}) {
  final hex = value.replaceFirst('#', '');
  if (hex.length == 6) {
    final parsed = int.tryParse(hex, radix: 16);
    if (parsed != null) return Color(0xFF000000 | parsed);
  }
  if (hex.length == 8) {
    final parsed = int.tryParse(hex, radix: 16);
    if (parsed != null) return Color(parsed);
  }
  return fallback;
}

ThemeData buildAppTheme(Branding branding) {
  final brightness =
      branding.themeMode == 'light' ? Brightness.light : Brightness.dark;
  final accent = parseHexColor(branding.accentColor);
  final background = parseHexColor(
    branding.backgroundColor,
    fallback: brightness == Brightness.dark
        ? const Color(0xFF121212)
        : const Color(0xFFF7F7F7),
  );
  final scheme = ColorScheme.fromSeed(
    seedColor: accent,
    brightness: brightness,
  ).copyWith(primary: accent, surface: background);

  return ThemeData(
    useMaterial3: true,
    brightness: brightness,
    colorScheme: scheme,
    scaffoldBackgroundColor: background,
    appBarTheme: AppBarTheme(
      backgroundColor: background,
      foregroundColor: scheme.onSurface,
      elevation: 0,
      centerTitle: false,
    ),
    cardTheme: CardTheme(
      clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(branding.cornerRadius),
      ),
    ),
    snackBarTheme: const SnackBarThemeData(behavior: SnackBarBehavior.floating),
  );
}
