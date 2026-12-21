# 方法 - 路径式搜索、发现卡片空文本链接与目录末页无 href（错层小说网 cuoceng.org）

> 蓝本：错层小说网 https://www.cuoceng.org （261221，LT MCP + E WS 1126 双端实测）
> 成品：examples/错层小说网_www.cuoceng.org.json

## 一句话

SSR 小说站常见「路径式搜索 `/book/so/{kw}/{page}.html` + 列表统一 `.bookbox` 12 本/页 + 首页另套 DOM」。本次三个要点：①首页卡片封面 `<a>` 在标题 `<a>` 前面且文本为空，按“第一个匹配链接”取链会整条丢书（78→84）；②目录末页 `a#linkNext` 节点仍在但无 href；③`/book/so?searchkey=` 与 `/search?searchkey=` 都返回 401 空 body，这不是登录门也不是加签门，真正可用的入口是路径 URL。

## 1. 站点与入口速查

- 域名 `https://www.cuoceng.org`（错层小说网），Cloudflare 之后，页面底部注入 `challenge-platform/scripts/precursor/main.js`；App OkHttp + 桌面 Chrome UA 正常 200。
- 无登录、无发布页（全站未见「登录 / 注册 / 发布页 / 最新网址」字样）→ 按项目约定不写 `loginUrl/loginUi/loginCheckJs`。
- 搜索：`GET /book/so/{URL编码关键词}/{页码}.html`（第 1 页 `/1.html` 也有效），12 条/页。
  - 搜索页 `/book/so.html` 表单 `action="/search" onsubmit="return handleSearch(this,null)"`，靠 JS 改写跳转；直接 `GET /book/so?searchkey=…` 或 `/search?searchkey=…` 返回 **401 空 body**（App `java.ajax` 得长度 0、Firecrawl 报 401）。**不是登录门也不是要加签，走路径 URL 即可。**
- 发现：
  - 分类 `/book/category/{uuid}/{{page}}.html`（18 个分类 UUID 在 `/book/category/catalog.html` 的 `.class ul li a`）；
  - 榜单 `/ranking/{hits|words|guru|create|update}/{{page}}.html`（页面显示名：读者倾心榜 / 字耕里程榜 / 笔耕不辍堂 / 新玉初藏阁 / 墨迹未干栏）；
  - 全本 `/book/finish/{{page}}.html`；
  - 首页 `/?page={{page}}`（站点忽略 page 参数，见 §4）；
  - 第 1 页 `/x/1.html` 与 `/x.html` 都有效，因此可统一写 `/{{page}}.html` 模板。
- 详情 `/book/{uuid}.html`；目录 `/book/chapter/{uuid}.html`（后续 `/book/chapter/{uuid}/{page}.html`，500 章/页）；正文 `/book/{uuid}/{chapterUuid}.html`（单页，无内容分页）。
- `javascript/pc.js` 对桌面 UA 只有 1 字节 `\n`，`javascript/mobile.js` 才是 5KB 混淆脚本；不影响直接用路径 URL 搜索。

## 2. 规则定式（LT + E 双通）

- `header` 只放 `User-Agent` + `Accept-Language`；不要写 `Accept-Encoding`，不要把 UA 再写进 URL 选项（避免重复头）。
- `searchUrl`: `https://www.cuoceng.org/book/so/{{encodeURIComponent(key)}}/{{page}}.html`
  （关键词在路径段，用 `encodeURIComponent` 显式编码，`/`、空格也安全）。
- `ruleSearch`（bookList `.bookbox`）：
  - name `h2.bookname a@text`；bookUrl `h2.bookname a@href`
  - author `class.author.0@text##^\s*作者[：:]\s*`；wordCount `class.author.1@text##^\s*字数[：:]\s*`
    （**CSS 选择器不支持 `.0` 数字索引，索引用 Default 语法** `class.author.0@text`）
  - lastChapter `div.cat a@text`；intro `div.update@text##^\s*简介[：:]\s*`；搜索结果无封面（coverUrl 留空）。
- `ruleBookInfo`：
  - name `h1.booktitle@text`；author `.booktag a.red@text`
  - kind `@js` 读 `.booktag`：`a.blue` = 分类，`span` = 字数 / 阅读 / 状态，用 `' / '` 连接
  - wordCount `class.booktag@tag.span.0@text`；intro `.bookintro@text`；coverUrl `.bookcover img@src`
  - tocUrl `.chapterlist a[href*="/book/chapter/"]@href`（详情页只有“查看全部章节”这一条 `/book/chapter/` 链接）
  - lastChapter `a.bookchapter@text`；updateTime `p.booktime@text##^更新时间[：:]\s*`
- `ruleToc`：
  - chapterList `#allchapter dd`；chapterName `a@text`；chapterUrl `a@href`
  - nextTocUrl `a#linkNext@href`
  - **末页 `a#linkNext` 仍存在但无 href**（文字“没有了”，此时 `a#linkPrev` 指向前页），`@href` 为空自动停止；分页 URL `/book/chapter/{id}/{page}.html`。
