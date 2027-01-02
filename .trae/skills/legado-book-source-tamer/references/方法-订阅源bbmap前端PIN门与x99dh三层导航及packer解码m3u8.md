# 方法：订阅源 bbmap 前端 PIN 门 + x99dh 三层导航 + packer 解码 m3u8 + Referer 播放器（MissAV 261117 蓝本）

> 来源：2026-11-17 MissAV 订阅源（sourceUrl=`https://www.missav9.net/cn`）制作全程。
> 适用：视频订阅源（RssSource type=2）从"发布页带访问码"到"m3u8 能播放"的完整链路。

---

## 一、站点链路全景（四层）

用户给的 `https://bb.bbmap.top/b20fc3b2551ec7c3`（访问码 123456）是**纯前端 PIN 门**，不是内容站：

1. **bbmap PIN 门**：返回 19KB HTML，脚本里 `md5(pin+"salt").substr(0,16)` 与 URL 中的 16 位 hash 比对，通过则 `showNavigation()` 把 iframe 指向 `targetUrl='https://x99dh.com/?ref='+window.location.href`。
   - ★ 该校验是**纯前端**的：服务端不校验 PIN。实测 `md5("123456salt")` 前16位 = `207acd61a3c1bd50` ≠ URL hash `b20fc3b2551ec7c3`，但页面仍可提取出 targetUrl。**不要被 hash 不匹配迷惑**（本源作者重新生成 URL 时换了 hash，密码仍是 123456）。
   - ★ App eval_js 环境**没有 `java.md5`**（TypeError 找不到函数 md5）；需要 MD5 时用 Python 离线算或 JS 实现。
2. **x99dh.com 双层 AES-GCM**（镜像域探测跳转器）：返回 hex 混淆 `!function(h,s,i){...}("hex串")`，hex→decode 得 L1 JS；L1 用 `key=XOR(b64,b64)`, 独立 `iv16`, `ct含tag` 做 AES-GCM 解出 L2 JS；L2 用 `uk=XOR(Uint8Array,Uint8Array)` + `sealed=iv12+ct+tag16` 解出 5 个镜像域（x99dh.lat/net/cc/pro/github.io），`boot()` 测延迟跳最快者。**注意：这层解出的镜像域 ≠ 站点线路**。
3. **x99dh.github.io 静态导航 JSON**（这才是线路池）：93KB 页，`encodedData = '<base64>'`，`decodeURIComponent(java.base64Decode(...))` → JSON 数组（31 站）。按 `name==='MissAV'` 取 `urls[]`（实测 42 条线路）+ `url`（默认 `https://www.missav9.net/cn`）。
   - ★ **发布页解析的终点是 github.io 导航 JSON，不是 AES 层**。AES 层只是镜像选线。做线路面板时直接抓 `https://x99dh.github.io/` 取 `encodedData` 即可，不必复刻两层 AES（我保留了 AES 解码工具备用，但主线用 github.io）。
4. **站点本体** `www.missav9.net/cn`：`/cn` 会 302 到 `/dm247/cn`（语言路径前缀），270KB 完整 SSR 页，无需登录（游客可看）。

---

## 二、站点结构与规则（已实测）

| 项 | 值 |
|---|---|
| UA | 必需，完整 Chrome UA（`header` 字段） |
| 搜索 | `GET /cn/search/{encodeURIComponent(key)}?page=N`，Alpine.js 搜索框 `x-ref="search"`，脚本里 `` `/${locale}/search/${keyword}` `` |
| 列表卡片 | `.grid > div`（12个/页） |
| 标题 | `a.text-secondary@text` |
| 链接 | `.thumbnail a@href`（`/cn/{slug}` 单段，如 `/cn/fc2-ppv-1043861`） |
| 封面 | `img@data-src`（`src` 是 base64 1px 占位，必须取 data-src） |
| 时长 | `span@text`（如 `0:49:45`，放进 rulePubDate） |
| 分页 | `a[rel="next"]` → `?page=2`；用 `ruleNextPage=page` + URL 拼 `{{page}}`，**不写死页码上限**，空列表自然终止 |
| 发现页 | `/dm{N}/cn/{genre}?page=N`（如 `/dm539/cn/new` 最近更新、`/dm278/cn/chinese-subtitle` 中文字幕），结构与搜索页一致 |

---

## 三、★★★ 正文播放：packer 解码 + jmpres 反代 + Referer 生死线

