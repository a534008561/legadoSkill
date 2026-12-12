# 方法-AEGIS(ALTCHA PoW)过盾双通道：被动拦截式 + 主动预取式(delayed-webview)

> 蓝本：69shuba.tw（69书吧·繁中）。2026-09-25 首发「被动拦截式」书源（check_source 1/1 + 全链路 debug 实测）；
> 同日用户自制「主动预取式 delayed-webview」变体（bookSourceUrl=`https://69shuba.tw#delayed-webview`，comment=“等待 5 秒过验证”）。
> 本文为**双通道整合总纲**：先讲协议（为什么要过盾），再讲两条通道各自的实现、源码级签名、性能账、逐环节对照，
> 最后给出「主动+兜底+自愈+面板」四件套整合模板与移植清单。全部接口签名已对照 LegadoTeam 源码逐条核准。
>
> 该站 = Cloudflare + 自研 **AEGIS（ALTCHA PoW）** 双防线，所有非浏览器客户端（含 Legado 原生网络/Cronet）
> 被 403 人机验证页永久拦截。解法本质只有一条：**把 HTTP 传输挂到 Legado 后台 WebView（真实 Chromium 内核）通道上**——
> 区别只在「先被拦再救」还是「直接走 WebView」。

## 0 一句话总结

**凡页面请求行不通的书源，先 `java.webView(null, url, null)` 探一次：浏览器内核能通、原生网络 403，就上 WebView 通道。**
- 通道 A（被动拦截式）：不改入口 URL，`loginCheckJs` 看到验证页 → `java.webView` 重取 → `new StrResponse(url, src)` 替换响应，上层规则照常写。
- 通道 B（主动预取式）：入口 URL 直接带 `{"webView":true,"webJs":"document.documentElement.outerHTML","webViewDelayTime":N}`，
  或规则 JS 里直接 `java.webView('', url, js)` / `java.webViewGetSource('', url, js, '', false, N)` 预取——省掉每次的 403 学费，
  `N` 毫秒延迟给页面内 ALTCHA 自动 PoW 留完成时间。
- 生产上两者不互斥：**主动通道打底 + loginCheckJs 兜底 + 正文规则二次自愈 + 登录面板手动过盾** = 四件套。

## 1 现象谱系（何时怀疑是 AEGIS/ALTCHA）

- 任意路径（含 /robots.txt）都返回 **403 + 3200 字节左右** 的相同页面；
- 页面 `<title>Verification</title>`，body 含 `<altcha-widget challenge='{...}'>` 和
  `/aegis_altcha_object/altcha.min.js?rule_uuid=...`、`/aegis_altcha_verify?rule_uuid=...`；
- 普通 curl/python/OkHttp 全 403；**但浏览器能正常访问**（用户不觉得网站坏了）；
- 403 页带中文文案"请稍候，正在验证…"且浏览器里秒过后自动刷新出真页。

同类报错对照：Cloudflare "Just a moment"（challenge-platform）、GoEdge `/WAF/VERIFY`、
lianaiya 的 503+"var token"——都不含 altcha-widget，别混。

## 2 协议逆向（完整流程,一次搞清）

AEGIS = 基于 altcha.org 组件魔改的 PoW 反爬。403 页内联 challenge JSON：

```json
{"parameters":{"nonce":"32hex","cost":1000,"keyLength":32,"expiresAt":1790276532,
"keyPrefix":"32hex","keySignature":"64hex","algorithm":"PBKDF2/SHA-256","salt":"32hex",
"data":{"rule_uuid":"...","ip":"客户端IP","ja4":"t13d..."}},
"signature":"64hex"}
```

求解器（widget 里 `za`/`Fa` 两个 Worker 脚本，逻辑一致，均为**定制 PBKDF2 变体**，
注意与 WebCrypto 标准 PBKDF2 不同）：

