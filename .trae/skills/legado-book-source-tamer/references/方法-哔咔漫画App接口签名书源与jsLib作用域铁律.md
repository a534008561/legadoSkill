# 方法：哔咔漫画 App 接口签名书源 与 jsLib 作用域铁律（picaapi.picacomic.com）

> 2026-10-23 App 内 MCP 全链路实测通过（搜索→详情→目录→正文→发现页→check_source）
> 蓝本：`🎨哔咔漫画💞〔自包含〕`（bookSourceUrl=https://picaapi.picacomic.com）
> 关联：[[方法-Legado密码学能力全景与作用域差异]]、[[方法-APP接口聚合书源拆解]]、[[方法-书源交付质量闭环]]

---

## 0. 一句话结论

哔咔是**官方 App JSON API + 全请求 HMAC-SHA256 签名 + 强制登录**的站。
本次踩坑按代价排序：**jsLib 作用域无 source/java（必须参数注入）→ java.* 密码学方法在 jsLib 内全灭（改 Packages.*）→ 密钥含 <> 触发 Rhino E4X 语法错误 → bookList 返回 JSON 字符串会被 getElements 吞成空列表 → URL 选项必须由 @js 拼成 URL,{options} → 服务端把"缺签名头"伪装成 400 必須更新**。

---

## 1. 站点契约（2026-10-23 实测）

### 1.1 签名算法（与 App 真实请求逐位比对一致）

```
raw      = path + time + nonce + METHOD + apiKey      # 全部小写
signature= HMAC-SHA256(raw, secret).hex()
```

| 项 | 值 |
|---|---|
| apiKey | C69BAF41DA5ABD1FFEDC6D2FEA56B |
| secret | 见 jsLib，含反引杠/冒号/尖括号，用 fromCharCode 拼接 |
| time | Math.floor(Date.now()/1000) 字符串 |
| nonce | 32 位随机十六进制 |
| path | 不含 https://picaapi.picacomic.com/ 前缀，含 query |

静态头：User-Agent: okhttp/3.8.1、accept: application/vnd.picacomic.com.v1+json、
app-channel: 2、app-version: 2.2.1.2.3.3、app-uuid: defaultUuid、
app-platform: android、app-build-version: 44、image-quality: original。

### 1.2 接口清单

| 功能 | 方法 | 路径 |
|---|---|---|
| 登录 | POST | auth/sign-in body {"email":..,"password":..} → data.token |
| 我的信息 | GET | users/profile |
| 搜索 | POST | comics/advanced-search?page=N body {"keyword":..,"sort":"dd"} |
| 详情 | GET | comics/{id} |
| 目录 | GET | comics/{id}/eps?page=1 |
| 章节图片 | GET | comics/{id}/order/{order}/pages?page=N |
| 分类 | GET | categories（47 项，isWeb:true 的是网页类，无 comics 列表） |
| 漫画列表 | GET | comics?page=N&c={分类}&s=dd |
| 排行榜 | GET | comics/leaderboard?tt=H24|D7|D30&ct=VC |
| 随机 | GET | comics/random |
| 收藏 | GET | users/favourite?s=dd&page=N |
| 馆藏 | GET | collections |

图片 URL = media.fileServer + "/static/" + media.path。

### 1.3 服务端已强制登录（本次最大发现）

未登录时连 categories 都返回 401 error 1005 unauthorized。游客态彻底关闭，
所以书源必须提供登录并把 token 带入每个请求。

对照实验（含反向验证）：

| 组 | 条件 | 结果 |
|---|---|---|
| A | 无 authorization 请求 categories | 401 unauthorized |
| B | authorization: "null" 字符串 | 401 unauthorized（同上，证明不是格式问题） |
| C | 正确 token 请求 categories | 200，47 个分类 |
| D | 有 token 但不带 time/nonce/signature | 400 必須更新！（伪装成版本错误） |
| E | 完整签名 + token | 200 |

D 组是重点：服务端把"签名头缺失"伪装成"必须更新 App"，message 字段是 --。
看到 400 必須更新 不要去找新版本，先查签名头是否真的发出去了。

---

## 2. jsLib 作用域铁律（本次最大代价）

### 2.1 源码实锤

