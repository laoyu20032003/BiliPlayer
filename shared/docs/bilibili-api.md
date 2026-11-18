# B 站接口接入契约

| 项目 | 内容 |
| --- | --- |
| 状态 | 草案；标注「待实测」的条目在 M2 联调时逐条确认 |
| 适用端 | BiliPlayer（Dart / dio）、BiliManager（Python / httpx） |
| 共享测试向量 | [`shared/contract/wbi-vectors.json`](../contract/wbi-vectors.json) |
| 范围 | 登录、内容读取、播放取流、弹幕；**不包含**投稿、评论、点赞、投币等写操作 |

两端各自实现 HTTP 客户端，但**语义必须一致**：同一 Cookie 集合、同一 WBI 算法、同一 qn 映射、同一错误码映射、同一限流策略。本文即该语义的唯一定义。

> 合规前提：仅用于个人学习与自用，不对外分发内容、不共享账号、不绕过付费/地区限制。高频抓取既违反平台规则，也会触发风控。

---

## 1. 基础约定

### 1.1 主机

| 主机 | 用途 |
| --- | --- |
| `passport.bilibili.com` | 扫码登录 |
| `api.bilibili.com` | 主站业务接口 |
| `api.live.bilibili.com` | 直播 |
| `api.bilibili.com/pgc` | 番剧/影视 |
| `i0.hdslb.com` 等 | 图片、WBI key、字幕 |
| `upos-*.bilivideo.com`、`*.bilivideo.cn` | 音视频 CDN（**必须**带 Referer） |

### 1.2 请求头

所有 `api.bilibili.com` 请求默认携带：

```http
User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36
Referer: https://www.bilibili.com/
Origin: https://www.bilibili.com
Accept: application/json, text/plain, */*
Accept-Language: zh-CN,zh;q=0.9
```

音视频/图片 CDN 请求必须带 `Referer: https://www.bilibili.com/`，否则 403。不要伪造 `X-Forwarded-For`、不要使用随机 UA；UA 与 Cookie 的设备画像不一致反而更容易触发风控。

### 1.3 Cookie 集合

| Cookie | 来源 | 作用 | 是否必需 |
| --- | --- | --- | --- |
| `SESSDATA` | 扫码登录 | 登录态 | 登录接口必需 |
| `bili_jct` | 扫码登录 | CSRF token（写操作） | 读接口可缺省 |
| `DedeUserID` | 扫码登录 | 用户 mid | 登录后建议带 |
| `DedeUserID__ckMd5` | 扫码登录 | 校验位 | 建议带 |
| `sid` | 扫码登录 | 会话标识 | 建议带 |
| `buvid3` | `finger/spi` | 设备 ID | 强烈建议 |
| `buvid4` | `finger/spi` | 设备 ID 2 | 强烈建议 |
| `b_nut` | 本地生成 | 首次访问时间（秒） | 建议 |
| `bili_ticket` | GenWebTicket | 风控票据 | 首版不实现 |

存储：Android 用 Keystore 加密（`flutter_secure_storage`），Windows 用 DPAPI（`CryptProtectData`）。**不得**写入日志、崩溃报告、配置文件包。

### 1.4 响应结构

```json
{ "code": 0, "message": "0", "ttl": 1, "data": {} }
```

`code != 0` 即业务失败，`message` 仅作日志，展示文案由端上按 `code` 映射。

### 1.5 限流

- 同一主机串行请求，间隔 800–1200 ms，带 ±300 ms 抖动。
- 列表接口缓存优先；同一资源 5 分钟内不重复请求。
- `-352` / `-412`：指数退避 2/4/8/16 s，最多 3 次，仍失败则提示"稍后再试"，不做无限重试。
- 并发上限：播放取流 2、列表 3、图片 6。

---

## 2. 设备指纹（buvid）

首次启动、无 `buvid3` 时调用：

```http
GET https://api.bilibili.com/x/frontend/finger/spi
```

```json
{ "code": 0, "data": { "b_3": "XXXXinfoc", "b_4": "YYYYinfoc" } }
```

写入 Cookie `buvid3=b_3`、`buvid4=b_4`，并设置 `b_nut=<当前秒>`。后续请求复用，不每次刷新。

