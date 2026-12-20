# 方法 · 自建 SHA-256 PoW 土盾搜索自动过盾 + 双形态列表站订阅源（夜果短剧 chengrenduanju.net 实战）

> 实测时间：2026-12-20；LT（LegadoTeam，LAN 1122/WS 1123）与 legado-E（LAN 1125/WS 1126）双端落库回读 ALL MATCH，WS 全链路（列表+正文）与搜索 PoW 链路真机通过。
> 成品：`examples/夜果短剧_chengrenduanju.net_订阅源.json`（type=0 自绘播放器订阅源，文章=整部剧）。
> 关联：《方法-yutinglu主协议精确解密与Rhino-digestHex双坑》（digestHex 两参/ConsString）、《方法-Legado密码学能力全景与作用域差异》（作用域表）、《方法-视频站订阅源自绘hls播放器与线路面板》（播放器模板）、《方法-订阅源正文空与站点混淆形态漂移签名参数误删》（E 版正文日志显示源主键域、临时 sortUrl 变体验证法）、《方法-Typecho图集订阅源中文搜索双占位与E版字段差异》（无登录无发布页交付形态）。

---

## 1. 站点档案（2026-12-20 实测）

- 夜果短剧：静态化 HTML 站（Hugo 风格，资源带 `?v=4ce3c6d2` 内容哈希），Cloudflare 前置但**直连即过**（无需 cf_clearance）；无登录体系、无发布页/镜像入口（页脚只有 DMCA/2257 等法务页）。
- 内容：AI 短剧/漫剧/擦边三频道（`/section/duan-ju|man-ju|ca-bian`），题材标签 69 个分 6 组（`/tags` 索引页带计数），`/videos` 全站字母索引，`/fresh` 随机更新流。
- 关键接口形态：
  - 搜索：`/search?query=K`（第 1 页）、`/search/page/N?query=K`（N≥2，**page/1 形态同样有效**，可写统一模板 `{{page}}`）——**唯一被 PoW 土盾强制拦截的路径**（挑战页 `var WHY="search"`）。
  - 列表页分页：`/section/x/page/N`、`/tags/x/page/N`、`/fresh/page/N`、`/videos/page/N` 全部 200；越界页 404（标题「页面不存在」、0 卡片）→ Legado 自然停页。
  - 排序变体：`/section/x/newest`（最新），同样支持 `/newest/page/N`。
  - 详情（播放）页：`/videos/<slug>`，全集数据内联在 `<ol class="epl" data-ag3-episodes>` 的 `<li>` data 属性里（data-episode/data-mp4/data-hls/data-duration/data-poster/data-title…），**服务端不依赖 `?ep=N`**（带不带该参数返回同一页面，`?ep=N` 只被站点前端 JS 消费）。
  - 视频直链：`/get_file_php/st/<不透明token>.mp4` 与 `.m3u8`，**无需 Referer**（裸 UA 即 200，mp4 首 32 字节 ftypisom）。

## 2. ★搜索 PoW 土盾全貌与自动求解（本次核心新知）

### 2.1 挑战页结构

`GET /search?...` 返回 200 + 9.6KB 挑战页（非 403/302！），特征：

```js
var TOKEN="2.<时间戳>.<随机串>.<64hex>";   // 长约 103 字符
var DIFF=4;                                 // 需要前缀 0 的十六进制位数
var WHY="search";                           // 强制原因（""=全站切换），用于日志回传
// 求解：SHA256(TOKEN + ':' + nonce) 十六进制前缀 === '0'.repeat(DIFF)
// 验证：GET /__ab/verify?t=<enc(TOKEN)>&n=<nonce>&r=<enc(原路径+query)>&ms=<耗时ms>&w=<WHY>&x=1
//       成功 → HTTP 204 + Set-Cookie: __ab=<签发秒>.<hmac>（★约 15 分钟有效）
// 失败/过期 → 重新下发挑战页；2 分钟内第 3 次失败 → 显示「无法完成浏览器验证」提示页
```

### 2.2 Rhino 求解：必须用原生 digestHex，不要手写 JS SHA-256

