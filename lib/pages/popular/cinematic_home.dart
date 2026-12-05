import 'package:flutter/material.dart';
import 'package:flutter_mobx/flutter_mobx.dart';
import 'package:flutter_modular/flutter_modular.dart';
import 'package:kazumi/bean/card/bangumi_card.dart';
import 'package:kazumi/bean/card/network_img_layer.dart';
import 'package:kazumi/bean/widget/bangumi_mirror_error_widget.dart';
import 'package:kazumi/modules/bangumi/bangumi_item.dart';
import 'package:kazumi/pages/popular/popular_controller.dart';
import 'package:kazumi/utils/constants.dart';

/// 影视平台风格首页视觉层。
/// 数据层完全复用 [PopularController]，路由沿用热门番组页原有路由，
/// 只把顶部 SliverAppBar 换成沉浸式 Hero + 榜单区，下面仍保留原番剧网格。
const Color kBrandBlue = Color(0xFF0083FF);
const Color kBrandCyan = Color(0xFF31C8FB);
const Color kHeroDark = Color(0xFF0B1118);
const Color kDarkPage = Color(0xFF121212);

const List<String> kHomeTabs = <String>['推荐', '日漫', '国漫', '剧场', '美漫', '特摄'];

// 文案沿用参考皮肤，内部映射到 Bangumi 真实可用的 tag，保证点击后有真实筛选结果。
const List<String> kHomeTabTags = <String>['', '日常', '原创', '校园', '搞笑', '奇幻'];

class CinematicHome extends StatefulWidget {
  const CinematicHome({
    super.key,
    required this.controller,
    required this.scrollController,
    required this.onSelectTag,
  });

  final PopularController controller;
  final ScrollController scrollController;
  final Future<void> Function(String tag) onSelectTag;

  @override
  State<CinematicHome> createState() => _CinematicHomeState();
}

class _CinematicHomeState extends State<CinematicHome> {
  int _tabIndex = 0;

  PopularController get c => widget.controller;

  bool get _dark => Theme.of(context).brightness == Brightness.dark;
  Color get _pageBg => _dark ? kDarkPage : Colors.white;
  Color get _titleColor =>
      _dark ? Colors.white : const Color(0xFF101418);
  Color get _subColor =>
      _dark ? const Color(0xFFB0B6C0) : const Color(0xFF8A94A6);

