# 方法：91porna 订阅源「playback API 换流 + E 版 java.post 不可用」双通道修复（261108）

> 蓝本：独立订阅源 `91porna / https://abuse.woneufoy.cc`（**不是** 418.sol148.com 的 91PORN，
> 也不是 91爆料·吃瓜）。LT(1122/WS1123) 与 legado-E(1125/WS1126) 双版交付。
> 成品：`/workspace/porn91a/porn91a_rss_lt.json` + `_e.json`（35.7KB / 35.7KB，数组版 `_arr.json`）。

---

## 0. 一句话总结

站点把「`document.write(strencode2(...))` 直出 `<source>`」改成了
**`POST /api/videos/<id>/playback` 换流 + m3u8(AES-128) + CDN 自定义头**；
旧 `ruleContent` 抓第一个 `<script>` 命中 `window.image_webp_config` ⇒
Rhino `ReferenceError: "window" 未定义` 恒定正文失败。
更隐蔽的是 **legado-E 的订阅源 `<js>` 环境里 `java.post` 可见但调用恒抛
「找不到方法」**，⇒ 必须做「LT 规则内 POST 直出 / E 返回站点自带 embed 播放页」双通道。

---

## 1. 故障指纹（先跑 LAN WS 基线，不要猜）

```
[00:00.3] ≡获取成功:/comic/index/video?category=new_update&page=1   ← 列表正常 23 条
[00:00.5] ︾开始解析内容页
[00:00.6] com.script.ScriptException: EcmaError: ReferenceError: “window” 未定义。
          (<script-1822>#5(eval)#1) ... AnalyzeRule.evalJS:289
```
- 列表规则 `.video-item:not([data-ad_slot_key])` / `img@alt` / `.bg-black.rounded-large.text-white@text`
  / `img@data-src` 全部仍有效（站点只改了播放层，没改列表层）。
- 触发点：embed 页第一个 script 是
  `<script>window.image_webp_config={...}</script>`，旧规则
  `res.match(/<script>([\s\S]*?)<\/script>/)[1]` 取到它并 `eval` ⇒ Rhino 无 `window`。

## 2. 新播放协议（现场抓包，全部游客态、无需 Cookie）

| 步骤 | 请求 | 关键返回 |
|---|---|---|
| ① 详情页 | `GET /comic/index/detail?video_key=448151` | JSON-LD `"embedUrl":"https://<当前域>/comic/index/embed?id=448151"`、`<h1>` 标题、6× `<meta property="video:tag">` |
| ② 换流 | `POST /api/videos/448151/playback` body `{}` header `Content-Type: application/json` | `{"status":1,"data":{"streams":{"main":"https://…/….m3u8?auth_key=…&via_m=91pron_web"},"cdn":{"authKey":"x-cdn-auth","authValue":"4aae…","app":"065","m3u8Enabled":true}}}` |
| ③ 播放 | `GET <main>` | 38329B m3u8，`#EXT-X-KEY:METHOD=AES-128,URI="…crypt.key?auth_key=…"`，218 个 ts 分片 |

- **CDN 头对照实验**：带 / 不带 `x-cdn-auth` + `x-cdn-app` 都能 200 拉 m3u8、key(16B)、ts(1.4MB)
  ⇒ 头不是必需，但播放器里仍按站点前端 `xhrSetup` 同判定注入，兼容以后站方收紧。
- **封面**：`ruleImage` 的图是明文 JPEG（FFD8FF，54KB）。旧源 `coverDecodeJs` 写死
  `createSymmetricCrypto('AES/CBC/NoPadding',...).decrypt(result)`，App 内实跑抛
  `ArrayIndexOutOfBoundsException: length=123; index=126` ⇒ **清空 coverDecodeJs**。

## 3. ★★★ 本次最大新难点：E 版订阅源 `<js>` 里 `java.post` 不可用

### 现象（E 版 WS 1126 正式版第一轮）
```
≡获取成功:https://abuse.woneufoy.cc          ← 仅 E 版写死打印 sourceUrl，见历史文档
⚠ 播放地址暂未取到 … InternalError: 找不到方法
  “io.legado.app.model.analyzeRule.AnalyzeRule.post(org.mozilla.javascript.ConsString,string,string)”
```

