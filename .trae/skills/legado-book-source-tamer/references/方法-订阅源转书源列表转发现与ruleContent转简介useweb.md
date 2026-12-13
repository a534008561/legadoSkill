# 方法：订阅源→书源转写（列表转发现 + ruleContent 转简介 useweb）

> **蓝本**：🅴ExHentai 订阅源 v6.9 → 书源（261117 完成落库，debug_source 全链路绿）
> **难度**：★★★★（把订阅源的一整套画廊 HTML 构建器塞进书源简介 WebView）

## 一、转写映射表（订阅源字段 → 书源字段）

| RssSource | BookSource | 要点 |
|---|---|---|
| `sortUrl`（发现分类） | `exploreUrl` | 分类列表原样搬，翻页从订阅源 `ruleNextPage` 游标改造成 `{{page}}` 原生翻页 |
| `ruleArticles/ruleTitle/ruleLink/ruleImage/rulePubDate` | `ruleExplore` + `ruleSearch` | 列表规则两边通用（都是 `result` = 列表页 HTML，`@js:` 用 jsoup select） |
| `searchUrl` | `searchUrl` | 订阅源搜索 URL 直接复用（`{{key}}`/`{{page}}`） |
| `ruleContent`（正文自拼 HTML） | `ruleBookInfo.intro` 的 `<useweb>` | **核心**：998 行画廊 HTML 构建器整段迁移，外面包 useweb |
| `loginUrl/loginUi/header/loginCheckJs` | 同名字段 | **原样保留**，`bookSourceUrl` 与订阅源同 URL ⇒ CacheManager 变量共享 |
| — | `ruleToc`（单虚拟章节）+ `ruleContent.content`（说明） | 让书籍可打开，功能全在简介 |

## 二、三个必踩的坑（本次全部实测命中）

### 坑 1：目录获取失败 = `chapterList` 返回整体 JSON 字符串

```js
// ✗ 错误：返回 String → getElements 不认 → TocEmptyException「目录获取失败」
"@js:JSON.stringify([{name:'x',url:'y'}])"

// ✓ 正确：外层 JS 数组，每项一个 JSON 字符串
"@js:(function(){var out=[];out.push(String(JSON.stringify({name:'x',url:'y'})));return out;})()"
// 字段规则 chapterName='$.name' chapterUrl='$.url'
```

**源码根因**：`AnalyzeRule.getElements` 对 `@js:` 结果只处理 `List`/`Array`/`NativeArray`，
String 落到末尾 `return ArrayList()` → 空目录。`debug_source` 修复后 `列表大小:1`/`目录总数:1`。

### 坑 2：正文空 = 纯文字当选择器

```json
// ✗ 错误：纯文字被当选择器去正文页 HTML 匹配 → ContentEmptyException
"content": "请返回详情页查看"
// ✓ 正确：@js: 直接返回字符串
"content": "@js:'请返回详情页查看'+String.fromCharCode(10)+'图片都在简介面板'"
```

### 坑 3：useweb 包装只包了 happy path，4 处诊断早退变成裸 div

订阅源 `ruleContent` 常有 `return '<div>错误提示</div>'` 早退分支，必须最外层统一包：

```js
// intro_js 原式 = (function(){...;return h;})()
"@js:(function(){var _html=" + intro_js + ";return '<useweb>'+String(_html==null?'':_html)+'</useweb>';})()"
// ★不要再套一层无 return 的 IIFE：那会得到 undefined → 空 useweb
```

## 三、简介 WebView 的 java 桥能力边界（决定功能取舍）

`BookInfoActivity.showBookIntro` 构造 `WebJsExtensions(it, null, webView)` —— **activity=null**：

| 方法 | useweb 可用？ | 原因 |
|---|---|---|
| `java.ajax/get/post/connect` | ✅ | 基础网络，无 activity 依赖 |
| `java.openUrl` | ✅ | 用 appCtx.startActivity |
| `java.startBrowser/openVideoPlayer` | ❌ | activity 相关/无 @JavascriptInterface |
| `java.searchBook` / `java.open('sort'/'search')` | ❌ | `activityRef.get()?.let{}` activity 空 = 静默 no-op |
| Promise 化 `ajaxAwait/run/getStringAwait` | ✅ | `java.request` 分发走 coroutine |

