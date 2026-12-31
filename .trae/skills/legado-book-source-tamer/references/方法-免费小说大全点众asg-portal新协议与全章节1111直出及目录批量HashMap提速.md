# 方法：点众新协议 `asg-portal` 明文通道、`1111` 锁定章全文直出与大目录 `ArrayList<HashMap>` 批量提速（261231 免费小说大全实战）

> 蓝本：**免费小说大全 7.26.2**（`com.aikan`，versionCode `11072602`，渠道 `K201017`，点众 `com.dz.*` 系）。
> 成品：`examples/免费小说大全_7.26.2.json`（45KB，主键 `https://asgportal.ssread.cn`，UA `okhttp/4.10.0`，`concurrentRate=1/1500`）。
> 验收：`source_lint` 通过、真机 Rhino `new Function` 编译 7/7、LT MCP `debug_source` 搜索/三频道发现/目录/正文全绿、LT `check_source` 1/1、LT WS 1123 与 E WS 1126 全绿、LT MCP 保存 + E LAN 1125 保存回读全字段一致。
> 兼容版本：`LegadoTeam/legado`（master，3.0，htmlunit-Rhino `org.htmlunit.corejs`）与 `Luoyacheng/legado-E`（main，Mozilla-Rhino `org.mozilla.javascript`）——两版源码均拉取核对并真机运行验证。

---

## 1. 为什么不要照搬旧「卿读」点众协议

`com.aikan` 是点众**新一代重构客户端**（包名前缀 `com.dz`，`BaseDataRequest`/`DomainManager`/`DzNetWorkManager`），与卿读 `3.9.9.3236`（`/asg/portal.do?call=N`、`pri/pub`、双盐 MD5）完全不同：

| 项目 | 老卿读 `3.9.9` | 新点众 `com.aikan 7.26.2`（本案） |
|---|---|---|
| 接口 URL | `https://host/asg/portal.do?call=N`（GET 明文） | `https://host/asg-portal/portal/client/<call>`（POST JSON） |
| 接口编号存放 | `La2/e` 方法调用 `call=N` | 接口方法注解 `Lcom/dz/foundation/network/annotation/J;` 的 `value = "1203"`（smali `.method` 块内 `.annotation` 中，`w$mfxsdq` metadata 里的 `CALL_1203` 字符串只是属性名不是值，直接搜 `const-string` 搜不到路径映射） |
| AES 参数（默认加密通道） | key `dzkjgfyxgshylgzm` / iv `apiupdownedcrypt` | key `dz#7gfy)@#ylgz&m` / iv `$#iupdo)8^dcr*pt`，AES/CBC/PKCS5Padding，hex 小写 |
| 加密请求头 | `start_<hex>` 或 AES POST | `datas` = AEShex(公共头 JSON)，`st` = `l1t5u51n1wk1yfor1ncrypt`；body = AEShex(业务 JSON) |
| **明文通道** | GET `json=` URL 参数 | 请求头 `datas` = **明文公共头 JSON 字符串**、`ueixjkdu` = `euc739shhz7e090394nfnay`（注意不是 `st`！），`Content-Type: application/json; charset=utf-8`，POST body = **明文业务 JSON**；响应直接返回 `{"code":0,"data":{...},"userId":...}` 明文 JSON（无需 `bodyJs` 解密） |
| 业务响应根 | `pri`/`pub` | `code`（0 成功，9 `CODE_NO_UID`，1 参数校验失败）/ `msg` / `data` / `userId` |

### 1.1 协议与域名逆向定位法（MT MCP 静态链路）
1. Manifest `application android:name="com.dz.reader.App"` 确认点众 `com.dz` 系；`assets/dz_config/channel` 读真实渠道号 `K201017`。
2. `DomainManager`（混淆类 `Lcom/dz/business/base/network/o;`）给出域名：
   - 默认 `asgportal.kkyd.cn`（`q()`），兜底 `asgportal.ssread.cn`、`asgportal.dianzhong.com`（`P()` 拼接 `"https://"`）；
   - `1001` 返回的 `data.configVo.backupDaomains` 同样返回这三条 `https://` 完整 URL，交叉验证一致；
   - 注意 `asgportal.rpgsw.cn` 只挂图片/静态资源（封面/头像在该域），实测打 API 返回 **404**，**不能放进 API 线路池**。
3. URL 拼接链：`DataRequest.aR()` → `F9()` = `NetConfig.w.mfxsdq.o() + "/" + Sz()`，其中 `w$mfxsdq.o()` = 当前域 + `/asg-portal/portal/client`，`Sz()` 返回字段 `P`，由 `DzNetWorkManager`（`Lcom/dz/foundation/network/P;`）动态代理读取方法上的注解 `annotation/J`（`lzw(1)` POST + `jjt(value)`）写入。因此用 `mt_apk_search_structured` 搜 smali `Lcom/dz/foundation/network/annotation/` 找出 18 个接口 interface（如 `search/network/P`、`store/network/J`、`reader/network/Ix`），再用 `mt_apk_read_text` 正则 `.method...\.end method` 提取 `value` 与返回请求类，一次拿全 117 个接口编号 ↔ 请求类映射。
4. 请求参数：业务参数在请求类链式方法里用 `com.dz.foundation.base.meta.J.o/mfxsdq/B(this, key, value)` 写入 `getParams()`，序列化后放 POST body；公共头 26 字段在 `BaseDataRequest.Ix()`（`pname/version/channelCode/token/userId/utdidTmp/utdid/...`）序列化后作为 `datas` 头发出（`OkHttpRequester.P` 的第二个 Map 参数 `header` 被 `td()` 循环 `addHeader`）。

