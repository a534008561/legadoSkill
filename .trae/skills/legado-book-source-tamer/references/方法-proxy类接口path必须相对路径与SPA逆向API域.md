# 方法：proxy 类接口 path 必须相对路径 + 从 SPA 逆向 API 域

> 沉淀日期：2026-11-27 ｜ 来源：2048ai2.com 麻豆短剧免VPN书源修复
> 关联：[方法-GFW-SNI封锁鉴别与绕过边界.md](方法-GFW-SNI封锁鉴别与绕过边界.md)、[方法-API发现与逆向.md](api-discovery-guide.md)

## 〇 一句话

两个高频坑，本次一站连中：
1. **主域被 SNI 封锁时，先逆向 SPA 的 JS 找独立 API 域**（可能可直连，免 VPN）。
2. **`/xxx/proxy?path=` 这类代理接口的 path 参数传"完整 URL"会静默返回空**，必须传相对路径。

---

## 一 从 Vue/Vite SPA 逆向 API 域（3 步）

现代 SPA 站（前后端分离）的主域常只托管静态页面，真实数据在独立 API 域。**主域被封 ≠ API 域被封**。

### 步骤

1. **抓首页原始 HTML**（境外出口如 firecrawl，因为主域在国内可能被 SNI 封），找入口 JS：
   ```html
   <script type="module" src="https://SITE/assets/index-XXXX.js"></script>
   ```
   同时 `<link rel="modulepreload">` 里会列出所有子模块名，供后续精确定位。

2. **抓入口 JS（rawHtml 格式）**，搜关键字：
   - `baseURL` —— axios 实例定义：`Ve.create({baseURL:"https://API域/api/v1"})`
   - `https://` —— 所有硬编码域名
   - `fetch(` —— 原生 fetch 调用
   ```
   grep -oE 'https?://[a-zA-Z0-9._/-]+' index.js | sort -u
   ```

3. **App 内验证 API 域可直连**：
   ```js
   java.ajax('https://API域/api/v1/categories')   // 返回 200 JSON 即通
   ```
   确认返回数据结构与旧源字段对得上（同一后端），即可把书源所有规则 URL 迁到 API 域。

### 子模块定位技巧
入口 JS 只含框架和路由。具体业务的 API 路径在子模块里：
- 搜索页 `SearchView-XXXX.js` → 搜 `/search` 的请求参数构造
- 短剧 `shortDrama-XXXX.js` → `we.get("/short-dramas/home")` 等端点
- 播放 `videoPlayback-XXXX.js` → m3u8 proxy 转换逻辑（`m()` 函数）

从路由表 `{path:"/search",component:()=>import("./SearchView-XXXX.js")}` 可精确找到模块文件名。

---

## 二 ★核心坑：proxy 接口 path 必须相对路径

### 现象
API 返回的字段是完整 URL：
```json
"videoUrl": "https://madou.ymkizv84.work/jpd/2026/xx/hash.m3u8",
"coverUrl": "https://madou.ymkizv84.work/jhimage/2026/xx/hash.webp"
```
站点前端会把它们转成代理请求。书源若照抄"完整 URL"作为 `?path=`：
```
/api/v1/m3u8/proxy?path=https%3A%2F%2Fmadou...%2Fjpd%2Fxxx.m3u8   → 返回【空字符串】
/api/v1/image/proxy?path=https%3A%2F%2Fmadou...%2Fjhimage%2Fxxx.webp → 返回【空字符串】
```
**静默失败**（HTTP 200 但 body 为空），debug 里看"获取成功"但实际无内容——极易误判为接口坏了。

