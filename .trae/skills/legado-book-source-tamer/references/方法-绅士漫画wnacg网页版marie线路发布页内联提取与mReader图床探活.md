# 方法：绅士漫画(wnacg)网页版 —— marie 线路整理 / 发布页内联 url 提取 / mReader verify 图床
> 2026-12-22 实战提炼。参考开源项目 `ComicSparks/marie`（Flutter 漫画客户端，核心在私有仓库 marie-core）的镜像线路表，
> 为 wnacg 移动网页版（MeiuPic 模板）做纯网页书源：`绅士漫画·网页版`，bookSourceType=2（图片），默认 `https://www.wnadult.shop`。
> 双端交付：LT(LegadoTeam) 1122/1123 有 MCP；E(legado-E) 1125/1126 无 MCP，大源走 LAN `/saveBookSource` 保存 + 单源 `/getBookSource?url=...` 回读。
> 与旧文《方法-合集章节分页与同名分页器甄别》互补：那篇是 APP/旧合集分页；本篇是 **网页版 HTML + mReader 正文 + 发布页线路面板**。

## 一、站点/项目定位（先分清 APP API 与网页版）
- marie 默认 API host `https://edge2.crestmetric.com`，hostMap 8 条：`www.cloudwn.shop`、`www.wnmanga.shop`、`www.wnacg.buzz`、`www.wnacg.site`、`www.wnacg05.cc`、`www.wn01.cfd`、`www.wn01.shop`、`www.wn07.ru`。
- 本次做的是**网页版**（HTML/MeiuPic 移动模板），不是 APP API；marie 的镜像表只当线路池参考。
- 网页版路径：
  - 首页/列表：`ul.col_3_2 > li` 或 `ul#classify_container > li`，封面 `a.ImgA img`、标题 `a.txtA`（搜索页标题在 `a.ImgA span`）、`span.info`。
  - 列表模板：`/albums-index-page-{{page}}.html`、`/albums-index-page-{{page}}-cate-{id}.html`、`/albums-index-cate-{id}.html`。
  - 排行：`/albums-favorite_ranking-page-{{page}}-type-{day|week|month|year}[-cate-{id}].html`，容器 `#topImgCon .itemBox`。
  - 搜索：`/search/index.php?q=<urlenc>&m=&syn=yes&f=_all&s=create_time_DESC&p=<page>`（游客可用；`/q/?q=` 会跳 `/search/?q=`）。
  - 详情：`/photos-index-aid-{aid}.html`：`#comicName`、`#Cover img`、`.Introduct_Sub a.introName`、`.Introduct_Sub a.pd[href*="/albums-index-cate-"]`、`.dv-desc-text`、`.txtItme .date`（如 `29P · 收藏 61`/`4 話 · 收藏 63`）、`.dv-tags a.dv-tag`、`.dv-ch-cnt`、`.dv-ch-more[data-total]`。
  - 正文：`/photos-item-aid-{cid}.html`。

## 二、★★线路真机实测：marie 线路不能照抄全用
App 内真机实测（LT `eval_js` + `java.ajax`，勿用沙盒网络下结论）：
| host | 结果 |
|---|---|
| `www.wnadult.shop` | 首页/详情/正文稳定 ~450-520ms |
| `www.cloudwn.shop` | 首页正常，但详情页曾 60s 超时（`java.ajax` 默认超时）；后仍保留在池中 |
| `www.wnacg.buzz` | 返回 62ms/978B `/idss/...` JS 挑战页，**不是正常站**，logo 探测也不是 PNG |
| `www.wnbooks.shop` / `www.wndoujin.shop` / `www.wnacghub.shop` / `www.wnmanga.shop` / `www.wnacg05.cc` / `www.wn01.cfd` / `www.wn01.shop` / `www.wn07.ru` | 真机曾 SSLHandshakeException / SocketTimeout |
| 图床 `img1~img5.wnimg2.cfd` | 同路径+verify 换 host 均可取图；img3 曾 SSL 握手失败；img1 最快 |

结论：
- 默认线路必须用真机验证可用的 `https://www.wnadult.shop`，`cloudwn.shop` 留第二（首页能开）。
- 其他线路放池里靠「测试延时」自动淘汰；不要因 marie 列出就当真可用。
- 不使用全局 `concurrentRate`（会拖慢图片批量加载），`source_lint.py` 仅提示 G6 可接受；搜索侧单独做节流（见 §四）。

