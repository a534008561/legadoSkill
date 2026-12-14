# 方法：Cloudflare 按 IP 封禁的判定与「标签页降级搜索」；Rhino 里 Java String 的正则 replace 重载歧义

> 沉淀来源：261214 H图书馆 hlib.cc 书源制作（成人向中文小说站，CF managed 挑战 + 全站需登录）。
> 本篇三个可复用结论：
> ① **CF 按 IP 封禁 vs 站点故障的判定法**（curl/curl_cffi/WebView 三通道同红，换出口即绿）；
> ② **搜索接口被 CF/登录挡住时的「标签页降级搜索」**（`/tag/<关键词>` 游客可用，是本类站的关键逃生通道）；
> ③ **Rhino 中 jsoup 返回值是 Java String，`.replace(/正则/,'')` 会抛重载歧义**，必须 `String()` 包一层。

---

## 一、CF 按 IP 封禁的判定法（本次核心）

### 1.1 现象谱系

| 通道 | 结果 | 说明 |
|---|---|---|
| `curl`（任意 UA，含 Googlebot/bingbot/桌面/移动） | 403 `Just a moment...` | 全部一致 |
| `curl_cffi`（`impersonate="chrome"` / `"chrome131"` / `"safari"`，真实浏览器 TLS 指纹） | 403 `Just a moment...` | **TLS 指纹不是判据** |
| `java.ajax(url)`（Legado OkHttp） | 403 | 同上 |
| `java.ajax(url+',{"webView":true}')`（BackstageWebView 真 Chromium） | 200 但 `title=请稍候…`（中文挑战页，44KB） | WebView 拿到挑战页但**过不去** |
| `java.webViewGetSource(...,delay)`（delay 3s/6s/8s/10s/20s/25s/30s 全试） | 同上，永远停在挑战页 | **延迟加大无效** |
| `java.getCookie()` | **有 `cf_clearance`**（长串） | 但把该 Cookie 塞回 ajax 仍 403 |
| Firecrawl（另一出口 IP） | **200 正常 HTML** | ← 决定性对照 |
| 真实 Chromium（firecrawl_interact，另一出口） | 403（该出口也被判） | 出口相关性，不是浏览器问题 |

### 1.2 判定结论

```
同 URL、同 UA、同 Cookie 下：
  curl 403 + curl_cffi 403 + OkHttp 403 + BackstageWebView 卡挑战
  但「换出口 IP」后 200 正常
⇒ 站点按 IP（或 IP+ASN）封禁，不是规则问题、不是 UA 问题、不是 TLS 指纹问题。
```

**与已知结论的边界**（重要，别混淆）：

| 旧结论 | 成立前提 | 失效表现 |
|---|---|---|
| 「WebView 通道能过 CF JS 挑战」（AEGIS/bilixs 那套） | CF 只做 **non-interactive / JS 挑战**，且 IP 未被封 | IP 被封时 WebView **永远停在挑战页**，delay 调到 30s 也没用 |
| 「cf_clearance 与 UA 绑定，UA 对齐即可复用」 | IP 未被封 | IP 被封时 Cookie 完全无效 |
| 「TLS 指纹（JA3/JA4）是判据」 | 站点确实校验指纹 | 本次 curl_cffi 真实 Chrome 指纹照样 403 ⇒ 不是指纹 |

### 1.3 可复用的三层判定脚本（先跑这个，再决定要不要死磕）

```js
// 在书源环境 / eval_js 里跑
function probe(url){
  var r={};
  // ① OkHttp
  try{ var a=String(java.ajax(url)||''); r.ajax = a.indexOf('Just a moment')>=0?'CF':(a.indexOf('请稍候')>=0?'CF-cn':'OK'); }catch(e){ r.ajax='ERR'; }
  // ② WebView（短 delay，快速判定）
  try{ var w=String(java.webViewGetSource('',url,'document.documentElement.outerHTML','',false,5000)||'');
       r.webview = w.indexOf('请稍候')>=0?'CF-cn':(w.indexOf('Just a moment')>=0?'CF':'OK'); }catch(e){ r.webview='ERR'; }
  // ③ Cookie 是否已有 clearance
  try{ r.cookie = String(java.getCookie(url)).indexOf('cf_clearance')>=0; }catch(e){}
  return JSON.stringify(r);
}
```

