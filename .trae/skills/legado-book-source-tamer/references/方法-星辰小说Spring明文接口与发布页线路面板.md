# 方法：星辰小说（fanxia / quickapi.biduwenxue.com）Spring 明文接口书源与发布页线路面板

> 沉淀来源：261113 星辰小说 5.1.5.5（免登会员，com.reader.fanxia）书源制作。
> 工具链：ProxyPin 抓包 + MT 管理器 MCP 反编译 + LegadoTeam MCP 调试 + LAN 1122/1125 双端交付。
> 交付成品：`examples/星辰小说_5.1.5.5.json`（25KB，LT+E 双端全绿，含 select 男女频）。

---

## 一、站点定性（ProxyPin + APK 反编译双向实锤）

| 项 | 结论 | 证据 |
|---|---|---|
| App | 星辰小说 5.1.5.5「免登会员」`com.reader.fanxia` | MT `mt_apk_list_available_apks` |
| 后端 | `https://quickapi.biduwenxue.com`（appname=fanxia, channelCode=400000） | APK `Lcom/lingmaowenxue/common/config/Url;` 的 `BASE_URL` |
| 签名/token | **完全没有**。明文参数，无 sign / token / 时间戳 | 抓包 112 条请求对照：去掉全部设备参数（userId/androidid/device/manufacturer/versionName/appname）后详情/目录/正文/榜单/分类/搜索仍 `code:0` |
| 登录 | **游客自动注册即免登会员**：`POST /api/registerOrLogin/user` 返回 `nickname:"游客1491332980"` `marks.isVip:0`，全链路不校验登录态 | 抓包 `mwdtgfrcMhaCkUh8`；⇒ `loginCheckJs` 留空（不写比写错安全），不写登录框 |
| UA | `okhttp/4.9.2`（App OkHttp 默认） | 全部请求头一致；书源 `header` 设 `{"User-Agent":"okhttp/4.9.2"}` |
| 图片 | 封面字段 `cover` 是相对路径 `pic/book/...`，前缀 `https://biduwenxue-img.oss-cn-beijing.aliyuncs.com/` | APK `Constants.PICTURE_ROOT_URL`、`ImageViewAttrAdapter.imgParam` |
| 搜索限频 | 未观察到限频；**按用户要求不主动探测搜索频率**，只设保守 `concurrentRate:"1/800"` 兜底 | 搜索只在 `debug_source` 跑过一次关键词，其余全用发现页/详情 URL 回归 |

### 接口清单（全部为 `/api/...`，Host 固定）

| 接口 | 方法 | 关键参数 | 响应路径 |
|---|---|---|---|
| `/api/search` | **POST** | `keywords`, `pageNo`, `pageSize` | `$.data.pageList` |
| `/api/search/suggest` | GET | `s`, `size` | 联想词（书源不用） |
| `/api/search/lib` | GET | `s`=分类ID, `pageNo`, `pageSize` | `$.data.pageList`（发现页分类） |
| `/api/book/info` | GET | `bookId` | `$.data.book` + `$.data.author` + `$.data.category` + `$.data.firstChapter` + `$.data.content` |
| `/api/book/chapters` | **GET** | `bookId`, `pageNum`, `pageSize` | `$.data.pageUtil.pageList`；`pageSize=100000` 一次拿全目录（502/1608 章实测） |
| `/api/chapter/info` | **POST** | `bookId`, `chapterId` | `$.data.content`（`<p>` HTML，Legado 自动净化） |
| `/api/rankBookList` | **POST** | `current`=页, `pindao`=1男/2女, `rankType`=1人气/2收藏/3字数, `pageSize` | `$.data`（数组） |
| `/api/book/rankList` | POST | — | 榜单名称（男/女各 3） |
| `/api/book/allCategorys` | GET | `channelid`=1/2 | 男频 17 + 女频 7 分类 ID |
| `/api/boutique/columnList` | POST | — | 精品栏目（实测只有 id=130 女生） |
| `/api/boutique/columnContent` | **POST** | `columnId`, `pageNum`, `pageSize` | `$.data[].dataList`（嵌套，需摊平） |
| `/api/registerOrLogin/user` | POST | 设备参数 | 游客号（书源不调） |