**后果与对策**：订阅源靠 `shouldOverrideUrlLoading → java.open('sort')` 的站内 tag 搜索在 useweb 失效。
对策：给 `<a class=ehTag>` 加 `data-search`，点时用 `java.ajax(f_search URL)` 内联抓结果渲染进面板
的 `#xxxSearchBox`，点结果 `java.openUrl`（外部确认页）。这是"功能留在 useweb 内"的唯一可靠路径。

## 四、验证门禁（离线也能全绿）

1. **本地编译**：所有 `@js`/`<js>`/loginUi action 抽块，`qjs` 逐块 `new Function(code)` 编译。
2. **intro 语义 smoke**（qjs + stub java/source）：短页→`<useweb>...诊断div...`；
   合成画廊 HTML（带 `id="gdt"`/`#gn`/`#taglist`/`#gdd`，长度>500）→ title/tags/收藏UI/搜索UI/script/缩略图齐全。
3. **App debug_source 全链路**（本地替代不了）：看 `详情页→目录 列表大小:N→首章信息→正文页`。
   `列表大小:1` 但章节名空=坑1；`ContentEmptyException`=坑2。
4. **落库**：大源（>100KB）走 LAN `/saveBookSources`（body=数组），getBookSources 回读比对。

## 五、check_source 误报

`source_lint` 报 `G2 header 不是合法 JSON`——若 header 是 `<js>...</js>` 动态头（注入 proxy/Cookie），
是官方特性，属误报。

## 六、追加：正文也要显示图（复用 ruleContent 解析核心）

用户可能进一步要求「图显示在正文」（不只在简介 useweb）。做法：**正文规则 result 就是详情页 HTML**，
直接复用 `ruleContent` 的解析核心段输出 `<img>` 流：

```python
core_src = open('ruleContent.txt').read()
if core_src.startswith('@js:'): core_src = core_src[4:]   # ★必须剥 @js: 前缀
parse_core = core_src[:core_src.find('  // ---- 4. 拼装 HTML ----')]  # raw/thumbs/hdMap/RES 全就绪
img_assembly = r'''
  var imgs=[];for(var i=0;i<thumbs.length;i++){var u=hdMap[thumbs[i].link]||thumbs[i].thumb;
    if(u)imgs.push(String(u).replace(/https?:\/\/s\.exhentai\.org/gi,'https://ehgt.org'));}
  var out=[];for(var j=0;j<imgs.length;j++)out.push('<img src="'+esc(imgs[j])+'" alt="第'+(j+1)+'张">');
  return '🖼 共'+thumbs.length+'页'+String.fromCharCode(10)+out.join(String.fromCharCode(10));
'''
content_js = parse_core + img_assembly + '\n})()'   # ★parse_core 是未闭合 IIFE，此处一个 })() 收尾即可
```

**★★构造铁律**：嵌套复用他人 IIFE 片段时先确认闭合括号位置——未闭合片段直接续写 return +
尾部单个闭合；**误套外层 IIFE 会导致 `SyntaxError: unexpected token`**（本次踩过：
`var _r=(function(){ <未闭合IIFE> ... })();` 两个开始一个闭合）。
正文 img 流用 `esc()` 转义 URL，`s.exhentai.org→ehgt.org` 归一让公开图床无需 Cookie 即可显示。

## 七、正文图片尺寸/行数由登录按钮控制（img 的 URL 选项，非 HTML style）

用户要「正文一行一个大图往下排、看得清、像素由登录界面按钮控制」时，机制是：

