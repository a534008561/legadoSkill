# 方法-禁漫天堂 App API 书源与图片行块乱序还原（jasmine 机制）

> 蓝本：🔞禁漫天堂API 书源（bookSourceUrl=`https://www.cdngwc.cc##禁漫API`，2026-09-27 重置，check_source 1/1）。
> 参考开源：ComicSparks/jasmine（模块 jasmine.js + Rust `rearrange_image_rows`）、hect0x7/JMComic-Crawler-Python（JmCryptoTool/JmImageTool/JmApiClient）。
> 成品与构建脚本：/workspace/jmapi/（build.py + jmapi_final.json + README.md）。

## 1. 为什么走 App API：网页通道被"白盾"双杀
禁漫网页系（18comic.vip 系 发布页 jmcomicui.net）260926 对移动家宽全量返回 978B JS 挑战页（idss/*.js），正文图床 cdn-msp*.comic18j-hbd.space 虽然豁免但页面链已断（详情/搜索页被盾+ISP 404）。而 App API 用的是**另一套 CDN 域名体系**（cdngwc/cdnhjk 系），完全不受白盾影响——jasmine 的"全部走 API"思路是当前唯一稳路。

## 2. API 明文协议（全部真机实测）
### 2.1 域名（两线）
- API：`www.cdngwc.cc`(线1) `www.cdnhjk.net`(2) `www.cdngwc.net`(3) `www.cdngwc.club`(4) 备用 `www.cdnutc.me`(5,DNS污染)。jasmine 旧默认 `www.cdnplaystation6.vip` **已无 DNS 记录（域名已死）**——参考旧项目必须把"域名"当活数据。
- 图床：`cdn-msp.jmapiproxy1.cc` / `cdn-msp.jmapiproxy2.cc` / `cdn-msp2.jmapiproxy2.cc` / `cdn-msp.jmapinodeudzn.net`。
- **域名自动获取**：BytePlus `https://rup4a04-c02.tos-cn-hongkong.bytepluses.com/newsvr-2025.txt`（c01 新加坡被 RST、c03 北京备）→ 去首非 ASCII → AES-256-ECB 解密，`key=md5(''+'diosfjckwpqpdfjkvnqQjsik')`（API_DOMAIN_SERVER_SECRET，md5 hex 字符串=32 字节），明文 `{"Server":[域名...],"jm3_Server":[[域名,线路名]...]}`。Ts 传空串（`md5(''+secret)`）。

### 2.2 请求头（缺一 401）
```
token       = md5hex(ts + '185Hcomic3PAPP7R')     // APP_TOKEN_SECRET（另有 18comicAPPContent 为 /chapter_view_template 专用）
tokenparam  = '{ts},2.1.7'                        // APP_VERSION
user-agent  = Mozilla/5.0 (Linux; Android 13; {9位hex设备号} Build/...; wv) AppleWebKit/...
X-Requested-With: com.JMComic3.app
```
**ts 无时间窗校验**：3 天前固定 ts 实测 200 且可解（服务端只看 token 做 MD5 存在性不绑时间）。书源策略=变量半固定 ts + 401 自愈换新。初始化 Cookie：GET /setting（OkHttp enabledCookieJar=true 自动持久化）。

### 2.3 响应解密
`{"code":200,"data":"<base64 AES-256-ECB 密文>"}`；`key=md5hex(ts+'185Hcomic3PAPP7R')`（32 字节 hex 字符串 UTF-8）；`AES/ECB/PKCS5Padding`。Legado 侧：`java.aesBase64DecodeToString(data, key, 'AES/ECB/PKCS5Padding', '')` 一次到位。**解密 ts 必须与请求 cc 头 tokenparam 的 ts 一致**——最稳的架构是"规则 JS 自建请求"（见 §4）。

### 2.4 接口与字段
| 用途 | 路径 | 关键字段 |
|---|---|---|
| 搜索 | `/search?search_query=&main_tag=0&page=&o=mr&t=a` | `{total, content:[{id,name,author,image,category{title},...}], redirect_aid(直搜车号)}` |
| 详情 | `/album?id=` | `{id, name, author[], tags[], description, series[{id,name}], series_id, total_views, likes, comment_total, is_favorite, liked, addtime}` |
| 章节 | `/chapter?id=` | `{id, images:['00001.webp',...], tags(空格串), name}` |
| 分类流 | `/categories/filter?page=&order=&c={slug}&o={mr\|mv\|mp\|tf\|mv_t\|mv_w\|mv_m}` | 同搜索 SearchPage |
| 收藏夹 | `/favorite?page=&folder_id=0&o=mr` | `{list:[...], folder_list, total, count}` |
| 登录 | POST `/login` body `username=&password=` | 解密后 `{uid,username,coin,s,...}`；错误凭据 HTTP 401 |
| 收藏切换 | POST `/favorite` body `aid=` | toggle 逻辑 |
| 分类 | `/categories` | `{categories:[{id,name,slug,sub_categories}]}` |

单话本：album 的 `series=[]` 且 chapter id == album id（`is_single_album`）。多话本 series 数组直接就是全量目录（无分页）。

### 2.5 图片与封面
- 图：`https://{图床}/media/photos/{photo_id}/{img_name}?v={ts}`（2023-07 起不带 v 参数返回空数据；v 值本章固定即可）。
- 封面：`https://{图床}/media/albums/{aid}_3x4.jpg?v=1`。**无 UA 请求被拒（9B/空页）**→ 封面走 Glide 无书源 header，必须带 URL 选项：`...,{"headers":"{\"user-agent\":\"...\"}"}`（本版 okHttpStreamFetcher 的 AnalyzeUrl.getGlideUrl 支持；正文 img 因 MangaVH 设了 sourceOriginOption 会自动带书源 header，无需选项）。

## 3. 图片行块乱序还原（imageDecode）
算法（jasmine Rust 与 jmcomic-python 完全一致）：
```
aid = photo_id(章节id); fn = 图片文件名(无扩展, 如 00001)
if aid < 220980: rows=0(原图)
elif aid < 268850: rows=10
else:
  x = 10 if aid < 421926 else 8
  rows = (ord(md5hex(str(aid)+str(fn))[-1]) % x) * 2 + 2      # 取末字符 ASCII 码
rows<=1 → 不处理；gif → 不处理（Bitmap 会丢帧）
还原 = 把图片按高均分 rows 块（首块含 remainder），整块**倒序**：src_start_y=height-move*(i+1)-over → dst y 递增
```
Legado 落地：`ruleContent.imageDecode`（绑定 result=byte[]、src=URL、java/source；`BaseSource.evalJS` 自动带 jsLib 的 SharedJsScope → jsLib 函数可直接用）。用 Android 原生：`BitmapFactory.decodeByteArray` → `Canvas.drawBitmap(srcRect→dstRect)` 逐块拷贝（循环 ≤20 次，光栅化在 C++）→ `compress(PNG,100)` → `toByteArray()`。实测 1280x1790 webp 197KB：解码+重排+PNG 压缩共 ~1.7s，2.7MB。图片 URL 没有 `,{headers}` 选项时 decode 前 imgPattern 会吞属性——这里无碍见 §2.5。

**校验纪律**：md5 末字符取的是 **ASCII 码**（'9'=57 不是 9）；受 JS 环境 `%` 语义一致；rows 跨 Python/QuickJS/Rhino 三方复算必须一致（本轮 441923/00001 → rows=6 三端相同）。

## 4. Legado 书源架构四板斧
1. **规则内自建请求**：搜索/详情/目录/正文的 @js 规则统一走 jsLib `jmget(java,source,path)`（自生成 ts→带 token 头→解密→JSON.parse，401 换 ts 重试）。**根因**：解密的 ts 必须与请求 ts 绑定，依赖"header 生成 token 的 ts"会出现跨并发实例不一致导致 `SyntaxError: Unexpected token`（本轮 debug 实测踩中）——header 只负责让 Legado 主请求 200（check_source 友好），解析全走自建。
2. **列表协议**：bookList/chapterList 返回**JSON 字符串数组**（逐条 `String(JSON.stringify({...}))`），字段规则 `$.name` 纯键名 JSONPath（E/LT 双版通用）。
3. **kind 芯片**：`ruleBookInfo.kind` 用逗号分隔标签（点击=本源搜索该标签，官方原生能力）。
4. **线路按钮面板**：登录界面每线路一个按钮，点击=切换变量 + 测延迟 + longToast 结果。API 测速用 `GET /setting`（自建函数），图床测速用拉真实封面判 body>800B；测速函数与被测通道必须同构（self-contained）。

## 5. 踩坑清单（K1~K10）
- K1 参考旧项目的 API 域名必先实测存活（jasmine 默认主机已死，用 newsvr 解密获取现行域名池）。
- K2 无 token → 401；`java.post` 对 401 抛 HttpStatusException（catch 后转 toast）。
- K3 header 的 `<js>` 求值环境没有 jsLib（BaseSource.getHeaderMap 独立 evalJS），自依赖常量须内联。
- K4 jsLib 顶层函数**不能闭包读全局 source**（显式传参 jmget(java,source,...)）。
- K5 `bookSourceUrl` 域名与图床跨域：登录头同源保护（isLoginHeaderSite），跨域图床靠封面 URL 选项 headers。
- K6 `searchUrl` 静态主域名即可——解析不走它；发现页 URL 的 `{{page}}` 会被替换。
- K7 imageDecode 顶层不可 `return`（非函数体），用 IIFE 包裹。
- K8 Java 字符串返回必须 `String()` 包裹后再 `.length/.charCodeAt`（java.lang.String 无 .length 属性）。
- K9 `exploreUrl` URL 不能匹配 bookUrlPattern（否则发现条目被当详情解析）。
- K10 ts 是全局变量时并发会错位——本架构 ts 在 jmget 内每次自控，天然免疫（header 半固定 ts 仅用于主请求保 200）。

## 6. 验证方法论
- 真机探针（eval_js/空白源）：域名 DNS 探测 → /setting 带 4 头 → AES 解密比对明文 → album/chapter/search 全接口。
- 行重排算法：Python 端算 rows → App 端 jmnum 复算 → 三方一致才上线。
- imageDecode 模拟：jsoup 取 bytes → eval(规则IIFE) → 校验 PNG 魔数(137,80,78,71) + 耗时。
- `debug_source` 关键字/`::URL` 覆盖搜索与发现模板、单话与多话本。
- `check_source` 官方校验必须 1/1；checkKeyWord 选结果非空的词（MANA）。
## 7. 跨版本（legado-team / legado-E）兼容要点（260927 实测）
- ★**E 版(Luoyacheng/legado-E) `java.get/post/head` 第三参是 `Map<String,String>`**（LT 版是 JSON String），返回 jsoup `Connection.Response`；带自定义头的 GET 两版共同通道 = **`java.connect(url, headerJson)` → StrResponse**；POST 用双派发（先 String 版、catch 后 HashMap 版）。
- E 版 `source.put/get(key)` 存在（`CacheManager.put("v_{key}_{k}")` 返回 String）；header 支持 `<js>`；imageDecode/coverDecodeJs 原文 evalJS（禁 @js: 前缀两版同）；DecompressInterceptor 两版同构（书源 header 禁手写 Accept-Encoding 两版同）。
- E 版 useweb 桥 `WebJsExtensions.post(url, body, header:String)` 与 LT 同签名，收藏类按钮可双用。
- 症状对照：E 版「测速失败 6ms」= 找不到方法（签名不匹配），不是网络问题。

---

## 8. v21（261214）：官方「图片分流」落地 + 更新路线补全（jasmine/jenny 对照）

### 8.1 图片来源对照 —— jasmine/jenny 的 `network_shunts.dart` 与 Rust 端
开源实现（`ComicSparks/jasmine` 的 Flutter 层 `lib/configs/network_shunts.dart` + `niuhuan/jenny` 的 `native/jmcomic-rs`）把网络分成**两条独立分流**：

| 分流 | 变量名 | 取值 | 说明 |
|---|---|---|---|
| API 分流 | `api_host` | `1..4` | 主站 API 域名（`www.cdnutc.club / .cc / www.cdngwc.net / .club`） |
| 图片分流 | `cdn_host` | `1..2`（jenny 老版）→ `app_img_shunt=1..4`（新 APK） | 图床域名 |

**关键实现细节**（`jmbackend/src/lib.rs`）：
```rust
let cdn_host_db = load_property("cdn_host").await?;
CLIENT.set_cdn_host(match cdn_host_db.as_str() {
    "1" => Some(CdnHost::Proxy1), "2" => Some(CdnHost::Proxy2), _ => None });
```
`None` = 随机挑一个（`random_cdn_host()` 在 `[Proxy1, Proxy2]` 里 `choose`）——**所以「不指定」不是"用默认"，而是"每次随机"**。这点很重要：书源里"自动"要按"不干预"实现，不要自己塞一个默认域名。

### 8.2 新 APK（2.1.14）的图片分流是**请求参数**，不是本地映射
从 `lib/arm64-v8a/librust.so` 的 `.rodata`（file offset `0x1b7466`）dump 出：
```
... newsvr-2025.txt ; app_img_shunt folder_name ...
```
即 `app_img_shunt` 是接口参数。实测 `GET /comic_read?id=X&app_img_shunt=N`：

| shunt | 返回的图片域名 |
|---|---|
| 不传 | 随机（`cdn-msp.jmapiproxy3.cc` / `cdn-msp.jmapiproxy1.cc` / `tencent.jmdanjonproxy.xyz` / ...） |
| 1 | `tencent.jmdanjonproxy.xyz`（也有 `cdn-msp.jmapiproxy3.cc` / `cdn-msp3.jmapiproxy3.cc`） |
| 2 | `cdn-msp.jmapiproxy3.cc` / `cdn-msp.jmdanjonproxy.vip` / `cdn-msp.jmdanjonproxy.xyz` |
| 3 | `cdn-msp2.jmapiproxy1.cc` / `cdn-msp12.jmdanjonproxy.xyz` |
| 4 | `cdn-msp3.jmapiproxy3.cc` / `cdn-msp3.jmdanjonproxy.vip` |
| 5 / 6 / 0 | 也有返回，但官方 setting 的 `app_shunts` 只声明 4 档，5+ 属未公开档 |

⚠ **同一个 shunt 号多次请求返回的域名也不完全固定**（服务端在这一组里轮换）。所以书源侧必须做「请求带 shunt + 返回后统一改写域名」两层，只靠 shunt 号无法锁定单一域名。

`GET /setting`（AES 解密后）能拿到两个有用的东西：
```json
{ "img_host": "https://cdn-msp3.jmapiproxy3.cc",
  "app_shunts": [{"title":"圖源1","key":1}, ..., {"title":"圖源4","key":4}],
  "base_url": "https://www.cdnutc.cc", "cn_base_url": "https://www.cdnutc.cc" }
```
`img_host` 是官方当前推荐的图床，`app_shunts` 长度就是可用档数——**分流档数要跟着 setting 走，不要硬编码 4**。

### 8.3 图床域名实测（2026-12，中国大陆家宽，LT 版 java.head）
| 域名 | HEAD 结果 | 备注 |
|---|---|---|
| `cdn-msp.jmapiproxy1.cc` | 200 image/jpeg 47146B ~180ms | 最快，作默认 |
| `cdn-msp2.jmapiproxy1.cc` | 200 ~650ms | |
| `cdn-msp2.jmapiproxy3.cc` | 200 | |
| `cdn-msp3.jmapiproxy1.cc` | 200 | |
| `cdn-msp3.jmapiproxy3.cc` | 200 | |
| `cdn-msp.jmapiproxy3.cc` | 200 | |
| `cdn-msp.jmdanjonproxy.vip` | 200 ~650ms | |
| `cdn-msp3.jmdanjonproxy.vip` | 200 | |
| `cdn-msp.jmdanjonproxy.xyz` | **TLS 握手失败** | 不放进默认表 |
| `cdn-msp12.jmdanjonproxy.xyz` | **TLS 握手失败** | 同上 |
| `tencent.jmdanjonproxy.xyz` | **TLS 握手失败** | 同上 |
| `cdn-msp2.jmdanjonproxy.vip` | **TLS 握手失败** | 同上 |

注意：这些 `.xyz` / `.vip` 域名在 curl（Linux）下能 200，但在 Android 上 `SSLHandshakeException: SSL handshake aborted`——**PC 端能通 ≠ 手机能通**，图床表必须用真机验过。

### 8.4 三个必须踩的坑

**坑 1：`java.head` 在 jsLib 函数里是 object，不是 function**
```js
// jsLib 共享作用域里：
typeof java        === 'object'
typeof java.head   === 'object'   // ← 不是 'function'！
typeof java.connect=== 'function'
```
原因：jsLib 跑在 `SharedJsScope`，那里的 `java` 不是规则作用域的 `JsExtensions` 实例，Rhino 把它的方法包成了 `NativeJavaObject`。在规则（@js）里直接 `java.head(...)` 没问题，但**一旦写进 jsLib 的函数体，调用就抛 `TypeError: head 不是函数，它是 object`**。

更隐蔽的：把 `java.head` 赋值给变量或作为返回值传出函数外，也会变成 object：
```js
function headFn(){ return java.head; }        // 返回后 typeof === 'object'
var hd = java.head;                            // 赋值后 typeof === 'object'
```
✅ 唯一稳的写法：**在要用它的那个函数体里直接调用**，不赋值、不返回、不跨作用域：
```js
function cdnPing(h){
  try { var r = java.head(url, hdr, 6000); }   // 直接调，可以
  catch(e){ r = J().head(url, hdr, 6000); }    // 兜底也直接调
}
```
或干脆绕开 jsLib 的 `java`，走纯 Java 类（**推荐**，与作用域无关）：
```js
var u = new Packages.java.net.URL('https://' + host + '/media/albums/1233386.jpg');
var conn = u.openConnection();
conn.setRequestMethod('HEAD');
conn.setConnectTimeout(6000); conn.setReadTimeout(6000);
conn.setRequestProperty('User-Agent', UA);
var code = conn.getResponseCode();      // 200
conn.getContentType();                  // image/jpeg
conn.getContentLength();                // 47146
```

**坑 2：`java.connect()` 失败时也返回 200，body 是异常文本**
```
probe('no-such-host-xyz.invalid')
→ code=200 bodyLen=2829 head="io.legado.app.lib.cronet.CronetUnavailab..."
```
`AnalyzeUrl` 会把 `UnknownHostException` / `SSLHandshakeException` 的文本当成正常响应体塞进 StrResponse，`code()` 仍是 200。**只看 code 会把死域名判成活的**。测速必须同时看 `Content-Type` 是不是 `image/*`、`Content-Length` 是否 > 1KB（或 body 长度）。

**坑 3：`SR()` 在登录面板/按钮里取不到 source**
`source` 在 eval 沙箱里可能不存在（`typeof source === 'undefined'`），这时 `SR()` 返回 null，所有 `put/get` 静默失效（`setCdnHost` 写了但读不到，表现为"点了按钮没反应"）。
✅ 修法：`SR()` 兜底走 `java.getSource()`（登录按钮里 `java` 是 `SourceLoginJsExtensions`，带 `getSource()`）：
```js
function SR() {
  if ($S) return $S;
  try { if (typeof source !== 'undefined' && source) return source; } catch (e) { }
  try {
    if (typeof java !== 'undefined' && java && typeof java.getSource === 'function') {
      var s0 = java.getSource(); if (s0) return s0;
    }
  } catch (e2) { }
  try { if (typeof source !== 'undefined') return source; } catch (e3) { }
  return null;
}
```
验证方法：`eval_js` 里先 `jmi(java, java, null, '')` 把 java 灌进 `$J`，再调 `SR()` —— 之前是 null，加了 getSource 兜底后返回 object。

### 8.5 落地方案（v21 实际做法）
```
变量：
  jm_cdn   = 选中的图床域名（空 = 自动/不干预）
  jm_cdns  = 图床表 JSON（更新后按延时排序）
  jm_cdnms = {域名: 延时ms} JSON（供「当前图床」显示）
  jm_shunt = app_img_shunt 编号 0..N（0 = 不传）

请求层：reqTry() 里，若 shuntNo()>0 且 query 里没有 app_img_shunt，就追加
返回层：jmContent() 逐张图 rwCdn() 改写域名；cover() 也用 imgHost()
按钮：
  更新图床   = 内置表 ∪ setting.img_host → 逐个 HEAD 测速 → 按延时排序存表
  换图床     = 在 [自动, ...图床表] 里循环
  当前图床   = 显示 ●当前 + 各条延时（用缓存，不重复测）
  切官方图源 = 在 0..SHUNT_MAX 里循环（SHUNT_MAX 跟着 setting.app_shunts 长度）
  一键更新   = 线路表 + 图床表一起刷（对应官方「更新分流」）
  图床域名 + 用这个图床 = 手动填自定义域名（反代），留空回自动
```

### 8.6 顺手修掉的隐藏 bug：weekday 类目解析错数据源
发现页 `weekday` 类目的 `exploreUrl` 打的是 `/week`，但 `/week` 返回的是**期数表**（`{"categories":[{"id":"270","time":"2026第269期..."}]}`），不是书目列表。原代码 `fromResult()` 解出来当列表用 → 0 条 → 弹诊断卡。
✅ 修法：`weekday / random / promote` 这三类的 exploreUrl 一律**丢弃 result**，强制自己发对应接口：
```js
if (kind === 'weekday' || kind === 'random' || kind === 'promote') d = null;
if (!d) {
  if (kind === 'weekday') r = req('week/filter', 'id=' + encodeURIComponent(weekId(arg)) + '&page=' + page);
  ...
}
```
`weekId('new1')` → 先 `req('week')` 拿 `categories[0].id`（当期），再 `week/filter?id=270&page=1` → 20 条。

### 8.7 更新路线补全（v21）
| 项 | v20 | v21 |
|---|---|---|
| APPVER | 2.1.12 | **2.1.14**（对照 APK `librust.so` 的 `Tokenparam` 字符串） |
| 官方线路表地址 | 2 个（香港 c02 / 新加坡 c01） | **3 个**（+ 北京 c03 `bytepluses.com.cn`） |
| 发现页 / searchUrl | 写死 `https://www.cdnhjk.net/...` | `{{jmBase()}}/...`（跟随当前线路） |
| 图床 | 写死 `cdn-msp.jmapiproxy1.cc` | 8 条表 + 可切 + 可自定义 |

`jmBase()` 实现：
```js
function jmBase() {
  var h = ''; try { h = host(); } catch (e) { h = ''; }
  if (!h) h = HOSTS[0];
  return 'https://' + h;
}
```
exploreUrl 里 `{{jmBase()}}` 会被 Legado 的 `RuleAnalyzer.innerRule` 求值（`AnalyzeUrl.replaceKeyPageJs` 里 `{{...}}` 走 `evalJS`），所以能动态跟线路。**注意顺序**：`{{...}}` 先替换，`{{page}}` 后替换，两者可共存。

### 8.8 验证清单（本轮实测记录）
- `check_source` 1/1 通过
- 搜索 `1233386` / `沈清`：命中、书名作者封面标签全对
- 发现页：`latest`(80)、`categories/filter`(80)、`search?search_type=tag`(80)、`random_recommend`(30)、`week/filter`(20) 全部出数据
- 详情 / 目录（78 话、361 话、100 话）/ 正文（36 图、95 图、81 图、125 图）全通
- 图床：`DoRefreshCdns()` → 8/8 可达，按延时排序（169ms ~ 834ms）
- 图床切换：`setCdnHost` → `cover()` / `rwCdn()` 立即生效；`setShuntNo(2)` → 接口返回的域名跟着变
- 双端 LAN（LT 1122 / E 1125）保存并回读，jsLib / loginUi / exploreUrl / searchUrl / comment 逐字节一致

---

## 9. v22（261214）：详情页「显示评论」开关（toggle 类型实测）

### 9.1 需求
评论区默认压在简介下面（v20 起），但一打开就是满屏「我推荐这本书 1233386」和水军广告，
而且每进一次详情页要额外打 5 次 `forum` 接口。要能一键关掉。

### 9.2 Legado 的 `toggle` 类型怎么工作（源码级）
`loginUi` 里写：
```json
{"name":"显示评论","type":"toggle","chars":["✓ ","✗ "],"default":"✓ ","action":"cmToggle()"}
```
`SourceLoginDialog.rowUiBuilder` 的 `Type.toggle` 分支行为：
- 渲染成一个 `ItemFilletTextBinding`（胶囊文字），文字 = `chars[i] + name`
- `loginInfo[name]` 初始化为 `default ?: chars[0]`
- **点击**：`currentIndex = chars.indexOf(char)` → `nextIndex = (currentIndex+1)%chars.size`
  → `loginInfo[name] = 新字符` → `handleButtonClick(source, action, name, false)`
- 所以 action 脚本执行时，`loginInfo['显示评论']` **已经是新字符**了（不是旧值）
- 长按（>666ms）传 `isLongClick=true`，短按传 false

`RowUi` 校验（`LoginUiV2.isValid` 里 toggle 的要求）：
```kotlin
RowUi.Type.toggle -> !key.isNullOrBlank() && (value == null || value=="true"||value=="false")
                     && (action == null || action.isNotBlank())
```
⚠ 这是 **v2 格式**（`{"version":2,"rows":[...]}`）的校验，老格式（纯数组）走 `loginUi(json)` 直接
`GSON.fromJsonArray<RowUi>`，**不校验 key**，所以老格式的 toggle 不需要 `key` 字段，能正常渲染。
（v22 用的是老格式，实测正常。）

### 9.3 action 里怎么读 toggle 的新值
`handleButtonClick` 里：
```kotlin
source.evalJS("$loginJS\n$buttonFunctionJS") {
    put("java", sourceLoginJsExtensions)
    put("result", getLoginData(rowUis))   // ← MutableMap<String,String>，含 toggle 新值
}
```
`getLoginData()` 只把 `text/password` 从控件里读出来，**toggle/select 的值来自
`viewModel.loginInfo`**（点击时已写入），两者 `putAll` 合并。所以：
```js
var In = lgInput();              // 内部会读 result（$IN）→ source.getLoginInfoMap()
var v = S(In('显示评论'));        // '✓ ' 或 '✗ '
```
✅ 用 `chars` 里的字符判定，不要用 `true/false`（Legado 存的是字符本身）。

### 9.4 状态持久化：双写（面板字符 + 书源变量）
```js
function cmOn() {
  // 1) 面板字符优先（用户最后点的是它）
  try {
    var In = lgInput();
    if (In) {
      var v = S(In('显示评论'));
      if (v.indexOf('\u2717') > -1) return false;   // ✗
      if (v.indexOf('\u2713') > -1) return true;    // ✓
    }
  } catch (e0) { }
  // 2) 退回落盘变量
  var s = ''; try { s = S(lgGet('cmt')); } catch (e) { s = ''; }
  return s !== '0';
}
function cmSetOn(on) { lgPut('cmt', on ? '1' : '0'); return on; }
```
为什么要双写：
- 面板字符存在 `loginInfo`（书源登录信息 JSON），**换设备/重装会跟着书源备份走**，但不点开面板读不到
- `source.put('jm_cmt')` 存在 `CacheManager`，`jmIntro()` 每次都能读到，**但不会随书源导出**
  （`BookSource` 数据类没有 `variable` 字段，导出走 `GSON.toJson(BookSource)`）
- 两个一起用：日常靠变量，用户刚点完靠面板字符，谁也不掉链子

### 9.5 关掉评论要连请求一起省
只隐藏文本不够 —— `cmBlock()` 会先 `cmFetch()` 打 5 次 forum。所以判断要包住整块：
```js
if (o.intro) { L.push(biEmpty()); L.push(o.intro); }
if (cmOn()) {                       // ← 整块跳过，一次请求都不发
  var cm = '';
  try { cm = cmBlock(o.id); } catch (e1) { cm = ''; }
  if (cm) { if (L.length) L.push(biEmpty()); L.push(cm); }
}
```
`cmToggle()` 里点完顺手 `J().refreshBookInfo()`，详情页立刻重算（不用手动下拉）：
```js
function cmToggle() {
  var In = lgInput();
  var v = S(In('显示评论'));
  var on;
  if (v.indexOf('\u2713') > -1 || v.indexOf('开') > -1 || v === '1') on = true;
  else if (v.indexOf('\u2717') > -1 || v.indexOf('关') > -1 || v === '0') on = false;
  else on = !cmOn();
  cmSetOn(on);
  say(on ? '已开启评论显示（下拉刷新详情页生效）' : '已关闭评论显示（下拉刷新详情页生效）');
  try { J().refreshBookInfo(); } catch (e) { }
  return '';
}
```

### 9.6 验证记录
| 步骤 | 结果 |
|---|---|
| `cmSetOn(false)` → `lgGet('cmt')='0'` → `cmOn()=false` | ✅ |
| 关闭后 `debug_source https://.../album?id=1233386` | 详情简介止于正文，**无【评论】段** ✅ |
| `cmSetOn(true)` → `cmOn()=true` | ✅ |
| 开启后同 URL 调试 | 【评论】44/44 + 完整楼层 ✅ |
| `lgMapGet('显示评论', {'显示评论':'✗ '})` | `'✗ '` 正确取到 ✅ |
| 双端 LAN 回读 jsLib/loginUi/exploreUrl/searchUrl/comment | 逐字节一致 ✅ |
| `check_source` | 1/1 ✅ |

### 9.7 坑
- **别在 toggle 的 action 里读 `result` 当旧值**：Legado 是"先改 loginInfo 再执行 action"，
  读到的永远是新值；想取反必须自己 `!cmOn()`（而 `cmOn()` 也会读到新值，所以只在
  "取不到字符"时才用取反兜底）。
- **`chars` 建议带尾随空格**（`"✓ "`），否则 `✓显示评论` 会黏在一起。
- 老格式 loginUi 数组里 `toggle` **不要写 `key` 字段**（v1 解析不认，写了也无害，但容易和 v2 混淆）。
