# 方法-APP接口逆向与URL实时签名模板（Hermes 脱壳取证 → {{jsLibFn()}} 实时签名）

> 案例：69书吧 APP（com.piaotiannn.tw 2.2.0，React Native/Hermes）→ 书源「69书吧」
> 实测时间：2026-11-30；LT（LegadoTeam）check_source 1/1 + 全链路；E（legado-E）1125/1126 全链路
> 适用：**接口带时间戳/MD5/HMAC 签名、签名只对「请求时刻」有效的纯 API 书源**

---

## 1. 为什么需要"URL 内实时签名"

很多 App 接口的公共参数是 `token = MD5(SECRET + timestamp)`，且服务器校验时间窗（本站约 ±5 分钟）。
如果按老办法「在 exploreUrl/searchUrl 的 @js 里算好整条 URL」：
- 发现页只在**渲染时**求值一次，用户 3 分钟后点分类 → 时间戳过期 → 服务器返回 `-1`；
- 搜索每次输入都会重算，问题不大；但发现页、目录、正文的 URL 都可能被复用/延迟请求。

**正解：URL 里的签名位置留 `{{签名函数()}}` 模板，由 AnalyzeUrl 在"发请求前"求值。**

```js
// explore 项 url（字面量模板，不在 @js 里求值）
'https://api.example.com/list?{{SB_auth()}}&sortid=1&page={{page}}'
// 搜索
'https://api.example.com/search?{{SB_auth()}}&searchkey=...'
```

### 源码级依据（LT/E 一致）
- `AnalyzeUrl.initUrl()` → `replaceKeyPageJs()` 对 **ruleUrl 整体**做 `innerRule("{{","}}") { evalJS(it) }`，`{{page}}`/`{{key}}` 同批处理；
- `AnalyzeUrl.evalJS` 的 bindings 会把**书源 jsLib 共享作用域**挂到作用域链上（LT `chainTo(sharedScope)` / E `prototype = sharedScope`）⇒ **`{{SB_auth()}}` 可以直接调用 jsLib 里的函数**；
- 求值发生在**每次真正发请求时**（含发现页翻页、点分类、换章），所以签名永远新鲜。

### 铁律
1. 模板函数必须是 **jsLib 里的纯函数**（不碰 `source`/`this`/`java` 以外的宿主对象），E 版 jsLib 共享作用域没有 `source/cookie`；
2. 模板体内**不能出现 `}}`**（`innerRule` 用 `consumeTo("}}")` 找结尾）；写 `(function(t){...})(...)` 时注意 `}` 后紧跟 `)` 是安全的，`}}` 会截断；
3. 模板输出里**不能有逗号**（Legado 用 `,\s*(?=\{)` 切 URL 与 options JSON）；签名串是 hex + `&`，天然安全；
4. GET 把 token/timestamp 放 query 即可（**Jieqi/PHP 系 `$_REQUEST` 都收**），免去 POST body 拼接与 Content-Type 烦恼；
5. 服务器时间窗较窄时，**不要**用两个独立 `{{...}}` 分别求 token 和 timestamp（可能跨秒错位），**一个模板一次算完**返回 `token=..&timestamp=..`。

## 2. 纯 JS MD5（双版本通吃，别依赖 java.md5Encode）

`java.md5Encode` 在 LT/E 的 `JsEncodeUtils` 接口里都有，但 E 版对 Kotlin **接口默认方法**曾出现 `hexDecodeToByteArray` 一调用就抛异常的历史坑。
签名是书源的命门，推荐**内置纯 JS MD5**（80 行，Rhino/QuickJS 均可）：

```js
function SB_md5(s){ /* 见 examples/69书吧_APP接口书源.json 的 jsLib，含 UTF-8 编码 */ }
function SB_auth(ts){
  var t = ts || Math.floor(Date.now()/1000);
  return 'token=' + SB_md5('SECRET' + t) + '&timestamp=' + t + '&lang=jt';
}
```
验证方式：拿抓包里的 `(token, timestamp)` 对跑一遍——**必须逐字节一致**（本站 `MD5('chuanshuo_09_03'+1796041577)=b1882478e8c0c0c5b54c62a3abef789b`）。

## 3. Hermes 包取证流程（React Native App）

