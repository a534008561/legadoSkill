# 方法：E 版 jsLib 共享作用域没有 source，且 jsLib 函数互调丢 this

> 261130 18AV(mjv006.com) 订阅源「E 版不显示构造的启动页、只剩分类」实锤修复。
> 适用：LT 版正常、E 版「依赖 jsLib 读登录信息/自定义分类/网址」的功能静默失效的一切书源/订阅源。

## 1. 症状指纹

- 同一份源 LT 版首页/启动页正常，**E 版点开源只看到默认分类**（本例是 RssSortActivity 的 4 个内置分类）。
- 源里的 `uinfo()`（读登录面板配置）恒返回 `{}`：
  - 启动页门槛 `info['启动页'] != '✅'` 成立 → `startHtml` 返回 `''` → App 回落分类页；
  - `surl()` 恒用硬编码默认域名（用户登录面板里填的「网址」不生效）；
  - `fkey()` 自定义分类恒 0 条；
  - `tkey()` 等日期设置也不生效。
- 列表/正文仍然正常（因为那些是**规则层**直接调 `source`/`java`，不经过 jsLib 内层）。
- E 版日志里可能出现 `org.mozilla.javascript.RhinoRecursionError: Maximum recursion depth exceeded`（被 `uinfo` 的 try/catch 吞掉，界面无感）。

## 2. 源码级根因（E 版 Luoyacheng/legado-E）

### 2.1 共享作用域是「裸 scope + prototype」，没有 LT 的 chainTo

- LT：`BaseSource.evalJS` → `bindings.apply { chainTo(sharedScope, sharedGlobalStateKey) }`
- E：`BaseSource.evalJS` → `bindings.apply { prototype = sharedScope }`

`SharedJsScope.getScope(jsLib, ctx)` 在 E 是：

```kotlin
scope = RhinoScriptEngine.run { getRuntimeScope(ScriptBindings()) }  // 裸 bindings：没有 source/java/cookie/cache
RhinoScriptEngine.eval(jsLib, scope, coroutineContext)
scope.preventExtensions()
```

后果（真机 `_diagThis()` 实测）：

| 位置 | `typeof source` | `typeof cookie` | `typeof java` | `this.source` |
|---|---|---|---|---|
| 规则 JS（evalJS 规则层） | object | object | object | object |
| **jsLib 内函数（被规则直接调用）** | **undefined** | **undefined** | **object（是 Rhino 的 java Package，不是 JsExtensions！）** | **object** |
| **jsLib 内函数（被另一个 jsLib 函数调用）** | **undefined** | **undefined** | object(Package) | **object（已丢失）** |

★关键：**jsLib 函数 A 调用 jsLib 函数 B 时，B 的 `this` 已经不是规则绑定对象**，`this.source` 也没有了。
所以 `_fkSrc()` 这种「裸 `source` → `this.source`」的写法，在 `uinfo → _fkSrc` 这种嵌套链里恒返回 null。

### 2.2 E 版 getLoginInfoMap() 没有重入保护

- LT：`LoginInfoMapInitialization.run(sourceKey, onReentry = { mutableMapOf() }) { ... evalJS(loginUrl + loginUi) ... }`
- E：直接 `evalJS("$loginJs\n$loginUiJs", ...)`，**没有重入标记**。

如果 `loginUrl` 末尾有顶层自调用（如 `try { normFkey(); } catch(e){}`），而 `normFkey → fkeyRaw → uinfo → getLoginInfoMap` 又回到 `evalJS(loginUrl + loginUi)` ⇒ **无限递归**，抛 `RhinoRecursionError`；`uinfo()` 的 try/catch 把它吞成 `{}`。
★这条与 2.1 相互独立：**新导入、登录信息还没保存时**必触发；保存过登录信息的老用户不会触发 2.2，但仍会中 2.1。

## 3. 真机诊断法（不需要改 App）

用 LAN 的 RSS 调试 WebSocket：