### 三组探针（临时改 ruleContent 落库 → WS 读返回值，**测完必须重存正式版**）
```
PROBE3: {"webView":"", "ajaxSame":54093}
PROBE2: {"ajax":"", "get":"ERR:…get(string,string)",
         "connect":"", "post1":"ERR:…post(string,string,string)",
         "post2":"ERR:…post(string,string,string)",
         "type_post":"function","type_ajax":"function","type_get":"function",
         "type_connect":"function","webView":"function","startBrowser":"function"}
```
**决定性结论**：
1. `typeof java.post === 'function'` **但一调用就抛「找不到方法」**，连**纯字面量**参数
   `java.post('https://…','{}','{…}')` 都报 `post(string,string,string)` ⇒
   **不是 ConsString / 字符串拼接问题**（第一版误判，已由「字面量组」反向验证排除）。
2. `java.get(url, header)` 同款不可用；`java.ajax` / `java.connect` 能调但对 POST-only API
   返回空（GET 被拒）；`java.webView` 在无 WebView 上下文时静默返回空。
3. `java.ajax('/comic/index/embed?id=…')` **可用且返回完整 54093B HTML** ⇒ 这是突破口。
4. 该差异**只在 E 版**；LT 版 `java.post` 在 `eval_js` 与规则 `<js>` 里都正常（300ms 返回 JSON）。
5. 与历史 `coverDecodeJs` 里 `java.hexDecodeToByteArray` 可见但调用抛异常是**同型坑**：
   **「typeof === function」不等于「能调用」，必须真机探针跑一次调用**。

### ★ 双通道修法（最终交付）
```
LT：ruleContent 内 java.post(...) → streams.main → 输出 hls.js 播放器 HTML
      （data-src=encodeURIComponent(m3u8) + data-cdn=encodeURIComponent(CDN配置)，
        <script src="<当前域>/static/web/js/lib/hls.js">，setupCdn 注入 x-cdn-auth/x-cdn-app）
E ：java.post 抛错被 catch ⇒ 回退「返回站点自带 embed 播放页」
      （java.ajax 拉 /comic/index/embed?id=<id>，注入 <base href="https://<当前域>/">
        把 /static/... 与 /api/... 相对路径绝对化 + 一段全屏 CSS，
        页面自带 dxPlayback 用浏览器 fetch 发同一个 POST，绕开书源 JS 绑定限制）
```
- **不要**试图在 E 版用 `java.webView` 自造 fetch 页（无上下文恒空）；
- **不要**把 `java.post` 包成 `Packages.*` Java 反射（订阅源 `<js>` 无该绑定，徒增复杂度）；
- 回退页保留站点混淆脚本原样，只加 `<base>` 和样式，站点以后改 JS 也自动跟随。

## 4. ★ 第二个坑：`ruleLink` 多 `<a>` 拼串 → 正文取错视频

基线修好后 WS 出现：
```
└获取文章链接 https://abuse.woneufoy.cc/comic/index/detail?video_key=448151
/comic/index/search?keyword=探花
/comic/index/search?keyword=留学生 …（共 7 行）
≡获取成功: https://…/detail?video_key=448151%0A/comic/index/search?...  → 「页面没有找到」
```
- 根因：`ruleLink = a.0@href` 在 Legado 里不是「第一个 a」；
  `@js:` 里 `java.getString('a@href')` 会把条目内 **7 个 a 的 href 换行拼接**
  （`RssParserByRule.getItem` 的 `getString(..., isUrl=true)` 原样入库）。
- **修法**：`tag.a.0@href`（jsoup `.0` 位置索引取首元素），并加构建断言禁止裸 `a@href`。
- **连锁坑**：畸形 URL 里仍含 `video_key=448151`，但页面是「页面没有找到」SEO 页，
  其推荐位含别的 `video_key` ⇒ 旧正文 `id` 从页面首个 `video_key` 取会拿到**别的视频**
  （WS 实锤取到 `223003d6…`）。⇒ **id 优先级必须改成「先实际请求 URL(baseUrl) 的
  `video_key`，再页面自报」**，SEO 大页里到处是推荐位 ID，不能用 `html.match` 首选。