> 待实测：`spi` 是否仍无需登录、返回字段名是否变化。

---

## 3. 登录（扫码）

### 3.1 流程

```text
客户端                         passport.bilibili.com
  │  GET qrcode/generate          │
  │──────────────────────────────>│
  │  {url, qrcode_key}            │
  │<──────────────────────────────│
  │  本地渲染二维码（url）          │
  │  GET qrcode/poll?qrcode_key   │  每 2s 轮询
  │──────────────────────────────>│
  │  code=86101 未扫码             │
  │  code=86090 已扫码未确认        │
  │  code=0 + url(+Cookie in query)│
  │<──────────────────────────────│
  │  解析 url 查询参数 → 写 Cookie  │
  │  GET nav 校验 isLogin          │
```

### 3.2 接口

| 步骤 | 方法与路径 | 关键参数 |
| --- | --- | --- |
| 申请二维码 | `GET https://passport.bilibili.com/x/passport-login/web/qrcode/generate` | `source=main-fe`，需带风控 Cookie `buvid3/buvid4/b_nut/b_lsid/_uuid`（先调 `x/frontend/finger/spi` 取 buvid） |
| 轮询状态 | `GET https://passport.bilibili.com/x/passport-login/web/qrcode/poll` | `qrcode_key`、`source=main-fe` |

`generate` 返回：

```json
{ "code": 0, "data": { "url": "https://www.bilibili.com/h5/…", "qrcode_key": "a1b2c3…" } }
```

`poll` 的 `data.code`：

| code | 含义 | 处理 |
| --- | --- | --- |
| 0 | 登录成功 | `data.url` 是 ticket 回调，需换取 Cookie（见下） |
| 86101 | 未扫码 | 继续轮询 |
| 86090 | 已扫码，待确认 | 提示"请在手机上确认" |
| 86038 | 二维码失效 | 重新申请，最多 2 次 |

成功时 `data.url`（2026-11 实测）：

```text
https://passport.biligame.com/x/passport-login/web/crossDomain?ticket=…&gourl=https%3A%2F%2Fwww.bilibili.com&first_domain=…
```

处理步骤：

1. 用带 Cookie Jar 的客户端 **GET 该 URL 并跟随跳转**（302 → `gourl`）。
2. 从**每一跳**的 `Set-Cookie` 中收集 `SESSDATA`、`bili_jct`、`DedeUserID`、`DedeUserID__ckMd5`、`sid`、`buvid3`、`b_nut`。
3. ticket 一次性有效，只请求一次；拿到后立即用 `nav` 校验。
4. 仍要兼容旧格式：若 `data.url` 的 query 里直接带 `SESSDATA`，先按 query 解析；取不到再走 ticket 流程。

注意：`Set-Cookie` 的值保持 URL 编码原样（如 `%2C`），不要解码后再拼 Cookie 头。

实现注意：换到的同名 Cookie（尤其 `SESSDATA`）会同时存在于多个域。httpx 遍历
`client.cookies.items()` 会抛 `CookieConflict: Multiple cookies exist with name=SESSDATA`；
必须遍历 `client.cookies.jar` 并按名字去重（取第一个），否则会在登录成功瞬间失败。

### 3.2.1 单手机确认（不扫码）

同一台手机上，可以把二维码 URL 直接交给哔哩哔哩 App 的确认页：

```text
Intent(ACTION_VIEW, url).addCategory(CATEGORY_BROWSABLE).setPackage("tv.danmaku.bili")
```

用户点「确认」后，客户端轮询立即返回 `code=0`。

实测要点：

- **必须带 `CATEGORY_BROWSABLE`**；只带 package 的 VIEW Intent 会被 B 站主页接管，不会打开确认页。
- 二维码有效期约 180 秒；过期后确认按钮会变灰，必须刷新。
- 客户端在回到前台时应立即补一次轮询，避免后台期间错过确认结果。

### 3.3 登录态校验

```http
GET https://api.bilibili.com/x/web-interface/nav
```

