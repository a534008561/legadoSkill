---
title: 方法：漫蛙漫画 APP 双 AES 协议 + 图源选择 + 发布页跳转页线路
date: 2026-12-17
source: 漫蛙漫画 manwa4 99.9.9（Flutter APP 逆向，ProxyPin 抓包 + MT 管理器 libapp.so 字符串）
tags: [漫蛙, manwa, APP接口, Devid, X-Token, AES-ECB, AES-CBC, 图片加密, 图源选择, 发布页, 跳转页atob, @js explore URL, URL选项签名, httpUserAgent不存在, loginUrl无jsLib]
---

# 方法：漫蛙漫画 APP 双 AES 协议 + 图源选择 + 发布页跳转页线路

> 成品：`examples/漫蛙漫画_mseeowpm1.xyz.json`（LT/E 双端落库，check_source 1/1）
> 适用：所有 manwa4（漫蛙漫画 99.9.9）接口书源；同协议双 AES（响应体 + 图片本体）站点可复用。

---

## 1. 协议速查（manwa4 官方 APP API）

- 基础线路（内置 5 条，实测 /api/search/hot 全 200）：
  `http://mseeowpm.pro`、`http://mseeowpm1.xyz`、`http://mseeowpm2.cc`、`https://mseeowpma.cc`、`https://mmwwaapp.cc`
- 请求头（**每个接口都必须签名**）：
  - `Devid` = 毫秒时间戳字符串（`new Date().getTime()`）
  - `X-Token` = `md5(Devid + ",jsdaghuiaonfyudsfnkgjdfkdd")`（小写 32 hex）
  - `User-Agent` = 抓包 UA `Mozilla/5.0 (Linux; Android 10; MI 8) ... Chrome/131.0.0.0 Mobile Safari/537.36 mwa-99.9.9+99999 (Android/10 Xiaomi/MI 8)`
- **无签名请求 → HTTP 501 + `{"msg":"非法請求,"}`**（搜索/发现/详情/目录/正文全接口一致）。
- 响应体：`空白 + "base64密文（含 \/ 转义）"`。先去掉所有非 `[A-Za-z0-9+/=]` 字符再 base64 解码；
  key = `md5(Devid + ",noiusdfy73osadjap012njdsfn")` 的 **32 位 hex 字符串**（UTF-8 字节）→
  `AES/ECB/PKCS5Padding` 解密 → JSON。响应头无 Devid 回传，用请求时的 Devid。
- 成功码 `code:1`；`/api/users/info` 游客态返回 `{"code":0,"data":{"img_host":0},"msg":""}`（不是错误，判断游客用）。

### 端点与字段
| 用途 | 端点 | 备注 |
|---|---|---|
| 搜索 | `/api/search/index?k=<urlenc>&page=N` | data.list（id,name,pic,picx,text,hits,serialize,cid,author） |
| 分类 | `/api/classes/index?gender=&tag=&area=&end=&has_full=0&level=0&st=&page=&orderBy=0` | gender: -1全部 0耽美 1禁漫 2一般；area: 0全部 1未分類 2韓國 3日漫 4國漫 5台漫 6其他；end: 0全部 1完結 2連載；st: 0最新 1最早 2收藏优先 |
| 标签 | `/api/classes/tags?gender=N` | 数量：全部612 / 耽美224 / 禁漫399 / 一般106 |
| 排行 | `/api/rank/index?c_gender=&type=&page=` | type 0人气 1新作 2完结（3空） |
| 最新 | `/api/newest/index?page=&c_gender=` | **data 是 "0".."11" 键的对象不是数组**（按数字键排序转数组） |
| 详情 | `/api/detail/index?id=` | data: name,picx,author[],tags[{name}],state,book_area,category_name,text,shits,hits,last_time,chapter_list[] |
| 目录 | `/api/chapters/list?book_id=` | data.list 全量（id,name,addtime,is_vip,vip） |
| 正文 | `/api/chapters/index?id=` | data.piclist[{pic}], _ALL_IMG_DOMAINS[], img_domains(base64逗号串) |
| 首页 | `/api/index/index?c_gender=` | category_nav 含 更新/排行/APP(manwaxzbh.cc)/走失(mwmissing1.cc) |
| 热词 | `/api/search/hot` | 可用作测速探针（带签名 200 且 body>50） |

---

## 2. 图片本体也加密（封面 + 章节图同一把钥匙）

- 章节图 URL 内容：首字节非魔数；**AES-128-CBC/PKCS5Padding（PKCS7），key=iv=`my2ecret782ecret`**（16 字节）。
  实测：NoPadding 输出尾部残留 12 字节 `0x0c` 填充；**必须用 PKCS5Padding**（`cipher.doFinal` 正常返回 RIFF）。
