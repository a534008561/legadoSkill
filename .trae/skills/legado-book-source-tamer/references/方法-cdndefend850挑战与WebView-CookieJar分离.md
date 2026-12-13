# 方法：cdndefend JS 挑战求解 + WebView Cookie 与 CookieJar 分离（网飞猫 ncat30 订阅源）

> 261213 网飞猫（https://www.ncat30.com）视频订阅源实战。
> 两个以前没出现过的新堵点：① 850 状态码 + 非标准 sha1 工作量证明；② 自绘播放器页面内同源 XHR 永远拿 850。

---

## 1. ★新坑一：HTTP **850** 状态码（不是 403/503）

站点 `cdndefend` WAF 用**非标准 HTTP 状态码 850** 返回挑战页：

```
HTTP/2 850
content-length: 6499
<!DOCTYPE html><html><head><meta charset='UTF-8'>
<title>Protected by cdndefend, verifying your browser...</title>
```

判据与影响：

| 通道 | 表现 |
|---|---|
| `java.ajax` | **不抛异常**，正常返回 6499B 挑战页字符串（OkHttp 把 850 当普通响应） |
| `java.connect(...).code()` | 能读到 `850` |
| `java.get`（jsoup） | 同样返回挑战页正文 |

⇒ **绝不能用 `code()==200` 判活**，也不能用 `length>500` 判活（挑战页 6499B 比很多真页面还大）。
唯一可靠判据：正文里有没有 `cdndefend` / `verifying your browser`：

```js
function NC_isChal(t){
  var s=String(t||''); if(!s) return false;
  var head=s.substring(0,900);
  if(head.indexOf('cdndefend')>=0) return true;
  if(head.indexOf('verifying your browser')>=0) return true;
  if(s.length<9000 && head.indexOf('Protected by')>=0) return true;
  return false;
}
```

★ 注意 `s.length < 9000` 这个上界：正常页面 76~544KB，挑战页固定 6499B；不加长度上界时，
任何正文里出现 "Protected by" 广告文案的真页面都会被误判。

---

## 2. ★新坑二：sha1 工作量证明（**比对位置由首字符决定**）

挑战页尾部：

```js
const a0_0x2a54=['231037D759972E3EA44694862DFBCFDD3A394421','cdndefend_js_cookie=','array'];
let c=a0_0x4457('0x2');          // 40 位大写 hex
let n1=parseInt('0x'+c[0x0]);    // ★ 首字符的 hex 值 = 比对下标
while(true){
  let s=s1['array'](c+i);        // sha1( c + i ) 字节数组
  if(s[n1]===0xb0 && s[n1+1]===0xb){ document.cookie='cdndefend_js_cookie='+c+i+'; path=/'; break; }
  i++;
}
```

要点：

- **`n1` 是 c 的第一个 hex 字符的值**（本例 c 以 `2` 开头 ⇒ n1=2），不是固定 0、不是末位。
  照抄别人写死的下标必失败。不同 c 的首字符不同 ⇒ 每次求解下标都变。
- 目标是 **两个连续字节 `0xB0, 0x0B`**（小端 `0x0bb0`）。
- `s1.array(x)` 是 **字符串按 UTF-16 code unit 截低 8 位**后做 sha1（`c+i` 全是 ASCII，等价 UTF-8）。
- 解出的 cookie 值 = **原串 c + 递增数字**，写入 `cdndefend_js_cookie`。
- 实测迭代 84,498 次命中，Rhino 里约 1s；设 400000 次上限足够（本次从未超 1.2s）。

Legado 内实现（`java.digestHex(str, 'SHA-1')` 返回 hex，注意**参数顺序是 (data, algo)**）：

```js
function NC_solve(java, html){
  var m=/const\s+a0_0x2a54\s*=\s*\['([0-9A-Fa-f]{20,80})'/.exec(String(html||''));
  if(!m) return '';
  var c=m[1], n1=parseInt(c.charAt(0),16), p=n1*2;
  for(var i=0;i<600000;i++){
    var hex=String(java.digestHex(c+i,'SHA-1'));       // ★ (data, algo)
    if(hex.length>=p+4 && hex.substr(p,4)==='b00b') return c+i;
  }
  return '';
}
```

坑：`java.digestHex('SHA-1','abc')` 会抛
`NoSuchAlgorithmException: no such algorithm: abc for provider BC`（把 abc 当算法名）——
**签名是 `digestHex(data, algorithm)`**，不是 `digestHex(algorithm, data)`。

---

## 3. ★★★新坑三：WebView 的 Cookie 与 OkHttp CookieJar **不共享**

这是本次最大的坑，现象极隐蔽：

| 通道 | 带挑战票据时 |
|---|---|
| `java.ajax`（OkHttp + CookieJar） | 200，130KB 真页面 ✅ |
| `cookie.setCookie()` 后 `java.getCookie()` | 能读回票据 ✅ |
| **正文页内 `XMLHttpRequest` 同源 GET** | **850 挑战页 6499B** ❌ |

