# 方法-站点自建土盾与CF盾双域名切换体系（西瓜书屋蓝本）

> 261029 实战沉淀。站点特征：主域名挂 Cloudflare managed challenge（搜索路径必中），但同站另一个域名（.net）只挂**站点自建土盾**（nginx 层 WAF），土盾是纯客户端算术题、Cookie 值恒定。核心打法：**登录面板做域名切换按钮，切到免CF域名 + 自动种土盾Cookie**，全站免验证。

## 一、站点土盾 vs CF 盾甄别

| 特征 | 站点自建土盾 | Cloudflare managed challenge |
|---|---|---|
| 页面标题 | 「安全验证」（站点自制样式） | 「Just a moment...」（CF 标准页） |
| 标记 | 无 `_cf_chl_opt` | `window._cf_chl_opt` 存在 |
| 过盾方式 | **JS 客户端算题后设 Cookie，值恒定**（如 `nginx_waf_passed=1`），服务端只查 Cookie | 必须真浏览器环境跑 JS 挑战，`cf_clearance` 与 IP+UA 绑定 |
| 破法 | 直接带 Cookie 请求即可，**无需过盾** | 只能 `java.startBrowserAwait` 弹内置浏览器人工过 |
| 判别代码 | `r.indexOf('安全验证')>=0` | `r.indexOf('Just a moment')>=0 \|\| r.indexOf('_cf_chl_opt')>=0` |

**土盾 Cookie 直接写进书源 header 也能过**（`{"Cookie":"nginx_waf_passed=1"}`），但注意：写死在 header 会影响同源其它 Cookie 场景，放登录面板按需种更干净。

## 二、多域名切换体系设计（登录面板）

### 2.1 域名清单与性质（实测）
- 主站 `https://www.xiguashuwu2.com`：全站 CF，搜索路径 `/search/*` 必弹 managed challenge（HTTP 403）
- 备用 `https://www.xiguashuwu.net`：仅土盾，带 `nginx_waf_passed=1` 全站直连，**搜索免验证**
- 备用 `http://www.xiguashuwu.com`：仅土盾（同上），http 明文
- 站内宣称的「新域名」跳转链：`.com` 带 cookie 访问 → 302 → `.net`（真实线路是 .net）

### 2.2 loginUrl 函数组（两版通吃写法）
```
function xgHosts(){ return ['https://www.xiguashuwu2.com','https://www.xiguashuwu.net','http://www.xiguashuwu.com']; }
function xgHost(jv,sv){ /* getVariable 校验白名单，非法回落 getKey */ }
function xgSet(jv,sv,u){
  sv.setVariable(u);                 // 存当前域名
  jv.setCookie(u,'nginx_waf_passed=1'); // 种土盾Cookie
  ...toast
}
```
- ★★★按钮 action **调用侧必须传环境真实绑定名**：`action:"FQ_xxx(java,source)"` + loginUrl 里 `function FQ_xxx(java,source){}`；首版写 `FQ_xxx(jv,sv)`（自造参数名）→ action 环境无此标识符 → ReferenceError 被 runCatching 吞 → **点击无反应**（261029 真机踩坑）；action 环境绑定 = java(SourceLoginJsExtensions)/source(BaseSource)/cookie(CookieStore)/baseUrl(=getKey)，**JsExtensions 没有 setCookie，种 Cookie 用绑定 cookie.setCookie**
- viewName 动态文本（`'🌐 当前：'+(source.getVariable()||source.getKey())`）让按钮实时显示当前域名

### 2.3 全站跟随的关键：规则全部用相对路径
`searchUrl: "/search/{{key}}"`、`exploreUrl: "/category/N/{{page}}.html"`、目录章节 `href` 原样返回相对路径 —— Legado 的 `isUrl` 会按**当前书源 URL**拼绝对地址，切域名后书架旧书/搜索/发现全部自动跟随新域名，无需迁移书架。

