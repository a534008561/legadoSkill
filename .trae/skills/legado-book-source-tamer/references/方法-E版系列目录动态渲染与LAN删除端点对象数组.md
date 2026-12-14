# 方法：E 版「系列目录靠 JS 接口渲染」的目录规则退化；LAN 删除端点必须传对象数组；webViewGetSource 带 sourceRegex 会阻塞到超时

> 沉淀来源：261214 H图书馆 hlib.cc 书源制作（第二轮回归，LegadoTeam + Legado-E 双端）。
> 本篇四个可复用结论：
> ① **目录页是空壳**：章节页/系列页的章节目录由前端 `fetch('/n/<id>/read-sidebar/series')` 渲染，静态 HTML 里**没有** `#s-pages` 节点 → 任何依赖 `#s-pages` 的目录规则在真机上都拿不到东西；
> ② **`/s/<id>` 需登录，`/n/<id>` 游客可读**，所以「书 = 系列页」这个书籍模型在未登录时**必然退化为单章**，必须显式降级而不是报错；
> ③ **LAN `/deleteBookSources` 只接受对象数组** `[{"bookSourceUrl":"..."}]`，传字符串数组会 500 式 gson 报错；
> ④ **`java.webViewGetSource(..., sourceRegex)` 在 CF 挑战页上不会返回**，会一直等到调用方超时（MCP 60s 直接 `TimeoutCancellationException`）。

---

## 一、目录页是空壳：`#s-pages` 只存在于 JS 字符串里

### 1.1 现象

章节页 `/n/29883234` 的静态 HTML 里搜 `id="s-pages"`，能搜到 —— 但命中的是**页面内联 JS 的字符串字面量**，不是真实 DOM：

```js
// 真实页面里的 JS（renderSeriesSidebar）
mount.innerHTML = '<ul class="mt-3 list-group">'
  + '<li class="list-group-item text-center">系列：<a href="/s/' + data.seriesId + '">' + ... + '</a></li>'
  + '<li class="list-group-item p-0" id="s-pages"><ul class="list-group">' + list + '</ul></li></ul>'
```

数据来自：

```js
(async function () {
  const base = '/n/29883234/read-sidebar'
  const flags = await (await fetch(base + '/flags' + qs)).json()
  if (flags.series) {
    const seriesData = await (await fetch(base + '/series' + qs)).json()
    renderSeriesSidebar(seriesData)   // 只在 flags.series 为真时才渲染
  }
})()
```

### 1.2 后果

- 用 `d.select('#s-pages li.list-group-item')` 在**真机拿到的那份 HTML** 上返回 **0 条**；
- 用 `grep -c 'id="s-pages"' 样本.html` 得到 3 —— 这是**假阳性**，因为命中的是 JS 源码；离线验证时必须用 DOM 解析（jsoup / cheerio）而不是 grep；
- 真机上表现为「目录列表为空 → `TocEmptyException`」，看起来像选择器写错，实际是**页面本来就没有目录节点**。

### 1.3 判定动作（写规则前先做）

```bash
# ❌ 错：字符串命中率骗人
grep -c 'id="s-pages"' page.html

# ✅ 对：解析成 DOM 再看节点数
python3 - <<'PY'
from bs4 import BeautifulSoup
d=BeautifulSoup(open('page.html',encoding='utf-8',errors='ignore').read(),'html.parser')
print('s-pages 节点数:', len(d.select('#s-pages')))
print('章节 a[href*="/n/"]:', len(d.select('a[href*="/n/"]')))
PY
```

### 1.4 接口本身也拿不到（三条路都堵）

| 尝试 | 结果 |
|---|---|
| `curl https://hlib.cc/n/29883234/read-sidebar/series` | **400 Bad Request**（缺同源 Referer / `Accept: application/json` 之类） |
| Firecrawl 带 `Accept: application/json` | 同上 400 |
| 真实 Chromium（firecrawl_interact）在**已通过 CF 的页面**里 `fetch(...)` | **403 `Just a moment...`**（接口也被 CF 保护，且不带页面会话） |
| 书源内 `java.ajax('/n/xxx/read-sidebar/series')` | 同样吃 CF/400 |

**结论**：这类「侧栏目录」接口既需要 CF 通行证、又需要同源上下文，书源里**不值得硬啃**。正确做法是接受降级。

---

## 二、书籍模型的降级纪律：`/s/` 需登录 → 单章模式

### 2.1 站点事实

| 路径 | 游客 | 登录 |
|---|---|---|
| `/n`、`/n/<id>`、`/tag/<kw>` | ✅ 200 | ✅ |
| `/s/<id>` | ❌ 302 → `/login?redirect=%2Fs%2F<id>` | ✅ |
| `/search/`、`/api/search/` | ❌ | ✅ |

