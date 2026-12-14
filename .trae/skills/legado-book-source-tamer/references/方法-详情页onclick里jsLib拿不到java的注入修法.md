# 方法：`<button>@onclick:` 里 jsLib 函数拿不到 `java` —— 必须显式注入

> 来源：禁漫天堂免代理直连源 v24→v25（2026-12-14，LT + E 双端实测）
> 现象原话：「点加入收藏夹之后自动刷新面板」→ 实际表现是**收藏成功了但面板不刷新**
> 交叉引用：[详情页交互按钮选型树](方法-详情页交互按钮选型树.md)（通道选择）、
> [详情页写操作按钮与关系态显示](方法-详情页写操作按钮与关系态显示.md)（写操作收尾 refreshBookInfo）

---

## 0. 一句话结论

`<button>@onclick:JS</button>` 的 JS 跑在 **bindings 作用域**（`java` 是真 JsExtensions），
但 jsLib 里的函数**定义在共享作用域**（`java` 是空壳）。
→ 想从 onclick 里调到 jsLib 函数并让它用上 `java`，**必须在 click 串里先 `jmi(java, ...)`**。

---

## 1. 现象与误判

| 看到的 | 真相 |
|---|---|
| 点「＋ 3D」，toast 没出来 / 面板没变 | 写操作**已经成功**（服务端有数据），只是 `refreshBookInfo()` 没发出去 |
| 手动下拉一次详情页，按钮就对了 | 印证「写成功、刷新失败」 |
| `eval_js` 里测一切正常 | `eval_js` 的 `java` 是**真** JsExtensions，复现不了 onclick 的处境 |

**这是最容易误判成「接口坏了」的一类问题**。判别口诀：
**手动下拉能变对 → 一定是刷新链路问题，不是数据问题。**

---

## 2. 源码级根因

### 2.1 onclick 的执行环境（有真 java）

`BookInfoViewModel.onButtonClick`：

```kotlin
fun onButtonClick(activity: AppCompatActivity, name: String, click: String) {
    val source = bookSource ?: return
    val book = bookData.value ?: return
    execute {
        val java = SourceLoginJsExtensions(activity, source)
        runScriptWithContext {
            source.evalJS(click) {
                put("result", null)
                put("java", java)      // ★ 真 SourceLoginJsExtensions
                put("book", book)
                // ★ 注意：没有 put("source", ...)！只有 java / book / result
            }
        }
    }
}
```

`SourceLoginJsExtensions` 继承链：`RssJsExtensions : JsExtensions`，所以有
`refreshBookInfo()` / `refreshExplore()` / `ajax` / `toast` / `getSource()`。

### 2.2 jsLib 函数体里 java 是空壳

jsLib 里的 `function favTapAdd(){}` 定义在**共享作用域**，函数体执行时查 `java`：

```
typeof java            === 'object'      ← 看起来有
typeof java.ajax       === 'object'      ← 但成员是 object 不是 function！
typeof java.refreshBookInfo === 'object' ← 同上
```

所以：

```js
function J() {
  if ($J) return $J;
  try { if (typeof java !== 'undefined' && java && typeof java.ajax === 'function') return java; } catch (e) {}
  return null;      // ← onclick 场景下必然走到这里
}
```

```js
try { J().refreshBookInfo(); } catch (e) { }   // J() 是 null → TypeError → 静默吞掉
```

### 2.3 为什么不能靠 Packages 反射兜底

试过两条路，**都不通**：

```js
// 路 A：反射发 EventBus
Packages.org.greenrobot.eventbus.EventBus.getDefault()
// → TypeError: getDefault 不是函数，它是 object
//   （Rhino 把 Java 类解析成 JavaPackage 空壳，静态方法拿不到）

// 路 B：反射 EventBus 常量
Packages.io.legado.app.constant.EventBus.REFRESH_BOOK_INFO
// → 同样拿不到常量值
```

`EventBus.REFRESH_BOOK_INFO = "refreshBookInfo"`（字符串常量），
但**没法从 Rhino 侧把事件真的 post 进去**（缺 Bus 实例）。

→ **唯一可行路径：在 click 作用域里注入真 java 给 jsLib 用。**

---

## 3. 修法：`jmClick()` 生成带注入的 click 串

