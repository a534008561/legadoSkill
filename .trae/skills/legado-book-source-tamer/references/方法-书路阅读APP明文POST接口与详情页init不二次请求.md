# 方法-书路阅读APP明文POST接口与详情页init不二次请求

> 案例：书路阅读 APP `5.4.2.240402`（versionCode `4800050`，包名 `com.shulu.read`）
> 书源名「书路阅读」，`bookSourceUrl=https://read.beijzc.com`，成品见 `examples/书路阅读_read.beijzc.com.json`
> 分析材料：ProxyPin 抓包 + MT 管理器 MCP（`书路阅读_5.4.2.240402.apk`，工作区 `x1fdu2dk`）

## 1. 逆向结论（DEX + 抓包实锤）

- 业务域：`https://read.beijzc.com`；图片域：`read-img.shushanyy.com`、`short-play.beijzc.com`；其余均为广告/统计域。
- 公共头：`User-Agent: okhttp/4.9.3`、`Content-Type: application/json; charset=utf-8`。
- `sign` 头算法（`s22sS2S2.s22222` EncryptionUtil + `s22sS2S2.s22222S2` MD5）：
  1. `s22sSs2S.s222SSs.SssS2s(url)` 取 `?` 后 query，按 `&`、`=` 拆成 `HashMap`；
  2. `new TreeMap(map)` 按 key 升序拼 `key=value`；
  3. 末尾追加密钥 `@x73v4)qxs&15%6kxsptj!0%zfh@p*dn+2t=q_%7lfx3bn-)df`；
  4. UTF-8 小写 MD5。
  实测 `MD5("timestamp=1798145962244"+密钥)` 与抓包 `sign=2e45ba36512d811a046414c10442466c` 完全一致。
- **服务端当前不强制校验 `sign`/`tokenV2`/`userId`**：只带 UA + Content-Type 的裸 POST 全链路 200；`userLogin/verifyLogin` 是游客自动下发访客 token，所有业务接口游客可用 ⇒ 无登录、无发布页，按约定不写 `loginUi/loginUrl`。
- 核心接口一览（全部 POST，query 带 `timestamp`）：

| 接口 | 请求体 | 说明 |
|---|---|---|
| `/search/v2/multipleSearch` | `{"limit":40,"tabType":1,"page":1,"productType":2,"keyWord":...}` | 返回 `data[].bookList` 多分组；**服务端忽略 page** |
| `/book/bookDetailsInfo/getBookDetailsInfo` | `{"id":"<bookId>","productType":2}` | 详情，含 `lastUpdate:"更新时间：0小时前更新至368章"` |
| `/api/book/chapter/bookChaptersInfo/queryBookChaptersInfoList` | `{"userId":0,"productType":2,"bookId":"<bookId>"}` | 目录一次取全（368 章 ≈ 50KB），条目 `{id,no,t,pay,...}` |
| `/api/book/chapter/bookContent/contentInfo` | `{"chaptersId":"<id>","productType":2,"bookId":"<bookId>"}` | `data` 为纯文本，`\n` 分段 |
| `/book/category/getCategoryAndTagList` | `{"channelType":1或2,"productType":2}` | `labelType=1` 一级分类（男 13 / 女 7），`labelType=2` 标签分组 |
| `/book/category/getTag` | `{"productType":2,"categoryId":<id>}` | 每个一级分类 20 个二级标签（3 个男频分类返回 0） |
| `/book/category/getCategoryBook` | `{"threeCategoryName":[],"serialStatus":0,"wordNumberType":0,"limit":20,"page":1,"userId":0,"productType":2,"categoryId":<id>}` | 分期/状态/字数书单；`serialStatus` 0/1/2，`wordNumberType` 0..4 |
| `/book/node/rankTreeList`、`/book/node/rank`、`/hotsearch/rankList`、`/pagerecommend/v2/moduleList` | — | 游客态服务端恒返 `data:[]`，**不要放假榜单入口** |

## 2. 新坑一：`ruleBookInfo.init` 返回 URL 字符串不会触发二次请求

**现象**：以 `bookUrl=https://read.beijzc.com/book/28656`（伪 URL）配 `ruleBookInfo.init: "@js:SL_infoUrl(...)"` 返回详情 POST URL，debug_source 日志显示：

```
≡获取成功:https://read.beijzc.com/book/28656
≡执行详情页初始化规则
┌获取书名
└        ← 空
```

init 的返回值**被当成解析文本而非待访问 URL**，Legado 没有二次请求，书名/作者/简介全空（只有 `tocUrl` 字段因是 `@js:` 单独求值而正常）。

**正解**（仿三余书阁 `SY_infoInit`）：在 init 内用 `J.post` 自己请求详情并返回**归一化后的 JSON 字符串**，后续字段统一走 `$.bookName` / `$.author` / `$.tocUrl`：