- 纯 JS SHA-256 跑 DIFF=4（期望 ~65K 次哈希）：QuickJS 里 >10s 直接超时，Rhino 真机只会更慢。**正确姿势是 `java.digestHex(msg,'SHA-256')` 原生哈希**：真机实测 PoW 循环+verify+重取全链路仅 ~2.7s（WS 时间戳 00:00.668→00:03.399）。
- 两个签名坑（见 yutinglu 文档）：①`digestHex(data, algorithm)` **必须两参**；②消息串要 `[token, ':', String(nonce)].join('')` **拍平**（Rhino `+` 拼接产生 ConsString，会抛「找不到方法 digestHex(ConsString)」）。
- 作用域：`java.digestHex` 在**规则上下文**可用、jsLib 内不可用（见密码学全景文档作用域表）→ **PoW 循环必须写在 ruleArticles/ruleContent 的 @js: 里，jsLib 只放纯函数**（挑战参数提取、解析器、模板）。

### 2.3 规则层接线（ruleArticles 通用形态，可整体复用）

```js
// ① 识别挑战页：html.indexOf('/__ab/verify')>=0 && /var\s+TOKEN\s*=\s*"/.test(html)
// ② 从 result 提取 TOKEN/DIFF/WHY；r 从 baseUrl 取（ruleArticles 里 baseUrl=已展开的真实请求 URL，
//    含真实页码与 query；strip 掉 scheme://host 即 path+query）
// ③ PoW 循环 → 拼验证 URL：
//    host + '/__ab/verify?t=' + encodeURIComponent(token) + '&n=' + nonce +
//    '&r=' + encodeURIComponent(pathWithQuery) + '&ms=900&w=' + why + '&x=1'
//    ★ r 必须 encodeURIComponent(path)（path 里的 query 本身已编码 → 整体双重编码，与浏览器行为一致）
// ④ java.ajax(验证URL) —— 204，Set-Cookie 由 Legado CookieStore 自动持久化（enabledCookieJar:true）
// ⑤ java.ajax(host + path) 重取真实列表页；仍为挑战页则放弃（返回空，不无限重试）
```

- **不需要手动带 Referer**（Python/真机均裸 UA 通过）；不需要处理 204 的 body。
- 挑战与过盾**只发生在 search**：列表/详情/图片全站不触发；但建议把同一段 ensurePass 防御性复制进 ruleContent（站点将来把 WHY 置空全站扩盾时不断链），空挑战页时它是一次 `indexOf` 判断的零成本短路。
- 搜索频率风险：站点对 search 有专门土盾，说明站方盯这条路径；订阅源一次搜索只产生 1+2 个请求（挑战+verify+重取），`__ab` 15 分钟内复用直接 0 额外请求。**不要在规则里预探测搜索频率**。

## 3. ★双形态列表页与污染防御

| 页面 | 形态 | 每页条数 |
|---|---|---|
| `/`、`/fresh/page/N`、`/search/page/N?query=` | `<li class="sc">` 卡片网格 | 首页 204、其余 48 |
| `/section/x[/newest]/page/N`、`/tags/x/page/N` | 卡片网格 | 48 |
| `/videos` 与 `/videos/page/N`（全部） | `<ul class="tlist">` **字母索引**（`<a><span class="sn">名</span><i>N 集</i></a>`） | 60 |

三个坑：

1. **卡片页（section/tags）底部也带一份全站 60 条 tlist 索引**（同 /videos 的索引），解析时若「卡片+tlist 都收」会把其它频道的剧混进当前分类。判据：**有卡片只收卡片，没卡片才收 tlist**（`CRDJ_parseList` 优先级）。
2. **站点自身有重复卡片**：同一 `href` 不同封面（img134990/134991/134992），页面上靠 `<ul class="grid" data-dedup>` 的 JS 去重，**规则层必须按链接去重**，否则 Legado 列表出现同名重复文章（实测 WS：LT /fresh/page/1 原始 48 卡 → 解析 47 条，正是去了 1 张重复卡）。
3. `/videos` 主页也是 tlist 索引（不是卡片网格），且 `/videos/page/1` 与 `/search/page/1` 行为不同——搜索的 `page/1` 有效，`/videos` 的分页全部是索引页形态。用 `ruleNextPage="PAGE"`（魔法值，nextUrl=保留 `{{page}}` 的原模板、页码+1）+ 统一模板 URL 是最省心的分页方案；末页 404 → 0 条 → 自然停，**不要自造页码上限**。