```js
/* 单引号用 fromCharCode，不受传输层破坏 */
function sq() { return String.fromCharCode(39); }

function jmClick(callExpr) {
  var q = sq();
  /* ⚠ onButtonClick 的 bindings 只有 java / book / result，没有 source！
     所以必须 typeof source 判定，拿不到就用 java.getSource()。 */
  return '(function(){try{var _s=(typeof source!==' + q + 'undefined' + q + ')?source:null;' +
         'if(!_s){try{_s=java.getSource()}catch(e0){}}' +
         'jmi(java,_s,null,' + q + q + ')}catch(e){}' +
         'var r=' + q + q + ';try{r=String(' + callExpr + ')}catch(e2){r=' + q + '⚠ 出错：' + q + '+e2}' +
         'try{if(r){java.toast(r)}}catch(e3){try{J().toast(r)}catch(e4){}}' +
         'return r})()';
}
```

生成的 click 串（实测产出）：

```js
(function(){
  try{
    var _s=(typeof source!=='undefined')?source:null;
    if(!_s){ try{_s=java.getSource()}catch(e0){} }
    jmi(java,_s,null,'')            // ★ 注入真 java 到 jsLib 内部的 $J
  }catch(e){}
  var r='';
  try{ r=String(favTapAdd('1233386','271798')) }catch(e2){ r='⚠ 出错：'+e2 }
  try{ if(r){ java.toast(r) } }catch(e3){ try{ J().toast(r) }catch(e4){} }
  return r;
})()
```

三个要点：
1. **`jmi` 必须在 click 里调**（在 bindings 作用域），不能在 jsLib 里调（共享作用域拿不到真 java）；
2. **不能用 `eval` 包一层**：`eval` 在 jsLib 内部执行，作用域还是共享作用域，等于白注入；
3. **不能写 `&&` 和裸 `<`**：`@onclick` 里禁（HTML 解码期会断），统一用 IIFE + 分号。

### 3.1 按钮生成处怎么用

```js
H.push('<button>＋ ' + esc(lab) + '@onclick:' +
       jmClick('favTapAdd(' + sq() + a + sq() + ',' + sq() + jsArg(fid) + sq() + ')') +
       '</button>');
```

注意 `esc(lab)`（显示名转义）与 `jsArg(fid)`（onclick 参数删除危险字符）是**两套清洗**，别混用。

---

## 4. 一个反直觉的实测细节

`eval_js` 外层看到的 `$J` 与 jsLib 内部的 `$J` **不是同一个变量**。

实测：

```js
// 外层
$J = {tag:'OUTER'};
J()            // → 返回 {tag:'PROBE'}（上一次 jmi 注入的），不是 OUTER
$J.tag         // → 'OUTER'
```

原因：Legado 把 jsLib 整个包进函数作用域（`var $J` 是那个包装函数的局部变量），
`eval_js` 在**外层**执行，两者不共享。

**这带来两个实践后果**：
1. **不能在外层用 `$J` 断言注入是否成功**，只能在 click 里注入后看 `J()` 的返回；
2. 但 `jmi` 与 `J` 在**同一个** jsLib 包装作用域里，所以 `jmi` 能改到 `J` 读的那个 `$J` ——
   实测 `jmi(REAL)` 后 `J() === REAL` 为 **true**，`J().refreshBookInfo()` 真的被调用。

验证代码（在 eval_js 里跑）：

```js
var REAL = { tag:'REAL', refreshBookInfo:function(){ /* 打点 */ }, ajax:function(){return '';} };
jmi(REAL, null, null, '');
J() === REAL            // → true
jmRefreshInfo()         // → 1（走 J() 分支），且 refreshBookInfo 被调用
```

---

## 5. 配套：让刷新函数"说实话"

既然刷新可能失败，就别在提示里硬写「已刷新」。改成分支：

```js
function jmRefreshInfo() {
  try { var j = J(); if (j && typeof j.refreshBookInfo === 'function') { j.refreshBookInfo(); return 1; } } catch (e) {}
  try {   // 兜底：某些环境 source 上有同名方法
    var s = SR();
    if (s && typeof s.refreshBookInfo === 'function') { s.refreshBookInfo(); return 2; }
  } catch (e3) {}
  return 0;
}

function favTapAdd(aid, fid) {
  ...
  var okR = jmRefreshInfo();
  return okR ? ('★ 已加入「' + nm + '」，详情页已刷新')
             : ('★ 已加入「' + nm + '」\n（面板没能自动刷新，下拉一次详情页即可）');
}
```

