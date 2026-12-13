# 方法：订阅源「真机规则链离线验证」与 DNS 污染 / SNI 封锁分层定性

> 蓝本：261107 ExHentai(http://exhentai.org/) 订阅源制作。
> 关键词：LAN WebSocket 调试、RssSourceDebug、@css 多布局兼容、header `<js>` 动态注入 proxy、
> 里站 Cookie、本地样本 HTML 喂规则链、`debug_source` 离线验证、不写死分页上限。

---

## 0. 本次交付结论（先看这个）

- 成品：`/workspace/exhentai/exhentai_rss.json`（32KB / 41 字段），LAN `/saveRssSources` 落库，
  `getRssSources` 回读 **41 字段差异 0**。
- 规则链**已经在 App 真机 Rhino 环境里跑通**（不是沙盒仿真）：列表 4 字段 + 正文全套元数据/标签/缩略图。
- 唯一未打通的是**手机到站点的网络层**：DNS 投毒到假 IPv6 + SNI 封锁，且里站需登录 Cookie。
  ⇒ 做成登录面板可配置「代理 + Cookie」，用户配好即可用；这两项不是书源规则能绕过的。

---

## 1. ★★ 网络阻塞必须「分层定性」，别把三层问题混成一个

排查用**对照实验 + 反向验证组**（缺反向组会得出错误结论）：

| 层 | 证据（本次实锤） | 判据 |
|---|---|---|
| L1 DNS 投毒 | `failed to connect to exhentai.org/2a03:2880:f134:...` / `e-hentai.org/2001::7459:f308`；备用 `67.228.102.32` 也 15s 超时 | 假 IPv6 段（`2001::` / `2a03:2880:` = Facebook 段） |
| L2 SNI 封锁 | URL 内嵌 `{"dnsIp":"172.66.132.196"}` → `javax.net.ssl.SSLHandshakeException ... Connection reset` | **反向验证**：`dnsIp:"1.2.3.4"` 打 baidu → timeout（证明选项生效），真实 IP → 握手被 reset ⇒ 不是 DNS 问题了 |
| L3 出口 IP 限频 | 沙盒 curl 走透明 IPv6 网关 `fdfe:dcba:9876:1::4` 能拿到真实页，但返回 `This IP address has been temporarily banned ... expires in 22 hours` | 换路径/带 cookie 都 241B 限频页，只有 `api.php` 与 `ehgt.org` 图床还活 |

**三条最容易被误判的坑**：
1. `java.connect(url, "{\"dnsIp\":...}", ms)` **第二参是 header 不是 URL 选项** —— `dnsIp` 写这里**完全无效**。
   正确写法是内嵌进 URL 本体：`'https://e-hentai.org/,{"dnsIp":"172.66.132.196","headers":{...}}'`。
   反向对照：把第二参写成 `{"dnsIp":"1.2.3.4"}` 去打 baidu 仍 211ms 成功 ⇒ 证明没生效。
2. `java.connect` / `java.ajax` 失败**不抛异常**，而是返回 1.6~2.6KB 的**异常堆栈串**（HTTP code 仍是 200）。
   判活必须 `/Exception|timeout|Failed to connect/i.test(body.slice(0,200))`，只看 `length` 或 `code` 必假阳性。
3. `java.get(url)` 在 `eval_js` 空白环境返回**空串**（`len=0`），不是可用请求通道；
   `java.webViewGetSource('',url,'','',false,8000)` 走 WebView 独立栈，本次返回 `网页无法打开` 2200B ⇒ WebView 也被同一网络策略挡住。

**结论定式**：沙盒可达 ≠ 手机可达；手机可达 ≠ 站方放行。三层要分别给证据，别笼统写「网站打不开」。

---

## 2. ★★★ `header` 用 `<js>` 动态注入 `proxy` 是官方原生能力

源码（`BaseSource.getHeaderMap` + `AnalyzeUrl.init`，LT/E 两版一致）实锤：

```kotlin
// BaseSource.kt
fun getHeaderMap(hasLoginHeader: Boolean = false) = HashMap<String,String>().apply {
    header?.let {
        val json = when {
            it.startsWith("@js:", true) -> evalJS(it.substring(4)).toString()
            it.startsWith("<js>", true) -> evalJS(it.substring(4, it.lastIndexOf("<"))).toString()
            else -> it
        }
        ...
    }
}
// AnalyzeUrl.kt init
(headerMapF ?: runScriptWithContext { source?.getHeaderMap(hasLoginHeader) })?.let {
    headerMap.putAll(it)
    if (it.containsKey("proxy")) { proxy = it["proxy"]; headerMap.remove("proxy") }
}
```

要点：
- **`<js>` 头无论 `hasLoginHeader` 真假都会被 eval**（RSS 的 `getArticles` / `getContentAwait` 都传
  `hasLoginHeader=false`，但 `source.getHeaderMap(false)` 内部照样执行 JS）。
- `proxy` 键被 `AnalyzeUrl` 提取并从 headerMap 移除 → `getProxyClient()` 生效；**不是**发成 HTTP 头。
- **反向验证实锤**：`java.connect('https://www.baidu.com/','{"proxy":"http://127.0.0.1:7890"}',3000)`
  → `ConnectException: Failed to connect to /127.0.0.1:7890`；
  不带 proxy → 正常 724KB。**证明 proxy 键确实被识别并改走了网络栈**。
- `proxy` 与 `dnsIp` **互斥**（`validateDnsIpProxyCompatibility`），代理开启时所有 dnsIp 选项必须返回空串。
- 里站 Cookie 同理塞进 `h.Cookie`；`enabledCookieJar=true` 时 `AnalyzeUrl.setCookie()` 会 merge 库内 Cookie，
  手动头里没写的键会被补进来 ⇒ **手动鉴权要全量发送**，别只写一个键。

**通用配方**（登录面板存变量 → header 动态读）：
```javascript
<js>
(function () {
  function g(k){var v='';try{v=String(source.get(k))}catch(e){v=''}
    if(v==='null'||v==='undefined'||v==='NaN'||v==='')v='';return v}
  var h={'User-Agent':UA,'Referer':'https://exhentai.org/'};
  var px=g('ehProxy'); if(px) h.proxy=px;                    // 原生提取
  var ck=g('ehCookie');
  if(ck.indexOf('inline_set=')<0) ck=ck?ck+'; inline_set=dm_l':'inline_set=dm_l';
  h.Cookie=ck;
  return JSON.stringify(h);
})()
</js>
```
> ★ `inline_set` 权威值是 **`dm_l`（Compact）** / `dm_m` / `dm_p` / `dm_e` / `dm_t`（EHWiki），
> 不是 `ts_l`。写错值站点忽略请求、布局漂移会让 5 套选择器失效。

---

## 3. ★★★ 订阅源「真机规则链离线验证」四步法（本次最大方法论收益）

当**目标站点连不上**时，不要只交「结构看着对」的源。用 App 自身 LAN web 服务当本地页面源，
把规则链在真机 Rhino 里完整跑一遍：

### Step 1：确认 App 能访问自己的 web 服务
```
java.connect('http://127.0.0.1:1122/','',5000) → code=200 len=2158   // 与沙盒 curl 同机但不同命名空间
```
注意：沙盒里 `python3 -m http.server 8899` 起的服务，**手机连不上**（`ConnectException`）——
两个网络命名空间独立，别拿沙盒起的临时服务当通道。

### Step 2：临时书源 + `<js>` 覆盖 `result` 喂样本 HTML
`MCP save_source` / LAN `/saveBookSource` 存一个探针书源：
```javascript
"<js>\nresult = " + JSON.stringify(sampleHtml) + ";\nresult;\n</js>\n@css:table.itg > tbody > tr:not(:has(th)), div.gl1t"
```
`<js>` 块把 AnalyzeRule 的 content 换成内嵌样本，后面接**目标列表规则**；搜索页 URL 指
`http://127.0.0.1:1122/`（必然 200，只是占位），`debug_source` 就能跑完整 `getElements` 链路。

★ **`eval_js` 空白环境没有 `getString/getElements/setContent`**（只有 `evalJS`），
必须在**规则环境**（debug_source 或已落库源）里验证，别在 eval_js 里白费时间。

### Step 3：字段规则逐个挂到 `ruleSearch` 上

| 挂点 | 对应订阅源字段 |
|---|---|
| `ruleSearch.name` | `ruleTitle` |
| `ruleSearch.author` | `rulePubDate` |
| `ruleSearch.coverUrl` | `ruleImage` |
| `ruleSearch.bookUrl` | `ruleLink` |

本次真机输出（全绿）：
```
└列表大小:2
└（5t5汉化）闲云与申鹤
└2026-11-07 06:19
└https://ehgt.org/t/78/01/4310947_0.jpg     ← s.exhentai.org 归一化成功
└http://127.0.0.1:1122/g/4310947/7471ea7a9d/ ← 相对链接自动绝对化
```

### Step 4：正文规则也挂到 `ruleContent.content` 上跑
`ruleToc` 给一个 1 章的假目录 → `debug_source` 会走到「开始解析正文页」→
`┌获取正文内容` 里直接看到 `@js:` 拼出的完整 HTML。
本次实锤输出：标题/日文标题/封面/分类/上传者/发布时间/页数/大小/评分/收藏 +
3 组标签 + 3 张缩略图（链接与背景图按索引对齐）+ 分页提示，全部正确。

> 书源侧会把 `<div>` 拍平（净化链路），这是**预期**；订阅源 `ruleContent` 没有净化，
> 直接进 WebView 渲染完整 HTML（源码 `Rss.getContentAwait` → `analyzeRule.setContent(res.body)`
> → `getString(ruleContent)`，`result` 就是 App 已抓好的内容页 HTML 字符串）。

### 配套：Python 正则等价验证
`content.js` 全用纯字符串正则（无 jsoup 依赖，跨 LT/E 两版 Rhino 最稳），
可以用 Python `re` 逐条对照跑样本 HTML。本次靠它**一次性抓出 5 个真 bug**：
1. `#taglist` 用 `([\s\S]*?)</div>` 遇内部第一个 `</div>` 截断 → 标签全空
   ⇒ 改「`id="taglist"` 起点 → `id="gdt"` 之前」区间截取。
2. 缩略图只扫 `<a>` 内部，但真实结构是
   `<div class="gdtm"><div style="...url(THUMB)..."><a href="/s/..."><img></a></div></div>`
   （imgbrd-grabber / Venera 实锤）⇒ 改「背景图池 + img 池 + /s/ 链接池按索引对齐」。
3. `#gd1` 封面正则要求 600 字符内匹配 `url(`，被 `background:transparent url(...)` 绕过
   ⇒ 改「先截 `#gd1` 区块再在其内部找 `url(...)`」。
4. `maxP` 只扫全页 `?p=` 会漏 ⇒ 改「`table.ptb` 内最大 `?p=N` 为权威，
   `filecount/本页缩略图数` 只作 ptb 缺失时的兜底」。
5. **`bodies` 只在 `if(more.length)` 内赋值，单页画廊(maxP=0)末尾 `bodies.length` 抛 TypeError**
   ⇒ 必须在 if 外初始化 `var bodies=[]`。

★ 通用铁律：**凡是 `if` 内赋值的变量，末尾判据又读它，一律在 if 外初始化**。

---

## 4. ★ LAN WebSocket 订阅源调试通道（可复用配方）

- 端口 = **HTTP 端口 + 1**（本次 1122 → **1123**），路径 `/rssSourceDebug`。
- 握手：`Sec-WebSocket-Protocol: legado, legado.token.<base64url(token) 去 padding>`，
  加头 `x-legado-token`。纯 Python socket 手写 RFC6455 客户端见
  `/workspace/exhentai/ws_debug.py`（改自 jybl91 版）。
- 发 `{"tag":"<sourceUrl>"}` 收逐步日志；`RssSourceDebugWebSocket` 用
  `appDb.rssSourceDao.getByKey(tag)` 找源 ⇒ **tag 必须精确等于 sourceUrl**。
- 源码 `notPrintState = [10,20,30,40]`：列表页 HTML(state=10) 与内容页 HTML(state=20) **不推送**，
  只推「列表大小/标题/时间/描述/图片url/文章链接」等摘要 ⇒ 看规则对不对靠这些摘要足够。
- 本次日志价值：**把「网络不通」从「规则写错」里干净分离出来**——
  `[00:15.324] java.net.SocketTimeoutException: failed to connect to exhentai.org/2a03:2880:...`，
  与 eval_js 的 `2a03:2880:f12a` 结论一致，稳定复现。

---

## 5. E-Hentai / ExHentai 站点档案（交叉实锤，非猜测）

结构由 4 个独立权威源交叉验证：Venera `ehentai.js` 解析器、Keenable 实时页面文本、
H-Viewer/TachiyomiSY/RSSHub/EhWiki 源码与文档。

| 项 | 值 |
|---|---|
| 列表 5 布局 | `table.itg.gltc`(Compact) / `.gltm`(Minimal) / `.glte`(Extended) / `div.gl1t`(Thumbnail) / `div.gt100\|gt200` |
| 统一列表规则 | `@css:table.itg > tbody > tr:not(:has(th)), div.gl1t`（跳过表头，不用 `:first-child`） |
| 标题 | `.glink`（`td.gl3c.glname > a > div.glink` / `td.gl3m > a > div.glink` / `td.gl2e ... div.glink`） |
| 链接 | `a[href*=/g/]` → `/g/{gid}/{token}/` |
| 封面 | `.glthumb img` 的 `data-src` 优先（懒加载时 `src` 是 `data:image/gif` 占位）；`s.exhentai.org` → `ehgt.org` |
| 时间 | `div[id^=posted_]`（title 或 text） |
| 分类/评分/上传者/页数 | `div.cs` / `div.ir[style]` / `td.gl4c a` / 含 `pages` 的 div |
| 下一页 | `a#dnext@href`（列表 `.ptt`），缩略图分页 `table.ptb a[href*=?p=]` |
| 搜索 | `/?f_search=<kw>&page=N`（`page` 从 0 起，但 `page=1` 也有效） |
| 分类掩码 | EhWiki：`f_cats` 是**隐藏位**，1/2/4/8/16/32/64/128/256/512 = Misc/Doujinshi/Manga/ArtistCG/GameCG/ImageSet/Cosplay/AsianPorn/Non-H/Western；**只显示某类 = 1023 - 该类 flag** |
| 布局 Cookie | `inline_set=dm_l`(Compact,默认) / `dm_m` / `dm_p` / `dm_e` / `dm_t` |
| 详情 | `h1#gn`(英) / `h1#gj`(日) / `#gdc .cs` / `#gdn` / `#gdd` 表(Posted/File Size/Length/Favorited) / `#rating_label` / `#favcount` / `#taglist tr`(namespace + a) / `#gd1`(封面 style) / `#gdt` |
| 缩略图 | `div.gdtm > div[style*=url(thumb)]` + `div#gdt a[href*=/s/]`；大图布局 `div.gdtl > a > img` |
| 里站鉴权 | `ipb_member_id` + `ipb_pass_hash` + `igneous`（+可选 `sk`/`star`/`ipb_session_id`）；无 Cookie 或 `igneous=mystery` → **空白 Sad Panda**（不是 403！） |
| 首次访问 | `exhentai.org/` 302 → `forums.e-hentai.org/remoteapi.php?ex=...` → `?poni=no` → 回来并 `Set-Cookie: yay=louder`；**循环 302**，curl `-L` 会无限跳 |

★ 「空白页」判据：`body.length < 1000` 且非异常堆栈串 ⇒ 多半是 Sad Panda，不是网络问题。
★ 站方限频文案 `This IP address has been temporarily banned ... expires in 22 hours`，
换路径/带 cookie 都不解，只有换出口 IP 或等冷却。

---

## 6. 交付纪律（本次复用的既有铁律）

- 订阅源 `ruleDescription` **必须留空**：`ReadRssViewModel` 判 description 非空 → 走 CachedContent
  **完全跳过 ruleContent**（既有结论，本次再次确认 `RssParserByRule.getItem` 里
  `if (ruleDescription.isEmpty()) rssArticle.description = null`）。
- `ruleContent` **首行必须 `@js:`**（`//` 注释无前缀会被当 XPath → `XpathSyntaxErrorException`）。
- `ruleNextPage = PAGE` + `sortUrl` 带 `{{page}}`：loadMore 用 page+1 重发；
  **不写死页码上限**，终止交给站点自身 next 链接 / 空列表。
- 列表 `@js:` 字段规则 + `result.select()` 双版本通吃（避开 E 版 `getString` 对 NativeObject 键值直取坑）。
- `source.get` 返回值必须 `String()` 后做 `null/undefined/NaN/''` **三态归一**（JsNull 是 truthy）。
- LAN `/saveRssSources` body = **数组**（单对象会被 GSON `Expected BEGIN_ARRAY` 拒绝）；
  `/saveBookSource` 吃单对象。回读差异必须 0 才算落库完成。
- 临时探针书源用完 `delete_sources` 清理，别污染用户书架。

---

## 7. 本次未完成 / 需用户操作（如实标注）

1. **手机侧网络**：需用户在登录面板填可访问里站的代理（`http://IP:端口` 或 `socks5://`）。
   本机探测 10 个常见本地代理端口（7890/1080/8080/10809/7891/33210/2080/8888/7897/9090）
   全部 `ConnectException` ⇒ 手机上没有现成代理。
2. **里站 Cookie**：需用户从已登录的浏览器复制完整 Cookie（至少 `ipb_member_id`/`ipb_pass_hash`/`igneous`）。
3. 配好后点面板「🔍 检测连通 / 登录态」，会打印 HTTP code / 字节数 / 画廊链接数 / 列表布局 / 登录态；
   再用 WS 调试看「列表大小」是否 >0。
4. 本源未在**真实站点响应**上跑过（沙盒出口被限频 22h、手机侧 SNI 封锁），
   规则链已在真机 Rhino 环境用真实结构样本全量验证，但**站点改版风险仍需真机实测**。

---

## 8. ★★★ 261107 续：用户「填了 Cookie + 开 VPN 还是不行」的完整排障闭环

> 这一节是本次真正打通的定案，优先级高于前面所有网络结论（前面是「无凭据/无 VPN」时的状态）。

### 8.1 三层独立根因（逐层对照实验，缺一不可）

| # | 根因 | 实锤证据 | 修法 |
|---|---|---|---|
| ① | **V1 loginUi 输入框值不写 `source.put`** | 源码 `SourceLoginDialog.handleButtonClick` 把 `getLoginData(rowUis)` 绑成 **`result`**（Map）；`login()` 走 `putLoginInfo(GSON.toJson(loginData))` 后也把 `result=loginData` 传入。旧 action 读 `source.get('ehCookieInput')` 恒空 ⇒ `eval_js` 回读 `ehCookie/ehCookieInput/ehProxy` 全空、`variable='小说'` | 统一 `EH_input(k)` 从 `result.get(k)` / `result[k]` 读，再 `source.put` 落库；`login()` 一次性保存全部输入框 |
| ② | **旧 `igneous` / CookieJar 里的 `igneous=mystery` 触发 0B 白屏** | 沙盒 5 组对照（换顺序/补全套/补浏览器头/换深链/换 UA）全部 `Set-Cookie: igneous=mystery; Max-Age=300` + 0 字节。**只发 `ipb_member_id`+`ipb_pass_hash` 两项**时返回 66574B HTML 并主动下发 `igneous=sied461b08q3f61wt`（30天） | header 白名单过滤只留两项 + `inline_set=dm_l`；`enabledCookieJar=false` 阻止 `AnalyzeUrl.setCookie()` 无条件 merge 库内键；面板加「🩺 一键自愈」清域重签 |
| ③ | **OkHttp 栈 vs jsoup 栈结果天差地别** | 同一 URL/同一 Cookie/同一时刻：`java.connect` 0B、`java.ajax` 67091B；HTTP 日志显示 connect 请求被自动补了第二条 UA(`Chrome/152`)+`Cache-Control:no-cache`。订阅源 `Rss.getArticles/getContentAwait` 走 `AnalyzeUrl.getStrResponseAwait()` = OkHttp 栈 | **`loginCheckJs` 用 `java.ajax` 重取 HTML + `new Packages.io.legado.app.help.http.StrResponse(url, fresh)` 替换响应** |

### 8.2 ★ loginCheckJs 替换响应体（可复用定式）

源码（`Rss.kt:53-61 / 108-116`）：
```kotlin
val checkJs = rssSource.loginCheckJs
analyzeUrl.getStrResponseAwait().let {
    if (!checkJs.isNullOrBlank()) analyzeUrl.evalJS(checkJs, it) as StrResponse else it
}
```
`AnalyzeUrl.evalJS` 绑定 `result` = 原始 `StrResponse`（`AnalyzeUrl.kt:364-388` 全表）。
`StrResponse(url, body)` 构造 `this.body = body`、`code=200`、`raw.priorResponse=null`
（⇒ `Rss.checkRedirect` 不会崩）。**必须返回 `StrResponse`**，不能返回字符串。

```javascript
(function (r) {
  var url = String(r.url()), body = String(r.body());
  if (body === 'null' || body === 'undefined') body = '';
  if (body.length > 5000 && body.indexOf('<') === 0) return r;   // 已正常就别二次请求
  var H = JSON.stringify({'User-Agent': UA, 'Cookie': cookie2(), 'Referer': 'https://exhentai.org/'});
  var fresh = String(java.ajax(url + ',{"headers":' + H + '}'));
  if (fresh.length > 1000 && fresh.indexOf('<') === 0)
    return new Packages.io.legado.app.help.http.StrResponse(url, fresh);
  return r;
})(result)
```
★ `java.ajax` 在 loginCheckJs 环境里**可用**（`AnalyzeUrl : JsExtensions`），
但 `java.connect` 重取仍是同一 OkHttp 栈恒 0B —— 官方 CF 示例用 connect 是因为它要解决的是验证码页不是栈差异。

### 8.3 ★ 后续页请求必须自带纯净 Cookie 选项

`java.ajaxAll(more, true)` 传**裸 URL** ⇒ 走默认 OkHttp+CookieJar 栈全 0B，
且并发 4~7 页会把主请求一起连累进短时限频。两点修正：
1. 每个 URL 附加 `,{"headers":{"User-Agent":UA,"Cookie":两项,"Referer":...}}`
2. **`ajaxAll` 返回 Java 数组 `[L...StrResponse;`**（只有 `.length`，**没有 `.size()`**），
   部分版本才返回 List ⇒ 双形态兼容 `rs.length || rs.size()`、`rs[i] || rs.get(i)`；
   否则整段被 `catch` 吞掉 → 正文静默变空。

### 8.4 ★ E-Hentai `gt200` CSS sprite 缩略图（真实结构）

真实详情页不是「每页一张图」，而是**多页共用一张大 sprite**：
```html
<div id="gdt" class="gt200">
 <a href="/s/HASH/GID-1"><div style="width:200px;height:283px;
   background:transparent url(SPRITE.webp) -0px 0 no-repeat"></div></a>
 <a href="/s/HASH/GID-2"><div style="... url(SPRITE.webp) -200px 0 no-repeat"></div></a>
 ... -400px / -600px / -800px ...
</div>
```
★ 正则坑：**第二个数字常不带 `px`**（`-0px 0 no-repeat`），写 `\s*(-?\d+)px\s+(-?\d+)px` 恒 0 匹配。
正确 `url\(([^)"']+\.(jpg|webp...))\)\s*(-?\d+)px\s+(-?\d+)(?:px)?`，
尺寸另用 `width:(\d+)px;height:(\d+)px[^"']*url\(` 扫，按索引对齐后渲染成
`background-image + background-position:Xpx Ypx + background-size:auto 100%` 的 div。
本次实测 133 页画廊：133 个 sprite div、7 个分页合并、零占位图。

### 8.5 ★ WS 日志会「假报正文为空」

`RssSourceDebugWebSocket.notPrintState = [10,20,30,40]`，正文 HTML 走 `Debug.log(..., state=20)`，
**有时推送有时被过滤** ⇒ 「内容页解析完成」后面空行 ≠ 正文空。
判据必须插 `java.log('outLen=' + h.length)`：本次实测 `outLen=46711` 而 WS 显示空行，
据此避免把「调试器过滤」误判成「源坏了」白改一轮。

### 8.6 最终实测（LAN WS，干净版）

```
列表大小:25 | 标题/时间/链接正常 | 内容页 origLen=0 → ajax freshLen=55~66KB → newStr 替换
正文: 133 张缩略图(133 个 background-position sprite div) + 合并 7 分页 + 元数据/标签全出 | 零异常
```
★ 落库 `/saveRssSources` isSuccess:true + 回读 **差异 0**；成品 41KB / 41 字段。
★ `RssSource` **没有 `variable` 字段**（LAN 落库实测被 GSON 丢弃、回读 None）⇒
凭据用 ① `check.js` 的 `FALLBACK` 内置兜底（首次导入即可用）② 面板 `source.put` 两处承载。

---

## 9. ★ 261107 续 2：正文列数切换按钮 + CSS sprite 自适应裁切

用户反馈「正文图现在一行两个有点小，登录界面加按钮可以设置一行2图或一图」。

### 9.1 定式（复用 MissKon v4，已验证）

| 位置 | 写法 |
|---|---|
| 登录面板 | `{"name":"🖼 正文图片布局","type":"button","action":"EH_toggleCols()","viewName":"EH_colsBtn()"}` |
| action | `EH_toggleCols()` 读 `EH_gv('ehCols','1')` → 写 `source.put('ehCols', '1'/'2')` → `EH_refresh()`；**Toast 必须提示「已打开文章有正文缓存，退出重进/清存档才生效」** |
| viewName | `EH_colsBtn()` 返回 `"'🖼 正文每行 N 图（点击切为 M 图）'"`（单引号包裹的动态文本，V1 三分支） |
| 正文规则 | `var cols=gv('ehCols','1'); if(cols!=='2')cols='1'; var gridCols=(cols==='1')?'1fr':'repeat(2,1fr)'` 拼进 CSS；`min-height` 也分档（1 图 180px / 2 图 120px） |

★ 订阅源正文环境 `source` = **RssSource 本体**，`source.get/put` 直接可用
（261030 源码级实锤，`getVariable` 带参会重载错位到 `JsExtensions.get` 发 HTTP 请求，禁用）。
★ 默认档位按**用户直觉**命名：1 图 = 大图（默认），2 图 = 紧凑；别按实现视角写成「高清=双列」。

### 9.2 ★★ CSS sprite 缩略图必须「百分比自适应」，否则放大后裁错页

E-Hentai `gt200` 布局：每个 `?p=` 缩略图分页有**自己独立的一张 sprite 图**，
N 个切片横向拼接，靠 `background:transparent url(SPRITE) -0px/-200px/-400px... 0 no-repeat` 裁切。
正文会合并多个分页（如 133 页 = 7 个分页），所以：

1. **不能用固定 px 位移**：一行 1 图放大后 `-200px` 不再是「第 2 张」的位置 ⇒ 全部显示同一区域。
2. **不能用全局 `thumbs.length` 算 N**：跨分页会算错（7 张不同 sprite 混在一起）。
3. 正解：**按 `thumb` URL 分组**，解析时给每个条目存 `sp.k`（组内序号）与 `sp.n`（该组切片数）：
   ```javascript
   var grpCount={}, grpSeen={};
   for (i=0;i<bgPool.length;i++) grpCount[bgPool[i]]=(grpCount[bgPool[i]]||0)+1;
   // 每条：sp={k:grpSeen[u]++, n:grpCount[u], w,h,y}
   ```
   渲染（CSS 百分比语义：0%=左对齐、100%=右对齐，正好对应 N 个切片）：
   ```javascript
   var posPct=(gN>1)?(gK*100/(gN-1)):0;
   'background-size:'+(gN*100)+'% 100%;background-position:'+posPct.toFixed(4)+'% '+s.y+'px;'
   ```
   3 切片 → `0% / 50% / 100%` + `300% 100%`，**与列宽无关，两档都精确**。

### 9.3 验证闸门

- QuickJS 双档位语义仿真：`1`→`1fr`/180px、`2`→`repeat(2,1fr)`/120px，sprite 输出一致。
- App 真机：默认档用 LAN WS 看 `grid-template-columns:1fr` + `min-height:180px` + N 个 `background-size:\d+% 100%`；
  切换档用**临时书源探针**在 `<js>` 前缀里覆盖 `source.get('ehCols')='2'`，`debug_source` 看输出 `repeat(2,1fr)`。
  （`eval_js` 的 `source` 是空白书源，写不进订阅源变量 ⇒ 别用它验证切换。）
- LAN `/saveRssSources` 回读差异 0、loginUi 行数 +1。
- ★ WS `notPrintState=[10,20,30,40]` 会随机过滤正文 HTML ⇒「内容页解析完成」后空行 ≠ 功能失效，
  判据用「列表大小 + 零异常 + 回读字段」三角验证，别只盯 WS 正文输出。

---

## 10. ★ 261107 续 3：「每个分类第一个封面不显示，第二个往后才显示」

### 10.1 站点侧真因（不是规则写错，是首条 HTML 结构不同）

E-Hentai 首页 `table.itg.gltc` 的 `.glthumb img` 有**两种形态**，且**第一条与其余条不同**：

| 条目 | img 结构 |
|---|---|
| **第 1 条** | `<img src="https://s.exhentai.org/w/...webp">` —— **真图直接在 src，没有 `data-src`** |
| 第 2 条起 | `<img src="data:image/gif;base64,R0lGODlhAQAB..." data-src="https://s.exhentai.org/w/...webp">` —— src 是 1×1 占位，真图在 data-src |

判据：抓真实首页后 `re.findall(r'<div class="glthumb"[^>]*>([\s\S]*?)</div></div>')` 逐条打印 `<img>`，
25 条里第 1 条无 `data-src`、后 24 条有 —— 与用户报障「每个分类第一个不显示」完全吻合
（所有分类共用同一套列表模板，首条永远不是懒加载）。

### 10.2 ★★ 规则侧放大器：Java String 空对象在 Rhino 里是 truthy

旧规则：
```javascript
var u = i.get(0).attr('data-src');
if (!u || u.indexOf('data:')===0) u = i.get(0).attr('src');
```
`jsoup attr()` **缺属性返回 Java String 空对象**，App 真机探针实锤：
```
u = new Packages.java.lang.String('')
!u === false
u === '' === false
String(u||'').length === 0
```
⇒ 第 1 条 `attr('data-src')` 拿到 Java 空串，`!u` 判 false **兜底分支根本没进** →
`u` 保持空 → 封面空。第 2 条起有真 `data-src` 所以正常 ⇒ 精确的「只有第一条挂」。

这是既有「Java String 重载歧义 / JsNull truthy」坑的**新变体**：
不是 `.replace(RegExp)` 抛异常，而是**空值判定失效**，且只在「首条缺属性」时暴露。

### 10.3 修法定式

```javascript
@js:(function(){try{
  var i=result.select('.glthumb img, img'); if(i.size()<1)return '';
  var ok=function(x){return x!==''&&x!=='null'&&x!=='undefined'&&x.indexOf('data:')!==0&&x.indexOf('http')===0};
  var u='';
  for(var j=0;j<i.size()&&!ok(u);j++){
    var e=i.get(j);
    var a=String(e.attr('data-src')||'');   // ★ 一律先 String() 包成 JS 原生串
    var b=String(e.attr('src')||'');
    u=ok(a)?a:(ok(b)?b:'');
  }
  if(!ok(u))return '';
  u=u.replace(/https?:\/\/s\.exhentai\.org/gi,'https://ehgt.org');
  ...  // 双斜杠规范化
}catch(e){return ''}})()
```
三条要点：
1. **`String(...)` 包装**后再做 `''/'null'/'undefined'` 三态归一，绝不直接对 `attr()` 结果用 `!x` 或 `x===''`。
2. **两个属性都取**，用 `ok()` 挑第一个真正的 http 图片 URL（同时排除 `data:` 占位）。
3. **遍历所有 img** 而非只取 `get(0)`，防某些布局第一个 img 是图标/种子图。

### 10.4 验证闸门（别只看第一条）

`debug_source` 默认**只打印第一条**的字段日志，光看它无法确认「后续没被改坏」。
本次做法：临时把 `java.log('EXH_IMG['+j+']='+url)` 插进 `ruleImage` 的 return 前，
一次 `debug_source` 打出**全部 25 条**封面 URL（含第 1 条 `39823-...webp` 与第 2 条起的
`34450-/39718-/76398-...`），确认 25/25 全出图、零空值后再删诊断、落库、回读差异 0。

★ 通用方法论：**「只有第 1 条异常」先去对比首条与后续条的原始 HTML 结构差异**，
再查规则里的空值判定；不要先怀疑缓存/网络/图片域。

---

## 11. ★ 261107 续 4：账号密码登录 + 账号注册（论坛 CF 盾下的正确落地）

用户连续要求「增加账号密码登录」「把注册的功能加进去」。

### 11.1 官方协议（三方交叉实锤，不是猜测）

| 动作 | 入口 / 参数 |
|---|---|
| 登录 | `POST https://forums.e-hentai.org/index.php?act=Login&CODE=01`，`Content-Type: application/x-www-form-urlencoded`，body `referer=...&b=&bt=&UserName=<u>&PassWord=<p>&CookieDate=1`；成功判据响应含 `You are now logged in as`；`Set-Cookie` 给 `ipb_member_id`/`ipb_pass_hash`/`ipb_session_id`（ExH login 用户脚本 / Let's panda / xeHentai core.py 一致） |
| 注册 | `https://forums.e-hentai.org/index.php?act=Reg&CODE=00` → 勾选同意条款 → 填 **Login Username**(登录用唯一) / **Display Name** / **Password** / **Email** / **Security Code(CAPTCHA)**；EHWiki：免费、不发验证邮件、立即可用、**每人只允许 1 个活跃账号**（多开会 total ban） |
| 找回 | `https://forums.e-hentai.org/index.php?act=Reg&CODE=10`（Lost Password Form，需用户名或注册邮箱） |

### 11.2 ★★ 本环境决定性约束：论坛域被 Cloudflare Turnstile 挡死

实测（沙盒 curl + 手机 `java.connect` + `java.ajax` + POST + 换 3 种 UA）：
```
GET  forums...?act=Login&CODE=00  → 403 cf-mitigated: challenge, "Just a moment..."
POST forums...?act=Login&CODE=01  → 403 challenge
GET  forums...?act=Reg&CODE=00    → 403 challenge
e-hentai.org/register.php         → 404（不存在这个入口）
```
⇒ **纯 HTTP 自动登录/注册不可行**；注册还有人工 CAPTCHA。
正解 = **内置浏览器人工完成**（`java.startBrowserAwait`），不是伪造表单 POST。

### 11.3 ★ 登录面板 action 的 `java` 绑定（源码级）

`SourceLoginDialog.handleButtonClick`：
```kotlin
source.evalJS("$loginJS\n$buttonFunctionJS") {
    put("java", sourceLoginJsExtensions)   // ← 不是通用 JsExtensions
    put("result", getLoginData(rowUis))     // 输入框值 Map
}
```
`SourceLoginJsExtensions : RssJsExtensions : JsExtensions` ⇒
**`startBrowserAwait` / `startBrowser` / `ajax` / `connect` / `getCookie` 都可用**；
另有 `showBrowser(url,...)`（BottomWebViewDialog）。

★ **必须选 `startBrowserAwait` 而不是 `showBrowser`**：
`WebViewActivity.onPageFinished` 有
```kotlin
CookieStore.setCookie(it, CookieManager.getInstance().getCookie(it))
```
⇒ 内置浏览器每页加载完把 **android.webkit WebView Cookie 回写 Legado CookieStore**；
而 `BottomWebViewDialog` 只操作 `webCookieManager`（独立栈），**不回写 CookieStore** ⇒
用 showBrowser 登录后 `cookie.getCookie()` 读不到 `ipb_*`。

`startBrowserAwait(url, title, refetchAfterSuccess)` 会阻塞到用户点右上角 ✓(menu_ok) / 返回键
（`SourceVerificationHelp.getVerificationResult` 的 `LockSupport.park` 循环 +
`WebViewActivity.saveVerificationResult`）⇒ UI 提示必须写清「完成登录/注册后点 ✓ 返回」。

### 11.4 ★★ Cookie 按二级域归并，里站必须显式复制

MCP `set_cookie` 反向验证实锤：
```
写 forums.e-hentai.org: eh_probe=FROM_FORUMS
读 forums.e-hentai.org → 有
读 e-hentai.org        → 有
读 exhentai.org        → 空   ← 不同二级域，不共享
```
论坛登录拿到的 `ipb_member_id`/`ipb_pass_hash` 在 `.e-hentai.org` 域，
**必须 `cookie.setCookie('https://exhentai.org/', two)` 显式复制**到里站域
（这正是官方「浏览器登录后 Cookie 克隆」的原理）。
同时只写**两项**，`igneous` 让站方重签、`enabledCookieJar=false` 防库内 mystery 污染。

### 11.5 落地形态（双通道，不破坏已可用配置）

| 面板行 | type | action |
|---|---|---|
| `ehUser` | text | — |
| `ehPass` | **password**（`RowUi.Type.password` 存在，V1 `getLoginData` 对 `Type.text, Type.password` 都收集） | — |
| 🔐 用账号密码登录 | button | `EH_pwdLogin()`：先 `EH_tryPost` 直发；遇 `Just a moment/cf-mitigated` 自动转 `EH_browserLogin()` |
| 📝 注册新账号（浏览器） | button | `EH_register()` → `startBrowserAwait(REG_URL, ..., false)` |
| 🔑 忘记密码 / 找回用户名 | button | `EH_forgot()` → `startBrowserAwait(CODE=10, ..., false)` |
| 🌐 打开论坛登录（过CF） | button | `EH_browserLogin()` |
| 🔄 读取登录 Cookie | button | `EH_readBrowserCookie()`：三个域 `cookie.getCookie` → `EH_extract2` 抽两项 → `EH_commitCreds` 写源变量 + 显式复制到 exhentai.org |
| ✅ 读取Cookie并验证 | button | `EH_afterBrowser()`：读 Cookie + 立刻 ajax 首页判活 |
| （原 Cookie 粘贴通道全部保留） | | |

★ 注册完**不会自动登录**（EHWiki 账号立即可用但要自己登录）⇒
`EH_register` 的 Toast 必须提示「在同一浏览器里登录一次，再点 🔄 读取登录 Cookie」。
★ 不自动发起网络登录：点面板顶部「登录」只持久化输入框（`putLoginInfo`），
避免误触触发 CF/验证码；账号密码登录要用户主动点按钮。

### 11.6 验证闸门

1. `RowUi.Type` 枚举确认 `password` 在 V1 支持；`getLoginData` 对 password 收集值。
2. **App 真机 Rhino 编译 loginUrl 全文**：把 `login.js` 经 LAN `/saveBookSource` 存成临时书源的
   `loginUrl`，`eval_js` 绑定该 URL → `java.getLoginJs()` 回读 → `new Function(s)` 编译
   （★ eval_js 顶层禁止 `return`，必须 IIFE 包裹，否则「返回的值无效」）。
   本次 `RHINO_COMPILE_OK chars=15413`，并执行 `EH_extract2`/`EH_cookie` 验证语义。
3. 静态 Python 括号配平会因正则字面量误报（`/https?:\/\//`、`/[;\n]+/` 里的括号）⇒
   **不要拿它当判据**，以 Rhino 编译为准。
4. LAN `/saveRssSources` 回读差异 0 + WS 列表 25 / 内容页解析完成 / 零异常。

---

## 12. 收藏夹功能（261113 v4：gallerypopups.php 协议 + 正文页内收藏 UI）

### 12.1 协议（沙盒 curl 真机闭环 + 三方交叉实锤）

| 操作 | 请求 |
|---|---|
| 加入 | `POST /gallerypopups.php?gid=G&t=T&act=addfav` body `favcat=N&favnote=&apply=Add+to+Favorites&update=1` |
| 移出 | 同 URL，body `favcat=favdel&favnote=&apply=Apply+Changes&update=1` |
| 成功判据 | 响应含 `window.opener.document.getElementById("favoritelink")` |

三方交叉：Venera `ehentai.js`（buildGalleryPopupUrl/buildAddFavoriteForm/buildDeleteFavoriteForm）、
gallery-dl #4409（favcat: slot / "favdel"）、E-Hentai Downloader Auto-Fav Patch。
实测成功响应还会回写 `favoritelink.innerHTML='Favorites N'`、`favcount`（25→24 on favdel）、
`posted_N` 边框色；`favdel` 移出后详情页恢复 "Add to Favorites"。

**夹名单**：`GET /favorites.php` → `<div class="fp" onclick="...favcat=N">` 段内
① `font-weight:bold` 计数 div ② fav.png 图标 div 的 **`title` 属性=夹名** ③ 名字 div。
★ 段必须截到**下一个 fp** 为止——首个 `</div>` 只闭合计数 div（截断会拿不到 title）。

**当前收藏态**：详情页 `<div id="gdf">` 内 `<a id="favoritelink">` 文本
（"Add to Favorites"=未收藏 / 夹名=已收藏）；辅助判据 `id="fav"` 图标 div 的 title。
★ **不要用 fav.png 的 background-position 反解索引**：基数不统一
（popup 页 -1、favorites 页 -2/-21、详情页 -116），且 -116 对夹 6 与公式 -2-19N 不吻合。
正解 = **夹名 name===favCurName 映射索引**。

### 12.2 实现架构（正文 WebView 页内交互，不重载不失效缓存）

- 登录面板第 17 行「📁 正文显示收藏夹」toggle 按钮（`EH_favToggle` 存 `ehFavPanel`，
  `EH_favBtn` viewName 动态文本）；ruleContent 读 `ehFavPanel==='1'` 才工作。
- ruleContent：①URL 正则提 gid/token；②gdf 区块（900 字符窗口）提 favoritelink/图标 title；
  ③开启时 **1 次** `java.ajax(origin+'/favorites.php'+OPT)`；④UI=状态行 `#ehFavStat` +
  10 个 `<button class="ehFavB" data-i=N>` + 「➖ 移出收藏夹」；⑤页内 `<script>` 点击 →
  `java.ajax(url+",{...method:POST,body,headers...}")` → 成功签名 → 即时改 DOM。
- WebView 里 `java.ajax` 已被 v3.1 懒加载真机验证可用；失败返回异常堆栈串（code 200），
  **判活必须查响应体签名**（window.opener），不能看无异常。
- 失败静默降级：夹名单获取失败 → `ehFavErr` 提示行（限频/未登录/无列表三分类），不渲染按钮。

### 12.3 页内 JS 两条铁律（本次新增一条）

1. **零反斜杠**（261109 铁律）：拼接进 `<script>` 的 JS 不用正则字面量、不用 `\n`。
2. ★**需要动态 JSON 一律对象 + JSON.stringify，绝不手拼引号**（261113 新实锤）：
   首版手拼 `,"{...,"headers":'+hdr()+'}"` 引号错位产出 `,"{` 非法 JSON；
   正解 `var H=JSON.parse(HDR); H["Content-Type"]="..."; var opt=","+JSON.stringify({method:"POST",body:body,headers:H});`
   ——产出 `,{"method":"POST","body":"...","headers":{...}}` 正是 AnalyzeUrl 标准形态。

### 12.4 验证闸门（本次全绿）

1. 沙盒 curl 真实闭环：加入→成功签名+favcount+1 → favdel 反向→favcount-1 → 详情页复核未收藏态。
2. favorites.php 全页解析复刻（Python）：10/10 夹名+计数正确。
3. QuickJS 语义仿真：真实 gdf 段 + 夹页段 → favGid/favTok/favCur=6/favCurName=AI/9 夹 chip/cur 标记/移出按钮全对。
4. 页内脚本终串：编译 OK + 零反斜杠 + opt 串 JSON.parse 校验合法。
5. LAN `/saveRssSources`@1125(E版) isSuccess:true；回读 diff 仅 `enableReadRecord`（E 版 GSON 已知丢弃），
   ruleContent 41586B / loginUrl 26408B / loginUi 30 行与本地一致。
6. 待用户真机：登录面板开「📁 正文显示收藏夹」→ 重进文章 → 点击夹子 → 站内 favorites.php 复核。

### 12.5 ★用户实测「点收藏夹无反应」→ 占位符裸替换致页内 JS 运行时 ReferenceError（261114 补）

**现象**：v4 落库后用户点收藏夹 chip 完全没反应（无 Toast / 无状态变化 / 无网络请求）。
**根因**：`fcLines` 首行拼装 `var G=__GID__,T=__TOK__,O=__ORIGIN__,HDR=__HDR__;`，
`favTok`（画廊 token，如 `f2c84e1fab`）用 `.replace('__TOK__', favTok)` **裸替换**：
产出 `T=f2c84e1fab` —— Rhino 把它当**未定义变量** → 整个 IIFE 第一行抛
`ReferenceError: 'f2c84e1fab' is not defined` → **`addEventListener` 全没绑上** → 点击静默无反应。
若 token 以数字开头（如 `36522b461c`）更是在 `new Function` 编译期就 `invalid number literal`。

**为什么之前的闸门漏了**：我只用 `new Function(fcLines)` 做**编译**检查，
但 `T=f2c84e1fab` 是合法表达式（变量引用），编译必过；必须**真正执行**才暴露 ReferenceError。
另：先前 QuickJS 仿真里我手工把 G/T 写成带引号的字面量，等于绕过了真实拼装链 —— **仿真必须用成品的替换链原样产串**。

**修复**：四个占位符一律 `JSON.stringify()`（HDR 传 JS 字符串，页内已有 `JSON.parse(HDR)` 兼容）：
```js
.join(String.fromCharCode(10))
  .replace('__GID__', JSON.stringify(favGid))
  .replace('__TOK__', JSON.stringify(favTok))
  .replace('__ORIGIN__', JSON.stringify(origin))
  .replace('__HDR__', JSON.stringify(PAGE_HDR));
```

**★通用铁律（跨源）**：
1. 拼进 `<script>` 的**任何动态字符串**（token/URL/Cookie/标题）必须用 `JSON.stringify()` 包裹，
   绝不裸替换；数值型 ID 也一样（防前导零/十六进制字母）。
2. 页内 JS 闸门必须三连：**① 编译 `new Function` → ② 伪 DOM 环境真实执行 `F(document,java)` →
   ③ 模拟点击检查请求与 DOM 状态**。只做 ① 会漏掉运行时 ReferenceError，
   只做 ③ 的假环境若自己手打了引号会掩盖真实拼装链。
3. 「按钮点了没反应」优先查**绑定是否挂上**（而非协议/网络）：页内首行抛错 =
   listener 全没注册，表现为零请求零提示；用 `java.log` 或临时把 `var` 行写进状态行可秒定位。
4. 对照实验实锤：组A 裸替换 `RUNTIME_ERR`，组B stringify `RUNTIME_OK`；
   `36522b461c` 组A 编译即 `SyntaxError` —— 正反两组都命中预期。

**修复后 Runtime 闸门全绿**：compile OK / exec OK / 4 个按钮全绑上 /
加入→合法 POST 选项→`cur`+✓ / 再点→`favcat=favdel` 移出 / 换夹清旧 / 移出按钮也发 favdel。
双端口 LAN 重投：1122 diff 0、1125 仅 enableReadRecord，ruleContent 41600B / loginUi 30 行。

---

## 13. tag 点击模式：搜索 / 订阅 watched（261114 v5）

### 13.1 协议（沙盒 curl 真机闭环 + EhPeek / e-hentai-infinite-scroll 两方交叉）

| 操作 | 请求 |
|---|---|
| 订阅 | `POST /mytags` body `usertag_action=add&tagname_new=<ns:tag>&tagwatch_new=on&tagcolor_new=&tagweight_new=10&usertag_target=0` |
| 取消 | `POST /mytags` body `usertag_action=mass&usertag_target=0&modify_usertags[]=<usertagId>` |
| 成功判据 | ★**两者都返回 302 空响应**（站方 POST→GET 重定向），不能拿响应体判成功；判据=回读 `/mytags` 确认 tag 出现/消失 |

闭环实测：add `character:ronova` → 回读 mytags 55044B 出现 `id=513301 watched:true`；
mass 删除 → 回读 53241B、ronova 消失（完全恢复原状）。
订阅态 `GET /mytags` → `<div id="usertag_N">` 段内 `tagpreview_N` 的 `title="ns:tag name"`
+ `tagwatch_N checked`（本次 24 个 watched tag 全部解析正确）。
搜索 `/?f_search=<ns:tag>` 与 `/tag/ns:tag+name` 等价（各返回 25 个画廊）。
**tag 全名 = href 里 `/tag/` 后串，`+`→空格**，与详情页
`toggle_tagmenu(TAGID,'ns:tag name',this)` 第二参完全一致（实测
`parody:genshin+impact → 'parody:genshin impact'`）。

### 13.2 两个独立开关（可组合）

登录面板两行 `button + viewName` 动态文本，存 `ehTagSearch` / `ehTagWatch`：
- 搜索开 → tag 名字渲染 `<a href="?f_search=...">`，走现有 `shouldOverrideUrlLoading`
  的 `java.open('sort', u, 'TAG')` 源内列表（补 `f_search=` 判据）；关 → 纯 `<span>`。
- 订阅开 → 额外请求 1 次 `/mytags` 抓 watched 名单，每个 tag 后渲染独立
  `＋/✓` chip（`data-full` 全名 / `data-id` usertagId）；关 → 不请求不渲染。
- 都开 → 名字可点搜索 + 独立 chip 订阅，`stopPropagation` 互不抢点击。

### 13.3 ★顺序铁律：声明在使用之前（本次自己踩的坑）

首版把开关/watched 抓取放在 §3.6（正文后半），而 tag 渲染在 §1 —— JS `var` 提升
只给 `undefined`，开关恒不生效。**修法 = 解析段只收集结构化 `tagRows`，渲染 HTML
挪到 3.6 之后（开关 / watchMap / origin 全部就绪）**。
⇒ 通用：正文规则里「后段才算出的状态（开关、名单、origin、Cookie）」绝不能在前段
拼 HTML 时引用；要么前置声明，要么拆成「收集对象 → 后段渲染」两段。

### 13.4 页内订阅脚本三条要点

1. 302 跟随：`java.ajax` 拿到的其实是 `/mytags` HTML 页，成功判据
   `w.indexOf("usertag_")>=0`；**同时把这页当数据源反查刚加上的 usertagId**
   （`findId` 用 `[0-9]+` 不用 `\d`，守零反斜杠纪律），写回 `data-id`
   ⇒ 加完立刻再点能走 mass 取消，不用退出重进。
2. 动态值全 `JSON.stringify`（261114 ReferenceError 铁律）；options 对象 stringify。
3. Runtime 三连闸门全绿：编译 / 伪 DOM 执行 / 连续两次点击（加入→回写 id→再点 mass）
   + 已订阅直接取消 + 失败降级 + options JSON.parse 合法 + tag 名 urlencoded。

### 13.5 交付

v5 成品 113113B / 36字段 / loginUi 32行；字段级 diff 仅
`ruleContent / loginUrl / loginUi / variableComment / shouldOverrideUrlLoading / lastUpdateTime`。
LAN 双端口：`saveRssSources isSuccess:true`；LT 1122 回读差异 0、E 1125 仅
`enableReadRecord`；两版 ruleContent 47483B / loginUi 32行。
★ E 版 `getRssSources` 14.7MB / 3490 源，与 LT 同时全量读会 OOM 杀进程 ⇒
**双端口必须串行、单进程单端、读完立即 `del` + `gc.collect()`**；E 版可先 save
再单独回读，或只在 LT 做差异 0 校验后信任同包落库。

---

## 14. 「每打开订阅源一次就要清 Cookie 重登」：CookieJar 中毒循环（261114 v5.1）

### 14.1 源码级根因链（LegadoTeam master + legado-E main 双仓库同款）

```kotlin
// AnalyzeUrl.setCookie() —— 无论 enabledCookieJar 真假都会执行
val cookie = CookieStore.getCookie(domain)
if (cookie.isNotEmpty()) {
    mergeCookies(cookie, headerMap["Cookie"])?.let { headerMap.put("Cookie", it) }
}
// AnalyzeUrl.saveCookie() —— 仅 enabledCookieJar=true 时执行
if (enabledCookieJar) {
    CacheManager.getFromMemory("${domain}_cookieJar")?.let {
        CookieStore.replaceCookie(domain, it)   // ★ 把 OkHttp CookieJar 收到的 Set-Cookie 覆盖写库
    }
}
```
`CookieManager.mergeCookiesToMap()` 是 **`reduce { acc.putAll(map) }`（后参优先、缺键补齐）**：
- header 里**没有 `igneous` 键**时，CookieStore 里残留的 `igneous=mystery` 会被 **putAll 补进请求**；
- header 里**显式带合法 `igneous`** 时才能覆盖它（实测语义仿真）。

站方行为（261114 沙盒三组对照 + 连续 3 次复测）：
| Cookie | 结果 |
|---|---|
| 只发 `ipb_member_id`+`ipb_pass_hash` | 200 / 64KB + `Set-Cookie: igneous=<有效值>; Max-Age=2592000`（30天，同账号重签同值） |
| 两项 + 有效 `igneous` | 200 / 64KB，无重签 |
| 两项 + `igneous=mystery` | **200 / 0 字节白屏** |

⇒ 循环：`enabledCookieJar=true` → 某次 Sad Panda 响应下发 `igneous=mystery; Max-Age=300`
被 `saveCookie()` 覆盖写回 CookieStore → 之后每次 `setCookie()` 把 mystery 补进请求
→ 0B 白屏 → 用户清 Cookie 重登 → 只发两项能看 → CookieJar 又把 mystery 写回 → 复发。
★ 本源 v3 基线（用户 261109 演进版）把 261107 定案的 `enabledCookieJar=false` 改回了 `True`，
v4/v5 增量一直继承 ⇒ 回归。**做增量时不能只 diff 规则字段，布尔开关也要核对定案值。**

### 14.2 三层防御（全部实证）

1. **`enabledCookieJar = false`** —— 截断 `saveCookie()` 回写，mystery 不再进库。
2. **四处 Cookie 构造统一「两项 + inline_set + 显式合法 igneous」**：
   `header <js>` / `loginCheckJs.cookie2()` / `ruleContent.cookieHdr()&PAGE_HDR`（正文分页、
   收藏夹、tag 订阅页内 POST 全靠它）/ `loginUrl.EH_cookie()`（面板检测/自愈）。
   ★ 因为 `mergeCookies` 是 putAll，**header 必须显式带 `igneous` 键**，否则库里的历史
   mystery 仍会被补进来（关 CookieJar 只防"新写入"，不防"旧残留"）。
   ★ igneous 值优先源变量 `ehIgneous`，无则用站方稳定签发的 30 天兜底值；
   任何路径（粘贴串带旧值/带 mystery、变量被污染）都**归一化剔除后重加**，绝不发 mystery。
3. **面板「🔄 刷新 igneous」**：`java.connect` 返回 StrResponse（有 `.headers()`），
   抓 `Set-Cookie: igneous=xxx` 存 `ehIgneous`；`java.ajax` 只返回 body 拿不到响应头
   （JsExtensions.ajax 源码实锤）⇒ 刷新必须用 connect。换账号/30 天过期时一键更新，
   无需清 Cookie 重登。
   附：`EH_applyCookie()` 保存粘贴串时直接 `if (k === 'igneous') continue`，脏值不入库。

### 14.3 验证闸门

1. 三组 curl 对照（只两项 / 有效 ig / mystery）+ 连续 3 次首页 + 详情页 + mytags +
   favorites 全 200 且大小稳定（63567 / 15224 / 53241 / 90692B）。
2. 语义仿真 5 组（空 / 有效值 / mystery 污染 / 粘贴串旧值 / 粘贴串 mystery）→
   四处构造产出一致、`hasMystery:false`；`mergeCookies` 仿真确认 header 合法值覆盖库内 mystery。
3. 66 个 JS 块编译 OK；双端口 LAN 落库回读 `enabledCookieJar=false` 两版都保留
   （E 版 GSON 不丢 Boolean）、33 行面板、四处 ehIgneous 全部在位。

---

## 15. 「收藏夹获取失败 / 订阅tag失败 / 关注列表为空」：硬编码账号凭据事故（261114 v5.2）

### 15.1 ★ 我上一轮（v5.1）的错误结论被实证推翻

v5.1 为修「每次重登」把沙盒测试账号的 `igneous=ggpbi9zrxeh9da1wz` 当
「30天稳定兜底」硬编码进 4 个块共 7 处，还把该账号的 `ipb_member_id/pass_hash`
当 FALLBACK 硬编码进 4 处。当时依据「同账号连续重签同值」——**但这只是那个账号的值**。
261114 二次对照：

| Cookie | 结果 |
|---|---|
| 两项 + `ggpbi9zrxeh9da1wz`（今天沙盒重签） | 200 / 61KB |
| 两项 + `sied461b08q3f61wt`（261107 记录，不同值） | 200 / 61KB |
| 两项 + **`igneous=` 空值** 或 `igneous=0` | 200 / 62KB + `Set-Cookie: igneous=<该账号有效值>; Max-Age=2592000` |
| 两项 + `null` / `undefined` / `abcdef123456` / `mystery` | **0B 白屏**（+ 下发 mystery） |

⇒ **igneous 是账号绑定值，绝不能跨账号硬编码**。用户账号收到沙盒的 igneous ⇒
写操作被拒（收藏夹 / POST /mytags 失败）；用户没配 Cookie ⇒ 静默用测试账号 ⇒
收藏夹是别人的、`/watched` 返回 3527B 的
`You do not have any watched tags. You can change your watched tags from My Tags`
+ `No hits found`（这就是用户报「关注列表为空」的真因：订阅根本没订到他账号上）。

★ 方法论：**沙盒里能跑通的硬编码值 ≠ 通用值**。任何凭据/签名/令牌类兜底，
必须先问「它绑不绑账号/会话/IP」，跨账号复用前用「换一个值」做反向验证组。

### 15.2 正确修法：空值占位 + 不内置任何账号

`mergeCookies` 是 `putAll`（缺键补齐、后参优先），所以 header **必须显式带 `igneous` 键**
才能覆盖 CookieStore 里残留的 mystery；但值可以是**空**：

```js
// ehIgneous 只由用户主动点「🔄 刷新 igneous」写入（该账号自己的有效值）
var ig = g('ehIgneous') || '';
if (ig === 'mystery' || ig === 'undefined' || ig === 'null' || ig === '0') ig = '';
cleaned.push('igneous=' + ig);   // 空值：覆盖 mystery + 站方按该账号重签
```

四处构造（header / loginCheckJs.cookie2 / ruleContent.cookieHdr&PAGE_HDR / loginUrl.EH_cookie）
统一改成这个。其余要点：
- **删掉全部硬编码 member/pass FALLBACK**：`ehCookie` 未配置时 header 输出
  `Cookie: 'igneous='`（不是空串！空串会让 mergeCookies 把库里全部旧 Cookie 补回来），
  `loginCheckJs` 直接 `return r` 不重取，正文 `cookieHdr()` 返回空串，
  UI 明确提示「请粘贴你自己账号的 Cookie」。★ 绝不静默用别人的号。
- `enabledCookieJar=false` 保持（防 mystery 回写）。
- 面板加「🩺 登录态一键诊断」：分别打 `/watched` `/favorites.php` `/mytags`，
  回报每页大小与站方提示，区分「没配Cookie」/「igneous 无效(0B)」/
  「该账号确实没有 watched tag」三种情况 —— 用户报障时不用再来回猜。

### 15.3 验证
- 4 组语义仿真（未配/已配+空ig/已配+刷新ig/粘贴串带mystery）→ 全部 `hasMystery:false`。
- 真实网络：`igneous=` 下 home 62652B / favorites 90476B / mytags 56839B /
  详情页 16163B / `POST /mytags` 302 / `POST gallerypopups` 200 含 window.opener，全通。
- 68 个 JS 块编译 OK；双端口落库回读 `enabledCookieJar=false`、34 行面板、
  硬编码凭据残留=0、诊断函数在位。

### 15.4 「关注列表为空」的排障顺序（可复用）
1. 先看 `/watched` 原始 HTML：出现 `You do not have any watched tags` =
   **账号本身没订阅任何 tag**，不是解析规则问题（本例 3527B，ruleArticles 选择器再对也没用）。
2. 若账号在浏览器里明明有 watched tag ⇒ 检查请求是否带了**别人账号/无效**的凭据
   （本例：硬编码 igneous + FALLBACK 测试账号）。
3. 用「登录态一键诊断」三页对照一次定性，不要靠 Toast 文案猜。

---

## 16. 登录面板按钮显示字面 "null"：viewName 的 3..19 静态字面量闸门（261114 v5.3）

### 16.1 源码级根因（LegadoTeam master `SourceLoginDialog.rowUiBuilder` 实锤）

对 `Type.text / password / button / select` 的 `viewName` 三分支：

```kotlin
if (viewName == null) { /* 显示 name */ }
else if (viewName.length in 3..19 && viewName.first()=='\'' && viewName.last()=='\'') {
    /* 静态字面量：显示 viewName.substring(1, len-1) */
} else {
    /* 否则当 JS 表达式：execute { evalUiJs(viewName) }
       .onSuccess { n -> if (n.isNullOrEmpty()) 显示 "null" else 显示 n }
       .onError  { 显示 "err" } */
}
```

`evalUiJsResult` 是 `source.evalJS("$loginJS\n$jsStr")` + `normalizeJsResult(...).orEmpty()`。
★ **`length` 是 Kotlin String 的 UTF-16 单元数**（emoji 占 2），不是 Python `len()` 的码点数。

本源从 v3 起有 **22 行**用了「首尾单引号但长度 > 19」的长中文说明，例如
`'📝 打开论坛注册页：过CF→同意条款→填用户名/显示名/密码/邮箱→输验证码'`（40）。
它们不满足 `3..19` ⇒ 被当 JS 表达式求值 ⇒ 裸中文文本非法 ⇒ 空/异常 ⇒ **按钮文字显示 "null"**。
（历史没暴露是老版本容错差异/用户没注意；报障时一查长度审计 22/22 全中。）

### 16.2 修法（三类行分开处理）

| 行类型 | 处理 |
|---|---|
| 输入框（name 是英文 key 如 `ehUser`，删 viewName 会显示 key） | 改**短静态字面量**，UTF-16 长度 3..19，如 `'🔐 论坛账号'` / `'① 里站 Cookie'` |
| 普通按钮（name 已是中文） | **删掉 viewName 字段**（`null` 分支显示 name），长说明不再挂在 viewName |
| 已合法的短静态行（如 `'💾 应用代理（留空=直连）'`） | 保留 |
| 动态行 `EH_xxxBtn()` 共 11 行 | 合法 JS 表达式保留；**每个函数 return 加 `|| '静态兜底串'`**，防 loginUrl 编译环境异常时返回空 |

★ 动态行的 `name` 必须是中文（万一求值失败也不会退化成英文 key）。
★ 验证闸门：`for each row: if viewName 首尾单引号 → u16len 必须 3..19`，
   否则一律改；再用 `rowUiBuilder` 三分支语义仿真逐行确认最终 display 不等于 "null"。

### 16.3 排障口诀
「按钮显示 null」= **viewName 被当 JS 求值且返回空**，不是登录态/网络问题：
1. 先审计 `loginUi` 里所有首尾单引号的 viewName 的 UTF-16 长度；
2. 再看动态表达式函数是否可能返回空/抛错；
3. `normalizeJsResult(...).orEmpty()` 是空串的直接来源，`rowUiBuilder` 的
   `isNullOrEmpty()` 分支写死显示字符串 `"null"`。

### 16.4 交付
v5.3 成品 120736B / loginUi 34行（22 行修复 + 11 行动态兜底 + 1 行本就合法），
字段级 diff 仅 `loginUi / loginUrl / sourceComment / lastUpdateTime`
（header/loginCheckJs/ruleContent/sortUrl/… 全部字节级不变），
46 个 JS 块编译 OK；双端口落库回读：34 行、超长静态=0、动态 11 行、兜底在位。

---

## 17. 「还是有按钮是 null」真凶：loginUrl 一处语法错 → 全部动态 viewName 挂（261114 v5.3c）

### 17.1 App 真机探针实锤链（MCP eval_js + jsLib 探针书源）

用户报「还是有按钮是 null」且要求保留动态 viewName ⇒ 必须真机定位：
1. **jsLib 探针书源**（`saveBookSource` 落库一个 bookSourceUrl=probe.local 的假书源，
   `jsLib` = 真实 loginUrl 全文）⇒ MCP `eval_js(url=探针)` 绑定后 `eval("EH_xxx()")`
   直接在 App Rhino 里跑 —— **报错直接给出行号与源码上下文**：
   ```
   EvaluatorException: 在语句前面缺少 ";" (<script>#667)
   > 667: (cur ? '，当前值 ...' : '（用空值占位即可，站方按需重签')) + '，无需刷新');
   ```
2. **真凶 = EH_refreshIgneous 里三元表达式一个多余的右括号**（v5.2 我改提示文案时手滑
   `'…重签'))` 多了一个 `)`）⇒ **整个 loginUrl 编译失败** ⇒ `evalUiJs("$loginJS\n$expr")`
   每次都抛语法错 ⇒ 11 个动态 viewName **全部**显示 null/err。
3. **为什么用户看到的是部分 null 而不是全部 err**：`normalizeJsResult(...).orEmpty()`
   吞掉异常细节后走 `isNullOrEmpty()` 分支显示 "null"（App 内不同入口路径对
   onError 的呈现不同）。

### 17.2 三个互相叠加的教训（本轮全部实证）

| 坑 | 事实 | 修法 |
|---|---|---|
| 语法错全局炸 | loginUrl 一处括号错 → 所有动态 viewName 挂 | **探针书源 + App Rhino 当编译器**，报错带行号秒定位；修掉 |
| `\|\|` 兜底只救 falsy | `return (串) \|\| '兜底'` 救不了函数体内抛异常 | 7 个动态函数**整函数 try/catch**，catch 里 return 兜底串（`EH_status`/`EH_resCfg` 在 v5.3b 已包） |
| MCP eval_js 绑定 | `eval_js(url=书源URL)` 才绑 source；订阅源 URL 不行；`source.evalJS(ConsString)` 重载解析失败 | 用 jsLib 共享作用域 + `eval(expr)`；loginUrl 大文件经 `saveBookSource` 落库探针（46KB 也不走 MCP 参数） |

### 17.3 探针书源配方（可复用）
```
{bookSourceUrl: 'https://probe.local/xxx', bookSourceName: '探针(勿用)', enabled:false,
 jsLib: <要验证的 loginUrl 全文>, loginUrl: <同>, loginUi: <同>}
```
→ LAN `/saveBookSource` 落库 → `eval_js(url=probe)` → `eval('函数()')` 逐个跑。
**验证后必须删除**（书源 `/deleteBookSources` POST 数组）。
★ 这是「App Rhino 当编译器」的通用通道：任何 JS 块（header/loginCheckJs/正文脚本）
都可以这样真机编译+执行，报错带行号，比沙盒 QuickJS 强一个量级。

### 17.4 交付
v5.3c：括号修复 + 7 函数整函数 try/catch；**11 个动态 viewName 全部保留**
（用户明确要求动态化）。App 真机探针 11/11 返回非空：
`'🔐 账号 未填…'` / `'🔄 刷新 igneous（当前 空值占位…）'` / `'🖼 正文每行 1 图…'` /
`'📁 正文显示收藏夹：关…'` / `'🏷 点tag搜索：关…'` / `'🏷 订阅tag：关…'` /
`'📊 当前：分辨率【自动·均衡≈780x】…'` / `'exhentai.org | 直连 | member✘ …'` /
`'🩺 登录态一键诊断…'` / `'【当前】里站 exhentai.org · 未测速…'` / `'表站 e-hentai.org · 未测速…'`。
双端口落库回读：loginUrl 31870B、括号修复=True、try包裹=7。

## 18. v6.5 排行榜三层修复 + hostsIP 面板化（261114）

### 18.1 排行榜「不显示/不翻页」三层真因（全部实锤）

| 层 | 现象 | 真因 | 修法 |
|---|---|---|---|
| 规则层 | 排行榜永远第 1 页 | ruleNextPage 只认 #unext 游标；toplist 用 table.ptt 页码体系（p 从 0 起） | ptt 抓取分支 + 相对链接重建 |
| 网络层 | 排行榜 241B banned 页 | 出口 IP 被表站封禁（按 IP 记 ~24h） | ehProxyTop 代理（v6.3） |
| DNS 层 | 表站域名解析到假 IP | GFW DNS 投毒（exhentai.org→Facebook 段 IPv6、e-hentai.org→Twitter 段） | hostsIP 直连（本次面板化） |

- toplist 行结构三方交叉（Venera ehentai.js / TachiyomiSY / RSSHub PR#20306）：
  `table.itg.glte > tbody > tr`、标题 `.glink`、链接 `td.gl3c > a` 或 `td.gl2e > div > a`、
  封面 `.glthumb img`/`.gl1e img`、**日期在 `td.gl3e > div`（扩展布局无 `div[id^=posted_]`）**
  ⇒ rulePubDate 必须补扩展布局兜底（`\d{4}-\d{2}-\d{2}` 前缀判据）。

### 18.2 dnsIp 源码语义（LT master 与 E 版 main 一致）

- `AnalyzeUrl` 的 URL options 顶层键 `dnsIp`（别名 `resolveIp`）→ `String.parseIpsFromString()`
  = **逗号分隔 IP 列表**（无 `域名:IP` 映射语义）→ `dns { hostname -> list }` 应用到
  **该 client 的全部 hostname**。⇒ 必须「一池双域通用」：CF 边缘 IP 对 e-hentai.org /
  exhentai.org 两个 SNI 都服务；源站 IP（178.175.x）对表站 SNI 实测 404/RST，混入会弄坏表站。
- OkHttp RouteSelector 每次请求轮询探活 IP 池，死 IP 自动跳过（多 IP 即自动容灾）。

### 18.3 预填 IP 池来源与遴选纪律

- 来源四交叉：xeHentai `FALLBACK_IP_MAP`、SpaceTimee/Cealing-Host、EHWiki IPs 表、
  当前真实 DNS（dns.google）。
- 遴选铁律：**只收 CF 边缘池**（172.66.x / 172.67.x / 104.20-21.x）；源站池 178.175.x
  与 api 段 5.79.x/37.48.x 一律不进预填（表站 SNI 404/RST 实锤）。
- 池会过期：面板配「🌐 hostsIP 测速（选最快）」把可用 IP 重写进生效池（判据
  >1000B 且以 `<` 开头且非 banned 页）。

### 18.4 RowUi.default 预输入（官方原生）

- `SourceLoginDialog`：`editText.setText(loginInfo[name] ?: default)`；
  `BaseSource.getLoginInfoMap()` 首次会以各行 `default` 自动生成 loginInfo 并 AES 持久化。
- 注意：**测速/开关写入的是生效变量（source.put 'ehHostsIp'）**，输入框显示值
  （loginInfo['ehHostsIpInput']）可能与生效池不同步——按钮 viewName 显示生效池，
  Toast 明示「以按钮文字显示的池为准」。

### 18.5 面板函数的两条作用域链路（本轮实锤）

- **jsLib 预编译函数闭包无 source**：探针里 `EH_set` 内 `source.put` 静默失效
  （try/catch 吞 ReferenceError）⇒ 探针里直接调 loginUrl 函数验证写入逻辑不可信。
- **eval 动态编译链路 = 真机面板机制**：`SourceLoginDialog` 每次按钮点击都是
  `source.evalJS(loginUrl + '\n' + action)` 重编译 ⇒ 探针必须用
  `eval(EX_LOGINURL + '\nEH_hostsApply()')` 形态验证，A 组全绿才是真结论。

### 18.6 ruleNextPage 双段改造（ptt + hosts 下一页）

- 分支段：`>` 与 `curP+1` 双信号、`pi !== curP` 防末页死循环、相对链接重建
  （`?p=N` 纯查询串基于当前 URL 保 tl= 换 p=，`pClean.match(/(?:^|&)(p|page)=(\d+)/)`
  ——直接对 `best` 匹配会因 `^` 锚定 `?p` 而失配）、`page=` 兜底、ptt 区块截取
  `<(?:div|table)[^>]*class=["'][^"']*\bptt\b`。
- 收尾段（hosts 开启时）：下一页 URL 也补完整 options——里站 Cookie 带 `igneous=`
  占位（防 CookieStore 残留 mystery 复活）、表站不发 igneous、`?next=` 纯游标合并
  baseUrl 原 query 保筛选参数；hip3 为空 ⇒ 完全走原行为，零回归。

### 18.7 直连三层定性（用户关 VPN 后实测）

- getent 实锤 DNS 双重投毒；TCP 全通（/dev/tcp 探测）；openssl TLS 握手
  Verification OK 但 curl 数据阶段 Recv failure（连试 5 次稳定）+ 中性 CF 站 200
  正常 ⇒ **SNI 黑名单 = 握手放行、数据阶段 RST**，换 IP 无解。
- 结论：hostsIP 只修 DNS 层；SNI 层/出口封禁层必须代理。面板说明按钮如实标注。

### 18.8 杂项坑

- sortUrl 锚点插入：pre 片段插在 `} else if` 前会打断 if/else 链（braces 配平差 1
  即暴露）⇒ 插在循环头之后 / out.push 之前。
- deleteBookSources 请求体必须是**对象数组** `[{"bookSourceUrl":...}]`；
  字符串数组报 Gson Expected BEGIN_OBJECT。
- URL options 双对象并排 `,{...},{...}` 无效；dnsIp 必须并进同一对象（headers 同级）。

### 18.9 Ehviewer_CN_SXJ 直连三件套逆向（261114 v6.5.1）

- 用户实证「SXJ 现在就能直连」⇒ 逆向其 `EhHosts.java`（BiLi_PC_Gamer 分支）+ issue #2871：
  ①内置 hosts 兜底 IP ②DoH `https://77.88.8.1/dns-query` ③**无 SNI 握手/域名前置**
  （GFW 按 SNI 字符串匹配；无 SNI 时 CF 用 HTTP Host 头选源站 ⇒ 表站裸连靠无 SNI）。
- **里站特殊性**：exhentai.org 启用 CF 强制 SNI（#2871 扫 39 个 CF IP 无 SNI 无一取得内容）
  ⇒ 无 SNI 技巧对里站无效；直连里站可行性**因运营商路径而异**（作者：电信 WiFi 能、移动网不行）。
  **沙盒网络结论不可外推到用户手机路径**——可用性判据以用户实测为准，沙盒只做机制验证。
- SXJ 内置表不能照抄：exhentai 12 个 178.175.x 已整段死亡（#2871 实测 ConnectionRefused，
  13 个月未更新）；v6.5.1 预填池=本时刻实测双域可用：`172.67.187.219,104.21.56.202,
  104.20.18.168,104.20.19.168,172.66.132.196,172.66.140.62`（新增 104.20.18/19.168 来自 SXJ 表）。

### 18.10 v6.5.2 双修复：模板 IIFE 未闭合 + 开关判态设计缺陷

- **`{{...}}` 模板内嵌 JS 不在 @js: 检查范围**：v6.4 的 searchUrl 模板 IIFE 结尾
  `})(}}`（调用括号未闭合）⇒ Rhino「文件意外结束 <script-412>#6」⇒ 搜索全挂。
  闸门必须覆盖全部 JS 载体（@js: / {{}}模板 / header<js> / loginUrl / 页内script）；
  `{{}}` 双花括号与 JS 对象字面量混合计数会误报，先剥壳再验内层括号。
- **开关按钮判态铁律**：判「当前态」只能读生效变量（`EH_gv('ehHostsIp')` 状态翻转），
  不能读输入框——开启后输入框恒有值 ⇒ 再点永远=开（关不掉）。
- 真机探针配方：`eval(inner)` 模拟 AnalyzeUrl 的 key/page 绑定执行模板；开关函数
  连点三次验证翻转；两态 URL 判据（开启含 dnsIp / 关闭无逗号残留）。

### 18.11 v6.6 对齐 SXJ 直连机制（按域分流 + igneous 三级）

- **为什么 SXJ 能直连而全 CF 池不行**：SXJ 里站走**源站段** 178.175.128-132.*（12IP）、
  表站才走 CF IP，两张表从不混池；全 CF 池的里站请求打 CF 共享段被 SNI 匹配优先掐。
- **Legado dnsIp 是全 hostname 单池** ⇒ 做 `ehHostFilter(pool, isTable)` 按域分流：
  里站请求=完整池（源站段优先+CF兜底，OkHttp RouteSelector 每请求轮询自动 failover）；
  表站请求自动剔除源站段（源站对表站 SNI 404 实锤）。注入点：sortUrl toplist 分支、
  ruleNextPage 收尾段（按 href 域判断）。
- **igneous 三级**：`ehIg()` = ehIgneous > 用户Cookie自带合法值 > 空占位。SXJ 发用户
  完整 Cookie；直连时国内出口 IP 让站方按出口 IP 重签常得 mystery ⇒ 必须优先用户自带值。
  EH_applyCookie 保留用户自带合法 ig 入库（mystery/空仍拒）。注入 6 处（header/
  loginCheckJs/ruleContent×2/loginUrl/sortUrl+ruleNextPage 的过滤）。
- **判 IP 死亡必须 TCP+HTTP 双层验证**：源站段 TCP 全通（/dev/tcp），此前 curl HTTP 000
  是沙盒出口 IP 被站方封禁的误判；#2871 判死同样是其路径误判。预填池 18 IP =
  源站段 12（SXJ 同款）+ CF 6。
- **裸括号计数只能同基线对比**（v6.4 ruleContent 本就 +3/-1，页内脚本字符串干扰），
  不能当绝对判据；真机探针才是权威。

### 18.12 v6.6b 正文失败根因：ruleLink 裸 URL + options 分隔符源码定案

- **ruleLink 是唯一漏掉 dnsIp 的注入点**：列表/搜索/排行榜都带 options，
  详情页首次抓取（Rss.getContentAwait 用 rssArticle.link 构建 AnalyzeUrl）是裸 URL
  ⇒ hosts 开启时走污染 DNS 直接失败；loginCheckJs 只救空响应救不了连接异常。
- **AnalyzeUrl.paramPattern = `\s*,\s*(?=\{)`（源码实锤）**：URL options 分隔符
  只能是逗号后跟 `{`；`>{JSON}` 形式在 AnalyzeUrl 里不解析。
- **getContentResponse 源码实锤兜底链**：`runCatching { ... }.getOrElse` 失败时走
  `checkJs + getErrStrResponse(throwable)` ⇒ **loginCheckJs 是连接异常的官方兜底通道**
  （能拿到异常响应做重取并替换 StrResponse；checkJs 里 code()==500 才重抛）。
  hosts 场景 checkJs 重取也必须带按域过滤后的 dnsIp。
- 验证配方：伪 result（{select→{size(),get(i).attr()}}）eval ruleLink 主体，
  验证开启态（完整池+Cookie三级+JSON合法性）与关闭态（裸 URL 零回归）。

### 18.13 终局定性：Legado 无法复刻 SXJ 无 SNI 握手（HTTP 日志决定性证据）

- 用户真机 HTTP 日志 #150-179：全部 `SSLHandshakeException`（206ms~17s），
  ruleLink 已带 18 IP 池的 /g/ 详情请求同样握手挂 ⇒ **手机路径在 TLS ClientHello
  阶段就按 SNI 掐**（比沙盒的数据阶段杀更严格）。
- **结论：dnsIp（hostsIP）只改 DNS 层，改不了 SNI 层。Legado 的 OkHttp 硬编码
  必发 SNI**，无法实现 EhViewer_CN_SXJ 的「ClientHello 不带 SNI + CF 按 Host 头
  路由」直连（#2871 源码实锤的自研网络栈能力）。
- 用户 18 IP 测速全超时 = 全是握手被掐，不是 IP 死（反证：SXJ 同 IP 能直连）。
- **判「直连能不能通」的充分条件链**：DNS 可用（hostsIP 能修）∧ SNI 不被掐
  （hostsIP 修不了，取决于客户端能否不发 SNI）∧ 出口 IP 未被封禁（hostsIP 修不了）。
  三层全过才通；Legado 用户侧可行解 = VPN 或本地无 SNI 代理（proxy 键接
  NekoBox/Clash 的 mixed 端口，借道代理客户端的无 SNI 隧道）。
- 面板设计：测速按钮按失败类型分类（SNI被掐/超时/banned），SNI 主导时直接
  给出「此路不通」结论与替代方案，不让人反复试 IP。

### 18.14 v6.7 精简收官：功能撤除的干净做法

- 用户裁定撤除 hostsIP 直连（其路径 TLS 握手即掐，功能无效）⇒ **以「用户确认在用」
  的 v6.4 为基线重建**（v6.2 铁律），只保留 3 个与网络无关的规则级修复：
  ①排行榜 table.ptt 分页 ②排行榜扩展布局日期兜底 ③searchUrl IIFE 语法 bug（v6.4 原生）。
- **撤除清单**（对齐全部注入点）：loginUi 4 行 / loginUrl 4 函数 / 8 处 dnsIp 注入 /
  ehHostFilter / ehIg 三级 / 预填池。v6.4 自带 9 处 dnsIp 注入**保留**——变量无 UI
  入口恒空 = 天然关闭，不产生行为，删了反而引入新 diff。
- **变量残留处理**：CacheManager 的 v_ 前缀键无公开删除 API；无 UI 入口不被读取 =
  行为等价关闭，用户清数据自然消失，不强删（不引入风险）。
- 经验：撤功能 ≠ 从最新版"减回去"，而是**回到用户确认的好版本 + 重放其后的净收益修复**。
  逐字段 diff（应只剩目标字段）+ 真机探针回归（unext 零回归/ptt 三形态/模板编译）双闸门。

### 18.15 v6.8 敏感接口名单缓存（favorites.php/mytags 风控治理）

- **请求模式即风控指纹**：每开一个画廊自动连发 favorites.php+mytags 各 1 次
  （3 画廊=6 次敏感请求），叠加缩略图分页并发 → 共享 VPN IP 几分钟内被
  「IP+频率」风控 temporarily banned 3.5h；**banned 后死循环**（无缓存每次
  继续打继续吃 banned 页）。EhViewer 不被封=按需单次请求（进收藏页才拉）。
- **修法四件**：①名单抓一次缓存 30min（`ehFavCache`={t,cats}/`ehTagCache`=
  {t,tags}，source.put 持久，命中零请求）②banned/失败绝不缓存（判据复用
  既有的 temporarily banned|Sad Panda 检测）③操作成功（＋/✓ POST 成功签名）
  后页内脚本清缓存——下次打开拉新名单 ④开关默认关。
- **「开关默认关」的正确实现**：header `<js>` 一次性迁移（`ehFavReset68`
  标记防重复执行；老用户已存 '1' 重置 '0'，缓存同清）。**不是改 gv 的默认参**
  ——gv 默认值只影响「从未存过」的用户，对已存值无效。
- **页内脚本字符串注入铁律（本次踩）**：fcLines 数组元素是**单引号包裹的
  JS 行**，注入行内部不能出现裸单引号（`source.put('ehFavCache','')` 会把
  外层字符串打断 → 整个数组语法炸 → fav+懒加载脚本全挂）；必须用双引号
  形态 `source.put("ehFavCache","")`（页内脚本外层单引号、内部双引号）。
- **离线仿真的边界**：伪 result 太简（27B）触发「正文为空守卫」，收藏夹
  渲染段根本不执行 ⇒ 仿真只能验「缓存读写语义」（失败不缓存/命中保留/
  过期重取），渲染效果必须真机真实画廊验证。

### 18.16 v6.8.1 点＋收藏卡⏳：调用与定义分离的埋雷 + 三态防卡死

- **「一直显示正在加入收藏夹」的根因不是网络**：v6.4 加 dnsIp 注入时在 fav 页内
  脚本 act() 里塞了 `_hp=hip()` 调用，**fcLines 数组里却没有 hip 函数定义**
  （tag 数组有——当时一起注入的）⇒ 点＋抛 `ReferenceError: hip is not defined`
  → say(✅/❌) 全不执行 → UI 永卡 say(⏳) + busy 永锁。
  HTTP 日志佐证：点＋后无 gallerypopups POST（脚本死在发请求前）。
- **教训：给页内脚本数组「加调用」必须同时查「函数定义」在不在同一数组**；
  两处脚本（fav/tag）同构但注入不同步 = 埋雷模式。
- **修法三层**：①补 hip 定义 ②call() 兼容 E 版桥返回类型——E 版 WebView 桥
  POST 返回 **Java String 对象**（typeof=object、String(r)=空、无 body 方法），
  兼容式 `typeof r==="string"?r:(try String(r.body()) catch String(r) catch "")`；
  ③act() 全身 try/catch/finally（busy 永释放）+ 桥探测（hasJava/canAjax，
  无桥 say 明确提示）——**三态覆盖：正常→✅、失败→❌+busy释放、异常→❌异常原因**，
  任何路径不再卡 ⏳。
- **伪 DOM 点击测试配方**：document.querySelectorAll 返回受控数组、
  addEventListener 时捕获 handler 到元素属性（`this._f=f`）、事后 `_f.call(bt)`
  手动触发——能直接驱动页内脚本走完整路径（无桥/桥异常/桥正常三态），
  比只编译检查强一个量级；伪 DOM 缺方法导致的 TypeError 要甄别为测试假象。
