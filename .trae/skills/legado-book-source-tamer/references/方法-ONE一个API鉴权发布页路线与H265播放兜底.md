# 方法：ONE一个 API 鉴权、发布页路线控制台与 H265 播放兜底

> 来源：2026-11-25 `https://one.app` 书源修复 + 独立视频源制作实战。适用于「AES 参数签名 + 游客 token + 多域名种子池 + 发布页配置加密 + 站点只给 H.265 流」的 App 型书源。

---

## 1. 根因：种子池探测上限截断，可用节点永远轮不到

旧源 jsLib 已有 9 个 `ONE_SEEDS`，但 `_oneBootstrap` 写死：

```js
for (var i = 0; i < Math.min(hosts.length, 6); i++) { ... }
```

实测结果：

- 前 6 个种子全部返回 `null` 或跳转页；
- 真正能返回 `code=200 + user.token` 的 `api.3459381.com` 排第 7；
- 另一个可用节点 `api.5ed249d.com` 根本没写进种子池。

**现象**：发现页/搜索页列表全空，详情页却能解析出默认字段。排查时容易误判为「算法/密钥失效」。

**修法**：

1. 种子池按实测结果重排，可用节点置顶；
2. 把社区抓包脚本 MITM 列表里的全部 `api.*` 域名补入池；
3. 把 bootstrap 返回的 `domain.api` / `domain.flutter_api` 也并入 `_oneHosts()`；
4. 探测循环改为遍历全池，不再写死 6。

```js
for (var i = 0; i < hosts.length; i++) { ... }
```

> ★通用教训：**域名轮询池的截断上限本身就是故障点**。只要种子顺序变化，固定上限就会把活节点挡在门外。

---

## 2. 发布页配置：CryptoJS OpenSSL Salted 解密

发布页 `https://7a45yg6a.com` 是 Vue SPA。真正配置不在 HTML，而在：

```text
/js/index.<hash>.js                    ← 内含 AES 口令 g="d9673e13-..."
/settings/<host>.key.and.js?v=<rand>   ← window.confView='U2FsdGVkX1...'
```

`U2FsdGVkX1` 开头说明是 CryptoJS 的 OpenSSL Salted 格式（`"Salted__" + salt8 + ciphertext`）。解密步骤：

1. Base64 解码，取前 8 字节 `Salted__`、后 8 字节 salt；
2. EVP_BytesToKey(MD5)：`MD5(prev + passphrase + salt)` 循环直到 48 字节；
3. 前 16 字节 AES key，接着 16 字节 IV；
4. `AES/CBC/PKCS5Padding` 解密，UTF-8 还原 JSON。

Legado JS 里不能用 `java.md5Encode(saltLatin)` 偷懒：salt 含高位字节时会被 UTF-8 改写。用 `Packages.java.security.MessageDigest` + `ISO-8859-1` 字节拼接才是字节级一致。

解密后得到 `CDN1 / serverLink / githubAddress / telegramChannel / releaseHistory / share` 等 URL。

---

## 3. 路线列表必须「bootstrap 验活」，不能只看 GET 首页

bootstrap 返回的 `domain.api` / `domain.flutter_api` 里很多是 `917api.*` 或随机子域。它们 GET 首页可能 200，但直接拿去 `/v2.5/bootstrap` 会失败。

**登录面板获取路线按钮的正确流程**：

```text
发布页 HTML → index.js 解密口令 → settings.js → 解出发布 URL
        ↓
_oneBootstrap(true) 取 domain.api / flutter_api
        ↓
对每个候选 host 调 _onePostRaw(host, "bootstrap", ...) 验活
        ↓
只保留 code==200 的 host 写入 source 变量 one_route_N
```

实测 21 个候选最终只有 3 个可切换：`api.3459381.com`、`api.5ed249d.com`、`62vawc10a3p0i.uq5qvx4w.com`。

配套：切换按钮写 `one_host`，规则入口调用 `_oneApplyHost(java)` 把该 host 注入 cache session 并清空 token，否则旧 token 会粘在旧线路上。

---

## 4. data URL 书源的 `bookUrlPattern` 是整串匹配

Legado 用 `baseUrl.matches(bookUrlPattern)`（Java String.matches = 全串匹配），不是 find。

错误写法：

```text
,onebook$          → 全不匹配
onebook            → 全不匹配
```

正确写法：

```text
data:;base64,[^,]+,\{"type":"onebook"\}
```

并且要给不同书源用不同 tag：主源 `onebook`，独立视频源 `onevbook`，探索/目录/章节分别 `oneexp/onetoc/onech`、`onevexp/onevtoc/onevch`，避免跨源误判。

---

## 5. `@js` bookList 返回对象时字段规则不能写空

踩坑：独立视频源最初把 `ruleExplore` 的 `name/author/bookUrl/...` 全写成空字符串，结果 debug 显示「列表大小 48，但书名全空、书籍总数 0」。

原因：即使 bookList 的 `@js` 直接返回对象数组，Legado 仍按字段规则取字段；字段名规则应写裸字段名：

```json
"name": "name",
"author": "author",
"bookUrl": "bookUrl",
"coverUrl": "coverUrl",
"kind": "kind",
"intro": "intro",
"lastChapter": "lastChapter",
"wordCount": "wordCount"
```

目录同理：

```json
"chapterName": "title",
"chapterUrl": "link",
"isVolume": "vol",
"updateTime": "time"
```

---

## 6. H265 播放：原生播放器 + 外部播放器双兜底

站点 `article/detail` 返回：

- `video_download`：`/aac/h265/mp4/decrypt/xxx.mp4`（唯一可用 MP4，H.265/HEVC）
- `video_hls`：`/encry/.../aac/h264/hls/decrypt/index.m3u8`（二进制加密清单，不能直接喂 hls.js）
- 把路径里的 `h265` 手改成 `h264` → 404，站点没有 H264 MP4。

**结论**：如果设备不支持 HEVC 硬解，WebView 和 Legado 原生 ExoPlayer 都会黑屏，这不是书源规则错误。

最终交付策略（多轮真机实测后的定案）：

1. **不要再弹 `data:text/html` 播放页**。App WebView 同步 XHR 实测：视频 CDN 对 `Origin:null`（data 页）和 `Origin:https://one.app` 都不返回 CORS 头，h265web.js 报 `Playback network request failed after retries`；把 base URL 改成视频源主机才 same-origin 200，但 data 页无法做到，书源规则绕不过浏览器 CORS。
2. 正文直接生成多条粉色「▶ 线路N · 外播」按钮，保留原粉色可选线路条的形态；每条按钮的 js 为 `java.openUrl(直链,"video/*")`，唤起系统播放器 chooser，需安装 VLC / MX Player 等支持 H.265 软解的播放器。
3. 取消自动弹黑屏页，只 Toast「粉色线路按钮已就绪」。
4. 排查 WebView 播放页时用 `java.webView(html,url,js,false)` 探针：`typeof H265webjsPlayer` 确认 SDK、`new Function(内联script)` 查语法、同步 XHR 查 CORS；这三项分别抓出过 text/plain 拒绝执行、多补 `}`、CDN 不给 CORS 三个独立根因。
5. 独立视频源仍用 `bookSourceType=4` 直出纯 MP4 URL，交由原生播放器；若设备不支持 HEVC，只能用主源粉色外播按钮。

`java.openUrl(url, "video/*")` 的第二个参数是 MIME type，会走 `ACTION_VIEW` 而非普通浏览器打开，这是给外播的关键。

---

## 7. 双源交付结构

| 源 | bookSourceUrl | type | 用途 | bookUrlPattern tag |
|---|---|---|---|---|
| 全能版 | `https://one.app` | 2 | 图文/图集/专辑/视频混合，13个发现入口 | `onebook` |
| 独立视频 | `https://one.app/video` | 4 | 纯视频，7个发现入口，正文直出播放URL | `onevbook` |

两源都必须：

- UA 与 API 请求头一致（`header` + jsLib `ONE_UA`）；
- 发布页路线控制台同一套（V1 静态 loginUi + `viewName` 动态按钮文字，ms 写回按钮）；
- LAN 1122（Legado-team）与 1125（legado-E）分别落库；
- MCP `check_source` 全绿后再交付。

---

## 8. 避坑清单

| 编号 | 坑 | 正解 |
|---|---|---|
| K1 | bootstrap 只探前 N 个种子 | 遍历全池，可用节点置顶 |
| K2 | 只看发布页 GET 200 就当线路可用 | 必须 bootstrap 验活 |
| K3 | CryptoJS salt 用 `java.md5Encode(String)` | 用 Packages MessageDigest + ISO-8859-1 字节 |
| K4 | `bookUrlPattern` 写尾部片段 | Java matches 全串匹配，写完整 data URL |
| K5 | bookList @js 对象数组但字段规则写空 | 字段规则写裸字段名 |
| K6 | H265 在 WebView/ExoPlayer 黑屏 | 不是规则问题，加 `openUrl(url,"video/*")` 外播兜底 |
| K7 | `/encry/...m3u8` 直接给 hls.js | 二进制加密清单，需站点客户端解密，不要直接播 |
| K8 | 切换线路后旧 token 粘住 | 规则入口 `_oneApplyHost(java)` 清空 session token |
| K9 | 搜索/发现规则只测一次就交付 | 至少 discovery→detail→toc→content 全链路各测一次，搜索只测一次避免风控 |
| K10 | JS SDK 放 raw.githubusercontent.com | 该域返回 `text/plain + nosniff`，WebView 拒绝执行；换 fastly.jsdelivr.net |
| K11 | 生成播放页 state 卡在初始文案 | 用 `new Function(内联script)` 做语法门禁；本次是多补一个 `}` 导致整段不执行 |


---

## 9. 261218 v2.0 大修：App 2.6.4 接口升级、`audio/list` 电台直链与 `video_file` 直出（视频/电台无法播放根因）

> 用户反馈「ONE一个」同款源里视频、电台无法播放。办公沙箱 + ProxyPin 抓包（手机安装官方 ONE app v2.6.4）+ MT 管理器解包 APK（57MB，360 加固，Flutter `one_flutter_module`）联合排查。旧源 `ONE_VER="1.6.0"` 已在 2.6.4 接口下失效。

### 9.1 响应字段由请求头 `app-version` 决定（不是 token）