```js
password = hex(nonce) + uint32BE(counter)
i==0: data = hex(salt) + password
i>0:  data = derivedKey
derivedKey = SHA256(data).slice(0, keyLength)   // 共迭代 cost 次
// 命中条件: derivedKey 十六进制以 keyPrefix 开头
```

提交流程：`POST /aegis_altcha_verify?rule_uuid=...` body `{"altcha": base64(JSON{
challenge:{parameters,signature}, solution:{counter,derivedKey,time}})}` → Set-Cookie（如 `__ct_cya_ckt`）→ reload。

### ★判活铁律：先数 keyPrefix 位数（决定你在哪个"待遇档"）
- **keyPrefix 长达 32 hex（16 字节）＝ 永远解不出来** —— 这是给"非浏览器指纹"的 deny-by-design；
  `cost`、`expiresAt` 等其余参数照发不误，纯属诱饵。
- 浏览器档挑战前缀很短（几 hex），Worker + WebCrypto 秒级可解。
- widget 的 `G()` 只是 `JSON.parse` 内联属性，没有二次抓取接口——别幻想"拿个更简单的挑战"。
- 别指望手工/脚本 PoW：拿到 16 字节前缀就是官方劝退，正确出路是**换通道**而非硬算。

## 3 为什么 Legado 原生网络全灭（含 Cronet）

实测两级结论：
1. OkHttp 请求被 AEGIS 记下 `ja4`（TLS 指纹，非浏览器）→ 每次都发 16 字节前缀挑战；
2. **WebView 首访即过、拿到 `__ct_cya_ckt` Cookie；同一 Cookie 塞回 OkHttp 请求照样 403**——判级发生在
   每次请求的 TLS/指纹层面，浏览器 Cookie 不能给 OkHttp 栈升级。所以"登录一次拿 Cookie 存 CookieStore"这类
   常规套路在本类站无效。

## 4 正解架构：WebView 通道 + loginCheckJs 传输层

### 4.1 源码级依据（LegadoTeam/legado,已核实）
- `JsExtensions.webView(html,url,js)`: html 为 null 时走 **`BackstageWebView.loadUrl(url)` = 真 Chromium 网络栈**；
  默认 JS 常量返回 `document.documentElement.outerHTML`（`BackstageWebView.JS`）。
- `webView` 默认实现即接口方法：**规则上下文（AnalyzeUrl）、登录面板（SourceLoginJsExtensions）都能调**；
  要求后台线程（`if (isMainThread) error(...)`）；内部 `withTimeout 60s`。
- `tag = getSource()?.getKey()` → 绑定书源运行时调用时，页面加载完【自动】把 WebView CookieManager 的 Cookie
  拷进 Legado CookieStore（对这类站无用但无害——AEGIS 不太看 Cookie）。
- **`loginCheckJs` = 每次响应后的拦截器**（WebBook 搜索/详情/目录/正文五处均经过），
  返回值 cast 成 StrResponse 直接用（`analyzeUrl.evalJS(checkJs, it) as StrResponse`）；
  因此可以在拦截器内【换掉整个响应体】。
- `StrResponse(url, body)` 构造器存在，Rhino 里 `new Packages.io.legado.app.help.http.StrResponse(u, src)` 可直接建 200 响应。

### 4.2 loginCheckJs 模板（生产可用）
```js
(function(){var r=result;var b='';try{b=String(r.body());}catch(e){}
var hit=b.indexOf('altcha-widget')>-1||b.indexOf('aegis_altcha')>-1;
if(!hit){return r;}
var u=String(r.url());var src=null;
try{src=java.webView(null,u,null);}catch(e){}
if(src!=null&&String(src).length>800&&String(src).indexOf('altcha-widget')<0){
  return new Packages.io.legado.app.help.http.StrResponse(u,String(src));
}
throw new Error('引导文案：请点登录面板过盾/浏览器访问一次后重试');})()
```

