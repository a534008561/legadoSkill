# 方法 - cf_clearance 在，OkHttp 仍 403：WebView 页内同源 XHR 通道

> 261210 越南·Dịch Tiếng Hoa（dichtienghoa.net）v12 实战提炼。  
> 典型症状：登录面板过盾后浏览器已进入站点首页，但搜索/发现列表仍为空，日志仍是 `Just a moment`。  
> 关键结论：**CookieStore 里明明有 `cf_clearance`，OkHttp 也照样 403；同一张票在系统 WebView 里发同源 XHR 却 200。**  
> 这不是“没拿到票”，而是 **CF 把票绑到了 WebView 的 TLS/浏览器指纹**，OkHttp 复用不了。

---

## 一、症状与误判

| 观察 | 容易得出的错误结论 |
|---|---|
| 过盾后浏览器能打开首页 | “盾已经过了，Cookie 已生效” |
| `get_cookies` 里能看到 `cf_clearance` | “票在，所以不是盾的问题” |
| 搜索/发现仍空，日志 `Just a moment` | “书源规则写错了 / 站点改版了” |
| 换 WebView UA、桌面 UA 仍 403 | “UA 不对” |
| 加 `dnsIp` 仍 403 | “还要换 DNS/TLS 线路” |

**实际根因**：`cf_clearance` 的校验不只看 Cookie，还看**签发它时的客户端指纹**。  
Legado 的 WebView 和 OkHttp 是两套网络栈：WebView 过盾拿到的票，OkHttp 拿去用会被 CF 判为“票与指纹不匹配”，重新挑战。

---

## 二、对照实验（应用内 `eval_js`，同一书源身份）

站点：`https://dichtienghoa.net`，接口：`GET /api/models/story?sort=updatedAt:desc&page=1&pageSize=1`

| # | 通道 | 结果 |
|---|---|---|
| A | OkHttp + 书源 header（移动 UA + Origin + Referer + x-csrf-token） | **403 `Just a moment`** |
| B | OkHttp + `java.getWebViewUA()` 作 UA | **403 `Just a moment`** |
| C | OkHttp + 桌面 Chrome UA | **403 `Just a moment`** |
| D | WebView 直接打开 API URL（`webView:true` + `document.body.innerText`） | 403 **`API access forbidden from public`**（站点自己的门禁，不是 CF） |
| E | WebView 打开首页，页内 `XMLHttpRequest` 打 API | **200 JSON** ✅ |
| F | WebView 打开 `/robots.txt`，XHR 带内联 `_csrfToken` | **200 JSON** ✅（比首页快约 1s） |

**结论**：
1. 票在不在与 OkHttp 能不能用是两件事；不要再用 `cf_clearance` 是否存在判断“过盾成功”。
2. WebView 直接导航 API 不行——站点 API 门禁要求**同源页内 XHR**（有 Referer、有 `x-csrf-token`）。
3. 正确通道是：**WebView 加载一个同源轻页面 → 页内同步 XHR → 返回纯 JSON**。

---

## 三、可复用代码模板（书源规则内）

### 3.1 `WX(list)`：一次 WebView 加载，批量同源 XHR

```js
function WX(list){
  // list: [{p:'/api/...', m:'GET'|'POST', b:'{"..."}'}]
  var tk=''; try{ tk=String(java.getCookie(HOST+'/','_csrfToken')||''); }catch(e){}
  var code="(function(){var ps="+JSON.stringify(list)+";var t="+JSON.stringify(tk)+";var r=[];"
    +"for(var i=0;i<ps.length;i++){var q=ps[i];try{"
    +"var x=new XMLHttpRequest();x.open(q.m||'GET',q.p,false);"
    +"x.setRequestHeader('Accept','application/json');"
    +"if(t){x.setRequestHeader('x-csrf-token',t);}"
    +"if(q.m==='POST'){x.setRequestHeader('Content-Type','application/json');}"
    +"x.send(q.b||null);r.push(String(x.status)+'|'+String(x.responseText));"
    +"}catch(e){r.push('0|'+e);}}return JSON.stringify(r);})()";
  var opt={webView:true,webViewDelayTime:300,timeout:45000,webJs:code,
           headers:{'Accept':'application/json'}};
  var b='';
  // 引导页用 /robots.txt：同源、极轻；CSRF token 已内联，不依赖页面脚本
  try{ b=String(java.ajax(HOST+'/robots.txt,'+JSON.stringify(opt),50000)||''); }catch(e){ b=''; }
  var arr=null; try{ arr=JSON.parse(b); }catch(e){ arr=null; }
  if(!arr){ // robots 被拦/404 时退回首页（首页会种 _csrfToken）
    try{ b=String(java.ajax(HOST+'/,'+JSON.stringify(opt),50000)||''); }catch(e){ b=''; }
    try{ arr=JSON.parse(b); }catch(e){ arr=null; }
  }
  var out=[];
  if(arr){
    for(var i=0;i<arr.length;i++){
      var s=String(arr[i]||''); var k=s.indexOf('|');
      var st=k>0?s.substring(0,k):''; var bd=k>0?s.substring(k+1):'';
      out.push(st==='200'?bd:'');
    }
  }
  return out;
}
```

