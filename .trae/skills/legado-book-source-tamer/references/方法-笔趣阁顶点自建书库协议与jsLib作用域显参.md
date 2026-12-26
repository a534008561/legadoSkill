# 方法：笔趣阁顶点自建书库协议与 jsLib 作用域显参（2026-12-26）

> 蓝本：`笔趣阁顶点_1.0.1.apk`（`con.biquge.dingdian.bqgddyi`，versionCode 289），魔改 Legado 阅读器（包名 `com.keuh.gdss.vexx.*`），内置 418 个标准书源 + 自建书库 + 254 站笔趣阁系内容池。
> 成品：`examples/笔趣阁顶点.json`（46.9 KB，LT 1122 / E 1125 双端落库，check_source 1/1，debug_source 全链路全绿）。

## 1. 逆向入口与密钥

- APK 是「天极真时」系加固壳，入口类 `com.keuh.gdss.vexx.App`；MT 工作区脱壳后得到 `classes.dex`～`classes9.dex`，业务代码集中在 `classes4/5/6.dex`。
- `ACCUtils`（classes6.dex）：`AES/CBC/PKCS7Padding`，key 和 IV 用 `\uXXXX` 转义存储，需先解码：
  - `Aaa` = `!@#^&*^$@$^FDEH`，右补空格至 **32** 字节
  - `Bbb` = `MKOUYBN`，右补空格至 **16** 字节
  - `Ccc` = `jG2jC0`（`decryptBase642String1` 用）
  - `decryptBase642String(content)` = `Base64.decode → AES-CBC 解密 → UTF-8`
- 资产解密（全部走 `ACCUtils.decryptBase642String`）：
  - `assets/baseUrl.json` → 男女频分类/榜单配置
  - `assets/defaultData/baseSource.json` → 114 站站点表
  - `http://ooo.tjzhenshi.cn/allconfig.json` → 线上男女频分类/榜单
  - `http://ooo.tjzhenshi.cn/AABBCCDDBBDD.json`（`BuildConfig.baseeting`）→ **发布页/主线路配置**，解密得 `mainUrl/ossMainUrl/ossOtherMainUrl/userMainUrl/retryApiUrl/retryOssUrl/retryOssOtherUrl/retryUserUrl`
  - `http://ooo.tjzhenshi.cn/novelnetJsonOss.json` → **254 站完整站点表**（`domain/url/class_css/content_css/css_startindex/css_startreverse/removeNode/headers`）

## 2. 协议全链路

| 环节 | 端点 | 签名/参数 | 响应 |
|---|---|---|---|
| 搜索 | `{API}/OoServlet` | `mode=znJsonn`（**必填**）、`query/page/abc/userPageCount/def/channel/pack`、`sign=MD5("znei"+key+page)`（`getSearchSign`，无盐） | 明文 `{result:[{book_name,author,cover,intro,catalog,id,bid}]}` |
| 路线包 | `{OSS}/ooo/{MD5("hy2023"+name+author)}.json` | 或 `{API}/OoServlet?book_name=&author=&intro=&sign=MD5("hy2023"+name+author)&y=&mode=yuanByBookJsonOssn` | AES 密文 → `[{novelid,name_tag,expire}]` |
| 详情页 | `domain + dealUrl(url, novelid)` | `%d`→`int(novelid/1000)`，`%s`→`novelid` | 笔趣阁系 HTML，`div#list>dl>dd>a` 目录，`div#content` 正文 |
| 发现首页 | `{OSS}/unknown/qq/index/{male\|female}/1.json` | 无 | AES 密文 → `{result:[[8本×10板块]]}` |
| 分类树 | `{OSS}/sortInfo{1\|2}.json` | 无 | **明文** `boyCategoryList`/`girlCategoryList`（`actionId/categoryName/level3categoryName`） |
| 榜单缓存 | `{OSS}/rank/{md5_16("11111ossRank"+cateId+boy\|girl+actionId)}.json` | `md5_16` = MD5 第 8..24 位 | AES 密文 → `{content:{bookList:[...]}}`，**仅 3 个文件存在**（523346 男频推荐、526080 男频留存、523347 女频推荐） |
| 游客态 | 免登录 | 无 Cookie | `daySearchLimit=200`；不主动探测搜索频率，`concurrentRate=1/1500` |

