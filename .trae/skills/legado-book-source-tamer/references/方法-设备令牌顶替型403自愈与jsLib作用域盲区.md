# 方法：设备令牌「顶替型 403」自愈设计 + jsLib 作用域盲区

> 来源：人人书库API（`v1.renrenapi.com`）261214 修复「设备未授权」全案。
> 适用：所有走 `/device/register` 之类「游客免登录自动注册设备」的原生 App API 站，
> 以及任何把签名/请求逻辑封装进 jsLib 的书源。
> 本文提炼三个跨站可复用结论：①令牌有效期 + **同 did 重注册顶替旧令牌**的双层时效性；
> ②带时钟窗口的签名必须做偏移；③**jsLib 里 `java` 与 `baseUrl` 全都不可见**。

---

## 0 一句话总结

**「设备未授权」不一定是过期。更常见的是「同一 did 又注册了一次，服务端把旧 token 作废了」——
这会让 token 看起来刚拿到就失效，表现为「永久卡 403、重装书源才好一次」。
正解不是延长有效期，而是把 token 存进书源变量 + 统一请求器做 403 自愈重注册。**

---

## 1 现象与误判路径

用户报告：书源所有功能失败，接口返回

```json
{"code":403,"msg":"设备未授权","data":[]}
```

原源的写法（典型错误）：

```js
function RR_headers(J,S,path){
  var did=RR_did(J,S), tok=RR_sget(J,S,'rrsk_token');
  if(!tok){ RR_register(J,S); tok=RR_sget(J,S,'rrsk_token'); }   // ← 只在「没有 token」时注册
  ...签名...
}
```

**致命点**：只要 token 存在但已失效，就永远走不进 `if(!tok)`，于是永久 403，没有任何自愈出口。
用户看到的现象是「清缓存/重装就好一次，之后又坏」。

---

## 2 ★ 时效性有三层，逐层实测

### 2.1 第一层：token 本身有 30 天有效期

```
POST /v1/device/register  →  {"code":0,"data":{"token":"…","expire":2592000,"server_time":1797186505}}
```

`expire=2592000` = 30 天。**这层是真的，但通常不是当前故障的原因**（用户不可能每 30 天坏一次就报障）。

### 2.2 ★★★ 第二层：同一 did 再次注册会「立即顶掉」旧 token（本次真凶）

对照实验（同一 did 连续注册，逐个验证历史 token）：

```
reg#1 → tok A    A 可用 0:ok
reg#2 → tok B    A → 403:设备未授权     ← 旧 token 当场作废
reg#3 → tok C    B → 403:设备未授权
...
reg#6 → tok F    F 可用 0:ok            ← 只有最新的能用
```

判定结论：
- **同一 did 只会保留「最后一次注册」签发的 token**，服务端是覆盖而非并列；
- 不同 did 之间互不影响（A 注册、B 注册后 A 仍 200），所以不是 IP 限频，是 **did 维度**；
- `expire` 字段在这层完全无关——token 可以「刚出生就死」。

**触发场景（书源里极容易踩）**：
1. 搜索/详情/目录/正文并发执行，多线程同时发现 token 失效 → 同时调 register → 后注册的把先注册的顶掉 → 互相踢，形成**活锁**；
2. 同一 did 被两台设备/两个阅读版本共用（书源变量跟着备份迁移）；
3. 反复调试时手动跑注册。

### 2.3 第三层：签名时间戳有 ±600 秒窗口

```
X-Ts = 当前时间  → 0:ok
X-Ts = +600s    → 0:ok
X-Ts = +700s    → 403:请求过期
X-Ts = -600s    → 0:ok
X-Ts = -700s    → 403:请求过期
```

边界落在 600~700 之间，即 **±10 分钟**。设备时间不准、跨时区、模拟器时间漂移都会踩。
`register` 接口本身不校验这个窗口（±3600s 都能注册成功），**只有业务接口校验**——所以这个坑很隐蔽：
注册永远成功，但拿到的 token 去请求业务接口就 `请求过期`。

**对策**：注册响应里带 `server_time`，用它反算偏移并持久化：

```js
m.skew = Number(j.data.server_time || ts) - RR_now();
// 之后所有签名：X-Ts = RR_now() + m.skew
```

---

## 3 ★ 自愈请求器设计（核心可复用模板）

把「签名 + 请求 + 失败重注册 + 重试」收进**一个**函数，所有规则只调它：