---

## 二、★新坑 1：Spring 参数绑定 —— POST 接口可把动态参数放 URL query（本次核心）

### 现象
`/api/search`、`/api/rankBookList`、`/api/chapter/info`、`/api/boutique/columnContent` 抓包里都是 `application/x-www-form-urlencoded` POST body 带参数。
按常规应写 `URL,{"method":"POST","body":"keywords={{key}}&pageNo={{page}}..."}`，但 **Legado 的 `{{page}}` 只替换 ruleUrl，不替换 UrlOption.body**（源码 `replaceKeyPageJs` 只处理 URL），所以 POST body 里的 `{{page}}` 会原样发出 → 发现页无法原生翻页，只能退回 `UrlOption.js` 重签/改 body（青橙 v4 那套复杂方案）。

### 对照实验（ProxyPin `send_request`，从手机出口发，非压测搜索频率）
| 组 | 请求 | 结果 |
|---|---|---|
| A | `POST /api/rankBookList?current=1&pindao=1&rankType=1&pageSize=30` body=`x=1` | `code:0` 5 本《龙婿医尊》 |
| B | 同上 `current=2` | `code:0` 4 本《官府发老婆》⇒ **页码生效** |
| C | `POST /api/chapter/info?bookId=207376&chapterId=2757706` body=`x=1` | `code:0` 第二章正文 ⇒ 章节 ID 生效 |
| D | `POST /api/search?keywords=斗破苍穹&pageNo=1` body=`x=1` | `code:0` 10 本 ⇒ 关键词生效 |
| E（反向验证） | `GET /api/rankBookList?...` | `{"code":500,"msg":"Request method 'GET' is not supported"}` ⇒ method 仍必须 POST |
| F（反向验证） | `POST /api/book/chapters?bookId=...` | `{"code":500,"msg":"Request method 'POST' is not supported"}` ⇒ 该接口必须 GET |

### 根因
后端是 Spring，`@RequestMapping` 未限定 method 时**同时接受 query 参数与 form body**（同名参数绑定）；而 `code:500 Request method 'X' is not supported` 说明 `@RequestMapping(method=...)` 对**具体接口**是限定的，只是参数来源不限。

### 定式（可复用）
```
POST 类： URL?动态参数={{page}}...,{"method":"POST","body":"x=1","headers":{"Content-Type":"application/x-www-form-urlencoded"}}
GET  类： URL?动态参数={{page}}...
```
- `body:"x=1"` 只是满足 POST 需要有个 body（实测空 body 也可），**真实参数全在 query**；
- 于是 `{{page}}` 由 Legado 原生替换 → 发现页/搜索无限翻页，**不写死页码上限**（符合用户要求，站点以后加书自动跟随）；
- 章节 URL 也在 `ruleToc.chapterUrl` 的 `@js` 里拼 `?bookId=..&chapterId=..,{POST opt}`，天然带 UrlOption；
- **E 版零兼容风险**：列表全用纯 JsonPath（`$.name` 等），`@js` 只返回 `Packages.java.util.ArrayList`，不返回 JS 原生数组。

★ 通用判据：遇到「POST 接口要做原生翻页」，先花一次请求验证 `把参数挪到 query + body 塞占位` 是否仍 `code:0`；若服务端认 query，就**不必上 `UrlOption.js` 重签那套复杂方案**。

---

## 三、★新坑 2：Rhino 里 `Object.prototype.toString.call(JSON数组)` 返回 `[object global]`

### 现象
精品栏目 `columnContent` 返回 `data:[{id:346,dataList:[...55本...]}]`，我写的列表标准化 `@js` 用
`Object.prototype.toString.call(d)==='[object Array]'` 判别 → 发现页 **0 本**（静默失败）。

