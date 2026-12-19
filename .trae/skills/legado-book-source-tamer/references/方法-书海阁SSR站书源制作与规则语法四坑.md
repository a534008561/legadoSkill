# 方法：书海阁 SSR 站书源制作与规则语法四坑

> 沉淀日期：2026-11-04　｜　最近更新：2026-12-19（v6 五次改版：正文新增「阅读会话 X-Read-Session + 阅读位置」门槛；导航式请求头是会话下发判别点；游客连读 5 章粘性滑块闸）　｜　蓝本：`book.washai.net`（书海阁）
> 适用：全站 SSR 服务端渲染 / 无 form 搜索 / 详情与目录分离 / 目录 100 章一页且分页 URL 双形态 / 正文页恒含隐藏 VIP 面板 / 需兼容 legado-E 的小说站
> 关联：[书源规则易错点](书源规则易错点.md)、[方法-Legado三个JS环境变量差异与返回值类型铁律](方法-Legado三个JS环境变量差异与返回值类型铁律.md)、[方法-限速器与测速提速](方法-限速器与测速提速.md)、[方法-书源交付质量闭环](方法-书源交付质量闭环.md)

---

## 0. 一句话

SSR 站不要去找 JSON API：`?k=` 搜索页、分类页、排行页、目录页、正文页全都是服务端直出完整 HTML，CSS 选择器一把梭；四个真正的坑全在 **Legado 规则语法与站点隐藏 DOM**，不在网络层。

---

## 一、站点契约（实测 2026-11-04）

| 项 | 结论 |
|---|---|
| 编码 / 防护 | UTF-8；Cloudflare（首页 `server: cloudflare`，`set-cookie: novel_presence_device_id`）；`robots.txt Allow: /` |
| 渲染 | 全站 SSR。`go-novel-seo-rendered` meta；JS 只是渐进增强（换一批 / 翻页走 `/book/searchByPage` 但不影响首屏） |
| 搜索 | **页面无 `<form>`**。站点 `common.js` 的 `searchByK()` 明确 `window.location.href='/book/bookclass.html?k='+encodeURIComponent(keyword)` ⇒ `searchUrl="/book/bookclass.html?k={{key}}"`，SSR 直出 `#bookList` |
| 备用 API | `/book/searchByPage`（分类/首页换一批）、`/book/listRank`、`/friendLink/listIndexLink`（返回 400 无效）。**不要引入 API**：多一层风控面，还得带 `X-Browser-Token` / `X-Requested-With` |
| 登录 | 游客可读搜索·详情·目录·正文。《网游之纵横天下》末章（大结局）与另一本后期章节实测 `needBuy=false` + `readChapterAppendBody` 有 2800~3900 字正文 ⇒ **无需登录，不写登录 UI / 登录状态按钮** |
| 发布页 | 首页/详情/页脚无「发布页/备用/网址/线路/镜像」字样；`washai.net` / `www` / `m` 三个根域 DNS 均无记录；sitemap 仅 `book.washai.net` ⇒ **无发布页，不写线路管理面板** |

### 页面形态与 URL

```
详情   /book/<bid>.html                       #bookName #bookAuthor #bookCoverImg
                                             #bookCatBadge #bookWordCount
                                             #bookLastUpdateTime #lastIndexLink
                                             #allIndexLink（★没有章节列表）
  │  tocUrl = id.allIndexLink@href
  ▼
目录   /book/indexList-<bid>.html            第 1 页
      /book/indexList/<bid>/<N>.html        第 2 页起（★两种 URL 形态）
      <ul id="bookIndexList"> 每页 100 个 <li data-index-id>
      <div class="indexPager" data-page="2" data-total="1173">
        <a class="pgBtn">上一页</a><a class="pgBtn">下一页</a>   ← 第 2 页起两个都有
  │
  ▼
正文   /book/<bid>/<cid>.html
      #showReading > section.readChapterPrimaryBlock > div.readChapterAppendBody（<p> 段落）
      flipPageProgress = 1/1（无章内分页）
```

---

## 二、四坑（全部实测复现 + 定案）

### 坑 1★ 详情页「SEO 套话简介」会覆盖搜索结果真简介 → 故意不写 `intro`

- 搜索卡片 `p.classBookDesc` 是**真简介**（「失落叶网游三部曲之纵横天下…」）。
- 详情页 `#bookDesc` 是站方生成的 SEO 套话（「《X》是 Y 创作的小说，本站提供 X 最新章节及全文阅读。最新章节为《Z》，更新于…」），毫无阅读价值。
- 源码 `BookInfo.kt:123-132`：

```kotlin
val intro = analyzeRule.getString(infoRule.intro)
...
HtmlFormatter.formatIntro(intro).let {
    if (it.isNotEmpty()) book.intro = it   // ★只在非空时写入
}
```

⇒ **`ruleBookInfo.intro` 留空不会清空 book.intro**，搜索阶段取到的真简介会保留进书架。
debug_source 日志特征：详情页「┌获取简介 └」为空，但书架简介仍是真简介——这是**设计**不是故障。

> 通用配方：详情页简介是 SEO 模板 / 广告 / 空时，`ruleBookInfo.intro` 一律不写；只有详情页简介确实优于列表简介时才写。

### 坑 2★★★ Default 规则的 `[...]` 是数组索引语法，不是 CSS 属性选择器

- 部分书目录第 1 页混有 **卷标题行** `<li class="catalogVolumeHeading"><h4>第一卷：太虚清修</h4></li>`（无 `<a>`）。
- 单纯 `id.bookIndexList@tag.li` → debug 报 `⇒目录0未获取到url,使用baseUrl替代`，产生幽灵章节（列表 101 条 / 总章数虚高）。
- 想筛掉写 `id.bookIndexList@tag.li[data-index-id]` → **`└列表大小:0` → `TocEmptyException: 目录列表为空`**。
- **对照实验（决定性）**：同一 HTML 在 App Rhino 里 `org.jsoup.Jsoup.parse(h).select('#bookIndexList li[data-index-id]')` = **100 条**；`li:has(a)` / `li:not(.catalogVolumeHeading)` 也都 100 条 ⇒ jsoup 本身没问题，是 Legado **Default 规则解析器**把 `[data-index-id]` 当成了索引筛选。
  官方文档原文：「格式如 `[index,index,...]` 或 `[!index,index,...]`」「区间 `[start:end:step]`」「允许索引作为 @ 分段后每个部分的首规则」。

**两条正解：**

```
① 属性选择器必须显式 @css: 前缀
   "chapterList": "@css:#bookIndexList li[data-index-id]"

② 更稳（两版 List 协议都通，推荐）：直接选 a 元素
   "chapterList": "id.bookIndexList@tag.li@tag.a"
   "chapterName": "text##\s*\[[^\]]*\]$"     // 去掉 [免费] 尾巴
   "chapterUrl":  "href"
```
卷标题 `li` 里没有 `<a>`，自动被排除；`getElements` 返回 `List<Any>`（不是 NativeArray），**legado-E 也兼容**。