## 5. 登录面板（发布页 / 线路 / 测速 / 检查登录状态）

- 发布页 `91porna45.com`（`91porna94.com` 同模板可达，`dizhi8.pages.dev` 本环境 RST）。
  线路**不是** meta refresh/302，而是**内联 JS 词表随机子域**：
  `words='abandon,ability,able,above,…'.split(',')` + `Vx.random()` →
  `location.protocol+'//'+word+'.woneufoy.cc'`（备用 `*.dbzgiriy.com`）。
- 静态 HTML 只含 `origin.woneufoy.cc` / `f3725.woneufoy.cc` 固定导航域。
- ★ CloudFront 泛解析实测：`abandon/ability/able/above/abroad/absence/beta/f3725/origin`
  等**任意合法英文词** `.woneufoy.cc` 首页均 200/440KB ⇒ 解析策略 =
  「静态同族域 + 词表前若干合法词 + 内置兜底」，最多 8 条按钮（站点加线自动跟随）。
- 面板 19 行：发布页/搜索词输入框 + 应用按钮 + 🧭一键取路线 + ⏱测速(ms 写入各按钮) +
  🔍检查登录状态 + 🌐打开网站 + 📋显示全部 + 📍当前线路动态 label + 8×路线按钮。
  每个阶段都有 Toast（①/4 开始获取 → ②/4 已获取解析 → ③/4 共 N 条 → ④/4 已写入；
  测速逐条 `[i/N] host → ms`；切换 ①/3→③/3）。
- **真机预检全绿**（把 jsLib+loginUrl 拼进临时 ruleContent，WS 读返回值）：
  `PA_fetchPub` 解析出 8 条、`PA_testAll` 写 `⚡319ms f3725 / 474ms abandon / …`、
  `PA_switch(1)` 后 `PA_base()` 立即跟随、`login` 存在、`PA_checkLogin` 正常。
- **本源无需登录**（游客态 playback API 200、`set-cookie` 无、无登录墙），
  「🔍 检查登录状态」输出「线路正常 + 游客态可直接观看」；🌐 打开网站仅供自愿登录。
- **搜索频控**：本次全程未打 `/comic/index/search`；`sortUrl` 的「🔍 搜索」分类读用户自填
  `PA_kw()`（源变量），`searchUrl` 仅在用户主动搜索时触发；预置分类仍是固定 `category=` 列表页。

## 6. 线路注入与翻页（沿用历史 v5 已双版实锤配方）

- `{{PA_base()}}` 内联在每条 `sortUrl` / `searchUrl` 前缀：`AnalyzeUrl.replaceKeyPageJs()`
  **先求值 `{{}}` 再 `NetworkUtils.getAbsoluteURL(baseUrl, …)`**（live 源码实锤），
  故线路每次请求实时生效，绕开 `sortUrls()` 的 ACache 缓存。
- `PA_base()` 四级兜底优先读 `this.source.getVariable().paLine`（面板 `PA_writeLine` 双写
  `source.put` + `setVariable`，保留 `page`，**不写死页码上限**）。
- `ruleNextPage = PAGE`（源码 `.uppercase()` 判定，小写 `page` 等价）⇒ 回传含 `{{page}}`
  的 sortUrl，loadMore 自动 page+1；站点每页 23 条且自带下一页链接，不设上限。
- **正反对照**：把 `sourceVariable_https://abuse.woneufoy.cc` 改 `origin.woneufoy.cc`，
  WS 的列表 URL / 文章链接 / 内容页 URL **三处全部跟随**，正文仍出正确 m3u8；复位后全绿。

## 7. 交付与验证链（本次实际跑通）

1. LAN `/getRssSources` 按 `sourceName=91porna` + `sourceUrl` 精确锁定（E 版 3483 条里
   另有几十条同名 ©91porn，必须按主键过滤）。