## 三、★★发布页：短链跳转 + DNS 污染 + `#siteList` 空（只能正则抠内联 url）
1. 站点页脚“發佈頁”= `https://wnacg01.link/`，实际 302 到 `https://wnacglink.com/`。
2. 真机网络 `.com` 解析到假 IPv6 `2a03:2880:...`（Facebook 段）→ 超时；`https://wnacglink.net/` 可直连且 58KB 含配置。
   - 静态注释和默认输入框写 `.net`，同时保留 `.link/.com` 作候选。
3. 发布页 `#siteList` 在原始 HTML 中是**空的**（JS 渲染），Jsoup `#siteList .site-row` 选不中任何东西。
   - 原始 HTML 内嵌两段配置：JSON `"sites":[...]` 和 JS `sites:[{ url: '...' }]`。
   - 提取正则：`/(?:["']?url["']?)\s*:\s*["'](https?:\/\/[^"']+)["']/g` → 实测 8 条最新线路：
     `wnbooks.shop`、`wndoujin.shop`、`wnacghub.shop`、`wnadult.shop`、`cloudwn.shop`、`wnmanga.shop`、`wnacg.buzz`、`wnacg.site`。
   - 过滤 `wnacg.link/wnacglink`、`yeyuai/kestrelsync/cloudflare/t.me/github/gmail`，并要求包含 `wn` 或 `cloud`。
   - 合并内置备用（marie 4 条余量等）去重后上限 12 条 → 保存变量 `wnPool`，清空 `wnMs`。
4. 真机 `eval_js` 验证：`WN_fetchPub(jv)` 从 `https://wnacglink.net/` 成功解析 8 条并合并 12 条（~0.8s）。

## 四、搜索：游客可用 + 内置 2.2s 节流（不主动探测站方限频）
- `searchUrl` 用 `@js:wnSearchUrl(java, source, key, page)`：
  - 读/写 `wnSearchTs`（毫秒时间戳），两次搜索间隔 <2200ms 时 `Thread.sleep` 补足；避免用户连点/调试刷搜索。
  - 返回 `base + '/search/index.php?q=' + encodeURIComponent(key) + '&m=&syn=yes&f=_all&s=create_time_DESC&p=' + page`。
- `ruleSearch.bookList` / `ruleExplore.bookList` 共用 `wnRuleList()`：Jsoup 解析三种列表模板（首页 `ul.col_3_2 li`、分类 `ul#classify_container li`、排行 `#topImgCon .itemBox`），返回 JSON 字符串（在 `ruleSearch` 里再以 `$.name` 等 JSONPath 取）。
  - ⚠️ 返回给 Legado 的列表必须是 Java `ArrayList`（或它能识别的数组 JSON 字符串）；实测 JSON 字符串在 LT/E 均能识别，list 大小 24/20 正常。
- 搜索页作者取标题前缀 `[作者]`（详情页作者另取 `.Introduct_Sub a.introName`），故结果里作者可能显示前缀名，属正常差异。
- `checkKeyWord` 设成站内确有结果的词（本次 `吉本`），`check_source` 才不会被空结果误判。
- 用户明确要求不要探测搜索频率：实测仅做少量单次搜索，不批量连打。

## 五、详情/目录：合集章节 API 分页 + 单篇 404 判定
- 详情 `init` 一次抓页面并写入 `name/author/kind/intro/coverUrl/wordCount/lastChapter/tocUrl`（返回 JSON 字符串，各字段 `$.xxx`）；`book.bookUrl` 设为 `tocUrl`（= 详情页 URL）。
- 封面 URL 兼容 `////t4...` 多斜杠：先 `replace(/^\/{2,}/,'//')` 再补 `https:`（曾出现 `https:////t4...` 坏链）。
- 字数/话数从 `.txtItme .date` 或 `.dv-ch-cnt` 提取时，正则**必须带单位**（`P/張/张/話/话`），否则会把日期年份当图片数。
- 合集目录接口（游客可用）：
  `/?ctl=photos&act=chapters&sid={aid}&page=1&order=asc`
  返回 JSON：`{code:0,list:[{id,idx,name,...}],total,page,ended}`，每页默认 12 话 → 循环 page 直到 `ended`/短页。
  单篇本返回 `{"code":404,"msg":"not found"}` → 回退为单章 `全一話` → `/photos-item-aid-{aid}.html`。
- API 失败时从 HTML `.Drama li a` / `.sr_compact a` 兜底。

