# 方法 · Cloudflare 托管站做「订阅源」：type=0 铁律 + 可见浏览器过盾 + 自绘 HLS 播放器（SupJav supjav.com 实战）

> 适用：整站被 Cloudflare 托管（任何页面 403 /「请稍候…」）、视频地址要靠站点自己的中转域跳转、
> 想在订阅阅读页里自绘播放器（倍速/线路/连播/相关列表）的场景。
> 参考成品：`examples/SupJav_订阅源_supjav.com.json`；同族阅读：`方法-视频站订阅源自绘hls播放器与线路面板.md`

---

## 1. ★★铁律：自绘正文页必须 `type=0`

`ReadRss.readRss()`（源码）：

```kotlin
val type = rssArticle.type            // = RssSource.type
if (type == 0) { ReadRssActivity.start(...) ; return }
if (type == 2) { VideoPlayerActivity.start(sourceKey, record = rssArticle.link) ; return }
readNoHtml(...)                        // type==1 图片走 PhotoDialog
```

- `type=2` 会把**文章网页地址**当视频地址扔给内置 ExoPlayer ⇒ 症状：**点开只有一个播放器、转一下就停、`
  `看不到你写的页面、也没有任何页面元素**。
- `type=2` 只适合「ruleContent 直接产出纯 m3u8/mp4」的单集源。
- **自绘 HTML 播放器 = `type=0`**（本次就是踩了这个坑，排查了 3 轮才定位）。

---

## 2. Cloudflare managed challenge：只有「可见 WebView」能过

实测（同一出口 IP、同一时刻）：

| 通道 | 结果 |
|---|---|
| `java.ajax` / OkHttp | 403 `Just a moment…` |
| `java.get`（jsoup） | 403（jsoup 不吃 CookieJar 头） |
| `java.webView` / `webViewGetSource`（BackstageWebView，离屏） | 一直停在「请稍候…」，20s/34s 都超时（`js执行超时`） |
| `java.startBrowserAwait(url, 标题, true)`（**可见** WebViewActivity） | **23s 自动通过**，返回真页面 |

结论与做法：

1. 过盾只能用**可见**内置浏览器；WebViewActivity 靠 `evaluateJavascript("!!window._cf_chl_opt")` 判定挑战结束，
   通过后**自动 finish**，用户不需要点任何按钮（Turnstile 需要交互时用户才需要动一下）。
2. **UA 必须与引擎一致**：Legado 默认 `AppConfig.userAgent` 是桌面 Chrome（实测 `Windows NT 10.0 … Chrome/152`），
   而 WebView 引擎是 Android ⇒ Turnstile 指纹矛盾，永远不过。在**书源 header 里写 Android Chrome UA** 即可
   （`WebViewRequestConfig.toWebViewRequestConfig()` 优先取 header 里的 `User-Agent` 给 WebSettings）。
3. 过盾后 `cf_clearance` 落 CookieStore：**`java.ajax` 立刻可用（全站 200）**；但 `java.get/head/post` 仍 403。
   ⇒ 取「带盾域」的 HTML 一律 `java.ajax`；`java.get/head/post` 只用来打**无盾的第三方域**（中转/解析域）。