### 3.2 `api()`：OkHttp 优先，失败自动切 WebView

```js
function okObj(b){ try{ var o=JSON.parse(String(b||'').trim()); return (o&&typeof o==='object'&&!o.error)?o:null; }catch(e){ return null; } }
function wvMode(){ try{ return (new Date().getTime()-Number(source.get('dthWvTs')||0))<1800000; }catch(e){ return false; } }
function wvHit(){ try{ source.put('dthWvTs',String(new Date().getTime())); }catch(e){} }
function http(path,method,body){ /* 普通 java.ajax，source.header 自动带 UA/Origin/Referer/x-csrf-token */ }
function api(path,method,body){
  var b='';
  if(!wvMode()){ b=http(path,method,body); if(okObj(b)) return b; }
  var w=WX([{p:path,m:method||'GET',b:body||''}]);
  if(w.length&&w[0]){ wvHit(); return w[0]; }
  if(wvMode()){ b=http(path,method,body); }
  return b;
}
```

- 成功一次后写 `dthWvTs`，30 分钟内优先 WebView，避免每次都先吃一个注定 403 的 OkHttp。
- 30 分钟后自动再试 OkHttp；站点放开盾或换网络后可无感恢复。
- `source.put` 在规则作用域可用；不要在 `jsLib` 共享作用域里做这些（部分版本 `java.ajax` 会静默失败）。

---

## 四、落地范围（v12 实测）

| 规则 | 改法 | 结果 |
|---|---|---|
| `searchUrl` | 保持 API URL；`ruleSearch.bookList` 解析失败时 WX 兜底 | 20 条 |
| `exploreUrl` | 保持 API URL；`ruleExplore.bookList` 同上 | 20 条 |
| `ruleBookInfo.init` | `api()` 统一兜底 | 1210 章 / 详情正常 |
| `ruleToc.chapterList` | `api()` 兜底；每页一次 WX | 1210 章 / 5 次请求 |
| `ruleContent.content` | `api()` 兜底；GET 正文 + POST 重抓 | 中文正文完整 |
| 列表中文名补查 | 一次 WX 批量 11 个详情 XHR | 11 本补齐（约 14s，站点详情接口慢） |
| 登录面板 | `DTH_check` 分别测 OkHttp / WebView；`DTH_pass` 过盾后打真实 API 复测 | 不再“首页能开=过盾成功” |

**双端实测**：
- LegadoTeam：搜索 20 条 / 详情 1210 章 / 目录 1210 章 / 正文完整
- Legado-E（WS 1126）：搜索 20 条 / 目录 1210 章 / 正文完整

---

## 五、坑位清单

1. **不要用首页 HTML 判断过盾成功**。首页 200 不代表 API 能过；必须打一个真实 API 看 JSON。
2. **不要用 `cf_clearance` 是否存在判断过盾成功**。票在也可能因指纹不匹配被 403。
3. **不要让 WebView 直接导航 API URL**。会得到站点门禁 `API access forbidden from public`；必须同源页内 XHR。
4. **引导页优先 `/robots.txt`**。它比首页快约 1s；但 robots 不种 `_csrfToken`，必须把 token 内联进 `webJs`。
5. **GET 也建议带 `x-csrf-token`**。详情/目录接口实测无 token 会 403 `Invalid CSRF token`。
6. **POST 的 body 要作为 JSON 文本嵌入**。`x.send(q.b||null)`，不要二次 `JSON.stringify` 成带引号的字符串。
7. **`webJs` 里返回 `status|responseText`**，外层再 `JSON.parse`；不要直接返回 `document.body.innerText`（JSON 会被 `<pre>` 包一层）。
8. **WebView 通道不进 OkHttp HTTP 日志**。日志里看不到 `/api/` 请求是正常的，别误判“请求没发出”。
9. **`webView` 调用会占用 WebView 池**。批量补查用一次 `WX([...])` 串行 XHR，不要并发多个 `java.ajax({webView:true})`。
10. **E/LT 都支持 `webView:true + webJs`**（AnalyzeUrl 同源实现），但 E 的 WebView 指纹/超时行为可能不同；双端都要实测。

---

## 六、与既有文档的关系

- 旧结论 [`方法-dnsIp绕过CF的TLS指纹拦截.md`](方法-dnsIp绕过CF的TLS指纹拦截.md) 与 v11 的“删 dnsIp 后 OkHttp 直通”都只覆盖了“票能被 OkHttp 复用”的前提。
- 本文补的是**票不能被 OkHttp 复用**的场景：`cf_clearance` 存在但绑定 WebView 指纹。
- 与 [`方法-CF盾双版本行为差异与书源运行时自适应.md`](方法-CF盾双版本行为差异与书源运行时自适应.md) 的“指纹放行型”区别：  
  - 指纹放行型：WebView 无感放行、**不签发票**，OkHttp 被挑战；  
  - 本文场景：WebView 签发了票，但票只对 WebView 指纹有效，OkHttp 仍被挑战。  
  两者最终解法都指向 **WebView 通道**，但本文必须用**页内 XHR**，不能直接导航 API。
- 站点案例：[`examples/越南_Dich Tieng Hoa.md`](../examples/越南_Dich%20Tieng%20Hoa.md)