  List<BangumiItem> get _list =>
      c.currentTag == '' ? c.trendList : c.bangumiList;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: _pageBg,
      body: Container(
        color: _pageBg,
        child: CustomScrollView(
          controller: widget.scrollController,
          slivers: <Widget>[
            SliverToBoxAdapter(
              child: Observer(builder: (_) => _buildHero(context)),
            ),
            SliverToBoxAdapter(child: _sectionTitle('热播榜')),
            SliverToBoxAdapter(
              child: Observer(builder: (_) => _rankedRow(context, 0)),
            ),
            SliverToBoxAdapter(child: _sectionTitle('近期更新日漫')),
            SliverToBoxAdapter(
              child: Observer(builder: (_) => _rankedRow(context, 3)),
            ),
            SliverToBoxAdapter(
              child: Observer(
                builder: (_) => AnimatedOpacity(
                  opacity: c.isLoadingMore ? 1.0 : 0.0,
                  duration: const Duration(milliseconds: 300),
                  child: c.isLoadingMore
                      ? const LinearProgressIndicator(
                          minHeight: 4, color: kBrandBlue)
                      : const SizedBox(height: 4),
                ),
              ),
            ),
            SliverPadding(
              padding: const EdgeInsets.fromLTRB(8, 4, 8, 24),
              sliver: Observer(builder: (_) {
                if (c.isTimeOut) {
                  return SliverToBoxAdapter(
                    child: SizedBox(
                      height: 400,
                      child: BangumiMirrorErrorWidget(
                        onRetry: () => c.queryBangumiByTrend(type: 'init'),
                        onSettingsReturned: () {
                          if (mounted) setState(() {});
                        },
                      ),
                    ),
                  );
                }
                return _fullGrid(context);
              }),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildHero(BuildContext context) {
    final double width = MediaQuery.sizeOf(context).width;
    const double height = 360.0;
    final List<BangumiItem> list = _list;
    final BangumiItem? heroItem = list.isNotEmpty ? list.first : null;
    final String src = heroItem?.images['large'] ?? '';

    return SizedBox(
      height: height,
      width: double.infinity,
      child: Stack(
        fit: StackFit.expand,
        children: <Widget>[
          if (src.isNotEmpty)
            NetworkImgLayer(
              src: src,
              width: width,
              height: height,
              fit: BoxFit.cover,
              color: const Color(0x330B1118),
              colorBlendMode: BlendMode.darken,
            )
          else
            Image.asset(
              _dark
                  ? 'assets/skin/home_dark.png'
                  : 'assets/skin/home_light.png',
              width: width,
              height: height,
              fit: BoxFit.cover,
              errorBuilder: (_, __, ___) => Container(color: kHeroDark),
            ),
          // 参考皮肤顶部约 25% 高度的蓝色光晕，压在图与渐变遮罩之间。
          Align(
            alignment: Alignment.topCenter,
            child: Container(
              height: height * 0.28,
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: _dark
                      ? const <Color>[
                          Color(0x66203665),
                          Color(0x00203665),
                        ]
                      : const <Color>[
                          Color(0x66C7E2FF),
                          Color(0x00C7E2FF),
                        ],
                ),
              ),
            ),
          ),
          // 顶部不压暗以露出蓝晕，底部平滑过渡到页面底色而非写死深色。
          Positioned.fill(
            child: DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: <Color>[
                    const Color(0x000B1118),
                    const Color(0x330B1118),
                    const Color(0xB30B1118),
                    _pageBg,
                  ],
                  stops: const <double>[0.0, 0.45, 0.78, 1.0],
                ),
              ),
            ),
          ),
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  _searchBar(context),
                  const SizedBox(height: 16),
                  _tabRow(),
                  const Spacer(),
                  Text(
                    heroItem?.nameCn ?? '以假面为序，奏响命运乐章',
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 26,
                      fontWeight: FontWeight.w800,
                      height: 1.2,
                      shadows: <Shadow>[
                        Shadow(
                          color: Color(0x66000000),
                          blurRadius: 8,
                          offset: Offset(0, 2),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    heroItem?.name ?? '今日推荐 · 热门番组',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Color(0xB3FFFFFF),
                      fontSize: 13,
                      letterSpacing: 1.2,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _searchBar(BuildContext context) {
    return Row(
      children: <Widget>[
        Expanded(
          child: GestureDetector(
            onTap: () => context.pushNamed('/search/'),
            child: Container(
              height: 42,
              decoration: BoxDecoration(
                color: const Color(0x330B1118),
                borderRadius: BorderRadius.circular(24),
                border: Border.all(color: kBrandBlue, width: 1.5),
              ),
              padding: const EdgeInsets.symmetric(horizontal: 14),
              child: const Row(
                children: <Widget>[
                  Icon(Icons.search, color: Colors.white70, size: 20),
                  SizedBox(width: 8),
                  Text(
                    '搜索你感兴趣的内容...',
                    style: TextStyle(color: Color(0xB3FFFFFF), fontSize: 14),
                  ),
                ],
              ),
            ),
          ),
        ),
        const SizedBox(width: 12),
        _heroIcon(Icons.calendar_month_outlined, () {
          setState(() => _tabIndex = 0);
          widget.onSelectTag('');
        }),
        const SizedBox(width: 10),
        _heroIcon(Icons.history, () => context.pushNamed('/settings/history/')),
      ],
    );
  }

  Widget _heroIcon(IconData icon, VoidCallback onTap) {
    return GestureDetector(
      onTap: onTap,
      child: Icon(icon, color: Colors.white, size: 23),
    );
  }

  Widget _tabRow() {
    return SizedBox(
      height: 34,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: kHomeTabs.length,
        separatorBuilder: (_, __) => const SizedBox(width: 22),
        itemBuilder: (BuildContext context, int i) {
          final bool selected = i == _tabIndex;
          return GestureDetector(
            onTap: () async {
              setState(() => _tabIndex = i);
              await widget.onSelectTag(kHomeTabTags[i]);
            },
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: <Widget>[
                Text(
                  kHomeTabs[i],
                  style: TextStyle(
                    color: selected ? Colors.white : const Color(0xB3FFFFFF),
                    fontSize: selected ? 18 : 16,
                    fontWeight:
                        selected ? FontWeight.w800 : FontWeight.w400,
                  ),
                ),
                const SizedBox(height: 4),
                Container(
                  width: 20,
                  height: 3,
                  decoration: BoxDecoration(
                    color: selected ? kBrandBlue : Colors.transparent,
                    borderRadius: BorderRadius.circular(2),
                  ),
                ),
              ],
            ),
          );
        },
      ),
    );
  }

  Widget _sectionTitle(String text) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 18, 16, 10),
      child: Row(
        children: <Widget>[
          Container(
            width: 4,
            height: 18,
            decoration: BoxDecoration(
              color: kBrandBlue,
              borderRadius: BorderRadius.circular(2),
            ),
          ),
          const SizedBox(width: 8),
          Text(
            text,
            style: TextStyle(
              color: _titleColor,
              fontSize: 18,
              fontWeight: FontWeight.w800,
            ),
          ),
        ],
      ),
    );
  }

  Widget _rankedRow(BuildContext context, int offset) {
    final List<BangumiItem> items = _list.skip(offset).take(3).toList();
    if (items.isEmpty) {
      return const SizedBox(
        height: 220,
        child: Center(
          child: CircularProgressIndicator(color: kBrandBlue),
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12),
      child: Row(
        children: <Widget>[
          for (int i = 0; i < items.length; i++)
            Expanded(child: _rankCard(context, items[i], offset + i)),
        ],
      ),
    );
  }

  Widget _rankCard(BuildContext context, BangumiItem item, int index) {
    final int rank = index + 1;
    const List<Color> badgeColors = <Color>[
      Color(0xFFF5333F),
      Color(0xFFFF7A18),
      Color(0xFFFFC531),
    ];
    final Color badge = badgeColors[(rank - 1).clamp(0, 2)];
    return GestureDetector(
      onTap: () => context.pushNamed('/info/', arguments: item),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 4),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            ClipRRect(
              borderRadius: BorderRadius.circular(8),
              child: Stack(
                children: <Widget>[
                  AspectRatio(
                    aspectRatio: 0.72,
                    child: NetworkImgLayer(
                      src: item.images['large'] ?? '',
                      width: 200,
                      height: 280,
                      fit: BoxFit.cover,
                    ),
                  ),
                  Positioned(
                    left: 0,
                    top: 0,
                    child: Container(
                      width: 24,
                      height: 26,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: badge,
                        borderRadius: const BorderRadius.only(
                          topLeft: Radius.circular(8),
                          bottomRight: Radius.circular(8),
                        ),
                      ),
                      child: Text(
                        '$rank',
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 13,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 6),
            Text(
              item.nameCn,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                color: _titleColor,
                fontSize: 13,
                fontWeight: FontWeight.w600,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              '${item.rank} | ${_weekday(item.airWeekday)}更新',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                color: _subColor,
                fontSize: 11,
              ),
            ),
          ],
        ),
      ),
    );
  }

  String _weekday(int day) {
    const List<String> names = <String>[
      '', '周一', '周二', '周三', '周四', '周五', '周六', '周日',
    ];
    return day >= 1 && day <= 7 ? names[day] : '每周';
  }

  Widget _fullGrid(BuildContext context) {
    final List<BangumiItem> list = _list;
    int crossCount = 3;
    if (MediaQuery.sizeOf(context).width >
        LayoutBreakpoint.compact['width']!) {
      crossCount = 5;
    }
    if (MediaQuery.sizeOf(context).width >
        LayoutBreakpoint.medium['width']!) {
      crossCount = 6;
    }
    return SliverGrid(
      gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
        mainAxisSpacing: StyleString.cardSpace - 2,
        crossAxisSpacing: StyleString.cardSpace,
        crossAxisCount: crossCount,
        mainAxisExtent: MediaQuery.of(context).size.width /
                crossCount /
                0.65 +
            MediaQuery.textScalerOf(context).scale(32.0),
      ),
      delegate: SliverChildBuilderDelegate(
        (BuildContext context, int index) => list.isNotEmpty
            ? BangumiCardV(bangumiItem: list[index])
            : null,
        childCount: list.isNotEmpty ? list.length : 10,
      ),
    );
  }
}
