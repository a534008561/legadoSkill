# 方法：西瓜短剧（hppsgagnf.cc 家族）订阅源 —— POST 分集取址、发布页 urls.push 根域、AES 封面与非连续剧集导航

> 261227 实战沉淀。站点：`https://sjtu.hppsgagnf.cc/`（本站 = 大学学子域 + `hppsgagnf.cc` 根域）
> 成品：`examples/西瓜短剧_sjtu.hppsgagnf.cc_订阅源.json`（type=0 自绘 HTML 播放器，LT/E 双版本兼容）
> 前置：`references/方法-黄果剧场新版HLS订阅源与线路切换.md`、`references/方法-视频站订阅源自绘hls播放器与线路面板.md`（同属 hg-* SSR 引擎家族，很多做法可直接复用）

---

## 一、站点档案（实测）

| 项 | 结论 |
|---|---|
| 引擎 | 与黄果短剧同族 SSR（`hg-*` class），但站点是 **西瓜短剧**（xigua），页面名「西瓜原创/AI成人短剧/AI成人漫剧/AI魔改」 |
| 列表/发现 | `/recommend`、`/newest`、`/updates`（`/{x}/` 页码模板，`{{page>1?...}}`）；`/ranks/{hot,recommend,potential}/` 单页 160 条（`/ranks/hot/page/2/` **404**） |
| 频道页 | `/ai-xiguayuanchuang/`、`/ai-duanju/`、`/ai-manju/`、`/ai-mogai/`，第 N 页 `/ai-duanju/N/`（39 页）；页面同时输出 4 个 tab 面板，**SSR HTML 含 80 个 `.hg-drama-card`**（激活 latest 面板 20 + 3 个 `<template data-panel-cards=...>` 各 20） |
| 频道 tab | latest=URL 分页（SSR）；hot/score/collect **只有 AJAX 接口**：`/api/videos/category/{slug}?sort=hot|score|collect&page=N&size=20`，返回 `data.items[]` + `data.pagination{page,pages,size,total}`（slug 支持 4 个频道） |
| 标签 | `/tags/` 标签索引（51 个 slug）；标签页 `/tag/{slug}/`，翻页 `/tag/{slug}/page/{N}/`（`page/1/` 也可） |
| 搜索 | 表单 `GET /search/?keyword=` → 302 到 `/search/{encodeURIComponent(kw)}/`；翻页 `/search/{kw}/{page}/`（`/1/` 可）；页面 rel=next；空关键词不支持；未发现单字硬限制，但**不要主动探测搜索频率** |
| 详情 | `/detail/{id}/`（有选集列表 `.hg-web-detail__episodes a[href*=/video/]` + 立即播放 `/video/{id}/`） |
| 播放页 | `/video/{id}/`（第 1 集）与 `/video/{id}/ep-{N}/`（N≥2，**都 200 且同模板**）；页面 `<script id="videoInitialData" type="application/json">` 有 id/ep/title/description/coverSrc/tags/`trackingEpisodes`；选集锚点 `a.hg-play__ep-item[data-ep-id]` |
| 播放接口 | **POST** `/api/videos/{id}/episodes/{ep}/playback`（body `{}`，`Content-Type: application/json`）。★`GET /api/videos/{id}/play` 与 `GET .../playback` 都会回 `{"status":0,"msg":"请使用 POST 分集播放取址接口"}`。响应 `data.streams.{main,hevc,preview}`（H264/HEVC m3u8；部分集 hevc 为空）|
| 鉴权/跨域 | 播放页/播放接口/m3u8/key/ts **全部 `Access-Control-Allow-Origin: *`**；m3u8 `#EXT-X-KEY:METHOD=AES-128` + 异域 `crypt.key?auth_key=`（tp2/tp5.bnghgs.cn），**无 Referer 也可播**；流地址是短时效签名（`auth_key=<ts>-164.0.web.<hash>`，约 30~60 分钟）|
| 封面 | 图床 `pic.bnghgs.cn` 全站 **AES-128-CBC/NoPadding**，key=`f5d965df75336270`、iv=`97b60394abc2fbe1`（与黄果家族同 key/iv）；封面 URL 的 `auth_key` 过期后**仍可直接取到同字节密文**（实测），`/api/edge/image` 可续签但书源不需要 |
| 登录 | **游客免登录**：搜索/列表/播放接口/取流全部可用；有账号系统但只是收藏/评论 |
| 发布页 | `https://xiguaduanju8.pages.dev/`（页面只引 `/publish.js?20240903`）；站内「回家的路」= `{当前线路}/go-home/`（列 备用地址 01/02/03 + 永久地址 + 中转页 + 永久发布页）；页面 footer 还带「官方地址/最新地址/最新入口/永久发布页」 |
| 域名池 | `publish.js`：`var urls=[]; urls.push(".hppsgagnf.cc"); urls.push(".hnejteoiya.cc"); urls.push(".spmxknhbj.cc")`；`var subdomains=[thu,pku,fdu,sjtu,zju,nju,xmu,sysu,whu,jlu,scu,ruc,bnu,nku,tju,sdu,hust,xjtu,hit]`（19 个）→ 57 组合；`newestEntryUrls=[zspsotstjw.cc, bxnpggsm.cc]`；`foreverUrls=[xiguaai.net, xiguadj.co]`；`otherUrls=[pages.dev, gitlab, github.io]`（不是内容线）|
| UA | 不设 UA（curl 默认）也能通，但按要求设浏览器 UA（header 固定）|

