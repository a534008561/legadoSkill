# 方法：第一版主网（diyibanzhu 家族）书源 —— 分类 tid 被服务端忽略、被截断的 `&nbsp;`、多线路发布页面板

> 沉淀来源：261215 为「第一版主」APP 同名站点 m.03banzhu.cc 制作书源。
> 工具链：ProxyPin 抓包 + MT 管理器 MCP 读 APK + LegadoTeam MCP 调试 + LAN 1122/1125 双端交付。
> 成品：`examples/第一版主网_diyibanzhu_多线路.json`（check_source 1/1，双端回读一致）。

---

## 一、站点定性

| 项 | 结论 | 证据 |
|---|---|---|
| 主站 | `https://m.03banzhu.cc`（WAP 模板，UTF-8） | 抓包 + 直连 |
| 家族域名 | m.diyibanzhu.me / m.05banzhu.com / m.06banzhu.com / m.07banzhu.com / m.03banzhu.com / m.03banzhu.cc / m.04banzhu.com | 发布页 `https://diyibanzhu.quan--er.com/dizhi.html` 的 `li.link-item > a` |
| 登录 | **不需要**。游客直接搜索、看目录、读正文 | 全程无 Cookie/无 token |
| 搜索 | `GET /wap.php?action=search&objectType=2&wd=<urlencoded>` | 抓包是 POST，但 GET 同样返回完整结果（实测 15~20 条/页），书源用 GET 更省事 |
| 搜索分页 | **站点不支持**。结果页没有 `div.pagelistbox`，单页最多 20 条 | `grep pagelistbox search.html` 为空 |
| 目录 | `/list/{bookId}.html`；分页 `/list/{bookId}_{每页数}_{页码}.html` | `div.pagelistbox a.nextPage` 指向 `9318_520_2.html` |
| 正文 | `/view/{chapterId}.html`；章内分页 `/view/{chapterId}_{页码}.html` | `center.chapterPages` 里 `span.curr` 的下一个 `a` |
| 封面 | 全站占位图 `/images/jipin-default.jpg`，**无真实封面** | 首页/详情/搜索三处一致 |

### UA / header

抓包里 App 自带：
```
User-Agent: Mozilla/5.0 (Linux; Android 10; MI 8 Build/QKQ1.190828.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/74.0.3729.186 Mobile Safari/537.36
X-Requested-With: com.diyibanzhu
```
书源 header 直接用这套（`X-Requested-With` 可以不带，带上更贴近 App）。

---

## 二、★坑 1：TLS 握手被重置 —— 只有特定 TLS 指纹能通

### 现象
- 工作区 `curl` / `curl_cffi impersonate=chrome99/chrome110` → `Recv failure: Connection reset by peer`
- `curl_cffi impersonate=chrome120` → **200 正常**
- Legado App 内 `java.get()` 前 1~2 次可能抛 `SSLHandshakeException: Connection reset by peer`，之后正常

### 结论
站点前置有按 **TLS ClientHello 指纹** 做的过滤（不是 IP 封禁：同 IP 换指纹立刻 200）。App 侧偶发握手失败属握手抖动，**规则里必须给重试**：

```js
// 调试/自检脚本里的稳妥写法
function g(u,h){
  var last='';
  for(var i=0;i<6;i++){
    try{ var t=''+java.get(u,h).body(); if(t.length>500) return t; }catch(e){ last=''+e; }
  }
  return 'ERR:'+last;
}
```
书源正式规则里不用写重试——Legado 自带重试，实测搜索/目录/正文都能正常拿到。

★ 判据速记：`Connection reset by peer` + 同 IP 换 TLS 指纹即通 ⇒ **指纹过滤**，不是封 IP，不要急着换域名。

---

## 三、★坑 2：分类参数 `tid` 被服务端忽略（最重要的一个）

### 现象
站点频道栏写着 `/class/4.html`（玄幻·奇幻）、`/class/3.html`（仙侠·武侠）……但：

