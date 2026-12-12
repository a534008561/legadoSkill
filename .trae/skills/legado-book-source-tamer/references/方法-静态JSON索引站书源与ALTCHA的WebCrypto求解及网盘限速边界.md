# 方法：纯静态 JSON 索引站书源（GitHub Pages）+ ALTCHA 的 WebCrypto 求解 + 网盘限速边界

> 261212 实测：电子书宝库 `jbiaojerry.github.io/ebook-treasure-chest`（GitHub Pages 纯静态，24071 本，bookSourceType=3 文件源）。
> LT MCP + LAN 1122、E 版 LAN 1125 / WS 1126 双端全绿；`check_source` 1/1。
> 关联：[方法-AEGIS-ALTCHA验证与WebView通道书源](方法-AEGIS-ALTCHA验证与WebView通道书源.md)、
> [方法-帝国CMS搜索30秒间隔与searchid复用及文件源直链](方法-帝国CMS搜索30秒间隔与searchid复用及文件源直链.md)

---

## 0 一句话结论

**没有搜索接口的静态站，把「全量 JSON 索引」当数据库用：搜索/发现/详情全部由 `@js` 在本地过滤完成，
载体 URL 只负责「让 Legado 有个真 URL 可抓」；网盘直链侧若遇 ALTCHA，32 hex 前缀的挑战在 WebView 的
WebCrypto 里是能解出来的（与「32hex = deny-by-design」的旧结论边界不同，见 §4）。**

---

## 1 站点形态与判定

| 项 | 值 |
|---|---|
| 类型 | GitHub Pages 纯静态（`docs/` 目录托管） |
| 搜索 | **无服务端接口**。前端 `search.js` 是 `fetch("all-books.json")` 后 `.filter()` |
| 索引 | `docs/all-books.json` 6.4MB / 24071 条 / 1000 分类 |
| 统计 | `docs/parse-stats.json` 555B，`top_categories` **只有 20 项**（≠ 全部分类） |
| 分类 md | `md/<分类>.md` 1000 个，是 markdown 表格（另一条可选数据源） |
| 登录 | 无 |
| 发布页 | 无独立域名发布页；仓库 README 即"发布页" |
| 风控 | 无（静态托管，无频率限制） |

**判定口诀**：页面能搜、但 DevTools 里搜不到任何 `/search?kw=` 请求，且有一个几 MB 的 `*.json` —— 就是这类站。

---

## 2 架构：用「载体 URL」骗过 Legado 的抓取

Legado 的 `bookUrl` 必须是**真实可 GET 的 URL**（`WebBook.getBookInfoAwait` 会 `AnalyzeUrl(...).getStrResponseAwait()`）。
自定义协议（`etbook://detail?...`）**行不通**——它会被当成网络地址直接请求失败。

做法：**把书籍元数据 base64url 编进一个真实静态文件的 query 里**，响应体不重要（只要 200）。

```
搜索/发现载体： https://<host>/search.js?b=<base64url(JSON)>     ← 7609B，天然 200
详情载体：     https://<host>/parse-stats.json?b=<base64url(JSON)> ← 475B，天然 200
```

两条载体必须**用不同文件**，否则 `bookUrlPattern` 会把搜索页也当详情页解析（`BookList.kt` 按 pattern 分流）：

```
"bookUrlPattern": "https?://[^/\\s]+/parse-stats\\.json\\?b=[A-Za-z0-9_\\-=]+"
```

`?b=` 参数用 base64url（`+/`→`-_`、去 `=`），避免 query 里出现需要转义的字符；实测 URL 长度 245B 正常，GitHub Pages 对任意 query 都回 200。

载荷只放**详情页需要的字段**，不放全量：

```js
{t:"书名", a:"作者", c:"分类", l:"ZH", f:["epub","mobi"], x:"网盘分享链接"}
```

---

## 3 全量索引的下载与缓存（6.4MB 不能每次搜都拉）

`all-books.json` 6.4MB，首次下载 12~16 秒。必须做磁盘缓存，否则每次搜索都卡 15 秒。

```js
function ET_index(Jv,Cm,force){
  var now=Date.now(),meta={};
  try{ meta=JSON.parse(String(Cm.get('et_meta')||'{}')||'{}')||{}; }catch(e){ meta={}; }
  if(!force && meta.t && (now-meta.t)<ET_TTL){          // 7 天 TTL
    var c=''; try{ c=String(Cm.getFile(ET_KEY)||''); }catch(e){}
    if(c && c.length>1000000) return c;                  // ★ 长度兜底，防半截文件
  }
  var body=ET_get(Jv,'/all-books.json');                 // 多线路回退
  if(!body || body.length<1000000) return '';
  try{ Cm.putFile(ET_KEY, body, 7*24*3600); }catch(e){}  // ★ 大文件用 putFile 不用 put
  try{ Cm.put('et_meta', JSON.stringify({t:now,len:body.length}), 7*24*3600); }catch(e){}
  return body;
}
```