### 正解：提取相对路径
前端 JS 的转换逻辑（本次 `videoPlayback-XXXX.js` 的 `m()` 函数）：
```js
// 站点源码：提取 pathname 去掉前导斜杠
i(t){return (t.pathname).replace(/^\/+/,"")}
m(t){... return `${origin}/api/v1/m3u8/proxy?path=${encodeURIComponent(n)}`}
```
书源里用**零反斜杠纯字符串**实现同样的 rel()：
```js
function rel(u){
  var i=u.indexOf('://');
  var p;
  if(i>=0){ p=u.substring(u.indexOf('/',i+3)+1); }
  else{ p=u; while(p.charAt(0)==='/')p=p.substring(1); }
  return p;
}
// 用：'/api/v1/m3u8/proxy?path='+encodeURIComponent(rel(videoUrl))
```
- 结果：`jpd/2026/xx/hash.m3u8`（相对路径）→ proxy 正常返回 m3u8 ✅
- 封面同理：`coverEncrypted=true` 时走 `/api/v1/image/proxy?path=`+相对路径才返回解密图；直接返回完整 URL 可能是加密图（显示花屏）。

### 判据：怎么知道要走 proxy？
- 直接请求完整 `videoUrl` → 若返回正常 m3u8/图片，无需 proxy。
- 若返回 `AccessDenied`（XML S3 风格）或空或加密数据 → 必须走 proxy，且 path 用相对路径。
- 前端 JS 里若有 `image/proxy`、`m3u8/proxy` 的转换函数，就是信号。

### 为何"完整 URL 返回空"
代理接口设计上只接受本站资源路径（防 SSRF），它会把 path 拼到内网 CDN 前缀。传完整 URL 会被当成非法资源名 → 返回空。这是服务端约定，不是 bug。

---

## 三 播放链路判断：标准 AES-128 HLS vs 需本地解密

proxy 返回的 m3u8 长这样：
```
#EXT-X-KEY:METHOD=AES-128,URI="https://key域/api/.../enc/key",IV=0x000...
#EXTINF:4.1,
https://ts域/jpd/xxx.ts?auth_key=...
```
- **Content-Type = `application/vnd.apple.mpegurl`**（标准 HLS）
- key 域、ts 域在 App 内可直连
- → **播放器原生支持 AES-128**（ExoPlayer 自动取 key 解密），ruleContent 直接返回 m3u8 URL 即可，**无需本地解密拼 TS**

对比需要本地解密的场景（见二进制响应还原经验）：分片伪装成 `.jpg`、容器不被播放器识别（3003）、file://m3u8 在 E 版 1004 —— 那种才需要 okhttp bytes + AES 解密 + JSON数组 file://。

**判定口诀**：标准 .m3u8 + key 可直连 + Content-Type 正确 = 直接交给播放器；伪装分片/容器不支持 = 本地解密。

---

## 四 本次完整逆向链路备忘（2048ai2）

| 项 | 值 |
|---|---|
| 被封主域 | 2048ai.xyz / 2048ai2.com（SNI RST） |
| API 域（可直连） | `https://mdaiapi.2346dv1m.work/api/v1` |
| 搜索 | `/videos/search?q=&page=&size=60` |
| 详情 | `/videos/{id}` / `/short-dramas/{id}?productId=1` |
| 目录 | 短剧详情内联 episodes（一次全量，前端 20 集分段只是 UI） |
| 播放 | `/m3u8/proxy?path=<相对路径>` → 标准 AES-128 HLS |
| 封面 | `coverEncrypted` → `/image/proxy?path=<相对路径>` |
| 发现 | `/short-dramas?sortBy=heat\|latest` + `/videos?categoryId=N` |

## 五 通用教训

1. SNI 封锁优先查"同服务独立 API 域"，不要急着判无解。
2. proxy 接口先小样本测"完整URL vs 相对路径"的返回差异，30 秒定性。
3. HTTP 200 + body 空 = 静默失败，比报错更危险，务必看 body 长度。
4. 零反斜杠 rel() 函数同时满足 MCP save_source 转义安全和 E 版 Rhino 兼容。
5. 视频源 ruleContent 返回 URL 交内置播放器前，先确认 Content-Type 和 key 域可达，别急着上 startBrowser（弹外部浏览器体验差）或本地解密（过度设计）。

