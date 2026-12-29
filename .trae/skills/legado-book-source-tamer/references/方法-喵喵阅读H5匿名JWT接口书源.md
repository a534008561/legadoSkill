# 方法：喵喵阅读 H5 匿名 JWT 接口书源（261229）

蓝本：喵喵阅读 1.11.31（`com.baidun.orientalnovels`, versionCode 259）
成品：`/sdcard/Download/DSH-Go/喵喵阅读_1.11.31.json`（11.5KB）
验证：source_lint 全过 → LAN 1122/1125 单条 `saveBookSource` 回读 diff 0 → MCP `check_source` 1/1 → MCP `debug_source` 搜索→详情→目录 3684 章→正文全绿 → E 1126 WS `/searchBook` 命中 → E 1125 `getChapterList` 3684 / `getBookContent` 首章全绿。

## 1. APP 私有 API 401 → 公开 H5 同源 API（不要判死）

- APK strings：`book-api.funread.cyou`（BuildConfig/FunreadClient）；裸 GET `/book-cate` 返回 61B `{"error_code":10008,"message":"Missing header Authorization"}`，这不是「必须登录」的结论。
- 公开 H5 站 `https://funread.cyou`（墨香閣，页面标题）暴露同一套书库接口（`/book`,`/book-cate`,`/get-one-book/{id}`,`/get-chapters/{id}`,`/book-chapter`,`/book-vews`,`/book-new`,`/book-keyword`），**匿名只读可用**。页面 JS：`/static/h5/js/api-client.js` 的 ApiClient 直接给出了这些路径和参数；`jwt-auth.js` 给出签名；页面 HTML 有 SEO SSR 块 `#ssr-book-detail` / `#ssr-catalog`（JS 挂载后移除，HTTP 直取看得见全量 3684 目录链）。
- 结论：**先读公开前端 JS，再决定要不要登录**；H5 `login.html` 文案「遊客與三方登錄權益一致」→ 游客可读、不必写登录UI。前 5 章 `gold=0` 免费，第 6 章起 `gold=30,need_buy=1,content=''`（付费，不绕）。

## 2. H5 API 的 jwt 参数（本次最重要的新坑）

- 每个请求：`GET https://funread.cyou<path>?jwt=<HS256 JWT>`，并带头 `X-H5-Reader: 1`、`Lang: zh-cn|zh-tw`（发 zh-cn 正文是简体，zh-tw 是繁体）。
- `jwt-auth.js` 的 `JWT_KEY = 25b991321a2c677e2e16629d185e4502`，算法 `HS256`；**整个业务参数对象**放进 payload，再加 `iat`、`exp`（1 小时）后 `JSON.stringify` 再签。**不是**把 `keyword=xx` 放普通 query！普通 query 的 page/keyword 不认，只认 jwt 里的。
- `api-client.js` 在 params.h5===1 时额外加普通 query `h5=1`。`book-chapter` 的 payload 要 `{bid, chapter_id, h5:1}`（同时带 `&h5=1` 保险）。
- 响应是壳：`{"token":"<HS256 JWT>"}`；要把 token 的中间段 base64url 解码 → `JSON.parse` → `{data:[...],pagination:{total_row,total_page,current_page}}`。`pagination` 不是 total/count。
- `page` 1 基；payload 不带 page 时 `current_page:0`（列表还回第1页数据，别误判）。实测 page1 vs page2 各自 12/6 条且首条不同。
- JWT 有 exp（1h）：**不能把签名后的 URL 烤进 exploreUrl/静态字段**，要在 `{{}}`/`@js` 模板里按当前 `page` 现场生成（我们写 `{{MQ_eurl(java,1,33,'views',0,page)}}`，eval 后 30 条）。
- 公开 H5 页面源码就是 API 契约：先 curl `/static/h5/js/api-client.js`、`jwt-auth.js`、每个页面的页内 JS。H5用 `KJUR.jws.JWS.sign`，Legado 用 js 复刻即可。

## 3. Legado Rhino 复刻 JWT 的坑

