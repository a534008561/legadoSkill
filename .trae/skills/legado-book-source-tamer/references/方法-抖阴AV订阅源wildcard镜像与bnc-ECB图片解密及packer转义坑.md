# 方法：抖阴AV 订阅源修复（wildcard 镜像线路 + .bnc AES-ECB 图片 + p.a.c.k.e.r 转义坑）

> 2027-01-02 修复「🌈抖阴AV   S」订阅源（主键 `https://dys18.com/`，LegadoTeam + Legado-E 双端）。
> 原源症状：整源请求全部 SSL reset（`dys18.com` 被阻断），旧 `www.jtupsta.cc` 副本域名已成停放页（标题 Latest @ Sites）；
> 列表/搜索/正文规则也随站点改版失效（吃瓜卡片选择器变更、封面解密 key 换代、播放器缺倍速/连播/线路/剧集）。
> 成品：`examples/抖阴AV_dys18.com_订阅源.json`（同一规则同时覆盖 E 版残留的 `https://www.jtupsta.cc/` 主键副本）。

---

## 1. 域名与发布页（dyw18.net）

- 发布页 `https://dyw18.net/` 是 Cloudflare 站，HTML 内嵌：
  - `var mainDomain = 'mevno.cc';`
  - `var backupDomain = 'gfwpbqds.cc';`
  - `words = 'abandon,ability,...'.split(',')`（305 个英文词）
  - 前端脚本随机取词拼 `word.mainDomain` / `word.backupDomain` 并 ping 探活。
- **实测结论**：`*.mevno.cc` 是通配子域，任意词前缀都可访问同一站（`abc.mevno.cc`/`apple.mevno.cc` 均 200）；
  **裸域 `mevno.cc` 不可用**（返回异常堆栈，robots 也不是站点的）。`*.gfwpbqds.cc` 当前不可用；
  `51shipin.cc`（页面静态 btnLink）是停放页。
- 实际可用旧镜像：`https://sdtkk.chumu.cc`、`https://gb5jr.w9tora.cc`（注释中还有 `miii1.feigu.cc` 不可用）。
- 主键保持 `https://dys18.com/` 不改（避免订阅库身份漂移），**所有请求 URL 用 `{{DY_base(source)}}` 内联 JS 取当前线路**：
  ```text
  吃瓜::{{DY_base(source)}}/melon/qb/latest/{{page}}
  ```
  `searchUrl` 返回 `DY_searchUrl(source,key,page)` 拼的绝对地址；`ruleContent` 从 `baseUrl` 取文章域保证同线路。
  线路存 `source.put('dyBase', url)`，发布页取线/测速/切换面板同理走 `DY_L_*` 函数（参考 91PORN 蓝本）。
  `{{}}` 在内联 JS 每次请求实时求值 → 绕开 `RssSourceExtensions.sortUrls()` 的 ACache 缓存，切线路即时生效。

## 2. 图片解密换代：.bnc = AES-128-ECB

站内图片（列表封面/吃瓜正文图）现为 `.bnc` 后缀，旧规则里的 CBC 解密会解成乱码：

| 后缀 | 算法 | key / iv | 填充 |
|---|---|---|---|
| `.bnc` | AES-128-ECB | key `525202f9149e061d`（16B ASCII） | NoPadding + PKCS7 去填充（末字节 1..16 且连续相同才剥） |
| 旧 `.jpeg`/`.jpg` | AES-128-CBC NoPadding | key `f5d965df75336270`，iv `97b60394abc2fbe1` | 无填充，JPEG 末尾可能带 0x00 尾巴需裁掉 |

- 证据：站点 `/static/web/js/plugins/crypto-worker.js?v=20261216a` 的 `i0 = {media_key, media_iv, bnc_key}`；
  `bnc_key = "53_50_53_50_48_50_102_57_49_52_57_101_48_54_49_100"` 解出 `525202f9149e061d`；
  `.bnc` 走 `decryptBnc`（ECB），其余走 `decryptLegacy`（CBC）；先用魔数判断是否明文图，明文直接返回。
