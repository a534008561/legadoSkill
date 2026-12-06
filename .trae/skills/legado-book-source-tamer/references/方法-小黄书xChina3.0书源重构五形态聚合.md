# 方法：小黄书 xChina 3.0 书源重构（小说/套图/自拍/视频/漫画 五形态聚合）

> 2601206 实战定案。旧源基于 `/fictions/*.html`、`/photos/album-*`、`/comics/kk-*` 路由，站点 2026-12 全面改版后**全部失效**；本方法按新站 xChina 3.0 从零重建，`check_source 1/1` + 五形态全链路 debug 全绿。
> 成品：`examples/小黄书_xchina.co_五形态聚合书源.json`

## 1. 站点新版路由（旧路由全废）

| 形态 | 列表 | 详情 | 阅读 |
|---|---|---|---|
| 小说 | `/fictions/new/{page}`、`/fiction-tag/{id}/{page}` | `/fiction/{id}`（**全量目录在 ol 里**） | `/fiction/{id}/{n}` |
| 短篇小说 | 同上 | `/fiction/{id}`（**无 ol，正文在详情页本身**） | 同详情 URL |
| 套图 | `/photos/new/{page}`、`/photos/tag/{slug}/{page}` | `/photo/{id}`（`data-total` 总页数） | `/photo/{id}/{n}`（n=1 无后缀） |
| 视频 | `/videos/new/{page}`、`/video-category/{x}`、`/video-tag/{t}` | `/video/{id}` | `#video-player@data-src` → `/hls/{id}/master.m3u8` |
| 自拍 | `/amateurs/{page}` | `/amateur/{id}`（单页全图） | 同详情 URL |
| 漫画 | litu100.xyz `/comics/{page}.html` | `/comic/id-{id}.html` | `/comic/id-{id}/{n}.html` |

**关键**：第 1 页 URL 无 `/1` 后缀（`/fictions/new/1` 会 301 到 `/fictions/new`），但 explore 的 `{{page}}` 从 1 开始 → 直接用 `{{page}}` 即可，靠 301 跟随。

## 2. ★最关键发现：`accept-language` 是 403 生死线

站点 CDN/WAF 对**缺失 `accept-language`** 的请求直接 403（CF "Just a moment..." 或 nginx "Access from your IP address has been denied."）。

实测矩阵：
- HTML 页：`UA+accept-language` → 200；`UA only` → 403；`UA+accept(image)` → 403
- 图片 img.xchina.io：`UA+accept(image/*)` → 200；`UA only` → 403
- 统一 header（UA + `accept: image/avif,...` + `accept-language: zh-CN,zh;q=0.9,en;q=0.8`）→ 页面、图片、m3u8、密钥全部 200

⇒ **书源 header 必须同时带 accept(image) 和 accept-language**，图片/视频由 Glide/ExoPlayer 经 AnalyzeUrl 自动继承该 header。

**IP 风控**：短时间高频请求（数十次/分钟）会触发分钟级全站 deny。调试时控制节奏（设 `concurrentRate: "800"`），被封后等十几分钟自然恢复，不要反复重试。

## 3. ★★Rhino 坑：Java String 空串是 truthy（再现）

书源字段 `@js` 里：
```js
var n = java.getString(...);  // 返回 Java String
if (!n) n = java.getString(别的选择器);  // ❌ 空 Java String 为 truthy，fallback 永不触发
```
**正解**：一律 `String(x || '')` 转成 Rhino 原生字符串再判断：
```js
var n = String(java.getString(...) || '');
if (!n) n = String(java.getString(...) || '');
```
本次症状：套图搜索 24 条全部「书名空 → 书籍总数 0」，小说搜索正常（小说首选命中无需 fallback）→ 典型「只有需要 fallback 的分支失效」指纹。

## 4. ★列表字段规则用 jsoup `result` 元素直取，别用 `@css:@href`