## 六、★★正文 mReader + verify 签名图床：尾逗号 JSON 与按 verify 桶探活
- `/photos-item-aid-{cid}.html` 返回 JS 包裹：`mReader.initData({..., page_url:[...]})`。
- **不是合法 JSON**：数组有尾逗号 `"],]` → 提取 `{...}` 平衡括号后 `replace(/,\s*([\]}])/g,'$1')` 再 `JSON.parse`。
- URL 归一化：`//...` 补 `https:`；`http://` 升 `https:`；首部多斜杠折叠。
- 图床 host：`img1..img5.wnimg2.cfd`；同一路径和 `verify=1797897600-...` 换 host 可访问（无 Referer 要求）。
- 选线必须探**真实图片资源路径**（取第二张图 path，避免根路径误判），先 https 候选 `img1,img2,img4,oh,img5,img3` 再 http；`Packages.java.net.URL.openConnection()` 设 `connectTimeout/readTimeout=1800`，判 `code==200 && contentLength>0 && 耗时<2600ms`。
- 旧探针 3500ms 超时且按页根路径探，导致首次 18s 全失败回落 img5；改短超时 + 真路径后，首桶 ~0.1-0.6s 选到 img1。
- 缓存键 `wnImgH` = `host|verifyBucket|s/h`（只缓存选中的 host 与协议；verifyBucket 取 URL 的 `verify=` 前 10 位时间戳）；同一 verify 桶只探一次。
- 输出每张图一行 `<img src="...">`，`imageStyle: "FULL"`（图片书源）。

## 七、登录/线路面板：V1 静态 20 行 + 双键空间镜像 + 输入框按 name 存值
- 站点游客即可搜索/阅读/看目录，无需登录；但仍按要求写登录 UI（用于线路管理 + 状态检查）。
- `loginUi` V1 静态 JSON 数组（20 行）：发布页输入框（`name:"发布页"`、default `https://wnacglink.net/`）、获取发布页线路、测试延时、检查登录状态、当前线路、线路标题、网站1..12（2 列按钮）、恢复默认、使用说明。
- `loginUrl` 顶层必须有 `function login(){return 'ok';}`，否则点 ✓ 报 `Function login not implements!!!`。
- 环境纪律（E 版源码实锤）：
  - 按钮 action 环境：`java`=SourceLoginJsExtensions（有 `ajax/toast/longToast/get/put/reLoginView`），**`loginUrl` 环境不加载 jsLib**（面板函数不要调 `wnd_*`）。
  - `viewName` 环境：有 `source`（无 `java`）→ 一律用 `source.get/ getVariable`。
  - 刷新面板：`jv.reLoginView(false)` 才整表重建（先 false，异常再降级无参/true）。
- **输入框值读取坑**（本次修）：`type:"text"` 的值按 `name` 作为 key 存；action 环境要 `jv.get('发布页')` 或 `source.getLoginInfoMap().get('发布页')`，**不能只读 `result`**（`result` 不一定含输入框；名称必须与 `name` 完全一致）。
  - 补丁：`WN_rv()` 依次尝试 `result.get/result[k]` → `jv.get('发布页')` → `source.getLoginInfoMap().get('发布页')` → `source.get('发布页')`。
- **键空间镜像**（LT/E 都稳）：规则层用 `source.get/put`（jsLib `wnd_get/wnd_put` 读写双端），面板按钮环境用 `java.get/put`；实测 LT `java.put` 与 `source.get` 同变量空间，E 不能假设完全同源，所以面板函数 `WN_kvGet/WN_kvPut` 对 `jv`、`source`、`source.getVariable/setVariable` 三路镜像。
- 按钮 `viewName` 标签格式（满足“延迟 ms 在网址前”）：
  - `WN_siteLabel(i)`：`● ` 当前前缀 + `333ms ` / `超时 ` / `未测 ` + host；
  - `WN_curLabel()`：`当前线路：www.wnadult.shop`；`WN_poolTitle()`：`发布页线路（共 12 条，点击切换；数字为延时ms）`。
- 测速 `WN_testAll` 用 `jv.ajax(u + '/themes/mo/images/logo.png', 4000)`，判 `len>3000 && 含 PNG && 不含 Exception/<!DOCTYPE/<html`，ms 写入 `wnMs`（超时 -1），Toast 阶段①→②逐条→③汇总。
- `WN_checkLogin` 取当前线路首页（10s），判含 `紳士`/`searchForm` 为可用；`/users-logout`/`退出登` 判已登录，`users-login` 判游客（本站游客即可）→ longToast 输出 `✓ 当前线路可用 523ms / 登记线路 / 登录状态`。
- 真机 `eval_js` 验证（`eval(String(source.getLoginUrl()))` 后传 mock jv 包裹真 `java`）：
  - fetchPub：解析 8 条合并 12 条，Toast 3 段；
  - testAll（3 条）：`{"0":333,"1":1176,"2":-1}`，按钮文本 `● 333ms www.wnadult.shop` / `1176ms www.cloudwn.shop` / `超时 www.wnmanga.shop`；
  - switchSite(1) → `wnHost=cloudwn.shop`，当前按钮前缀 `●` 转移；checkLogin → `✓ 当前线路可用 523ms / 游客`；
  - resetDefault → 12 条备用池、`wnMs={}`。