### 1.2 明文通道的三个服务端硬校验（实测）
1. `datas` JSON 里 **`utdidTmp` 不能为空**（漏掉或空串返回 `code:1`：`参数非法 utdidTmpmust not be blank;`）。
2. **`userId` 不能为空/不存在**：`userId:""` 时所有业务接口统一返回 `code:9` `用户不存在`；先 POST 一次 `1001`（body `{"requestType":1,"ocpcSeconds":0}`）免费创建游客，返回 `data.userId`（如 `451416124`），之后把该 `userId` 写进 `datas`、`token:""`，全接口 `code:0` 免登录可用。本案默认冻结内置游客 `451416124` 供开箱即用。
3. 分类主接口 `1108` 的 body `sex` **必须 ≤ 2**（传 `sex:"3"` 报 `sex must be less than or equal to 2`）；出版频道用 `channelId:"1"` 并**省略 `sex`** 即可正常返回 12 个出版分类组。

---

## 2. 核心接口速查（全部明文 POST + `ueixjkdu` 实测）

| call | 用途 | 业务 body 参数 | 响应关键路径（根含 `data`） | 要点 |
|---|---|---|---|---|
| `1001` | Init/官方配置 | `{"requestType":1,"ocpcSeconds":0}` | `$.data.userInfoVo`、`$.data.configVo.backupDaomains` | 会下发/创建游客 userId；`backupDaomains` 是权威线路列表（一键取线路按钮用） |
| `1012` | 查余额/书币 | `{}` | `$.data.amount`、`$.data.award` | **纯只读、无副作用**，最适合「检查登录状态」与「测速探针」。注意外层 `j.userId` 不一定等于请求 `datas.userId`（可能回服务端会话最近 uid），面板显示身份应以本地请求用的 `uid` 为准，以 `code==0` 判存活 |
| `1108` | 分类主树 | `{"channelId":"2"}`（可带 `sex`≤2） | `$.data.categoryChannelList`、`$.data.categoryList` | `categoryChannelList`：男生 `channelId:2,sex:1`、女生 `channelId:3,sex:2`、出版 `channelId:1`（sex 3 概念值但 body 别传 3）。`categoryList` 每项 `{title:分组名, id, subCategoryVoList:[{title,id}]}` |
| `1109` | 分类书籍列表 | `{"categoryId":"4","isHasCondition":1,"bookStatus":0,"wordNum":0,"sort":0,"page":1,"twoCategoryName":"题材"}` | `$.data.bookList`（字段 `bookId/bookName/author/coverWap/introduction/statusTips/tags/totalWordSize`）、`$.data.hasMore` | **`categoryId` 是子分类 ID 字符串**，**`twoCategoryName` 是分组标题字符串**（如 `"题材"`/`"情节"`/`"小说"`，对应 `1108` 组的 `title`）。**`isHasCondition:0` 才返回二级筛选条件 `categorySecondVo`**（`1` 时返回 null）！`categorySecondVo` 含 `bookStatusVoList`(0全部/1完本/2连载中)、`wordNumList`(0全部/1 50万以下/2 50-100万/3 100-300万/4 300万以上)、`sortList`(0综合/1最高评分/2最多人阅读/3最近更新)。分页 1 起、`page:2` 返回不同书、越界（如 999）返回 `bookList:[]` `hasMore:0` 自然终止 |
| `1203` | 搜索 | `{"keyWord":"斗破苍穹","page":1,"type":0}` | `$.data.bookList`（标签字段是 **`bookMark`** 不是 `tags`，且无 `totalWordSize`）、`$.data.hasMore` | `keyWord` 原文 JSON 字符串即可，**不要预先 URLEncoder**（服务端明文 JSON 内直接读中文）。本案实测 `code:0` 正常返回 20 本（不像卿读 call=368 封死）。`type:0`、`page` 1 起 |
| `1111` | 详情 **兼** 单章正文 | `{"bookId":"11000077636"}`（详情）或 `{"bookId":"...","chapterId":"12106465"}`（正文） | 详情：`$.data.bookDetail`（`bookName/author/coverWap/introduction/tags/totalWordSize/statusTips`）；正文：`$.data.chapterInfo.content` | ★★**最佳正文通道**：传 `chapterId` 直接返回该章完整正文（`content` 自带 `　　` 缩进分段、首行**无**重复章节名，`nextChapterId` 正确），**连 `hasLock:1` 的 VIP 锁定章也直接返回 3200+ 字全文**（Python 与 LT/E 真机三重实测）！详情不带 `chapterId`（或 `""`）返回 `bookDetail`+首章 `chapterInfo` |
| `1304` | 目录 | `{"bookId":"...","chapterIndex":0,"chapterNum":99999,"listenBook":0}` | `$.data.chapterList`（`chapterId/chapterName/index/hasLock`）、`$.data.bookInfo` | ★**不传 `chapterNum` 默认只给 52 项**！传 `chapterNum:99999` 实测 7140 章的书 **0.82s 单次返回全部 7140 章**（另测 1960/3424/3732/6611 章同样一次拉全），无需 `nextTocUrl` 循环！`index:-1` 且 `chapterName:"封面"` 是封面项需过滤 |
| `1303` | 单章加载（本案不用作正文主通道） | `bookId/chapterId/offset/...` | `$.data.chapterInfo.content` | 免费章可用但正文首行多拼了章节名且去掉了 `　　`；锁定章只回 `status:5 余额不足` + `orderPageVo.previewContent` 100 字试读 —— 不如 `1111` |

