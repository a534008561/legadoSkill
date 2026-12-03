# 方法：Nuxt3 `__NUXT_DATA__` 解析 + Cloudflare「移动 UA」绑定（dichtienghoa 蓝本）

> 适用：Nuxt3 SSR 站（页面无 href、数据全在 `id="__NUXT_DATA__"` 的 devalue 数组里）+ Cloudflare 过盾后 OkHttp 仍 403 的站点。
> 蓝本：https://dichtienghoa.net（2026-12-03，LegadoTeam LT 全绿，E 版待真机）。

---

## 1. 先判 CF 是不是「UA 白名单」

现象：
- `java.startBrowserAwait` 可见浏览器返回 200 真页、CookieStore 里也有新 `cf_clearance`；
- 但 `java.ajax` 仍返回 `Just a moment...` / **中文「请稍候…」**；
- 加 `Sec-CH-UA*`、`Referer`、`Sec-Fetch-*` 全部无效；
- 响应头带 `cf-mitigated: challenge`。

**不要立刻下「TLS 指纹无解」结论**。先做 UA 对照：

| 请求 | 桌面 Chrome UA | Android Chrome UA |
|---|---|---|
| `java.ajax(首页)` | 403 challenge | **200 真页 374KB** |

⇒ 站点 WAF 规则只放行移动 UA。把书源 `header` 固定成 Android Chrome：

```json
{"User-Agent":"Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36","Accept-Language":"vi-VN,vi;q=0.9,en;q=0.8"}
```

⚠️ `cf_clearance` 按 UA 绑定：header 里的 UA 必须与过盾浏览器实际 UA 一致。书源 header 会传给 WebView（`WebViewActivity` 用 `headerMap.toWebViewRequestConfig`），因此「登录面板过盾」与 OkHttp 天然同 UA。

### 过盾按钮（实测 14~18s）

```js
var r=jv.startBrowserAwait('https://dichtienghoa.net/','Dich Tieng Hoa - CF',true);
if(String(r.body()).indexOf('hero-title')>=0) jv.put('dthPass','✅ 已通过');
```

- 可见浏览器可行；`java.webView(null,url,js)` 与 `java.webViewGetSource(...,15000/25000)` **始终停在挑战页**（BackstageWebView 不满足 Turnstile 可见性）。
- 挑战页标题是本地化的：中文站是「请稍候…」，判定要写 `Just a moment|请稍候|cf-mitigated` 三选一。

---

## 2. Nuxt3 devalue 数组解码

`__NUXT_DATA__` 是「扁平数组 + 索引引用」：

- 容器（对象/数组）里的**数字 = 索引**；负数 = undefined/NaN/Infinity。
- **数组位置上直接出现的数字/字符串/布尔 = 字面值**（例如 `arr[712] = 20000`）。
- 对象键是字面量；`{"key":4,"value":5}` 表示 key=arr[4]、value=arr[5]。

### 递归解码（会处理环）

```js
function decodePayload(txt){
  var a=JSON.parse(txt), memo={};
  function ref(v){
    if(v===null||typeof v!=='number') return v;
    if(v<0) return undefined;
    return at(v);
  }
  function at(i){
    if(i in memo) return memo[i];
    var v=a[i], r;
    if(v===null||typeof v!=='object') r=v;
    else if(v instanceof Array) r=v.map(ref);
    else { r={}; for(var k in v) r[k]=ref(v[k]); }
    memo[i]=r; return r;
  }
  return at(0);
}
```

### 更轻的定向取法（推荐，Rhino 友好、无递归）

```js
var a=JSON.parse(payload);
function ref(v){ return (typeof v==='number'&&v>=0)?a[v]:v; }
// 找含 chapters 的对象
for(var i=0;i<a.length;i++){
  var o=a[i];
  if(o&&typeof o==='object'&&!(o instanceof Array)&&o.chapters!==undefined){
    var ca=ref(o.chapters);            // 可能是索引→数组
    if(ca instanceof Array){ /* ca[j] 仍是索引 */ }
  }
}
```

### 目录解析（详情页 → 章节 id）

详情页 DOM 只有 `div.chapter`，**没有 href**；真实 id 在 payload：