## 八、Legado-E 版 WS 1126 调试注意
- E 版无 MCP/eval_js，用 WS 1126 `/bookSourceDebug`，首帧 `{"tag":"https://www.wnadult.shop","key":"..."}`；key 支持关键词 / URL(详情) / `::URL`(发现) / `++URL`(目录) / `--URL`(正文)。
- 真机验证：`--photos-index-aid-416399.html` 正文 img1 输出；`++...` 目录 4 章；详情字段正常；`::albums-index-page-1-cate-5.html` 发现 20 本。
- **诊断坑（本次）**：自写 `wsdebug.debug()` 过滤起始标记只认“开始搜索关键字/开始访问发现页”，对 `--URL` 的起始行是“开始访问正文页” → 过滤掉全部 → 返回空（误以为 E WS 挂了）。必须按 key 类型放宽起始标记，或先打印原始消息。
- E 版 WS 1126 不需要子协议/token；LT 1123 `/rssSourceDebug` 需 `legado, legado.token.<base64url(token)去padding>`。

## 九、验证闭环（本次结果）
| 项 | LT (1122/MCP) | E (1125/WS1126) |
|---|---|---|
| 保存+回读 | `/saveBookSource` + `/getBookSource?url=`，26 字段 ALL MATCH | 同左，26 字段 ALL MATCH |
| `check_source` | 1/1 通过 | 无 MCP，用 WS |
| 搜索“吉本” | 24 本 → 详情 → 目录 1 章 → 正文 29 图（img1） | 未单独重复打搜索（列表解析用发现页验证，避免高频搜索） |
| 合集 4 话 | 详情/目录 4 章/正文 200 图 | 详情正确、目录 4 章、正文正常 |
| 发现页 | 列表 20 本（wnadult cate5） | 20 本 |
| 登录面板函数 | eval_js 全函数通过（fetchPub/testAll/switch/checkLogin/reset） | 待真机点按（源码契约一致，jsLib 无交集） |

## 十、复盘坑清单（可复用）
1. 发布页 302 后的 `.com` 可能被 DNS 污染成假 IPv6，先试 `.net`；不要因为抓不到 `#siteList` 以为发布页改版，直接正则抠内联 `url:` 配置。
2. marie 的线路表是 APP 端整理，真机网页镜像一半以上 SSL 失败，默认线路务必用实测最稳的 `wnadult.shop`。
3. `photos-item` 的 `page_url` JSON 有尾逗号，必须去尾逗号再 parse。
4. 图床探活要用真实图片路径 + 短超时 + verify 桶缓存，否则首次正文会出现十几秒卡顿/回落慢图床。
5. 登录面板 V1 的输入框不是 `result` 而是按 `name` 存在登录信息/`jv.get(name)`；写面板函数先用 `eval(String(source.getLoginUrl()))` + mock jv 跑一遍，再上真机。
6. 面板按钮只写 `java.put` 时，`viewName` 环境只有 `source` 可能读不到 → 三路镜像（jv/source/getVariable）。
7. 自写 WS 调试脚本起始标记要覆盖正文/目录/发现三种入口，否则“无输出”是脚本过滤问题不是书源问题。

## 十一、★★2026-12-27 全量体检修复：p_enc 加密分页（正文只剩 3 图根因）+ 图床 Accept + 韩漫分类下线

> 用户反馈「打开正文只有三张图」；同轮体检发现图床 Accept 头与发现页韩漫分类 404。已修并入两端 LAN 1122/1125（readback 0 diff）、LT check_source 1/1、E WS 1126 全链路通过。