### 4.3 正文规则自带兜底（双保险）
某些流（如 debug 的 --URL 入口）或验证过期瞬间，正文规则拿到的可能仍是验证页。
正文规则里再自愈一次：`div.nr_nr` 解析失败且 body 疑似验证页（含 altcha-widget 或 <4000 字节）→ `java.webView(null, baseUrl, null)` 重取一次再解析。

### 4.4 登录面板（本站无账号体系，按用户需求提供状态检查+过盾+Toast 提示词）
- loginUi 三按钮：`✅ 检查访问状态` / `🛡 网页过盾` / `🌐 打开网站`；
- 检查/过盾逻辑均 = `java.webView(null, '首页URL', null)` 后按 body 特征判档：
  不含 altcha-widget 且 >3000 字节且含 "html" → 放行档；含 altcha-widget → 拦截档；其余 → 未知档，
  三档 Toast 文案写死（用户要求的"Toast 提示词"）。
- 若该 App 版本 loginUi 走 GSON 严格 JSON，按钮数组必须标准 JSON。

## 5 主动预取式 delayed-webview（第二档解法，同日同站实战）

> 来源：用户自制变体 `https://69shuba.tw#delayed-webview`。与通道 A 的差异一句话：
> **A 是"先挨一次 403 再救"，B 是"每页直接宣布走 WebView 内核，并延迟 N 毫秒等页面内自动过盾完成再取 DOM"。**

### 5.1 动机（通道 A 的两个痛点）
1. **每次请求都先付一枚无谓 403（约 0.5s）**，再走 WebView——两倍请求量，也平白消耗站点风控配额；
2. 通道 A 的 `java.webView(null,u,null)` 不带 js、也不显式 delay → BackstageWebView 自动 delay=900ms
   （源码 `if (javaScript == null && delayTime == 0L) delayTime = 900L`）。对"页面加载后还要几秒跑完自动 PoW"
   的场景，900ms 不够，偶尔会取回还没自动通过的验证页 → loginCheckJs 判失败 → 抛错让用户手动过盾。

### 5.2 URL 选项三字段（AnalyzeUrlNetworkOptions，源码已核）
```json
{"webView": true, "webJs": "document.documentElement.outerHTML", "webViewDelayTime": 5000}
```
| 字段 | 语义 | 源码点 |
|---|---|---|
| `webView` | 布尔开关。`null`/`""`/`false`/`"false"` 之外一切值都算 true（`useWebView()` 的 when） | AnalyzeUrl.kt:926 |
| `webJs` | WebView 加载完成后执行的 JS，**执行结果即响应体**；优先级高于调用方传入的 jsStr（`webJs ?: jsStr`） | AnalyzeUrl.kt:501/512 |
| `webViewDelayTime` | "webview 等待页面加载完毕的延迟时间（毫秒）"；`onPageFinished` 后 `postDelayed(100+delayTime)` 才执行 JS | AnalyzeUrl.kt:887 注释、BackstageWebView.kt:224 |

**执行流（GET）**：请求不经 OkHttp，直接 `BackstageWebView(url=url, javaScript=webJs, headerMap=书源header, delayTime=webViewDelayTime).getStrResponse()` → `loadUrl(url, additionalHeaders)` 由 Chromium 栈自己请求 → 页面加载完成 → 等 100+delay ms → `evaluateJavascript(webJs)` → JS 返回值**去 JSON 转义后即响应体**（`handleResult`），后续规则照常解析。
★注意：`webView:true` 的 URL 目标必须是**HTML 页面**；若是 JSON API 这类目标，页面无 HTML 结构时 webJs 照样能跑，但返回的是 JS 求值结果而不是原始 JSON（body 被整个页面载体取代）——语义已变。

**POST + webView 的差别**：先 OkHttp POST 拿响应，再 `BackstageWebView(url=res.url, html=res.body, …)` = **`loadDataWithBaseURL(res.body)`**——POST 的响应体被当作 HTML 文档注入 WebView（页面内 JS 会执行、挑战能解，但“响应原文”不再直给上层）。用到 POST 的入口慎配 webView 选项。

