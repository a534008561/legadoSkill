# 方法：发现页分类缓存陷阱、列表补中文名、jsLib 作用域失效

> 来源：261204 对 `越南·Dịch Tiếng Hoa`（dichtienghoa.net）做全量体检时源码级定位。
> 这些结论与站点无关，凡「发现页分类 URL 需要动态凭证」「列表接口不返回中文名」「jsLib 里读写状态」的书源都适用。

---

## 一、exploreKinds 缓存：exploreUrl 的结果会被永久固化

### 现象
- 发现页分类点进去全部超时 15s，或全部返回「未获取到书籍」。
- 用户「已经过了人机验证」也不恢复，重启 App 也不恢复。
- 只有改 exploreUrl 的文本内容（哪怕加一个空格）才会变。

### 源码
`io.legado.app.help.source.BookSourceExtensions`

```kotlin
private val exploreKindsMap by lazy { ConcurrentHashMap<String, List<ExploreKind>>() }

suspend fun BookSource.exploreKinds(): List<ExploreKind> {
    val exploreKindsKey = getExploreKindsKey()          // md5(bookSourceUrl + exploreUrl)
    exploreKindsMap[exploreKindsKey]?.let { return it } // 内存命中直接返回
    ...
    aCache.getAsString(exploreKindsKey)?.takeIf { it.isNotBlank() } ?: run {
        ...  // 求值 exploreUrl，结果写 aCache
    }
}
```

**key = `MD5Utils.md5Encode(bookSourceUrl + exploreUrl)`，永久缓存（内存 map + ACache）。**

### LT 与 E 版的差异（关键）
| 能力 | LT(gedoor/LegadoTeam) | E(Luoyacheng/legado-E) |
|---|---|---|
| `java.refreshExplore()` | **只 `postEvent` 通知界面重载**，不清缓存 | 调 `clearExploreKindsCache()` |
| `clearExploreKindsCache()` | **不存在**（`typeof === 'undefined'`） | 存在 |

实测：`eval_js` 里 `typeof java.clearExploreKindsCache` → `undefined`（LT）。

### 铁律
**exploreUrl 的返回值里绝对不能固化任何会过期的东西**：`dnsIp` / CSRF token / 时间戳 / 当前线路域名。

否则一旦变化：
- 29 个分类集体超时（IP 失效）或集体 403（token 失效）
- 用户无法自救（点「过盾」也不会清缓存，因为 LT 的 refreshExplore 不清）
- 只有改 exploreUrl 文本或清 App 数据才能恢复

### 正解：双层结构

```
exploreUrl  →  只输出「纯净 URL」（无 URL 选项、无 dnsIp）
                    ↓
ruleExplore.bookList  →  判据不满足时，用实时值重放同一 URL（自愈）
```

判据与重放代码（实测可用）：

```js
// result 不是有效 JSON，或 baseUrl 里没有 dnsIp ⇒ 需要自愈
var needFix = (!o || !o.data) || String(baseUrl||'').indexOf('dnsIp') < 0;
if (needFix) {
  // 1) 取实时 IP（源变量缓存 30 分钟，未命中则 DoH 解析）
  var _ip = ''; /* ... */
  // 2) 截掉 baseUrl 里旧的 URL 选项
  var _bu = String(baseUrl||''), _ci = _bu.indexOf(',{');
  if (_ci > 0) _bu = _bu.substring(0, _ci);
  // 3) 用实时 IP 重放
  var _opt = {timeout:25000, headers:{'Accept':'application/json'}, dnsIp:_ip};
  var _r = String(java.ajax(_bu + ',' + JSON.stringify(_opt), 30000) || '');
  var _o2 = null; try{ _o2 = JSON.parse(_r); }catch(e){ _o2 = null; }
  if (_o2 && _o2.data) { o = _o2; raw = _r; }
}
```

### 配套实测：CF 挑战页是 200，不是 403
```
GET https://site/api/models/story?...（不带 dnsIp）
→ 200, 5944 bytes, <title>Just a moment...</title>
```
所以「`result` 不是有效 JSON」这个判据**天然成立**，不需要判状态码。