### 3.1 播放地址藏在 packer eval 里

详情页 179KB HTML，`src`/`data-src` 都空，真实 m3u8 在：

```js
eval(function(p,a,c,k,e,d){...}('f=\'8://7.6/.../e.0\';...',16,16,'m3u8|...|source'.split('|'),0,{}))
```

解出：
```
source='https://surrit.com/{uuid}/playlist.m3u8'
source842='.../720p/video.m3u8'; source1280='.../1080p/video.m3u8'
```
再由页面 JS：`source.replace(/https:\/\/(([a-zA-Z0-9-]+\.)+[a-zA-Z]{2,})\//, 'https://www.missav9.net/jmpres/$1/')` 变成反代 URL。

### 3.2 packer 解码必须"程序化 splitArgs 手动 unpack"，不能 eval

★ **铁律**：`p` 参数里含转义引号 `\'`，把整段 `eval(function(...)(...))` 丢进 Rhino `eval()` 会报 `SyntaxError: 在语句前面缺少 ";"`（拼进 script 的 JS 零反斜杠纪律的又一例）。正解：
1. 定位 `eval(function(p,a,c,k,e,d)` 到 `0,{}))` 的边界；
2. 从 `return p}` 后截出实参串，用**字符级解析**（跟踪 `'` 引号状态 + `\,` 转义）split 出 `[p, a, c, k, ...]`；
3. `d[i.toString(a)] = k[i] || i.toString(a)`，再 `p.replace(/\b\w+\b/g, x => d[x]??x)`。

实测 179KB HTML → 正确 m3u8 URL（512ms）。**hex/参数绝不手抄**（手抄 `\'`/十六进制必错）。

### 3.3 ★★★ m3u8 的 Referer 生死线（本次最大新坑）

- 直连 `https://surrit.com/{uuid}/playlist.m3u8` → **CF 403**（4571B HTML 挑战页）。
- `https://www.missav9.net/jmpres/surrit.com/{uuid}/playlist.m3u8` **不带 Referer** → **200 但返回 JPEG 验证图**（JFIF 魔数 `FFD8FFE0`，23KB）——**既不是 403 也不是 m3u8，最容易被误判为成功**。
- 带 `Referer: https://www.missav9.net/` → 200 真 m3u8（`#EXTM3U` + `#EXT-X-TOKEN` + `#EXT-X-STREAM-INF`）。
- 子清单 `480p/video.m3u8` 分片扩展名是 `.jpeg`（`video0.jpeg`），实际是 **MPEG-TS**（首字节 `G`=0x47 同步 + `FFmpeg Service01`），550KB/片，带 Referer 200。

**判活铁律**：视频源不能只看 HTTP 200，必须看 `Content-Type`/魔数（`#EXTM3U` vs `FFD8FF` vs `G`/TS）。

### 3.4 正文输出格式：自包含 hls.js 播放器 HTML

★ 源码实锤 LegadoTeam master `ReadRssViewModel.clHtml()` **不给纯 URL 加播放器**（只套 CSS），`ReadRssActivity` 把 `clHtml(content)` 结果 `loadDataWithBaseURL` 进 WebView。因此正文必须自己输出播放器。

★ 本次采用**自包含 hls.js 播放器 HTML**（不是裸 URL）：
- `<video id=v>` + 站点 CDN `https://www.missav9.net/ajax/libs/hls.js/1.4.3/hls.min.js`（同源，200/373KB）；
- `new Hls({xhrSetup(x){x.setRequestHeader('Referer', siteBase+'/')}})` —— **用 xhrSetup 注入 Referer** 是这里能播的关键（同源 WebView 加载不保证自动带 Referer，显式注入最稳）；
- `hls.loadSource(jmpres m3u8)` + `attachMedia` + `MANIFEST_PARSED` 自动 play；
- 配置用 `JSON.stringify({url,referer,hlsLib})` 注入，避免 URL 中的引号/反斜杠破坏内嵌脚本；
- 兜底：原生 HLS（`canPlayType('application/vnd.apple.mpegurl')`）。

★ 与 91PORN 源（正文必须字节级保持裸 mp4 URL 才有内置播放接管）的差异：**本源 m3u8 需要 Referer，裸 URL 过不了 jmpres 验证，所以必须 HTML 播放器**。两类源不可套用同一正文形态——判据是"裸 URL 能不能带 Referer/能不能播"。

---