---

## 3. 大目录性能坑（真机实测 65 倍提速）★★

### 现象与测量
用 `ruleToc.chapterList = $.data.chapterList[?(@.index >= 0)]`（纯 JSONPath）+ `chapterName = $.chapterName` + `chapterUrl = "@js:..."` 逐条生成章节 URL 时：
- 1960 章：目录列表解析耗时 **4.3s**（~2.2ms/章）；
- 3424 章：**7.2s**；3732 章：**8.0s**（7140 章按比例要 ~16s）。
原因：每条 `chapterUrl` 的 `@js:` 都会走一次 `AnalyzeRule.evalJS`（新建 `ScriptBindings`、创建 Rhino Scope `chainTo`），且 helper 内部重复调 `src.get`（`CacheManager`）、正则解析 `baseUrl`、重新 `JSON.stringify` 整个 26 字段 `datas` 对象。

### 解法：整页目录一次 JS 循环产出 `ArrayList<HashMap>`，字段层纯 JSONPath
`ruleToc`：
```json
{
  "chapterList": "@js:AK_buildToc(result, source, baseUrl)",
  "chapterName": "$.name",
  "chapterUrl": "$.url"
}
```
`AK_buildToc`（放 `jsLib`）只做**一次** JSON.parse 和一次循环（循环内纯 JS + `JSON.stringify(小body)`，无 `src.get` 重复调用——`AK_hdr(src)` 和 `AK_line(src)` 在循环外各算一次拼进 `pre` 前缀），返回：
- 外层 `new Packages.java.util.ArrayList()`；
- 每项 `new Packages.java.util.HashMap()`，`m.put('name', chapterName)`、`m.put('url', 完整1111请求URL选项串)`；
- 循环里直接跳过 `index < 0` 或 `chapterName === '封面'`，天然过滤封面。

实测提速效果（同一台真机 `debug_source` / WS 日志时间戳差）：
| 章数 | 旧逐章 `@js:` 方案 | 新批量 `HashMap` + 纯 JSONPath 方案 |
|---|---|---|
| LT 3424 章 | 7.2s | **0.11s** |
| LT 6611 章（WS 1123） | — | **0.25s** |
| LT 7140 章 | （预计 ~16s） | **0.26s** |
| E 6611 / 3917 章（WS 1126） | — | **0.37s / 0.22s** |

### 为什么必须用 `Packages.java.util.HashMap`（三条铁律，双版源码实锤）
1. **不能返回字符串项或 `NativeObject` 让字段层走 `@js:`**：两版 `AnalyzeRule.getString` 都有特殊分支：
   - `result is NativeObject`：只取 `ruleList.first()` 单段求值（E 版甚至忽略 `Mode.Js` 直接 `result[sourceRule.rule]`，而 `$.name` 的 `rule` 是字面 `"$.name"` → 取不到）；
   - `result is LinkedTreeMap<*, *>`：**Team master 和 E 版都有** `result = result[ruleList.first().rule]?.toString()` 特判 —— `rule` 带 `$.` 时同样取空！
   而 `java.util.HashMap` **既不是 `NativeObject` 也不是 `LinkedTreeMap`**（Gson 的 `LinkedTreeMap` 是另一个类），会进入正常 `for (sourceRule in ruleList)` 循环走 `Mode.Json`（`$.name`/`$.url`）纯 Java JSONPath，零 Rhino 开销，LT/E 双绿。
2. **类名必须写 `Packages.java.util...` 不能写 `java.util...`**：`AnalyzeRule.evalJS` 与 `AnalyzeUrl.evalJS` 的绑定里 `bindings["java"]` 是一个 **Java 对象**（`AnalyzeRule`/`AnalyzeUrl` 实例），`java` 标识符被遮蔽成对象而非包根；用 `Packages.java.util.HashMap` 永远指向 Java 包根，Rhino 两版通吃。
3. URL 选项串转义防手抄：用 `pre = line + '/asg-portal/portal/client/1111,{"method":"POST","timeout":15000,"retry":1,"headers":' + AK_hdr(src) + ',"body":'`（`AK_hdr(src)` 本身就是 JSON 对象字符串，直接嵌入不能再 `JSON.stringify`）+ `JSON.stringify(bStr)` + `}`。内层 `body` 通过 `JSON.stringify(JSON.stringify({bookId, chapterId}))` 语义产出转义字符串，双引号/反斜杠零出错，且 `paramPattern = \s*,\s*(?=\{)` 只在外层 `,{"method"` 处切分（headers JSON 内键值分隔都是 `,"key"` 不会误切）。

---

## 4. URL 选项、`header` 与 `bookUrlPattern` 组合范式

