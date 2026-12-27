# 方法 · 蜜橘视频：FNV-1a PoW 安全跳转 + 镜像随机落地子域 pin + 三套模板(dr-*) + 多形态播放器

> 站点：`https://xn--1107-4com-gn9pt9pkt6cfa923hbxn8j1g.mmo164.shop/`（订阅源名「蜜橘视频」）
> 类型：`type=0` + `articleStyle=1` 自绘 HTML 播放器（WebView）
> 成品：`examples/蜜橘视频_mmo164.shop_订阅源.json`（LT 1122 / E 1125 保存回读一致，WS 列表+正文验证）
> 261222 实测；LT(LegadoTeam) 与 E(Luoyacheng/legado-E) 双版本兼容。

## 1. 站点结构与登录

- 主站 `mmo164.shop` 301/302 → `mmo194.shop`；发布页 `https://av.avav2.lol/` 跳微软 Sway 防迷路页（`sway.cloud.microsoft/...`），列出资源镜像：
  - `cc.tianlai68.cfd`、`aa.lusevip48.cfd`、`bb.qingse48.cfd`、`ww.wowo68.cfd`、`91.taohua48.cfd`、`av.mimi48.cfd`、`av.papa48.cfd`。
  - 沙盒直连 Sway 被重置，面板内置上述 7 站兜底；发布页解析会尝试 Ajax → targetUrl → 内置 WebView。
- 游客免登录即可搜索、看分类、播放（注册仅用于收藏/留言），所以登录面板**不放账号密码框**，只放线路/发布页/测速/频道切换/分类缓存/状态检查。
- 搜索：`/?m=search&u=<ch>&k=<encoded key>&p=<page>`，游客可用，按单频道搜索；实测「绿帽」单页 50 卡、第2页内容不同。**不要主动探测搜索频率**，用户担心风控。
- 发现：保持原版交互——**点频道按钮后，发现页只显示该频道的「全部 + 分类」并同步搜索频道**（不是把 31 频道/471 分类平铺进发现页）；默认当前频道 `sh`（内置 24 分类）；面板「📁 刷新全部频道与分类缓存」逐频道抓全 31 频道缓存；`ruleNextPage="PAGE"`。

## 2. FNV-1a 安全跳转（PoW 闸页）

站点部分请求返回约 4.6~6KB 闸页 HTML：

```html
... 0x811c9dc5 ... var c="<seed>" ...
```

求解与过闸：

1. `MJG_isGate(html)`：`html.length < 15000 && html.indexOf('0x811c9dc5') >= 0 && html.indexOf('var c="') >= 0`。
2. FNV-1a 32 位：`state=0x811c9dc5; state = (state ^ ch) >>> 0; state = (state * 0x01000193) >>> 0`（JS 可用位移展开乘法，避免大数/引擎差异）。
3. 找最小 `n` 使 `FNV1a32(seed + ':' + n)` 的十六进制前缀为 `000`（等价 `(h >>> 20) === 0`）⇒ `jpp = seed + '.' + n`。
   - 实测样例：`seed=1797915766.6520eeecb4cd.a8dc0c8486fb0c6c` ⇒ `n=1083`，哈希前缀 `0009ff78`。
4. 请求当前 URL 加 `&mod=jump&jpp=encodeURIComponent(jpp)`（服务端下发 `jpp` cookie，约 10 分钟），然后再请求原 URL 即拿到正文。
5. `MJG_fetchEx(jv, url, referer, timeout)` 内部最多循环 3 次求解；`java.connect(url+',{...}')` 可拿到最终 URL，返回体从 `r.body()`（或 `.body`）取；出错回退 `java.ajax`。

## 3. ★镜像随机落地子域与「最终域名 pin」

- 资源镜像（如 `aa.lusevip48.cfd`）每次 302 到**不同的落地子域**：
  - `xn--1222-1luse...mmo194.shop` / `xn--1222-2luse...mmo194.shop` / `xn--1222-3luse...` / `xn--1222-4luse...` 等；
  - 有时一次请求返回的落地域和下一次不同；jpp cookie 按落地域隔离，所以若继续用镜像 URL 反复过闸，会因 cookie 落在不同落地域而反复出闸。
- **核心方案 = 把落地域 pin 到源变量**（`state.pin[String(state.base||'')]`）：
  - 请求时优先用 `MJG_base(source)`：有 pin 用 pin，否则用 `state.base`（面板所选镜像/空=源 URL 主键），再否则用 `MJG_origin(source.sourceUrl)`。
  - `header` 的 Referer 也用同一个 pin/base。
  - 面板切换线路时设置 `state.base=站点根` 并删除该 key 的旧 pin。
- **★Legado 规则层拿不到 OkHttp 自动跟随 301 后的最终 URL**（`baseUrl` 仍是发起 URL）。因此 `ruleArticles` / `ruleContent` 必须：
  1. 先读状态判断 `pinned = state.pin[state.base||'']` 是否存在；
  2. 当 `MJG_isGate(html)`、`html.length<2500` 或 `!pinned` 时，用 `MJG_fetchEx(java, furl, origin+'/', 15000)` 再抓一次；
  3. 比较 `MJG_origin(furl)` 与 `MJG_origin(ex.url)`，不同就把 `ex.url` 的 origin 写入 `state.pin[key]`；
  4. 用更新后的 `MJG_base(source)` 作为解析卡片/构建播放模型的 origin。
  - 效果（WS 实测）：镜像列表 301 到 landing，卡片链接全部为 landing 绝对 URL；正文请求直接打 landing；`model.origin` 为 landing。
- **`MJG_replaceHost(u, host)` 坑**：`MJG_origin()` 返回带 scheme 的 origin（`https://m3u8.73cdn.com`），若直接拼 `proto + host + path` 会得到 `https://https://m3u8...`（真机实测首条线路 URL 双协议）。修法：替换前 `host.replace(/^https?:\/\//i,'')`，并补单测锁死。

## 4. ★三套列表模板与 DR 模板「频道导航只有 15 个」

站点同一引擎出现三套页面模板（按入口/时间/A-B）：

| 模板 | 卡片锚点 | 标题 | 图片/时间 | 频道导航 |
|---|---|---|---|---|
| 主站 `mj-*` | `a.mj-card` | `.mj-card-title` | `img` / `.mj-card-meta` | `.mj-tab`（31 个） |
| 镜像 `ws-*` | `a.ws-card` | `.ws-card-title` | `.ws-thumb img` / `.ws-card-time` | `.ws-nav-box`（31 个） |
| 镜像新版 `dr-*`（DR002） | `a.dr-card` | `.dr-card-title` | `.dr-thumb img` / `.dr-card-time` | `.dr-nav-item` **仅 15 个** |