```js
/* 核心请求器：403 / 空响应 -> 重注册后重试（最多 2 次） */
function RR_get(J,path,query,S,depth){
  depth=depth||0;
  var m=RR_ensure(J,S);
  var usedTok=m.tok;                       // 记住本次用的 token
  var url=RR_HOST+path+(query?('?'+query):'');
  var raw='';
  try{raw=String(J.ajax(url+',{"headers":'+RR_sign_hdr(m,path)+'}')||'');}catch(e){}
  var j={};try{j=JSON.parse(raw);}catch(e){}
  if(depth<2&&(j.code===403||!raw)){
    /* 并发保护：若别的线程已换过 token，直接用它重试，避免互踢活锁 */
    var fresh=RR_load(S);
    if(!(fresh.tok&&fresh.tok!==usedTok))RR_register(J,true,S);
    return RR_get(J,path,query,S,depth+1);
  }
  return raw;
}
```

三个设计要点，缺一不可：

| 要点 | 原因 |
|---|---|
| `depth<2` 限次 | 服务端持续 403（如封号）时不能无限递归 |
| 重试前**重读书源变量**，token 变了就不重注册 | 多线程并发时，别人刚换好新 token，你再注册就会把他顶掉 → 无限互踢 |
| 注册节流 `(now-m.ts)<5` 内不重复注册 | 一次操作内多个字段连续取数时，避免自己顶自己 |

### 3.1 注册节流 + 持久化

```js
function RR_register(J,force,S){
  var m=RR_load(S),now=RR_now();
  if(!force&&m.tok&&(now-m.ts)<5)return m;   // 5 秒内不重复注册
  if(!m.did)m.did=RR_uuid();
  ...
  if(j.code===0&&j.data&&j.data.token){
    m.tok=String(j.data.token);
    m.skew=(Number(j.data.server_time||ts))-RR_now();
    m.ts=RR_now();
    RR_save(m,S);       // 写回书源变量，重启不丢
  }
  return m;
}
```

持久化到 `source.setVariable(JSON.stringify({did,tok,skew,ts}))`。
**不要用 `java.put`**：实测 `java.put` 的值跨 `eval_js` 调用不可见（`java.get` 读回空串），
只有 `source.setVariable` 能跨请求/跨规则/重启持久。

### 3.2 验证清单（改完必须跑这四项）

| 场景 | 预期 |
|---|---|
| 清空书源变量后搜索（冷启动） | 自动注册 → 200 有结果 |
| 手动把变量里的 tok 改成垃圾值 | 403 → 自动重注册 → 200 |
| 同一 did 被外部注册顶掉 | 首次 403 → 自愈 → 200 |
| 把设备时间调快 1 小时 | 仍 200（skew 生效） |

冷启动实测（`source.setVariable('')` 后直接 debug）：

```
[00:01.242] ┌获取书籍列表  └列表大小:20
[00:06.300] ┌获取目录列表  └列表大小:1416
```

---

## 4 ★★ jsLib 作用域盲区（本次第二个大坑）

### 4.1 `java` 在 jsLib 里**根本不存在**

把注册逻辑封进 jsLib 函数 `RR_register(J,S)` 内部写 `java.ajax(...)`：

```js
// jsLib 内
try{raw=String(java.ajax(url+opt)||'');}catch(e){}     // ← 静默失败
```

现象：**注册函数返回成功（不报错），但 token 一直是空串**。
原因：`java` 在 jsLib 编译环境里未定义 → 抛 `ReferenceError` → 被 `catch(e){}` 吞掉 → 函数返回未更新的对象。

对照实测：

```
在 eval_js 顶层：typeof java = object，java.ajax = function   ✅
在 jsLib 函数内：java 未定义（ReferenceError）                 ❌
```

**正解：由规则显式把 `java` 传进去**，jsLib 内只用参数名：

```js
// 规则 @js
RR_get(java, '/v1/search', 'q=...', source, 0)

// jsLib
function RR_get(J,path,query,S,depth){ ... J.ajax(...) ... }
```

★ 这条比「jsLib 里 `java.ajax` 变成 object」更彻底：那条还能调用失败报错，
这条是**连对象都没有**，被 try/catch 一包就变成「一切正常但没有结果」，最难查。

### 4.2 `baseUrl` 等规则上下文变量在 jsLib 里同样不可见

