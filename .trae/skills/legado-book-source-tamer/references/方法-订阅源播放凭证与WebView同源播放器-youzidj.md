# 方法：订阅源「播放凭证 + WebView 同源播放器」全套（柚子短剧 youzidj.com 蓝本）

> 261201。适用：视频站把媒体地址藏在一个**需要访客身份 + 限时凭证**的接口后面，且媒体请求必须带 Cookie 的场景。
> 结论一句话：**ruleContent 返回整页 HTML，让它以文章 URL 为 baseUrl 载入（loadDataWithBaseURL）**，
> 页面内在同源里 `POST /api/account/bootstrap` → `POST /api/playback/{视频ID}` 拿流地址，再用 hls.js 播放。
> 同源 ⇒ Cookie（含 SameSite=Strict）与 Origin 头都由 WebView 自动带上，实测 `readyState=4 + frag + playing`。

---

## 1. 站点结构（youzidj.com）

| 项 | 结论 |
|---|---|
| 站点类型 | 自建 SSR（Cloudflare 前置），HTML 直出，无登录（访客账号） |
| 发现/分类 | `https://youzidj.com/dramas/`（24 条/页，`/dramas/page/N/`，末页无 `rel=next`） |
| 其它分类 | `/ai-adult/`、`/ai-face-swap/`、`/ai-adult/remix/`、`/tags/<slug>/`（同样 24 条/页 + rel=next） |
| 最热 | 只有 JS 排序，SSR 无 `?sort=popular`；改用 `GET /api/catalogue/browse?sort=popular&page=N&navigation=1`（返回 HTML 片段，越界 404 ⇒ 天然翻页终止） |
| 搜索 | `GET /search/?q=<key>`（SSR，24 条/页，`&page=N`，带 rel=next）；计数显示 "404 个作品结果" 是站点 bug，不影响 |
| 列表卡片 | `article.drama-card` → `a.home-drama-card-link[href]`、`p.drama-card-title`、`.drama-poster img[src]`、`.home-card-time`、`.home-card-episodes-long`、`.home-card-badge` |
| 详情页 | 剧集页 `/dramas/<slug>/`：`h1.series-title`、`meta[name=description]`、`meta[property=og:image]`、`a.series-episode-link[data-analytics-video][data-episode-number][data-paid]`（选集全量在 DOM）；单集规范地址是 `/dramas/<slug>/season-1/episode-N/`（旧 `season-1-episode-N` 会 301） |
| 播放接口 | `POST /api/playback/{videoId}?mode=mse\|native[&startup=1]`，body `{}`，需 **Cookie + Origin** |
| 媒体 | `/media/{videoId}/{版本}/…m3u8` + fMP4 分片；**必须 Cookie**，否则 403 `{"error":"播放凭证已过期，请重新开始播放"}` |

## 2. 三段式播放凭证（根因级）

```
① POST /api/account/bootstrap   body {}
   → Set-Cookie: eden_account=…（HttpOnly; Secure; SameSite=Strict; Max-Age=1y）
   → {"id":"…","guest":true}
   ⚠ 缺 Origin 头 → 403 {"error":"请求来源无效，请刷新页面后重试"}
   ⚠ 幂等：重复调用返回同一 id，可无脑先调

② POST /api/playback/{videoId}?mode=mse&startup=1   body {}
   → {"url":"/media/…/adaptive-cmaf-xxx.m3u8","expires_at":…,"startup":[{url,text}…]}
   ⚠ 只拿 Cookie 不调本接口 → 媒体永远 403（"播放凭证已过期"）
   ⚠ 402 = 该集付费未解锁

③ GET /media/…m3u8 + 分片（带 Cookie）
   → 200；凭证与 eden_account 绑定，过期要重新 ②
```

**实测矩阵**（curl）：无 Cookie→403；仅 bootstrap→403；bootstrap+playback→200；无 Origin→403。
镜像站（yzdju.cc / yzdju2.lol / yzdju1.lol…）同一套后端，换域后 ①②③ 全部照旧可用 ⇒ 线路池可行。

## 3. WebView 同源方案（真正能播的关键）

- `ruleContent` 用 `@js` 生成**整页 HTML**（不是 URL），RSS `type=0`（网页）。
- `ReadRssActivity` 走 `loadDataWithBaseURL(baseUrl = 文章链接, html)`（`ReadRssActivity.kt:410`，`loadWithBaseUrl` 默认 true）
  ⇒ 文档 origin = 文章所在域 ⇒ `fetch('/api/…')` 是**同源请求**：
  - Chrome 对同源 POST 也发 `Origin: https://站点`（接口正需要它）
  - `SameSite=Strict` Cookie 照常带上，且 `Set-Cookie` 能落地
  - hls.js 拉 m3u8/分片同样同源带 Cookie
