# 方法：APP 接口书源的「登录挑战签名 + 令牌注入」与分卷/插图正文

> 蓝本：哔哩轻小说 APP 1.9.6（`com.linovelib.bilinovel`），`api.readpai.com` 全 JSON API。
> 适用于：**所有需要登录才能搜索/看正文的原生 APP 接口站**（非网页站、非游客态）。

---

## 1. 先判断「是不是必须登录」

抓包后逐个接口打「无 token」对照实验（三组：无头 / 真 token / 假 token）：

```bash
UA='Bilinovel/1.9.6 (Android 10; Xiaomi MI 8)'
H=(-H "User-Agent: $UA" -H 'App-Version-Code: 79' -H 'App-Version-Name: 1.9.6')
# 1 无 Authorization
curl -sS -X POST "$API/novel/searchNovel?pageNum=1&pageSize=5" "${H[@]}" --data '{"searchKey":"刀剑"}'
# 2 真 token
curl -sS -X POST "$API/novel/searchNovel?pageNum=1&pageSize=5" "${H[@]}" -H "Authorization: $TOKEN" --data '{"searchKey":"刀剑"}'
# 3 假 token
curl -sS -X POST "$API/novel/searchNovel?pageNum=1&pageSize=5" "${H[@]}" -H "Authorization: 0000000000000000000000000000dead" --data '{"searchKey":"刀剑"}'
```

判读：
- `{"code":401,"msg":"请登录后搜索"}` → **强校验**，必须真 token。
- `{"code":403,"msg":"缺少版本信息"}` → 缺的是 `App-Version-Code`/`App-Version-Name`，不是 token。**先把版本头补齐再判断登录**（这一步很容易误判成"要登录"）。
- `{"code":501,"msg":"当前客户端不兼容"}` → 该接口要额外头（如 `X-App-Package-Name`）。

---

## 2. 逆向登录签名（APK）

### 2.1 定位拦截器
MT 管理器开 APK → `mt_apk_search_structured` 搜 `Authorization`（target=dex_strings）→ 拿到 `xxx/http/Retrofit/AuthorizationInterceptor`：

```java
String r1 = context.getSharedPreferences("user",0).getString("token", null);
if (r1 != null && r1.length() > 0) r2.b("Authorization", r1);
```
⇒ **Authorization 就是登录返回的 token**，无二次签名。

### 2.2 定位 proof 计算
搜 `Login;-><init>` 的 xref → 找到 `NetworkRequestUtil$login$1.invokeSuspend`：

```java
String nonce = UUID.randomUUID().toString().replace("-", "");
long   ts    = System.currentTimeMillis();
Login l = new Login(uname, pass, resp.getChallengeId(),
    md5(join("|", resp.getChallenge(), uname, pass, nonce, String.valueOf(ts))),
    nonce, ts);
```

⇒ 公式：**`proof = MD5(challenge + "|" + uname + "|" + pass + "|" + nonce + "|" + timestamp)`**
- `nonce` = 32 位随机串（去横线 UUID；实测用 `MD5(时间+随机)` 也能通过）
- `timestamp` = 毫秒
- 密码**明文**（登录页直接 `getText().toString()`）

### 2.3 三步登录
```
POST user/login/challenge  {"uname":"账号"}                 → {challengeId, challenge, expiresIn, timestamp}
POST user/login            {uname, pass, challengeId,
                            proof, nonce, timestamp}        → {token}
```

---

## 3. ★★★令牌注入：用 `putLoginHeader`，不要往 URL 里塞 headers

### 3.1 正解
`BaseSource.getHeaderMap(hasLoginHeader)` 会自动合并 `putLoginHeader()` 存的 JSON 头（且经 `isLoginHeaderSite` 判同域才生效）。所以：

```js
function BLN_applyHeader(sv, tk) {
  if (!tk) { sv.removeLoginHeader(); return; }
  sv.putLoginHeader(JSON.stringify({ 'Authorization': tk }));
}
```
登录成功后调一次 → 搜索/详情/目录/正文**全部自动带令牌**，规则里一条 header 都不用写。