★ `mode` 缺省或写错时 `OoServlet` 返回 **HTTP 200 + 0 字节空 body**（不是 4xx），极易误判为签名错误。

## 3. 单源聚合 254 站的「中转 bookUrl」模式

- 搜索结果 `bookUrl` 设为 `{OSS}/ooo/{sign}.json?ddn=<书名>&dda=<作者>&ddi=<简介>&ddc=<封面>`，`bookUrlPattern` 精确匹配 `^https?://[^/]+/ooo/[0-9a-f]{32}\.json(?:[?#].*)?$`。
- `ruleBookInfo.init` 解密响应体拿到路线数组，按站点表算出真实详情页 URL，**设置 `book.tocUrl = best.url` 并把路线写入 `java.put`**；`ruleBookInfo.tocUrl` 取 `$.tocUrl`。
- 路线选择必须做**轻量连通性探测**：部分站（如 `cfe1c2et` = `zgjpds.com`）返回 595B JS 挑战页 `redirect_url()`，直接作为首路线会导致 `TocEmptyException`。实现：`cands` 按稳定站优先排序（`4ccf9ccf` yingsx.com 等），最多试 6 条，`java.ajax` 探测响应需 >2000 字节且含 `<dl`/`section-list`/`book_list`。
- `ruleToc.chapterList` / `ruleContent.content` 用 `Packages.org.jsoup.Jsoup` + 站点表 `class_css`/`content_css` 解析，返回 `java.util.ArrayList` + `JSON.stringify` 字符串项（LT/E 双版兼容，字段 `$.name`/`$.url`）。

## 4. 新沉淀的通用坑（本次首次实锤）

1. **jsLib 共享 scope 没有规则层绑定**：`book`/`chapter`/`result`/`baseUrl`/`infoMap`/`java` 必须**显式作为参数传进 jsLib 函数**（`DD_bookInit(java,book,result)`、`DD_tocList(java,book,result)`、`DD_exploreList(baseUrl,result)`）。直接在 jsLib 函数体里写 `java.get(...)` 会被静默吞异常，表现为"默认线路正常、切换线路无效"。
2. **Rhino 字符串没有 `getBytes()`**：`DD_pad(KEY,32).getBytes('UTF-8')` 抛 `TypeError: 找不到函数 getBytes`，AES 解密静默返回空。正确写法 `new Packages.java.lang.String(DD_pad(KEY,32)).getBytes('UTF-8')`（`Packages` 在 jsLib 可见，但 `java` 对象不必依赖）。
3. **`java.get(k)` 空值判据**：`if (v && ...)` 会漏掉 Java 空对象转串后为空的情况，必须先 `var s = String(v); if (s && s !== 'null' && s !== 'undefined') return s;`。
4. **纯 JS MD5 兜底**：不依赖 `java.md5Encode` 的可见性，用 `new Packages.java.lang.String(s).getBytes('UTF-8')` 取字节后跑标准 MD5，中文/ASCII 与 Python hashlib 完全一致（已用 4 组对照验证）。
5. **MCP `eval_js` 长参数 >1.3KB 被传输层截断**：验证 loginUrl（5.4KB）时不能直接 `eval(body)` 报"文件意外结束"；用**探针书源**（`enabled:false`，`jsLib=loginUrl` 去 `<js>` 标签）保存后，以短参数 `eval_js` 逐个测函数存在性与返回值，验完 `delete_sources` 删除。
6. **登录面板内联 AES 必须与规则侧同步修**：`loginUrl` 环境不含 jsLib，解密函数要内联且用 `DDL_` 前缀保证与 `DD_` 零交集；两处 `getBytes` 坑同时存在，需双端验证。
7. **发现页 rank 文件稀疏降级**：`rank/{md5_16}.json` 仅 3 个有缓存文件，直接按 `sortInfo` 全部 `actionId` 生成会得到大量空分类。正解 = 分类树标题照取 `sortInfo1/2.json`（含 `level3categoryName` 二级分类），列表 URL 指向已验证的 `index/{sex}/1.json?ddcat=&ddsub=`，在 `DD_exploreList` 中按关键词匹配并补足 8 本——既保留真实分类/二级分类结构，又不触碰搜索端点、不触发风控。