```js
// jsLib 内
function RR_bookId(){
  var mm=String(baseUrl||'').match(/\/book\/([0-9]+)/);   // ReferenceError: baseUrl 未定义
  return mm?mm[1]:'';
}
```

报错指纹：

```
ReferenceError: “baseUrl” 未定义。 (<script-952>#108)
```

**正解：把 baseUrl 当参数传**：

```js
function RR_bookId(u){ var mm=String(u||'').match(/\/book\/([0-9]+)/); return mm?mm[1]:''; }
// 规则：RR_bookId(baseUrl)
```

### 4.3 推论：jsLib 只放「纯计算」

把这条和既有「方法-APP接口jsLib的ajax绑定差异」合并成一条铁律：

> **jsLib 里只能出现 `Packages.*` 与入参。**
> 凡是要用到 `java` / `baseUrl` / `source` / `result` / `key` / `page` 的，
> 一律写成 `function f(J, u, S, ...)` 由规则显式传参。

---

## 5 bookList 上下文没有 `key`

原源搜索规则直接在 `ruleSearch.bookList` 的 `@js:` 里用 `key`：

```
ReferenceError: “key” 未定义。
```

**根因**：内容规则环境（`AnalyzeRule.evalJS`）只注入 `java baseUrl result src book chapter title source cookie cache`，
**没有 `key` / `page`**（见「方法-Legado三个JS环境变量差异与返回值类型铁律」）。

**正解**：`searchUrl` 里已经拼好了关键词，从 `baseUrl` 里抠回来：

```js
var q='',mm=String(baseUrl||'').match(/[?&]q=([^&]*)/);
if(mm)q=mm[1];
var pg='1',mp=String(baseUrl||'').match(/[?&]page=([0-9]+)/);
if(mp)pg=mp[1];
```

这样 `bookList` 在「首请求 403 需要补签名重取」时也能正确重建 URL。

---

## 6 完整落地形态（人人书库API v2）

```
searchUrl : 纯 URL + {"headers":{{RR_headers(java,source,"/v1/search")}}}
             （首次无 token 时 header 插值拿不到 token → 返回 403，
               由 bookList 的 RR_get 补签名重取；第二次起 header 直连）
bookList  : RR_get(java, '/v1/search', 'q=…&page=…', source, 0) → RR_list(raw)
ruleExplore.bookList : 403 时 RR_urlGet(java, baseUrl, source)
ruleBookInfo.init    : RR_get(java, '/v1/book/'+RR_bookId(baseUrl), '', source, 0)
ruleToc.chapterList  : RR_get(..., 'page=N&size=1000', ...)  // 1644 章只需 2 页
ruleContent.content  : RR_get(java, '/v1/book/{id}/chapter/{cid}', '', source, 0)
```

★ 注意 `searchUrl` 的 header 插值（`{{}}` 环境）与规则 `@js`（`evalJS` 环境）是两套绑定：
插值环境里 `java` 可用但**首次执行时 token 尚未就绪**，所以 header 会带空 `X-Dev-Token`。
不要指望在插值里完成「注册」——它只做一次表达式求值，没有重试机会。
**把重试能力全部交给 bookList 的 `RR_get`。**

---

## 7 排查清单（下次遇到「设备未授权」按序执行）

1. `get_http_logs` 看真实响应体，确认是 `设备未授权`（403）还是 `请求过期`（403）——**两者文案不同，根因不同**；
2. 手动跑一次 register，看 `expire` 与 `server_time`；
3. **用同一 did 连续注册 3 次，逐个验证历史 token** → 若旧 token 变 403，即确认「顶替型」；
4. 用 `X-Ts = now ± 700` 打两次，确认时钟窗口边界；
5. 检查是否把 `java.ajax` 写进了 jsLib（应全部改为入参 `J`）；
6. 检查是否有规则在 jsLib 里直接引用 `baseUrl`（应传参）；
7. 检查 `bookList` 是否用了 `key`（应改为从 `baseUrl` 抠）；
8. 改完后按 §3.2 四项验证清单逐项跑，**冷启动那项一定要做**（清空变量后 debug）。

---

## 8 已知边界