- `ruleContent`: `#content@p@text||#content@text`（App 实测按 `<p>` 逐段换行；`<p>` 缺失时回退 `#content@text`）。
- `bookUrlPattern`: 只认详情 `/book/{UUID}.html`：
  `^https?://(?:www\.)?cuoceng\.org/book/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\.html(?:[?#].*)?$`
  （不匹配 `/book/chapter/{uuid}.html` 与章节页 `/book/{uuid}/{chapterUuid}.html`，避免搜索 / 发现 URL 被误判为详情）。
- `concurrentRate`: `1/800`；页面未见明文搜索间隔提示，按用户要求**不主动探测频率**，只降速。

## 3. 新坑 1：发现页卡片“空文本封面链”吞书（78→84）

- 现象：首页 `ruleExplore.bookList` 只出 78 条，8 条「热门小说推荐」全部缺失，首条变成排行榜的《斗破苍穹》而不是首页第一本《诸神愚戏》。
- 根因：App OkHttp 拿到的首页 `.item` DOM 中，封面 `<div class="image"><a href="/book/{uuid}.html"><img ...></a></div>` 排在 `<dl><dt>` 标题链接之前，**封面 `<a>` 没有文本**。`bookLink()` 按“第一个 href 匹配 `/book/{uuid}.html` 的 `a`”返回 → name 为空 → `add()` 整条丢弃。
- 修法：遍历匹配链接，**优先返回 text 非空的那个**（`String(a.text()).replace(/\s+/g,'').length>0`），没有带文本的匹配才回退第一个。
- 通用教训：凡卡片内存在多个指向同一本书的 `<a>`（封面链 + 标题链、图片链 + 文字链），选链必须“优先取有文本的链接”，不能只认第一个匹配。

## 4. 新坑 2：首页单页发现入口的翻页守卫

首页 URL 写 `https://www.cuoceng.org/?page={{page}}`（站点忽略 page，永远回首页）。在 `ruleExplore.bookList` 的 @js 里先判：

```js
var m=String(baseUrl||'').match(/[?&]page=(\d+)/);
if(m&&parseInt(m[1],10)>1)return list;   // list = 空 ArrayList
```

→ 发现页第 2 页取到 0 条自然停止，避免滚动时重复追加同一页。

## 5. 双版本列表 @js 定式（LT + E）

```js
var list=new Packages.java.util.ArrayList();
...
list.add(JSON.stringify({n:name,u:url,a:author,k:kind,i:intro,c:cover,l:last}));
return list;
```

字段规则 `$.n` / `$.u` / `$.a` / `$.k` / `$.i` / `$.c` / `$.l`。**不要直接返回 JS 对象数组**（E 版 `getElements` 无 NativeArray 分支会 ClassCastException，表现为列表为空）。首页 DOM 与 `.bookbox` DOM 在同一个 bookList 里用 `d.select('.bookbox').size()>0` 分支，两个入口共用 `ruleExplore`。

`ruleExplore` 的 @js 里还应用 `RE=/^(?:https?:\/\/[^\/]+)?\/book\/[0-9a-fA-F-]{36}\.html$/` 过滤链接、`seen` 去重（首页“最近更新”同一本书会出现多次），并统一 `name.replace(/\s+/g,' ').trim()` 压平简介 / 名前换行。

## 6. 环境与验证提醒

- 沙盒直连该站会间歇 `ConnectionResetError(104)`（TLS 握手阶段被 Cloudflare 侧 reset），而设备 OkHttp（同一桌面 Chrome UA）连续正常 → **不能以沙盒直连可达性判断站点不可用**；用 MCP `debug_source` / `eval_js` 的 `java.ajax` 做真实连通性检查。
- 沙盒无 curl 时用纯 Python `ssl+socket` 抓页（设 `Connection: close`，按 `Content-Length` 提前结束避免挂死）。
- 正文中随机出现“武动乾坤”等字样是站点源文本自带水印（SEO 混淆），非提取错误，未做替换（避免误删正常文本）。

## 7. 本次实测记录（261221）

- `source_lint.py` 静态门禁全通过；`node --check` 两段 @js 语法通过。
- LT(MCP) `debug_source 斗破苍穹`：搜索 1 条 → 详情（名 / 作者 / 分类 / 字数 / 简介 / 封面 / 目录链接）→ 目录 4 页 1663 章（500/页，nextTocUrl 自动续翻）→ 正文（段间换行）全绿。
- LT 发现：`::?page=1` 84 条（首条《诸神愚戏》作者 / 封面 / 简介齐）；`::?page=2` 0 条（守卫生效）；`::分类/1.html` 12 条；`::ranking/hits/2.html` 12 条（详 / 目 / 正文全绿）；`::book/finish/1.html` 12 条。
- `check_source` 1/1 通过。
- 双端 LAN（LT 1122 带 `x-legado-token` / E 1125 免令牌）`/saveBookSource` 成功，`/getBookSource` 回读与本地源 24 字段 0 diff（仅多出运行时默认字段）。
- E 版 WS 1126 `/bookSourceDebug`：`::分类/1.html` 全链路绿、`::?page=1` 84 条全绿、搜索「斗破苍穹」1 条 → 目录 1663 → 正文全绿。