- LT：`ws://<ip>:1123/rssSourceDebug`，**必须带子协议** `["legado", "legado.token."+base64url(token).rstrip('=')]`，否则握手 403。
- E：`ws://<ip>:1126/rssSourceDebug`，发 `{"tag":"<sourceUrl>"}`。

探针：把 `ruleArticles` 临时换成一段 `<js>`，把要测的值拼进 `throw new Error('TAG|'+...)`，WS 日志会把异常全文打出来。建议一次测：

```js
var out=[];
try{ var ui=uinfo(); out.push('ui_own='+Object.keys(ui).length); out.push('ui_qd='+ui['启动页']); }catch(e){ out.push('e='+e); }
try{ out.push('surl='+surl()); }catch(e){}
try{ var a=uinfo(); out.push('a_type='+typeof a+' size='+(a.size?a.size():'-')); }catch(e){}
try{ var u3=eval('('+String(uinfo)+')'); out.push('u3_own='+Object.keys(u3()).length); }catch(e){}
throw new Error('DIAG|'+out.join('|'));
```

判读：
- `ui_own=0` 但 `u3_own=14` ⇒ **函数体没问题，是共享作用域拿不到 source**（2.1）。
- `a.size is not a function` ⇒ 返回的是 JS 空对象（`{}`），不是 Java Map。
- 顺带看 `loginRaw` / `source.getLoginInfo()` 有没有值，区分 2.1 / 2.2。

## 4. 修复配方（不改规则，只改 jsLib + loginUrl）

### 4.1 jsLib 顶部加 source 缓存

```js
var _CSSRC = null;
function _grabSrc(ctx) {
    try { if (ctx && ctx.source) { _CSSRC = ctx.source; return _CSSRC; } } catch (e) {}
    try { if (typeof source !== 'undefined' && source) { _CSSRC = source; return _CSSRC; } } catch (e2) {}
    return _CSSRC;
}
```

### 4.2 `_fkSrc()` 改走 `_grabSrc`

```js
function _fkSrc() {
    return _grabSrc(this);
}
```

### 4.3 所有「入口函数」第一行抓一次

凡是**规则层会直接调用**、且内部还会再调别的 jsLib 函数的，都要在函数体第一行：

```js
try { _grabSrc(this); } catch (e) {}
```

18AV 的清单：`uinfo / surl / tkey / fkey / fkeyRaw / normFkey / checkFkey / saveFkey / clearFkey / diagFkey`
（通用原则：从规则里被调用的那个函数必须抓；只被内部调用的不用。）

### 4.4 loginUrl 顶层自调用加守卫

```js
/* 原来：try { normFkey(); } catch (e) {} */
try { var _s0 = _fkSrc(); if (_s0 && _s0.getLoginInfo()) normFkey(); } catch (e) {}
```

未保存登录信息时本来也没有内容可归一化，跳过无副作用；保存过的用户行为不变。

### 4.5 启动页门槛改成「只有明确关闭才隐藏」

```js
var info = uinfo();
var _qd = info['启动页'] + '';
if (_qd && _qd != 'undefined' && _qd != 'null' && _qd != '✅') {
    return '';
}
```

这样即使登录信息是旧版本保存的（没有「启动页」字段）也不会误隐藏。

## 5. 双端实测（261130）

E 真机（1125 / WS 1126）+ 带登录信息（网址=mjv008.com）：

- `uinfo` 14 键、`启动页=✅`
- `surl()` = `https://mjv008.com`（修复前恒 mjv006）
- `fkey()` = 8 条自定义分类（修复前 0）
- `startHtml` = 1733 字符（修复前 0）
- WS 列表 24 条 + 正文页解析完成

LT（1122 / WS 1123，子协议 `legado, legado.token.<b64url>`）：

- `uinfo` 14 键、网址=mjv015.com、`surl`=mjv015、`fkey`=8、`startHtml`=1790
- WS 列表 24 条 + 正文页解析完成

## 6. 移植检查清单

