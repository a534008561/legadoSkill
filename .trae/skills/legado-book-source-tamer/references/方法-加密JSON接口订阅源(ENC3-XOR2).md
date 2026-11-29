# 方法：加密 JSON 接口型订阅源（ENC3/XOR2 信封）与 RSS 规则机制

> 来源：261129 `78tdzj.com(KKAV)` 订阅源制作（视频/图集/小说三源），LT + E 双端 WS 全绿。
> 适用于「前端 SPA + 全部数据走 /api，响应体整包加密」的一类站点。

---

## 一、站点特征与识别

1. HTML 只是 SPA 壳（`<div id="app">`），正文数据全在 `/api/*`。
2. `runtime-config.js` 里常见 `apiBase: 'ENC2.xxxxxxxx.yyyyyyyy'` —— 连接口地址本身都是加密的。
3. 接口响应统一信封：

```json
{"enc":3,"alg":"XOR2","n":"<nonce>","d":"<base64url>"}
```

`enc:3` 是当前版本；`enc:1` 是 AES-GCM（需要 crypto.subtle，Legado 侧要另做）。先解 `runtime-config` 的 `ENC2` 判断能否落地。

## 二、ENC2 / ENC3 解密算法（XOR2）

```
seed = FNV1a_32( pass + "|" + n )        // UTF-8 字节
每 4 字节：seed = xorshift32(seed); r = seed
key_byte(i) = (r >>> (8*(i%4))) & 0xFF
plain(i) = data(i) ^ key_byte(i)
```

- `xorshift32`：`t ^= t<<13; t ^= t>>>17; t ^= t<<5`（每步 `>>>0`）
- `FNV1a`：`h=2166136261; h ^= byte; h = h*16777619 mod 2^32`
- `pass` 候选：站点默认 `"Mumu2026#"`（可在前端 bundle 里搜 `apiEncKey`），也支持 localStorage 覆盖 + SEAL1 包裹
- **ENC2 只有 `n`/`d` 两个字段**（用它解 apiBase）；ENC3 多一个 `enc` 标志

## 三、在 Legado 规则 JS 里实现（关键）

```js
// jsLib 里：jsLib 运行在共享作用域，看不到 java/source，必须由调用方显式传入
function TD_dec(java, raw) {
    var o = JSON.parse(String(raw).trim());
    if (o.enc !== 3) return o;                      // 明文原样返回
    var bytes = java.base64DecodeToByteArray(o.d, 11);  // 11 = URL_SAFE|NO_PADDING|NO_WRAP
    ...
    var txt = java.bytesToStr(java.strToBytes(s, 'ISO-8859-1'), 'UTF-8');
    return JSON.parse(txt);
}
```

**不要踩的坑**

| 坑 | 现象 | 正解 |
|---|---|---|
| 用 `java.io.ByteArrayOutputStream` | `TypeError: 无法读取 undefined 的属性 ByteArrayOutputStream`（`java` 是 JsExtensions 实例，不是 Java 包） | 用 `Packages.java.io...`，或干脆不用流：先把 XOR 字节拼成 0–255 字符串，`strToBytes(s,'ISO-8859-1')` 还原成 byte[]，再 `bytesToStr(bytes,'UTF-8')` |
| `Math.imul` | 部分 Rhino 版本没有 | 16 位拆分乘法 `mul32(a,b)=(((ah*b)&0xffff)*65536 + al*b)>>>0` |
| 用 `java.base64Decode(str)` | 返回 String，按 UTF-8 解码，二进制被破坏 | 必须 `base64DecodeToByteArray`，E 版同样可用（2 参重载存在） |
| 每字节字符串拼接 | 大响应（20KB+）慢 | 用数组 `push` 后 `join('')` |

## 四、RSS 规则结构（接口型）

```
sortUrl : 分类::{{TD_site(source)}}/api/xxx/list?page=1&pageSize=30&project=xs&tagid=26
          ↑ 静态条目 + {{}} 域名模板；不要用 @js 返回整串（ACache 缓存，换线路不生效）
ruleArticles @js : 解密 result → 拼 HTML → Jsoup.parse → select → 返回 ArrayList<Element>
ruleTitle/Link/Image/PubDate : @css:span.tdt@text  ← 必须带 @css:
ruleNextPage @js : 用接口 total/pageSize/page 推导下一页；空列表/拿不到 total 就停
ruleContent @js : type=2 返回纯播放 URL；type=0 返回整段 HTML
ruleDescription : 必须留空（非空时正文会被 description 替换）
```

### ★ Element content 必须写 `@css:` 前缀（261129 实测）

`ruleArticles` 返回 `Element` 列表后，字段规则若写裸 CSS（`span.tdt@text`）或旧式（`class.tdt@text` / `tag.span.0@text`）都会**静默返回空**（列表 30 条、标题全空）；改成 `@css:span.tdt@text` 立刻正常。
→ 判据：**列表有大小、字段全空** ⇒ 先怀疑缺 `@css:`，不是选择器写错。