### App 内 `eval_js` 实锤
```js
var raw=String(java.ajax('.../columnContent?...'));  // GET 时返回 code:500 data:null
var d=JSON.parse(raw).data;
typeof d            // 'object'
Array.isArray(d)    // false
Object.prototype.toString.call(d)  // '[object global]'   ←★不是 '[object Array]'
d.length            // 抛错（data:null 时）
```
legado 的 Rhino（htmlunit corejs）里 `JSON.parse` 产出的数组是 `NativeArray` 包装，`Object.prototype.toString` 走不到标准 Array tag。

### 修法
**结构判别一律用「有 null 保护的 length / 特征字段」，禁止用 `toString.call` 或 `Array.isArray`**：
```js
if(d && typeof d.length==='number' && d.length>0){
  if(d[0] && d[0].dataList){ /* 精品：摊平各栏目 */ }
  else arr=d;                              /* 榜单 */
}else if(d && d.pageList){ arr=d.pageList } /* 分类 */
```
另：`columnContent` **必须 POST**（GET 返回 `code:500`），发现页该项要带 `,{POST opt}`，不能因为 URL 长得像 GET 就省掉。

---

## 四、★新坑 3：配置发布页解析要域名白名单 + 测速判活要站点特征

### 背景（用户要求「如有网址发布页」）
APK `Url.API_VERSION_CONFIG = https://imgcdn.biduwenxue.com/apk/server_lm.txt?id=...`，
`MainModel.requestVersion()` 拉它做版本/线路配置。实测内容（586B JSON）：
```json
{"code":0,"content":{"androidVersion":"1.5.34","apiAddress":"http://221.130.81.143:7112/",
 "h5Address":"http://221.130.81.143:7112/","androidDownLoad":"https://imgcdn.biduwenxue.com/apk/...",
 "weathUrl":"https://apip.weatherdt.com/h5.html?..."}}
```
`apiAddress` 是 2024 年僵尸 IP（实测 30s 超时），App 实际仍用硬编码 `quickapi.biduwenxue.com`。
⇒ 这是「**固定 API host + 一个配置发布页**」，不是域名轮换站。按用户要求仍做等价「发布页 + 线路运维」面板。

### 坑 3a：正则抓全部 `https?://...` 会收进第三方域
首版 `XC_fetchPub()` 把 `server_lm.txt` 里出现的 `https://api.aliyun.com`（阿里云 API 域名）也当线路入池，
挤掉一条有效线路，按钮显示 `api.aliyun.com`。
**修法**：解析后按 host 白名单过滤（本例 `hn.indexOf('biduwenxue')>=0`），再把内置兜底线路补齐到 `XC_MAX=6`：
```js
while((m=re.exec(raw))!==null){
  u=XC_norm(m[0]); var hn=XC_host(u);
  if(hn.indexOf('biduwenxue')<0)continue;   // ★排除第三方 API / CDN / 统计域
  if(u&&lines.indexOf(u)<0)lines.push(u);
}
```

### 坑 3b：测速判活不能用纯 `b.length>1200`
第三方大页（如阿里云 API 返回一个大 JSON）会被误判「可用」并标 ⚡ 最快。
**修法：按线路类型走真实业务路径 + 内容特征判活**（沿用淘小说《站点判活不能只用长度阈值》结论，但这里按 host 分支）：
```js
if(hn.indexOf('quickapi')>-1)      ok = b.indexOf('"code":0')>-1;          // 详情接口
else if(hn.indexOf('imgcdn')>-1)   ok = b.indexOf('androidVersion')>-1;    // 发布页 txt
else if(hn.indexOf('oss-cn')>-1)   ok = b.length>1000;                      // 图床二进制
else                                ok = b.indexOf('<html')>-1 && b.length>500;
```
**测速/检查登录状态绝不请求搜索接口**（用户明确要求不主动探测搜索频率）；用 `/api/book/info?bookId=207376` 这种只读详情端点。

### 坑 3c：`{{}}` 里读线路变量的通道
`XC_base()` 在 jsLib 里四通道兜底：`source.get('xcLine')` → `this.source.getVariable()` 里的 `xcLine` →
`java.get('xcLine')` → `cache.get('xcLine')` → 硬编码默认。
面板 `XC_writeLine()` 反向四写（`source.put` + `setVariable` + `java.put` + `cache.put`），
保证 LT/E 各种作用域都能读到。**函数名前缀 `XC_` 全局唯一**，避免与 loginUrl 同名覆盖（淘小说 `TX_host` 覆盖坑）。

