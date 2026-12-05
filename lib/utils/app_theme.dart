import 'package:flutter/material.dart';
import 'package:kazumi/utils/constants.dart';

/// 影视风品牌主题的唯一构建入口。
/// app_widget 与「外观设置」页都调用它，避免换色 / 切字体后整套组件主题
/// 回落成 Material 默认样式。
const Color kBrandThemeColor = Color(0xFF0083FF);
const Color kAccentCyan = Color(0xFF31C8FB);
const Color kDarkBackground = Color(0xFF121212);
const Color kLightBackground = Color(0xFFFFFFFF);

ThemeData buildAppTheme({
  required Brightness brightness,
  required String? fontFamily,
  Color? color,
  ColorScheme? colorScheme,
}) {
  final bool dark = brightness == Brightness.dark;
  // 参考皮肤实测：浅色纯白底 + 顶部约 25% 淡蓝光晕；深色 #121212。
  final Color background = dark ? kDarkBackground : kLightBackground;
  final Color surface = dark ? const Color(0xFF1C1F26) : kLightBackground;
  const Color muted = Color(0xFF878992);
  final Color onSurface = dark ? Colors.white : const Color(0xFF101418);
  final Color brand = color ?? kBrandThemeColor;

  // 一律覆盖 primaryContainer / surfaceContainer，避免 menu.dart 的
  // _outlet 把整页铺成 Material 默认的大片蓝紫，破坏影视风纯色底。
  final scheme = (colorScheme ??
          ColorScheme.fromSeed(seedColor: brand, brightness: brightness))
      .copyWith(
    primary: brand,
    onPrimary: Colors.white,
    secondary: kAccentCyan,
    surface: surface,
    onSurface: onSurface,
    primaryContainer:
        dark ? const Color(0xFF1E2630) : const Color(0xFFF0F5FF),
    onPrimaryContainer: onSurface,
    surfaceContainer: background,
    surfaceContainerHigh: surface,
  );

  return ThemeData(
    useMaterial3: true,
    scaffoldBackgroundColor: background,
    canvasColor: background,
    fontFamily: fontFamily,
    brightness: brightness,
    colorSchemeSeed: brand,
    colorScheme: scheme,
    progressIndicatorTheme: progressIndicatorTheme2024,
    sliderTheme: sliderTheme2024,
    pageTransitionsTheme: pageTransitionsTheme2024,
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: background,
      surfaceTintColor: Colors.transparent,
      indicatorColor: const Color(0x330083FF),
      elevation: 0,
      height: 64,
      iconTheme: WidgetStateProperty.resolveWith<IconThemeData?>(
        (Set<WidgetState> states) => IconThemeData(
          color: states.contains(WidgetState.selected)
              ? kAccentCyan
              : muted,
          size: 24,
        ),
      ),
      labelTextStyle: WidgetStateProperty.resolveWith<TextStyle?>(
        (Set<WidgetState> states) => TextStyle(
          color: states.contains(WidgetState.selected) ? brand : muted,
          fontSize: 12,
          fontWeight: states.contains(WidgetState.selected)
              ? FontWeight.w700
              : FontWeight.w400,
        ),
      ),
    ),
    appBarTheme: AppBarTheme(
      backgroundColor: background,
      surfaceTintColor: Colors.transparent,
      foregroundColor: onSurface,
      elevation: 0,
      centerTitle: false,
    ),
    cardTheme: CardThemeData(
      color: surface,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
      ),
    ),
    bottomSheetTheme: BottomSheetThemeData(
      backgroundColor: surface,
      surfaceTintColor: Colors.transparent,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
    ),
    dialogTheme: DialogThemeData(
      backgroundColor: surface,
      surfaceTintColor: Colors.transparent,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
      ),
    ),
    snackBarTheme: SnackBarThemeData(
      backgroundColor: brand,
      contentTextStyle: const TextStyle(color: Colors.white),
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
      ),
    ),
    dividerTheme: DividerThemeData(
      color: dark ? const Color(0x22FFFFFF) : const Color(0x1A000000),
      thickness: 1,
      space: 1,
    ),
    listTileTheme: ListTileThemeData(
      iconColor: brand,
      textColor: onSurface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
      ),
    ),
    iconButtonTheme: IconButtonThemeData(
      style: IconButton.styleFrom(foregroundColor: brand),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: brand,
        foregroundColor: Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
        ),
      ),
    ),
    splashFactory: InkSparkle.splashFactory,
  );
}