未登录访问 `/s/<id>` 得到的登录页特征：

```html
<div class="alert alert-warning" id="need-login">该页面需要登录后才可以访问！</div>
<form id="form"> ... <input name="email"> <input name="password"> ... </form>
```

→ 用 `id="need-login"` + 「该页面需要登录后才可以访问」双判据识别，稳定。

### 2.2 规则层怎么写

目录规则必须**两级**：

1. 有 `#s-pages` 节点（登录后 / 某些模板）→ 按系列解析；
2. 没有 → **退化单章**，并且**只吐一条**（当前章），同时 `java.longToast` 告知原因。

```js
// 关键片段
var items=d.select('#s-pages li.list-group-item');
if(items.size()==0) items=d.select('ul.list-group > li.list-group-item');
...
if(arr.length>0) return arr;

// 退化：单章页只有当前章
var nid2=HL_novelId(baseUrl);
if(nid2) arr.push(JSON.stringify({name:t||nid2, url:'/n/'+nid2}));
return arr;
```

**注意**：退化分支返回 1 条就够。返回 0 条 → `TocEmptyException`，Legado 会把它当成「书源坏了」，比「只有一章」体验差得多。

### 2.3 详情页 `tocUrl` 也要跟着退

```js
var tocUrl=String(baseUrl||'');
if(tocUrl.indexOf('/s/')<0){
  var sid=HL_seriesIdOf(body);      // 静态页基本拿不到，返回 ''
  if(sid) tocUrl='/s/'+sid;         // 拿到才升级为系列
}
// 拿不到就保持 /n/<id>，让目录规则走单章分支
```

`HL_seriesIdOf` 在静态页上几乎永远返回 `''`（`<a href="/s/xxx">` 是 JS 生成的），所以**未登录时天然退化为单章**，符合预期。

---

## 三、LAN `/deleteBookSources` 只吃对象数组

### 3.1 现象

```bash
# ❌ 字符串数组 → 报错
curl -X POST http://host:1125/deleteBookSources \
  -H 'Content-Type: application/json' -d '["https://hlib.cc#p15"]'
```

```json
{"errorMsg":"java.lang.IllegalStateException: Expected BEGIN_OBJECT but was STRING at line 1 column 3 path $[0]", "isSuccess":false}
```

```bash
# ✅ 对象数组 → 成功
curl -X POST http://host:1125/deleteBookSources \
  -H 'Content-Type: application/json' \
  -d '[{"bookSourceUrl":"https://hlib.cc#p15"}]'
# {"data":"已执行","errorMsg":"","isSuccess":true}
```

原因：控制器用 GSON 反序列化成 `Array<BookSource>`，元素必须是对象。**只要 `bookSourceUrl` 这一个字段就够**，不必传完整书源。

### 3.2 顺带：`/getBookSources` 在书源多的设备上会拖死进程

本次 E 版有 2 万多书源，`GET /getBookSources` 直接把 LAN 服务打挂（进程被 signal 9 终止，随后 1125/1126 双双 CLOSED）。

- **查单条**：`GET /getBookSource?url=<URL-encoded bookSourceUrl>`（返回 `{data:{...}}`）
- **批量操作**：只用 `saveBookSource` / `deleteBookSources`，永远不要读全表。

### 3.3 LAN 端口会自己关

`1125`（HTTP）/`1126`（WS）在 App 的「Web 服务」停止后会直接 CLOSED。排查顺序：

```bash
for p in 1122 1123 1125 1126; do
  timeout 3 bash -c "echo > /dev/tcp/HOST/$p" 2>/dev/null && echo "$p OPEN" || echo "$p CLOSED"
done
```

CLOSED 就先让用户在 App 里重新开启 Web 服务，别急着改规则。

---

## 四、`webViewGetSource` 带 `sourceRegex` 会阻塞到超时

### 4.1 现象

```js
java.webViewGetSource('', url, 'document.documentElement.outerHTML', 'id="content"')
```

在 CF 挑战页上（页面永远不含 `id="content"`）→ **永不返回**，直到调用方超时：

```
JavaException: kotlinx.coroutines.TimeoutCancellationException:
Coroutine "McpProtocol" timed out waiting for 60000 ms
```

### 4.2 机理

`sourceRegex` 是「**等页面出现匹配内容再返回**」的轮询参数（对应 `BackstageWebView(sourceRegex=...)`），不是「从 HTML 里正则截取」。目标页是挑战页时匹配永远不成立 → 死等。

### 4.3 纪律