## 四、线路面板（V1 静态 loginUi + 请求时注入）

- 线路池 42 条太多 → 面板 24 个线路按钮 + `MA_nextPage()` 翻页（索引 `page*24+i`，`maPage` 存 sourceVariable）。
- `{{MA_base()}}` 内联在 sortUrl/searchUrl，请求时 eval jsLib 的 `MA_base()` 读 `this.source.getVariable().maLine`，切线路即时生效且不改 sourceUrl 主键（RssArticle origin 不漂移）。
- 实测：MCP eval_js `cache.put('sourceVariable_<key>', {maLine:...})` 后 debug 请求立即打新域（`UnknownHostException: www.thisav66.net` 反向实锤 URL 跟随变量）。
- `viewName='MA_lineBtn(i)'` 动态文本（`source.evalJS` 环境有 source），显示 `▶/⚡ms 域名`；action `MA_switchN()`/`MA_actionTest()`（`java.ajaxAll` 并发测速 ms 写 `maSp{i}`）。
- 各阶段 longToast + reLoginView（try/catch 双降级）；发布页输入框默认 bbmap 地址，`MA_fetchPub` 智能忽略输入内容直接取 github.io 导航（因 PIN 门+AES 层只是跳板）。
- `function login(){}` 必须实现，否则点 √ 报 Function login not implements。

---

## 五、验证链（本次全绿）

1. qjs `new Function` 编译 jsLib / loginUrl / content / 合并串 4/4 OK；
2. App eval_js 拼 jsLib 实测 `MA_navLines()` → 42 线路（真机 AES/base64/JSON 全通）；
3. MCP 探针书源实测 `{{MA_base()}}` 替换 + 线路变量切换即时生效（正反两组）；
4. LAN `/saveRssSources`（body=数组）LT 1122 / E 1125 双端落库，回读 diff=0；
5. LAN WS（LT 1123 / E 1126 `/rssSourceDebug`）规则链回归：列表12条 + 标题/链接/封面/时长 + 正文 hls.js HTML 完整输出；
6. m3u8/hls.js/分片带 Referer 全 200；翻页第1/2页内容不同（内容级判据，不写死上限）。

**未验证**：用户实机点播放是否能出画面（视频源唯一终局判据）。若无法播放，优先排查 WebView 的 `xhrSetup` Referer 是否生效，或改试 `loadWithBaseUrl` 开启让同源自动带 Referer + 去掉 xhrSetup。

---

## 六、可复用清单（下次遇到同类站）

1. "访问密码/专属网址"发布页 → 先看是不是纯前端 PIN（`md5(pin+salt)`），真内容在脚本 targetUrl。
2. x99dh 系发布页 → 线路池在 `x99dh.github.io` 的 `encodedData`，不必解 AES 镜像层。
3. packer eval → 程序化 splitArgs 手动 unpack，绝不 eval/手抄。
4. m3u8 → 必查 Referer（无 Referer 返回 JPEG 是隐形坑）+ 分片魔数；video source 判活看魔数不看 200。
5. 正文 URL 需 header → 输出自包含 hls.js HTML + xhrSetup 注入，而非裸 URL（除非确认该源有裸 URL 播放接管）。
6. 线路 >12 条 → V1 静态面板 + 24 按钮翻页 + `{{fn()}}` 请求时注入，sourceVariable 双环境共享。

---

## 七、261117 实测报障「加载一下就停」修复（v2，两个新坑）

用户实测 v1 视频"加载一下就停"。对照实验定案两个独立 bug（均在正文 ruleContent）：

### 7.1 ★★★ packer unpack 不能用通用 splitArgs（k 参数含 `.split('|')` 会被误切）

v1 的字符级 splitArgs 按引号状态切实参，`k` 参数的字面量结尾是 `'m3u8|...|source'.split('|')` —— 里面 `.split('|')` 的单引号会切换引号状态，导致 k 串在 `'|'` 处被切断，`args[3]` 变成 `'m3u8|...|source.split(|)` 之类残缺串。后果：k→数字映射错乱 → dec 里 URL 仍是未替换的 `8://7.6/...` → 正则 `https?://` 匹配不到 → buildUrl 返回空 → 播放器拿不到地址。