- **`java.base64Encode(...)` / `java.HMacBase64(...)` 返回 java.lang.String**，直接对它 `.replace(/\+/g,'-')` 会报 `java.lang.String.replace 的选择不明确`（同 jsoup Java String 重载歧义坑）。必须先 `String(java.base64Encode(...))` 再 replace（空串也 `String`）。
- 纯 JS base64url：`unescape(encodeURIComponent(JSON.stringify(payload)))` 拿 UTF-8 字节串 → 自己按 3 byte→4 char 表（含 `-_`、丢 `=`）；签名 `String(J.HMacBase64(h+'.'+b,'HmacSHA256',MQ_JWTKEY))` 同样改 url-safe。解码 `String(J.base64Decode(b64.replace(/-/g,'+').replace(/_/g,'/') padded))` → `JSON.parse` 可。
- **jsLib 里 `java.*` 是绑定坏的 object**：把 `java` 当参数传进 `MQ_url(J,path,params)/MQ_jwt(J,p)` 即可（`J.HMacBase64`/`J.base64Encode`/`J.ajax` 都能用）。不要写全局 `java.`。
- `java.ajax` 是 `java.ajax(url + ',' + JSON.stringify({headers:{...}, method:'POST', body:'jwt='+encodeURIComponent(jwt)}))`。本次全局 header 已在 book source `header` 里设 `User-Agent/X-H5-Reader/Lang`。`book-new` 必须 POST 且 body=`jwt=` 表单编码，用 URL 选项串才生效（实测 data 20）。
- 多段 @js：`searchUrl`、`exploreUrl`、`ruleSearch.bookList`、`ruleBookInfo.init`、`ruleToc.chapterList`、`ruleContent.content` 全走 JS 调公共 jsLib。
- 字典字段名：ruleSearch 返回 `name/author/kind/wordCount/lastChapter/intro/coverUrl/bookUrl`；`bookUrl=https://funread.cyou/book-detail.html?book_id=<id>` ↔ `bookUrlPattern=^https?://funread\.cyou/book-detail\.html\?book_id=\d+$`。
- 列表双版：`new Packages.java.util.ArrayList()` + 每项 `JSON.stringify(n)`；rule 字段用 `$.name` 等（原样 JSONPath）。

## 4. 数据端点（真实响应）

- `/book-cate?jwt` + sex=1 → 11 类：都市33 短篇49 玄幻25 悬疑30 仙侠31 历史37 科幻38 体育40 游戏42 耽美47 军事48；sex=2 → 4 类：言情26 短篇49 玄幻27 耽美47。**`sex` 1男2女**。分类 id 是字符串。
- `/book?jwt` 列表字段：`id,tid,name,title,img,num,author,content,sex,state,views,addtime,totalwords,score,popular`。`content` 是简介（含换行，需要 `replace(/\s+/g,' ').substring(0,200)`）。`totalwords:"756"`（万字）、`num:"3684"`（章数）— 用作 wordCount/lastChapter="共3684章"。
- `/get-one-book/{id}?jwt`（params page:1,per_page:1,direction:DESC）=7KB，`data.title/author/name/content/img/totalwords/num/score/state/views/label[]{label_title}/comment`；`img` 带 `/book-cover` 后缀也能 200 image/jpeg（97KB 原图 + 12KB /book-cover）。
- `/get-chapters/{id}?jwt` → `data.chapters[]` = `{id,title2,number,gold}` 3684 条；gold>0→isVip。`ruleToc.chapterList` 用 `@js:MQ_toc(java,baseUrl)`（从 baseUrl 的 book_id 找），返回 `{name,url,isVip}`，url=`/book-reader.html?book_id=1642&chapter_id=1482246&number=1`。
- `/book-chapter?jwt` payload `{bid,chapter_id,h5:1}` → `data.content` 1912 字；`need_buy:1` 付费章 content ''；`gold,number,title2,user_gold,is_logged_in` 等。付费章输出提示 `【付费章节】第6章 需 30 书币，当前未解锁。`（不要伪造正文）。
- `/book-vews?jwt`（orderby:'views'/state:1,sex,per_page）→ 与 /book 同构但没 totalwords；`/book-new` POST num=20,sex='1,2' → 返回 book_title/book_desc/book_cover/book_id/name；`/book-keyword` 热搜；**`/book-free` 404（api-client 里定义了但服务端没路由，别用）**。
- `/book?jwt` 的 `eic:1`（编辑精选）、`orderby:addtime|totalwords|views`、`direction:desc`、`state:1`（完结）都可用。

## 5. 二级分类 = 不编造