- 同一 token / 同一签名下，**只把请求头 `app-version` 从 `1.6.0` 改成 `2.6.4`**，`article/detail` 就多返回 `video_file`（可播 MP4）。
- `platform:3` 的原签名公式仍有效：`md5(md5("0.0.0.0.3." + ts + ".." + uuid) + SALT)`；`platform:1` 是官方 App 专有签名（离线无法匹配），**不需要**。
- 修复要动的是 jsLib 全局常量：`var ONE_VER = "2.6.4";`，并把 session 缓存键改成 `one_session_v2` 强制重 bootstrap；`_oneBootstrap` 遍历全部 hosts 并写入 `ses.fapi = dd.domain.flutter_api`；`oneCall` 遇 401 或全部无响应时先 `_oneBootstrap(true)` 再重试一轮。
- ★★ **`eval_js` 里直接改 `ONE_VER` 无效**：jsLib 每次按保存的文本独立求值，临时赋值不会进入后续规则；必须改保存的 jsLib 文本并重新保存源（LAN `/saveBookSource`）。

### 9.2 `article/detail`（2.6.4）视频字段真实行为

| model_id | 字段 | 实测 |
|---|---|---|
| 3 短视频 | `video_file` | `/one/compress/decry/vd/.../aac/h265/mp4/decrypt/xxx.mp4`，完整 MP4（约 500MB 级），206 `video/mp4` |
| 6 长视频 | `video_file` | 可播 H265 MP4（如 65659 等） |
| 6 `_PRU` 条目（LTX 破解版） | `video_file` / `video_download` | `..._PRU.mp4` 在 CDN 上 **404 不可播** |
| 6 `_PRU` 条目 | `preview_video` | 约 7 分钟 H265 MP4（如 `.../zC1Y.mp4`，37.5MB，206），**可自动回退播放** |
| 6 AI 短剧 | `video_file` | `/one/original/bili/xxx_nowm_PR.mp4` 可播 |
| 全模型 | `video_hls` / `video_hls_h265` | 2.6.4 下基本为空；`/encry/.../index.m3u8` 不可播 |
| 5 电台 | — | **`article/detail` 不返回任何音频 URL**（见 9.3） |

- `/encry/...h265/hls/decrypt/index.m3u8` 与 `.m4s` 是**全文件 AES-ECB 加密**（块重复可证，无密钥），Legado 无法解，一律跳过（`/_pru\.mp4$/i` 与含 `/encry/` 都过滤）。
- 旧 1.6.0 口径下 model 3 没有可用直链（`video` 字段有 decry MP4 但旧 `_oneVideoLines` 没用它），model 6 只有 preview —— 这就是旧源「视频不能播或只有 7 分钟」的直接原因。

### 9.3 电台：真正的全量音频在 `POST /v2.5/audio/list`

- `audio/list` 无参数，POST，响应约 510KB，`data` 数组 **2282 条**，字段 `{id,title,author,vol,video,published_at,encrypt_path}`。
- `video` 即音频直链：新的是 `/one/20261103/XYY1218NO25.mp3`，老的是 `/one/FM/XXXJS001.m4a`；用 `domain.audio`（与 `domain.video` 同主机列表）拼主机即可 206 `audio/mpeg` / `audio/x-m4a`。
- `encrypt_path` 是 `/encry/ad/.../lame/index.m3u8` 加密路径，不用。
- `article/discovery {model_id:5, published_at, page, size, sort}` 能返回 18 条电台元数据（可用于发现页）；搜索仍用 `article/search` 再按 `model_id===5` 过滤，然后用 `audio/list` 的 row 合并（`_oneAudioFind(id)`）。
- 缓存：`cache.put("one_audio_list_v2", JSON.stringify(rows), 21600)`（6 小时），`_oneAudioAll` 先读缓存。

### 9.4 统一修复要点（v2.0 落地）

1. 新函数：`_oneHasPreviewPath`、`_oneAudioAll`、`_oneAudioFind`、`_oneAudioUrl`、`_oneHasPlayable`、`_oneVideoLines`（重写）、`_oneIsPreviewOnly`、`_oneAudioBook`、`_oneApplyHost`。
2. `_oneVideoLines(a)`：
   - 电台判定 **必须** 用 `mid === 5 || (a.model_id === undefined && a.vol !== undefined && a.video !== undefined)`。★ **不能用 `a.vol !== undefined` 当守卫**：`article/detail` 的普通视频也有 `vol: 0`，会把视频误判成电台。
   - 电台：`_oneAudioUrl(a)` 取 `video` 路径，拼前 3 个主机，name `音频N`；无 `video` 返回空。
   - 视频：先 `video_file`（跳过 `/_pru\.mp4$/i` 与含 `/encry/`），再 `video_download`；仍空则回退 `preview_video` 拼 3 主机（name `预览线路N`）。MP4 线路 name 为 `MP4线路N`。HLS 字段一律跳过 `/encry/`。
3. `_oneHasPlayable(a)`：非电台时 `video_file`/`video_download`（且非 `_pru.mp4`）或 `preview_video` 任一存在即可播。列表过滤（全能版发现、RSS 列表、搜索）统一用 `!_oneHasPlayable(a)`；★ 旧的过滤 `_oneIsPreviewOnly(a)` 会把「有 _PRU 404 + 可播 preview」的条目直接误杀，导致列表少了整批视频。
4. 全能版 / 电台版 `loginUrl`/`loginUi` 补上发布页路线控制台（直接复用独立视频源 V1 面板：发布页 `https://7a45yg6a.com`、获取路线、测速 ms 回写、逐条切换）；所有规则 JS 入口在 `_oneBind(...)` 后插 `_oneApplyHost(java)`。
5. 电台版：`bookSourceType = 1`（`BookSourceType.audio`）；`exploreUrl` 提供「📻 电台最新」「🕰 电台经典」两个入口，用 `_oneAudioAll(false)` 按 `vol` 排序、每页 24 条切片（页码写 `java.put("one_epage", ...)`）；`ruleBookInfo.init` 用 `_oneAudioFind` + `article/detail` 取封面/简介；`ruleToc.chapterList` 生成单章「▶ 标题」link（tag `oneradioch`，内含 `lines`）；`ruleContent.content` 返回 `lines[0].url`（正文为原始 MP3 URL，音频播放器直接播）；`ruleSearch` 过滤 `model_id===5` 并用 `_oneAudioFind` 合并后生成书目。
6. 全能版 `ruleBookInfo.init` 的 `info.kind` 按 model 分类：`1 图集 / 5 电台 / 2,3 视频 / 6 长视频 / 4 图文`（原来只有图集/图文）。
7. RSS：`rss_all` 的 `ruleArticles` 视频聚合过滤改 `!_oneHasPlayable(ra)`；`rss_img` 对 `model_id===5` 渲染 `<audio controls>`（其他仍 `<video>` + 线路切换 + hls.js）。
8. 交付：5 个源（全能版 / 独立视频源 / 电台版 / ✨ONE一个 RSS / ONE全分类 RSS）双端 LAN 1122+1125 保存并回读一致（E 版两个 RSS 仅自动字段 `enableReadRecord` 不同）。

### 9.5 调试与测试坑（本轮新增）

- ★ **不要用 `AnalyzeUrl` / `java.connect` 测 CDN 直链是否可用**：Legado 的 `AnalyzeUrl`/`java.connect` 会带 `Connection: Keep-Alive` / `Keep-Alive: 300`，该 CDN 遇到就返回 `200 text/html`（hao123 跳转页，419 字节）；ExoPlayer 直接拉 URL 正常。测直链用 `urllib`/ProxyPin 或直接看协议头。
- ★ **沙箱主机可达性差异**：`46e9nz.mfpt8g.com`、`f86xxm.upmf83.com` 在沙箱偶发 RST/超时，`bcem5f.scycjz.com`、`b9xew3.fwn9vj.com`、`5vkrue11v16d.4fc8gwzv.com` 稳定 206；当前线路列表仍以 hosts[0] 为首选，未做失败自动换线（如需可后续把备用线路做成额外章节或调整 hosts 顺序）。
- `article/search` 结果行不包含 `video_file`/`preview_video`（只有 model_id 等），搜索后必须再 `article/detail`。
- 源码事实（LegadoTeam）：`BookSourceType` audio=1/video=4；`BookInfoActivity.startReadActivity` 按 `book.isAudio`→AudioPlayActivity、`book.isVideo`→VideoPlayerActivity；`VideoPlay.kt` 把正文 content 直接当 URL 交给 `AnalyzeUrl`→ExoPlayer；`BookContent.analyzeContent` 对 audio/video 的 content 不做 HTML 格式化。
- 新数据实测：`oneCall("article/discovery", {model_id:5,...})` → 18 条；`audio/list` 首次网络 ~2.6s；`_oneVideoLines`：66635 → 3 条「MP4线路N」，66759（LTX） → 3 条「预览线路N」指向 `zC1Y.mp4`，66821 → 3 条「音频N」指向 `XYY1218NO25.mp3`。
- 新增调试/验证通道：LAN WebSocket 在 **webPort+1** 端口（1122→1123，1125→1126），详见「方法-LAN-Web服务保存书源与全端点手册」§12；本轮用纯 Python RFC6455 手写客户端跑通 `/rssSourceDebug`（rss_img 19 条、rss_all 24 条）。


---

## 10. 261218 追加：手机网络劫持 ONE 明文 CDN（419/hao123 页）导致「视频电台无法播放、图片不显示」

### 现象与取证（先看 LAN HTTP 日志详情，不要只看 statusCode）

- v2.0 交付后用户反馈「视频电台无法播放，图片也不显示了」。
- `/getHttpLogs?limit=50` 里这些请求 `statusCode` 全是 **200**，但 `/getHttpLog?id=<id>` 详情显示：
  - 请求头（Legado OkHttp 默认注入）：`User-Agent: Mozilla/5.0 (Macintosh...)`、`Keep-Alive: 300`、`Connection: Keep-Alive`、`Cache-Control: no-cache`
  - 响应：`Content-Type: text/html; charset=utf-8`、`Content-Length: 419`、`Connection: close`
  - 响应体：`<html>...<a id="hao123">...var strU="https://1x443.gotoe5.xyz:12306/res.html"...`（hao123 跳转页）
- 命中域名：所有 `api.2b37894.com` 等新 api 种子、全部明文图片主机（`imgpw807.*`、`img807.hkq57tt.com`）、全部明文视频/音频主机（`46e9nz.mfpt8g.com`、`f86xxm.upmf83.com`、`bcem5f.scycjz.com`…）、`ftdlmk.t556wzr.com`、`vd.qmq85ps.com` 等。
- 未命中：`api.3459381.com`、`api.5ed249d.com`（POST `/v2.5/*` API 正常，`oneCall` 全链路仍可用：搜索→详情→目录→正文都能返回正确 URL）；加密 CDN `*.gdliren123.com` / `*.kzjyh.com`（`/encry/` 加密图片与 HLS，可连但内容是 AES 密文）。
- 交叉验证：
  - 同一 URL 在沙箱环境（境外出口）返回正常：`bcem5f.../one/...mp3` → 206 `audio/mpeg`；图片 → 200 `image/webp`；`/one/111.txt` → 200 `teset`。
  - 手机端无论是 Legado OkHttp（`java.ajax`/`java.get`）、Jsoup、WebView（`java.webView`）、还是 ProxyPin 自身的 `send_request`，访问这些域名都得到同一张 419 页；官方 APP 自己探测 `/one/111.txt` 也是 419。
  - 公共 DoH（AliDNS）解析结果与手机一致（`20.189.96.94`），不是 DNS 缓存差异；接口 `api.3459381.com` 解析到 `91.110.243.x` 不受影响。
  - 官方 app 能播是因为它走未受影响的加密 HLS 主机 `ydp25q92808jv.gdliren123.com/encry/.../m4s`（全文件 AES 加密，需 app 内置密钥解密，Legado 无法直接使用；解密 key 在 Flutter AOT `libapp.so` 中未找到明文，字典爆破未命中）。