## 三、searchUrl 动态域名（可选进阶）
若希望 searchUrl 也显式跟随：`searchUrl` 用 `@js:` 返回完整 URL（`xgHost()` + '/search/' + key）。代价：@js 环境里 source 可用但 cookie 对象不可用，种 Cookie 需在登录面板完成。相对路径方案已够用，此进阶仅当站点行为差异大时用。

## 四、CF 盾的 loginCheckJs 正确姿势（修复 LT 版丢关键词 bug）
旧写法 `cookie.removeCookie(url)` + `startBrowserAwait(url+"/search/","")` 两大坑：
1. removeCookie 把刚过的 cf_clearance 删了 → 每次都重新过
2. 弹 `url+"/search/"`（空搜索页）→ 过完盾回到搜索页，**原关键词请求不会重放**，用户看到的是空搜索页
正确写法：**弹 `baseUrl`（本次带关键词的真实请求 URL）**，过盾后 refetch 重放的就是关键词搜索页：
```
if(b.indexOf('Just a moment')>=0||b.indexOf('_cf_chl_opt')>=0){
  java.toast('触发CF盾，弹出浏览器验证');
  return java.startBrowserAwait(u,'西瓜书屋·人机验证'); // u=baseUrl（含关键词）
}
```
**不要 removeCookie**。cf_clearance 通过一次长期有效（IP+UA 不变时）。

## 五、正文三形态适配器（本站独有反爬，附通用判据）

| 形态 | 判据 | 处理 |
|---|---|---|
| 静态页 | `id="C0NTENT"` 且 nrid=='C0NTENT' | 直接切容器拼 `<div><p>...</p></div>` 块 |
| UpWz 乱序页 | `nrid="随机大写"` + `<meta name="client" content="base64">` + `codeurl="N"` | meta base64 → split(/[A-Z]+%/) 得序号数组 → `slots[v - Math.ceil((i+1)%code)] = 第i块` → 按下标顺序拼 |
| AES 页 | `newcon=decodeURIComponent("密文")` + `d(newcon,"passphrase")` | md5(passphrase) 前16=**iv** 后16=**key**（与直觉相反！），`java.createSymmetricCrypto('AES/CBC/PKCS5Padding', key, iv).decryptStr()`，页内 `meta client` = md5[8:24] 可自校验 |
| 空干扰页 | AES 解出只有空 div（如第3页） | 自然空，无害 |

**坑**：`md5.substring(0,16)` 是 **iv**、`substring(16)` 是 **key**——按页面 JS `d = Utf8.parse(b.substring(0,16))` 传给 `iv` 参数、`e = Utf8.parse(b.substring(16))` 传给 key。反了解出来是乱码且 PKCS7 unpad 报错。

**块匹配正则**：`/<div><p[\s\S]*?<\/p><\/div>/g`（正文块全部这个形态）；广告块剔除判据放循环内（`本站新` / `si m i` 间隔域名）。

## 六、广告清理正则（simishuwu 间隔变体全覆盖）
站点广告域 `simishuwu.com` 会以 `?s i mi sh u w u .com`、`si m i s h u wu. c o m` 等空格/点变体出现：
```
out.replace(/[\?？\s]*s[\s\.．]*i[\s\.．]*m[\s\.．]*i[\s\.．]*s[\s\.．]*h[\s\.．]*u[\s\.．]*w[\s\.．]*u[\s\.．]*c[\s\.．]*o[\s\.．]*m[\s\.．]*/gi,'')
```

## 七、字图（wzbodyimg）现状
正文敏感字为站内图 `wzbodyimg/<hash>.png`，**哈希会被站点轮换**（旧版 48KB 置换表全失效），无法自动映射文字，按原图显示（Legado 内联小图渲染为图片）。需要文字化的用户自行在替换净化补映射。

