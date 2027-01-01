# 方法：站点改版 data-src 视频取址 + 按开源客户端做书源内直登（hanime1 v3.19）

> 270101 ｜ hanime1.me（LegadoTeam/legado-E 通用视频源 🌸 hanime1 (E兼容版) v3.18→v3.19）
> 参照开源客户端：https://github.com/misaka10032w/Han1meViewer
> 成品示例：`examples/hanime1_E兼容版_www.hanime1.me.json`

## 一、本次两件事（用户报障）

1. **播放失效**：v3.18 还能播，站点改版后取不到本集媒体地址。
2. **登录方式**：用户希望「书源里直接登录（账号密码）」，不要跳网页登录。

## 二、播放失效根因：`<source src>` 改成 `<source data-src>`

2026-12 站点改版，watch 页播放器变成：

```html
<video id="player" poster="…/407947h.jpg?secure=…">
  <source data-src="https://vdownload.hembed.com/407947-720p.mp4?secure=xxx==,1798804800" type="video/mp4" size="720">
  <source data-src="…-480p.mp4…" size="480">
  <source data-src="…-1080p.mp4…" size="1080">
</video>
<script>document.addEventListener('DOMContentLoaded', …)  // 脚本再把 data-src 写回 src</script>
```

- **`src` 属性已不存在**，`const source = '...'` 兜底也不存在 → 旧规则 `d.select('video#player source[src],video#player[src]')` 选到 0 个元素 → 抛「未取得本集媒体地址」。
- 上游 Han1meViewer 的 `Element.videoSourceUrl()` 就是 `data-src` 优先、`src` 回退（`VideoSourceUrlTest.kt` 三个用例：新标记 data-src / 旧标记 src / 两者共存优先 data-src）。
- 一次改，三处都要动（同一源里分散在 jsLib 的两处 + 面板 JS 字符串里一处）：
  1. 取址函数 `H1Pick`：`video#player source[data-src],video#player source[src],video#player[data-src],video#player[src]`，地址 `H1Attr(el,'data-src')||H1Attr(el,'src')`；`size` 可取属性，缺失时从 URL `/-(\d+)p\./` 推。
  2. 单集页守卫 `H1CHAP`：`if(vs.length==1&&!d.selectFirst('…source[src]…'))` 也要同时认 `data-src`，否则单集影片在目录页就报「该页尚未提供可播放内容」。
  3. `<useweb>` 简介面板里（jsLib 里再嵌一层转义的 JS 字符串）的 `o.src[z]=at(ss[i],\"src\")` 也要 `data-src||src`；这处转义是 `\\"`（两反斜杠+引号），改前用 Python 正则 `((?:\\+)")` 探测再替换，别硬写。
- 诊断手法：`mcp eval_js` 直接 `java.ajax` watch 页，`html.indexOf('data-src')` 为 true、`/<source[^>]*\ssrc=/` 计数 0 即可实锤。

### 媒体直链两种形态（都可用）

| 形态 | 例子 | 备注 |
|---|---|---|
| 老式 secure | `https://vdownload.hembed.com/407947-720p.mp4?secure=6mcc…==,1798804800` | 域名可换备用 `1497203185.rsc.cdn77.org` |
| 新式 token | `https://vdownload-7.hembed.com/2246-720p.mp4?token=Qazti…&expires=1798804800` | 数字子域 **不要**被「vdownload.hembed.com→cdn77」的替换逻辑误改（`H1FIX` 用整串 replace 只命中 `vdownload.hembed.com`） |

- 两种都要带 `Referer`（watch 页或站点根都行，实测两者都 206）+ UA，Range 请求能见 `ftypisom`。
- **不要给媒体请求加 dnsIp**：把媒体主机解析到 CF IP 会得到 `error code: 1034` / `SSLHandshakeException`（沙盒里 `python请求+手机侧` 都复现过）；书源返回的 URL 选项 JSON 只放 headers 就对了。
- `secure=…==,1798804800` 里的逗号属于 URL 本身，Legado 的 URL 选项切分只认尾部 `,{…}`，实测无事。

## 三、按 Han1meViewer 做「书源内直登」

### 1. 上游做法（读源码得来）

`HanimeBaseService.kt` + `NetworkRepo.login()`：