## 4. 播放页与文章粒度设计

- **文章 = 整部剧**（link=`/videos/<slug>`，不带 `?ep=`）：`?ep=N` 服务端无差异，全集内联在详情页里，播放器内切换集数零请求。若把每集拆成独立文章，列表会被同一部剧刷屏（一部剧 9~40 集）。
- `<ol class="epl">` 的 `<li>` **DOM 顺序是乱的**（实测 1,4,2,5,6,9,3,8,7——按站点内部 key 排），必须按 `data-episode` 数值排序后再进播放器。
- 集元数据齐全：data-mp4（唯一可用流）、data-hls、data-duration（秒）、data-poster（竖版封面 webp）、data-title。
- **HLS 假可用判定（重要反例）**：master 清单任意后缀都返回同一份 master（`/get_file_php/st/<token>.m3u8`、`.m3u8?alt=1`、甚至 `.mp4?alt=1` 都返回 m3u8 文本——`alt` 通道参数只影响扩展名回显），而按 RFC3986 解析相对条目 `index-v1-a1.m3u8` 得到的媒体清单 404。⇒ **站点端 HLS 实际不可用，别把 data-hls 做成路线**，否则用户切过去必黑屏。判活方法：curl master → 拼相对条目 URL → 看是否 #EXT-X-STREAM-INF 循环/404。本源路线行只留「MP4 · 直连」单按钮+点击重载，并在注释里写明裁剪原因。
- 直链无 Referer 要求 + mp4 H.264/AAC（avc1.64001e,mp4a.40.2），WebView `<video>` 直连即可，无需 hls.js（模板零外部依赖）。

## 5. 自绘播放器模板要点（type=0，正文永久缓存的补偿）

沿用「模板 base64 存 jsLib、ruleContent 注入 `var D = {...}`」模式，本次实现：