| 请求 | 结果 |
|---|---|
| `/class/4.html` | 200，但 `div.book-all-list` 列表区**完全为空**（服务端已清空该区块） |
| `/list/4.html`、`/list/3.html` | 200，`class="name"` 出现 0 次 |
| `/book/4_0_17542_1.html` | 200，30 本，标题「好看的玄幻奇幻小说大全」 |
| `/book/3_0_17542_1.html` | 200，30 本，**书单与 tid=4 完全相同** |
| `/book/8_0_17542_1.html` | 200，30 本，**还是同一份书单** |
| `/book/99_3_17542_2.html`（tid 不存在） | 200，仍是同一份书单 |
| `/wap.php?action=shuku&order=3&tid=4` / `tid=3` / `tid=8` | 标题不同，**列表内容逐条相同** |
| `/wap.php?action=list&tid=4` | 200，页面标题「作品集」，列表是**分类名本身**（其他小说/科幻·灵异…），不是书 |
| `?over=1`（完结筛选） | 返回书目状态仍全是「连载中」⇒ **失效** |

逐本查 `类型：` 字段：抽 8 本全是「其他小说」⇒ 全站书籍 kind 都写死成「其他小说」，分类信息在数据层已丢失。

### 定式
- **真正起作用的只有「排序」**：`/book/{tid}_{order}_{page}.html`，`order` = `0 最后更新 / 1 总人气 / 2 月人气 / 3 新书 / 4 字数`（实测各 order 首条书目不同）。
- `tid` 只影响 `<title>` 和面包屑，**保留它只为让 URL 长得像站点真实路径**，不要指望它筛内容。
- 因此发现页「频道」下拉**不能**当成内容筛选宣传；注释里必须写清「tid 已被服务端忽略，实际变的是排序」。
- `over=1` 完结筛选同样失效，**不要做「完本」入口**（做了会给出错误预期）。

### 二级分类的正解：标签搜索
站点没有分类树，但**标签关键词搜索真实可用**且各自结果不同：

| 关键词 | 结果数 | 首条 |
|---|---|---|
| 同人 | 20 | 楠楠(同人) |
| 熟女 | 20 | 熟女的欲望(改编) |
| NTL | 6 | 小马仙侠NTL!!! |
| 历史 | 3 | 历史六部曲 |

⇒ 用 24 个标签（同人/熟女/人妻/NTL/绿帽/后宫/调教/催眠/穿越/重生/系统/末日/校园/娱乐圈/仙侠/武侠/都市/玄幻/灵异/母子/舅妈/翁媳/姐妹/露出）拼 `/wap.php?action=search&objectType=2&wd=<预编码>` 做成「标签专题」折叠分组，这才是站内真实的二级分类。

★ 标签 URL 里的中文要**在生成书源时就 URL 编码好写死**，不要依赖 `{{encodeURIComponent(...)}}` 套在 `@js` 拼串里（exploreUrl 求值环境里双花括号替换时机与 url 类型入口不一致，容易拼出字面量）。

---

## 四、★坑 3：正文里被截断的 `&nbsp;`（`&n<br/>sp;`）与 `P>` 碎片

### 现象
部分章节 `#nr1` 的 HTML 头部长这样：
```html
P&gt;&nbsp;&nbsp;&nbsp;&nbsp;作者：Dabbit<br />
<br />
&nbsp;&nbsp;&nbsp;&nbsp;于27/2/6<br />
```
- 开头那个 `P>` 是站点自己输出残缺的 `<p>`（`<` 丢了）
- 正文中间还有 `&n<br/>sp;`（`&nbsp;` 被 `<br/>` 从中间劈开），渲染成 `&n` + 换行 + `sp;`