**★正文 img 尺寸读 `src` 内嵌的 URL 选项 JSON，不是 `<img style=...>`**（TextChapterLayout.kt:490-535）：
```js
'<img src="' + url + ',{"style":"FULL"}" alt="第1张">'    // 撑满屏宽 = 一行一个大图往下排
'<img src="' + url + ',{"width":"50%"}" alt="第2张">'     // 半宽 = 一行两个
```
- `AppPattern.imgPattern` = `<img[^>]*src="([^"]*(?:"[^>]+\})?)"[^>]*>`，第二分支专门吃 src 里的 `{"..."}`；
  源码 `TextChapterLayout` 用 `paramPattern` 拆出 `,{...}`，读 `style`/`width`/`click` 三个键。
- `style:FULL` → `setTypeImage` 里 `width=visibleWidth`（撑满行宽，图片独占一行纵向排列）。
- `width:50%` → `imgWidth=visibleWidth*50/100`（两图并排）。
- ★拼 `{}`/`"` 用 `String.fromCharCode(123)/String.fromCharCode(34)` 生成，避免多层 JSON 转义吞引号。

**行数**：读登录面板「正文每行 N 图」按钮写的源变量 `ehCols`（'1' 大图 / '2' 紧凑）。
**像素**：读登录面板「分辨率」按钮写的 `ehRes`（0 省流 / 1 自动 / 2 高清 / 3 超清）：
- 省流 0 = 只用 250px 缩略图，不请求 `/s/` 页（图小但省流量）；
- 1/2/3 = 抓 `/s/{imgkey}/{gid}-{p}` 页的 `<img id=img src>` 大图，像素由账号 `xr` 决定
  （登录面板「⚙同步站点分辨率」POST /uconfig.php 写入 xr/ts）。

**补齐全部页高清**：订阅源 `ruleContent` 只抓首屏 `HD_MAX`(=RES.hd) 张，正文要全部看清须对剩余页
`runBatch(toPublic(link))` 表站优先 + 漏的 `runBatch(link,true)` 里站带 Cookie 补，`hdPick()` 取大图 src。

验证：qjs 合成画廊分别跑 cols=1/2，确认输出 `<img src="URL,{"style":"FULL"}">` / `,{"width":"50%"}`；
再用 AppPattern.imgPattern 正则抽 group1，确认 URL 与 `,{...}` 都能正确拆出。

## 八、正文图太大/太小/加载不出来的三因三治（261117 终版）

用户连环反馈「250px没铺满 / 780x加载不出来 / 简介不需要图」，根因与修法：

1. **简介去图**：订阅源 ruleContent 的 ehGrid 缩略图渲染段（从 `if(thumbs.length){h+='<div class="ehGrid">'` 到 `if(more.length...`）和 lazyCode 视口懒加载脚本要整段删掉；只保留信息/标签/收藏/搜索。CSS 里残留 `.ehGrid{}` 定义无害。

2. **大图加载不出来**：★★不要在正文规则里「补齐全部页高清」——对 20 页 gallery 发 20+ 次 `/s/` 请求（还分批 sleep）会让正文解析超时，用户看到「一直加载不出来」。只用解析核心已并发抓好的首屏 `HD_MAX=RES.hd` 张；要全部页清晰让用户选登录面板「超清」档 + 点「⚙同步站点分辨率」。

3. **铺满屏宽**：★最稳用书源级官方字段 `ruleContent.imageStyle:'FULL'`（所有正文 `<img>` 自动撑满可见宽、一行一个大图往下排），比 img 内嵌 `,{"style":"FULL"}` 可靠（后者嵌套双引号在多层 JSON 里易坏）。
   - 大图能加载：img URL 选项带 headers：`src="URL,{"headers":{"Referer":"https://exhentai.org/","Cookie":ck}}"`。
   - 一行两个：`optObj['width']='50%'`。
   - 行数 `ehCols`、像素 `ehRes` 仍读登录面板变量。

**源码铁律**：`BookHelp.fetchImage`→`AnalyzeUrl(src)` 会自动剥离 `,{...}` 选项（paramPattern=`\s*,\s*(?=\\{)`）并把 headers 合并进图片请求，所以 img 选项不污染 URL；`AppPattern.imgPattern` 第二分支 `(?:"[^>]+\})?` 专吃 src 内的 `{...}` 双引号；`TextChapterLayout.setTypeImage` 的 FULL 分支 `width=visibleWidth` 实现撑满。

