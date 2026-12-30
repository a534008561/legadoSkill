# 方法 - 菠萝小说 APP 纯接口书源：MD5 参数签名 + CDN 目录 302 + 发现页全分类

> 案例：菠萝小说 v1.2.2（`com.novel.reader.bl`，versionCode 832，XAPK 拆 base APK）
> 成品：`examples/菠萝小说_1.2.2.json`（约 15KB）
> 结论：check_source 1/1；搜索/详情/目录/正文/发现全链路通过；LT 1122 + MCP 1236 落库；E 1125/1126 在制作过程中掉线，E 侧未完成实测（见 §8）

## 1. APK 关键定位（MT MCP）

- `com.novel.reader.bl` → `BlMiApplication.onCreate`：
  - `AppProvider.setAppKey("qcbook", "qcbook_123456")`：**appid=qcbook，签名 key=qcbook_123456**。
- `Lqm1`：网络模块，`g()` 返回 `https://api.qianhongkeji.cn/qcbook/`（还有 beta/test 环境分支，不采用）。
- `Lca0`：Retrofit 接口合集（60+ 方法，注解 `Lby3`=GET、`Lj56`=@Query、`Lk56`=@QueryMap、`Lnl3`=@Field、`Lnu5`=@POST）。
- `Lf71`：签名 interceptor（OkHttp application interceptor）。
- `Lzq0.c(true)`：公共参数；`Lq88.t(key, TreeMap)`：MD5 签名。
- `BlMiApplication` 中 UA 走 OkHttp 默认（本 APK 为 okhttp/5.1.0；AppLovin 内置的 okhttp/4.12.0 与本接口无关）。

## 2. 签名算法（实测）

```
sign = MD5( 所有参数按 key 字典序拼成 k=v& ... + "key=qcbook_123456" ).toUpperCase()
```

- 参与签名的参数：**公共参数 + 本次业务参数**（query/form 合并），空字符串也要保留（如 sourceName=、sourceId=）。
- 请求头**不参与签名**（给请求加 X-Test/Referer/UA 不影响；把 header 算进签名反而 201）。
- `t`=毫秒时间戳；服务端实测**不校验时间窗/重放**（t 减 1 天/10 天仍成功），但仍按实时生成。
- 公共参数（可固定，但 t 实时）：
```
appid=qcbook
model=Pixel 7
brand=google
osversion=15
device_id=0123456789abcdef
optype=2
ostype=0
version_code=832
version_name=1.2.2
package_name=com.novel.reader.bl
channel=blbook
t=<毫秒时间戳>
```
- 未登录不带 uid/token；`PRIVACY_ENABLE` 关闭时不带 gaid/imei/android_id（实测不带也能过签）。
- 签名错误返回：`{"errcode":201,"errmsg":"Invalid sign with appid: qcbook"}`（HTTP 仍 200）。

## 3. 关键接口（base = https://api.qianhongkeji.cn/qcbook/）

| 用途 | 路径 | 参数 |
|---|---|---|
| 搜索 | `authopt/ty/search_books` | sourceName(可空)、sourceId(可空)、keywords、page、pageSize、ctype=1、searchType=0 |
| 详情 | `tf/book` | bid=sourceId |
| 目录 | `tf/chapter_list` | bid、retry=0 |
| 正文 | `tf/chapter_content` | bid、cid、autoBuy=false |
| 分类树 | `ty/all_categories` | 无 |
| 分类列表 | `ty/search_by_category` | freeType、categoryId、page、pageSize；二级用 `tags=<中文标签>`（不是 subCategoryId） |
| 榜单 | `book_mall/book_rank` | ctype(=freeType)、page、pageSize、status(30连载/50完结) |
| 书城频道 | `authopt/book_mall` | 可带 ctype/tid；返回 channelList |
| 频道书单 | `book_mall/channel_books` | mcid、page、pageSize |

- 搜索结果：`data.bookList[]`，字段 `sourceName/sourceId/title/authorName/categoryName/tagList/allWords/coverUrl/intro`。
- 详情：`data.title/authorName/categoryName/tagList/allWords/coverUrl/bigCoverUrl/intro/latestChapter/bid`。
- 目录：`data.chapterList[]`，字段 `bid/cid/title/cidx/modifiedOn/words`。
- 正文：`data.content`（`chargeType` 即使为 1，游客也直接返回全文；无需登录）。
- 封面 CDN 支持 https，规则里把 `http://scdn...` 替换为 `https://` 更稳。

## 4. 实战坑位