```js
function parseChapters(html){
  var m=html.match(/id="__NUXT_DATA__"[^>]*>([\s\S]*?)<\/script>/);
  if(!m) return null;
  var a=JSON.parse(m[1]);
  function ref(v){ return (typeof v==='number'&&v>=0)?a[v]:v; }
  for(var i=0;i<a.length;i++){
    var o=a[i];
    if(o&&typeof o==='object'&&!(o instanceof Array)&&o.chapters!==undefined){
      var ca=ref(o.chapters);
      if(ca instanceof Array&&ca.length){
        var c0=ref(ca[0]);
        if(c0&&c0.id!==undefined) return ca;
      }
    }
  }
  return null;
}
```

规则落地：`chapterList` 用 `@js` 返回 `<a href="https://host/truyen/{bid}/{cid}">{titleChinese||title}</a>` 的**JS 数组**；`chapterName=tag.a@text`、`chapterUrl=tag.a@href`。

### 目录全量分页

详情页 JSON-LD 有 `"numberOfPages": N`（章节总数），站点每页 300：

```js
var pages=Math.ceil(N/300);              // 1210→5 页；1645→6 页
// nextTocUrl：当前页 p < pages → baseUrl 去掉旧 page 参数再拼 ?page=p+1，否则 return null
```

`?page=N` 对详情页 SSR 有效，实测 1645 章 6 页 4.1s 全量。

---

## 3. 正文：同一章的中文原文与译文都在 payload

读者页 payload 的 chapter 对象：

```
{ id, number, content, contentAi, translatedContent, dictionaryEntries,
  title, storyId, sourceUrl, free, vipPrice, story, globallyUnlocked,
  adjacentChapters, prevChapterId, nextChapterId }
```

- `content`：原文（本站是中文），`<br>` 分隔、`\u003Cbr>` 转义；
- `translatedContent`：译文（越南文），带 `<i ch hv v>` 注解 HTML；
- 两者都可能为 null（未翻译/VIP）。

**双语开关**（用户关掉越南文 → 要中文）：

```js
var lang='zh'; try{ lang=String(source.get('dthLang')||'zh'); }catch(e){}
// zh: content 优先；vi: translatedContent 优先
```

正文规则用 `@js:` 收整页 HTML，正则取 payload，再 `clean()`：`<br>`→`\n`、去标签、解实体、丢纯 URL 行与「请记住本站/点击下一页/笔趣阁…」广告行。
VIP 页无 chapter-body，用 `/<div class="vip-lock-container"/` 判 VIP 并输出价格提示；未翻译页两者都无 → 输出「本章暂无内容」。

> 注意：不要在整页 HTML 上 `indexOf('Chương VIP')` 判 VIP——详情页/侧栏的筛选标签就含这串字，会误杀普通章节。

---

## 4. 搜索翻页：LegadoTeam 版没有 `nextPageUrl`

- `SearchRule` 字段只有 checkKeyWord/bookList/name/author/intro/kind/lastChapter/updateTime/bookUrl/coverUrl/wordCount；
- 写 `ruleSearch.nextPageUrl` 经 LAN 保存后**被静默丢弃**；
- `SearchModel` 会把递增的 page 传给 `WebBook.searchBookAwait → AnalyzeUrl(page=page)`，URL 里 `{{page}}` 生效。

⇒ 搜索翻页写进 searchUrl：

```
https://site/tim-kiem?q={{key}}&page={{page}}
```

翻到空页自然停（0 条 → hasMore=false）。发现页同理，所有入口 URL 带 `&page={{page}}`。

---

## 5. 站点 API 的「public web」门禁

`/api/models/*` 返回 `{"statusCode":403,"statusMessage":"API access forbidden from public web"}` 时，不是封 IP，而是缺三件套：

```
x-csrf-token: <cookie 里的 _csrfToken>
Referer: https://site/truyen/123/456
Sec-Fetch-Site: same-origin
```

`java.ajax(url+',{"headers":'+JSON.stringify(h)+'}')` 即可拿到 JSON（目录/正文/adjacentChapters 都能用）。只带 csrf 或只带 Referer 都会 403。
该通道可做兜底，但 `_csrfToken` 会过期；SSR 页内已有数据时优先解析 SSR，避免依赖。

---

## 6. 坑清单

