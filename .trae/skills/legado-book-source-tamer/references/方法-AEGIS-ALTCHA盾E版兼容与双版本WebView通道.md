# 方法：AEGIS-ALTCHA 盾 E 版兼容与双版本 WebView 通道

> 来源：2026-11-25 半夏小说（www.banxia.tw）书源制作。LT 版全程正常、E 版（legado-E 最新 main）搜索/发现全 0，
> 经诊断源水印法定位到三个叠加坑，均已修复。本文沉淀可复用的双版本过盾配方。

## 0 一句话结论

**AEGIS-ALTCHA 盾必须走 Legado 后台 WebView 通道；两版 API 签名虽一致，但 E 版有三个专属坑：
`webViewGetSource` 第 3 参 js 必须显式传字符串、loginCheckJs 失败绝不能 throw、面板按钮不能在 UI 线程调 webView。**

## 1 站点盾型判据

- 原生请求（OkHttp/Cronet）全部 `403 + x-mitigated: challenge + <altcha-widget>` 验证页；
- 验证页 challenge 的 `keyPrefix` 若长达 **32 hex**，是 deny-by-design（给非浏览器指纹的不可解挑战），
  别写 PoW 求解器，必须换通道；
- 浏览器档挑战前缀很短，WebView 内 `auto="onload"` 的 widget 能自动水解并 reload；
- UA / Client Hints 对照实验对 deny 无效——**判级只看 TLS/JA4 指纹**。

## 2 三坑详解

### 坑 1：E 版 `webViewGetSource` 第 3 参 js 必须显式传字符串
```js
// ✗ LT 能过、E 版拿验证页：
java.webViewGetSource('', u, null, '', false, 5000)
// ✓ 两版都过（诊断实测 E 版 len=6893 / altcha=-1 / title=真结果页）：
java.webViewGetSource('', u, 'document.documentElement.outerHTML', '', false, 5000)
```
两版 `StrResponse` 构造器/包名（`io.legado.app.help.http.StrResponse`）、`webViewGetSource` 6 参签名、
`loginCheckJs` 的 `as StrResponse` 调用点全部一致；差异在 E 版对 `js=null` 默认 JS 的处理不稳定。
**生产配方：永远显式传 js 字符串，不依赖默认 JS。**

### 坑 2：loginCheckJs 过盾失败时绝不能 throw
E 版 `WebBook.kt`（以及 LT 类似）的 loginCheckJs 调用链：
```kotlin
runCatching { evalJS(checkJs, resp) as StrResponse }.getOrElse {
    val errResponse = getErrStrResponse(it)
    (evalJS(checkJs, errResponse) as StrResponse).also { if (it.code()==500) throw it }
}
```
若你的脚本在过盾失败时 `throw new Error(...)`，E 版会拿 errResponse **二次调用**你的脚本，再 throw →
搜索整体抛异常 → 搜索全 0 + 白屏。
**正确写法：失败时降级返回原响应**：
```js
(function(){
  var r=result, b=''; try{b=String(r.body());}catch(e){}
  if (b.indexOf('altcha-widget')<0 && b.indexOf('aegis_altcha')<0) return r;
  var u=String(r.url()), src=null;
  try{src=java.webViewGetSource('',u,'document.documentElement.outerHTML','',false,5000);}catch(e){}
  var t=src?String(src):'';
  if (t.length>800 && t.indexOf('altcha-widget')<0) {
    return new Packages.io.legado.app.help.http.StrResponse(u,t);
  }
  return new Packages.io.legado.app.help.http.StrResponse(u,b);  // ★降级，不 throw
})()
```

### 坑 3：登录面板按钮在 UI 线程，不能调 webView
E 版 `JsExtensions.webViewGetSource` 源码：
```kotlin
if (isMainThread) error("webViewGetSource must be called on a background thread")
```
按钮 action 环境有 `java`（SourceLoginJsExtensions）但运行于 UI 线程，直接调 webView/webViewGetSource 会抛异常
并卡住 WebView 池（现象：按钮报错 → 打开网站白屏一直加载）。
**面板配方**：检查状态用后台通道（`java.ajax(url + ',{"webView":true}')`）或显式 JS 的 webViewGetSource
（若该 App 版本面板 action 在后台）；过盾/打开网站用 `java.startBrowser`（UI 线程安全）。
所有按钮各阶段 Toast 提示。