- 服务端若对 did 做黑名单（而非仅覆盖 token），自愈会无限 403 → 需要换 did。本源做法：`RR_register` 失败时保持原 did，不自动换（避免把正常设备号刷成黑名单），由用户在登录面板手动重置；
  > ⚠️ **261218 修正**：本节旧结论已被实测推翻。服务端对新 did 存在**随机授权配额**（通过率约 12%），
  > 因此「同 did 重注册」只对 `请求过期` 有效，对 `设备未授权` **无效**（连续 4 次仍 403）。
  > 正确做法是**换新 did 轮换 + 每轮实测**，详见
  > [方法-did白名单型设备未授权与种子恢复.md](方法-did白名单型设备未授权与种子恢复.md)。
  > 实测也未发现「换 did 会被拉黑」——注册上百个 did 均无封禁，只有未授权的自然失败。
- VIP 章节（`is_vip=1`）正文可能返回空 `content`，源内已做兜底提示文案，不要误判为规则错；
- 搜索单字（如「斗」）服务端返回 `total=0`，2 字起才正常，属于站点行为，不要改规则。

---

## 9 ★★★ 源码级结论：`source.setVariable` 不随书源导出（多用户不会互相顶号）

> 261214 追加。用户提问「很多人用这个源会不会互相顶号」，源码查证后给出确定答案。
> 依据：LegadoTeam/legado 官方源码 `BookSource.kt`、`BaseSource.kt`、`CacheManager.kt`。

### 9.1 结论速查

| 问题 | 答案 | 依据 |
|---|---|---|
| 多人导入同一书源，会共用同一个 did 吗？ | **不会**，各自独立随机生成 | 见 9.2 |
| 会不会把别人顶下线？ | **正常不会** | 见 9.2 |
| 什么情况会？ | 恢复**同一份备份**、或手动抄 variable 给别人 | 见 9.4 |
| 过期/被顶掉会自动痊愈吗？ | **会**，403 自愈重注册 | §3 |

### 9.2 源码证据链（三处，缺一不可）

**证据① `BookSource` 数据类里没有 `variable` 字段**

```kotlin
// app/src/main/java/io/legado/app/data/entities/BookSource.kt
data class BookSource(
    @PrimaryKey var bookSourceUrl: String = "",
    var bookSourceName: String = "",
    ...
    // 自定义变量说明  ← 注意：只有「说明文本」，没有变量本体
    var variableComment: String? = null,
    ...
) : Parcelable, BaseSource
```

整个 357 行的 `BookSource.kt` 里，`variable` 只以 `variableComment` 出现，**不存在 `var variable: String?`**。

**证据② `setVariable` 写的是本地缓存，不是实体字段**

```kotlin
// app/src/main/java/io/legado/app/data/entities/BaseSource.kt
fun setVariable(variable: String?) {
    if (variable != null) {
        CacheManager.put("sourceVariable_${getKey()}", variable)
    } else {
        CacheManager.delete("sourceVariable_${getKey()}")
    }
}

@JavascriptInterface
fun getVariable(): String {
    return CacheManager.get("sourceVariable_${getKey()}") ?: ""
}
```

**证据③ `CacheManager` 落的是本机 Room 数据库**

```kotlin
// app/src/main/java/io/legado/app/help/CacheManager.kt
fun put(key: String, value: Any, saveTime: Int = 0) {
    ...
    val cache = Cache(key, valueStr, deadline)
    appDb.cacheDao.insert(cache)   // ← 本机 DB 的 cache 表
    ...
}
```

### 9.3 为什么这就证明「不跨用户」

导出书源走的是：

```kotlin
// BookSourceImport.kt
val originalJson = GSON.toJson(source)   // 只序列化 BookSource 实体
```

`GSON.toJson(BookSource)` 只能序列化 `BookSource` 数据类的成员属性。
`variable` 不在其中（证据①），它存在 `cache` 表里（证据②③）。

⇒ **导出 JSON 里没有 did/token。别人导入后 `rr_did` 为空 → 首次使用各自 `RR_uuid()` 随机生成 → did 天然隔离。**

★ 顺带纠正一个常见误解：
`get_source`（MCP）返回的 JSON 里确实看不到 `variable`，但这**不能**作为判据——
`get_source` 返回的是书源规则字段，本来就不含缓存。
真正的判据是**数据类里有没有该字段**，必须查源码。

### 9.4 唯一会互踢的真实场景