4. **`loginCheckJs` 不能主动弹浏览器**：它的 `java` 是 `AnalyzeUrl`（只有 getStrResponse/evalJS/put/get…），
   `source.evalJS` 里 `java` 又是 BaseSource 本身；两者都没有 `startBrowser*`。
   ⇒ 列表/正文**首次请求就 403 时没有任何钩子能自动过盾**，只能由登录面板按钮（action 的 `java` 是
   `SourceLoginJsExtensions`，继承 JsExtensions，有 `startBrowserAwait`）触发一次人工过盾。
   面板这样写（V1 静态数组，双版本通吃）：

   ```json
   [
     {"name":"说明（本面板仅用于过 Cloudflare 验证）","type":"text"},
     {"name":"🛡 通过 Cloudflare 验证","type":"button","action":"SJ_verify()"},
     {"name":"🔍 检查访问状态","type":"button","action":"SJ_check()",
      "viewName":"'🔍 检查访问状态：'+(source.get('sj_state')||'未检测')"}
   ]
   ```

   ```js
   function login () { return true; }
   function SJ_verify () {
       java.toast('正在打开验证页…');
       try {
           var r = java.startBrowserAwait('https://站点/zh/', '安全验证', true);
           var b = String(r.body());
           if (b.indexOf('_cf_chl_opt') >= 0 || b.indexOf('请稍候') >= 0) { source.put('sj_state','未通过'); }
           else { source.put('sj_state','已通过'); java.toast('验证成功'); }
       } catch (e) { source.put('sj_state','失败'); java.toast('验证失败：'+e); }
       try { java.reLoginView(false); } catch (e2) {}
   }
   function SJ_check () {
       var st = '异常';
       try {
           var b = String(java.ajax('https://站点/zh/'));
           st = (b.indexOf('class="post"') >= 0) ? '已通过'
              : ((b.indexOf('请稍候') >= 0 || b.indexOf('_cf_chl_opt') >= 0) ? '需验证' : '返回异常');
       } catch (e) { st = (String(e).indexOf('403') >= 0) ? '被拦截 403' : '请求失败'; }
       source.put('sj_state', st); java.toast('访问状态：' + st);
       try { java.reLoginView(false); } catch (e2) {}
   }
   ```

   `loginCheckJs` 只做**打标记**、不抛异常（E 版抛异常会把原始错误再抛一次，双版本安全）：

   ```js
   (function(){
     var c=0,b='';
     try{ c=result.code(); }catch(e){}
     try{ b=String(result.body()); }catch(e2){}
     var hit=(c===403)||b.indexOf('_cf_chl_opt')>=0||b.indexOf('请稍候')>=0||b.indexOf('Just a moment')>=0;
     try{ source.put('sj_need', hit?'1':'0'); }catch(e3){}
     return result;   // 必须原样返回 StrResponse
   })()
   ```

---

## 3. 正文页的 JS 桥：`__SJ_JAVA` 而不是 `window.java`

`ReadRssActivity` 仅在 `preloadJs` 非空时注入：`clHtml()` 往 `<head>` 插 `<script src=JS_URL>`，
`shouldInterceptRequest` 返回 `(() => { JS_INJECTION \n preloadJs })()`。

- `JS_INJECTION` 里有 `const java = window.$随机名;`（还有 source/cache + `getAwait/postAwait/...` Promise 包装）。
- **★不要写 `window.java = java`**：`java` 在 window 原型链上可能是个不可写的影子属性，
  赋值静默失败（实测：`'java' in window === true`、`getOwnPropertyDescriptor(window,'java') === none`、
  `typeof java === 'undefined'`）⇒ 页面白拿不到桥，报「页面未注入 java 桥」。

```js
// preloadJs
try { window.__SJ_JAVA = java; window.__SJ_SRC = source; } catch (e) {}
// 页面
var J = (window.__SJ_JAVA && typeof window.__SJ_JAVA.get === 'function') ? window.__SJ_JAVA
      : ((typeof java !== 'undefined' && java && typeof java.get === 'function') ? java : null);
```

### 3.1 两套环境的返回类型不同（照抄会炸）

| 调用 | 规则 JS / eval_js（AnalyzeRule / JsExtensions） | 正文 WebView 桥（WebJsExtensions） |
|---|---|---|
| `java.ajax(url)` | String | String |
| `java.get(url, hdr)` | jsoup `Response` → `.body()` / `.statusCode()` | **String（已经是 body）** |
| `java.head(url, hdr)` | jsoup `Response` → `.header('Location')` | **headers 的 JSON 字符串**（`GSON.toJson`） |
| `java.post(url, body, hdr)` | jsoup `Response` → `.body()` | **String（已经是 body）** |

桥的 `head` 连 `Location` 字段名大小写都不保证，取值要 `for (k in obj) if (k.toLowerCase()==='location')`。

---

## 4. 一次 HEAD 打通「中转短链」（本例 lk1.supremejav.com）

站点把播放地址藏在 `a.btn-server[data-link=<hex>]`，靠中转 PHP 解：

1. `GET https://lk1.中转域/supjav.php?l=<hex>&bg=` —— **必须带 `Referer: https://主站/…`**，
   否则 PHP 直接报 `Undefined array key "HTTP_REFERER"` 不给令牌。