1. 挑战页判定必须含中文「请稍候」。
2. `cf_clearance` 与 UA 绑定：header UA = 过盾浏览器 UA；桌面 UA 可能直接被 WAF 拒。
3. BackstageWebView 过不了可见型 Turnstile；必须 `startBrowserAwait`。
4. `class.x span@text` 这类「class 前缀 + 后代选择器」在部分版本不生效（本次 author/cover 全空）；改用纯 CSS `.x span@text`。
5. `div.chapter-body,div.vip-lock-container@html@js:` 的逗号选择器可用，但整页 `@js` 更稳（可同时兼容 VIP/未翻译/结构变化）。
6. 目录标题优先 `titleChinese`，正文优先 `content`，书名为 `p.original-title .chinese-text`，无则回退 `h1.title`。
7. 搜索/发现卡片只有站点主语言标题（compact payload 无 titleChinese），进详情后才变中文书名。


---

## 7. 详情页书名不更新（搜索/发现带过来的旧名）

源码根因（BookInfo.kt）：

```kotlin
val mCanReName = canReName && !infoRule.canReName.isNullOrBlank()
if (name.isNotEmpty() && (mCanReName || book.name.isEmpty())) book.name = name
```

⇒ 书源没写 `ruleBookInfo.canReName` 时，从搜索/发现带进详情页的书名永远保持列表里的旧名。两条修法一起用：

1. `ruleBookInfo.canReName = "1"`（非空即视为开启，官方通道）；
2. `ruleBookInfo.init` 里直接写 `book.name`（绕过全局开关），但只在“未被用户自定义”时改：

```js
var cur=String(book.name||'');
if(zh && (!cur || cur===vi || cur===zh)) book.name=zh;
```

`init` 必须 `return result`（整页 HTML），否则后续 name/author/cover 规则会在错误内容上匹配。实测：越文自动名→中文、用户自定义名→保留、空→中文。

### 在简介前显示中文书名

`intro` 改成整页 `@js:`，同时取 `p.original-title .chinese-text` 与 `div.description-content`，返回 `《中文书名》\n\n原简介`；切越南文时改用 `h1.title`。这样即使书名因全局设置没被改写，简介里也能看到中文名。

---

## 8. 站点账号登录（`/api/auth/login`）

本站（dichtienghoa.net）登录是 Nuxt3 自建 JSON 接口（前端 `credentials:'include'`），会话走 Cookie：

| 接口 | 方法 | 说明 |
|---|---|---|
| `/api/auth/login` | POST | body `{"identifier":"邮箱或用户名","password":"..."}`；成功写 `access_token`（JWT，约 15 分钟）+ `refresh_token` Cookie |
| `/api/auth/me` | GET | 返回 `{"user":{id,email,username,role,...}}`；无会话时 403 |
| `/api/auth/refresh` | POST | 用 refresh_token 续期 |
| `/api/auth/logout` | POST | 退出 |

两个硬门槛（缺一即 403）：

1. `x-csrf-token` 头 = Cookie `_csrfToken` 的值（访问任意页面即种下）；
2. `Origin: https://站点` + `Referer: https://站点/`；缺了会报 `API access forbidden from public web`。

Legado 侧要点：

- 读 Cookie：`java.getCookie('https://dichtienghoa.net/','_csrfToken')`；
- POST 用 `java.ajax(url+','+JSON.stringify({method:'POST',body:...,headers:{...}}))`：**401/403 时返回响应体而不抛异常**（`java.post` 会抛 `HttpStatusException`，拿不到 message），便于把服务端 message 映射成中文提示；
- 登录面板（V1 静态数组）：
  - `{"type":"text","name":"账号","action":"DTH_setAcc(java,result)"}` 的 `action` 是**输入变化 600ms 防抖触发**，可用来把输入写进源变量；
  - 按钮 action 的输入值在 `result` Map（键 = 行 name）；`java.get(name)` 读的是源变量而非输入框；
  - `{"type":"password"}` 行 action 留空（null），否则每次按键都会跑一遍整段 `loginUrl`；
  - `login()` 由面板右上角 ✓ 调用，`result` 同样绑定 ⇒ 登录动作写进 `login()` 可让 ✓ 与「登录」按钮共用一套逻辑；
  - 破坏性动作（退出登录）用「长按」触发（action 内用 `isLongClick` 区分），避免误触。

