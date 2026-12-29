# 方法：手机小说网（ss_wap_bqg 模板）双镜像域 + 镜像域 AJAX 正文兜底 + 搜索 Cookie 标记节流

> 261229 完成。站点 `https://m.shoujixsw.com/`（手机小说网移动站，模板 `ss_wap_bqg`），
> 成品 `examples/手机小说网_m.shoujixsw.com.json`（bookSourceUrl 沿用旧源主键 `https://m.shoujixsw.com`）。
> LT 1122（MCP save + LAN 回读逐字段一致）+ E 1125（LAN save 回读一致）；LT `check_source` 1/1；
> LT MCP `debug_source` 与 E WS 1126 搜索/发现/详情/目录/正文、主域+镜像域均通过。

---

## 一、站点结构与规则

| 环节 | URL / 结构 |
|---|---|
| 搜索 | `POST /search/`，表单字段 `searchkey`（无 page；一次返回 100 条） |
| 详情（=目录第 1 页） | `/shoujixs_{bookId}/` |
| 目录分页 | `/shoujixs_{bookId}_{N}/`（每页 80 章，最后一页「没有了」） |
| 正文 | `/shoujixs_{bookId}_{chapterId}.html`，`id=chaptercontent` |
| 书库分类 | `/sort{code}_{page}.html`；全部 `/sort{{page}}.html` |
| 全本分类 | `/quanben/sort{code}_{page}.html`；全部 `/quanben/sort{{page}}.html` |
| 排行 | `/rank/{allvisit,monthvisit,weekvisit,goodnum}/`（50 条，无分页） |
| 分类 code | xhqh 玄幻奇幻 / wx 武侠小说 / xx 仙侠小说 / ds 都市现实 / js 军事小说 / ls 历史小说 / yxty 游戏体育 / kh 科幻小说 / ly 灵异小说 / ecy 二次元类 / yq 言情小说 |

详情页的 `og:novel:*` meta 字段齐全（book_name/author/category/status/update_time/latest_chapter_name/read_url + og:image），
正文简介在 `div.review`。⚠ 详情页里有**两个** `div.directoryArea`：`#chapterlist` 是最新 5 章预览，
后面那个才是正文目录 → `chapterList: class.directoryArea.-1@tag.p@tag.a`。

搜索页结果 `.bookbox`（`h4.bookname a` / `.author` 两个：作者、类型 / `.update a` 最后章节 / `.bookimg img` 封面）；
分类/排行页卡片 `div.hot_sale`（`.title` / `.author` / `.review`；**列表无封面图，不补封面**）。
排行页 `.title` 带 `1. ` 序号前缀 → `##^\d+\.\s*`；`.author` 带 `作者：xxx （2026-12-29）` 或 `（212931 ℃）` → `##^作者：|[（(][^）)]*[）)]\s*`。

发现页用 `@js` exploreUrl：`频道` select（书库/全本/排行/首页）+ 各组按钮行（11 分类 + 全部 / 4 榜单 / 首页强推），
`action: 'java.refreshExplore()'`，`infoMap['频道']` 记住当前频道。

---

## 二、★镜像域链：目录分页 → 另一镜像 → AJAX 正文

主域详情页里的目录分页链接（`select#indexselect option` 与「下一页」anchor）是**绝对地址**：

```
https://nick-d.kcfdd.cc/shoujixs_202631_2/
```

第 1 页如此，第 2 页以后才是相对地址 `/shoujixs_202631_3/`。若直接拿页面 href 当 nextTocUrl：
Legado 会请求 `nick-d.kcfdd.cc`（页面同构，目录/详情都能解析），**但该备域的章节链接是绝对地址**，
指向另一个镜像 `https://nick-d.kcfyy.cc/shoujixs_{bid}_{cid}.html`；到 kcfyy 的章节页，正文是：

```html
<div id="chaptercontent">内容正在加载中，请耐心等待，若长时间未加载出内容，请刷新页面 本站域名为shoujixs.com 。请牢记。
  <div style="width:100%;text-align:center;"><a href="javascript:addbookcase(...)">『加入书签，方便阅读』</a></div>
</div>
<script>$.ajax({type:"post", url:"/api/reader_js.php", data:{articleid:'202631', chapterid:'49580225', pid:'1'},
  success:function(data){$('#chaptercontent').html(data);}});</script>
```

两个防线（本成品都做了，LT+E 实测）：

### 2.1 nextTocUrl：取「下一页」并把 host 改写回 bookUrl 主机

