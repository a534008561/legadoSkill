---
name: 方法-前端PoW读门SHA256挑战书源破解
description: 站点正文改前端JS动态加载+SHA256 PoW读门(challenge→base64url proof→unlock→Cookie clearance)的通用逆向与书源实现配方，附书海阁261119实战
aliases: [PoW读门, SHA256挑战, read-gate, queryReadPage, 正文动态加载, 书海阁改版]
---

# 前端 PoW 读门（SHA-256 挑战）书源破解配方

> 261119 书海阁(book.washai.net)站点改版实战提炼。跨站可复用：凡「章节页正文占位 loading + JS 调 API 取正文 + 需挑战」的站点均适用。

## 一、识别信号（先定性再动手）

章节页 HTML 出现以下任一，即说明正文不再 SSR 直出，旧 CSS 正文规则必然取空：

1. `#showReading`/`#content` 内是「正文加载中...」占位（`<div class="readGateLoading" id="readGateStatus">`）。
2. 底部有 `<script type="application/json" id="readPageBootstrap">{...,"readLocked":true}</script>`。
3. 页面引用 `reader_content.js`/`book_content_page.js` 之类 reader JS。

→ 去该 JS 搜 `ajax`/`fetch`/`challenge`/`unlock`/`digest`/`sha256`/`/book/query`，能找到完整协议。

## 二、四步协议（书海阁实测，模式通用）

| 步骤 | 请求 | 关键参数 | 返回 |
|---|---|---|---|
| ①取正文 | GET `/book/queryReadPage?bookId=&bookIndexId=&contentFormat=html` | 头见坑1 | `data.contentHtml`（readLocked:true 则需②） |
| ②挑战 | POST `/book/read/challenge` | body `bookId=&bookIndexId=` | `data.challenge` + `data.waitMs`(500) |
| ③证明 | 纯前端 SHA-256 | 输入=`"<前缀>/read-gate-proof/v1"+NUL+challenge+NUL+browserToken` | proof=SHA256 的 **base64url** |
| ④解锁 | POST `/book/read/unlock` | body `bookId=&bookIndexId=&challenge=&proof=` | Set-Cookie `novel_read_clearance`（expiresInSec=1200） |

⑤再调①，readLocked 变 false，contentHtml 出全文。

★关键：clearance Cookie 全站/长期有效——解锁任一章后 TTL(实测20分钟)内所有章节①直接返回正文。规则必须「先①，locked 才②③④⑤」，不能每章无脑全走。

## 三、三个必踩的坑

### 坑1：JSON API 头缺一即 403「请求无效」
必须同时带：`X-Browser-Token`(=Cookie novel_browser_token) + `X-Requested-With: XMLHttpRequest` + `Referer`=章节页完整URL + `Origin`=站点根 + `Accept: application/json, text/javascript, */*; q=0.01`。实测仅 token 无 Referer/Origin → 403；齐全 → 200。token Cookie 由任意 SSR 页 Set-Cookie 下发，冷启动访问首页/章节页自动获得，无需登录。

### 坑2：proof 的 base64url 与 NUL 分隔
分隔符是 `String.fromCharCode(0)`(NUL)，不是空格/竖线。`java.digestBase64Str(input,'SHA-256')` 返回标准 base64，须 `.replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/g,'')` 转 base64url。站点用 WebCrypto subtle.digest+btoa，语义一致。

### 坑3：给 java.ajax 单次请求加头 = UrlOption
`java.ajax(url+','+JSON.stringify({headers:{...},method:'POST',body:'...'}))`。源码 `AnalyzeUrl.kt`：`paramPattern=Pattern.compile("\\s*,\\s*(?=\\{)")`，URL 尾部 `,{...}` 解析为 UrlOption，headers 合并进 headerMap。这是唯一写法——`java.ajax(url, headerStr)` 两参不存在（报「找不到方法 ajax(string,string)」）。

## 四、书源实现骨架（ruleContent @js）