---

## 二、★四个可能踩到的坑

### 1. 发布页 `publish.js` 的根域是 `urls.push(".xxx")` 而不是 `var urls=[...]`

照抄黄果旧解析（只匹配 `var urls = [...]`）会得到 `roots=[]` → 只剩 7 条非线路 URL（entries/forever/other 全混进来）。
正确：既解析 `var urls=[...]`，也解析所有 `urls.push("xxx")`（取引号内容去掉点号）；
并且**只收 `newestEntryUrls` + `foreverUrls`**（`otherUrls` 里的 pages.dev/gitlab/github.io 是发布页不是线路，收进来切换必失败）。
**实测**：19 子域 × 3 根域 + 2 入口 + 2 永久 = **61 条线路**；当前线路（sjtu）置顶。

### 2. 子域数组注释里有 `Xi'an` 撇号，全局引号配对会吞掉最后一个 `hit`

`match(/['"][^'"]+['"]/g)` 遇到 `// Xi'an Jiaotong University` 的单撇号后会错位配对整个数组（丢 `hit` → 18 个子域）。**正解是逐行解析**：每行 trim 后若首字符是引号，就取到下一个同种引号为止，再校验 `/^[a-z0-9][a-z0-9-]{0,20}$/i`。

### 3. 频道页 HTML 有 80 张卡（4 tab 面板），必须限定 `.hg-card-grid.is-active`

`.hg-card-grid .hg-drama-card` 在 `/ai-duanju/` 会拿到激活面板 20 + 隐藏面板（空 div）+ 3 个 `<template>` 的卡；如果 jsoup 把 template 当普通 DOM，就变成 80 条重复/错位。规则用：
- `doc.select('.hg-card-grid.is-active .hg-drama-card')`（channel/tag 页）；
- 命中 0 时再退 `.hg-search-results .hg-drama-card, .hg-card-grid .hg-drama-card`（search / recommend / newest / updates 页）；
- 再命中 0 才走 `.hg-rank-item`（排行榜页，160 条，字段 `data-track-id` / `a.hg-rank-item__cover img[data-src]` / `.hg-rank-title a`）。
同时要做 element 去重（tag 页网格同时含 `is-active` 与无 `data-channel-panel`，两个选择器都可能命中）。

### 4. ★剧集号非连续（trackingEpisodes 缺号）

例：`/video/9483/` 的 `trackingEpisodes` 有 8 个键但最大 `data-ep-id=10`（缺 9/10）。播放器的「上一集/下一集/自动连播」不能写 `curEp±1`，必须按 `eps` 数组找相邻（`nextEpOf/prevEpOf`），否则会请求不存在的集数导致取址失败。

---

## 三、规则设计要点

- **ruleDescription 必须为空串**；ruleContent 输出自绘 HTML（type=0）。
- **文章链接**：列表卡只有 `/detail/{id}/`，直接合成 `/video/{id}/`（播放页），避免再多一次详情请求。
- **ruleArticles @js**：先判 JSON（首字符 `{`）→ `data.items`；否则 Jsoup 解析 HTML。**两种分支都归一化成同一套合成 `<div class="xg-it" data-t/data-l/data-i/data-p>` 的 Jsoup Element 列表返回**（用 `new Packages.java.util.ArrayList()` 装 `Element`，LT/E 都认）。
  - item link = `{origin}/video/{id}/`，image = 绝对 `data-src`（图床本身绝对）；
  - item meta（rulePubDate）拼 `更新至N集/全集 · 热播/西瓜原创/高分 · 首个 tag`，或排行页的 `4988 热度`。
  - origin 解析顺序：`redirectUrl` → `baseUrl`（模板过 `{{}}` 则为空串）→ `source` 主键。