## 八、排查工具链速查
- **App Web API 全链路实测**（MCP 断连时的替代通道）：`POST /saveBookSource`（单对象 JSON）、`POST /saveBook`（加书）、`GET /refreshToc?url=`、`GET /getBookContent?url=&index=`，鉴权头 `x-legado-token`；`/saveSource` 收单对象、`/saveBookSource` 在 LT 里也收单对象（数组会「转换源失败」）
- **探针法**：正文 content 换成 `throw new Error('XG '+变量)`，errorMsg 会带回全部中间值（pglen/各 indexOf/块数）——比 java.log 快且不需要 MCP
- **缓存坑**：App 正文按 bookUrl+index 落盘缓存，改规则后旧章仍读缓存；用**未读过的 index** 验证新规则，或换测试书
- `deleteBook` 不清内容缓存文件，同名书重加仍命中旧缓存

## 九、check_source 对 CF 站的行为（预期内 FAILED）
`/startBookSourceCheck`（需传完整书源对象数组+keyword，否则报「书源尚未保存或设备版本已变更」）对挂 CF 盾的书源**必然 FAILED**：detail=`js失效 | 校验失败: Wrapped java.util.concurrent.CancellationException: source verification cancelled`，抛点在 loginCheckJs 的 `java.startBrowserAwait` 行。这是**预期内行为不是书源错误**——校验器是无 UI 后台管道（CheckSourceService），SourceVerificationHelp 的 isActive/coroutineContext 检查会立即取消浏览器验证。CF 站的最终判定以真机搜索为准（业务 API 全链路已实测通过）。

## 十、正文 content <js> 的输出结构铁律（本次最重要新知）
同一个算法，**顶层裸语句 + 末尾表达式返回**会在真机上丢返回值（探针实测：算法各步全对、变量 out 有值 3415 字节，但 getString 拿到空 → ContentEmptyException 且无任何报错）；**IIFE + return** 版本直接成功。踩坑指纹：沙盒/node 验证通过 + App 内探针变量有值 + 正式规则返回空 = 输出结构问题。**写 content <js> 一律用 `(function(){ ... return out; })()` 结构**。附带：诊断时把 content 临时换成 `throw new Error('XG '+变量)`，errorMsg 会带回全部中间值（比 java.log 快，不需要看日志通道）。

## 十一、真机两轮报障复盘（261029 晚）

### 11.1 登录按钮点击无反应
根因=action 调用侧传了**自造参数名** `FQ_xg_now(jv,sv)`——action 环境（BaseSource.evalJS）绑定的标识符是 `java`/`source`/`cookie`/`baseUrl`，`jv/sv` 不存在 → ReferenceError 被 `runCatching` 吞 → UI 无任何反应。修法：`action:"FQ_xg_now(java,source)"` + `function FQ_xg_now(java,source){}`。种 Cookie 用绑定 `cookie.setCookie`（JsExtensions 没有 setCookie 方法）。

### 11.2 正文 ReferenceError: "out" 未定义
algo JS 里 `out` **没有 var 声明**：try 内 AES 分支抛异常时 out 尚未赋值，catch 里 `String(out||'')` 读未声明变量 → 二次 ReferenceError 直接冒给用户。**node 测试桩里有 `var out=''` 所以沙盒全绿、Rhino 真机炸**——测试桩与生产代码必须同源（直接从书源 JSON 提取 JS 测，不要手抄）。铁律：**IIFE 内跨 try/catch 的变量全部顶部 var 声明**。

### 11.3 正文第四形态：明文容器干扰页（《全班地铁求生》p3 实锤）
页面上 nrid≠C0NTENT、`meta name="client"`、`codeurl`、`newcon=decodeURIComponent(...)` 全套反爬标记齐全，但 **nrid 容器里直接就是明文正文块**，newcon 密文是空壳载荷（解出来只有一个空 div）。若按 UpWz 解 b64 序号会得乱序错文（不报错、纯静默错文，比报错更危险）。**判据要落在「容器内有没有明文」而不是「页面有哪些标记」**。