```js
@js:(function(){
  var url=String(baseUrl||''); // 内容环境 baseUrl=章节URL
  var m=url.match(/\/book\/(\d+)\/(\d+)\.html/);
  if(!m) return '<p>无法解析章节地址</p>';
  var bid=m[1],cid=m[2],base='https://book.washai.net';
  function fetch(api,isPost,body){
    var tk=String(java.getCookie(base,'novel_browser_token')||'');
    var H={'X-Browser-Token':tk,'X-Requested-With':'XMLHttpRequest',
           'Referer':base+'/book/'+bid+'/'+cid+'.html','Origin':base,
           'Accept':'application/json, text/javascript, */*; q=0.01'};
    var opt={headers:H};
    if(isPost){opt.method='POST';opt.body=body;
      opt.headers['Content-Type']='application/x-www-form-urlencoded;charset=UTF-8';}
    try{return String(java.ajax(api+','+JSON.stringify(opt))||'');}catch(e){return '';}
  }
  var tk=String(java.getCookie(base,'novel_browser_token')||'');
  if(!tk) java.ajax(base+'/book/'+bid+'/'+cid+'.html'); // 冷启动补 token
  var raw=fetch(base+'/book/queryReadPage?bookId='+bid+'&bookIndexId='+cid+'&contentFormat=html',false,'');
  var j=JSON.parse(raw); if(j.code!==200||!j.data) return '<p>加载失败</p>';
  var data=j.data;
  if(data.readLocked){
    var ch=JSON.parse(fetch(base+'/book/read/challenge',true,'bookId='+bid+'&bookIndexId='+cid));
    var wait=parseInt(ch.data.waitMs||0,10); if(wait>0&&wait<5000){var end=Date.now()+wait;while(Date.now()<end){}}
    var tk2=String(java.getCookie(base,'novel_browser_token')||'');
    var input='go-novel/read-gate-proof/v1'+String.fromCharCode(0)+ch.data.challenge+String.fromCharCode(0)+tk2;
    var b64=String(java.digestBase64Str(input,'SHA-256')||'');
    var proof=b64.replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/g,'');
    var ub='bookId='+bid+'&bookIndexId='+cid+'&challenge='+encodeURIComponent(ch.data.challenge)+'&proof='+encodeURIComponent(proof);
    fetch(base+'/book/read/unlock',true,ub);
    var raw2=fetch(base+'/book/queryReadPage?bookId='+bid+'&bookIndexId='+cid+'&contentFormat=html',false,'');
    try{var j2=JSON.parse(raw2);if(j2.code===200&&j2.data)data=j2.data;}catch(e3){}
  }
  var html=String(data.contentHtml||'').replace(/<script[\s\S]*?<\/script>/gi,'').replace(/<style[\s\S]*?<\/style>/gi,'');
  return html||'<p>本章暂无内容</p>';
})()
```

## 五、配套：搜索/发现提速与全局限速

- **搜索慢**：有 JSON 列表 API(如 `/book/searchByPage?keyword=&page=`)则改 `@js searchUrl` 注入头 + JSONPath 列表规则(`$.data.list`)，比 SSR 大页快一倍。JSON 对象在 Rhino 用 `result.get('key')` 取值。
- **发现不显示**：源码 `ExploreShowViewModel.loadCategories()` 会过滤 `url.isNullOrBlank()` 的项；静态 exploreUrl JSON 数组里**不要放空 url 的分组标题项**，每项都给真实 url。
- **取消全局 concurrentRate**：PoW 正文需多次内部请求，全局限速会乘倍拖慢；若站点无搜索限频(common.js 无 search_delay/setTimeout 节流)则删掉 concurrentRate。

## 六、交付前自检（本次踩坑）

1. **逐条 eval 语法自检**：MCP 保存巨 JSON 时手工转录 `@js` 极易漏括号。用 `eval(String(source.规则).replace(/^@js:/,''))`（eval_js 先补 `var result/baseUrl/key/page`）确认每条编译通过。本次 bookUrl 漏一个 `}` 导致全链搜索字段全空。
2. **debug 429 ≠ 规则错**：高频自测 unlock 触发读门冷却返回 429，真实阅读 20 分钟才解锁一次不会发生；规则内遵守 waitMs 即可。
3. **debug 日志只显示正文首段**：别因首段像 fallback 就误判，用 eval_js 直接跑规则返回全长交叉验证。
4. 冷启动(clear_cookies)后跑一次全链 debug，确认 token 自动补齐 + 正文完整。