- `MJG_parseCards` 不要写死 `mj-card|ws-card`！改为通用类名匹配：
  - 锚点 `class` 拆词，匹配 `(?:^|\s)(?:[a-z0-9]+-)?card(?:\s|$)`；
  - 卡片内标题 `class="...card-title..."`（含 `dr-card-title`）；
  - 图片仍取首个 `<img>` 的 `src`/`data-src`；日期用 `\d{4}-\d{2}-\d{2}`。
- `MJG_parseNav` 本身按 href 模式扫描（`m=list&u=` / `m=actor&u=&k=`），类名无关，三套都能解析频道与分类；`m=actor` 归一化为 `m=list`（「热门女优」是列表页而非视频卡片页）。
- **用户报「获取频道分类不全」的复合根因**：
  1. 旧源 `mjFetch` 只抓当前频道分类，并硬过滤了 `javbus,javdb,javxx,zblive,18av` 5 个频道；
  2. 旧面板只更新当前频道分类，未逐频道抓全 31 个；
  3. ★新发现：DR002 镜像模板的顶部导航**只渲染 15 个频道**（`dr-nav-item` 15 个），但后端其余频道（实测 `u=dadi` 等）均可访问 —— 若 `getCats` 直接信任导航，就会只保存 15 个频道。
- 修法（★261222 用户纠正：**要原版交互：点对应频道 → 它的分类跟着变，只是把频道/分类补全，不是把所有频道分类合并平铺到发现页**）：
  - 发现页 `sortUrl` 只返回**当前频道**的 `全部 + 该频道分类`（`全部::/?m=list&u=<ch>&k=&p={{page}}` + 分类行），状态用 `st.ch`、`st.sort`、`st.sortCh`；`MJG_sortUrls` 只在 `st.sortCh===st.ch` 时使用 `st.sort`，否则回退当前频道内置/缓存分类（同时忽略旧版全量合并的脏 `sort` 缓存）；
  - 面板频道按钮铺满内置 31 频道（含之前被过滤的 5 个），每个按钮 action `MJG_L_pickChannel(ch)`：先用 `st.cats[ch]` 缓存，没有则抓 `/?m=list&u=<ch>` 解析该频道分类，然后更新 `st.ch`（搜索同步）、`st.sort`/`st.sortCh`、`st.got` 并刷新面板；分类标签 `MJG_L_catText()` 实时显示该频道「全部、分类1、分类2…」，发现页下拉刷新/点「▶ 直接打开当前频道的分类页」即可看到变化；
  - 「📁 刷新全部频道与分类缓存」的 `getCats` 会逐频道抓取全 31 频道并写入 `st.cats[ch]` 缓存（`st.allGot` 汇总），但**只刷新缓存，不把所有频道/分类合并进 `st.sort`**；当前频道仍只写自己那组分类；
  - `getCats` 解析导航后**与内置 31 频道目录 `MJG_L_CHANS` 合并**（保留内置顺序，导航同名只更新名称，导航多出的追加），这样 DR 模板导航只有 15 个时频道按钮仍是 31 个；
  - 不在规则里过滤任何频道；当前频道的分类名直接用站点原名称（不再加「频道名 · 」前缀污染发现页）；
  - 面板 action 用 `MJG_L_src()`（先 `source` 再 `java.getSource()`），不假设 `source` 一定存在；`java` 在 action 里是 `SourceLoginJsExtensions`，action 执行前 Legado 会自动拼 `loginUrl + actionJS`，所以 `MJG_L_*` 可直接调用；`java.reLoginView()` 刷新面板。

## 5. 播放接口与各频道多形态线路

- 先加载播放页（建立页面令牌/Referer），再调用：
  `GET /?m=play_async&u=<ch>&k=<k>`（k 需编码；无 Referer 或未加载播放页会 403 `{"success":false,"error":"页面已过期，请刷新后重试","jg":"reauth"}`）。
- `MJG_buildModel`：`play_async` 失败/`!success` 时自动重 fetch 一次播放页再重试。
- 返回字段：`player{type,src,url}`、`video{title,img,pic,playurl,episodes,lines,magnets}`、`magnets`。

各形态（均有 Node 真夹具测试 + 真机部分实测）：

| 形态 | 识别/字段 | 线路与剧集 |
|---|---|---|
| `video.lines` 数组 | 如 `jp` 等 | 每个 line 一条路线，保留各自 episodes；`jp` 实测 3 集 |
| `video.lines` 对象 | 如 `javxx` | key 2..5 → `线路2..5`，每个 url 是代理 m3u8（CORS `*`） |
| `player.type=iframe` + `player.src=/player/index.php/...` | `sh`、`p91` 等 | 解析 `switchNode('默认'|'1号'...)`；请求 `?url=<param>&cdn=<node>&type=<ch>` 提取各节点 m3u8；同频道节点→CDN host 映射可缓存 `mj_nodemap_<ch>` 6h（sh 9 条、p91 4 条；首次缓存后只再请求播放器页 1 次） |
| `player.type=iframe` + `src=/player/18avjx.php?opaque=...` | `18av` | 线路 1..4（`av18SwitchLine(N)`）；线路1 `window.dr18avSources=[{url:'.../play.php?numresolution=1080&id=...',q:1080},{q:720}]`，逐个抓出 m3u8 挂到 **`eps[0].qs`**（不是 route 顶层！）；其余线路取内层 iframe 的 `var hlsUrl="..."` |
| 仅磁力 | `javbus`/`javdb` | `video.magnets` 含 `{name,link,size,date}`，播放器展示磁力列表；不要伪造直链 |
| 直播 | `zblive` | 正常时 `player.url` 为 m3u8；离线视频会返回 `status:"offline"`/`player.type:"none"`，属于源站状态而非规则 bug |
| 无播放源 | 部分 `p91404` | `player.type='none'`，提示暂无地址 |

- `MJG_firstM3u8` 需兼容 JS 对象字面量中**未加引号的 `src: 'https://...m3u8'`**（18av 内页就是这种格式）。
- 第 1 条「默认」线路常是 `m3u8.73cdn.com`，在部分网络会触发 CF 挑战；播放器内置 `HLS ERROR fatal → nextRouteAuto()` 自动切下一条（41/71/46/48/49/34/38 等 CDN 可用），也可手动点线路按钮。

## 6. 自绘 HTML 播放器（type=0 articleStyle=1）