### ★ 规则 JS 里不能出现字面量 `{{`

Legado 的 `AnalyzeUrl.replaceKeyPageJs()` 会对整条规则串做 `{{ }}` 内嵌规则替换，规则 JS 里写 `bu.indexOf('{{')` 会被从 `{{` 处切开，报 `字符串文字没有限制`（String literal not terminated）。
→ 用 `String.fromCharCode(123,123)` / `(125,125)` 构造。

### ★ 列表接口「钳制」超范围页 ⇒ 无限翻页

实测 `78tdzj` 电影列表 `page > 200` 时**永远返回第 200 页的数据**（`j.page` 也返回 200），而 `total` 仍报 126630（≈4222 页）⇒ 纯按 total 推导会无限重复。
守卫（内容级终止信号，符合「不写死页码上限」）：

```js
var rq = 当前请求页（从 baseUrl 抠 &page=N）;
if (j.page && rq && Number(j.page) < rq) return '';   // 返回页 < 请求页 ⇒ 已到站点上限
```

### ★ searchUrl 用 IIFE 返回整 URL 时，翻页拿不到关键字

`parseXML` 的 `setBaseUrl(sortUrl)` 拿的是**未展开的模板串**；若 searchUrl 是 `{{(function(){...return d+'...keyword='+encodeURIComponent(key)})()}}`，翻页时既无法拼接也无法 `eval`（规则环境没有 `key` 绑定）。
→ 模板求值时就 `source.put('tdKey', key)`，`ruleNextPage` 检测 `baseUrl.indexOf('keyword=')>=0` 后用 `tdKey` 重建下一页。

## 五、RSS 调试通道（LAN WebSocket）

- 端点：`ws://<ip>:<HTTP端口+1>/rssSourceDebug`
- 握手：`Sec-WebSocket-Protocol: legado, legado.token.<base64url(token)>` + 头 `x-legado-token`
- 首帧：`{"tag":"<sourceUrl>","key":"..."}`

**★ LT 当前版 `RssSourceDebugWebSocket.onMessage` 直接 `Debug.startDebug(this, source)`，完全忽略首帧里的 `key`**（`RssSourceDebugModel` 才有 key 分支）。
⇒ 调试永远跑「第一条 sortUrl + 第一篇正文」。要验证其它分类/分页/搜索：

1. 临时把目标分类/页码插到 sortUrl 第一行，跑完再还原（本次用 Python 脚本改→存→调试→还原）；
2. 或在 MCP `eval_js` 里做规则 harness（见下）。

**★ WS 会把空字符串消息当关闭**：内容页日志是 state=20 被过滤，解析异常可能推空串；客户端读到 `''` 不要立刻 break，否则会误判「无输出」。

## 六、eval_js 规则 harness（强烈推荐）

`eval_js` 里可以用 App 自己的网络 + 真实的已保存源做离线断言：

```js
var resp = java.get('http://127.0.0.1:1122/getRssSources', '{"x-legado-token":"<token>"}');
var src = JSON.parse(String(resp.body())).data.find(x => x.sourceUrl === '...');
var source = { get:k=>_st[k]||'', put:(k,v)=>{_st[k]=v} };   // mock
eval(src.jsLib);                                            // 载入真实 jsLib
var result = String(java.ajax(url));                         // 真实请求
var list = eval(src.ruleArticles.replace(/^@js:/, ''));      // 真实规则
list.size(); list.get(0).select('span.tdt').text();
```

登录面板同法：mock `source/java/result` → `eval(src.loginUrl)` → 逐个 `viewName` 求值 → 调用 `TD2_fetch()/TD2_test()`（`java` 用真实 JsExtensions 代理即可真测网络与延时）。

## 七、验收清单

- [ ] 列表：条数 / 标题 / 链接 / 封面URL / 时间
- [ ] 下一页：绝对地址、页码 +1、末页返回空
- [ ] 超范围页：钳制守卫生效（返回空而不是重复页）
- [ ] 正文：type=2 是纯 URL 且能 Range 请求；type=0 是完整 HTML
- [ ] 搜索：关键字编码、翻页、少结果时 next 为空
- [ ] 分类：带 tagid/categoryid 的第 2 页
- [ ] 线路面板：发布页解析 → 测速写 ms → 切换 → 检测 全流程 Toast
- [ ] LT(1122/1123) 与 E(1125/1126) 双端 WS 都跑通

---

## 八、单源三合一（视频/图集/小说）261129 追加

### 8.1 ★RSS 分类栏是静态的，@js sortUrl 会被缓存 ⇒ 切模式要「刷新分类」

实测（78tdzj）：`sortUrl = @js:...` 返回的条目列表被 `ACache("rssSortUrl")` 缓存，key 只与 `sourceUrl+sortUrl` 文本相关。
把模式变量从 '' 改成 '2' 后连跑 3 次 WS 调试，抓到的仍是旧分类（pageSize=3 不变）。