### 3.2 三条反面教训
| 写法 | 结果 |
|---|---|
| URL options 里 `"headers":{"Authorization":"{{BLN_TK()}}"}` | `replaceKeyPageJs` 的 evalJS **不绑定 source** → `ReferenceError: source 未定义` |
| 同上但函数无参无逗号 | 即便能算出来，每个 URL 都要重复写，且 `{{}}` 内禁止出现逗号和 `}}` |
| 写进书源 `header` 字段（静态 JSON） | 能生效，但 token 是登录后才有的，静态头没法带 |
| `loginCheckJs` 里读 source/result | 该环境**没有这两个绑定** → ReferenceError **阻断整个请求**（必须留空） |

---

## 4. BookSource 变量 API 只有整体读写

```js
function SV_GET(sv) { try { var o = JSON.parse(String(sv.getVariable())); return (o&&typeof o==='object')?o:{}; } catch(e){ return {}; } }
function SV_PUT(sv,k,v) { var o=SV_GET(sv); o[k]=String(v); sv.setVariable(JSON.stringify(o)); }
```

- ✅ `getVariable()` / `setVariable(JSON)`
- ❌ `putVariable(k,v)` → `InternalError: 找不到方法 BookSource.putVariable(string,string)`
- ❌ `getVariable(k)` → 同样找不到方法

---

## 5. ★★★分页参数位置可能不一致（必须逐个实测）

同一站点不同接口的分页参数位置可以完全不同：

| 接口 | 分页读哪里 | 实测 |
|---|---|---|
| `novel/searchNovel` | **query `pageNum`/`pageSize`** | body 里 page 被忽略，翻页恒返回第 1 页 |
| `novel/getRanking` | **body `page`** | query pageNum 无效 |
| `novel/getNewBookRanking` | **body `page`** | 同上 |

验证法：固定 body 换 query 试 / 固定 query 换 body 试，比较首页书名是否变化。

---

## 6. 目录两级分卷 → `isVolume`

```js
list.add(JSON.stringify({ name: 卷名, url: '', isVolume: 'true', tag: '共 N 章' }));   // 卷
list.add(JSON.stringify({ name: 章名, url: 正文URL, isVolume: 'false', tag: '1234字' })); // 章
```
- 卷行 `url` 留空即可，Legado 会用「卷名+索引」占位，日志里的「一级目录N未获取到url，使用标题替代」是**正常**的。
- `isVolume` 必须是字符串 `'true'/'false'`（规则 `$.isVolume` 取值后走 `isTrue()`）。

---

## 7. ★★★插图章：图片在 `data.images[]`，不在 `text`

`getNovelText` 对插图章返回：
```json
{"isImage":true,"isbody":8,"text":"（只有版权/简介文字）",
 "images":[{"path":"https://img2.../244547.jpg","aspectRatio":0}, ...]}
```
正文规则必须两路合并：

```js
var imgs = d.images || [];            // ① 插图章
var imgHtml = imgs.map(...<img src="path">);
var t = d.text;                        // ② 普通章（可能内嵌 <img>）
t = t.replace(/<img([^>]*?)>/gi, ...); //    提取内嵌图
return imgHtml.join('\n') + '\n\n' + t;
```
只取 `text` 会得到「有版权页、没图」的假成功。

---

## 8. 图片必须带 Referer

```bash
curl -o /dev/null -w '%{http_code}\n' 'https://img3.readpai.com/1/1667/116850/244554.jpg'          # 403
curl -o /dev/null -w '%{http_code}\n' -H 'Referer: https://www.bilinovel.net/' 同 URL              # 200
```
写进书源 `header`（静态 JSON），封面 + 插图一起生效。

---

## 9. `jv.ajax` 在 source 绑定下不可用

```js
java.ajax(url, {method:'POST', ...})   // InternalError: 找不到方法 BookSource.ajax(string,object)
java.post(url, body, headers).body()   // ✅ 返回 jsoup Response，取 .body()
```
原因：`source` 是 BookSource 实体，`java` 解析到它的成员方法。**规则 @js 里统一用 `jv.post`**。

---

## 10. 纯 JS MD5 的 hex 输出坑

```js
// ❌ 会丢字符（高位字节被 JS 字符串编码吞掉）
s += String.fromCharCode((n>>>i)&0xFF);
// ✅
b = (n>>>i*8)&0xFF; s += (b<16?'0':'')+b.toString(16);
```
症状：短串对、长串/中文错（如「刀剑神域」得 `5e8cfd…` 而非 `5e8c66…`）。必须用 Python/Node 交叉校验。

---

## 11. `loginCheckJs` 必须留空