### 坑 3★★★ `##正则##替换` 与 `||` 组合符混写，替换段会吞掉后半段规则

想让分类卡与榜单卡共用 `wordCount`，写了：

```
"wordCount": "class.classBookMeta@text##.*?·\s*([^\s]+)\s*$##$1||class.rankCardMeta@text##.*?·\s*([^\s]+)\s*$##$1"
```

debug 实测输出：

```
┌获取字数
└5767.98万字||class.rankCardMeta@text
```

即第一支的「替换内容」把 `||` 之后整段当成替换文本的一部分输出了。`RuleAnalyzer` 先按 `##` 切 replaceRegex / 替换内容，替换内容里的 `||` 不再被当组合符切分。

**对照（正常工作）**：`##` 只出现在整个组合规则**最后一支之后**时没问题，例如

```
"author": "class.classBookAuthor@tag.a@text||class.rankCardAuthor@tag.a@text##^榜单第[一二三四五六七八九十\d]+$"
```

（用于清掉榜单 type=1/3 首本站方占位数据「榜单第一」；实测 4 个榜单各 30 本，只有 type=1/3 各 1 条命中。）

**正解：需要「多模板 + 正则清理」时改 `@js:`，从 result（jsoup Element）双分支取值**

```js
@js:(function(){
  var t='';
  try{
    var e=result;
    var x=e.select('p.classBookMeta');
    if(x.size()===0) x=e.select('p.rankCardMeta');
    if(x.size()>0) t=String(x.get(0).text());
  }catch(err){}
  var m=t.match(/·\s*([^\s]+)\s*$/);
  return m?m[1]:'';
})()
```
实测分类页 `5767.98万字`、榜单页 `507.26万字`，与详情页 `471.46万字` 各分支一致。

> 铁律：**`##` 只能出现在整个 `||`/`&&` 组合规则的最后一支之后**；否则改 `@js:`。

### 坑 4★★★ 正文页恒含「隐藏 VIP 购买面板」，大容器选择器必污染正文

```
<div class="txtwrap" id="readPanel">
  <div id="showReading" class="readBox">
    <section class="readChapterAppendBlock readChapterPrimaryBlock" ...>
      <div class="readChapterAppendBody"><p>…</p>…</div>   ← 真正文
    </section>
  </div>
  <div class="txtwrap is-initially-hidden" id="vipPanel">
    <div id="showBooking" class="orderBox">
      <h3>此章为VIP章节，需要订阅后才能继续阅读</h3> …购买…
    </div>
  </div>
</div>
```

- `id.readPanel@html` 会把「此章为VIP章节，需要订阅」一起带进正文，**即使 `needBuy=false` 游客能读**（面板只是 `is-initially-hidden` 隐藏，DOM 仍在）。
- 定案：`id.showReading@class.readChapterAppendBody@html##<script[\s\S]*?</script>|<style[\s\S]*?</style>`
- 实测 `--URL` 打《网游之纵横天下》最后一章（大结局）正文完整 3854 字、无购买文案。
- 无章内分页（页面 `flipPageProgress=1/1`）；「下一章」按钮是独立章节 URL 且已被目录覆盖 ⇒ **不写 `nextContentUrl`**，防止串章。

> 通用判别法：正文页同时出现「阅读容器」与「订阅/购买/登录容器」时，先查 `needBuy` 字段与容器 class（`is-initially-hidden` / `hidden`），再决定选择器深度；「页面里存在 VIP 面板」≠「需要登录」。

### 附：全局 `concurrentRate` 会拖慢分页目录 → debug 假超时

`concurrentRate="1/2000"` 是**整源全局**限速（`ConcurrentRateLimiter(source)` 按 `source.getKey()` 记窗口，`AnalyzeUrl.getStrResponseAwait` 每个请求都 `withLimit`），不是只作用于搜索。`nextTocUrl` 串行翻 23 页 ⇒ 23×2s ≈ 46s，加详情/正文/RTT，`debug_source ++URL` 实测 60.0s `InterruptedIOException: timeout`。

- 判据：日志出现 `◇目录总页数:N` 前有一段 ≈(N−1)×间隔 的静默 = 限速等待，不是规则错。
- 应对：① `timeoutSec` 给 180~300（本次 23 页实测 56s 全绿）；② 按「不要频繁搜索」的本意把节流做在**搜索链路**（searchUrl 的 @js 时间戳门槛），目录/正文不受拖累；③ 折中 `1/600~1/1000`。
- `skipRateLimit=true` 只在 `AnalyzeUrl.getStrResponseAwait` 内部签名 / `java.ajaxAll(urls,true)` 可用，普通书源 URL 规则**无法**通过 URL 选项跳过书级限速。

---

## 三、目录分页（`nextTocUrl`）定案

第 2 页起 `a.pgBtn` 有「上一页」「下一页」**两个**，直接取第一个会回环。必须按文案过滤，且末页 `return null`（源码级铁律见 [legado-rule-mechanism-gotchas](/topics/legado-rule-mechanism-gotchas.md) ⑨）。

```js
@js:(function(){
var h='';try{h=String(src||'');}catch(e){}
if(h.indexOf('pgBtn')<0){try{h=String(result||'');}catch(e2){}}
var u=null;
try{var d=org.jsoup.Jsoup.parse(h);var a=d.select('a.pgBtn');
for(var i=0;i<a.size();i++){
  if(String(a.get(i).text()).indexOf('\u4e0b\u4e00\u9875')>=0){
    var x=String(a.get(i).attr('href'));if(x){u=x;break;}
  }
}}catch(e3){}
if(!u){var m=h.match(/href="([^"]+)"[^>]*>\u4e0b\u4e00\u9875</);if(m)u=m[1];}
return u||null;
})()
```

要点：
- `\u4e0b\u4e00\u9875` = 「下一页」，用码点写法避开书源 JSON 传输层中文转义问题；
- `src` 优先（AnalyzeRule 内容环境绑定 `src` = 原始 HTML 字符串），`result` 兜底（某些版本 nextTocUrl 的 result 是 String）；
- jsoup `select('a.pgBtn')` + 文案过滤比正则稳；末页无「下一页」⇒ `u=null` ⇒ `return null` 干净终止；
- **只返回 1 个 URL**（返回 ≥2 会走 `mapAsync` 并发分支导致章节乱序）。

实测：《网游之纵横天下》12 页 1173 章、《仙界闭关小能手》23 页 2289 章，均零重复、零幽灵章节。

---

## 四、UA / URL 正则 / 发现 / 双版本兼容

