import 'package:biliplayer/bili/bili_api.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('从扫码回调 URL 提取 Cookie，忽略无关参数', () {
    const callback =
        'https://passport.biligame.com/crossDomain?DedeUserID=123456&DedeUserID__ckMd5=abc'
        '&SESSDATA=xyz%2C1700000000%2Cdef%2A31'
        '&bili_jct=csrf&sid=sess&gourl=https%3A%2F%2Fwww.bilibili.com';
    final cookies = parseCookies(callback);
    expect(cookies['DedeUserID'], '123456');
    expect(cookies['SESSDATA'], 'xyz,1700000000,def*31');
    expect(cookies['bili_jct'], 'csrf');
    expect(cookies['sid'], 'sess');
    expect(cookies.containsKey('gourl'), isFalse);
  });


  test('支持无问号的 query 与分号分隔', () {
    final cookies = parseCookies('SESSDATA=a%2Cb; bili_jct=c&DedeUserID=9');
    expect(cookies['SESSDATA'], 'a,b');
    expect(cookies['bili_jct'], 'c');
    expect(cookies['DedeUserID'], '9');
  });

  test('空回调不抛异常', () {
    expect(parseCookies(''), isEmpty);
    expect(parseCookies('not a url'), isEmpty);
  });

  test('Cookie 头编码', () {
    expect(
      encodeCookieHeader({'SESSDATA': 'a,b', 'bili_jct': 'c'}),
      'SESSDATA=a,b; bili_jct=c',
    );
  });
}