```js
function SL_infoInit(baseUrl, J, S){
  var id=SL_idOf(baseUrl), ts=SL_nowMs();
  var resp=J.post(SL_BASE+'/book/bookDetailsInfo/getBookDetailsInfo?timestamp='+ts,
                  '{"id":'+JSON.stringify(id)+',"productType":2}',
                  SL_toMap(SL_headers(ts)));
  var d=(SL_json(SL_v(resp.body()))||{}).data||{};
  return JSON.stringify({ bookName:..., tocUrl:SL_postUrl(...) });
}
```
要点：`java.post` 第三参必须是 `Packages.java.util.HashMap<String,String>`（E 版兼容），不能传 JS 对象。

## 3. 新坑二：`getCategoryBook.threeCategoryName` 服务端过滤恒空 ⇒ 二级分类走搜索+客户端过滤

DEX `CategoryLabelActivity.s2Ss2ss` 明确把 `getTag?categoryId=` 返回的标签名数组放进 `threeCategoryName`，但实测服务端对下列输入**全部返回 `data:[]`**：

- `["穿越"]` / `["无敌"]` / `["重生"]` / `["爽文"]`（来自对应 `getTag`）
- `["13"]` / `[13]`（标签 ID）、`["两宋元明"]` / `["东方玄幻"]`（书籍三级分类名）
- 带/不带 `categoryId`、带/不带 `userId` 均为 0 条

**降级方案**（不猜参数、不凑假入口）：
- 二级标签按钮生成 `multipleSearch?sl_cat=<一级分类ID>&sl_tag=<标签>` 的 POST URL；
- `SL_bookList` 识别 `sl_cat` 后先按搜索结果里的 `twoCategoryId` 客户端过滤一级分类；若过滤后为空则**回退到未过滤的标签搜索结果**（保证用户点任何标签都有内容，不会出现空白页）。

## 4. 新坑三：搜索忽略 page，需在 `@js` 与列表解析双层截断

`multipleSearch` 的 `page=1` 与 `page=2` 返回完全相同的 3 本书，Legado 翻页会重复展示。处理：
1. `SL_searchUrl(key,page,...)` 在 `page>1` 时返回已验证恒空的 `/book/node/rank` URL；
2. `SL_bookList(result, baseUrl, ...)` 用 `/page\\?":(\d+)/` 从 **URL options body 中被转义的** `\"page\":1` 解析页码，`isSearch && page>1` 直接返回空 ArrayList。
   > 注意正则要容忍反斜杠（`page\\?":`），因为 body 在 URL 里是 JSON 字符串，引号被转义为 `\"`。

顺带验证：**`{{page}}` 放在 URL options 的 `"body":"..."` 字符串里可被 Legado 正常替换**（LT 与 E 版 debug 日志均显示 `"page":1`），无需包成内层 `@js:`。

## 5. 新坑四：带自定义 query 的 path 拼接 `timestamp` 会造成双问号

`SL_postUrl('/book/category/getCategoryBook?sl_ch='+ch, body, J)` 若固定写 `p+'?'+q`，会生成 `...?sl_ch=男频?timestamp=...`（双 `?`），`sl_ch` 值被污染为 `男频?timestamp=...`。
**通用写法**：`SL_BASE+p+(p.indexOf('?')>=0?'&':'?')+q+','+JSON.stringify({method:'POST',headers:...,body:...})`。

## 6. 新坑五：`check_source` 全局校验词不匹配

全局校验词「辰东」在该站搜索返回 0 条，尽管搜索功能正常。用源级 `ruleSearch.checkKeyWord: "玄幻"` 覆盖，`check_source` 1/1 通过。

## 7. 发现页设计（无 emoji、select 切频道、分类与二级分类齐全）

- 3 个 `select`：`频道`（男频/女频/全站）、`状态`（全部/连载中/已完结）、`字数`（全部/100万以下/100万-300万/300万-500万/500万以上），action 写书源变量并 `java.refreshExplore()` 动态刷新；
- `一级分类` 按钮行：男频 13 / 女频 7 / 全站 20，每个分类独立入口直达 `getCategoryBook`，URL 烘焙当前状态与字数参数；
- `二级分类` 按一级分类分组：`展开/收起 XX 二级分类` 按钮切换 `source.getVariable().sl_fold`，展开后显示该分类 20 个标签按钮；默认全折叠避免发现页臃肿；
- `热门搜索` 6 项取自 `/book/node/hotTags` 抓包值；
- 全程无 emoji；搜索加 1.2 秒客户端温和节流（不主动探测限频），`concurrentRate: "1/800"`。

## 8. 验证清单（LT + E 双端）

- LT `debug_source` 搜索「玄幻」→ 3 条；发现分类「都市」→ 20 条；详情 → 372 章目录；正文正常。
- LT `eval_js` 直跑 `SL_explore(java,source,null)` 得 35 行（3 select + 13 分类 + 10 折叠头 + 6 热搜 + 3 分组标题，无 emoji）；Node 桩测 `SL_setCh/SL_setStat/SL_setWord/SL_fold` Toast 与刷新正常。
- LT `check_source` 1/1 PASSED；MCP `save_source` + `get_source` 逐字段一致。
- LAN 1122（带 `x-legado-token`）/ 1125（无令牌）单源回读均 `ALL MATCH`；E 版 WS 1126 搜索/发现/正文全链路通过。