```json
{
  "code": 0,
  "data": {
    "isLogin": true,
    "mid": 123456,
    "uname": "昵称",
    "face": "https://i0.hdslb.com/bfs/face/….jpg",
    "vipStatus": 1,
    "level_info": { "current_level": 5 },
    "wbi_img": {
      "img_url": "https://i0.hdslb.com/bfs/wbi/7cd084941338484aae1ad9425b84077c.png",
      "sub_url": "https://i0.hdslb.com/bfs/wbi/4932caff0ff746eab6f01bf08b70ac45.png"
    }
  }
}
```

- `isLogin=false` → 清除登录态，提示重新扫码。
- 同时从 `wbi_img` 提取 WBI key（见 §4）。
- 启动时调用一次；后台回前台时若距上次校验 > 30 分钟再调用。

### 3.4 退出登录

删除本地全部 Cookie 与 token，重置内存态；不调用远端接口（无强制要求）。播放器需清理"仅登录可见"的缓存（历史、收藏、追番进度）。

---

## 4. WBI 签名

### 4.1 取 key

`nav` 的 `wbi_img.img_url` / `sub_url` 取文件名（不含扩展名）即 `img_key` / `sub_key`。key 每日轮换，缓存 6 小时；遇 `-403` 立即刷新一次。

注意：未登录时 `nav` 外层 `code=-101`，但 `data.wbi_img` 仍然可用。取 key 的逻辑不能因为 `code != 0` 就丢弃 `data`；否则游客无法取流。

### 4.2 算法

```text
orig  = img_key + sub_key                      # 64 位十六进制
mixin = "".join(orig[i] for i in TABLE)[:32]   # 取前 32 位
params["wts"] = 当前 Unix 秒（整数）
params 按 key 的 Unicode 码点升序排序
values 逐个去掉字符 ! ' ( ) * （仅 value，不动 key）
query = urlencode(params, quote_plus, UTF-8)
w_rid = md5(query + mixin) 的小写十六进制
最终 query = query + "&w_rid=" + w_rid
```

`mixinKeyEncTab`（64 项，顺序不可改）：

```text
46 47 18 2 53 8 23 32 15 50 10 31 58 3 45 35 27 43 5 49 33 9 42 19 29 28 14 39
12 38 41 13 37 48 7 16 24 55 40 61 26 17 0 1 60 51 30 4 22 25 54 21 56 59 6 63
57 62 11 36 20 34 44 52
```

### 4.3 示例

固定 `img_key=7cd084941338484aae1ad9425b84077c`、`sub_key=4932caff0ff746eab6f01bf08b70ac45`：

```text
mixin_key = ea1db124af3c7062474693fa704f4ff8
params    = {"foo":"114","bar":"514","zab":"1919810","wts":1730000000}
query     = bar=514&foo=114&wts=1730000000&zab=1919810
w_rid     = b975cdae42beb07a9366fc5d6955e5aa
```

完整向量（含中文、空格、需过滤字符、仅 wts 四种情况）见 [`shared/contract/wbi-vectors.json`](../contract/wbi-vectors.json)。两端单测必须逐条断言 `expectedQuery` 与 `expectedWRid`。

### 4.4 实现注意

- 只签名**参与请求**的参数；空值参数不要带，`null` 不要带。
- 参数值统一 `str()`；布尔用 `true`/`false`；整数不要输出 `1.0`。
- `wts` 与服务器偏差 > 5 分钟会失败，用系统时间但允许 NTP 校正后的偏移。
- 签名后的 `w_rid` 放在 query 末尾，便于日志对比。
- 不要对 Cookie 或 Header 签名。

---

## 5. 接口清单

「签名」列：✅ 需要 WBI；⚠️ 可能已迁移，遇 `-403` 补签名；❌ 不需要。

### 5.1 用户

| 功能 | 请求 | 签名 | 登录 | 关键参数 |
| --- | --- | --- | --- | --- |
| 当前用户 | `GET /x/web-interface/nav` | ❌ | 可选 | — |
| 用户名片 | `GET /x/web-interface/card` | ❌ | 否 | `mid` |
| 投稿列表 | `GET /x/space/wbi/arc/search` | ✅ | 可选 | `mid`、`pn`、`ps`、`order=pubdate\|click`、`keyword` |
| 关注列表 | `GET /x/relation/followings` | ❌ | 是 | `vmid`、`pn`、`ps` |