实测（LT，真机）：点「👤 登录状态」→ `✅ 已登录 账号：xxx / UID：nnn`；输错账号点「🔓 登录」→ `❌ 登录失败：账号不存在`（`User không tồn tại` 已映射）。登录成功路径需真实账号密码，交付时未替我验证。

---

## 9. 正文多路线与「书籍变量换源」

同一章在本站有多条取文路径（均实测）：

| 路线 | 端点 | 说明 |
|---|---|---|
| SSR | 阅读页 `__NUXT_DATA__` | 默认最快；偶发 `content=null` |
| 官方接口 | `GET /api/models/chapter/{id}` | 返回 `content / contentAi / translatedContent` |
| 重抓 | `POST /api/models/chapter/{id}/refresh-content`（body `{}`） | 从上游源站重新抓取并重译，返回 `{success,content,translatedContent}`；实测把「本章暂无内容」的 32139/8679373 补成 2919 字正文 + 112773 字译文 |
| 现场机翻 | `POST /api/translate/local` `{text,targetLang:'vi',entries:[],chapterId}` | 返回带 `<i ch hv v>` 注解的 `translatedText`；5760 字约 7.4s / 360KB。AI 版 `/api/translate/text` 常返回 429，不可靠 |

### 书籍变量 API（LegadoTeam 实测，逐条探针）

- `book.getVariable()` → 整串 JSON
- `book.getVariable('k')` → 单键，✓ 可用
- `book.putVariable('k','v')` → 返回 true，**正确写法**
- `book.setVariable('{"k":"v"}')` → 单参存在（整体覆盖）
- `book.setVariable('k','v')` → **`InternalError 找不到方法 Book.setVariable(string,string)`**（照抄网上资料必踩）
- `book.setCustomVariable` → 不存在；`book.getCustomVariable()` 存在但恒空

### 按书切换的实现（STV/顶点式）

1. `ruleContent` 读 `book.getVariable('dthRoute')`，空则 `source.get('dthRoute')`（面板全局默认），再空则 `auto`；
2. 详情页 `intro` 用 `<usehtml>` 渲染按钮：
   `<button>重抓@onclick:book.putVariable('dthRoute','fresh');java.toast('已切换');java.refreshBookInfo()</button>`
   ⇒ onclick 环境绑定 `book` 与 `java`（JsExtensions），**不绑定 `source`**；
3. 切完要「重开本章」才生效（正文已进缓存），Toast 里写明；
4. `<usehtml>` 有 `substring(9, lastIndexOf('<'))` 截断陷阱：HTML 末尾必须留一个可丢弃的 `<br>`；
5. VIP 章先判 `div.vip-lock-container`，命中就**跳过接口兜底**，避免每次开 VIP 章白发一次请求。

### 9.1 两个补充坑（真机/离线测试抓到的）

1. **书籍变量持久性兜底**：`book.putVariable` 只保证当前 Book 对象生效，是否随 Book 落库不确定 ⇒ 按钮里同时把按书路线镜像写进源变量（键 `dthR_<bookId>`），规则读取顺序变为：
   `book.getVariable('dthRoute')` → `source.get('dthR_<bid>')` → `source.get('dthRoute')`（全局默认）→ `auto`。
   ```js
   var b=String(book.bookUrl||''); var p=b.split('/truyen/'); var id=(p.length>1)?p[1].split('/')[0]:'';
   try{ book.putVariable('dthRoute','fresh'); }catch(e){}
   try{ if(id){ java.getSource().put('dthR_'+id,'fresh'); } }catch(e){}
   ```
2. **onclick 是「JS 字符串里的 JS」**：正则字面量写进这段字符串时 `\/` 会被吃成 `/`（生成 `match(//truyen/(\d+)/)` 直接 SyntaxError）。⇒ 不要在 onclick 里写正则，用 `split('/truyen/')[1].split('/')[0]` 取 id；必须写正则时反斜杠要四层转义。
   验证法：把生成的 intro 取出来 `split('<button>')`，逐个 `new Function(onclick)` 编译并执行，断言 `store` 里两个键都被写入。

---

## 10. CF Bot 管理升级：OkHttp 被指纹拦截后的 WebView / webJs 桥

