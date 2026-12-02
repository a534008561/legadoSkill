# 方法 · 发布页 → 落地页 targetUrl → 真站 三层线路发现 + AES-HLS 签名短剧订阅源（mg1050.cc 实战）

> 来源：261202 `www.mg1050.cc` 订阅源（芒果短剧）制作，LT + E 双端落库、LT 列表/搜索/正文/真机 WebView 播放全绿。
> 适用：**发布页只是引流页、真站是另一套随机子域 Next.js 站**，且请求体/响应体 AES 加密、m3u8 需要动态 sign 的视频站。

---

## 一、站点三层结构（本次最大新坑）

```
www.mg1050.cc（发布页，301 到随机发布页主机）
   └─ HTML 内 var mainDomains = ["lmg250246ly.cc", ... 49条]
        └─ 随机 15 位子域 + 随机主域，例如 https://abc...xyz.lmg250246ly.cc/
             └─ 落地页（105KB，全部文案 AES 加密、data-page-action="download" 纯引流）
                  └─ 页面内联 JS：targetUrl="https://crr4kx031.mgcf596b7w.cc"
                       └─ 真站（Next.js App Router，随机子域 *.mgcf596b7w.cc，任意子域都通）
```

**结论：发布页列出的 `lmg*.cc` 不是内容站，只是引流落地页；真正的 HLS 内容站在落地页的 `targetUrl` 里。**
直接对 `lmg*.cc` 做书源只能抓到“下载 APP”漏斗，永远没有可播内容。

### 1.1 发现链实现（jsLib，显式传 java）

```js
function MG_discover(s, j) {
  var html = String(j.ajax(MG_pub(s), 15000) || '');
  var m = html.match(/mainDomains\s*=\s*\[([\s\S]*?)\]/);       // 发布页 49 条主域
  // 随机打乱，最多试 6 个：随机子域 + '/' → 抓 targetUrl
  // 注意：落地页 105KB，6 次 ≈ 5~10s，必须放登录面板按钮里手动触发
  var mt = landing.match(/targetUrl="(https?:\/\/[^"]+)"/);      // 真站基址
}
```

- 真站是 **泛子域**：`abc123.mgcf596b7w.cc` 与 `mgcf596b7w.cc` 返回同一套页面；子域可随机生成。
- 兜底：若 `mgBase` 死了，`MG_BASE()` 的 TTL 探活失败会自动重跑发现链；**探活成功才写 `mgChk`**，失败保持 0，避免“死线路缓存 30 分钟”。
- 发布页若直接 301 到落地页（响应体里直接有 `targetUrl`），先直接取 `targetUrl` 作为第一条线路，再走 `mainDomains` 展开。
- 站基址校验：`MG_isSite()` 排除 `xmyuen/nbzkyi/cloudfront` 等媒体 CDN，以及 `*.lmg*.cc`/`mg1050.cc`/`mg51.tv` 等发布页/落地页，防止把 CDN 或引流页误存成 `mgBase`（会把 `/api-backend` 打到错误主机上得到 403/404）。

---

## 二、Next.js App Router 站的接口挖掘

页面 HTML 是 SSR 骨架，数据全在客户端。找接口的最快路径：

1. 抓页面，收集 `self.__next_f.push` 里所有 `static/chunks/...js`；
2. 下载 chunk，`grep 'url:"'` 直接得到接口清单：
   ```
   url:"ShortMovie/ShortMovieList"    url:"ShortMovie/ShortMovieDetail"
   url:"ShortMovie/Channel"           url:"WEB/SearchByKeyword"
   url:"Web/Config3"                  url:"WEB/HotSearchKeywordList"
   ```
3. 搜索/详情的参数名也在 chunk 的调用处：`{KeyWord, SearchType, PageIndex, PageSize}`、`{Id}`、`{PageIndex,PageSize}`。
4. `SearchType` 枚举：Video=1, ShortVideo=2, **ShortMovie=3**, BBS=4, Novel=5, Comics=6, Tea=7, Audiobook=8。

**坑：App Router 的 `page-<hash>.js` 往往只是 loader**，真正接口模块在共享 chunk 里；不要只下载 page chunk 就放弃。

---

## 三、请求/响应加密（本项目固定密钥）