- `ruleDescription` 必须留空，否则劫持正文成简介（旧经验仍适用）。
- 模板以 base64 存 jsLib 常量，`MJG_renderPlayer` 解码后把 `JSON.stringify(model)` 注入 `<script type="application/json" id="mj-data">`（转义 `</`）。
- 已实现并在真机 WebView 实测 DOM：
  - 播放速度按钮 6 档：`1 / 1.25 / 1.5 / 2 / 2.5 / 3`（最高 3 倍速）；
  - 线路按钮（多线路时显示，`线路名`，当前 `on`）；
  - 清晰度按钮：若 `ep.qs` 多档（18av 实测 `1080p,720p`）用 qs；否则 HLS `MANIFEST_PARSED` 多 levels 动态生成（含「自动」）；
  - 「连续播放（自动下一集）」勾选框；
  - 剧集列表按钮（jp 实测 3 集；单集也显示）；
  - 「重载当前」「刷新地址」按钮（刷新会重新执行同源 `play_async` 并重建线路）；
  - 磁力列表（`#mv-magnets`，javbus 3 个链接实测渲染）；
  - 状态栏 Toast / 遮罩提示 / 错误空态；线路失败自动重试下一条。
- 季数切换：站点 API 没有季/season 字段，**不适用**（用户要求「如有」），不需要做假按钮。
- HLS.js 优先加载 `model.origin + '/static/js/hls.min.js'`（同源，真机实测 `typeof Hls === 'function'`），再回退 jsdelivr / unpkg / zstatic。
- 实测 DOM 检查方法：临时 BookSource 里带 jsLib，用 `java.webView(html, link, 'JSON.stringify({...DOM查询...})', false)`；sh 9 线路/6 倍速、jp 3 集、18av 4 线路+1080p/720p 按钮、javbus 3 磁力链接均通过。

## 7. 面板/发布页/搜索

- `loginUi` 为 V1 动态行（`@js:` 返回 JSON 数组）：说明、发布页输入框 `mjPub`、`🧭 一键从发布页获取网址路线`、`⏱ 测试延时`、`🔍 检查当前线路/登录状态（免登录）`、`↺ 恢复默认线路`、每个站点一行切换按钮（viewName 动态显示 `未测/123ms 域名 ●`，**ms 放文字最前面**防截断）、`📁 刷新全部频道与分类缓存（31 个频道页面；只更新缓存，不合并发现页）`、`▶ 直接打开当前频道的分类页`、**31 个频道按钮**（一行 4 个，`MJG_L_chanBtn(ch)` 当前显示 `● 频道名`，点击 `MJG_L_pickChannel(ch)`）、状态 label、当前频道分类列表 label（`MJG_L_catText()`）。没有「搜索频道」select（原版由频道按钮同步搜索频道）。
- 各按钮 action 里 Toast 提示（`java.longToast`/`java.toast`）；`MJG_L_refresh()` 通过 `java.reLoginView` 刷新（try/catch）；`loginUi` 自身动态 viewName 每次渲染重跑。
- 当前频道默认 `sh`（雄狮），点其它频道按钮后 `st.ch` 同时作为搜索频道与发现页分类频道；`searchUrl` 的 `u=` 随之变化；`searchUrl` 用 `@js:` 在 RSS URL 字段可用（实测/旧源验证），返回 `MJG_base(source)+'/?m=search&u=...&k=...&p='+page`。
- 发布页抓取流程：Ajax 发布页 → 找 `targetUrl` 跳 Sway → 解析全部 URL → 过滤微软/sway/histats/失效 `avav*.lol` → 去重规整为根地址 → 与内置 7 站合并；失败用内置兜底并 Toast 说明来源。
- 测速：逐站 `java.ajax(url,{timeout:8000})` 量耗时，失败记 -1；状态写入每个站点按钮文本。

## 8. 双端/保存/调试的重要发现（261222）

1. **MCP save_source 只认书源**；RSS 订阅源走 LAN `POST /saveRssSources`，body 必须是数组；`getRssSource?url=` 返回 `{ "data": {...} }` 需解包比对。LT 1122 带 `x-legado-token`，E 1125 无令牌。
2. E 版回读少 `enableReadRecord` 字段（E 数据类没有该字段），属已知版本字段差异，不必强求。
3. `deleteRssSources` 的 body 必须是对象数组 `[{"sourceUrl":"..."}]`，传字符串数组报「格式不对」；`deleteBookSources` 同理 `[{"bookSourceUrl":"..."}]`。
4. 临时 BookSource 用于 MCP `eval_js` / `java.webView` 真机验证时：
   - LAN `/saveBookSource` 的 `ruleContent` 是 **ContentRule 对象**，必须 `{"content":"@js:..."}`；传字符串会报「转换源失败」；
   - 带完整 `jsLib`/`header` 保存后，MCP `eval_js` 绑该 `bookSourceUrl` 可直接调 `MJG_*`、`java`、`cache`、`java.webView` 验证；
   - 验证完记得用 `deleteBookSources` 删除。
5. **E 版 WS 也会推送最终正文 HTML 大帧**（实测 26593B，含 `id="mj-data"`），位于「内容页解析完成」之后；读取端不要只收前 25 帧或在解析完成日志处提前退出，要等到出现 `<html`+`mj-data` 或 close。之前“E 不推正文大帧”的说法至少在本版不成立（若偶尔没收到可重跑一次确认）。
6. 临时镜像变体测试：用新 `sourceUrl`（如正式 URL + `?_mjt=mirror`）保存一份变体，避免污染正式源的 `state.pin`；`sortUrl` 临时返回镜像地址跑 WS（LT/E 均实测 301→landing、28 卡、正文 9 线路），验完 `deleteRssSources` 删除变体。正式源保持原 `sourceUrl` 以覆盖旧源。
7. **★261222 用户纠正记录**：最初把发现页改成「31 频道 + 471 分类全量平铺」并加搜索频道下拉，被用户指出「点击对应频道之后它对应的分类也会跟着变，原来就是这样，只是让你增加（缺失的频道/分类）」——已恢复原版频道按钮交互：点频道 → 该频道分类成为发现页分类列表（且搜索频道同步），`刷新全部` 只缓存不全量平铺。以后遇到同类「获取分类不全」需求，只补全频道/分类数据，不要改掉站点/原源已有的交互形态。

## 9. 已知边界/风险

- 发布页微软 Sway 在部分网络不可达；内置 7 站已覆盖当前资源。
- 站点随时可能再换模板（第四套类名）——卡片解析是通用 `-card`/`card-title` 匹配，分类导航按链接模式，不依赖固定前缀；若连 `-card` 都改掉需再适配 `parseCards`。
- 73cdn 默认线路在某些网络有 CF 挑战；播放器自动切线路 + 手动线路按钮；如全部失败提示下拉刷新/"刷新地址"。
- 站点有搜索频率风控风险，不要自动化快速连搜/探测；规则本身无搜索循环。
- `javbus/javdb` 只有磁力，`zblive` 可能离线，`p91404` 部分无源，均按真实能力展示而非伪造。
- 旧文章正文会被 Legado 缓存进 description；以后若改播放器模板，老文章仍旧 HTML，需要下拉刷新/删缓存（视频播放器是自绘 HTML，模板内再取实时地址的机制已支持“刷新地址”重新请求）。


