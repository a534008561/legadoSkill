# 方法：三余书阁 APP 明文 REST 接口与 check_source 校验词错配

> 2026-12-25 制作「三余书阁」APP 书源（com.zhaozijie.sanyu v1.1.0 / versionCode 14）实锤，配套成品
> [examples/三余书阁_www.sanyu365.com.json](../examples/三余书阁_www.sanyu365.com.json)。
> 数据来源：MT 管理器 MCP 打开 `三余书阁_v1.1.0.apk` 工作区 DEX 反编译 + ProxyPin 抓包（263 条流量）。

---

## 1. 无签名 APP 的最速逆向路径：DEX Retrofit 接口 + 拦截器

本 APP 所有接口明文 JSON、无设备签名、无登录门槛，直接读 DEX 三个类即可拿到完整接口清单，无需逐页抓包猜参数：

| DEX 类 | 作用 |
|---|---|
| `Lp1/b;` | Retrofit service 接口，19 个方法，`@GET("/book/...")` 注解即完整端点 |
| `Lp1/a;` | `baseUrl="https://www.sanyu365.com/"`，拦截器 `r1/a` 统一注入 `appver: 14` |
| `r1/a;` | 遍历 map 调 `addHeader`，抓包实测 UA 为 `okhttp/3.8.1` |
| `m1/b;` | 仓库层，每个方法的 `@QueryMap` 键名（如 `curr`/`limit`/`keyword`/`page_index`/`page_size`/`catId`/`channelId`/`lastBookIndexId`/`query_direction`/`orderBy`） |

接口一览（全部 GET，`{"code":200,"msg":"SUCCESS","data":...}`）：

```
/book/searchByPhone?curr=&limit=&keyword=                      搜索
/book/queryBookDetail/{id}                                     详情
/book/queryIndexListPhone?orderBy=index_num%20asc&bookId=      目录（不传 curr/limit 一次取全）
/book/queryBookIndexContent?query_direction=current&lastBookIndexId=&bookId=   正文
/book/channels                                                 4 个榜单频道（热门/点击/新书/更新）
/book/channelcontent?channelId=&page_index=&page_size=         榜单内容
/book/listBookCategory                                         40 个一级分类（workDirection 0男/1女/3经典）
/book/listBookByCatId?catId=&page_index=&page_size=            分类书籍
/book/classifypopular                                          28 个热门标签
```

## 2. 正文方向参数的实测陷阱：`query_direction=current` 才是按 ID 取章

源码仓库层 `m1/b.e(bookId,lastBookIndexId,query_direction)` 会传 `current`/`next`/`previous`，
但真机实测 `query_direction=next&lastBookIndexId=355460` 返回的仍是 `chapter_id=355460`（未前进），
`previous&lastBookIndexId=355461` 也返回自身。抓包 27 条正文请求全部是 `query_direction=current` + 精确 `lastBookIndexId`。
⇒ 书源目录 `chapterUrl` 固定用 `query_direction=current&lastBookIndexId=<本章id>&bookId=<书id>`，
`query_index` 直接用目录项 `id`，不要依赖方向参数跳章。

## 3. 二级分类的真实语义：APP 热门标签点击 = 关键词搜索

`Lx1/n$a.onItemClick` 对 `d0`（`listBookCategory` 分类）走 `ClassifyBooksActivity` → `listBookByCatId`；
对 `e0`（`classifypopular` 热门标签）走 `k1.c.l(activity, name)` → `SearchResultActivity` → `searchByPhone(keyword=标签名)`。
⇒ 发现页「一级分类」按钮用 `catId`，「二级分类」按钮用 `keyword=<标签>` 的搜索 URL；
不是臆造的二级分类接口，而是复刻 APP 原生交互。用户只有主动点标签时才会发搜索请求，不会抬高浏览发现页的搜索频率。

## 4. ★ 新坑：check_source 报「搜索失效」但搜索实际正常（全局校验词与书库错配）

**现象**：`debug_source(key=综漫)` 搜索 19 本 → 详情 → 目录 97 章 → 正文全绿；`check_source` 却报 `搜索失效`。
HTTP 日志显示校验器用 `keyword=辰东` 请求 `/book/searchByPhone` 返回 200 `{"code":200,"data":[]}`。
**根因**：本站是小型原创/收录书库，没有「辰东」等网文大神作品；`searchByPhone` 按书名子串匹配，
「辰东」无匹配即返回空数组（非风控、非限频、非规则错误）。Legado 源码 `CheckSourceService.doCheckSource`：
`val searchWord = source.getCheckKeyword(CheckSource.keyword)`，而 `BookSource.getCheckKeyword(default)`
优先取 `ruleSearch.checkKeyWord`。
**修复**：在 `ruleSearch` 内加 `"checkKeyWord": "玄幻"`（实测 19 条，取自身分类名做关键词最稳），
`check_source` 立即 1/1 通过；**不需要改搜索规则、更不需要伪造兜底结果**。
**通用判据**：`check_source` 搜索失效时先看 HTTP 日志的实际校验关键词与响应体；
若 200 + 空数组且该词在站点书库确实不存在，即为校验词错配，设 `ruleSearch.checkKeyWord` 为站点实测有结果的词。

## 5. ★ URL 模板坑：`{{page}}` 不能由 helper 盲目追加到任意路径末尾