| 项 | 值 |
|---|---|
| 算法 | AES/CBC/PKCS5Padding |
| key | `gFzviOY0zOxVq1cu`（16 ASCII） |
| iv | `ZmA0Osl677UdSrl0`（16 ASCII） |
| 请求 | `X-Should-Encrypt: 1` + body = Base64(AES(JSON))，Content-Type 仍是 form-urlencoded |
| 响应 | 多数接口返回 AES 密文；`Web/Config3` 有时明文、有时密文 → **统一先判首字符** |

```js
function MG_dec(j, txt) {
  var t = String(txt || '').trim();
  if (t.charAt(0) === '{' || t.charAt(0) === '[') return t;   // 明文
  return String(j.createSymmetricCrypto('AES/CBC/PKCS5Padding', KEY, IV).decryptStr(t));
}
```

**`Web/Config3` 是例外**：它要的是**明文表单** `ids=CDNURL,PlayDomain,ImageDomain`（不是加密 JSON）；但响应仍可能加密，走同一个 `MG_dec`。
返回结构 `[{a:pKey,b:value1,c:value2,d:value3,e:value4}]`，`CDNURL` 的 b/c/d 就是三条媒体线路。

**设备指纹**：所有 API 带 `X-AUTH-UUID`（随机 UUID 持久化即可）。缺它时搜索可能返回 `1003 操作频繁`（与 IP 限频叠加）。

---

## 四、RSS 规则架构（接口型 + 轻量壳 URL）

### 4.1 用 `/manifest.webmanifest` 当“壳 URL”

RSS 的 `sortUrl` 必须先发一个真实 HTTP 请求才能进 `ruleArticles`。本站没有可用的列表 HTML。
做法：`sortUrl` 指向一个 **200 且体积极小** 的静态路径，把参数挂在 query 上：

```
🆕 最近更新::{{MG_BASE(source,java)}}/manifest.webmanifest?mg=1&sort=1&p={{page}}
🤖 AI真人::{{MG_BASE(source,java)}}/manifest.webmanifest?mg=1&ch=11&sort=1&p={{page}}
```

`ruleArticles` 不解析这个 body，只从 `baseUrl` 抠 `p/ch/sort/kw`，再自己 `java.post` 接口。
好处：体积 ~200B、不触发站点 SSR、`ruleNextPage="PAGE"` 天然翻页。

### 4.2 `ruleArticles` 必须返回 `java.util.ArrayList`

- LT 的 `getElements` 能接受 JS 数组；**E 版直接 `result as List<Any>`**，Rhino 的 `NativeArray` 会 ClassCastException。
- 统一写法：`var list = new Packages.java.util.ArrayList(); list.add(el); return list;`
- 字段规则用 `@js:result.attr('data-t')` 最稳（E/LT 都不受 `@css:` 前缀差异影响）。

### 4.3 翻页终止（不写死页码）

```js
var pidx = parseInt(d.pageIndex || page, 10);
if (pidx < page) return emptyList;      // 超范围页被站点钳制/回退 → 停
if (page > 1 && items.length === 0) return emptyList;
```
实测 p99 → 0 条、搜索 p9 → 0 条，符合“跟随站点数据量”的要求。

### 4.4 搜索

`searchUrl = .../manifest.webmanifest?mg=1&kw={{encodeURIComponent(key)}}&p={{page}}`
`ruleArticles` 里 `q.kw` 存在 → 调 `WEB/SearchByKeyword`，`SearchType:3`。
`{{encodeURIComponent(key)}}` 由 AnalyzeUrl 当已编码串原样拼接，`ruleArticles` 里 `decodeURIComponent(q.kw)` 还原。

**站点搜索有 IP 级限频**（实测首次出现 `code:1003 操作频繁`，隔一段时间恢复）；`concurrentRate` 至少 `1/1000`，不要主动压测频率。

---

## 五、HLS 媒体签名与 CORS（本次第二个新坑）

### 5.1 m3u8 必须带 sign，否则 403

前端 bundle：

```js
u = (e, t, r="wB760Vqpk76oRSVA1TNz") => {
  let n = Math.floor(Date.now()/1e3).toString(),
      o = `${r}/${t}${n}`,
      i = md5(o).toLowerCase(),
      a = t.includes("http") ? t : e + t;
  return `${a}?sign=${i}&t=${n}`;
}
```

