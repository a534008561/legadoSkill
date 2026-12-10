# 越南 · Dịch Tiếng Hoa（dichtienghoa.net）— v12 WebView 页内 XHR 通道修复

| 项 | 值 |
|---|---|
| 书源文件 | `越南_Dich Tieng Hoa.json`（**v12 / 261210**，≈56 KB） |
| 站点 | 越南站 · 中文小说机翻/人工译（Nuxt3 SSR + Cloudflare） |
| 数据形态 | `/api/models/*` JSON API；列表不返回中文名，详情才有 |
| 书源特征 | 纯 API 源 · 三语切换 · 目录换源 · 正文自动重抓 · CF 过盾面板 |
| 方法论 | [方法-反爬绕过手段的AB对照与失效前提探针](../references/方法-反爬绕过手段的AB对照与失效前提探针.md) |
| 历史结论 | [方法-dnsIp绕过CF的TLS指纹拦截](../references/方法-dnsIp绕过CF的TLS指纹拦截.md)（其 dnsIp 结论已被 v11 推翻） |
| v12 方法论 | [方法-cf_clearance在但OkHttp仍403的WebView页内XHR通道](../references/方法-cf_clearance在但OkHttp仍403的WebView页内XHR通道.md) |

---

## 一、报障现象：两版各坏一半

同一份书源，两端表现完全不同：

| 版本 | 现象 |
|---|---|
| **Legado-E** | 过盾后列表能出书；**部分书名是越南文**；打开详情页提示 **「本站该书暂无章节」**，但实际目录有、正文也能正常读 |
| **Legado-Team** | 过盾后**列表直接为空**，调试日志：`列表解析失败 head=<!DOCTYPE html><html lang="en-US"><head><title>Just a moment...</title>...` |

四个现象（列表空 / 书名越文 / 谎报无章节 / 目录却正常），**实测只有一个根因**。

---

## 二、根因：`dnsIp` 从「解药」变成了「毒药」

旧版 v6~v10 的前提是「CF 按 TLS 指纹拦 OkHttp，必须带 `dnsIp` 走 Cronet」，
于是把 `dnsIp` 铺到了全部 7 条链路（searchUrl / exploreUrl / 详情 init / 目录 / 正文 / 登录 / 列表自愈）。

261208 复测，该前提已失效：

| 对照实验（交替 4 轮，7 个接口逐一） | 结果 |
|---|---|
| 裸请求（仅靠 `source.header` 的移动 UA + Origin + Referer） | **10/10 JSON** ✅ |
| 同一 URL 加 `dnsIp`（LT→Cronet / E→自定义 DNS） | **8/8 `Just a moment`** ❌ |

7 个接口逐一对照，全部 **7/7 全绿 vs 7/7 全红**：

| 接口 | 裸请求 | 加 dnsIp |
|---|---|---|
| `/api/models/story/{id}` 详情 | ✅ | ❌ |
| `/api/models/chapter?storyId=` 目录 | ✅ | ❌ |
| `/api/models/chapter/{cid}` 正文 | ✅ | ❌ |
| `/api/models/category` 分类 | ✅ | ❌ |
| `/api/models/story?q=` 搜索 | ✅ | ❌ |
| `/api/models/story?sort=` 发现 | ✅ | ❌ |
| `/` 首页 | ✅ 375 KB | ❌ |

**机制**：`dnsIp` 走 Cronet 时绕过了 OkHttp 的 CookieJar 注入路径，
已种下的 `cf_clearance` / `_csrfToken` 在 Cronet 连接上丢失 ⇒ CF 看到的是无票新连接 ⇒ 直接挑战。
实测佐证：同一 Cookie 串，`dnsip_withcookie → CF(5190B)`，`plain_withcookie → JSON(212B)`。

**UA 仍是硬门槛**（同一 URL 只换 UA）：

```
mobileUA  (Android Chrome) → JSON  ✅
desktopUA (Windows Chrome) → CF    ❌
noUA                        → CF    ❌
curlUA                      → CF    ❌
```

---

## 三、故障链路还原

### 3.1 LT 版列表全空

`bookList` 里旧版自愈逻辑：`裸请求失败 → 用 dnsIp 重放`。
但它的前置判断 `String(baseUrl).indexOf('dnsIp')<0` 在两版**走了不同分支**：

```
searchUrl 返回的 URL 尾部带 dnsIp 选项
  ↓  AnalyzeUrl 求值 {{...}} 后，baseUrl 里保留的是字面量
  ├─ LT：字面量含 'dnsIp' → 判断为「已带」→ 跳过自愈 → 直接请求（带 dnsIp）→ 被拦 → 列表空
  └─ E ：时序不同 → 判断为「未带」→ 走自愈 → 用 dnsIp 重放 → 也被拦
                          ↓
                    但 ajaxAll 补中文名分支恰好没带 dnsIp → 成功 → 部分书名出来
```

⇒ 这解释了「E 版有的书名是越南文」——不是补名逻辑坏了，是**主列表被拦、只有补名那条支路活着**。