```json
"header": "{\"User-Agent\": \"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36\", \"Accept\": \"text/html,...\", \"Accept-Language\": \"zh-CN,zh;q=0.9\"}",
"bookUrlPattern": "^https?://book\\.washai\\.net/book/(?:indexList-\\d+\\.html|indexList/\\d+/\\d+\\.html|\\d+\\.html|\\d+/\\d+\\.html)(?:\\?.*)?$"
```

- **字段名是 `header` 不是 `headerMap`**（写错被 Gson 静默丢弃 → UA 从未生效）。
- `bookUrlPattern` 用 `^...$` 锚定，覆盖 4 种书籍 URL + 目录页两种形态 + 可带 `?atIndexId=...&order=asc` 查询串；既防换源串站，也让目录 URL 能被本源识别。

发现 16 项（`exploreUrl` 静态 JSON 数组字符串，避免 E 版 `@js` 缓存坑）：

| 分组 | URL |
|---|---|
| 全部作品 | `/book/bookclass.html?page={{page}}` |
| 8 分类 | `/book/bookclass.html?c=1..8&page={{page}}`（玄幻/武侠/都市/历史/科幻/网游/女生/次元） |
| 4 榜单 | `/book/book_ranking.html?type=0..3`（人气/新书/更新/评论，**单页 30 本无分页**） |

`ruleExplore` = `ruleSearch` 共用双模板：

```
"bookList": "id.bookList@class.classBookCard||id.bookRankList@class.rankCard"
```
（`||` 两侧**不留空格**；分类/搜索页与榜单页两套卡片 class 不同。）

**legado-E 兼容静态审查**：
- 列表规则全部 CSS/Default 选择器 → `getAnalyzeByJSoup().getElements()` 返回 `List<Any>`，不触发 E 版 `NativeArray` 强转 ClassCastException；
- 字段规则用 `@js:` 时 result 是 jsoup Element/String（走 `else → Mode.Js` 分支），不返回 JS 对象数组；
- `nextTocUrl` 用 IIFE 返回 `String` / `null`，两版 URL 规则协议一致；
- 未用 V2 loginUi / `getElements` JS 数组 / `java.hexDecodeToByteArray` 等 E 版差异 API；
- `bookUrlPattern` 加 `^$` 锚点不影响 E 版（字段两版一致）。

---

## 五、交付闭环（本次实测记录）

| 步骤 | 结果 |
|---|---|
| 构建脚本 `build_source.py` → JSON（8.7KB） | 静态断言：无 `:contains()` / `:first-child` / `prevContentUrl` / `headerMap`；`||` 无空格；pattern 6 正例 + 2 反例 |
| MCP `save_source` 落库 + `get_source` 回读 | 已保存，字段一致 |
| LAN `POST /saveBookSource`（`x-legado-token`） | `isSuccess:true`，19 字段零差异（后续改动全部走 LAN 字节级直传，杜绝手抄损坏） |
| `debug_source` 关键词「网游之纵横天下」 | 搜索 1 本 → 详情 → 目录 12 页 1173 章 → 正文全通 |
| 反向验证「绝无此书xyzqwer987654」 | 0 条（排除假表单/参数名错） |
| `::URL` 分类第 2 页 / 榜单 type=0,1 | 20 本 / 30 本，字段齐全 |
| `--URL` 末章（大结局） | 正文完整，无 VIP 面板污染 |
| `++URL` 长篇目录专项 | 23 页 2289 章，零幽灵章节 |
| `check_source` | 通过 1/1 |
| 最终 LAN 回读 | 19 字段 diff=[]，关键字段 md5 双侧一致 |

---

## 六、Checklist（同类 SSR 站照抄）

- [ ] 先抓首页 JS 找 `searchByK()` 之类的跳转逻辑，**不要因为「没有 form」就臆造 `/search.php`**
- [ ] 抓 4 类页面（搜索/详情/目录/正文）比对 DOM id/class，确认 SSR 直出
- [ ] 详情页简介是 SEO 套话 ⇒ `ruleBookInfo.intro` 留空（源码只在非空时写入）
- [ ] 目录 `chapterList` 直接选 `a` 元素，别用 `tag.li[...]`（Default 的 `[]` 是索引）
- [ ] `nextTocUrl` 按「下一页」文案过滤 + 只返 1 个 URL + 末页 `return null`
- [ ] 正文选择器深入到 `readChapterAppendBody`，避开隐藏 VIP 面板；确认无章内分页再决定不写 `nextContentUrl`
- [ ] `##` 只放组合规则最后；需要多模板+清理就改 `@js:` 读 jsoup Element
- [ ] UA 写在 `header`；`bookUrlPattern` 覆盖所有书籍/目录 URL 形态
- [ ] 游客态实测末章 `needBuy=false` 再定「无需登录」；有 VIP 面板 ≠ 要登录
- [ ] 查发布页：首页文案 + 根域 DNS + 友情链接接口三处都无 ⇒ 不写线路面板
- [ ] 按用户要求不主动探测搜索频率；**不要无脑加 `concurrentRate`**（全局限速会乘倍拖慢 PoW/翻页目录，11-19 已移除）；长篇目录调试给足 `timeoutSec`
- [ ] 落库后 LAN 回读逐字段比对；`debug_source` 五入口（关键词 / `::` / 裸URL / `++` / `--`）+ `check_source`

---

## 七、2026-11-25 二次改版：JSON API token 断供 + 正文 PoW 读门回滚（v3）

> 站点会反复改版。**11-19 的 PoW 方案在 11-25 已失效，不要照抄旧规则**；成品 `书海阁_修复版_v3_20261125.json`，全链路 debug 全绿。

### 版本沿革

| 版本 | 搜索 | 正文 | 状态 |
|---|---|---|---|
| 11-04 v1 | SSR `?k=` | SSR `#showReading .readChapterAppendBody` | 可用 |
| 11-19 v2 | JSON API `searchByPage`（提速 0.5s，需 `X-Browser-Token`） | SHA-256 PoW 读门（challenge→proof→unlock→queryReadPage） | 当时可用，**现已失效** |
| 11-25 v3 | **回退 SSR `?k=`** | **回退 SSR 内嵌正文** | 当前可用，全绿 |

### 根因对照实验（每步都做了反向验证）