- 两个钩子都要写：
  - 顶层 `coverDecodeJs`：`result` 是 **InputStream**（读成 byte[] 后判魔数/解密再返回 byte[]）；
  - `ruleContent.imageDecode`：`result` 是 **byte[]**，直接 `doFinal(result)`。
  - 开头都做魔数透传：JPEG(FF D8)/PNG(89 50 4E)/GIF(47 49 46)/WEBP(52 49 46)，已是明文原样返回；
    任何异常 catch 后返回原 `result`（钩子抛异常会被 ImageUtils 静默吞成 null）。
  - mock 校验：`imageDecode` 108384B 密文 → 108374B RIFF；`coverDecodeJs` 明文 JPEG 透传 71942B、密文 webp → 62348B RIFF。
- **图源选择**：正文接口返回 `_ALL_IMG_DOMAINS`（如 `["newmwtuyuan27.cc","mwappimgs.cc","newmwtuyuan26.cc","mwfimsvfast40.cc"]`）。
  实测 newmwtuyuan27.cc / mwappimgs.cc / 原 host 可 200，newmwtuyuan26.cc / mwfimsvfast40.cc 在一台网络超时。
  做法：书源变量 `mwImg`（0自动，1..4），`ruleContent.content` 里把 pic URL 的 host 替换为 `_ALL_IMG_DOMAINS[sel-1]`（保留 path+query）；
  登录面板「图源选择」按钮循环 0→4 并 Toast。`img_host` 请求参数并不稳定映射 4 图源（0/2/3→…20.cc，1→…21.cc），不要用它做图源选择。

---

## 3. 发布页与「网站线路」

- 发布页 **https://mwmissing1.cc**（写进 bookSourceComment）。页面 3 个 `<a>`：
  `https://manwa.me`（永久，实测直连超时）、`https://fuwbp.cc/mw666`（备用跳转页）、`https://manwaxzbh.cc`（APP 下载页，非线路）。
- **跳转页 fuwbp.cc/mw666 源码内有**：
  `var lks = JSON.parse(atob('WyJodHRwczpcL8vbWFud2F1di5jYy8iLCJodHRwczpcL8vbWFud2F1ci5jYy8iLCJodHRwczpcL8vbWFud2F1dC5jYy8iLCJodHRwczpcL8vbWFud2F1cy5jYy8iXQ=='));`
  → `["https://manwauv.cc/","https://manwaur.cc/","https://manwaut.cc/","https://manwaus.cc/"]`
  **这 4 个镜像域同样走同一套签名 /api 协议**（实测 https://manwaur.cc/api/search/hot 带 Devid/X-Token 200 解密成功）→ 可直接作为「网址线路」写进 `mwLine`！
- 公告 `/api/index/notice` 里还出现过 manwatu.cc 等；manwa.cc/manwatu.cc 实测连不上/SSL 失败，以跳转页 atob 列表为准。
- 「一键从发布页获取网址线路」实现：取发布页 → 解析所有 `<a href>` → 逐个 java.connect 抓页面 → 正则 `atob('([A-Za-z0-9+/=]+)')` → `java.base64Decode` → `JSON.parse` → 数组里 http 链接入池（最多 8 个槽）；失败回退内置 4 镜像。
- 「测试延时」：对每个网站/内置 API 线请求 `/api/search/hot`（带签名头），`r.callTime()` ms；
  **按钮文字把 ms 放网址前面**（如 `▶298ms manwaur.cc` / `✗ 超时 manwaus.cc`），viewName 返回纯文本。