`AnalyzeUrl.evalJS(checkJs, it)` 的 bindings 里没有 `result`、也没有 `source`。
写 `return result;` → `ReferenceError: result 未定义` → **整个请求失败**。
登录态检查交给登录面板按钮（`java.post` 打一个需登录接口判 code）。

---

## 12. 登录面板（V1 静态 + 各阶段 Toast）

```js
function BLN_loginUi() {
  return [
    {name:'账号', type:'text', action:''},
    {name:'密码', type:'password', action:''},
    {name:'① 登录', type:'button', action:'BLN_UI_login(java)'},
    {name:'② 检查登录状态', type:'button', action:'BLN_UI_check(java)'},
    {name:'③ 退出登录', type:'button', action:'BLN_UI_logout(java)'},
    {name:'令牌（32位）', type:'text', action:''},
    {name:'④ 使用令牌登录', type:'button', action:'BLN_UI_useToken(java)'},  // 无 MCP 的 E 版备用通道
    {name:'⑤ 打开官网', type:'button', action:'BLN_UI_openSite(java)'},
    {name:'⑥ 测接口延时', type:'button', action:'BLN_UI_delay(java)'}
  ];
}
function login() { return 'ok'; }   // 必须有，否则点 ✓ 抛 Function login not implements
```

按钮环境绑定：`java`(SourceLoginJsExtensions: `toast`/`longToast`/`openUrl`/`startBrowser`/`reLoginView`)、`result`(输入框 Map，键=name)、`source`。
取输入值：`result['账号']`，别用 `java.get(...)`。
每步先 `longToast('⏳ 正在…')`，再 `longToast('✅/❌ 结果')`，最后 `reLoginView(false)`。

---

## 13. 发现页用 `@js` 动态生成，避免多层转义

exploreUrl 直接内联 JSON 会被转义成 `\\\\\\"` 地狱（headers/body 嵌套时尤其）。改：

```js
// exploreUrl = @js:BLN_explore()
function BLN_explore() {
  var g = [];
  g.push({title:'点击榜', url:'', style:{layout_flexBasisPercent:100, layout_wrapBefore:true, layout_justifySelf:'flex_start'}});
  g.push({title:'日榜', url: BLN_rankUrl(1,'day',null)});
  ...
  return JSON.stringify(g);
}
```
分类 URL = 「真实接口 + query 标记 + POST options」，`bookList` 靠 baseUrl 里的标记判断类型。

---

## 14. 验收清单

- [ ] 三组 Authorization 对照实验（无/真/假）
- [ ] 纯 JS MD5 与 Python 逐字节一致（含中文、长串）
- [ ] 登录成功 → `getLoginHeader()` 有值
- [ ] 搜索翻页第 2 页书名与第 1 页不同
- [ ] 榜单/新书榜/标签 各自翻页都不同
- [ ] 目录卷数 + 章数与 APP 一致
- [ ] 插图章图片数量 > 10（不能只看到版权页文字）
- [ ] 普通章正文 > 500 字且换行正常
- [ ] 图片 URL 带 Referer 返回 200
- [ ] `check_source` 通过
- [ ] 双端（LT/E）落库

---

## 15. 发现页 select 下拉筛选（多条件组合）

### 15.1 select 机制
```js
// exploreUrl 的 @js 返回的分类列表里
g.push({ title: '状态', type: 'select', chars: ['全部','连载中','已完结'], action: 'BLN_setFilter(java)' });
```
框架在 `onItemSelected` 时**先** `infoMap[title] = chars[position]`，**再**调 action。所以 action 只需读 `infoMap`：

```js
function BLN_setFilter(jv) {
  var KEYMAP = {'状态':'blnStatus','动画化':'blnAnime','频道':'blnChannel','字数':'blnWords','排序':'blnSort'};
  for (var title in KEYMAP) {
    var val = String(infoMap[title] == null ? '' : infoMap[title]);
    if (val) SV_PUT(source, KEYMAP[title], val);
  }
  jv.refreshExplore();   // 触发 exploreUrl 的 @js 重新求值
}
```
★顺序铁律：**先写变量，再 refreshExplore**。反了会读到旧值。

### 15.2 筛选参数常与搜索共用同一接口
哔哩轻小说里 `BookApiService.getNovelList` 的注解就是 `@POST("client/bilinovel/novel/searchNovel")`，body 换成 `GetNovelListRequest`。**先怀疑共用，不要去找新端点。**