### 第二个坑：首次求值失败会永久缓存退化结果
如果分类写成「动态拉 `/api/models/category`，拉不到就退回 8 个手写分类」，而首次求值正好断网 → 那 8 个分类被永久缓存，站点以后补的分类永远不出现。

⇒ 正解：**硬编码完整基线 + 动态拉取合并**（不是「拉不到就用少量兜底」）。

```js
var BASE = [['Huyền huyễn','玄幻'], /* ... 完整 24 类 ... */];
var pairs = [], seen = {};
for (var b=0; b<BASE.length; b++) { seen[BASE[b][0]] = 1; pairs.push(BASE[b]); }
if (ip) {  // 只在有 IP 时尝试动态拉取
  try {
    var co = JSON.parse(String(java.ajax('/api/models/category?page=1&pageSize=100,'+OS)||''));
    for (...) { if (!seen[nm]) { seen[nm]=1; pairs.push([nm, zh]); } }  // 只补新增
  } catch(e) {}
}
```

实测：`GET /api/models/category` 不带 pageSize 只返 20 条，带 `pageSize=100` 返 27 条（含 3 条 `__hidden__` 需过滤）⇒ 基线 24 + 新增 5 = 29 个分类项（6 榜单 + 23 分类）。

---

## 二、列表接口不返回中文名：用 ajaxAll 并发补查

### 现象
搜索/发现列表里书名全是外文（越南文/英文），进详情页才变中文。

### 根因
列表接口 `/api/models/story?q=` 与 `?sort=` **只返回 `title`，不返回 `titleChinese`**；只有详情接口 `/api/models/story/{id}` 才有。

试过全部无效的参数（实测 9 种）：
```
select=id,title,titleChinese   → 无效
fields=id,title,titleChinese   → 无效
with=titleChinese              → 无效
include=titleChinese           → 无效
detail=1 / full=1 / verbose=1  → 无效
expand=1 / raw=1 / all=1       → 无效
lang=zh / X-Language: zh       → 无效
ids=664,689 / ids[]=664        → 返回全站 49 条（不是过滤）
POST /api/models/story {ids}   → 403 "Forbidden: Not enough permission"
```

### 正解：bookList 里对「不含中文」的条目批量补查

```js
// 1) 先读缓存（7 天）
var need = [], idxs = [];
for (var j=0; j<items.length; j++) {
  if (/[\u4e00-\u9fff]/.test(items[j].name)) continue;   // 已含中文，跳过
  var hit = '';
  try { hit = String(cache.get('dthN_' + items[j].id) || ''); } catch(e) { hit = ''; }
  if (hit) { items[j].name = hit; continue; }
  need.push(items[j].id); idxs.push(j);
}

// 2) 并发补查（★必须传 JS 数组，不能传 ArrayList）
if (need.length) {
  var urls = [];
  for (var k=0; k<need.length; k++) urls.push(HOST + '/api/models/story/' + need[k] + ',' + OS);
  var res = null;
  try { res = java.ajaxAll(urls, true); } catch(e) { res = null; }   // true = skipRateLimit
  if (res && res.length === need.length) {
    for (var m=0; m<res.length; m++) {
      var d = null;
      try { d = JSON.parse(String(res[m].body() || '')); } catch(e) { d = null; }
      if (d && d.id) {
        var zi = String(d.titleChinese || '').replace(/^\s+|\s+$/g, '');
        if (zi) {
          items[idxs[m]].name = zi;
          try { cache.put('dthN_' + String(d.id), zi, 604800); } catch(e) {}   // 7 天
        }
      }
    }
  }
}
```

### 实测性能
| 场景 | 耗时 |
|---|---|
| 串行 20 本（for + java.ajax） | 28.2s |
| `java.ajaxAll(urls)` 默认（受 concurrentRate 限速） | 23.8s |
| `java.ajaxAll(urls, true)` | 7.2s |
| 二次进列表（全命中缓存） | 0.5s |

