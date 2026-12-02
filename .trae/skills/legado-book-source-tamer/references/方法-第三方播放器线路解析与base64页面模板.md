# 方法 · 第三方播放器线路解析 + base64 整页模板（51sxsx 订阅源实战）

> 适用：视频聚合站把播放器套在第三方域名（如 `dr.drplayer.life/players/pXXX/...`），
> 站点自己的 `preview` 接口只覆盖部分大类；需要「官方线路 + 第三方多线路」一起做线路切换。
> 同时解决：整页播放器 HTML 很长、引号/反斜杠在 Rhino + JSON 里极难维护的问题。
> 成品：`examples/51sxsx_51.51s4.shop_订阅源.json`

---

## 1. 站点结构（51sxsx 蓝本）

- 发布页 `https://51sxsx.com/`：`ul.links a` 给出 3 条线路 `51.51s4/5/6.shop`。
- 内容站：`/index.php/live/lists?aid=<大类>&t=<子类>&page=N`
- 播放页：`/index.php/live/play?aid=<aid>&ids=<id>&t=<t>`，页内：
  - `div.live-player-wrap iframe` → 第三方播放器（多数大类）
  - `a.live-eps-item[data-url]` → 剧集直链（AI剧）
  - `ul.live-rel-grid > li` → 相关推荐
  - `MacPlayer.PlayUrl = "..."` → 部分大类的直链 m3u8
- 预览接口：`/index.php/live/preview?aid=&ids=` → `{code:1,url}` 或 `{code:0,msg}`
  - 实测支持 aid=3/4/5/6；7/8/9 返回“该资源不支持预览”；10 暂无预览。
- 同源 HLS 代理：`/index.php/live/hlsp?u=<base64url>`，会把 m3u8 及子播放列表重写成同源 hlsp 链。
  - 对 drapi / 73cdn / jiuse3 有效；对 `t27.cdn2020.com` 返回 0 字节（该 CDN 本身有 ACAO:*，直连即可）；
  - 对 `vod.djqiepian.app` 返回 403（上游也拿不到）。

## 2. 播放页 HTML 不要拼字符串，用 base64 模板

**问题**：播放器 HTML 约 18KB，含大量 `"`、`'`、`</script>`、`{{`；直接写进 ruleContent 的 JS 字符串，
JSON 转义 + Rhino 解析 + E 版对反斜杠敏感，几乎不可维护。

**正解**：

1. 把整页 HTML 放在独立文件 `template.html`，数据位置写占位符 `__SX_DATA__`；
2. 构建时 `base64` 后放进 jsLib：
   ```js
   var SX_TPL = "PCFET0NU...";
   function SX_tpl() { return SX_TPL; }
   ```
3. `ruleContent` 里解码并替换：
   ```js
   var tpl = String(java.base64Decode(SX_tpl()));
   return tpl.split('__SX_DATA__').join(js);
   ```
4. 注入数据前替换 `</`，防止提前闭合 `<script>`：
   ```js
   js = js.split('</').join('<' + String.fromCharCode(92) + '/');
   ```

要点：
- **jsLib 函数里没有 `java`**（共享作用域），所以 `base64Decode` 必须写在规则 JS 里，jsLib 只提供 base64 字符串。
- 模板里**不要出现任何字面反斜杠**：正则改 `new RegExp`，反斜杠用 `String.fromCharCode(92)`，
  否则 E 版 Rhino 三层转义容易炸。
- 模板脚本单独用 esprima `parseScript` 校验（构建脚本里做门禁）。

## 3. 第三方播放器线路：页面 → API → `var SRC`

第三方播放器列表（实测）：

| 路径 | API |
|---|---|
| `/players/p123av/`、`/p18av/`、`/pmissav/`、`/p91/` | `<dir>.php?rul=<RUL>&action=play` |
| `/players/phsck/`、`/pfcw/` | `<dir>.php?action=lines&id=<VID>` |
| `/players/p4hu/` | 纯 iframe 壳，无 API（用 preview） |

解析步骤（全部在播放页运行期做，**不要**把签名 URL 写进缓存）：

1. 从 `ruleContent` 注入 `D.iframe`（第三方播放器 URL）。
2. `var page = String(J.ajax(D.iframe))`（`J = window.__SJ_JAVA`，preloadJs 桥，不受 CORS 限制）。
3. 从 page 提取：
   - `var RUL = "..."`（用 `between`）
   - `var VID = ...;`
4. 由 `D.iframe` 截到 `.php` 得到 `base`。
5. 选择 API：
   ```
   if (page.indexOf('action=play') >= 0 && rul)  api = base + '?rul=' + enc(rul) + '&action=play';
   else if (page.indexOf('action=lines') >= 0 && vid) api = base + '?action=lines&id=' + enc(vid);
   ```
6. `JSON.parse(String(J.ajax(api)))` → `lines[]`。
7. 每条 `line.src`：相对路径补 `https://dr.drplayer.life`；`J.ajax(full)` 取线路页；
   提取 `var SRC = "..."`，把 `\/` 还原为 `/`。