### 现象

过盾后（cf_clearance 已更新为 448B 新值）仍全站失败：

- 任意页面 `java.ajax` 返回约 5.5KB 的 `Just a moment...`，搜索列表 0 本；
- 登录接口返回挑战 HTML，面板报「登录失败：返回非 JSON」；
- 把 UA 换成 WebView 的 `Chrome/154 ... wv`、补全 `sec-ch-ua / sec-ch-ua-mobile / sec-ch-ua-platform`、补 `Sec-Fetch-*`，**依旧挑战**。
  ⇒ 说明不是 UA / Client Hints 问题，而是 **TLS/HTTP2 指纹或 IP 风险等级**，普通 OkHttp/Cronet 栈过不去。

### 判定实验（两步定性）

```
java.ajax('https://site/',                          ) → 5545B 挑战
java.ajax('https://site/', {"webView":true}         ) → 395773B 真页（3.8s）
java.ajax('https://site/', {"webView":true,"webJs":"(function(){var x=new XMLHttpRequest();x.open('GET','/api/auth/me',false);x.send();return x.responseText;})()"})
  → 165B JSON（403 Invalid CSRF）
```

⇒ **WebView 通道能过**（Chrome 的 TLS + 能执行 CF 的 JS 挑战）；且 `webJs` 会在页面加载完后执行并**把返回值当作 ajax 结果返回**。

### 三道防线（本源的最终做法）

1. **页面类**（搜索/发现/详情/目录/正文）：规则里先看 `result` 是否挑战页，是就用 `java.ajax(String(baseUrl)+',{"webView":true}',45000)` 重取；
   列表规则用 `Packages.org.jsoup.Jsoup.parse(h).select('.story-card')`，再装进 `new Packages.java.util.ArrayList()` 返回（LT/E 都认）。
2. **接口类**：先走普通请求，响应首字符不是 `{`（=挑战 HTML）就改走 `webJs` 同步 XHR：
   ```js
   var code="(function(){var m=document.cookie.match(/(?:^|; )_csrfToken=([^;]+)/);"+
     "var t=m?decodeURIComponent(m[1]):'';var x=new XMLHttpRequest();"+
     "x.open('GET','/api/auth/me',false);if(t){x.setRequestHeader('x-csrf-token',t);}"+
     "x.setRequestHeader('Accept','application/json');x.send(null);return String(x.responseText);})()";
   java.ajax(HOST+'/,'+JSON.stringify({webView:true,webJs:code}),45000);
   ```
   POST 同理（`x.open('POST',...)`、`Content-Type: application/json`、`x.send(JSON.stringify(body))`）。
   ★CSRF 必须从**页面内** `document.cookie` 取，不能依赖 `java.getCookie`（那是 OkHttp 的 CookieStore，可能存在但请求仍被指纹拦）。
3. **登录面板**：`DTH_get/DTH_post` 统一封装为「普通请求 → 非 JSON 则 webJs」，登录/状态/刷新/退出全部复用；`DTH_warm` 不再作为硬门槛（否则过盾失败就点不了登录）。

### 实测

- 搜索「斗破」：29 本 / 9s；详情：4s；目录 299 章 / 3s；正文 4s；`check_source` 1/1。
- 登录状态：2.1s 返回 `{"user":{id 9719,...}}`；错误账号登录：2.0s 返回 401 `User không tồn tại`。
- 代价：每个页面多 2~4s（WebView 冷启动渲染），CF 放松后普通请求会先命中，不再走兜底。

### 判定挑战页

`indexOf('Just a moment')`、`indexOf('cf-mitigated')`、`indexOf('challenge-platform')` 任一命中；**不要**用长度阈值（正常空结果页也可能短）。

---

## 11. 「目录换源」——按来源站切换同一本书（STV 书籍变量范式）

### 站点模型（必须先摸清，别按「正文路线」理解）

dichtienghoa 每本书 `story.sources` 只挂 **一个** 来源站（fanqienovel / bookqq / uukanshu / 69shuba / piaotia / trxs / xsw），但**同一本同名书可能有多个独立 story id，各自来自不同站**。用户说的「目录上面那个多个网站路线」就是这个：

