# -*- coding: utf-8 -*-
import json
import http.cookiejar
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
opener.addheaders = [("User-Agent", UA), ("Accept-Language", "zh-CN,zh;q=0.9"),
                     ("Accept", "application/json, text/plain, */*")]
with opener.open("https://www.bilibili.com/", timeout=20) as r:
    r.read(100)


def get_json(url, referer="https://www.bilibili.com/"):
    req = urllib.request.Request(url, headers={"Referer": referer})
    with opener.open(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


kw = urllib.parse.quote("吕剧 借亲")
search = get_json(
    "https://api.bilibili.com/x/web-interface/search/type?search_type=video"
    "&keyword=" + kw + "&page=1&order=totalrank",
    referer="https://search.bilibili.com/")
row = search["data"]["result"][0]
print("搜索结果字段:", sorted(row.keys()))
print(json.dumps(row, ensure_ascii=False, indent=2)[:1500])

bvid = row["bvid"]
for url in (
    "https://api.bilibili.com/x/player/pagelist?bvid=" + bvid,
    "https://api.bilibili.com/x/web-interface/view?bvid=" + bvid,
):
    try:
        res = get_json(url, referer="https://www.bilibili.com/video/" + bvid)
        print(url.split("/x/")[1], "code:", res.get("code"),
              json.dumps(res.get("data"), ensure_ascii=False)[:200])
    except Exception as e:
        print(url.split("/x/")[1], "error:", e)
