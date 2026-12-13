# 方法：混淆变量签名 POST 的 XHR-hook 对照法与 MCP 发现页开关回退（261123 岁月小说 zzhhwy）

## 适用范围
站点把搜索做成 `/api/search` POST，参数是一批服务端每次随机下发的混淆变量（vw/abw/.../bgt/sign），典型如 dzrjk 家族、m.zzhhwy.com（岁月小说手机版）。本经验记录了照搬兄弟站模板仍失败时的定位方法。

## 一、坑：参数顺序也会参与签名校验（同族不同站行为不一致）
- dzrjk 模板把 `q` 放在 body **最后**可以搜到结果；zzhhwy 同样代码却永远返回 `{"code":0,"msg":"","data":{"search":[]}}`。
- 用 XHR hook 抓站点自身请求，发现 zzhhwy 的 `common.js` 里 `params={'q':keyword,'vw':...,'sign':sign}`，**q 在第一位、sign 在最后**。改为按 JS 定义顺序拼 body 后逻辑与站点完全一致。
- 结论：混淆变量签名站不要假设"参数顺序无所谓"，**必须让 body 顺序与站点 JS 的 params 字面量顺序一致**，兄弟站模板只能当骨架。

## 二、通用诊断：hook XHR.send 拿站点自身的 POST body（ground truth）
在 `java.webView(null, 搜索页URL, js)` 里注入：
```js
(function(){
  var cap={};
  var os=XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.send=function(b){
    cap.body=b;
    var s=this;
    this.addEventListener('load',function(){cap.res=s.responseText;});
    return os.apply(this,arguments);
  };
  book.search();                    // 站点自己的搜索函数
  return 'BODY='+cap.body+'|RES='+cap.res;
})()
```
一次调用即可同时拿到站点真实 body（顺序、sign、bgt 截断形态）和响应，直接和自己书源生成的 body 逐字符对比。比"改一个参数试一次"快且不会把 IP 打进风控。

## 三、WebView 单次同步取响应的技巧
- 页面用 zepto 时 **`$.ajaxSetup` 不存在**，不能靠它设同步。
- 可在注入 JS 里 hook `XMLHttpRequest.prototype.open`，强制第三参为 `false`：
  `XMLHttpRequest.prototype.open=function(m,u,a){return oo.call(this,m,u,false);};`
  这样 `book.search()` 内所有 XHR 同步完成，同一次 `webView` 调用即可读到 `cap.res` 和渲染后的 DOM。
- 本环境 `window.legado` 不存在；`setTimeout(function(){window.legado.getHTML(...)},N)` 只会返回 timer id，异步回读法在 LegadoTeam 版不可用。

## 四、工具细节
- `java.post(url, body, headers)` 返回 **jsoup Connection.Response**，需 `.body()` 取字符串；不是 String。
- `java.ajax(Object)` 单参支持 `url + ',' + JSON.stringify(opt)`，可在 `eval_js` 里模拟书源规则发出的 POST（空白书源时 UA 为桌面 Chrome，需在 opt.headers 显式补 UA）。
- MCP `get_http_log` 会把 `sign`、`Cookie` 等敏感值显示为 `[redacted]`；要看真实 sign 必须在 `eval_js` 里直接 `java.ajax` 抓原始 HTML。
- **MCP `save_source` 保存后 `enabledExplore` 会被强制回退为 `false`**（即使入参里写 `true`）；需要发现页时必须用 LAN `POST /saveBookSource` 再保存一次，回读确认 `enabledExplore:true`。
- MCP `debug_source` 的 `key=章节URL` 只走"详情→目录"，不会走正文调试；`key=详情页URL` 则会串起详情→目录→正文全链路；`key=::发现页URL` 调试发现页。

## 五、限频判别
- 连续搜索后，**站点自身 webView 请求也会返回 `{"code":1,"msg":"搜索太频繁，请在 3 秒后再重新搜索"}`**，清 Cookie 也无效 ⇒ 属于会话/IP 级累积风控，不是书源参数问题。此时停止搜索类请求，间隔数分钟后再实测；书源侧 `concurrentRate` 用毫秒（如 `1/3000`）。
- 校验失败伪装空结果（code=0 + 空数组）与限频（code=1 + msg）是两种不同状态，调试日志要分清。

## 六、本次成品与验收
- `/workspace/zzhhwy/成品/岁月小说_m.zzhhwy.com.json`，MCP + LAN(1122/1125) 已落库。
- 实测通过：详情字段、目录 278/582 章单页全量、正文 `#text` 无广告、发现页 30 本且字段正确；搜索规则按站点 JS 对齐但受站点风控未能在 App 内跑出结果。

## 七、续篇（261123 同一站点）：OkHttp 通道被 TLS 指纹/IP 风控时的 WebView 搜索范式
- **现象**：站点自身 JS 生成的 POST body，用 `java.ajax(url+','+JSON.stringify(opt))`（OkHttp）重放恒返回 `code:0` 空结果；把**同一 body** 在 WebView 内用同步 XHR 发出却返回合法响应（当前是被限频 `code:1`）。headers、Cookie 都已对齐，差异只剩网络栈 ⇒ 站点按 TLS 指纹/IP 区分原生请求与浏览器请求。
- **诊断法**：hook `XHR.send` 捕获站点 body（只捕获不发送），然后分别用 OkHttp 与 WebView 同步 XHR 重放同一 body 对照；注意 hook 后必须 `XMLHttpRequest.prototype.send=os` 恢复原型，否则自己的重放请求也被拦截（曾因此得到空 responseText）。
- **`webView:true` URL 选项不可用于本场景**：POST 时 body 没被 BackstageWebView 发出（服务端回「请输入搜索关键字」），GET 带 query 同样不被接受。只能走 `java.webView(html,url,js)` 里注入同步 XHR。
- **可复用实现（bookList @js）**：
  1. `searchUrl` 改为轻量 GET：`https://站点/user/search.html?q={{key}}`
  2. `java.ajax` 抓搜索页 → `html.replace('<script>book.search()</script>','')` 去掉自动搜索
  3. `java.webView(html2,url,js)` 注入：hook `XHR.send` 捕获站点 body 并阻止发送 → `book.search()` → 恢复原型 → 同步 XHR 发一次 → 返回 `x.responseText`
  4. `JSON.parse(res)` → 映射为 **JS 对象数组** `return out;`
- **Legado 规则 JS 三条铁律（本次踩全）**：① 规则 @js **禁止顶层 `return`**，必须 `(function(){...})()` 包裹；② `bookList` 的 @js 环境**没有 `key` 变量**，从 `baseUrl` 正则提取 `q=`；③ `bookList` 返回 **JS 对象数组**时，后续字段可用 JSONPath `$.book_name` 解析；返回 JSON **字符串**则列表恒为 0。
