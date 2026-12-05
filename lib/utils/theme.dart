import 'package:flutter/material.dart';
import 'package:kazumi/utils/app_theme.dart';

/// OLED 增强：深色底统一为参考皮肤 #121212，不再用旧的深蓝黑纯黑。
/// 组件主题（navigationBar / card / dialog 等）由 buildAppTheme 提供，
/// 这里只覆盖背景与 surface，避免回落。
ThemeData oledDarkTheme(ThemeData defaultDarkTheme) {
  return defaultDarkTheme.copyWith(
    scaffoldBackgroundColor: kDarkBackground,
    canvasColor: kDarkBackground,
    colorScheme: defaultDarkTheme.colorScheme.copyWith(
      onPrimary: Colors.black,
      onSecondary: Colors.black,
      surface: kDarkBackground,
      onSurface: Colors.white,
    ),
  );
}