### 定式（顺序不能乱）
```js
// 1 先去掉章内分页导航与 font 提示
s=s.replace(/<center[^>]*class=['"]chapterPages['"][\s\S]*?<\/center>/gi,'');
s=s.replace(/<font[^>]*>[\s\S]*?<\/font>/gi,'');
// 2 再还原实体（含把被劈开的 &nbsp; 补回空格）
s=s.replace(/&nbsp;/gi,' ').replace(/&gt;/gi,'>').replace(/&lt;/gi,'<').replace(/&amp;/gi,'&');
s=s.replace(/&n\s*(<br\s*\/?>\s*)?sp;/gi,' ');
// 3 清开头空白 → 清 P> 碎片 → 再清一次空白（两步都不能省）
s=s.replace(/^[\s\u00a0\u3000]+/,'');
s=s.replace(/^P>/i,'');
s=s.replace(/^[\s\u00a0\u3000]+/,'');
// 4 清开头的裸日期行 / 作者行 / 字数行
s=s.replace(/^[\s\u00a0\u3000]*\d{4}\/\d{1,2}\/\d{1,2}[\s\u00a0\u3000]*(<br\s*\/?>)?/i,'');
s=s.replace(/作者：[^<]{0,60}<br\s*\/?>/gi,'');
s=s.replace(/字数：\d+\s*<br\s*\/?>/gi,'');
s=s.replace(/于\d{1,4}\/\d{1,2}\/\d{1,2}\s*/g,'');
// 5 压缩空行
s=s.replace(/(<br\s*\/?>\s*){3,}/gi,'<br/><br/>');
s=s.replace(/^(\s|<br\s*\/?>)+/i,'');
```

★ 关键点：
1. **必须先还原实体再清 `P>`**：`&gt;` 不还原的话开头是 `P&gt;`，`/^P>/` 匹配不到。
2. **清 `P>` 前后各要清一次空白**：`#nr1` 开头通常有 `\n\t\t\t\t`，不清掉 `^P>` 也是匹配不到。
3. `&nbsp;` 被 `<br/>` 劈开这种畸形序列，**只靠 `/&nbsp;/` 替换是修不掉的**，必须单写 `/&n\s*(<br\s*\/?>\s*)?sp;/`。

---

## 五、★坑 4：详情页三字段挤在一个 `<p class="info">` 里

详情页结构：
```html
<p class="info">
    作者：小强<br />
    类型：其他小说<br />
    字数：132979<br />
    人气：254451        </p>
```
一个 `p` 里三行，直接 `div.detail p.info@text##作者：([^\s]+)` 只会替换掉「作者：」四个字，**返回值仍是整段**（这是 Legado 正则替换的默认语义：返回处理后的整串，不是捕获组）。

正解 —— 锚定整串再取捕获组：
```
author:    div.detail p.info@text##^[\s\S]*?作者：([^\s]+)[\s\S]*$##$1
kind:      div.detail p.info@text##^[\s\S]*?类型：([^\s]+)[\s\S]*$##$1
wordCount: div.detail p.info@text##^[\s\S]*?字数：(\d+)[\s\S]*$##$1
```
搜索/发现页的 `p.info` 里是 `作者：小强 <span class="words">字数：132979</span>`，同一条 `^[\s\S]*?...` 写法通用。

简介开头也粘了脏数据：
```
作者：Dabbit于27/2/6字数：572「既然奖励已经分配好……
```
用 `div.book-intro@text##^[\s\S]*?字数：\d+\s*##` 把「作者…字数：N」整段切掉（`##` 后不写替换内容 = 删除匹配部分）。

---

## 六、发布页 + 多线路面板（loginUi 动态按钮）

### 结构
`loginUi = "<js>DB_ui(typeof source!='undefined'?source:this)</js>"`，全部函数写在 `jsLib`。

### 面板内容（无账号密码框，本站不需要登录）
| 控件 | 说明 |
|---|---|
| `type:"text"` 发布页输入框 | 默认 `https://diyibanzhu.quan--er.com/dizhi.html`，改完点①会一起保存 |
| ① 一键从发布页获取网址线路 | 正则抓 `href="https://..."`，按 host 含 `banzhu`/`diyibanzhu` 过滤后入池，保留已测速的 ms |
| ② 测试全部线路延时 | 逐条 `java.ajax(host+'/')`，判 `len>2000 && 含「第一版主」或「chapter-list」`，ms 写回 `db_lines` |
| ③ 检查当前线路连接状态 | 拉 `/list/26666.html`，按字节数 / CF 关键字 / 站点特征给结论 |
| 当前线路 | `viewName:"'当前线路：'+DB_short(DB_cur())"` |
| 每条线路一个按钮 | `viewName` 里 **ms 放最前面**：`"✓ 320ms \| m.05banzhu.com"` |

