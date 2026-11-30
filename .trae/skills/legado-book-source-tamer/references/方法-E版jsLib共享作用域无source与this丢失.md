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
