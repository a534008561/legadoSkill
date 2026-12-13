# 方法-订阅源动态线路发布页逆向与 HLS 正片提取（261124 黑料不打烊实战）

> 来源：黑料不打烊订阅源修复（视频无法播放 + 登录面板一键获取/测速/切换线路）
> 适用：LegadoTeam(LT) 与 legado-E 双版本订阅源；同类"发布页动态生成线路 + Typecho 正文内嵌 DPlayer"站点

## 一、发布页动态线路逆向（本次新方法论）

### 1. 发布页中转链识别
黑料不打烊发布页 `hlbdy1.com` 在本环境直连超时 → URL 内正文给出线索：
- `dbdy6.com` = JS 自动跳转中转页（`<a href="https://www.egntadag.cc/">加载中...</a>` + `location.replace`）
- `egntadag.cc` = 真身发布页（canonical 仍写 hlbdy1.com）
- 用户给的输入框默认 `hlbdy1.com`，面板代码必须包含**中转 fallback 链**：直连失败 → dbdy6.com → egntadag.cc

**通用经验**：发布页直连超时不要立刻判定站点失效；先看文章正文里的"最新地址"blockquote，通常是中转页或真身域名。

### 2. 内联 JS 动态线路算法
真身页线路不在 HTML 静态文本里（按钮显示 `.` 占位），而在内联 `<script>` 中：
```js
var baseTime = parseInt(new Date().getTime()/7200000, 10);  // 2小时种子
lineAry = Vx.map(Vx.range(1,3), () => location.protocol+'//'+words.random()+'.mgmggqra.cc');
backupLine= Vx.map(Vx.range(1,3), () => location.protocol+'//'+words.random()+'.ufucxvib.cc');
fixedLineFour = 'd1ihbodc92dp3a.cloudfront.net';
```
- `words` 是 306 个英文单词词表，`.random()` 按 baseTime 每 2 小时换一组前缀
- **面板获取线路时不要照抄随机逻辑**：用固定词（wiki/ability/abandon）生成稳定 6 条线路并 `source.put('hdFound', ...)` 持久化，保证 `viewName` 显示域名与 `action` 实际切换域名一致（否则用户点按钮切到别的域名，判为 bug）

### 3. 正则捕获组前导点坑（本次实锤）
```js
var m1 = /words\.random\(\)\s*\+\s*["']([^"']*mgmggqra\.cc)["']/.exec(raw);
// m1[1] = '.mgmggqra.cc'  ← 已含前导点！
var host1 = (m1 ? m1[1] : '.mgmggqra.cc').replace(/^\./, '');  // 必须先去掉
// 否则拼出 'https://wiki..mgmggqra.cc'（双点），全部线路不可达
```
**验证方法**：App 内 `eval_js` 直接跑正则看捕获组原文，不要凭直觉写拼接。

## 二、HLS 正片提取与广告过滤（视频无法播放根因）

### 1. 双根因
1. **广告 m3u8 混入**：页面 `data-config` JSON 里同时有 `video.url`（正片）、`video_ads_url`、`pre_ads[].url`、`post_ads[]`、`backend_video_ads_url`。旧源用通用正则 `/https?:[^'"]*?\.m3u8/g` 全抓 → 第一条是广告，播放器拿广告 m3u8 当正片。
2. **原生 `<video src=m3u8>`**：多数 Android WebView 不支持原生 HLS → 必须用 hls.js。

### 2. 正解：只取 `data-config.video.url`
```js
var cm = /data-config=['"]/.exec(body), guard = 0;
while (cm !== null && guard < 30) {
  var q = body.charAt(cm.index + cm[0].length - 1);   // 引号类型
  var vs = cm.index + cm[0].length;
  var ve = body.indexOf(q, vs);
  var cfg = body.substring(vs, ve).replace(/&quot;/g,'"')...;
  var vo = null; try { vo = JSON.parse(cfg).video; } catch(e) {}
  if (vo && vo.url && String(vo.url).indexOf('.m3u8') > -1) vids.push(...);
  cm = /data-config=['"]/.exec(body.substring(ve+1));
  if (cm) cm = {index: cm.index+ve+1, 0: cm[0]};
}
```
- `data-config` 用单引号包裹，JSON 里 URL 是 `https:\/\/...` 转义 → `.replace(/\\\//g, '/')`
- 标题从 `data-config` 前面 1500 字符内最近的 `data-video_title="..."` 取
- **从完整 `body` 提取，不要从被清理过的正文片段提取**（下面第三节的坑）