`bookList` 返回的是 `<a>` 元素，字段规则里的 `result` 就是该元素。直接：
```js
result.select('span.line-clamp-1').text()
String(result.attr('href') || '')
```
踩坑：`java.getString('@css:@href')` → jsoup `select('')` 抛 `ValidationException: String must not be empty`，整条搜索挂掉。

## 5. 小说短篇的目录兜底（复现 check_source「发现目录失效」）

新站短篇详情页**没有 ol 目录**，正文直接嵌在 `article[data-reader]` 里（109 个 p）。
`ruleToc.chapterList` 必须：
```js
var els = java.getElements('@css:ol > li > a');
if (els.size() > 0) { ...常规章节... }
else out.push({text:'正文', href: String(baseUrl)});  // 短篇兜底
```
否则 check_source 取发现页第一本（常为短篇）→ `TocEmptyException` → 误报「发现目录失效」。

## 6. 套图按页拆章（不写死页码上限）

`detail_photo` 的 `form[data-page-jump]@data-total` = 总页数（如 13）。目录生成 1..N 章，第 1 章 href = `/photo/{id}`（无 `/1`），第 p 章 = `/photo/{id}/{p}`。
正文 `[data-cols-grid] img@src`，**过滤 `upload.xchina.io/media/` 广告图**（每页 3 张，混在网格里）。
自拍同理但无分页（19P 一页）。

## 7. 视频 HLS

正文返回 master.m3u8 绝对 URL，`book.type=4` 原生播放器。master 里是相对 `index.m3u8?n=<签名>`，ExoPlayer 按 baseUrl 解析；index 含 AES-128 key `/hls/key/...` 与 cdn 分片，书源 header 自动继承。

## 8. 多形态 book.type 必须在 init 与 chapterList 两处都设

`WebBook.getBookInfo/getChapterList` 每次 `removeAllBookType()+addType(sourceType)` 冲掉；按 URL 分支：
- `/fiction/` → 8
- `/photo/`、`/amateur/`、`/comic/` → 64
- `/video/` → 4

## 9. 发现页 JSON 数组 + 线路面板

`exploreUrl` 用 `<js>` 返回 ExploreKind JSON 数组，分组标题用 `url:''`（LT 版 loadCategories 会过滤空 url，但发现页顶部横排仍显示）。
线路面板：`loginUi` 按钮 action 调用 `loginUrl` 定义的函数（按钮 action 环境无 source/java，必须经 loginUrl 桥接）；`loginUrl` 非空否则登录界面不显示。含：发布页输入框→取线路→测速自动选最快→各域名切换按钮，全部带 Toast。

## 10. 调试纪律

- MCP `debug_source` 的 `key`：关键词=搜索；绝对 URL=详情+目录+正文全链路；`::URL`=发现页；不能混用。
- 站点 IP 风控期间所有请求都 deny，不要误判为规则失效；停几分钟后单点复测。
- `check_source` 的发现校验会取发现页第一本做完整链路校验，短篇无目录兜底必须做。

## 11. 验证清单（本次全绿）

| 项 | 结果 |
|---|---|
| check_source | 1/1 通过 |
| 小说搜索/详情/目录/正文（长篇 691 章） | ✓ |
| 短篇小说（无 ol 兜底） | ✓ |
| 套图搜索/详情/13页拆章/21图去广告 | ✓ |
| 视频搜索/详情/HLS直链 | ✓ |
| 漫画详情/123章/194图 | ✓ |
| 自拍详情/19图 | ✓ |


## 12. 登录面板三连坑（右上角勾 / 发布页取线 / 类型联动）