## 九、★★img 选项双解析器冲突：headers 对象会毁掉 style/width（血泪）

用户报「省流250x没铺满 / 780x前6张大后面小」，根因是**同一 img src 选项被两个解析器消费**：

- `TextChapterLayout`（控制尺寸）用 `GSON.fromJsonObject<Map<String,String>>(img选项)` —— **只接受 value 为字符串**。
  一旦选项里混入 `headers:{...}`（对象），整个 map 解析失败=null ⇒ `style`/`width` 全丢 ⇒ **图不铺满**。
- `AnalyzeUrl`（控制图片 HTTP 请求）用 `GSON.fromJsonObject<UrlOption>` —— 能解析嵌套 headers，
  但 headers 其实**书源 header 字段已全局注入**（Cookie/Referer/代理），img 选项根本不需要带 headers。

**结论/铁律**：正文 img 选项只能放纯字符串键 `style`/`width`/`click`：
```
<img src="URL,{"style":"FULL"}">     // 一行一个大图铺满
<img src="URL,{"width":"50%"}">      // 一行两个
```
**绝不往 img 选项里塞 headers 对象**（会静默毁掉尺寸控制）。

**全部页大图**：解析核心只抓首屏 `HD_MAX=RES.hd`（省流0/自动6/高清15/超清25）。要后面也大图，
对剩余页 10 并发 `java.ajaxAll(tries,true)` 抓 `/s/`（去掉批间 sleep 保秒开，失败留缩略图兜底）；
hdMap 的键必须是**原始 `thumbs[].link`**，按响应 `StrResponse.url()` 反查原始 link + 本批索引兜底对齐
（ajaxAll 返回顺序不保证）。图片请求的 Cookie/Referer 由书源 header 注入，不用在 img 上带。

## 十、★★★图小真因=sprite 拼图重复（不是 style/headers/缓存）+ useweb java 桥延迟注入

### 图小：gt200 sprite 布局陷阱（261118 真机血泪，前5轮全错方向）

用户连环报「图小/780x后面小/250x没铺满」，我前5轮都在改 `style:FULL`/headers/缓存/LIMIT，全错。
**真机 HTTP 日志 + debug_source 真实 344 页画廊** 才定位到：

- E-Hentai gt200 布局：每分页 ~20 个 `<a href="/s/..."><div style="background:url(SPRITE) -Npx 0"></div></a>`，
  **整分页 20 格共用同一张 sprite 图**（如 `4336330-0.webp`），靠横向 `-0px/-200px/-400px` 偏移显示不同格。
- `parseThumbs` 把 sprite URL 当每格 `.thumb` ⇒ 344 格只有 18 个唯一 URL、每个重复 20 次 ⇒ **视觉上就是"同一张小图反复出现"**。
- ★★正解：正文绝不用 `.thumb`（sprite），对每个 `/s/` 链接用 `java.ajaxAll` 抓 `https://exhentai.org/s/{key}/{gid}-{n}`
  页，从 `<img id="img" src="...">` 取真正单图 URL（URL 自带 `xres=1280`/`800`，像素由账号 `xr` 决定）。
- 画质按钮**只控制像素**（登录面板「⚙同步站点分辨率」POST /uconfig.php 写 xr），**不控制张数**（我错加 LIMIT 12/24/60 要删）；
  行数只由 ehCols 控制；全部图 `style:FULL` 铺满屏宽。
- debug 实证：344/344 唯一真图、344 唯一 URL、全带 `{"style":"FULL"}`、xres{1280:314,800:15}。
- 代价：344 页抓 ~98 秒（15 并发×23 批），正文缓存后快；`/s/` URL 带 `keystamp` 短时效签名，过期重进刷新。
- 250x 是列表 sprite 缩略图尺寸，正文单图最小来自 `/s/`（xr=1 → 780x），"250x 放大铺满"实际是抓 `/s/` 真图 + FULL。