1. `debug_source` 搜索「获取成功但列表 0」⇒ `eval_js java.ajax` 直调 API 返回 `{"code":403,"msg":"请求无效"}`；无 token 变 400，说明 **token 校验失败**而非参数错。
2. 参数对照：`page` / `curr+limit` / 换参数顺序 / 补 `Cookie` 头 / 最小头集合——**全部 403**，排除参数名变更。
3. token 对照：token 内时间戳 `1795121315` 比当时 `Date.now()/1000` 早 5 天；`clear_cookies` 后冷启动首页 → **token 仍为空**（SSR 页不再 `Set-Cookie` 下发）；详情/目录/章节页同样空。⇒ 站点改了 token 获取机制，书源无法再凭游客态拿到 token。
4. 前端 JS 版本戳是改版信号：首页 script 里 `common.js?v=20261125_1`、`mini-layui.js?v=20261123_1`——**排查站点改版先看 JS 的 `v=` 时间戳**。
5. 正文反向验证：清 Cookie 后 `#showReading` **直接内嵌完整正文**；`readPageBootstrap` 已无 `readLocked`；新版 `book_content_page.js` 全文找不到 `read/challenge`/`unlock`/`token`。⇒ PoW 读门已下线，旧 @js 规则只会因无 token 失败。
6. SSR 搜索页 `?k=` 仍有服务端直出结果（首屏 3 本）；但 `&page=2` 返回 404「页面未找到」⇒ **搜索只有首屏**（前端分页靠已失效的 JSON API），属站点限制，不加 `{{page}}` 以免第二页 404。

### 修复要点（可复用到任何"API 突然 403 + SSR 还在直出"的站）

- **优先找 SSR 回退**：只要 `?k=` 搜索页、`#bookList` 卡片、正文页仍服务端直出，就把 `@js`/JSONPath 规则换回 CSS；纯 CSS 规则在 LT 与 E 版都稳。
- **不要试图伪造 token**：清 Cookie 冷启动都拿不到，说明下发链路被站点收回；硬猜签名是死路。
- **正文回滚选择器**：`id.showReading@class.readChapterAppendBody@html##<script[\s\S]*?</script>|<style[\s\S]*?</style>`；实测页面只有 1 个 `readChapterAppendBody`，不会混入下一章。
- **注释写清楚失效原因**：书源 `bookSourceComment` 里记下"API 403 / token 不下发 / PoW 下线"，避免下次维护又走回头路。

### v3 交付验证

| 项 | 结果 |
|---|---|
| MCP `save_source` + `get_source` 回读 | 保存成功，searchUrl/ruleSearch/ruleContent 与本地 v3 一致 |
| `debug_source` 关键词「斗破苍穹」 | 搜索 3 本 → 详情 → 目录 17 页 1663 章 → 正文完整 2500 字 |
| 发现页 Jsoup 抽测 | 分类页 20 本、榜单 30 本，`ruleExplore` 双模板匹配正常 |

---

## 八、2026-12-03 三次改版：正文回空壳 + 浏览器凭证改为 /browser/renew 下发（v4）

> 11-25 的 v3（SSR 正文直出）已失效。12-03 实测：`#showReading` 又是空的，正文只能走 `/book/queryReadPage`；但这次**没有 PoW**，卡点变成「令牌从哪里来」——页面不再 `Set-Cookie` 下发 `novel_browser_token`，改为前端在被 403 时 `POST /browser/renew` 续期。成品 `书海阁_修复版_v4_20261203.json`，全链路 debug 全绿 + `check_source` 1/1。

### 版本沿革（第三轮）

| 版本 | 正文 | 令牌 | 状态 |
|---|---|---|---|
| 11-04 v1 | SSR `#showReading .readChapterAppendBody` | 页面下发 | 失效 |
| 11-19 v2 | SHA-256 PoW 读门 | 页面下发 | 失效 |
| 11-25 v3 | SSR 内嵌正文 | 无 | 失效 |
| 12-03 v4 | **`GET /book/queryReadPage`（需 `X-Browser-Token`，无 PoW）** | **`POST /browser/renew` 自愈** | 当前可用 |

### 关键取证（每步都做了反向验证）

1. 章节页 `#showReading` 空壳；`readPageBootstrap` 里**无 `readLocked`**；`book_content_page.js?v=20261025_4` 里只有 `queryReadPage`，全文无 `challenge`/`unlock` ⇒ PoW 真的没了。
2. `front_request.js` 的 `sendChapter()` 暴露新机制：403 且响应头 `X-Browser-Renew: 1` 时调 `renewBrowserCredential()` → `POST /browser/renew`。
3. curl 冷启动章节页/首页 → **只下发 `novel_presence_device_id`，没有 `novel_browser_token`**；`POST /browser/renew`（头 `X-Requested-With`）→ `204` + `Set-Cookie: novel_browser_token=v1.<ts>.<hash>.<sig>; Max-Age=7200`。
4. 接口对照：`GET /book/queryReadPage?bookId&bookIndexId&contentFormat=html` 无 token → `403 {"code":403,"msg":"请求无效"}`；带 `X-Browser-Token`+`X-Requested-With`+`Referer`+`Origin` → `200`，`data.contentHtml` 是 `<p>` 段落。
5. **renew 自愈实测（app 内 eval_js）**：把 Cookie 里的 token 改成 `bad-token-123` → 接口 403；`java.ajax` 调 `/browser/renew` 后 `cookie.getCookie` 立刻读到新 token；再请求 → `200` + `contentHtml` 3353 字。⇒ **`java.ajax` 的响应 Set-Cookie 会写入 Legado CookieStore（enabledCookieJar=true 时），不必用 WebView**。

### ruleContent 模板（可复用到任何「空壳页 + 接口取正文 + 凭证续期」站）

```js
@js:
(function () {
    var B = "https://book.washai.net";
    var m = String(baseUrl || "").match(/\/book\/(\d+)\/(\d+)\.html/);   // 从章节 URL 取 bookId/chapterId
    if (!m) return "（无法识别章节地址，请刷新目录后重试）";
    var bid = m[1], cid = m[2];
    function token() { var c = cookie.getCookie(B + "/") || ""; var t = c.match(/novel_browser_token=([^;]+)/); return t ? t[1] : ""; }
    function renew() { try { java.ajax(B + "/browser/renew," + JSON.stringify({method:"POST", headers:{"X-Requested-With":"XMLHttpRequest","Origin":B,"Referer":B+"/"}})); } catch (e) {} }
    function load() {
        var u = B + "/book/queryReadPage?bookId=" + bid + "&bookIndexId=" + cid + "&contentFormat=html";
        var h = {"X-Browser-Token": token(), "X-Requested-With":"XMLHttpRequest", "Accept":"application/json, text/javascript, */*; q=0.01", "Origin": B, "Referer": String(baseUrl)};
        var raw = ""; try { raw = String(java.ajax(u + "," + JSON.stringify({headers: h}))); } catch (e) { return {code:-1, msg:"网络错误"}; }
        try { return JSON.parse(raw); } catch (e) { return {code:-2, msg:"返回异常"}; }
    }
    if (!token()) renew();
    var j = load();
    if (!j || j.code !== 200) { renew(); j = load(); }     // 403 自愈：续期后重试一次
    if (!j || j.code !== 200) return "（正文获取失败：" + ((j && j.msg) || "未知错误") + "）";
    var d = j.data || {}, html = String(d.contentHtml || "");
    if (!html) return d.needBuy === true ? "（本章为VIP章节，请登录并订阅）" : "（本章暂无正文）";
    var doc = org.jsoup.Jsoup.parse(html), ps = doc.select("p"), out = [];
    for (var i = 0; i < ps.size(); i++) { var tx = String(ps.get(i).text()).trim(); if (tx) out.push(tx); }
    return out.length ? out.join("\n") : doc.text();
})()
```