## 10. 261222 追加：zblive 直播全部只播 12 秒过渡视频（Doppio/Mouflon v2 HLS）

### 症状与根因
- 站点 zblive 直播（`u=zblive`）原规则只把 `player.url`（edge-hls `master/<id>_auto.m3u8?playlistType=lowLatency`）交给 Hls.js，结果所有直播都只播 12 秒：`#EXT-X-TARGETDURATION:12`、`#EXT-X-PLAYLIST-TYPE:VOD`、`#EXT-X-ENDLIST`，分片是 `cpa/v4/...chunk_000.m4s`——这是 doppiocdn 在客户端**未按协议带 `psch/pkey`** 时下发的广告/过渡占位流，不是真直播。
- 真直播子清单必须带 `psch=v2&pkey=<pkey>`，且子清单里的分片 URL 是加密的（`#EXT-X-MOUFLON:URI:`），需要 `pkey→pdkey` + 反转 base64 + SHA-256 XOR 解出真实路径后替换占位 `media.mp4`。

### 协议要点（Doppio / Stripchat Mouflon v2）
1. **master**（`https://edge-hls.doppiocdn.com/hls/<modelId>/master/<modelId>_auto.m3u8?playlistType=lowLatency`）正常返回，含多行：
   - `#EXT-X-MOUFLON:PSCH:v2:<token>`（通常 11 个候选 token；API `video.pkey` 对应第 1 个，也是子清单生效的 pkey）
   - `#EXT-X-STREAM-INF:...,NAME="source|480p|240p"` + 变体 `media-hls.do.../<id>.m3u8?...&preferredVideoCodec=h264`
2. **子清单请求**：给变体 URL 追加 `psch=v2&pkey=<pkey>`（**不带/带错则 200 返回 12 秒 VOD 广告清单**）。带对后返回真直播清单：`#EXT-X-TARGETDURATION:2`、`#EXT-X-PART-INF:PART-TARGET=0.500`、`#EXT-X-PART`、无 ENDLIST、MEDIA-SEQUENCE 递增。
3. **v2 加密 URI 解码**：
   - 子清单中每个 PART/完整分片前有一行 `#EXT-X-MOUFLON:URI:<url>`；其后的 `#EXT-X-PART:URI="https://media-hls.../media.mp4"` 或裸 `.../media.mp4` 是占位，必须替换。
   - 在 URI 中找加密 token（当前样例为 22 字符 base64 块，位于 `_<seq>_<token>_<timestamp>[_partN].mp4`；**有 `_partN.mp4` 后缀时 token 不再是 `split('_')[-2]`，不要照抄旧索引，应按长度/base64 可解码性找块**）。
   - `pdkey` 表（pkey→pdkey）：
     ```json
     {"Zokee2OhPh9kugh4":"Quean4cai9boJa5a","Zeechoej4aleeshi":"ubahjae7goPoodi6","Ook7quaiNgiyuhai":"EQueeGh2kaewa3ch","Fq6m2TO2ZeBkRPm9":"xb6di1NF9EFXHUwb","GrRncsoByZmsiT6L":"NigHYyOD9l4rvAEb","1Dzcc6OjP73LKbtI":"Y64UVwX5RrIWnOLp","N2oLovTIXb0o28Uj":"ABE7Sj8jh3oPM2ae","NTK9aqcLmNFMWrpQ":"tOcYOap4Ty1l9Jzb","7uUnbD0jMCB9GH32":"lzCQ6QBTnLpB0zMF","Ohi7eTRBpkAuML0l":"kExe29N2sLFrHGqu","OLzu7QlySkG2fVRn":"CsovScFH9VirSJ4Z"}
     ```
   - 解码：`reverse(token)` → 补 `=` 到 4 的倍数 → 标准 base64 解码 → 与 `sha256(pdkey)` 32 字节循环异或 → UTF-8/ASCII 得到 16 位真实片段名（如 `hK0TzvRWlpfdH9nt`），替换原 token。
   - 真实分片地址 = 占位 `https://media-hls.doppiocdn.com/b-hls-30/media.mp4` 里的 `media.mp4` 替换成 `<modelId>/<modelId>_<seq>_<decoded>_<ts>[_partN].mp4`（即完整解码后 URL 去掉协议/主机，或直接用解码后的整条 URI 替换占位 URL）。
4. **节点代理线路**：页面内联 `var streamData = {...}` 含 `zbProxyLines`（2/3/4 节点 `{host, group, exp, ses, endpoint}`，`endpoint` 形如 `https://drfd17216.mvcdn.cfd/player/zblivejx.php`）。代理规则：
   `endpoint + '?action=proxy&target=' + encodeURIComponent(原地址) + '&exp=' + exp + '&ses=' + encodeURIComponent(ses)`
   - 经代理取回 master 时，变体/MAP/RENDITION-REPORT URL 会被改写成带 `sig` 的代理 URL；**带 sig 的 m3u8 变体仍需解包 target 后补 `psch/v2/pkey` 再用自己的 exp/ses 重新包**（直接请求带 sig 的变体不会加 psch，仍会得到 12s 广告）；带 sig 的 mp4（MAP 等）可原样用。
   - 经代理取回的 mp4 分片需按 MOUFLON 解码后的真实 URL 再包代理；本环境 `media-hls.doppiocdn.com` 直连 TLS 会 reset（OkHttp/沙盒均 reset），但 **Android WebView 内直连与代理都可用**（真机实测线路1直连/线路2代理都能播）。代理响应带 `Access-Control-Allow-Origin: *`，Hls.js fetch loader CORS 可用。
   - 注意：分片 URL 时效极短，旧子清单里的 404 不代表解码错；**拿到子清单后要在几秒内请求最新分片**，且取末尾最新分片验证。