- `coverDecodeJs` 必须**双算法 + 魔数兜底**（先判明文 JPEG/PNG/GIF/WEBP，再按后缀选算法，失败换另一算法，最后兜底返回原字节）。
- **★ 真机大坑：`typeof result.read === 'function'` 在 Java byte[] 上会直接抛 TypeError**
  （`Java 类 "[B" 没有名为 "read" 的公共实例字段或方法`），整个 `coverDecodeJs` 进 catch 被吞 → 封面恒空白。
  必须：
  ```js
  var isStream = false;
  try { if (result && typeof result.read === 'function') isStream = true; } catch (e) {}
  if (isStream) { /* InputStream 读到 byte[] */ }
  if (!enc) { try { if (result && typeof result.length === 'number') enc = result; } catch (e) {} }
  ```
  与既有文档《方法-proxy类接口path必须相对路径与SPA逆向API域.md》的坑同源，本轮再次实锤（LT/E 均需 try/catch）。
- 实测：真实 .bnc（502992B）解密 → 502986B JPEG（`ff d8 ff e0`）；真实 .jpeg（139024B）→ JPEG（`ff d8 ff e1`）。
- 吃瓜正文图在 WebView 内客户端解密：图床返回 `Access-Control-Allow-Origin: *`，`fetch(arrayBuffer)` + CryptoJS 可用；
  同样要按后缀分 ECB/CBC，并用 `IntersectionObserver` 懒加载（与播放器 hls.js 共用 `s4.zstatic.net` CDN，备用 cdnjs）。

## 3. p.a.c.k.e.r 解包：不能正则硬抠，必须走 JS eval 处理转义

站点详情页/播放接口返回 `eval(function(p,a,c,k,e,d){...}('...',62,N,'...'.split('|')))`：

- **坑**：用正则把 `p` 字符串抠出来替换 `k` 数组（常见纯字符串 unpacker）会**保留原始 `\\"` 转义**，
  解出的代码是 `document.write("<script src=\\"/av/detail-play?...")`（两个反斜杠+引号）→ `eval` 直接 SyntaxError。
  真机现象：`player0:no-src` / 解析内容为空兜底页。
- **正解**：执行站点原始 packer，让 JS 引擎处理字符串字面量转义：
  ```js
  var code = String(eval(scriptText.replace(/^\s*eval\s*/, '')));
  ```
  （去掉前导 `eval` 后表达式本身求值为解包后的 JS 字符串；不要用 `split('eval').join('')` 以免误伤 payload 中的 eval 字样。）
- 执行 `document.write(...)` 收集 HTML：
  ```js
  function capture(code) {
    var out = '';
    var fakeDoc = { write: function(h){ out += String(h); } };
    var document = fakeDoc; // 局部遮蔽全局 document
    eval(String(code));
    return out;
  }
  ```
  （用 `code.split('document').join('fakeDoc')` 替换也能跑，但命中字符串内 "document" 会破坏内容；局部遮蔽更稳。）
- 两级取址：详情页 packer → `src="/{av|video|melon}/detail-play?...&t=<floor(unix秒/1800)>"` →
  `java.ajax(完整URL)` 再返回 packer → 解出 `data-url` / `data-url-265` / `<source src>` → `/media/m3u8?ref=p2.<长token>`。
- `detail-play` 偶发空响应（首次一轮 `len=0`，重试即成功 1693B）→ 内容规则里对 `java.ajax` 做 2 次重试。

## 4. 列表 / 搜索结构（2026-12 改版后）

- 视频卡：仍 `.video-item`；时间在 `.ui-card-time`（旧 `.text-sm` 已消失）；标题 `img@alt`、封面 `img@data-src`、链接 `a[href*="/detail/"]`。
  日期从封面路径 `/YYYY-MM-DD/` 取。