要点：**先判 `code` 再重试**（不要靠异常）；`java.ajax` 的第 2 段参数必须是 `,{...}`（`AnalyzeUrl.paramPattern="\\s*,\\s*(?=\\{)"`）；`cookie.getCookie` 与 `java.ajax` 共用同一 CookieStore，所以 renew 后立刻能读到新 token。

### 发现页：重新改回纯 SSR（不再赌令牌）

- 分类：`/book/bookclass.html?c=N&page={{page}}`，**20 本/页**，`page=99` 返回 0 本 ⇒ 内容级终止，不写死页数上限。
- 榜单：`/book/book_ranking.html?type=0(人气)/1(新书)/2(更新)/3(评论)`，**每榜固定 30 本**（`&page=` 被忽略，所以条目 URL 不能带 `{{page}}`，否则会反复拉同一页）。
- 两种列表 DOM 不同：分类 `article.classBookCard`（`h3.classBookTitle / p.classBookAuthor / p.classBookMeta / a.classCoverCat / p.classBookChapter / p.classBookDesc`），榜单 `article.rankCard`（`h3.rankCardTitle / p.rankCardAuthor / p.rankCardMeta / a.rankCoverCat / p.rankCardDesc`，**没有最新章节**）。
- `ruleExplore` 用**逗号并列选择器**一套规则吃两模板：`@css:article.classBookCard, article.rankCard`、`@css:h3.classBookTitle > a, h3.rankCardTitle > a@text`（Jsoup `select` 支持逗号，每个元素只会命中其一）。
- 书架接口 `listBookShelfByPage` 是 JSON，和 HTML 列表不能共用一套 `ruleExplore`，v4 改成「📚 书架(网站)」按钮直接开站内页面，避免两套格式互斥。

### 目录：卷标题每页重复，直接丢弃

站点目录分页（100 章/页）**每页都会在 `ul#bookIndexList` 首部重复输出当前卷**（本书 13 页就 13 个「第一卷：默认」）。跨页 `java.put("sh_vol")` 去重实测无效（每页 @js 独立执行 + `baseUrl` 判定不稳），且本站卷名全是「正文卷 / 第一卷：默认」纯噪音 ⇒ **`li.catalogVolumeHeading` / 无 `<a>` 的 `li` 直接 `continue`**。1237→1236 章，首章正确，`isVolume` 规则保留但不再产出分卷。

### 详情：简介是 SEO 套话，改接口取真简介

`#bookIntro > p#bookDesc` 是「《书名》是作者创作的小说，本站提供…（展开/收起）」SEO 文案。真简介在 `GET /book/queryBookDetail/<bookId>`（同样需 token）的 `data.bookDesc`。`ruleBookInfo.intro` 用 `@js` 取接口，失败回退 `#bookDesc` 文本。`coverUrl` 详情页是相对路径 `/localPic/...`，搜索页才会自动绝对化 ⇒ 详情规则要手写 `##^/##https://book.washai.net/`。

### 两个小坑

- **`##正则##$1` 在字数上不生效**：`p.classBookMeta@text##·\s*([0-9.]+万字)##$1` 实测输出「连载中 85.61万字」（分组替换没生效，只吃掉了 `·`）。改用删除前缀式 `##^[^·]*·\s*` → `85.61万字`，更稳。
- **目录第二页偶发解析出 0 章**（同本书重跑即恢复）：站点偶发返回异常页。`concurrentRate` 从 1/1500 调到 `3/1000`（够快又能压一下连续翻页），并补 `bookUrlPattern=https?://book\.washai\.net/book/\d+\.html` 防发现页空列表收幽灵书。

### v4 交付验证

| 项 | 结果 |
|---|---|
| `debug_source` 关键词「斗破」 | 搜索 9 本 → 详情（真简介 13 行）→ 目录 3 页 290 章（无重复分卷）→ 正文 2900+ 字 |
| 关键词「剑来」 | 6 本 → 目录 13 页 1279 章 → 正文完整 |
| `::`/分类 `?c=1&page=1` | 20 本，字段齐全 |
| `::`/榜单 `?type=2` | 30 本，`lastChapter` 为空属正常 |
| 坏 token 自愈 | 403 → renew → 200（app 内实测） |
| `check_source` | 通过 1/1 |
| `source_lint.py` | 静态门禁全通过（G6 两项已补） |

### 八之补充：E 版为什么还是「看不了」——双端必须同步更新

用户报「还是看不了，浏览器能看」时，先分清**是哪个客户端**：

- LAN 1122（LT）已更新，1125（**E 版**）里仍是旧 v2：`getBookSource?url=` 直接能看到 `ruleContent = div.readChapterAppendBody p@html`、`concurrentRate=1/1500` ⇒ E 版当然全文空白。
- **同一 bookSourceUrl 在两个客户端各存一份，LAN 1122 保存不会同步到 1125**，必须分别 `POST /saveBookSource`。
- E 版实测四步：`POST /saveBook`（加测试书）→ `GET /refreshToc?url=&origin=`（1236 章正常）→ `GET /getChapterList`（`$.text/$.href` 全部有值）→ `GET /getBookContent?url=&index=N`（正文完整，7820B）→ `POST /deleteBook` 清理测试书。

E 版兼容改造（不破坏 LT）：

1. **`ruleToc.chapterList` 必须返回 `new Packages.java.util.ArrayList()`**，每项 `JSON.stringify({text,href,vip})`，子字段改 `$.text` / `$.href` / `$.vip`。E 版 `AnalyzeRule.getElements` 没有 LT 的 NativeArray 分支，JS 数组直接 CCE → TocEmptyException。LT 对 JSON 字符串走 JsonPath，同样能取到。
2. **正文 `baseUrl` 兜底**：旧书架章节的 `baseUrl` 可能是「书籍页」（只有 bookId 没有章节 id），正则不匹配会返回提示。补一段从 `result` 里 `readPageBootstrap` 的 `"book":{"id":...}` / `"bookIndex":{"id":...}` 反取 id。
3. **有登录态就带 `Authorization` 头**（Cookie 里同名的 JWT），命令章节/需登录章节更稳；无登录态不影响免费章。
4. 提示文案不要写「VIP/订阅」——这是免费站，用户明确「只需要登录、不需要订阅」；改成「需要登录后阅读，请到『我的』登录后重试」。

---

## 九、2026-12-17 四次改版：正文接口升级为「浏览器验证」（ECDSA P-256 设备密钥 + HMAC 请求签名 + 滑块验证码弹窗过码）（v5）