判读：
- `ajax=CF && webview=OK` → 经典「WebView 通道能过」，用 §4 那套双通道；
- `ajax=CF && webview=CF-cn && cookie=true` → **IP 被封**，只能等冷却 / 换网络（换 WiFi、切流量、开/关梯子）；
- `ajax=OK` → 正常。

### 1.4 处置纪律

1. **不要为了「验证」反复打站点**。每次探测都在给封禁续命；本次 403 持续 20+ 分钟未解除。
2. 交付时**必须**把「IP 被封时的表现 + 换网络可解」写进 `bookSourceComment`，否则用户会以为书源坏了。
3. 调试阶段用**另一出口**（Firecrawl/其他网络）抓真实 HTML，再在本地/设备上用这份 HTML 做规则单测——见 §3。

---

## 二、★搜索接口被挡时的「标签页降级搜索」（本次最有价值的架构）

### 2.1 站点结构（hlib.cc 实测）

| 端点 | 游客 | 登录 | 说明 |
|---|---|---|---|
| `/n`（最新列表） | ✅ | ✅ | `ul.list-group > li.list-group-item` |
| `/n/<id>`（章节页=单章） | ✅ | ✅ | 正文 `pre#content`，需过滤 `p.pline` 水印段 |
| `/tag/<关键词>` | ✅ **可用作搜索** | ✅ | 标题「标签：X」，列表结构与 `/n` 完全一致，`?p=N` 翻页 |
| `/tag`、`/tag/search` | ❌ 登录墙 | ✅ | 登录墙特征：`该页面需要登录后才可以访问` / `id="need-login"` |
| `/s/<id>`（系列目录） | ❌ 登录墙 | ✅ | 同上 |
| `/search/?query=` | ❌ 登录墙 | ✅ | 页面里含 `id: 'xxxx'` 供 token 用 |
| `POST /api/search/` | 需 token（`md5(id+'search'+path)`） | ✅ | JSON：`{novels:[{id,title,aTitle,aName,tags,description,char,series}]}` |

### 2.2 双通道 searchUrl（生产可用）

```js
@js:(function(){
  var host=HL_host(), q=String(key||''), p=String(page||1);
  var tagPath='/tag/'+java.encodeURI(q)+'?p='+p;
  var apiPath='/search/?query='+java.encodeURI(q)+'&p='+p;
  // ① 取搜索页拿动态 id
  var pid='', sp='';
  try{ sp=String(java.ajax(host+apiPath)||''); }catch(e){}
  var blk=HL_isBlocked(sp);
  if(blk=='cf'||blk=='cf-cn'){ sp=HL_fetch(host+apiPath); blk=HL_isBlocked(sp); }
  if(!blk){
    var m=sp.match(/id:\s*'([A-Za-z0-9\-_]+)'/);
    if(m) pid=m[1];
    if(pid){
      var body={id:pid, token:java.md5Encode(pid+'search'+apiPath), query:q, p:parseInt(p)||1};
      return host+'/api/search/,'+JSON.stringify({method:'POST',body:JSON.stringify(body),
        headers:{'Content-Type':'application/json','Referer':host+apiPath,'Accept':'application/json'}});
    }
  }
  // ② 降级：标签页（游客可用）
  return host+tagPath;
})()
```

`ruleSearch.bookList` 必须**两种响应都能吃**：

```js
@js:(function(){
  var raw=String(result||'');
  if(!raw) return [];
  // 降级模式：HTML
  if(raw.indexOf('list-group')>=0 || raw.indexOf('标签：')>=0) return HL_parseList(raw);
  var blk=HL_isBlocked(raw);
  if(blk) { java.longToast('需过盾/登录'); return []; }
  // API 模式：JSON
  var jo=null; try{ jo=JSON.parse(raw); }catch(e){ return []; }
  var list=jo&&jo.novels?jo.novels:null;
  if(!list) return [];
  // ... 映射并去重
})()
```

### 2.3 两个注意点

