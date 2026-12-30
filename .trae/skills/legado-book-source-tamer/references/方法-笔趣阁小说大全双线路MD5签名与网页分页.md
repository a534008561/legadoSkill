# 方法：笔趣阁小说大全 6.2.9389.019 双线路书源（API MD5 签名 + 网页全文分页）

> 261230 实战沉淀。蓝本：`biquge.books.novel` v6.2.9389.019（versionCode 69，XAPK，base APK 24MB）。
> 成品：`笔趣阁小说大全_6.2.9389.019.json`（29.5KB，bookSourceUrl=`https://qbmfxs.com`）。
> 验证：source_lint 全过 → LAN 1122 落库回读一致 → MCP check_source 1/1 → MCP debug_source 线路一全链路全绿 → 线路二 搜索→详情→目录→正文分页已验 → E 1125 落库 + 1126 WS searchBook 命中 + getChapterList 351 章 + getBookContent 首章全绿。

## 1. APP 分析（MT MCP）

- XAPK 解出 `biquge.books.novel.apk`；MT `mt_apk_workspace_open` 拿 workspaceId（临时）。
- `mt_apk_search_structured` dex_strings 搜 `qbmfxs` / `wtzw` 直接命中两个入口类：
  - `com.sml.newnovel.tools.SAX`：线路一 APP 接口（`https://api-bc.wtzw.com` 列表/分类，`https://api-ks.wtzw.com` 目录/正文）。
  - `com.sml.newnovel.tools.OneQINovel`：线路二 网页（`https://m.qbmfxs.com`，`https://img.qbmfxs.com` 封面）。
- `NovelApp.sourceOne/sourceTwo` + `SearchViewModel.search`：`ONLY_ONE` 走 `pase01` → SAX（线路一），`ONLY_TWO` 走 `search` → OneQINovel（线路二）；默认两个 true=ALL（详情/目录各分支同样按 getSourceType）。
- `ReadBookViewModel.loadeContent$lambda$6`：正文 `SAX.decrypt(content, "242ccb8230d709e1")` → `new String(bytes, UTF-8)`。
- `SAX$1` 的 header（原样）：channel=qi-appstore_wm、app-version=5070020、application-id=com.yueyou.cyreader、platform=ios、reg=随机 1900000000~2000000000、is-white=1、net-env=1、AUTHORIZATION=""。
- `OneQINovel$1` 拦截器：`Referer: https://www.zz123.com/list/mszm.htm`、UA=`Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/92.0.4496.3 Safari/537.36`。→ 书源 header 用这个 UA。

## 2. 线路一：SAX API 的 MD5 签名（本次第一坑）

`SAX.getSign(Map)`：把 map 的 key 按 Java TreeMap 字典序（大写 `AUTHORIZATION` 排最前）排序，拼 `k1=v1k2=v2...`（无分隔符）再 append `sign_key="d3dGiJc651gSQ8w1"`，取 MD5（小写 32 hex）。

**每个请求要两套签名**（缺一不可）：
1. query 的 `sign=`：只对业务参数（wd/page、id、category_* 等）排序拼接后 MD5。`sign` 本身不参与。
2. header 的 `sign`：对 header map **再加 `qm-params:""`** 排序拼接后 MD5（含随机 `reg` 值）。顺序：AUTHORIZATION, app-version, application-id, channel, is-white, net-env, platform, qm-params, reg。
   最后同时发 `sign: <hex>` 与 `qm-params: ""` 两个头。`User-Agent` 不进签名 map。
- `reg` 每次随机（1900000000≤x≤2000000000）重算一次 header sign，不能复用一个固定值。
- Legado 写法：`@js:` 返回 `url + ',' + JSON.stringify({headers: {...含签名...}, timeout:15000})`。`java.md5Encode` 可用且就是小写 md5（实测 value 'abc'→900150983cd24fb0d6963f7d28e17f72）。
- 错误对照：不签名/签名错 → `{"errors":{"code":"44010120","title":"验签失败"}}`；`api-bc.wtzw.com/` 根路径 200 0 字节不等于死。

接口表（全部 GET，`base=api-bc`，detail=api-ks）：
| 用途 | path | 参数 |
|---|---|---|
| 搜索 | `/api/v7/search/words` | wd, page（输入 1→返回 meta.page=0，0-based 只是展示；total_page 50） |
| 详情 | `/api/v5/book/detail` | id |
| 分类树 | `/api/v5/category/index` | tab_type=1 男频 / 2 女频 |
| 分类列表 | `/api/v5/category/get-list` | category_type, category_id, page, over, word, sort |
| 目录 | detail `/api/v1/chapter/chapter-list` | id → data.chapter_lists[] {id,index,title,words} |
| 正文 | detail `/api/v1/chapter/preload-chapter-content` | id, chapterIds → data.chapter_contents[0].content（base64+AES） |
| 榜单 | `/api/v1/leader-board` | tab_type, rank_type |
| 书城 | `/api/v5/book-store` | tab_type, part |

