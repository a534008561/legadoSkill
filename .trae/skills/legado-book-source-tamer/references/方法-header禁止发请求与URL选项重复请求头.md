---
title: 方法-header禁止发请求与URL选项重复请求头
date: 2026-12-04
source: 越南·Dịch Tiếng Hoa(dichtienghoa.net) v6 修复「过人机验证后发现列表仍空」
tags: [header递归, RhinoRecursionError, addHeader追加, 重复User-Agent, CF挑战, exploreKinds缓存, {{}}限制, jsLib作用域]
---

# header 里禁止发请求 + URL 选项重复请求头会触发 CF 挑战

> 261204 实锤。同一次修复里连中三条源码级陷阱，全部有对照实验。
> 症状起点：**用户已经过了人机验证，但发现页列表仍然空**。

## 一、三条铁律速查

| # | 铁律 | 踩中后的现象 |
|---|---|---|
| A | **`header` 里绝对不能发网络请求**（`java.ajax`/`java.get`/`java.post` 都不行） | `RhinoRecursionError: Maximum recursion depth exceeded`，整个规则崩 |
| B | **jsLib 共享作用域里 `java.ajax` 静默失败**；`{{...}}` 内联环境看不到 jsLib 变量 | jsLib 里封装的网络函数恒返回空串（0ms，异常被 catch 吞） |
| C | **URL 选项的 `headers` 走 `addHeader`「追加」**，与 `source.header` 同名键 → 重复请求头 | Cloudflare 对**重复 User-Agent** 一律返回挑战页，接口 403 |

## 二、铁律 A：header 递归

### 源码链路

`AnalyzeUrl` 构造时：

```kotlin
init {
    (headerMapF ?: runScriptWithContext(coroutineContext) {
        source?.getHeaderMap(hasLoginHeader && isLoginHeaderSite(mUrl))
    })?.let { headerMap.putAll(it) }
    initUrl()
    ...
}
```

`getHeaderMap()` 执行 `header` 字段的 JS。若 header 里调 `java.ajax(url)`，`java.ajax` 会 `new AnalyzeUrl(url, ...)` → 又执行 `getHeaderMap()` → 又 `java.ajax` → **无限递归**。

真机日志：

```
com.script.rhino.RhinoRecursionError: Maximum recursion depth exceeded.
  at BookSource.getHeaderMap(...)
  at AnalyzeUrl.<init>(...)
  at BookSource.ajax(...)
  at BookSource.getHeaderMap(...)      ← 循环
  at AnalyzeUrl.<init>(...)
  at BookSource.ajax(...)
  ... (重复 5+ 层)
```

### 正解

- `header` 只做**本地读取**：`java.getCookie(...)`、`source.get(...)`、纯字符串拼接。
- 需要「解析 IP / 种 Cookie / 换 token」这类网络动作，**放到 `@js` 规则里**（`searchUrl`、`exploreUrl`、`ruleBookInfo.init`、`ruleToc.chapterList`、`ruleContent.content`），那里 `java.ajax` 是安全的。

```js
// header：纯本地，只读 Cookie
<js>(function(){
  var h={'User-Agent':'…','Accept-Language':'…'};
  try{ var tk=String(java.getCookie('https://x.com/','_csrfToken')||''); if(tk) h['x-csrf-token']=tk; }catch(e){}
  return JSON.stringify(h);
})()</js>
```

## 三、铁律 C：重复请求头（本次最隐蔽的坑）

### 现象

同一 URL、同一 Cookie、同一 token，HTTP 日志里**两次请求的 `User-Agent` 字面完全相同**，却一次 200、一次 403 challenge。交替 5 次、再各连续 10 次，结果完全可复现：

| 请求头组合 | 10 次结果 |
|---|---|
| 只带 `x-csrf-token` + `Referer`（UA 来自 `source.header`） | `OOOOOOOOOO` 10/10 通过 |
| 额外在 **URL 选项** 里再写一遍 `User-Agent` | `CCCCCCCCCC` 0/10 通过 |

### 根因

`ok.kt`：

```kotlin
fun Request.Builder.addHeaders(headers: Map<String, String>) {
    headers.forEach { addHeader(it.key, it.value) }   // ← addHeader 是「追加」
}
```

而 `AnalyzeUrl.analyzeUrl()` 把 URL 选项的 headers 直接塞进同一个 `headerMap`：

```kotlin
option.getHeaderMap()?.forEach { entry -> headerMap[entry.key.toString()] = entry.value.toString() }
```

`headerMap` 先由 `getHeaderMap()` 填好（含 UA），URL 选项又覆盖/追加同名键 → `addHeader` 追加 → **实际发出两个 `User-Agent` 头**。HTTP 日志只展示一个（去重显示），所以肉眼看不出来。

Cloudflare 对重复 `User-Agent` 直接判挑战（`cf-mitigated: challenge`），即使 `cf_clearance` 有效。

### 正解

- **凭证类头只写 `source.header`**：`User-Agent`、`Accept-Language`、`Origin`、`Referer`、`x-csrf-token`、`Cookie`。
- **URL 选项的 `headers` 只写 `source.header` 里没有的键**，通常就一个 `Accept: application/json`。

```js
// ✅ 正确
var O={timeout:25000,headers:{'Accept':'application/json'}};
if(ip) O.dnsIp=ip;

// ❌ 错误：UA / Accept-Language / Origin / Referer 与 source.header 重复
var O={headers:{'User-Agent':UA,'Accept-Language':LANG,'Origin':H,'Referer':H+'/'}};
```

### 对照实验方法（可复用）

在 `eval_js` 里对同一 URL 连续打 N 次，统计 `O/C/S`（200/CF/CSRF）：