### 15.3 字段名必须从 APK 的 Request 类抄
```java
@SerializedName("filterFullFlag") Integer filterFullFlag;   // 不是 fullflag
@SerializedName("animeFilter")   Integer animeFilter;      // 不是 anime
@SerializedName("filterRGroup")  Integer filterRGroup;     // 不是 rgroup
@SerializedName("minWords")      Integer minWords;
@SerializedName("maxWords")      Integer maxWords;
@SerializedName("sortBy")        String  sortBy;
@SerializedName("tagMatchMode")  String  tagMatchMode;     // all / any
```
★**用错字段名服务端静默忽略**（返回全量书，不报错），极难发现。判定法：改参数后首本书名必须变化。

### 15.4 选项值从 Activity 构造函数抄
```java
statusOptions  = [("全部",null),("连载中",0),("已完结",1)]
animeOptions   = [("不限",null),("已动画化",1),("未动画化",0)]
categoryOptions= [("全部",null),("日本",1),("华文",2),("Web",3),("韩国",5)]
wordsRangeOptions = [("不限",null,null),("30万以下",null,300000),("30-50万",300000,500000),
                     ("50-100万",500000,1000000),("100-200万",1000000,2000000),("200万以上",2000000,null)]
sortOptions    = weekvisit/monthvisit/dayvote/weekvote/monthvote/lastupdate/postdate/
                 lastupdate_asc/postdate_asc/goodnum/words/weekflower/monthflower
```

### 15.5 jsLib 里不能裸用 source
```js
// ❌ ReferenceError: source 未定义（jsLib 共享作用域无此绑定）
function BLN_filterUrl() { var b = BLN_filterBody(BLN_filters(source), 1); }
// ✅ 由规则传入
function BLN_filterUrl(sv) { var b = BLN_filterBody(BLN_filters(sv), 1); }
// ✅ 需要「有就用、没有就降级」时
function BLN_explore() { var sv = null; try { sv = source; } catch (e) {} ... }
```

---

## 16. ★E 版 loginUi 必须返回 JSON 字符串（面板空白的头号原因）

`E_BaseSource.getLoginInfoMap()`：
```kotlin
it.startsWith("<js>") -> evalJS("${getLoginJs()}\n${it.substring(4, it.lastIndexOf('<'))}",
                                configureScriptBindings()).toString()
...
val longinInfo = GSON.fromJsonArray<RowUi>(loginUiJson).getOrNull()
```
`.toString()` 作用在 **JS 数组** 上得到 `"[object Object],[object Object],..."` → `fromJsonArray` 失败 → `rowUis` 为 null → **面板完全空白，无任何报错**。

```js
function BLN_loginUi() {
  var rows = [ {name:'账号',type:'text',action:''}, ... ];
  return JSON.stringify(rows);   // ★必须
}
```
LT 版 `parseLoginUi` 同样 `GSON.fromJsonArray(json)`，返回字符串双端通用。

**排查顺序**：面板空白 → ① `eval_js` 里 `typeof BLN_loginUi()` 是否 `string`；② 是否 `JSON.parse` 能过；③ 再查 loginUrl 是否为空、是否有 `function login(){}`。

---

## 17. ★★★ 2.1.8 设备签名（X-BN-* / P-256 ECDSA）与旧源迁移修复（261221）

> 蓝本：哔哩轻小说 2.1.8（versionCode 85）`com.linovelib.bilinovel` → 书源「哔哩轻小说API」v2
> 触发：软件更新后旧书源登录不了、搜索/详情/目录/正文全用不了
> 验证：LT `check_source 1/1` + 搜索→详情→目录→正文全链路；E WS 1126 搜索→详情→目录→正文全链路；
>      LT 1122 / E 1125 落库回读一致（示例 `examples/哔哩轻小说_APP接口api.readpai.com.json`）

### 17.1 变化：登录下发接口与带 Authorization 的请求都要 X-BN 设备签名

dex 定位：`Lcom/linovelib/bilinovel/http/Retrofit/DeviceProofInterceptor;` 与 `Lcom/linovelib/bilinovel/security/DeviceProof;`

- 触发范围：`DeviceProofInterceptor.issuance` = `/client/bilinovel/user/login/challenge`、`/user/login`、`/user/register` 三条接口**无论是否带 Authorization 都签**；
  其他接口仅在 `Authorization` 头存在时签；无 Authorization 且非 issuance 直接放行（不签）。