5. **播放页数据**：`play_async` 的 `video` 有 `pkey/hlsUrls/hlsAutoUrl/modelId/isLive`，但 `zbProxyLines` 只在播放页 HTML 的 `var streamData = {...};` 中（`MJG_parseStreamData` 按 `var streamData` 找 `};` JSON.parse）。`streamData.apiKey === 'zblive'` 或 `u=zblive` 判定直播分支。模型里保存 `zb:{live:true,master,pkey,hlsUrls,lines}`，routes 生成 `线路1`（direct）与 `线路2/3/4`（proxy，带 endpoint/exp/ses/host），`eps=[{name:'直播',url:master}]`。
6. **Hls.js 自定义 loader**（播放器模板内实现，不加载站点大体积混淆 MMP）：
   - 用 `Hls.DefaultConfig.loader` 做 ES5 原型继承，重写 `load(context, config, callbacks)`：先变换 URL（媒体 URL 列表→master/子清单判 `/master/`，子清单补 `psch=v2&pkey=`；proxy 模式套代理；带 sig 的变体解包再补 psch），包装 `onSuccess`：master 文本里解析 `#EXT-X-MOUFLON:PSCH:v2:` 取 pkey/pdkey；子清单文本用 `zbRewriteChild` 解码并替换占位行（去掉 `#EXT-X-MOUFLON:*` 行）。
   - Hls 配置 `enableWorker:false, lowLatencyMode:true, liveSyncDurationCount:2`；直播不写断点/不恢复进度；画质按钮由 HLS levels 自动生成（master 三档 → 自动/240p/480p/720p）。
   - 模板自己实现纯 JS SHA-256（注意长度填充是 8 字节：`0,0,0,0, len>>>24, len>>>16, len>>>8, len`；少写一个 0 字节会算出错误 hash）。
7. **播放器刷新地址**：zblive 的代理 ses/exp 在播放页 HTML 里，`play_async` 不含，点刷新应重新 GET `D.link` 解析 `streamData` 更新 `zbProxyLines/hlsAutoUrl/pkey` 并重建 routes；失败提示返回文章下拉刷新（CORS/无刷新令牌时正常降级）。
8. **真机验证经验（java.webView 轮询）**：
   - 临时 BookSource 绑定 `https://mjtest.local/`，把最新 `jsLib` 用 LAN `/saveBookSource` 更新（`ruleContent` 必须对象 `{"content":"@js:..."}`）；`eval_js` 里 `MJG_fetchEx(java, playLink, ref)` → `MJG_buildModel` → `MJG_renderPlayer(java, model)` 得 HTML，然后 `java.webView(html, playLink, pollJs)`。
   - BackstageWebView 对 html 加载会反复执行 `pollJs`（`EvalJsRunnable`，间隔 200..1000ms 最多 30 次，结果非空/非 `"null"` 即停）。**未就绪时 pollJs 必须 `return null`**；若 `return ''`，Android `evaluateJavascript` 返回 `""""` 被当成有效结果立即结束（会误以为秒返回空）。就绪后 `return JSON.stringify({...})`。
   - 实测：线路2（代理）`t=17s,rs=4,dur=22.5s` 持续增长、无错误、路由按钮 `线路1,线路2*,线路3,线路4`、清晰度 `自动*,240p,480p,720p`；线路1（直连）`t=14.7s,dur=20.9s` 同样正常（>12s 证明不是过渡广告）。
   - 结束时务必 `deleteBookSources` body `[{"bookSourceUrl":"https://mjtest.local/"}]` 删除临时书源；正式源双端用 LAN `/saveRssSources` 保存并回读（LT 32 字段一致，E 缺 `enableReadRecord` 属已知差异）。


## 11. 261227 v2.2 全量体检修复：第四套模板 + sortUrl 线路占位符 + 真测速

> 用户报障：「发布页获取到的路线明明延时是有延时的，没有超时，但是点进去还是获取不到内容」。
> 体检资源：主站 + 7 个发布页资源镜像逐个实测；成品 v2.2 已双端 LAN 保存（LT 32 字段 ALL MATCH，E 仅缺 `enableReadRecord` 已知差异）。

### 11.1 根因一：第四套列表模板（窝窝甄选 wowo214.shop）→ 卡片解析 0 条
- `https://ww.wowo68.cfd` 302 到 `https://xn--1227-*wowosbs-*l24a.wowo214.shop`（窝窝甄选），页面是**第四套模板**，不是 mj/ws/dr 任何一套：
  ```html
  <a href="/?m=play&u=sh&k=166447" class="thumbnail group block" data-preview=".../preview.mp4">
    <div class="thumb-container aspect-video">
      <img loading="lazy" class="thumb-img" src=".../cover.jpg" alt="标题">
      <span class="video-duration">2026-12-27</span>
    </div>
    <p class="video-title line-clamp-1">标题</p>
  </a>
  ```
- 旧 `MJG_parseCards` 只认 class token `(?:^|\s)(?:[a-z0-9]+-)?card(?:\s|$)` → 该模板 0 卡；
  列表页 / 第 N 页 / 分类页 / 搜索页全部同模板 → 「有延时但点进去无内容」。
- 修（`MJG_parseCards`）：锚点 class 匹配追加 `thumbnail|video-item` token（仍要求 `href` 含 `m=play` 去重）；
  标题正则 `class="...(card-title|video-title)..."`，再退 h1~h6、img alt；
  图片属性顺序 `data-src → data-original → src`；`YYYY-MM-DD` 日期提取不变（`video-duration` 里就是日期）。
- `loginUrl` 的 `MJG_L_countCards` 同步改：按 `m=play` + 同一套 class token 计数（check/测速共用）。

### 11.2 根因二：sortUrl 的 ACache 把线路域名「冻」在缓存里
- 双仓库 live 源码核实：`RssSourceExtensions.sortUrls()`（LT `resolveRssSortUrls` 同款）对 `@js:/<js>` 的 **整段脚本结果** 做 `ACache("rssSortUrl").put(md5(sourceUrl + sortUrl))`，**永不过期**；改源变量不会让缓存失效。旧实现把 `MJG_base(source)` 拼成绝对 URL 写进 `@js:` 返回值 → 缓存命中后，面板切线路对发现页/分类列表**完全不生效**。
- 修：`MJG_sortUrls` 对相对路径输出 **请求时求值的线路占位符**：
  ```
  全部::{{(function(s){...读source变量 base/pin 算 origin...})(source)}}/?m=list&u=sh&k=&p={{page}}
  ```
  - LT `parseRssSortUrls` 原样返回含 `{{` 的 URL；E `sortUrls()` 也**特判 `url.startsWith("{{")` 原样保留**（否则会被 `getAbsoluteURL(sourceUrl,url)` 拼成主站）。
  - 真正求值发生在 `AnalyzeUrl.replaceKeyPageJs()`（LT/E 都有）：`innerRule("{{","}}")` 用 **rule 级 evalJS**，绑定里有 `source`（`AnalyzeUrl.evalJS` 的 `bindings["source"]=source`）；**不要写成 jsLib 函数调用** —— E 版 jsLib 共享作用域里函数看不到 `source`（见《方法-E版jsLib共享作用域无source与this丢失》），把表达式内联在占位符里最稳。
  - ⚠ 占位符表达式里不能出现连续 `}}`（`innerRule("{{","}}")` 取第一个 `}}` 收尾；对象字面量写成 `(st.pin||{})[k]` 这种 `{})`/`{};` 形式可避开）。
  - `MJG_L_sortJson`（面板「▶直接打开当前频道的分类页」的 explicit JSON）对相对 URL 同样加占位前缀 → 该分类页也跟当前线路。
