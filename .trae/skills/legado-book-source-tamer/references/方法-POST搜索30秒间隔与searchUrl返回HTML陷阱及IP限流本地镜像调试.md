# 方法-POST搜索30秒间隔与searchUrl返回HTML陷阱及IP限流本地镜像调试

> 实测站点：部落读书手机站 `https://m.bldushu.com`（261222）
> 成品：`examples/部落读书_m.bldushu.com.json`

## 一、站点结构速览

- 手机站 SSR，UTF-8，无需登录；详情 ` /info_{bid}.html `；目录 `/ml_{bid}/`（第 2 页起 `/ml_{bid}_2/`，每页 50 章）；正文 `/ml_{bid}/{cid}.html`（分页 `/ml_{bid}/{cid}_2.html`）。
- 搜索：`POST /search.html`，表单字段名是随机数字串 **`369koolearn`**（不是 `searchkey`）；成功后 302 到 `/search/{搜索ID}/{页码}.html`。
- 发现：书库筛选 `/library/{排序}_{分类ID}_{状态}_{页码}.html`（排序 0/allvisit/monthvisit/weekvisit/allvote/monthvote/weekvote/goodnum/size/postdate；分类 1..16；状态 0 全部/1 连载/2 完本），榜单 `/allvisit/`、`/monthvisit/`…共 10 个；书库列表 `.bookbox`（有封面/作者/最新章节），榜单列表 `.ranklist li`（无封面，有 `[分类]`）。
- 目录/正文页内的推广垃圾段：`<p>追更防走丢…</p>`、`<p>本章节未完，请点击下一页继续阅读。</p>`、`<p>喜欢…请大家收藏…</p>`，用一条 `@css:#chaptercontent@html##<p>(?:追更防走丢|本章节未完|喜欢)[\s\S]*?</p>##` 清掉。
- 老书章节可能整章返回「本章暂无阅读资源」（例如 info_204294 第 84 章），属站点资源缺失，不是规则错。

## 二、★★★ 搜索 30 秒间隔：返回 200 的「错误提示」页

- 两次搜索间隔不足 30 秒时，`POST /search.html` 返回 **HTTP 200** 的错误提示页（不是 429/403）：
  `搜索间隔为30秒，请稍后在试！`（`title=错误提示`）。
- 书源按提示做 **31 秒节流**，且节流只加在搜索链路，别设全局限速：
  ```js
  @js:(function(){
    var q=String(key||'').replace(/^\s+|\s+$/g,'');
    var last=0;
    try{last=parseInt(String(source.get('bld_search_last')||'0'),10)||0;}catch(e){last=0;}
    var wait=31000-(Date.now()-last);
    if(last>0&&wait>0&&wait<=31000){try{Packages.java.lang.Thread.sleep(wait);}catch(e){}}
    try{source.put('bld_search_last',String(Date.now()));}catch(e){}
    return 'https://m.bldushu.com/search.html,{"method":"POST","body":"369koolearn='+encodeURIComponent(q)+'","headers":{"Content-Type":"application/x-www-form-urlencoded","Referer":"https://m.bldushu.com/","Origin":"https://m.bldushu.com"}}';
  })()
  ```
- 无 `java.sleep`，延迟只能用 `Packages.java.lang.Thread.sleep(ms)`。

## 三、★★★ searchUrl 的 `@js:` 必须返回 URL，不能返回 `java.ajax` 的 HTML

本次最大坑，症状极具迷惑性：

- 错误写法：在 `searchUrl` 的 `@js:` 里 `return java.ajax('https://m.bldushu.com/search.html,{...}')`，直接返回了搜索结果页 HTML。
- Legado 会把 `@js:` 的返回值**当成 URL** 再交给 AnalyzeUrl 发请求，于是出现：
  - debug 日志：`≡获取成功:!DOCTYPE html…`（正文看着是对的）
  - 随后 `获取书籍列表 列表大小:0`
  - `get_http_logs` 里能看到决定性证据：一条正常 `POST /search.html -> 200`，紧接着一条
    `GET https://m.bldushu.com/!DOCTYPE%20htmlhtml%20lang=%22zh-CN%22… -> 200`（整页 HTML 被 URL 编码成路径）。