1. **代理抓包定位 API 与公共参数**（ProxyPin）：看 UA（`NovelApp/2.2.0 (Android/10)`）、query/body 里的 `token/timestamp/lang`；
2. **MT 工作区打开 APK** → 列 `assets/` → 找 `index.android.bundle`（Hermes 字节码，魔数 `C61FBC03C103191F`）；
3. **导出 bundle**：`mt_apk_copy_entry` → 手机文件；再 `mt_file_transfer_create_download` + `curl` 拉到开发机（手机 192.168.10.3:8787）；
4. **反编译**：`pip install hermes-dec` → `hbc-disassembler bundle out.txt`（Hermes v96/v98 会告警但仍可出全量反汇编 33MB）；
5. **取证要点**：
   - `grep -o "/json/[a-z_]*\.php" disasm.txt | sort | uniq -c` 找接口表；
   - `grep -n "API_BASE\|API_KEY"` 找配置 getter → 定位主函数里 `LoadConstString` 的明文（`'https://app.novelapis.com'`、`'chuanshuo_09_03'`）；
   - 反汇编里 `Call2` 到某个 env 槽位就是签名函数入口；**算一遍 MD5 对抓包 token 即实锤**；
   - 页面里的排序/筛选全集：搜 `NewObjectWithBuffer` 附近的 `'order': 'monthvisit'` 之类字面量（本站 order ∈ allvisit/monthvisit/weekvisit/dayvisit/goodnum/postdate/lastupdate/words；`isfinish=1/0`；`sortid=1..8`）。
6. **确认参数语义别猜**：直接拿签名算法在沙箱 curl 各接口（本例证明 `page/per` 对搜索无效、无结果时返回推荐书、`words_w` 在搜索接口=words/5000 而 info 接口=words/10000）。

## 4. 五个真实踩坑（本次新增）

### 坑1：@js: 前缀被吃掉 → check_source 报「发现规则为空」
用脚本拼装书源时把 `exploreUrl` 的 `@js:` 前缀截掉了。后果：
- `BaseSource.exploreKinds()`：非 `@js:`/`<js>` 就当**URL 文本** → `isJsonArray()` false → 按 `\n` 切 → 每行一个 `ExploreKind(title=行, url=null)`；
- `CheckSourceService`：`exploreKinds().firstOrNull{ !it.url.isNullOrBlank() }` 为 null → 抛 `发现规则为空`；发现页也会渲染成一堆无法点击的项。
⇒ **生成书源后必须逐字段断言 `startswith('@js:')`**（searchUrl / exploreUrl / ruleSearch.bookList / ruleBookInfo.init / ruleToc.chapterList / ruleContent.content）。
⇒ 症状指纹：**详情/搜索/正文全对，只有发现页与 check_source 的发现校验失败** → 先查前缀。

### 坑2：`java.get(k)` 返回 java.lang.String，空串也 truthy
```js
var v = String(java.get('sbDelay') || '待测');   // 期望空→'待测'，实际得到 ''
```
Rhino 里 Java String 是对象，`'' || d` 不进兜底。正解：`var v = String(java.get(k)==null?'':java.get(k)); return v ? v : d;`

### 坑3：同一站点的封面字段两种形态
`api_class_list.php` 给 `https://p.69shuba.tw/...`，`api_info.php` 给 `//p.69shuba.tw/...`（协议相对）。
统一 `SB_fixUrl(u){ if(u.indexOf('//')===0) return 'https:'+u; ... }` 后再输出 coverUrl，否则详情页封面空。

### 坑4：同一字段两套单位（words_w）
搜索接口 `words_w = words/5000`（如 1162706→"232.5"），info 接口 `words_w = words/10000`（→116）。
想搜索/详情一致就**统一用 `Math.round(words/10000)` 自己算**，别用接口的 `words_w`。