### 5.3 `java.webView` 家族完整签名（本 App 真机 typeof 全确认 + 源码核准）
```js
// 3/4参：html空→loadUrl(url) 真浏览器栈；html非空→loadDataWithBaseURL(url,html)（页面资源仍在WebView内请求）
java.webView(html, url, js, cacheFirst=false)   // js=null 时用 JS="document.documentElement.outerHTML"
// 6参：多一个 sourceRegex（过滤资源URL）与 delayTime（ms）。sourceRegex/cacheFirst 可不传。
java.webViewGetSource(html, url, js, sourceRegex, cacheFirst=false, delayTime=0)
java.webViewGetOverrideUrl(html, url, js, overrideUrlRegex, cacheFirst=false, delayTime=0)
```
- 新版变体实战用法：
  - 详情：`ruleBookInfo.init = @js:java.webView('', baseUrl, 'document.documentElement.outerHTML')`
  - 正文：`ruleContent.content = @js:java.webView('', baseUrl, 'document.querySelector("#nr1")?.innerText || ""')`
  - 目录：`chapterList = @js:JSON.parse(java.webView('', baseUrl, 'JSON.stringify([...document.querySelectorAll("#alllist a[href*=read]")].map(a=>({name:a.textContent.trim(),url:a.href})))'))`
  - 发现：`bookList = @js:JSON.parse(java.webViewGetSource('', baseUrl, 'JSON.stringify([...document.querySelectorAll("tr:has(.article)")].map(...))', '', false, 4200))`
- **WebView 内执行 JS = Chromium 栈里原生 `evaluateJavascript`**：querySelectorAll/可选链`?.`/`?.innerText`/模板字符串**全部可用**，不受 Rhino-QuickJS 语法限制——这是通道 B 的另一大福利（复杂 DOM 提取直接浏览器里做）。

### 5.4 BackstageWebView 行为要点（源码实锤）
| 项 | 结论 |
|---|---|
| 默认 JS | `document.documentElement.outerHTML`（`BackstageWebView.JS`） |
| 无 js 且无 delay | 自动 `delayTime=900L` |
| 执行时机 | `onPageFinished` → 主线程 `postDelayed(100+delayTime)` → evaluateJavascript |
| 结果判空重试 | 返回空/"null" 按 [200,400,600,800,1000]ms 递增重试，>30 次抛 `js执行超时`；整体 `withTimeout 60s` |
| 线程 | `isMainThread` 直接 error("webView must be called on a background thread")——**useweb 介绍面板的 JS 桥跑在 UI 线程，不能调 java.webView**；loginCheckJs/规则 JS(IO) 可调 |
| TLS 兼容 | `onReceivedSslError → handler.proceed()`——证书问题不炸（CF 自签/SNI 不匹配场景都不会失败） |
| 图片 | `settings.blockNetworkImage = true`——不加载图片，取文本/DOM 无影响 |
| Cookie | `onPageFinished` 时把 WebView Cookie 拷进 CookieStore；`loadUrl(url, additionalHeaders)` 支持给 WebView 请求加书源 header（UA 模板一致） |
| cacheFirst | 会优先用上次 `webview_result` 缓存——**过盾场景慎用 true**（可能拿到过期的验证页） |

