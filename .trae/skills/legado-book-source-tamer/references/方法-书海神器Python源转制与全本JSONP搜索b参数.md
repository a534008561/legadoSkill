# 方法：书海神器 Python 书源转制与全本小说网 JSONP 搜索 b 参数

> 261231 实战：`com.shuhaishenqi` 书海神器 v14.0（APKPure 标题“小说阅读神器”）XAPK → Legado 3.0 书源《书海神器·全本小说网》
> 成品：`/sdcard/Download/DSH-Go/书海神器_全本小说网.json`；案例：`/sdcard/Download/DSH-Go/书海神器_全本小说网_制作案例.md`
> 验收：source_lint 全过 → MCP 真机离线解析真实页 → MCP check_source 1/1 → debug 搜索 50 条/详情/目录 14 章/正文全绿 → 发现 200 本全绿 → LT 1122 + E 1125 回读 diff0 → E 1126 WS 搜索命中 → E 1125 目录 204 章 + 首章 2892 字。

## 1. 先给应用定性：不是普通 Legado 改版，书源是 Python 脚本

- XAPK 解出 base：`com.shuhaishenqi.apk`（25MB），manifest 应用名“书海神器”，包名 `com.shuhaishenqi`，v14.0（versionCode 14）。
- `assets/default_book_sources.json.gzip` 扩展名是 `.gzip`，实际内容是 **Base64 文本**，解码后是 gzip，再解压才是 JSON：
  ```python
  raw = open('default_book_sources.json.gzip','rb').read()
  data = gzip.decompress(base64.b64decode(raw))  # {"group":"默认书源","bookSource":[],"pySource":[...]}
  ```
- 该 APK 的 `bookSource` 数组为空，书源全部在 `pySource`（默认 24 个，16 个启用），每个源的 `js` 字段其实是 Python 源码。不要再去找标准 Legado `defaultData/bookSources.json`；本应用也没有书城独立后端（书城 WebView 默认 qidian）。
- 选择启用源 `17_全本小说` 作为转制对象：Enabled=True、Request Delay=1000ms、站点 `https://quanben-xiaoshuo.com/`，从页面 HTML 重建 Legado 规则。
- 同类应用先检查 APK 的 `bookSource` 是否为空，再解 `pySource` 的 Base64+gzip；这能避免一开始误以为内置源是 JS/JSON。

## 2. 全本小说网页面规律

- 详情 URL：`/n/{slug}/`；目录：`/n/{slug}/xiaoshuo.html`；章节：`/n/{slug}/{n}.html`。
- `bookUrlPattern` 要只匹配详情页：`^https?://(?:www\.)?quanben-xiaoshuo\.com/n/[A-Za-z0-9_-]+/(?:[?#].*)?$`；否则搜索 JSONP / 目录 / 章节 URL 会被误判。
- 详情页 schema.org 标记很完整：`h1[itemprop=name]`、`span[itemprop=author]`、`span[itemprop=category]`、`span[itemprop=keywords]`、`img[itemprop=image]`、`a[itemprop=url]`（目录链接）、`.articlebody`（简介）。
- 目录单页：`[itemprop=itemListElement]`，字段 `span[itemprop=name]@text` + `a[itemprop=url]@href`；真实网站没有目录分页。
- 分类页：`[itemprop=itemListElement] a[itemprop=url]`，每页 200 本；分页 `/category/{slug}-{page}.html`，**`-1.html` 实测与无后缀首页等效**；频道页 `nanshengxiaoshuo` 等同样支持 `-1.html`。字母页 `/letter/A.html` 有 300 本，条目同样是 `itemprop=itemListElement`，但 A-Z 导航也使用该属性，必须只保留 `href` 以 `/n/` 开头的条目。
- 首页“资料类别”给出完整频道树：男生小说 12 类、女生小说 6 类、在线书库 3 类、字母索引 A-Z。真实站点没有二级分类页面；频道→分类即全部层级，不要臆造三级。
- 正文：`#articlebody` 内有 `<span id="ad"></span>` 和 `<!--PAGE n-->` 分段注释；现代章节一次响应包含全部 PAGE 段，不是 URL 分页。**不要设置 `nextContentUrl`**，因为章节页底部的“下一章”就是 `rel=next`，误设会把下一章拼进正文。用 Jsoup 取 `#articlebody`、移除 `#ad`、删除 `<!--PAGE n-->` 即可。

