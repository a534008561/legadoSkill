# 黄果剧场新版（huangguoai.world）视频/图集订阅源：HLS 三相取流、跨线路 blob 重写与季数识别

> 261201 实战沉淀。站点：`huangguo-publish.com`（发布页）→ `huangguoai.world`（国内直连）/ `huangguo.video`（主站）。
> 成品：`examples/黄果剧场_huangguoai.world_订阅源.json`（type=0 WebView 型，LT + E 双端落库 0 字段差异）。
> 前置认知：`references/方法-订阅源图文视频混合正文与两步票据HLS.md`（ruleDescription 必须留空、正文自包含 HTML、coverDecodeJs 等）。

---

## 一、站点结构与发布页

### 1. 发布页是纯静态 HTML，没有 JS 拉取

`https://huangguo-publish.com/` 的线路直接写在 DOM 里：

```html
<ol id="sites">
  <li class="site" data-host="huangguoai.world">
    <div class="host">huangguoai.world<span class="badge">推荐</span></div>
    <a class="go" href="https://huangguoai.world/">进入</a>
  </li>
  <li class="site" data-host="huangguo.video">…</li>
</ol>
```

发布页自身只用 `new Image()` 探测 `https://<host>/assets/img/favicon.png?probe=` 来排序。
登录面板解析用 Jsoup：

```js
var doc = Packages.org.jsoup.Jsoup.parse(body);
var lis = doc.select('li.site[data-host]');
for (...) {
  var host = String(li.attr('data-host')).trim();
  var a = li.select('a.go').first();
  var href = a ? String(a.attr('href')) : '';
  var base = href.indexOf('http') === 0 ? trim(href) : 'https://' + host;
  arr.push(base);
}
```

**兜底**：`Packages` 不可用/站点改版时，用正则 `data-host="([a-z0-9\.\-]+)"` 再扫一遍。

### 2. huangguo.video 的「半可用」形态（重要）

用机房 IP 实测：

| 路径 | huangguo.video |
|---|---|
| `/`、`/video/...`、`/series/...`（HTML 页面） | **403 Cloudflare "Attention Required"** |
| `/uploads/...`（m3u8 / ts / cover） | 200，nginx 直出 |
| `/assets/scripts/vendor/hls.min.js` | 200 |

所以「线路2」可以取播放清单与播放器脚本，但**不能取视频页 HTML**。
线路池不要因为 `/` 403 就把 huangguo.video 判死：测速探针用 `/robots.txt`（333B，200）或 `/assets/img/favicon.png`（7.5KB）。

### 3. UA 是硬门槛

无 UA（curl 默认）或 `curl/8.x`：首页、m3u8、key 全部 **403**；Chrome Android / Desktop UA：全部 200。
书源 `header` 必须写 UA；WebView 自身 UA 也必须是浏览器 UA（Legado 默认满足）。

---

## 二、页面结构（列表 / 剧集 / 视频 / 图集）

### 1. 列表卡片

页面 | 卡片选择器 | 说明
---|---|---
`/updates`、`/videos`、`/ranking*` | `article.video-card` | 排行页外面还有 `li.ranking-item`，选 article 即可
`/photos` | `article.photo-card` | 图集
`/search?q=` | `article.search-content-card` | 内容结果；角色/创作者另有 `role-card`/`creator-card`

卡片内通用字段：
- 标题：`p.font-card-title`（或 `img@alt`）
- 链接：第一个 `a[href]` → `/series/…`、`/video/…`、`/photo/…`
- 封面：`img.video-cover-img@src` / `img.photo-cover-img@src`（**普通 webp，不是加密图**）
- 集数：`.cover-pill-text`（"更新至第N集"）
- 元信息：`.font-mono-meta`（"连续剧 · 连载中 · 351 次下载"）
- 会员：`.hg-card-tag--vip`

> 坑：`.cover-pill-text` 元素**同时带** `.font-mono-meta`，两条都取会得到 "更新至第10集 · 更新至第10集"。`rulePubDate` 内必须 `if (mt !== pt)` 去重。

### 2. 剧集详情页 `/series/{id}`

- 标题：`h1`
- 封面：`.series-cover img@src`
- 简介：`.series-hero-body .whitespace-pre-wrap`
- 状态：`.series-hero-body p.font-mono-meta` —— **坑：第一个是 "SERIES" 小标**，必须遍历找含"集/连载/完结"的那条
- 标签：`.series-hero-body a[href*=tags=]`
- 选集：`[data-episode-list] a`，`title="第N集 · M:SS"`，VIP 集 class 带 `has-vip`
- 会员提示：`[data-vip-note]`（"非会员可试看前 1/5（最多 90 秒）"）