```js
function run(hd,n,k){ k=k||10; var res='';
  for(var i=0;i<k;i++){
    var r=String(java.ajax(p+','+JSON.stringify({headers:hd,timeout:20000,dnsIp:ip}),25000)||'');
    res += r.indexOf('"data"')>=0?'O':(r.indexOf('Just a moment')>=0?'C':(r.indexOf('Invalid CSRF')>=0?'S':'?'));
  }
  out[n]=res;
}
```

必须做**交替对照**（A/B/A/B/A）而不是顺序测，否则会被 CF 的短时状态污染误判。

## 四、铁律 B：jsLib 的 ajax 与 `{{}}` 的隔离

（详见 `方法-APP接口jsLib的ajax绑定差异与诊断桩零转义纪律.md`，本次补充两点）

### B1. jsLib 里 `java.ajax` 静默失败

```js
// jsLib
function DTH_doh(){ return java.ajax('https://dns.alidns.com/…'); }
```

`DTH_doh()` 在 `@js` 规则里调用 → 返回 `''`，耗时 **0~6ms**，无异常（被 `catch(e){}` 吞）。同样的代码内联在规则里 → 正常返回 268 字节。

⇒ 网络函数不要封进 jsLib，内联写在规则里；jsLib 只放纯计算（`JSON.parse`、字符串、`Packages.java.*`）。

### B2. `{{...}}` 内联环境看不到 jsLib

```js
// ❌ ReferenceError: DTH_IPX 未定义
dnsIp: "{{DTH_IPX()}}"
```

`{{...}}` 由 `AnalyzeUrl.replaceKeyPageJs()` 用 `RuleAnalyzer.innerRule("{","}")` 切出后调 `AnalyzeUrl.evalJS(...)`，其 bindings 只有 `java/baseUrl/cookie/cache/page/key/book/source/result/infoMap`，**没有 jsLib 的 shared scope**。

### B3. `{{...}}` 里不能有引号和连续右花括号

| 写法 | 结果 |
|---|---|
| `{{(function(){var s='a';return s})()}}` | ❌ JSON 转义成 `\"` → Rhino「不允许的字符：“\”」 |
| `{{(function(){if(x){return 1}return 2})()}}` | ❌ 内层 `}}` 被 `innerRule` 提前截断 → 「复合语句中缺少 }」 |

⇒ `{{}}` 里只写**无引号、无嵌套块**的单表达式，例如 `{{page}}`、`{{key}}`；复杂逻辑一律用 `@js:` 拼串（`'…dnsIp='+ip+'…'`）。

## 五、发现页列表「过盾后仍空」的真根因

`BookSourceExtensions.exploreKinds()`：

```kotlin
val exploreKindsKey = MD5Utils.md5Encode(bookSourceUrl + exploreUrl)
exploreKindsMap[exploreKindsKey]?.let { return it }        // 内存缓存
...
exploreUrl.startsWith("@js:", true) -> {
    aCache.getAsString(exploreKindsKey)?.takeIf { it.isNotBlank() } ?: run { evalJS(...) }
        .also { aCache.put(exploreKindsKey, it) }          // 磁盘缓存，永久
}
```

**整串 `@js` 的 exploreUrl 会被永久缓存**，key 只由「字段文本」决定。旧源把 token 和 IP **固化进返回值**：

```js
// 旧写法：@js 求值一次，把当时的 token / IP 写死进 14 个分类 URL
function u(q){ return HOST+'/api/…'+'&page={{page}},'+optStr; }  // optStr 里含 x-csrf-token + dnsIp
```

首次求值发生在**过盾之前**（token 为空 / IP 未解析）→ 这份「无凭证 URL」被永久缓存 → 过盾后也不重算 → 14 个分类全部 403，列表永远空。搜索能通，因为 `searchUrl` 每次搜索都重新求值。

### 正解（两条同时做）

1. **把可变凭证移出缓存范围**：exploreUrl 的 `@js` 只做「拼 URL」，token/IP 由 `source.header`（每次请求实时执行）与 URL 选项的 `dnsIp` 提供；分类 URL 里不带凭证字面量。
2. **过盾成功后主动清缓存**：

```js
function DTH_REFRESH(){
  try{ source.put('dthIp',''); }catch(e){}
  try{ java.refreshExplore(); }catch(e){}   // ← 清 exploreKinds 的 ACache
  return 'ok';
}
```

`java.refreshExplore()` → `BaseSource.refreshExplore()` → `clearExploreKindsCache()`，会把 `aCache` 与内存 map 一起删掉。

### 自查清单

1. `eval(source.getExploreUrl())`，检查返回的每个 URL 里**有没有 token / IP / 时间戳字面量**；有就是隐患。
2. 过盾后 `check_source` 若仍显示发现页 0 条，先调 `java.refreshExplore()` 再试；变正常即坐实缓存问题。
3. 搜索能通但发现页不通 ⇒ 优先怀疑 exploreKinds 缓存（两者求值时机不同）。

## 六、本次最终架构（dichtienghoa v6）

```
header          纯本地：UA / Accept-Language / Origin / Referer / x-csrf-token(读Cookie)
jsLib           纯计算：DTH_PARSE_DOH / DTH_IP_CACHE / DTH_IP_SAVE / DTH_TK / DTH_ISCF / DTH_REFRESH
exploreUrl      @js：解析 dnsIp(带缓存) → 预热 token → 拼 14 个分类 URL（URL 选项只含 Accept+dnsIp）
searchUrl       @js：同上，拼 1 条搜索 URL
ruleBookInfo.init / ruleToc.chapterList / ruleContent.content
                @js：内联 dthIps()/api()，URL 选项只含 Accept+dnsIp
```

实测：发现页 20 本 1.6s、搜索 20 本 10s、详情 3.4s、目录 1210 章 8s、正文 3s、`check_source` 通过。
