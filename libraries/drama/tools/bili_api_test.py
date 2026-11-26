# -*- coding: utf-8 -*-
import json
import http.cookiejar
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
opener.addheaders = [
    ("User-Agent", UA),
    ("Accept-Language", "zh-CN,zh;q=0.9"),
    ("Accept", "application/json, text/plain, */*"),
]

# 预热：访问首页与导航接口，获取 buvid 等 cookie
warm_urls = [
    "https://www.bilibili.com/",
    "https://api.bilibili.com/x/frontend/finger/spi",
]
for u in warm_urls:
    try:
        with opener.open(u, timeout=20) as r:
            r.read(200)
    except Exception as e:
        print("warm fail", u, e)

print("cookies:", [c.name for c in cj])


def get_json(url, referer="https://www.bilibili.com/"):
    req = urllib.request.Request(url, headers={"Referer": referer})
    with opener.open(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


try:
    view = get_json("https://api.bilibili.com/x/web-interface/view?bvid=BV1qV7r64EcU")
    print("view code:", view.get("code"), view.get("message"))
    if view.get("code") == 0:
        d = view["data"]
        print("title:", d["title"], "aid:", d["aid"], "cid:", d["cid"],
              "duration:", d["duration"], "owner:", d["owner"]["name"], d["owner"]["mid"],
              "pubdate:", d["pubdate"])
except Exception as e:
    print("view error:", e)

try:
    kw = urllib.parse.quote("吕剧 借亲")
    search = get_json(
        "https://api.bilibili.com/x/web-interface/search/type?search_type=video"
        "&keyword=" + kw + "&page=1&order=totalrank",
        referer="https://search.bilibili.com/")
    print("search code:", search.get("code"), search.get("message"))
    if search.get("code") == 0:
        for r in search["data"]["result"][:3]:
            t = r["title"].replace('<em class="keyword">', '').replace('</em>', '')
            print(r["bvid"], t, r["author"], r["mid"], r["duration"], r["pubdate"])
except Exception as e:
    print("search error:", e)
