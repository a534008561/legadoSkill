# 案例：hanime1.me 视频书源 → legado-E 兼容版（v3.14E）

> 日期：2026-09-21　｜　站点：`hanime1.me`（CF 托管，成人向视频聚合）
> 成品：`hanime1_E兼容版_www.hanime1.me.json`（91KB）　｜　原源：`🌸 hanime1`（v3.14，保持不变）
> 方法论文档：[方法-legadoE兼容改造实战](../references/方法-legadoE兼容改造实战.md)

---

## 一、用户报障与两次更正

1. 报障：**「🌸 hanime1」在 legado-E 上登录界面打不开**（空白）。
2. 用户更正①：**"legado-E 也支持详情页简介 useweb 的，用回原版 useweb 简介"** → 已改回（未降级）。
3. 用户新增②：**"在登录界面增加选择域名的按钮"** → 已加 4 个一键选域名按钮 + 当前配置回显。

## 二、根因（E 版源码实锤）

```kotlin
// legado-E: ui/login/SourceLoginDialog.kt —— 只认「数组」
val loginUiStr = source.loginUi ?: return
rowUis = loginUi(loginUiStr)          // → GSON.fromJsonArray<RowUi>(json)
// ★ 没有 isLoginUiV2()；LT 版的 {"version":2} 在这里解析失败 → 面板空白
```

原源 `loginUi = {"version":2}`（LT 版 V2 面板格式）→ E 版 `fromJsonArray` 解析对象失败 → **面板无 UI**。

## 三、★ 最大的坑：拉源码用错分支

最初用 **`master`** 分支拉 `Luoyacheng/legado-E` 源码 → 拿到的是**旧版**，得出 8 项**错误结论**：

| 我误判（基于 master） | 实际（main 分支） | 证据 |
|---|---|---|
| E 版不支持 useweb/usehtml | **支持** | `BookInfoActivity`: `if (intro?.startsWith("<useweb>")) { WebViewPool.acquire(this) }` |
| E 版无 onButtonClick | **有** | `BookInfoViewModel.onButtonClick`: `SourceLoginJsExtensions(activity, source)` |
| E 版 BookSourceType 无 video | **有 video=4** | `BookSourceType.kt` / `BookType.kt` |
| E 版 UrlOption 无 dnsIp | **有 dnsIp** | `AnalyzeUrl`: `dnsIp → customIp[urlNoQuery]` |
| E 版无 openVideoPlayer | **有** | `JsExtensions:302` |
| E 版 get/head/post 仅 2 参 | **3 参**（带 timeout） | `JsExtensions:483/487` |
| E 版 RowUi 仅 4 字段、无 select/toggle | **7 字段，有 select/toggle** | `RowUi.kt`（含 chars/default/viewName） |
| E 版无 `<js>` 动态 loginUi | **有** | `onFragmentCreated`: `evalUiJs(codeStr)` |

**关键差异**：`SourceLoginDialog.kt` master=7.7KB vs **main=34KB**。
**发现手段**：GitHub code search 搜 `"useweb>"` 命中 `BookInfoActivity.kt`，但本地拉的文件里没有
→ 立刻回头查 `GET /repos/Luoyacheng/legado-E` → **`default_branch = main`**（不是 master）。

## 四、真正必须改的只有 2 件事（+ 4 项防御性兼容）

| # | 原写法 | E 版行为 | 兼容写法 |
|---|---|---|---|
| **1** | `loginUi={"version":2}` | **面板空白** | **数组 43 行**（含一键选域名按钮） |
| **2** | `author:'@js:String(result.artist\|\|'')'`、`bookUrl:'@js:H1BU(...)'`、`coverUrl/kind` 用 `@js:` | NativeObject 走**键名直取** → undefined → 条目被丢 | 条目内预生成 `{title,artist,v,u,cover,kind}` + 字段**纯键名** |
| 3 | 按钮 action `return '...'` | 返回值被 `runCatching` 吞 | action 内 `java.longToast()` |
| 4 | `login()` 读 `result` | E 版 ✓ 按钮**不注入 result** | `getLoginInfoMap()` 兜底 |
| 5 | `cookie.removeCookie(u,k)` | E 版无两参重载 | `rmck()`（get→删键→setCookie） |
| 6 | `Jv.get(s,null,20000)` | E master 仅 2 参 | `try{3参}catch{2参}` |

**E 版支持、无需改**：`useweb/usehtml` 简介面板、`video=4`、`dnsIp`、`openVideoPlayer`、
`exploreUrl`/`header` 的 `<js>`、`loginCheckJs`、`ruleBookInfo.init`、`checkKeyWord`、URL 的 `{{}}` 二次求值。
**E 版两版都无**：`callBackJs` / `eventListener`（→ 正文切P跟随失效，字段保留无害）。

## 五、改动摘要

