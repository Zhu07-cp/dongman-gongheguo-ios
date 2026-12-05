import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:archive/archive.dart';
import 'package:dio/dio.dart';
import 'package:dio/io.dart';
import 'package:kazumi/services/logging/logger.dart';

/// Transparent fallback for the dandanplay v2 API.
///
/// Self-built builds have no DANDANAPI_APPID / DANDANAPI_KEY, so every
/// dandanplay request is rejected (403 Invalid AppId). This answers the same
/// v2 endpoints with public Bilibili danmaku data, keeping the player,
/// search and cache chains unchanged.
class BilibiliDanmakuFallback {
  BilibiliDanmakuFallback._();

  static final BilibiliDanmakuFallback instance = BilibiliDanmakuFallback._();

  static const String _bgmSubject = 'https://api.bgm.tv/v0/subjects/';
  static const String _search =
      'https://api.bilibili.com/x/web-interface/search/type';
  static const String _season =
      'https://api.bilibili.com/pgc/view/web/season';
  static const String _comment = 'https://api.bilibili.com/x/v1/dm/list.so';
  static const String _ua = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) '
      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36';

  static final String _buvid3 = _randomToken(32);

  final Dio _dio = _createDio();

  static Dio _createDio() {
    final dio = Dio(
      BaseOptions(
        connectTimeout: const Duration(seconds: 12),
        receiveTimeout: const Duration(seconds: 12),
        responseType: ResponseType.bytes,
        headers: <String, dynamic>{
          'user-agent': _ua,
          'referer': 'https://www.bilibili.com/',
          'accept-language': 'zh-CN,zh;q=0.9',
          'accept-encoding': 'identity',
          'cookie': 'buvid3=$_buvid3',
        },
        validateStatus: (status) => status != null && status >= 200 && status < 300,
      ),
    );
    // Bilibili serves danmaku XML as raw deflate; let ZLibDecoder handle it
    // instead of letting dart:io reject the Content-Encoding header.
    dio.httpClientAdapter = IOHttpClientAdapter(
      createHttpClient: () {
        final client = HttpClient();
        client.autoUncompress = false;
        return client;
      },
    );
    return dio;
  }

  final Map<int, List<int>> _cids = <int, List<int>>{};
  final Map<int, List<String>> _titles = <int, List<String>>{};
  final Map<int, int> _bgmToSeason = <int, int>{};
  final Map<String, int> _keywordToSeason = <String, int>{};

  static String _randomToken(int length) {
    const chars =
        'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
    final random = Random();
    return String.fromCharCodes(
      Iterable.generate(length, (_) => chars.codeUnitAt(random.nextInt(chars.length))),
    );
  }

  Future<dynamic> handle(Uri uri, Map<String, dynamic>? queryParameters) async {
    final path = uri.path;
    KazumiLogger().i('Danmaku fallback: $path');
    if (path.startsWith('/api/v2/comment/')) {
      final id = int.tryParse(path.substring('/api/v2/comment/'.length)) ?? 0;
      return await _commentResponse(id);
    }
    if (path.startsWith('/api/v2/bangumi/bgmtv/')) {
      final bgmId =
          int.tryParse(path.substring('/api/v2/bangumi/bgmtv/'.length)) ?? 0;
      final seasonId = await _seasonForBgm(bgmId);
      await _ensureSeason(seasonId);
      return _episodeResponse(seasonId);
    }
    if (path.startsWith('/api/v2/bangumi/')) {
      final seasonId =
          int.tryParse(path.substring('/api/v2/bangumi/'.length)) ?? 0;
      await _ensureSeason(seasonId);
      return _episodeResponse(seasonId);
    }
    if (path.startsWith('/api/v2/search/episodes')) {
      final keyword = (queryParameters?['anime'] ??
              uri.queryParameters['anime'] ??
              '')
          .toString();
      return await _searchResponse(keyword);
    }
    throw StateError('Danmaku fallback: unsupported path $path');
  }

  Future<Map<String, dynamic>> _json(
    String url, {
    Map<String, dynamic>? query,
  }) async {
    final response = await _dio.get<dynamic>(url, queryParameters: query);
    final bytes = _maybeGunzip((response.data as List<int>).toList());
    return jsonDecode(utf8.decode(bytes, allowMalformed: true))
        as Map<String, dynamic>;
  }

  Future<List<int>> _raw(String url) async {
    final response = await _dio.get<dynamic>(url);
    return _maybeGunzip((response.data as List<int>).toList());
  }

  List<int> _maybeGunzip(List<int> bytes) {
    if (bytes.length >= 2 && bytes[0] == 0x1f && bytes[1] == 0x8b) {
      try {
        return GZipDecoder().decodeBytes(bytes);
      } catch (_) {
        return bytes;
      }
    }
    return bytes;
  }

  Future<String> _bgmTitle(int bgmId) async {
    try {
      final data = await _json('$_bgmSubject$bgmId');
      final nameCn = data['name_cn']?.toString().trim() ?? '';
      final name = data['name']?.toString().trim() ?? '';
      return nameCn.isNotEmpty ? nameCn : name;
    } catch (e) {
      KazumiLogger().w('Danmaku fallback: Bangumi title failed: $bgmId', error: e);
      return '';
    }
  }

  Future<int> _seasonForBgm(int bgmId) async {
    final cached = _bgmToSeason[bgmId];
    if (cached != null) return cached;
    final title = await _bgmTitle(bgmId);
    if (title.isEmpty) return 0;
    final seasonId = await _searchSeason(title);
    if (seasonId != 0) _bgmToSeason[bgmId] = seasonId;
    return seasonId;
  }

  Future<int> _searchSeason(String keyword) async {
    final cached = _keywordToSeason[keyword];
    if (cached != null) return cached;
    try {
      final data = await _json(_search, query: <String, dynamic>{
        'search_type': 'media_bangumi',
        'keyword': keyword,
      });
      final result = (data['data']?['result'] as List?) ?? <dynamic>[];
      for (final item in result) {
        final id = (item['season_id'] as num?)?.toInt() ?? 0;
        if (id > 0) {
          _keywordToSeason[keyword] = id;
          return id;
        }
      }
    } catch (e) {
      KazumiLogger().w('Danmaku fallback: Bilibili search failed: $keyword', error: e);
    }
    return 0;
  }

  Future<void> _ensureSeason(int seasonId) async {
    if (seasonId <= 0 || _cids.containsKey(seasonId)) return;
    try {
      final data = await _json(_season, query: <String, dynamic>{
        'season_id': seasonId,
      });
      final episodes = (data['result']?['episodes'] as List?) ?? <dynamic>[];
      _cids[seasonId] = episodes
          .map((e) => (e['cid'] as num?)?.toInt() ?? 0)
          .toList();
      _titles[seasonId] = episodes
          .map((e) => (e['title'] ?? e['long_title'] ?? '').toString())
          .toList();
    } catch (e) {
      KazumiLogger().w('Danmaku fallback: Bilibili season failed: $seasonId', error: e);
      _cids[seasonId] = <int>[];
      _titles[seasonId] = <String>[];
    }
  }

  Map<String, dynamic> _episodeResponse(int seasonId) {
    final cids = _cids[seasonId] ?? <int>[];
    final titles = _titles[seasonId] ?? <String>[];
    final episodes = <Map<String, dynamic>>[];
    for (var i = 0; i < cids.length; i++) {
      episodes.add(<String, dynamic>{
        'episodeId': seasonId * 10000 + i + 1,
        'episodeTitle': i < titles.length && titles[i].isNotEmpty
            ? titles[i]
            : '第${i + 1}集',
      });
    }
    return <String, dynamic>{
      'bangumi': <String, dynamic>{
        'animeId': seasonId,
        'episodes': episodes,
      },
      'errorCode': 0,
      'success': true,
      'errorMessage': '',
    };
  }

  Future<Map<String, dynamic>> _searchResponse(String keyword) async {
    final animes = <Map<String, dynamic>>[];
    try {
      final data = await _json(_search, query: <String, dynamic>{
        'search_type': 'media_bangumi',
        'keyword': keyword,
      });
      final result = (data['data']?['result'] as List?) ?? <dynamic>[];
      for (final item in result) {
        final id = (item['season_id'] as num?)?.toInt() ?? 0;
        if (id <= 0) continue;
        final title = _stripTags(item['title']?.toString() ?? '');
        animes.add(<String, dynamic>{
          'animeId': id,
          'animeTitle': title.isEmpty ? keyword : title,
          'typeDescription': 'BiliBili',
        });
        _keywordToSeason[title.isNotEmpty ? title : keyword] = id;
      }
    } catch (e) {
      KazumiLogger().w('Danmaku fallback: search episodes failed: $keyword', error: e);
    }
    return <String, dynamic>{'animes': animes, 'hasMore': false};
  }

  Future<Map<String, dynamic>> _commentResponse(int episodeId) async {
    final seasonId = episodeId ~/ 10000;
    final episode = episodeId % 10000;
    var cid = 0;
    if (seasonId > 0) {
      await _ensureSeason(seasonId);
      final cids = _cids[seasonId] ?? <int>[];
      if (episode > 0 && episode <= cids.length) cid = cids[episode - 1];
    }
    if (cid <= 0 && episodeId > 100000) cid = episodeId;
    final comments =
        cid > 0 ? await _commentsForCid(cid) : <Map<String, dynamic>>[];
    return <String, dynamic>{'count': comments.length, 'comments': comments};
  }

  Future<List<Map<String, dynamic>>> _commentsForCid(int cid) async {
    final comments = <Map<String, dynamic>>[];
    try {
      final bytes = await _raw('$_comment?oid=$cid');
      final xml = utf8.decode(_inflate(bytes), allowMalformed: true);
      final pattern = RegExp(r'<d p="([^"]*)"[^>]*>(.*?)</d>', dotAll: true);
      for (final match in pattern.allMatches(xml)) {
        final parts = (match.group(1) ?? '').split(',');
        if (parts.length < 3) continue;
        final time = double.tryParse(parts[0]) ?? 0;
        final mode = int.tryParse(parts[1]) ?? 1;
        final color = int.tryParse(parts[2]) ?? 16777215;
        final type = mode == 4 ? 4 : (mode == 5 ? 5 : 1);
        final text = _unescape(match.group(2) ?? '').trim();
        if (text.isEmpty) continue;
        comments.add(<String, dynamic>{
          'cid': comments.length + 1,
          'p': '$time,$type,$color,[BiliBili]',
          'm': text,
        });
      }
      KazumiLogger().i(
          'Danmaku fallback: loaded ${comments.length} comments for cid $cid');
    } catch (e) {
      KazumiLogger().w('Danmaku fallback: comment failed: $cid', error: e);
    }
    return comments;
  }

  List<int> _inflate(List<int> data) {
    if (data.isEmpty) return <int>[];
    try {
      return ZLibDecoder().decodeBytes(data, raw: true);
    } catch (_) {
      try {
        return ZLibDecoder().decodeBytes(data);
      } catch (_) {
        return <int>[];
      }
    }
  }

  String _stripTags(String value) =>
      value.replaceAll(RegExp(r'<[^>]*>'), '').trim();

  String _unescape(String value) => value
      .replaceAll('&amp;', '&')
      .replaceAll('&lt;', '<')
      .replaceAll('&gt;', '>')
      .replaceAll('&quot;', '"')
      .replaceAll('&#39;', "'")
      .replaceAll('&apos;', "'");
}