### 坑5：无结果时接口返回"推荐书"伪装成功
`api_search.php` 对无匹配关键词返回 1~N 本不相关书（HTTP 200 + 数组非空）⇒ 用户以为搜到了。
两种处理，**按用户偏好选**：
- **原样展示（v1.1 起当前默认）**：`ruleSearch.bookList` 直接 `SB_list(result, java)`。无匹配时把推荐书当搜索结果列出，用户可点进去直接读。用户明确要求「不拦截推荐书」。
- **命中拦截（v1.0 曾用，可选）**：关键词塞进 URL（`&_kw=`）→ bookList 从 `baseUrl` 取回关键词 → 检查 `articlename/author` 是否命中，全不中就返回一条"未找到「kw」"提示条目（bookUrl 用 `/book/0/` 占位）。
> bookList 的 @js 环境**没有 key 变量**（LT 源码：BookList 只 setContent+setBaseUrl），所以关键词只能靠 URL 回传或 java.put 暂存 —— 这是拦截方案唯一可行的取词途径。

### 坑6 / 经验：分类筛选参数照 APP 原值传（服务端可能内部换算）
69书吧 APP 分类页的三个下拉（分类/字数/状态）可从 Hermes 反汇编完整还原：
- **分类**：`sortid` 1-8（`api_class.php` 的 xuanhuan/wuxia/dushi/lishi/youxi/kehu/yanqing/tongren），「全部分类」= `0` 或省略；
- **字数**：函数 `wordsRange()` 映射 `lt50→{words_max:1000000}`、`f50_100→{words_min:1000000,words_max:2000000}`、`f100_200→{words_min:2000000,words_max:4000000}`、`gt200→{words_min:4000000}`；UI 文案 `wordsLt50/words50_100/words100_200/wordsGt200` = 50万以下 / 50-100万 / 100-200万 / 200万+；
- **状态**：`isfinish`，`finished→1`、`ongoing→0`、`all→不带该参数`。
⚠️ **服务端对 `words_min/words_max` 按 1/2 生效**：传 1,000,000 实得 <50万字，传 2,000,000~4,000,000 实得 100~200万字。APP 正是靠「字数的 2 倍」抵消这个换算。
⇒ 复刻 APP 筛选就**照抄 APP 的原始数值**，别自己按「万字×10000」重算；并且用真实响应验证边界（本次：玄幻+完结+2e6~4e6 → words 1.03M~1.94M、isfull 全为「全本」；全站+连载+words_max 1e6 → 41k~468k）。
另外：响应里的 `wordcount` 只是展示字符串，不是筛选参数；APP 分类页**不传 `order`**（服务端默认 lastupdate），书源里加排序属于增强。

**发现页 UI 选型（用户偏好，v1.4）**：
- APP 本身**不分男女频**（分类页就是「全部分类 + 8 类」），书源不要自造频道维度；
- `字数` / `状态` 用 **select**，`分类` / `榜单` 用 **按钮行**（用户明确不要下拉）。原因：**ExploreKind 的 button 只能 action 或 url 二选一**（源码：Type.button 点击只 `evalButtonClick(action)`、Type.url 点击只 `openExplore(url)`），按钮想同时记状态+开列表只能手写 `infoMap.put(...)`，不如拆两行稳；
- **per 必须用 20**：APP 抓包就是 `sortid=0&page=1&per=20` 且不带 order；服务端是「按更新」排序，但对不同 `per` 分缓存 —— 实测同一时刻 per=40 首本《变身绝色佳人》、per=20 首本《文豪1982》，想和 APP 一致就用 per=20；
- 无 order 与 `order=lastupdate` 返回**完全一致**（per=20 第 1/2 页逐本相同，2026-11-30 实测）⇒ 显式写 lastupdate 更稳；
- 「全部分类第一本该是《九龙至尊》」只是当时《九龙至尊》刚更新（14:05Z 抓包首本 id=418132 九龙至尊），几分钟后就被《文豪1982》(419698) 顶掉 —— 这是站点更新排序，不是书源 bug。
**APP 首页板块（v1.5 补齐，抓包+反编译一致）**：`热门推荐`=`api_commend.php`（固定 9 本、忽略 page）、`本月热门`=`order=monthvisit`、`新书推荐`=`order=postdate`、`大家都在看`=`order=goodnum`、`最后更新`=`order=lastupdate`（首页 per 分别 4/5/5/9/10）。书源里做成「主页推荐」按钮组，不套字数/状态筛选。
⚠️ `api_commend` 不分页 ⇒ 必须在 `ruleExplore.bookList` 里用 `baseUrl` 判断页码：
```js
var u = String(baseUrl||'');
if (u.indexOf('api_commend.php') >= 0) {
  var i = u.indexOf('page='), p = 0;
  if (i >= 0) p = parseInt(u.substring(i + 5), 10);
  if (p > 1) return new Packages.java.util.ArrayList();  // 第2页起返回空表，避免 E 版重复追加
}
```
（LT 的 LinkedHashSet 会按对象去重，E 版不会；空表是双端通用的停页法。实测 E `::` page=2 列表大小 0、page=1 为 9。）