### 5.5 双通道六环节对照（同站同规则目标）
| 环节 | 通道 A 被动拦截式 | 通道 B 主动预取式 delayed-webview |
|---|---|---|
| 入口声明 | searchUrl 等**不带选项**，普通 URL | searchUrl 带 `{"webView":true,"webJs":…,"webViewDelayTime":5000}`；详情/目录/正文在规则 JS 内 `java.webView` |
| 请求次数 | 2 次/页（1 无谓 403 + 1 WebView） | 1 次/页（仅 WebView 内核请求） |
| 等待挑战 | WebView 加载完 + 系统默认 900ms | 显式 delay（搜索 5000 / 发现 4200 / 正文 0） |
| 失败兜底 | loginCheckJs 拦截 + 正文二次自愈 + 面板手动过盾 | **无**（各入口各自为战，任何一处 WebView 异常直接扩散为规则失败） |
| 上层规则 | 拿替换后的 HTML 照常写 CSS/jsoup/@js | 搜索/发现拿到 outerHTML 后写 CSS 亦可；或直接在 webJs 里 querySelector(All) 提取 |
| 覆盖入口 | 自动覆盖所有入口（拦截器是全链路的） | 需**逐入口显式配置**（搜索 URL 选项 / 详情 init / 目录 chapterList+nextTocUrl / 正文 content / 发现 bookList） |
| 每页耗时 | ≈0.5s(403)+1~2s(WebView) | ≈1~2s(WebView)+delay（delay 是纯等待，不占网络） |
| 风控友好度 | 制造双倍请求，略差 | 每页只打一次，好 |

### 5.6 整合模板（四件套，生产推荐）
```
① 主动打底：搜索/发现等高频入口用 URL 选项 {"webView":true,"webJs":"document.documentElement.outerHTML","webViewDelayTime":N}
   （N 取该站自动过盾实测时间：69shuba 搜索 5000、发现 4200）；详情/目录/正文用规则内 java.webView('',url,js)。
② 兜底拦截：loginCheckJs 保留——判 altcha-widget/aegis_altcha 哨兵 → java.webView(null,url,null) 重取 → StrResponse 替换 → 仍失败 throw 引导文案。
   （覆盖 webView 选项未配的入口、以及 delay 不足/挑战偶发未过的页面）
③ 执行上下文自愈：正文 content 规则内再判一次验证页特征，命中就 java.webView(baseUrl) 重取。
④ 人机出口：登录面板 🛡网页过盾 按钮（java.webView 首页 + 按 body 特征分档 Toast）。
```
- **delay 调参闭环**：初始给 0 → 看 WebView 返回是否仍含验证页哨兵 → 仍含就 +2s 阶梯加，直到连续通过后再 +1s 余量定生产值。
  delay 与 challenge 的 cost 无固定换算（cost 只影响一次计算耗时，自动提交还有网络往返），**经验值 + 哨兵反馈**是唯一可靠调法。
- 判通过判据三要素：非空、长度阈值（如 >800 或 >3000 视页面而定）、不含哨兵串。

### 5.7 主动式专属五坑
1. **`webView:true` 用在 JSON API 入口**：响应语义被页面载体替换，上层 JSONPath 规则拿不到原体（除非 webJs 把"原文"重新吐出来）。
2. **POST 与 webView 的合体语义**：拿到的是 `loadDataWithBaseURL(res.body)` 渲染结果，不是原响应。
3. **逐入口配置漏一处 = 那一处裸奔**：比如只配了 searchUrl，详情/目录/正文还是原生请求 → 还得靠 loginCheckJs 兜底，别全删。
4. **`java.webView` 线程限制**：useweb 桥、页面内注入 JS 是 UI 线程，调了直接 error。
5. **跨版本字段直取**：通道 B 的 bookList/chapterList 若返回**对象数组**（如 `JSON.parse(webView(...JSON.stringify([{...}])))`），
   条目是 NativeObject——LT 的 `getString("name")` 走 Mode.Js 可取（纯标识符键名），E 版无该分支推荐 `$.name` JSON 字符串条目
   （见 §11 两铁律）；字段规则写 `@js:JSON.parse(result).name` 对 NativeObject 会因 `JSON.parse(obj)→toString→[object Object]` 报错的版本差异也要避开（统一走 §11 协议）。

## 6 性能与风控纪律
- 通道 A 每页 ≈ 1 次无谓 403(0.5s) + 1 次 WebView 渲染(1~2s)，正文章节约 2s/章；
  通道 B 每页 ≈ 1 次 WebView(1~2s) + delay(0~5s)，无网络浪费但总等待未必更短——**delay 是买稳定性不是买速度**。