---

## 五、登录 UI 面板（V1 静态，LT+E 双兼容）

`loginUi` 是 JSON 数组字符串（E 版唯一可用形态），17 行：
- 发布页 `text` 输入框 + `💾 应用发布页`
- `🧭 一键从发布页获取网址路线`（解析 server_lm.txt → 域名白名单 → 写按钮）
- `⏱ 测试延时(ms写入各网址按钮)`（`viewName` 动态文本，`source.put('xcDelay'+i,'745ms')`）
- `🔍 检查登录状态/线路可用性`（游客态判活，非搜索端点）
- `📍 当前线路` label（`XC_curLineText()` 动态文本）
- 6 个 `XC_switch(n)` 网址切换按钮（`XC_lineBtn(n)` 动态显示 `▶ / ms / host`）
- `📋 显示当前全部线路` / `↩ 恢复默认线路` / `🌐 打开网址发布页` / 说明 label

★ 每个按钮各阶段 Toast：开始 → 过程 → 结果/失败（用户明确要求）。
★ `viewName` 动态表达式**返回纯文本**，不能自带外层单引号（源码 `evalUiJs` 只 `.toString()`）。
★ `function login(){}` 必须有（否则点右上角 √ 抛 `Function login not implements!!!`）。
★ `java.reLoginView()` 要 try/catch 兜底，失败时 Toast 提示「重新打开本面板」。
★ 排查完**必须清诊断桩**：`xcLine/xcFound/xcPub/xcDelay0..5` 逐个 `source.put(k,'')` 还原出厂态再重存正式版（本次实测残留过测速结果）。

---

## 五之二、★ 发现页 select 分男女频（261113 用户追加需求）

> 用户原话「发现规则select分男女频」。从「31 项男女平铺」改为「下拉切换，只显示当前频道的榜单+分类」。

### 定式（青橙 v7.1 / 淘小说 v2 成熟范式，LT+E 均验证）
`exploreUrl` 从静态 JSON 数组改成 **`@js:` 动态生成**，返回 **`JSON.stringify(out)`**（返回 JS 对象数组会变 `[object Object]` → 发现规则为空）：

```js
@js:(function(){
  // ① 读选中频道：infoMap 优先（select 真机注入）→ java.get 兜底 → 默认男频
  var ch='',hasIm=false;
  try{if(typeof infoMap!=='undefined'&&infoMap['频道']){ch=String(infoMap['频道']);hasIm=true}}catch(e){}
  if(!hasIm){try{var v=String(java.get('xcChannel')||'');if(v)ch=v}catch(e){}}
  if(ch!=='男频'&&ch!=='女频')ch='男频';
  var pd=(ch==='男频')?1:2, mark=(ch==='男频')?'♂ ':'♀ ';
  var ALLC={'男频':[[1,'都市热血'],...17项],'女频':[[10,'现言'],...7项]};
  var CATS=ALLC[ch]||ALLC['男频'];
  var out=[];
  // ② select 行：action 必须 infoMap 优先 + java.refreshExplore()
  out.push({title:'频道',type:'select',chars:['男频','女频'],default:'男频',
    action:"(function(){var v='';try{if(typeof infoMap!=='undefined'&&infoMap['频道'])v=String(infoMap['频道']);}catch(e){}if(!v){try{if(typeof result!=='undefined'&&result&&result.get)v=String(result.get('频道')||'');}catch(e2){}}if(v){java.put('xcChannel',v);java.toast('✅ 已切换到频道：'+v);}else{java.toast('⚠ 未取到频道选项，保持原频道');}try{java.refreshExplore();}catch(e3){try{java.reUiView(true);}catch(e4){}}})()",
    style:{layout_flexBasisPercent:1,layout_wrapBefore:true}});
  // ③ 状态行（viewName 动态文本，纯文本不带外层引号）
  out.push({title:'当前频道',type:'button',viewName:"'当前频道：'+(java.get('xcChannel')||'男频')", ...});
  // ④ 只生成该频道的 3 榜单 + N 分类（{{page}} 原生翻页，不写死上限）
  // ⑤ 精品栏目两频道常驻
  return JSON.stringify(out);
})()
```

