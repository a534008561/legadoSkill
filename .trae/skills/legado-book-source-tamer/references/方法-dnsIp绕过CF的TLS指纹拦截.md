# 方法：`dnsIp`(resolveIp) 让请求走 Cronet，绕过 Cloudflare 的 TLS 指纹拦截

> 沉淀日期：2026-12-03　｜　来源：dichtienghoa.net（越南中文小说站，Nuxt3 + CF Bot 管理）
> 关联：[方法-Nuxt3_devalue解析与CF移动UA绑定](方法-Nuxt3_devalue解析与CF移动UA绑定.md)、[方法-URL模板与DNS选线](方法-URL模板与DNS选线.md)、[方法-CF盾双版本行为差异与书源运行时自适应](方法-CF盾双版本行为差异与书源运行时自适应.md)

---

## 一、问题：CF 按 TLS 指纹拦 OkHttp，UA 对齐无效

站点升级 Cloudflare Bot 管理后，OkHttp 一律只回 5.5KB 挑战页：

```
<title>Just a moment...</title>
```

对照实验（同一出口 IP、同一时刻、同一 URL）：

| 尝试 | 结果 |
|---|---|
| 默认请求 | 5.5KB `Just a moment`（1.2s） |
| 补全 Android Chrome UA | 5.5KB 挑战（0.8s） |
| 再补 `sec-ch-ua*` / `Sec-Fetch-*` / `Accept` 全套 | 5.5KB 挑战（0.6s） |
| 已持有合法 `cf_clearance`（448B） | 仍 5.5KB 挑战 |
| 显式把 `cf_clearance` 写进请求头 | 仍 5.5KB 挑战 |
| **`java.ajax(url, {"webView":true})`** | ✅ 552KB 真页（4.4s） |

结论：**不是 UA、不是 Cookie，是 TLS/HTTP2 指纹**。`cf_clearance` 本身与该 TLS 指纹绑定，所以换了栈就失效。

WebView 能过，但代价是每页 5~7 秒（要把整个 Nuxt 应用加载起来），全链路（搜索→详情→目录→正文）累计 30 秒以上，体验不可接受。

---

## 二、解法：`dnsIp` 会把请求切到 Cronet

**核心事实（源码级）**：UrlOption 的 `dnsIp`（别名 `resolveIp`）非空时，`AnalyzeUrl.getClient()` 会启用 `Cronet.interceptor`：

```kotlin
// AnalyzeUrl.kt（LT 版）
val cronetInterceptor = if (
    urlTimeoutConfigured || followRedirects != null || dnsAddresses != null
) {
    Cronet.interceptor
} else {
    null
}
return buildRequestClient(
    baseClient = client,
    ...
    interceptorToRemove = cronetInterceptor,
)
```

```kotlin
// AnalyzeUrl.kt（E 版）
if (AppConfig.isCronet && dnsIp != null) { ... }   // 同样启用 Cronet
```

Cronet = **Chromium 的 TLS / HTTP2 栈**，它的 ClientHello（密码套件顺序、扩展、ALPN、GREASE 值）与真实 Chrome 一致，CF 的 TLS 指纹校验直接通过。

写法（URL 末尾逗号 + JSON 即 URL 选项）：

```json
https://example.com/api/models/story?q=xx&page=1,{"dnsIp":"172.67.177.214,104.21.91.188","timeout":25000}
```

实测同一 URL 加 `dnsIp` 后：**1.2~2.0 秒拿到真 JSON**，全程不开 WebView。

### 对照验证（务必这样证，别猜）

```
不带 dnsIp        → len=5575  cf=true   json=false
dnsIp=1.2.3.4     → 15s 超时（假 IP 反而更慢！）
dnsIp=真实IP      → len=928   cf=false  json=true   1.4s
dnsIp=两个真实IP  → len=661   cf=false  json=true   1.0s   ← 逗号分隔可用
```

---

## 三、IP 不能写死：DoH 实时解析 + 30 分钟缓存

CF 的 Anycast IP 会变，写死迟早失效。用 DoH 解析并缓存：

```js
function dthIps(){
  var now=new Date().getTime();
  // 1) 读缓存（30 分钟）
  try{
    var c=String(source.get('dthIp')||'');
    if(c){ var o=JSON.parse(c); if(o&&o.ip&&o.t&&(now-o.t)<1800000) return String(o.ip); }
  }catch(e){}
  var ips=[];
  // 2) 阿里 DoH —— 国内实测 417ms，首选
  try{
    var b=String(java.ajax('https://dns.alidns.com/resolve?name=example.com&type=A',6000)||'');
    var j=JSON.parse(b); var a=(j&&j.Answer)||[];
    for(var i=0;i<a.length;i++){
      if(a[i] && a[i].type===1 && a[i].data) ips.push(String(a[i].data));
    }
  }catch(e){}
  // 3) 备用 DoH
  if(!ips.length){
    try{
      var b2=String(java.ajax('https://doh.pub/dns-query?name=example.com&type=A',6000)||'');
      var j2=JSON.parse(b2); var a2=(j2&&j2.Answer)||[];
      for(var k=0;k<a2.length;k++){
        if(a2[k] && a2[k].type===1 && a2[k].data) ips.push(String(a2[k].data));
      }
    }catch(e){}
  }
  var ip=ips.join(',');       // 多 IP 逗号分隔，Cronet 自动 failover
  if(ip){ try{ source.put('dthIp', JSON.stringify({ip:ip,t:now})); }catch(e){} }
  return ip;
}
```