8. **相对 `var SRC` 必须按线路页 URL 自身的 origin 解析**，不能固定 `dr.drplayer.life`：
   线路二~五的页面在各自的 `*.drapi.site` 主机上，`var SRC` 是 `/players/p123av/...`，
   固定拼接会得到错误 URL，多线路还会因重复被去重，表现为“只剩 2 条且不能播”。
9. **`var SRC` 不一定是 m3u8**：`action=stream` / `remote_control.php` 返回 MP4
   （`content-type: video/mp4`），必须交给原生 `<video>`，不能塞给 hls.js。
10. 只保留最多 8 条，避免串行 `J.ajax` 把 WebView 卡太久；结果写 `sessionStorage`，TTL 20 分钟
    （签名 URL 约 2 小时过期，不能永久缓存）。**缓存 key 要带版本号**（如 `sx4_`），
    模板修复后旧缓存里的错误线路才能立即失效，不必让用户手动清缓存。

### 3.1 实战：青涩（pfcw）5 条线路

`action=lines` 实测返回 5 条：

| 线路 | 线路页 | `var SRC` |
|---|---|---|
| 线路一 | `/players/pfcw/pfcw.php?action=play&id=` | `media1-s.feic55.com/remote_control.php?...`（约 2 分钟过期，可能 403） |
| 线路二~五 | 各自 drapi 主机上的 `/players/p123av/pfcw/pfcw.php?action=play&v=` | 相对 `/players/p123av/pfcw/pfcw.php?action=stream&...`（MP4） |

- 线路一 403 时自动降级到下一条；
- 线路二~五按各自 origin 解析后都是 MP4，用原生 `<video>` 播放；
- 实测 `lines=5`，`cur=1`（线路一失败自动切线路二），`currentTime>0`。

## 4. 线路候选：直连 + 同源代理双候选

```js
function candsFor(u){
  var a=[u];
  var p='/index.php/live/hlsp?u='+b64u(u);
  if (p!==u && u.indexOf('djqiepian')<0) a.push(p);
  return a;
}
```

- `hls.js` 的 XHR 受 CORS 限制；drapi 的 m3u8 **没有 ACAO**，必须走 hlsp；
- jiuse3 / cdn2020 有 `ACAO:*`，直连即可；
- 73cdn 直连与 hlsp 都行；
- 出错时先换候选，再换线路；全部失败才显示“播放失败 + 打开站点播放页”。

`b64u` 写法（浏览器）：
```js
var b=btoa(unescape(encodeURIComponent(u)));
b=b.split('+').join('-').split('/').join('_');
while(b.charAt(b.length-1)==='=') b=b.substring(0,b.length-1);
```
不要用 `java.base64Encode(...).replace(...)`：`java.base64Encode` 返回 Java String，
对 Java String 调 `.replace(RegExp, ...)` 会触发 `java.lang.String.replace` 重载歧义。
先 `String(...)` 再用 `split/join`。

## 5. `@js sortUrl` 的 ACache：切大类后分类不跟变

`RssSourceExtensions.sortUrls()` 对 `@js`/`<js>` 的 sortUrl 结果做
`ACache("rssSortUrl").put(md5(sourceUrl + sortUrl))`。**key 只看配置文本**，与运行期变量无关。

⇒ 登录面板切 `sx_st` 后，分类栏仍是旧大类的分类，直到：
1. 菜单「刷新分类」（`clearSortCache` + `upFragments`），或
2. 重新保存书源 / 清数据。

可行的产品化做法（用户已接受）：
- sortUrl 仍用 `@js`，按 `source.get('sx_st')` 返回该大类分类（分类表静态嵌在 jsLib）；
- 登录面板的大类按钮只 `source.put('sx_st', aid)` + Toast 指引；
- 额外提供「📂 当前大类分类」按钮，`java.open('sort', JSON.stringify({名称:URL...}), 标题, source.getKey())`，
  直接把新大类的子分类列表打开（绕过 ACache，`RssSortActivity` 会优先使用传入的 JSON）；
- **不要**自动弹 `java.open`（用户明确不喜欢“直接弹出”），只在用户点按钮时打开。
- 分类名**不要**带大类前缀/emoji（用户要求）：sort 条目只写 `有码::<url>`；面板的「当前大类」按钮另行显示大类名即可。
- 改分类命名后旧缓存仍会命中（key 只看 sortUrl 文本）⇒ 在 sortUrl 的 @js 里加一行版本注释（如 `/* v2: 分类名去掉前缀 */`）改变 key，强制重新求值。

## 5.5 相关推荐必须页内切换，不能用 a[href]

症状：播放页的「相关推荐」用 `<a href=文章URL>`，点一下 WebView 跳到原网站页面，自绘播放器丢失。

