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