- **ruleNextPage @js**：
  - JSON 分支读 `data.pagination.page < pages` → 返回 `baseUrl`（即带 `{{page}}` 的模板串，下一页请求会重求值），否则 `''`；
  - HTML 分支读 `<a rel="next" href>`，相对链接用 `redirectUrl/baseUrl` 补 origin；**排行榜没有 rel=next 自动停**（比写死 404 第二页更省请求）。
- **searchUrl @js**：4 秒本地最小间隔（`source.get('xgSearchTs')` + `Packages.java.lang.Thread.sleep`，无 `java.sleep`），返回 `{base}/search/{encodeURIComponent(key)}/{page}/`；`concurrentRate: 1/1200` 全局兜底。**没有主动探测搜索限频**。
- **sortUrl**：静态多行 + `{{XG_BASE(source,java)}}` 模板（不整段 @js，避免 ACache 缓存不随线路变）；共 ~40 行：推荐/最新/更新/3 榜单/4 频道（`{{page>1?page+'/':''}}`）/各频道 hot·score 走 JSON 接口（`?sort=...&page={{page}}&size=20`）/20 标签（`/tag/{slug}/page/{{page}}/`）。**行内不能出现 `&&`**（会与 sortSeparator 冲突）。
- **封面 coverDecodeJs**：实现同时兼容两种 result 形态（91porna 文档说真实订阅封面链是 `InputStream`，也有 `byte[]` 变体）：`typeof result.read === 'function'` → 读流；`typeof result.length === 'number'` → 直接当 byte[]；再 AES-CBC/NoPadding 解密 + 扫 PNG IEND / JPEG FFD9 尾用 `Packages.java.util.Arrays.copyOf` 截断。
- **登录/线路面板**（免登录站点，只有线路管理）：`loginUi` 用 `@js:` 动态行（`JSON.stringify(rows)`）——发布页输入框（默认 `https://xiguaduanju8.pages.dev/`，可填站内 `/go-home/`）+「🧭 一键获取线路」+「⏱ 测试延时」+「🔍 检查线路/登录状态」+「↺ 恢复默认」+ 每个线路一个按钮（`viewName: 'XG_L_siteBtn(j)'`，文案 **ms 在最前**：`123ms host ●`）+ 底部状态 label。所有 action 分阶段 Toast；按钮文字用 `java.reLoginView()` 重绘。
  - 状态全部用 `source.get/put`（`xgLine/xgLines/xgMs/xgPub/xgChk/xgSearchTs`），规则侧同一套 key 读取；
  - 测速探针 `GET {site}/robots.txt`，**必须读完整 body 判断含 `Disallow`**（只读前 200 字节会假阴性）；ms 用 `StrResponse.callTime()`；（261228 已提速：根域分组 + 短 callTimeout 探活，见 §八）
  - 失效线路（如永久地址 xiguadj.co 的 robots 无 Disallow、入口页 robots 404）会被标 `失败`，属预期（诚实标注，切换时仍会 Toast 提示）。
- **登录环境细节**：`action` 环境只有 `java`（SourceLoginJsExtensions）/`result`，**`source` 通常不存在** → 写 `XG_L_src()` 双通道（`typeof source` → `java.getSource()`）；`viewName` 环境是 `source.evalJS(loginUrl+"\n"+viewName)`，`source`/`java`(=BaseSource) 都绑了，但**不能发网络请求**。

---

## 四、播放器要点（自绘 HTML + hls.js）