**DoH 可用性实测（重要）**：

| DoH 服务 | 结果 |
|---|---|
| `dns.alidns.com/resolve` | ✅ 417ms |
| `doh.pub/dns-query` | ✅ 967ms |
| `cloudflare-dns.com/dns-query` | ❌ 12s 超时 |
| `dns.google/resolve` | ❌ 12s 超时 |

⇒ 国内环境别用 CF/Google 的 DoH。

---

## 四、失败自动换 IP 重试（自愈）

IP 偶尔会失效（返回挑战页），要能自己换：

```js
function req(u, opt){
  opt=opt||{};
  var ip=getIp(), last='';
  for(var attempt=0; attempt<2; attempt++){
    var o={}; for(var k in opt){ o[k]=opt[k]; }
    if(ip) o.dnsIp=ip;
    if(!o.timeout) o.timeout=30000;
    // ... 合并 headers（见下节 CSRF）...
    try{ last=String(java.ajax(u+','+JSON.stringify(o), o.timeout+5000)||''); }catch(e){ last=''; }
    if(last && last.length>60 && last.indexOf('Just a moment')<0
       && last.indexOf('cf-mitigated')<0 && last.indexOf('challenge-platform')<0) return last;
    // 失败：丢弃缓存 IP，重新 DoH 再试
    try{ source.put('dthIp',''); }catch(e){}
    ip=getIp();
    if(!ip) break;
  }
  return last;
}
```

判据要三个一起查：`Just a moment` / `cf-mitigated` / `challenge-platform`（不同 CF 策略返回的挑战页文案不同，漏一个就会把挑战页当正文）。

---

## 五、CF 过了 ≠ 万事大吉：站点自身的门禁还在

这是最容易踩的一层。CF 放行后，请求已经到达源站，但站点的**业务校验**会接着拦：

### 5.1 本站的 `/api/` 三件套

dichtienghoa 实测：只带 `x-csrf-token` → 403；必须**三个都带**：

```json
"headers": {
  "Accept": "application/json",
  "Origin": "https://dichtienghoa.net",
  "Referer": "https://dichtienghoa.net/",
  "x-csrf-token": "<Cookie _csrfToken 的值>"
}
```

两种 403 的区分：

| 报错 | 缺什么 |
|---|---|
| `Invalid CSRF token` | 缺/错 `x-csrf-token` |
| `API access forbidden from public web` | 缺 `Origin` 或 `Referer` |

⇒ 看到 403 先看 message，别一律当成 CF 拦。

### 5.2 `_csrfToken` 在 `@js` 环境里可能取不到

`exploreUrl` / `searchUrl` 的 `@js` 运行在 `AnalyzeUrl.evalJS` 里，绑定有 `java` / `source` / `book` / `key` / `page`，但 **Cookie 可能还没种下**（全新安装、或用户没访问过站点）。

解法：先预热一次首页把 Cookie 种下，再取：

```js
function dthWarm(ip){
  var tk='';
  try{ tk=String(java.getCookie('https://example.com/','_csrfToken')||''); }catch(e){}
  if(tk) return tk;
  try{
    var o={timeout:20000, headers:{'Accept':'text/html'}};
    if(ip && ip!=='FALLBACK') o.dnsIp=ip;
    java.ajax('https://example.com/,'+JSON.stringify(o),25000);
  }catch(e){}
  try{ tk=String(java.getCookie('https://example.com/','_csrfToken')||''); }catch(e){}
  return tk;
}
```

⚠️ 预热请求**必须也带 dnsIp**，否则它自己就被 CF 拦了，拿不到 Set-Cookie。

---

## 六、什么时候适用 / 不适用

**适用**：
- CF 返回 `Just a moment` 挑战页
- UA / Client Hints / `cf_clearance` 全对齐仍然被拦
- `webView:true` 能过（证明是 TLS 指纹问题，而非 IP 黑名单/验证码）

**不适用 / 需要退回 WebView**：
- CF 开了 **Turnstile / Managed Challenge 人机验证**（要求交互，Cronet 也过不去）
- 站点开了 IP 级封禁（换 TLS 栈无用，因为 IP 本身被拉黑）
- 站点校验 JA3/JA4 白名单（Cronet 的指纹不在白名单里）
- `AppConfig.isCronet` 被用户手动关闭（E 版才有这个开关）

判据：如果 `dnsIp` 也拿到挑战页，而 `webView:true` 能过，说明站点校验的特征比 TLS 指纹更细，只能退 WebView。