### 11.4 最终正文算法（四层判据，v3 落库版）
```
1. nid=='C0NTENT'                              → 静态拼块
2. plainLen<10 且有 newcon=decodeURIComponent  → AES 解密（newcon 空壳干扰页）
3. b64序号数==块数 且 plainLen>=10              → UpWz 乱序还原（slots[v-(i+1)%code]）
4. 否则（有明文但无 UpWz 特征）                  → 直接拼块
```
plainLen=容器内所有块去标签去空白后的总字符数。单章可以四页混用全部形态（实测 p1 静态/p2 乱序/p3 明文干扰/p4 乱序，17686B 无缝拼接），**每页独立判定即可**。

## 十二、CF「弹窗直进无验证」死循环 → searchUrl webView:true 正解（261029 晚2）

### 12.1 现象与定性
真机每次搜索都弹内置浏览器，但打开即进真实页面、**没有任何验证过程**，多次如此。定性：**指纹放行型 CF**——只按 TLS/HTTP2 指纹挑战 OkHttp 客户端，对真实 WebView 指纹直接放行；且无感放行**不签发 cf_clearance**（没有挑战就没有盾票）⇒ `startBrowserAwait` 人工验证路线永远死循环：验证窗口里 WebView 被放行 → 关窗 → OkHttp 重新请求 → 又被指纹挑战 → 又弹窗。

### 12.2 正解：搜索直接走 App 内置 WebView 通道
searchUrl 加 URL 选项：
```
/search/{{key}},{"webView":true,"webViewDelayTime":2500}
```
源码链（AnalyzeUrl.useWebView()）：GET+webView → `BackstageWebView(url).getStrResponse()`——后台 WebView 直接加载搜索页，**WebView 指纹被 CF 放行 → 直接拿到真实搜索结果 DOM**；WebView 的 Cookie 由 onPageFinished 自动落 CookieStore。`webViewDelayTime:2500` 给 CF JS 探测与页面动态渲染留时（BackstageWebView 无注入 JS 时默认只等 900ms；本站搜索结果是页面 JS 动态生成的，须留足）。

### 12.3 配套
- loginCheckJs 保留挑战页检测：WebView 通道若仍拿到 `Just a moment/_cf_chl_opt`（CF 强制交互场景）才 `startBrowserAwait` 弹人工，弹的 URL 仍是**带关键词的 baseUrl**
- bookList 前置 `<js>` 检测「未搜索到相关的小说」对 WebView 渲染后的 DOM 同样成立
- 详情/目录/正文不受 CF 影响（实测无需 webView），保持原通道
- 甄别口诀：**「弹窗即进页=指纹放行型」→ webView:true；「弹窗真出验证码/勾选框」→ 人工过盾路线正常**（过完会长期有效）

## 十三、双 App 分版本路由：同一份书源 LT/E 各走各的通道（261029 晚3）

### 13.1 用户实测定性（决定性数据）
同一 CF 站、同一设备：LT(webView:true) 搜索成功；E 的 webView 通道 60s 超时（`kotlinx.coroutines.TimeoutCancellationException: Timed out waiting for 60000 ms` = E 的 BackstageWebView 卡在 CF 页出不来）。而 E 的人工过盾 cf_clearance 会话保持好（E 过一次验证后长期内部搜索）。两版 WebView 引擎对 CF 的指纹呈现不同（E 的系统 WebView 栈/UA 差异被 CF 判挑战）。

### 13.2 正解：searchUrl 用 @js: 运行时探测版本
```
@js:(function(){
var u='/search/'+encodeURIComponent(String(key||''));
var isLT=false;
try{isLT=(typeof source.getLoginUiJs==='function');}catch(e){isLT=false;}
if(isLT){return u+',{"webView":true,"webViewDelayTime":1800,"timeout":30000,"retry":1}';}
return u+',{"timeout":30000,"retry":1}';
})()
```
- **版本探针**：`source.getLoginUiJs` LT 有、E 无（BaseSource 源码实锤），typeof 判断安全不炸
- LT → webView 通道（指纹放行直出结果）；E → OkHttp 通道，CF 命中时 loginCheckJs 弹**带关键词的 baseUrl** 人工过盾（E 的 cf_clearance 持久好，过一次长期有效）
- ★**@js: 必须 IIFE**（顶层 return 非法）；AnalyzeUrl.evalJS 绑定有 source/key/page/baseUrl，且 initUrl 顺序=analyzeJs→replaceKeyPageJs，JS 里 key 变量可用
- ★checkJs 环境（searchBookAwait 里 `analyzeUrl.evalJS(checkJs, it) as StrResponse`）有 baseUrl=真实请求 URL、result=StrResponse，E 同样要求返回原 result
- ★build 脚本含引号的 JS 行用 json.dumps 构造，别手写转义
- ★webView 通道的请求不进 OkHttp HTTP 日志（BackstageWebView 走系统 WebView 栈）——排查搜索问题时别在日志里找