1. **右上角勾必须定义 `login()`**：`loginUrl` 中没有同名函数时点勾直接报 `Function login not implements!!!`。最小实现：`function login(){ XC_showType(); return; }`。
2. **发布页取线路不能用 `java.ajax(url, headerString)`**：登录/action/eval 环境实测报“找不到方法 BookSource.ajax(String,string)”。正确写法：`java.get(pub, headers).body()`。
3. **`source.getLoginInfoMap()` 输入框空值是 Java String 空串（truthy）**：`info[key] || 默认发布页` 不会回退，最终变成 `https://` 导致“打开发布页，网址失败”。正解：
   ```js
   var pub='';
   try { pub = String(info['① 粘贴发布页网址后点此取线路'] || ''); } catch(e){}
   pub = String(pub || '').trim();
   if (!pub) pub = 'https://xiaohuangshu.me';
   ```
   同理 `source.get('xcLine') || ''` 也要先 `String(...)`，否则线路回退失效。

## 13. 登录页面切换类型 → 搜索与发现页联动

- `XC_setType(t)` 写入 `source.setVariable(JSON.stringify({searchType:t,...}))`，`searchUrl` 通过 `@js` 读 `d.searchType` 切 `/search?...&type=fiction|photo|video` 或 litu100。
- **发现页缓存坑**：`exploreKinds` 按 `md5(bookSourceUrl+exploreUrl)` 永久缓存结果，LT 版 Java 桥没有 `clearExploreKindsCache`，单靠 `java.refreshExplore()` 只重绘 UI 不重算分类；实测 `source.refreshExplore()` 在 eval/登录环境可调用（源码内部清缓存），所以类型按钮里同时调用 `source.refreshExplore(); java.refreshExplore(); java.reLoginView(false);`。
- `exploreUrl` 顶部读 `d.searchType`，用 `want(x){ return !t || t===x || (t==='套图'&&x==='自拍') }` 包裹分组；验证输出：小说 27 项、套图（含业余自拍）117 项、漫画 9 项、视频 78 项、未选类型 231 项。
- 分类必须按网页 `/categories`、`/categories?type=photo`、`/categories?type=fiction` 全量硬编码，不写死页码上限，分类 URL 一律 `{{page}}`。

## 14. 小说新形态：图文小说（漫画版小说）正文兜底

`/fiction-tag/998`（漫画小说）里的小说章节正文是 `<p><img src=...></p>`，`p.text()` 为空，旧规则报 `ContentEmptyException`。
正解：在小说分支里同时收文字段与图片，且 `pushImg` 必须支持传入目标数组——否则图片被 push 进 `out` 后又被 `out = arr` 覆盖，仍然空：
```js
function pushImg(src, dest){
  var box = dest || out;
  ...
  box.push('<img src=' + Q + src + Q + '>');
}
...
if (imgsInP.size()>0) { for (...) pushImg(img.attr('src'), arr); continue; }
...
out = arr;
```
过滤 `upload.xchina.io/media/` 广告图保留。

## 15. 详情页字段收敛

- 视频详情 `kind` 不要写 `main span@text`（会把推荐/评论时长全部串成几 KB）；用 `dl dd a@text` + `h1 span@text` + `h1 + div span@text`。
- 套图作者 `a[href^="/model/"]@text` 会混入“查看模特全部作品”，先 `String(...).split(/[\r\n]+/)` 取第一行。


## 16. 线路按钮动态回填（发布页线路 + 测速 ms）

用户反馈“从发布页取到线路后没有自动写入路线按钮，测速后的 ms 也没写入按钮”。V1 静态 `loginUi` 的行数组不会自己变，但有两条可用通道：

1. **V1 动态 `loginUi` = `<js>函数()</js>`**：可整表重建，但 E 版兼容性差。
2. **V1 静态数组 + `viewName` JS 表达式（本次采用）**：`viewName` 在 `SourceLoginDialog.rowUiBuilder` 里走 `evalUiJs(viewName)`，每次渲染重新求值；配合 `java.reLoginView(false)` 整表重建即可刷新按钮文字。注意 `deltaUp=true/无参` 会跳过已存在行，**必须 false**。

落地配方：