正确做法（261129 用户实测反馈后定稿）：
- `sortUrl` 写 `@js`，按源变量 `tdMode` 返回「视频 24 / 图集 5 / 小说 5」其中一组；
- 条目 URL 里用 `{{TD_site(source)}}` 模板（缓存的是文本，域名仍按每次请求求值，换线路照样生效）；
- 登录面板放三个模式按钮，只 `source.put('tdMode', ...)` + Toast 指引；
- 用户返回列表后点右上角 ⋮ →「**刷新分类**」（`menu_refresh_sort` → `clearSortCache` + `upFragments`），
  分类栏**原地重建**，不弹新页面。

**不要在登录面板里用 `java.open('sort', json)` 做切换**：它会 `RssSortActivity.start` 弹出一个新页面，
用户反馈「不是这样直接弹出」——面板切换必须是「改状态 + 原地刷新」的语义。
（`java.open('sort', json)` 本身可用，适合做「分类管理/预览」入口，不适合当模式切换。）

### 8.2 正文按链接分流（type=0 统一网页）

```
/page/movie/detail?id=  → 内嵌 <video> 播放页（mp4 优先；仅 m3u8 时引 hls.js）
/page/image/detail?id=  → 原图画廊（<img loading=lazy>，相对 pic/ 前缀补 tupath）
/page/novel/detail?id=  → 整篇排版 HTML
```

- 单源想同时承载视频，就必须放弃 type=2（视频播放器），改用 type=0 内嵌 `<video>`；
  mp4 要选 faststart（`ftyp`+`moov` 在前）且支持 Range 的直链，WebView 才能秒开与拖动。
- m3u8 只在没有 mp4 时使用：`<script src="https://cdn.jsdelivr.net/npm/hls.js@1.5.17/dist/hls.min.js">` + `Hls.isSupported()` 判断，失败给出提示文案；**不要依赖 WebView 原生 HLS**（canPlayType 假支持）。
- 规则 JS 里拼 `<script>` 必须写成 `'</' + 'script>'`，否则会提前闭合外层脚本。

### 8.3 面板「频道直达」：java.open('sort', json)（仅作分类预览，别当切换）

LT 的 `RssJsExtensions.open(name, url, title, origin)` 支持 `"sort"` 分支：
`java.open('sort', '{"分类名":"url",...}')` 会 `RssSortActivity.start(activity, json, sourceUrl)`，
即**用给定 JSON 作为分类列表**打开阅读页（每个 URL 仍走本源规则，URL 里的 `{{}}` 会被 AnalyzeUrl 求值）。
⇒ 适合做「分类预览/管理」入口（会新开一个页面）；**不要拿它当模式切换**（用户明确否决「直接弹出」）。E 版不一定有该方法，必须 `typeof java.open === 'function'` + try/catch。

### 8.4 统一 ruleArticles（三类共用一源）

同一份 @js 里按字段判别类型，再分别拼卡片：

```js
if (m.movieid != null) { /* 视频卡：Topic/smallpic/UpdateTime/formatted_timesize */ }
else if (m.picid != null) { /* 图集卡：title + picurl 里第一张图当封面 + N P */ }
else if (m.novelid != null) { /* 小说卡：title + #id */ }
```

图床前缀（tupath）要**懒加载**：只有遇到图集条目才去 `/api/config/ini` 取并缓存到 source 变量，避免视频列表多一次请求。

### 8.5 ★面板按钮「点了不刷新文字」：必须 `java.reLoginView(false)`

现象：登录面板里点「🧭 一键获取线路 / ⏱ 测速排序」后 Toast 正常、源变量也写进去了，
但**线路按钮文字还是「· 空位」**（不会带出新域名和 ms），看着像「静态的」。

源码级根因：`RssSortActivity` 的 `rowUiBuilder(..., deltaUp)` 在 `deltaUp = true` 时，
对已存在的行直接 `return@forEachIndexed` **跳过重建**，`viewName` 根本不会被重新求值。
`java.reLoginView()` 无参等价 `true`。

正解（本技能统一写法）：

```js
function TD2_re() {
    try { java.reLoginView(false); return; } catch (e) {}       // 整表重建 = 按钮文字会更新
    try { java.reLoginView(); return; } catch (e2) {}           // 老版本无参
    try { java.reLoginView(true); return; } catch (e3) {}
    TD2_toast('请关闭并重新打开本面板以刷新按钮文字');
}
```

- 凡是「按钮文字依赖源变量」（线路域名/ms、当前模式 ▶ 标记、线路状态）的面板，
  每次写变量后都要 `reLoginView(false)`。
- 只有「纯文本提示行」且不要求立刻变化时，`true` 才够（但没必要区分，直接一律 `false`）。
- 离线验证法：`eval_js` mock `java` 记录调用参数，断言最后一次是 `reLoginView(false)`；
  再用真实 `loginUrl` 跑 `TD2_fetch()`，之后求值 `TD2_lineBtn(0)` 应返回带 ms 的字符串。