★ **正解**：k 串**不含转义引号**，用正则精确定位边界，绝不切它：
```js
var call = h.substring(h.indexOf('return p}',s)+9, h.indexOf(',0,{}))', rp));
var acm  = call.match(/',(\d+),(\d+),'/);       // a,c
var a    = parseInt(acm[1],10);
var kpos = call.indexOf("'", acm.index+acm[0].length-1);
var kend = call.indexOf("'.split('|')", kpos);   // k 串结束锚点
var kstr = call.substring(kpos+1, kend);          // 完整 k 串
var pstr = call.substring(2, acm.index+1);        // p 串（含转义引号，原样替换）
var k = kstr.split('|'), d = {};
for (var i=0;i<k.length;i++) d[i.toString(a)] = k[i] || i.toString(a);
var dec = pstr.replace(/\b\w+\b/g, x => d[x]!==undefined?d[x]:x);
```
实测 179KB HTML 稳定解出 `https://www.missav9.net/jmpres/surrit.com/{uuid}/playlist.m3u8`。

### 7.2 ★★★ hls.js `xhrSetup` 里 `setRequestHeader('Referer')` 是 forbidden header，浏览器设不进去

v1 用 `new Hls({xhrSetup(x){x.setRequestHeader('Referer', siteBase+'/')}})` 想给 m3u8 请求加 Referer。但 **Referer 是 XHR/Fetch 的 forbidden header name**，浏览器静默忽略（try/catch 还吞了异常）→ 请求实际无 Referer → jmpres 返回 JPEG 验证图 → hls.js 解析失败 → "加载一下就停"。

★ **正解**：删掉 xhrSetup，依赖 WebView 同源自动带 Referer。`ReadRssActivity` 用 `loadDataWithBaseURL(baseUrl=文章URL, html, ...)`，正文明文 m3u8 与 baseUrl 同为 `www.missav9.net` 域 ⇒ hls.js 的 XHR 带 `Referer: https://www.missav9.net/cn/{slug}`（实测该 Referer 3/3 拿到真 `#EXTM3U`，1.3~3.2s）。

### 7.3 ★ 正文形态再确认（推翻自己此前的"裸 URL 被接管"猜测）

查 LegadoTeam master `ReadRssActivity.kt` 全文：`contentLiveData` 观察块只有 `clHtml(content)` + `loadDataWithBaseURL`，**没有任何 playVideo/isVideo/视频嗅探代码**（grep video/m3u8/ExoPlayer 全 0）。所以"播放器黑框"来自正文 HTML 里的 `<video>` 元素由 WebView 自己渲染，不是 Legado 对裸 URL 的播放接管。⇒ 本源（m3u8 需 Referer）必须输出自包含 hls.js 播放器 HTML，与 91PORN 的差别不在"HTML vs 裸 URL"，而在"是否需要 Referer"。

### 7.4 排查铁律补充

- 视频源"加载一下就停"先查 packer 解码输出的 URL 是否完整合法（v1 的 unpack bug 是隐形杀手，语法能过但结果是坏 URL/空串）。
- forbidden header（Referer/Origin/Host/Cookie 等）不能靠 JS setRequestHeader 注入，必须走同源/OPTIONS/代理。
- WebView `loadDataWithBaseURL` 的 baseUrl 决定 document URL，同源 XHR/video 请求自动带该 URL 作 Referer——这是给需 Referer 的视频源加 Referer 的正道。
- ★ 用户报障时提醒**先清除该订阅源文章缓存再重开**：RssSource 正文/描述会缓存，测的可能是旧版 ruleContent（本文 v1 播放器）而非刚落库的 v2。


### 7.5 v2.1 增强：正文内嵌 fetch 自诊断（定位 Referer 是否带上）

在 hls.js 加载前先用 fetch 探测 m3u8：`fetch(MA.url,{cache:'no-store'}).then(r=>r.text())`：
- 返回含 `#EXTM3U` ⇒ startHls() 正常播放；
- 返回含 `JFIF`/`Exif`（验证图）⇒ 屏幕直显「站点返回验证图(Referer未带上)」+ 浏览器打开兜底；
- 异常 ⇒ 显示错误信息。

同源 fetch 必带 Referer，这既是诊断也能兜底。注意：内嵌 `<script>` 里绝不能出现反斜杠转义（如 `\\uFFFD`），判 JPEG 用 `indexOf('JFIF')>=0` 这类纯串特征，否则 Rhino/HTML 双双语法错。

### 7.6 ★ 排查"裸URL能否播放"的源码定案（避免再走弯路）