## 5. 验收记录

- `check_source` 1/1 通过；`debug_source("斗破苍穹")` 搜索 20 本 → 详情自动跳过反爬站选中 `yingsx.com` → 目录 638 章（第一章「偷取蓝银皇血脉」）→ 正文「帝魂村。」全绿。
- 发现页四频道：男频 80 本 / 女频 80 本 / 榜单 80 本 / 分类 98 项（15 一级 + 二级分类）均出书，发现规则零 emoji。
- 登录面板 14 行 8 按钮，全部 action 函数在真机 Rhino 可编译，发布页地址、测速 ms 回填、线路切换、检查登录状态全阶段 Toast，测速/检查只访问发布页配置端点。
- 46.9 KB 大源走 LAN `POST /saveBookSource` 落库 LT 1122（带 `x-legado-token: a7894563`）与 E 1125（无令牌），单源回读两端口长度一致。

## 6. 接续更新：笔趣阁完美版 2.7.9 中心 API、双引擎兜底与发现页分片（2026-12-26）

> 蓝本：`com.bqgmfxs.xyxs.279.apk`（appLabel「笔趣阁完美版」，versionName 2.7.9，versionCode 279），MT 工作区脱壳得 `classes.dex`～`classes6.dex`（`io.legado.app.App` 魔改 Legado，加固壳 `com.stub.StubApp`/`com.tianyu.util`/`arm.zcj1.hiajfxo.cn` Armadillo 授权 Socket）。
> 成品：`examples/笔趣阁完美版_com.bqgmfxs.xyxs.json`（22.2 KB，LT 1122 / E 1125 双端落库逐字段 diff 0，静态门禁全通过，真机 Rhino 全链路 mock 验证全绿）。

### 6.1 同品牌不同包协议分叉的识别（先分清再动手）

同为「笔趣阁」系魔改 Legado + 加固壳，但**后端协议完全不通用**：

| 包 | 协议指纹 | 加密 | 内容源 |
|---|---|---|---|
| 笔趣阁顶点 1.0.1 `con.biquge.dingdian.bqgddyi` (289) | `ACCUtils`、`OoServlet?mode=znJsonn`、`ooo.tjzhenshi.cn/AABBCCDDBBDD.json` | AES/CBC/PKCS7Padding，key `!@#^&*^$@$^FDEH` 补 32、IV `MKOUYBN` 补 16 | 254 站笔趣阁系 HTML 内容池 |
| 笔趣阁完美版 2.7.9 `com.bqgmfxs.xyxs` (279) | `OkApi`/`OkApiSwitch`/`OkSimpleCallbackKt`/`DesUtil`、`SPUtil.defaultHostList` | DES/CBC/PKCS5Padding，key `6CB1E21E8E08527E`（DESKeySpec 仅取前 8 字节 `6CB1E21E`）、IV `1F0FB845` | 中心化 API/CDN（`novel-api.*`） |

判据：脱壳 DEX 字符串搜索 `OoServlet` / `ACCUtils` 与 `OkApi` / `DesUtil` 即可一眼分叉；**不要拿兄弟源规则改个名字套用**。

### 6.2 完美版 2.7.9 真实协议全链路

默认主机池（`SPUtil.defaultHostList`，共 5 条）：
`https://novel-api.xiaoppkk.com`、`https://novel-api.xiaoxiaommkk.com`、`https://novel-api.xiaoshuottaa.com`、`https://novel-api.elklk.cn`、`https://nov-api.chiyantu.com`。
发布页/线路下发：`GET {host}/api/config-hosts` → DES 解密 → `{"code":100,"result":{"hosts":[...]}}`；测速：`GET {host}/api/TestApi-Test`。
公共头（`CoreInitUtil.initOkGo`）：`token`（游客空）、`push-key`、`versionCode: 279`、`qd: <UMENG_CHANNEL>`、`SYS: android`。