> 12-03 的 v4（仅 X-Browser-Token + renew）已失效：`/book/queryReadPage` 现在除 `X-Browser-Token` 外还要 **`X-Browser-Proof-*` 三件套请求签名**，且首次/过期时服务端会要求**滑块验证码**。v5 在正文规则里做了「设备密钥 proof + HMAC 签名 + 遇到滑块自动弹内置浏览器让用户手动过、返回后自动续读」，并补了登录/验证面板（V1 动态 `loginUi`，LT + E 双通）。成品 `examples/书海阁_book.washai.net.json`（约 38KB）。

### 9.1 版本沿革（第四轮）

| 版本 | 正文通道 | 门禁 | 状态 |
|---|---|---|---|
| 11-04 v1 | SSR `#showReading` | 无 | 失效 |
| 11-19 v2 | `queryReadPage` + SHA-256 PoW | PoW | 失效 |
| 11-25 v3 | SSR 内嵌正文 | 无 | 失效 |
| 12-03 v4 | `queryReadPage` + `X-Browser-Token` | renew 续期 | 失效 |
| 12-17 v5 | `queryReadPage` + token + **ECDSA proof 签名头** | **滑块验证码（人工过码弹窗）** | 当前可用 |

### 9.2 接口契约（全部实测）

| 步骤 | 请求 | 要点 |
|---|---|---|
| ① 续期令牌 | `POST /browser/renew`（body `{}`，`Content-Type: application/json`） | 响应 `Set-Cookie: novel_browser_token=...`（约 10 分钟有效），`java.ajax` 自动写 CookieStore；**renew 不会清掉已通过的滑块验证状态** |
| ② 注册设备密钥 | `POST /browser/proof/register` `{publicKey:{kty:"EC",crv:"P-256",x,y}, requestSecret:"<b64u(32字节)>"}` | 密钥对本地生成（`KeyPairGenerator("EC")` + `secp256r1`）；`requestSecret` 是随机 32 字节，base64url 无 padding |
| ③ 取挑战 | `GET /browser/proof/challenge` | 返回 `data.challenge` 与 `data.serverTime`（用它算时间偏移存 `shg_ts_off`） |
| ④ 提交验证 | `POST /browser/proof/verify` `{challenge, environment:"<b64u(JSON字符串)>", signature:"<b64u(raw r‖s)>"}` | 签名算法 `SHA256withECDSA`，签名原文 `challenge + "." + environment`（UTF-8）；**Java `Signature.sign()` 返回 DER SEQUENCE，必须自己解析成 r(32)‖s(32) 再 base64url** |
| ⑤ 读正文 | `GET /book/queryReadPage?bookId=<bid>&bookIndexId=<cid>&contentFormat=html` | 除 `X-Browser-Token` 外还要三个签名头（见下） |

**请求签名头（每个受保护请求现算）：**

```
X-Browser-Proof-Time      = 秒级时间戳（+shg_ts_off）
X-Browser-Proof-Nonce     = b64u(18 字节随机)  无 padding
X-Browser-Proof-Signature = b64u( HMAC-SHA256( key=requestSecret 的 32 字节原始字节,
                                               msg = "GET\n<path?query>\n<ts>\n<nonce>" ) )
```

**四个必踩的坑（全部实测复现）：**

1. ★★★ **HMAC key 必须是 32 字节原始字节**，不是 requestSecret 的 base64url 字符串。用 ASCII 字符串当 key → 403 `{"code":403,"msg":"请求无效"}`。
2. ★★ **`Mac.init(SecretKeySpec)` 在 Rhino 里传 JS 数组会报错**，必须传 Java `byte[]`：`java.hexDecodeToByteArray(hex)`（secret 存 hex）或 `java.strToBytes(s)`。
3. ★★ **`Signature.sign()` / `Key.getEncoded()` 返回 Java `byte[]`，在 Rhino 里不能直接 slice/concat**（报「无法将 NativeArray 转换为 byte[]」）→ 统一 `toArr(jb)` 转成 JS 数组再处理。
4. ★ **`java.base64DecodeToByteArray` 对带换行的 base64 会解析错误** → 私钥 PKCS8 编码用 **hex** 存书源变量（`shg_priv`），secret 也存 hex（`shg_sk`），JWK 存 JSON 字符串（`shg_jwk`）。

### 9.3 滑块验证码门禁：过码后同会话「任意密钥再 verify 直接 200」

- verify 会返回 `{"captchaRequired":true,"captchaUrl":"/browser/captcha/slide","code":403,"msg":"需要完成安全验证"}`。
- 滑块流程：`GET /browser/captcha/slide`（返回拼图缺口 `tileImage`，带 alpha 遮罩）→ `POST /browser/captcha/slide/verify` body `{id,x,y,durationMs,bookId:"",purpose:"read",points:[{x,y,t}...]}`。
- **决定性发现（省掉「WebView 过码后 OkHttp 还得重新过」的坑）**：
  1. 在同一会话 Cookie（`novel_browser_token` / `novel_presence_device_id` 等）下**过完一次滑块后，用任意（新生成的）密钥再次 register + verify 直接返回 200**，不需要重新过滑块；
  2. `novel_front_proof` Cookie 是 **HttpOnly**、`Max-Age 1800`，且**按 token/设备绑定在 CookieJar 里**——WebView 里过完验证，OkHttp 的独立 CookieJar 拿不到也复用不了这个 Cookie（同 token 值放进去仍被要求验证）；
  3. 但 WebView（`java.startBrowserAwait`）打开**章节页**时，页面 JS 会自动弹滑块；用户手动拖完点右上角 ✓ 返回后，OkHttp 用自己的密钥重新 `register + verify` 即 200 → 接着读正文。
  4. renew 之后已过验证状态保留（不会因为 renew 重新要滑块）。
- **弹窗过码流程（正文规则 `tryRead`）**：

```js
// 1) Cookie 里已有 novel_front_proof=v1. 先直接签头读一次（省掉每次 verify）
// 2) 否则 doVerify()：renew → register → challenge → verify
// 3) verify 返回 captchaRequired → manualVerify():
//      java.startBrowserAwait(B + "/book/" + bid + "/" + cid + ".html", "书海阁·安全验证", false)
//      （章节页 JS 自动弹滑块；用户拖完点 ✓ 返回）
// 4) 返回后再次 doVerify() → readTry()；最多 2 轮，失败返回提示文案
```

- 滑块求解（仅在需要自动解时参考）：真机可用 `Packages.android.graphics.BitmapFactory` 解 dataURL 图，按 `tileImage` 的 alpha 遮罩，在背景图上滑动找「遮罩内外亮度差最小」的 x。但本站**不做自动解**，按用户要求走人工弹窗。
- 验证页固定用 `https://book.washai.net/book/1262260513468570666/2039351400480807913.html`（登录面板「刷新正文验证」按钮用），正文弹窗用当前章节页即可。

### 9.4 登录面板（V1 动态 `loginUi`，LT + E 双通）