- `XC_writeVar(d)` 除 `source.setVariable` 外，把 `d.lines[i]`/`d.lineMs[i].ms` 分别写入 `xcL0..xcL11`、`xcS0..xcS11`，并写 `xcBest`（按 **最小 ms** 选，不要取第一个成功线路）。
- 登录面板放 12 个固定的线路按钮位：`viewName:"XC_lineLabel(i)"`、`action:"XC_useLineIdx(i)"`。`XC_lineLabel(i)` 只读源变量，返回 `⚡/▶ 序号. 域名 · 1446ms`，无线路返回 `— N`。
- `XC_fetchPub()` 写 `d.lines` 后 `XC_writeVar(d)` + `java.reLoginView(false)`；`XC_testAll()` 写 `d.lineMs/d.line` 后同样刷新。
- `XC_useLineIdx(i)` 从 `xcL{i}` 取真 URL 再调 `XC_useLine`，避免把 URL 写死在 action 里。

实测：发布页取回 3 条线路 → `xcL0=https://xchina01.com` 等，按钮文字 `▶ 1. xchina01.com`；测速后 `xcS` 写入 `1446ms/1006ms/失败`，按钮显示 `⚡ 2. xchina.co · 1006ms`。


## 17. 套图附带视频：简介按钮调阅读内置播放器

xChina 套图详情页若带视频，HTML 里有 HTML 转义的 JSON：
```html
<div data-inline-videos="[{&quot;src&quot;:&quot;https://.../00001.mp4&quot;,&quot;poster&quot;:&quot;https://...webp&quot;}]">
```
`ruleBookInfo.intro` 的 `<js>` 里 `result` 是详情页 HTML 字符串，用 `data-inline-videos="([^"]*)"` 取属性 → `&quot;/&#039;/&amp;` 还原 → `JSON.parse` 得到 `{src,poster}` 数组。

**用户要的是调起 Legado 内置播放器，不是在简介里内嵌 `<video>` 播放**。因此最终方案是 `<usehtml>`，输出 `<usehtml>` + HTML + 单个 `<` 结尾（不是 `</usehtml>`）。`<usehtml>` 的 @onclick 运行在完整 JsExtensions 环境（有 activity），`java.openVideoPlayer()` 可靠；`<useweb>` 的 java 桥在 `onPageStarted` 才注入且 activity 可能为空，不适合这里。

★★按钮格式铁律（源码 `TextViewTagHandler.kt`）：`@onclick:` **必须写在 `<button>` 的文本内容里**，不是 HTML 属性！源码在关闭标签时取 `output.substring(start, end)` 再 `split("@onclick:", limit=2)`：`parts[0]` 变成按钮显示名，`parts[1]` 变成点击要 eval 的 JS。属性写法 `<button @onclick:JS>▶ 视频</button>` 会让 buttonText 里没有 `@onclick:`，parts.size!=2 ⇒ 按钮渲染出来但完全不可点。正确写法：
```html
<button>▶ 视频 1@onclick:java.openVideoPlayer('MP4','标题 视频1')</button>
```

踩坑：把 `<js>` 前缀误丢后，Legado 把 intro 当 CSS 规则解析，报 `后未平衡`/`String must not be empty`；所有 intro 规则必须以 `<js>` 开头、`</js>` 结尾。

按钮数量严格等于 JSON 视频数组长度；实测 1V 出 1 个按钮，6V 出 6 个按钮。无视频时简介回退普通纯文本，不套 usehtml。

## 18. 套图正文广告图/推荐图清理

`div[data-cols-grid] img` 里混两类噪声：
1. `https://upload.xchina.io/media/*.webp` 广告图（旧规则已过滤）；
2. 相关推荐的图片，形如 `https://img.xchina.io/photos/其他ID/00001_600x0.webp`，也在同一个 grid 里。

正解：在当前套图页 URL 上 `baseUrl.match(/\/photo\/([a-z0-9]+)/i)` 取当前相册 ID，`pushImg(src, dest, pid)` 里要求 `src.indexOf('/'+pid+'/') >= 0` 才保留；`photos` 与 `photos2` 路径都天然包含 `/{id}/`。实测 1V 套图从 29 个 img 降到 24 张正片，6V 套图 `photos2` 路径也只保留本相册 24 张，广告与推荐图全清。


