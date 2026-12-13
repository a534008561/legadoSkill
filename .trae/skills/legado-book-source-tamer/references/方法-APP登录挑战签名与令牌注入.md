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