### 收藏夹"无 java 桥"：桥在 onPageStarted 才注入

官方版 `BookInfoActivity.CustomWebViewClient.onPageStarted` 才 `view.evaluateJavascript(jsStr)` 注入 `java/source/cache`
（jsStr=`getInjectionString`）；内嵌 `<script>` 在 HTML 解析阶段就执行 ⇒ 顶层 `var canAjax=(typeof java.ajax==='function')` 恒 false
⇒ 点击时 `call()` 永远返回 NOBRIDGE。★修法：改成 `function canAjaxNow(){return (typeof java!=='undefined'&&java!=null&&typeof java.ajax==='function');}`
在 `call()`/点击回调里**实时探测**，不在脚本顶层缓存。E 版即使真无桥也是点击时才提示。

## 十一、★★漫画书源加速正解：按站点缩略图分页拆章（每章20张）实现按章懒加载

用户要"正文图片用懒加载、先给前10/20张后面慢慢补"时，**正文规则做不到异步/部分返回**：
`BookContent.analyzeContent` 一次性求值 content 规则→一次性返回字符串→落盘，没有"先返回半段后台补"接口。
但漫画模式(`bookSourceType=2`)的 `ReadManga` 天然**按章**加载 `durChapterIndex±1`，
所以正解是**把目录拆成每章20张**：

- 站点 E-Hentai gt200：画廊 `?p=0`(首页)/`?p=1`/... 每页20个 `/s/` 链接，ptb 表给最大 `?p=N`。
- `ruleToc.chapterList` 用 @js 从详情页 ptb 抓 maxP，生成 maxP+1 章：
  首页 URL=画廊根，章节名「第 01-20 页」；第 p 章 URL=画廊根+`?p=p`，章节名「第 21-40 页」...
  ★铁律：返回 JS 数组、每项 `String(JSON.stringify({name,url}))`。
- `ruleContent`：章节 URL=`?p=N` ⇒ result 就是该页 HTML，parseThumbs 天然只解析该页20张。
  ★必须禁掉解析核心里"再抓全部分页"的 `more` 循环（否则又抓344页）:
  `parse_core` 里把 `var more=[];for(i=1;i<=maxP;...)more.push(...)` 替换成 `var more=[],bodies=[],i;`。
- 正文 img_assembly 只抓 take=thumbs.length(=20) 张 /s/ 大图，15并发约2秒。
- ★实测（344页画廊）：改前单章抓344张 40~98秒 ⇒ 改后18章、首章20张 **2秒**、翻章才抓下一批。
- 画质仍由登录面板 xr 决定（/s/ URL 自带 xres）；纯图片 URL 无 style 选项；阅读器原生铺满。

## 十二、发现列表加「我的收藏夹」入口（游标分页站点的务实处理）

用户要求在发现列表增加收藏夹、点击进入各收藏夹。做法：在 `exploreUrl` 的 @js 里：

```js
var fh = String(java.ajax(d + '/favorites.php,' + JSON.stringify({'User-Agent':UA,'Referer':d+'/'})) || '');
var fre = /<div class="fp"[^>]*favcat=(\d)[^>]*>([\s\S]*?)(?=<div class="fp"|id="favtable"|$)/g;
// 每段取 title="夹名" + font-weight:bold 计数 → out.push('📁 夹名(计数)::'+d+'/favorites.php?favcat=N&page={{page}}')
```

- 真机实证：favorites.php 返回 149874B、10 个夹（漫画57/HCG208/AI251/...），列表页 `table.itg` 50 行、`.glink` 50个
  ⇒ 现有 `ruleExplore.bookList`（`table.itg > tbody > tr:not(:has(th)), div.gl1t`）**直接命中**，字段规则零改动。