### 三个踩过的坑
1. **★ `@js:` 后不能紧跟换行**：写成 `@js:\n(function(){...})()` 时，诊断脚本 `new Function('return '+code)` 里 `return` 后换行触发 **ASI 自动分号插入** → 求值结果 `undefined`。改成 `@js:(function(){` 紧贴即好。Legado `evalJS` 取「最后一个表达式值」不受影响，但紧贴更稳且便于离线预演。
2. **★ kind URL 里不能用 `{{XC_base()}}` 嵌套占位符**：`@js` 外层脚本先过 `{{}}` 求值（花都 v2.0 五坑），且 `@js` 环境里 `source/java` 绑定可能与规则环境不同。改为**在 `@js` 里直接拼完整 host**（多通道读 `xcLine`：jsLib `XC_base()` → `source.get` → `this.source.getVariable()` → `java.get` → `cache.get` → 硬编码默认），kind URL 只剩 `{{page}}` 一个占位符。
3. **`java.refreshExplore()` 必须调用**：它清 kinds 两级 ACache 缓存并重绘；只写 `java.put` 不刷新 ⇒ 切了下拉但列表不变。`infoMap` 必须优先于 `java.get`（青橙 v4 教训：旧缓存会盖住新选择）。

### 预演方法（不碰真机 UI 也能验证两频道）
`eval_js` 里读 `source.getExploreUrl()`，去掉 `@js:`，拼 `jsLib + '\nreturn ' + code + ';'`，用 `new Function('infoMap','java','source','cache',body).call(src, {'频道':'男频'|'女频'}, stubJava, src, stubCache)` 求值 → `JSON.parse` 得到 kinds 数组：
- 男频 23 项（3 榜单 `pindao=1` + 17 分类 + select + 状态 + 精品），无 ♀ 项
- 女频 13 项（3 榜单 `pindao=2` + 7 分类 `s=10..45` + select + 状态 + 精品），无 ♂ 项
- 模拟 action（`java.put('xcChannel','女频')` + `refreshExplore`）后再按 infoMap=女频 求值 → `pindao=2`、`s=10`、`refreshed=true`

### ★ 坑 4：栏目/模块必须按站点自身的归属，不能「常驻两频道」（261113 用户纠正）

> 用户原话「发现规则怎么单评也有女生精选」「男频」。首版我把 `✨ 精品·女生精选` 做成两频道常驻，
> 导致**切到男频仍看得到女生栏目**——这是错漏。

**对照实验**（非搜索接口，不触碰风控）：
| 请求 | 返回 |
|---|---|
| `POST /api/boutique/columnList` body `appname=fanxia&pindao=1` | `data:[{id:130,columnName:"女生",...}]` |
| 同上 `channelid=1` | 仍只有「女生」 |
| 同上 query `?pindao=1` | `data:[]` |
| 同上裸 body `x=1` | `data:[]` |

⇒ 站点**只有一个精品栏目且明确叫「女生」**，`pindao/channelid` 参数不改变它；**不存在男频精品栏目**。
正确修法：`if(ch==='女频')` 才 push 该栏目；男频完全不出现「女生/精品」字样。
**绝不臆造一个「男生精选」去凑对称**（技能强约束：不允许编造站点规则）。

★ 通用铁律：发现页按频道分组时，每个 kind 的归属必须由**站点自身返回的栏目名/频道字段**判定，
不能因为「想让两个频道都有内容」就常驻。用户反馈「男频里怎么有 X」时，
先做参数对照确认站点是否真有该频道的 X，再改 `if(ch===...)`；改完用 `eval_js` 断言
「男频 titles 不含♀/女生/精品、女频仍保留」+ `check_source` + 抽样全链路三件套。