- 吃瓜列表：`a.ui-gossip-card.checkNum`，标题 `.ui-gossip-title-text` / attr `title`，封面 `.ui-gossip-cover@data-src`，简介 `.ui-gossip-desc` + `.ui-gossip-date`。
  （旧选择器 `h2.post-item-title`/`.post-item-poster` 已失效 → 列表标题全空被丢弃。）
- 吃瓜搜索：`a.search-melon-card`（没有 `checkNum` 类！），标题/简介在 `.post-item-title` / `.post-item-desc`，封面 `.post-item-poster@data-src`。
- 搜索路径：`/av/search/{encodeURIComponent(key)}/{page}`、`/video/search/...`、`/melon/search/...`（query 形式 `?search=&page=` 会丢页码，必须 path 形式）。
  翻页用 `ruleNextPage = page`；分类 47 个入口沿用旧 sortUrl（吃瓜 11 + 精选 1 + 视频 23 + AV 12）。
- 搜索节流：未主动探测站点频率；在 `searchUrl` JS 里做**本地 6 秒最小间隔**（抛清晰 Error 文案）+ `concurrentRate: 2/1000`。

## 5. 播放器（自绘 HTML 模板存于 ruleContent）

- 统一处理三类详情：AV/Video（`.player-container` packer）/ 吃瓜（`<article>` 内 packer，可多集）。
- 数据对象 `{title, desc, origin, host, episodes:[{name,sources:[...]}], article, seasons:[]}` 注入静态 HTML 模板。
- 播放器功能：倍速按钮（1/1.25/1.5/2/2.5/3，最高 3x）、线路切换按钮+线路 chips（多线路时出现）、「连续播放」勾选框、
  季数区域（数据为空时隐藏）、剧集列表按钮、上一集/下一集、错误重试。
- **多线路生成**：实测同一 `/media/m3u8?ref=...` 路径在镜像域（`www.mevno.cc` / `sdtkk.chumu.cc`）同样 200，
  token 不绑域名 → ruleContent 把当前 origin 提首位，再补 `DY_lines(source)` + `DY_SNAP` 组成最多 4 个镜像线路；
  播放器线路按钮可实际切换（镜像挂掉时兜底）。
- 吃瓜 `<article>`：剥 script/style，把 `<img>` 换成 `.dy-img[data-src]` 占位；浏览器端懒加载解密（见 §2）。

## 6. 调试记录与复用技巧

- LT LAN 1122 / E LAN 1125 保存回读 28+ 字段 **0 diff**；WS 1123(LT) / 1126(E) `/rssSourceDebug` 默认入口
  列表 20 条 + 吃瓜正文 3 线路全绿；`eval_js` 跑当前源 jsLib+ruleContent 验证 AV/video/melon 三种详情（routes=3）。
- **WS 大消息分片**：内容页 HTML（~22KB）经 WS 推送可能拆成 opcode=0 continuation 帧；
  简易 Python 客户端只收 op=1 会偶发「有内容页解析完成但没有 HTML」假象 → 必须同时追加 opcode 0 片段
  （本轮 `mj_ws_now.py` 就复现此坑；加 `op==0` 后正常拿到 `var D = ...`）。
- **E 版 WS 日志**：`≡获取成功:` 打印的是 `rssSource.sourceUrl`（不是实际请求 URL），别误判为回退到旧主键；
  E 版 RSS 调试不推送正文结果（不打印 state=20），需要用「无 Exception + 完成日志」或 LT eval_js 验证。
- **eval_js 验证 ruleContent 的最快方式**：`java.ajax('http://192.168.10.3:1122/getRssSource?url=...')`
  读回源 JS（LAN 本地请求免 token）→ `eval(jsLib)` → `var result=java.ajax(详情URL); var baseUrl=...; eval(ruleContent)`，
  零依赖即可跑真机 Rhino。`loginUrl/loginUi @js` 也可用 fake source（`get/put` Map）同样验证（`DY_L_toast/DY_L_refresh` 可临时替换为收集函数，避免 `reLoginView` 挂起通道）。