---

## 十四、【261214 追补·站点整站换域名 + 自建混淆JS盾】五个新坑（v4 全量体检）

> 本章接着上面的 v3 体系继续更新。261214 体检发现：该站已**整站换域名**并换上了**第三种盾**——站点自建混淆 JS 盾（不是 CF，也不是恒定 Cookie 的土盾）。此前技能库只有「CF managed challenge」和「恒定 Cookie 土盾」两种分型，本次补上第三种。

### 14.1 第三种盾：自建混淆 JS 盾（`/_guard/delay_jump.js`）

| 特征 | 表现 |
|---|---|
| 首访响应 | `200` 但 body 仅 **58 字节**：`<script src="/_guard/html.js?js=delay_jump_html"></script>` |
| 盾页内容 | `document.writeln` 拼出的 "Security Check" 页面，5 秒倒计时 + 混淆 `delay_jump.js`（`eval` 型字符串数组 + RC4 变体） |
| 放行 Cookie | `guard=<16位>`、`_ok2_=<96字节 base64 二进制签名>`、`guardret=<4字符>`、`_err=guardok-8|delay-3` |
| 复刻难度 | ★★★ `_ok2_` 由混淆 JS 现算，**纯 HTTP 栈无法复刻** |

**判活口诀**：body < 100 字节 且含 `_guard` / `delay_jump` ⇒ 是 JS 盾壳，**不是站点挂了**。

**三种盾的甄别总表（更新版）**：

| 特征 | CF managed challenge | 站点恒定Cookie土盾 | **站点自建JS盾（本次新增）** |
|---|---|---|---|
| 页面标记 | `Just a moment` / `_cf_chl_opt` / `challenges.cloudflare` | `安全验证`（自制样式） | `< 100B` 且含 `_guard` / `delay_jump` |
| 过盾方式 | 真浏览器交互，`cf_clearance` 绑 IP+UA | 直接带恒定 Cookie（`nginx_waf_passed=1`） | 必须执行混淆 JS 算 `_ok2_` |
| 能否纯 HTTP 复刻 | ❌ | ✅ 值恒定 | ❌ 算法混淆 |
| 书源对策 | `loginCheckJs` 弹浏览器 / 换镜像 | 直接种 Cookie | **换免盾线路**，或在 `loginCheckJs` 里切线路重取 |

### 14.2 ★坑1：`java.ajax` 拿壳页但 `java.connect` 拿真内容（同 URL 同时刻）

```
curl / java.ajax('https://www.xiguashuwu2.com/book/1/1.html')
  → 302 → xiguashuwu7.com → 200, body = 58 字节壳页
java.connect('https://www.xiguashuwu2.com/book/1/1.html')
  → 302 → xiguashuwu7.com → 200, body = 8622 字节真实正文, guard=false
```
**根因**：`java.connect` 走 `AnalyzeUrl` 完整链路，会带 source header + CookieStore 里已有的 `_ok2_`；裸 `java.ajax`/`curl` 不带。
⇒ **判断站点死活必须用 `java.connect` 复核**，否则会把「有盾但可用」误判成「站点已死」而白改规则。

### 14.3 ★★坑2：`baseUrl` 在详情/目录/正文阶段恒为 `bookSourceUrl`（本次最隐蔽）