- 页面骨架：`<video controls playsinline>` + 封面/提示层 + 选集网格 + 上一集/下一集 + 自动连播 + `hls.js`（`enableWorker:false`），失败回落原生 `<video src>`。
- `ruleDescription` **必须留空**，否则正文解析目标被替换成简介缓存（旧结论仍成立）。
- `cacheFirst=false`：m3u8 是短效凭证，缓存会放旧地址。
- **诊断钩子**：模板内置 `window.__DIAG.steps`（`hls_ready / grant_req / grant_res / play / manifest / frag / playing`）与 `window.__YZ.load(i)`，配合 App 内 `java.webView(html, url, 轮询JS)` 即可离线验收；结果形如
  `{"steps":["hls_ready=1","grant_req=1","grant_res=200","play=…m3u8","manifest","frag","playing"],"rs":4,"dur":331,"err":0}`。

## 4. 关键实测坑（本次新发现）

### 4.1 jsLib 里的函数拿不到 `source` / `java`（LT 共享 scope 实锤）
探针（`{{YZ_PROBE()}}` 放在 sortUrl 里）返回：
```
S=nosrc~J=ERR~C=ERR      # source 未定义、java.get 抛错、cache 未定义
typeof java === 'object' && String(java) === "JavaPackage.java"
```
⇒ jsLib 函数体里的 `java` 解析成 **Rhino 自带 `Packages.java`**，不是 JsExtensions。
**铁律：需要读源变量/网络的逻辑，一律写在规则的内联 JS 里；jsLib 只放纯函数与模板。**

### 4.2 `{{ }}` 内联能拿 `source`，拿不到 `java.get`
`AnalyzeUrl.evalJS` 绑定 `java=AnalyzeUrl`、`source=rssSource`、`key`、`page`：
- `{{source.get('yz_host')}}` ✅（AnalyzeUrl 有 source，且 source 是 BaseSource，有 get/put）
- `{{java.get('yz_host')}}` ❌（AnalyzeUrl 没有 1 参 get；JsExtensions 的 get 是 HTTP 双参）
- 但**规则 JS（ruleNextPage/ruleImage）里 `java.get('yz_host')` ✅**（那里 java=AnalyzeRule，有 get(key)）

### 4.3 Rhino：Java String 空串是 truthy！
`{{source.get('yz_host')||'https://youzidj.com'}}` 在变量为空时**不会回落**，URL 变成 `/dramas/`（靠 baseUrl 兜底才没炸）。
正解：先转成 JS 原生字符串再判断 —— `{{source.get('yz_host')+''||'https://youzidj.com'}}`。

### 4.4 线路切换：静态 sortUrl + `{{}}` 优于 `@js` sortUrl
- `@js`/`<js>` 形态的 sortUrl 结果会被 **ACache(MD5(sourceUrl+sortUrl))** 缓存，换线路后分类不跟着变，只能「刷新分类」或重存源。
- 静态文本 + `{{source.get(...)}}` **每次请求即时求值、不进缓存** ⇒ 切线路后返回列表**下拉刷新即生效**（实测：`yz_host=https://yzdju.cc` 时列表/下一页/封面/正文全在镜像域）。

### 4.5 `java.ajaxAll` 会因一个超时整体抛异常
发布页里常混入 `t.me` 等外链域名，任何一个 IPv6 超时都会让 `ajaxAll` 整体 `SocketTimeoutException`。
⇒ 线路探测改**串行** `java.ajax(url)`，先按域名家族排序（youzidj/yzdju 优先）再截断 8 个，单请求 ~1s，整体 ~10s，可接受。

### 4.6 翻页终止要靠站点信号
- SSR 分类/搜索：`a[rel=next]@href`（末页自然没有）
- browse 接口：自己算 `page+1`，但**当前页卡片数为 0 就返回空串**（越界 404 → 0 卡 ⇒ 停）。
- 两者在同一个 `ruleNextPage` 里用 `baseUrl` 是否含 `/api/catalogue/browse` 分流；`host` 从 `java.get('yz_host')` 现取。
- ★坑：RSS 的 `baseUrl`（=sortUrl）里**带着未展开的模板串**，拼接前必须先剥掉任意 `{{…}}` 前缀：
  `bs.replace(/^\{\{[\s\S]*?\}\}/, '')`（正则里写 `\{\{` 避免出现字面 `{{` 被引擎当内嵌规则切分）。
  否则镜像下 nextUrl 会变成 `https://镜像/{{source.get(...)}}/api/…page=2`（实测踩中）。