### 动态刷新
`DB_use / DB_fetch / DB_ping` 结尾都补：
```js
try{ java.refreshExplore(); }catch(e){}
try{ java.reLoginView(true); }catch(e){}   // E 版专属，LT 侧 try/catch 无害
```

### ★ 注意：`type:"label"` 不渲染
`loginUi` 的渲染 `when(type)` 只实现了 `text/password/button/toggle/select`，写 `label` 会**静默不显示**。说明行改成 `type:"button"` + `action` 弹 toast。

### ★ 注意：`viewName` 求值环境没有 `source`
`viewName` 里不能直接写 `DB_host(source)`（`source` 未定义会抛错，按钮文字变空）。用无参包装：
```js
function DB_sv(){ try{ if(typeof source!='undefined' && source) return source; }catch(e){} return this; }
function DB_cur(){ return DB_host(DB_sv()); }
```
然后 `viewName:"'当前线路：'+DB_short(DB_cur())"`。

### ★ 注意：URL 协议判断别用带 `?` 的正则
`/^https?:\/\//i` 这类正则经 MCP `save_source` 的 JSON 往返后，**`?` 会被写成 `??`**（实测 `searchUrl` 变成 `/^https??:\/\//i`，正则直接失效）。改用：
```js
if(v.indexOf('http')==0) H=v;   // 或者
if(s.indexOf('https://')==0){ s=s.substring(8); } else if(s.indexOf('http://')==0){ s=s.substring(7); }
```

---

## 七、成品规则要点速查

| 字段 | 值 |
|---|---|
| `bookSourceUrl` | `https://m.03banzhu.cc` |
| `bookUrlPattern` | `https?://(?:m\.)?(?:0[3-7]banzhu\.(?:cc\|com)\|diyibanzhu\.me)/list/\d+\.html` |
| `searchUrl` | `@js:` 拼 `{host}/wap.php?action=search&objectType=2&wd={{encodeURIComponent(key)}}` |
| `ruleSearch.bookList` | `div.book-all-list ul li.column-2` |
| `ruleSearch.bookUrl` | `a.name@href` |
| `ruleToc.chapterList` | `class.chapter-list.-1@tag.ul.0@tag.a`（**取最后一个 chapter-list**，第 0 个是「最新章节」只有 3 条） |
| `ruleToc.nextTocUrl` | `div.pagelistbox a.nextPage@href` |
| `ruleContent.content` | `div#nr1@html` + 上面的清理 `<js>` |
| `ruleContent.nextContentUrl` | `center.chapterPages span.curr + a@href`（末页无后续 `a`，天然终止） |
| `concurrentRate` | `1/2500` |

★ `ruleToc.chapterList` 的 `class.chapter-list.-1` 是关键：页面里有两个 `div.mod.block.update.chapter-list`，第 0 个是「最新章节」（只 3 条），第 1 个才是完整目录。用 `-1` 取倒数第一个，比 `:nth-of-type` 稳。

---

## 八、风控与限速

- **未主动探测搜索频率**（按要求不测）。全程只跑了少量关键词做规则验证。
- 保守设 `concurrentRate:"1/2500"`，注释里写明「请勿连续高频搜索」。
- 站点未见搜索间隔 Cookie、未见验证码、未见 CF 挑战页（只有 CDN 的 `cdn-cgi/rum` 404 噪音）。

---

## 九、双端交付

- LT 1122：`POST /saveBookSource`（带 `x-legado-token`），回读一致
- E 1125：`POST /saveBookSource`（**无密码、不要带令牌头**），回读一致
- `check_source` → `通过 1/1`
- 实测链路：搜索（15 条）→ 详情（作者/类型/字数/简介/最新章节全对）→ 目录（520 章 / 18 页翻全）→ 正文（5 页章内分页、清理后无 `P>`/无日期行）