| 用法 | 是否安全 |
|---|---|
| `webViewGetSource(html, url, js, '')`（第 4 参空串） | ✅ 拿到就返回，可用来判活 |
| `webViewGetSource(html, url, js, 'id="content"')` | ⚠️ 仅在**确定 IP 未被封、能过盾**时可用；否则 60s 起步 |
| 拿正文后自己用 jsoup 判断 | ✅ 首选 |

调试时想「等真页」的正确写法是**先不带 sourceRegex 取一次，自己判**：

```js
var w=String(java.webViewGetSource('', url, 'document.documentElement.outerHTML', '')||'');
if(HL_isBlocked(w)) { /* 提示用户点「🛡 过盾」，不要重试 */ }
```

### 4.4 附带：CF 状态会漂移，同一设备早晚不同

同一账号、同一设备、同一规则：

- 上午：`webViewGetSource` → 200，真页 75KB，正文 41 段 ✅
- 下午：`webViewGetSource` → `请稍候…` 44KB 挑战页，`java.ajax` → `Just a moment...` 5KB ❌

→ 书源必须有「被拦就提示过盾、不要死循环重试」的分支；回归测试要**分时段各测一次**，别把「早上通过」当终态。

---

## 五、离线验证正文规则的正确姿势（避免 grep 假阳性）

```python
import re
s=open('real_chap.html',encoding='utf-8',errors='ignore').read()
i=s.find('<pre class="fs-5 fw-normal lh-base fade-tail" id="content">')
j=s.find('</pre>', i)
seg=s[i:j]
# 跳过 class="pline" 的广告行
ps=re.findall(r'<p(?![^>]*class="pline")[^>]*>(.*?)</p>', seg, re.S)
ps=[re.sub(r'<[^>]+>','',p).strip() for p in ps]
ps=[p for p in ps if p and '更多中文H小说尽在' not in p]
print('段数:', len(ps), '总字数:', sum(len(p) for p in ps))
```

本次结果：**102 段 → 41 段，960 字**，与真机一致。要点：

- 站点在 `<p>` 之间插 `<div class="gap"></div>`，**不要**用 `pre.text()` 直接取（会丢段落边界）；
- 广告有两种：`<p class="pline">更多中文H小说尽在hlib.cc。</p>` 与 `div.gap`，都要过滤；
- 水印文案里含域名，用「更多中文H小说尽在」前缀匹配即可，别写死完整 URL。

---

## 六、速查

| 现象 | 根因 | 解法 |
|---|---|---|
| 目录列表为空 / TocEmptyException | 页面目录是 JS 渲染，静态 HTML 无 `#s-pages` | 目录规则加退化分支，返回当前章 1 条 |
| `grep -c '#s-pages'` 有命中但解析不到 | 命中的是内联 JS 字符串 | 用 DOM 解析计数，不用 grep |
| `/s/<id>` 拿到登录页 | 系列页需登录 | `id="need-login"` 判定 → Toast 引导登录 → 退化单章 |
| `read-sidebar/series` 400 / 403 | 需同源上下文 + CF 通行证 | 放弃，走降级 |
| `deleteBookSources` 报 `Expected BEGIN_OBJECT` | 传了字符串数组 | 改 `[{"bookSourceUrl":"..."}]` |
| `/getBookSources` 后 LAN 全挂 | 书源数过多，全表序列化压垮服务 | 只查单条 `getBookSource?url=` |
| 1125/1126 CLOSED | App 内 Web 服务已停 | 让用户重开，不要改规则 |
| `webViewGetSource` 60s 超时 | 第 4 参 sourceRegex 在挑战页上死等 | 第 4 参传 `''`，自己判页面 |
| 早上能读下午不能 | CF 风控按 IP/时段漂移 | 规则里必须有「被拦 → 提示过盾」分支 |

---

## 七、登录页带人机验证时：删掉账号密码框，改成「网页内登录」

### 7.1 为什么必须删

站点登录页结构（hlib.cc 实锤）：

```html
<form id="form">
  <input name="email"> <input name="password">
  <div id="recaptcha" data-size="normal"></div>   <!-- reCAPTCHA -->
</form>
<button id="submit" type="button">登录</button>    <!-- 注意是 button，不是 submit -->
```

`java.post('/login', 'email=..&password=..')` **必然失败**：缺 reCAPTCHA token，且按钮是 JS 处理而非表单提交。留着一个永远失败的登录按钮，用户只会得出「这源坏了」的结论——**比没有登录功能更糟**。

### 7.2 正确做法

面板里**不放**账号密码输入框，只放三个按钮：