- `/book-cate` 只有一级分类，无子类字段；猜的 `/book-tag`/`/book-label`/`/tag-group` 等全 404；`/book` 的 `label`/`label_id`/`tag` 参数**静默忽略**（total_row 仍 81，首本不变）。详情里每个书有 `label[{label_id,label_title}]` 但无列表接口、不能筛。
- 正解：不编造，二级位用站点自己有的筛选：`排序 select [最热,最新,字数]` + `状态 select [全部,完结]` + `head('二级分类：<当前分类>（排序/状态筛选）')`，并在 bookSourceComment 写明「站方无二级分类接口，用排序/状态作二级筛选」。
- 发现页：`exploreUrl:"@js:MQ_explore(java, source, infoMap)"` 返回 `JSON.stringify(out)`；3 个 select（频道/排序/状态）的 **action 必须是单个字符串 `java.refreshExplore();`**（不是数组！）；chars 是数组，default 是当前；先读 `infoMap['频道']`（男频→sex1 / 女频→sex2）。输出量：男频25项/女频18项。**不要放「分类」select**（用户反馈：下方已有全部分类，重复）
- 用 `head()` 的 `type:'button', url:'', action:"java.toast('...')"`, style `{layout_flexBasisPercent:1,layout_wrapBefore:true,layout_flexGrow:0}`；分类项 `layout_flexBasisPercent:0.25`（0.25=25%四列；写成 25 会当 2500% 铺满整行，是用户实测反馈的坑）。

## 6. 验证落账（可照抄）

- source_lint 全过；所有 @js 段 node `new Function` 编译通过；无 emoji。
- MCP `save_source` 传 `source` 为 11.5KB JSON 字符串成功（未截断）→ `get_source` 回读；再 LAN 1122 带 `x-legado-token: a7894563` POST `/saveBookSource` + GET `/getBookSource?url=`、1125 无 token 同；双端回读比本地只多 App 自动补 3 字段 `eventListener:false, customButton:false, respondTime:180000`，业务字段全等（jsLib 不变）。
- `check_source` 通过 1/1。注意刚改完 source 后有一次 `搜索目录失效`（单次），紧跟重跑就 1/1 → 视为瞬态，**先复跑再改规则**。
- `debug_source` 关键词「我的絕美老闆娘」：0.68s 搜索 1 本→3.4s 详情→12.2s 目录 3684→14.5s 正文；日志有列表大小1，目录总数3684，正文页解析完成。全链路 14.5s 偏长主要是 3684 条目录的 JS JSON 加工。
- E 版 1126 WS `/searchBook`：开 `subprotocols=['legado']`（无需 token）；发 `{"bookSourceUrl":"https://funread.cyou","key":"我的絕美老闆娘"}`；首帧常 `[]`，且这是**全源聚合**会先吐别源 50 条（69书吧API），必须循环收帧按 `originName=='喵喵阅读'` / `origin=='https://funread.cyou'` 筛，命中后字段 author 長生/bookUrl .../book_id=1642/kind 都市/wordCount 756字 均对。不要假定第一帧非空就是自己。
- E 1125 `getChapterList?url=` / `getBookContent?url=&index=0` 会报「未在数据库找到对应书籍，请先添加」/「未找到」→ 临时 POST `/saveBook`（searchBook 返回的对象）→ 取到 3684 章 / 首章正文 → 立刻 POST `/deleteBook` 清理。**绝不调 `/getBookSources` 全量**，只 `getBookSource?url=` 单条。
- 补：E 版没有 MCP；用 1125 HTTP 单条 + 1126 WS `/searchBook`；`bookSourceUrl` 选择前先用 MCP `get_source` 单条确认未占用（本次 https://funread.cyou 无冲突）。

## 7. 复用清单（同型公开H5站）

1. `mt_apk_search_structured` 搜 dex_strings 找 `https?://` 得 API host（免联网判身份）。
2. 打开网页 → `/static/h5/js/api-client.js` → 抄 endpoints；`jwt-auth.js` → 找 JWT_KEY/签名；页面 HTML 看 SSR 定选择器。
3. 写 MQ_b64u / MQ_jwt / MQ_url（J 传入）、MQ_dec、MQ_list；先 eval_js 打第一条 `/book?jwt` → `MQ_list` size 对再落。
4. MQ_bookInfo init、MQ_toc、MQ_content 的 baseUrl 都传 `baseUrl`（不是 book.bookUrl）。
5. `concurrentRate:"1,1500"`，不主动探搜索频率；只做必要的1次 debug_source。

- **261229 用户反馈修订**：发现页删掉重复的「分类」select（下方全部分类已足够）；「都市/短篇...」分类按钮 `layout_flexBasisPercent` 误写 25 导致铺满整行，改 0.25 四列小格。改后男频25项/女频18项，check_source 仍1/1。