1. **POST URL 选项标准写法**（LT/E `UrlOption` 完全一致）：
   `https://host/asg-portal/portal/client/1203,{"method":"POST","body":"{\"keyWord\":...}","timeout":15000,"retry":1,"headers":{...}}`
   - `UrlOption.getBody()`：`it as? String ?: GSON.toJson(it)` —— `body` 放 **JSON 字符串** 时原样作为 POST body 发出；配合 `Content-Type: application/json; charset=utf-8` 不会触发 `analyzeFields` 表单编码。
   - URL 中不要再把 `body` 写成 JS 对象嵌套后依赖 GSON 宽松模式：`JSON.stringify({method:"POST", body: JSON.stringify(paramsObj), ...})` 一次生成严格合法 JSON。
   - `AnalyzeUrl.initUrl` 顺序：`analyzeJs()`（执行 `@js:`）→ `replaceKeyPageJs()`（先 `{{...}}` 内嵌 JS 求值再 `<a,b>` 页码映射）→ `analyzeUrl()`（切 `,{` 解析 `UrlOption`）。
     - 所以 `exploreUrl` 生成的 item `url` 里把 `"page":{{page}}` 放在 `body` JSON 字符串中（不 encodeURIComponent），Legado 请求第 N 页时 `{{page}}` 自动变成 `N`（已实测 page=1/2 均正确翻页）。
2. **`header` 用静态 JSON 而不是 `@js:` 的三个好处**：
   - 把 `User-Agent: okhttp/4.10.0` 和 `Content-Type` 放 `header`（`{"User-Agent":"okhttp/4.10.0","Content-Type":"application/json; charset=utf-8"}`），满足「书源设置 UA」，且 `source_lint.py` G2 用 `json.loads(header)` 校验不会因 `@js:` 误报「header 不是合法 JSON」；
   - 业务鉴权头 `datas`/`ueixjkdu` 放到每个 API 请求 URL 选项的 `headers` 里（`AnalyzeUrl.analyzeUrl()` 里 `option.getHeaderMap()` 在 `source.getHeaderMap()` 之后 `headerMap[k]=v` 合并覆盖，两版一致），**封面图 CDN（`resali.ssread.cn`）请求就不会被塞入几百字节的业务 `datas` 头**；
   - `bookUrl`/`tocUrl`/`chapterUrl` 均由 `jsLib` 函数读取当前 `source.get('ak_line')` 动态生成 URL 主机，切线路立即生效。
3. **`bookUrl` 直接用 `1111` 详情请求 URL，`tocUrl` 用 `@js:` 从详情 `bookDetail` 产出 `1304` 全量目录 URL**：`BookInfo` 的 `infoRule.tocUrl` 经 `getString(..., isUrl=true)` 处理，绝对 `https://` URL 原样保留 `,{...}` 选项；`tocUrl != baseUrl` 时 Legado 自动拉取目录 URL。
   - `bookUrlPattern` 精确匹配 `1111`：`^https?://[^/\s]+/asg-portal/portal/client/1111(?:,|$)`。`BookList` 中若 `baseUrl`（`res.url`，即不带选项的路径 `/1203`）匹配 `bookUrlPattern` 会误判「链接为详情页」，精确到 `/1111` 后搜索 `/1203` 绝不误判。
4. **搜索/发现 `kind` 字段差异**：`1203` 搜索项标签数组键叫 `bookMark`，`1109` 发现分类项叫 `tags` —— 分别配 `kind: "$.bookMark"`（`getStringList` 自动 join 成逗号串）与 `kind: "$.tags"`。

---

## 5. 发现页 `select` 频道切换与二级分类（无 emoji）

- `exploreUrl = "@js:AK_explore(typeof infoMap!=='undefined'?infoMap:{},typeof source!=='undefined'?source:null)"`，函数内最后 **`return JSON.stringify(out);`**（`exploreKinds()` 取 `.toString()` 后校验 `isJsonArray()`，直接返回 JS 数组会变逗号串导致「发现规则为空」）。
- `ExploreKind` 字段严格对照 `ExploreKind.kt`（两版相同）：`title/url/type/action/chars/default/viewName/style`；`style` 只用 `FlexChildStyle` 的字段（`layout_flexBasisPercent`、`layout_wrapBefore` 等）。
- `select` 铁律（两版相同）：
  - `type: "select"`、`chars: [...]` 数组、`default` 为当前 `infoMap` 选中字符串；
  - **`action` 是单个字符串 `"java.refreshExplore();"`**（写成数组 GSON 解析失败，下拉变列表不变）；框架点击时已自动 `infoMap[title] = chars[position]`；
  - 框架只保证 `@js: exploreUrl` 里有 `infoMap`（显式 `put`）和 `source`（`BaseSource.evalJS` 默认绑定），`AK_explore` 里不依赖 `java`，分类表离线抓取自 `1108` 后内嵌为 `AK_CATS` 常量，秒出 200+ 项。