| 场景 | 是否互踢 | 说明 |
|---|---|---|
| 两人各自导入书源 | ❌ 不会 | did 各自随机 |
| 同一人两台设备各自导入 | ❌ 不会 | 同上 |
| 同一人两台设备**恢复同一备份文件** | ⚠️ **会** | 备份含 cache 表，did 跟过去，两台设备抢同一个 did |
| 有人把「书源变量」内容抄给别人 | ⚠️ 会 | 需刻意操作，且该值不在导出 JSON 里 |
| 同一设备内多线程并发 | ❌ 不会（最终一致） | 见 §3 并发保护 |

★ 备份恢复是**唯一实际会踩到的场景**。如果用户抱怨「换了新手机后频繁设备未授权」，
优先怀疑「用了旧手机的备份恢复」，处置：清空书源变量让 did 重新随机（见 9.5）。

### 9.5 给用户的处置入口（建议写进书源注释）

```js
// 清空设备身份，重新随机 did（解决「恢复旧备份导致互踢」）
source.setVariable('');
```

或书源登录面板加一个「重置设备身份」按钮：

```js
function RR_reset(jv){
  source.setVariable('');
  jv.toast('设备身份已重置，下次请求将自动重新注册');
  jv.reLoginView(false);
}
```

### 9.6 排查顺序修正

原 §7 第 8 步之后补充：

9. 若用户报「多人使用互相顶号」→ **先按 §9 查是不是备份恢复**，不要急着改规则；
   源码级结论是「正常多用户不互踢」，改规则解决不了备份恢复问题，只能清变量。

### 9.7 一句话总结

> **`source.setVariable` 是「本机缓存」，不是「书源字段」——
> 它跟着设备走，不跟着书源 JSON 走。
> 所以多人共用一个书源是安全的；只有「共用备份」才会共用 did。**

---

## 10 ★★★ 261218 追加：同 did 重注册救不了「设备未授权」，必须换 did

> 本节是 §8「保持原 did，不自动换」的**正式修正**，实测数据见
> [方法-did白名单型设备未授权与种子恢复.md](方法-did白名单型设备未授权与种子恢复.md)。

### 10.1 一句话

`/device/register` 返回 `code=0` + token **不代表已授权**。
服务端对新 did 的授权是**随机配额**（实测通过率约 12%），
未授权 did 无论重注册多少次都是 `403 设备未授权`。

### 10.2 三种 403 的正确处置（照抄即可）

| 服务端 msg | 根因 | 正确处置 |
|---|---|---|
| `非法请求` | 请求头里 `X-Dev-Token` 为空 | 空 token 绝不发请求；查注册是否真成功 |
| `请求过期` | `X-Ts` 偏离 >±600s | **同 did 重注册**即可校正时钟偏移 |
| `设备未授权` | 该 did 未进授权名单 / 被顶 | **换新 did 轮换**，同 did 重注册无效 |

### 10.3 为什么必须「注册后实测」

```js
function RR_try(J,S){
  var nm={did:RR_uuid(),tok:'',skew:0,ts:0};
  if(!RR_regOnce(J,nm,S))return {did:'',tok:'',skew:0,ts:0};
  var j=RR_json(RR_req(J,nm,'/v1/categories','',S));   // ← 实测，不能省
  if(Number(j.code)===0){RR_save(nm,S);return nm;}
  return {did:'',tok:'',skew:0,ts:0};
}
```

不实测的后果：把未授权 did 写进变量 → 之后每次请求都 403 →
用户看到「重置了还是坏的」（本次故障的直接原因）。

### 10.4 两个新踩到的实现坑

1. **函数返回值类型必须恒定**：`RR_try` 失败时 `return null`，
   调用方 `if(!m.tok)` 直接崩 `TypeError: 无法读取 null 的属性 "tok"`。
   ⇒ 一律返回带空字段的对象，调用方写 `if(!m||!m.tok)`。
2. **禁止嵌套双循环**：`RR_ensure` 内循环 4 次 + `RR_get` 外循环 12 次
   ⇒ 实际注册 48 次，冷启动卡 30 秒+ 且触发风控。
   ⇒ 改为**单一循环 + 单一计数器**（合计 14 轮）。

### 10.5 定稿实测（清空变量冷启动）

| 轮次 | 结果 | 耗时 |
|---|---|---|
| 1 | OK | 2.2s |
| 2 | OK | 15.0s |
| 3 | OK | 9.0s |
| 4 | OK | 14.3s |

最差 15 秒，全部成功；对比旧写法要么卡死要么持续 403。