- `bookSourceUrl`：`https://hanime1.me` → `https://hanime1.me##E兼容版`（**新源，不覆盖**）
- `loginUi`：V2 → **数组 43 行**（37 功能行 + 6 行域名选择组）
  - 🌐 **选择域名**：`① hanime1.com` / `② hanime1.me` / `③ hanimeone.me` / `④ javchu.com`（点击即切换并写变量+回填输入框）
  - `🔍 查看当前域名/配置`：回显域名/hosts/代理/清晰度/CDN/封面/简介面板状态
- `loginUrl`：删 V2 骨架；追加 `H1V1(act,Jv,Sv,m)` 分发（含 `dom0~dom3`/`curcfg` 分支）+ `login()` 双通道 + `rmck` + `h1uiSave`
- `jsLib.H1CARDS(src,html)`：条目 → `{title,artist,v,u,cover,kind}`（`u` 含 dnsIp、`cover` 已 CDN 修复、`kind` 已拼接）
- `ruleSearch/ruleExplore`：6 字段 × 2 组 → 纯键名
- **`ruleBookInfo.intro` 保持原版 `@js:H1INTRO(...)`（useweb 实时面板，未降级）** ← 用户要求
- **逐字节不变**：`exploreUrl`/`header`/`loginCheckJs`/`searchUrl`/`bookUrlPattern`/`ruleToc`/`ruleContent`/`variableComment`

## 六、验证

| 项 | 结果 |
|---|---|
| 静态 `node --check`（19 个 JS 块） | 全过 |
| 面板契约（43 行 / type 白名单 / 31+4 按钮 action 全可编译 / 全部分发分支存在） | 全过 |
| 导入回读逐字段 md5 | **28/29 一致**（差异仅 `customOrder` 自动排序号） |
| `check_source` | **通过 1/1** |
| 搜索「催眠」 | 59 条，书名/作者/分类/封面/详情链接全对 |
| 详情 407947 | 书名/作者/12标签/日期/集数 + **intro 返回 `<useweb>` 面板** ✓ |
| 目录 + 正文 | 2 章；`vdownload.hembed.com/407947-1080p.mp4?secure=...` |
| 发现页「最新上傳」 | 59 条 → 详情 → 目录 3P → `rsc.cdn77.org/408330-720p.mp4` |
| **域名按钮实测**（eval_js 精确模拟点击） | ①→h1dom=hanime1.com；②→hanime1.me；③→hanimeone.me；④→javchu.com；回填值同步 ✓ |
| **查看当前配置** | 正确回显 域名/hosts/代理/720P/CDN开/封面内置/实时面板 ✓ |
| 原版回归对比（同词） | 搜索/详情/目录/正文字段**完全一致** |

## 七、环境事实（国内可用性）

- 手机侧 DNS：`hanime1.com/.me/hanimeone.me` **全被污染**（解析到 Facebook/Dropbox IP）→ 裸请求 15s 超时；
  **带 `dnsIp` 返回 224KB 正常** ✓
- E 版（main）**支持 dnsIp** → 用【🚀 测速选线】即可直连 ✓
  （E 版旧分支无 dnsIp → 那时需代理；本源同时支持【代理地址】+【🛜 代理:开/关】，两版通吃）
- `javchu.com` 域名未被污染，但 **TLS 被 RST**（SSLHandshakeException）→ 保留为可选域名（部分网络可能可用）

## 八、可复用点

1. **★拉源码先确认默认分支**（本次最大教训，见方法文档 §0）
2. **`##后缀` 建"同站第二源"** —— 安全、变量隔离、不覆盖原源
3. **数组面板 + `H1V1(act,Jv,Sv,m)` 薄分发** —— 面板形态与业务逻辑解耦
4. **按钮代替下拉做"选择域名"** + **「查看当前配置」按钮做状态回显**（V1 按钮名是静态文本）
5. **`h1uiSave()` 写 `putLoginInfo`** → 输入框自动回填（面板无 value 字段的唯一出路）
6. **列表内预生成计算字段** → 字段规则纯键名 → 两版通用（改动面最小）
7. **验证三层法**：静态契约 → LT 版真实实测 → E 版源码级契约核对 + 等价模拟

---

## 五、v3.18 全量体检修复（2026-12-27）

> 2026-12-27 全量体检，按同主键覆盖本文件对应的示例 `hanime1_E兼容版_www.hanime1.me.json`（约 73KB）。主版 `🌸 hanime1`（`https://hanime1.me`）与主版案例 [`hanime1_视频书源_案例.md`](hanime1_视频书源_案例.md) 均未改动。

### 5.1 本次修复的五类真实问题