### 3. hls.js 播放器要点（复用 91爆料源模板）
- CDN hls.js：`https://s4.zstatic.net/ajax/libs/hls.js/1.6.13/hls.min.js`
- `new Hls({enableSoftwareAES:true, autoStartLoad:false})` → `loadSource` → `attachMedia` → 点击时才 `startLoad()+play()`
- 同刻只播一个（`pauseOthers`）
- 直链签名短时效：`postAwait(pageUrl, '', hdr, 15000)` 重取文章页、重新解析 `data-config.video.url`，fatal NETWORK_ERROR 时自愈 2 次

## 三、非贪婪正则吞正文坑（本次新坑）

清理广告块时写了：
```js
html = html.replace(/<div[^>]+data-ssp-slot-id[^>]*>[\s\S]*?<\/div>\s*<\/div>/gi, '');
```
`[\s\S]*?` 虽非贪婪，但要求后面跟 `</div></div>`，广告 div 后面未必紧跟这两个闭合标签 → 正则**跨过整个正文**一直吃到后面某处匹配的 `</div></div>`，把正文和 DPlayer 块全部吞掉。

**修复**：限制最大长度 + 不用双闭合依赖：
```js
html = html.replace(/<div[^>]*data-ssp-slot-id[^>]*>[\s\S]{0,800}?<\/div>/gi, '');
```
且**视频提取必须从原始完整 body 做**，与正文清理解耦。

## 四、订阅源图片规则（封面空修复）

旧 `ruleImage` 用 `java.getString('script@html')` 在条目环境失效（返回空）。正解：
```js
@js:(function(){try{var e=result.select('img[z-image-loader-url]');if(e.size()>0){return String(e.get(0).attr('z-image-loader-url'))}...}catch(e){return ''}})()
```
`result` = 列表条目元素（JSoup Element），可直接 `select`。**不要假设规则环境能拿到整页 script**。

## 五、LAN WebSocket 调试通道（订阅源）

- `ws://192.168.10.2:1123/rssSourceDebug`（HTTP 端口 1122 → WS 端口 1123；E 版 1125 → 1126）
- 握手：`Sec-WebSocket-Protocol: legado, legado.token.<base64Url(token)>`
- 发 `{"tag":"<sourceUrl>"}` 收逐步日志
- 模板：`/workspace/jybl91/ws_debug.py`（纯 Python socket RFC6455 客户端）
- 偶发「内容页解析完成」不打印 = App 内请求超时（限流窗口），非规则错误；**隔几秒重试即可，不要高频连续调试**（用户要求不主动探测频率）

## 六、双端保存与旧源清理

- 订阅源**不能**用 MCP save_source（只认 BookSource），必须 LAN `/saveRssSources`（body = JSON 数组）
- LT 1122 与 E 1125 是**独立数据**，必须各存一次并各自回读校验
- 删除接口：`POST /deleteRssSources`，body = **完整源对象组成的 JSON 数组**（不是 URL 字符串数组！`["url"]` 会返回"格式不对"）
- E 版可能存在同名旧源（不同 sourceUrl），必须删除避免用户混淆

## 七、本次交付清单
- `/workspace/hldbt/`：login.js（线路面板）、content_server.js（正文规则）、content_page.js（页内播放器）、sort.js、build.py、hldbt_rss.json（成品）、ws_debug.py（调试脚本）
- LT 1122 + E 1125 双端落库，34 字段零差异（LT），E 版 33 字段（版本差异）
- WS 调试全绿：列表 44 条 / 图片 / 正片 m3u8 / 播放器区 / 正文完成