2. `build.py` 只覆盖 `header/coverDecodeJs/jsLib/loginUrl/loginUi/ruleContent/ruleLink/
   sortUrl/searchUrl/ruleNextPage/sourceComment/lastUpdateTime`；
   `ruleArticles/ruleTitle/ruleImage/rulePubDate/singleUrl/type/customOrder` 等原样保留（断言）。
3. `/saveRssSources`（**body=数组** + `x-legado-token`）双版各落库 →
   `/getRssSource` 回读**逐字段 diff 0**。
4. WS：LT 1123 列表 23 条 + 文章链接单行 + 完整 `4f839f…m3u8` + CDN 头；
   E 1126 列表 23 条 + `<base href>` + `videoPlayer` + `dxPlayback` 回退页。
5. ★ **WS 结果帧偶发在「内容页解析完成」后 EOF 不推正文**（历史 E 版同款，非规则失败）：
   判据补「无 Exception + 无『⚠ 播放地址暂未取到』」，并用 **MCP eval_js 直接执行
   正式版 ruleContent**（从 LAN 回读规则 → 剥 `<js>` 壳 → 把末尾表达式补 `return` →
   `eval` 注入 `result/src/baseUrl/source/java/PA_base`）拿返回值：
   **3953B hls.js 播放器 + `4f839f…m3u8` + `x-cdn-auth`，无错误页**。
6. ⚠ 诊断桩/预检桩会覆盖落库 ⇒ 每轮结束后**必须重存正式版**并回读 `hasProbe=false`。

## 8. 三条可复用铁律

1. **「typeof java.xxx === function」不等于能调用**：E 版 `AnalyzeRule` 暴露的 Rhino 绑定
   与 LT 有差异，必须真机探针跑一次**纯字面量调用**（排除 ConsString 误判）再定方案。
2. **书源 JS 发不了 POST 时，把「站方自己的播放页」交给内置浏览器**：
   `java.ajax` 拉回完整 embed HTML + 注入 `<base href>` 绝对化相对资源 ⇒
   页面内 `fetch` 自己发 POST，双版通用、免逆向混淆、站点改 JS 自动跟随。
3. **订阅源列表是 SEO 大页时，`ruleLink` 必须 `tag.a.0@href` 且正文 video_id 必须优先取
   实际请求 URL**：否则多 a 拼串 / 推荐位 ID 会让「看起来拿到直链」但播的是别的视频。

---

## 9. 261108 九轮报障「封面图不显示」= 我上一轮引入的回归（误清空 coverDecodeJs）

### 症状与错误的第一反应
用户报「封面图不显示」。HTTP 日志里所有 `pic.drleao.cn/...?auth_key=` 都是 **200 / 20~150ms**，
上一轮我据此 + `curl` 的 `size=54368` 就断言「封面是明文 JPEG、旧 AES 解密会抛
ArrayIndexOutOfBoundsException ⇒ 清空 coverDecodeJs」。**这个结论是错的**，错在两点：

1. **`xxd` 不存在导致魔数没看成**：当时命令 `xxd -l 24 cover.bin` 失败但我没补看，
   误把「HTTP 200 + 大小」当成「明文」。实际 `od -An -tx1 -N16 cover.bin` 是
   `09 3d e3 b1 fc 4a f4 6f  f2 23 ac 4c 8b db 07 6a` —— **不是 FFD8FF，是 AES 密文**，
   且 54368 = 16×3398 严格块对齐（加密的强指纹）。
2. **App 内那次「抛 ArrayIndexOutOfBoundsException」的验证本身无效**：我传的是
   `java.ajax(url)` 返回的 **String**（长度 123 的非块对齐字符串），不是
   `ImageUtils.decode` 实际给的 byte[] / InputStream。用错类型的 input 得出的异常，
   不能作为「规则有问题」的证据。★ 铁律：**验证 Hook 类规则必须复刻真实入参类型**。