1. **请求参数被手拼引号破坏**：旧源 `H1OPT / H1OPTT / H1OPTX / H1BU / H1BUE` 五处都生成 `"timeout":15000",`，JSON 反序列化失败。改为单一 `H1JSON()` 序列化入口，代理启用时省略 dnsIp；对搜索/发现/详情/目录/章节完整 URL 做模板求值后的严格反序列化校验。
2. **两端同 JSON、不同运行时域名**：`source.get` 的旧线路选择不随书源导出，E 端仍指向失效旧域。v3.18 改用独立域名键 `h1dom18`，未选时默认实测可用的 `hanime1.me`，列表、详情、目录、媒体 Referer、动态面板、测速与登录共用同一键；不复制登录 Cookie。
3. **TLS 建连重置发生在 HTML 规则之前**：`loginCheckJs` 新增 `H1Response`，仅对 code=500 且建连失败堆栈的只读 GET 路径补连（列表至多一次、详情/目录/正文至多两次）；证书失败、4xx/5xx、挑战页、正常空结果、未知域名、非 GET 均不重发。
4. **目录与正文**：目录限定 `#playlist-scroll` 播放清单，入口集置顶；正文按当前清晰度选最接近档，重新取当集最新签名地址并带 Referer/UA 给播放器。支持 480/720/1080/2160，清晰度不足时就近选取。
5. **面板与发现**：登录 UI V1 动态 31 行 / 27 个动作，网页内登录（hCaptcha 交由浏览器）、检查登录状态、发布页可选输入、三条候选线路测速（延时 ms 前置显示）、线路切换、清晰度/CDN/解析与代理开关，逐步 Toast 与 `reLoginView` 刷新。发现 39 项（9 排序 / 10 分类 / 6 日期 / 8 时长 / 6 标签），url 中无 Emoji；搜索与发现本地 6 秒节流，不探测站方限频。

### 5.2 验证结论

- 双端 LAN 1122/1125 按主键保存回读一致，Team MCP `check_source` 1/1。
- 关键词搜索、发现分页、分类、预告、时长筛选、非首集：两端搜索 59 条 / 41 集目录，正文输出带时效签名的 MP4 与 UA/Referer；媒体首字节 `206 video/mp4` + `ftyp` 校验通过。
- 真实网页登录、收藏点赞及手机播放器长时间连续播放未代用户执行，须在客户端实测。
- 新经验已追加至 [方法-URL模板与DNS选线](../references/方法-URL模板与DNS选线.md) §10（运行时选项损坏、旧线路残留、建连错误回调与静态工具误报）。

## 六、v3.19 播放修复 + 书源内直登（2027-01-01）