## 3. JSONP 搜索与 b 参数混淆（本案例核心新坑）

- 搜索页 HTML 内嵌 JS：
  ```js
  function base64(_str){
    var staticchars="PAhw7UT1B0a9kQDKZsjIASmOezxYG4CHo5Jyfg2b8FLpEvRr3WtVnlqMidu6oN";
    ...
  }
  script.src='/?c=book&a=search.json&callback=search&t='+Date.now()
    +'&keywords='+keywords
    +'&b='+encodeURI(base64(encodeURI(keywords)));
  ```
- 算法四步：
  1. `enc = encodeURI(keyword)`（中文变为 `%E4%BC%A0%E5%A5%87` 形式）；
  2. 逐字符查 `staticchars`：找到则取 `(idx + 3) % 62` 的字符，找不到（`%` 不在池里）保留原字符；
  3. 每个编码后字符前后插入一个字符池字符（客户端原函数是随机，书源可确定性生成，服务端只取每 3 个字符中间那位）；
  4. `b = encodeURI(b0)`。**关键坑**：第一次只对 `b0` 调用了 encodeURI，忘了包住 `%`，服务端返回“没有搜索到”，看起来像关键词无书；正确做法会把每个 `%` 再编码成 `%25`。
- 书源纯 ES5 实现（已实测）：
  ```js
  function QB_searchUrl(key){
    var cs="PAhw7UT1B0a9kQDKZsjIASmOezxYG4CHo5Jyfg2b8FLpEvRr3WtVnlqMidu6oN";
    var enc=encodeURI(String(key)), b="";
    for(var i=0;i<enc.length;i++){
      var ch=enc.charAt(i), idx=cs.indexOf(ch);
      var code=(idx<0)?ch:cs.charAt((idx+3)%62);
      b+=cs.charAt((i*7+3)%62)+code+cs.charAt((i*11+5)%62);
    }
    b=encodeURI(b);
    return "https://quanben-xiaoshuo.com/?c=book&a=search.json&callback=search&t="+Date.now()
      +"&keywords="+enc+"&b="+b;
  }
  ```
- 响应是 `search({"id":0,"content":"<div class=book>..."});`，一页最多 50 条；`content` 是带转义的 HTML 字符串。解析：
  1. `indexOf("(")` / `lastIndexOf(")")` 截出 JSON；
  2. `JSON.parse` 后取 `.content`；
  3. `Jsoup.parse` → `div.book` → `h1 a`（书名，内部有 `<span style=color:red>` 高亮，用 `.text()` 自动去标签）、`span[itemprop=author]`、`p a[href]`（分类）、`div.description`（简介）；
  4. 返回 `java.util.ArrayList`，每项 `JSON.stringify`，规则字段用 `$.name`/`$.bookUrl` 等，Team/E 双版稳定。
- 不要用 Python 只测“能返回 200”就认为 b 正确；无结果 JSONP 也是 200，且只回 108 字节“没有搜索到”。应有结果长度数万字节并解析出 50 本。

## 4. 风控：没有测频率也可能把站点打到超时

- 现象：短时间手工请求首页、分类、详情、搜索后，站点 `74.207.253.89:443` 对当前出口 IP 连续约 8 分钟 TCP connect timeout；此时 shell、Team（MCP debug）、E（WS）都超时，而其他站点正常；静置约 8 分钟后自行恢复。
- 结论：**不要主动探测搜索频率**。本案例只做过必要关键词验证，依然出现了临时不可达；因此书源采用保守限速：
  - `concurrentRate="1,1200"`（对齐内置源 1000ms 请求间隔）；
  - 搜索入口 JS 会话级最小间隔 2200ms（`source.put('qb_search_ts', ...)` + `Thread.sleep`，只影响搜索，不拖慢目录/正文）。