### 真机回归
`check_source 1/1` 通过；`debug_source` 女频「♀ 人气榜」9 本 → 详情 → 552 章 → 正文全绿。

## 五之三、★ 用 ProxyPin 抓包数据重建发现列表（261113 用户要求「分析proxypin抓包数据构建发现列表」）

> 前一版发现页是「按 `allCategorys` + 参数枚举」拼的，**只看了缓冲前 100 条**（`totalBuffered=1000`）。
> 用户要求回到抓包原始数据后，`list_flows(offset=100/200/300)` + `search_flows` 全量翻页，
> 发现 **17:21 段还有一整批用户真实操作书城的请求**，之前完全漏了。

### 全量抓包盘点（正确姿势）
```
list_flows(host=..., limit=100, offset=0)     # 100
list_flows(host=..., limit=100, offset=100)   # 还要继续翻！
search_flows(keyword='xmbd' / 'columnContent' / 'columnList')  # 按响应体/URL 特征捞
```
本例 `totalBuffered=1000`，offset=100 页才暴露 17:21 的 `columnList/columnContent/xmbd/bookList`。
⇒ **铁律：不要只看 `list_flows` 默认第一页；`totalBuffered` 大于单页时必须翻页到 count=0，再用 search_flows 按接口名交叉补捞。**

### ★ 重大发现：`appname` 是接口分发开关
| 请求 | 返回 |
|---|---|
| `POST /api/boutique/columnList` body `appname=fanxia` | `data:[{id:130,columnName:"女生"}]`（只有女生，122B 的另一版本都没有） |
| 同上 body `appname=lingmao-android`（**抓包真实值**） | `data:[{id:9,columnName:"男生"},{id:10,columnName:"女生"}]` |
| 同上裸 body / query `?pindao=1` | `data:[]` |

⇒ 之前我用 `appname=fanxia` 探栏目，误判「站点只有女生精品栏目、不存在男生精品」，
进而把「女生精选」做成两频道常驻（被用户纠正）。**真实 App 用的是 `lingmao-android`**（APK 反编译 `Utils`/包名 lingmaowenxue 也印证）。
`columnContent?columnId=9|10` 极简 query 即返回男/女精品（不需要 appname）；`columnId=130` 是第三个栏目，不是主书城。

★ 通用铁律：**探接口参数要以抓包里的真实 body 为准**，不能拿别的接口的 appname 想当然复用；
`columnList` 这种「配置/栏目表」接口尤其可能因 appname 走不同分发，返回完全不同数据集。

### 抓包实锤的发现数据源（全部来自 App 真实点击，非推测）
| 接口 | 抓包证据 | 发现项 |
|---|---|---|
| `columnList` (appname=lingmao-android) | `mwdte5twzi14srSJ` | 男生 id=9 / 女生 id=10 |
| `columnContent?columnId=9` | `mwdte67hGItAP71b` 等 | 男生 3 书单：`36 老书虫热推` `37 全网齐上新` `38 经典耐看` |
| `columnContent?columnId=10` | `mwdte68grZI3t2TO` 等 | 女生 3 书单：`39 通勤路上看` `40 午休睡前看` `41 晚上自己看` |
| `xmbd/bookList` | 5 次真实点击（36/37/39 + `current=2` 空数组） | 书单「更多」展开；**`current=2` 返回 `data:[]` ⇒ 固定 N 本不分页，不带 `{{page}}`** |
| `book/rankList` (POST) | `mwdtg4xoeTLAftlQ` | 男/女各 人气/收藏/字数 |
| `rankBookList` (POST) | `mwdtg50p...` / `mwdtg700...` | `current/pindao/rankType` 真实点击组合 |
| `search/lib` | 28 条 | 用户真点过 s=1,2,3,4,6,7,25,26,27,28,29,31,33,34,35,36(男) + 10,11,12,14,41,44,45(女) |
| `allCategorys` | 60 条(重复轮询) | 男 17 / 女 7 分类名 |