SharedJsScope.evaluateJsLib() 把 jsLib 在独立 ScriptBindings 里 eval，
然后 AnalyzeUrl.evalJS() 里 bindings.apply { chainTo(sharedScope, key) }。
只有函数定义被共享，source / java / baseUrl / result / cookie / cache 一律不存在。

实测报错链：

```
TypeError: randomUUID 不是函数，它是 object      ← java.randomUUID()
TypeError: HMacHex 不是函数，它是 object         ← java.HMacHex()
TypeError: strToBytes 不是函数，它是 object       ← java.strToBytes()
ReferenceError: "source" 未定义                  ← source.get(...)
```

注意：AnalyzeRule.evalJS（规则 @js: 位置）有 source 绑定；
但 jsLib 函数体内没有。这正是"同一份代码在规则里能跑、搬进 jsLib 就炸"的原因。

### 2.2 唯一可行模式：参数注入

```javascript
// jsLib 里：一切依赖外部对象的都要显式传参
function picaHeaders(path, method, SRC, JV) { ... SRC.get("picaToken") ... }
function picaGet(path, SRC, JV) { return JV.ajax(picaOpt(path, {...}, SRC, JV)); }

// 规则 @js: 里调用时传进去
picaGet("categories", source, java);
```

BaseSource.evalJS（exploreUrl 走的路径）有 source/java 绑定（源码 BaseSource.kt:409），
所以 exploreUrl 的 <js> 里可以直接写 source, java。

### 2.3 密码学：jsLib 内必须走 Packages.*

```javascript
function picaBytes(str) {
  return new Packages.java.lang.String(str).getBytes("UTF-8");
}
function picaHmac(raw, key) {
  var m = Packages.javax.crypto.Mac.getInstance("HmacSHA256");
  m.init(new Packages.javax.crypto.spec.SecretKeySpec(picaBytes(key), "HmacSHA256"));
  var b = m.doFinal(picaBytes(raw));
  var s = "";
  for (var i = 0; i < b.length; i++) { var x = b[i] & 0xff; s += (x < 16 ? "0" : "") + x.toString(16); }
  return s;
}
```

已与标准值 HmacSHA256("hello","key")=9307b3b9... 及 App 真实请求签名双重比对一致。

顺带：java.createSymmetricCrypto('HmacSHA256', key) 在本 App 不可用
（CryptoException: NoSuchAlgorithmException: Provider BC does not provide HmacSHA256），
AES 系列却正常。HMAC 一律用 Packages.javax.crypto.Mac，别试 hutool。

---

## 3. 密钥含 <> 触发 Rhino E4X 语法错误（极隐蔽）

哔咔 secret 里含反引杠、冒号、尖括号。写成 JS 字符串字面量后，Rhino 解析器
在某个路径下会把它当 E4X XML 字面量起点，报错栈含 Parser.xmlInitializer，
报错位置却指向完全不相关的另一行（本次指向 loginCheckJs 第 5 行）。

症状：报"语法错误"，但把报错行单独拿出来编译完全正常；逐行删代码也定位不到。

解法（用 String.fromCharCode 拆掉尖括号）：

```javascript
SECRET: "~d}$Q7$eIni=V)9\\RK/P.RM4;9[7|@/CA}b~OW!3?EV"
        + String.fromCharCode(96, 58, 60, 62)   // 反引杠 : < >
        + "M7pddUBL5n|0/*Cn",
```

通用教训：任何密钥/常量里出现 < > 时，直接用 fromCharCode 拼，不要写字面量。
这条对所有书源适用，不限哔咔。

---

## 4. bookList 必须返回 JS 数组对象（不能返回 JSON 字符串）

源码 AnalyzeRule.getElements() 结尾只认三种类型：List / Array / NativeArray，
其他类型（含 String）走 return ArrayList() 静默变空列表。

```javascript
// 搜索/发现能请求成功，但列表永远 0 条，且没有任何报错
JSON.stringify(_d.map(picaItem));

// 返回数组对象
_d.map(picaItem).filter(function (x) { return x; });
```

ruleToc.chapterList 同理。这是"静默失败"家族的新成员：
HTTP 200、JSON 解析成功、数据也在，但列表就是空的。

---

## 5. URL 选项必须由 @js 拼成 URL,{options}