UP 主投稿接口对 `Referer` 与 `buvid3` 敏感，且可能需要 `dm_img_*` 系列参数（前端指纹）。首版策略：只请求必要参数；`-352` 时退避并提示，**不**伪造指纹参数。

### 5.2 视频与播放

| 功能 | 请求 | 签名 | 登录 | 关键参数 |
| --- | --- | --- | --- | --- |
| 视频信息 | `GET /x/web-interface/view` | ❌ | 否 | `bvid` 或 `aid` |
| 播放地址 | `GET /x/player/wbi/playurl` | ✅ | 建议 | `bvid`、`cid`、`qn`、`fnval=4048`、`fourk=1` |
| 播放器信息 | `GET /x/player/wbi/v2` | ✅ | 建议 | `bvid`、`cid`（字幕、弹幕配置、分 P） |
| 相关推荐 | `GET /x/web-interface/archive/related` | ❌ | 否 | `bvid` |
| 视频详情聚合 | `GET /x/web-interface/view/detail` | ❌ | 否 | `bvid`（含 tags、related、reply） |

`view` 的 `data.pages[]` 给出分 P 的 `cid`、`part`、`duration`；播放前必须拿到目标分 P 的 `cid`。

### 5.3 搜索

| 功能 | 请求 | 签名 | 登录 | 关键参数 |
| --- | --- | --- | --- | --- |
| 分类搜索 | `GET /x/web-interface/wbi/search/type` | ✅ | 否 | `search_type=video`、`keyword`、`page`、`page_size`、`order`、`duration` |
| 综合搜索 | `GET /x/web-interface/wbi/search/all/v2` | ✅ | 否 | `keyword`、`page` |
| 搜索建议 | `GET https://s.search.bilibili.com/main/suggest` | ❌ | 否 | `term`、`main_ver=v1` |

`order`：`totalrank`（综合）、`click`（播放）、`pubdate`（最新）、`dm`（弹幕）、`stow`（收藏）。
`duration`：`0` 全部、`1` <10 分钟、`2` 10–30 分钟、`3` 30–60 分钟、`4` >60 分钟。

目前播放库不直接使用时长筛选；编辑器做资源浏览时按 `1/2/3/4` 传值。

### 5.4 热门与排行

| 功能 | 请求 | 签名 | 登录 | 关键参数 |
| --- | --- | --- | --- | --- |
| 综合热门 | `GET /x/web-interface/popular` | ⚠️ | 否 | `ps`、`pn` |
| 排行榜 | `GET /x/web-interface/ranking/v2` | ⚠️ | 否 | `rid`、`type=all\|origin\|rookie` |

`rid` 常用值：0 全站、1 动画、3 音乐、4 游戏、5 娱乐、36 科技、188 数码、211 美食、217 动物圈。

### 5.5 收藏与合集

| 功能 | 请求 | 签名 | 登录 | 关键参数 |
| --- | --- | --- | --- | --- |
| 收藏夹内容 | `GET /x/v3/fav/resource/list` | ❌ | 是 | `media_id`、`pn`、`ps`、`platform=web` |
| 我的收藏夹列表 | `GET /x/v3/fav/folder/created/list-all` | ❌ | 是 | `up_mid` |
| 合集内容 | `GET /x/polymer/web-space/seasons_archives_list` | ❌ | 否 | `mid`、`season_id`、`page_num`、`page_size` |
| 系列内容 | `GET /x/series/archives` | ❌ | 否 | `mid`、`series_id`、`pn`、`ps` |

收藏夹权限：私密收藏夹必须登录且为本人；他人私密夹返回 `-403`。管理器在导入收藏夹时需提示"仅本人可见"。

> 合集 tab 分组：`seasons_archives_list` 只返回平铺视频（无 tab 信息）。合集若带 tab，用 `view` 接口的 `data.ugc_season.sections[]` 获取：每个 section 有 `title`（tab 名）与 `episodes[]`（该 tab 下的视频，含 `bvid` / `cid` / `title` / `arc` / `pages[]`）。`pages.length > 1` 表示多 P 视频组。编辑器据此按 tab 建子目录，播放器据此区分单 P / 多 P。