- `concurrentRate` 设小值（如 2/1500）；提醒用户预下载章节数保持默认/调小。
- 目录分页用 **nextTocUrl 链式单页**（读到哪抓到哪），不要一次性拉全部页（并发 WebView 会打爆风控）。
- 验证凭据过期（本站 expiresAt 约 2 天）后自动重走 webView 过盾，无需用户干预。

## 7 顺带的 App 级坑（本节全部实锤，可迁移）
1. `ruleContent` 正文字段名是 **`content`**（ContentRule 源码字段, 不是 `text`！写成 text 被 GSON 静默丢弃 → debug "正文规则为空"）。
2. 列表 @js 规则在【整页 body】上执行一次、必须返回**全部条目数组**；返回单对象或 String → 列表大小 0。
3. 规则上下文 `result` 可能是 Java String：`typeof result==='string'` 为 **false**！
   一律用 `typeof el.select!=='function'` 判别元素，否则 `Packages.org.jsoup.Jsoup.parse(String(el))`。
4. 该站目录章节 `<a class="js-generated-link">` 由页面 JS 把 `.protected-chapter-link`(data-cid-url) 水合而来——只有 WebView 渲染后的 DOM 才有真实链接，进一步说明必须走浏览器通道。
5. 封面 `//host/...` 协议相对链接必须在 JS 里补 `https:`（Glide 不吃 //）。
6. searchUrl 分页形态 `/search/{N}?q=` vs 首页 `/search/?q=` 两个模板、用 `{{page>1?'/N':'/?'}}` 三元拼。
7. loginUi viewName 若要显示固定文案，写**单引号包裹的字符串字面量**（长于 19 字符走异步 eval，返回即文案）。
8. `java.webView`/`webViewGetSource`/`webViewGetOverrideUrl` 三个 API 在**规则上下文与登录面板**均可用（真机 typeof=function 确认）；jsLib 作用域不可用（老规矩：java.ajax 受限）。
9. BackstageWebView 超时 60s、null 结果按 [200..1000ms] 递增重试 30 次——`java.webView` 阻塞时长可能超预期，`sheet=2/1500` 并发下要防队列堆积。

## 8 验证方法论
- 定性实验 1：沙盒/OkHttp/Cronet 三通道 403 对照 → 确认非 UA/IP 问题；
- 定性实验 2：`java.webView(null,url,null)` 探首页 → 拿 title/长度/altcha 特征定档；
- 定性实验 3：WebView 拿到的 Cookie 回灌 OkHttp 仍 403 → 证明凭据绑定请求指纹（别恋战）；
- 定性实验 4（通道 B 特有）：同一 URL 分别用 delay=0/2000/5000 跑 3 次 → 统计含哨兵比例 → 定生产 delay；
- 生产链路：save_source → get_source 字节级回读 → debug_source 搜索/详情/目录/正文/::发现 五入口 → check_source；
- 登录面板函数离线验证：`new Function('java', loginUrl+'return {...}')` + stub java 跑三按钮（看 Toast 分档）；
- 离线规则单测：eval_js 里 webView 取真实页 + `eval(rule.substring(4))` 模拟，比反复 debug 省一倍请求。