- ★E-Hentai 收藏夹分页只认 `next=GID` 游标链（`?page=2`/`?p=1`/`?next=0` 全部被忽略返回同一页）；
  `ExploreRule` 无 nextUrl 字段、发现列表翻页只有 `{{page}}`。故本实现入口先加载每夹第一页50个画廊，
  `{{page}}` 参数被站点忽略（深翻需后续用 URL 选项 js 维护游标链，代价是翻深页要递归抓前序页）。

## 十三、★★发现列表"全都只有一页"根因=E-Hentai 用 next=GID 游标，用 URL 选项 js 把 {{page}} 转游标

用户报发现列表翻页无效。真机对照实证：
- `?page=2` → GID 与首页**完全相同**（4337413/4337412/4337411）⇒ 站点根本不认页码
- `?next=4337388` → GID 不同（4337387/4337386）⇒ 这才是真翻页参数
- 分类页、收藏夹全站统一 `next=GID` 游标（`ExploreRule` 无 nextUrl 字段，发现列表只会传 `{{page}}`）⇒ 我原来所有发现项 URL 里的 `?page={{page}}` 全部失效。

**修法（真机验证通过）**：发现项 URL 包装成 `base + ',{"js":"<游标函数>"}'`。
`AnalyzeUrl.evalJS`(源码) 绑定 `java`(AnalyzeUrl自身有ajax) / `source` / `page`，URL 选项 js 在**每次请求前**执行并改写 URL：

```js
(function(){
  var B=<base>, K=<分类key>, P=page;
  if(P<=1) return B;                                  // page1=基础URL
  var arr = JSON.parse(source.get('ehNav_'+K)||'{}').a || [];  // 缓存 next 链
  var cur = arr.length ? B+(B.indexOf('?')>=0?'&':'?')+'next='+arr[arr.length-1] : B;
  while(arr.length<P-1){                              // 只补抓缺失的 next
    var n = /next=(\d+)/.exec(java.ajax(cur)); if(!n)break;
    arr.push(n[1]); cur=B+'?next='+n[1];
  }
  source.put('ehNav_'+K, JSON.stringify({b:B,a:arr}));// 缓存，翻深页只补1次
  return B+(B.indexOf('?')>=0?'&':'?')+'next='+arr[P-2];
})()
```

- 真机验证：page2→`?next=4337390`、page3→`?next=4337365`（用缓存只抓1次），链正确累积。
- 在 exploreUrl 末尾用 `navWrap(u,k)` 统一包装所有发现项（含收藏夹项），分组标题项(无{{page}})跳过。
- ★注意：URL 里已带 `?f_cats=xxx` 时用 `&` 拼接 next；`base` 由 `u.split('{{page}}')[0]` 去掉尾部 `?`/`&` 得到。

## 十四、★★★发现列表条目下方冒出 js 源码伪条目根因=exploreKinds() 文本路径用 `&&`/`\n` 切分——正解返回 JSON 数组

用户报发现列表每个条目下方显示一段游标 js 源码（`o.a)arr=o.a;}catch(e){}var cur=arr.length?...`）。
这不是渲染 bug，而是 `exploreKinds()` 解析路径踩坑。官方源码（`help/source/BookSourceExtensions.kt`）：

```kotlin
val ruleStr = when { exploreUrl.startsWith("@js:") -> evalJS(...).toString().trim() ... }
if (ruleStr.isJsonArray()) {
    GSON.fromJsonArray<ExploreKind>(ruleStr)         // ★JSON 数组分支：干净
} else {
    ruleStr.split("(&&|\n)+".toRegex()).forEach { kindStr ->
        val kindCfg = kindStr.split("::")
        kinds.add(ExploreKind(kindCfg.first(), kindCfg.getOrNull(1)))
    }
}
```

**根因**：`@js:` 若返回 `标题::URL\n...` 文本串，走 else 文本分支，分隔符是正则 `(&&|\n)+`。
我为了 URL 选项 js 在每项 URL 里塞了 `,{"js":"...if(o.b===B&&o.a)..."}`——
其中的 `&&`（逻辑与）被当成**条目分隔符**把每一项切成两半，后半段没有 `::`，
于是整段 js 源码被当成一条"标题=js源码、url=null"的伪条目渲染出来，正好出现在每个条目下方。