- 同一时间 `rss_all`（ONE全分类）列表仍能出 24 条：因为 `ruleArticles` 里虽然页面 GET 被劫持成 419 页，但它不读响应体，直接从 `baseUrl` 的 `m=` 参数走 `oneCall`（POST）拉数据——属于「GET 页面 419 但规则仍自洽」的巧合，别误判成列表正常。

### 结论

不是规则问题：**用户当前网络路径对 ONE 的明文 CDN 域名做了透明劫持/拦截**（返回 hao123 419 页；部分域名直接 TLS 握手失败），Legado 的 unsafeTrustManager 让它把伪造页当作 200 正文收下。书源/订阅源规则返回的 URL 本身正确，但在这个网络里图片和媒体都取不到。

### 用户侧排查/处置建议

1. 用手机浏览器直接开一条图片 URL / 一条 MP3 URL（如 `https://bcem5f.scycjz.com/one/20261103/XYY1218NO25.mp3`）：若跳 hao123/显示加载页 → 确认是网络侧拦截。
2. 切换网络（Wi-Fi ↔ 移动数据）或开 VPN/代理；关闭路由器/宽带侧的「绿色上网/家长控制/广告过滤」；换 DNS（但若为 SNI 透明拦截则 DNS 无效，需换出口）。
3. 在同一网络下用官方 ONE app 验证：若官方 app 的 `video_file` 明文线路也不通、只能靠加密 HLS 播放，则更印证是明文 CDN 被拦。

### 本轮可复用工具经验

- **LAN 的 `/getHttpLog` 详情（`h`=请求头、`j`=响应头、`k`=响应体前段）是识别「200 但内容是劫持页」的照妖镜**；只看 `statusCode=200` 会误判成功。
- ProxyPin 自带的 `send_request` 可以在手机端发起对照请求（绕开 Legado 自身逻辑），快速判断「规则问题 vs 网络问题」。
- `java.get`/`java.head`/`java.ajax`/`java.webView` 在 eval_js 里同测一个 URL，可判定是否所有客户端都受影响（本轮四个全返回 419，锁定网络层）。


---

## 11. 261218 追加：图片 CDN 被网络拦截时的 wsrv.nl 图片代理兜底（媒体仍无法救）

### 现象复核

- 用户在手机浏览器直接打开图片 URL 和 MP3 URL 都是「拦截页」（hao123 419 页），确认是**网络侧拦截**而非规则。
- 电台播放报 `ERROR_CODE_PARSING_CONTAINER_UNSUPPORTED 3003`：ExoPlayer 把 419 HTML 当音频解析，属于同一根因。

### 可修复部分：图片走 wsrv.nl（images.weserv.nl）

- 同一网络下 `https://wsrv.nl/?url=<不带 scheme 的编码 URL>` 可访问，实测返回 `200 image/webp`（GIF 加 `&n=-1` 正常返回 image/gif）。
- 已在 jsLib 实现自动探测 + 兜底：
  - `_oneImgDirectOk(probeUrl)`：用 `java.head(直链)` 看响应 `contentType` 是否含 `image`；结果缓存 `cache.put("one_img_direct_v1", "1"/"0", 10800)`（3h），JS 变量 `_ONE_IMG_DIRECT_OK` 再缓存。
  - `_oneImgWrap(url)`：直连可用原样返回；直连被劫持则返回 `https://wsrv.nl/?url=` + `encodeURIComponent(去掉 https:// 的 URL)`，`.gif` 追加 `&n=-1`。
  - 改 `_oneAbsImg` 末尾统一走 `_oneImgWrap`，覆盖：书封（`_oneBestImg`）、正文/图集（`_oneExtractImages`）、RSS 列表封面与正文 `<img>`。
- 注意：`patched_all.js / patched_video.js / patched_rssimg.js / patched_rssall.js` 四份 jsLib 都要打补丁（rss_all 用的是独立的 `patched_rssall.js`，漏它会导致 rss_all 正文图仍是直链）。
- 向导链路验证：`eval_js` 里 `_oneAbsImg(...)` 返回 wsrv URL，`java.get`/`java.head` 该 URL 返回 `image/webp`/`image/gif`；`debug_source` 封面链接已是 wsrv；WS 1123 `/rssSourceDebug` 两个 RSS 的列表/正文图均已是 wsrv。
- 风险：wsrv.nl 为第三方免费图床代理，可能限频/失效；直连恢复后 3 小时内仍走代理（可接受），TTL 到期自动重新探测。代理 URL 会暴露原图 URL（本就会暴露给图片 CDN，不入库）。

### 不能修复部分：视频/音频媒体

- 明文媒体域名（`46e9nz.mfpt8g.com`、`f86xxm.upmf83.com`、`bcem5f.scycjz.com` 等）全被拦截，且没有图片代理类可流式转发的公开服务可用（codetabs/allorigins/corsproxy/workers.dev/cors.eu.org 在手机端均超时或 HTTP 错误）。
- 未被拦截的主机只有「加密 CDN」：`*.gdliren123.com` / `*.kzjyh.com`（加密图片与 `/encry/` 加密 HLS）与部分 api 主机（`api.3459381.com` 等）。加密 HLS 的 m3u8/m4s 为整文件 AES（长度均为 16 倍数），解密 key 在 Flutter AOT `libapp.so` 中无明文（已试常见字典/16·24·32 字节窗口/ECB·CBC 未命中）；`imageEncrypt` 符号存在但密钥未还原。因此媒体只能换网络/代理解决。
- 排查建议：先让用户浏览器直开一条媒体 URL 复现拦截页；确认是网络侧后，让用户换网/开代理；不要继续改规则。

### 工具经验

- 判断「被拦截」的快速三连：① 手机浏览器直开 URL；② 手机 `java.get(url, null)` 看 content-type 是否 text/html 且长度 419；③ 手机 `Packages.java.net.InetAddress.getAllByName(host)` 看解析 IP 是否与公共 DoH 一致（本次一致 → 非 DNS 篡改，而是链路/SNI 层拦截）。
- `java.head(url, null)` 能同时用于图片直连探测（contentType 含 image 即正常）。


---

## 12. 261219 追加：找到 ONE 加密 HLS/图片 AES 密钥；纯 JS 本地解密 HLS 让视频/电台恢复播放

> 本节修正 §11 的旧结论「密钥未找到、媒体只能换网」。用户确认「APP 软件可以正常播放视频电台」后继续分析，最终从 `libapp64.so` 爆破出密钥并在手机端全链路验证成功。

### 12.1 密钥与算法（实测）

- **统一 AES key**：`saIZXc4yMvq0Iz56`
- **图片（图片主机密文）**：AES-128-**CBC**，PKCS7，**IV = `kbJYtBJUECT0oyjo`**，整文件加密（明文 19944B → 密文 19952B；解密去 pad 8 后与明文完全一致）。
- **HLS 媒体（m3u8 / .ts / init.mp4 / .m4s）**：AES-128-**ECB**，PKCS5，**同一 key，无 IV**，整文件加密。
  - m3u8 解密后为明文 `#EXTM3U...`；电台 `.ts` 解密后首字节 `0x47`（TS 同步）；H265 fMP4 的 `init.mp4` 解密后 `ftypiso5`，`.m4s` 解密后 `stypmsdh`。
- 找法：对 `libapp64.so` 可打印字符串所有 16/24/32 字节窗口，用「已知明文+密文」做主键爆破，再反推 IV。官方 app 图片/HLS 请求头没有业务令牌，加密确实在客户端完成。

### 12.2 关键 API 版本差异：用 `app-version: 1.6.0` 取 `video_hls`

- `article/detail` 在 `app-version: 2.6.4` 下 `video_hls` 为空（且 `video_file` 常空或只在被劫持的明文主机）；长视频/部分条目无法播。
- 同一 token 再发一次 **`app-version: 1.6.0`** 的 `article/detail`（sign 公式不变，token 跨版本可用），可拿到 `video_hls`（形如 `/encry/vd/.../hls/decrypt/index.m3u8`）与 `video_hls_h265`。
- 已在 `_onePostRaw/oneCall` 增加可选 `ver` 参数：`oneCall("article/detail")` 在 2.6.4 结果缺 `video_hls/video_hls_h265` 且 `model_id ∈ {2,3,6,0}` 时，自动用 `1.6.0` 再请求一次并合并字段（所有规则的 detail 调用点自动受益）。
- 电台：`audio/list` 行自带 `encrypt_path`（`/encry/ad/.../hls/decrypt/index.m3u8`），拼 `bootstrap.domains.audio_hls`（`ydp25q92808jv.gdliren123.com` / `qrq66ut51130jv.kzjyh.com` / `5vw5v67h1130jv.kzjyh.com`）即可；媒体主机列表来自 `bootstrap.domains.video_hls` / `audio_hls`。

### 12.3 Rhino 中“解密字节落盘”的可行/不可行 API（重要坑）

- **被 ClassShutter 挡住**：`java.io.File`、`FileOutputStream`、`FileInputStream`、`RandomAccessFile`、`java.nio.file.*`、`java.lang.Class.forName` 等。
- **可用**：`Packages.javax.crypto.Cipher`、`Packages.java.lang.String`、`Packages.java.math.BigInteger`、`Packages.java.io.ByteArrayOutputStream`、`Packages.okhttp3.*`、`java.get` / `java.head` / `java.ajax`、`java.hexDecodeToByteArray`、`java.readFile` / `readTxtFile`、`java.downloadFile`。（`Packages.cn.hutool.core.util.HexUtil` 在 Team 可用，但在 Legado-E 会触发 `java.awt.Color` 类反射失败，最终统一改用 `BigInteger`，详见 §12.8）
- **写任意字节的正确姿势**：
  ```js
  var hex = String(new Packages.java.math.BigInteger(1, plainByteArray).toString(16));
  while (hex.length < plainByteArray.length * 2) hex = "0" + hex;
  var rel = java.downloadFile(hex, "https://one.local/seg.ts,{\"type\":\"ts\"}");
  ```
  - `downloadFile(content, url)` 是 Hex 字符串转文件；**URL 必须带 Legado URL option `{"type":"ts"}`**（类型来自 `AnalyzeUrl.type`，不是后缀推断！）。不带 type 时在不同版本会返回 `""` 或抛 `FileNotFoundException: <cache目录>: open failed: EISDIR`。
  - 返回的是相对 externalCache 的路径（如 `/5af6af79270f52e6.ts`），文件名 = `MD5Utils.md5Encode16(url包含option)`。