LegadoTeam master `ReadRssActivity` 全文 grep：`video` 只出现在 `getDefaultVideoPoster`（WebView 默认海报），`shouldOverrideUrlLoading(url:Uri)` 对 http/https 返回 false 交 WebView 自己处理，**没有任何视频嗅探/内部播放器接管**。91PORN 源能播是因为其 mp4 直连 200（签名 URL 无需 Referer），WebView 导航到裸 URL 后由 Android 内置播放器处理。⇒ 结论：**需 Referer 的 m3u8 源无法用裸 URL 方案**（WebView 从 data 页导航 Referer 为空→拿 JPEG），必须用自包含 HTML + 同源 Referer。判据：能不能播取决于"该 URL 直连（无 Referer）能否拿到真实媒体"。


---

## 八、261117 最终定案「白屏/加载停」真正根因（推翻 v1/v2 假设）

### 8.1 ★★★ 源码实锤 RssWebResourceProxy.kt：媒体请求由 Legado 代理并注入源 header

`app/ui/rss/read/RssWebResourceProxy.kt`：
- `shouldProxy()`：WebView 里所有 `.m3u8/.ts/.mp4` 结尾**或** `Sec-Fetch-Dest: video/audio/image`**或** `Range` 头的**非主帧 GET/HEAD 请求，全部被 Legado 拦截走 OkHttp 代理**。
- `requestHeaders(sourceHeaders, webViewHeaders, cookie)`：代理请求头 = **sourceHeaders（订阅源 header 字段）** + webView headers + cookie。

★ **结论：需 Referer 的 m3u8 源，正解是在订阅源 `header` 字段里加 `Referer`，Legado 代理会自动注入到所有 m3u8/分片请求**。v1 的 xhrSetup（forbidden header 无效）和 v2 的"同源自动带 Referer"都是错误方向。本源最终 header 含 `Referer: https://www.missav9.net/`。

### 8.2 ★★★ description 缓存让 ruleContent 修改"看不见"

`ReadRssViewModel.resolveRssReadLoadTarget()` 判定顺序：
```
article.description 非空 → CachedContent(description)  ← 直接用缓存，根本不跑 ruleContent！
否则 → RuleContent(article, ruleContent)
```
`loadContent()` 把解析结果写进 `rssArticle.description` 永久入库。`refresh()` 里 `if (description 非空) return` —— **读页里的刷新按钮对已有正文完全无效**。

★ 用户改了 ruleContent 后必须：**回订阅源文章列表 → 下拉刷新列表**（列表解析 `description=null`，OnConflict REPLACE 覆盖旧缓存）→ 再点开影片，才会走新 ruleContent。清 WebView 缓存/重启 App 都不清 rssArticle.description。这是历轮"改了没生效/还是旧播放器"的真凶。

### 8.3 不是加密（确凿证据）

清单主/子都无 `#EXT-X-KEY`；分片 videoN.jpeg 首字节 0x47(MPEG-TS同步) + FFmpeg Service01，550KB 明文；content-type=application/vnd.apple.mpegurl；CORS `access-control-allow-origin: *`。`#EXT-X-TOKEN` 是站点防盗链串，加 `?token=` 参数无效，Referer 才是硬门槛。

### 8.4 v4 最终正文

极简 hls.js 播放器：packer 正则 unpack（见 7.1）→ jmpres m3u8 URL → `<video>` + hls.js（`enableWorker:false`），不需要 xhrSetup/fetch/同源假设（Referer 由源 header 经代理注入）。hls.js CDN 用站点同源 `www.missav9.net/ajax/libs/hls.js/1.4.3/hls.min.js`。README：header Referer + 列表下拉刷新双管齐下。


---

## 九、261117 终局：HTTP 日志铁证 + 换主键破 description 缓存

### 9.1 ★★★ 用 HTTP 日志判断"正文缓存是否绕过新规则"（决定性判据）

用户反复报"加载一下就停/白屏"，改 ruleContent 多次无效。开 MCP `set_http_log_recording(true)` 后让用户点播放，读 `get_http_logs`：
- 日志只有 `GET /cn/{slug}`（详情页）+ hls.js CDN，**完全没有 m3u8/分片请求** ⇒ 跑的是缓存旧播放器，新版 ruleContent 根本没执行。
- 若跑新正文，hls.js loadSource 必发 `GET .../playlist.m3u8`，日志里一定看得到。