## 19. 视频分类“全打开同一个视频”的防御性修复

排查证据：视频分类页 23 个 `<a>` 的 href 与标题/封面都不同；随机两个详情 URL 的正文分别是 `/hls/id1/master.m3u8` 与 `/hls/id2/master.m3u8`，规则侧没有写死。症状更像 Legado 侧把相对 `/video/id` 或多个视频的“同名同章”缓存/去重到了同一条。

两处加固：
1. `bookUrl` 规则把相对 href 直接拼成绝对 URL（`https://xchina.co/video/...`），不依赖 AnalyzeUrl 的相对解析上下文。
2. 视频单章 href 追加唯一查询参数：`/video/{id}?v={id}`；章节名仍是“视频”，但章节 URL 全局唯一，避免同名章节被缓存/去重误合并。`ruleContent` 仍按 baseUrl 抓详情并取 `#video-player@data-src`，query 不影响站点页面。

实测目录首章链接：`https://xchina.co/video/6b149b23b437c?v=6b149b23b437c`，正文仍是该视频自己的 HLS。


## 20. 套图视频按钮最终改用外置播放器，彻底隔离视频分类内置播放器

用户反复反馈：只要点过套图简介里的视频按钮，之后视频分类打开任何视频都播那个套图视频，即使三参 `java.openVideoPlayer(url,title,false)` 禁止悬浮窗后仍串播。说明 Legado 内置 `VideoPlay` 全局状态在这次交互里不可靠（两参还默认悬浮 `VideoPlayService`，三参虽走 `VideoPlayerActivity` 但状态仍可能残留）。

最终决策：**套图附带视频改用外置播放器，视频分类书籍继续用内置播放器**，两条播放链路彻底隔离：
```html
<button>▶ 视频 1@onclick:java.openUrl('MP4','video/mp4')</button>
```
`java.openUrl(url,'video/mp4')` 直接调系统/外置播放器，不写 Legado 的 VideoPlay 全局状态，也不会启动悬浮服务。按钮文案同步改为“调用系统播放器（避免串播视频分类）”。如果用户以前已经点过旧按钮触发过悬浮窗，需手动关闭一次；新按钮不会再通过内置播放器。


## 21. 发现页分组标题铺满整行

`head(title)` 生成的 ExploreKind 使用：
```js
style: { layout_flexBasisPercent: 1, layout_wrapBefore: true, layout_justifySelf: 'flex_start' }
```
`layout_flexBasisPercent:1` 让标题占满一行，`layout_wrapBefore:true` 强制换行，避免和分类项挤在同一行。未选类型时 7 个分组标题全部铺满，普通分类项仍保持默认自动宽度。


## 22. 有声小说：在简介增加语音播放按钮（不是正文）

xChina 的 `/fiction-tag/999`（有声小说）章节页有 `<audio src="https://upload.{当前域}/mp3/{书籍ID}/{章节号}.mp3">`，但详情页本身没有 audio 标签。用户要求按钮放**简介**，因此 `ruleBookInfo.intro` 从详情页 HTML 判断 `/fiction-tag/999` 或“有声小说”，按当前 URL 提取 host 与书籍 ID，拼第 1 章音频：
```js
https://upload.{host}/mp3/{bookId}/1.mp3
```
输出：
```html
<usehtml>...<button>🎧 播放第1章语音@onclick:java.openUrl('MP3','audio/mpeg')</button><br><
```
用户最终因正文按钮无法点击，要求“正文和简介音频播放都不要了，恢复原来没加音频按钮状态”。已彻底移除 `audioUrl`、`@css:audio@src`、`audio/mpeg`、两个语音按钮；简介与正文都回到加音频功能前的状态。套图视频按钮仍保留。