---

## 七、收益实测（dichtienghoa.net，894 章的书）

| 环节 | WebView 版 | dnsIp 版 | 提升 |
|---|---|---|---|
| 详情页 | 5.4s | 3.0s | 1.8× |
| **目录（894 章）** | **24.9s** | **2.4s** | **10×** |
| 正文 | 6.2s | 3.4s | 1.8× |
| 搜索 | 19.5s | 6.1s | 3.2× |
| 发现页 | 6.5s | 1.2s | 5.4× |

目录的 10 倍提升不只是因为不用 WebView，还因为改成了**一次取全**：

```
GET /api/models/chapter?storyId=<id>&page=<n>&limit=300
→ 响应自带准确 total，循环到 all.length >= total 即停
→ 894 章 = 3 次请求；1210 章 = 5 次请求
→ nextTocUrl 直接 return null（不再翻页）
```

这同时解决了原先「目录一直加载中」的老问题（旧版靠 `__NUXT_DATA__` 里的章数算页数，而站点的 `_count.chapters` 经常不准，导致无限翻页或提前截断）。

---

## 八、配套坑：bookList 返回值的类型决定后续能不能取到字段

改造搜索/发现时踩到的：`bookList` 把 API JSON 转成列表给 Legado，后面字段规则怎么取？

| bookList 返回 | 字段规则 | 结果 |
|---|---|---|
| `java.util.ArrayList<Element>`（Jsoup 元素） | `.dth-name@text` | ❌ 空 |
| `java.util.ArrayList<String>`（HTML 片段） | `.dth-name@text` | ❌ 空 |
| **`java.util.ArrayList<String>`（每条一个 JSON 字符串）** | **`@js:(function(){return JSON.parse(result).name})()`** | ✅ 正常 |

⇒ 走 API 的源，bookList 就吐 JSON 字符串，字段规则一律 `@js` 解析，别指望 CSS 选择器。

---

## 九、一句话总结

> **CF 只拦 TLS 指纹时，加 `dnsIp`（真实 IP、DoH 动态取、逗号多 IP）就能让 Legado 走 Cronet 通过，比 WebView 快 2~10 倍；CF 过后记得补站点自己的 Origin/Referer/CSRF 三件套。**

---

## 十、配套：台湾源繁转简只用 `java.t2s`，别自己造词表

同一站点（dichtienghoa）的 xsw / 69shuba 来源是台湾繁体，正文与章节名需要转简体。261203 实测踩坑与结论：

### 10.1 三个必须知道的行为

| 行为 | 实测结果 |
|---|---|
| **整段调用**（`java.t2s(整章)`） | ✅ 正确，4068 字仅 **4ms**，中文引号 `“”` 保留 |
| **逐字调用**（每个字调一次） | ⚠️ 能把「規則」这类词也转掉，但会把 `“` `”` 错转成日式 `「` `」`（4068 字 87ms） |
| **只传词**（`java.t2s('規則')`） | ❌ 原样返回，但 `java.t2s('則')` 能转成「则」 |

⇒ **正解：整段调用，不要逐字、不要自己维护词表。**

### 10.2 别试图补字表

`java.t2s` 整段调用后，仍会残留极少数词（本站实测：`規則`、`接著`、`著`）。但这些属于 `t2s` 词库的固有取舍（它把「著」整体视为简繁同形字），

**如果自行补词表，会出现这些反效果**：
- 逐字替换 → 引号被毁（`“”` → `「」`）
- 自建「保留词 + 占位符」→ 代码膨胀数百行、每章多跑一遍正则、维护成本高
- 而实际观感差异极小（`規則` vs `规则` 在阅读时几乎无感）

⇒ 用户明确要求「直接繁体转简体就行，不用这些匹配字」，最终实现只有一行：

```js
function cnv(x){
  try{ return String(java.t2s(String(x||''))||x); }catch(e){ return String(x||''); }
}
```

### 10.3 接入位置（两处）

```js
// ① 目录章节名
if(lang!=='vi') tt=cnv(String(tt));

// ② 正文（pick 里）
if(zh.length>20) return cnv(zh);
if(ai.length>20) return cnv(ai);
```

⚠️ 只转中文内容，**越南文 `translatedContent` 不转**（否则会破坏越文）。

### 10.4 顺带修的一个坑：简介里书名是空 `《》`

详情页 init 合成 HTML 时用的是 `<h1 class="dth-title">`，但简介规则里的 `one()` 只匹配 `<div class="...">`：

```js
// ❌ 只匹配 div
var m=h.match(new RegExp('<div class="'+cls+'">([\\s\\S]*?)</div>'));

// ✅ 兼容 h1/div/span
var m=h.match(new RegExp('class="'+cls+'"[^>]*>([\\s\\S]*?)</(?:div|h1|span)>'));
```

⇒ **合成 HTML 的标签名和取值规则的标签名必须对齐**，否则静默取到空串。