根因：`WebViewActivity` 只在**页面加载结束时**才
`CookieStore.setCookie(url, CookieManager.getCookie(url))` 做**单向**回写（WebView → CookieJar）；
CookieJar 里的票据**不会**自动进入 WebView 的 CookieManager。自绘播放器页面跑在 WebView 里，
页面内的 XHR 用的是 WebView Cookie 存储 ⇒ 没有票据 ⇒ 850。

**解法（本次采用）**：`preloadJs` 里把票据同步写进 `document.cookie`：

```js
// preloadJs
try { window.__NC_JAVA = java; window.__NC_SRC = source; window.__NC_CACHE = cache; } catch (e) {}
try {
  var host = 'https://www.ncat30.com';
  try { host = String(source.get('nc_host') || '') || host; } catch (e0) {}
  var ck = '';
  try { ck = String(java.getCookie(host.replace(/\/+$/,'') + '/')); } catch (e1) {}
  var m = /cdndefend_js_cookie=([0-9A-Fa-f]+)/.exec(ck);
  if (m) { document.cookie = 'cdndefend_js_cookie=' + m[1] + '; path=/'; }
} catch (e2) {}
```

实测：写入后同一页面同源 XHR → **200 + 794KB 播放页**，`m3u8` 直接可取。

★ 推论（可复用）：**任何"CookieJar 里明明有票、页面内请求却要验证"的站，都是这个分离问题**，
不要浪费时间怀疑 UA/Referer/TLS。

---

## 4. header 里绝对不能发请求（递归）

第一版把「挑战求解」写进 `header` 的 `<js>` 里（想"每次请求自动带票"），结果：

```
header(<js>) → NC_ensure → java.ajax → AnalyzeUrl 初始化 → source.getHeaderMap() → header(<js>) → ...
```

`AnalyzeUrl.init` 里 `headerMapF ?: source.getHeaderMap()` 是**同步**调用的，ajax 又新建 AnalyzeUrl
⇒ 无限递归。现象是**整个列表加载卡死 10s+ 然后返回挑战页**（本机 WS 实测 10.2s）。

正解：

- `header` 只拼**静态头** + 从 `java.getCookie()` 读**已有**票据（只读，不发请求）。
- 求解与重取统一放在 `ruleArticles` / `ruleContent` 的 `@js` 里（那里 `java` 是 AnalyzeRule，ajax 安全）。

```js
// header（只读 CookieJar，不发请求）
var tk=''; try{ tk=String(java.getCookie(host+'/')); }catch(e){}
var m=/cdndefend_js_cookie=([0-9A-Fa-f]+)/.exec(tk);
if(m){ h['Cookie']='cdndefend_js_cookie='+m[1]; }
```

★ 但注意：**显式写 `Cookie` 头会与 CookieJar 合并**（`AnalyzeUrl.setCookie()` → `mergeCookies`），
写死旧票不会覆盖新票，所以最稳的写法是**header 完全不写 Cookie，全靠 CookieJar**
（`enabledCookieJar=true` 时 `setCookie()` 会自动补）。本次最终就是这样。

---

## 5. 站点结构速查（ncat30，供改版对照）

| 用途 | URL / 结构 |
|---|---|
| 列表卡片 | `<a href="/detail/{id}.html" class="v-item">`，标题在 `.v-item-title`（**有 3 个同名节点，前后两个 `display:none` 是伪域名广告**，取中间可见那个） |
| 列表信息 | `.v-item-bottom span` = `更新至第01集` / `全14集` / `完结`；`.v-item-top-left span` = `豆瓣:8.0分` |
| 搜索结果 | `<a class="search-result-item">`，标题 `.title`，标签 `.tags span`，类型 `.search-result-item-header div` |
| 榜单 | `<a href="/detail/{id}.html" class="rank-row">`，`.rank-row-title` / `.rank-row-sub-title` / `.rank-row-num` |
| 分类库 | `/show/{cid}-{类型}-{地区}-{语言}-{年份}-{排序}-{页码}.html`，**空段必须留连续 `-`**；排序 1综合 2最新 3最热 4评分 |
| 频道页 | `/channel/{cid}.html`（**无分页控件**，只有 3 个推荐区块，别拿它当分页入口） |
| 今日更新 | `/new/{page}.html`，24 条/页，`page-item-next` 齐全 |
| 详情页 | `.detail-title strong`（同样夹伪域名，取可见的）、`.detail-pic img[data-original]`、`.detail-desc`、`.detail-tags-item`、`.detail-info-row-side/-main` |
| 线路 | `<a href="#" class="source-item">` × N，内含 `.source-item-label` / `-sublabel` / `-num`（集数） |
| 剧集 | `<div class="episode-list">` **与线路一一对应、按顺序出现**，内含 `<a class="episode-item" data-index="k"><span>第N集</span></a>` |
| 播放页 | `var playSource = { src: "https://…/index.m3u8?appId=ncat&sign=…&timestamp=…" }` 或 `src: "…"` 正则取 |
| 图片 | 主站 `/vod1/…` 直链 **403**；图床 `https://vres.jzxjlj.com` 或 `https://103.39.111.180:51050`（同路径）200 |
| 搜索 | `/search?k=&t=&page=`；`t` 从**任意页面** `<input name="t" value="…">` 取，可跨关键词/跨页复用（短时）；无 `t` 时返回 0 条空壳页 |

