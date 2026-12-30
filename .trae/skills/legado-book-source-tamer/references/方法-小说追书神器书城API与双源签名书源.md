# 方法：小说追书神器（com.bytefly.shenqi.release）内置书城 API 书源

> 261230 实战沉淀。蓝本：小说追书神器 3.26.060111（versionCode 15100，XAPK，base APK 49.9MB，7 个 dex）。
> 成品：`小说追书神器_3.26.060111.json`（12.0KB，bookSourceUrl=`http://101.43.167.33:8080`）。
> 验证：source_lint 全过 → MCP check_source 1/1 → MCP debug_source 搜索→详情→目录 2996 章→正文全绿 → LAN 1122/1125 双端 saveBookSource 回读 diff 0 → E 1126 WS searchBook 11 条 → E 1125 getChapterList 2996 / getBookContent 首章全绿。

## 1. 先认出它是一套改版 Legado

- 包名 `com.bytefly.shenqi.release`，appLabel `小說追書神器`；AndroidManifest 的 `application android:name="io.legado.app.App"` 直接说明这是 Legado 改版。
- MT workspace open 后 counts：zipEntries 1903 / dexEntries 7 / classes 40086。
- app 的「书城」/「分类」/「我的」都走自己的服务端：`BookstoreViewModel` 构造里 `io.legado.app.ui.main.a.a("https://api-bc.wtzw.com")` → 书城详情读的是七猫官方接口（`gd.d` = QimaoApiService）。
- 但真正本家的服务端在 `gd.a$a.a()`：`new retrofit2.a0.b().b("http://101.43.167.33:8080")` → `gd.a` = ApiService 接口（全部 @o("@...") 路径）。
- `assets/defaultData/bookSources.json` 里第 1 条内置源 `manmanlai` 的 `bookSourceUrl` 正是 `http://101.43.167.33:8080`，它就是「小说追书神器」自己的书城源（残缺：只有 exploreUrl/ruleExplore/ruleBookInfo/ruleContent，无 searchUrl/ruleSearch/ruleToc）——是本次重建书源的底稿。

## 2. 新招：Spring Boot Actuator metrics 枚举全部路由

服务端没有 swagger（/swagger-ui.html、/v2/api-docs 都是 `No static resource`）。但：

- `GET http://101.43.167.33:8080/actuator` → Spring Boot 暴露 links（health/metrics）
- `GET /actuator/metrics` → 一堆 metric names（含 `http.server.requests`）
- `GET /actuator/metrics/http.server.requests` → `availableTags` 里 `tag:"uri"` 的 `values` **就是该进程所有已记录的 URI 模板**（28 个）：
  `/v1/api/book/get/all/{pageNum}/{pageSize}`、`/v1/api/book/by/channel`、`/v1/api/book/user/recommend`、`/v1/api/book/author/book`、`/v1/api/book/bookId/recommend`、`/v1/api/book/pornographic/all/tag`、`/v1/api/book/pornographic/all/by/tag`、`/v1/api/bookshelf/add/history`、`/v1/api/user/logout`、`/v2/api/user/google/registerOrLogin`、`/v1/api/order/*`、`/v1/api/config/get/{key}` ...
- `GET /actuator/health` 的 details.path=`/usr/local/workspace/legado_backend_java/.` 佐证是自研 Spring Boot 后端。
- 查不到 search 类路由（uri 词表无 search 项）⇒ 书城自身没有搜索口，搜索要借七猫官方搜索接口（App 的 QMSearchActivity 也在用七猫搜索）。这条「metrics 查路由」比盲猜路径省几十年。

## 3. 小说追书神器书城接口（主源）

无鉴权、游客可读，无需登录（所有请求 200 code:0）。书城端两接口：

| 用途 | 请求 | 说明 |
|---|---|---|
| 全库列表 | GET `http://101.43.167.33:8080/v1/api/book/get/all/{pageNum}/{pageSize}` | `data:{pageNum,pageSize,total:96371,pages:4819,list:[...]}` |
| 频道列表 | POST `http://101.43.167.33:8080/v1/api/book/by/channel` body `{"bookChannel":1,"pageSize":20,"pageNum":1}` | `bookChannel` 1=男频 34797本、2=女频 37860本、3=图书 23714本；4/5=0（BookstoreTabFragment 的 5 是音频样式占位，勿用于 explore） |
| 推荐 | POST /v1/api/book/user/recommend | body {"pageNum":1,"pageSize":10} |
| 作者其他书 | POST /v1/api/book/author/book | |
| 同书推荐 | POST /v1/api/book/bookId/recommend | |