```js
@js:(function(){
  var h=String(result);
  var m=h.match(/<a[^>]*href="([^"]+)"[^>]*>\s*下一页\s*<\/a>/);
  if(!m) return null;
  var u=m[1];
  if(/^javascript:/i.test(u)) return null;              // 末页「没有了」→ null
  var bm=String(baseUrl).match(/^https?:\/\/[^/]+/);
  if(bm){
    if(/^https?:\/\//i.test(u)) u=u.replace(/^https?:\/\/[^/]+/, bm[0]);  // 第 1 页的 nick-d 绝对链 → 改回主域
    else if(u.charAt(0)==='/') u=bm[0]+u;
    else u=bm[0]+'/'+u;
  }
  return [u];       // ★只返回 1 个 URL —— 源码走串行分支，防乱序（见 nextTocUrl 专题）
})()
```

- 第 1 页 href 是绝对（nick-d），第 2 页起相对；`baseUrl` 第 1 页 = book.tocUrl（=bookUrl），第 N 页 = 该页 URL，主机一致。
- 「下一页」在末页会变成 `<a class="index-container-btn disabled-btn" href="javascript:void(0);">没有了</a>` → 正则无匹配 return null。
- 目录总页数/总数实测：19 页 1492 章，逐页扫 1492、去重 1492（全对）——串行链无乱序、无重复。

### 2.2 ruleContent：检测到「内容正在加载中」时 POST /api/reader_js.php 兜底

```js
id.chaptercontent@html
@js:var s=String(result);
if(s.indexOf('内容正在加载中')>=0){
  var mm=String(baseUrl).match(/shoujixs_(\d+)_(\d+)\.html/);   // bookId, chapterId
  if(mm){
    try{
      var host=String(baseUrl).replace(/^(https?:\/\/[^\/]+).*/,'$1');
      var html=java.ajax(host+'/api/reader_js.php,{"method":"POST","body":"articleid='+mm[1]+'&chapterid='+mm[2]+'&pid=1","headers":{"Referer":"'+String(baseUrl)+'"}}');
      if(html) s=String(html);
    }catch(e){}
  }
}
s=s.replace(/<!--[\s\S]*?-->/g,'');
s=s.replace(/<div[^>]*>\s*<a[^>]*addbookcase[\s\S]*?<\/a>\s*<\/div>/g,'');
s=s.replace(/『加入书签，方便阅读』/g,'');
s;
```

- 接口实测：`POST https://nick-d.kcfyy.cc/api/reader_js.php` body `articleid=202631&chapterid=49580225&pid=1`
  → 200，直接返回正文 `<p>…</p>` HTML。
- 用 `java.ajax('url,{...POST...}')` 而不是 `java.post`（E 版没有 java.post，见既有经验）；LT/E 均已验证。
- 主域章节页正文是**明文**（无「内容正在加载中」），该分支不触发、不影响主域。

### 2.3 bookUrlPattern

```
^https?://(?:m\.shoujixsw\.com|shoujixsw\.com|nick-d\.kcfdd\.cc)/shoujixs_\d+/?$
```

`www.shoujixsw.com` 是 PC 站（另一套模板，目录 `directoryArea`/`chaptercontent` 都没有）→ **不要**写进正则。
裸域 `shoujixsw.com` 会 302 到 m 域，可写。

---

## 三、★搜索 2 分钟间隔：Cookie 标记型（ss_search_delay）

- 搜索响应 `Set-Cookie: ss_search_delay=1; expires=…; Max-Age=120; path=/`。
  被拦时返回 **HTTP 200** 的 `<script>alert("搜索间隔: 120 秒");window.history.go(-1);</script>`（约 60 字节），
  搜索列表解析得到 0 条。
- 与 [[方法-Cookie标记型限频破解]] 里的 `ss_search_delay`（ggd66 同款）相同机制：服务端只看请求里有没有这个键。
- **★本轮新证（Legado CookieStore 侧）：该 Cookie 过了 Max-Age=120 也仍能从 `get_cookies` 读到**
  （实测隔了 6.9 分钟、`get_cookies` 仍返回 `ss_search_delay=1`）→ 干等 2 分钟根本不够，**必须每次搜索前删键**。

本成品做法（**261229 晚按用户要求改为 removeCookie 绕过，不再本地节流**；LT/E 实测）：

1. **搜索前 removeCookie 清整域**（searchUrl 的 @js 第一步，与旧源 `{{cookie.removeCookie(source.key)}}` 同做法）：
   ```js
   var u='https://m.shoujixsw.com';
   try{ cookie.removeCookie(u); }catch(e){}
   try{ /* 再逐键剔除 ss_search_delay 兜底（getCookie → split(';') 过滤 → setCookie 回写） */ }catch(e){}
   ```
   - `cookie.removeCookie(url)` 清该域全部 Cookie（持久+会话+WebView）；本站游客可读、登录只影响书架，整域清没有副作用。
   - 实测：搜索后 `get_cookies` 能读到 `ss_search_delay=1`，**紧接着立刻再搜**仍 100 条成功
     （LT 连续两次 debug_source 搜索 + `check_source` 1/1；E WS 1126 连续两次搜索均成功）→ 120 秒限制被绕过。