### 4.7 订阅源调试通道
- MCP **没有**订阅源工具（`save_source` 只处理书源）⇒ 用 LAN：LT `POST :1122/saveRssSources`、E `:1125/saveRssSources`，body 为**数组**。
- 列表/正文调试：WS `:1123`(LT) / `:1126`(E) 的 `/rssSourceDebug`，首帧 `{"tag":"<sourceUrl>","key":""}`；**key 被忽略**（要测分类就临时把该分类放 sortUrl 第一位，测完还原）。
- 播放器验收：MCP `eval_js` 里读 LAN 源 → `eval(jsLib)` → `eval(ruleContent)` 生成 HTML → `java.webView(html, 文章URL, 轮询__DIAG)`，一次调用即可拿到 manifest/frag/playing。

## 5. 关键代码骨架

```js
// ruleContent（@js）：详情页 HTML → 播放器页
var doc = Packages.org.jsoup.Jsoup.parse(h, u);
var as = doc.select('a.series-episode-link');
var eps = []; // {n,t,v,paid}
for (var i = 0; i < as.size(); i++) {
  var a = as.get(i), v = String(a.attr('data-analytics-video')); if (!v) continue;
  eps.push({ n: String(a.attr('data-episode-number')), t: a.select('span.series-episode-name').first().text(),
             v: v, paid: String(a.attr('data-paid')) === 'true' });
}
return YZ_build({ t: ti, d: de, c: cov, p: pathname, e: eps, h: origin });

// 页面内（同源）
function post(p){ return fetch(ABS(p), {method:'POST', credentials:'same-origin',
  headers:{'Content-Type':'application/json'}, body:'{}'})
  .then(r => r.text().then(t => ({s:r.status, j:JSON.parse(t||'null')}))); }
function boot(){ return post('/api/account/bootstrap'); }
function playUrl(vid){ var p='/api/playback/'+encodeURIComponent(vid)+'?mode=mse&startup=1';
  return post(p).then(r => (r.s===401||r.s===403) ? boot().then(()=>post(p)) : r); }
// 401/403 时先 bootstrap 再重试一次；402=付费；成功后 hls.loadSource(abs(url))
```

## 6. 交付检查清单

- [x] 列表：24 条、标题/封面/更新时间/链接正确（WS 日志逐字段）
- [x] 翻页：`rel=next` 与 browse `page+1` 两条链路都验证
- [x] 搜索：`/search/?q=姐` 24 条 + `&page=2` 正确（引擎内实测）
- [x] 正文：生成 11KB 播放器页、选集数正确（6/9/11 集三部实测）
- [x] 播放：`manifest + frag + playing，readyState=4，duration 与站点一致`
- [x] 镜像线路：`yzdju.cc / yzdju1.lol / yzdju2.lol / yzdju3.lol` 列表+播放全通
- [x] 登录面板：发布页取线（11 候选→5 条有效）、测速 ms 回填 ⚡、切换线路写变量 + Toast + `reLoginView(false)`
- [ ] E 版播放：E 无 MCP/无 evalJs 路由，只能由用户真机点开验证（列表/正文生成已用 E 的 WS 验过）
---

## 7. v1.2 追加：播放页「倍速」与「播放线路」按钮（含 preloadJs 的隐藏门槛）

### 7.1 在 RSS 正文 WebView 里拿到 `java` / `source`：**必须设置 preloadJs（非空）**
`ReadRssActivity.initJavascriptInterface()` 开头就是 `if (!viewModel.hasPreloadJs) return`，而 `hasPreloadJs = !preloadJs.isNullOrBlank()`；
`ReadRssViewModel.clHtml()` 也只有 `hasPreloadJs` 为真时才在 `<head>` 后插入 `JS_URL` 那个 `<script src>`，由 `shouldInterceptRequest` 返回 `JS_INJECTION + preloadJs`。
⇒ **preloadJs 留空 = 页面里没有 `java`/`source`/`cache`**。最小可用写法：
```js
try{ window.java=java; window.source=source; window.cache=cache; }catch(e){}
```
（`JS_INJECTION` 把随机名映射成 `const java/source/cache`，但都在它自己的 IIFE 里，必须由 preloadJs 挂到 window 才给页面用。）
拿到 `source` 后页面可以 `source.put('yz_host', h)` 直接改源变量（key 仍是 `v_<sourceUrl>_<key>`，与规则侧 `java.get` 读到的是同一个）。

