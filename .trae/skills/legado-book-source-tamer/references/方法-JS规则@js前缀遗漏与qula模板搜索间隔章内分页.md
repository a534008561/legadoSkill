# 方法：JS 规则 `@js:` 前缀遗漏、qula 模板搜索间隔与章内分页（261128 路由小说）

## 适用范围

- 所有用 Legado 规则写 JS（`@js:`）的书源/订阅源
- POST 搜索站、搜索有间隔限制的站
- 启点/趣书 qula 系模板（`#chapter_list` + `.index-container` + `#next_url`）

## 坑 1：JS 规则漏写 `@js:` 前缀（静态门禁查不出）

现象：debug 日志报

```
org.jsoup.select.SelectorParseException: Could not parse query '(function(){...'
```

且「└列表大小:0」。根因：规则字符串以 `(function(){` 开头但没写 `@js:`，Legado 把它整段喂给 jsoup CSS 解析器。

**防御**：生成书源后逐条断言：

```python
for grp in ('ruleSearch','ruleBookInfo','ruleToc','ruleContent','ruleExplore'):
    for k,v in src[grp].items():
        if isinstance(v,str) and v.lstrip().startswith(('(function','var ','function ')):
            assert v.startswith('@js:'), (grp,k)
```

已把该断言加入 `scripts/source_lint.py` 的 G8 检查项（261128）。

## 坑 2：搜索页忽略 `page` 参数

qula 模板 `POST /search` 表单只有 `type` + `searchkey`。实测 `&page=2` 与 p1 返回字节完全相同（20 本同序）。

- `searchUrl` **不要** 写 `{{page}}`，也不要在 body 拼 page
- 否则 Legado 翻页时无限请求同一页，表现为发现/搜索下拉永远有“下一页”

判据：两次 POST（仅 page 不同）`cmp` 完全相同 ⇒ 站点无搜索分页。

## 坑 3：200 伪装的「搜索间隔 120 秒」

响应头 200、content-type text/html，但响应体只有：

```html
<script>alert("搜索间隔: 120 秒");window.history.go(-1);</script>
```

bookList 因此静默返回 0 本。用户明确要求「不要主动探测搜索访问频率」，所以只用一次 HTTP 日志回看定性，不再连发试探。

正解（261128 终版，按用户反馈修正）：**每次搜索前在 URL 选项 `js` 里自动清会话 Cookie**，不要写客户端冷却。

```js
var body='type=articlename&searchkey='+encodeURIComponent(String(key||''));
var cj="try{cookie.removeCookie('https://www.luyouxs.com/')}catch(e){}try{cookie.removeCookie('https://www.luyouxs.com/search')}catch(e){}try{cookie.removeCookie('www.luyouxs.com/')}catch(e){}try{cookie.removeCookie('luyouxs.com/')}catch(e){}";
return 'https://www.luyouxs.com/search,'+JSON.stringify({method:'POST',body:body,js:cj});
```

要点：

- `{{key}}` 放在 @js 返回值里**不会二次展开**（261108 已有同款教训）⇒ 用 `key` 变量 + `encodeURIComponent` 手工拼 body
- 曾加 125s 客户端冷却，用户实测反馈「改了后又不行」⇒ **冷却会挡住正常搜索，不要用**；会话级间隔由清 Cookie 解决
- `cookie` 只在 URL 选项 `js` 前置环境绑定；4 个键覆盖域根/路径/www/裸域
- bookList @js 首行再检测一次 `搜索间隔` 关键字并抛友好错误，兜底异常情况

## 坑 4：qula 模板目录双列表 + 章内分页

### 目录双列表

详情页两个列表：

| id | 内容 | 顺序 |
|---|---|---|
| `#chapter_news` | 最新 12 章 | 倒序 |
| `#chapter_list` | 全目录 99 章/页 | 正序 |

目录只能取 `#chapter_list li`。混用会重复且乱序。

### 目录翻页

`.index-container a.index-container-btn`：

- p1：`没有了(disabled)` + `下一页`
- p2：`上一页` + `下一页`
- 末页：`上一页` + `没有了(disabled)`