★ **铁律：视频源报障第一步开 HTTP 日志看有没有媒体请求**，没有=正文没走到新规则（缓存/主键问题），别在播放器代码上瞎改。

### 9.2 ★★★ 换 sourceUrl 主键 = 破 description 缓存的唯一可靠手段

`resolveRssReadLoadTarget` 用 `article.description` 缓存（见 8.2），而 Legado 列表入库是 `append`(OnConflict IGNORE)——**下拉刷新列表不会覆盖已有 description**！清 WebView/重启 APP 也无效。本源 rssArticleDao 方法在 Rhino 里无法反射调用（方法都显示为 object），LAN 也无清缓存端点。

★ 正解=**改 sourceUrl 主键**（如 `.../cn` → `.../cnv4`）：RssArticle 主键 origin 变了，旧缓存文章全部不匹配，点开必走新 ruleContent。代价=旧收藏/阅读记录漂移（测试阶段可接受）。实锤：换主键后 WS 正文输出立即出现新版标记（`▶ MissAV ·`+无 xhrSetup+新 hls.js），且 sortUrl/searchUrl 用 `{{MA_base()}}` 绝对路径故实际请求不受 sourceUrl 变化影响。操作后删除旧主键源避免混淆（`/deleteRssSources` POST 完整对象数组）。

### 9.3 最终交付状态

sourceUrl=`https://www.missav9.net/cnv4`（主因破缓存）；header 带 Referer（经 RssWebResourceProxy 注入媒体请求，见8.1）；正文 v4=正则unpack packer + 极简hls.js(禁原生降级,禁xhrSetup) + CDN站点同源；双端 LAN diff=0 + WS1123 输出新正文HTML全绿。若用户这次点播放日志里出现 m3u8 请求但仍失败，再看是 200 JPEG(Referer仍没注入)还是真的流问题。


---

## 十、★★★ 最终真相：type=2 视频订阅源点击根本不进 ReadRssActivity，正文必须是纯 URL

### 10.1 源码铁证 ReadRss.kt + VideoPlay.kt

`ReadRss.readRss(fragment, rssArticle, rssSource)`：
```kotlin
val type = rssArticle.type   // = rssSource.type
if (type == 2) {  // 视频
    fragment.startActivity<VideoPlayerActivity> {
        putExtra("sourceKey", rssArticle.origin)
        putExtra("sourceType", SourceType.rss)
        putExtra("record", rssArticle.link)
    }
    return
}
if (type == 0) { ReadRssActivity.start(...); return }  // 只有 type=0 才进WebView显示 ruleContent
```
⇒ **type=2 的视频源，点击文章直接启动内置 VideoPlayerActivity，我的 hls.js HTML 正文从来没被 WebView 渲染过**（HTTP日志无hls.js/m3u8请求的真因）。

`VideoPlay.startPlay()` 对 RssSource：
```kotlin
val rssArticle = rssStar?.toRssArticle() ?: rssRecord?.toRssArticle()
if (rssArticle == null) { toast("未找到订阅"); return }  // ← 用户看到的"未找到订阅"=历史记录找不到
val ruleContent = s.ruleContent
if (ruleContent.isNullOrBlank()) { mUrl = rssArticle.link /* 当直链 */ }
else {
    Rss.getContent(...).onSuccess { content ->
        val content = content.trim()
        val mUrl = if (content.isEmpty()) throw
            else if (content.startsWith("<")) { /* 当 MPD 文本写文件！ */ }
            else { NetworkUtils.getAbsoluteURL(link, content) }  // ← 纯URL
        val analyzeUrl = AnalyzeUrl(mUrl, source=source, ruleData=rssArticle)
        player.mapHeadData = analyzeUrl.headerMap   // ★源header(含Referer)传给播放器
        player.setUp(analyzeUrl.url, ...)
    }
}
```

### 10.2 ★★★ 真正的病根（一句话）

**我的正文以 `<!DOCTYPE html>` 开头 → `content.startsWith("<")` 成立 → 被当成 MPD 文本写进 .mpd 文件 → 播放器拿假 MPD 去播 → "转一下就停"！** 跟加密无关，跟 hls.js 无关，跟 WebView Referer 无关。91PORN 源"字节级裸 mp4 URL"的铁律完全正确，我一开始写 HTML 播放器就走错了方向（因为把 type=2 当成 type=0 的 WebView 渲染来处理）。

### 10.3 正解（本次最终）