---

## 六 261127 二次反馈坑：封面 Glide 域阻断 + 跨域加密 HLS 播放

### 坑A：图片在 java.ajax 能取、但书源封面不显示 = Glide 栈域阻断
- 现象：短剧封面 `madou.ymkizv84.work/hr-ai/...jpg`，`java.ajax` 返回 200 image/jpeg 8万字节，但 App 发现页封面空白；而搜索页封面（走 `mdaiapi/image/proxy`）正常。
- 根因：**java.ajax 走 OkHttp 栈，Glide 图片加载走另一套网络栈**（证书/UA/SNI 指纹不同），同一域名两栈可达性可能不同。
- 解法：把封面域名换成**已被 App 其它网络路径验证可达的同族域**。本次 ts 分片域 `acfan.ymkizv84.work` 在 OkHttp 和播放器都验证可达，用它替换图片域后封面正常。规则里用零反斜杠 `u.split('madou域').join('acfan域')` 替换。
- 诊断法：看 `get_http_logs` —— 若封面 URL 在日志里 200 但界面空白，说明规则没问题、是 Glide 栈阻断，换域即可；若日志里根本没有该封面请求，则是规则/缓存问题。
- 注意：`/image/proxy` 接口通常**只服务加密图**（`jhimage/` 前缀），对公开图（如 `hr-ai/`）返回 502/空——别强行让公开图走加密代理。

### 坑B：跨域 AES-128 HLS（三域分离 + 短时效 auth_key）内置播放器不稳，用 startBrowser
- 现象：`java.startBrowser` 弹系统播放器能播，但 ruleContent 直接返回 m3u8 URL 给内置 ExoPlayer 不播。
- 本次 HLS 结构：m3u8 在 API 域 `mdaiapi`、key 在 `gwbe` 域、ts 分片在 `acfan` 域且带 `auth_key=<生成时刻时间戳>-签名`（短时效）。
- 根因组合：①key 跨域（带 Origin 时 gwbe 才返回 CORS 头，不带则不返回）；②auth_key 是请求时动态生成、短时效，Legado 缓存正文后重播用旧 URL 必失败。
- 解法：ruleContent 用 `java.startBrowser(url,'')` 弹系统播放器（每次实时请求 m3u8 拿新 auth_key），同时 `return url` 兜底。用户实证"弹窗视频都可以播放"。
- 判定口诀：**单一域名 + 无时效签名的标准 HLS** → 直接返回 URL 给内置播放器；**多域分离 + 动态 auth_key 签名** → startBrowser 弹系统播放器更稳。
- 不要把"内置播放器理论支持 AES-128"当成"一定播得动"——缓存时效和跨域是隐藏杀手，真机实证优先。

### 配套：正文缓存导致播放失效的通用防御
- 视频源正文 URL 若含时效签名（auth_key/token/expires），Legado 缓存正文后再次打开会用旧签名 → 播不了。
- 防御：ruleContent 里不缓存签名 URL，或在 startBrowser 前用 `java.ajax` 实时刷新一次 m3u8（拿新签名 URL）再弹——本源选 startBrowser 直接让系统播放器实时请求，天然规避。

---

## 七 ★★★ 261127 最终实测：封面是 XOR 加密图 + HTML 播放集数获取

### 坑C：Content-Type=image/jpeg 但图片字节是加密的
- 现象：短剧封面 `hr-ai/images/madou/*.jpg` 在 Glide 显示图裂，但 java.ajax/okhttp 都返回 200 image/jpeg 8万字节。
- 决定性诊断：用 okhttp 原生 bytes 看魔数——`cd e8 cd d0 2d 6a 3b 75`，**不是 JPEG 的 ff d8 ff e0**。图裂不是域问题，是图片本身加密！
- 逆向站点前端 JS（index-*.js）找到解密算法：
  ```js
  const Pc = new TextEncoder().encode("2020-zq3-888"), Db = 100;
  function Bb(e){
    const t = new Uint8Array(e);
    if (jb(t)) return t;                       // 已是明文图片则直接返回
    const n = Math.min(Db, t.length);          // 只解前100字节
    for (let r=0; r<n; r++) t[r] ^= Pc[r % Pc.length];  // 循环XOR
    return t;
  }
  ```
  验证：解后魔数变 `ff d8 ff e0 00 10 4a 46 49 46`（标准 JPEG）。