---

## 七、追加：非标准 **850 状态码** + **SHA-1** 挑战 + **WebView Cookie 分离**（261213 网飞猫 ncat30）

> 同一个「前端 JS 挑战」家族的第二代变种。与本文前面 SHA-256 读门的差异都在**判活**与**Cookie 传递**上。
> 完整案例：[方法-cdndefend850挑战与WebView-CookieJar分离.md](方法-cdndefend850挑战与WebView-CookieJar分离.md)

### 7.1 ★差异一：状态码是 **850**，不是 403/503

```
HTTP/2 850
content-length: 6499
<!DOCTYPE html><html><head><meta charset='UTF-8'>
<title>Protected by cdndefend, verifying your browser...</title>
```

| 通道 | 表现 |
|---|---|
| `java.ajax` | **不抛异常**，直接返回 6499B 挑战页字符串 |
| `java.connect(...).code()` | 能读到 `850` |
| `java.get`（jsoup） | 同样返回挑战页正文 |

⇒ **`code()==200` 判活必假阴性**；`length>500` 也判不出来（挑战页 6499B 比很多真页面大）。
唯一可靠判据：

```js
function NC_isChal(t){
  var s=String(t||''); if(!s) return false;
  var head=s.substring(0,900);
  if(head.indexOf('cdndefend')>=0) return true;
  if(head.indexOf('verifying your browser')>=0) return true;
  if(s.length<9000 && head.indexOf('Protected by')>=0) return true;   // ★ 长度上界防误判
  return false;
}
```

★ 那个 `s.length<9000` 不是随手写的：正常页 76~544KB，挑战页固定 6499B；去掉上界后，
任何正文里出现 "Protected by" 广告文案的真页面都会被误判成挑战页。

### 7.2 ★差异二：SHA-1 工作量证明，**比对下标由首字符决定**

```js
const a0_0x2a54=['231037D759972E3EA44694862DFBCFDD3A394421','cdndefend_js_cookie=','array'];
let c=a0_0x4457('0x2');          // 40 位大写 hex
let n1=parseInt('0x'+c[0x0]);    // ★ 首字符的 hex 值 = 比对下标（不是 0，不是末位）
while(true){
  let s=s1['array'](c+i);        // sha1( c + i ) 字节数组
  if(s[n1]===0xb0 && s[n1+1]===0xb){ document.cookie='cdndefend_js_cookie='+c+i+'; path=/'; break; }
  i++;
}
```

- 目标是**两个连续字节 `0xB0, 0x0B`**（小端 `0x0bb0`）。
- `s1.array(x)` = 字符串按 UTF-16 code unit 截低 8 位后 sha1（`c+i` 全 ASCII，等价 UTF-8）。
- 解出的 cookie 值 = **原串 c + 递增数字**，写 `cdndefend_js_cookie`。
- 实测迭代 84,498 次命中；Rhino 里约 1s，400000 次上限足够。

Legado 实现：

```js
function NC_solve(java, html){
  var m=/const\s+a0_0x2a54\s*=\s*\['([0-9A-Fa-f]{20,80})'/.exec(String(html||''));
  if(!m) return '';
  var c=m[1], n1=parseInt(c.charAt(0),16), p=n1*2;
  for(var i=0;i<600000;i++){
    var hex=String(java.digestHex(c+i,'SHA-1'));       // ★ (data, algo)
    if(hex.length>=p+4 && hex.substr(p,4)==='b00b') return c+i;
  }
  return '';
}
```