1. jsLib 里搜 `source` / `cookie` / `cache`：凡是**裸标识符**出现在函数体里的，都要确认该函数是「规则直接调用」还是「jsLib 内层调用」。
2. 内层调用的函数一律改成通过参数/`_grabSrc` 拿 source，不要依赖 `this`。
3. `var` 声明的新全局要预先在 jsLib 里声明（E 版 `preventExtensions()` 会阻止运行时新增全局）。
4. `loginUrl` / `jsLib` 末尾不要放顶层自调用；必须放就加「已保存登录信息」守卫。
5. 修完在 E 与 LT 各跑一次真机探针 + 列表/正文调试；LT 的 WS 记得带子协议。

---

## 7. 261231 补证（尚香书苑）：jsLib 函数体内**所有**规则绑定都不可见；`cookie.setCookie` 单条静默失效；`loginUi @js` 的版本差异

### 7.1 探针实测：外层 @js 作用域齐全，jsLib 函数体内全空

用「临时书源 + WS 1126 调试」在 E 端分别探测 **外层 `@js:` 作用域**（`searchUrl` / `ruleSearch.bookList` / `ruleSearch.name` / `ruleBookInfo.name`）与 **jsLib 函数体内**：

| 作用域 | cache | source | java | cookie | result | baseUrl | key | page | book | chapter | java.ajax | java.getSource | source.getVariable | cache.get |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 外层 @js（searchUrl / 规则） | object | object | object | object | string / object | string | string（仅 searchUrl） | number（仅 searchUrl） | object | object（规则） | function | function | function | function |
| **jsLib 函数体内** | ✗ ReferenceError | ✗ | ✗（`java` 退化成 Rhino `JavaPackage`：`java.ajax` 报「无法调用对象 [JavaPackage java] 中的属性 ajax。它不是一个函数，而是 object」） | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |

结论（比 §2 更狠）：**E 版 jsLib 函数体内不是「没有裸 source/cookie」，而是所有规则绑定都取不到**。jsLib 入口函数必须把 `java / src / cache / cookie / result / baseUrl` **全部显式传参**；调用点（外层 `@js:` 文本）里这些绑定是齐的。
（LT 端 jsLib 函数体内能直接看到 `cache`/`source`，所以同一份 jsLib 在 LT 上「看起来正常」，在 E 上静默降级。）

### 7.2 修法配方（本次落地）

1. 缓存读写统一走守卫函数，`cache` 显式传参且允许为 null（无绑定时静默跳过，不炸链路）：
```js
function SXS_cget(cache, k) { try { if (cache) { return String(cache.get(k) || ''); } } catch (e) { } return ''; }
function SXS_cput(cache, k, v, ttl) { try { if (cache) { cache.put(k, v, ttl); return true; } } catch (e) { } return false; }
function SXS_cdel(cache, k) { try { if (cache) { cache.delete(k); return true; } } catch (e) { } return false; }
```
2. 按钮 action 用 IIFE 在**外层**取 `cache`/`cookie` 再传参（字符串在 jsLib 里生成，点击时才求值）：
```js
function SXS_act(body) {
  return "(function(){var c=null;try{c=cache}catch(e){}var k=null;try{k=cookie}catch(e2){}" + body + "})()";
}
// rows.push({ name:'退出登录', type:'button', action: SXS_act('return SXS_pLogout(java,c,k);'), style:{...} })
```
3. URL 作用域封装：`@js:SXS_furl2(java,'7','','dateline')`（`AnalyzeUrl` 两端都实现 `getSource()`，比在 jsLib 里摸 `source` 稳）。
4. `searchUrl` / `header` / 详情 `intro`、`downloadUrls` 统一写成「外层解析 source（`source` → 兜底 `java.getSource()`）+ 显式传参」：
```js
searchUrl = "@js:(function(){var c=null;try{c=cache}catch(e){}var s=null;try{s=source}catch(e2){}if(!s){try{s=java.getSource()}catch(e3){}}return SXS_search(java,s,key,page,c);})()"
```
修复前 E 端「formhash 缓存 / 30 秒搜索节流 / searchid 翻页复用」全部静默失效（jsLib 里 `cache` ReferenceError 被 try/catch 吞掉），修复后与 LT 行为一致。

