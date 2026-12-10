# 方法：`dnsIp`(resolveIp) 让请求走 Cronet，绕过 Cloudflare 的 TLS 指纹拦截

> ⚠️ **本文结论已于 261208 被实测推翻，请先读末尾「重大修订」一节再动手。**
> 现结论：该站 CF 已不按 TLS 指纹判定，`dnsIp` 从解药变成毒药（加了 8/8 被拦，不加 10/10 通过）。
> 上半部分保留为历史记录与「如何验证 TLS 指纹」的方法论。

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

---

# ⚠️ 重大修订（261208）：本站 CF 判据已变，`dnsIp` 从「解药」变成「毒药」

> 同一站点 dichtienghoa.net，同一套书源（越南·Dịch Tiếng Hoa）。
> 上文 v6~v10 的全部结论建立在「CF 按 TLS 指纹拦 OkHttp」这一前提上；
> 261208 复测发现该前提已不成立，且 `dnsIp` 本身成了被 CF 挑战的**唯一原因**。
> 本文上半部分保留作为历史记录与「如何验证 TLS 指纹」的方法论，**结论以本节为准**。

## 十一、现象：两个版本各坏一半，但根因是同一个

用户反馈（同一份书源，两端不同表现）：

| 版本 | 现象 |
|---|---|
| **Legado-E** | 过盾后列表能显示书籍；部分书名是越南文；**打开详情页提示「本站该书暂无章节」，但实际目录有、正文也能正常读** |
| **Legado-Team** | 过盾后**列表直接为空**，调试日志：`列表解析失败 head=<!DOCTYPE html><html lang="en-US"><head><title>Just a moment...</title>...` |

看似两个问题，实测是**同一个根因**：所有规则里的 `dnsIp`。

## 十二、决定性对照实验（这是本次最关键的方法）

不要只测「加了 dnsIp 成功」，要**交替测「加 / 不加」**，各 8~10 次，排除偶发：

```js
// 在 App 内 eval_js 里跑，url 选项逐一对照
function run(tag, opt){
  var b = String(java.ajax(H+'/api/models/story/32139' + (opt?(','+JSON.stringify(opt)):''), 25000) || '');
  return tag + ' → ' + (b.charAt(0)==='{' ? 'JSON' : (b.indexOf('Just a moment')>=0 ? 'CF挑战页' : 'OTHER'));
}
run('① 裸请求(仅 source.header)', null);
run('② 裸请求+Accept',            {headers:{'Accept':'application/json'}});
run('③ 加 dnsIp(旧写法)',         {dnsIp:'104.21.91.188,172.67.177.214', headers:{'Accept':'application/json'}});
run('④ 裸请求(再验一次)',          null);
```

实测输出：

```
① 裸请求(仅 source.header) → JSON (1105B)
② 裸请求+Accept            → JSON (1105B)
③ 加 dnsIp(旧写法)         → CF挑战页 (5468B)
④ 裸请求(再验一次)          → JSON (1105B)
```

扩展到**全部 7 个接口**逐一对照（detail / toc / chapter / category / search / explore / home）：

| 接口 | 裸请求 | 加 dnsIp |
|---|---|---|
| `/api/models/story/{id}` | ✅ JSON | ❌ CF |
| `/api/models/chapter?storyId=` | ✅ JSON | ❌ CF |
| `/api/models/chapter/{cid}` | ✅ JSON | ❌ CF |
| `/api/models/category` | ✅ JSON | ❌ CF |
| `/api/models/story?q=` | ✅ JSON | ❌ CF |
| `/api/models/story?sort=` | ✅ JSON | ❌ CF |
| `/`（首页 HTML） | ✅ 375KB | ❌ CF |

**7/7 全绿 vs 7/7 全红**，且交替重复 4 轮结果完全一致 ⇒ 不是偶发，是确定因果。

## 十三、为什么 `dnsIp` 反而被拦？（机制解释）

`dnsIp` 走的是 Cronet。Cronet 的价值是「ClientHello 与真 Chrome 一致」，但代价是：

1. **它会替换整个 TLS/HTTP2 栈**，同时把 OkHttp 原有的连接复用、CookieJar 注入路径也换掉；
2. Cronet 请求**不带 OkHttp 那套 `Cookie` 头合并逻辑**（`AnalyzeUrl.getClient()` 里 `enabledCookieJar` 的分支走的是 OkHttp 的 `addHeaders`）；
3. 于是「`cf_clearance` 已存在 CookieJar、`_csrfToken` 已种下」的会话在 Cronet 通道里**丢失**，CF 看到的是一个无票的新连接 ⇒ 直接挑战。

实测佐证（同一 Cookie 串，两种通道）：

```
dnsip_withcookie   → CF (5190B)      ← 连 Cookie 一起给也没用
plain_withcookie   → JSON (212B)     ← 走 OkHttp 就正常
```

⇒ **站点现在已经不按 TLS 指纹判定**，Cronet 的那点收益归零，而它丢失会话的副作用被放大成了主因。
换句话说：**旧文档里的「TLS 指纹拦截」在这个站已经关闭了**，`dnsIp` 只剩下副作用。