- 本案结构（当前最终版）：4 个 select（`频道`：男频/女频/出版；`状态`：全部/完本/连载中 → `bookStatus` 0/1/2；`字数`：5 档 → `wordNum` 0..4；`排序`：4 档 → `sort` 0..3，前 2 行各 2 个 `flexBasisPercent:0.5`）+ 每个一级分组上方一条**满格分组标题**（`title:组名`、`url:''`、`type:'button'`、`action:''`，`style:{layout_flexBasisPercent:1,layout_wrapBefore:true,layout_flexGrow:0}`，居中纯标题、点击无动作、不进分类 Tab）+ 其下**纯子分类名四列**（`title:sTitle` 不带 `组名·` 前缀，`layout_flexBasisPercent:0.25, layout_flexGrow:0`；URL body 里 `categoryId`=子类ID、`twoCategoryName` 仍传 `gTitle`；`{{page}}` 无限翻页、越界空列表自然终止）。早期「`组名·子类名` + 0.33 三列」写法已被用户反馈修订取代。
- 修改 `exploreUrl` 字符串本身会改变 `md5(bookSourceUrl + exploreUrl)` 缓存键；切换 select 时 `java.refreshExplore()` → `clearExploreKindsCache()` 会同时清 `aCache` 和内存 `exploreKindsMap`，两版实测有效。

---

## 6. 登录面板 V1 动态（LT + E 双兼容）源码级要点与踩坑

E 版不支持 V2 `{"version":2}`（解析空白），统一用 **`loginUi = "@js:AKL_rows()"`**，`loginUrl` 放纯函数声明 + 顶层 `function login(){...return 'ok';}`（✓ 按钮强制检查 `typeof login=='function'`，否则报 `Function login not implements!!!`）。

1. **两版 `SourceLoginDialog` 绑定一致**（已拉取 `LegadoTeam/legado` master 与 `Luoyacheng/legado-E` main 核对）：
   - `loginUrl = source.getLoginJs()`：只取 `loginUrl` 文本（剥 `@js:`/`<js>` 后），`jsLib` 文本不在 `$loginJS` 里，但在 `source.evalJS` 的 `sharedScope`（父作用域/prototype）中 → **`loginUrl` 函数可以调用 `jsLib` 纯函数，但必须把 `src`/`jv` 等显式传参进去**（jsLib 函数自身作用域链看不到调用者局部的 `java`/`result`）。
   - `evalUiJs`（跑 `loginUi` 的 `@js:` 和 `viewName`）：`source.evalJS("$loginJS\n$codeStr") { put("result", result); put("book",...); put("chapter",...) }` —— 显式 bindings 里**没有 `java`**（`BaseSource.evalJS` 默认塞的 `java` 是 `BaseSource` 自身，没有 `longToast`/`reLoginView`）。⇒ **`AKL_rows()` 内只用 `source.get(...)` 和纯 JS，绝不调 Toast/测速/reLoginView**。
   - 按钮 `action`：`source.evalJS("$loginJS\n$action") { put("java", sourceLoginJsExtensions); put("result", getLoginData(rowUis)); put("book",...); put("chapter",...); put("isLongClick",...) }` → action 里 `java.longToast`、`java.toast`、`java.ajax`、`java.ajaxTestAll`、`java.reLoginView(false)` 全可用；`result` 是以 **`rowUi.name` 为键**的 Map（读值用 `typeof res.get==='function' ? res.get(k) : res[k]` 双兼容）。
2. **动态按钮文字与刷新**：
   - 动态文字直接拼在 `rowUi.name`，**完全省略 `viewName` 字段**（E 静态 `viewName` 会显示字面 `null` 的坑）；只用 `text`/`button` 两种 type（E 不渲染 `label`），`action` 全部指向 `loginUrl` 中的函数调用。
   - 刷新统一 `java.reLoginView(false)`（两版 `@JvmOverloads` 都有无参和 `boolean` 重载）：`deltaUp=false` 走 `flexbox.removeAllViews()` 全量重建，按钮名里的新延时 ms、`【当前线路】` 标记立即更新；`deltaUp=true` 按 `name` 匹配旧行，名字一变容易错位漏刷，面板状态行不要用 `true`。
   - `RowUi` 公共字段只用 `name/type/action/chars/default/style`（`key/hint/value/countdown` 是 Team 扩展字段，为兼容 E 别用）。
3. **文本输入框防焦点丢失与防半输入污染**（本次实战明确设计）：
   - 文本行 `action` 会在 TextWatcher 600ms 防抖触发：里面**绝不调 `reLoginView`**（重建视图会销毁键盘焦点、打断打字）。
   - `发布页网址` 输入可直接存 `ak_pub`（不影响 API 请求）；但自定义 `userId`/`token` **只写 `ak_cuid_draft`/`ak_ctoken_draft` 草稿键**，必须点「应用自定义身份」按钮或 ✓（`login()`）才写入正式 `ak_cuid`/`ak_ctoken` —— 否则用户打到一半的数字会被下一次后台请求的 `datas` 拿去用导致 `code:9`。
4. **身份与线路持久化用 `source.get`/`source.put`**（`BaseSource.put/get` → `CacheManager` `v_<getKey()>_<k>`，两版代码完全一致，进程重启保留，覆盖重装书源主键不变则保留）。不要混用 `java.get`/`java.put`（在 `AnalyzeRule`/`AnalyzeUrl` 上被重写成 `chapter`/`ruleData` 变量，在 `JsExtensions` 上又是 `CacheManager` 另一键空间，跨规则面板极易读不到）。`source.getVariable`/`setVariable` 也可用，但存多键时单键 `get/put` 更直观互不覆盖。
5. **`jsLib` 与 `loginUrl` 命名空间隔离**：`jsLib` 全部 `AK_*`，`loginUrl` 全部 `AKL_*` + `login`，静态门禁检查两集合交集为空；两边顶层禁 `const/let` 用 `var`/`function`，防重复 eval 变量重声明。