发现页 URL 由 jsLib `SY_exUrl(path)` 统一加 `SY_BASE` 前缀。若图省事在 helper 里写成 `return SY_BASE+path+'{{page}}'`，
则标签搜索 URL `.../searchByPhone?curr=1&limit=30&keyword=重生` 会变成 `...&keyword=重生{{page}}`
（Legado 只替换 `{{page}}` 文本，不会把它挪到 `curr` 参数），翻页在服务端被当成关键词的一部分。
⇒ helper 只做域名拼接，`{{page}}` 必须显式写在正确的分页参数位置：
`curr={{page}}&limit=30&keyword=...`、`page_index={{page}}&page_size=30`。
落库前对 `exploreUrl` 生成的行逐条打印 URL 检查参数位置。

## 6. 发现页结构与验证闭环

- 2 个 `select`（频道：男频/女频/经典；榜单频道：热门/点击/新书/更新），`action` 为单字符串调用
  `SY_setCh(java,infoMap)` / `SY_setRank(java,infoMap)`，状态写 `source.getVariable/setVariable` 并 `java.refreshExplore()` + Toast。
- 4 榜单按钮（`/book/channelcontent` 服务端无性别参数，故为全站榜，注释里如实说明）+ 按频道切换的 22/17/1 个一级分类 + 28 个热门标签二级分类，全无 emoji。
- `header`：`{"User-Agent":"okhttp/3.8.1","appver":"14","Accept":"application/json"}`；`concurrentRate="1/600"`；未主动探测搜索频率。
- 验证链：`source_lint.py` 全通过 → `node --check` jsLib → MCP `save_source` → `check_source` 1/1 →
  `debug_source` 搜索/详情/目录/正文 + `::发现URL` → `eval_js` 验证 `SY_explore` 频道切换与分类数量、
  `SY_setCh` Toast+refreshExplore → LAN 1122/1125 `POST /saveBookSource` 与 `getBookSource` 回读 16 字段零差异（MD5 相同）→
  E 版 WS 1126 `/bookSourceDebug` 搜索 19 / 发现 28 / 详情 / 目录 37 / 正文全通。

---

## 7. 261225 追加：APP「全部/男/女频道及子分类」真机抓包复核与 v2 频道隔离

用户在三余书阁 APP 里点开「全部频道 / 男女频道 / 子分类」后，ProxyPin 新增 14 条流量（277 缓冲），其中**唯一新增业务请求**是
`GET /book/listBookByCatId?catId=28&page_index=1&page_size=30`（catId=28＝「重生」），其余全是封面图与腾讯广告 SDK 上报。

### 7.1 关键实测：`listBookByCatId` 是「精确命中在前 + 跨分类/跨性别推荐补齐」

抓取到的 catId=28 响应共 14 本，只有 **2 本** `catId===28`（id 838 男频、id 829 女频），其余 12 本来自玄幻/现代言情/悬疑/游戏等分类；
多次请求男女比例会浮动（一次 12男/2女，另一次 10男/4女）。`/book/channelcontent?channelId=1` 热门榜 28 本也是 23男/5女。
⇒ 服务端**没有按 `catId` 严格过滤，也没有 `workDirection` 性别筛选参数**；APP 原生分类页就是「精确匹配置顶 + 混合推荐补齐」，
不能把结果全当该分类的严格子集，也不能指望服务端给男女分榜。

### 7.2 DEX 复核：「全部频道」不是服务端性别通道

- `a2/d;`（首页书城 presenter）：`m1/b.l()` 拉 `/book/channels`，4 个频道 `selected_status=2`（热门/点击/新书/更新，永远选中）；
  `BookTypeSelectionActivity.l0(selected_labels, unselected_labels, alway_selected_labels, ...)` 只是让用户自定义「全部频道」里显示哪些频道/标签，
  选择结果存 SharedPreferences `app-prefs` 的 `selected_book_labels` / `selected_category_labels` / `selected_popular_labels`（`s1/a;`），**不产生任何带性别参数的请求**。
- 性别唯一权威字段是每本书和每个 `BookType` 的 `workDirection`：`0=男频、1=女频、3=经典书籍`。
  `s1/a.e()`（过滤 `workDirection!=0`）与 `s1/a.g()`（过滤 `workDirection==0|1`）只是本地按方向切分类清单。

### 7.3 v2 落地：发现页 全部/男频/女频 三频道 + 客户端性别隔离

1. `频道` select 改为 `['全部','男频','女频']`（默认全部）；`全部` 展示 40 个一级分类（22男+17女+1经典），`男频` 22 个、`女频` 17 个，二级分类均为 28 热门标签。
2. 男频/女频时给所有发现 URL 烘焙 `&sy_wd=0|1`（服务端忽略未知参数，不增加新接口）；
   `ruleExplore.bookList` 改为 `@js:SY_bookList(result, baseUrl)`，函数从 `baseUrl` 读 `sy_wd`，只保留 `workDirection===wd` 的书，
   对 `workDirection` 为 `null`/缺省的书（如搜索结果里的 `综漫之吾名时钟`）保留，避免误杀。
3. 实测：catId=28 全部 14 → 男频 10 / 女频 4；热门榜全部 28 → 男频 23 / 女频 5；
   LT `check_source` 1/1、`debug_source` `::catId=28&sy_wd=0` 首本「重回高考那一年（重生 男频）」→ 详情 → 9 章 → 正文全通；
   E WS 1126 `::catId=28&sy_wd=1` 2 本、`::channelId=1&sy_wd=0` 23 本均解析完成；双端 LAN 1122/1125 回读 16 字段零差异。