### 5.6 番剧

| 功能 | 请求 | 签名 | 登录 | 关键参数 |
| --- | --- | --- | --- | --- |
| 季信息 | `GET https://api.bilibili.com/pgc/view/web/season` | ❌ | 否 | `season_id` |
| 分节信息 | `GET https://api.bilibili.com/pgc/web/season/section` | ❌ | 否 | `season_id` |
| 剧集播放地址 | `GET https://api.bilibili.com/pgc/player/web/playurl` | ⚠️ | 是 | `avid`、`cid`、`ep_id`、`qn`、`fnval=4048` |

`season` 返回 `result.episodes[]`（正片）、`result.section[]`（PV/花絮），字段 `id` 即 `ep_id`、`cid`、`aid`、`cover`、`title`、`long_title`。

未登录只能试看；付费/大会员内容返回 `87007`，地区限制返回 `87008`。播放器只展示"无法播放 + 原因"，不实现任何绕过。

### 5.7 直播

| 功能 | 请求 | 签名 | 登录 | 关键参数 |
| --- | --- | --- | --- | --- |
| 直播间信息 | `GET https://api.live.bilibili.com/xlive/web-room/v1/index/getInfoByRoom` | ❌ | 否 | `room_id` |
| 直播流地址 | `GET https://api.live.bilibili.com/xlive/web-room/v2/index/getRoomPlayInfo` | ⚠️ | 否 | `room_id`、`protocol=0,1`、`format=0,1,2`、`codec=0,1`、`qn=10000`、`platform=web` |
| 分区直播列表 | `GET https://api.live.bilibili.com/xlive/web-interface/v1/second/getList` | ❌ | 否 | `platform=web`、`parent_area_id`、`page` |

取流：优先 `http_stream` + `flv`，回退 `http_hls` + `ts/fmp4`；音视频已复用。`live_status=0` 表示未开播，展示回放或"未开播"。

### 5.8 弹幕

| 功能 | 请求 | 签名 | 登录 | 关键参数 |
| --- | --- | --- | --- | --- |
| 分段弹幕（推荐） | `GET /x/v2/dm/web/seg.so` | ❌ | 否 | `type=1`、`oid=cid`、`pid=aid`、`segment_index` |
| 旧版 XML | `GET https://comment.bilibili.com/{cid}.xml` | ❌ | 否 | — |

`seg.so` 返回 **protobuf** 二进制（`DmSegMobileReply`），不是 JSON。每段 6 分钟，按 `cid` + 分 P 缓存。

字段（仅列使用的）：

| 字段 | 编号 | 说明 |
| --- | --- | --- |
| `elems[].id` | 1 | 弹幕 ID |
| `elems[].progress` | 2 | 出现时间，毫秒 |
| `elems[].mode` | 3 | 1/2/3 滚动，4 底部，5 顶部 |
| `elems[].fontsize` | 4 | 字号档位 |
| `elems[].color` | 5 | RGB 整数 |
| `elems[].content` | 7 | 文本 |
| `elems[].ctime` | 8 | 发送时间戳 |
| `elems[].weight` | 9 | 权重（影响屏蔽） |
| `elems[].pool` | 11 | 弹幕池 |
| `elems[].idStr` | 12 | 字符串 ID |

首版只渲染 `mode 1/4/5`、按 `weight` 与屏蔽词过滤；不实现发送。

### 5.9 历史与动态

| 功能 | 请求 | 签名 | 登录 | 关键参数 |
| --- | --- | --- | --- | --- |
| 观看历史 | `GET /x/web-interface/history/cursor` | ⚠️ | 是 | `max`、`view_at`、`business`、`ps` |
| 用户动态 | `GET /x/polymer/web-dynamic/v1/feed/space` | ❌ | 否 | `host_mid`、`offset`、`timezone_offset=-480` |
| 关注动态 | `GET /x/polymer/web-dynamic/v1/feed/all` | ❌ | 是 | `type=video`、`page`、`offset` |
| 追番列表 | `GET /x/space/bangumi/follow/list` | ❌ | 是 | `type=1`、`follow_status=0`、`vmid`、`pn`、`ps` |

---

## 6. 播放取流

### 6.1 fnval