- Legado 正解：**`coverDecodeJs` 字段**（入参 InputStream=result，返回 ByteArray）：读全部字节，若魔数已是 JPEG/PNG/GIF/WEBP 则原样返回，否则前100字节 XOR key。零反斜杠。
- 通用教训：**封面不显示先查魔数**，别急换域/代理。Content-Type 是服务端声明，不代表字节真是那个格式。部分图床对整站图片做 XOR 混淆（只混淆前100字节破坏魔数，防止直接引用）。

### 坑D：HTML 播放器页在真实播放时取不到集数
- 现象：用户实测 HTML 播放器打开但没有选集按钮、video 图裂。
- 根因：`ruleContent` 里用 `book.bookUrl` 拿详情 API——**debug 模式可能未绑定 book，真实播放时 VideoPlay 传了 book，但本例仍失败**（可能 book 对象是搜索结果 SearchBook 而非完整 Book，bookUrl 不是详情 API）。
- 正解：**把短剧 ID 编码进目录章节 URL**：ruleToc 生成 chapterUrl 时附加 `&drama=<短剧ID>`（ID 从详情 API URL `short-dramas/<id>` 提取）；ruleContent 从 `baseUrl` 的 `drama=` 参数取 ID，自己拼详情 API URL：`/short-dramas/<id>?productId=1`。
- 配套：当前集定位要用 `bu.split('&')[0]` 去掉附加参数后再提取文件名，否则 `xxx.m3u8&drama=344` 匹配不到 videoUrl。
- 验证：第2集 `bu` 带 `&drama=344` → 提取 ID=344 → ajax 详情得 2集 → buFile 正确匹配 → cur=1（第2集）✅
- 通用教训：**视频源 ruleContent 不要依赖 book 变量的字段内容**，把所需标识编码进 chapterUrl 最稳。

---

## 八 ★★★★★ 261127 封面最终坑：Rhino 里 byte[] 的 typeof 陷阱

### 现象
coverDecodeJs 用 `typeof result.read==='function'` 判断 InputStream vs byte[]，发现页封面始终不显示，即使字节已下载 200。

### 根因（实测）
在 Rhino 里对 Java `byte[]` 访问**不存在的属性/方法**（`typeof result.read`）会**直接抛异常**：
```
InternalError: Java 类 "[B" 没有名为 "read" 的公共实例字段或方法
```
不是返回 `'undefined'`！所以兼容判断本身把整个 coverDecodeJs 搞崩，catch 返回 null → 封面空白。

### 正解：try-catch 包裹类型探测 + 兜底返回原 result
```js
var enc;var isStream=false;
try{var t=typeof result.read;isStream=(t==='function');}catch(e){isStream=false;}
if(isStream){ /* read循环读InputStream */ }else{ enc=result; }
// ... XOR解密 ...
}catch(e){return result}  // ★兜底：解密失败返回原字节，绝不返回null
```
两个关键点：
1. `typeof javaObj.method` 在 Rhino 可能抛异常（Java 类边界严格），必须 try 包裹
2. 解密失败兜底 `return result`（原图），不要 `return null`——null 会让 Glide 显示空白/图裂，而原图至少不比修前差

### 验证
- 实测 `typeof byte[].read` 抛异常被 catch → isStream=false ✅
- byte[] 直接 `enc.length`/`enc[i]` 可用 ✅
- XOR 魔数 `ff d8 ff e0` ✅
- 三端落库 check_source 通过 ✅