### ajaxAll 签名铁律（实测）
| 传参 | 结果 |
|---|---|
| JS 数组 `['u1','u2']` | ✅ 返回 `[object JavaArray]`，`res.length` 可用，`res[i].body()` 取文本 |
| `new Packages.java.util.ArrayList()` | ❌ `InternalError: 找不到方法 “BookSource.ajaxAll(java.util.ArrayList)”` |
| 字符串拼接 `'u1\n u2'` / `'u1&&u2'` | ❌ 找不到 `ajaxAll(ConsString)` |
| 第二参 `true` | ✅ 仅 JS 数组形态可用（skipRateLimit） |

源码：`JsExtensions.ajaxAll(urlList: Array<String>)` / `ajaxAll(urlList: Array<String>, skipRateLimit: Boolean)`。

---

## 三、jsLib 共享作用域：`source.get/put` 同样失效

此前只记了「jsLib 里 `java.ajax` 静默失败」，261204 补全：

### 诊断桩实测
```js
// jsLib 里
function LIB_READ(){ try { return String(source.get('k') || ''); } catch(e) { return 'ERR'; } }
```
```js
// @js 规则里对照
var libRead = LIB_READ();                       // → ""（空！）
var topRead = String(source.get('k') || '');     // → "104.21.91.188,172.67.177.214"（正常）
```

### 铁律
**jsLib 只能放纯函数**：
- 字符串处理、正则、JSON 解析
- 常量表（HOST / DoH 地址 / 图标映射）

**必须内联在 `@js` 规则里**：
- `source.get` / `source.put`
- `java.ajax` / `java.ajaxAll`
- `baseUrl` 依赖
- `cache` 读写

或者作为**参数**传入 jsLib 函数（`DTH_PARSE_DOH(text)` 这种纯计算是安全的）。

### 副作用表现
把「IP/线路缓存」写进 jsLib → 缓存永不命中 → 每次都要重新 DoH 解析 → 耗时固定偏高但功能看着正常，极难发现。判据：**首次和第二次耗时一样**就是没命中缓存。

---

## 四、`cache` 绑定：只有 put/get/delete

`AnalyzeRule.evalJS` 的 bindings 里 `bindings["cache"] = CacheManager`。

实测可用/不可用：

| 调用 | 结果 |
|---|---|
| `cache.put(k, v)` | ✅ |
| `cache.put(k, v, 秒)` | ✅ 三参带 TTL |
| `cache.get(k)` | ✅ |
| `cache.delete(k)` | ✅ |
| `cache.putString` / `cache.getString` / `cache.remove` | ❌ TypeError 找不到函数 |

容量实测：30 个 8KB 值写入 129ms、读回 30ms，放列表级缓存（20 本中文名）绰绰有余。

---

## 五、检查清单

做「发现页 + 列表」类书源时逐条核对：

- [ ] exploreUrl 的返回值里**没有** dnsIp / token / 时间戳 / 线路域名
- [ ] 分类是「完整硬编码基线 + 动态拉取合并」，不是「拉不到就少量兜底」
- [ ] bookList 有自愈分支：`result` 无效时用实时凭证重放 `baseUrl`
- [ ] 列表接口不返回中文名时，bookList 用 `java.ajaxAll(JS数组, true)` 并发补查
- [ ] 中文名写 `cache.put(k, v, 604800)` 缓存，二次进列表 0 耗时
- [ ] jsLib 里没有 `source.` / `java.ajax` / `cache.` / `baseUrl`
- [ ] 全部分类逐个实测首屏条数（不是只测第一个）

---

## 六、★最关键：`{{}}` 让动态凭证「每次请求时才求值」

### 踩坑经过（务必读）

第一版处理「exploreKinds 永久缓存」这个坑时，我的做法是：**把 dnsIp 从分类 URL 里彻底去掉**，改由 `ruleExplore.bookList` 在结果无效时用实时 IP 重放（自愈）。

功能是能用的，但用户反馈：**「第一次使用时已经过了盾，但是搜索和打开发现列表还是会有那个 just a moment，也就是弹出人机验证。那个要重复好几次才能使用。」**

原因很直白：裸 URL 先请求一次 → CF 按 TLS 指纹必然拦截 → 弹验证页；等自愈分支重放才成功。所以**每次进发现页/搜索都要先失败一次**。

