# 方法：URL 模板 `{{}}` 求值语义与 DNS 选线
## ——动态域名/hosts/参数注入的唯一可靠通道，以及它吞字符串的那些坑

> 沉淀日期：2026-09-14　｜　来源：hanime1 v2.2~v3.9（`dnsIp` + hosts 池）、mdcmai.xyz（域名切换）、zhaoshu.la、novelServices、m.lzjxx.net、77shuku
> 关联：[方法-发布页线路轮换与登录界面测速选线](方法-发布页线路轮换与登录界面测速选线.md)、[方法-legado各版本行为差异对照](方法-legado各版本行为差异对照.md)

---

## 目录

1. [`{{}}` 的两段求值时机（最重要的一条）](#一-的两段求值时机最重要的一条)
2. [模板七坑总表](#二模板七坑总表)
3. [URL 选项对象：可选项全清单](#三url-选项对象可选项全清单)
4. [★多 JSON 对象 → NPE（一句话根因）](#四多-json-对象--npe一句话根因)
5. [`dnsIp` / `resolveIp`：只劫持本域的多 IP failover](#五-dnsip--resolveip只劫持本域的多-ip-failover)
6. [hosts 池 + 测速选线 + 变量自愈的完整闭环](#六hosts-池--测速选线--变量自愈的完整闭环)
7. [探针法：一步看到模板最终产出的 URL](#七探针法一步看到模板最终产出的-url)
8. [变量读取的双通道（规则侧 vs BookSource 侧）](#八变量读取的双通道规则侧-vs-booksource-侧)
9. [避坑清单](#九避坑清单)

---

## 一、`{{}}` 的两段求值时机（最重要的一条）

理解这个，所有模板坑都能自己推出来。

```
书源里存的字符串（含 {{expr}}）
   │
   ├─ 时机A：save/导入时不做任何求值（原样存进 DB）
   │
   └─ 时机B：AnalyzeUrl 构造时求值  ← ★每次请求都重新求值！
         │  {{java.xxx()}} / {{key}} / {{page}} / {{book.bookUrl}}
         ▼
      得到最终 URL 字符串
         │
         └─ 若尾部还有 ",{...}" → GSONStrict 解析成 URL 选项
```

**推论**：

1. **任何"存下来的 URL"都能动态自愈**——`bookUrl`、`chapterUrl`、`exploreUrl`、`tocUrl`、`searchUrl` 全都吃模板。所以域名轮换站可以把 `bookUrl` 写成相对/变量拼接形态，书架里的老书签下次打开自动跟随新线路（hlwf6/zhaoshu 实测）。
2. **`{{}}` 里没有 `this`，作用域是 AnalyzeUrl 的 bindings**：`java`/`source`/`key`/`page`/`book`/`chapter`/`baseUrl`/`result`/`cookie`/`cache`/`title`/`src`/`nextChapterUrl`（各位置可用性不同）。
3. **求值发生在 GSON 解析 URL 选项之前** → 模板产出的内容里**不能出现裸双引号**，否则选项 JSON 断裂（第六节案例）。

### hanime1 的自愈式模板（生产写法）

```json
"chapterUrl": "{{H1BUE(vid,'Q'+q)}}"
```
其中 `H1BUE` 内部产出：

```
https://hanime1.me/watch/v{vid}...{"dnsIp":"{{H1IPX(source)}}","retry":3}
```

→ 每次点章节都重新读"当前选中的 hosts/清晰度"变量，**用户在线换线路不用重进书、不用刷新目录**。

---

## 二、模板七坑总表

| # | 坑 | 症状 | 根因/对策 |
|---|---|---|---|
| 1 | **域名段为空 → 整段被吞** | `{{a}}{{b}}` 只剩前半，或整条空 | 一条 URL 只用**一个** `{{}}` 产出完整字符串；空值分支在 JS 内兜底 |
| 2 | **单模板产出被小写化** | `{{'A'+x}}` 变 `a...` | `AnalyzeUrl` 模板层有 `toLowerCase` 行为（mdcmai 实测）→ 大小写敏感的 path/token **不要经模板**，改在 `@js:` 里整体拼 |
| 3 | **`{{}}` 里 `$` 不是 JSON item** | `$.id` 报 "`$` 未定义" | 模板里只有 bindings；要在 `ruleSearch.bookUrl` 用 `$.id` 必须写成 `@js:result=(typeof result==='string')?JSON.parse(result):result` |
| 4 | **`searchUrl` 用整条 `@js:`** | 静默失败："获取成功"日志消失，URL 被解析成 `https://api/...` | `searchUrl` 用 `{{}}` 模板或 `<js>…</js>`，产完整绝对 URL |
| 5 | **模板里出现裸双引号** | URL 选项解析失败 → **静默退化成 GET** | 见第四节；引号一律 `String.fromCharCode(34)` 在运行期生成 |
| 6 | **多个 JSON 对象** | `NPE: getClass() on null` | `url,{a},{b}` 非法，必须合并成单个 `url,{"a":1,"b":2}` |
| 7 | **`{{}}` 内写真实换行** | 规则解析断裂 | 规则字符串里**绝不能有真实换行**；要换行用 `String.fromCharCode(10)` 占位再 split/join |

补充两条常被混进来的：

- `tag.meta[property=...]@content` **恒空**（`tag.` 前缀走 `getElementsByTag(整串)`），与模板无关，但要记得 og 标签写 `meta[property=...]@content`；
- `^(https?:[^/]+)` 取 origin **恒 null**（`https:` 后紧跟 `//`），改 `url.split('/')` 取 `ps[0..2]`。

---

## 三、URL 选项对象：可选项全清单

形态：`URL,{"key":value,...}`（逗号 + 单个 JSON 对象）。

| 键 | 类型 | 作用 | 注意 |
|---|---|---|---|
| `method` | `"POST"` | 请求方法 | 需配 `body` |
| `body` | string / 对象 | POST 体 | 对象形式 `{"keyword":"{{key}}","page":"{{page}}"}`（Legado 自动 JSON 化并设 contentType） |
| `charset` | `"gbk"` | 编码 | GBK 站服务端常**不 urldecode POST body**，`s={{key}}` 原文 + charset 才对 |
| `headers` | 对象 | 单次请求头覆盖 | 与书源 `header` 合并，单次优先 |
| `retry` | `3` | ★失败自动重试次数 | `AnalyzeUrl.getRetry` **原生支持**（xuken 靠它扛间歇 RST）。**POST 会撞 `oneShot`**（RequestBody 不可 rewind）→ 只对 GET 有效 |
| `timeout` | `8000` | 超时 ms | 测速必配（线路轮换篇） |
| `dnsIp` / `resolveIp` | `"ip1,ip2"` | ★本地劫持本域解析 | 见第五节；老版本无此项 |
| `proxy` | `"http://127.0.0.1:7890"` | 代理 | **与 `dnsIp` 互斥** |
| `urlOption` 组合 | — | — | 全部只能一个对象 |

---

## 四、★多 JSON 对象 → NPE（一句话根因）

```
❌ https://api.example.com/x,{"method":"POST"},{"body":"a=1"}
   → GSONStrict 对整段 ",{...},{...}" 解析失败 → urlOption = null
   → 后续 option.getClass() → NullPointerException（报错信息完全不提 JSON）
✅ https://api.example.com/x,{"method":"POST","body":"a=1"}
```

**同类**：`body` 内部要嵌 JSON（如 TTS 的 `{"text":"...","voice":"..."}`）时，Legado 先做 `{{}}` 替换、再 GSON 解析整串 → **正文里只要一个英文双引号就全断**。

标准解法（HttpTTS 那次的核心结论，通用）：**运行期用 `JSON.stringify` 生成引号**：

```javascript
<js>
var Q = String.fromCharCode(34);            // 源文本零双引号
var o = {method:'POST',
         body:JSON.stringify({text:String(speakText), voice:vc}),
         headers:{'Content-Type':'application/json'}};
'https://host/legado/tts,' + Q + '' ...     // 或直接：'{' + Q + 'method' + Q + ':...' 
</js>
```

以及拼接顺序陷阱：`{` 必须在引号**之前**——`'{' + Q + 'retry' + Q + ':3}'`（ggd8 实测）。

---

## 五、`dnsIp` / `resolveIp`：只劫持本域的多 IP failover

源码依据：`AnalyzeUrlNetworkOptions.kt`（LT 版）。

| 语义 | 说明 |
|---|---|
| 作用范围 | `buildScopedDns` **只劫持 URL 本域名**的解析，其他域走系统 DNS |
| 多 IP | 逗号分隔，OkHttp 自动 **failover**（一个连不上换下一个） |
| 请求栈 | 用 `dnsIp` 会**去 Cronet 走 OkHttp**，保留 SNI 与证书校验 |
| 互斥 | 与 `proxy` **互斥**，同时给会出问题 |
| 空串 | 空串 = 正常解析（可当"关闭选线"的开关值） |
| 位置 | 是 **URL 选项**，写在 `header` 里**无效**（探针实锤） |

### 典型用法：被 DNS 污染 + SNI 重置的站

hanime1：主域被 GFW DNS 污染返 RST，`vdownload.hembed.com` 被 SNI 封锁。

```json
"bookUrlPattern": "https?://hanime1[.]me/watch/v[0-9]+",
"searchUrl": "https://hanime1.me/search?q={{key}}{{H1SFX(source)}}"
```

```javascript
// H1SFX 产出：,{"dnsIp":"{{H1IPX(source)}}","retry":3}
// H1IPX(source) 读 source 变量 h1ip：'104.25.254.167,172.64.229.154,...'（按实测延迟排序）
```

配套的两条：

1. **CDN 域名被 SNI 封锁 → 换 CDN 侧原生主机名**，而不是硬扛 DNS：
   `vdownload.hembed.com` → CNAME 链查到 `1497203185.rsc.cdn77.org`（CDN77 客户原生主机），签名只绑路径 ⇒ 直接可用。**通用方法论：SNI 封锁 → 查 CNAME → 用 CDN 主机名。**
2. `debug_source` 的 key **必须自带 `{"dnsIp":…}`**，否则走 Cronet 用被污染 DNS → 31 秒 `ERR_CONNECTION_TIMED_OUT`（浪费一整轮调试）。

### 5.1 ★`dnsIp` 的另一个大用途：让请求走 Cronet 以绕过 **Cloudflare TLS 指纹拦截**

原先本文只把 `dnsIp` 当「DNS 污染/选线」工具，261203 在 dichtienghoa.net 上发现它的关键副作用：

> **只要 `dnsIp` 非 null，`AnalyzeUrl.getClient()` 就会启用 `Cronet.interceptor`，请求改走 Cronet（Chromium 的 TLS/HTTP2 栈），TLS 指纹与真实 Chrome 一致。**

而 CF Bot 管理正是按 TLS 指纹拦 OkHttp 的（返回 5.5KB `Just a moment`，UA / Client Hints / `cf_clearance` 全对齐都无效）。所以：

```json
https://site/api/models/story?q=xx&page=1,{"dnsIp":"172.67.177.214,104.21.91.188","timeout":25000}
```

- 不带 `dnsIp` → 5575B 挑战页
- 带真实 `dnsIp` → **1.2~2.0s 拿到真 JSON**，完全不用 WebView（WebView 版每页 5~7s）
- 写**假 IP**（如 `1.2.3.4`）→ 反而 15s 超时，比不带还慢

实测收益（894 章的书）：目录 24.9s → **2.4s**（10×），发现页 6.5s → 1.2s，搜索 19.5s → 6.1s。

#### IP 来源：DoH 实时解析 + 30 分钟缓存（不要写死）

```js
function dthIps(){
  var now=new Date().getTime();
  try{ var c=String(source.get('dthIp')||'');
       if(c){ var o=JSON.parse(c); if(o&&o.ip&&o.t&&(now-o.t)<1800000) return String(o.ip); } }catch(e){}
  var ips=[];
  try{  // 阿里 DoH，国内实测 417ms，首选
    var b=String(java.ajax('https://dns.alidns.com/resolve?name=site.com&type=A',6000)||'');
    var a=(JSON.parse(b).Answer)||[];
    for(var i=0;i<a.length;i++) if(a[i].type===1&&a[i].data) ips.push(String(a[i].data));
  }catch(e){}
  if(!ips.length){  // 备用
    try{
      var b2=String(java.ajax('https://doh.pub/dns-query?name=site.com&type=A',6000)||'');
      var a2=(JSON.parse(b2).Answer)||[];
      for(var k=0;k<a2.length;k++) if(a2[k].type===1&&a2[k].data) ips.push(String(a2[k].data));
    }catch(e){}
  }
  var ip=ips.join(',');   // 逗号多 IP，Cronet 自动 failover
  if(ip){ try{ source.put('dthIp', JSON.stringify({ip:ip,t:now})); }catch(e){} }
  return ip;
}
```

**DoH 可用性实测（重要）**：`dns.alidns.com` ✅417ms、`doh.pub` ✅967ms、`cloudflare-dns.com` ❌12s 超时、`dns.google` ❌12s 超时。国内环境别用 CF/Google 的 DoH。

#### 失败自愈

IP 失效时返回挑战页，要能自己换：

```js
for(var attempt=0; attempt<2; attempt++){
  var o={timeout:30000, headers:hd}; if(ip) o.dnsIp=ip;
  var b=String(java.ajax(u+','+JSON.stringify(o), 35000)||'');
  if(b && b.indexOf('Just a moment')<0 && b.indexOf('cf-mitigated')<0
     && b.indexOf('challenge-platform')<0) return b;
  try{ source.put('dthIp',''); }catch(e){}   // 丢弃缓存 IP
  ip=dthIps();
}
```

挑战判据三个一起查（`Just a moment` / `cf-mitigated` / `challenge-platform`），漏一个会把挑战页当正文。

#### 两层门禁要分清

CF 过了**不等于**能拿到数据，站点自身的业务校验还在。dichtienghoa 的 `/api/` 必须三件套：

| 报错 | 缺什么 |
|---|---|
| `Invalid CSRF token` | 缺/错 `x-csrf-token`（值取 Cookie `_csrfToken`） |
| `API access forbidden from public web` | 缺 `Origin` 或 `Referer` |

而 `_csrfToken` 在 `exploreUrl`/`searchUrl` 的 `@js` 里可能**还没种下**，需先用 dnsIp 打一次首页预热（预热请求也必须带 dnsIp，否则它自己被拦，拿不到 Set-Cookie）。

#### 不适用场景（此时才退回 WebView）

CF 开了 **Turnstile/Managed Challenge 人机验证**、**IP 级封禁**、或校验 **JA3/JA4 白名单**（Cronet 指纹不在名单）时，`dnsIp` 也会拿到挑战页 —— 判据是「`dnsIp` 失败但 `webView:true` 成功」。

> 详见 [方法-dnsIp绕过CF的TLS指纹拦截](方法-dnsIp绕过CF的TLS指纹拦截.md)。

---

## 六、hosts 池 + 测速选线 + 变量自愈的完整闭环

```
① IP/线路池来源
   站点自带接口 / 发布页 / 公开 CF IP 池 / 记忆里的历史可用池
② 判活（别只看状态码）
   HEAD https://host/ 拿到【任意响应码】(含 400/403) = TCP+TLS 通
   异常/空 = 被墙                        ← 无需 token 即可判连通性
   ★ 但方法可能被拒：cdn77 GET 200 / HEAD 恒 403 ⇒ HEAD 403 ≠ 被墙，需 GET 复核
③ 测速
   java.head(url, headerJson, {"timeout":8000}) + Date.now() 计时
   ★ 单位坑：jsLib/桥里 java.ajax(url, 25) 的 callTimeout 是【毫秒】，
     传 25 = 63ms 假超时"InterruptedIOException timeout"，必须传 25000
④ 排序落库
   source.put('h1ip', 'ip1,ip2,...')   ← 逗号串，第一个即首选
⑤ 消费
   URL 选项 {"dnsIp":"{{H1IPX(source)}}"} 每次请求二次求值 → 换线路即时生效
⑥ 手动自救
   登录 UI 按钮：只看不改(测速) / 改默认 / 恢复自动 / 显示当前状态
```

**变量存 `BaseSource.put/get`（`CacheManager` 键 `v_{sourceKey}_{key}`）**：进程内存级，App 重启即失效 → 首章会重探（3~5s），这是可接受代价；要持久就存进 `variable` 字段（但见第八节的双通道）。

---

## 七、探针法：一步看到模板最终产出的 URL

怀疑"模板被吞/大小写被改/选项没生效"时，**不要用眼睛猜**，2 分钟出结果：

```
① 造一个微书源：bookSourceUrl = http://probe.invalid
   （.invalid 是保留 TLD，一定解析失败）
② 把要验的 URL 原样填进 searchUrl
③ App 内跑一次搜索
④ MCP get_http_logs → 看那条请求的【最终请求 URL】
```

DNS 报错本身没有信息量，**error 里回显的 URL 就是模板求值 + 选项剥离之后的真实产物**。一次定位：

- mdcmai 的 `{{}}` 域名段被吞 → 就是靠这个看到 `https://api/...`；
- `@js:` 让 URL 退化相对路径 → 同样一步看穿。

成本：一个废域名 + 一次搜索。**这是排查 URL 模板问题的首选工具。**

---

## 八、变量读取的双通道（规则侧 vs BookSource 侧）

| 上下文 | `source` 是谁 | 可用 API |
|---|---|---|
| 规则 `@js:` / `<js>` | `JsExtensions` | `getVariable(k)` / `setVariable(k,v)` ✅ |
| `jsLib` | **`source` 未定义**（LT） | 不能用 |
| `loginUrl` / `loginUi.action` | `BaseSource` 系 | `source.get(k)` / `source.put(k,v)` ✅（持久化到 `variable` 字段，`@JsonIgnore` 不入 DB 的另说） |
| `eval_js`（绑定书源） | `BaseSource` | **没有** `getVariable/setVariable/putVariable`；只有 `put/get` |

→ **任何要读"登录 UI 写的变量"的规则，必须双通道**：

```javascript
function rd(k, dft) {
  var v = null;
  try { v = source.getVariable(k); } catch (e) {
    try { v = source.get(k); } catch (e2) { v = null; }
  }
  if (v === null || v === undefined) { v = dft; }
  v = String(v);
  if (v === 'null' || v === 'undefined' || v === '') { v = dft; }
  return v;
}
```

**为什么最后那三行 `String()` 归一化是必需的**（mdcmai 血泪，全 App 级）：
Rhino 里 **Java `null` 是 truthy**（`JsNull` 包装对象）。`source.get('未设置的键')` → `null` → `if (dv)` 为 **true**、`dv || 'default'` **不走兜底**、字符串拼接变空串。
必须 `String(dv)` 之后再判 `'null'/'undefined'/''` 三态。

---

## 九、避坑清单

| # | 坑 | 对策 |
|---|---|---|
| 1 | 一条 URL 拆成多个 `{{}}` | 只用一个，JS 内产出完整字符串 |
| 2 | 大小写敏感内容走模板 | 改 `@js:` 整体拼 |
| 3 | 模板里裸双引号 | `fromCharCode(34)` 运行期生成 |
| 4 | `url,{a},{b}` 双 JSON | 合并单对象（否则 NPE） |
| 5 | `searchUrl` 整条 `@js:` | 用 `{{}}` / `<js>` |
| 6 | POST + `retry` | 去掉 retry 或改 GET（`oneShot`） |
| 7 | `dnsIp` 写进 `header` | 它是 URL 选项 |
| 8 | `dnsIp` + `proxy` 同用 | 二选一 |
| 9 | 只看 HEAD 状态码判连通 | 任意码=通，但 403 可能是"方法被拒"，GET 复核 |
| 10 | `java.ajax(url, 25)` | 单位是毫秒，传 25000 |
| 11 | 信 `dv \|\| 默认值` | Rhino JsNull truthy，`String()` 归一化 |
| 12 | 规则字符串含真实换行 | `fromCharCode(10)` 占位 |
| 13 | `debug_source` 不带 `{"dnsIp"}` | 31s 超时假象 |
| 14 | 变量在 UI 写、规则读，只走一个 API | 双通道 `rd()` |
| 15 | App 重启后 `put/get` 变量丢失 | 首章重探可接受；要长期态就写回 `variable` |

---

## 附：模板/选项最小自检脚本

```javascript
// 在 eval_js 里直接问"这条规则最终会变成什么 URL"
function preview(tpl) {
  // 模拟：AnalyzeUrl 先 {{}} 替换，再剥 ",{json}"
  var m = tpl.match(/,\{[\s\S]*\}$/);
  var opt = m ? m[0].substring(1) : null;
  var ok = true, parsed = null;
  if (opt) { try { parsed = JSON.parse(opt); } catch (e) { ok = false; } }
  return JSON.stringify({url: m ? tpl.substring(0, m.index) : tpl,
                         optionOk: ok, option: parsed});
}
java.log(preview('https://x/y,{"dnsIp":"1.2.3.4","retry":3}'));
// → optionOk:false 就说明引号/逗号被模板阶段污染了
```

---

## 十、URL 选项在运行时损坏、旧线路残留与建连失败的分层排查（2026-12-27）

案例：hanime1 E 兼容版 v3.18，两个客户端的配置相同，但实际请求域名不同。适用于带模板选项的 HTML/视频书源。

### 10.1 能导入 JSON 不代表每次生成的 URL 选项合法

- 外层 JSON、`jsLib`、拼接后的 `,{...}` 是三个独立的语法层。旧源 `H1OPT/H1OPTT/H1OPTX/H1BU/H1BUE` 五处都在数字后多拼了一个引号，实际生成 `"timeout":15000",`。App 可能忽略参数，也可能宽松解析，不能凭某次成功认定参数无误。
- 只保留一个 `JSON.stringify({timeout: Number(ms), ...})` 入口。代理启用时**省略** dnsIp 键。对搜索、发现、详情、目录和章节的完整 URL，先做模板求值，再严格反序列化。对比代理开/关、域名切换前后两个状态。发现项里应保留运行时域名和请求选项模板，避免分类缓存固化旧线路。
- 不要用第一个逗号切 URL。媒体路径实测存在 `?secure=…,【时间戳】` 与 `?token=…&expires=…` 两类，不要硬编码唯一签名形式。仅识别后接对象的选项分隔符。用最终媒体请求头发 `Range: bytes=0-31`，看 `206` / `Content-Range` / `video/mp4` / 偏移 4 的 `ftyp`；遇服务端忽略 Range 时限制实际读取字节数。只核对媒体可读性，不等同于原生解码和持续播放验收。

### 10.2 两端回读一致，运行时仍可能走不同站点

- `source.get` 的旧选择不在书源导出 JSON 中。LT 命中主站，E 沿用不可达旧域；只改选项不改域仍会握手失败。按主键读取后，分别在 LT MCP、E WS 观察有效域名、是否使用代理、候选数量。只记非敏感摘要，不输出凭据或 Cookie。保留原节点顺序仅切换到主站，复测同一详情即可定位，不必重复搜索。
- 重大选线迁移可使用新版本域名键，未选时回到实测主站，不清空全局缓存或其他偏好。发现列表、详情、目录、媒体 Referer、内嵌面板、登录和测速必须读同一键。切换备用站不要复制登录 Cookie。延时测首页，须看目标页 DOM，`200` 也可能是异常堆栈。计时前置到按钮名，区分未登录、未判定、验证、连接失败。
- E 版在 `{{...}}` 中嵌套完整 IIFE 时，内部相邻的两枚闭合花括号会提前截断探针（报“复合语句中缺少 }”）。把函数移至 `jsLib`，或在调试表达式中用 `} }` 分隔。用 `java.log` 只输出面板行数、动作数与域名。实测 31 行、27 个按钮；编译成功不代表用户已点过按钮。

### 10.3 `loginCheckJs` 捕获发生在 HTML 规则之前的连接错误

- `WebBook.kt` 各抓取路径 `getStrResponseAwait` 抛异常时会向 `loginCheckJs` 传入 `AnalyzeUrl.getErrStrResponse` 合成的 code=500 响应，body 为堆栈。E 版上游 `WebBook.kt` / `AnalyzeUrl.kt` / `JsExtensions.kt` 对应 blob 前缀 `32d0324` / `e0961a8` / `ae53700`，Team 同样有此分支。此时在 `chapterList` 或 `content` 内重试来不及。
- 仅对允许的站点及只读 GET 路径，且 **code=500 与建连失败堆栈同时匹配** 才有限补连；证书失败、网页返回的 4xx/5xx、挑战页、正常空列表、未知域名、非幂等操作均不得重放。`java.connect` 返回 `StrResponse`；异常时某些版本构造的新响应表面 code=200，仍应复核 body 和预期页面结构。失败时交还原异常，不能用 HTML 字符串冒充 StrResponse。
- 本例只对未发 HTTP 请求的建连错误给列表一次补连、详情与章节至多两次；搜索与发现共用本地时间戳节流，不探测访问上限。离线 mock 校验请求次数及排除分支；通过应用内模拟首次握手中断后真实请求另一集，校验入口 ID、目录、正文。测试不需故意请求坏 IP 或触发限流。

### 10.4 静态工具误报及 UI 回归

- `source_lint.py` 旧版 G2 对 `<js>...JSON.stringify(headers)...</js>` 直接 `json.loads` 会误报。用真机 `source.getHeaderMap(false)` 检查实际 UA，代理状态分别验证，勿手设 Accept-Encoding。G8 对 `ruleContent.callBackJs` 误报缺 `@js:`，`SourceCallBack.kt` 是 `source.evalJS(jsStr)` 裸 JS，不加 `@js:`。分别编译执行回调和最终 `<useweb>` 脚本。
- 旧文本简介中引用了未定义的 `eH/eC/eI/BT`，不能只测默认模式；验证文本与网页简介、单集/多集、空结果、入口非首项、清晰度不匹配、包含小数和萬字的观看统计。目录限定在页面清单，不能把推荐区加入目录。动态简介不持久化 CSRF 令牌或临时媒体直链，主动操作前重新取页。