★ `java.digestHex('SHA-1','abc')` 会抛
`NoSuchAlgorithmException: no such algorithm: abc for provider BC`（把 abc 当算法名）——
**签名是 `digestHex(data, algorithm)`**。这个参数顺序坑与 `yutinglu` 那次是同一个（见
[方法-yutinglu主协议精确解密与Rhino-digestHex双坑.md](方法-yutinglu主协议精确解密与Rhino-digestHex双坑.md)）。

### 7.3 ★★差异三：**WebView 的 Cookie 与 OkHttp CookieJar 不共享**

这是本次最隐蔽的坑，与前面所有 CF/WAF 案例都不同：

| 通道 | 带挑战票据时 |
|---|---|
| `java.ajax`（OkHttp + CookieJar） | 200，130KB 真页面 ✅ |
| `cookie.setCookie()` 后 `java.getCookie()` | 能读回票据 ✅ |
| **正文页内 `XMLHttpRequest` 同源 GET** | **850 挑战页 6499B** ❌ |

根因：`WebViewActivity.onPageFinished` 只做**单向**回写
`CookieStore.setCookie(url, CookieManager.getCookie(url))`（WebView → CookieJar）；
**CookieJar 的票据不会反向进入 WebView 的 CookieManager**。
自绘播放器页面跑在 WebView 里，页面内 XHR 用的是 WebView Cookie 存储 ⇒ 没票 ⇒ 850。

**解法：`preloadJs` 里把票据同步写进 `document.cookie`**

```js
// preloadJs
try { window.__NC_JAVA = java; window.__NC_SRC = source; window.__NC_CACHE = cache; } catch (e) {}
try {
  var host = 'https://www.ncat30.com';
  try { host = String(source.get('nc_host') || '') || host; } catch (e0) {}
  var ck = '';
  try { ck = String(java.getCookie(host.replace(/\/+$/,'') + '/')); } catch (e1) {}
  var m = /cdndefend_js_cookie=([0-9A-Fa-f]+)/.exec(ck);
  if (m) { document.cookie = 'cdndefend_js_cookie=' + m[1] + '; path=/'; }
} catch (e2) {}
```

实测：写入后同一页面同源 XHR → **200 + 794KB 播放页**，`m3u8` 直接可取。

★ 可复用推论：**凡是「CookieJar 里明明有票、页面内请求却仍要验证」的站，都是这个分离问题**，
不要去怀疑 UA / Referer / TLS 指纹（那是本文前面 CF 案例的思路，在这里是错的方向）。

### 7.4 ★差异四：`header` 的 `<js>` 里**绝对不能发请求**

第一版把「挑战求解」写进 `header` 的 `<js>`（想每次请求自动带票），结果无限递归：

```
header(<js>) → NC_ensure → java.ajax → AnalyzeUrl.init → source.getHeaderMap() → header(<js>) → ...
```

`AnalyzeUrl.init` 里 `headerMapF ?: source.getHeaderMap()` 是**同步**调用的，ajax 又新建 AnalyzeUrl。
现象：**列表加载卡死 10s+ 然后返回挑战页**（WS 实测 10.2s），很容易误判成"站点慢"。

正解：

- `header` 只拼**静态头** + 从 `java.getCookie()` 读**已有**票据（只读，不发请求）。
- 求解与重取统一放 `ruleArticles` / `ruleContent` 的 `@js`（那里 `java` 是 AnalyzeRule，ajax 安全）。
- **最稳的是 header 完全不写 `Cookie`**：`enabledCookieJar=true` 时 `AnalyzeUrl.setCookie()` 会自动合并
  CookieJar 票据；手写死旧票反而可能干扰（`mergeCookies` 行为随版本有差异）。

### 7.5 本次落地参数

| 项 | 值 |
|---|---|
| 站点 | `https://www.ncat30.com`（网飞猫） |
| 挑战 | `cdndefend`，HTTP 850，SHA-1 PoW，cookie 名 `cdndefend_js_cookie` |
| 求解耗时 | 84,498 次迭代 / 约 1s（Rhino） |
| 票据寿命 | 实测 >6h（未做长周期压测，勿依赖） |
| 成品 | `examples/网飞猫_ncat30_订阅源.json`（62KB，type=0 自绘播放器） |