列表 item 关键字段：`id, bookName, author, description, wordCount, bookTag[{name}], imgUrl, completed, rate, lastUpdateTime, bookChannel, origin, originName, bookUrl, tocUrl`。
**★ bookUrl / tocUrl 是已经算好签名的完整 URL，后面还带 `,{"headers":{...}}` 的 URL-option JSON（内含 headers 的 sign: fc697...）** —— 必须原样保留整串（不能只取逗号前）。
原文：`https://api-bc.wtzw.com/api/v4/book/detail?d...id=1809361...sign=0d692... ,{"headers":{"app-version":"51110",...,"sign":"fc697..."}}`
→ `ruleExplore.bookUrl = $.bookUrl`、`ruleExplore.tocUrl = $.tocUrl` 即可，零 JS。注意 JSON 里的说明/简介带全角空格和换行（直接 $.description）。
`bookChannel` 返回结构同 get/all（data.list）。`by/channel` POST 要用 URL-option：`url,{"method":"POST","body":{...}}`（body 对象被 Gson 按 map 接受，见 BookstoreViewModel/内置源 bookStoreUrl 的写法）。

## 4. 七猫官方接口是它的详情/目录/正文底座（签名三件套）

App 的 `gd.d`（QimaoApiService）→ api-bc：`/api/v5/category/index`、`/api/v5/category/get-list`、`/api/v1/leader-board`；`gd.d$a` 给出固定头（app-version 51110 等）和 **sign=md5(排序 key=value 直接拼 + "d3dGiJc651gSQ8w1")（小写）**。
- query sign：把业务参数按 key 字典序拼 `k1=v1k2=v2...` 再拼 `d3dGiJc651gSQ8w1` 取 MD5。
- header sign：把 header map 同样排序拼好后 + 同一 key 取 MD5，加回 header 的 `sign` 字段（属于 header 时也参与比较）。
- `AUTHORIZATION`（大写 A）排第一。`app-version` 用 51110 即可（`80400` 也通）；`application-id: com.****.reader`、`channel: unknown`、`qm-params: ""`、`reg:"0"`、`net-env:"1"`、`platform:"android"`。
- 缺头/错签：`{"errors":{"code":"44010120","title":"验签失败"}}`（api-ks）/ detail 401。

详情：`https://api-bc.wtzw.com/api/v4/book/detail?id=<id>&imei_ip=2937357107&teeny_mode=0&sign=...` → `data.book`（title/author/image_link/intro/book_tag_list/latest_chapter_title/words_num/is_over/update_time/attribute.score...）。
目录：`https://api-ks.wtzw.com/api/v1/chapter/chapter-list?id=<id>&sign=...` → `data.chapter_lists[] {id,index,title,words,chapter_sort}`（全量 2996 章一次给，无分页）。
正文：`https://api-ks.wtzw.com/api/v1/chapter/content?chapterId=<chapterId>&id=<bookId>&sign=...` → `data.content` = Base64(AES/CBC/PKCS5Padding)（前16字节 IV，key=`242ccb8230d709e1`）。
**正文规则沿用内置 manmanlai 的 JavaImporter 版 decode 即可**：`java.get('bid')` 靠 ruleToc.chapterList 的 `@put:{bid:$.data.id}` 写入；chapterUrl 用 `$.id`（纯数字，baseUrl.split('/').pop() 即 chapterId，能跑就不必改造成 data: 协议）。
搜索：`https://api-bc.wtzw.com/search/v1/words?gender=3&imei_ip=2937357107&page=<page>&wd=<key>&sign=...` → `data.books[]`（有 original_title/original_author/...，无 words_num；`sub_title`="争霸・一统天下・完结・636万字"）。
**搜索不是书城服务器的，代码里也找不到——用七猫官方 search/v1/words（talebook issue 805 有签名样例）。**

## 5. 发现页（exploreUrl @js 动态、select 频道）