纯 CSS `:not(.disabled-btn)@href` 中间页会取到「上一页」形成回环。@js 从后往前遍历锚点，只认文本含「下一页」且 href 含 `/xs/` 且不以 `javascript` 开头者。

### 章内分页（最易串章）

- 页首 `a#next_url` → `/xs/{bid}/{cid}_2.html`
- 末页 `a#next_url` → `#dibu`
- 页尾另有「下一章」链接（**无 id**）

`nextContentUrl` 必须：

```js
var a=...select('a#next_url').first();
var h=String(a.attr('href'));
if(h.indexOf('/xs/')!==0||h.indexOf('_')<0||h.indexOf('.html')<0)return null;
return absolute(h);
```

才能只跟同章分页；末页 `#dibu` 自然 `return null`。

## 坑 5：E 版 LAN WS 分段调试

- WS 端口 = HTTP 端口 + 1：LT 1122→1123，E 1125→1126，路径 `/bookSourceDebug`
- key 语义：`::URL`=发现页、`++URL`=目录、`--URL`=正文、绝对 URL=详情+全链路
- E 版绝对路径调试可能在目录列表前断帧；用三个分段 key 分别验证更稳
- E 版 `--URL` 正文日志章节名显示「调试」是调试上下文缺失，不是规则错误
- LAN `/saveBookSource` POST 若客户端挂起，先 GET `/getBookSource?url=...` 回读确认，不要盲目重 POST（本次首轮挂起但已保存，终版复测 200/0.02s）

## 成品

`/workspace/luyouxs/luyouxs_final.json`，技能库副本 `examples/路由小说_www.luyouxs.com.json`。


## 261128 增补：removeCookie 与 BookSource 变量 API 真实签名

用户追加要求「搜索加入 removecookies」。实锤结论：

1. **Cookie 清理只能放 URL 选项 `js` 字段**（该前置环境才绑定 `cookie`）。`@js` searchUrl 返回串里带选项：

```js
var cj="try{cookie.removeCookie('https://www.luyouxs.com/')}catch(e){}try{cookie.removeCookie('https://www.luyouxs.com/search')}catch(e){}";
return 'https://www.luyouxs.com/search,'+JSON.stringify({method:'POST',body:body,js:cj});
```

   两个 key 分别覆盖域根与搜索路径；LT MCP debug / E 版 LAN WS debug 均在紧接上次 120 秒限流后搜索 20 本全绿。

2. **BookSource 变量 API 只有两个签名**（排查冷却时实测；终版未使用变量 API）：

   - `source.getVariable()` — 无参，返回整个 variable JSON 串
   - `source.setVariable(JSON.stringify(obj))` — 单参，整体写回

   `source.getVariable('k')` / `source.setVariable('k','v')` / `source.putVariable('k','v')` 全部抛 `InternalError: 找不到方法 ... (string,string)`；若包在 try/catch 里会静默失效，造成「以为有冷却其实没有」的假象。冷却正确写法：

```js
var V={};
try{V=JSON.parse(S.getVariable()||'{}')||{};}catch(e){}
var last=parseInt(V.lyxs_search_at||'0',10)||0;
V.lyxs_search_at=String(new Date().getTime());
try{S.setVariable(JSON.stringify(V));}catch(e){}
```

### 261207 补正：BookSource 变量 API 还有 `source.get(key)` / `source.put(key,value)`

上面「只有两个签名」的结论只覆盖 `getVariable/setVariable` 这一组；LT `BaseSource` 与 E 版 `BaseSource` 均另有
`@JavascriptInterface fun put(key: String, value: String)` / `fun get(key: String)`（底层为
`CacheManager` 的 `v_<sourceKey>_<key>`，跨进程持久化）。本轮 800小说网书源在 LT MCP `eval_js` 与 E 版真机
书源规则里实测 `source.put('t8_sid', json)` / `source.get('t8_sid')` 均正常，用于缓存 searchid 与关键词。

结论：**写单键冷却/缓存优先用 `source.put(key,value)` / `source.get(key)`；`getVariable/setVariable` 用于整体 JSON 变量串。** 两者不冲突。