### 3.2 E 版谎报「本站该书暂无章节」

```js
var det = jget('/api/models/story/'+cur);   // ← 内部带 dnsIp，被拦
if(!det || !det.id) return String(result||'');
```

`det` 为空 → 返回原 HTML → `intro` 里：

```js
var chapN = Number(...) || 0;        // 取不到 → 0
if(chapN === 0) out += '⚠ 本站该书暂无章节';   // ← 把网络故障谎报成业务状态
```

**这是本次最危险的一点**：失败被压成默认值 0，冒充「站点真的 0 章」。
用户看到「目录 1210 章」和「详情说暂无章节」并存，会判定书源坏了。

---

## 四、v11 修法

### 4.1 彻底删除 dnsIp，凭证头交给 `source.header`

```js
// header —— 只拼静态头 + 读 Cookie，绝不在 header 里发请求
<js>(function(){
  var H='https://dichtienghoa.net';
  var h={
    'User-Agent':"Mozilla/5.0 (Linux; Android 13, SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    'Accept-Language':'vi-VN,vi;q=0.9,zh-CN;q=0.8,en;q=0.7',
    'Origin':H, 'Referer':H+'/'
  };
  try{ var tk=String(java.getCookie(H+'/','_csrfToken')||''); if(tk) h['x-csrf-token']=tk; }catch(e){}
  return JSON.stringify(h);
})()</js>
```

```js
// searchUrl —— URL 选项只写 Accept（同名头会因 addHeader 追加变成重复头）
return 'https://dichtienghoa.net/api/models/story?q={{key}}&page={{page}}&pageSize=20,{"timeout":30000,"headers":{"Accept":"application/json"}}';
```

### 4.2 详情三态，失败不落默认值

```js
if(!det){
  h += '<div class="dth-chapn">-1</div>';   // -1 = 接口失败（哨兵）
  return h;
}
h += '<div class="dth-chapn">'+realCount+'</div>';   // 0 或正数 = 真实业务值
```

```js
// intro 三态分流
if(chapN === -1)      → '⚠ 详情获取失败：接口没返回数据，但目录与正文通常仍可打开'
else if(chapN === 0)  → '⚠ 本站该书暂无章节：站点侧章节列表为空'
```

### 4.3 bookList 自愈方向反转

```js
// 旧：裸请求失败 → 用 dnsIp 重放（错，dnsIp 必被拦）
// 新：裸请求失败 → 同 URL 原样重试 2 次 → 仍失败按真实原因写日志
for(var ri=0; ri<2 && (!o||!o.data); ri++){
  var r2=String(java.ajax(bu+',{"timeout":30000,"headers":{"Accept":"application/json"}}',35000)||'');
  ...
}
if(!o||!o.data){
  var why = isCF(raw) ? '被 Cloudflare 拦截，请点「🛡 一键过盾」后重试'
                      : '接口未返回有效数据（网络异常或站点限频），请稍后重试';
  java.log('◇列表解析失败：'+why+' head='+raw.substring(0,160));
}
```

### 4.4 保留 WebView 通道兜底

`DTH_wx()` 用 `webView:true + webJs(XHR)` 走浏览器栈，OkHttp 万一被拦时有后路。
注意 `webView` 通道请求**不进 OkHttp HTTP 日志**，排查时找不到 `/api/` 记录属正常。

---

## 五、站点 API 速查（v11 验证）

| 用途 | 接口 | 备注 |
|---|---|---|
| 搜索 | `GET /api/models/story?q=&page=&pageSize=20` | 单次 5~9 s（站点侧慢），**不返回 titleChinese** |
| 发现 | `GET /api/models/story?sort=updatedAt:desc&page=` | 同上，不返回中文名 |
| 分类 | `GET /api/models/category?page=1&pageSize=100` | 含 `__hidden__` 项，需过滤 |
| 详情 | `GET /api/models/story/{id}` | **只有这里有 titleChinese**、`_count.chapters` |
| 同名换源 | `GET /api/models/story?exactTitle=<越南原名>&pageSize=12` | 用**越南原名**查，用中文名查返回 0 条 |
| 目录 | `GET /api/models/chapter?storyId=&page=&limit=300` | 响应带 `total`，循环取全；`nextTocUrl` 返回 null |
| 正文 | `GET /api/models/chapter/{cid}` | 常为空缓存 |
| 正文重抓 | `POST /api/models/chapter/{cid}/refresh-content` body `{}` | 2~5 s 返回，服务端落缓存 |
| 已购 | `GET /api/models/user/chapter-purchases?storyId=` | 未登录返回 `[]` |

**API 门禁**：`/api/` 需 `Origin` 或 `Referer`（`source.header` 已带）；
`_csrfToken` 由首次访问首页种下，实测 GET 不强校验，保留作保险。