---

## 十、v2 返工（261215 深夜）—— 四个新坑

> 起因：v1 交付后发现三处「看着能用其实没生效」的问题，逐条实测定位。

### ★坑 5：`@html` 取到的不是内层 HTML，而是**含外层容器**的整段，且实体已被解码

v1 的正文清理写的是 `div#nr1@html<js>…</js>`，JS 里按 `&nbsp;`、`&gt;` 去替换，结果**一个都没匹配上**。

探针实测（`--https://…/view/9302.html`）：

| 探针 | 结果 |
|---|---|
| `s.charCodeAt(0..4)` | `60,100,105,118,32` = `<div ` |
| `s.indexOf('&gt;')` / `indexOf('&nbsp;')` | `false` / `false` |
| `s.indexOf('P>')` | `true` |

⇒ **两点结论**：
1. `div#nr1@html` 返回的串以 `<div id="nr1">` 开头、以 `</div>` 结尾（不是 `innerHtml`），必须自己剥包裹层，否则后面所有「首行」判断都会被这个 `<div …>` 前缀带偏。
2. Legado 在 `getString` 出口已经做了一次 `unescapeHtml4`，所以 **`&nbsp;` / `&gt;` / `&#xa0;` 这类命名/数字实体在 JS 里已经是字符了**，写 `/&nbsp;/` 永远匹配不到。

但站点真正的缩进空白是 **`&#xa0;`（数字实体）**，`unescapeHtml4` 会把它变成 `\u00a0`，而 `\s` 在 Rhino 里**不匹配 `\u00a0`**，于是 `plain()` 里的 `replace(/[\s\u00a0\u3000]/g,'')` 必须显式带上 `\u00a0`，否则「作者：xxx」这行永远判不成「纯空白行」。

正确的清理骨架（最终采用）：

```js
s = s.replace(/^\s*<div[^>]*>/i, '');        // 剥外层开标签
s = s.replace(/<\/div>\s*$/i, '');           // 剥外层闭标签
// 数字实体兜底（万一某天出口不再 unescape）
s = s.replace(/&#x([0-9a-fA-F]+);/g, function(m,h){var c=parseInt(h,16);return (c>0&&c<1114112)?String.fromCharCode(c):' ';});
s = s.replace(/&#(\d+);/g, function(m,d){var c=parseInt(d,10);return (c>0&&c<1114112)?String.fromCharCode(c):' ';});
s = s.replace(/\u00a0/g, ' ');
function plain(x){ return (''+x).replace(/<[^>]*>/g,'').replace(/[\s\u00a0\u3000]/g,''); }
```

★ 判据速记：**`@html` 的 `@` 后面取的是节点「自身 HTML」而不是 innerHTML；判断「这行是不是脏行」前，先把 `\u00a0` 当空白清掉，否则永远判不中。**

### ★坑 6：`exploreUrl` 少了 `@js:` 前缀 → `check_source` 报「发现规则为空」

v1 改发现页时新写的 `explore_v7.js` 开头直接是 `(function(){…})()`，生成时也忘了补 `@js:`。结果：

- `check_source` → **`校验失败:发现规则为空`**（虽然 `enabledExplore=true`、`exploreUrl` 有 3KB 内容）
- `debug_source` 里发现页仍能跑（因为直接给了 URL，走的是 `ruleExplore` 而不是 `exploreUrl`）

⇒ **`exploreUrl` 不是以 `@js:` / `<js>` / 合法 URL 开头时，Legado 认为「没有发现规则」**，`check_source` 直接判失败。这类错误在单页调试里完全看不出来，只有 `check_source` 会暴露。

★ 定式：生成脚本里对 `exploreUrl` 做一次断言
```python
assert EXPLORE.startswith('@js:') or EXPLORE.startswith('http')
```

### ★坑 7：`||` 回退与 `##` 正则替换不能混在同一条规则里

榜单页（`/rank.html`）与书库页（`div.book-all-list ul li.column-2`）是两套 DOM，想用 `||` 做回退：