### 3. 单集视频页 `/video/{vid}`

`[data-hg-player]` 上带：
- `data-content-id="11965"`（数字内容 id）
- `data-hls="/uploads/content/video/11965/master.m3u8"`
- `data-series-url="/series/ytw98b05"`
- 页面里也同样有完整 `[data-episode-list]`，当前集 chip 带 `is-current`

> **关键坑**：`data-hls` 里的数字 id 是**当前集专属**的。播放器若把它缓存成全局 `D.hlsPath` 给所有集复用，点"下一集"会一直播放第一集。正解：只有 `e.vid === D.vid` 时才用 `D.hlsPath`，其它集重新取 `/video/{vid}` 解析。

### 4. 图集页 `/photo/{id}`

```html
<div class="slide" data-src="/uploads/photo/3634/display/001.webp?v=1"
     data-original="/uploads/photo/3634/001.webp?v=1"
     data-video="/uploads/photo/3634/video/001.mp4?v=1"></div>
```

25 张左右，`display` 是展示图、`original` 是原图、`data-video` 是可选的竖屏 mp4。
正文自绘图集查看器：竖向懒加载 + 点击原图灯箱 + 左右滑动 + 视频弹层即可。

### 5. 搜索

- URL：`/search?q={key}`；**`page` 参数无效，翻页参数是 `content_page=N`**
- 站点硬限制：**关键词至少 2 个字符**，单字只显示"至少需要 2 个字符"，不出结果
- 结果页有"内容"和"角色"两段；`article.search-content-card` 只取内容段
- 分页：`<a href="/search?q=…&amp;content_page=2" rel="next">下一页</a>`

---

## 三、播放链路（HLS 三相）

### 1. master.m3u8

```
#EXT-X-STREAM-INF:BANDWIDTH=557520,RESOLUTION=852x480,NAME="480p"
480p/index.m3u8?n=1796134843.720.0.1.ad6faac2...
#EXT-X-STREAM-INF:BANDWIDTH=876525,RESOLUTION=1280x720,NAME="720p"
720p/index.m3u8?n=…
```

master 本身用相对路径；`?n=` 是**每次请求现签**的短时效 token。书源不要缓存 master 文本，播放时现取即可。

### 2. 变体 playlist

```
#EXT-X-KEY:METHOD=AES-128,URI="/api/hls_key/11390.1796135066.ecaab4cf…",IV=0xdde7…
#EXTINF:8.533333,
https://cdn.huangguoai.world/uploads/content/video/11390/720p/seg_00000.ts?md5=…&expires=…
```

- key 是 **16 字节 AES-128**，URI 是**根路径**（相对播放清单的 origin）
- 分片是**绝对 URL**，在 `cdn.huangguoai.world`，带 `md5` + `expires`

### 3. key / 分片的鉴权

- `/api/hls_key/...`：必须浏览器 UA；**Referer 可能被校验**（同一 key 在不同时间一次 403、一次 200，最稳的是让 WebView 同源请求自动带 Referer）
- key 与应用层 host 无关：从 huangguo.video 的变体清单拿到的 key URI，在 huangguoai.world 上同样能取到 16 字节
- 分片 CDN：`Access-Control-Allow-Origin` **回显请求 Origin**（`https://huangguoai.world` 或 `https://huangguo.video` 都行），MSE 跨域可播
- `/api/preview-token`：返回 `{"ok":true,"token":"…","expires_in":600}` 并种 `hg_preview` Cookie；免费内容不带 token 也能取 key，但带上更稳（站点自己的播放器会给 key 请求加 `X-Preview-Token` 且 `withCredentials=true`）

### 4. VIP 是「截断试看」

会员剧的选集 chip 带 `has-vip` / `VIP` 角标。即使游客能拿到 `data-hls`，变体 playlist 也被服务端**截到前 1/5（至少 10 秒、最多 90 秒）**。
书源侧只能标注 VIP 并提示"仅试看"，无法绕过；不要把它误判成"播放失败"。

---

## 四、订阅源规则设计

### 1. sortUrl：24 个直入口，不写死页码

```
🆕 最近更新::{{HGX_BASE(source,java)}}/updates
🎬 全部视频::{{HGX_BASE(source,java)}}/videos?category=all
📺 连续剧::{{HGX_BASE(source,java)}}/videos?category=3
🎵 MV/音乐剧::…/videos?category=1
🎞 短片::…/videos?category=2
✂️ 片段::…/videos?category=4
🔥 热播榜::…/ranking
🆕 新剧榜::…/ranking/new
📈 飙升榜::…/ranking/rising
⭐ 好评榜::…/ranking/good
⬇️ 下载榜::…/ranking/download
🖼 图集::…/photos
🏷 人妻::…/videos?tags=2   （其余 11 个题材同理）
```