**判据指纹**：伪条目内容是 js 源码的连续片段，且切点正好在某个 `&&` 处 ⇒ 必是此坑。
同类雷区：`watchedQuery`/`favorites` 拼接里所有逻辑 `&&`、字符串里的裸 `\n` 都会踩。

**正解（本次采用，双保险）**：
① 主修——让 `exploreUrl` 的 `@js:` 直接 `return JSON.stringify(rows)`（数组元素 `{title, url}`），
   走源码 GSON 分支，**彻底绕开 `&&`/`\n`/`::` 所有文本分隔符**；字段只用 `title`/`url`（ExploreKind data class 字段）。
② 双保险——即便如此，仍把游标 js 里的 `&&` 改成嵌套 if（`if(o.b===B){if(o.a)...}`），
   防止将来某处又降级回文本路径时复发。

**JSON 分支的额外好处**：title/url 里可以安全包含 `::`、`&&`、`\n` 等任意字符，不再被切碎；
`kindCfg.getOrNull(1)` 的 `::` 截断问题一并消失。

**真机验证（eval_js 回读落库源）**：
```
n=24 | opts=23 | titleLeak=0 | raw&&inFields=0 | favs=10 | firstBase=https://exhentai.org/
```
- `n=24` = 13 分类 + 1 分组标题 + 10 收藏夹，全部齐全；
- `titleLeak=0` = 没有任何标题含 js 源码 ⇒ 伪条目根除；
- `raw&&inFields=0` = 双保险生效，字段里裸 `&&` 归零；
- `firstBase` 干净（`navWrap` 的 base 要 `.replace(/[?&]page=$/,'')` 剥掉 `?page=` 残留再拼 next）。

**配套小坑**：`u.split('{{page}}')[0]` 后是 `https://exhentai.org/?page=`（尾部是 `=` 不是 `?`/`&`），
原 `.replace(/[?&]$/,'')` 剥不掉 ⇒ page1 请求带空 `?page=`。修法：
`base = u.split('{{page}}')[0].replace(/[?&]page=$/,'').replace(/[?&]$/,'')`。

## 十五、★★★发现项 URL 选项 js 被 UI 内嵌 `<script>` 吞掉 `<`/`>`——js 源码里禁止出现这两个字符

上一节改成 JSON 数组返回后，用户点发现项仍报：
```
com.script.ScriptException: org.htmlunit.corejs.javascript.EvaluatorException: 在语句前面缺少 ";" (<script-22905>#1)
Source context: > 1: ... if(P=1)return B;... String(h).substring(i+5=0?'&':'?')... while(arr.lengthP-1)... B.indexOf('?')=0 ...
```

**根因**：Source context 显示 `if(P=1)`（原 `P<=1`）、`while(arr.lengthP-1)`（原 `<P-1`）、`B.indexOf('?')=0`（原 `>=0`）——
所有 `<`/`>` 字符连同中间代码段都不见了。这是发现项 URL 里的 `{"js":"..."}` 被 App 内嵌到 `<script>` 执行时，
HTML 解析器把 `<`/`>` 当标签起始符吞掉了（`<P-1){...B.indexOf('?')>=` 整段被当成标签丢弃）。
**`eval_js` 直接 eval exploreUrl 不走这条 UI 注入路径，所以之前的验证漏掉了**——必须用真机点击发现项才能暴露。

**判据指纹**：报 `EvaluatorException: 在语句前面缺少 ";"` 且 Source context 里 `<`/`>` 位置变成 `=` 或整段消失 ⇒ 必此坑。

**正解**：拼进 `ExploreKind.url` 选项的 js 函数体里，**一个 `<`/`>` 字符都不能有**，等价改写：
| 原写法 | 无 <> 写法 |
|---|---|
| `if(P<=1)return B` | `if(P===1)return B`（P 是正整数，<=1 等价 ===1） |
| `if(i<0)return ''` | `if(i===-1)return ''` |
| `B.indexOf('?')>=0` | `B.indexOf('?')!==-1` |
| `while(arr.length<P-1)` | `while(!arr[P-2])` |
| `if(arr.length<P-1)return B` | `if(!arr[P-2])return B` |