### 7.2 倍速按钮（1x → 3x 循环）
`RATES=[1,1.25,1.5,2,2.5,3]`，点击 `rateIdx=(rateIdx+1)%len` → `v.playbackRate=rate` + 按钮文字 `1.5x`；
**每次换集都要重设**（hls.js 换源会重置播放速率）⇒ 在 `loadedmetadata`、`MANIFEST_PARSED`、`playing` 三处都 `applyRate()`。

### 7.3 线路按钮：只能「换线路重开该集」，不能就地换流
跨域 + Cookie 域隔离的硬边界：
- 媒体凭证 `eden_account` 是**按域**的 Cookie，页面 origin 固定为文章所在域；
- 换到镜像后，页面发起的跨域 `fetch` 拿不到对面域的 Cookie（`SameSite=Strict` + 无 ACAO 通配），hls.js 拉分片同样 403。
⇒ 就地切换流地址不可行。可行且体验够好的做法：
1. `source.put('yz_host', 新线路)`（预注入拿到 source 时）→ 后续新打开的作品走新线路；
2. 然后 `location.href = 新线路 + 剧集路径 + 'season-N/episode-M/'`（N/M 取自选集链接 href 里的 `season-(\d+)/episode-(\d+)`），
   用该线路的**站点自身播放器**播同一集（点返回可回到本播放器）。
线路池在 `ruleContent` 里从 `java.get('yz_lines')` 注入 `D.l`，同时页面运行期优先读 `source.get('yz_lines')`（面板刚取过也能立刻看到）；只有 1 条线路时按钮隐藏（`display:none`），符合「有播放路线才显示」。
---

## 8. v1.3：多季剧集（父页面不渲染选集）

**现象**：单季剧的 `/dramas/<slug>/` 直接渲染 `a.series-episode-link`；**多季剧的父页面只渲染「季列表」**（`data-drama-season-list` / `data-drama-season-row`，链接形如 `/dramas/<slug>/season-1/`、`season-2/`），页面上**一个 episode 链接都没有** ⇒ 只按 `a.series-episode-link` 抓会得到 0 集（播放器显示「未取到选集」）。

**站点事实**（有五个姐姐的我，numberOfSeasons=2 / numberOfEpisodes=19）：
- 父页面 JSON-LD `TVSeries.containsSeason[]` 给出 `seasonNumber` 与 `url`；DOM 里 `a[href*="/season-N/"]` 去重后同样是这 2 条。
- 每个季页 `/dramas/<slug>/season-N/` 才是真正的选集页：`a.series-episode-link[data-analytics-video][data-episode-number][href=.../season-N/episode-M/]`，整季全量在 DOM（range 面板 01—10 只是分组按钮）。本例 S1=10 集、S2=9 集。
- 集号**按季重置**（两季都有第 1 集），所以扁平化必须带 `s`（季号），否则 UI 出现重复的「第 1 集」。

**规则写法**（ruleContent 内）：
```js
collect(doc, '1');                       // 单季：父页面直接有选集
if (!eps.length) {                       // 多季：去季页逐季抓
  var seats = [];  // a[href*="/season-"] 去重 + 按季号排序
  for (...) seats.push({n: m[1], url: absx(href)});
  for (...) collect(Jsoup.parse(String(java.ajax(seats[i].url)), seats[i].url), seats[i].n);
}
```
`collect()` 里优先用 href 里的 `season-(\d+)/episode-(\d+)` 定季，兜底用传入的季号。

**播放器 UI**：
- `seasonList()` 从 eps 的 `s` 聚合；≥2 季才显示季 chips（`第 1 季（10）`），单季隐藏；
- 选集网格按 `curSeason` 过滤（`display:none`），点季 chip 把 `cur` 落到该季第一集并重绘；
- 标题栏多季时带前缀 `S2 · 第 1 集 · xxx`；
- 上下集/自动连播用**全局索引**（S1 最后一集的下一集就是 S2 第 1 集）；
- 换线路 `targetUrl()` 用 `ep.s` 拼 `.../season-<s>/episode-<n>/`（实测 `https://yzdju.cc/dramas/i-have-five-older-sisters/season-2/episode-1/`）。