2. 页内 `OLID` 与 `data-link` **完全相同** ⇒ 可直接 `data-link.split('').reverse().join('')`，
   省掉第 1 步：`HEAD .../supjav.php?c=<reversed>`（带 Referer）→ **302**，`Location: https://<embedHost>/e|embed/<code>`。
3. `POST https://<embedHost>/api/stream`，body `{"filecode":code,"device":"web","codecs":[]}`，
   头 `Content-Type: application/json` + `Origin: <embedHost>` + `Referer: <embedUrl>` → `{"streaming_url": ".../master.m3u8?token=…"}`。
   token 里带客户端 IP，**有效期 2400s**。

兜底顺序（多线路站点必备）：

```
api/stream → 页面 #botlink 直链（streamtape 系：`//streamtape.com/get_video?…`，补 https:）
           → 都不行就 iframe 内嵌站方 embed 页（放弃倍速，但能看）
```

**签名 40 分钟有效 ⇒ 播放地址必须在播放时实时取，绝不能写进 ruleContent 的缓存 HTML。**

---

## 5. 自动选线 + 倍速 + 连播 的实现要点

- `startAuto()`：按 `localStorage.sj_pref`（上次成功的线路名）→ 已知可用线路（如 VAS）→ 其余顺序逐个试，
  拿到 `streaming_url` 就 `playUrl()`；全部失败才用**第一个 iframe** 兜底。线路按钮点击走 `start(idx)` 强制指定。
- 倍速 `[0.75,1,1.25,1.5,1.75,2,2.5,3]`，在 `loadedmetadata` / `playing` / `MANIFEST_PARSED` 三处 `applyRate()`（hls 换源会重置）。
- 连播勾选在 `ended` 时取「相关/剧集列表」的下一条；上一集/下一集按钮走同一条链路（就地换片，不跳页）。
- 就地换片用桥 `java.ajax(文章URL)` 拉详情 → 解析 `data-link` 覆盖 `D.srv` → 重新 `start(0)`（**必须 `ajax` 不能 `get`**，见 §2.3）。

---

## 6. 迭代期最大的坑：正文被永久缓存

`ReadRssViewModel.loadContent()` 成功后把 HTML 写进 `rssArticle.description` 落库；下次直接读缓存，
`refresh()` 在 description 非空时直接 return。⇒ **改了模板，旧文章还是旧页面**（表现为「我明明加了诊断/修了 bug，用户看到的还是老样子」）。

迭代期的干净做法：**sourceUrl 加版本参数制造新 origin**，如 `https://site/zh/?dv=7`，每版 +1，收尾再改回干净地址
（origin 变了 ⇒ 所有文章重新解析）。别指望 UI 的「清除缓存」。

---

## 7. 页面 JS 零反斜杠

E 版 Rhino 对多层转义敏感，拼进 `<script>` 的正文里 **一个反斜杠都不要有**：

- 正则：`new RegExp('[^A-Za-z0-9]+','g')`（不用 `\d` `\s` `\/`）
- `</` 转义：`js.split('</').join('<' + String.fromCharCode(92) + '/')`
- 换行：直接写真实换行或用 `String.fromCharCode(10)`
- 构建脚本加断言：`assert chr(92) not in template`

---

## 8. 调试与验收

1. **LAN WS**（`:1123 /rssSourceDebug`，tag=sourceUrl）只看**第一条 sortUrl + 第一篇文章**，
   `notPrintState=[10,20,30,40]` 只过滤「正文 HTML 那一帧」，其余日志（列表大小/标题/日期/封面/链接/nextUrl）都能看到。
   要验证其它分类：临时把它挪到 sortUrl 第一行，测完还原。
2. **页面内诊断**：页面里 `cache.put('sjd', json)` + `localStorage.setItem('sjdiag', …)`，
   之后在 eval_js 里 `cache.get('sjd')` 就能读到；或让用户直接读屏（把诊断写进可见的一行 `<div id="dbg">`，定稿再删）。
3. **别用 `java.startBrowser(...)` 当测试台**：WebViewActivity 里没有 JS 桥（`localHtml` 分支注入的是随机名），
   页面里 `window.java` 也赋不上值，看到的「未注入 java 桥」是测试环境假象。