`WebBook.kt` 三处构造实锤：
```kotlin
// getBookInfoAwait
AnalyzeUrl(mUrl = book.bookUrl, baseUrl = bookSource.bookSourceUrl, ...)
// getChapterListAwait
AnalyzeUrl(mUrl = book.tocUrl,  baseUrl = book.bookUrl, ...)
// getContentAwait
AnalyzeUrl(mUrl = bookChapter.getAbsoluteURL(), baseUrl = book.tocUrl, ...)
```
`AnalyzeUrl.evalJS` 的绑定 `bindings["baseUrl"] = baseUrl`（`AnalyzeUrl.kt:363`）就是构造时传进去的那个。
⇒ 在 `loginCheckJs` 里用 `String(baseUrl)` 判断「当前请求落在哪个域名」**完全无效**：详情页阶段它永远是 `bookSourceUrl`，旧书（bookUrl 指向已死域名）永远判不出来，救援逻辑永远不触发。

**正解**：`result.url()`（`StrResponse.url()` 是确定的方法）：
```js
function urlOf(x){var u='';try{u=String(x.url?(typeof x.url==='function'?x.url():x.url):'')}catch(e){u=''}return u;}
var ru=urlOf(result);
var isOldDomain=ru.indexOf('xiguashuwu2.com')>=0;
var path=ru.replace(/^https?:\/\/[^\/]+/,'');   // 取路径，同路径换域名重取
```
> 与 8.1「loginCheckJs 的 baseUrl 是书源主页不是请求地址」是**同一条源码事实的延伸**：8.1 讲的是过盾弹窗弹错页，这里讲的是**域名判断失效**，两处都要用 `result.url()` / 自拼 URL。

### 14.4 ★坑3：目录「下一页」是混合形态，单页书自环

同一站点同一位置，随书不同而形态不同：

| 场景 | `<a id="next">` 的 href |
|---|---|
| 多页书 第1页 | `/book/1/catalog/2.html`（**真实链接**） |
| 多页书 中间页 | `javascript:runbookjump('1','3');` 或 `javascript:gobookjump('1','7')` |
| 单页书 | `javascript:gotochapterjump('184231','1');` ← **页码=1，指向自身** |

旧规则 `text.下一页@href` 的两个后果：① 中间页取到 `javascript:` 串（无效 URL）② 单页书自环（无限重抓同一页，目录页数虚高甚至卡死）。

**正解（内容级边界 + 双形态解析 + 严格递增）**：
```js
var tot=h.match(/\(第<span>(\d+)<\/span>\/<span>(\d+)<\/span>页\)/);
var cur=tot?parseInt(tot[1],10):1, all=tot?parseInt(tot[2],10):1;
if(cur>=all){return null;}                        // ★ 越界页会显示 (第2/1页)，此判据依然成立
var m=h.match(/<a href="([^"]+)" id="next">下一页<\/a>/);
if(!m){return null;}
var u=m[1];
if(u.indexOf('javascript')===0){
  var g=u.match(/\(\s*'?(\d+)'?\s*,\s*'?(\d+)'?\s*\)/);
  if(!g){return null;}
  var pg=parseInt(g[2],10);
  if(!(pg>cur)){return null;}                      // ★ 页码必须严格递增，杜绝自环
  return hb+'/book/'+g[1]+'/catalog/'+pg+'.html';
}
return u;                                          // 第1页：真实链接直接用
```
> 与 17mb 那篇「末页下一页自指」同族：都是**内容级判据优于页码上限**，但这里多一层「页码必须严格递增」的双保险。

### 14.5 ★★坑4：乱序还原分支里「按内容跳过广告块」会让 slots 整体错位

旧版写法：
```js
for(var i=0;i<blocks.length;i++){
  var v=parseInt(nums[i],10);
  if(hh.indexOf('本站新')>=0 || /si[\s.]*m[\s.]*i/i.test(hh)){ continue; }   // ★ 跳过
  slots[v-Math.ceil((i+1)%code)] = blocks[i];
}
```
`slots` 的下标 `v` 是从 `nums[i]`（**按块序号 i**）解出来的。跳过一块 = 少写一个 slot，但后续块的 `i`/`v` 都不变 ⇒ 只要被跳过的不是最后一块，**整体错位**，且**不报错、静默输出乱序错文**（比报错更危险）。