实测数据（真机 Rhino）：

| 操作 | 耗时 |
|---|---|
| `java.ajax` 拉 6.4MB | 12~16s |
| `cache.putFile` 6.4MB | 51ms |
| `cache.getFile` 6.4MB | 170ms |
| `JSON.parse` 24071 条 | 220~260ms |
| 本地过滤「三体」 | 350~430ms |

**`cache.put` vs `putFile`**：`put` 走数据库（有大小限制），6.4MB 必须 `putFile`（写磁盘）。`cache.getFile` 读回 0 字节 = 当初存错了 API。

**索引过期策略**：`ET_TTL=7天`。站点数据更新后用户需在面板点【清空缓存】或【预热索引】强制刷新。

---

## 4 ★ ALTCHA：32 hex 前缀是可解的（修正旧结论边界）

技能库既有两份文档（《方法-AEGIS-ALTCHA验证与WebView通道书源》§2、《…E版兼容与双版本WebView通道》§1）都写着：

> **keyPrefix 长达 32 hex（16 字节）＝ 永远解不出来** —— 这是给"非浏览器指纹"的 deny-by-design

**本次实测推翻了这个绝对化表述**：城通网盘 `api.ctfile.com/url/captcha/altcha` 下发的 keyPrefix
就是 32 hex（16 字节），并且**稳定可解**：

```
algorithm : PBKDF2/SHA-256
cost      : 1200
keyLength : 32
keyPrefix : 548c758a9ea6ca2de9c0f6acff734ed0  -> 16 bytes = 32 hex
求解结果  : counter = 7377    耗时 6316ms（CPython 单线程）
是否可解  : YES
```

### 4.1 真正的判据不是"前缀长度"，而是「前缀长度 vs cost」

16 字节前缀 = 128 bit 匹配 = 期望 2^128 次尝试 —— 若真是全字节匹配，任何机器都解不出。
**但 ALTCHA 的匹配是「派生密钥的 hex 串以 keyPrefix 开头」**，且实测服务端签发的挑战里
counter 落在 **1e3~1e5** 量级（本次样本 2097 / 7377 / 7997 / 5995）。

⇒ **可解性取决于「站点把 counter 藏在多小的区间里」，而不是 keyPrefix 的位数。**
`keyPrefix` 长只说明"验得严"，不代表"解不出"；只要站点自己知道答案在小区间内，
暴力枚举 counter 就能命中。**判活应该实测：取一个挑战，扫 1e5 个 counter 看是否命中，而不是数前缀位数。**

> 对真正 deny-by-design 的站（如 69shuba 的 AEGIS），其特征是**扫满 1e5~1e6 仍不命中**。
> 那种才该直接换 WebView 通道，别硬算。

### 4.2 求解必须在 WebView 里跑（Rhino 差 200 倍）

同一个 PBKDF2-HMAC-SHA256（cost=1200）：

| 实现 | 每候选耗时 | 解一个挑战（~5000 候选） |
|---|---|---|
| Rhino 手写 Java `Mac` 循环 | **173ms** | 约 14 分钟 ❌ 不可用 |
| Rhino 纯 JS SHA-256 | **7.4ms/次哈希** | 更慢 ❌ |
| **WebView + `crypto.subtle`** | **0.8ms** | **1.3~5 秒** ✅ |

⇒ **ALTCHA 类 PoW 一律走 WebView 的 WebCrypto**，这是唯一实用解。

### 4.3 关键坑：`java.webView` 取不到异步结果

`crypto.subtle.*` 全是 Promise（异步）。**`java.webViewGetSource` 的 js 求值在页面加载后立刻执行一次**，
Promise 还没 resolve，只能拿到 `"PENDING"`：

```js
// ✗ 拿不到结果（实测 3 秒 delay 仍返回 PENDING）
var r = java.webViewGetSource(html, url, 'window.__R||"PENDING"', '', false, 3000);

// ✓ 正解：把长任务放进页面，靠 delayTime 等它跑完，最后才取 window.__R
var r = java.webViewGetSource(html, url, 'window.__R||"PENDING"', '', false, 26000);
```

**必须给足 delayTime**（本例 26 秒 > 最长求解时间），并在页面脚本里把结果写进全局变量。

### 4.4 页面内求解器骨架（分片让出主线程，避免 ANR）