### 正解：`{{}}` 是每次构造请求时才求值的

源码 `AnalyzeUrl.replaceKeyPageJs()`：

```kotlin
private fun replaceKeyPageJs() {
    if (ruleUrl.contains("{{") && ruleUrl.contains("}}")) {
        val analyze = RuleAnalyzer(ruleUrl)
        val url = analyze.innerRule("{{", "}}") {
            val jsEval = evalJS(it) ?: ""     // ← 每次构造 AnalyzeUrl 都重新求值
            ...
        }
        if (url.isNotEmpty()) ruleUrl = url
    }
    page?.let { ... }                          // {{page}} 也是这里替换
}
```

`AnalyzeUrl.evalJS` 的 bindings（**有 `source`**）：

```kotlin
bindings["java"] = this
bindings["baseUrl"] = baseUrl
bindings["cookie"] = CookieStore
bindings["cache"] = CacheManager
bindings["page"] = page
bindings["key"] = key
bindings["source"] = source        // ← 关键：{{}} 里能用 source.get
bindings["result"] = result
bindings["infoMap"] = infoMap
```

⇒ 把凭证写成 `{{source.get('xxx')}}` 放进 URL 选项，**缓存里存的是字面量，每次请求才求值**。

### 落地写法

```js
// exploreUrl / searchUrl 的 @js 里
var IPX="{{source.get('dthIpRaw')}}";          // 单引号！双引号会被转义成 \" 报错
// ...保证 dthIpRaw 存在且新鲜...
var OPT=',{"timeout":25000,"headers":{"Accept":"application/json"},"dnsIp":"'+IPX+'"}';
return DTH_HOST+'/api/models/story?q={{key}}&page={{page}}&pageSize=20'+OPT;
```

缓存的分类 URL 长这样（`{{}}` 原样保留）：

```
https://site/api/models/story?sort=likes:desc&page={{page}}&pageSize=20,
{"timeout":25000,"headers":{"Accept":"application/json"},"dnsIp":"{{source.get('dthIpRaw')}}"}
```

每次请求时的实际 URL（日志实锤）：

```
...&page=1&pageSize=20,{...,"dnsIp":"172.67.177.214,104.21.91.188"}
```

### 配套四件事（缺一不可）

| # | 要点 | 不做的后果 |
|---|---|---|
| 1 | 另存**纯 IP 串**变量（如 `dthIpRaw`），供 `{{}}` 单表达式直取 | 要写 `JSON.parse(source.get('dthIp')).ip`，`{{}}` 里太脆 |
| 2 | 规则里保留「该变量为空 → 同步 DoH 解析并写入」的兜底 | 全新安装首次求值时 `{{}}` 求值成空串 |
| 3 | 给 IP 加 TTL（如 30 分钟），过期重解析并**同步刷新该变量** | IP 换了还在用旧的 → 15s 超时 |
| 4 | DoH 全失败时用**硬编码 IP 兜底** | `dnsIp:""` 被 `setDnsIp` 归一成 null → 退回 OkHttp → 必被 CF 拦 |

第 4 条源码依据：

```kotlin
fun setDnsIp(value: String?) {
    dnsIp = if (value.isNullOrBlank()) null else value.trim()   // ← 空串 = null
}
```

### 验证方法

```js
// 1) 清空 IP 缓存，模拟全新安装
source.put('dthIpRaw',''); source.put('dthIp','');

// 2) 求值 exploreUrl，确认它自动补齐
JSON.parse(eval(source.exploreUrl.replace(/^@js:/,'')));   // 应返回分类数组
source.get('dthIpRaw');                                     // 应已有 IP

// 3) debug_source 走一次发现页/搜索，看日志里的 dnsIp 是否被替换成真实 IP
//    且「≡获取成功」后没有出现挑战页
```

### 一句话总结

> **凭证要「晚绑定」不要「早移除」。** `exploreKinds` 缓存的是 exploreUrl 的**求值结果**，而 `{{}}` 在**每次请求**才求值 —— 把凭证放进 `{{}}` 就同时拿到了「不固化」和「首次即生效」。