- `t` = 相对路径（如 `MGTV/20261030/xxx/index.m3u8`，**不带前导 /**）
- **m3u8 不带 sign → 403**；分片/密钥不带 sign 在部分 CDN 仍 200，但 **CORS 头会消失**。
- 页内实现：`xhrSetup` 对 hls.js 的**每个请求**（m3u8/key/ts）重新签名（URL 去掉原 query 再拼新 sign）。

### 5.2 三条 CDN 线路的 CORS 差异（决定“线路切换”能不能用）

| CDN | 无 sign m3u8 | 有 sign m3u8 | 有 sign ts | 能否页内 hls.js |
|---|---|---|---|---|
| `mg00gx.xmyuen.com` | 200（无 ACAO） | 200 + `ACAO:*` | 200 + `ACAO:*` | ✅ |
| `txyxxj1.nbzkyi.com` | 403 | 200（**无 ACAO**） | 200 + `ACAO:*` | ❌（manifest 被 CORS 拦） |
| `d39qbtx6v2xbqm.cloudfront.net` | 404 | 404 | 404 | ❌ |

**结论：把 `xmyuen` 线路排第一并默认选中；其余线路保留按钮，页内 XHR 探测后标 ✗。**
`testLines()` 用 `XMLHttpRequest GET signed m3u8` 探测：`onerror/ontimeout` 即 CORS 不通。

**不要**用 `video.canPlayType('application/vnd.apple.mpegurl')` 先判原生（WebView 返回 "maybe" 假支持，必黑屏）；必须 hls.js 优先。

### 5.3 线路失败防死循环

`nextLine()` 先把当前线路 `st.ok[line]=false`，再找下一条 `st.ok!==false` 的线路；全部失败就 `showMask(true)` + Toast 停止。
手动点某条线路时把该线 `st.ok[i]=undefined` 允许重试，否则用户永远点不回已标死的线路。

---

## 六、播放页（type=0 自绘 hls.js）

必备结构：

- 视频 + 遮罩播放键 + 缓冲圈；
- 倍速按钮 `1/1.25/1.5/2/2.5/3`（用户要求最高 3x），`v.playbackRate`，localStorage 记忆；
- 线路按钮：`线路i · host` + 绿/红点（`testLines` 结果），点击切换并重载当前集；
- **自动连播勾选框**（默认开，localStorage）：`ended` 三分支：
  - 非末集 + 开 → 下一集；
  - 非末集 + 关 → 只 Toast；
  - 末集 → 只提示“已经是最后一集，播放结束”，**不得发新请求**；
- 剧集网格（`collectionIndex` 排序，当前集高亮并 `scrollIntoView`）；
- 上一集/下一集按钮；
- 季数：本站详情无 season 字段 → 不做（“如有”）。

**数据来源**：`ruleContent` 里先 `ShortMovie/ShortMovieDetail` 拿 `items[]`（含 `playUrl/collectionIndex/duration`），连同 `Web/Config3` 的 CDN 线路一起 `JSON.stringify` 注入 `var D = {...}`。
正文会被永久缓存，后续新增剧集不会自动出现；需要时删源重加或换 `sourceUrl`。

---

## 七、E 版兼容（本次实锤的新差异）

### 7.1 `java.post` 第三参：E 只接受 `Map<String,String>`

- LT：`fun post(url, body, headers: Any?)`，Map/String 都行；
- **E：`fun post(url, body, headers: Map<String,String>)`**，传 `JSON.stringify(h)` 会类型不匹配。

正解（LT/E 通吃）：构造 Java Map

```js
var h = new Packages.java.util.HashMap();
h.put('Content-Type', 'application/x-www-form-urlencoded; charset=utf-8');
h.put('X-Should-Encrypt', '1');
...
j.post(url, body, h);
```

### 7.2 `ruleArticles` 返回 ArrayList（见 4.2）

### 7.3 `coverDecodeJs` 是“AES 解密 → Base64 解码”两段式

图片 `.js` 内容 = AES-128-CBC 密文；解密后的明文**不是图片字节，而是图片的 Base64 文本**：

```js
var dec = Cipher('AES/CBC/PKCS5Padding').doFinal(enc);   // 明文是 Base64 ASCII
var s = bytesToAsciiString(dec);
var img = java.base64DecodeToByteArray(s, 0);            // 第二段
return img;
```
先做 magic 判断（FFD8/8950/4749/RIFF）避免对明文图重复解密。

### 7.4 WebView 探针返回值：未就绪要 `return null`，不要 `return ''`

`BackstageWebView.handleResult` 只在 `result.isNotEmpty() && result != "null"` 时接受结果；返回空串会**立即结束**（不会重试）。
探针写法：

```js
(function(){
  var v = document.getElementById('v');
  if (!v || v.currentTime < 0.3 || v.paused) return null;   // 触发重试
  return 'PLAY t=' + v.currentTime;
})()
```
本次用它在真机 WebView 里验证到 `PLAY t=2.9 rs=4`，确认签名/CORS/hls.js 全链路。

---

## 八、实测记录（本次）

- LT WS 列表：12 条，标题/时间/封面/链接全对；
- 搜索壳 URL：12 条《徐老师》等，翻页第 9 页 0 条终止；
- 正文：`家中的第三者` 2 集、`回到古代当太子` 97 集，剧集顺序正确；
- WebView 真播：`t=2.9s readyState=4`；
- 点“第2集”切集成功（duration 115s 与接口一致）；
- 3x 倍速后自动连播到第2集，`playbackRate` 保持 3；
- 末集播完 `ended=true` + “播放结束”，不再发请求；
- 点坏线路（txyxxj1）→ CORS 拦截 → 自动回线路1 并继续播放；
- 封面解密：webp 48958B / jpg 260112B，magic 正确。

---

## 九、检查清单

- [ ] 发布页→落地页 targetUrl 链路能取到真站，而不是把 lmg*.cc 当内容站
- [ ] `mgBase` 只存站点域，排除媒体 CDN
- [ ] `MG_BASE` 探活成功才写 TTL；失败自动重发现
- [ ] 请求体 AES + `X-Should-Encrypt:1`；响应明文/密文双兼容
- [ ] `Web/Config3` 用明文表单
- [ ] `ruleArticles` 返回 `java.util.ArrayList`
- [ ] 超范围页/空页终止，不写死页码
- [ ] 媒体 URL 每个请求都重签（m3u8/key/ts）
- [ ] 线路按 CORS 可用性排序，失败不死循环
- [ ] 末集 `ended` 不发新请求
- [ ] E 版 `java.post` 第三参是 Java Map

---

## 十、261202 用户实报修复：登录面板 √ 报错 & 获取线路失败

### 10.1 `Function login not implements!!!`

现象：登录面板点右上角 √ 直接报
`com.script.ScriptException: Function login not implements!!!`，面板关不掉。

根因（`SourceLoginDialog.kt` 实锤）：点 √ 后只要 `loginData` 非空，就会执行

```kotlin
val buttonFunctionJS = "if (typeof login=='function'){ login.apply(this); } else { throw('Function login not implements!!!') }"
source.evalJS("$loginJS\n$buttonFunctionJS") { put("java", ...); put("result", loginData) }
```

**登录面板哪怕完全免登录，loginUrl 末尾也必须写 `function login(){ ... }`**。
本源的写法：

```js
function login() {
  try {
    var p = MGUI_field('发布页地址');
    if (p && p.indexOf('http') == 0) MG_set(source, 'mgPub', MG_trim(p));
  } catch (e) {}
  return 'ok';
}
```

### 10.2 “获取线路”失败的三层兜底

- 发布页依次尝试：用户填的 `mgPub` → `https://www.mg1050.cc` → 永久地址 `https://mg51.tv/`；
- `mainDomains` 解析不到时，退化为全文抓 `*.lmg*.cc`；
- 落地页最多试 **3 个**（原来 6 个，登录动作同步执行，9s+ 容易被用户当成卡死），拿到 2 个唯一 target 即停；
- 全部失败时：**已有线路池不覆盖**；没有则探活当前 `mgBase` / 默认 `MG_DEF_BASE`，回退一条可用线路；
- 面板新增：`手动线路(可填多个)` 文本框 + `✍ 使用手动线路` + `🏠 使用默认线路` + `🧪 线路诊断`（显示发布页状态码/长度 + `mgDiag` 的“发布页xB/主域N/试N/中N”）；
- 线路池为空时 `MGUI_lines()` 直接回退当前 `MG_baseOf()`，面板至少显示“▶ 线路1 · 当前域名”，不再全是“空位”。

**教训：凡是同步执行的登录面板动作，网络步骤要控制在 ~5s 内，并永远留“手动填/用默认”的逃生口。**

---

## 十一、同站小说 / 漫画书源（261202 追加，双端全绿）

短剧之外，同一真站还有 `/novel`、`/comic`，接口与短剧共用同一套 `/api-backend` + AES-128-CBC（key `gFzviOY0zOxVq1cu` / iv `ZmA0Osl677UdSrl0`）。**不要塞进订阅源，做成两个独立 BookSource**，共用同一份 `MG_*` jsLib + `MG_bk*` 扩展 + 同一 18 行登录/线路面板。

### 11.1 接口与规则映射

| 用途 | 小说 | 漫画 |
|---|---|---|
| 列表 | `Web/NovelList` `{Type:0,PageIndex,PageSize,ReadingCount:1,BookStatus:-1,CategoryId?,CreateTime?}` | `Web/ComicsList` `{Type:1,...}` |
| 详情+目录 | `Web/NovelInfo` `{id,PageSize:999}` → `data.newVideos.book` + `data.items[]` | `Web/ComicsInfo` 同构 |
| 正文 | `Web/ChapterDetails` `{bookId,id}` → `data.contents` 纯文本 `\n` 分段 | `Web/ComicsChapterDetails` → `data.contents` 逗号分隔的 `xxx.jpg.js` |
| 分类 | `Web/BookCategories` `{OType:0}` | `{OType:1}` |
| 搜索 | `WEB/SearchByKeyword` `SearchType:5` | `SearchType:6` |
| 封面/图片 | `coverUrl`/图片路径拼 `MG_imgBase`（`Web/Config3` 的 CDNURL 首项，默认 `https://txyxxj1.nbzkyi.com`） | 同左，另需 `ruleContent.imageDecode` |

- `bookSourceType`：小说 0、漫画 2；漫画另设 `ruleContent.imageStyle="FULL"`。
- 目录：小说多数只有 1 章（整篇）；漫画 API 按话号**倒序**返回（第68→第1），用标题数字判断后 `reverse()`。
- 列表/搜索用 `manifest.webmanifest?mg=1&bs=novel|comic&...` 轻量壳 URL 承载参数（Next.js 路由不会把参数带到接口），`ruleSearch.bookList`/`ruleExplore.bookList` 内 `@js` 解析 query 后调 API；返回 `ArrayList<Element>`，字段统一 `@js:result.attr('data-*')`。
- `bookUrl = <真站>/novel|comic/<id>[/<chId>]`，`MG_bkParse` 用 `/\/(novel|comic)\/(\d+)(?:\/(\d+))?/` 同时拿到 kind/id/ch。

### 11.2 ★漫画图片钩子：`imageDecode` 的 result 是 byte[]，不是流

`ImageUtils.decode(src, bytes, isCover=false)`（漫画正文）→ `put("result", byte[])`；
`decode(src, inputStream, isCover=true)`（封面）→ `put("result", InputStream)`。
所以同一份图片解密函数必须**先判 byte[] 再判流**，且：

- **E 版 Rhino 对 Java `byte[]` 访问不存在的属性 `result.read` 会直接抛异常**（`InternalError`），不是返回 undefined。因此不能写 `if (result.read)` 作为第一判断，必须先 `try { if (typeof result.length !== 'undefined' && result.length > 0) enc = result; } catch(e){}`，再 `try { if (result.read) stream = true; } catch(e){}`。
- 失败不要 `return null`（会走 1408×1408 占位图，196062B，是「解密失败」的确定指纹）；失败返回原字节或 `src` 自下载兜底。
- `coverDecodeJs` 与 `ruleContent.imageDecode` 建议共用同一份「byte[]/InputStream 双通道 + 魔数直返 + 纯 base64 直解 + AES→base64→图片 + `src` 自下载兜底」函数。
- 实测：同一 `269568B` 密文 → AES 解密 → base64 文本 `/9j/...` → `java.base64DecodeToByteArray` → `202164B` JPEG；E/LT 双端一致。

### 11.3 真机验证图片解密（不走 MCP 也能测 E 版）

1. 临时探针源：`bookSourceUrl=https://www.mg1050.cc/probestream`，`ruleContent.imageDecode` = 待测函数；
2. `POST /saveBook` 加一本测试书（**bookUrl 必须换新的**，BookController 按 bookUrl 缓存书源）；
3. `GET /image?url=<bookUrl>&path=<图片URL>`（1122/1125 都支持）→ 看返回字节魔数/尺寸；
4. 实测：漫画图 1,236,418B PNG 1080×2340；封面 267,233B PNG 400×866；解密失败则是 196,062B PNG 1408×1408；
5. 清理：`POST /deleteBook` 必须带 `{bookUrl, origin}` 才真正删除（只传 bookUrl 会返回成功但无效）；`POST /deleteBookSources` 传 BookSource 对象数组。

### 11.4 双端验收记录（261202）

- LT `debug_source`：漫画搜索「女友」→ 12 条 → 详情《[3D]女友故事》→ 16 话（第01话在前）→ 正文 100+ 图；小说搜索「老师」→ 12 条 → 详情 → 1 章 → 正文 5605 字分段。
- E 1126 `/bookSourceDebug`：漫画 `https://.../comic/163` 详情 68 话、`--.../comic/163/3837` 正文 15 图；小说 `https://.../novel/73` 详情、`--.../novel/73/74` 正文正常。
- 双端 `/image`：漫画图与封面均解出真实图片（见 11.3）。
- 三个源（短剧 RSS / 小说 / 漫画）均已 LAN 保存到 LT 1122 + E 1125 并回读校验。

### 11.5 成品与文件

- `/workspace/mg1050/mg1050_novel.json`（约 35KB）
- `/workspace/mg1050/mg1050_comic.json`（约 39KB）
- 构建脚本 `/workspace/mg1050/build_books.py`；规则源 `src_book_ext.js` / `src_book_list.js` / `src_book_info.js` / `src_book_toc.js` / `src_book_content_novel.js` / `src_book_content_comic.js` / `src_cover.js`。

### 11.6 列表/分页验证纪律：沙盒 IP 会被 WAF 打 404，改在 App 侧 eval_js

本轮收尾时用沙盒 Python 连续请求 `Web/NovelList`、`Web/ComicsList`、`Web/NovelInfo`，全部返回 **HTTP 404**；同时段 LT `check_source` 2/2 通过、搜索正常。改用 LT `eval_js`（书源上下文）调 `MG_bkList(source,java,...)` 立即返回 `code=200 n=3`，两种 kind 的 p1/p2 都正常。

- 判据：**同一接口「沙盒 404 + App 200」= 沙盒出口 IP 被站点 WAF 限流/拉黑，不是接口改名**；
- 纪律：列表/分页这类「规则已上线」的验证，优先走 App 侧 `eval_js` / `debug_source`，不要用沙盒脚本连续打接口；
- 排查接口是否存在，可用「单次」请求 + 页面 chunk 里的接口名交叉确认，避免把 WAF 404 误判成接口下线。

---

## 十二、最终形态：单源双模式（小说 + 漫画，登录面板切换联动发现）

> 261202 追加。**本节取代 §11 的两个独立书源**：书源列表只保留一个 `🍑芒果书城🔞`，`bookSourceUrl=https://www.mg1050.cc/book`，`bookSourceType=0`。

### 12.1 形态路由：`book.type` 8 / 64

- 小说 `book.type=8`（文本），漫画 `book.type=64`（图片）；
- 必须在 **两处** 重设：`ruleBookInfo.init`（决定详情页「开始阅读」进哪个界面、并随加入书架持久化）与 `ruleToc.chapterList`（WebBook 刚 `removeAllBookType()` 重置过）；
- kind 来源：`bookUrl` 里的 `/novel/<id>` 或 `/comic/<id>`，`MG_bkParse` 统一解析；
- `ruleContent` 统一入口按 kind 分流：小说 `<p>` 分段，漫画 `<img>` 行；`imageDecode` 仍挂在源级，只对 `<img>` 生效。
- E 版真机验证：同一源两本书 `refreshToc` 后，书架 `type` 分别为 **8** 与 **64**，正文分别 5605 字文本 / 15 张图。

### 12.2 登录面板切换 → 发现规则联动

- 登录面板顶部三行：
  - 「发现模式」状态行（`viewName: MGUI_modeName()`，显示 `当前：小说（发现页随此切换）`）；
  - 「📖 小说模式」`action: MGUI_setMode('novel')`；
  - 「🖼 漫画模式」`action: MGUI_setMode('comic')`。
- `MGUI_setMode(m)`：写 `source.put('mgBkMode', m)` → Toast → **`source.refreshExplore()`** → Toast「发现页分类已重置…」→ `java.reLoginView(false)` 刷新面板文字。
- `exploreUrl` = `@js:MG_bkExplore(source)`：按 `mgBkMode` 返回 12 行 `名称::URL`；URL 里保留 **字面量** `{{MG_BASE(source,java)}}` 和 `{{page}}`，由 AnalyzeUrl 在打开分类时二次求值（不要在这里就把域名写死）。
- `searchUrl` 同样联动：`...&bs={{MG_bkMode(source)}}&kw=...`，小说模式搜 5、漫画模式搜 6。

### 12.3 ★为什么必须是 `source.refreshExplore()`，不是 `java.refreshExplore()`

- 登录按钮 JS 绑定：`source` = BaseSource（BookSource 本体），`java` = `SourceLoginJsExtensions`；
- `SourceLoginJsExtensions.refreshExplore()` 只执行 `callback.reUiView()`，**只刷新登录面板自己**，不动发现缓存（LT/E 源码一致）；
- `source.refreshExplore()` 才是 `BaseSource` 的方法：`runBlocking { clearExploreKindsCache() }`，同时清 `ACache('explore')` 与内存 `exploreKindsMap`；
- 该方法带 `if (isMainThread) error(...)`，登录按钮在 `lifecycleScope.launch(IO)` 中执行，正好是后台线程；
- 源码级缓存键 = `md5(bookSourceUrl + exploreUrl)`，只依赖字段原文；`@js` 的**结果字符串**存在 ACache 里，所以不主动清缓存时切换模式不会生效；
- `ExploreAdapter.onPause()` 会 `sourceKinds.clear()`，所以「登录面板切换 → 返回发现页」会重新 `exploreKinds()`，此时缓存已被清 → 读到新模式的 12 个分类。若发现页已在前台驻留未 pause，Toast 提示「未变时长按书源→刷新」即可（长按菜单的「刷新」同样调用 `clearExploreKindsCache()+exploreKinds()`）。

### 12.4 实测记录（261202）

| 项 | 结果 |
|---|---|
| LT `eval_js`：`MG_bkMode` / `MG_bkExplore` | 默认 novel，12 行；切 comic 后 12 行；`source.refreshExplore()` 返回成功 |
| LT `check_source` 小说模式 | 1/1 通过（checkKeyWord=妈妈） |
| LT `check_source` 漫画模式 | 1/1 通过 |
| LT `debug_source` 小说「老师」 | 12 条 → 详情 → 1 章 → 正文 5605 字 |
| LT `debug_source` 漫画「女友」 | 12 条 → 详情 16 话 → 正文 100+ 图 |
| E `refreshToc` + `getBookContent`（comic） | 书架 type=64，正文 15 图 |
| E `refreshToc` + `getBookContent`（novel） | 书架 type=8，正文纯文本 |
| 登录函数模拟 | `eval(loginUrl)` 后 `MGUI_setMode('comic')` → mode=comic、exploreLines=12；再切回 novel 正常 |

### 12.5 成品与文件

- `/workspace/mg1050/mg1050_book.json`（约 42KB）
- 构建脚本 `/workspace/mg1050/build_book_all.py`
- 新增规则源：`src_book_mode.js`（`MG_bkMode/MG_bkModeName/MG_bkExplore`）、`src_book_content_all.js`（双形态正文）；`src_book_info.js`、`src_book_toc.js` 增加 `book.type` 设置；`src_login.js` 增加 `MGUI_modeName/MGUI_setMode`。
- 旧的两个独立源（`/novel`、`/comic`）已从 LT/E 删除；**旧源加入书架的书需要换源或重新加入**（origin 已变为 `/book`）。