- 站点不可达期间的验证方法：趁早把真实页面保存到本地；**Legado MCP `eval_js` 支持把整页 HTML 内联为 JS 字符串**（实测 56KB 参数可过，未截断），调用书源 jsLib 函数直接解析：
  - 真实 JSONP 搜索页 → `QB_parseSearch` 返回 50 条；
  - 真实分类页 → `QB_parseExplore` 返回 200 条；字母 A 页 300 条；
  - 真实章节页 → `QB_cleanContent` 3139 字符、PAGE/ad 清零；
  - 真实目录页 → 45 章。
- 注意：`eval_js` 里 `java.readFile('/sdcard/...')` 实测返回 null，不能读手机存储；离线验证要么内联 HTML，要么走其他可读通道。先离线吞页面，恢复后只跑一遍 `debug_source` 全链路，减少站点压力。

## 5. 发现页 select 与动态登录面板

- `exploreUrl=@js:QB_explore(infoMap)`，读取 `infoMap['频道']`；select 的 `action` 必须是单字符串 `java.refreshExplore();`；`chars` 用数组、`default` 单值。
- 本案例 4 个频道生成结果：
  - 男生小说 15 项（1 select + 1 标题 + 13 URL：全部 + 12 类）
  - 女生小说 9 项（7 URL）
  - 在线书库 6 项（4 URL）
  - 字母索引 28 项（26 URL）
  - 全量 JSON 检查无 emoji（`/[\uD800-\uDFFF]/` 为 false）。
- 这次登录 UI 采用**动态按钮数组**：`loginUi="@js:QB_rows()"`，`QB_rows()` 定义在 `loginUrl`（与 笔芯阅读/卿读小说 同类双版本已验证用法一致）；按钮只有 `检查登录状态`、`测试站点延时`、`无需登录说明`，状态和 ms 回填到按钮文字，`reLoginView(true)` 失败回退无参调用。`loginUrl` 中函数负责三段 Toast（开始→结果含 ms→完成），`source.put` 记录状态；真实首页响应包含“全本小说网”才判活，不碰搜索端点。
- 站点无登录要求、无发布页、无可达镜像域时，明确在 `bookSourceComment` 写“无发布页/无需登录/无可用镜像”，不要为了按钮数量伪造线路；页面只保留真实可用的运维按钮。

## 6. 双版本验收易错点

- 列表协议：所有 `@js` 列表统一 `java.util.ArrayList`，每项 `JSON.stringify({...})`，字段规则 `$.key`；不要返回原生 JS 数组或 NativeObject。
- 保存：成品约 14KB，走 LAN 字节级直传而非手打 MCP 长 JSON：
  - Team：`POST http://<ip>:1122/saveBookSource` 头 `x-legado-token`，body 为单对象；
  - E：`POST http://<ip>:1125/saveBookSource`（无需 token），单对象；
  - 回读只用 `GET /getBookSource?url=`，E 绝不 `getBookSources`。
- E 1126 WS `/searchBook`：发 `{"bookSourceUrl":"https://quanben-xiaoshuo.com","key":"传奇"}`，会全源聚合、逐帧累计推送（observed frames 1..55 total 20→1097），必须循环收帧并按 `origin`/`originName` 过滤；E 全局结果有跨源去重，本源 47 条是 Team 原始 50 条的子集（缺 3 条同名书），无错条/多余条。**不要拿 E 全局去重后的数量直接判书源少 3 条**。
- E 1125 整源集成：`saveBook`（搜索返回的对象原样 POST）→ `GET /refreshToc?url=` → `GET /getChapterList?url=` 204 章 → `GET /getBookContent?url=&index=0` 2892 字 → `POST /deleteBook` 同对象清理 → `GET /getBookshelf` 复查零残留。目录里相对章节 URL 在 E 版可正常读正文，无需硬改绝对 URL。
- `java.readFile` MCP 路径坑、E 搜索去重坑、站点 8 分钟出口超时坑，是这次新增的三个可复用经验。

## 7. 验收清单（下次照抄）