- 本站游客可读全部免费章（含页面标「此章为VIP章节」的章，实测 `needBuy=false` 有正文）；登录仅用于书架/历史同步，非必需。
- 登录页 `/user/login.html`，form 字段 `txtUName`/`txtPassword`/`btnLogin`，`POST /user/login` 且要滑块 → **不做账号密码输入框**，一律「浏览器登录」`startBrowserAwait('/user/login.html', ...)`。
- 登录态判定：Cookie 有 `Authorization=` 或 `FrontRefreshToken=`；`/user/userinfo.html` 已登录含 `user-profile-asset-label` / `accountBalance`，游客含 `guestReadTip` / `guestReadLoginBtn`。
- `loginUi = "@js:SHG_loginUi()"` 返回 7 行按钮 JSON；`viewName` 用函数动态求值（状态 / 登录按钮文字 / 验证按钮文字）；操作后 `java.reLoginView(false)` 刷新按钮文字。
- **函数全部写在 `loginUrl`（不写 jsLib）**：E 版 jsLib 共享作用域里没有 `source`/`java` 绑定（见「方法-E版jsLib共享作用域无source与this丢失」）；`loginUrl` 顶层有 `function login(){...return "ok"}`（`loginUrl` 为空时所有按钮点击直接 return）。
- 按钮：状态 / 浏览器登录 / 检查登录状态 / 刷新正文安全验证（过滑块后复核）/ 清除登录态(Cookie) / 清除登录态与验证密钥 / 关于。每步都有 Toast 分阶段提示（`java.longToast`，失败退 `java.toast`）。
- 关于按钮 action 里用 `source.bookSourceComment`（action 作用域无 `source` 时用 `java.getSource()` 兜底）。

### 9.5 发现页（v5 重做）

- 分类/筛选：`/book/bookclass.html?c=N&workDirection=0|1&bookStatus=0|1&sort=visit_count|word_count|last_index_update_time&page={{page}}`，20 本/页。
- ★★★ **频道与分类强绑定**：`workDirection=0`（男频）只能配 `c=1..6,8`；`workDirection=1`（女频）只能配 `c=7`；**混配返回 0 条**（`c=1&workDirection=1`、`c=7&workDirection=0` 都空）。所以发现页分类按钮按当前频道联动（女频只显示「全部 / 女生频道 c=7」）。
- 榜单：`/book/book_ranking.html?type=0~3`（人气/新书/更新/评论），每榜 30 本，无分页，忽略 `workDirection`/`c`。
- 发现页 3 个 `select`（频道/状态/排序）：action 用 `infoMap.get('频道')` 读值写 `source.setVariable` 的 `fDir/fStatus/fSort` 再 `java.refreshExplore()`；分类 URL 在 `@js` 里按变量拼。
- 按用户偏好：**发现页规则不加 emoji**（面板按钮里的 ✅🔑🛡🚪🧹ℹ️ 只在登录面板，不在发现页）。

### 9.6 搜索 / 详情 / 目录 / UA / 正则

- 搜索：SSR `/book/bookclass.html?k={{key}}`，只有首屏（`&page=2` 返回 404「页面未找到」）；`searchUrl` 用 `source.get("shg_search_ts")` 做 **2.5 秒最小间隔**（`Packages.java.lang.Thread.sleep(wait)`，本 App 无 `java.sleep`）。不主动探测频率。
- 详情简介：改读 `<script type="application/ld+json">` 里 `@type:"Book"` 的 `description`（`#bookDesc` 是 SEO 套话），失败回退 `#bookDesc`。
- 目录：`ruleToc.chapterList` 返回 Java `ArrayList` + JSON 字符串（E 版兼容），跳过每页重复的卷标题 `li.catalogVolumeHeading`；`nextTocUrl` 取 `//*[@id="indexPager"]//a[contains(text(),"下一页")]/@href`。
- ★★ **`ruleSearch.bookUrl` 与 `ruleExplore.bookUrl` 不能漏**：漏写时搜索结果的书 URL 会落到搜索页 URL → `bookUrlPattern` 不匹配 → 详情页解析成搜索页 → 目录空 `TocEmptyException`。补上 `@css:h3.classBookTitle > a@href`（发现页加 `h3.rankCardTitle > a`）后正常。
- `bookUrlPattern`：`^https?://book\.washai\.net/(book/\d+\.html|book/\d+/\d+\.html|book/indexList-\d+\.html|book/indexList/\d+/\d+\.html)(\?.*)?$`
- `header`：Chrome/120 Windows UA + Accept-Language + Accept（不含 Accept-Encoding）；`concurrentRate: 3/1000`；`enabledCookieJar: true`；`jsLib: ""`。
- 发布页：未发现（首页 / 公告页 `/about/news.html` / 友情链接 / `washai.net`、`www`、`m` 根域均无发布页或备用线路；`www.shuhaige.net` 是另一家无关站）→ 不写发布页输入框/线路按钮。站点公告接口 `/news/listByPage?curr=1&limit=10&contentType=announcement` total=0。

### 9.7 v5 交付验证

| 项 | 结果 |
|---|---|
| LT `debug_source` 关键词「斗破」 | 搜索 9 本 → 详情（ld+json 真简介）→ 目录 2 页 200 章 → 正文完整 |
| LT `::` 分类筛选 `c=1&workDirection=0&bookStatus=1&sort=visit_count&page={{page}}` | 20 本，字段齐全 |
| LT `::` 榜单 `?type=0` / 女频 `c=7&workDirection=1` | 30 本 / 20 本（女频 472 章 → 正文完整） |
| LT `check_source` | 通过 1/1 |
| LT `eval_js` 正文规则（已有 proof Cookie） | 2640 字，耗时 2.9s |
| E 版 WS 1126 搜索「斗破」 | 搜索 9 本 → 详情 → 目录 2 页 200 章 → 正文页获取成功 |
| E 版 WS 1126 `--URL` 正文页 | 完整正文至「︽正文页解析完成」 |
| E 版 WS 1126 `::` 分类 / 榜单 | 20 本 / 30 本，字段齐全 |
| LAN 1122 / 1125 回读逐字段 diff | 仅 `respondTime`/`lastUpdateTime` 两运行时字段不同，其余全一致 |
| `source_lint.py` | 全通过 |

> 未验证项（需真机实测）：正文弹窗「用户手动拖滑块 → ✓ 返回 → 自动续读」的完整交互链路（代码与离线/WS 验证通过，但真机 WebView 滑块 UI 交互需在 Legado APP 里实测一次）；登录后书架同步。


## 十、2026-12-19 五次改版：正文新增「阅读会话 X-Read-Session + 阅读位置」双重门槛（v6）