- **绝对路径怎么拿**：`System.getProperty("java.io.tmpdir")` = `/data/user/0/<pkg>/cache`，推导 externalCache = `/storage/emulated/0/Android/data/<pkg>/cache`（LegadoTeam 实测 package=`com.legado.app.release`）。也可从上面 EISDIR 报错里正则提取精确路径。jsLib 用 `_oneCacheRoot()` 动态取包名，兼容 Legado-E（无需硬编码包名）。
- **不能建本地 HTTP 服务**：`ServerSocket` 可建，但 `JavaAdapter` 报 `can't load this type of class file`；`new Thread(jsFunction)` 里没有 Rhino Context，JS 不执行。因此放弃本地流式代理，改为「预解密 + 本地 m3u8」。

### 12.4 下载原始字节：URL option type → Hex → 解密 → 写缓存（最终串行版）

- `AnalyzeUrl.getStrResponseAwait()` 里：**当 URL 带 `type` option 时返回 `StrResponse(url, HexUtil.encodeHexStr(getByteArrayAwait()))`**，即响应 body 是原始字节的 Hex 字符串。
- 试验过 `java.ajaxAll(urls, true)` 并发（协程，`AppConfig.threadCount`；返回 `StrResponse[]`，`res.body()` 是方法要写括号），Team 版 4 段约 2.1s、8 段约 3.5s；但 Legado-E 旧版 Rhino 在大字符串/并发下有 OOM 风险（且 debug 长任务超过约 30s 会断 WS）。
- **最终实现改为串行单段**：`java.ajax(segUrl + ',{"type":"ts"}')` 直接返回原始字节的 Hex 字符串 → `java.hexDecodeToByteArray(hex)` → AES/ECB 解密 → `_oneHexFromBytes` → `java.downloadFile(hex, segUrl+',{"type":"ts"}')`。单段约 0.9~1s，41 段电台约 40~55s；内存峰值只保留 1 段，Team/E 都稳。
- 注意：`java.ajax(url)` 失败时会返回堆栈文本而不是抛异常，必须用 `_oneLooksHex` 校验后再 hexDecode；失败则回退 `java.get(url, {})` + `bodyAsBytes()`。

### 12.5 生成可播放的本地 m3u8（Legado 原生播放器直接认）

1. 解密 m3u8 得到明文，解析 `#EXTINF` 与段名；支持 `#EXT-X-MAP:URI="init.mp4"`（H265 fMP4）。
2. 每段解密后用 `downloadFile` 写到 externalCache；绝对路径拼 `file:///storage/.../cache/<rel>`。
3. 生成 playlist：
   - TS：`#EXTM3U` / `#EXT-X-VERSION:3` / `#EXT-X-TARGETDURATION` / `#EXT-X-MEDIA-SEQUENCE:0` / `#EXT-X-PLAYLIST-TYPE:VOD` / 每段 `#EXTINF:<dur>,` + `file://...` / `#EXT-X-ENDLIST`
   - fMP4：`#EXT-X-VERSION:7`，并在段前加 `#EXT-X-MAP:URI="file://.../init.mp4"`
4. 用 `downloadFile(hexPlaylist, "https://one.local/<md5>.m3u8,{\"type\":\"m3u8\"}")` 写入，`ruleContent` 返回 `"file://" + root + plRel`。
5. **实测 Legado 代码支持**：
   - 音频（`bookSourceType=1`）：`AudioPlayService.localMediaItem` 显式处理 `file:` / `content://` / 绝对路径，`MediaItem.fromUri(File(path).toUri())`，ExoPlayer 按 `.m3u8` 识别 HLS（已确认 3.26110117 版本源码含此逻辑）。
   - 视频（`bookSourceType=4`）：`VideoPlay` → GSY `setUp()` → `Exo2MediaPlayer` 使用 `ResolvedDataSource(ExoPlayerHelper.cacheDataSourceFactory)`，底层 `DefaultDataSource` 支持 `file://`；`DefaultMediaSourceFactory` 按 `.m3u8` 走 HlsMediaSource，本地 segment URI 也能读。
   - 全源/订阅源 WebView：有 `preloadJs` 时 `WebView` 暴露 `java` 桥；`java.openVideoPlayer(fileUrl, title, true/false)`（3 参重载带 `@JavascriptInterface`）可直接拉原生播放器。rss_all 已补 `preloadJs: "window.java = java;\nwindow.source = source;"`。
6. 缓存 playlist：`cache.put("one_hls_local_v2_"+md5(m3u8Url), JSON.stringify({rel:plRel}), 21600)`，二次进入 0.02s 命中。`_oneCanDirectMedia` 用 `java.head` 判断直链是否可用（200 且 content-type 非 `text/html`/`application/json` 才可用），host 结果缓存 600s。

### 12.6 各源落地方式（v2.1）

- 所有 jsLib 新增：`ONE_HLS_KEY`、`_oneHlsDecryptBytes`、`_oneAbsHls`、`_oneCacheRoot`、`_oneCanDirectMedia`、`_oneHlsToLocal`、`_onePickMediaLine`；`_oneBootstrapVideoDomains` 保存 `audio_hls`；`_oneApplyHost` 重置 `audio_hls`；`_oneVideoLines` 电台补 `encrypt_path` HLS 线路，视频 **不再跳过 `/encry/`**，标记 `enc:true`。
- **电台版** `ruleContent`：先找直连音频，`_oneCanDirectMedia`（HEAD）可用直接返回；否则对 HLS 调 `_oneHlsToLocal(hlsUrl,"audio")` 返回本地 m3u8。41 段约 40s（首次），缓存后秒开。
- **独立视频源** `ruleContent`：同上选择 MP4 或 HLS 本地解密；7 分钟 1080p 43 段约 45~90s。
- **全能版** `ruleContent`：视频章节改为 `_onePickMediaLine` 后 `java.openVideoPlayer(playUrl, title)` 启动内置播放器；图文/图集照旧。
- **✨ONE一个 RSS**：`ruleContent` 里 `_onePickMediaLine` 预解密；页面 `<video>/<audio>` 本地播放时置空 `src`，按钮 `openNative()` 调 `java.openVideoPlayer(localM3u8,title,true)`；`playIdx` 遇到 `file:` 直接转原生播放器，不自动播放本地 file。
- **ONE全分类 RSS**：补 `preloadJs`；视频/电台分支输出「▶ 内置播放器播放」按钮，点击调 `java.openVideoPlayer(playUrl,title,isFloat)`。
- 图片：保留 v2.0 的 `wsrv.nl` 兜底不动；图片密钥/IV 已拿到，后续如要摆脱第三方可用 `coverDecodeJs` + `imageDecode`（AES-CBC key/IV 见 12.1）。

### 12.7 限制与注意

- 首次播放前必须同步下载并解密全部分段：电台约 40MB/40s，7 分钟 1080p 视频约 80MB/45~90s；Legado 加载章节期间无进度条，需提示用户耐心等待。长视频会线性更慢并占用 externalCache（当前不做自动清理，playlist 缓存 6h；分段文件按 URL md5 命名复用）。
- 视频/音频只有 `file://` 本地 m3u8 路径可用时，`java.openVideoPlayer` 的 `isFloat` 建议订阅源用 `true`（悬浮窗）；独立视频源 `bookSourceType=4` 直接返回 URL 由 VideoPlayerActivity 播放。
- RSS 系列专辑页（`req.type==="series"`）尚未内联本地解密（一次解密多集会非常慢）；单篇文章已支持。
- 当网络正常（明文 CDN 未被劫持）时，直链 HEAD 通过会直接播放，不会走解密，速度快。
- 处理完临时测试书源 `https://one.app/testfile` 已从 1122 删除；Legado-E 上的临时诊断源 `https://one.app/diag` 也已从 1122/1125 两端删除并回读确认。


### 12.8 Legado-E 兼容踩坑（本次真机/诊断源验证）

Legado-E 的 Rhino 是较老的 `org.mozilla.javascript`，与 LegadoTeam 的 `org.htmlunit.corejs` 差异明显：

1. **`java.get(url, null)` / `java.head(url, null)` 在 E 上 NPE**：Kotlin 参数非空检查报 `Parameter specified as non-null is null`。头参数一律传 `{}`（网页/网络请求）；Team 同样兼容。
2. **`Packages.cn.hutool.core.util.HexUtil` 在 E 上直接 `NoClassDefFoundError: java.awt.Color`**：E 的 Rhino `JavaMembers` 反射该类所有公开方法时解析到缺失的 `java.awt.Color`（Hutool 有带 Color 参数的方法），导致整个类包装失败。不要在 jsLib 里引用 Hutool；改用：
   ```js
   var hex = String(new Packages.java.math.BigInteger(1, bytes).toString(16));
   var need = bytes.length * 2;
   while (hex.length < need) hex = "0" + hex; // 必须补前导0，否则丢字节
   ```
   实测 1MB 字节转 Hex：BigInteger 约 46ms；纯 JS 逐字节拼串约 3.8s（不可用）。
3. **E 上超长字符串正则 OOM**：`/^[0-9a-fA-F]+$/.test(hx)` 对 2~5MB hex 串会触发 `NativeRegExp.pushBackTrackState` 堆到 256MB OOM。改用 `_oneLooksHex(s)`：只检查长度/奇偶和首尾各 4 个字符，O(1)。
4. **E 包名不同**：E 的 `System.getProperty("java.io.tmpdir")` = `/data/user/0/io.legado.app.release/cache`（Team 是 `com.legado.app.release`）；`_oneCacheRoot()` 从 tmpdir 提取包名动态得到 externalCache，不硬编码包名，两端一致返回 `file:///storage/emulated/0/Android/data/<pkg>/cache/...`。
5. **E 版 `java.io.File` 同样被 ClassShutter 禁止**，但 `java.downloadFile(hex, urlOption)` + `_oneCacheRoot()` 路径方案可用（诊断源实测返回 `file:///.../8675391e267407c4.m3u8`，单段 1.17s）。
6. **E 版 `Runtime.getRuntime` 等类被屏蔽**，不要指望在 E 里读内存值。
7. **E 版 WebSocket 调试长任务**：实测 20 段串行（20.2s）返回正常，41 段（>30s）WS 会话提前 EOF；正常 App 阅读没有该 WS 调试超时，但调试长时间 HLS 需分段/耐心或看应用内日志。
8. 诊断技巧：给 E 保存一个临时 `https://one.app/diag` 书源（jsLib=当前 jsLib，`ruleSearch.bookList` 调 `_oneHlsToLocal(url,"audio",N)` 返回 JSON 作为书名），通过 WS 1126 `/bookSourceDebug` 跑小 N 逐项定位；测完 **务必删除**（`/deleteBookSources` body 是对象数组 `[{"bookSourceUrl":"https://one.app/diag"}]`）。