- **sort 数值**（实测 stat_params.sorttype）：1=hot、2=score、3=latest、4=new、5=algorithm（默认）；`over=0` 完结、`-99` 全部；`word=-99`。
- **正文 AES**：base64Decode → bytes 前 16 = IV、其余 = 密文；`AES/CBC/NoPadding`；key=`242ccb8230d709e1`（16 字节，全站固定，APK 明文常量）。解出是 UTF-8，尾部用 0x0E 等控制字节填充 → `.replace(/[\u0001-\u0008\u000b\u000c\u000e-\u001f]/g,'')`。Rhino 用 `Packages.javax.crypto.spec.IvParameterSpec(raw,0,16)` + `Arrays.copyOfRange(raw,16,len)` + `SecretKeySpec` + `Cipher.getInstance('AES/CBC/NoPadding').init(2,...)`。**不要用 SecretKeyFactory（重载歧义）**。
- 搜索 book 字段：id/title/author/intro/image_link/sub_title/words_num/latest_chapter_id/score/...；`title`/`author`/`intro` 里有 `<font color=...>` 高亮，要 `String.replace(/<[^>]*>/g,'')` 清洗；`words_num` 数字→自己换算 `Math.round(n/1000)/10+'万字'`。搜索无 latest_chapter_title（lastChapter 留空）。

## 3. 线路二：OneQINovel 网页（本次第二坑：APK 的搜索方法是死的）

- 站点：`https://m.qbmfxs.com`（`qbmfxs.com` 301→m）。网页 HTML 与 APK 的 `OneQINovel` 匹配：`/search?kw=...&p=N`（input name=kw）；`/book_1/{id}` 详情；`/list_1/{id}/{page}` 目录；`/book_1/{id}/{seq}` 章节；章内分页 `/book_1/{id}/{seq}/{sub}`。
- ★ **APK 的 `OneQINovel.search` 还在用 `/searchAjax?kw=&p=` → 现在 404「出错了」页**，别照抄。真实搜索页是 `/search?kw=`（HTML 20本/页，分页链接 `/search?kw=&p=2`）。
- 详情页用 `div.book-intro h1`、`div.author`、`div.type`、`div.award`（含字数）、`#in-details` 简介、`div.cover img[data-original]`、`div.catalog div.title a@href`（= `/list_1/{id}`，**必须补 `/1`**，否则返回 4248B「出错了/网络错误」页）、`div.catalog div.show ul li div.line_1` 最新章节。
- 目录页：`div.catalog > ul > li` 100 条/页；目录项 `p[id]` 文本前带 `<span>序号</span>`（text 要去 `^\d+`）；`select.pagelist option` 是页数；下一页在 `div.chapter_page div.right a`（末页 href javascript:void(0)）。`select.pagelist option` 的 value 最大数即总页数；实测 `ruleToc.nextTocUrl` 的 @js/CSS 两种写法在该引擎里都取不到值，改为 `BQS_toc` 内部按最大页逐页抓全（见第4节）。`tocUrl` 要 `/list_1/{id}/1`。
- 章节页：`div.content p` 为正文；p 里含广告：`【xx】小说免费阅读，请收藏 全本免费小说【qbmfxs.com】`、`阅|读|模|式|或|畅|读|模|式...`、`加载更多` → 全过滤。正文有多页（例：20275 第1章共 7 页），`div.page div.right a` 下一页 → `/book_1/{id}/{seq}/{p+1}`。
- ★ **nextContentUrl 章内翻页判断**：不能用 `next.indexOf(cur+'/')===0`（page2 会断），也不能忘了 absolute URL 带 scheme → 先 `replace(/^https?:\/\/[^\/]+/i,'')` 拿 path，`path.split('/').slice(0,4).join('/')` 得根 `/book_1/{id}/{seq}`，再 `nextPath.indexOf(root+'/')===0` 才 return，否则 ''（最后 subpage 的 next 是下一章 `/book_1/{id}/{next}`，必须拒绝）。这个坑先后写错两次：第一版只 page1→2 通，第二版去 scheme 前比出 20 恒 false。
- ★ **JSoup `.text()` 在 Rhino 返回 Java String**：对它直接 `.replace(...)` 会抛异常，而 `BQS_toc` 外层 `catch(e){}` 静默吞掉→目录列表 0。必须 `String(p.text()).replace(...)`。同坑 `BQS_content` 的 `ps.get(i).text()`。
- ★ **网页线路要手动带 UA+Referer 请求头**（`@js` 返回 url 后接 `,{"headers":{"User-Agent":..., "Referer":"https://m.qbmfxs.com/"}, "timeout":15000}`；`java.ajax(url+','+JSON.stringify(opts))`）。不带头在 App OkHttp 里会 `okhttp3.internal.http2.StreamResetException: stream was reset: INTERNAL_ERROR`（1.2s 异常串当 body）；带 Chrome 92 UA 秒开。全局 header 的 UA 对 `java.ajax` 不自动管时要自己加。
- 发布页 `https://www.cxysb.com/`（程序猿书吧，页面明写“本站的备用域名及备用网站”）：`div.domain-status.success` 里 `div.name` + `a@href`；当前条目 qbmfxs.com/2vdu.com/0xs.net/goboo.cc（success）、1qxs.com（标失败但直接访问 200）。备用站**同模板只改 URL 前缀**：0xs.net→txt_1、goboo.cc→gb_1、1qxs.com→xs_1、2vdu.com→shu_1（都要用 m. 子域，http(s)://m.<host>/...）；搜索也是 `/search?kw=`。用 `BQS_webPrefix` 做映射，通用选择器可跨站。
- 限流：连续快速请求（非搜索）网站会返回 330B/4KB 的「网络错误，请点击刷新按钮重试」页（HTTP 200）→ 不要暴力抓。书源 concurrentRate="1,1500"；调试要慢/等恢复。**不要主动测搜索频率**。