---

## 7. 测速 ms 回填与一键从发布页获取线路（全部非搜索探针）

- **测速 API**：两版 `JsExtensions` 一致：`java.ajaxTestAll(urls, timeoutMs, skipRateLimit)` → `Array<StrResponse>`。
  - 源码 `executeStrRequest`：成功时 `strResponse.putCallTime((System.currentTimeMillis()-startTime).toInt())`；`isTest=true` 时网络异常**不抛出**而是返回 `callTime` 为负值（-2 超时/-3 DNS/-4 拒绝/-5 Socket/-6 SSL/-1 超时/-7 其它）的 `StrResponse`。第三参传 `true`（`skipRateLimit=true`）绕过书源 `concurrentRate=1/1500` 限速，否则测速会被限速器拖成几秒排队，测出来的不是真实延时！
  - Rhino 读 `callTime` 三通道兜底：`typeof r.callTime==='function' ? r.callTime() : (typeof r.getCallTime==='function' ? r.getCallTime() : r.callTime)`。
  - **判活必须同时看响应体**：`ct >= 0` 且 `body` 含 `"code":0`（否则一个 404 返回 200 假页的域或图片 CDN 会被误判为快线路）。
- **测速探针 URL**：POST `1012` body `"{}"`，URL 选项自带 `headers`（`datas`+`ueixjkdu`+`Content-Type`+`User-Agent`），完全不碰搜索接口 `1203`。
- **测速按钮**：分两阶段 Toast（`开始测速...` → `测速完成：X/Y 条可用...`），测完把每条线 ms（或 `超时`）写入 `ak_ms`，若当前选中线路失效则自动切到最快可用线路并说明，`longToast` 汇总 + `reLoginView(false)`，每个线路按钮 `name` 变为 `点击切换线路 asgportal.ssread.cn（延时 66ms）` / `【当前线路】...（延时 66ms）`。
- **一键从发布页获取网址路线按钮**：
  1. 读取「发布页网址」输入框当前值（从 action 的 `result` 直接取视图里的实时文字，用户没失焦也能读到；存 `ak_pub`），`longToast` 第 1 阶段提示。
  2. 双源抓线：`java.ajax(pubUrl, 10000)` 抓发布页 HTML 正则提 `https?://host` + `java.ajax(1001接口)` 读官方 `data.configVo.backupDaomains`；加上内置 3 条线路合并去重（上限 12 条防面板过长）。
  3. **域名过滤**：只收 `asgportal*` 或 `api.*` 等业务 API 域，明确排除 `resali`（图床）、`bookimg`、`log.`、`beian` 等；`asgportal.rpgsw.cn` 虽形似但实测 API 404，会被第 4 步活性验证自动剔除。
  4. `longToast` 第 2 阶段提示候选数 → 逐候选 `ajaxTestAll` 验证+测速 → 第 3 阶段 `longToast` 结果汇总并更新 `ak_lines`/`ak_ms`/`ak_line`，`reLoginView(false)` 后为**每个获取到的网站各生成一个独立切换按钮**并把测得 ms 写进各按钮名。

---

## 8. 调试与保存通道（MCP + LAN + WS）精确参数与协议

### 8.1 LT（LegadoTeam，HTTP Web 1122 / WS 1123 / MCP 1236）
- MCP 地址 `http://192.168.10.3:1236/mcp`，请求头 `X-Legado-Token: a7894563`；先 `initialize` 拿响应头 `Mcp-Session-Id`，后续请求带上（session 失效重 `init`）。本案例通过 Python `urllib` 直接 POST JSON-RPC（不经过 LLM 内联手写长 JSON），彻底避免长参数截断/转义损坏。
- `save_source` 参数：`{"source": "<紧凑BookSource JSON字符串>", "format": "json"}`（**`source` 必须是 JSON 字符串，不能传对象**）。成功后用 `get_source`（`{"url": bookSourceUrl}`）回读 JSON 比对字段：
  - 业务字段（所有 `rule*`、`jsLib`、`loginUrl`、`loginUi`、`searchUrl`、`exploreUrl`、`header`、`bookUrlPattern`、`concurrentRate`）100% 字节一致；
  - `save_source` 覆盖时会刷新 `lastUpdateTime`（更新排序时间戳），`check_source` 后 `respondTime` 变为实测响应 ms（如 `60000→10684`），这两项是 App 自动维护的正常差异。
- `debug_source`：`{"url": bookSourceUrl, "key": ..., "timeoutSec": 120}`。与 `check_source`、`eval_js` **共用应用内调试互斥锁 `debugMutex`**（`check_source` 描述写明「校验期间书源调试不可用」，必须串行执行，不可并发调用！）。
- LT LAN HTTP：`POST http://192.168.10.3:1122/saveBookSource`（body 单个 `BookSource` JSON 对象，头 `x-legado-token`），返回 `{"data":"","errorMsg":"","isSuccess":true}`；单源查询 `GET /getBookSource?url=<urlencoded>`。
- LT WS 调试（已实测通过）：
  - URL：`ws://192.168.10.3:1123/bookSourceDebug`（**必须带 `/bookSourceDebug` 路径**，`WebSocketServer.WEBSOCKET_ROUTES` 白名单含 `/bookSourceDebug`、`/rssSourceDebug`、`/searchBook`，根路径 `/` 返回 404）。
  - 鉴权与握手：使用 `websocket-client` 的 `create_connection(url, subprotocols=["legado", "legado.token." + base64url_no_pad(token)], header=["x-legado-token: " + token], suppress_origin=True)`（`hasValidJsSourceWebSocketProtocol` 要求 `Sec-WebSocket-Protocol` 恰好两个子协议且第二个为 `legado.token.<base64url无等号>`；`suppress_origin=True` 避免 Origin 检查 403）。