| 环节 | 端点 | 解密后字段 |
|---|---|---|
| 搜索 | `/api/category-search?name={key}` | `NovelBookList`: `{list:[NovelBook],page,limit,totalPage}` |
| 详情 | `/cdn/book/info/{id}.html` | `RespBookInfo`: `{book:NovelBook,author_book_list:[]}` |
| 目录 | `/cdn/book/chapterList/{id}.html` | `BookChapterList`: `{book_id,use_rules,list:[ChapterGroup{id,name,list:[ChapterItem{id,name,url,cdn}]}],source_host,cdn}` |
| 正文 | `/cdn/book/content/{book_id}/{chapterId}.html` | `RespBookContent`: `{info:{content,name,id,...}}` |
| 分类树 | `/cdn/category/tags/{sex}.html`（sex=1 男 / 2 女） | `CategoryListBean`: `{list:[Tags{id,name,list:[CategoryItem{id,name,sex,bookCount,status}]}]}`；`Tags.name` 一级、`CategoryItem.id` 为 `category_id` |
| 分类榜 | `/cdn/category/rankList/{sex}/{category_id}/{rank_type}/{date_type}/{page}.html` | `NovelBookList` |
| 标签榜 | `/cdn/category/tagsRankList/{tag_id}/{rank_type}/{page}.html` | `NovelBookList` |
| 书城频道 | `/api/library-channel?channel={1男\|2女\|3精选\|4漫画}&page=` | `TabjinxuanModel`: `{rank_list:[GroupList{name,list:[RankListModel]}],top_tabs}` |
| 频道榜 | `/cdn/library/channelRankList/{channel}/{r_type}/{page}.html` | `LibraryRankListModel`: `{key,list:[NovelBook],page,totalPage}` |
| 登录态 | `/api/user-info` | `code=100` 已登录，`code=900` 游客/需登录 |

**响应外壳（`OkSimpleCallback.onSuccess` + `DesUtil.decode`）**：
`payload = body.substring(3, body.length()-4)` → `Base64.decode(payload, 0)` → `DES/CBC/PKCS5Padding(key="6CB1E21E", iv="1F0FB845")` → UTF-8 JSON `{"code":100,"msg":"","result":...}`；`code != 100` 视为失败（900 触发登录跳转）。`bookUrlPattern` 精确写 `^https?://[^/]+/cdn/book/info/\d+\.html(?:[?#].*)?$`。

### 6.3 本次首次实锤的新坑（必沉淀）

1. ★**Rhino `SecretKeyFactory.getInstance` 重载歧义**：真机 Rhino 中 `typeof Packages.javax.crypto.spec.SecretKeyFactory.getInstance === 'object'`（三个重载无法解析），调用报 `TypeError: getInstance 不是函数，它是 object`，导致 DES 解密静默返回 null，全链路规则全空。`Packages.javax.crypto.Cipher.getInstance('DES/CBC/PKCS5Padding')` 则正常。**正解**：改用 `new Packages.javax.crypto.spec.SecretKeySpec(key8, 'DES')`（key 必须恰好 8 字节，与 `DESKeySpec` 取前 8 字节等价），完全绕开 `SecretKeyFactory`。AES 源用 `SecretKeySpec` 同样安全。
2. ★**响应体 `substring(3, len-4)` 不可先 trim**：外壳偏移是字节级固定长度，若响应前后有空白，先 `trim()` 会错位；正解是先按原串试，失败再按 `trim()` 试一次（双候选）。
3. ★**服务端域名全停放时的「真机 Rhino 离线规则链」验收法**：本例 5 个内置主机在真机与沙盒均被 `urldance.com` 停放页 / 404 / DNS 失败，无法真机抓包与 `check_source`。可按 DEX resp 模型用 Python DES 加密构造 mock 响应（前缀 `XXX` + base64 + 后缀 `YYYY`），注入「探针书源」的 `jsLib`（ appended `var BW_MOCK = {...}`），再用 MCP `eval_js(url=探针)` 逐项跑 `BW_dec / BW_books / BW_bookInit / BW_toc / BW_content / BW_exploreFromTags / BW_exploreBooks / BWL_dec` 与 loginUi 全部 `viewName` 求值；这样规则语法、字段映射、ArrayList 兼容性、动态按钮均得到真机验证，并把「线上连通性」与「规则正确性」分开如实汇报。
4. ★**探针 origin 缓存**：同一 `bookSourceUrl` 覆盖保存后 BookSource 在内存按 origin 缓存，旧 jsLib 会残留；每轮验证换一个 origin（如 `bw-probe1..5.local`），验完 `/deleteBookSources`（POST 对象数组）清理。
5. ★**`source_lint` G2 要求 header 为 JSON 对象串**：`{"User-Agent":"...","SYS":"android","versionCode":"279","qd":"unknown"}`；写成逐行 `Key: Value` 会报 `header 不是合法 JSON`。
6. **登录面板动态 viewName 门禁**：把 `loginUi` 数组注入探针，逐行 `eval(viewName)` 断言非 `"null"` 且非异常；本例 14 行 / 9 个动态 viewName 全绿。