```kotlin
@FormUrlEncoded @POST("login")
suspend fun login(@Field("_token") csrfToken: String?, @Field("email") email: String,
                  @Field("password") password: String,
                  @Header("X-CSRF-TOKEN") csrfToken_1: String? = csrfToken): Response<ResponseBody>

// 流程：GET /login → Jsoup 取 input[name=_token] → POST /login（_token+email+password，头 X-CSRF-TOKEN）
// 成功判定：再 GET /login，返回 404 即为登录成功（已登录访问 login 会 404）
```

登录页结构（实测）：`<form method="POST" action="https://hanime1.me/login">` 内有 `input[name=_token]`、`email`、`password`；页面还有 `h-captcha` 小组件，但**该 POST 接口不校验验证码**（客户端直发无 captcha 也成功；实测错误凭据只是 200 回到登录页、无错误文案）。

### 2. 书源实现（登录面板 V1 动态行）

- 面板加行：`T('账号（邮箱）',…)`、`T('密码','',true)`；按钮 `登录 / 检查登录状态 / 退出登录`；保留 `备用：网页验证/登录`（内置浏览器）与 `打开账号页`。
- `登录` → `h18DoLogin(d, mail, pass)`：

```js
var html=java.ajax('https://'+d+'/login'+h18opts(15000));      // h18opts 带 dnsIp/代理
var tk = html.match(/name="_token"[^>]*value="([^"]+)"/)[1];
var o = h18optj(20000);                                        // JSON.parse(h18opts(t).slice(1))
o.method='POST';
o.body='_token='+enc(tk)+'&email='+enc(mail)+'&password='+enc(pass);
o.headers={'Content-Type':'application/x-www-form-urlencoded','X-CSRF-TOKEN':tk,
           'Referer':'https://'+d+'/login','Origin':'https://'+d};
var resp=java.ajax('https://'+d+'/login,'+JSON.stringify(o));   // 302 自动跟随
if(resp.indexOf('name="password"')>=0 && resp.indexOf('name="_token"')>=0) 失败;
```

- 成功判定不靠猜响应，直接 `h18probe(d)`（GET 首页）看登录态标记：
  - 已登录：`#user-modal-dp-wrapper` / `.user-modal-dp-wrapper` / `#user-modal-trigger[href*="/user/"]` / `[href*="/logout"]` / `form[action*="/logout"]`
  - 未登录：`a[href*="/login"]`（游客首页的 `#user-modal-trigger` href 就是 `/login`）
- 密码字段用未 trim 的读取函数（`h18rawv('密码')`），账号才 trim。
- `ul`/`源变量` 不存密码；邮箱可存 `h1mail18` 预填（Legado 本身会把 loginUi 文本框内容存进该源 loginInfo，属正常机制）。

### 3. ★坑：已登录的机器上 `/login` 是 404

v3.19 第一版直接 `GET /login` 取 token，在**已登录过的设备**（E 端留有 `remember_web_*` Cookie）拿到 404 页面（`<title>404 找不到頁面`）→ 报「未取到登录令牌」。
修法：取不到 token 且页面含 `404 / 找不到頁面` → 调 `h18probe`，已登录则提示「当前已是登录状态，无需重复登录；换号请先点退出登录」。
（这正是上游「登录成功后 /login 404」的反面用法。）

### 4. 退出登录：POST /logout + `cookie.removeCookie(url)` 单参

- 已登录首页里有：`<form action="https://hanime1.me/logout" method="POST"><input type="hidden" name="_token" …>`。
- 正确做法：GET 首页取该 form 的 `_token` → POST `/logout`（`_token` + `X-CSRF-TOKEN`/`Referer`/`Origin`）→ 再 `cookie.removeCookie('https://'+d)` → `h18probe` 核对。
- **`cookie.removeCookie(url,key)` 两参不存在**：LT 直接抛 `找不到方法 io.legado.app.help.http.CookieStore.removeCookie(string,string)`；E 端静默无效（与之前 E「setCookie 单条失效」同源）。**单参 `cookie.removeCookie(url)` 两端都实测有效**（整域清空，`cookie.getCookie(url)` 由 1019 字变 0）。
- 只清本地 Cookie 不够保险（E 端可能残留 remember_web），所以服务端 /logout 必做；Laravel 退出会轮换 remember token，旧 Cookie 即便留着也不再自动登录。

## 四、验证记录（本轮）