- HLS 组件来源：`/static/web/js/lib/hls.js`（同源 1.4MB，实测全局 `Hls`）→ jsdelivr/unpkg/zstatic 兜底；封面 CryptoJS 来源：`/static/web/js/lib/crypto.js`（同源，全局 `CryptoJS`）。
- 取址：优先 `window.HGPOST`（`preloadJs` 里 `postAwait(url,'{}','{"Content-Type":"application/json","Accept":"application/json"}',12000)`，LT 版跨线路可走 OkHttp）；E 版无 preloadJs 字段 → 自动回落同源 XHR（**本站接口/流全 `ACAO:*`，同源 XHR 实测 200**）。
- **播放路线**：每次 playback 响应里 `streams.main`（H264）必有，`streams.hevc` 可能为空 → 动态渲染「线路1 · H264 / 线路2 · HEVC」；单条时隐藏整段。切路线/失败自动切换。
- **倍速**：1/1.25/1.5/2/2.5/3（最高 3x），localStorage 记忆（`xgSpeedIdx`）。
- **连续播放**：真 `<input type="checkbox">`（默认勾选，localStorage `xgAuto`）；`ended` 三分支——最后一集只提示、勾选则播相邻下一集、未勾选只提示。
- **季数切换（如有）**：标题匹配 `第N季` / `Season N` 才显示「季数切换」区；点「🔎 查找同系列其他季」才发一次站内搜索（`/search/{base}/1/`），结果严格前缀匹配（残段必须为空或纯季后缀），列表缓存 localStorage 6h；切季用同源 XHR 取 `/video/{id}/` + DOMParser 重解析 `videoInitialData` 与选集，重置 `id/eps/title/desc/tags` 后从第 1 集开始。
- **hls.js fatal 自愈**：先重取一次 playback（地址过期最常见）；仍失败且多路线则自动切下一条；`retries` 用 `start(ep, autoplay, isRetry)` 第三参控制，**不能在重试里无条件清零**（会无限重试）。
- 播放页 WebView baseUrl = 文章链接 origin → 同步 XHR/取流都同源。

---

## 五、双版本兼容清单（RssSource 字段差异）

**Legado-E 的 RssSource 没有**：`type`、`searchUrl`、`preloadJs`、`startHtml/startStyle/startJs`、`showWebLog`、`preload`、`cacheFirst`、`enableReadRecord`、`nextContentUrl`。
- 保存 E 端：Gson 忽略未知字段，不报错；**回读会少这些键**（属已知差异，非丢字段 Bug）。
- 实际影响：E 端搜索入口可能不可用（无 searchUrl）；无 preloadJs → 回退同源 XHR（本站 ACAO:*，实测可用）；type 缺省 0。
- 写 `source.get/put` 变量在两端都是同一套 `BaseSource.get/put`（`v_<key>_<k>`），与 `getVariable/setVariable`（`sourceVariable_`）是**两个独立存储**，混用会读不到。

---

## 六、验证链（本次全绿）

1. 本地：rule JS 用 `node --check`（去掉 `@js:` 前缀）；确认规则字段无 `{{`/`}}`；header 无 Accept-Encoding。
2. LT 1122 `/saveRssSources` + `/getRssSource` 回读逐字段 0 diff。
3. WS 1123 `rssSourceDebug`：默认首项 `recommend` → 列表 20、next=`/recommend/2/`；临时把目标 URL 放到 sortUrl 第一条逐个验：`ranks/hot`（20 条）、`/ai-duanju/`（20）、`/api/videos/category/ai-duanju?sort=hot...`（20，JSON）、`/tag/luanlun/page/1`（20）、`page/2`（20）、`/search/妈妈/1`（20 + next `/search/妈妈/2/`）、`/newest/2/`（20 + next `/newest/3/`）；正文 `[XG] player id=... ep=1/5 eps=5 len=27205`。
4. 真机 WebView 探针（临时书源 jsLib + `eval_js` + `java.webView(html, articleUrl, probe, false)`）：
   - DOM：`speeds=6, eps=5, checkbox=true, msg=点「▶ 播放」开始`；
   - 点播放后：`hls=true, ready=4, paused=false, t=0.33, dur=361, w=1922, h=1080, routes=2`；
   - 3x 倍速 + 切第 2 集：`rate=3, on=第2集, dur=285`；
   - 切线路2 HEVC：`onRoute=线路2 · HEVC, playing=true`；
   - 季数：标题「交换游戏第二季」→ 显示区块 + 「查找同系列」→ 点击搜索出 `[交换游戏, ● 交换游戏第二季]` → 切季→标题变「交换游戏」31 集。
   - 播放器内 `XMLHttpRequest` 同源 POST playback 与 GET m3u8 均 200。
5. 面板函数真机验证（临时书源 `source.evalJS(loginUrl+action, function(){})`）：`XG_L_fetchPub` → 61 条；`XG_L_testAll`（前 8 条）→ ms 写入并按 ms 排序、按钮 `56ms sjtu.hppsgagnf.cc ●`；`XG_L_check / switchSite / reset` 全 Toast 正常。
6. coverDecodeJs 离线单测：用 openssl 造 528B AES 密文 → `new Function('result','return '+code)` + `ByteArrayInputStream` → 输出 521B 且头 `ffd8ff`（FFD9 截尾正确）。