## 十四、两版故障的直接链路（源码级对齐）

### 14.1 LT 版「列表全空」

`ruleSearch/ruleExplore.bookList` 里旧版有这段「自愈」：

```js
// ❌ v10 的错误逻辑
var needFix = (!o || !o.data) || String(baseUrl||'').indexOf('dnsIp')<0;
if(needFix){
  ...
  var _opt={timeout:25000, headers:{'Accept':'application/json'}, dnsIp:_ip};
  var _r=String(java.ajax(_bu+','+JSON.stringify(_opt),30000)||'');   // ← 用 dnsIp 重放
```

它的假设是「裸 URL 一定被拦」，所以**无论裸请求成功与否，都要用 dnsIp 再打一次**。
而 `searchUrl` 返回的 URL 尾部本来就带了 `dnsIp` 选项（`indexOf('dnsIp')>=0` 判断为 false 才跳过），
但 LT 版的 `AnalyzeUrl.replaceKeyPageJs` 求值 `{{...}}` 之后拼出的 URL 在 `baseUrl` 里**保留的是字面量 `{{source.get('dthIpRaw')}}`**，
`indexOf('dnsIp')` 命中（因为字面量里含 `dnsIp`）→ 跳过自愈 → 请求带 dnsIp → 被拦 → 列表 0 条。

E 版这里行为不同（`baseUrl` 的传递时序不一样），自愈分支被执行，用 dnsIp 重放 → 也被拦，
但 E 版 `ajaxAll` 补中文名的并发分支恰好走了 OkHttp → 部分书名能出来。**这就解释了「E 版有的书名是越南文」**。

### 14.2 E 版「本站该书暂无章节」

`ruleBookInfo.init` 旧版：

```js
var det=jget('/api/models/story/'+cur);      // ← 这个 jget 内部带 dnsIp
if(!det || !det.id) return String(result||'');   // det 为空 → 直接返回原 HTML
```

`det` 为空后返回原 HTML，后续 `intro` 规则里：

```js
var chapN=Number(String(one('dth-chapn')).replace(/[^0-9]/g,''))||0;   // → 0
if(chapN===0 && (!list || !list.length || Number(list[0].ch||0)===0)){
  out+='⚠ 本站该书暂无章节 ...';      // ← 谎报
}
```

⇒ **详情接口被 CF 拦 → 章数按 0 → 谎报「站点 0 章」**。
而目录规则虽然同样带 dnsIp 会失败，但用户看到「目录有显示」是因为目录有本地缓存或 App 侧的旧数据，
正文能读是因为正文走的是另一条路径（`__NUXT_DATA__` 兜底或缓存）。

**这是一个典型的「失败被误判成业务状态」的 bug**，比直接报错更危险。

## 十五、v11 修法（可直接复用）

### 15.1 彻底删除 dnsIp，凭证头全部交给 `source.header`

```js
// header
<js>(function(){
  var H='https://dichtienghoa.net';
  var h={
    'User-Agent':"Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    'Accept-Language':'vi-VN,vi;q=0.9,zh-CN;q=0.8,en;q=0.7',
    'Origin':H,
    'Referer':H+'/'
  };
  try{ var tk=String(java.getCookie(H+'/','_csrfToken')||''); if(tk) h['x-csrf-token']=tk; }catch(e){}
  return JSON.stringify(h);
})()</js>
```

```js
// searchUrl —— URL 选项只写 Accept
return 'https://dichtienghoa.net/api/models/story?q={{key}}&page={{page}}&pageSize=20,{"timeout":30000,"headers":{"Accept":"application/json"}}';
```

⚠️ URL 选项的 headers 是 **addHeader 追加**，与 `source.header` 同名键会变成重复头。
所以 **UA / Origin / Referer / x-csrf-token 只写在 `source.header`，URL 选项只写 `Accept`**。

### 15.2 移动 UA 是硬门槛（实测）

同一 URL，只换 UA：

```
mobileUA  (Android Chrome) → JSON   ✅
desktopUA (Windows Chrome) → CF     ❌
noUA                        → CF     ❌
curlUA                      → CF     ❌
mobileUA 再测               → JSON   ✅
```

⇒ **必须用移动端 Chrome UA**。桌面 UA / 无 UA / curl 都会被挑战。
这一条推翻了旧文「UA 对齐无效」的结论——那是因为当时 TLS 指纹也在拦，两层叠在一起；
现在只剩 UA 这一层，UA 就成了决定性的。

### 15.3 「失败」必须与「业务状态」分开

详情 init 改成三态：

```js
var raw=api('/api/models/story/'+cur);
var det=null; try{ var d0=JSON.parse(raw); if(d0&&d0.id) det=d0; }catch(e){}
if(!det){ /* 二次重试 */ ... }

if(!det){
  // 状态 2：详情接口失败 —— 绝不谎报 0 章
  // 用 chapN = -1 作为哨兵值传给 intro
  h+='<div class="dth-chapn">-1</div>';
  return h0;
}
// 状态 1：详情成功，chapN = 真实章数
// 状态 3：详情成功但 _count.chapters === 0 —— 才是真正的「站点 0 章」
```