位掩码，按需组合：

| 位 | 值 | 含义 |
| --- | --- | --- |
| 1 | 1 | `durl`（MP4/FLV 分段） |
| 4 | 16 | DASH |
| 6 | 64 | HDR |
| 7 | 128 | 4K |
| 8 | 256 | 杜比音频 |
| 9 | 512 | 杜比视界 |
| 10 | 1024 | 8K |
| 11 | 2048 | AV1 |

首版固定 `fnval=4048`（DASH + 4K + 8K + HDR + 杜比 + AV1），需要兼容老设备时追加 `fnval|=1` 取 `durl` 回退。

实测（未登录）：请求 `qn=80` 时 `data.quality=64`，`accept_quality=[112,80,64,32,16]`，但 DASH 只返回 480P/360P 轨；登录后才可能出现 720P+。

### 6.2 清晰度 qn

| qn | 清晰度 | 备注 |
| --- | --- | --- |
| 16 | 360P | 未登录常见上限 |
| 32 | 480P | 未登录常见上限 |
| 64 | 720P | 登录可看 |
| 74 | 720P60 | 登录 + 部分稿件 |
| 80 | 1080P | 登录 |
| 112 | 1080P+ | 大会员 |
| 116 | 1080P60 | 大会员 |
| 120 | 4K | 大会员 |
| 125 | HDR | 大会员 |
| 126 | 杜比视界 | 大会员 |
| 127 | 8K | 大会员 |

实际可用列表看 `data.accept_quality[]`；请求的 qn 不可用时服务端会降级并在 `data.quality` 返回实际值。

### 6.3 DASH 响应

```json
{
  "code": 0,
  "data": {
    "quality": 80,
    "timelength": 312000,
    "accept_quality": [80, 64, 32, 16],
    "dash": {
      "duration": 312,
      "video": [
        {
          "id": 80,
          "baseUrl": "https://upos-sz-mirrorcos.bilivideo.com/…/video.m4s",
          "backupUrl": ["https://upos-…"],
          "bandwidth": 2100000,
          "codecid": 7,
          "width": 1920,
          "height": 1080,
          "frameRate": "30"
        }
      ],
      "audio": [
        {
          "id": 30280,
          "baseUrl": "https://upos-…/audio.m4s",
          "backupUrl": ["…"],
          "bandwidth": 192000,
          "codecid": 0
        }
      ]
    }
  }
}
```

播放器策略：

1. 选 `id` ≤ 目标 qn 的最高视频轨；音轨选最高码率。
2. 视频轨与音轨分离，需 ExoPlayer `MergingMediaSource` 合并；切换清晰度只重建视频轨。
3. `baseUrl` 失效时依次尝试 `backupUrl`。
4. URL 有时效（约 2 小时），缓存 key 用 `bvid+cid+qn` 且 TTL ≤ 90 分钟。
5. AV1（`codecid=13`）在低端机可能不支持，按设备能力过滤。

### 6.4 播放器信息

`player/wbi/v2` 提供：

- `data.subtitle.subtitles[]`：字幕列表，`subtitle_url` 为 JSON（`//` 开头需补 `https:`）。
- `data.danmaku`：弹幕配置（是否开启、字号、透明度默认值）。
- `data.view_points`：章节看点。
- `data.last_play_time`：上次播放进度（登录时）。

---

### 6.5 桌面预览：MP4 durl

BiliManager 的预览播放不走 DASH，而是取合并好的 MP4：

```http
GET https://api.bilibili.com/x/player/wbi/playurl
    ?bvid=…&cid=…&qn=32&fnval=1&fourk=0&w_rid=…
```

- `fnval=1` 返回 `data.durl[].url`（MP4，H.264 + AAC 同文件）。
- `qn=32` 为 480P 档，未登录实测返回 360P（`data.quality=16`，640×360）。
- `durl[0].size` 可到十几 MB；支持 `Range`，可边下边播。
- **CDN 强制校验 `Referer`**：不带时 HTTP 403。桌面播放器不能自定义 Header，因此 BiliManager 起本地 `StreamProxy` 转发请求并补 `Referer/Origin/UA`。
- 并非所有稿件都有 `durl`；DASH-only 稿件会返回空数组，预览提示失败并可用浏览器打开。
- 播放器端（Android）仍使用 DASH，不用这一节。