### 8.2 E 版（legado-E，LAN HTTP 1125 / WS 1126）
- 无 MCP。LAN 保存 `POST http://192.168.10.3:1125/saveBookSource`（body 单源 JSON 对象，无需 token），`isSuccess:true`；单源回读 `GET /getBookSource?url=<urlencoded>`（本案例回读全字段 diff `[]` 完全一致）。
- ★**严禁请求 E 的 `/getBookSources` 全量书源接口**（用户书源多时会直接把 E 版 Web 服务打崩/空响应），查重和回读一律用单源 `/getBookSource?url=`。
- E WS 调试：`ws://192.168.10.3:1126/bookSourceDebug`（端口=HTTP+1），无鉴权（`subprotocols=['legado']` 或直接连均可），首帧发 `{"tag": bookSourceUrl, "key": ...}`；服务端 ping 保活，`state=-1`（失败）或 `1000`（正文解析完成）时主动关闭连接。注意 E 版对不存在的 `tag` 会静默忽略不发错误帧（客户端看到空日志先检查是否已保存该 `tag` 的源）。

### 8.3 `Debug.startDebug` 的 `key` 语义（读 `model/Debug.kt` 源码 + 真机双端验证）
| `key` 写法 | 实际调试流程 | 是否触发搜索接口 |
|---|---|---|
| 普通词（如 `斗破苍穹`） | 搜索第 1 页 → 第 1 本书详情 → 全目录 → 第 1 章正文（日志含 `搜索页解析完成/详情页解析完成/目录页解析完成/正文页解析完成`） | 是（1 次搜索） |
| `::URL`（URL 中无 `::` 即可，代码 `substringAfter("::")`） | 直接以 `URL` 为发现页列表地址拉第 1 页（`WebBook.exploreBook(url, page=1)`，走 `ruleExplore`）→ 第 1 本书详情 → 目录 → 正文 | **否** |
| 裸绝对 URL | 作为 `book.bookUrl` 直接走详情 `infoDebug` → 目录 → 首章正文 | **否** |
| `++URL`（`++` 后接 `tocUrl`） | `book.tocUrl = URL` 直达 `tocDebug`（`getChapterList` 走 `ruleToc`）→ 首章正文 | **否** |
| `--URL`（`--` 后接章节请求 URL） | `BookChapter(url=URL)` 直达 `contentDebug`（`WebBook.getContent` 走 `ruleContent`）——**测指定 VIP 章节正文最精准的工具** | **否** |

---

## 9. 静态门禁与测试矩阵（交付前必跑）

1. **技能静态门禁**：`python3 scripts/source_lint.py 书源.json` → 全通过（注意 G2 会拿 `json.loads(header)` 解析静态 JSON，所以动态头放 URL 选项 `headers`、静态 UA 放 `header` 可零误报通过）。
2. **Node `vm` 语义仿真**（模拟两版作用域与 Java 对象差异）：
   - `new vm.Script(jsLib)`、`new vm.Script(loginUrl)` 顶层编译（抓顶层非法 `return`）；所有 `@js:` 段 `new vm.Script` 编译；
   - 专门测试 **`AKL_rows()` 在无 `java` 绑定的 `ctxUi` 中可正常生成**（模拟 E 版 `evalUiJs` 只有默认 `java=BaseSource` 无面板方法的场景），而按钮 `action` 在有 `java` 的上下文运行；
   - `ExploreKind` 字段名/类型白名单断言（`typeof action==='string' && !Array.isArray(action)`、`chars` 数组、`default` 字符串、`style` 键属于 `FlexChildStyle`）——**本地直接 JS 对象测试会绕过 GSON，必须显式断言字段类型模拟 GSON 契约**；
   - 全文正则扫 emoji（`[\u{1F300}-\u{1FAFF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}]`）在 `exploreUrl` 产物与 `loginUi` 按钮名中均为 0；
   - 用真实抓取的响应体回放测试 `AK_buildToc`（封面被过滤、返回 `HashMap` 的 `name/url` 可被 URL 选项 JSON.parse）与 `ruleContent`（免费章与 VIP 章全文长度断言 >3000 字）。
   - Node `vm` 中模拟 `Packages.java.util.ArrayList/HashMap` 时注意给沙箱 `context` 注入 `Packages` mock 类并提供 `.put(k,v)/.get(k)/.add(x)`。
3. **真机 Rhino `eval_js` 编译门禁**：`new Function(jsBody)` 逐个编译 `jsLib/loginUrl/5组@js`，再 `eval` 跑 `AKL_rows()` 计数。注意：在 `eval_js` 里**每次调用是独立局部作用域**，`loginUrl` 函数不会保留到下一次 `eval_js`；测试时要在同一段脚本里先 `eval(jsLib字符串字面量); eval(loginUrl字符串字面量);` 再执行动作。避免在 JS 里直接拼接后调 `source.evalJS(...)`（拼接产生 Rhino `ConsString` 会报「找不到方法 evalJS(ConsString)」，须 `String(...)` 转 Java String），且 Kotlin lambda 语法 `{ put(...) }` 在 JS 里不是合法语法。