- 顶层 `exploreUrl: "@js:DSS_explore(java, source, infoMap)"`（返回 JSON.stringify 的数组）。
- 首个 item 是 `{title:'频道', type:'select', chars:['男频','女频','图书'], default:'男频', action:'java.refreshExplore();'}`（**action 必须是单个字符串**，写数组会被 GSON 吞掉；旧教训）。
- `DSS_explore` 里 `infoMap['频道']` 读当前值（框架自动写）→ tab 1/2/3。
- 条目：`书城全部`（`.../get/all/{{page}}/20`）、`书城频道`（`{{DSS_channelUrl(java,tab,page)}}` 生成 POST）+ 调 `DSS_indexUrl(java,tab)`（`/api/v5/category/index`）取 category_list：每个 group 先放一条 `type:'text'` 的组标题（如 热门分类/按题材分类/按情节分类/按角色分类/按风格分类），再放 `category_id` 的每个分类格 → `{{DSS_catUrl(java,tab,cid,page)}}`。
- 实测 男频 257 项（1 select+2 链接+5 组头+249 分类）；女频 250 项；图书 22 项（18 分类）。无 emoji。
- `DSS_catUrl` = `/api/v5/category/get-list` 参数：gender=tab, category_id, need_filters=1, page, book_preference=tab(1/2/3), book_privacy=1, need_supplement=0, read_preference=2, category_type=2, from=4, over=-99, words=-99, sort=-99 + sign。
- 分类 get-list 的 `data.books` item 没有 author（也没有 words_num），需 detail 补：在 `DSS_normExplore` 内对每个 item `java.ajax(DSS_detailUrl(...)).data.book` 拿 author/book_tag_list/words_num/latest_chapter_title/is_over/update_time（10 条/页→约 1s）。
- 发现页条目的字段规则统一为 `$.*`（`DSS_normExplore` 返回 `Packages.java.util.ArrayList`，每项 JSON.stringify 成 JSON 字符串对象，双版安全）。

## 6. 双版本与模型字段的坑

- **E 版必须返回 Java ArrayList+JSON 字符串**（不能 JS NativeArray）：DSS_normSearch / DSS_normExplore 都是 `new Packages.java.util.ArrayList(); out.add(JSON.stringify({...}))`，字段用 `$.name`。LT/E 都通。
- **Legado 的 SearchRule / BookInfoRule 模型里没有 score/isOver/tocUrl/bid**：LT 1122 `getBookSource` 回读会把这几条静默丢掉（我 v1 写了，回读 diff 才发现）；照模型只写支持的字段：ruleSearch 只能 name/author/intro/kind/lastChapter/updateTime/bookUrl/coverUrl/wordCount；ruleBookInfo 有 tocUrl（这条能留），无 score/isOver/bid。
  → toc 必须靠 `ruleBookInfo.tocUrl` 现算（`@js:DSS_tocUrl(java,'{{$.id}}')`，id 从 detail `$.id`），不能依赖搜索结果的 tocUrl（ruleSearch.tocUrl 会被丢）。
- `ruleBookInfo.init: "$.data.book"`，之后字段都用 `$.title/$author/$image_link/$intro/$book_tag_list[*].title/$latest_chapter_title/$words_num/$update_time`。`kind` 用 `{{$.book_tag_list[*].title##\s##,}}`。
- `bookUrlPattern`：`^https?://api-bc\.wtzw\.com/api/v4/book/detail\?.*\bid=\d+.*$` —— 匹配详情 URL（带 URL-option 尾也 match），不匹配 search/api-ks；别写成含 $ 锚死（URL-option 尾在后）。
- `header` 只放 UA + Accept-Language（Chrome Android UA：`Mozilla/5.0 (Linux; Android 10; K) ... Chrome/120.0.0.0 Mobile Safari/537.36`）——不写 Accept-Encoding（会关 OkHttp 透明解压）。
- `concurrentRate: "1,1000"`（未实测搜索频控，按经验保守限速，严禁主动压测搜索频率）；无登录、无发布页（comment 写明）。
- **MT MCP 内存杀**：手机 5.6GB RAM，`jadx --deobf` 50MB 7dex APK 一步把可用内存吃到 <100MB，连带 MT 的 8787 服务进程被系统杀掉（此后请求 ConnectionRefused）。不要在本机跑全量 jadx；直接用 MT MCP 的 mt_apk_search_structured / mt_apk_dex_read_pseudocode。若已经挂了：手机屏 mcp__phone__screen → 打开 MT管理器 → 左抽屉「MCP 服务」→ 服务未启动→点「启动」→ 8787 恢复（原 workspace 会消失，要重新 mt_apk_workspace_open）。
- 另：E 1125 千万不要 GET /getBookSources（全量巨大→超时并让 E 服务短暂挂掉，约1分钟后自己恢复）；只 `getBookSource?url=` 单条。