2. **去掉本地节流**：原 125 秒 source 变量节流已按用户要求删除；**loginCheckJs 兜底保留**：
   body < 500 且含「搜索间隔」→ `throw new Error('手机小说网提示：搜索间隔 120 秒…')`
   （`result.body` 用 `typeof y==='function'?y.call(x):y` 双通道取；用于 removeCookie 失效或其它客户端撞限时给明确提示）。

注意照抄要点：

- 本源的 `searchUrl` 是**整条 @js:**，在 LT 上可用（返回 `/search/,{...}` 字符串，AnalyzeUrl 正常拆 url+option）。
  既有经验里「@js: 在 searchUrl 上静默失败」并非本版本表现——**以实机为准**；这里的返回是
  `'/search/,'+JSON.stringify({method:'POST',body:'searchkey='+key,charset:'UTF-8',headers:{Referer:'…'}})`
  （用 JSON.stringify 组包，书名带引号也不会破 option JSON）。
- 注意返回串是「相对路径 + `,{...}`」：`AnalyzeUrl` 以 bookSourceUrl（`https://m.shoujixsw.com`）为 base 补全。
- body 带 `charset:'UTF-8'`，不要再传 Content-Type（免得跳过 analyzeFields 的 URL 编码）。

---

## 四、测试手法（本轮）

- LT：`mcp__LegadoTEAM__debug_source`：关键词（搜索）→ 详情/目录/正文全链；`::URL` 四频道（书库/全本/排行/首页）；
  `--URL` 正文（主域+镜像 kcfyy）；`https://nick-d.kcfdd.cc/shoujixs_202631/` 走备域详情/目录（验证 host 改写）。
- 查 Cookie：`mcp__LegadoTEAM__get_cookies` 在搜索后能直接看到 `ss_search_delay=1`（过期后仍在 → 佐证第 3 节）。
- 清状态重测：`mcp__LegadoTEAM__clear_cookies` + `eval_js`（绑定 bookSourceUrl）`source.setVariable('')` 重置节流。
- E：WS 1126 `/bookSourceDebug`，`key`：搜索关键词 / `::URL` / `--URL`；本轮 E 的搜索、发现（分类+排行）、正文（主域+镜像）全绿。
- 落库：LT 用 MCP `save_source`（保存后 LAN `/getBookSource` 回读逐字段一致）；E 用 LAN 1125 `/saveBookSource` 回读一致。
  两端各自保留原有 name/group/customOrder（LT `手机小说网`/`2`/73；E `⚡📂手机小说网`/`快速书源 ⚡,通常书源 📂`/5328）。

---

## 五、速查/坑位

| # | 坑 | 现象 | 处置 |
|---|---|---|---|
| 1 | 只等 2 分钟不删 Cookie | 第一次触发「搜索间隔:120 秒」后，等 7 分钟再搜还是被拦 | Legado CookieStore 不按 Max-Age 删 → 每次搜索前 get+filter+setCookie 删 `ss_search_delay` |
| 2 | nextTocUrl 直接取页面「下一页」href | 第 1 页跳到 nick-d.kcfdd.cc，章节又跳到 kcfyy | 绝对 URL 的 host 改回 baseUrl 的 host |
| 3 | 镜像域 body 是 AJAX 壳 | 正文只有「内容正在加载中…」 | 检测该文案 → POST `/api/reader_js.php`（articleid/chapterid/pid=1）+ Referer |
| 4 | 目录两个 directoryArea | 若用 `class.directoryArea.0` 只拿到「最新章节 5 条」 | 用 `class.directoryArea.-1`（最后一个） |
| 5 | 排行 `.title` 带序号 | 「1. 宇宙职业选手」 | `##^\d+\.\s*` |
| 6 | PC 域 www 同路径 | 拿 PC 页套手机规则全空 | bookUrlPattern 不写 www |
| 7 | 本地节流与 check_source 撞 | 校验会先搜索；刚 debug 过搜索会被自己节流拦 | 等 125s 或 eval_js `source.setVariable('')` 重置后再 check |
| 8 | 封面 | 分类/排行/详情(无封面书)都是 nocover.jpg | 列表不补封面；详情 og:image 原样取 |