- 正解：`@js:` 只做节流与拼接，最后 `return 'https://…/search.html,{method/body/headers 的 JSON}'`，让 Legado 自己发 POST、自己跟随 302。
- 诊断通道：MCP `set_http_log_recording(true)` → `debug_source` → `get_http_logs()` / `get_http_log(id)`。这类"日志正文对但规则 0 条"的怪象优先看相邻 HTTP 记录。

## 四、★★★ 连续调试触发 IP 级连接超时封锁 + 本地镜像调试法

- 现象：短时间内对该站发了约 30 次请求（含反复 `debug_source` 搜索/详情重试）后，
  **设备（与沙盒同一出口 IP）到 `140.188.164.161:443` 全部 TCP connect timeout**；
  通用站点（example.com/baidu）能连，Firecrawl 从外部 IP 抓同一 URL 正常 200 ⇒ 是站点/防火墙按 IP 限流，不是站点宕机，也不是书源规则问题。
- `debug_source` 每次都会真实请求站点；搜索每次都是真搜索，**会连撞 30 秒间隔**，失败后不要连续重试。判断网络恢复前也别密集探测。
- **无网络时验证规则的正确姿势：本地镜像服务器**（同一台设备，`127.0.0.1` 可被 App 访问）：
  1. 把已保存的关键页面按站点路径铺到 `testroot/`：`/info_*.html`、`/ml_204294/`、`/ml_209060/1346070(_2?).html`、`/library/0_1_0_1.html`、`/allvisit/` 等；搜索 `/search.html` 的 POST/GET 都返回保存的结果页；目录第 2 页用同结构小页面模拟。
  2. 启动 `ThreadingHTTPServer(('127.0.0.1',8899))`（用后台方式跑，避免 shell 退出被杀）。
  3. 复制正式源，把 `https://m.bldushu.com` 全量替换成 `http://127.0.0.1:8899`，改 `bookSourceUrl`/`bookUrlPattern`/名字为测试源，LAN `/saveBookSource` 存成临时源。
  4. `debug_source` 分别跑：关键词（搜索）、`http://127.0.0.1:8899/info_204294.html`（详情+目录）、`--http://127.0.0.1:8899/ml_209060/1346070.html`（正文）、`::http://127.0.0.1:8899/library/0_1_0_1.html` 与 `::…/allvisit/`（发现）。
  5. 实测一次通过：搜索 1 本（书名/作者/简介/封面/链接全对）、详情全字段、目录 2 页 52 章（nextTocUrl 正确回读并并入第 2 页）、正文 2 页无缝拼接且垃圾段清零、发现 20 本（书库 `.bookbox` + 榜单 `.ranklist li` 联合规则均命中）。
  6. 调完删除临时测试源（`delete_sources`）并停掉本地服务。
- 注意：本地镜像页里的**绝对链接**也要把 `https://m.bldushu.com` 改成 `http://127.0.0.1:8899`，否则 nextTocUrl 会跳回被封的真站；正式源的 nextContentUrl/nextTocUrl 用 `baseUrl` 取源站 origin 归一化相对链接（兼作换备用域）。

## 五、防错清单

- `bookUrlPattern`：`https?://(?:m|www)\.bldushu\.com/info_\d+\.html`。
- 列表/正文 CSS 规则统一加 `@css:` 前缀（本作全部生效）。
- 发现页动态 `exploreUrl` 用 `@js:` 返回 JSON 数组：频道 select（男频/女频/榜单/全本）+ 排序 select + 分类按钮；action 用 `java.toast(...)+java.refreshExplore()`；可在 `eval_js` 里 `source.exploreUrl` 去 `@js:` 后 `eval` 一次性验证四频道条目数（10/10/11/18）。
- 目录 nextTocUrl、正文 nextContentUrl 可用 `@js:` 正则取 `下一页` 链接；正文 `title="下一页"` 在上下两个工具栏各出现一次，用 JS 取首个 href 更稳（CSS 多匹配时不要赌拼接结果）。
- 搜索限频的 toast 提示不必写进 check，规则层 31 秒节流已从源头避免撞 200 错误页。