**中文名补查**：列表接口一律不返回 `titleChinese`，只有详情有（实测 20/20）。
`bookList` 对不含中文的条目用 `java.ajaxAll(urls, true)` 并发补查，写 `cache dthN_<id>`（7 天）。
实测首屏 20 本约 2~3 s，二次进列表 0 本（全命中缓存）。

---

## 六、实测结果（v11）

| 版本 | 搜索 | 发现 | 详情 | 目录 | 正文 |
|---|---|---|---|---|---|
| LegadoTeam（MCP debug） | 20 条 | 20 条 | 1210 章 | 1210 / 243 章 | ✅ 中文正文 |
| Legado-E（WS 1126） | 20 条 | 20 条 | 1210 章 | 1210 章 | ✅ 中文正文 |

- `check_source` 1/1 通过
- 双端 LAN 保存（1122 / 1125）并回读一致
- 0 章书（30009）仍正确提示「本站该书暂无章节」，与「接口失败」区分
- 换源按钮正常：664 → bookqq(1130) / uukanshu(1004) / 69shuba(567)
- 发现页分类 30 项（6 榜单 + 24 分类），空分类 `Thực tế` 主动跳过

---

## 七、这个案例的可复用结论

1. **任何反爬绕过手段都必须做「用 / 不用」交替对照**，单侧验证只能证明它不阻碍成功。
2. **旧结论要带失效前提一起存**，并给出探针代码；否则前提一变，全线崩塌且症状发散。
3. **接口失败绝不能落到默认值 0**，否则会把网络故障谎报成业务状态。
4. **双版本表现不同时，先查「哪一行走了不同分支」**，再怀疑底层；本次差异只是一次 `indexOf` 的结果。

---

## 八、v12（261210）：cf_clearance 在，OkHttp 仍 403

### 8.1 报障

登录面板「🛡 一键过盾」后，内置浏览器已经能打开站点首页；返回后搜索/发现列表仍为空，日志仍是 `Just a moment`。

### 8.2 实测矩阵（应用内 eval_js，同一书源身份）

| 通道 | 结果 |
|---|---|
| OkHttp + 书源 header（移动 UA/Origin/Referer/x-csrf-token） | **403 `Just a moment`** |
| OkHttp + `java.getWebViewUA()` | **403 `Just a moment`** |
| OkHttp + 桌面 Chrome UA | **403 `Just a moment`** |
| WebView 直接打开 API URL | 403 `API access forbidden from public`（站点门禁） |
| **WebView 首页/`robots.txt` 页内同源 XHR** | **200 JSON** ✅ |
| 同上，XHR 不带 `x-csrf-token`（详情/目录） | 403 `Invalid CSRF token` |

**根因**：CF 把 `cf_clearance` 绑定到 WebView 的 TLS/浏览器指纹；OkHttp 复用不了这张票。v11 的“点一键过盾后 OkHttp 直通”在当前站点失效。

### 8.3 v12 修法

1. 所有 API 规则改为 `api()`：**OkHttp 优先 → 失败自动走 `WX()`**。
2. `WX()`：`java.ajax(HOST+'/robots.txt', {webView:true, webViewDelayTime:300, webJs:...})`，页内同步 XHR，批量请求，返回 `status|responseText` 数组。
3. 引导页用 `/robots.txt`（比首页快约 1s）；`_csrfToken` 从 `java.getCookie` 读出后**内联**进 `webJs`，不依赖页面脚本。
4. 成功一次后写 `source.put('dthWvTs', now)`；30 分钟内优先 WebView，减少无效 OkHttp；30 分钟后自动再试 OkHttp。
5. 列表中文名补查改成**一次 WX 批量 11 个详情 XHR**（`ajaxAll` 并发在 CF 下全 403）。
6. 登录面板：`DTH_check` 分别报告 OkHttp / WebView；`DTH_pass` 过盾后打真实 API 复测，不再用首页 HTML 判断成功。

### 8.4 双端结果

| 版本 | 搜索 | 发现 | 详情 | 目录 | 正文 |
|---|---|---|---|---|---|
| LegadoTeam（MCP debug） | 20 条 | 20 条 | 1210 章 | 1210 章 / 5 次请求 | ✅ 中文正文 |
| Legado-E（WS 1126） | 20 条 | — | — | 1210 章 | ✅ 中文正文 |

- 双端 LAN 1122/1125 保存并回读 md5 一致。
- 搜索 20 条约 8s（站点搜索接口本身 5~9s）；中文名补查 11 本约 14s（站点详情接口慢）。
- 发现页 20 条约 0.8s（该次 OkHttp 直通）。

### 8.5 可复用结论

1. **有 `cf_clearance` ≠ OkHttp 能用**；必须打一个真实 API 看 JSON，不能看首页。
2. **WebView 直接导航 API 不行**，必须同源页内 XHR（带 Referer + `x-csrf-token`）。
3. **`/robots.txt` 可作轻量引导页**，但 CSRF token 要内联。
4. 所有规则统一 `api()` 兜底，避免只修搜索、详情/目录/正文继续 403。