**验证（必须做）**：不能只 eval exploreUrl，要把 `arr[0].url` 里的 `{"js":...}` 字段抠出来，
检查 `js` 函数体里 `<`/`>`/`&&` 计数全为 0，再 mock page/source/java 跑一遍：
```
optStr_lt=0 gt=0 &&=0 | fn_lt=0 gt=0
p1=https://exhentai.org/ | p2=?next=4337403 | p3=?next=4337388 | cache a=[4337403,4337388]
```

## 十六、反向迁移：给订阅源 sortUrl 加收藏夹入口（与书源发现列表的区别）

用户要求把书源里已验证的「收藏夹入口」反向加回原订阅源的发现/分类列表（`sortUrl`）。
**订阅源与书源的翻页/分类机制不同，不能照搬**：

| 维度 | 书源 exploreUrl | 订阅源 sortUrl |
|---|---|---|
| 分类格式 | 需返回 JSON 数组（走 GSON 分支）否则被 `&&`/`\n` 切碎 | `标题::URL\n...` 文本，分类项被拆成订阅分类 |
| 翻页 | 无 nextUrl 字段，只能 URL 选项 js 把 `{{page}}` 转 `next=GID` | **有 `ruleNextPage`**，读页面 `#unext`/ptb 游标自动翻页 |
| 收藏夹 URL | 必须包 `,{"js":...}`，且 js 里禁止 `<`/`>`/`&&` | **直接用 `favorites.php?favcat=N`**，ruleNextPage 自动读 `#unext` 翻页 |

**正解（订阅源加收藏夹入口）**：在 `sortUrl` 返回 `out.join('\n')` 之前追加一段：
1. ajax `favorites.php` + 完整 Cookie/UA/Referer/可选 proxy（复用 ehCookie/ehIgneous/ehProxy 面板变量）；
2. 解析 `<div class="fp" ...favcat=N>`，段截到下一个 `.fp` 或 `#favtable` 为止；
   夹名取 `title="..."`，计数取 `font-weight:bold` 的 div；
3. **复用书源/正文面板同款 `ehFavCache`（格式 `{t,cats:[{n,name,cnt}]}`）30 分钟缓存**，命中零请求，防 favorites.php 频繁抓取触发 IP+频率风控（v6.8 血泪教训：开 3 画廊=3 次请求→banned 3.5h）；
4. `out.push('━━━━ 📁 我的收藏夹 ━━━━::'+d+'/favorites.php')` + 每夹 `📁 名(计数)::...favorites.php?favcat=N`；
5. 夹名 `replace(/::/g,' ').replace(/\n/g,' ')` 去掉 `::`/换行，防污染订阅分类分隔符。

**关键：订阅源不需要 URL 选项 js 游标**——`ruleNextPage` 已跟随站点 `#unext`，收藏夹页同样返回 `next=GID` 游标链接，直接交给它即可。因此不存在书源那套 `<`/`>` 被 `<script>` 吞、`&&` 被切碎的坑。

**落库流程**：`/getRssSource?url=<urlencoded>` 取 App live 快照为基准（不拿本地文件）→ 构建脚本只改 `sortUrl` 一个字段（assert diff==['sortUrl']）→ `/saveRssSources` body=数组 → 回读 diff=[] 确认。

**验证**：mock favorites.php（10 夹），跑真实 sortUrl 逻辑得 `favCount=10 | dblAmp=0 | titleLeak=0`，
10 个入口 `📁 漫画 (57)::https://exhentai.org/favorites.php?favcat=0` … `favcat=9` 全对，缓存正确写入。
成品 `/workspace/exhentai/exhentai_rss_v7_0.json`，构建脚本 `build_rss_v70.py`。