- **缓存失效（上线必做）**：`sortUrl` 字段文本追加 `\n//v=261227.2`（末尾 JS 注释）→ `md5(sourceUrl+sortUrl)` 变化 → 旧缓存失效、首次访问重新求值出新占位符列表。以后每次改 sortUrl 语义都要追加版本注释。
- 注意 `@js:` 的 `sortUrl` 缓存在**发现页/分类页**；`searchUrl` 无缓存（每次现算，天然跟线路）。

### 11.3 ★关键新坑：RSS `ruleArticles` 的 `baseUrl` 是「sortUrl 模板」不是实际请求 URL
- 症状：换成占位符 sortUrl 后，WS 列表变 0 且无异常、耗时只有 0.4s。真机诊断（throw DIAG）证实 rule 里 `result` HTML 有 28 卡、`MJG_parseCards(html, origin).length=28`，但规则返回 0。
- 根因：`RssParserByRule.parseXML` 是 `analyzeRule.setContent(body).setBaseUrl(sortUrl)`——`sortUrl` 是**未求值的模板**（`{{(function...)...}}/?m=list...`）。旧 `ruleArticles` 直接把它当 `baseUrl` 拼 `furl` 给 `MJG_fetchEx`：`!pinned`（切线路后首个请求）分支必走 → `java.connect("{{...}}/?m=list...,{...}")` 失败 → 回退 `java.ajax` 拿到异常/错误正文 → `if (ex.body) html = ex.body` 把好 HTML 覆盖成错误串 → 0 卡。
- 修：在 **规则自身作用域**（这里 `source` 可见）把 `link` 里的 `{{...}}` 逐个求值再拼 `furl`：
  ```js
  var outS = '', ii = 0;
  while (true) {
    var a = resolved.indexOf('{{', ii); if (a < 0) { outS += resolved.slice(ii); break; }
    var b = resolved.indexOf('}}', a + 2); if (b < 0) { outS += resolved.slice(ii); break; }
    outS += resolved.slice(ii, a);
    var ex1 = resolved.slice(a + 2, b), val = '';
    try { val = eval(ex1); } catch (e1) { val = ''; }
    if ((val == null || val === '') && ex1 === 'page') val = '1';
    outS += String(val == null ? '' : val); ii = b + 2;
  }
  ```
  （`eval` 在 rule 脚本作用域内可看到 `source`；`{{page}}` 无绑定会抛错 → 兜底 '1'，仅作为 0 卡重取时的降级页码）。
- ruleArticles 重取条件扩为 `MJG_isGate(html) || html.length < 2500 || !pinned || items.length === 0`：0 卡（新模板/落地域变动/旧 pin 失效）自动 `MJG_fetchEx` 溯源重解析并更新 pin。

### 11.4 根因三（伴随）：假延时
- 旧 `MJG_L_testAll` 只 `java.ajax(u)` 判 `body.length > 200` → 闸页(6KB)/空模板/落地页都能显示 ms；用户看到的「有延时没超时」就是这么来的。
- 修：`MJG_L_fetchEx(jv, u+'/?m=list', u+'/', 12000)` 真过闸 + 跟跳转，再校验 `nav.channels.length>0 || countCards>0`；不满足记 `-1`（按钮显示「失败」）；`st.ms[u]=耗时ms`。
- 实测 7 路全绿（731 / 2385 / 2058 / 1875 / 2009 / 2263 / 2146 ms）。

### 11.5 频道切换（ACache 的另一半）
- 发现页分类集合由 sortUrl 脚本输出（频道相关），缓存后切频道发现页仍显示旧频道分类（`RssSource.sortUrls()` 缓存不随变量变；`source.setSortUrl` 只改 SourceLoginActivity 里从 DB 加载的**另一个** RssSource 实例，不影响 ReadRssActivity/RssSortActivity 自己新读的实例 —— 271222 别指望它）。
- 修：`MJG_L_pickChannel` 成功（缓存/现抓两分支）后自动 `MJG_L_openSort()`：用 `java.open('sort', json)` 打开**当前频道的 explicit 分类 JSON**（不经过 sortUrl 缓存）；Toast 说明。`MJG_L_sortJson` 已带占位符所以分类页列表也跟当前线路。
- 另：RssSortActivity 菜单有「刷新分类」（`clearSortCache`）可手动清。

### 11.6 验证一览（261227）
- 实页：主站 + 7 镜像 `m=list` 均 24~28 卡（wowo214 由 0→28）；搜索 `dudu` 两模板各 5 卡；分类第2页 28 卡；
  频道模型回归：`jp` 1线路6集、`javxx` 4线路、`18av` 4线路+2清晰度、`javbus` 9磁力、`zblive` 4线路直播（zb live master 正常）。
- 变体源（`sourceUrl+?_mjt=v22`，state.base=ww.wowo68.cfd）WS：28 卡 + 9 线路正文 HTML，pin 写回落地域；
  改变量 `st.base=https://cc.tianlai68.cfd` **不重存源** 再跑 WS → 缓存 sortUrl 占位符仍在请求时求值到 cc → 28 卡（证实线路切换生效）。
- 双端保存回读：LT 32 字段 ALL MATCH；E 31 字段（缺 `enableReadRecord` 已知差异）；保留 E 端用户自定义 `sourceName=蜜橘视频🔞` / `sourceGroup=🔞 福利,视频,R18`。
- WS：LT 1123 / E 1126 均 `列表大小:28` + 正文解析完成。

### 11.7 ★环境新规/踩坑（261227）
1. **新版 LegadoTeam LAN 的删除接口受「危险操作开关」限制**：`POST /deleteRssSources`（以及其它 requiresDangerousOps 路由）返回 HTTP 403 `{"errorMsg":"危险操作开关未开启（设置 → 其它设置 → 危险操作开关）"}`，`AppConfig.webDangerousOps` 默认 false 且无 LAN 接口可改；`saveRssSources` 不受限（需令牌）。⇒ **不要在用户正式源列表里建临时 variant 源**（删不掉）；能改用「临时改 jsLib/规则 + eval_js」或「两边同源克隆到独立测试设备」就不要建 variant；必须建时提前让用户打开危险操作开关或事后说明手动删。MCP `delete_sources` 只认书源，对订阅源报「未找到可删除的书源」。
2. **Release 包 R8 混淆后 `Packages.io.legado.app.utils.*` / `help.source.*` / `api.controller.*` / `data.dao.*` / `model.rss.*` 都解析成 JavaPackage（不可调用）**，只有 `@Keep` 类（`RssSource`、`StrResponse`、`CookieStore`、`CacheManager`、`io.legado.app.help.http.*`）能拿到 JavaClass；`Packages.java.lang.Class` 与 `java.lang.reflect`、`java.io.File` 被 `RhinoClassShutter` 禁止。⇒ JS 里别指望 `Packages...ACache` 清 sortUrl 缓存（`ACache.get` 是 companion 方法且类被混淆）。
3. 排查「规则返回空但函数单测有数据」时，最快是 **WS 诊断规则 throw `DIAG|...`** 把 `result` 长度 / `baseUrl` / 各中间量打出来；本次就是靠 `burl={{...}}` 一眼看到模板坑。
4. 用 `{{}}` 模板 URL 的源，**任何要用 `baseUrl` 做二次请求（fetchEx/重取/翻页）的规则都必须先自己把占位符展开**（或干脆用 `result` 里解析出的链接/变量算 URL），不能假设 `baseUrl` 是已求值 URL。