★ 剧集对应线路这个结构必须按「第 i 个 `.episode-list` ↔ 第 i 条线路」配对，不能只取第一个列表：
本次《新还珠格格》20 条线路 × 98 集 = 1960 条剧集，只取第一个会丢 95%。

---

## 6. 播放链路（m3u8 可跨域直连）

- 播放页 m3u8 **带签名与 `timestamp`**（本次 timestamp 在 6 天后仍有效，但不能假设），必须实时取。
- m3u8 与 `.ts` 分片均返回 `access-control-allow-origin: *`，**hls.js 可跨域直连，不需要自定义 Loader**。
- m3u8 里的分片是**相对路径**，hls.js 会自动按 m3u8 的 URL 解析，正常。
- m3u8 首跳是 302 到另一台 IP（同一证书 SAN 覆盖整段 `142.248.96.64-126`），hls.js 跟随正常。
- 实测 LT：`readyState=4`、`duration=2831s`、`currentTime` 递增、`error=null`。

---

## 7. 发现页 sortUrl 用 `@js` 时必须**主动击穿 ACache**

订阅源 `sortUrl` 的整段 `@js:` 结果会被缓存（key = MD5(sourceUrl+sortUrl)）。
用户在面板切线路后，`source.put('nc_host', ...)` 生效了，但列表仍走旧域名。

解法（本次 loginUrl 里的 `NC_bumpSort()`）：

```js
function NC_bumpSort(){
  try{
    var cur=String(source.getSortUrl()||'');
    var base=cur.split('// v=')[0];
    source.setSortUrl(base + '// v=' + new Date().getTime());   // 末尾 JS 注释，改文本=改缓存 key
    return true;
  }catch(e){ return false; }
}
```

★ 注释必须写在 `@js:` 脚本**末尾**（`// v=时间戳`），不能写进脚本中间——中间注释会把后续代码注释掉。

---

## 8. 验证链（本次全绿）

1. 双端 LAN `/saveRssSources`（LT 1122 / E 1125）→ `getRssSource` 逐字段 md5 **ALL MATCH**
2. WS `/rssSourceDebug`（LT 1123 带 `legado.token.<base64url>` 子协议 / E 1126 只发 `{"tag":…}`）：
   列表 24 条 + 标题/时间/封面/链接全对 + 正文输出 26~149KB 播放器页面
3. 真机 `java.webView` / `webViewGetSource` 直接加载生成的播放器页面读 DOM 状态：
   - 线路 chips=20、剧集 chips=98、倍速点击 7 次 → `playbackRate=0.75`、剧集点第 5 集 → 选中态与标题同步
   - `readyState=4`、`duration` 正确、`currentTime` 递增、`overlay` 已隐藏
4. 大页面：1960 集详情页 → 页面 146KB、首集 m3u8 取出、播放正常
5. 面板按钮：发布页取线路（4 条：ncat30 + ncat21/22/23）、测速写入 ms、过盾（清票后从零求解成功）、检查状态

---

## 9. 踩坑清单

- K1 挑战是 **850** 状态码，`code()==200` 判活必假阴性。
- K2 sha1 比对下标 = **c 的首字符 hex 值**，写死下标必失败。
- K3 `java.digestHex(data, algo)` —— **数据在前、算法在后**。
- K4 `header` 的 `<js>` 里**不能发 ajax**，否则无限递归（表现为列表卡 10s 后返回挑战页）。
- K5 **WebView Cookie ≠ OkHttp CookieJar**，页面内 XHR 要自己 `document.cookie` 写票。
- K6 站点伪域名广告用**数学字母**（`𝕜𝕜𝕪𝕤𝟘𝟙.𝕔𝕠𝕞`），`charCodeAt` 落在 `0xD800-0xDBFF`（代理对）或 `0x1D00-0x1DBF`，据此过滤。
- K7 `.v-item-title` 有 3 个同名节点，前后两个 `display:none`，必须按 `display: none` 过滤取可见的。
- K8 剧集列表按线路**分块重复**出现，必须 i↔i 配对，不能只取第一个。
- K9 图片主站 403，必须换图床域（同路径）。
- K10 `sortUrl` 是 `@js` 时结果被 ACache 缓存，切线路后要改 sortUrl 文本击穿。
- K11 `ruleNextPage` 从 HTML 抓的链接带 `&amp;`，`NC_abs()` 里要先 `replace(/&amp;/g,'&')`。
- K12 沙盒内存只有 ~1.4GB 可用，大 HTML（544KB）+ 多进程会 OOM 被杀；验证重活尽量放真机 `eval_js`/`webView` 做。