```js
(function(){
  function run(){
    var P = <challenge.parameters JSON>;
    function h2b(h){var a=new Uint8Array(h.length/2);for(var i=0;i<a.length;i++)a[i]=parseInt(h.substr(i*2,2),16);return a;}
    var salt=h2b(P.salt), pre=String(P.keyPrefix).toLowerCase(), nonce=h2b(P.nonce);
    var found=-1, dk="", tries=0;
    function step(){
      var end=Date.now()+180;              // 每片最多占 180ms
      (function inner(){
        if(found>=0||tries>=500000){ window.__R=JSON.stringify({n:found,dk:dk,tries:tries}); return; }
        var buf=new Uint8Array(nonce.length+4); buf.set(nonce,0);
        new DataView(buf.buffer).setUint32(nonce.length,tries,false);   // ★ uint32BE 追加
        crypto.subtle.importKey("raw",buf,{name:"PBKDF2"},false,["deriveBits"]).then(function(k){
          return crypto.subtle.deriveBits({name:"PBKDF2",salt:salt,iterations:P.cost,hash:"SHA-256"},k,P.keyLength*8);
        }).then(function(b){
          var a=new Uint8Array(b),s="";
          for(var i=0;i<a.length;i++){var hh=a[i].toString(16);s+=(hh.length<2?"0":"")+hh;}
          if(s.substr(0,pre.length)===pre){ found=tries; dk=s; }
          tries++;
          if(Date.now()<end) inner(); else setTimeout(step,0);
        }).catch(function(e){ window.__R="ERR_"+e; });
      })();
    }
    step();
  }
  if(document.readyState==="loading") document.addEventListener("DOMContentLoaded",run); else run();
})();
```

### 4.5 提交令牌的 payload 结构（照抄组件源码，错一个字段就 423）

从 `altcha-3.5.0` 组件反查，服务端要的是**完整 challenge + solution**：

```js
{
  challenge: { parameters: <原样>, signature: <原样> },
  solution:  { counter: <整数>, derivedKey: <64位hex>, time: <毫秒> }
}
// → base64(JSON) 作为 altcha_token 传给业务接口
```

实测错误对照：只传 `{algorithm,challenge:keyPrefix,number,salt,signature}` → `423 captcha_invalid`；
传上面这个结构 → `200`。

---

## 5 ★ access_pass：跨文件复用的 24h 会话凭证

城通过完 PoW 后，`/url/resource` 会下发 `access_pass`（一个 `v1.<base64>.<sig>` 串）。

**实测关键性质**：`access_pass` **不绑定单个文件**，用 A 书的 access_pass 请求 B 书直接 200：

```
A 书 PoW → access_pass
B 书 + A 的 access_pass  →  200  ✓（无需再过 PoW）
B 书 + A 的 altcha_token →  423 captcha_expired   （token 一次性，pass 可复用）
```

⇒ **必须缓存 access_pass，24h 内所有书共用**，否则每本书都要 5 秒 PoW：

```js
function ET_apGet(Sv){
  var o=JSON.parse(String(Sv.get('et_ap')||'{}')||'{}');
  if(!o.ap || Date.now()/1000 > (parseInt(o.exp,10)-300)) return '';  // 提前 5 分钟失效
  return o.ap;
}
```

流程：**先试缓存 ap → 失败才 PoW → 存 ap**。这一层让「第 2 本起」下载几乎零等待。

---

## 6 ★ 网盘限速与限流：书源层无法绕过，必须如实告知用户

这是本次最需要"认输"的部分，**别把它当 bug 去修**。

### 6.1 限速（服务端下发，硬限制）

`/url/resource` 返回的 `file.download_estimate` 直接给出限速值：

| 字段 | 实测值 | 含义 |
|---|---|---|
| `initial_speed_bytes` | 30000 | 起始 29KB/s |
| `limit_speed_bytes` | 30000 | 持续 29KB/s |
| `threshold_bytes` | 8955759（8.5MB） | 超过此体积才"先慢后快" |

`is_guest=true / is_vip=false` ⇒ 游客档。**21MB 的书 ≈ 12 分钟以上**。
直链 URL 里也带 `spd=30000&spd2=30000&threshold=8955759`，是同一个限制的显式表达。

⇒ 书源**无法提速**，这是城通付费墙。只能在注释和简介里讲清楚，让用户有预期。

### 6.2 限流（`405 Method not allowed`）

`POST /url/download` 连续调用会返回：

```json
{"code":405,"data":null,"msg":"Method not allowed."}
```

冷却数十秒后恢复。**不要写自动重试**——重试只会延长封禁。

正确做法：失败就 Toast 告知"稍等再点"，并给一个手动出口（打开分享页）。