### 11.8 双版本登录面板 action 环境差异（261227 追加）
- LT：`SourceLoginDialog.handleButtonClick` 把 `java` 覆盖为 `SourceLoginJsExtensions`（继承 `RssJsExtensions → JsExtensions`，有 `open/reLoginView/toast/longToast/ajax/md5Encode`），所以 `java.open('sort', json, null, sourceUrl)` 可打开分类页、`java.reLoginView` 可刷新面板文字。
- E：没有 `SourceLoginJsExtensions`；登录按钮走 `source.evalJS("$loginJS\n$buttonJS") { put("result", …) }`（`BaseSource.evalJS`，bindings `java = this`，而 `interface BaseSource : JsExtensions`）。所以 E 里 `java` 是 RssSource 对象：有 `toast/longToast/ajax/getVariable/setVariable/put/get`，**没有 `open`、没有 `reLoginView`**；`source` 绑定存在（=`this`）。
- 处置：面板里对可选能力做**能力探测**，不要假设 LT 的 `SourceLoginJsExtensions` 在 E 也有：
  ```js
  function MJG_L_canOpenSort(){ try { return (typeof java!=='undefined') && !!java && (typeof java.open==='function'); } catch(e){ return false; } }
  function MJG_L_refresh(){ try { if (typeof java.reLoginView==='function'){ java.reLoginView(); return; } } catch(e){} /* E 无此方法，静默 */ }
  ```
  - `pickChannel` 成功后：LT 自动 `MJG_L_openSort()` 弹当前频道分类页；E 不弹，Toast 改为「请返回订阅源发现页，点右上角菜单『刷新分类』后查看该频道分类」。`MJG_L_openSort` 开头同样守卫并 Toast 说明。
  - E/LT 的 `RssSortActivity` 菜单都有 `menu_refresh_sort → clearSortCache`（`RssSource.removeSortCache()`），这是 E 端让发现页分类跟上频道/更新 sortUrl 缓存的正规入口。

---

## 12. 261227 v2.3 追加：**「获取路线测速全部失效」= 发布页 Sway 页把微软域名当成了线路**（外加一个 `&&` 被 RSS sortUrl 切碎的隐藏坑）

### 12.1 症状与定性
- 用户报：「**获取的路线测速全部失效，体检是真的进不去，还是测速有问题？**」
- 定性结论：**不是体检/站点问题，也不是测速坏了**。E 端 state 的 `sites` 被塞进 ~65 个「假线路」，`ms` 全部 `-1`：
  `login.live.com` / `profile.live.com` / `account.live.com` / `signup.live.com` / `aka.ms` / `docs.com` / `api.office.net` / `api.onedrive.com` / `augmentation.osi.office*-int.net` / `odc.officeapps.live.com` / `sts.windows.net` / `login.windows-ppe.net` / `mem.gfx.ms` / `www.bingapis.com` / `schema.org` / `web.skype.com` / `help.vimeo.com` / `help.soundcloud.com` / `help.sketchfab.com` / `sift.azure-api.net` / `*.trafficmanager.net` / `*.cloudapp.net` / `*.contentvalidation.com` / `*.officeppe.net` / `dd.edog.docs.com:572` …（全是 Sway 运行时配置里的 URL，全部请求失败 → -1）。
- 同时 `pin` 被写成 `{"https://login.live.com":"https://login.live.com", ...}` 这类垃圾键；`st.base` 也只剩空或垃圾。
- 真实 7 条镜像线路本身好得很（LT eval 与 E 规则 env 实测 `fetchEx('cc.tianlai68.cfd/?m=list')` 20~28 卡；测速 731/2385/2058/1875/2009/2263/2146 ms）。

### 12.2 根因 A：发布页 = 微软 Sway（JS 应用），未渲染 HTML 里没有任何真线路
- `av.avav2.lol` 只有 3078B：`var targetUrl = "https://sway.cloud.microsoft/9fNLFiE39CvqVsBq/"`。
- 该 Sway 页裸 HTML 57KB：**0 个真镜像**（无 tianlai/cfd/shop/avav 字样），却有 **363 个 URL / 264 个 host**（其中含 100 个形似 `eus2-000.www.sway-edog.com`、`wus2.sway-cdn.com` 的「带数字 + .com」域名，其余为 `login.live.com`、`aka.ms` 等）。
- 旧 `MJG_L_parsePubUrls` 只挡了 `microsoft/sway/office.com/histats/cloudflare/w3.org/google/bing/youtube/twitter/facebook/t.me/github` 等少数关键词 → 在 E 上正则是把 Sway 页整个当候选源（E 无 webView 能力/能直接取到 Sway 文本）→ 65 个假域名全部入库 `sites`。LT 上因走别的分支（webView/取不到）没暴露，所以「LT 好、E 全 -1」。
- **修法（三层防御，缺一不可）**：
  1. `MJG_L_goodSite(u)`：根地址（`^https?://host/?$`）+ host 2~4 段、TLD 纯字母、**厂商黑名单**（microsoft/sway/office/live.com/live.net/aka.ms/docs.com/windows/azure/trafficmanager/cloudapp/gfx.ms/skype/bing/vimeo/soundcloud/sketchfab/onenote/pickit/schema.org/contentvalidation/google/…）+ **含数字才直通**、不含数字只认镜像常用廉价 TLD（cfd/shop/lol/lat/my/top/xyz/icu/sbs/cyou/bond/rest/quest/vip/club/site/online/store/fun/buzz/bar/life/world/live/ink/art/link/monster/wiki/work/today/wang/ltd）；排除发布页 `avav*.lol/lat/my`、排除主站家族（`mmo\d+.*` / `xn--*`）。
     - 实测：对真 Sway HTML → `parsePubUrls` 返回 **0**（加 `sway` 关键词前是 100，全是 sway-cdn/sway-int/sway-edog/sway.com）。
  2. `MJG_L_fetchPub`：解析结果始终与**内置 7 条**合并去重（`found + builtin`，去重按 host），Toast 写明「发布页解析有效 X 条 + 内置已知 Y 条」/「发布页未解析到有效线路…改用内置已知 7 条」。
  3. **自愈**：`MJG_L_cleanSites / MJG_L_sitesOf / MJG_L_healState`；`testAll`（测速）与 `fetchPub`/`switchSite` 一律先清洗 `st.sites`、清掉假 `pin` 键、清掉假 `base` 再写回；`MJG_L_baseFromState` / `MJG_base` / `MJG_BASE_EXPR` / `MJG_L_BASE_EXPR` / header 的 Referer / loginUi 的线路按钮 全部对 base/pin 做同一套 `validBase` 校验（假域名一律回退 `origin(sourceUrl)`）。`loginUi` 自包含一份同样过滤（不能假设 loginUrl 函数可用）。
  - 结果：E 端不修 state 也能立刻正常（面板显示内置 7 条/发现页回退源站）；用户点任意一次「测试延时/获取路线/切换」后 state 被洗白（实测 E：raw=65 → clean=7，pin 只剩 `{"":"…mmo200.shop"}`，`base=""`）。