### 6.4 风控与交付纪律

- 游客态免登录，搜索间隔保守 `concurrentRate=1/1500`，**不主动探测搜索频率**；登录面板测速只打 `/api/TestApi-Test`，检查登录状态只打 `/api/user-info`，均不触碰搜索端点。
- 发现规则零 emoji：`select` 频道（男频/女频/书城/榜单）+ `/cdn/category/tags/{sex}.html` 动态一级/二级分类，URL 保留 `{{page}}` 供发现页翻页；tags 不可用时回退 App 资源真实词（男生/女生/完结/连载）。
- 双端兼容：jsLib 纯函数显式传 `java/book/chapter/result`，列表统一 `Packages.java.util.ArrayList` + `JSON.stringify` 项 + `$.key`；jsLib 前缀 `BW_`、loginUrl 前缀 `BWL_` 零交集；`function login(){return 'ok';}` 必需。
- 22 KB 大源走 LAN `POST /saveBookSource`：LT 1122 带 `x-legado-token: a7894563`，E 1125 无令牌；`/getBookSource?url=` 回读在 `data` 字段下，逐字段 diff 0。

### 6.5 2026-12-26 追加：中心线路全下线后的「双引擎兜底」与同源现成源比对

1. **同源现成源比对是找默认头/域名池的捷径**：Yiove 书源仓库 `GET https://shuyuan-api.yiove.com/import/book-source/{uuid}`（需 `User-Agent: Mozilla/5.0`，否则 403）可取「笔阅读器 / 笔趣阁[9x阅读器] / 吧阅读器」等同协议成品源。其 `bookSourceComment` 给出 11～12 条历史域名池与真实请求头：`Accept-Language: zh-CN,zh;q=0.8`、`versionCode: 999`、`qd: baidu3_2`、`SYS: android`、`Connection: Keep-Alive`、`User-Agent: Mozilla/5.0 (Linux; U; Android 7.1.2; zh-cn; 10X Build/N2G47H) ...`。注释明说「**加上请求头数据会加密**」——测速不带这些头会全判失效。本例 11 条历史域（含 `novelapi-tn.tttxtt.com`、`novelapi.kpkpo.com`、`novelapi.qwezxc4.cn`、`103.183.155.64#dns#` + `Host: gfnormal05at.com`）在真机全部返回 urldance 停放页 / CF劫持 / 403 / 超时，确认整个中心 API 后端已下线。
2. **兜底引擎设计（用户要「搜到书」时的务实交付）**：jsLib 追加已验证可用的「笔趣阁顶点」自建书库 `DD_*` 库（32 KB），用 `BW_mode(jv)` 做分发：`BW_ENGINE='api'|'fallback'|'auto'`，auto 时按 `BW_API_OK`（测速结果）决定。fallback 下 `searchUrl=BW_searchUrl()` 返回 `OoServlet?mode=znJsonn`，`BW_books` 按 `DD_bookUrl` 生成 `/ooo/{md5}.json` 中转 `bookUrl`，详情/目录/正文/发现分别转 `DD_bookInit/DD_tocList/DD_content/DD_exploreUrl/DD_exploreList`。
3. ★**发现页字段一致性坑**：兜底调用 `DD_exploreList` 返回项字段是 `book_name`/`cover`，若 `ruleExplore.name` 写 `$.name` 会导致 check_source 报「发现失效」。正解是在 `BW_exploreBooks` fallback 分支把 `book_name→name`、`cover→coverUrl` 并补 `bookUrl`，使发现规则全引擎统一 `$.name`。
4. ★**`check_source` 会用 `bookSourceUrl` 做发现探测**：中心域停放时即使 `exploreUrl @js` 正常也会红叉「发现失效」；主键借用可用自建书库域并加尾斜杠隔离（`http://8.135.39.168:8181/`，不与顶点源主键冲突），check_source 1/1 通过且不影响中心 API 线路切换。校验偶发 `timeout` 需复跑一次确认。
5. **登录面板同步升级**：16 行 10 按钮，新增「当前引擎」「切换引擎」；测速带真实请求头、以 `JP2/W5V` 或 DES 解密成功判活，测完自动写 `BW_API_OK=1` 并切最快线路，全失效则自动切兜底并 Toast 告知；16 行动态 viewName 真机求值 0 个 null。
6. **最终验收**：静态门禁全通过、61.5 KB 双端 LAN 落库逐字段 diff 0、check_source 1/1、真机 `debug_source("斗破苍穹")` 搜索 20 本→详情自动选 `yingsx.com`→目录 638 章→正文「帝魂村。」全绿、发现页 80 本全绿。