这样即使用户装的版本注入链路有差异，也**不会给出误导性文案** ——
这比"静默失败"和"假装成功"都好。

---

## 6. 自查清单

| # | 检查项 | 不做的后果 |
|---|---|---|
| 1 | `@onclick` 里第一句就 `jmi(java, ...)` | jsLib 函数拿不到 java，所有 `J().xxx` 静默失效 |
| 2 | `jmi` 写在 click 串里，不是写在 jsLib 函数里 | 写在 jsLib 里拿到的是空壳，白写 |
| 3 | 不用 `eval` 包一层 | eval 在共享作用域执行，注入无效 |
| 4 | `typeof source` 判定 + `java.getSource()` 兜底 | `onButtonClick` 没有 source，直接引用抛 ReferenceError |
| 5 | `@onclick` 内禁 `&&` 与裸 `<` | HTML 解码期断掉，按钮点击无反应 |
| 6 | 刷新返回值参与文案 | 失败时仍说"已刷新"，用户会当成 bug 反复报 |
| 7 | 用 `eval_js` 验证时别信「一切正常」 | eval_js 的 java 是真的，复现不了 onclick 处境 |
| 8 | 判据用「手动下拉能否变对」 | 能变对 = 刷新链路问题，不是数据问题 |

---

## 7. 验证方法（可复用的三档）

### 档 1：click 串静态体检

```js
var c = jmClick("favTapAdd('1233386','271798')");
c.indexOf('<') >= 0        // 必须 false（裸 <）
c.indexOf('&&') >= 0       // 必须 false
c.indexOf('jmi(') >= 0     // 必须 true（有注入）
c.indexOf('typeof source') >= 0   // 必须 true（有 source 判定）
```

### 档 2：注入链路断言（唯一能证明修好的）

```js
var REAL = { tag:'REAL', refreshBookInfo:function(){ hit=true; }, ajax:function(){return '';} };
var hit = false;
jmi(REAL, null, null, '');
J() === REAL          // 必须 true
jmRefreshInfo()       // 必须返回 1，且 hit 必须变成 true
```

### 档 3：真实 intro 产出检查

```js
// 伪造 result 后跑 jmIntro()
var intro = jmIntro();
intro.indexOf('<usehtml>') === 0                        // true
intro.substring(intro.lastIndexOf('<')) === '</usehtml>' // true
// 每个 @onclick 都要有 jmi( 且没有 &&
```

### 档 4：真机目视

点按钮 → toast 出现 → 按钮从「＋ 3D」变成「★ 已在「3D」」，**不需要手动下拉**。

---

## 8. 附带发现：`refreshExplore` 同理

`FavNewFromInput`（新建收藏夹）里也要 `jmRefreshExplore()`：

```js
function jmRefreshExplore() {
  try { var j = J(); if (j && typeof j.refreshExplore === 'function') { j.refreshExplore(); return 1; } } catch (e) {}
  try {
    var s = SR();
    if (s && typeof s.refreshExplore === 'function') { s.refreshExplore(); return 2; }
  } catch (e2) {}
  return 0;
}
```

注意 `refreshExplore` 内部会 `clearExploreKindsCache()`（清内存 Map + 磁盘 ACache），
是「新建夹后立刻在发现页可见」的唯一途径（详见 exploreKinds 缓存篇）。

⚠ `refreshExplore` 有线程断言：`if (isMainThread) error(...)`。
`onButtonClick` 走 `execute { }`（IO 线程），没问题；但**不要在 UI 线程直接调**。

---

## 9. 验证记录

| 项 | 结果 |
|---|---|
| `jmi(REAL)` 后 `J() === REAL` | ✅ true |
| `J().refreshBookInfo()` 真的被调用 | ✅ 打点命中 |
| `jmRefreshInfo()` 返回 1 | ✅ |
| 真实 intro 里 5 个 onclick 全部含 `jmi(` | ✅ 5/5 |
| onclick 里无裸 `<` / 无 `&&` | ✅ 5/5 |
| `debug_source` 全链路（搜索→详情→目录→正文） | ✅ |
| `check_source` | ✅ 1/1 |
| LT / E 双端 jsLib 逐字节一致 | ✅ |
| E 版 intro 里 onclick 同样带 `jmi` 注入 | ✅ |