## 8. 列表封面补抓（261221 用户反馈「搜索和发现列表封面不显示」）

- 根因：搜索 / 分类 / 榜单 / 全本页的 `.bookbox` HTML 完全没有 `<img>` / `data-src` / `background-image`；封面只在详情页 `.bookcover img` 里出现，且封面文件名是另一套 UUID，不能由书籍 UUID 推导（实测 `img.cuoceng.com/novel/bookCover/webp/{bookUuid}.webp` 返回 404）。所以列表封面必须从详情页取。
- 方案：`ruleSearch.bookList` / `ruleExplore.bookList` 统一改成 `@js`：
  1. 解析列表项成 JS 数组 `arr`（`n/u/a/k/w/i/c/l`）。
  2. `fillCovers()`：对 `c` 为空的条目读 `cache.get('cc_cov_' + 绝对URL)`；未命中的 URL 批量 `java.ajaxAll(miss, true)`，逐个取 `String(rs[j].body())` → Jsoup.parse → `.bookcover img@src` 取封面，并顺带用 `.booktag a.blue@text` 取分类。
  3. 写缓存 `cache.put(key, JSON.stringify({c:cv,k:kd}), 604800)`（7 天）；读时兼容旧的纯 URL 缓存值（`c.charAt(0)==='{'` 分支）。
  4. 返回 `new Packages.java.util.ArrayList()`，每项 `JSON.stringify(arr[z])`；字段规则全部用 `$.n / $.u / $.a / $.k / $.w / $.i / $.c / $.l`（LT / E 两版通用）。
- 坑 1：`java.ajaxAll(urls, true)` 返回 Java `StrResponse[]` —— `rs.length` 可用、`rs[j]` 取值、**正文必须 `rs[j].body()`**（直接 `String(rs[j])` 只有约 117 字符的响应头摘要，不是 HTML）；返回顺序与入参一致（实测 3 本与 12 本标题-封面一一对应）。
- 坑 2：`fillCovers()` 写完必须真的调用 —— v2 初版在 `ruleSearch.bookList` 里漏了 `fillCovers();`（`ruleExplore` 两处都调了）。现象：搜索列表 12 条但封面空，且列表解析耗时没有增加（没有任何补抓请求）。检查解析耗时是否包含补抓时间 / 临时加 `java.log` 即可一分钟定位。
- 坑 3：缓存值升级成 JSON 后仍要兼容旧纯 URL 值，否则旧缓存条目会被跳过或取错。
- 性能：首次加载 12 本需补抓 12 个详情页，调试实测 3~12 秒（随站点波动）；同一本书缓存命中后 0.1~0.5 秒。`concurrentRate` 从 1/800 临时改 4/1000 实测对 `ajaxAll` 没有提速（瓶颈是站点/CF 响应，不是并发限速），最终保持 1/800。
- 实测：LT MCP debug 搜索「斗破苍穹」→ 1 条带封面 + 分类「玄幻」；分类发现 12 条 → 首条带封面；再次进入缓存秒开；`check_source` 1/1；E WS 1126 搜索与分类发现同样带封面。双端 LAN 1122 / 1125 回读 0 diff。

## 9. 261221 后续回退：列表不要封面（v4）

- 用户反馈「读取详情页的封面太慢了，列表页本身没封面那就不要封面了」→ v4 撤回 §8 的 `fillCovers`：`ruleSearch` 恢复纯 CSS `.bookbox` 规则，`ruleExplore` 的 @js 去掉 `java.ajaxAll` / `cache` / `coverUrl` 字段（仍保留 `$.w` 字数和首页 kind 解析）。
- 效果：搜索列表解析从 3~12 秒回到 0.02 秒（列表页 12 条 0.09 秒）；详情页 `ruleBookInfo.coverUrl` 照常显示封面。
- 经验：列表页本身不含封面时，**不要为了列表封面给每条书补抓详情页**——N 本书就是 N 次额外请求（受单域并发与站点响应影响会到秒级～十秒级，用户会嫌慢）。如确实要做，必须先用实际耗时告知代价，并加缓存；否则直接留空 coverUrl 更合适。
- 验证：LT MCP 搜索「斗破苍穹」/发现分类均恢复快速（封面链接为空）；`check_source` 1/1；E WS 1126 搜索通过；双端 LAN 1122/1125 回读 0 diff。