### 11.1 p_enc 新协议（photos-item 只给前 3 页）
`/photos-item-aid-{cid}.html` 的 `mReader.initData({...})` 现在字段变为：
```
{"page_url":[3条], "h_map":["http://img5.wnimg2.cfd"],
 "p_enc":[[0,"base64..."],[0,"base64..."],...], "h_sig":"f7cf3dc7",
 "page_size":[[w,h],...7条], ...}
```
- `page_url` **只有前 3 页**（对照 `page_size` 总页数可看出缺页：单篇 7 页=3+4；合集单章 37 页=3+34）。
- 剩余页在 `p_enc`（`[h_map下标, 加密路径base64]`），顺序就是 `page_url` 之后追加（站点 reader JS：`idx = page_url.length + j`）。
- 解密链（照抄 `/themes/mo/images/reader.m.mini.*.js`）：
  1. host 归一化：小写、去端口、去尾部点、去前导 `www.`（如 `www.wnadult.shop` → `wnadult.shop`）。
  2. `k1 = fnv32(host + '|' + "rM9#kL2$vP7!qX4")`；`h_sig` 应等于 `hex8(fnv32(host + '|' + "wN5@cG8^tB3&zH6"))`。
  3. 每页：base64 解码→字节流 xorshift32 异或（`x = (k1 ^ imul(idx, 2654435761))>>>0`，x==0 换 `0x9E3779B9`；每字节前 `x ^= x<<13; x ^= x>>>17; x ^= x<<5`，取 `x & 255`）→ UTF-8 解码得路径 → `h_map[hi] + path`。
  4. 索引 `idx` 是 `page_url.length + p_enc下标`（不是单纯 p_enc 下标）。
- ★`h_sig` 按**访问域名**签发：`www.wnadult.shop` 与 `www.cloudwn.shop` 抓同一 aid 的 `h_sig` 各不同（`f7cf3dc7` vs `190076aa`），各自与自身 host 算出的 sig 匹配；因此代码要对 `pageUrl` host 算，并留已知线路 host 候选兜底（E 版 source 变量 wnHost 可能残留旧镜像 `wndoujin.shop`，同样命中）。
- ★Rhino 兼容：`Math.imul` 无 → 自行用 16 位拆分实现并实测与 `Math.imul` 10 万随机一致；无 `atob` → `Packages.android.util.Base64.decode(str,0)`（兜底 `java.util.Base64.getDecoder().decode`），字节数组元素 `&255`；无 `TextDecoder` → 手写 UTF-8 解码；不用 `java.net.URLDecoder`（会吃 `+`）。
- 站点 JS 在 `h_sig` 不匹配时进入「镜像拦截」（前 3 页后弹遮罩+跳 wnacglink.com）；Legado 端逻辑是匹配失败就只保留 `page_url` 的 3 张（本默认线路与候选线路均不会触发）。

### 11.2 图床 Accept：必须图片优先（Glide 复用书源 header）
- `header.Accept` 原为 `text/html,...`，实测 `t4.wnimg2.cfd` 封面请求带 text/html → `Connection reset`；带 `image/avif,image/webp,image/apng,image/*,*/*;q=0.8` → 200 正常 webp（24KB+）。
- Legado 源码 `AnalyzeUrl.getGlideUrl()` 会用 `source.getHeaderMap()` 拉封面，所以等级 2 图片书源全局 header 的 Accept 必须图片优先；改后 HTML 搜索/详情/正文仍 200 正常（已实测）。
- 本次沙盒到 `img2~img5` 一度 reset（网络侧），`img1` 正常；`wnd_pickImg` 的 1.8s 探活+verify 桶缓存机制不改。

### 11.3 体检其他项
- **韩漫分类整组下线**：`/albums-index-cate-19|20|21|38.html` 全 404（19 分类 / 38 合集 / 21 生肉 / 20 漢化），已从 `WND_CATES` 移除；当前有效分类= 同人誌 5(1/12/16/2)、單行本 6(9/13/17)、雜誌&短篇 7(10/14/18)、寫真&Cosplay 3、3D&漫畫 22(23/24)、AI圖集 37、全部 0。其余分类与 4 榜单×分 cate 路径逐个抓取 200。
- 详情 `.date` 的 `7P` 归一为 `7张图`，与列表 `span.info` 的 `7張圖片` 表述一致（不改也能用，纯显示一致性）。
- 复验：LT `debug_source` 单篇 7 图 / 合集首章 37 图；`check_source` 1/1；LAN 1122/1125 `saveBookSource` + `getBookSource` 全字段 0 diff；E WS 1126 发现 20 本 / 搜索 24 本 / 合集详情 6 话 / 目录 6 / 正文 37 图均通过。
- 沙盒图片直链抽检：img1 + `Accept:image/*` 200 660KB RIFF/WEBP（verify 为小时级签名，改用旧页 URL 会过期，必须实时从页面解出）。