- 详情页有 `<div class="same-name-info"><span>Nguồn khác:</span>` 区域，异步加载；
- 前端取数：`GET /api/models/story?exactTitle=<书名>&pageSize=12&fast=1`，然后 `filter(id != 当前) && filter(title 小写全等)`；
- 实测：`Tinh Uyên Kỷ Nguyên` → 29631(69shuba, 418 章) 与 29706(xsw, 609 章)。

### 实现（书籍变量 `dthSrc`）

1. **详情页简介**：`<usehtml>` 渲染按钮组，每个来源一个按钮，显示 `名称(章数)`，当前项加 `✅ …（当前）`：
   ```
   <button>✅ 69shuba(418章)（当前）@onclick:book.putVariable('dthSrc','29631');java.getSource().put('dthSrc','29631');java.toast('…');java.refreshBookToc();</button>
   ```
   - `java.refreshBookToc()` 是刷新目录的正确方法（**不是** `refreshToc()`，后者不存在）；
   - 来源列表用源变量缓存 24h（`dthSrcList2_<bookId>`），避免每次进详情都打 2~4 个接口；
   - 章数取 `story._count.chapters`；`_count` 存在但 `chapters` 缺失时也要回退再查一次（否则显示 `(0章)`）。

2. **目录规则**：读 `dthSrc`（`book.getVariable` → 源变量 → 当前 bookUrl），与当前书 id 不同就用 webView 重取 `/truyen/<dthSrc>`，输出 `<a href="…/truyen/<dthSrc>/<cid>">`。

3. **目录分页**：`nextTocUrl` 也必须按 `dthSrc` 的 `_count.chapters` 算页数（`ceil(total/300)`），否则切源后页数还是旧书的。

4. **正文**：章节 URL 里已经带正确书 id，无需改；但要注意不同源的章节 id 完全不同（29631/6177428 vs 29706/6443509）。

### 章节 VIP 标记（🔑/🔒）

目录 `chapterList` 里读章节对象的三个字段：

| 字段 | 含义 |
|---|---|
| `free` | `false` = 需付费 |
| `vipPrice` | 价格（如 500 coin） |
| `globallyUnlocked` | 站方全局解锁（已免费开放） |

判定：`free===false || vipPrice>0` 时是付费章；其中 `globallyUnlocked || 已购买` → **🔑**，否则 **🔒**。购买记录：`GET /api/models/user/chapter-purchases?storyId=<id>` → `{data:[{chapterId}]}`（未登录返回 `{"data":[]}`，不会报错）。

实测 431《人间太岁神！》：300 章里 241 章为 VIP，其中 5 章 `globallyUnlocked=true`（🔑），其余 🔒。

### 台湾源正文：繁转简 + 广告行

xsw / 69shuba 的 `content` 是繁体，且夹广告：

```
本書首發 追台灣小說認準台灣小說網，??????????.??????超靠譜 ,提供給你無錯章節，無亂序章節的閱讀體驗
```

处理顺序：先按行过滤广告 → 再 `java.t2s()` → 最后用**补字表**兜底（`java.t2s` 的映射不全，实测 `規則/接著/隻/裏/麼/說/這/對` 等常用字漏转）。

```js
try{ r=String(java.t2s(r)); }catch(e){}
// 补字表：两字词优先，再单字
var MAP={'規則':'规则','接著':'接着','隻':'只','裏':'里','麼':'么','說':'说','這':'这','對':'对', ...};
```

广告过滤要点：除了关键词黑名单，再加一条「短行（≤22 字）且含 首發/小說網/認準/章節 ⇒ 丢弃」，因为这类广告行常把域名做成乱码/问号，关键词抓不全。

### 11.1 三个必须知道的坑（本次真机踩到）

1. **镜像变量必须按书分键，不能用全局键**。第一版把选中来源写进源变量 `dthSrc`（全局），结果打开《人间太岁神！》时目录里全是《星渊纪元》的章节链接（`/truyen/29706/...`）。改为 `dthSrcOf_<bookId>` 后正常。
   ⇒ 凡是「按书」的状态，源变量键一律带 bookId。

2. **切源后 `nextTocUrl` 也必须按同一本书算页数**，否则页数还是旧书的（418 章的书写 2 页没问题，但 527 章的书会算成 2 页）。