1. **降级是「标签匹配」不是「全文搜索」**：用户搜「斗罗」能出 16 本相关书（标签命中），但搜书名片段可能 0 结果。**必须在注释里写明**，否则用户以为是 bug。
2. **降级页也有 CF**：`/tag/X` 同样受 IP 封禁影响；降级只解决「登录墙」，不解决「IP 封禁」。

---

## 三、★无网络时如何验证规则：把真实 HTML 搬进设备单测

IP 被封 / 站点限流时，**不要**反复请求。正确做法：

1. 用另一出口（Firecrawl `maxAge:0`）抓真实页 → 存本地文件；
2. 用 Python(bs4) 先跑一遍**与规则等价的选择器**，产出 `expect.json`；
3. 在设备 `eval_js` 里用**同一份 HTML 片段**跑 jsoup 规则，比对是否一致。

### 3.1 传输大 HTML 到设备的可行通道（按可靠性排序）

| 通道 | 结论 |
|---|---|
| `java.readTxtFile('/workspace/...')` | ❌ 沙盒与设备不共享文件系统，返回空 |
| `java.ajax('file:///...')` | ❌ 返回的是 URL 哈希串（被当网络 URL 处理） |
| `cache.putFile(k, v, 0)` | ✅ **可用**（注意签名是 3 参，2 参会报「找不到方法」）；`cache.getFile(k)` 读回 |
| LAN Web 服务 `192.168.10.6:1122` | ✅ 设备能访问，但**只能读该服务自身目录**，工作区文件传不上去 |
| `eval_js` 内联字符串 | ✅ 单次约 **2800 字符**稳定；再大要分块 `B+=...` |

> 结论：**单测用 2~3 条样本即可**，不要把整页 100KB 往设备塞。样本够验证选择器即可。

### 3.2 单测最小闭环（本次实际用法）

```js
// 1) 内联小样本（2~3 个 li）
var P=['<html><body><ul class="list-group">', '<li class="list-group-item">...', '</ul></body></html>'];
var HTML=P.join('');
// 2) 跑与书源完全一致的 jsoup 逻辑
var d=org.jsoup.Jsoup.parse(HTML);
var lis=d.select('ul.list-group > li.list-group-item');
// 3) 打印每个字段，人工比对
```

---

## 四、★★Rhino 里 Java String 的正则 replace 会抛重载歧义（本次踩坑，极易忽略）

### 4.1 现象

```js
var p = doc.select('p').first();
var tx = p.text();                 // ← typeof tx === 'object'（Java String，不是 JS string）
tx.replace(/\s/g, '');             // ✗ InternalError: 对应于 JavaScript 参数类型 (object,string)
                                   //   的 Java 方法 java.lang.String.replace 的选择不明确
```

报错原文：

```
InternalError: 对应于 JavaScript 参数类型 (object,string) 的 Java 方法
java.lang.String.replace 的选择不明确。 建议的方法是：
    class java.lang.String replace(char,char)
    class java.lang.String replace(java.lang.CharSequence,java.lang.CharSequence)
```

### 4.2 根因

jsoup 的 `.text()` / `.attr()` 返回的是 **Java `java.lang.String` 对象**（Rhino 里 `typeof` 为 `object`）。
Rhino 把它当 JS 对象包装后，`String.prototype.replace` 与 Java 的 `replace(char,char)` / `replace(CharSequence,CharSequence)`
两个重载同时可见，传正则（object）+ 字符串（string）无法选定重载 ⇒ 抛错。

### 4.3 判据表（实测）

| 表达式 | 结果 |
|---|---|
| `typeof el.text()` | `object` |
| `typeof el.attr('href')` | `object` |
| `typeof /re/.exec(s)[0]` | `string`（正则结果是原生 JS 字符串，安全） |
| `typeof java.ajax(u)` | `object` |
| `typeof String(x)` | `string` |
| `el.text().replace(/a/,'b')` | ❌ 抛重载歧义 |
| `String(el.text()).replace(/a/,'b')` | ✅ |
| `el.text().indexOf('a')` | ✅（单参方法不歧义） |
| `el.text().match(/re/)` | ✅（`match` 无 Java 重载冲突） |