### 12.9 261219 追加：本地 m3u8 播放报 `ERROR_CODE_FAILED_RUNTIME_CHECK 1004` 的排查记录

真机：Xiaomi MI 8，Android 10（API 29），LegadoTeam 3.26110117。电台/视频第一次实测在 `ruleContent` 正确返回本地 `file://...m3u8` 后，播放器仍报 `音频播放出错 ERROR_CODE_FAILED_RUNTIME_CHECK 1004` / 视频播放错误。

已确认不是分段文件损坏：
- 用 `java.readFile` 校验所有本地 `.ts`：每个 188 字节一个 `0x47` 同步字节，首尾均为 TS；电台 41 段约 42MB 全通过。
- 用 `android.media.MediaExtractor.setDataSource(本地 .ts 绝对路径)` 验证：音频 TS 识别为 `video/mp2t` + `audio/mpeg`；视频 TS 识别为 `video/mp2t` + `video/avc` 1920×1080 + `audio/mp4a-latm`。
- 电台 HLS 实际是 **MP3-in-TS**（PMT stream_type `0x03`，PES 负载首帧 `FF FB ...`），不是 AAC/ADTS；Media3 的 `MpegAudioReader` 理论支持，需继续验证播放器层。
- 安装包 `no.c.a` 即 `ExoPlayerHelper.createHttpExoPlayer`，`no.a` case 3 为 `DefaultDataSource.Factory(appCtx, OkHttpDataSource.Factory)`，字段 3 为 `FileDataSource`，因此 `file://` 本身不是 DataSource 不支持问题。
- `AudioPlayService` 编译产物 `tp.k` 也确认包含 `content://` / `file:` / 绝对路径的 `localMediaItem` 处理。

本轮修复尝试（v2.2）：本地 m3u8 分段由绝对 `file:///storage/...` 改为**相对文件名**（如 `fe02...ts`），`#EXT-X-MAP` 同样相对化，并加 `#EXT-X-INDEPENDENT-SEGMENTS`；本地 playlist 缓存键从 `one_hls_local_v2_` 升为 `one_hls_local_v3_` 强制重新生成；清空 `/exoplayer` 的 ExoPlayer SimpleCache 排除旧缓存。重新生成电台 m3u8（45.7s）确认内容为相对分段路径。

**踩坑警告**：`java.getTxtInFolder('/logs')` 的实现会在读取后 `FileUtils.delete(folder)` 删除整个日志目录，不能当作只读日志列表工具！这次为看 AppLog 调用后把 LegadoTeam 的日志目录删了；后续要拿播放堆栈应让用户打开 App 的日志页复制，或重启 App 让 `LogUtils` 重建日志文件后再读，但不要用 `getTxtInFolder`。

### 12.10 261219 追加：真实根因「Jsoup 响应体 2MiB/1MiB 截断」+ E 版音频 `file://` Malformed URL 的双端修法（v2.3）

本轮用户复现：视频点一下闪一下退回播放按钮；音频报 `ExoPlaybackException: Source error ... HttpDataSourceException: Malformed URL ... a4.b.E(...:397)`。定位到两个独立根因并已修复（jsLib 见源内，缓存键升至 `one_hls_local_v4_`）。

**根因 A：`j.get(url,{}).bodyAsBytes()` 会被 Jsoup maxBodySize 截断**

- Team 的 Jsoup maxBodySize = **2MiB**：1080p TS 如 `DI0M-00001.ts` 真实 **2,536,880** 字节，`j.get().bodyAsBytes().length` 恒为 **2,097,152**（正好 2MiB）；E/旧版可能是 1MiB（1,048,576）。
- 截断后的密文 AES/ECB/PKCS5 解密必失败 → `_oneHlsGetEncBytes` 返回 null → `_oneHlsToLocal` 全链路返回 `""` → 规则回退远端**加密** m3u8 → 播放器拉 `index.m3u8`（672B 密文）和加密 `.ts`，快速报错（视频“闪一下加载退回”、堆栈落到 `ProgressiveMediaPeriod (w4.r0)`；ProxyPin 也能看到 UA `ExoSourceManager/2.6.4` 的客户端在逐段拉加密 ts）。
- 旧实现优先 `java.ajax(segUrl+',{"type":"ts"}')` 想拿完整 hex，但 `java.ajax` 在部分环境（如 MCP `eval_js`）会抛 `JobCancellationException`，旧代码回退到 `j.get()` 就踩中截断。
- **已验证的三条无截断路径（都走 OkHttp / 原始字节）：**
  1. `java.ajaxAll([url+',{"type":"ts"}'], true)` 返回 `StrResponse[]`，`.body()` 是**完整 hex**：2,536,880B 段 → 5,073,760 字符 hex → `hexDecodeToByteArray` 完整 2,536,880B，AES 解密成功（`j.ajaxAll` 同样可用，单段 `.ajax` 返回完整 hex）。因为 `AnalyzeUrl.getStrResponseAwait()` 在 URL 带 `type` option 时直接 `StrResponse(url, HexUtil.encodeHexStr(getByteArrayAwait()))`，不经过 Jsoup。Team 与 Legado-E 源码均确认有该逻辑。
  2. `java.downloadFile(segUrl)` → `java.readFile(rel)` → `java.deleteFile(rel)`：实测 2,536,880B 全量（下载 2.3s，readFile 8ms），`downloadFile(url)` 用 OkHttp 流式落盘，不受 Jsoup 限制。
  3. 最后才回退 `j.get()`（仅小文件，如电台 175KB 段，或 m3u8 1~2KB 明文）。
- **注意路径语义**：`downloadFile(url)` / `downloadFile(hex, fakeUrl)` 返回相对 externalCache 的路径且**以 `/` 开头**（如 `/834e861a294c81b1.ts`）；`java.readFile(rel)` 传这个相对路径（可带 `/`）；传绝对路径 `/storage/emulated/0/...` 会拼成 `cachePath + /storage/...` 导致读不到（返回 null/0 字节）。写文件 `downloadFile(content, url)` 时 fake URL **必须带 `{"type":"xxx"}`**，它决定 `AnalyzeUrl.type`（并做 hex 解码）；实测 `downloadFile("48656c6c6f", "https://one.local/t1.ts,{\"type\":\"ts\"}")` 读回就是 5 字节 `Hello`。
- v2.3 实现：`_oneHlsFetchPlainChunks(j, entries, limit, onPlain)` 用 `chunkSize=4` 并发 `ajaxAll`（校验 `_oneLooksHex` → `hexDecodeToByteArray`），失败段逐段 `_oneHlsGetEncBytes`（ajax(type) → downloadFile/readFile → j.get）；`_oneHlsPrepare` 统一解析 m3u8；`_oneHlsToLocal` 输出相对段名本地 m3u8（v4 缓存键 `one_hls_local_v4_`）。

**根因 B：部分版本音频播放器不支持 `file://`（Malformed URL）**

- Legado-E 当前源码 `help/exoplayer/ExoPlayerHelper.kt` 的 `cacheDataSourceFactory` 上游只有 `OkHttpDataSource.Factory`，**没有 DefaultDataSource**；`AudioPlayService` 用 `createHttpExoPlayer` + `setMediaItem`，所以 `file://` 进入 OkHttpDataSource → `HttpUrl.parse` 失败 → `HttpDataSourceException: Malformed URL`。用户堆栈 `a4.b.E(...:397)` 就是混淆后的 OkHttpDataSource。Team 新版已补 `DefaultDataSource.Factory(appCtx, okhttpDataFactory)`；但 E/旧版没有 `AudioPlayService.localMediaItem`。
- **E 版音频可用后门**：`AudioPlayService.play()` 里 `if (url.isJsonArray())` 走 `ExoPlayerHelper.getMediaSource(this, url)`，而 Team 与 E 的 `getMediaSource` 都用 **`DefaultDataSource.Factory(context)` + `ProgressiveMediaSource`**（明确支持 `file://`）。因此 `bookSourceType=1` 电台版在本地 HLS 分支返回 **`JSON.stringify(["file:///.../merged.ts"])`**：
  - 新函数 `_oneHlsToLocalTs(m3u8Url, kind)`：要求无 `#EXT-X-MAP` 且段后缀全 `ts`；并发拉取+解密所有段，逐段 `_oneHexFromBytes(plain)` 收集 hex 字符串，`parts.join("")` 后一次 `downloadFile(hexAll, "https://one.local/<md5>.ts,{\"type\":\"ts\"}")` 写成单个 `.ts`（缓存键 `one_hls_ts_v1_<md5>`，写入 cache 6h）。实测电台 1101：26 段→合并文件 **4,597,352B**，首字节 `0x47`（合法 MPEG-TS），耗时约 14s；`java.readFile` 验证通过。不要把 2~7MB 字节用 `BigInteger(1, merged)` 一次转 hex（大整数 O(n²) 慢/易崩），要逐段转 hex 再 `join`。
  - 电台 `ruleContent`：直链可播仍优先返回直链；否则 `_oneHlsToLocalTs` 成功返回 JSON 数组，失败再退回 `_oneHlsToLocal` 本地 m3u8（Team 可播）。
- 视频/全能版：`ruleContent` 仍走 `java.openVideoPlayer(...)`（GSY `Exo2MediaPlayer` / `ExoSourceManager`，cacheEnable=false 时用 `DefaultDataSource`，Team/E 都可读本地 m3u8 + 相对 ts）；RSS 订阅源继续用 `_onePickMediaLine` 预解密，本地文件由「内置播放器播放」按钮调 `java.openVideoPlayer(localUrl, title, true)`。

**验证记录（261219）**