`HGX_BASE(s,j)` 只读 `source.get('hgRssLine')`，没有再退回默认；**不做每次请求的探活**（旧黄果源每 30 分钟探活，会拖慢列表）。

### 2. ruleNextPage：跟随站点自己的 rel=next（推荐）

```js
@js:
(function () {
  try {
    var h = '';
    try { h = String(result || ''); } catch (e0) {}
    if (!h) { try { h = String(src || ''); } catch (e1) {} }
    var doc = Packages.org.jsoup.Jsoup.parse(h);
    var a = doc.select('a[rel=next]').first();
    if (!a) return '';
    return String(a.attr('href') || '').replace(/&amp;/g, '&');
  } catch (e) { return ''; }
})()
```

好处：
- 榜单页没有 rel=next → 自动停，不会像 `ruleNextPage=PAGE` 那样把 `?page=2` 反复取同一页
- 搜索页自动跟随 `content_page=2`
- 站点以后加页/改页码，规则不用动（符合"不要写死页码上限"）

### 3. ruleContent：一条规则分三态

`ruleDescription` **必须为空**（非空会直接走 CachedContent，完全跳过 ruleContent）。

`src` 是文章 HTML，`baseUrl` 是文章绝对 URL。用 Jsoup 解析后分三态：

- `/photo/` → 图集模板 `HGX_PHOTO_TPL`
- `/series/` → 解析 `[data-episode-list]` 生成 `eps[]`，`cur=1`
- `/video/` → 除 `eps[]` 外，带上当前页的 `data-hls`/`data-content-id`，并按 `is-current`/vid 匹配 `cur`

数据对象（注入播放器模板）：

```js
{
  kind:'video', t, d, cov, st, tags,
  sid,            // 剧集主页（季数切换用）
  cur,            // 当前集
  hlsPath, cid, vid,  // 仅 /video/ 页有；播放器只对 vid === D.vid 复用
  eps:[{n,v,du,vip}],
  host, hosts, q:'720', autoplay:false
}
```

`hosts` = 文章所在线路 + `source.get('hgLines')` + 快照 `[huangguoai.world, huangguo.video]`，去重取前 8 条。

### 4. ruleImage 要用 baseUrl 拼绝对

RSS 的 `RssParserByRule` 用 **sourceUrl**（书源主键）而不是当前线路给图片补全，所以 `ruleImage` 必须自己用 `baseUrl`（=当前 sortUrl）取 origin：

```js
var m = String(baseUrl || '').match(/^https?:\/\/[^\/]+/);
return (m ? m[0] : 'https://huangguoai.world') + (s.charAt(0) === '/' ? s : '/' + s);
```

否则切到线路2后，列表封面仍然指向线路1。

---

## 五、播放器：同源直连 + 跨线路 blob 重写

### 1. 同源（线路 = 文章所在 host）

```
hls.loadSource(pageHost + hlsPath)
```

hls.js 直接请求 master → 变体 → key（同源，自动 Referer）→ CDN 分片（ACAO 回显）。
`xhrSetup` 只对 `/api/hls_key/` 加 `withCredentials=true` + `X-Preview-Token`。

### 2. 跨线路（线路 ≠ 文章 host）

master / 变体 / key **都没有 CORS 头**，浏览器直接 XHR 必被拦。正解：

1. 用 `preloadJs` 暴露的 `ajaxAwait`（App OkHttp，不受 CORS 限制）取 master 文本
2. 按 `RESOLUTION` 选 480p/720p，解析出变体相对路径；用 `resolveUrl(masterUrl, 变体)` 得到变体绝对 URL
3. 再 `ajaxAwait` 取变体文本
4. **只把 `#EXT-X-KEY` / `#EXT-X-MAP` 的 URI 重写到文章所在 host**（同源才能取 key）：
   - `http…` 原样
   - `/…` → `keyOrigin + path`
   - 其它 → 相对变体 URL 解析
5. 分片行是绝对 CDN URL，原样保留（不要再拼 host）
6. `new Blob([fixed], {type:'application/vnd.apple.mpegurl'})` → `URL.createObjectURL` → `hls.loadSource(blobUrl)`

> blob playlist 在 Android WebView + hls.js 下可正常加载；关键是**所有相对 URI 必须提前改成绝对**，否则会相对 `blob:` 解析失败。
> 线路2 的边缘情况：如果文章 host 完全不可达（缓存正文离线打开），key 也取不到；此时提示用户回线路1。

### 3. 线路自动兜底

`start(ep)` 从用户选中的线路开始环形尝试；失败换下一条。hls.js fatal 错误时：
- 第 1 次：切到下一条线路 + 清 `hgx_meta_<vid>` 缓存，重试
- 第 2 次：再重试
- 之后：提示"换直链/换线路"