- 登录面板 V1 行：发布页 text(`mwPub`, viewName `'发布页地址'`, default https://mwmissing1.cc) + 获取线路 + 测试延时 + 检查登录状态 + 图源选择 + 恢复默认 + 8 网站槽 + 5 API 线路槽；
  每次操作 `java.reLoginView(false)`（false 才整表重建）；各阶段 longToast（try/catch 降级 toast）。

---

## 4. 签名 URL 选项 + @js 发现项（本次核心新范式）

- **发现项 URL 不要用 `{{Url()}}` 模板**：`check_source` 的发现校验只替换 `{{page}}`，不会求值 URL 里的 `{{...}}` 模板/选项 → 会报发现失效。
- 正解：每个发现项 `url: "@js:mwSignExplore(" + JSON.stringify(path含{{page}}) + ", java, source)"`。
  `AnalyzeUrl.initUrl()` 对 `@js:` 先 analyzeJs（有 jsLib/java/source），返回的串里保留 `{{page}}`，
  随后 `replaceKeyPageJs` 替换页码，再按 `,` 后的 `{...}` 选项加 headers/timeout：
  ```
  http://mseeowpm.pro/api/rank/index?c_gender=-1&type=0&page={{page}},{"headers":{"Devid":"...","X-Token":"...","Accept":"application/json, text/plain, */*"},"timeout":20000}
  ```
- **devid 回传解密 `result`（省一次请求）**：`mwSignExplore` 在生成选项时把本次 devid 写入书源变量 `cfg.mwDevid`；
  `ruleExplore.bookList @js` 先用 `mwParseSigned(String(result), cfg.mwDevid)` 解密（必须 code==1 才算成功），
  失败再回退 `mwApiEx`（自己带签名重发）。同一变量有竞争可能（并发极少），回退路径兜底。
- **searchUrl 同样用 @js**：`@js:mwSearchUrl(key,page,java,source)` 返回带签名选项的 URL；ruleSearch.bookList 先解 `result`，失败按 baseUrl 里的 k/page 重发。
  - 搜索节流：`mwSearchUrl` 里读 `cfg.mwSearchTs`，距上次不足 2000ms 就 `Packages.java.lang.Thread.sleep` 补足，然后写入新时间戳。
  - **不设全站 concurrentRate**：ConcurrentRateLimiter 在 `AnalyzeUrl.getResponseAwait()` 里 withLimit，**图片下载也走这里**（getByteArrayAwait→getResponseAwait），
    全局限速会把 90 张/话的漫画图拖慢（1/300 → ≥27s/话）。搜索防频只做 searchUrl 内 2s 间隔即可。
- **tag 双重编码**：explore 发现 URL 在模板里已 encodeURIComponent 的 tag，进到 bookList 的 baseUrl 可能被再编码；
  `exploreBookList` 里对 `tag=` 参数 decode 两轮再 encodeURIComponent 归一化。

---

## 5. 源码级事实（LT/E 双版本共通）

- **`BookSource` 实体没有 `httpUserAgent` 字段**（LegadoTeam master 与 Luoyacheng/legado-E 的 BookSource.kt 均只有 header，无 httpUserAgent）。
  GSON 静默丢弃 → 写 `httpUserAgent` 无害但无效；**UA 必须写 `header` JSON 的 User-Agent**（jsLib 里直连 java.net.URL 的请求也要自己设 UA）。
  LAN 回读也证实：上传的 `httpUserAgent` 字段落库后消失，其余字段 md5 全同。
- **`loginUrl` 环境不加载 jsLib**（面板函数只能看到 loginUrl 自己 + java/result/source）：
  面板里的「检查登录状态」「测速」要自包含签名+解密（用 `Packages.java.security.MessageDigest` / `javax.crypto.Cipher`），不要调 jsLib 的 mwApiEx。
- `viewName` 动态表达式环境有 `source`（可 `source.getVariable()` / `source.get()`）**但没有 java**；
  返回纯文本、不要自带引号；`RE_loginView(false)` 才刷新已有行。
- 发现页 select action 是单字符串（`source.getVariable()`/`infoMap`/`java.refreshExplore()` 都可用）；action 里把选中值写进 cfg 防重启丢失。
- 动态标签：exploreUrl 求值时按 gender 调 /api/classes/tags 并缓存到 `cfg.mwTags[gender]`（612 个标签放 select chars，另取前 30 做热门标签 chips）。
- BookSource 实体也没有 variable 字段（`source.setVariable` 存在 CacheManager）；写字段不要依赖它跨设备。

---

## 6. 发现页结构（无 emoji，261217 改版）

- select 频道（全部/耽美/禁漫/一般）→ gender
- select 地区（全部/未分類/韓國/日漫/國漫/台漫/其他）
- select 状态（全部/完結/連載）、select 排序（最新/最早/收藏优先）
- 当前筛选摘要行（url:'' 不可点）
- 榜单：人气榜 / 新作榜 / 完结榜 / 最新更新
- 分类：全部漫画 + 未分類/韓國/日漫/國漫/台漫/其他 + 完結/連載（tag 参数恒为 ''，不再继承旧的 mwTag）
- 热门标签：当前频道过滤后前 30 个标签直入口
- 标签大分类标题（全宽 button，默认收起）：`▸ 标签（共 N 个，点击展开）` / `▾ 标签（共 N 个，点击收起）`
  点击翻转书源变量 `cfg.mwTagOpen` 并 `java.refreshExplore()`；展开时输出过滤后的全部标签 chip
  （每个 chip = classPath(当前 A/E/S, encodeURIComponent(tag)) 的 `@js:mwSignExplore` 入口）。
- 所有分组标题/摘要行 style 统一 `{layout_wrapBefore:true, layout_flexGrow:1, layout_flexBasisPercent:1}` 铺满整行。

## 7. 验证记录（261217）

- LT check_source 1/1；debug：搜索「原神」33 条、rank type=0 49 条、newest 12 条（对象转数组）、detail、toc 130 章、content 90 图。
- imageDecode/coverDecodeJs mock 通过（见 §2）。
- 登录面板函数 eval_js：fetchPub 解析 4 条镜像、testAll 出 ms、site/line 按钮文字 ms 前置、切换/图源循环/恢复默认、checkLogin 返回游客 code:0。
- LAN 1122（LT）与 1125（E）保存 + 回读，jsLib/exploreUrl/loginUrl/loginUi/coverDecodeJs md5 全同。
- E 版仅做保存+回读一致（无 MCP，未做真机运行时 debug）。

## 8. 261217 发现页标签过滤 + 全宽折叠大分类标题

- **去掉 613 项「标签」select**：select 太长，改为全宽折叠标题（`type:'button'`, `url:''`）。
  action 三件套：读 `source.getVariable()` → 翻转 `c.mwTagOpen = c.mwTagOpen ? 0 : 1` → `setVariable` + `java.refreshExplore()`。
  求值端 `TAG_OPEN = cfg.mwTagOpen === undefined ? false : String(cfg.mwTagOpen) !== '0'`（默认收起）。
  只在展开时生成 512 个标签 chip —— exploreUrl 是 `@js:` 动态求值，书源 JSON 不会因此变大。
- **标签过滤（去掉女频 / LGBT / 男男(BL) 类）**：规则 = 正则 `/攻|受/`（命中 61 个 XX攻/XX受）
  + 35 个精确名单：耽美、耽美人生、YAOI、百合、橘味、彩虹、ABO、生子、男孕、伪娘、女装、人妖、性转、扶他、扶她、
  骨科/伪骨科、掰弯、肛交、女性向、女性支配、逆后宫、大女主、霸总、总裁、豪门、追妻火葬场、恶役千金、女扮男装、
  宫斗、浪漫爱情、纯情少女、少女、花嫁、恋爱生活、甜文、高甜、虐文、微虐、虐心；另排除小写英文 gay/lgbt/yaoi/abo/bl/gl。
  过滤对全部频道生效（每次求值先过滤再渲染）。各频道剩余数量：全部 512 / 耽美 146 / 禁漫 380 / 一般 94（原 612/224/399/106）。
  注意「魔法少女」含子串「少女」但按精确名单保留；不要用子串匹配「少女」。
- **分类入口不再继承标签过滤**：旧的 `cfg.mwTag` 无 select 可改，直接忽略；classPath 第 4 参恒传 `''`。
  标签 chip 直接生成带该 tag 的分类 URL：`classPath(A, E, S, encodeURIComponent(tag))`（同时保留当前 地区/状态/排序 选择）。
- **标题铺满**：分组标题、摘要行、折叠标题的 style 从 `{layout_wrapBefore:true, layout_justifySelf:'flex_start'}`
  改为 `{layout_wrapBefore:true, layout_flexGrow:1, layout_flexBasisPercent:1}`（FlexboxLayout 的 basis=100% + grow）。
  折叠条同样使用该全宽样式；标签 chip 保持自适应宽度（避免长标签被 ellipsize 截断）。
- **验证（eval_js 真源）**：默认（收起）52 行 = 4 select + 47 url + 1 button；
  「热门标签」前 30 个已不含女频/BL 标签（1:巨乳、2:中出…）；点 action 后 `mwTagOpen=1`，重算 564 行
  （chips=551=30 热门+全部漫画/地区/完结连载 9+过滤后标签 512），按钮变 `▾ 标签（共 512 个，点击收起）`；
  再点回 0；`source.setVariable` 复原。频道切换求值标签数 512/146/380/94 与过滤表一致。check_source 1/1；LAN LT/E 双端回读 md5 同。
- **风险/待真机验证**：参考《方法-发现页点击伸缩与select选择自动刷新通用模板.md》§9 —— 纯 API 源上 `type:'button'`
  折叠曾出现「Toast/变量对但真机列表不重绘」案例。本改版为满足用户明确要求采用折叠；需真机点按确认展开/收起确实重绘。
  若真机不重绘，回退方案=静态展开标签分组或保留 select。