- `node --check`：jsLib / loginUrl 全过；`h18rows()` 35 行（29 按钮 + 6 文本），29 个 action 全可编译。
- 双端 LAN（1122 LT / 1125 E）按主键保存，回读 29 字段 0 差异。
- LT `debug_source`：搜索「催眠」59 条 → 详情（useweb 面板）→ 目录 19 集 → 正文返回 `vdownload-7.hembed.com/2246-720p.mp4?token=…`；watch 407947 返回 `1497203185.rsc.cdn77.org/407947-720p.mp4?secure=…`（data-src 已生效）。
- 媒体直链 Range 实测 `ftypisom`（1KB），`vdownload*` 与 cdn77 两主机均通。
- E 端 WS 1126：正文调试拿到 mp4；搜索 59 条；UI 行 35/29 通过；`h18probe`=已登录（真实登录态）；`h18DoLogin` 走已登录分支返回提示。
- 错凭据路径（LT `h18DoLogin` 假账号）：返回「登录失败：邮箱或密码不正确」，状态不被脏写。
- 未做（需用户凭据/真机点按）：正确账号直登、退出按钮真机点击、播放器长时间播放。

## 五、可复用清单

1. 视频站「突然不能播」先抓 watch 页搜 `data-src`（近年 lazyload 改版高发）。
2. 同一取址逻辑常有三处副本：正文取址、单集守卫、`<useweb>` 面板 JS——漏改一处就有「单集打不开」或「面板能播正文不行」。
3. 想抄开源客户端登录：先找它的 Retrofit service（表单字段 + 头）+ 成功判据；再把成功判据与页面标记解耦成「回首页看登录态标记」更稳。
4. `/login` 404 = 已登录；忙分支要提前处理，否则老用户升级后先吃一次报错。
5. Cookie 清理用单参 `cookie.removeCookie(url)`；两参重载在 Legado 不存在。有服务端登出接口就双管齐下。
6. 媒体请求别带 dnsIp（把 CDN 主机解析成 CF IP 会 1034 / SSL 握手失败）；Referer 用 watch 页或站点根都行。

## 六、追加（v3.20）：站点强制 hCaptcha，直登被服务端拦下

用户用真账号测试仍显示「登录失败」→ 复查响应文本，发现 **`POST /login` 服务端强制校验 hCaptcha**：

| 请求 | 登录页返回文本 |
|---|---|
| 不带 `h-captcha-response` | 「請先勾選「我是人類」」 |
| 带 `h-captcha-response=dummy-token-abc` | 「驗證失敗，請確認您不是機器人。」（服务端去 hCaptcha 验签） |

- 登录页有 `div.h-captcha[data-sitekey="5959a57c-915a-48e8-8d35-48155f9b8529"]` + `js.hcaptcha.com/1/api.js`。hCaptcha token 一次性/2 分钟过期/绑定 sitekey+域名 → **纯接口无法绕过**（连 Han1meViewer 自己的 `_token+email+password` 直登也一样被拒）。
- 所以之前「登录失败：邮箱或密码不正确（或站点要求人机验证）」的笼统文案会误导（凭据没错也报失败）。改法：
  1. `h18DoLogin` 失败分支把响应去 script/style/标签后取文本，命中 `請先勾選|请先勾选|驗證失敗|验证失败` → 返回内部标记 `@CAPTCHA@`；否则才是「邮箱或密码不正确」。
  2. `h18login` 见 `@CAPTCHA@` → 自动 `java.startBrowserAwait('https://'+d+'/login','…勾选「我是人類」后点登入')` 打开书源内置登录页；返回后 `h18probe` 自动核对登录态（成功则写邮箱、清缓存并 Toast 登录成功）。
  3. 内置浏览器能回写 Cookie 的机制：`WebViewActivity.onPageFinished` 里 `CookieStore.setCookie(url, webviewCookie)`，每次加载页面都会同步 → 登录后书源网络栈直接可用。
  4. `startBrowserAwait` 在 LegadoTeam 有 4 参（可带 html），Legado-E 只有 2/3 参 → 只传 `(url,title)` 保两端一致；因此没法用 html 预填账号密码，需要用户在页面再输入一次。
  5. 用户按左上返回（不是右上 ✓）时 `startBrowserAwait` 会抛「验证结果为空」→ 必须 try/catch，然后照常 `h18probe`（人可能已经登录成功了）。
- 复核结论：`h18DoLogin(真账号, 真密码)` 现在返回 `@CAPTCHA@`，不再报「邮箱或密码不正确」。