### 4.4 修法（唯一正确姿势）

```js
// ✗ 错
var name = a.text();
var href = a.attr('href');
name = name.replace(/^#\d+\s*/, '');
href = href.replace(/\/+$/, '');

// ✓ 对
var name = String(a.text());
var href = String(a.attr('href'));
name = name.replace(/^#\d+\s*/, '');
href = href.replace(/\/+$/, '');
```

**规律**：只要后面要 `.replace(正则, ...)`，取出来就立刻 `String()` 包一层。`indexOf` / `match` / `split` 不受影响。

### 4.5 顺带两个 Rhino 细节

1. **`java.trim` 不存在**（`TypeError: 找不到函数 trim`）。要 trim 用 `String(x).replace(/^\s+|\s+$/g,'')`。
2. **`\u00a0`（不换行空格）不会被 `\s` 匹配**：hlib 的章节名是 `#1\u00a0第一章`，剥序号要写 `/^#\d+[\s\u00a0]*/`，只写 `\s` 会残留。

---

## 五、本次其它可复用点

### 5.1 「系列页当前章」没有链接（目录丢第一条）

hlib 系列页侧栏由 JS 渲染，**当前章是 `<span id="cur-s-page">`，没有 `<a href>`**。
只按 `a[href*="/n/"]` 取会**丢掉当前章**。

修法：多通道兜底当前小说 id

```js
function HL_curNid(html){
  var s=String(html||'');
  var m=s.match(/const nPixivId\s*=\s*"([A-Za-z0-9\-_]+)"/);  if(m&&m[1]) return m[1];
  m=s.match(/suggest\/([A-Za-z0-9\-_]+)/);                    if(m&&m[1]) return m[1];
  m=s.match(/\/comment\/n\/([A-Za-z0-9\-_]+)/);               if(m&&m[1]) return m[1];
  return '';
}
```

且章节项选择器要用 **`#s-pages li.list-group-item`**（嵌套 ul 内的 li），
外层 `ul.list-group > li.list-group-item` 会漏掉嵌套层。

### 5.2 列表按「系列」去重

同一系列多章会重复出现在列表页（本次 52 条里 4 条同系列）。
去重键：`sid ? ('s:'+sid) : ('n:'+nid)`，同键只留第一条。本次 52 → 39（25 系列 + 14 单章）。

### 5.3 正文水印段过滤

hlib 正文里每隔一段插一行 `<p class="pline">更多中文H小说尽在hlib.cc。</p>`。
过滤两条：`class` 含 `pline`，或文本含 `更多中文H小说尽在`。

### 5.4 `ruleSearch.bookList` / `ruleExplore.bookList` 漏写 = 搜索/发现全空

本次第一版生成脚本只写了字段规则（name/author/...），**漏了 `bookList`**，
导致 `check_source` 直接判「发现失效, 搜索失效」。生成书源后必须核对：

```python
for g in ("ruleSearch","ruleExplore"):
    assert d[g].get("bookList"), g+" 缺 bookList"
```

### 5.5 章节内分页 `nextContentUrl`

hlib 长章节在正文尾部渲染 `<a class="novel-jump" href="?p=N">`（服务端由 `[jump:N]` 标记生成）。
`nextContentUrl` 取「比当前 p 大的最小值」，当前页号从 `baseUrl` 的 `?p=` 解析，缺省 1。

---

## 六、判定清单（下次遇到同类站直接套）

```
□ 三层探针（ajax / webview / cookie）→ 判定是「通道问题」还是「IP 被封」
□ IP 被封：换出口抓真实 HTML，本地做规则单测；注释写明「换网络可解」
□ 搜索被登录墙挡：找 /tag/<关键词> 之类游客可用的列表页做降级通道
□ 所有 jsoup 取出的 text()/attr() 在 replace 前 String() 包一层
□ 章节名剥序号：/^#\d+[\s\u00a0]*/
□ 系列页当前章无链接：用 nPixivId / suggest/<id> / comment/n/<id> 兜底
□ 列表按系列去重
□ 生成后核对 ruleSearch.bookList / ruleExplore.bookList 是否存在
```