### 决定性反向验证（三组）
- OpenSSL：`enc -d -aes-128-cbc -nopad -K <hex(key)> -iv <hex(iv)>` →
  明文头 `ff d8 ff e0 00 10 4a 46 49 46`（JFIF）、尾 `d9 07 07…`（0x07 填充）。
- App 内 `java.createSymmetricCrypto('AES/CBC/NoPadding', key, iv).decrypt(byte[])`
  → `{"head":"ffd8ffe000104a46","isJpeg":true}`（byte[] 形态）。
- App 内把真实密文包成 `new Packages.java.io.ByteArrayInputStream(cipher)` 当 `result`
  再 eval 正式版规则 → 同样 `isJpeg:true`（**InputStream 形态，即真实调用链**）。
- 明文 JPEG 输入 → 魔数跳过分支原样返回（`plainPass:true`）。
- 网络层对照：无 Referer / 完整 Chrome UA+Referer / 新旧 auth_key 四种组合，
  **全部返回同一份 54368B 密文** ⇒ 不是 Referer/UA/签名导致的形态差异。

### 正确修复
恢复 `coverDecodeJs`（保留原单行 `createSymmetricCrypto(...).decrypt(result)` 语义），
只加一个极小的**明文魔数跳过**前缀（站方以后若改回明文图不至于被 AES 误伤）：
```js
(function () {
  try {
    var r = result;
    if (r && typeof r.length === 'number' && r.length > 3) {
      var a = 255 & r[0], b = 255 & r[1], c = 255 & r[2];
      if ((a===0xff&&b===0xd8&&c===0xff)||(a===0x89&&b===0x50)||(a===0x47&&b===0x49)||
          (a===0x52&&b===0x49)||(a===0x42&&b===0x4d)) return r;
    }
    return java.createSymmetricCrypto('AES/CBC/NoPadding','f5d965df75336270','97b60394abc2fbe1').decrypt(r);
  } catch (e) { return result; }
})()
```
不要写成 90KB 的双路径反射版（`Array.newInstance`/64KB base64 常量），hutool 的
`decrypt()` 本就同时接受 byte[] 与 InputStream 并直接返回 byte[]，原单行最稳。

### ★★ 源码级调用链（决定「哪个端点能验证封面」）
```
RssArticlesAdapter.convert():
  RequestOptions().set(OkHttpModelLoader.sourceOriginOption, item.origin)   ← 传 RssSource 主键
        ↓
OkHttpStreamFetcher.loadData(): source = SourceHelp.getSource(sourceUrl)
OkHttpStreamFetcher.onResponse(): ImageUtils.decode(url, responseBody.byteStream(),
                                  isCover=true, source)                  ← result 是 InputStream！
        ↓
ImageUtils.decode(InputStream 变体): evalJS(coverDecodeJs){put("result", inputStream)}
                                  as ByteArray → ByteArrayInputStream
        ↓
decode 返回 null ⇒ onStreamReady(null) ⇒ failUrl.add(url) + 「封面二次解密失败」
```
⇒ **三个可复用结论**：
1. `coverDecodeJs` 的 `result` 在真实订阅封面链路上是 **InputStream**（不是 byte[]，
   也不是 String）；Kotlin 侧要求返回值 `as ByteArray`。
2. **解密失败会把该图 URL 加进 `failUrl` 内存黑名单** ⇒ 恢复规则后用户仍看不到封面时，
   要**下拉刷新 / 重启 App** 清掉黑名单（历史「三层缓存中毒」同型）。
3. **`/cover` LAN 端点不能用来验证 coverDecodeJs**：
   `BookController.getCover` 是 `ImageLoader.loadBitmap(appCtx, coverPath)` **不带 sourceOriginOption**，
   且 catch 里回退 `BookCover.defaultDrawable`（84×112 / 11160B 固定占位图）。
   我曾用它做 A/B 得到两组完全相同的 11160B 彩色 PNG（725 色），误以为「封面本就明文」
   —— 那是占位图。★ 判据：**A/B 两组字节级完全相同且恒 84×112 ⇒ 该端点根本没走源解密**。
   验证 Hook 规则请用「App 内 eval_js 复刻真实 result 类型」或真机 UI 观察。