4. 交付前验收：列表/翻页/搜索 → 正文 → 播放（画面/声音）→ 倍速 → 切线路 → 连播 → 相关列表 → 面板过盾。

---

## 9. 附：本例 AV1 备注

4K 片源 `/api/stream` 无论传什么 `codecs` 都返回 `.../av1/master.m3u8`（480/720/1080 三档 av01）。
hls.js 能解析、能下分片；个别机型解码不了 ⇒ 靠线路切换/换片兜底，并在 sourceComment 里写明。

---

## 10. 列表被盾拦住时「主动弹出验证窗」的可行通道（261201 新解）

### 结论

`loginCheckJs` 里弹不了浏览器（它的 `java` 是 AnalyzeUrl），**但列表规则 `ruleArticles` 的 `@js` 里可以**：

```js
/* ruleArticles = @js: (function(){ ... })() */
if (isChallenge(html)) {
  try {
    // 关键点 1：source（RssSource）在规则 @js 里是有绑定的
    // 关键点 2：evalJS 有第二个默认参数，Rhino 反射只能匹配两参形式
    //           ⇒ 必须传一个 JS 函数占位，否则报「找不到方法 evalJS(string)」
    source.evalJS(
      "try{java.longToast('检测到 Cloudflare 验证，请在弹出的页面完成');" +
      "java.startBrowserAwait('https://site/zh/','站点安全验证',true);}catch(e){}",
      function(){}
    );
  } catch (e) {}
  try { html = String(java.ajax(baseUrl)); } catch (e) { html = ''; }  // 过盾后用 Cookie 重新拉本页
}
```

### 为什么成立（源码级）

| 位置 | 绑定的 `java` 是谁 | 有没有 `startBrowserAwait` |
|---|---|---|
| `loginCheckJs`（AnalyzeUrl.evalJS） | AnalyzeUrl | ❌ |
| 规则 `@js`（AnalyzeRule.evalJS，行 ~898） | **AnalyzeRule** | ❌（只有 `ajax`） |
| `source.evalJS(js, {})`（BaseSource.evalJS） | **BaseSource** | ✅ `startBrowserAwait / startBrowser / toast` |

- `BaseSource.evalJS(jsStr, bindingsConfig: ScriptBindings.() -> Unit = {})`：Kotlin 默认参在 Rhino 里**不生效**，
  单参调用报 `找不到方法 evalJS(string)`；**第二参传一个 JS 函数**即可被适配成 Kotlin Function1，实测通过（LT）。
- `SourceVerificationHelp.getVerificationResult()` 有 `check(!isMainThread)`，规则解析跑在 IO 线程，满足条件；
  它会 `LockSupport.parkNanos` 阻塞当前线程直到用户点完成/返回，因此列表加载会一直转圈 —— 正是想要的效果。
- `refetchAfterSuccess=true` 时框架内部用 `bookSourceDao.getBookSource(sourceOrigin)` 重取源码，
  **对 RssSource 取到 null**（源码坑）⇒ 返回体可能仍是挑战页，所以**必须再自己 `java.ajax(baseUrl)` 一次**。

### 检测函数绝不能用 `challenge-platform`

CF 会给**正常页面**也注入 `/cdn-cgi/challenge-platform/...` 脚本（实测正常首页 85KB 里就有），
用它判挑战会 100% 误判、每次刷新都弹浏览器。只认这些：

```js
s.indexOf('_cf_chl_opt') >= 0
|| s.indexOf('<title>Just a moment...</title>') >= 0
|| s.indexOf('正在进行安全验证') >= 0
|| (s.indexOf('请稍候') >= 0 && s.length < 20000)
```

### 兜底

`ruleArticles` 的 `@js` 必须**返回 JS 数组**（`arr.push(els.get(i))`）；
直接 return `Elements` 会被 `AnalyzeRule.getElements()` 的 `when` 丢掉（只认 List/Array/NativeArray）⇒ 列表恒为 0。

---

## 11. 自绘播放器：hls.js 跨域三条腿（hls → 原生 <video> → iframe）

### 症状

同一份 `playUrl`，VAS 线路能播、FST 线路「转一下就失败/一直转圈」。控制台 log 里是 `hlsErr:manifestLoadError`。