| 按钮 | 动作 |
|---|---|
| 🌐 过盾并登录 | `java.startBrowser(host+'/login?redirect=%2Fn', '...')` |
| 🔍 检查登录 | `java.ajax(host+'/me')` 后按阻断类型判定 |
| 🛡 仅过盾 | `java.startBrowser(host+'/n', '...')` |

关键前提：**内置浏览器（`java.startBrowser`）与书源网络栈共享 Cookie**。用户在内置浏览器里过盾 + 登录一次，书源的 `java.ajax` 就带着会话了。

### 7.3 登录态判定：一次 `/me` 请求

比「在首页找 `/signup` 链接」可靠得多——**首页在已登录时未必删掉注册链接**，实测游客首页 HTML 里 `/signup` 与 `>登录<` 各出现 1 次，但用首页判定会把某些已登录态误判成游客。

```js
// 游客访问 /me → 302 到 /login?redirect=%2Fme，返回带 id="need-login" 的登录墙
// 已登录访问 /me → 200 个人页（含 /logout、收藏列表等）
var body=String(java.ajax(host+'/me')||'');
var blk=HL_isBlocked(body);
if(blk=='cf'||blk=='cf-cn')      → 被 CF 拦，引导过盾
else if(blk=='login'||blk=='antibot') → 游客（已过盾）
else                              → 已登录
```

一次请求同时回答「CF 放不放行」+「登不登录」，比分别请求首页和登录页省一半风控额度。

判定桩自测（用假 HTML 喂 `HL_isBlocked`，不必真联网）：

| 喂入 | 期望 |
|---|---|
| `id="need-login"` 登录墙 | `GUEST` |
| `Just a moment...` + `_cf_chl_opt` | `CF` |
| 含 `/logout` 的个人页 | `LOGGED` |
| 游客首页（含 `/signup`） | `LOGGED` ← **反例，说明不能用首页判** |

### 7.4 面板文案要同步改干净

删掉账号密码后，所有「请在登录面板输入邮箱密码」的 Toast 都要改成「请点【🌐 过盾并登录】」。本次残留扫描覆盖了 `bookSourceComment` / `loginUrl` / `ruleBookInfo.init` / `ruleExplore.bookList` / `ruleToc.chapterList` / `ruleContent.content` 六个位置。

扫描脚本：

```python
import json
d=json.load(open('源.json'))
def walk(o,path=''):
    if isinstance(o,dict):
        for k,v in o.items(): walk(v,path+'/'+k)
    elif isinstance(o,str):
        for kw in ['邮箱密码','输入邮箱','账号密码','🛡 过盾','检查状态','HL_doLogin']:
            if kw in o: print('RESIDUAL',path,'|',kw)
walk(d)
```

---

## 八、MCP `save_source` 传部分字段 = 整源替换，不是合并

本次踩坑实录：

```js
// 只想改 header，于是只传了几个字段
mcp save_source({"bookSourceName":"...","bookSourceUrl":"https://hlib.cc","header":"..."})
```

保存成功，但 `get_source` 回读只剩 17 个基础字段 —— **`jsLib` / `loginUi` / `loginUrl` / `exploreUrl` / `ruleSearch` / `ruleBookInfo` / `ruleToc` / `ruleContent` 全部消失**，书源当场变成空壳。

**纪律**：

- MCP `save_source` 与 LAN `/saveBookSource` 都是**整体覆盖**，不认识的字段一律按默认值写回；
- 改任何字段都必须传**完整书源 JSON**；
- 推荐流程：本地 `build_source.py` 生成完整 JSON → 整份推送 → `get_source` / `getBookSource` 回读做字段级 diff 校验。

回读校验脚本（本次实际在用）：

```python
keys=['bookSourceName','concurrentRate','jsLib','loginUi','loginUrl','exploreUrl',
      'ruleSearch','ruleExplore','ruleBookInfo','ruleToc','ruleContent','searchUrl',
      'header','bookSourceComment']
diff=[k for k in keys if remote.get(k)!=local.get(k)]
print('一致:', not diff, diff)
```

### 8.1 顺带：面板函数引用的自检

`loginUi` 里每个 `action` / `viewName` 调用的 `HL_xxx()`，必须在 `loginUrl`（或 `jsLib`）里真的定义过。用正则交叉比对，避免删函数忘改面板：

```python
import re, json
d=json.load(open('源.json'))
defined=set(re.findall(r'function\s+(HL_\w+)\s*\(', d['loginUrl']))
refs=set()
for it in json.loads(d['loginUi']):
    for f in ('action','viewName'):
        refs |= set(re.findall(r'(HL_\w+)\s*\(', it.get(f) or ''))
print('缺失定义:', sorted(refs-defined) or '无')
```