> 调试手法：`source.evalJS(js, function(){}` — Kotlin 的默认参数在 Rhino 不可省略，必须传第二个“空 lambda”实参；直接 `source.evalJS(js)` 报「找不到方法 evalJS(ConsString)」。
> WS debug 只测 `sortUrls().first()`；验证其它分类/搜索靠临时改第一行 sortUrl（保存前把 `lastUpdateTime` +1 并 sleep ~2s，连续快存偶发 `isSuccess:false`）。

---

## 七、产物

- `examples/西瓜短剧_sjtu.hppsgagnf.cc_订阅源.json`（约 68KB，sourceUrl `https://sjtu.hppsgagnf.cc/`）
- 本地成品：`/workspace/temp/sjtu/西瓜短剧_订阅源.json`；构建脚本：`/workspace/temp/sjtu/build/build.py`（jsLib/player/login 脚本均同目录）

---

## 八、261228 追加：测速「很久」根因与根域分组提速（61 条实测 ~7s）

**症状**：面板点「⏱ 测试延时」等很久。**根因**（旧 `XG_L_testAll`）：61 条 4 条一批 `ajaxAll(urls,true)`，批里只要有一台死主机整批抛异常 → 回退成**逐条** `java.connect(url,null,6000)`；本站 61 条里真内容线只有 `hppsgagnf.cc` 根域 19 条，`hnejteoiya.cc`/`spmxknhbj.cc` 两个根域共 38 条是黑洞（连接超时），再加 4 条发布页 → 38 条死线 ×（最长 6s + 限速等待）≈ 数分钟。

**实测域池真相（真机 eval 同结果）**：
- `https://thu.hppsgagnf.cc/robots.txt` 200 含 Disallow（40~700ms，sjtu 冷启 ~1.3s）；
- `thu.hnejteoiya.cc` / `thu.spmxknhbj.cc` 2500ms 返回 `java.io.InterruptedIOException: timeout`；
- `zspsotstjw.cc` / `bxnpggsm.cc` / `xiguadj.co` 根页标题都是「官方最新地址发布页 · 西瓜短剧」，`/newest` 404（xiguadj robots 200 但无 Disallow，另两个 robots 404）；`xiguaai.net` SSLHandshakeException。
- ⇒ **两段域名（host 只有两段）是「地址发布页」不是正文线路**：测速直接标「发布页」不探测，切换时拒绝并 Toast。

**新测速算法（`loginurl.js` 的 `XG_L_testAll`）**：
1. 按「根域 = host 后两段」分组（同根域子域同生共死，只探 1 条代表）；组序：当前线路根域 → 默认根域 → 发布页顺序；当前 host 提为组首代表；
2. 代表用 `java.connect(url + '/robots.txt', null, 2500)` —— **3 参 callTimeout 真能压连接超时**（实测 2506ms 返回；E 老版无 3 参则 catch 后降级 `connect(url,null)`）；代表失败整组直接标 `-1`；
3. 代表活着 → 其余成员 10 条一批 `java.ajaxAll(urls,true)`；**整批异常时只对该批逐条短超时探活（2.5s/条）**；`ajaxAll(urls,true)` 只有报「找不到方法」类 TypeError 才降级单参（旧 E），网络异常不二次整批；
4. 汇总排序：可用(ms 升序) → 未测 → 失败 → 发布页；写 `xgLines/xgMs`（`-2`=发布页、`-1`=失败）；总预算 `BUDGET=15000ms`，`ALIVE_CAP=24`（够多后其它组只探代表）；
5. 按钮文案：`123ms host ●` / `失败 host` / `发布页 host` / `未测 host`（ms 仍最前）。

**实测**：`XG_L_testAll` 61 条 **7.0~7.2s**（明细：代表 0.68s + 批 10 条 0.53s + 死根域代表 2.51s×2；结果 可用19 / 失败38 / 发布页4）；`fetchPub` 1.1~2s。旧版数分钟 → 7s。
**顺带**：`switchSite / check / fetchPub` 里裸 `java.ajax` 全换成 `XG_L_getBody / XG_L_probe1`（带 callTimeout），点到死线/发布页不再卡 15s（实测 check 死线 2.5s、切死线 3.6s、切发布页 1ms 拒绝）。
**附**：`source.concurrentRate=''` 在 Rhino 写不进去（读回原值，`setConcurrentRate` 不存在）→ 别想临时关限速；串行探针仍吃 `1/1200` 等待（最多 +1.2s/次），所以串行次数压到根域数级。