```
"bookList": "div.book-all-list ul li.column-2||div.rank-switch.p1 ul.list li"   ← 可用
"author":   "p.info@text##^…作者：([^\s]+)…$##$1||dt@text##^\[([^\]]+)\]$##$1"  ← 坏
```

`SourceRule` 的构造顺序是**先 `splitSourceRule` 拆 `<js>`/`@js:`，再在 `SourceRule.init` 里按 `##` 拆替换**，`||` 的拆分发生在 `AnalyzeByJSoup.getElements/getStringList` 内部、**更晚**。所以带 `##` 的 `||` 串会被 `##` 先切碎，第二段的 CSS 选择器变成 `dt@text` 的一部分，回退彻底失效（实测 `author` 返回空）。

★ 正解：**回退用 `||` 只放纯 CSS；需要多种取值逻辑时改用 `@js:` 一条搞定**：

```
"author": "@js:(function(el){var a=''+el.select('p.info a.author').text();if(a)return a;var t=''+el.select('p.info').text();var m=/作者：\s*([^\s]+)/.exec(t);if(m)return m[1];var d=''+el.select('dt').text();d=d.replace(/^\[/,'');d=d.replace(/\]$/,'');return d;})(result)"
```

★ 另一个易踩点：`p.info@text` 在**搜索页**里作者是纯文本（`作者：小强`），在**书库/榜单页**里作者是 `<a class="author">`，所以 `@js` 里要按「`a.author` → `p.info` 正则 → `dt` 去括号」三级兜底。

### ★坑 8：`ruleContent.content` 里的 `<js>` 不能调 jsLib 函数（会被当空实现）

想图省事把清理逻辑挪进 `jsLib` 变成 `DB_clean(result)`，规则写成 `div#nr1@html<js>DB_clean(result)</js>`，实测**正文完全没被清理**（作者行/日期行原样保留），而同样逻辑内联在 `<js>…</js>` 里就正常。

原因：正文页解析走 `AnalyzeRule` 的 `evalJS`，其 `TopLevel` 作用域来自 `source.getShareScope()`；`jsLib` 只在**书源登录面板 / 发现页 action** 等经由 `BaseSource` 初始化的路径里被 eval 进共享作用域。正文规则这条链上取到的是 `SharedJsScope.getCryptoScope(...)`，**看不到 `jsLib` 定义的函数**（且不报错，直接 `undefined` 当返回值）。

★ 定式：**正文清理一律内联写在 `ruleContent.content` 的 `<js>…</js>` 里**，不要指望 `jsLib`。

### ★坑 9：调试探针必须用 IIFE，裸 `return` 会报「返回的值无效」

写一次性探针时图快：
```js
div#nr1@html<js>var s=''+result; return 'N='+s.length;</js>   ← 报 返回的值无效
```
Rhino 顶层不允许 `return`。探针一律写成：
```js
div#nr1@html<js>(function(){ var s=''+result; return 'N='+s.length; })()</js>
```

同理，`java.log` 里做 `.replace(/\s+/g,' ')` 会撞上 `String.replace` 的 Java 重载歧义（`replace(char,char)` vs `replace(CharSequence,CharSequence)`），要先 `''+x` 转成 JS 字符串。

### 返工后的实测结论（v13）

| 项 | 结果 |
|---|---|
| `check_source` | **通过 1/1** |
| 搜索「斗罗」 | 15 条，书名/作者/字数/最新章节/详情链接全对 |
| 搜索「斗破」 | 20 条 |
| 发现 · 全库 `/book/0_17542_1.html` | 30 条，作者「秦苏」、字数「19.3万字」正常 |
| 发现 · 榜单 `/rank.html` | 30 条（`||` 回退到 `div.rank-switch.p1 ul.list li`），作者取 `dt` 去括号 |
| 发现 · 标签专题 `/wap.php?…wd=同人` | 20 条 |
| 目录 | 520 章 / 18 页翻全 |
| 正文 `/view/9302.html` | 5 页章内分页，作者行+残缺日期行（`26年月2日`）已剥，缩进正常 |
| 正文 `/view/6009.html` | 首行 `P>  作者：wps1986` 已剥，结尾 `【未完待续】[ 本章完 ]` 已剥 |
| 双端 LAN 1122/1125 | 保存 + 回读 ALL MATCH |