### 4.1 目录接口 302 到 CDN，但 JSON 结构不变
- 对 `tf/chapter_list` 的**带签请求**返回 302，Location=`http://scdn.taoyuewenhua.net/app/chapters/{bid}.json`。
- Legado 会自动跟随；CDN JSON 仍是 `{"errcode":0,"data":{"chapterList":[...]}}`，所以 `ruleToc.chapterList` 的 `$.data.chapterList` 解析不用分支。
- 无签请求直接 `{"errcode":202,"errmsg":"Empty app id"}`，不会 302。

### 4.2 搜索排序随 pageSize 变化（重要）
- 同一关键词、同一页，`pageSize=5/10/20` 返回的**前几条完全不同**（各自稳定、可复现）。
- 结论：不是随机/风控/签名错，而是后端按 pageSize 走不同候选排序。书源里固定 `pageSize=20`，不要在不同规则里混用大小。
- 不主动探测搜索频率；APK 内未发现搜索限频逻辑。书源 `concurrentRate=1/2000` 保守限速。

### 4.3 bookUrl 直接带 URL 选项 `{"js":...}` 签名
- 搜索产出的 bookUrl = 详情 API 地址 + `,{"js":"(function(){return(BL_sign(String(result)));})()"}`。
- Legado 请求前执行 options.js，把公共参数补上、t 刷新、重算 sign，详情请求一次到位。
- **bookUrlPattern 坑**：如果 option JS 字符串里有空格（如 `return BL_sign(...)`），`[^\s]+$` 会匹配失败。两条出路：
  1. 生成 option JS 时去掉空格：`return(BL_sign(...))`（本成品做法）；
  2. 或 bookUrlPattern 放宽为 `.+$`。
- 章节 URL 同理：`chapterUrl` 带 options.js，正文请求一次到位，ruleContent 直接解析 `result`（不再二次 ajax）。

### 4.4 发现页：select + 全部一级/二级分类
- `exploreUrl = "@js:BL_explore(infoMap);"`，返回 `JSON.stringify(out)`。
- 第一项 `{title:'频道',type:'select',chars:['男生','女生','其他'],default:'男生',action:'java.refreshExplore();'}`。
- 分类树来自 `ty/all_categories`（男 14 类、女 11 类、其他 1 类），把 `categoryId` + 中文 `tags` 烘进 jsLib 的 `BL_CATS`。
- 每个一级分类整行 `layout_flexBasisPercent:1`，二级标签 0.25 四列；**二级子分类标题只用标签原名，不加“玄幻·”之类前缀**；全部无 emoji。
- 发现 URL 带 `page={{page}}`，必须加 `options.js` 在 `{{page}}` 替换后重签：`BL_sign` 会解析现有 query（不依赖 page 变量）、覆盖 t、重算 sign。
- select 切频道后走 `infoMap['频道']`；E/LT 都在 `java.refreshExplore()` 后可重求值。

### 4.5 目录字数显示：updateTime 不是“更新时间”而是章节附加信息（字数）
- Legado `BookChapterList.kt`：`tocRule.updateTime` 的输出存到 `bookChapter.tag`；当设置 `tocCountWords` 开启时，再用正则 `(?:^|字数[：:、]?|\s+)([0-9万千百\.]{1,6}字)` 从 tag 里抠 `wordCount`。
- 本接口 `chapter_list` 的 `modifiedOn` 是 13 位毫秒时间戳；若填进 `updateTime`，目录里会显示一长串数字（用户看到的“字数位置”）。
- 正解：`updateTime` 输出 `c.words + '字'`（如 `2810字`）。实测 Team debug：`◇章节信息: 2465字` + `⇒已识别到章节信息中的字数`；E `/getChapterList` 返回 `wordCount:"2810字", tag:""`。
- 这是通用坑：凡是 API 章节带 `words` 字段，都应把它映射到 `ruleToc.updateTime`，不要填时间戳。

### 4.6 列表协议按 E 兼容写
- search/explore/bookList/chapterList 的 @js 统一返回 `Packages.java.util.ArrayList`，每项 `JSON.stringify({...})`，字段用 `$.name`/`$.url`。
- 不要直接返回 JS 数组或 NativeObject，E 版会掉条目/空字段。

## 5. 验证记录（2026-12-30）