源码 AnalyzeUrl.paramPattern = \s*,\s*(?=\{)。

```javascript
// @js 只返回选项 JSON → 整串被当 URL
//   → GET https://picaapi.picacomic.com/{"method":"POST",...}

// 正确
'https://picaapi.picacomic.com/' + path + ',' + JSON.stringify(opt);
```

坑：searchUrl 的 <js> 注释里若含双引号、\s、\{ 之类的字符，
某些情况下会让 Rhino 编译失败。注释保持纯 ASCII 短句最安全。

### 5.1 空字符串头会覆盖静态头

```javascript
var tk = source.get("picaToken");
if (tk && tk !== "null" && tk !== "") { h["authorization"] = tk; }   // 不要无条件赋值
```

无条件写 h["authorization"] = tk（tk 为空串时）会把 headerMap 里的有效值覆盖成空，
服务端返回 401。可选头一律条件注入。

---

## 6. 详情/目录/正文：全部走"带选项 URL"

ruleBookInfo.init 里重新请求（因为 App 用 bookUrl 直接 GET 详情页时不带签名头）：

```javascript
var _id = picaBookId(baseUrl);           // init 环境没有 bookUrl，用 baseUrl
var _j = JSON.parse(picaGet("comics/" + _id, source, java));
tocUrl: picaOpt("comics/" + _id + "/eps?page=1", {method:"GET"}, source, java),
```

init 的返回值会成为后续字段解析的 content（源码 BookInfo.analyzeBookInfo：
analyzeRule.setContent(analyzeRule.getElement(it))），所以返回详情 JSON 字符串即可。

章 URL 也带选项（ruleToc.chapterList 里生成），正文页因此能取到图片列表。

绑定可用性速查：

| 位置 | baseUrl | bookUrl | book | source | java |
|---|---|---|---|---|---|
| ruleBookInfo.init | 有 | 无 | - | 有 | 有 |
| ruleToc.chapterList | 有 | 无 | - | 有 | 有 |
| ruleContent.nextContentUrl | 有 | 无 | 有 | 有 | 有 |
| ruleSearch.bookList | 有 | 无 | - | 有 | 有 |
| exploreUrl <js> | 有 | - | - | 有 | 有 |

bookUrl 在以上位置均不可用（本次逐个实测报 ReferenceError: "bookUrl" 未定义）。
一律用 baseUrl（当前页 URL）或 book（正文场景）。

---

## 7. nextContentUrl 不能用 return

nextContentUrl 走 getStringList → 顶层脚本，return 直接报
EvaluatorException: 返回的值无效。

```javascript
// 末尾表达式
var _next = "";
if (...) { _next = picaOpt(...); }
_next;
```

哔咔章节图片分页：limit=40，pages>1 时翻页；首页 page 字段可能是 null，
要 (_p.page === null || _p.page === undefined) ? 1 : _p.page。

---

## 8. 发现页：URL 不能预签名（会被缓存过期）

ExploreKind.url 是静态字符串，且 BookSourceExtensions.exploreKinds() 有 aCache 缓存。
在 exploreUrl 里生成的带签名 URL 几分钟后 time 过期（服务端要求 time 与服务器差 300s 内），
缓存命中后用户点开就是 401 → check_source 报"发现失效"。

解法：exploreUrl 只给路径，签名在 ruleExplore.bookList 里现签现请。

```javascript
// exploreUrl
push(c.title, "comics?page={{page}}&c=" + encodeURIComponent(c.title) + "&s=dd");

// ruleExplore.bookList
var _path = String(baseUrl || "").replace(/^https?:\/\/[^\/]+\//, "");
var _j = JSON.parse(picaGet(_path, source, java));
picaList(_j.data).map(picaItem).filter(function (x) { return x; });
```

代价是每次发现页多一次无签名的 400（App 会先按 kind.url 请求一次），可接受。

### 8.1 exploreUrl 末尾必须 String(JSON.stringify(...))

```javascript
// Kotlin 侧 isJsonArray() 判定失败 → 走 split("&&") → 发现页失效
JSON.stringify(_out);

// 正确
String(JSON.stringify(_out));
```

实测：source.evalJS(inner) 直接返回 JSON.stringify 结果时，
typeof 是 object（Rhino 包成 Java String），Kotlin isJsonArray() 不认；
包一层 String() 后 typeof 变 string，判定通过。

---

## 9. loginCheckJs 字段：本次直接移除

写了几版都在 App 搜索流程里报语法错误（报错行指向脚本中部，但该行单独编译正常），
且 AnalyzeUrl.analyzeJs() 对 <js> 的提取 + runCatching 会把异常吞掉再抛一个更怪的。
结论：非必需字段不要加。登录态检查改用登录面板按钮①（PICA_checkLogin(java)），
users/profile 返回 code 401 即未登录，code 200 则显示用户名与等级。

### 9.1 登录面板三件套

- loginUi：text(账号) / password(密码) / 3 个 button / text(登录状态回写)
- loginUrl：function login() { PICA_login(java); }（必须是函数，纯 URL 会报 Function login not implements!!!）
- 按钮 action 写 PICA_checkLogin(java) / PICA_login(java) / PICA_logout(java)
- button/text 一律不写 viewName（会显示 null/err）
- 结果回写 jv.upLoginData({ "登录状态": msg })，key 必须等于 text 行 name
- 三重提示保险：upLoginData + toast + longToast + reLoginView(false)
- token 存 source.put("picaToken", token) / 取 source.get("picaToken")（CacheManager 持久化）
  - 注意 source.getVariable() 是无参方法，返回整个 variableComment 字符串，
    setVariable/putVariable(v) 写的是整串 —— 多值场景必须用 put/get(key,value)

---

## 10. 成品结构（可作模板）

- header：9 个静态头（不含 time/nonce/signature/authorization）
- jsLib：picaBytes / picaHmac / picaNonce / picaToken(SRC) / picaHeaders(path,method,SRC,JV) /
  picaOpt(path,opt,SRC,JV) / picaGet / picaPost / picaImg / picaBookId / picaItem / picaList
  加登录三按钮 PICA_checkLogin / PICA_login / PICA_logout
- searchUrl：<js> → picaOpt("comics/advanced-search?page="+page, {method:"POST", body:...}, source, java)
- ruleSearch.bookList：返回 JS 数组
- ruleBookInfo.init：picaGet 重拉详情 + 生成带选项 tocUrl
- ruleToc.chapterList：章 URL 带选项，返回 JS 数组
- ruleContent.content：img src 拼接，imageStyle: FULL
- ruleContent.nextContentUrl：末尾表达式翻页
- exploreUrl：43 分类 + 3 榜单 + 随机/收藏/馆藏，只给路径
- ruleExplore.bookList：按 baseUrl 路径现签现请
- concurrentRate: "1/800"、enabledCookieJar: false

---

## 11. Checklist（下次做同类站照此过）

1. 抓包/反编译拿 apiKey + secret + 静态头 + 签名算法（对照 App 真实请求逐位比对）
2. 先测未登录态：连公开接口都要 token 的站，登录是必需功能不是可选项
3. 签名实现放哪？放 jsLib 就用 Packages.* 加参数注入；放规则 @js: 可用 java.*
4. 密钥/常量含 < > → String.fromCharCode 拼
5. bookList/chapterList 返回数组对象，不是 JSON 字符串
6. @js 位置返回 URL,{options}，可选头条件注入
7. nextContentUrl 不用 return
8. 发现页 URL 别预签名，放 ruleExplore.bookList 现签
9. exploreUrl 末尾 String(JSON.stringify(...))
10. loginCheckJs 非必需不加
11. App 内 debug_source 全链路 + check_source 双通过才算完成

---

## 12. 2026-10-23 实测档案

- 搜索「ほたる」：20 条，total=130 pages=7 limit=20
- 详情 6ac903e09e0ed87ed39ace9c：26P、tags/categories/viewsCount 全对
- 目录 1 话「第1話」，正文 26 张图 URL 全部正确
- 分页验证：6ada27e01fda1009049f58b1 第1话 68 张图 = 40+28 两页，page=2 可达
- 发现页：46 项（43 分类 + 3 榜单 + 随机 + 收藏 + 馆藏），榜单 40 本，分类 20 本/页
- check_source：通过 1/1
- 测试账号 woaizhongguo1949 / a7894563 登录成功，token 345 字符，
  source.put/get("picaToken") 持久化正常