### 分类入口的最终做法（替代 v1 的纯 tid）

实测复核：`tid` 依旧被忽略（`0/4/3/2/1/6/8` 六个 tid 的 `/book/{tid}_0_17542_1.html` 首 3 本完全相同），`over=1` 依旧失效，`order` 有效（`0 最后更新 / 1 总人气 / 2 月人气 / 3 新书 / 4 字数`，首条书目各不相同）。

所以发现页「分类」下拉改为**站内真实可用的标题关键词检索**：

| 分类 | URL |
|---|---|
| 全部 | `/book/{order}_17542_{page}.html` |
| 玄幻/仙侠/武侠/都市/穿越/科幻/灵异/历史 | `/wap.php?action=search&objectType=2&wd=<预编码>` |

实测各关键词命中数：玄幻 8、仙侠 20、都市 20、穿越 20、科幻 3、灵异 5、武侠 17、历史 3。
（注意：`玄幻奇幻`/`仙侠武侠` 这类**频道全名**作关键词返回 0 条，必须用 `玄幻`/`仙侠` 这种短词。）

★ 这个「关键词当分类」的做法要写进 `bookSourceComment`，否则用户会以为是站内真实分类树。

---

## 十一、v14：登录面板「点按钮毫无反应」的两个致命坑（源码级）

> 用户反馈「登录页面进不去」。实测面板能弹出、能渲染，但**每个按钮点了都毫无反应**。
> 根因两条，都在 `SourceLoginDialog` 源码里，跟书源规则本身无关。

### ★坑 10：`loginUrl` 为空 ⇒ 所有按钮点击被直接 `return`

`SourceLoginDialog.handleButtonClick()`（LT 版 `SourceLoginDialog.kt:791`、E 版 `e_SLD_main.kt:697`，两版代码**完全一致**）：

```kotlin
private fun handleButtonClick(source: BaseSource, action: String?, name: String, isLongClick: Boolean) {
    lifecycleScope.launch(IO) {
        if (action.isAbsUrl()) {
            context?.openUrl(action!!)
        } else if (action != null) {
            val buttonFunctionJS = action
            val loginJS = loginUrl ?: return@launch      // ← loginUrl 为空，整段 return
            ...
            source.evalJS("$loginJS\n$buttonFunctionJS") { ... }
        }
    }
}
```

`loginUrl` 来自 `onFragmentCreated` 里的 `loginUrl = source.getLoginJs()`，而 `BaseSource.getLoginJs()`：

```kotlin
fun getLoginJs(): String? {
    val loginRule = loginUrl?.trim()
    if (!loginRule.isNullOrBlank()) return extractInlineJs(loginRule) ?: loginRule
    return null
}
```

⇒ **书源 `loginUrl` 留空，`getLoginJs()` 返回 null，`loginJS` 为 null，按钮点击直接 return**。面板渲染正常、按钮也在，但点了什么都不发生，且**不报错、不打日志**，极难自查。

同理 `login(source)`（点工具栏「确定」）也是 `val loginJS = loginUrl ?: return@launch`。

★ 定式：**只要 `loginUi` 里有 `button` 且 action 是 JS（不是 http 开头的 URL），`loginUrl` 就必须非空**，把所有面板函数写进 `loginUrl`（不是 `jsLib`）。

对照本仓库已跑通的同类源，全是这个结构：

| 源 | `loginUi` | `loginUrl` 长度 |
|---|---|---|
| 逆次元ACG | `<js>NROWS(...)</js>` | 7757 |
| rrssk聚合_45域名_v9.2 | `<js>(function(){...})()` | 7660 |
| 哔哩轻小说_APP接口 | `<js>BLN_loginUi()</js>` | 6339 |
| **第一版主网 v13（坏）** | `<js>DB_ui(...)</js>` | **0** |