## 3 诊断方法（E 版无法 evalJs / WS 调试断连时）

E 版 LAN WS（HTTP 端口 + 1，如 1125 → 1126）的 `/bookSourceDebug` 在解析阶段必断连（清空规则也断，
属调试通道本身不稳，**不可作判据**）。用「诊断源水印法」：
1. 建一个新 origin 的诊断源（如 `https://site#e_diag`），避免 BookSource 内存缓存旧规则；
2. 在 loginCheckJs 里把 `webViewGetSource` 的返回/异常**拼进搜索结果第一本书的书名**：
   `DIAG OK len=6893 altcha=-1 title=...` 或 `DIAG EXCEPTION:...`；
3. 在 E 版搜任意词，直接读书名拿诊断结果——一次定位「能过盾/抛异常/拿验证页」三种状态。

**同 origin 反复覆盖会缓存旧 BookSource**：改了规则现象不变时，换新 origin 重存再测，别误判「改动无关」。

## 4 生产交付清单（两版通用）

1. `loginCheckJs`：显式 js 字符串 + 不 throw 降级 + altcha 哨兵判断；
2. `concurrentRate` 设小值（如 `2/1500`）；
3. 面板：检查/过盾/打开三按钮，UI 线程安全，各阶段 Toast；
4. LT 版 `debug_source` 回归全链路（改 E 兼容不能坏 LT）；
5. E 版用「新 origin + 诊断水印」验证过盾链路，再切回正式源；
6. 目录翻页字段是 `ruleToc.nextTocUrl`（**不是** `nextContentUrl`，后者是正文字段，GSON 静默丢弃）。

## 5 关联

- [[方法-AEGIS-ALTCHA验证与WebView通道书源]]（双通道总纲：被动拦截式 + 主动预取式）
- [[书源规则易错点]]（nextTocUrl 字段名坑）

## 6 【261212 补】§1 判据修正：32 hex 前缀 ≠ 不可解

> 本章修正 §1「验证页 challenge 的 keyPrefix 若长达 32 hex，是 deny-by-design…别写 PoW 求解器」的绝对化表述。
> 反例：城通网盘 `api.ctfile.com`（32 hex 前缀，稳定可解，counter=7377）。
> 详见 [方法-静态JSON索引站书源与ALTCHA的WebCrypto求解及网盘限速边界](方法-静态JSON索引站书源与ALTCHA的WebCrypto求解及网盘限速边界.md)。

- **判据应改为实测**：取真实挑战 → 在 WebView 内扫 1e5 个 counter → 命中则可解；
  扫满不命中才是 deny-by-design。**不要靠数 keyPrefix 位数下结论。**
- **"必须走 WebView"仍然成立**，但理由变了：不是"解不出"，而是"Rhino 里 173ms/候选 太慢，
  WebView 的 `crypto.subtle` 只要 0.8ms/候选"（差 200 倍）。
- 新增两坑：
  1. `java.webViewGetSource` 的 js 在页面加载后**立即求值一次**，Promise 拿不到 →
     结果写 `window.__R`，`delayTime` 给到超过最长求解时间（本例 26000ms），否则只拿到 `"PENDING"`。
  2. 提交 payload 必须是 `{challenge:{parameters,signature},solution:{counter,derivedKey,time}}`，
     缺字段即 `423 captcha_invalid`。
- 过盾产物若为**跨资源可复用的会话凭证**（如城通 `access_pass`，A 书的 pass 可直接请求 B 书），
  务必缓存（24h）避免每本重算 PoW；一次性 `token` 不可复用。

## 7 关联（续）

- [[方法-静态JSON索引站书源与ALTCHA的WebCrypto求解及网盘限速边界]]（静态索引站架构 + WebCrypto 求解器 + 网盘限速边界）


## 8 【261230 补】半夏小说二次体检：UA/JA4 对齐 + 自写 Worker 并行解 ALTCHA

### 8.1 根因更新：E 版过盾失败不一定是盾的问题，先看 UA/JA4 是否对齐