正解：
1. 相关卡片渲染成 `<div class="relA">`，`onclick` 里取该条的 `href`；
2. `XMLHttpRequest` 同源 GET 该播放页 HTML；
3. `DOMParser().parseFromString(html, 'text/html')` 解析出 title / iframe / `a.live-eps-item` / `ul.live-rel-grid` / meta / `MacPlayer.PlayUrl`；
4. **原地替换**全局 `D` 的 ttl/art/aid/ids/iframe/play/eps/rel/meta，清空 lines/cur/eps/season/dead，`destroyHls + v.removeAttribute('src') + v.load()`；
5. 重新 `renderEps/renderRel/renderLines`，有剧集就 `playEp(0)`，否则 `fetchPreview + build3rd`；
6. **代际号** `loadGen`：每次切相关/切页 `++loadGen`，异步预览与 `setTimeout(build3rd)` 都校验代际，防止旧请求把上一部的线路/封面写回来；
7. 无线路时同样给 28s 兜底提示 + “打开站点播放页”按钮。

实测（aid=4 244564 → 相关 244595）：`D.ids` 原地变为 244595、标题更新、线路 4 条、`currentTime>0.3`，而 `location.href` 仍是原文章 URL —— 没有跳站。

## 6. 线路（域名）切换要同时改列表/下一页/文章链接/图片

- sortUrl 条目里写模板，不要写死 host：
  ```
  🎬 Javoo · 有码::{{source.get('sx_host')+''||'https://51.51s4.shop'}}/index.php/live/lists?aid=4&t=776
  ```
  静态文本里的 `{{}}` 每次请求即时求值，**不进 ACache**，所以换线路后下拉刷新即生效。
- `ruleLink` / `ruleImage` 用 `@js` 取当前 host 拼绝对地址：
  ```
  var h=String(source.get('sx_host')||'')||'https://51.51s4.shop';
  return h + (u.charAt(0)==='/'?u:'/'+u);
  ```
  否则 `isUrl` 解析会用固定的 `sourceUrl`，换线路后文章链接仍指向旧域。
- `ruleNextPage` 同样返回绝对 URL（站点“下一页”的 href + 当前 host），避免
  `NetworkUtils.getAbsoluteURL(sortUrl, ...)` 拿到带 `{{}}` 的模板串。
- 注意 Rhino 的 Java String 空串是 truthy：`source.get('x')||'默认'` 不回落，
  必须 `String(source.get('x')+'')||'默认'`（`{{}}` 内）或 `String(...)` 后判空（JS 内）。

## 7. 调试：WS 认证不是 header，是子协议

LAN WebSocket（LT `ws://host:1123/rssSourceDebug`，E `1126`）握手要求：

```
Sec-WebSocket-Protocol: legado, legado.token.<base64url(token)>
```

Python:
```python
subprotocols=['legado','legado.token.'+base64.b64encode(b'a7894563').decode().rstrip('=')]
ws.send(json.dumps({'tag': sourceUrl}))
```
用 `x-legado-token` 头会 403「Web 书源访问令牌未配置或不正确」。
LT/E 的 WS 都会在收到大正文帧后断开连接，属正常；列表/正文长度以断开前最后一帧为准。

## 8. AI剧：WebView 被 RST、OkHttp 可通的“双层网络栈”站点

AI剧（aid=10）：
- `/preview` 不支持（`暂无预览`）；
- 页面 `MacPlayer.PlayUrl` 给 `https://vod.djqiepian.app/.../index.m3u8`（43 段 × 6s，VOD，AES-128 KEY）；
- 浏览器能播，但 Legado 内：
  - 原生 `<video src=m3u8>` → `video.error.code=4`；
  - `java.webView(m3u8)` → `net::ERR_CONNECTION_RESET`；
  - `java.ajax(m3u8)` **正常**（Legado 的 OkHttp 栈能连）；
  - `/index.php/live/hlsp` 代理 403（上游拒绝）。

⇒ 正解：hls.js + **run 桥取字节**（详见《方法-WebView经run桥取二进制与hls.js自定义Loader》）：
1. 页面引入站点自带 `/static/player/dplayer/hls.min.js`；
2. preloadJs 里 `window.__SJ_RUN = run`；
3. 自定义 Loader：manifest 用 `J.ajax`（文本），key/分片用 Rhino `AnalyzeUrl.getByteArray()` + Base64 回传；
4. `loader/pLoader/fLoader` 三处都设 `BridgeLoader`，回调必须带 `stats`；
5. 只对 `djqiepian` / `aid=10` 启用桥，其它线路继续原生 `<video>`。

模板版本变化后，**旧的 AI剧 文章正文缓存仍是旧模板**，要用没打开过的文章验证。

## 9. 验证清单

1. 列表：`ul.thumbnail-group > li` 20 条，标题/时间/链接/封面正确；
2. 下一页：站点“下一页”href + 当前 host；末页返回空；
3. 正文：20KB 播放器 HTML，`D.aid/ids/eps/iframe/rel/meta` 正确；
4. 播放（eval_js + java.webView）：`readyState=4` + `currentTime>0`；
5. 第三方线路：mock `window.__SJ_JAVA` 注入页面/API/线路页字符串，验证 `lines` 数量与标签；
6. 面板：22 行全部 `viewName`/`action` 可执行，`reLoginView(false)` 被调用；
7. 双端 LAN 保存 + `getRssSources` 逐字段 diff（E 版 `enableReadRecord/nextContentUrl` 会序列化成 null，属正常）。