- ruleContent **只输出纯 m3u8 URL**：`siteBase + '/jmpres/' + host + path`（以 http 开头，不以 `<` 开头）。WS 实测输出 `https://www.missav9.net/jmpres/surrit.com/{uuid}/playlist.m3u8` ✅
- **Referer 在源 header 里**（`VideoPlay` 通过 `analyzeUrl.headerMap → player.mapHeadData` 传给 ExoPlayer/GSY 播放器）。之前加 header Referer 是对的，保留。
- "未找到订阅"= `rssStar`/`rssReadRecord` 里找不到该文章（换主键 cn→cnv4 导致旧记录 origin 不匹配）。解决=从新源列表全新点开文章即可，或旧历史记录会自然淘汰。
- type=2 视频源改 ruleContent **立即生效**（VideoPlay 每次 startPlay 都调 Rss.getContent 实时解析，不走 ReadRssActivity 的 description 缓存），所以这次不需要再换主键。

### 10.4 通用铁律（写进技能库总纲）

★★★ **订阅源 type 决定正文形态，必须最先确认**：
- `type=0`（网页/图文）→ 正文进 ReadRssActivity WebView 渲染 → ruleContent 可以是 HTML（hls.js 播放器等）。
- `type=2`（视频）→ 点击直接进 VideoPlayerActivity → **ruleContent 必须是纯媒体 URL（mp4/m3u8）或以 `<` 开头的合法 MPD 文本**，输出 HTML 会被当 MPD 写文件导致"转一下就停"。
- 视频源 header 的 Referer/UA 通过 `analyzeUrl.headerMap` 传给播放器，是给流媒体加请求头的正道。
- 排查视频源"加载一下就停"先看 ruleContent 输出首字符：`<`=MPD分支（若非真MPD即错），`http`=直链分支（正确），空=ContentEmptyException。


---

## 十一、261117 面板按钮修复：jsLib scope 看不到 java binding + 免密导航页

### 11.1 ★★★ 面板 action 里凡是用 java 的函数必须定义在 loginUrl，不能放 jsLib

用户报「从发布页获取路线按钮失败：未获取到路线」。源码 SourceLoginDialog.handleButtonClick 实锤：按钮执行 source.evalJS("$loginJS\n$buttonFunctionJS")，java=SourceLoginJsExtensions（继承 JsExtensions，有 ajax/connect/base64Decode/toast）。

★ 但 **jsLib 函数体沿自己的共享 scope 链，看不到 evalJS 注入的 java binding**（同 91PORN 的 PN_base 坑）。我原 MA_navLines/MA_fetchPub/MA_hdr 定义在 jsLib 里裸用 java.connect/java.base64Decode → 抛异常被 try/catch 吞 → 返回 null → 「未获取到路线」。

★ 正解：把用到 java 的函数（MA_hdrPanel/MA_navLinesPanel/MA_fetchPub）**移到 loginUrl.js**（拼进 evalJS 能看到 java）；jsLib 只留不碰 java 的 MA_base/MA_getData/MA_writeLine（靠 this.source 读写变量，两环境共享可行）。App eval_js 测函数成功 ≠ 面板成功（普通 eval 的函数定义在当前脚本能看到 java，jsLib scope 不能）。

### 11.2 免密导航页

原 bb.bbmap.top 是需密码 PIN 门，实际线路数据在 x99dh.github.io 免密导航 JSON。用户明确「现在这个不用密码，用 x99dh.github.io」。MA_navLinesPanel 直接抓 x99dh.github.io/pages.dev 的 encodedData，忽略输入框内容（输入框仅提示用），输入框提示改「x99dh免密导航页」，sourceComment 注明免密地址+旧密码地址。真机 MA_fetchPub 返回 42 条线路。


---

## 十二、261117 一键获取线路时自动测速选最快（模仿发布页前端）

用户需求：发布页网页自己会测速，一键获取时直接取最快线路填进去；同时保留手动⏱测速按钮。
- 发布页数据每条线路只有  两个字段，**没有预存延时**（延时是网页前端实时 fetch testUrl 测出来的）。42条的 testUrl 全部 = url去/cn + /status.html。
- 判据： 返回 body 严格等于  且 callTime 合理才算活线路（模仿网页 ）。
- 实现： 用  并发测全部线路（每个URL带 ），body==ok 的取 callTime 最小者，逐条  写按钮，切到最快线路。 获取线路后自动调用；（手动⏱按钮）也复用同函数，判据统一。
- 真机验证：42条全部 ok，最快 thisav33.net 99ms，2.2秒完成（ajaxAll 并发）。★注意 ajaxAll 在绑定了源的 evalJS 环境可用，空白 eval 环境两参 java.ajax 会报 BookSource 方法找不到 ⇒ 测速函数必须在 loginUrl（有 source 绑定）里跑。