---

## 10. MT MCP（`http://127.0.0.1:8787/mcp`）直连排障三坑（本次实测）

1. DSH 会话内桥接的 `mcp__mcp_*__mt_apk_search_structured`、`mt_file_*` 等工具多次直接报泛化 `MCP 工具调用失败`，而**用 Python `urllib` 直接 POST 用户给的 `http://127.0.0.1:8787/mcp` 95 个 MT 工具全部正常**（`initialize` 非必需即可直接 `tools/list`/`tools/call`）。遇到桥接工具泛化报错，立刻改直连 `127.0.0.1:8787/mcp`。
2. `mt_apk_read_text` 参数 **`limit` 范围是 `1..2000`**：传 `5000` 会返回 `ok:false, error.code="INVALID_ARGUMENT"`（JSON 内容里，HTTP 状态仍是 200）。如果封装脚本只写 `r.get('data') or {}` 而不打印 `error.issues`，就会**静默拿到空字符串**，极易误判成「DEX 里没搜到/类不存在」！封装函数必须先检查 `r.get('ok') is False` 并抛出 `r['error']`。
3. `mt_apk_dex_read_pseudocode` 的结果数组键是 **`data.items`**（不是 `results`），每项 `locator/text/hasMore/error`；读取 `dex_method:` 级伪代码时 `reads[].locator` 必须保留完整的 `dex_method:Lcom/...;->method(...)V` 前缀（批量 helper 函数不能看到含 `->` 的串还盲目补 `dex_class:` 前缀，否则返回空）。类字段提取最稳的是 `mt_apk_read_text` 读 `dex_class:...` smali 后正则 `.field` 与 `.method`（`dex_read_class_outline` 在本次环境对 Bean 字段返回空列表，smali `.field` 一拿一个准）。

全程用 MT MCP 在线反编译（54,006 类、13 dex）未跑整机 jadx，避免了以往 64MB 大 APK jadx 吃光内存杀掉 MT MCP 服务的问题。

---

## 追加修订（2026-12-31）：发现页改为「满格分组标题 + 纯子分类四列」

- **用户反馈**：`热门`、`题材` 这类组名不要拼在子分类前面（如 `热门·玄幻`、`题材·都市`），而应在各组分类上方形成一条铺满整行的标题。
- **最终写法（`jsLib` 内 `AK_explore`）**：
  - 组标题项：`{title: gTitle, url: '', type: 'button', action: '', style: {layout_flexBasisPercent: 1, layout_wrapBefore: true, layout_flexGrow: 0}}`。
    - 源码核对（本机 Team 3.26122721 `ExploreAdapter` / `Lxr/c.onClick` / `FlexChildStyle`）：`type:'button'` 用普通圆角 TextView 渲染，`layout_flexBasisPercent:1` 独占整行，`layout_wrapBefore:true` 保证另起一行，`layout_justifySelf` 缺省即居中；`action:''` 在 `isBlank` 检查后直接 return，**点击纯标题不弹 Toast、不发请求、不跳页**；`type:'button'` 也不会进入 `ExploreShowActivity` 顶部分类 Tab（Tab 只收 `type=='url'` 且 `url` 非空的项）。
  - 子分类项：`title: sTitle`（纯名称，去掉 `gTitle + '·'` 前缀），`url: AK_expCatUrl(sId, gTitle, ...)`，**`twoCategoryName` 仍传 `gTitle`**（接口必需，显示名与请求参数解耦），`style: {layout_flexBasisPercent: 0.25, layout_flexGrow: 0}`（四列网格，行满自动换行，无需子项 `wrapBefore`）。
  - 各频道项数：男频 `4 select + 5 标题 + 227 子类 = 236`；女频 `4 + 4 + 230 = 238`；出版 `4 + 12 + 105 = 121`。
- **发现页两级缓存免手动刷新技巧**：
  - 源码 `BookSourceExtensions`（`Lro/g.f`）的 `exploreKindsKey = md5(bookSourceUrl + exploreUrl)`，同时作为内存 `ConcurrentHashMap(sourceKinds)` 和磁盘 `aCache` 的键。
  - 覆盖保存书源时若只改 `jsLib` 而 `exploreUrl` 字符串不变，两级缓存可能仍命中旧 JSON；本次微调 `exploreUrl` 字符串空白（语义不变），`md5` 随之变化，双端下次打开发现页自动重算，无需手动点「刷新」。
  - `check_source` 与 `BookSourceDebugActivity` 选默认发现 URL 时都会跳过 `url` 为空/空白的项，自动取第一个非空 `url` 的子分类项，故纯标题行不影响 `check_source`。
- **真机回归**：`source_lint` 通过；LT MCP `save_source` / E LAN 1125 落库回读业务字段 diff 0；LT Rhino `eval_js` 求值 `AK_explore` 通过；LT `check_source` 1/1 通过；LT WS 1123 与 E WS 1126 对「男频/热门/玄幻」「男频/题材/都市」「出版/小说/幻想小说」三组链接均 `发现 20 本 → 详情 → 目录(3424/7140/12 章) → 正文` 全链路通过、0 异常。