> v5 的 token+proof 流程本身没变（proof register/challenge/verify 仍 200），但 `/book/queryReadPage` 现在还要 **`X-Read-Session` 会话头**，否则一律 `403 {"code":403,"msg":"页面阅读会话已失效，请刷新页面","readSessionRequired":true}`。v6 在正文规则里补齐「会话锚定 → 顺序复用 → 跳章重锚 → 滑块闸自动弹窗」，并把并发降到 `1/1000`。成品 `examples/书海阁_book.washai.net.json`（约 40KB）。

### 10.1 版本沿革（第五轮）

| 版本 | 正文通道 | 门禁 | 状态 |
|---|---|---|---|
| 12-17 v5 | queryReadPage + token + proof 签名头 | 滑块（proof 触发） | 已失效（缺会话头） |
| 12-19 v6 | queryReadPage + token + proof 签名头 + **X-Read-Session** | **阅读位置校验 + 游客连读 5 章粘性滑块闸** | 当前可用 |

### 10.2 阅读会话契约（全部实测）

| 项 | 结论 |
|---|---|
| 会话来源 | 章节页 SSR 内嵌 `<script type="application/json" id="readPageBootstrap">{...,"readSession":"v1.<ts>.<hash>.<bookId>.<sig>","nextBookIndexId":"..."}</script>`；正文页 `#showReading` 仍是空壳 |
| 作用域 | **与书绑定**（token 里明文含 bookId；A 书会话读 B 书 → `readSessionRequired`）；书内**顺序后翻放行**（锚点章 ch1 → qp ch2 → qp ch3 都 200），**跳章/回翻全拦**（403 readSessionRequired） |
| 有效期 | token 时间戳约为签发+14400s（≈4 小时）；实际按「过期/失效 → 重锚」处理即可 |
| 下发条件 | ★★★ **只有「导航式请求」才下发**：请求头带 `Accept: text/html,...` + `Upgrade-Insecure-Requests: 1`，且**绝不能带 `X-Requested-With` / `Origin`**（实测同一 URL：带 XRW/Origin 的 XHR 头 → bootstrap 无 readSession；导航头 → 立即下发）。proof/token 都不需要预先具备——全新 CookieJar 第一发导航请求就同时下发 `novel_browser_token` + `novel_read_grant` + readSession |
| 位置推进 | 每次 qp 200 会推进服务端记录的位置；响应 `data.nextBookIndexId` 即"下一章"，把它存书源变量即可零成本判断顺序阅读 |

### 10.3 qp 403 响应矩阵（正文规则必须全处理）

| 响应体特征 | 含义 | 处置 |
|---|---|---|
| `"readSessionRequired":true` | 无会话 / 跳章 / 回翻 / 过期 | 重访目标章节页（导航头）重新锚定 → 重试 |
| `"browserProofRequired":true` | 缺 proof 签名头 | 走 v5 的 register→challenge→verify → 重试 |
| `"captchaRequired":true, "captchaUrl":"/browser/captcha/slide"` | **游客连读约 5 章触发滑块闸** | `java.startBrowserAwait` 弹章节页人工拖滑块 → 返回后重锚定 → 重试 |
| `"readHeartbeatRequired":true` | 服务端要求阅读心跳 | 尽力上报 `POST /user/activity/pulse`（protocolVersion:3, pageType:"reading"…）→ 重试；实测普通连读未触发 |
| `needBuy:true` | VIP 章 | 提示登录（v5 同） |

★ **滑块闸是粘性的**：触发后**等待不解除**（实测 +310s 后连章节页都不再下发会话，且**跨书**也不下发——全局按设备挂起）。唯一出路是人工过滑块；正文规则在「qp 报 captchaRequired」和「锚点拿不到会话」两处都会自动弹窗，用户拖完点 ✓ 返回自动续读。★ 另注意 proof 端点对请求头形态敏感：**给 `/browser/*` / `/book/queryReadPage` 带 `Accept: text/html` + `Upgrade-Insecure-Requests` 会 403「请求无效」**（导航头只给 SSR 章节页用，API 一律 XHR 头 `Accept: application/json` + `X-Requested-With`）。调试时曾因把导航头混用到 proof 端点连续误判为「IP 风控」，白等半小时。

### 10.4 v6 正文规则骨架（顺序复用 + 自动重锚）

```js
// 书源变量：shg_sess_<bid> 会话 / shg_pos_<bid> 最后成功章 / shg_nxt_<bid> 下一章
sequential = (nxt && cid===nxt) || (cid===pos);      // 顺序阅读零锚定
if (!sess || !sequential) sess = anchorPage(bid,cid); // 导航头抓 readPageBootstrap.readSession
j = readOnce(bid,cid,sess);                            // proof 签名头 + X-Read-Session
// 循环 4 次：readSessionRequired→重锚；browserProofRequired→verify；
// captchaRequired→startBrowserAwait 人工过码后重锚；readHeartbeatRequired→pulse；成功后回写 shg_pos_/shg_nxt_
```

- `concurrentRate` 从 `3/1000` 降到 **`1/1000`**：并发读章会因位置校验互相触发重锚（每章多 2 个请求），降并发后顺序预下载每章仅 1 个请求，总量反而更少、模式更像真人。
- 章节页锚定用 `java.ajax(url + "," + JSON.stringify({headers: navHeaders()}))` 解析 `id="readPageBootstrap">(...)</script>` 后 `JSON.parse`，正则取 `readSession`。

### 10.5 v6 交付验证

| 项 | 结果 |
|---|---|
| LT `--URL` 首章 | 完整正文（proof 复用 + 锚定 + qp）≈4.3s |
| LT `--URL` 下一章 | 顺序路径 2.2s 单请求 |
| LT `--URL` 跳章（第 19→章末再跳） | 自动重锚后完整正文 ≈3.5s |
| LT `--URL` 跳章后下一章 | 再次顺序复用 2.2s |
| LT 关键词「捞尸人」全链 | 搜索 1 本 → 详情（ld+json 简介）→ 目录 8 页 737 章 → 正文完整 |
| LT `check_source` | 通过 1/1 |
| LAN 1122 回读 | 与本地逐字段 ALL MATCH（仅 ruleSearch 键序为 Kotlin 序列化序，sorted 后相等） |
| LAN 1125 保存 | isSuccess；单源回读同样仅键序差异（后续 E 端 WS 调试见 10.6） |

### 10.6 未验证 / 边界

- 游客第 6 章起的**真机滑块交互链路**（弹窗→拖动→✓→自动续读）未在 MCP 调试里触发（避免占用户设备弹窗），代码路径与 v5 同机制；用户实测时如遇「连续 5 章后弹滑块」属站点设计。
- 登录后是否放宽 5 章滑块频率未测（无账号）；`/user/activity/pulse` 直连返回 403「请求无效」（浏览器还要别的上下文），heartbeat 分支做成尽力而为，不影响主链。
- E 端 WS 全链路调试依赖 E 版 LAN(1125/1126) 在线；离线时仅以 LAN 保存+单源回读为准。