> 按用户要求参考开源客户端 [Han1meViewer](https://github.com/misaka10032w/Han1meViewer)：修复播放；登录改为书源直接登录（邮箱+密码），不再跳网页。示例 JSON 仍按同主键覆盖 `hanime1_E兼容版_www.hanime1.me.json`；主版 `🌸 hanime1`（`https://hanime1.me`）未改动。
> 方法论已写入 [方法-站点改版data-src视频取址与源码级直登.md](../references/方法-站点改版data-src视频取址与源码级直登.md)

### 6.1 播放修复（根因：站点改版）

- 站点 2026-12 把播放地址从 `<source src>` 移到 **`<source data-src>`**（页面脚本 DOMContentLoaded 时再写回 src），`const source = '…'` 兜底也不存在 → 旧 `H1Pick` 选到 0 个 → 抛「未取得本集媒体地址」。
- 改了三处：`H1Pick`（选取器 + `data-src||src` + `size` 缺失时用 URL `-(\d+)p\.` 推）、`H1CHAP` 单集守卫同步认 `data-src`、`<useweb>` 面板 JS 里再嵌一层转义的那处 `o.src[z]=at(ss[i],"src")` → `(data-src||src)`。
- 媒体直链两形态均可用且实测 Range 返回 `ftypisom`：`vdownload.hembed.com/ID-720p.mp4?secure=…,exp`（可切 cdn77 备用）与新版 `vdownload-7.hembed.com/ID-720p.mp4?token=…&expires=…`（编号子域不受 `vdownload.hembed.com→cdn77` 替换影响）。
- ★媒体请求不要带 dnsIp：把媒体主机解析成 CF IP 会得到 `error code: 1034` / `SSLHandshakeException`；Referer（watch 页或根域）与 UA 必须带。

### 6.2 书源内直登（照 Han1meViewer 的 Retrofit 实现）

- 上游 `HanimeBaseService.login()`：`POST /login` —— `@FormUrlEncoded` `_token`+`email`+`password`，头 `X-CSRF-TOKEN: _token`；`_token` 来自 `GET /login` 的 `input[name=_token]`；**成功后 `GET /login` 会返回 404**（已在登录态）。登录页有 h-captcha 组件，但该接口不校验验证码（错误凭据只回 200 登录页、无文案）。
- 面板改动：新增 `账号（邮箱）`、`密码` 两个输入行；按钮改为 `登录` / `检查登录状态` / `退出登录` / `备用：网页验证/登录` / `打开账号页`（35 行 = 29 按钮 + 6 文本）。
- `h18DoLogin(d,mail,pass)`：GET /login 取 `_token`（带 h18opts 的 dnsIp/代理）→ `JSON.parse(h18opts(20000).slice(1))` 加 `method/body/headers` POST /login → 响应仍含 `name="password"`+`name="_token"` 判失败 → 用 `h18probe(d)` 回首页看登录态（`#user-modal-dp-wrapper` / `#user-modal-trigger[href*="/user/"]` / 含 `/logout` 即已登录）。
- ★已登录设备 `GET /login` 是 404（页面标题 `404 找不到頁面`）：旧版逻辑会报「未取到登录令牌」，v3.19 已识别并提示「当前已是登录状态，无需重复登录；换号请先点退出登录」。
- 退出登录：取已登录首页 `<form action="…/logout" method="POST">` 的 `_token` → POST `/logout`（带 CSRF 头）→ `cookie.removeCookie('https://'+d)`（**单参**；两参 `removeCookie(url,key)` 在 Legado 不存在，LT 报「找不到方法 CookieStore.removeCookie(string,string)」、E 静默无效）→ `h18probe` 核对。

### 6.3 验证

- `node --check` jsLib/loginUrl 全过；UI 35 行、29 个 action 可编译；LT/E 双端 LAN 1122/1125 保存回读 29 字段 0 差异。
- LT debug：搜索「催眠」59 条 → 详情（useweb）→ 目录 19 集 → 正文返回 `vdownload-7.hembed.com/2246-720p.mp4?token=…`；watch 407947 返回 `1497203185.rsc.cdn77.org/407947-720p.mp4?secure=…`；媒体 Range 实测 `ftypisom`。
- E WS 1126：搜索 59 条、正文拿到 mp4、UI 行 35/29、`h18probe` 已登录、`h18DoLogin` 走已登录分支提示。
- 假凭据 `h18DoLogin` 返回「登录失败：邮箱或密码不正确」，状态未脏写（登录态变量保持 未登录）。
- 未做（需用户凭据）：正确账号直登、退出按钮真机点击、长时间播放。

## 七、v3.20 登录失败修复（站点已强制 hCaptcha）

> 用户实测「登录失败」→ 复查发现：**站点在 `POST /login` 服务端强制校验 hCaptcha**。纯接口直登（含 Han1meViewer 同样的 `_token+email+password` 请求）已无法通过。

### 7.1 实锤

- 不带 `h-captcha-response` → 登录页文本出现 **「請先勾選「我是人類」」**（登录页里 `div.h-captcha[data-sitekey=5959a57c-…]`，加载 `js.hcaptcha.com/1/api.js`）；
- 带假 `h-captcha-response=dummy-token-abc` → **「驗證失敗，請確認您不是機器人。」**（服务端真的去 hCaptcha 验签）；
- 因此不是凭据错、不是 419/CSRF，**无验证码字段/假 token 都过不去，程序化无法绕过**（token 一次性、2 分钟过期、绑定 sitekey+域名）。

### 7.2 v3.20 改法

- `h18DoLogin` 失败分支不再一律报「邮箱或密码不正确」：把响应去标签取文本，命中 `請先勾選|请先勾选|驗證失敗|验证失败` → 返回内部标记 `@CAPTCHA@`。
- `h18login` 拿到 `@CAPTCHA@` → 调 **`h18captchaLogin`**：`java.startBrowserAwait('https://'+d+'/login','hanime1 登入：勾选「我是人類」后点登入')` 打开书源内置登录页（Legado 的 WebViewActivity 每次 `onPageFinished` 会 `CookieStore.setCookie(url, webviewCookie)`，登录后的 Cookie 自动回写书源网络栈），返回后 `h18probe` 自动核对登录态、写 `h1mail18`/清缓存，成功 Toast「登录成功」。
- 面板 `备用：网页验证/登录` 改名 `人机验证登录（浏览器）`；`打开账号页` 保留；其余未变。
- 注意：`startBrowserAwait` 只有 2/3 参可用（E 版没有 4 参 html 版），所以内置页无法预填账号密码，需在网页上再输入一次；**跨浏览器关闭（左上返回）会抛「验证结果为空」，已 catch 后照常做 `h18probe`**。

### 7.3 验证

- LT eval：`h18DoLogin('hanime1.me', 真账号, 真密码)` → `@CAPTCHA@`（修复前返回「登录失败：…」）。
- 双端 1122/1125 保存 v3.20 回读 0 diff；`node --check` 通过；UI 35 行 / 29 按钮可编译。
- 未做（需真人）：内置登录页勾选 hCaptcha 那一下与返回后的自动核对（用户点一次即可验证）。