- 倍速 1.0/1.25/1.5/2.0/2.5/**3.0**（上限按需求 3x），localStorage 记忆；连播勾选框（记忆，默认开）+ 三分支 ended（最后一集提示即停 / 连播开自动切下集 / 连播关仅提示）；剧集网格按 data-episode 排序、当前集高亮。
- **断点续播**：`crdj_pos_<title>#<n>` 每 4s 存 currentTime，换集/重开恢复；**上次集定位**：`crdj_last_<title>` 记录最后观看集，重开文章直接落位。
- **直链自愈**（正文缓存的补偿）：video `error` → 同源 XHR 重取当前文章页（`location.href` 即文章 URL，loadDataWithBaseURL 的 baseURL，无 CORS 问题）→ 按 `data-episode="N"` 抠最新 data-mp4 → 重挂载；每集限 1 次，失败则提示下拉刷新。
- 注入数据 `JSON.stringify(data).split('</').join('<\\/')` 防 `</script>` 提前闭合（X15 同款，QuickJS 断言 roundtrip 通过）。

## 6. 无登录、无发布页的交付形态

站点无登录体系、无发布页/镜像 → `loginUrl`/`loginUi` **整字段不写**（不为凑需求造面板），「无需登录、未发现发布页」写进 `sourceComment`。播放路线只有一条也照实写单按钮+说明，不伪造第二路线。

## 7. 验证闭环（本次全绿）

1. **本地**：真实 HTML 夹具 + QuickJS 微夹具断言（卡片/索引/详情解析、去重、挑战参数提取、PoW 循环 mock、注入转义 roundtrip、b64 UTF-8）。
2. **保存**：LAN `POST /saveRssSources`（body=数组）双端 200；`GET /getRssSource?url=` 回读 **逐字段 ALL MATCH**（LT 31 键 / E 30 键，键数差异为 E 版实体少一字段，属预期）。
3. **WS 列表+正文**（1123/1126，首帧 `{"tag":"<sourceUrl>"}`）：列表 47/48 条、标题/meta/封面/链接全对、`ruleNextPage` 回显 PAGE 模板、正文输出完整播放器 HTML（title/集数/绝对 mp4 与站点副信息一致）。
4. **搜索 PoW 链路真机**：临时保存「搜盾测试变体」（sortUrl 第一项=固定关键词搜索 URL）→ WS 调试走该 URL → WS 时间戳 0.7s→3.4s 即 PoW+verify+重取耗时，列表 18 条真实结果 → **验完重存正式版并回读确认**（临时变体法见 91porna 文档）。
5. E 版正文调试行 `≡获取成功:https://chengrenduanju.net` 显示源主键而非文章 URL，是 **E 版已知日志差异**（E 仍旧 getContentAwait 结构写死源主键；见 91porna 文档）——判据看 `└获取文章链接` 与正文 D 数据。

## 8. 复用要点清单

- 搜索页返回 **200+挑战页**（不是 403）的自建盾站：先 `indexOf('/__ab/verify')` 判形态再谈解析。
- `java.digestHex` 是 Rhino 里唯一可用的哈希通道（纯 JS SHA-256 在 65K 量级必超时）；两参 + join 拍平。
- 站点「页面 JS 去重」不等于数据干净：规则层永远按链接去重。
- 同站多形态列表（卡片/索引）按「卡片优先」分级解析；卡片页里的全站索引是污染源。
- master 清单 catch-all 回显 ≠ HLS 可用；媒体清单 404 即裁剪路线。
- `?ep=N` 类参数如果服务端无差异，文章粒度取「整部剧」而不是「每集」。
- 搜盾类站点：一次搜索=挑战+verify+重取 3 个请求，cookie 时效内 0 请求；`ruleNextPage="PAGE"` + 统一 `page/N` 模板最稳。

---

*本文依据 2026-12-20 双端 LAN/WS 真机实测与本地 QuickJS 单测沉淀；站点 `var WHY="search"` 说明站方把土盾当作搜索专用风控，未来扩盾（WHY=""）时本源 ruleContent 已带同款防御。*

---

## 9. 姊妹站实测：追更社 aichengrenduanju.net（261220）——盾范围漂移 + 聚合剧动态多线路

> 成品：`examples/追更社_aichengrenduanju.net_订阅源.json`（同引擎克隆改造，前缀 CRDJ_→ZGS_）。
> 双端 LAN 1122/1125 保存回读 ALL MATCH（LT 31 键 / E 30 键），WS 1123/1126 列表+正文全链路通过，LT/E 搜盾真机验证通过。

### 9.1 站点档案（同 ag3 引擎的姊妹站）

- 站名「追更社 - 成人 AI 短剧、漫剧在线观看」；三频道 / `/videos` 字母索引 / `/tags` 69 标签 6 组与夜果完全同构。
- ★**同引擎不等于同数据**：`重生` 的 slug 是 `zhong-sheng`（夜果为 `chong-sheng`）——发现入口必须从站点 `/tags` 页实时提取，**不要克隆姊妹站的 sortUrl**。
- 首页无分页导航条，但 `/page/N` 归档流有效（204 卡/页）⇒ sortUrl 加「最新发布」入口。
- 卡片页**不带**全站 tlist 尾巴（与夜果不同）；解析仍按「有卡片只收卡片，没卡片才收 tlist」优先级，天然兼容两种形态。
- 列表封面两种形态并存：稳定路径 `/upload/imgN_0.webp` 与 token 路径 `/get_file_php/st/*.jpg`，都免 Referer；★**图片路径不受盾门槛**（无 `__ab` cookie 也能拿，cookie 过期时列表封面照常显示）。
- 详情页 li 属性比夜果多 `data-vtt`（sprite 缩略图预览轨，非文字字幕）与 `data-sprite`，本期未启用。

### 9.2 ★盾范围漂移：search-only → 全站（WHY "search" → ""）

- 同一天实测漂移：03:30 全站无盾直连 → 04:05 任意路径（含 /、/contact、/page/1、/section/*）全部 200+挑战页（WHY=""）→ 04:11 真机列表又无挑战（LT/E 均 0.1~0.2s 内解析完，未触发 PoW）。
- 判据不变：`/__ab/verify` + `var TOKEN=`（**WHY 可为 "search" 或 ""**，空=全站切换）；DIFF=4。
- **结论：同族站盾范围是运行时状态，规则必须在 ruleArticles 与 ruleContent 两端都带 ensurePass**（本方法 v1.0 已如此，直接继承，扩盾不断链）。
- `__ab` cookie 本次实测 **Path=/ Max-Age=43200（12 小时）**，比夜果的 15 分钟长得多；`r=` 参数接受**任意 path+query**（分类页过盾实测通过，非仅 /search）。

### 9.3 ★聚合剧双形态剧集与动态多线路（本次最大新知）

- **同一 `/videos/<slug>` 在两次请求间可返回不同变体**：金麟无 cookie 时返回「2048原创巨作 - 金麟岂是池中物」36 集全 hj 源；带 cookie 时返回「金麟岂是池中物」hj 32 + hg 36 共 68 个 li。⇒ 正文缓存后站点数据变化属正常，播放器自愈兜底。
- epl 列表混入多个**源族**（`data-key` 前缀 /hj、/hg、/jp、/ah…），**同集号出现两条镜像 mp4（实测时长 201s vs 202s，同内容不同源）**。
- 解法（parseDetail v2）：按 data-key 前缀把 epl 分组成 `routes[]`（线路内按集号+key 去重、集号排序）；单源=1 条线路标「MP4 · 直连」，多源=「线路一 · 32集 / 线路二 · 36集」式标签。
- 播放器对应升级（模板 base64 内）：
  - 动态路线按钮 + 每剧线路选择记忆（`zgs_rt_<title>`）；
  - 切线路就近集号映射（本线路无该集号时落到 ≤n 的最近集）；
  - **跨线路自动连播**：本线路播完 `nextAcrossRoutes` 自动到其它线路找 n+1（无精确 n+1 则取最小的 >n 集）并 Toast 说明；
  - **heal 按当前线路 fam 过滤**：重取页面后同集号可能匹配两条源，必须用 `data-key` 前缀锁定当前线路的 mp4，防修错源。
- 抽样 12 部频道剧全为单源（hg/hj/jp 单族）；聚合双源剧在 /videos 索引里出现。⇒ 多线路支持是「如有才渲染」，单源剧 UI 不劣化（与夜果完全一致的「MP4 · 直连」形态）。

### 9.4 交付与验证

- 无登录、无发布页（contact 页带 cookie 复核过）→ `loginUrl`/`loginUi` 整字段不写。
- 双端保存回读 ALL MATCH；WS 列表（131/133 条、ruleNextPage 回显 PAGE 模板）+ 正文（播放器 HTML 输出）全链路通过；E 版正文 `≡获取成功` 显示源主键为已知日志差异（见 91porna 文档）。
- 搜盾真机验证（临时 sortUrl 变体法）：LT 获取列表 0.5→2.7s（PoW+verify+重取）、E 06.07→07.46s（1.4s），列表均为 2 条（48 卡去重后金麟）→ 验完恢复正式版并回读。

### 9.5 ★订阅源保存通道结论（新，与书源不同）

- **MCP `save_source` 只认书源**：校验的是 `bookSourceUrl`/`bookSourceName`（传订阅源的 `sourceUrl`/`sourceName` 报「源名称和 URL 不能为空」）；整体传对象报 Gson `Expected BEGIN_OBJECT but was STRING`。⇒ **订阅源（rssSource）只能走 LAN `POST /saveRssSources`（body=数组）**，MCP 只能用于书源。
- LAN `GET /getRssSource?url=` 回读带 **`{"data":{...}}` 包裹层**（261220 实测，LT/E 同）⇒ 比对前必须解包 `data`，否则 31 键全部误判 diff。
- LT 回读比 E 多运行时字段 `enableReadRecord`（31 键 vs 30 键差异的又一实例，属预期）。