- `source_lint.py`：静态门禁全通过。
- MCP `eval_js` + `new Function(body)`：jsLib 与 9 段 @js 全部编译通过。
- MCP `check_source`：通过 1/1。
- MCP `debug_source` 搜索「剑来」：20 条 → 详情 → 目录 559 章 → 首章正文；全链路无异常。
- MCP `debug_source` 发现页（免费1/玄幻 page=1）：20 本 → 详情《狂兽战神》→ 目录 4732 章 → 首章正文；全链路无异常。
- 目录字数：`updateTime` 改为 `c.words+'字'` 后，Team debug 显示 `◇章节信息: 2465字`、`⇒已识别到章节信息中的字数`；E `getChapterList` 返回 `wordCount:"2810字", tag:""`。
- 发现页生成：男生 271 项、女生 204 项、其他 3 项（含 select）。
- 分页：分类/标签/榜单 page=2 均返回新 20 条；page=500 返回空列表，自然终止。
- LAN 1122：`/saveBookSource` 成功，`/getBookSource` 回读字段一致（仅 App 补默认 customButton/eventListener/weight=0）。
- MCP 1236 `save_source`（format=json）保存成功。
- **E 版 1125/1126**：服务恢复后回归通过——`POST 1125/saveBookSource` 成功，`GET /getBookSource?url=` 回读业务字段全等；WS `ws://192.168.10.3:1126/searchBook`（subprotocols=['legado']）首帧 20 条全为 `originName=菠萝小说`；`POST /saveBook` → `GET /getChapterList?url=` 返回 559 章（3.0s）→ `GET /getBookContent?url=&index=0` 返回 3593 字符（1.1s）→ `POST /deleteBook` 清理成功。（中间曾因内存压力掉线一次，重开 E 服务后完成补验）

## 6. E 版验证步骤（已跑通）

1. 保存（E 1125 吃单对象、无需 token 也可，带 x-legado-token 亦可）：
```
POST http://192.168.10.3:1125/saveBookSource
Content-Type: application/json
<菠萝小说_1.2.2.json 原样对象>
```
2. 回读单条（绝不调 getBookSources，源太多会崩）：
```
GET http://192.168.10.3:1125/getBookSource?url=https%3A%2F%2Fapi.qianhongkeji.cn%2Fqcbook
```
3. WS 搜索：`ws://192.168.10.3:1126/searchBook`，`subprotocols=['legado']`，发送 `{"bookSourceUrl":"https://api.qianhongkeji.cn/qcbook","key":"斗破"}`；循环收帧，按 `originName=='菠萝小说'` 或 `origin` 过滤。
4. 单本集成：`POST 1125/saveBook` 该书 → `GET /getChapterList?url=<bookUrl>` → `GET /getBookContent?url=<bookUrl>&index=0` → `POST /deleteBook` 清理。
5. 若 E 版发现页 select 不刷新：先确认 `action` 是单个字符串 `java.refreshExplore();`，再确认 `exploreUrl` 返回的是 JSON 字符串。

## 7. 可复用模板片段

```js
// 签名（纯 JS + Packages，jsLib 里可直接用）
function BL_md5(s){
  var md=Packages.java.security.MessageDigest.getInstance('MD5');
  var b=md.digest(new Packages.java.lang.String(String(s)).getBytes('UTF-8'));
  var hx='0123456789ABCDEF',o='';
  for(var i=0;i<b.length;i++){var x=b[i]&255;o+=hx.charAt(x>>4)+hx.charAt(x&15);}
  return o;
}
// options.js 重签：支持 {{page}} 已替换后的 URL
function BL_sign(u){
  u=String(u||'').replace(/,{.*$/,'');
  // 解析 query → 去 sign → 补公共参数 → t=now → sign → 重新编码
}
```

## 8. 经验条目（下次遇到同类 App 直接套）

1. 先找 `OkHttpClient.Builder` 里的 application interceptor：`TreeMap` + `MD5` + `"key="+secret` 是常见国产阅读 App 签名。
2. appSecret 在 `Application.onCreate` 的 `setAppKey(appId, appSecret)` 里，字符串搜索 `setAppKey` 最快。
3. 接口验证四步：无 sign→201 / 正确 sign→0 / 带额外 header 且 sign 不含 header→0 / 把 header 纳入 sign→201，可确定签名输入集合。
4. 先测游客态正文；`chargeType=1` 不等于必须登录。
5. 目录 302 到 CDN 时不用写分支，Legado 跟随后结构一致即可；但要注意 CDN 域名可能是 http。
6. `pageSize` 影响搜索排序的站，固定 pageSize。
7. URL options 里的 JS 字符串带空格会坑 `bookUrlPattern`；统一用无空格写法 `return(...)` 或放宽正则。
8. 发现页全分类烘进 jsLib（`BL_CATS`），`exploreUrl` 只负责按频道生成项，比运行时再请求分类树更快、更稳。
9. 大目录（4732 章）用 `ArrayList + JSON.stringify` 返回约 1s 内完成；不要用 JS 原生数组。
10. 手感验证：先 `eval_js` 直接调 jsLib 测签名/分页，再 `debug_source` 只跑关键链路，减少搜索请求（风控友好）。
