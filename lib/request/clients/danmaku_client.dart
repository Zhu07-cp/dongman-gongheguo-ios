import 'package:dio/dio.dart';
import 'package:kazumi/request/core/dio_factory.dart';
import 'package:kazumi/request/core/network_error_mapper.dart';
import 'package:kazumi/services/logging/logger.dart';
import 'package:kazumi/utils/dandan_credentials.dart';
import 'package:kazumi/utils/http_headers.dart';
import 'package:kazumi/utils/crypto.dart';
import 'package:kazumi/request/apis/bilibili_danmaku.dart';

class DanmakuClient {
  DanmakuClient._();

  static final DanmakuClient instance = DanmakuClient._();

  Future<dynamic> get(
    String url, {
    Map<String, dynamic>? queryParameters,
    Map<String, dynamic> headers = const {},
    CancelToken? cancelToken,
  }) async {
    final uri = Uri.parse(url);

    Map<String, dynamic> _buildHeaders(int timestamp) {
      return <String, dynamic>{
        'user-agent': getRandomUA(),
        'referer': '',
        'X-Auth': 1,
        'X-AppId': dandanCredentials['id'],
        'X-Timestamp': timestamp,
        'X-Signature': generateDandanSignature(uri.path, timestamp),
        ...headers,
      };
    }

    try {
      final response = await DioFactory.apiDio.get(
        url,
        queryParameters: queryParameters,
        options: Options(
          headers: _buildHeaders(DateTime.now().millisecondsSinceEpoch ~/ 1000),
        ),
        cancelToken: cancelToken,
      );
      return response.data;
    } on DioException catch (e) {
      KazumiLogger().w('Danmaku request failed, retrying: $url', error: e);
      try {
        final response = await DioFactory.apiDio.get(
          url,
          queryParameters: queryParameters,
          options: Options(
            headers:
                _buildHeaders(DateTime.now().millisecondsSinceEpoch ~/ 1000),
          ),
          cancelToken: cancelToken,
        );
        return response.data;
      } on DioException catch (e2) {
        KazumiLogger().w(
            'Danmaku retry failed, falling back to Bilibili: $url', error: e2);
        try {
          return await BilibiliDanmakuFallback.instance
              .handle(uri, queryParameters);
        } catch (fallbackError) {
          KazumiLogger().w('Danmaku fallback failed: $url', error: fallbackError);
          throw await NetworkErrorMapper.mapException(e2);
        }
      }
    }
  }
}