- `eval_js` 绑 `https://one.app`：`_oneHlsToLocal(videoHls,"video",3)` 返回本地 m3u8（5.3s，内容含相对 `10a0ce95...ts` 等）；`_oneHlsToLocal(audioHls,"audio")` 返回本地 m3u8 清单（13.9s）；`_oneHlsToLocalTs(audioHls,"audio")` 返回 `file:///.../834e861a294c81b1.ts`（14.0s）。
- 调试：`debug_source https://one.app/radio --data:...` 测试端直链可用时直接返回 `https://46e9nz.mfpt8g.com/one/FM/XXXJS001.m4a`；若 HEAD 判不可播会进入本地 TS 路径。
- 5 个源已通过 `lan_save.py` 保存到 LAN 1122（团队版）与 1125（E）并返回成功；视频源 `debug_source 搞笑` 搜索/详情/目录/正文全链路正常（24 条结果，正文回到直链 MP4）。
- 仍需真机实测项：E 版电台合并 TS 的 `ProgressiveMediaSource` 实际播放/拖动；Team 端视频首次解密 43 段（1080p 约 100MB）耗时长（约 60~90s，缓存后秒开），需耐心或优先直链 MP4。另外，若测试端为 E 且音频仍报错，请优先确认 E 的 `AudioPlayService` 是否为带 `isJsonArray()` 分支的版本（当前 GitHub main 有）。

### 12.11 261219 追加：所有视频都播同一个视频（`VideoPlay.singleUrl` 残留）+ 全能版电台不走播放器（v2.4）

用户反馈：全能版视频全部播放同一个视频（颜值女神 66820）；独立视频源本来正常，修改后也全部同一个；电台版正常；全能版音频无法播放。查到是 **LegadoTeam 播放器全局状态 bug** + 全能版规则结构问题，已修 v2.4。

**根因 1：`VideoPlay.singleUrl` 一旦变 true 永不复位，所有 `book.isVideo` 书籍都播旧 URL**

- Team 源码（`model/VideoPlay.kt`）：
  - `java.openVideoPlayer(url,title)`（`SourceHelp.openVideoPlayer`）打开 `VideoPlayerActivity` 时带 `videoUrl` extra，`onActivityCreated` 会 `VideoPlay.videoUrl = it; VideoPlay.singleUrl = true`。
  - `VideoPlay.startPlay()` 里 `if (singleUrl) { 直接播 videoUrl 并 return }`，**完全忽略传入 book/chapter 和 WebBook.getContent()**。
  - `singleUrl` 只有 `releaseAllVideos()` 会设回 false；但 `VideoPlayerActivity.onDestroy()` 只调 `stopLoading()`，不调 `releaseAllVideos()`；`VideoPlayService.onStartCommand` 才调（且之后又设成 `videoUrl != null`）。所以 `singleUrl=true` 会一直残留到 App 进程结束。
  - `VideoPlayerActivity` 在 Manifest 是 `launchMode="singleTask"` 且**没有覆写 `onNewIntent`**；若 Activity 还在 task 里，再次 `openVideoPlayer` 会被忽略。
  - 规则侧把 `book.type` 改成 4（视频）/32（音频）后，BookInfo 直接进 `VideoPlayerActivity`/`AudioPlayActivity`（intent 只带 bookUrl，不带 videoUrl）。若此时 `singleUrl` 残留 true，就会永远播残留的 `videoUrl`（本次是之前调试 `debug_source` 触发 `java.openVideoPlayer(66820)` 留下的），且标题栏也显示残留 `videoTitle` → 所有视频/独立视频源都变同一个。
- 另外 `Javascript` 里 `debug_source` 跑 `全能版` 视频正文会真实执行 `_launchNative` 调 `java.openVideoPlayer`，会在测试机上**留下单链接状态**；调试视频/音频正文规则时要注意，或测完重启 App。

**根因 2：全能版音频/视频正文返回的是 HTML+openVideoPlayer，不是播放器要的 URL**

- 全能版 bookSourceType=2，ruleToc 已把视频条目 `book.type=4`、电台条目 `book.type=32`，BookInfo 分别进 `VideoPlayerActivity` / `AudioPlayActivity`；这两个入口都把 ruleContent 结果当 **播放 URL**（音频还支持 JSON URL 数组）。
- 旧 ALL_CONTENT 给视频/电台返回的是 `<img>…` HTML 并在 JS 里调 `java.openVideoPlayer`，导致音频播放器拿到 HTML（或触发单链接状态残留）、视频路径错乱。

**v2.4 修法**

1. 全能版 `ruleBookInfo.init` + `ruleToc` 都设置 `book.type`：`model_id=5 → 32`，`2/3/6 → 4`（其余不动）。
2. 重写全能版 `ruleContent`：
   - `req.type==="video"` 且 `req.media==="audio"`：走 `_pickAudioUrl` → 直链可 HEAD 则直链；否则 `_oneHlsToLocalTs` 返回 `JSON.stringify(["file:///...ts"])`；再退 `_oneHlsToLocal` 本地 m3u8。**直接 return 该字符串**（不要 HTML，也不要 openVideoPlayer）。
   - 视频：`_pickPlayUrl` → 直链/本地 m3u8，**直接 return URL**。
   - `req.id` 分支同样先按 `article/detail` 的 `model_id` 分支返回音频/视频 URL，其他才返回 `<img>/<text>`。
   - 删除 `_launchNative`/`java.openVideoPlayer` 调用（避免再次污染 `singleUrl`）。
3. 独立视频源保持 `bookSourceType=4` + 正文返回 URL 即可，不再受 `openVideoPlayer` 污染。
4. `_oneCanDirectMedia` 改成**无缓存、单次 HEAD 超时 2000ms**：
   - 旧实现有 `_ONE_MEDIA_HOST_OK` 全局内存表与 DB cache（600s），命中后从不刷新；本轮就遇到内存里残留 true（实际 HEAD 被劫持返回 200 `text/html`），导致优先返回被拦截的明文 MP4 而不是本地 HLS。而且部分明文媒体域名连接会挂很久 → 不设超时拖 40s。
   - 现在每次 `j.head(u, {}, 2000)` 重新判定：`2xx/3xx 且非 text/html、application/json` 才算直连可播；否则走本地 HLS。
5. **已保存双端并同步 examples；用户更新后必须“强行停止 / 重启阅读”一次**：当前进程里 `VideoPlay.singleUrl` 可能仍是 true，任何规则都改不了内存里的静态变量；重启后 singleUrl=false，独立视频源/全能版都会恢复正常。

**验证（261219）**

- `debug_source https://one.app` 用 `--data:;base64,eyJpZCI6IjYzMDUxIn0=,{"type":"onech"}`（63051 短视频，5 段）：HEAD 探测 3 个明文 MP4 主机（text/html / 超时）后走本地 HLS，5.2s 返回 `file:///storage/emulated/0/Android/data/com.legado.app.release/cache/047b0e85dfb06bf2.m3u8`（不再返回直接 MP4，也不再调 openVideoPlayer）。
- 同法 id=1101 电台：返回直链 `https://46e9nz.mfpt8g.com/one/FM/XXXJS001.m4a`（该路径 HEAD 当前为 audio 可播；网络拦截时自动回退合并 TS）。
- 注意：`[mxt...]` ProxyPin 里看到的 jcyN 每 60s 拉加密 ts 是旧版/旧缓存客户端残留播放；不是新规则行为。

### 12.12 261219 追加：长视频“点播放无反应”= 全量解密预下载太慢（v2.5 分段章节）

- 长视频 HLS 段数很大：如 66480（model 6 1080p）m3u8 有 43 段、每段约 2.5MB；66820（90 分钟）有 **539 段**、每段约 1.13MB，全量预解密要下 600MB，任何播放器都会长时间无响应。实测 MI8 网络到 ydp 加密 CDN 约 2.3~3.4MB/s，4 段 4.4s、8 段 5.8s，43 段约 40~50s、539 段不可用。
- 另外 `_oneCanDirectMedia` 探测的三个明文媒体域名在手机上会被劫持（HEAD 返回 200 text/html 或连接超时/SSL reset），所以无法用直链绕过；无更清晰度变体（改 1280_720 等路径也不存在），`video_hls_h265` 为空。
- v2.5 方案：**长视频按段拆章节**
  - jsLib 新增 `_oneHlsToLocalRange(m3u8Url, kind, startIdx, count)`：`_oneHlsToLocal` 改为它的包装；只解密/写入选定段区间并生成本地 m3u8（缓存键 `one_hls_local_v4_<md5>_<start>_<count>`，6h）。
  - 两个视频源的 `ruleToc.chapterList` 对含 HLS 的视频先 `_oneHlsPrepare` 取段数：`segN>16` 时拆成 `ceil(segN/ partSize)` 个章节，`partSize = max(8, ceil(segN/30))`（43 段→8 段/段共 6 段；539 段→18 段/段共 30 段）；章节 link data 增加 `segStart/segCount`，标题带（第 x/y 段）。
  - `ruleContent` 收到 `segStart/segCount` 时直接调 `_oneHlsToLocalRange`（跳过要 5s 的直链 HEAD 探测），只下载当前这一小段，返回本地 m3u8；播放结束后 VideoPlayer 的 `onAutoCompletion → upDurIndex(1)` 会自动播下一段。
  - 视频源 `ruleToc` / 全能版 `ruleToc` 都已接好；全能版电台仍走合并 TS JSON 数组不拆。
  - 旧书架里已缓存的视频目录需要“刷新目录”一次才能看到分段章节；新点击/新加入的书自动分段。
  - 实测：66480 单段 8 签（~9MB）约 4s 可返回本地 m3u8，解决“点播放无反应”；短片段（≤16 段如 63051）不拆，保持单集。

### 12.13 261219 追加：撤销 v2.5 长视频拆分 + bootstrap 域列表 TTL 刷新 + 第 3 个 video 域名直连 MP4（v2.6/v2.7）

**用户反馈（否定 v2.5 拆分）**：长视频不要拆分；拆分后点击下一章节仍播放上一章节的视频内容。因此必须撤销分段章节，改为其他方案解决“长视频点播放无反应”。

**已撤销 v2.5 拆分**
- `out_one_video.json`、`out_one_all.json` 的 `ruleToc.chapterList`：删除 `_hlsU/_segN/_partSize/_partCnt/_pst/_pct/segStart/segCount` 分段逻辑，恢复单章节（视频源一行 `▶ 标题`；全能版一行 `🎬 立即播放 · 标题`，电台 mid=5 保持原样）。
- 两个源 `ruleContent`：删除 `req.segStart/req.segCount` 的 range 分支；全能版 `_pickPlayUrl(lines, kind)` 去掉 seg 参数。
- jsLib 中保留 `_oneHlsToLocalRange`（无副作用，作为工具/兼容）但规则不再调用。
- 注意：拆分后“下一章播上一章”的具体机制可能与 Legado `VideoPlay` 自动下一集/本地缓存/章节数据复用有关；按用户要求先恢复不拆分。若以后多集系列视频仍出现跨集串内容，先检查 `VideoPlay.singleUrl` 残留（重启/勿调用 `java.openVideoPlayer`）与播放器 ExoPlayer 缓存。