- 签名头：
  - `X-BN-Device-Key`：P-256 公钥 SPKI DER 的 `base64url(无=)`
  - `X-BN-Nonce`：32 位 hex（`UUID.randomUUID().toString().replace("-","")`）
  - `X-BN-Time`：秒级时间戳字符串
  - `X-BN-Signature`：`SHA256withECDSA`（DER）签名 → `base64url(无=)`
  - `App-Version-Code: 85`、`App-Version-Name: 2.1.8`、`X-App-Distribution: direct`、`X-App-Package-Name: com.linovelib.bilinovel`
- 签名串（`\n` 连接共 11 行，**逐行精确**）：
```
BN-DEVICE-1
<METHOD 大写，这里都是 POST>
/client/bilinovel/<apiPath>                ← url path 去掉 /phone/api 前缀
sha256(encodedQuery 原始串，不含 ?；无则空串)
sha256(Content-Type 实际发送值)
sha256(实际 body 字符串；空 body 为空串)
sha256(Authorization 值；无则空串)
sha256(公钥 SPKI DER 字节)   ← 注意这里是“原始 DER 的 sha256 hex”，不是 base64
85
<X-BN-Time>
<X-BN-Nonce>
```
- 离线校验法：用抓包的 URL/query/body/token/公钥/签名，拿 Python cryptography `verify` 穷举 path 前缀与 query/content-type 候选，一次就能定死第 4 行其实是 **encodedQuery**（最初误以为是 host）、空 query 是 `sha256("")`。
- JS 生成密钥/签名（Rhino 双端可用）：
```js
var kpg = Packages.java.security.KeyPairGenerator.getInstance('EC');
kpg.initialize(new Packages.java.security.spec.ECGenParameterSpec('secp256r1'));
var kp = kpg.generateKeyPair();
var sg = Packages.java.security.Signature.getInstance('SHA256withECDSA');
sg.initSign(kp.getPrivate()); sg.update(new Packages.java.lang.String(payload).getBytes('UTF-8'));
var sig = Packages.java.util.Base64.getUrlEncoder().withoutPadding().encodeToString(sg.sign());
```

### 17.2 设备密钥与 token 绑定（换钥匙 = 401）

实测：同一 token 换一把新密钥签名请求 → `{"code":401,"msg":"登录状态已失效，请重新登录"}`；同钥匙同 token 正常。
⇒ **私钥/公钥必须持久化**：存书源变量 `blnPriv`（PKCS8 DER base64url）与 `blnPub`（SPKI DER base64url），首登时生成，之后每请求用 `KeyFactory` 还原。
⇒ 旧面板的「粘贴 32 位令牌登录」在 2.1.8 无意义（没私钥签不了），已删除。
新 token 格式为 `D1.<hex>`；旧 1.9.6 的 32 位 hex 令牌会被忽略（`BLN_token()` 只认 `D1.` 且长度>40）。

### 17.3 本次踩到的 7 个新坑（按踩坑顺序）