★ **标题一律取站点自身 `xmbdName`/`columnName`/`rankName`/`allCategorys.name`**，禁止按首本书名臆造（青橙 v7.1 教训），
也禁止为凑对称臆造「男生精选/女生精选」——男生栏目真实就叫「男生」，书单真实叫「老书虫热推…」。

### 重建后的发现页（select 男女频，互不串项）
- 男频 **26 项** = select + 状态 + 3 榜单(pindao=1) + `✨ 男生·精品书单`(columnId=9 摊平 30 本) + 3 个 `📚 真实书单`(xmbdId 36/37/38) + 17 分类
- 女频 **16 项** = select + 状态 + 3 榜单(pindao=2) + `✨ 女生·精品书单`(columnId=10 摊平 20 本) + 3 个 `📚 真实书单`(xmbdId 39/40/41) + 7 分类
- `LIST_JS_BODY` 已支持 `$.data` 数组 / `$.data[].dataList` 摊平 / `$.data.pageList` 三种结构，新接口全复用，零新增兼容风险。

### 验证
`check_source 1/1`；`debug_source` 男生精品 30 本→182 章→正文、`xmbd/36 老书虫热推` 5 本→113 章→正文、
女生精品 20 本→1315 章→正文，全绿；`eval_js` 断言男频不含「女生/通勤/午休/晚上」、女频不含「老书虫/全网/经典」；
LT 1122 / E 版 1125 双端回读一致，E 版 `getChapterList 502` / `getBookContent 2280字` 全绿。

## 五之四、★ 「某个榜单首页是空壳」的排查与页码偏移（261113 用户「男频字数榜空」）

### 现象
`♂ 字数榜`（`pindao=1&rankType=3`）在发现页首屏 0 本；而同一接口人气/收藏榜、女频字数榜都正常。

### 排查（回到抓包 + 对照实验，不臆断）
1. **把 17 条 `rankBookList` 请求体全读一遍**：全部是 `rankType=1`(人气) 或 `2`(收藏)，
   **从无 `rankType=3`** ⇒ 用户当时在 App 里就没点出字数榜有数据；我是照
   `/api/book/rankList` 配置里「字数榜 rankType=3」枚举的，没验证该组合真有数据。
2. **四组对照**（非搜索接口）：
   | pindao | rankType | current=1 | 结论 |
   |---|---|---|---|
   | 1 | 1 人气 | 5 本 | 正常 |
   | 1 | 2 收藏 | 6 本 | 正常 |
   | **1** | **3 字数** | **`data:[]`** | **首页空壳** |
   | 2 | 3 字数 | 5 本 | 女频正常 |
3. **排除参数假空**：换成抓包完整 body（appname=fanxia + 全部设备参数）、换 `appname=lingmao-android`、
   换 `pageSize=10`、换 `rankType=4`（会 fallback 回人气数据，不能改 type）⇒ 男频字数榜 current=1 仍空。
4. **翻页探测**：`current=2` 有 2 本 / `3` 有 10 本 / `4` 有 1 本
   ⇒ **站点该榜单的数据从第 2 页起，首页是空壳**（配置表却列了此榜，属站点数据缺陷）。

### 修法：`{{}}` 里做页码偏移（只对该 kind，且保留 `{{page}}` 原生翻页）
```js
var pgExpr=(pd===1 && RKS[i][0]===3)
  ? '{{(function(){return (Number(page)||1)+1})()}}'   // 首屏 page=1 -> current=2
  : '{{page}}';                                         // 其余 5 榜保持
out.push({title:mark+RKS[i][1],
  url:B+'/api/rankBookList?current='+pgExpr+'&pindao='+pd+'&rankType='+RKS[i][0]+'&pageSize=30,'+OPT});
```
- `Number(page)||1` 防 `page=null` 时 `NaN`（发现页首屏 page 绑定的坑，见《发现页只显示一页的排查与加固》K3）；
- 表达式必须是**自包含 IIFE**，外层 `@js` 生成脚本里不要引用 `source/java`（花都五坑）；
- 只偏移「首页空壳」的那一个组合，女频字数榜 current=1 有数据 ⇒ 保持 `{{page}}`；
- 不写死页码上限：page=2 → current=3、page=3 → current=4，站点以后补了第 1 页数据也能自然跟随。