**长视频“点播放无反应”的真正可用绕法：刷新 bootstrap 域列表，走第 3 个 `video` 域名直连明文 MP4**
- 现象复核：旧 session（`one_session_v2` 缓存 24h）里的 `video` 域是已失效/被劫持的 `46e9nz.../f86xxm.../bcem5f...`（HEAD 返回 200 text/html 或 SSL/超时），导致所有明文 MP4 被判不可用，只能走 43~539 段全量 HLS 解密（40s~数分钟，表现为“点播放无反应”），v2.5 才被迫拆章节。
- 重新 `_oneBootstrap(true)` 后发现当前 bootstrap 返回的 `domain.video` 为 3 个新域：
  - `https://9wf1ah11v16d.k6fpusvn.com` → SSLHandshakeException（被劫持）
  - `https://5vkrue11v16d.4fc8gwzv.com` → 200 text/html（被劫持）
  - **`https://j22d4b11v16d.wa3aejz5.com` → 200 `video/mp4`（可用！）**
- 验证 article 66820 的 `video_file=/one/compress/decry/vd/.../810_1080/aac/h265/mp4/decrypt/jRhO.mp4`（注意路径是 `/decry/` 不是 `/encry/`）：`j.head` 返回 200 video/mp4；`j.get` 带 `Range: bytes=0-63` 返回 206 且字节为 `ftypisom...moov...mvhd`，是完整 H265 MP4，可 Range 流式播放。
- `_oneVideoLines` 的 `addMp4` 会为 `video_file`/`video_download` 生成 3 条明文线路（按 `_oneVideoHosts()` 前 3 个）；`_pickPlayUrl` 逐条 `_oneCanDirectMedia`（2s HEAD 过滤 text/html/ssl），第 3 条命中直接 return 直链；因此长视频不用全量解密 HLS。
- 修复（全部 5 个源 jsLib 同步）：
  1. `_oneBootstrap(force)` 早退条件加 TTL：`ses.token && ses.host && ses.domainsAt && (Date.now()-ses.domainsAt) < 3600000`，否则重新拉 bootstrap 刷新域名（每小时最多一次）。
  2. `_oneBootstrapVideoDomains` 开头 `ses.domainsAt = Date.now();`。
  3. `_oneApplyHost` 重置 session 时加 `s.domainsAt = 0;`。
  4. 老设备 session 没有 `domainsAt`，首次规则调用会自动触发刷新，无需手动清缓存；必要时仍可 `_oneBootstrap(true)` 强制刷新。
- 实测（Team 1122，更新规则后）：
  - `debug_source https://one.app/video --data:;base64,eyJpZCI6IjY2ODIwIn0=,{"type":"onevch"}` → 5.8s 返回 `https://j22d4b11v16d.wa3aejz5.com/one/compress/decry/.../jRhO.mp4`
  - 全能版 66820 → 5.6s 返回同一 j22d MP4；独立视频源 63051 → 5.2s 返回 j22d MP4（1920_1080）
  - 电台 1101 → 3.1s 返回 `https://j22d4b11v16d.wa3aejz5.com/one/FM/XXXJS001.m4a`
- 说明：明文 `video` 域名仍会随网络/时间被劫持；TTL 刷新 + 3 条线路 HEAD 过滤是可持续兜底。若某时刻 3 个 `video` 域名全被劫持，规则会自动回退本地 HLS 解密（长视频仍慢）；此时不要拆章节，可稍后重试/刷新域名。所有 5 个源已重新保存 1122/1125 并回读确认 examples 同步。

### 12.14 261219 播放层五连修：直链探测、ConcatenatingMediaSource2 占位时长、JS 沙箱写文件、hex OOM、域名轮换缓存（v2.8.4）

**背景**：v2.7 后用户复测两端仍「书源点播放无反应 / 电台 2001」。本节为最终根因与修法（全部 5 源 jsLib 同步，双端 1122/1125 保存回读一致）。

#### (1) 间歇性 SNI 拦截让 HEAD 探测天然不可靠（电台 2001 真因）
- 用户网络对媒体域名**间歇性拦截**：同一域名 HEAD/GET 有时 200 video/mp4、有时 200 text/html 拦截页（419B `<html><head>`）、有时 SSLHandshakeException、DNS 挂起 33.5s。HEAD 判「可直连」后播放器 GET 又被拦 → `ERROR_CODE_IO_NETWORK_CONNECTION_FAILED 2001`。
- **修法**：`_oneCanDirectMedia` 改 Range-GET（`j.get(u,{"Range":"bytes=0-255"},3000)`）+ **魔数校验**：206 时读 body 前 16 字节（0x47=TS / offset8 "ftyp"=MP4/M4A / ID3 / "#EXT" / 0xFF），200 时仅按 ct 放行（text/html|json|javascript 一律拒）；301/302/303/307/308 直接放行。
- 探测结果持久化 `cache.put("one_dir_ok_"+md5(url), "1"/"0", 60)`（正负均 60s TTL）——避免每次播放都撞 DNS 挂起；探测与播放同一通道，结果才有意义。

#### (2) ConcatenatingMediaSource2 的 initialPlaceholderDurationMs 只是占位时长
- `AudioPlayService` 对 JSON 数组走 `ExoPlayerHelper.getMediaSource` → `ConcatenatingMediaSource2.Builder.add(source, 3000)`。查 Media3 源码：3000 仅在**源时长未知时当占位**；本地 MPEG-TS 无时长元数据 → 时间线窗口=3 秒（播放/seek 全错）。
- **修法**：返回单个 `file://` 走 `localMediaItem` 分支（`MediaItem.fromUri(File(path).toUri())`），JSON 数组只留给真正的多文件连播。

#### (3) Legado JS 沙箱屏蔽全部文件写类
- 实测：`java.io.File`/`FileOutputStream`/`RandomAccessFile`/`FileWriter` 全部 `[JavaPackage xxx] 不是函数`（java.nio.file.Paths 同），而 `java.lang.String`/`java.math.BigInteger`/`java.util.ArrayList`/`java.io.StringReader`/`ByteArrayOutputStream` 可用。
- **结论：JS 侧唯一写文件通道是 `java.downloadFile(hexString, url)`**；`md5Encode16(s) = md5hex(s).substring(8,24)` 可用 jsLib 的 _oneMd5 复刻，downloadFile 文件名=`md5Encode16(url)+"."+type`。

#### (4) downloadFile hex 通道的 OOM 边界（check_source 撞出来的）
- 合并 TS 旧实现把所有段 hex push 进数组再 `join("")`：33MB 电台 join 出 **67MB 字符串** → `Failed to allocate a 67162696 byte allocation` OOM。
- **修法**：放弃合并 TS，电台改走与视频相同的「分段文件 + 本地 m3u8」（每段 hex 有界）；单段明文 >24MB 直接 `throw "bigseg"` 保险闸（宁可不播不 OOM）。`_oneHlsToLocalTs` 已删除。

#### (5) eval_js 作用域陷阱：jsLib 独立作用域里 raw `java.*` 是 JavaPackage
- `eval_js` 预置已保存源的 jsLib，但 jsLib 函数闭包在**独立作用域**：raw `java.readFile` 解析成 JavaPackage → 静默失败 → 缓存校验永不命中（同一函数 eval 里 14s 重解密、规则期 0.02s 命中，`String(fn)` 反编译源码完全一致）。
- 规则期 jsLib 与规则 `<js>` 合并为同一脚本同一作用域，raw `java.*` 正常。
- **教训**：jsLib 内所有 java 调用统一走 `_J/_C` 包装（`_oneBind` 显式绑定）；排查「eval 与规则行为不一致」先看作用域。

#### (6) HLS 域名轮换 → 缓存键必须「路径化」
- bootstrap 的 audio_hls/video_hls 域名轮换：同一内容换 host 后 md5(完整URL) 缓存键失配 → 重复解密（全能版 36s vs 电台 0.07s 的怪象）。
- **修法**：缓存键与 downloadFile 命名都用「去 host 的路径」：`ck = "one_hls_local_v4_"+md5(path)`；downloadFile 命名传合成 URL `"https://one.local"+path+',{"type":…}'`（合成 URL 只用于命名，不联网）。附带收益：电台版/全能版同一文章共享同一份解密缓存。

#### (7) article/detail 与列表接口字段差异（全能版电台）
- 电台 `article/detail` **不返回 encrypt_path/audio_hls**（在 `audio/list` 里）；全能版 req.id 瘦数据路径因此没有加密线路 → 探测 33s 后返回直链。
- **修法**：mid===5 时用 `_oneAudioFind(id)`（audio/list 全量缓存）补 `encrypt_path/audio_hls` 再构建线路。

#### (8) 缓存优先 + 261219 实测数据
- 规则顺序改为：**本地缓存命中 → 秒回**；无缓存才探测直链（探测前 toast）；直链全挂才本地解密（toast 进度 25/50/75%）。
- 实测：电台 27 段 4.6MB 全新解密 14.3s（带宽 ~0.33MB/s）；缓存命中 0.02~0.9s；视频 5 段 7.3s；串行 4 段 2.0s vs 并发 8 段 4.2s（同带宽，并发不提速，chunk=4 足够）。
- check_source 三源：全能版校验超时 180s（验证链路太长）、video/radio OOM（见 (4)）——app 型源 check_source 结果仅供参考，以 debug_source + 真机播放为准。

### 12.15 261219 v2.9 用户实测闭环：本地优先 + 播放顺序开关
- 用户复测拿到决定性报错：电台 toast `音频播放出错 ERROR_CODE_IO_NETWORK_CONNECTION_FAILED 2001`，堆栈 `HttpDataSource$HttpDataSourceException → SSLHandshakeException: SSL handshake aborted: Connection reset by peer`——**播放器当时在拉远程直链**；同时确认「视频短视频解析之后可以播放」→ **本地 m3u8 + GSY/HlsMediaSource 路径真机可用**（此前从未被真机播放验证过）。
- 结论：SNI/DNS 拦截是**概率性**的——探测单次 GET 通过 ≠ 播放器多条连接都能过；直链优先不能做默认。
- v2.9 顺序改为：缓存命中秒回 → 未缓存默认本地解密（toast 进度/分钟估计）→ 解密失败才探测直链兜底；登录面板新增「▶️ 播放顺序」开关（`source.put('one_play_order')`，local/direct，`FQ_orderBtn()` 动态标签 + `reLoginView()` 刷新），网络好的时候可手动切「直链优先」。
- 长视频全量解密在本网络 539 段需 5~30 分钟，用户判定「太慢」→ 引出 v3.0。