## 5. 校验与调试通道（LT/E 双版本）

| 目的 | LT（MCP + LAN 1122） | E（LAN 1125 / WS 1126） |
|---|---|---|
| 落库 | `POST /saveBookSource`（body=书源JSON） | 同左（1125，免令牌） |
| 回读比对 | `GET /getBookSource?url=` | 同左 |
| 搜索/详情/目录/正文 | MCP `debug_source(key=关键词或URL)` | WS `bookSourceDebug`（tag=bookSourceUrl，key=关键词） |
| **发现页 URL 调试** | 无直接入口；改用 `check_source`（跑第一个非空 url）或临时书源把 URL 塞 searchUrl | **`key='::https://...'` 前缀=发现页调试**（本次意外发现，极好用） |
| 目录/正文定测 | MCP debug 或 LAN `/getBookContent` | `/saveBook` + `/refreshToc` + `/getChapterList` + `/getBookContent?index=N` |
| 官方校验 | MCP `check_source`（含搜索/发现/详情/目录/正文） | 无 check_source；用 WS 全链路 |

**check_source 的发现校验逻辑**（LT `CheckSourceService.kt:357`）：
```kotlin
if (checkDiscovery && !source.exploreUrl.isNullOrBlank()) {
    val url = source.exploreKinds().firstOrNull { !it.url.isNullOrBlank() }?.url
    if (url.isNullOrBlank()) throw NoStackTraceException("发现规则为空")
    ... exploreBookAwait(source, url) → 空则加组"发现失效"
}
```
⇒ **explore 列表里必须至少有一项带真实 url**；纯 header/select 前置没问题，但别全是空 url。

## 6. 站点评测速/自检面板（无登录站也建议写）

本源免登录，但仍按用户要求给了「运维面板」：`loginUrl` 里定义 `SB_L_check/SB_L_delay/SB_L_delay2/SB_L_about/SB_L_label`，
`loginUi` 四个 button，第一个挂 `viewName:"SB_L_label()"` 动态显示状态；每个函数**先 toast「⏳ 正在…」再 toast 结果**，
并 `jv.put('sbStatus', ...)` 落库 + `jv.reLoginView(false)` 触发重绘（E 回退 `jv.reUiView`）。

要点：
- `loginUrl` 必须非空，否则登录界面不显示；
- action 里 `java` = `SourceLoginJsExtensions`（有 `toast/longToast/put/get/ajax/md5Encode/reLoginView`），**没有 `source`**；
- viewName 表达式与 loginUrl **同一作用域**求值（`evalJS("$loginJS\n$viewName")`），可直接调 loginUrl 里定义的函数；
- 测速按钮只发 1 次请求，别做循环探测（避免触发风控）。

## 7. 复用清单（下次做同类 APP 接口源照抄）

1. 抓包拿到 UA + 公共参数 + 接口表 + 一个真实 `(token,timestamp)` 样本；
2. MT 取 `assets/index.android.bundle` → `hbc-disassembler` → 找 `API_BASE/API_KEY` 与签名调用；算 MD5 对上样本即通关；
3. 沙箱 curl 各接口：确认 GET/POST、page/per 是否生效、无结果行为、字段单位；
4. jsLib：纯 JS MD5 + `SB_auth/SB_enc/SB_url/SB_api/SB_clean/SB_item/SB_list/SB_num/SB_fixUrl`；
5. 所有 URL 用 `{{SB_auth()}}`；列表统一 `java.util.ArrayList` + `JSON.stringify` 项 + `$.key` 取值（E 兼容）；
6. 落实"提示条目/锁定章节/协议相对封面/字数单位"四个坑的兜底；
7. LT `check_source` + `debug_source` 全链路；E WS 搜索链路 + `::URL` 发现页链路；两侧 `getBookSource` 回读零差异。