实测：

```text
quality=16  format=mp4  durl=1  size=17,605,227
Range bytes=0-1023 -> 206 video/mp4
```

## 7. 错误码

| code | 含义 | 处理 |
| --- | --- | --- |
| 0 | 成功 | — |
| -101 | 账号未登录 | 清除登录态，触发扫码 |
| -102 | 账号被封停 | 提示，禁止重试 |
| -111 | CSRF 校验失败 | 仅写操作；刷新 `bili_jct` |
| -400 | 请求错误 | 参数问题，记日志，不重试 |
| -403 | 权限不足 | 私密内容/付费内容，提示原因 |
| -404 | 无此项 | 内容不存在 |
| -412 | 请求被拦截 | 退避；不要立即重试 |
| -352 | 风控校验失败 | 退避 + 刷新 WBI key + 校验 buvid |
| -509 | 请求过于频繁 | 退避 30 s |
| 62002 | 稿件不可见 | 提示 |
| 62004 | 稿件审核中 | 提示 |
| 87007 | 大会员专享 | 提示开通，不绕过 |
| 87008 | 地区限制 | 提示不支持 |

映射为端上统一错误类型：`AuthRequired`、`PermissionDenied`、`RiskControl`、`NotFound`、`RateLimited`、`Network`、`Server`、`Unknown`。UI 只展示一句话 + 重试入口。

---

## 8. 风控与稳定性

1. **像正常客户端**：固定 UA、正确 Referer、复用 buvid、保持 Cookie 一致。
2. **缓存优先**：列表 5 分钟、播放地址 90 分钟、弹幕分段 24 小时、图片交给磁盘缓存。
3. **退避而非重试风暴**：`-352/-412/-509` 一律指数退避，且同屏最多 1 个重试。
4. **不做指纹伪造**：不实现 `dm_img_*`、`exclimbwuzhi`、验证码打码。
5. **失败降级**：列表失败展示缓存；播放失败提示"换个清晰度/稍后再试"。
6. **可观测**：记录 endpoint、code、耗时、是否命中缓存；**不记录** Cookie、完整 URL 查询串（含签名）。

---

## 9. 两端分工

| 能力 | BiliPlayer | BiliManager |
| --- | --- | --- |
| 扫码登录 | ✅ | ✅ |
| 浏览/搜索选材 | 只读（播放库、搜索） | ✅ 主要入口 |
| 取播放地址 | ✅ | 仅预览封面/时长，不播放 |
| 弹幕 | ✅ 渲染 | ❌ |
| 收藏/合集/番剧列表 | ✅ | ✅ 导入资源 |
| 历史 | ✅ | 只读参考 |
| WBI | Dart 实现 | Python 实现 |
| 测试向量 | `wbi-vectors.json` | 同左 |

---

## 10. M2 联调验证清单

逐项实测并记录到 `shared/contract/api-smoke.json`（字段：`endpoint`、`wbi`、`login`、`http`、`code`、`notes`）：

- [ ] `finger/spi` 返回 `b_3/b_4`，写入 Cookie 后 `nav` 正常
- [ ] 二维码申请 + 轮询四种状态
- [ ] 登录后 `nav.isLogin=true`，`wbi_img` 可取 key
- [ ] WBI 向量逐条通过（两端）
- [ ] `view` 取 `cid`，`playurl` 取 DASH 双轨并可播放
- [ ] 未登录/登录/大会员三种 qn 上限差异
- [ ] 搜索 `order`/`duration` 映射正确
- [ ] 收藏夹（公开/私密/他人）权限表现
- [ ] 番剧 `season` → `episodes[].cid` → `pgc/playurl`
- [ ] 直播 `getInfoByRoom` → `getRoomPlayInfo` 取 FLV/HLS
- [ ] 弹幕 `seg.so` protobuf 解析（首段/末段/空段）
- [ ] `-352` 触发条件与退避效果
- [ ] 播放地址过期后的 `backupUrl` 回退

> 结论以实测为准；若某接口已变更，更新本文与两端实现，并同步 `api-smoke.json`。