### 根因

`hls.js` 用 XHR/fetch 拉 m3u8 **受 CORS 约束**。实测同一批线路的头：

| 线路 | m3u8 主机 | `Access-Control-Allow-Origin` |
|---|---|---|
| VAS | `s8-s251300.s1q2105.com` | `*` ✅ |
| FST | `fc2stream.tv` | 无 ❌ |
| LUC | `*.tnmr.org` | 无 ❌ |

页面 baseUrl 是 `supjav.com`，跨源 + 无 ACAO ⇒ hls.js 拿不到清单，**必然失败**；而 `<video src="...m3u8">` 走的是媒体栈，**不吃 CORS**。

### 三级兜底（已在 SupJav 源落地）

```
playUrl(m3u8):
  hls.js（manifest/level/frag 各只重试 1 次，尽快拿到 fatal）
    ├─ MANIFEST_PARSED → 正常播（有倍速）
    ├─ 第一次 fatal NETWORK_ERROR → nativePlay(url)     // 原生 <video src=m3u8>
    └─ 第二次 fatal 或原生 6s 没进 playing → iframePlay(S.embed)  // 站方自己的播放页
```

要点：

1. `resolve()` 里把 embed 页地址存进 `S.embed`（`L.split('#')[0]`），切线路时先清空，供兜底用。
2. `nativePlay()` 起一个 6s 计时器，`playing` 事件里清掉；超时仍无画面就 iframe。
3. `video` 的 `error` 监听要**先判空 src**（`if(!v.getAttribute('src')) return;`），否则 `stopAll()` 清 src 会触发假 error 把用户踢进 iframe。
4. iframe 兜底前先确认站方 embed 页允许内嵌：`X-Frame-Options: null` 且 CSP 无 `frame-ancestors`（fc2stream / voe.sx / streamtape 都允许）。
5. 代价：iframe 线路**没有倍速**（跨源拿不到 `<video>`），UI 要提示「如需倍速请切其他线路」。

### 判据小结

- 报 `manifestLoadError`/`NETWORK_ERROR` 且换别的线路正常 ⇒ 十有八九是 CORS，不是 token 过期。
- 验证方法：`java.head(m3u8Url, {UA})` 看 `Access-Control-Allow-Origin` 有没有值。

---

## 12. 视频线路里的两个「假货」：广告流 与 JS 拼接真链（SupJav 实测）

### 12.1 FST(fc2stream) 解包出来的 m3u8 可能是**纯广告流**

`fc2stream.tv/e/<code>` 里 `jwplayer(...).setup({sources:[{file:'/stream/…/master.m3u8'}]})`，解包本身没问题，
但把该 m3u8 拉下来一看：

```
#EXTM3U … #EXT-X-STREAM-INF … index-f1-v1-a1.m3u8
→ 变体清单 226KB / 1026 个分片，host 全是 p16-ad-site-sign-sg.tiktokcdn.com（TikTok 广告图）
```

即站点对**非浏览器/过期 token** 返回一条「全是广告」的点播流（时长与正片一致，肉眼很难第一时间分辨，用户只会说「会弹出广告」）。
⇒ 解包后**必须验一遍内容**再交给播放器：

```js
var t1 = String(J.get(m3u8Url, H({Referer: embedUrl})));
var fl = 第一条非 # 行;
if (t1 含 #EXT-X-STREAM-INF && fl) 取变体文本;
if (文本含 'tiktokcdn' 或 'ad-site') ⇒ 判定广告线，直接跳过换线（不要 iframe 兜底，站方播放器同样是这条流）
```

### 12.2 ST(streamtape) 的真链是页面 JS **拼接**出来的

`streamtape.com/e/<id>` 页面里同时有 `#ideoolink` / `#botlink` / `#robotlink` 三个「链」，其中：
- HTML 里静态写的 token（`…&token=QpZvjIYzxyza`）是**诱饵**，HEAD 返回 text/html；
- `ideoolink` 被脚本故意写坏（`streamtape.cbm`）；
- **真链只有跑完页面脚本后 `#botlink` 的 innerHTML 才对**。

正解：用「假 document」把那段脚本跑一遍，读回 innerHTML，比正则抠字符串稳得多：

