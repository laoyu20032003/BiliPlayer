# -*- coding: utf-8 -*-
"""探测 付笛声 / 飞儿乐团 在网易云搜索的真实返回。"""
import httpx

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36",
     "Referer": "https://music.163.com/"}
for term in ["付笛声", "付笛生", "飞儿乐团", "F.I.R."]:
    r = httpx.get("https://music.163.com/api/search/get",
                  params={"s": term, "type": 100, "limit": 5}, headers=H, timeout=15)
    arts = (r.json().get("result") or {}).get("artists") or []
    print(f"\n## 搜索「{term}」-> {len(arts)} 条")
    for a in arts:
        print("  id=", a["id"], "name=", a["name"], "pic=", a.get("picUrl"))