---

## 十三、261117 "直接读发布页已测最快线路"的技术定性

用户诉求：发布页网页打开时自己会测速，一键获取路线应直接取网页已测最快线路，⏱按钮再在最快线路里测。
★★ 技术定性（实测）：网页测速结果**只存在用户浏览器会话的内存/DOM**，静态抓取与后台WebView都读不到：
- 导航JSON每条线路只有 `{testUrl,url}`，无预存delay字段；
- 网页测速代码 `var i=(Date.now()-e)/2.5; o[n].delay=i; lineTestTip.innerHTML='线路延迟：'+i.toFixed(0)+'ms'`，结果写进弹窗 DOM(lineTestTip1..42)，必须先点"优选访问"按钮才生成；
- `java.connect` 抓静态HTML只有"测速中..."，无结果；
- `java.webView(html,url,js)` 3参可点按钮生成42个tip但都是"测速中"（js同步执行，异步fetch未完成）；js用 async/Promise 等待9秒→evaluateJavascript不等待Promise，233ms返回空对象{}；4参webView(带delayTime)在订阅源绑定下报"找不到BookSource.webView(string,string,string,number)"；6参webViewGetSource带delayTime=1000实测40s超时。
⇒ 结论：无法可靠读取网页浏览器内已测的延时。
★★ 等价方案（已实现）：一键获取后用与网页**完全相同**的42个testUrl、body=='ok'判据、延时÷2.5算法，java.ajaxAll并发测速(2.2秒/42条)自动切最快；⏱按钮保留同逻辑手动重测。结果反映当前网络实时速度，与网页"最快线路"等价甚至更准。真机最快 thisav33.net 99ms。


---

## 十四、261117 面板测速在订阅源环境失败 → 双通道 + 诊断变量

用户报：一键获取能拿到线路，但自动测速和⏱测速按钮都失败。原因：在书源探针(probe:// BookSource)里验证成功的 `java.ajaxAll` 在**订阅源面板 action 环境**不可靠（可能返回空/异常堆栈串冒充成功）。
- ★ java 失败常不抛异常而是返回堆栈串当 body（code=200），必须严格预检：首个结果 callTime 是正数 + body 不含 Exception/timeout，才认定 ajaxAll 可用；`n>=list.length` 单独判断不够（异常串长度可能碰巧对）。
- ★ 双通道：通道1 ajaxAll 并发(2秒)，预检失败 → 通道2 java.connect 串行兜底(每条6s超时，42条约15-20秒，实测3条1.2秒全ok)。任一可用即成功。
- ★ 诊断变量：把 `mode/tested/best/err` 写入 `source.put('maSpeedDiag', ...)`，用户点按钮后可用 MCP eval_js 绑定任意书源 + cache 跨源读 `sourceVariable_<sourceUrl>` 的 maSpeedDiag 精确定位，不用让用户反复描述现象。
- java.connect/ajaxAll 在订阅源面板 java=SourceLoginJsExtensions(继承JsExtensions) 理论可用，但**必须用真机面板实测**，普通 eval_js(书源绑定)成功 ≠ 订阅源面板成功。


---

## 附：p.a.c.k.e.r 字符串转义坑（2027-01-02 抖阴AV）

- 用正则直接抠 `p` 字符串 + `replace(k[i])` 的自写 unpacker 会把 payload 里的 `\"` 转义原样留下，
  解出的 `document.write("<script src=\"/av/detail-play?...")` 含 `\\"` → `eval` 报 SyntaxError（真机表现为 `no-src`/空内容）。
- 正解：直接执行站点原始 packer 表达式拿回字符串，让 JS 引擎处理转义：
  `var code = String(eval(scriptText.replace(/^\s*eval\s*/, '')));`
- 收集 `document.write` 输出时用局部变量遮蔽更稳：
  `var fakeDoc={write:function(h){out+=String(h);}}; var document=fakeDoc; eval(code);`
  （用 `code.split('document').join('fakeDoc')` 遇到字符串内容含 "document" 会误伤。）