```js
var sp = ph.indexOf("getElementById('ideoolink')");
var s0 = ph.lastIndexOf('<script', sp), s1 = ph.indexOf('<' + '/script>', sp);
var scode = ph.substring(ph.indexOf('>', s0) + 1, s1);
var BB = {};
var document = { getElementById: function(id){
  return { set innerHTML(v){ BB[id] = v; }, get innerHTML(){ return BB[id] || ''; } };
}};
try { eval(scode); } catch (e) {}
var link = BB.botlink || BB.ideoolink;           // → //streamtape.com/get_video?id=…&token=…
```

拿到后 `HEAD` 拿 302 的 `Location`（`*.tapecontent.net/radosgw/…`，带 `Access-Control-Allow-Origin: *`），
交给原生 `<video>` 直接播 mp4 —— **这条线有倍速、无广告**，是同站最干净的一条。

### 12.3 经验：给线路打「坏线」标记，别再反复踩

页面里用 `localStorage` 存一份 `sj_bad` 服务器名数组：广告线/解析失败线 `markBad(name)`，
成功播放时 `unmarkBad(name)`；`order()` 里把 BAD 里的线路排到最后。这样用户第二次打开就直奔能用的那条。

---

## 13. 登录面板「点了完全没反应」的排查顺序（261201 实锤）

### 13.1 先用「纯 URL 动作」做二分（最有效）

`handleButtonClick` 的第一段是：

```kotlin
if (action.isAbsUrl()) { context?.openUrl(action!!) }   // ← 在 loginUrl 判空之前
else if (action != null) { val loginJS = loginUrl ?: return@launch; ... }
```

所以给按钮配一个 `"action": "https://site/"` 就能**完全绕过 JS**。
实测结果只有两种，直接定位：

| URL 按钮 | JS 按钮 | 结论 |
|---|---|---|
| 能打开 | 无反应 | 点击链路正常，问题在 JS（loginUrl 为空 / 脚本抛错 / 上下文被取消） |
| 也不动 | 也不动 | 面板本身没接上点击（换入口，别在脚本上耗） |

### 13.2 `loginUrl` 必须非空（源码级）

LT / E 的 `handleButtonClick` 都是 `val loginJS = loginUrl ?: return@launch` —— **loginUrl 空 ⇒ 静默 return**，连日志都没有。
`loginUrl = source.getLoginJs()`，而 `getLoginJs()` 对全空字符串返回 null。面板上空着 `loginUrl` 只写 `loginUi` 是**不会工作**的。

### 13.3 JS 动作的写法纪律

- 第一句先 Toast（`java.toast(...)`），用来证明「动作真的跑到了」；异常被 `runCatching` 吞掉只在日志里，用户侧看不到。
- 打开浏览器优先 `java.startBrowser(url, title)`（**非阻塞**，直接起 Activity，窗口会一直留着）；
  `java.startBrowserAwait` 会在 JS 里阻塞到用户返回（可能几十秒），**有触发 Rhino 脚本超时/取消的风险**。
- 兼容性：`java.longToast` / `java.startBrowser` 属于较新 API，老版本/某些分支可能没有；
  面板脚本里要么包 `try{}catch{}` 并提供 `java.toast` / `java.startBrowserAwait` 兜底，要么直接用老 API。
- 动作串建议写成 IIFE + 分级提示，例如：
  ```js
  (function(){function T(m){try{java.toast(m)}catch(e){}}
    T('① 收到点击，正在打开验证页…');
    try{ java.startBrowser('https://site/','验证'); T('② 已请求打开浏览器'); }
    catch(e){ T('打开失败：'+e); }
  })()
  ```
  这样能看到卡在第几步，而不是「全黑」。

### 13.4 共享 JS 上下文可能被「超时取消」

同一个源的 JS 共用一个 Rhino 作用域；一旦某次调用长时间阻塞被判超时取消，之后该源的 `java.*`（内部会 `rhinoContextOrNull.ensureActive()`）
会**持续抛 CancellationException**，表现仍是「所有 JS 按钮无反应、无提示」。
⇒ 排查时先**强行停止 App 进程再重开**，再看按钮是否恢复；恢复即说明是上下文被污染，不是脚本写错。