`intro` 里对应：

```js
if(chapN===-1){
  out+='⚠ 详情获取失败 ... 目录与正文通常仍可正常打开 ...';
} else if(chapN===0 && ...){
  out+='⚠ 本站该书暂无章节 ...';
}
```

**原则：接口失败就明确说失败，不要用默认值 0 冒充真实数据。**

### 15.4 bookList 的自愈方向要反过来

旧版：`裸请求失败 → 用 dnsIp 重放`（错，因为 dnsIp 必被拦）
新版：`裸请求失败 → 同 URL 原样重试 2 次 → 仍失败就按真实原因写日志`

```js
if(!o || !o.data){
  var bu=String(baseUrl||''); var ci=bu.indexOf(',{'); if(ci>0) bu=bu.substring(0,ci);
  for(var ri=0; ri<2 && (!o||!o.data); ri++){
    var r2='';
    try{ r2=String(java.ajax(bu+',{"timeout":30000,"headers":{"Accept":"application/json"}}',35000)||''); }catch(e){ r2=''; }
    var o2=null; try{ o2=JSON.parse(r2); }catch(e){ o2=null; }
    if(o2 && o2.data){ o=o2; raw=r2; } else if(r2) raw=r2;
  }
}
if(!o || !o.data){
  var why = isCF(raw) ? '被 Cloudflare 拦截，请到登录面板点「🛡 一键过盾」后重试'
                      : '接口未返回有效数据（网络异常或站点限频），请稍后重试';
  java.log('◇列表解析失败：'+why+' head='+raw.substring(0,160));
  return out;
}
```

## 十六、这次踩到的「方法论」教训

### 16.1 旧结论要带「失效条件」一起存

旧文写的是「CF 只拦 TLS 指纹时，加 dnsIp 就能过」——**条件写在正文里，但没写进标题和结论句**。
于是后续维护时把它当成了无条件真理，越铺越广（searchUrl / exploreUrl / 详情 / 目录 / 正文全铺），
一处前提失效就全线崩塌，而且故障表现五花八门（列表空 / 书名越文 / 谎报 0 章），极难定位。

⇒ **沉淀经验时，必须写清「适用前提 + 如何验证前提是否仍成立」**，并且给出一个「前提探针」代码。
本文第十二节那个 `run()` 对照函数，就是这类探针的标准形态。

### 16.2 「A/B 交替」比「单侧验证」可靠得多

只测「加 dnsIp 成功」会得出「dnsIp 有用」；只有交替测才能发现「不加反而更好」。
**任何绕过手段，都要同时测「用它」和「不用它」**，否则无法判断它到底是解药还是毒药。

### 16.3 失败不能落到默认值

`Number(x)||0` 这种写法把「取不到」和「真的是 0」压成同一个值，
在详情/目录这类「0 是合法业务状态」的字段上，会直接产生误导性提示。
**要么用哨兵值（-1 / null），要么把失败状态单独返回。**

### 16.4 双版本表现不同，先怀疑「分支时序」而不是「版本差异」

LT 与 E 在这里的差异不是「网络栈不同」，而是：
`baseUrl` 里是否保留 `{{...}}` 字面量 → `indexOf('dnsIp')` 判断结果不同 → 走不同分支。
**先找「哪一行代码在两版走了不同分支」，比先猜「两版底层不同」快得多。**

## 十七、修订后的一句话结论

> **CF 判据会变。用 `dnsIp` 之前，必须先做「加 / 不加」交替对照实验：**
> **若裸请求（移动 UA + Origin/Referer）就能通，`dnsIp` 就是纯副作用，必须删掉；**
> **只有确认「裸请求必被拦、dnsIp 必能过」时，才按上半部分的老方案使用。**
> **并且：接口失败绝不能落到默认值 0，否则会谎报业务状态。**

---

## 十八、【261210 追加】dnsIp 之外的新分型：票在，OkHttp 仍 403

dichtienghoa v12 实测出现第三种状态，**不属于本文讨论的「TLS 指纹拦 OkHttp」**：

| 观察 | 结论 |
|---|---|
| CookieStore 有 `cf_clearance` | 票确实拿到了 |
| OkHttp 带票请求 API | 仍 403 `Just a moment` |
| 换 WebView UA / 桌面 UA | 仍 403 |
| 同一 Cookie 在系统 WebView 页内同源 XHR | **200 JSON** |

⇒ CF 把票绑定到了 **WebView 的 TLS/浏览器指纹**；OkHttp 复用不了这张票。  
⇒ 这时 `dnsIp` 不是解药也不是毒药，**完全无关**；正确通道是 **WebView 页内 XHR**。  
详见 [`方法-cf_clearance在但OkHttp仍403的WebView页内XHR通道.md`](方法-cf_clearance在但OkHttp仍403的WebView页内XHR通道.md)。

**排查顺序更新**：
1. 先看 `cf_clearance` 是否存在；
2. 在就再打一个真实 API，看 OkHttp 是否仍 403；
3. 仍 403 就测 WebView 页内 XHR；
4. WebView 能 200 ⇒ 直接上 WebView 通道，不要再折腾 dnsIp / UA / 换域名。