### 验证
`debug_source` 带 `::URL` 实测：首屏 `current={{(...+1)}}` 被求值成 `current=2` → 2 本《雄爸天下》→ 2631 章 → 正文全绿；
第二页 `current=3` → 10 本《报告陛下…》→ 1275 章 → 正文全绿（首本不同，翻页连续不重复）；
`check_source 1/1`；LT/E 双端回读一致。

### ★ 通用铁律
1. **配置接口列出某个榜 ≠ 该榜真有数据**。`rankList`/`columnList`/`allCategorys` 这类「配置表」只说明入口，
   每个 `kind` 组合的首屏必须单独判活；`data:[]` 要先翻 1~2 页再下结论（可能是首页空壳而非死榜）。
2. **抓包里没出现过的参数组合 = 高风险**，不能照配置枚举后就算完成；要么补一次真实请求验证，要么不写进发现页。
3. **首页空壳用 `{{(function(){return (Number(page)||1)+N})()}}` 偏移**，别删该项（站点有数据，只是起点异常），
   也别改 `rankType`（会 fallback 到别的榜造成数据错乱）。
4. 「男频 X 为空」这类反馈要按 `频道 × 榜单类型 × 页码` 做矩阵对照，很可能只有某一个格子空。

## 六、交付闭环（本次实跑记录）

| 步骤 | 结果 |
|---|---|
| ProxyPin 抓包盘点 10 类接口 / MT 反编译 Url+Constants | ✅ |
| `send_request` 极简参数 + method 矩阵（不压测搜索） | ✅ 全 `code:0` |
| LAN 1122 `POST /saveBookSource` 单对象（28KB 大文件通道） | `isSuccess:true`，回读全字段一致 |
| MCP `debug_source` 关键词「斗破苍穹」 | 1本→详情→502章→正文全绿 |
| `debug_source ::` 榜单 / 分类 page=2 / 精品 | 5本→1608章 / 24本→432章 / 55本→764章，正文全绿 |
| `check_source` | **1/1 通过**（★注意：`check_source` 与 `debug_source` 并行会报「校验结果未写回：书源已变更或删除」，必须串行） |
| E 版 LAN 1125 `saveBookSource→saveBook→refreshToc→getChapterList→getBookContent` | 502 章 / 正文 2280 字，全绿 |
| `eval_js` 面板函数实跑（fetchPub/testAll/checkLogin/switch） | ✅ 白名单生效、ms 写入按钮、游客态判活 |
| 诊断桩清理 + 双端重存正式版 | 回读 15 个核心字段全 match |

### `bookUrlPattern`
```
https?://(?:quickapi|m|api|imgcdn)[a-z0-9.\-]*\.biduwenxue\.com/api/book/info\?.*?bookId=\d+
```
匹配 `https://quickapi.biduwenxue.com/api/book/info?bookId=207376`，拒绝第三方域与 `/api/chapter/info`。

---

## 七、可复用 Checklist（下次遇到同类「纯接口 App 书源」）

- [ ] 先用 ProxyPin 把全部接口按 method/path 分组，再逐组做「去掉设备参数」的极简请求对照
- [ ] POST 接口先试「参数挪 query + body 占位」，能让 `{{page}}` 原生翻页就别上 `UrlOption.js`
- [ ] `@js` 里判别响应结构用 `length`/特征字段，不用 `toString.call`/`Array.isArray`
- [ ] 嵌套 `dataList` 用 `@js` 摊平成 `Packages.java.util.ArrayList`（E 版安全）
- [ ] 封面相对路径在 `@js` 里补 CDN 前缀（不要写死在 JsonPath）
- [ ] 发布页解析加域名白名单；测速按线路类型走业务路径 + 内容特征；绝不测搜索
- [ ] 游客免登 ⇒ `loginCheckJs` 留空；但要按需求给「检查登录状态」按钮（用非搜索端点）
- [ ] `check_source` 与 `debug_source` 串行跑
- [ ] 面板诊断桩交付前清空，双端重存回读