### 12.3 根因 B（★本轮新坑）：**RSS sortUrl 输出里禁止出现 `&&`**（会被 sortSeparator 切断）
- 现象：修好上面之后，v2.3 第一次 WS 测 LT 反而 `列表大小:0`；日志里请求 URL 原样带着 `{{(function(s){…`，302 后变成 `…mmo200.shop/%7B%7B(function(s)%7B…`。
- 根因：`RssSourceExtensions.kt`
  ```kotlin
  private val sortSeparator = Regex("(?:&&|\\r?\\n)+")
  ```
  `parseRssSortUrls()` 把 sortUrl 脚本输出**按 `&&` 和换行切分**成「名称::URL」列表。新 `MJG_BASE_EXPR` 里写了 `hook=!!m&&h.length>5&&…` → 整行被 `&&` 切成 6 段；第一段 `全部::{{(function(s){…` 没有闭合 `}}` → AnalyzeUrl 的 `replaceKeyPageJs()` 只在 `contains("{{") && contains("}}")` 同时成立时才替换 → 不替换，请求就带着字面 `{{…` 发出去 → 0 卡。
- 对照：v2.2 旧表达式只有 `||`、没 `&&`，所以一直好好的。
- **修法（写 `{{}}` 内嵌表达式必须遵守的 4 条铁律）**：
  1. **不能出现 `&&`**（会被 RSS sortUrl 的 `sortSeparator` 当分隔符切断）—— 逻辑与改成嵌套 `if`；
  2. **不能出现连续 `}}`**（`innerRule("{{","}}")` 取第一个 `}}`）—— 嵌套块写成 `} }` 或提前 `if(!cond) x=false;`；
  3. **不要换行**（sortSeparator 也切 `\r?\n`）；
  4. **一个表达式返回 base 字符串、无副作用**（每次请求都重新求值；`{{page}}` 由 AnalyzeUrl 的 pagePattern 接着替换）。
- 附带：sortUrl 输出被 ACache（key=`md5(sourceUrl+sortUrl字段)`）缓存的是**脚本结果文本**（含表达式字符串本身）——改了 `MJG_BASE_EXPR` 文本要**再 bump 一次 sortUrl 字段末尾版本注释**（本轮 `//v=261227.2 → .3 → .4 → .5`）才能击穿旧缓存。

### 12.4 本轮新验证手法：临时 ruleArticles + `throw new Error('…')` 直接读 E 端 state
- 不方便起 HTTP 回传时，可把 E 源 `ruleArticles` 临时改成：
  ```js
  @js:
  (function () {
    var st = JSON.parse(String(source.getVariable() || '{}'));
    /* …清洗/统计… */
    source.setVariable(JSON.stringify(st));   // BaseSource.setVariable 在 LT/E 都有
    throw new Error('HEALOK ' + JSON.stringify(汇总));
  })()
  ```
  E WS debug 会收到 `com.script.ScriptException: Error: HEALOK …` 帧（`[5]`），一次 WS 既改 state 又能读到结果；**跑完必须用正式 JSON 重新 `/saveRssSources` 覆盖恢复 ruleArticles**（本轮 E 校验输出：`HEALOK raw=65 clean=7 base= pins={"":"https://xn--…mmo200.shop"}`）。
- 探测 `{{}}` 是否会被 AnalyzeUrl 正确求值：把 debug 书源 probe（`https://temp.hlw.test/`）的 jsLib 临时换成蜜橘 jsLib，MCP `eval_js`：
  `java.ajax('{{"http://127.0.0.1:18080/braces"}}')` → 沙盒起一个 127.0.0.1:18080 echo 服务，回 `pong` 即成功；再用 `MJG_BASE_EXPR.replace('return String(b).replace(/\\/+$/,"");','b="http://127.0.0.1:18080/long";return b;')` 拼进 `{{}}` 可测长表达式。**验完把 probe 的 jsLib 还原成 `function HLW_BASE(S){return 'https://wiki.ydpxqayt.cc'}`、header 置空**。

### 12.5 验证一览（v2.3 / 261227 晚）
- node 单测：`MJG_goodRoute / MJG_validBase / MJG_cleanSites / MJG_base / MJG_L_*`（cc.tianlai68.cfd=true；login.live.com/aka.ms/docs.com/api.office.net/:572/www.bingapis.com/schema.org/web.skype.com/avav2.lol/sway.cloud.microsoft=false；main）; 污染 state 清洗后 `sites` 过滤正确、空则回退内置 7 条；`switchSite` 保存的 state `sites` 已洗白。
- 真页：解析真 `pub.html`（3078B）→ 0；真 `sway.html`（57KB）→ 0；加 sway 前 100。
- 双端 LAN 保存回读：LT 0 diff；E 仅 `enableReadRecord`（已知差异），E 保留 `sourceName=蜜橘视频🔞` / `sourceGroup=🔞 福利,视频,R18`。
- e2e WS：LT 1123 `列表大小:28 + 列表页解析完成 + 内容页解析完成`；E 1126 同样 `28 + 两个解析完成`（v=261227.5 新缓存键）。
- E 污染 state 已用 §12.4 手法清成 `raw=65 → clean=7`，随后正式 JSON 覆盖 ruleArticles 再跑 E WS 通过（`28`）。
- 遗留：LT 上早先建过的调试 variant（`sourceUrl+?_mjt=v22`，sourceGroup=临时调试，已禁用）因「危险操作开关」关闭无法 LAN 删除 → 提示用户手动删；probe 书源已还原。
