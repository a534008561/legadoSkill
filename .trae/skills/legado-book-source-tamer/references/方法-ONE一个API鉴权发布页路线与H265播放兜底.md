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