1. 本地 `node --check` 全部 JS 块；
2. `source_lint.py` 静态门禁；
3. 真机 `eval_js` 内联真实页面验证每个解析函数和数量（搜索 50/分类 200/字母 300/目录 45/正文无 PAGE/ad）；
4. 真机 `eval_js` 验证 4 个频道生成数组、select.action 类型为 string、无 emoji、无函数名冲突（jsLib∩loginUrl=空）；
5. `debug_source` 搜索关键词跑完整链路（搜索→详情→目录→正文）只做一次；
6. `debug_source` 发现 URL 跑一次；
7. `check_source` 1/1；
8. LAN 1122 + 1125 保存并逐字段回读 diff0；
9. E 1126 WS 搜索命中（注意全局去重与多源帧）；
10. E 1125 saveBook→refreshToc→getChapterList→getBookContent→deleteBook 整源闭环。

## 8. 261231 v1.1 增补：发现字段、目录直达、站点慢连接与 E 版 loginCheckJs 坑

用户实测反馈后定位并修复，成品升级到 v1.1（19KB，Team 1122/E 1125 双端 diff 0，check_source 1/1）。

- **发现列表只有书名**：根因不是站点没字段，而是 `QB_parseExplore` 把 author/kind 全写空。频道聚合页 `/category/nanshengxiaoshuo.html`（135 本，12 个 `.box` 每类 12 本）和首页（36 本）HTML 原生含 `itemprop=author` 与分类；分类分页页 `/category/{slug}-N.html`（200 本/页）原生只有书名。解析器必须 `QB_parseExplore(result, baseUrl)`，作者取 `li [itemprop=author]`，分类依次取 `li a[href^="/category/"]` → 祖先 `.box_title` → 页面 `h1`（频道名/字母索引要排除后作为兜底）。发现入口优先放“首页推荐（含作者）/全部精选（含作者）”，分类列表明确标注“站点仅书名”。
- **目录少不是漏页**：目录页无分页无 JS，抽样《民国》45 章与外部同书目录一致，《传奇：技能叠万倍…》18 章，《雷峰塔奇传》14 章（短篇古典）；站点多为新书/短篇，属站点数据。
- **详情频繁失败**：站点偶发 TCP connect 很慢（实测 7.2s；偶发 >15/25s 超时），短时多次会一段时间不可达，不是选择器问题。结构性减请求：搜索/发现 `bookUrl` 直接给 `/n/{slug}/xiaoshuo.html`，打开只需 1 次主请求拿目录；`ruleBookInfo.init=@js:QB_bookInit(result, baseUrl, java, book)` 仅在 `book.intro` 为空时 `java.ajax(detailUrl, 6000)` 补抓详情，失败回退目录 HTML；`tocUrl=@js:QB_tocUrl(result, baseUrl)` 保证目录页返回自身、旧详情 URL 仍能解析目录。`bookUrlPattern` 需同时允许 `/(?:xiaoshuo\.html)?`。限速降为 `4/30000`，搜索最小间隔 3000ms。
- **E 版 loginCheckJs 不能赌**：曾把网络重试用 `loginCheckJs=QB_retry();` 实现（用 `result.code()===500` 判定失败、`java.ajax(u,20000)` 重试、`new Packages.io.legado.app.help.http.StrResponse(u,body)` 返回），Team 源码语义可行，但 legado-E 实测 `ReferenceError: result 未定义`，导致 refreshToc/详情全挂。跨端书源不要依赖 loginCheckJs 的重试；已移除该字段；同时验证 `java.ajax(url, 6000)` 的第二参是 callTimeout（可限制补抓耗时）。
- **MCP debug_source 前缀纠正**：Team 3.26123012 源码 `Debug.kt` 实测：`::URL` 才是发现页 `exploreDebug`；`++URL` 是直达目录页 `DirectBookDebug(content=false)`；`--URL` 是直达正文。之前“++走发现页”的笔记在本版不成立。
- **真机验收**：`::首页` 36 条全部带作者/分类，详情 init 补出简介/封面，目录 18 章、正文全绿；`::男生频道` 135 条，首本目录 45 章；E 1125 新目录 URL 整源 45 章 + 2606 字、旧详情 URL 14 章均全绿。