同一台设备上 Team 原生请求可用、E 原生请求 403 `<title>Verification</title>` + `altcha-widget`。
把源 `header` 从 Windows Chrome UA 换成 **Android Chrome UA** 后，E 版后台 WebView 的挑战页/首页均能 4 秒内加载；
此前用 Windows UA 时 WebView 连首页/搜索都超 60 秒（`webViewGetSource` 内部固定 `withTimeout(60000)`），
且挑战页 `data.ja4` 与 UA 不一致更容易被判 deny。
结论：**给 Android WebView 过盾时，书源 header 的 UA 用 Android Chrome**；Team 原生也会随之进 403 挑战页，
但同一套 `loginCheckJs` WebView 通道在 Team/E 都生效，且过盾后的 Cookie 会让后续 native 请求（详情/目录/正文）0.1~1 秒直通。
`enabledCookieJar` 必须为 true，WebView 的 `onPageFinished → CookieManager.getCookie → CookieStore.setCookie` 才会把过盾票回写。

### 8.2 站点内置 altcha widget 单线程可能超 60 秒 → 自写 Worker 并行求解

挑战页里 `<altcha-widget challenge='{...}'>` 的 `parameters` 为：
`PBKDF2/SHA-256, cost=1000, keyLength=32, nonce(hex), salt(hex), keyPrefix(hex)`，另有 `signature` 与 `data.rule_uuid`。
`keyPrefix` 32 hex **不是不可解**（实测样本 counter=152；服务端把低 counter 的派生密钥前缀当答案）。
内置 widget 是单线程扫 counter，遇到 counter 较大时容易超过 60 秒上限。

可靠配方（实测首次过盾 68s → 2.8s）：
1. `loginCheckJs` 里拿到 403 响应 body，正则取 `challenge='([^']+)'` 与 `rule_uuid=([0-9a-f-]+)`；
2. 构造一个自定义 HTML：把挑战 JSON/目标 URL 注入脚本，使用 `new Worker(URL.createObjectURL(new Blob([workerSrc])))` 开 4~8 个 worker；
   每个 worker 用 `crypto.subtle.importKey('raw', nonce||uint32BE(counter))` + `deriveBits({name:'PBKDF2',salt:hex(salt),iterations:cost,hash:'SHA-256'}, keyLength*8)` 扫 `counter = start, start+K, ...`；
   命中 `derivedKey` 前缀后 `postMessage({counter,derivedKey})`；
3. 主线程 `fetch('/aegis_altcha_verify?rule_uuid='+RULE,{method:'POST',body:JSON.stringify({altcha: payload})})`，
   `payload = btoa(unescape(encodeURIComponent(JSON.stringify({challenge:{parameters,signature},solution:{counter,derivedKey,time}}))))`；
4. 成功后 `location.href=TARGET`；调用 `java.webViewGetSource(html, url, 'document.documentElement.outerHTML', '', false, 1500)`，等到目标页返回；
5. `webViewGetSource` 失败/超时就降级返回原 `result`（绝不 throw，E 版会二次调用 loginCheckJs）。
> 非 Worker 的 24 路 `Promise` 并发实测**不提速**（仍是单线程 ~0.8ms/候选，68s 才解完）；必须真 Worker。

### 8.3 过盾票与搜索 Cookie 并存

- 过盾后 WebView 会把 Cookie 写入 CookieStore；后续 native 请求即使仍是 Android UA 也 200，不用再起 WebView。
- **不要在 searchUrl 里 `cookie.removeCookie('https://www.banxia.tw')`**：`removeCookie` 会连 WebView 层一起清掉，过盾票丢失→下次搜索重新过盾（E 版可能再等 60s+）。
- 该站搜索限频是 Cookie 标记 `ss_search_delay`（见 Cookie 篇）；用 `cookie.getCookie(url)` 读出→按 `;` 拆→剔除此键→`cookie.setCookie(url, keep.join('; '))` 回写即可，既清搜索标记又保留过盾票。
- `enabledCookieJar:false` **不能**阻止已存在 CookieStore 被自动合并进请求头（`AnalyzeUrl.setCookie()` 总是 `CookieStore.getCookie(domain)` 并 merge），别用它绕频控。

### 8.4 双端实测

- Team：`check_source` 1/1；搜索 30 条→详情→目录 82→正文全链路；目录 317 章/4 页完整。
- E 版 WS 1126：首次提问 2.8s、后续 0.4s 搜索；详情→目录→正文全链路通过；本地自写 Worker 解 PBKDF2 挑战有效。
- 全站无登录/无发布页；WebView 只用于 403 挑战页，正文仍由 native 请求 + 页面自带解密函数本地解码，避免 WebView 自动化检测删正文。