### 7.3 E 端 `cookie.setCookie(url, 单条)` 静默失效，`replaceCookie(url, 整串)` 才生效

调试期要把测试账号 Cookie 注入 E 端（E 的 LAN 服务**没有** cookie 端点），只能借「临时书源 side-effect」：
保存临时源 → WS 1126 调试触发 `searchUrl` 的 `@js:`（**必须写在外层作用域**，jsLib 函数体内没有 `cookie`）→ 删除临时源并 `/getBookSource` 回读确认已删。

实测（19 条 Cookie）：
- `cookie.setCookie('https://sxsy31.com/', 'k=v')` 逐条调用：**不抛错但完全不生效**（`set=19`，随后 `cookie.getCookie()` 只有站点下发的 24 字符、`hasAuth=false`、jar 请求 `uid=0`）。
- `cookie.replaceCookie('https://sxsy31.com/', 全部用 '; ' 拼接)`：**生效**（读回 936 字符，jar 请求 `uid=9408`）。
- **诊断分层法**：先用显式 Cookie 头 `java.ajax(url, JSON.stringify({headers:{Cookie: pairs.join('; '), 'User-Agent': UA, Referer: base}}))` 判断「站点是否接受该会话」——本次 `uidHdr=9408`（接受）而 `uidJar=0`（jar 没带上）⇒ 问题在**存储**不在站点；若 `uidHdr=0` 则是站点侧（IP 绑定 / 会话失效 / UA 风控），别再折腾存储。
- 注入用的临时源要带与正式源一致的浏览器头（UA + Referer），否则站点可能重置会话（下发新 saltkey、`mobile=deleted`、`auth=deleted`）。

### 7.4 `loginUi` 的 `@js:` 支持有版本差异（旧版 E 面板会是空的）

- **旧版 E**（本地快照）：`BaseSource.loginUi()` 只是 `GSON.fromJsonArray<RowUi>(loginUi)`，`SourceLoginDialog` 直接用 → `loginUi: "@js:..."` 解析失败、面板空白；按钮 action 走 `source.evalJS("$loginJS\n$action")`（`java` = BaseSource，**没有** `reLoginView`）。
- **新版 E（main，2026-12-28 起）**：已同步 LT 的 `SourceLoginDialog`——`onFragmentCreated` 识别 `@js:`/`<js>` → `evalUiJs(codeStr)`（`source.evalJS("$loginJS\n$jsStr")` + `result/book/chapter`）；按钮 action 作用域 `java = SourceLoginJsExtensions`（有 `reLoginView`）+ `result/book/chapter/isLongClick`；`reUiView` 回调存在 ⇒ **`@js:` 动态面板 + 点击后重绘在 E 端可用**。
- **版本判定探针**（外层 `@js:` 里跑，返回值塞进 URL 便于从调试日志读回）：
```js
typeof source.refreshJSLib   // 新版独有 → 'function'
typeof source.putConcurrent  // 新版独有 → 'function'
typeof source.putVariable    // 新版独有 → 'function'
// 旧版独有函数：source.loginUi()（新版只有 loginUi 属性，没有这个函数）
```
本次设备端 E = 新版（三项均为 function），故最终采用 `@js:SXS_rows(source)` 动态面板。

### 7.5 「静态 JSON + JS 内存改写 loginUi」这条路走不通

想让面板在旧版 E 也能用静态 JSON、再靠 JS 动态改按钮文字？实测 **JS 改不了 `source.loginUi`**：
- LT 的 `BaseSource` **没有** `setLoginUi` / `putLoginUi`（只有 `getLoginUi`），Rhino 里 `source.loginUi = json` **静默无效**（读回还是旧值，不报错）；
- `source.getClass()` 被 RhinoClassShutter 拦成 `null`（「无法调用 null 的方法 getMethods」），反射也走不通。
⇒ 动态面板只能靠 `@js:` loginUi + `java.reLoginView()`；要兼容旧版 E 只能二选一（本次按设备实况选 `@js:`，并在书源注释里写明「需较新版本 Legado-E」）。