## 7. 可复用代码骨架（本次 jsLib 函数名）

`DSS_md5(java,s)` → `java.md5Encode`；`DSS_sign(java,obj)`；`DSS_h(java)`；`DSS_qs(obj)`（encodeURIComponent join &）
`DSS_detailUrl/DSS_tocUrl/DSS_searchUrl/DSS_indexUrl/DSS_catUrl/DSS_channelUrl`
`DSS_normSearch(java,result)`（data.books）、`DSS_normExplore(java,result)`（data.books 或 data.list，双格式通吃）
`DSS_explore(java,source,infoMap)` → JSON.stringify
`souce` 调用示例：`searchUrl: "@js:DSS_searchUrl(java, key, page)"`；`ruleSearch.bookList: "@js:DSS_normSearch(java, result)"`。

## 8. 验证落账（照抄）

1. `python3 scripts/source_lint.py 小说追书神器_3.26.060111.json` → 全通过；node new Function 6 段全 OK。
2. MCP save_source `{"source":"<json>","format":"json"}` → 「已保存：小说追书神器」。
3. MCP check_source `{"urls":["http://101.43.167.33:8080"]}` → 通过 1/1。
4. MCP debug_source `{"url":"http://101.43.167.33:8080","key":"逍遥四公子","timeoutSec":180}` → 搜索列表 12→书籍总数 11→详情→目录列表 2996→正文（正文页解析完成，0.58s）。
5. MCP debug_source 发现：`::<DSS_catUrl(1,570,1) 的 URL>` → 列表 10→详情→目录 1780→正文全绿（作者 青鸾峰上）。`eval_js` 已验 DSS_explore 男频 257项。
6. LAN 1122 POST /saveBookSource（x-legado-token:a7894563）→ getBookSource?url 回读除 App 自动补 customButton:false/eventListener:false/respondTime:180000 外 diff 0；LAN 1125 POST /saveBookSource → getBookSource?url 回读 diff 0（不调 getBookSources）。
7. E 1126 WS `/searchBook` subprotocols=['legado']：发 `{"bookSourceUrl":"http://101.43.167.33:8080","key":"逍遥四公子"}` → 首帧即含 11 条 origin/originName=小说追书神器；E 1125 POST /saveBook → getChapterList?url= 2996 章 → getBookContent?url=&index=0 2558 字 → deleteBook 清理。

## 9. 交付后回修：模板表达式漏传 java（261230，用户实测反馈）

- 用户反馈：发现页只有「书城全部」「书城频道」能打开，点其他分类报 `com.script.ScriptException: org.mozilla.javascript.EcmaError: TypeError:在对象1中找不到函数 md5Encode 。... at line number 3 ... AnalyzeRule...`。
- 根因：`DSS_explore` 生成的分类 URL 模板串是 `{{DSS_catUrl(tab,cid,page)}}`——**漏了第一个实参 `java`**。jsLib 里 `function DSS_catUrl(java, tab, cid, page)` 的 `java` 就变成数字 tab（对象 1）→ `DSS_sign` 里 `java.md5Encode(...)` → 「在对象1中找不到函数 md5Encode」。只有走 `DSS_catUrl` 的分类格会炸；书城全部是静态 URL、书城频道调 `DSS_channelUrl` 不调用 md5，所以看起来正常。
- 正解：`{{DSS_catUrl(java,tab,cid,page)}}`、`{{DSS_channelUrl(java,tab,page)}}`。**`{{}}` 模板求值环境同样绑定 `java`/`page`/`source`/`infoMap`**（与 @js 段一致）；jsLib 函数只要显式收 java 参数，模板表达式调用时必须把 java 放第一位。
- 顺带：书城频道漏传 java 时不会报错（`Number(page)`→undefined→pageNum null，服务端照回20条）——「没报错≠参数传对」，要 eval 模板 inner 看实际 URL：`var u=o[2].url; eval(u.substring(2,u.length-2))` → `...by/channel,{"method":"POST","body":{"bookChannel":1,"pageSize":20,"pageNum":"1"}}`；分类 `o[3以后].url` → `...category/get-list?...sign=0c875e...` → `debug_source ::URL` 全链路绿。
- 新门禁：对 exploreUrl 生成物里所有 `{{DSS_xxx(...)}}` 做「实参个数 == 函数定义形参数」审计（含 java）。