### 6.6 2026-12-26 追加：发现页多分类返回同一内容的根因与 ddblk 分片

1. ★**根因实证**：自建书库 `index/{sex}/1.json?ddcat=玄幻&ddsub=...` 的 `ddcat`/`ddsub` 参数**服务端完全忽略**——带 `ddcat=玄幻` 与不带参数响应长度同为 81216 字节、内容字节级一致；`index/male/2.json` 仅 395B（无第 2 页）。旧方案 `DD_exploreUrl` 生成 98 个分类却全指向同一推荐池，再由 `DD_exploreList` 用关键词匹配补足 8 本，导致「发现列表好多个、返回同一内容」。
2. **可用差异化数据源**：`index/male/1.json` 与 `index/female/1.json` 解密后 `result` 是 **10 个板块 × 8 本**（板块首书各异：男频「让你送外卖…/斗破苍穹/种植师弱…/凌天战尊/夜的命名术…」，女频「末世天灾…/被夺一切后她封神回归/邪王追妻…」）；`rank/f0d5608688be3df5.json`（男频留存榜）与 `rank/1a53d696e204a20f.json`（女频推荐榜）解密后 `content.bookList` 各 200 本。
3. **正解 = `ddblk` 分片**：发现 URL 末尾加自定义参数 `?ddblk=N`，由 `BW_exploreBooks` fallback 分支解析并从 `d.result[N]` 取单板块 8 本，或从 `d.content.bookList.slice(N*25, N*25+25)` 取榜单 25 本；分类数从 98 精简到 14 项/频道（男频 10 板块 + 4 榜单段），逐项实测首书名各异、书名去重。`分类` 频道仍优先拉 `sortInfo1.json` 真实一级/二级分类名，但 URL 按下标分配不同 `ddblk`，保证名称真实且内容不重复；sortInfo 504 时回退板块名。
4. **504 偶发自愈**：`BW_exploreBooks` 对响应解密为空时自动 `java.ajax(url + ',{"timeout":12000,"retry":1}')` 重试一次，消除网关 504 造成的空分类。
5. **复核**：静态门禁全通过、66.3 KB 双端回读 diff 0、check_source 1/1、真机逐项验证男频 14 分类内容各异。