### ★坑 11：按钮 action 的作用域里**没有 `source`**，只有 `java` / `result` / `book` / `chapter` / `isLongClick`

`handleButtonClick` 的绑定（源码原文）：

```kotlin
source.evalJS("$loginJS\n$buttonFunctionJS") {
    put("java", sourceLoginJsExtensions)   // ← 注意：java 不是 BaseSource，是 SourceLoginJsExtensions
    put("result", getLoginData(rowUis))
    put("book", viewModel.book)
    put("chapter", viewModel.chapter)
    put("isLongClick", isLongClick)
}
```

⇒ 两个差异必须记住：

1. **没有 `source`**。v13 的 action 写成 `DB_ping(java,source)`，点击时 `source` 未定义 → `ReferenceError` → 被 `runCatching` 吞掉，只写进 AppLog，界面上依然「毫无反应」。
2. **`java` 不是 BaseSource**，而是 `SourceLoginJsExtensions`（继承链 `SourceLoginJsExtensions : RssJsExtensions : JsExtensions`）。所以：
   - ✅ 有：`java.getSource()`（拿回 BaseSource）、`java.toast()`、`java.ajax()`、`java.put()/get()`、`java.refreshExplore()`
   - ❌ 没有：`java.setVariable()` / `java.getVariable()`（这两个在 `BaseSource` 上）→ 必须先 `java.getSource()` 再调
   - ❌ 没有：`java.reLoginView()`（这个方法在 `SourceLoginJsExtensions` 自身，LT 版经实测 `typeof java.reLoginView === 'undefined'`，E 版才有）

★ 定式：action 一律写成只传 `java`，函数内部自己取 source：

```js
// action 字符串
'DB_ping(java)'
// 函数内部
function DB_ping(java){
  var sv=null; try{ sv=java.getSource(); }catch(e){}
  ... sv.getVariable() / sv.setVariable(h) / sv.put() ...
  try{ java.reLoginView(true); }catch(e){}   // LT 版没有，靠 try/catch 兜
}
```

实测（`java.getSource()` 在应用内可正常返回 `BookSource(...)` 全字段）。

### ★坑 12：`loginUrl` 有内容但没定义 `login()` ⇒ 点「确定」弹「登录出错」

`login(source)` 里（LT `SourceLoginDialog.kt:844`）：

```kotlin
val buttonFunctionJS = "if (typeof login=='function'){ login.apply(this); } else { throw('Function login not implements!!!') }"
```

本站不需要登录，但用户点「确定」会走这条路。`loginUrl` 一旦非空（坑 10 的修复前提），就必须补一个空 `login()`，否则抛错并 toast「登录出错\nFunction login not implements!!!」。

```js
function login(){ try{ java.toast('本站无需登录，游客可直接搜索阅读'); }catch(e){} }
```

### 修复后的结构（v14）

| 字段 | v13（坏） | v14（好） |
|---|---|---|
| `loginUi` | `<js>DB_ui(...)</js>` | 同（不变） |
| `loginUrl` | **空** | 全部面板函数 + `login()`（6807 字符） |
| `jsLib` | 面板函数 + `DB_clean` | **空**（正文清理已内联在 `ruleContent`） |
| action 传参 | `DB_ping(java,source)` | `DB_ping(java)` |

### 实测验证（v14）

| 项 | 结果 |
|---|---|
| `getLoginJs()` | 长度 6806（v13 为 null） |
| 面板渲染 | 13 行：1 输入框 + 4 功能按钮 + 7 条线路 + 1 说明 |
| `db_now` action（无 source 作用域） | OK |
| `db_ping` / `db_chk` / `db_ln0`（无 source 作用域） | 全部 OK |
| `check_source` | 通过 1/1 |
| 双端 LAN 1122/1125 | 保存 + 回读 ALL MATCH（loginUrl 6807、jsLib 0） |
| 搜索「斗破」→ 详情 → 目录 → 正文 | 无回归，正文清理仍生效 |

★ 自查口诀：**登录面板「能弹出但按钮没反应」＝先查 `loginUrl` 是否为空，再查 action 里是不是写了 `source`。**