实测 `/book/6/1_2.html`：20 块里 1 块是纯广告 `si m i s h u wu. c o m`，跳过它后 slots 20→19，正文 **868 字变 846 字，丢 22 字**。

**正解**：乱序还原阶段**不跳块**，全部块按 slots 归位后，再在最终文本层做正则清理；并补负下标防护（`v < (i+1)%code` 时 kk 为负，会写到 `slots[-1]` 之类）：
```js
var kk=v-Math.ceil((i+1)%code);
if(kk<0){continue;}
slots[kk]=blocks[i];
// …… 拼完后统一 replace 清广告
```
> 这条与第五节「四层判据」互补：**判据决定走哪条分支，块完整性决定分支内不能丢数据**。

### 14.6 附带两则

**(a) 广告用数字 HTML 实体隐藏**：站点把备用域名/邮箱写成 `&#104;&#116;&#116;&#112;&#115;&#58;&#47;&#47;...`，纯文本正则抓不到。补一行：
```js
out=out.replace(/&#(\d{2,5});/g,function(m,c){return String.fromCharCode(parseInt(c,10));});
```

**(b)「本章节暂未购买」占位页要转人话**：未购买章节返回整块广告墙（含 `本章节暂未购买`），直接拼块会把广告吐给用户；整块为空（`<div><p></p></div>`）的章节页 `plainLen<10` 时也不要返回空串：
```js
if(/本章节暂未购买/.test(out)){ return '<p>本章节暂未购买：该章需付费或尚未放出，请换章节阅读。</p>'; }
if(!out||out.replace(/<[^>]+>/g,'').replace(/\s/g,'').length<10){ return '<p>本章暂无可读正文…</p>'; }
```

### 14.7 v4 体检 Checklist（换域名类站点专用）

1. **域名族逐个探活**：`curl` + `java.connect` 双通道各跑一遍，别只看 curl 的 302/58 字节就判死
2. **清 cookie 复测**：`clear_cookies` 后首访，区分「恒定 Cookie 土盾」（能带 Cookie 过）与「JS 现算盾」（只能换站）
3. **旧书迁移**：`loginCheckJs` 用 `result.url()` 判域名（**不是 baseUrl**），同路径换新域名重取
4. **目录分页**：先读 `(第x/y页)` 判边界，再解析 href/javascript 双形态，页码必须严格递增
5. **正文乱序**：还原阶段不跳块，负下标防护，广告清理统一放文本层
6. **`webView:true` 别乱开**：本站 App 内 OkHttp 反而能过（跟随 302 + 带 cookie），webView 只拿盾壳页 ⇒ 开了就是 0 结果

### 14.8 验证方法论：Python 模拟器必须对齐 `AnalyzeByJSoup` 的 Default 规则语义

本次先用 BeautifulSoup 手写模拟器，连续误判三处（`a.title` 裸规则 / `text.文案` / `@img@_src`），**差点把正确规则当错误改掉**。对齐源码 `AnalyzeByJSoup.getElementsSingle` 后才发现：

- `class.X` / `tag.X` / `id.X` / `text.文案` / `children` 是**关键字前缀**
- **其它一律走 `temp.select(beforeRule)`（CSS 选择器）** ⇒ `a.title` 就是 CSS，不是自定义语法
- 索引段 `.N` / `!N` / `[..]` 由 `findIndexSet` 从规则尾部剥离，支持负数
- 末段只有 `text/textNodes/ownText/html/all` 是取值方式，**其它一律当属性名**（`href`/`src`/`_src`）

⇒ **模拟器与生产规则不同源时，测试结果不可信**。要么严格对齐源码语义，要么直接在 App 内 `debug_source` 实测。这条与第十节「node 测试桩必须从书源 JSON 提取」是同一纪律的另一面。