## 9 踩坑清单 K1~K13
- K1 看到 16 字节 keyPrefix 还去写 PoW 求解器 = 纯浪费（deny-by-design）。
- K2 拿 WebView Cookie 存 CookieStore 后就以为 OkHttp 能过 = 误判（按次判级,与 Cookie 无关）。
- K3 loginCheckJs 返回 null 而不是替换后的 StrResponse → 上层解析到验证页 → 静默 0 结果。
- K4 列表规则返回单对象 → getElements 空（列表大小 0），不是选择器问题。
- K5 `typeof` 判 Java String 失效 → 规则空手而归（本项目翻车点）。
- K6 ruleContent 用 "text" 字段名被静默丢弃（本项目翻车点）。
- K7 loginUi 用 JS 宽松语法（单引号/无引号键）→ GSON 站版本按钮全消失。
- K8 webView 页面未渲染完就取数据（SPA 水合延迟）→ 用 `window.__n` 轮询计数，等 anchor 数量达标再返回。
- K9 delay=0 直接上生产：无 js 时系统兜底 900ms，但给了 webJs 后兜底失效（`javaScript==null` 才触发 900），必须显式 `webViewDelayTime`。
- K10 webView:true 配到 JSON API 入口 / POST 入口：响应语义被变，规则全空兜圈子。
- K11 通道 B 删光 loginCheckJs：一处入口忘配 = 一处裸奔 403。
- K12 `java.webView` 写进 useweb 介绍页按钮的 @onclick 或页面注入 JS：UI 线程直接 error。
- K13 cacheFirst=true 过盾场景：拿到上一次缓存的过期验证页，判活逻辑全乱。

## 10 移植清单（遇到同族站改哪些就够）
**通道 A（被动式）**：
1. loginCheckJs 的验证页特征串（altcha-widget → 目标站特征）；
2. 正文/详情/目录/搜索的 URL 与选择器（模板可能完全不同）；
3. searchUrl 分页三元与 exploreUrl 入口；
4. 登录面板文案与首页判活特征（'html' 长度阈值、站点标识串如 '69書'）；
5. concurrentRate 与"过盾指引"文案。
**通道 B（主动式，在 A 基础上加改）**：
6. searchUrl 追加 `,{"webView":true,"webJs":"document.documentElement.outerHTML","webViewDelayTime":N}`（N 按 §5.6 调参闭环定）；
7. 详情 init / 正文 content / 目录 chapterList 改用 `java.webView('', url, js)`（js = 目标站点对应选择器的 innerText/outerHTML 提取表达式）；
8. 发现 bookList 用 `java.webViewGetSource('', url, js, '', false, N)`；
9. 保留 loginCheckJs/正文自愈/面板按钮做兜底（四件套）。
**适用范围判定**：
- ✅ ALTCHA/Aegis 类（widget 自动解挑战并 reload）、Cloudflare JS 挑战自动通过型、纯"非浏览器指纹判级"站——delay 有用；
- ❌ 需人工点击的 Turnstile 打勾/图形验证码/滑块、验证后需点按钮的流程——delay 无效，通道 B 救不了，只能面板引导浏览器人工过。

## 11 双版本(legado-E)兼容两铁律（260925 补,用户实测反馈）
> 症状：legado-E 上「列表大小数量正常、书名及之后字段全空」——LT 通过不代表 E 通过。
1. **列表条目协议**：E 版 `getString` 对 NativeObject 没有 Mode.Js→evalJS 分支（LT 有），
   `$.name` 会被当对象完整键名直取 → undefined → 字段全空。
   两版通用写法 = bookList/chapterList 的 @js **保持返回 JS 数组**，
   条目逐个 `String(JSON.stringify(item))` 转 JSON 字符串，字段规则仍用 `$.name`/`$.url`——
   字符串条目在两版都走 Mode.Json→JSONPath；**绝不要把整个数组 JSON.stringify**（那样 E 版 getElements 得 String→空列表=列表大小0）。
2. **登录按钮 viewName**：LT 与 E 的 SourceLoginDialog「按钮初始化」路径**完全一致**：
   `viewName==null→显示name`；`长度3..19且首尾单引号→字面量(剥引号)直接显示`；
   **否则把 viewName 当 JS 代码异步求值**（`evalUiJs`：求值结果为空→按钮显示 **"null"**、报错→"err"）。
   → 固定文案必须写成 `'✅ 检查访问状态'` 这种单引号字面量（**含引号总长 3..19，emoji 按 2 个 UTF-16 算**）；
   千万别写无引号纯文本（会被当代码求值）。教训：下结论前要看完 init 与 update 两条路径——
   本次先看到 update 路径 `rowView.text=viewName?:name`（原样显示）误判"去引号"，实际 init 路径才是首次渲染逻辑。