## 4. 书源结构与关键实现

- `bookSourceUrl=https://qbmfxs.com`：先用 `getBookSource` 单条确认未占用。**E 1125 已有 m.qbmfxs.com / www.qbmfxs.com / api-bc / api-ks 旧源**（同一个站被旧任务占过），不能复用它们的主键，否则覆盖旧源；`qbmfxs.com` 无占用。**不要调 E 的 getBookSources 全量**（会崩），只 getBookSource?url= 单条。
- 双线路同一主源：`BQS_LINE` source 变量 1(default)=APP接口、2=网页；`BQS_WEB` 网页当前站；所有 BQS_* 函数都在 jsLib，`@js:BQS_xxx(java, ..., source)` 显式传。
- `searchUrl`: `@js:BQS_searchUrl(java, source, key, page)` → 线路一签名 URL / 线路二 `/search?kw=&p=`+URL 尾 headers（`BQS_webHeaders`）。
- `ruleSearch.bookList` / `ruleExplore.bookList`: `@js:BQS_searchList(java, result, source)` → 返回 `java.util.ArrayList` 元素 `JSON.stringify({name,author,kind,wordCount,lastChapter,intro,coverUrl,bookUrl})`；字段 `$.name...`。JSON 分支 `j.data.books`；HTML 分支用 JSoup `div.template-02 div.show ul a`。**统一 bookUrl** 为 `https://m.qbmfxs.com/book_1/{id}` 等（按 BQS_WEB 和前缀拼）。
- `ruleBookInfo.init`=BQS_bookInfo → `$.name` 等 JSONPath；`tocUrl` 同 bookUrl 路径（线路二会补 /1）。
- `ruleToc.chapterList`=BQS_toc → 线路一 chapter 列表项 url 是 `https://api-ks.wtzw.com/api/v1/chapter/preload-chapter-content?id={bookId}&chapterIds={chapterId}`；线路二 href 绝对化。目录分页改为 `BQS_toc` 内部读 `select.pagelist option` 最大页后逐页抓全（nextTocUrl 置空；实测 nextTocUrl @js 与 CSS 两种写法在该源环境下都没取到值）。`ruleContent.nextContentUrl`=BQS_nextContent。
- `ruleContent.content`=BQS_content：线路一识别 query 的 id/chapterIds → api-ks → AES 解密；线路二 JSoup → 过滤广告。
- `exploreUrl`=`@js:BQS_explore(java, source, infoMap)` → JSON.stringify(out)：3 个 select（频道男频/女频→tab1/2；排序：默认→5/最热→1/评分→2/最新→3/新书→4；状态：全部→-99/完结→0），5 个分组 header + 249 个分类项（**全部来自 /api/v5/category/index 的 category_list，不编造**，0.25 四列，group show_title 独占整行），`{{BQS_eurl(java,tab,ctype,cid,sort,over,page)}}` 带签名现算。257 项（3select+5head+249url），全通过 eval。
- 登录界面 V1（loginUi 静态 JSON 字符串）+ loginUrl 函数（BQL_* 前缀与 jsLib BQS_* 零交集）：14 行：使用说明、当前线路、线路一 APP接口、线路二 网页站点、测试延时（全部网站）、检查登录状态、发布页地址(默认 https://www.cxysb.com/)、一键从发布页获取网址路线、当前网站、网站1~5。每个按钮 action 都有阶段 toast（`jv.longToast` 兜底 `toast`）、action 尾部 `jv.reLoginView(true)` 重建动态 viewName；viewName 用 `(function(){try{...source.get('BQS_LINE')...}catch(e){return '兜底'}})()` 每渲染重算。无账号登录（游客免登录）→ 检查登录状态按钮只做线路可用性探测+说明。
- `bookUrlPattern=^https?://(?:m\.|www\.)?(?:qbmfxs\.com|0xs\.net|goboo\.cc|1qxs\.com|2vdu\.com)/(?:book_1|txt_1|gb_1|xs_1|shu_1)/\d+/?$`（只匹配详情页，不匹配章节页）。
- header JSON 只有 User-Agent（Chrome 92 Windows）+ Accept-Language；不要写 Accept-Encoding（会关透明解压）。
- 首页 debug：线路一 关键词总裁：0.17s search 11→0.8s detail→0.14s toc 351→0.2s content 1.8s full 全绿。线路二：0.32s search 20→0.7s detail→toc 201 章→content 逐页(1→2→…→7→停)。**搜索结果条目数受去重后 10/20 不同，属正常**。
- eval_js 绑定已存书源后 `typeof BQS_explore` 直接是 function（jsLib 自动加载）；测试完改 `source.put('BQS_LINE','1')` 复位默认线路，别留 2。

## 5. 验证落账（照抄）

1. `python3 .../scripts/source_lint.py source.json` → 全通过（0 错）。
2. LAN 1122 `POST /saveBookSource` 头 x-legado-token:a7894563 + Content-Type application/json；GET `getBookSource?url=...` 回读；除 App 自动补 `customButton:false,eventListener:false,respondTime:180000` 外全部字段 == 本地（用 md5 对 jsLib/loginUrl/loginUi 等）。
3. MCP `check_source {"urls":["https://qbmfxs.com"]}` → 通过 1/1。
4. MCP `debug_source {"url":"https://qbmfxs.com","key":"总裁"}` 全链路（上面）。
5. E 1125 `POST /saveBookSource`（无 token，body 对象）→ `getBookSource?url=` 回读同；E 1126 `ws://.../searchBook` subprotocols=['legado'] 发 `{"bookSourceUrl":"https://qbmfxs.com","key":"总裁"}` → 首帧 JSON 数组里 origin=="https://qbmfxs.com"、originName=='笔趣阁小说大全' 的10条；临时 POST 1125 `/saveBook` 该对象 → `/getChapterList?url=` 351 章 → `/getBookContent?url=&index=0` 1237 字 → POST `/deleteBook` 清理。只调单条 getBookSource，绝不 getBookSources。

## 6. 可复用经验（本次新增）

- XAPK 分析入口：解 base.apk → MT workspace → dex_strings 搜短域名（qbmfxs/wtzw）定位工具类 → dex_read_pseudocode → 从 `SAX$1` 读 header、从 `SAX.getSign` 读签名。
- 同 APK 双引擎：`NovelApp.sourceOne/sourceTwo` + 枚举 SourceType → 判断「线路一/线路二」映射（本 APP 线路一=SAX API、线路二=OneQINovel HTML），别凭名字猜。
- Web 页有 APP 旧接口 `/searchAjax` 已死 → 以实际页面 `/search?kw=` 为准（APP 的搜索代码用旧 path 也会空）。
- JSoup 的 `.text()` 在 Rhino 是 Java String，改字前必须 `String(...)`；异常被 catch 会静默成空列表，单测要逐段 assert。
- 章节/目录 URL 的「/1 补页」、nextContent 的根路径切法（4段）是这类 `/book_1/{id}/{seq}/{p}` 站点的通用坑。
- 站内限流多表现为 HTTP 200 + 几百字节「网络错误」页，不是 4xx；不要在调试狂轰，给 concurrentRate 留余量。
- E 同站旧源会占主键：先 getBookSource?url= 单条探（不能全量），然后用站点根域 qbmfxs.com 作为主键避撞。