| # | 坑 | 现象/根因 | 解法 |
|---|---|---|---|
| 1 | `java.post` 不传 Content-Type 时自动补 `application/x-www-form-urlencoded; charset=UTF-8` | 签名按空串/JSON 算 → 服务端 `403 设备签名无效` | 所有请求显式传 `Content-Type: application/json; charset=UTF-8`，签名用同一字符串 |
| 2 | Legado AnalyzeUrl 的 POST 空白 body 走 `postForm("")` | URL options 里 body 为空时 Content-Type 可能被改写，签名失配 | URL 规则的 POST 一律给非空 body，`getNovelText` 用 `{}`；规则内直接 `BLN_post` 也统一非空串 |
| 3 | 详情/目录/章节 URL 的 `@js:` 现签写法 | 纯 `@js:` 开头会被 `getAbsoluteURL` 当相对路径；`BookChapter.getAbsoluteURL()` 只对绝对 URL 原样返回 | 写成「`https://api.../path?blnAid=..@js:BLN_xxxReqNow(...,source)`」：前缀是完整 http URL 供 bookUrlPattern/取 id，`AnalyzeUrl.analyzeJs` 取 `@js:` 段求值后整段替换成「URL,{method,headers,body}」；可同步去掉详情/目录/正文的额外未签请求 |
| 4 | E 版 `java.post(url,body,headers)` 第三参必须是 `Map<String,String>` | 传 JS 对象 LT 能跑，E 类型不匹配 | jsLib 与 loginUrl 统一 `new Packages.java.util.HashMap()` + `put()`（`BLN_toMap`/`BU_toMap`） |
| 5 | E/LT 里「带 X-BN 但没有 Authorization」被服务端拒绝 | 匿名探索榜单时若先签名再发（无 token）→ `401 请使用登录设备重新登录`；而完全不带 X-BN 的匿名请求 200 | 无 token 且非登录下发接口时**不发 X-BN 头**（仅基础头）；有 token 或 issuance 才签名 |
| 6 | 旧版残留：源变量里的 32 位旧 `blnToken` + CacheManager 里的旧 `loginHeader` | 旧 token 被拼进新签名请求 → `请更新客户端并重新登录`；旧 loginHeader 在 AnalyzeUrl 构造开头（`getHeaderMap` 先于 `@js` 求值）就被合并，URL @js 里再 `removeLoginHeader()` 来不及清当次 | ① `BLN_token` 校验 `D1.` 前缀；② `header` 写成 `@js:(function(){try{source.removeLoginHeader();}catch(e){} return JSON.stringify({...});})()`，在 headerMap 构建前清掉旧登录头（不发网络请求，合法） |
| 7 | `getchapter`/`getNovelText` 缺 `X-App-Package-Name` → `501 当前客户端不兼容` | 与 1.9.6 的判断一致 | 公共头全局带 `X-App-Package-Name: com.linovelib.bilinovel` |

### 17.4 loginUrl 独立副本

`loginUrl` 环境不加载 jsLib（历史坑 4 已实锤），所以 panel 侧整套 P-256 签名/登录/测速/发布页逻辑用 `BU_*`/`BLNU_*` 前缀在 loginUrl 内复制一份；`loginUi` 返回 `JSON.stringify(rows)`（E 版要求）。
面板按钮：① 登录（获取凭证→校验账号密码→保存令牌，分阶段 Toast）② 检查登录状态 ③ 退出登录；发布页/官网输入框（默认 `https://www.bilinovel.net`）+ 一键获取路线 + 测试延时（ms 写进线路按钮前置显示：`123ms · api.readpai.com ▶当前`）+ 线路切换按钮 + 打开官网 + 使用说明。发布页无备用 APP 接口，线路按钮只展示固定 `api.readpai.com`（已在书源注释写明，不伪造空线路）。
`viewName` 动态文字函数 `BLNU_statusText()` / `BLNU_lineLabel()` 读 `source.getVariable()`，动作完成后 `java.reLoginView(false)` 重绘。

### 17.5 发现页与搜索

- 发现页 `exploreUrl` 用 `@js:BLN_explore(java,infoMap,source)`，5 个 select（频道=全部/日本/华文/Web/韩国、状态、动画化、字数、排序）+ 1 个 select（标签分类），各 select `action:'java.refreshExplore()'`；标签按 6 组分类做成二级标签项；无 emoji。
- 每个发现项 `url` 也是「完整 http 前缀 + `@js:BLN_searchReqNow(<筛选JSON>,source,page)` / `@js:BLN_rankReqNow(...)`」，`page` 由 AnalyzeUrl.evalJS 绑定注入，翻页自动现签；`check_source` 与 `::URL` 都能直接跑。
- 搜索 `searchUrl = @js:BLN_searchUrl(key,page,java,source)`，在 JS 内做 1.5s 温和节流（写 `blnSearchTs`），不主动探测站点限频；`concurrentRate: 1/500` 仅兜底。
- 书源 URL 正则：`bookUrlPattern = blnAid=\d+`（详情 bookUrl 采用带 blnAid 前缀的现签复合 URL，正则仍精确命中且不会误伤搜索/发现 URL）。

### 17.6 验收清单（本次全过）

- LT MCP：`eval_js` 登录/面板函数/URL 构建/匿名榜单逐项；`check_source 1/1`；`debug_source` 关键词「病娇」「病娇猫猫」与 `::发现URL` 全链路（含 16 项目录、11 图插图章正文）。
- E LAN：1125 保存回读全字段一致；WS 1126 `::榜单` 匿名 20 本、注入登录后搜索「病娇」20 本 → 详情 → 目录 16 → 插图正文全通。
- 双端 LAN 保存后均做字段级回读。