- **★ LT 危险操作开关默认关**：`/deleteRssSources` 返回 HTTP 403「危险操作开关未开启（设置 → 其它设置 → 危险操作开关）」，
  `saveRssSources` 不受影响。本次调试建的临时源改名为「⚠️调试残留-可删 抖阴AV-1/2」并 `enabled=false`，需用户在 App 内手动删除
  （或让用户打开危险操作开关后再自动删）。以后尽量少建临时源，或直接复用同一临时 key。
- MCP 会话偶发 `Session not found`/`Tool shell not found` 为本环境瞬时故障，重试即可。

## 7. 验收清单（本次）

- 双端 LAN `/saveRssSources` → `/getRssSource` 回读 JSON 全字段 0 diff（LT `dys18.com`，E `dys18.com` + `jtupsta.cc`）。
- LT WS 1123 / E WS 1126：列表 20 条、吃瓜正文含 `var D` 且 3 条 m3u8 线路，零异常。
- eval_js 真机：AV/video/melon 三种详情各 `len≈20~23KB`、`routes=3`、`article` 正常。
- 封面解密：真实 .bnc/.jpeg 均出 JPEG 魔数；合成 PKCS7 样本也可解。
- 发布页面板（LT eval_js 模拟）：读取 `dyw18.net` → 解析 mainDomain/backupDomain/words → 7 条线路、测速写 ms 到按钮文字前、切换/搜索类型/检查 Toast 文案通过。
- 遗留：LT 两个临时测试源已禁用+改名「⚠️调试残留-可删 抖阴AV-1/2」，待用户手动删除（危险操作开关默认关闭，LAN 403）。


---

## 8. 后续故障：从发布页获取不到网址（第一次可以，后面又不行）

- **现象**：首次点「一键获取路线」成功，稍后再点提示「发布页读取失败」。
- **实测**：`dyw18.net` / `*.mevno.cc` 的 **HTTPS 请求会突然变得很慢（14~22s，甚至 >25s 超时）**；
  同一时刻 `http://dyw18.net/` 只要 1~2s 就返回同一份 27KB 页面（`mainDomain` 正常）。
  原先 `DY_L_getBody(..., 12000)` 12 秒超时 → 被当成失败；`java.connect` 默认异常不抛而是返回
  1967B 的 `java.io.InterruptedIOException: timeout` 堆栈串（`code()` 仍报 200），必须按 body 文本判失败。
- **修法**：
  1. 发布页/列表/检查超时统一放宽：`DY_L_getBody(pub, 45000)`，线路单条探活 25s；
  2. 发布页取线 **http 快路径优先**：输入 `https://dyw18.net/` 时先试 `http://dyw18.net/`（15s），失败再试原 https（45s）；
     面板提示「慢时可填 http://dyw18.net/」；
  3. 测速改并发：LT 用 `java.ajaxTestAll(urls, 25000, true)`（3 条线路并发一次 15.5s，死线返回 `callTime=-6` + SSL 堆栈 body），
     E 无此函数时依次降级 `ajaxTestAll(urls,timeout)` → `ajaxAll(urls,true)` → `ajaxAll(urls)` → 逐条 `connect`；
     `DY_L_probeResp` 统一判活（code 200~399 + body 含 User-agent/Disallow/Sitemap + 长度≤6000 + `callTime>0`）。
  4. 失败时 Toast 明确「超时或网络受限，已保留原线路；可稍后重试或换备用地址」。
- **教训**：这类站点/CDN 慢是波动性的（同一请求前一轮 1s、后一轮 20s+），固定短超时会把「网络抖动」误报成「规则/地址失效」；
  发布页这种低频按钮要按「最慢一次」设超时（45s），并保留上次 `dyLines` 不清空。