> 坑：`start()` 里不能无条件 `retry=0`，否则错误回调里再调 `start` 会无限重试。加第三参 `isRetry`，只有用户主动播放/换集/换线才清零。

### 4. 清晰度

- 同源：master 有 480p/720p 两个 level，`MANIFEST_PARSED` 后按 `qPref` 设 `startLevel/currentLevel/autoLevelCapping`
- 跨线路：变体是直接取的单条，切清晰度必须重新走一遍 master/变体。用 `usingMirror` 标记区分。

### 5. 季数切换（同系列）

站点没有"季"字段，第二季是独立 `/series/{id}`。做法：

1. 标题正则剥离季后缀：`第[一二三四五六七八九十百零〇0-9]+季` / `Season N` / `SN`
2. 用 base 标题走站内 `/search?q=base`（同源 XHR）
3. 只保留 **以 base 开头** 且剩余部分为空或纯季后缀的结果（否则"人妻交换游戏"会被误判成"交换游戏"的一季）
4. 结果缓存 localStorage 6 小时（避免每次打开都搜一次触发风控）
5. 点季 → 取新 `/series/{id}` 页，DOMParser 重新解析 eps/标题/封面/简介，重置到第 1 集
6. **切换季时必须清空 `D.hlsPath/cid/vid`**，否则会把上一季某集的 data-hls 复用到新季

### 6. 连续播放勾选框

`<input type=checkbox id=auto>`，默认开，localStorage 记忆。`ended` 三分支：
- 最后一集 → 只提示"已经是最后一集，播放结束"，不发起任何请求
- 非最后 + 勾选 → 播下一集
- 非最后 + 未勾选 → 只提示"本集播放结束（连续播放未勾选）"

---

## 六、调试与验证（LAN WebSocket）

### 1. RSS 调试通道

`ws://192.168.10.2:1123/rssSourceDebug`（LT）/ `1126`（E），握手头：
```
x-legado-token: <token>
Sec-WebSocket-Protocol: legado, legado.token.<base64url(token) 去 =>
```
发 `{"tag":"<bookSourceUrl>"}`。

### 2. WS 只调试「默认流程」，不认 key

`RssSourceDebugWebSocket` 只把 `tag` 传给 `Debug.startDebug(scope, source)`：
- 用 `sortUrls().first()` 抓列表
- 用第一条文章抓正文

所以想看某个 `/video/` 页的正文，**不能**在 JSON 里塞 key。两个办法：
1. 临时把 `ruleLink` 改成 `@js:'/video/xxxxx'`（首条文章强制指向目标页），debug 完再还原
2. 临时把目标页作为第一条 sortUrl（适合图集/搜索页）；`/video/`、`/series/` 页本身没有 `article.video-card`，不适合当列表

### 3. 保存后第一次 WS 连不上（HTTP 500）

LAN `/saveRssSources` 成功后立刻连 WS，服务端可能抛 500。**等 4~6 秒重试一次**即可；不要以为源坏了。

### 4. 大帧会被丢

正文 HTML > ~32KB 时 WS 可能只打印到 `<html>` 或直接不打印。验证正文规则用**小日志探针**：

```js
try { java.log('HGXOUT len=' + outHtml.length + ' head=' + outHtml.substring(0, 40)); } catch (e) {}
```

看 `len=/head=` 是否正常，验证完删掉。不要用大 HTML 判断规则是否成功。

### 5. MCP 与 RSS 的边界

`mcp__LegadoTEAM__save_source` / `debug_source` / `eval_js` 都只认**书源**（BookSource）。
RSS 订阅源：
- 落库：LAN `POST /saveRssSources`，body 必须是**数组**
- 调试：LAN WS `rssSourceDebug`
- 回读：`GET /getRssSources`，逐字段 diff

E 版没有 `enableReadRecord` 字段，Gson 会忽略；其余字段 LT/E 同名。

---

## 七、已知限制

1. **搜索单字无效**：站点硬限制 ≥2 字符；书源无法绕过（可在源注释里说明）。
2. **VIP 只能试看**：服务端截断，非会员最多 90 秒；播放器已标注 VIP，不是 bug。
3. **线路2 依赖文章 host 可达**：key 必须同源；文章 host 完全不可达时线路2 只能取到清单、取不到 key。
4. **正文是永久缓存**：改了播放器模板后，旧文章不会自动更新；刷新列表（`ruleNextPage` 非空会 `clearOld`）或手动重进可重建。
5. **播放器需真机实测**：本环境无 Android WebView，hls.js/MSE 的最终播放行为需在 Legado APP 内点开一集确认。