```js
var u=ET_ctfile(java,source,link,false);
if(!u){ java.longToast('直链获取失败，请稍后重试，或点简介里的【打开城通分享页】'); return ''; }
```

### 6.3 直链有时效

`downurl` 带 `ctt=<unix时间戳>`，实测约 **6 小时后过期**（`ctt` ≈ 签发 +6h）。
过期后返回 `503`。⇒ 直链**不能缓存复用**，每次下载都要现取（但 access_pass 可缓存，见 §5）。

---

## 7 文件源（bookSourceType=3）的规则面

```json
{
  "bookSourceType": 3,
  "ruleToc": {}, "ruleContent": {},
  "ruleBookInfo": { "name/author/kind/intro": "...", "downloadUrls": "@js:..." }
}
```

- `downloadUrls` **必须返回 `\n` 连接的字符串**，返回 JS 数组会被判空（既有 K6 结论，本次复验成立）。
- 调试日志里 `≡文件类书源跳过解析目录` 是正常现象，不是失败。
- `check_source` 对 type=3 只校验搜索+详情，1/1 通过即代表全链路 OK。

---

## 8 踩坑清单（本次新增，全部实测）

| # | 坑 | 现象 | 正解 |
|---|---|---|---|
| K1 | `bookList` 返回 `JSON.stringify(整个数组)` | `列表大小:0`，明明有数据 | 返回**字符串数组** `out`，每条 `String(JSON.stringify(o))` |
| K2 | `@js:` 顶层写 `return` | `com.script.ScriptException: 返回的值无效` | 包 IIFE：`@js:(function(){...return x;})()` |
| K3 | 详情字段用自定义协议 `etbook://` | 请求失败，详情全空 | 必须真实 HTTP URL（载体文件 + query） |
| K4 | 搜索/详情共用同一载体文件 | 搜索结果被当详情解析 | 两个文件分开 + `bookUrlPattern` 只匹配详情那个 |
| K5 | `cache.put` 存 6.4MB | 读回 0 字节 | 大文件用 `cache.putFile` |
| K6 | `java.webViewGetSource` delayTime 不够 | 返回 `PENDING` | 按最长求解时间给（本例 26s） |
| K7 | ALTCHA payload 结构不全 | `423 captcha_invalid` | `{challenge:{parameters,signature},solution:{counter,derivedKey,time}}` |
| K8 | 每本书都重算 PoW | 每本多等 5 秒 | 缓存 `access_pass`（跨文件 24h 可复用） |
| K9 | 下载失败自动重试 | 405 越重试越久 | 只 Toast 提示，给手动出口 |
| K10 | 分类下拉只取 `parse-stats.top_categories` | 只有 20 个分类 | 从 `all-books.json` 去重统计（1000 个） |

---

## 9 双端验证记录

| 项 | LT（MCP + LAN 1122） | E（LAN 1125 + WS 1126） |
|---|---|---|
| 保存回读 | 10 字段 md5 ALL MATCH | 10 字段 md5 ALL MATCH |
| 搜索「三体」 | 12 条，字段全对 | 12 条，字段全对 |
| 详情页 | 书名/作者/分类/简介/按钮全对 | 同 |
| 下载直链 | 成功拿到 tv002 直链 | 同 |
| `check_source` | 1/1 通过 | — |
| ES5 兼容 | — | let/const/箭头/模板串 全 0 处 |

---

## 10 E 版 WS 调试的正确姿势（本次踩到）

`/bookSourceDebug` **不是连上就推日志**，必须**先发一条启动消息**：

```json
{"tag": "<bookSourceUrl>", "key": "三体"}
```

不发这条，握手 101 成功后**永远静默**（我卡在这里很久）。
`key` 支持 `关键词` / `--URL`（详情）/ `++URL`（目录）/ `::URL`（发现）。

沙盒环境跑 WS 客户端时，`websockets` 库会因内存不足被 OOM 杀（`signal 9`）；
改用**纯 `socket` 手写 RFC6455 帧**（约 60 行）即可，或 `run_in_background` 跑。

---

## 11 移植清单（遇到同类「静态 JSON 索引站」改这些就够）

1. `ET_LINES()` —— 站点线路（Pages / raw.githubusercontent / jsDelivr fastly+gcore）
2. `ET_get(Jv,'/all-books.json')` —— 索引路径与文件名
3. 索引字段映射：`title/author/category/link/formats`
4. 载体文件名：搜索/发现用一个、详情用另一个，并同步改 `bookUrlPattern`
5. 网盘类型：非城通则替换 `ET_ctfile`（无 PoW 的站直接取直链更简单）
6. 面板文案：索引体积、限速值、限流提示

成品：`examples/电子书宝库_jbiaojerry_github_io_文件源.json`