### 12.16 261219 v3.0：长视频分段章节修正版 +「Sigma 内联清单」方式适用性结论
- 用户指定参考「麻豆短剧（Sigma 内联清单）」源的播放方式。其原理：ruleContent 拉取**解密后的 m3u8 文本**，校验分片全是 https 原址后 base64 内联成 `data:/stream.m3u8?;base64,<payload>` 直接给播放器，播放器自己流式拉取明文分片（秒开、长视频无感）。
- **适用性实测结论（对 ONE 不成立）**：ONE 的 HLS 分片与 m3u8 在服务端都是 AES/ECB 密文（实测原始分片首字节 0x26、m3u8 首字节 0xbd，解密后才是 0x47 TS），Legado 播放器无法边播边做 ECB 解密；ONE 也没有麻豆那种 `m3u8/decode` 服务端代理；明文 MP4 只存在于被 DNS 劫持的 video/vplay/vdl 域名（http 明文端口同样被劫持返回拦截页）。→ **Sigma 式流式对 ONE 物理不可行**，最接近的等价物是分段章节。
- v3.0 修正版分段（区别于被否的 v2.5）：
  - TOC 对 segN>20 的视频按 12 段/章拆分（每章 ≈2 分钟内容 ≈ 13.6MB），章节 link 数据内嵌 `{type,lines,segStart,segCount,segTotal}`；segN 结果缓存 `one_hls_segn_<md5(path)>` 6h，探测失败自动重试一次，仍失败则回退整片章节。
  - ruleContent 见 `segStart/segCount` 时直接 `_oneHlsToLocalRange(hls,"video",start,count)`（缓存键 `one_hls_local_v4_<md5(path)>_<start>_<count>` 天然按章隔离）；失败才回退原全片流程。
  - **v2.5 串台根因定位**：分段映射经逐一校验——chunk0 首段=远端 jU2Z-00000.ts、chunk12 首段=远端 jU2Z-00012.ts，本地文件名 = `md5Encode16("https://one.local"+path+',{"type":"ts"}')`，与分段一一对应；两个分段返回不同 m3u8、不同分片文件，串台不可能复现（v2.5 应是当时章节 link 数据/缓存键构造缺陷所致）。
  - 播放体验：首次等待 ≈ 10~26s（视带宽 0.6~1.9MB/s），播完自动下一章（间隙 = 下一章解密时长，约 8~26s）。
- 调试技巧：给 ruleContent 造分段调试键 = `--data:;base64,<b64({"type":"video","segStart":N,"segCount":12,"lines":[{enc 线路}]})>,{"type":"onevch"}`。

### 12.17 261219 v3.1：自适应分段（首章 4 段秒开）+ 分片清单解析缓存
- 用户仍嫌慢 → 首章只解密 **4 段（≈4.5MB）**：真机实测 **4.9 秒开播**（含 m3u8 抓取解密），后续章节每章 12 段（实测 10.0s）。TOC sizes=[4,12,12,…]，标题首章「▶ 标题」、续章「▶ 标题 · 续N」。
- `_oneHlsPrepare` 增加**解析缓存**：`one_hls_entries_<md5(path)>` 存 `{entries:[{p(path),d}],mapUri(path),maxDur}`（TTL 6h），读缓存时把路径重写到当前会话首选 host；仅 `!maxSeg` 时走缓存。收益：每章加载少一次 m3u8 网络请求（还消除了 m3u8 抓取的偶发 46s 抖动点）。
- 调试键注意：lines 必须是**数组**（写成对象会静默返回空内容）。
- 背景预取不可行的结论：SourceCallBack 只有 UI 事件（click/addShelf/saveRead/START_READ/END_READ），VideoPlayerActivity 仅 END_READ（退出时）与 callBackBtn（自定义按钮点击），无章节切换事件 → 无法在播放期间预解密下一章。

### 12.18 261219 v3.2：撤销分段章节 +「电台打开变漫画」根因（bookSourceType 类型陷阱）
- 用户最终拍板：**视频不要分章节**。回滚 v3.0/v3.1 的 TOC 分段与 ruleContent segStart 分支（video 版与全能版四处），恢复单章「▶ 标题 / 🎬 立即播放」整片路径（`_oneHlsToLocal` → 缓存键 `one_hls_local_v4_<md5>`，无 range 后缀）。`_oneHlsPrepare` 解析缓存保留（无副作用，长视频二次加载还少一次 m3u8 请求）。
- 撤销后的权衡（物理限制，非优化空间）：ONE 分片是服务端 AES/ECB 密文、无解密代理端点（见 12.16 Sigma 结论），不分章 = 首次打开必须**全量解密整片**（长视频 539 段 ≈1~3 分钟，带 toast 进度 25/50/75% 与分钟估计）；解密一次缓存 6h 内秒开。用户可接受慢、不可接受拆章。
- **「电台打开变漫画」根因**：电台版书源 `bookSourceType` 被设成了 **1**。Legado 书源类型映射 `0=文字 / 1=漫画(image) / 2=音频 / 3=视频`（本 fork 扩展后 **4=视频**，实测有效），1 会把所有条目按漫画打开。该错误自建源之初就存在，此前一直没暴露——**因为 debug_source 调正文是直接喂 data URL，完全绕过「打开书籍」的 UI 分支**；规则层（详情/目录/正文）全部正常，只有用户真实点击书籍时才会按 bookSourceType 选打开方式。修复：1→2，正文返回 `file://` 本地 m3u8 由音频播放器接手（与全能版电台分支同路径，已真机验证）。
- **连带注意**：bookSourceType 是「打开方式」的初始依据，**书架上已添加的旧书 type 不会随书源更新**——修复后需把旧条目从书架移除重新添加（或重新点开发现页条目）才会走音频播放器。混合型源（全能版）靠 TOC/ruleBookInfo JS 里 `book.type = mid===5?32:4` 逐章覆盖（32=音频/4=视频），单类型源必须靠 bookSourceType 兜底。
- 验证链（本轮全部通过）：回读 bookSourceType → eval_js 绑定书源跑 jsLib 生成 lines 构造调试键 → debug_source 调正文拿 `file://` m3u8。**eval_js 传 url 绑定已保存书源后 jsLib 函数（_oneAudioFind/oneCall/_oneVideoLines）直接可用**，是「调 正文 缺 lines 数据」时最快的数据构造通道，不必手写 API 调用。

### 12.19 261219 v3.3：分片级缓存（续传）+「加载太长」的物理边界与 Thread 崩溃结论
- v3.2 撤销分段后用户反馈「加载时间太长」。晚高峰实测（261219 23:40）：全新视频 66943（546 段）前 40 段解密 34.3s ≈ **1.3MB/s 端到端吞吐**，546 段全片 ≈ 8 分钟——比 v3.0 时代的 1.57~1.90MB/s 更糟，晚高峰带宽下降放大了全量解密等待。
- **全链路排查后确认的四条死路**：①视频 3 个 MP4 明文直链 Range-GET+魔数探测全部 false（与电台 FM 域名同被拦，v2.9 结论同样适用于视频）；②API 单一清晰度 1920_1080（video_hls_h265 空，无低码率可减量）；③Sigma 式明文流式物理不可行（分片服务端 ECB 密文）；④**后台解密线程 = 进程崩溃**。
- **⚠️ Thread 崩溃结论（两次复现，必记）**：`Packages.java.lang.Thread` 在 Legado JS 沙箱里是 function、可构造（`new Thread(new Runnable({run:...}))` OK），但 **`start()` 执行 JS Runnable 会让 App 进程直接死掉**（MCP 端口 ECONNREFUSED，两次不同时段复现；Runnable 里哪怕只写一个 JS 字符串也一样）。即「前台解密前 N 段秒回 m3u8 + 后台线程边播边解密写盘」的流式方案（ExoPlayer VOD 全段列出、文件按预计算名陆续出现）**在 Legado 上不可实现**——Legado JS 是同步模型，无任何安全后台执行者（eventListener 无播放期钩子、定时任务命中率为零、END_READ 会卡死退出 UI）。**在书源 JS 里 `new Thread(...).start()` = 秒崩 App，永远不要用**。
- **v3.3 落地：分片级缓存（续传/秒级重建）**，`_oneHlsToLocalRange` 解密段重构（5 源 jsLib 同步打补丁）：
  - 预计算分片本地名：`rel = "/" + _oneMd5("https://one.local"+path+',{"type":"'+_oneHlsExt+'"}').substring(8,24) + path扩展名`（实测与 downloadFile 命名一致：.ts/.mp4/.m3u8 均吻合；`_oneMd5(s).substring(8,24)` 即 md5Encode16）。
  - `java.readFile(rel)` 返回非 null byte[] 即已解密过 → 直接复用（不再下载解密）；只对缺失段走 `_oneHlsFetchPlainChunks`；segMap 按 entries 下标回填保证 m3u8 分片顺序，`segLocals.length !== rgTotal` 时失败返回（不再可能跳段）。
  - 实测三路径：全新解密（66943 前 40 段 34.3s，miss 全下载）；**m3u8 键删除后重建 142ms**（63051 五段全命中——m3u8 缓存 TTL 6h→24h，过期后靠分片级缓存秒级重建，不再全量重来）；全命中 range（66820 前 24 段 445ms，range 键隔离正确）。
  - **downloadFile 同名跳过（实测）**：已存在文件时返回 rel 但不覆盖——重复解密管线安全，但也意味着**不能用 downloadFile 探测存在性**（对不存在文件会写入空内容并永久占位、堵死后续真写入）；探测只能用 `readFile(rel) !== null`。
  - toast 改进：有缓存时报「复用本地缓存 X/Y 段，需下载 Z 段」，进度改为「X/Y 段（百分比）」。
- **物理结论（如实告知用户）**：单章整片首次打开 = 纯下载时间（60MB ÷ 带宽；晚高峰 ≈8 分钟，非高峰更快），解密过则 24h 内秒开、之后秒级重建；电台 27 段 ≈15~20s 不受影响。若要「秒开」唯一出路是恢复分段章节（首章 4 段 4.9s），属用户取舍。


### 12.20 261229 同类书源映射勘误（优先于 §12.18 的类型表）

§12.18 中“1=漫画 / 2=音频”的通用结论与本次核对的 LegadoTeam/legado 和 Luoyacheng/legado-E 两仓 `BookSourceType.kt` 都相反，禁止直接据此修改其他源。两仓这次均为 `default=0, audio=1, image=2, file=3, video=4`。`BookType.audio=32` 属于书籍运行时位标志。须按安装版本复核 `BookSourceType` → `getBookType()` → 打开方式；规则调试取到链接不证明 UI 已分流成功。此次只勘误文档，不改 ONE 的任何源。详见 [听友 FM 的域名迁移和音频验收](方法-多域名代际迁移与线路池故障转移.md) §8。