## 八、261124 报障修复：登录面板右上角√报错 + 延时不写按钮

### 症状
用户实测：「登录出错 Function login not implements!!!」「延时没写进路线按钮，右上角√出错」

### 根因与修复（源码实锤）
1. **`loginUrl` 缺 `function login()`** → 右上角√提交按钮执行 `if (typeof login=='function'){login.apply(this)} else {throw('Function login not implements!!!')}`（`/workspace/E_SourceLoginDialog.kt:748`、`BaseSource.kt:187` 实锤）。**修复**：即使免登录站点也必须在 loginUrl 定义 `function login(){ toast(...); return 'ok'; }`。
2. **`java.refreshLoginUi()` 不存在** → 测速写 `hdDelay` 变量后无法触发面板重绘，按钮名不变。源码 `SourceLoginJsExtensions.kt:39` 真正方法是 `reLoginView(deltaUp:Boolean=false)`。**修复**：`HD_refresh()` 用 `java.reLoginView()`（降级 `reLoginView(false)`）。
3. **完整 loginUrl 语法门禁配方**：把 login.js 全文塞进临时探针书源的 jsLib（enabled:false），LAN 保存到 LT，MCP eval_js(url=探针) 里 `eval('typeof HD_fetchPub')` 逐个验证函数存在；验证后 `POST /deleteBookSources` body=对象数组删除探针。注意 eval_js 裸环境无 `source` 绑定，只测语法/typeof 不测 put/get。
4. **WS 调试日志偶发空正文**：诊断桩（输出 bodyLen+vids+fetchUrl）证明规则实际返回完整 HTML（bodyLen=201135, vids=1），移除桩后日志打印帧不稳定（时序/截断），**不要误判为规则回归**——加桩做一次对照即可定性。

### 经验铁律
- 免登录订阅源登录面板也**必须**定义 `function login()`，否则右上角提交按钮必报错。
- 面板刷新用 `java.reLoginView()`，不存在 `refreshLoginUi()`。

## 九、261124 补搜索 + 切换联动（用户反馈）

### 1. 订阅源搜索契约
- 订阅源搜索框（放大镜）走 `searchUrl` 字段，**不是** sortUrl 里的 `搜索::` 项（那项只服务发现页内搜索入口 `{{source.getVariable()}}`）
- 模板照搬 91爆料源：`{{(function(){var d=...source.get("hdLine")...;var p=(page&&page>1)?page:1;return d+"/search/"+encodeURIComponent(key)+"/"+p+"/"})()}}`
- `{{}}` 模板求值环境绑定 key/page/source；验证配方=App eval_js 里 `new Function('key','page','source','return '+去掉首尾{{}}的code)` 模拟，输出 `https://ability.mgmggqra.cc/search/%E6%B5%8B%E8%AF%95/1/`，再 java.connect 实测该 URL 返回 16 条文章 ✅
- 括号配平门禁：`{` 与 `}` 数相等、`(` 与 `)` 数相等（RuleAnalyzer.chompCodeBalanced，不配平整段被吞）

### 2. 切换联动
- `HD_switch()` 写 `source.put('hdLine', nw)` 后加 `java.refreshExplore()` 主动清发现页/排序缓存重绘（LT/E 两版 SourceLoginJsExtensions 都有此方法）
- Toast 明确区分：App 内订阅列表/发现/搜索/正文都读 hdLine 联动；**WS 调试通道按源主键 sourceUrl 固定，永远显示原线路**——用户看到"调试仍走 wiki"不是 bug
- 91爆料成熟源 switch 只 Toast「重新进入订阅页生效」，本源更主动加 refreshExplore

### 3. WS 调试 tag 格式边界
- 实测：`::关键词` / `sourceUrl++关键词` 都返回「订阅源不存在」→ WS 调试只认纯 sourceUrl，不支持搜索关键词触发
- 订阅源搜索验证走 eval_js 模拟模板 + java.connect 实测结果页（如上）