3. **CF 变严后不要"普通请求 → 超时 → 才走 WebView"**。实测同一时刻：
   - 普通 OkHttp：9.4s（有时直接 60s 超时）
   - `{"webView":true}`：2.2s

   所以 `searchUrl` / 发现页 URL 直接写成 `...,{"webView":true}`（注意是 **URL 末尾逗号 + JSON**，Legado 会解析成 URL 选项）；详情 `init` 也改成「先 webView 取，失败再退回 result」。改完搜索 7s / 详情 2.5s / 目录 5s / 正文 1.5s，不再出现 60s 超时。

4. **单来源的书也要给反馈**：只显示 `目录来源：bookqq（299 章）（站点暂无其他来源）`，否则用户以为按钮坏了。

---

## 12. Legado-E 版兼容：`webViewDelayTime` 是硬门槛

E 版（Luoyacheng/legado-E，端口 1125/WS 1126）实测三个必须处理的差异：

### 12.1 ★ WebView 不等 JS 渲染完就返回（最关键）

同一 URL、同一时刻：

| 版本 | 写法 | 结果 |
|---|---|---|
| LT | `{"webView":true}` | 284990B 真页，30 个 `.story-card` |
| E | `{"webView":true}` | **44684B 骨架页**，0 个 `.story-card` |
| E | `{"webView":true,"webViewDelayTime":3000}` | **284987B 真页，30 个卡片** |

⇒ E 版 WebView 在 `onPageFinished` 就取 HTML，不等 Vue 水合；必须显式加 `webViewDelayTime`（毫秒）。Nuxt/Next 这类 SSR+水合站点在 E 版**一律要加**，否则永远解析出 0 条且没有任何报错。

LT 对 `webViewDelayTime` 无副作用（忽略多余延迟），所以**统一写 3000 即可双版通吃**。

### 12.2 E 版调试器遇 WebView 会断连

E 版 `/bookSourceDebug` WS 里，规则内 `java.ajax(url,{"webView":true})` 一旦执行，调试连接会直接 `Connection to remote host was lost`，而且**没有异常日志**（表现为「日志停在某一行的 ┌ 之后」）。

⇒ 对策：
- 详情 `init` **不要**预取 WebView，优先用 `result`（详情页本身已是真页）；
- 目录/正文里的 WebView 兜底只在「`result` 不含 `__NUXT_DATA__`」时才触发；
- 真机 App 内使用不受影响（只有调试器会断），所以调试时可临时把兜底注掉，交付前还原。

### 12.3 挑战页判定要收紧，否则误触发 WebView

原来写 `indexOf('cf-mitigated')>=0` 判挑战，在 E 版会把正常页误判（页面里可能带该字样或长度异常）⇒ 频繁触发 WebView ⇒ 调试断连 + 变慢。

正解：**以内容特征为准**
```js
function bad(x){
  x=String(x||''); if(!x) return true;
  if(x.indexOf('__NUXT_DATA__')>=0) return false;   // 有数据脚本就是真页
  return x.indexOf('Just a moment')>=0 || x.indexOf('cf-mitigated')>=0 || x.length<20000;
}
```

### 12.4 双版差异清单（本次实测）

| 能力 | LT | E |
|---|---|---|
| `java.refreshBookInfo()` / `refreshBookToc()` | ✅ | ❌ 不存在 |
| `java.t2s()` | ✅ | ✅ |
| `webViewDelayTime` | 可省略 | **必须** |
| `getElements` 返回 JS 数组 | ✅ | ❌ 需 `java.util.ArrayList` |
| `book.putVariable(k,v)` | ✅ | ✅ |
| `book.setVariable(k,v)` | ❌ | ❌ |

按钮里调刷新要写成「尝试 + 降级提示」：
```js
var ok2=false; try{ java.refreshBookToc(); ok2=true; }catch(e){}
java.toast('已切换'+(ok2?'':'（本版无自动刷新，请下拉刷新）'));
```

### 12.5 实测结果（E 版全绿）

- 搜索「斗破」：29 本 / 9s
- 详情 3185：书名+简介+来源卡 / 1.6s
- 目录 3185：299 章；32139：1210 章 5 页；431：527 章
- 正文：中文完整
- 多来源书 639：显示 bookqq(717章)/uukanshu/69shuba 三按钮