3. （通道 B 专属提醒）字段规则不要写 `@js:JSON.parse(result).xx` 这种对条目对象做 JSON.parse 的写法——
   条目是 NativeObject 时 `JSON.parse` 隐式 toString 报错；统一用 §11-1 的 JSON 字符串条目协议。
## 12 【261212 修正】"32 hex keyPrefix 永远解不出来"的边界收敛（城通网盘反例）

> 本章修正 §2「★判活铁律」中过于绝对的表述。触发案例：城通网盘 `api.ctfile.com` 分享页人机验证。
> 详见 [方法-静态JSON索引站书源与ALTCHA的WebCrypto求解及网盘限速边界](方法-静态JSON索引站书源与ALTCHA的WebCrypto求解及网盘限速边界.md)。

### 12.1 反例实测

城通下发的挑战与 §2 描述的 deny-by-design 特征**完全一致**（32 hex = 16 字节 keyPrefix），
但**稳定可解**：

```
algorithm : PBKDF2/SHA-256
cost      : 1200
keyLength : 32
keyPrefix : 548c758a9ea6ca2de9c0f6acff734ed0   ← 32 hex = 16 bytes
求解结果  : counter = 7377   耗时 6316ms（CPython 单线程）
```

⇒ 「32 hex ⇒ 永远解不出」**不成立**。§2 的该条应理解为「**多数** deny-by-design 站会这样做」，而非判据本身。

### 12.2 真正的判据：实测扫描，而不是数前缀位数

16 字节全字节匹配需要 2^128 次尝试，理论上确实解不出。
但 ALTCHA 的匹配是「派生密钥的 **hex 串以 keyPrefix 开头**」，而**站点自己把 counter 藏在小区间里**
（城通实测样本：2097 / 7377 / 7997 / 5995，量级 1e3~1e5）。

**⇒ 可解性 = 「站点把 counter 放在多小的区间」×「你的求解速度」，与 keyPrefix 位数无必然关系。**

正确判活流程：

1. 取一个真实挑战；
2. 扫 1e5 个 counter（WebView 内约 80 秒）；
3. 命中 ⇒ 可解，写求解器；扫满仍不命中 ⇒ 才是 deny-by-design，换 WebView 通道。

### 12.3 但求解**仍然只能**在 WebView 里做

同一个 PBKDF2（cost=1200）在不同实现的耗时：

| 实现 | 每候选 | 解一个挑战 |
|---|---|---|
| Rhino 手写 Java `Mac` 循环 | 173ms | ≈14 分钟 ❌ |
| Rhino 纯 JS SHA-256 | 更慢 | ❌ |
| **WebView + `crypto.subtle`** | **0.8ms** | **1.3~5 秒** ✅ |

⇒ **§4「必须走 WebView 通道」的结论不变**，只是理由从「解不出」变成「解得太慢」。

### 12.4 两个新增硬坑

- **`java.webViewGetSource` 取不到 Promise 结果**：js 求值在页面加载后立即执行一次，
  `crypto.subtle` 的 Promise 还没 resolve，只能拿到 `"PENDING"`。
  必须把结果写进 `window.__R`，并把 `delayTime` 设到**超过最长求解时间**（本例 26000ms）。
- **payload 结构错一个字段就 423**：必须是
  `{challenge:{parameters,signature}, solution:{counter,derivedKey,time}}`，
  照抄 `altcha-3.5.0` 组件的 `Qn()` 输出。只传 `{algorithm,challenge:keyPrefix,number,salt,signature}` → `captcha_invalid`。

### 12.5 顺带：过盾产物可能可跨资源复用

城通过 PoW 后下发的 `access_pass` **不绑定单文件**——A 书的 pass 可直接请求 B 书（实测 200）。
⇒ 过盾后优先缓存这类会话凭证（24h），别每本书重算 PoW。
（而 `altcha_token` 是一次性的，复用即 `captcha_expired`。）
