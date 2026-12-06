# 方法-订阅源动态线路与rel=next正文翻页（MissKon 实战）

> 261030 MissKon(https://misskon.us/zh/) 写真图集订阅源制作全过程提炼。适用：写真/图集类订阅源、多线路轮换站、正文多页图集。LT版(LegadoTeam)与E版(legado-E)双兼容。

## 一、站点档案速查

| 项 | 值 |
|---|---|
| 技术栈 | Laravel+Livewire 服务端渲染，UTF-8 |
| 首页 | /zh/ 56卡片 |
| 列表页 | /zh/albums 与 /zh/series/{slug} 各24卡片/页，`<link rel="next">` 分页 |
| 搜索 | `/zh/albums/search?q=`（大小写不敏感；分页 `&page=N`，HTML里 `&amp;` 需还原） |
| 正文 | /zh/albums/{slug}?page=N 每页20张；photoViewer(JSON) + 明文img并存 |
| 图片域 | images.misskon.us，无防盗链（无Referer也200） |
| 发布页 | misskon.cc（列当前 us + 备用 org） |
| 限频 | robots.txt 官方声明 /albums 60 req/min（应用级） |
| 登录 | 无需登录 |

## 二、核心设计（双版本兼容）

### 2.1 sortUrl：@js: 产出 `名称::URL` 纯文本

E 版 `RssSourceExtensions.sortUrls()` 只认：
- 纯文本 `名称::URL`（`&&`或换行分隔）
- `<js>/@js:` 脚本产出（**结果有 ACache 缓存**，改线路后需清缓存；LT 版 RssSortActivity 菜单有「清理排序缓存」入口）

**JSON 对象格式 E 版不认**（LT 版 isJsonObject 分支是 LT 专有）。双版本通吃 = `@js:` 产纯文本。

```javascript
@js:
var d = '';
try { d = String(source.get('mkLine')); } catch (e) { d = ''; }
if (d === 'null' || d === 'undefined' || d === '') d = 'https://misskon.us';
var L = [];
L.push("最新图集::" + d + "/zh/albums");
// ...61系列
L.join('\n');
```

### 2.2 searchUrl：单 {{}} IIFE 整串产出

`AnalyzeUrl.replaceKeyPageJs` 走 `RuleAnalyzer.innerRule("{{","}}")` 的 **chompCodeBalanced**：`{{}}` 内的花括号必须配平（body 内不能有单独的 `}}` 或不平衡 `{`），否则整段求值失败 URL 按字面发出 404。

```javascript
{{(function(){var d='';try{d=String(source.get('mkLine'))}catch(e){}if(d==='null'||d==='undefined'||!d)d='https://misskon.us';return d+'/zh/albums/search?q='+encodeURIComponent(key)})()}}
```

### 2.3 正文 rel=next 全页图片收集（ruleContent @js: IIFE）

```javascript
@js:
(function () {
  var NL = String.fromCharCode(10);
  var MROOT = MkRoot();   // jsLib: 双通道读 mkLine
  var HDR = '{"User-Agent":"..."}';
  function fetchPage(url) {
    try {
      var r = java.connect(url, HDR, 15000);
      if (r == null) return '';
      var b = '';
      try { b = String(r.body()); } catch (e) { b = ''; }
      return b;
    } catch (e) { return ''; }
  }
  // 双形态正则吃 明文img + photoViewer 的 \/ 转义
  var re = /photos\\?\\/([A-Za-z0-9-]+)\\?\\/(\\d+)\\?\\.webp/g;
  // 循环: baseUrl 开始, rel=next 递进, seenPage 去重, guard 30页
  // 汇总: 标题/模型/keywords/datePublished/总张数 meta行 + 全量 img
})();
```

四判停：`!body`/`body<1000`/`无图片`/`无rel=next`/`seenPage命中` 任意触发即终止。

## 三、登录面板（V1静态 + viewName 动态文本 + 12线路位）

loginUi（JSON 数组）：
- mkPub 发布页输入框（viewName 用静态 hint：`'发布页地址(默认cc)'`，3..19字符+单引号包裹走字面量分支）
- 🧭获取发布页线路 `MK_fetchPub()`
- ⏱测试延时 `MK_testAll(true)`（自动切最快+reLoginView）
- 线路1..12：`action: "MK_switch(N)"`（索引制，MK_bases() 顺序即线路顺序），`viewName: "MK_lineBtn(N)"`（动态显示 `▶⚡域名 ms延时`）

**viewName 求值环境=source.evalJS（有 source 绑定）**；action 环境=handleButtonClick `source.evalJS("$loginJS\n$buttonFunctionJS"){put("java", SourceLoginJsExtensions)}`（java 被覆盖成 SourceLoginJsExtensions，source 仍绑定）。两环境都执行 loginUrl 的函数库。

各阶段 longToast：开始/完成/最优/已切换/失败原因。`java.reLoginView()` try/catch 包裹（E版 SourceLoginJsExtensions 有 @JvmOverloads 可用）。

## 四、交付纪律（订阅源）

**MCP save_source 是 BookSource 专用**（BookSourceController.saveSource→GSON.fromJsonObject<BookSource>）。订阅源必须走 LAN web 服务：
- 保存：`POST http://<IP>:1122/saveRssSources`，body = **RssSource JSON 数组**，头 `x-legado-token`
- 回读：`GET /getRssSources` → `{"data":[...]}`，逐字段比对（17项校验）

MCP debug_source 也只找 BookSource（订阅源 debug 报"未找到书源"）。**订阅源 App 内验证 = eval_js 小探针**（**长参数（>1KB）会被传输层截断污染**，控制在 400B 内；复杂逻辑沙盒 node mock（eval 语义=Rhino 完成值语义，注意 `eval(src + ';""')` 会吃掉完成值）。

## 五、本次踩坑清单（8条）

1. **searchUrl 括号必须配平**：`{{(function(){...})()}}` IIFE 尾多一个 `}` → RuleAnalyzer chompCodeBalanced 失败 → 整段被吞 → URL 字面发出 404。**验证法：数 `{`/`}` 相等且 body 内无内部 `}}`**。
2. **E版 JsNull truthy**：`source.get('未设置') || '默认'` 不走兜底（JsNull 是 truthy 对象）；String() 后='null'。必须三态归一 `d==='null'||d==='undefined'||!d`。
3. **订阅源正文环境 source=JsExtensions 无 put/get**（有 getVariable）→ jsLib 函数 try source.get catch 转 getVariable 双通道。
4. **正文 HTML 双转义形态**（明文 `photos/` + photoViewer `photos\/`），单形态正则漏抓；`photos\\?\\/...` 一次吃双形态，**slug 取 group(1)（m[0] 前缀是 photos）**。
5. **sortUrl 缓存**：E 版 @js: sortUrl 结果有 ACache 缓存（key=md5(sourceUrl+sortUrl)），**切线路后需清缓存**（LT 版 RssSortActivity 菜单；E 版重新进入页时 RssSortViewModel.initData 不清缓存，需要手动清或重存源）。
6. **MCP save_source 不能保存订阅源**；LAN /saveRssSources 是唯一通道（body=数组）。
7. **MCP eval_js/save_source 长参数会被传输层截断污染**（实测 >1.3KB 出现 token 注入漂移），小探针控制在 400B 内。
8. **robots.txt 是限频信息金矿**：官方声明 Crawl-delay/应用级限频注释、搜索接口格式、sitemap。**不主动探测限频边界**（用户纪律）。
9. **★★订阅源 ruleContent 首行 `//` 注释必须加 `@js:` 前缀**（用户实测报障）：订阅源 ruleContent 无书源侧 <usehtml> 通道，AnalyzeRule.splitSourceRule 模式识别（AnalyzeRule.kt:690 `startsWith("/")` → Mode.XPath）把首行 `// ===` 注释当 XPath 执行 → XpathSyntaxErrorException。列表正常但正文炸的指纹：列表规则是 tag./class. 开头（jsoup）而正文是裸 JS。修复 = `@js:` 单独一行 + JS 从第二行开始。
10. **★★图集站「正文比网站慢」→ URL 直构取代翻页抓取**（用户实测反馈）：v1 rel=next 链串行抓 3-5 页 HTML 才显示（6-8s）。先验证站点不变量：**图片按 `photos/{slug}/{1..N}.webp` 连续编号 + 第1页含总张数（"N 张照片"）**——4 图集实测尾页图号=总数连续一致、构造 URL 直连 200 ⇒ 只抓第 1 页拿 slug+total+meta，其余 URL 按 1..total 直构，串行请求 4→1 **秒开**。slug/total 解析失败回退 rel=next 链兜底。**方法论：图集/漫画站先验证「连续编号+总数可取」，成立就直构。**
11. **★★慢CDN下 App 端唯一有效手段=布局与体验优化**（用户反馈「慢慢浮现但能看」+定量实测）：正文 HTML 首页 App 端仅 1.3s（规则已到头），图片单张 5.6-22.8s 波动=网络层。三项否决实验：公共图片反代（weserv/wsrv/statically 全被墙 ConnectionReset）；站点缩略参数（?w= 恒返原图、尺寸变体 404、无 srcset）；加速线路（图片域无备选）。⇒ 有效手段=正文图区 CSS grid 双列（@media≥600px 三列）+ shimmer 骨架动画背景 + alt 序号。**另：LT/E 双 App 数据完全独立，源更新必须双端各存一次（各自 web 服务端口）**。
12. **★★★源码纠错：订阅源正文环境 source=RssSource 本体（有 put/get）；「双通道 getVariable 兜底」写法是错的且有危险副作用**：`Rss.analyzeContentPage → AnalyzeRule(rssArticle, rssSource) → evalJS bindings["source"]=rssSource`（两版一致）⇒ 正文 @js: 里 `source.get('key')` 直接可用。★`JsExtensions.get(urlStr, headers)` 是 **HTTP GET 请求**、`getVariable()` 是**无参签名**——带参 `getVariable('key')` 会重载错位到 `get(url,headers)` **变成发 HTTP 请求**。旧文档「正文环境无 put/get」结论作废。
13. **站点无低清源时「画质切换」的诚实落地**：三项实验定性（S3+CF 无处理参数/cdn-cgi 404；cover.webp 反而更大；公共反代全被墙）⇒ 物理上无法减下载量，档位=显示形态：HD=双列 grid（≥600px 三列）/ lite=单列大图，loginUi 画质按钮 source.put('mkQuality')+viewName 动态显示，content.js 读变量分支 CSS。切档后旧文章须清存档（缓存不重跑规则）。★语义命名铁律（用户实测纠正"搞反了"）：档位按**用户直觉**命名——高清=单列大图（看原图）、省流=双列小图（一屏更多），不要按实现视角（"省流=加载策略更省"）命名，否则按钮文字与实际显示对不上被用户判为 bug。

## 六、App 内实测清单（用户侧）

1. 订阅源列表找到「MissKon写真图库」，打开发现页 → 应见 63 个分类 tab
2. 点「最新图集」→ 24 卡片（封面+标题+相对时间）
3. 底部加载更多 → PAGE 分页自动 page+1
4. 搜索「Abby」→ 24 结果
5. 打开任一图集 → 应显示全本图片+meta行（作者/标签/日期/总张数）
6. 登录面板 → 各按钮 Toast 提示、线路按钮显示延时、切换后重开发现页生效(如未生效：排序页菜单「清理排序缓存」）
7. ⚠站点限频 60 req/min，勿高频刷新

## 四、261206 私房写真（sfxzt.com）图集订阅源：E 版不跑 nextContentUrl + 模板字面量踩坑

> 同类图集站（IIS + gb2312 + 静态分页 + 多镜像域名）修复要点。成品：`/workspace/sfxzt/私房写真_订阅源.json`。

### 1. ★★E 版不执行 RSS 的 nextContentUrl，LT 版执行

同一源、同一首条文章：

| 版本 | WS 日志 | 正文输出 |
|---|---|---|
| LT (1123) | `┌获取正文下一页链接` → 17 个 URL → `◇并发解析正文,总页数:17` | 18 个 `<section class="sfx-pg">`、88 张图 |
| E (1126) | 无「获取正文下一页链接」 | 只有第 1 页 5 张图 |

- 结论：**不能把多页图集全押在 nextContentUrl 上**。双版本兼容必须再做一层兜底：
  - `preloadJs` 写 `window.java=java;window.ajaxAwait=ajaxAwait;`（E 版 ReadRssActivity 同样有 `hasPreloadJs` 分支与 JS injection）；
  - `ruleContent` 输出首段时带 `data-total="N"`；
  - `injectJs` 检测 `sections.length < 2 && data-total > 1 && window.ajaxAwait` 时，按 `{id}_2.html …` 逐页 `ajaxAwait(url, 20000)`，正则抓 `/photo/` 图片后重建播放器。
- 反例：把 17 页 `java.ajax` 串行塞进 `ruleContent` → LT WS 报 `java.io.InterruptedIOException: timeout`（60s），E 版 25s 才出首段。**规则层并发抓页只能靠 nextContentUrl，不能靠手写循环。**

### 2. ★@js 规则里出现 `{{page}}` 字面量会炸

`ruleNextPage` 中写 `u.indexOf('{{page}}')` → AnalyzeRule 的 `evalPattern` 会把字符串里的 `{{...}}` 当内嵌 JS 求值，`page` 未绑定 → `ReferenceError: page 未定义` / `在语句前面缺少 ";"`。
修法：用字符码拼出模板 token：

```js
var T = String.fromCharCode(123,123) + 'page' + String.fromCharCode(125,125);
if (u.indexOf(T) < 0) return '';
```

仅在 sortUrl / searchUrl 的**返回值**里写 `{{page}}`，规则源码正文不要出现该字面量。

### 3. 无站内搜索的静态图库站

- 该站所有 `.php` 均被 IIS 403（`search.php`/`index.php` 全挡），没有搜索接口。
- 可行做法：`searchUrl` 用 `@js:` 把关键词映射到 `/chis/<拼音slug>/<page>.html`；从 `/photo/index.html` 抽 800+ 条「中文名→slug」映射，再补常用别名（黑丝→heisi 等）。**不主动压测搜索频率。**

### 4. 同族域名清单藏在 JS 里

`/dh/`、`/dh/index.html` 都是 404；真正域名池在 `http://js.sfxzt.com/js/dh.js` 的 `urltz[i]="sfxzt"` 数组（112 条）。发布页输入框默认填该 JS，登录面板正则抽取后生成线路按钮，测速把 ms 写进按钮文案。镜像站文章路径前缀不同：sfxzt `/shifnag/fnhtuxszm/`、swmzt `/si/tuwa/`、ftmeinv `/fei/tungirlm/`、gqtuku `/gaoqingxi/tupiankum/`，sortUrl 需按当前线路切换前缀。

### 5. 图集站的「播放页」等价映射

写真图集没有视频，自绘 HTML 阅读页按需求映射为：倍速按钮=幻灯片 1x/1.5x/2x/2.5x/3x；连续播放=勾选框；播放路线=图床域名（pic/img/镜像）切换并测速写 ms；季数=分类切换按钮；剧集列表=图集分页按钮+缩略图列表。

### 6. 验证与保存

- 双端 LAN WS：`ws://192.168.10.6:1123|1126/rssSourceDebug`，首帧 `{"tag":"http://www.sfxzt.com/"}`。LT 判据：列表 164 条 + 并发 17 页 + 正文 88 图；E 判据：首段含 `data-total="18"`（补齐交给 injectJs）。
- MCP 的 `save_source/debug_source` 只认 BookSource；订阅源必须 LAN `POST /saveRssSources`（1122/1125，头 `x-legado-token`）+ `getRssSource?url=` 逐字段回读 diff。

### 7. ★★图片 CDN 无 Referer 时所有 URL 都返回同一张占位图

私房写真图集打开后「全部图显示同一张」不是规则抓取错：日志里 88 个 URL 全不同且 HTTP 200，但 `img src` 带了 `referrerpolicy="no-referrer"`，图床把无 Referer 的请求统一回落到同一张 9138B 占位 WEBP。对照：

- 无 Referer：`http://pic.sfxzt.com/photo/zwebp/360423/124demjpy.jpg` → 9138B，任意文件名 md5 相同
- 带 `-e http://www.sfxzt.com/` → 131698B / 98530B / 183286B…，md5 全不同，才是真图
- `img.sfxzt.com` 还需要 **q 前缀文件名**：`q124demjpy.jpg`；不带 q 即使有 Referer 也返回同一张 8012B 占位图

修法：source `header` 加 `Referer: http://www.sfxzt.com/`；正文 `<img>` 与 injectJs 的 stage/thumb/test image 一律 `referrerpolicy="unsafe-url"`；线路切换函数 `swapHost()` 在 img 图床自动补 q、在 pic 图床自动去 q。判据：curl 带 Referer 连续抓 5 个不同文件名，size/md5 必须全不同。

### 8. 图片订阅源不要套视频播放器模板

用户明确：写真/图集类订阅源只需把图片一张张从上往下直铺，不需要倍速、线路按钮、连续播放、季数切换、剧集列表等“播放页”UI。做法：`ruleContent` 只返回 `<img src=... referrerpolicy="unsafe-url">` 序列，`nextContentUrl` 负责 LT 并发分页，E 版用极简 `injectJs + ajaxAwait` 把剩余页图片 append 到 body，不创建任何可见控制条。此前的播放器模板应视为需求误读，公共注释也要同步删掉“图床线路按钮”等描述。

### 9. 图片直铺源加原生懒加载

纯图片订阅源不要自写 IntersectionObserver；在 `ruleContent` 的 `<img>` 与 E 版 `injectJs` 动态 append 的 `<img>` 上同时加 `loading="lazy" decoding="async"`，并用 `style="display:block;max-width:100%;width:auto;height:auto;margin:0 auto"` 保证竖排自适应。WS 验证属性存在即可，WebView 的懒加载由 Chromium 原生处理。

### 10. 多页图集首屏慢：不要 nextContentUrl 并发全抓

上一版用 `nextContentUrl` 让 LT 并发抓 17 页，虽然最终 88 图齐全，但打开正文必须等全部页完成；首页第一个 88P 图集体感很慢。双版本改法：`nextContentUrl` 留空，`ruleContent` 只输出第 1 页 5 张图 + `data-total`/`data-url`；`injectJs` 用 `IntersectionObserver` 监听底部 sentinel（rootMargin 900px），进入视口时用 `ajaxAwait` 抓 `{id}_N.html`，追加图片后更新“正在加载第 N / total 页”提示，到底移除 sentinel。E 版同样有 preloadJs/ajaxAwait，因此双版本统一走滚动分页。WS 判据：两端内容页立刻返回 5 张图并带 `data-total="18"`，不再出现“获取正文下一页链接”。

### 11. 261206 私房图库（sftuku.com）：旧源同步抓完 47 页导致正文慢

> 成品：`/workspace/sftuku/私房图库_订阅源_LT.json`、`/workspace/sftuku/私房图_订阅源_E.json`。
> 源地址 `http://www.sftuku.com/##@Mengteen`（LT 名称「👙私房图库」，E 名称「私房图」）。

- 站点正文结构：gb2312；每页 `<div class='slide'><a ...><img src='http://pic.sftuku.com/photo/zwebp/...' loading='lazy' ...></a></div>` 约 5~7 张；分页 `<div class='pagelist'><a href='329972_2.html'>2</a>...<a href='329972_2.html'>下一页</a></div>`。
- 旧源根因：`ruleContent` 里 `for (i=1; i<=maxpage; i++) java.ajax(urlt+'_'+i+'.html')` **同步抓完整本再 return**；首条文章实测 47 页，首屏必须等 47 次 HTML 请求完成。另有两个次生坑：`header.Referer` 误写成 `http://www.sfxzt.com/`（复制私房写真源遗留），HTML 还外链 bootcdn viewer.js + 新浪 jQuery，拖慢且易失败。
- 修法（与 sfxzt 同源策略）：
  1. `ruleContent` 只输出第 1 页：正则抓 `/photo/` 图片，`loading="eager"` 给前 2 张（首屏立即出图），其余 `loading="lazy" decoding="async"`；`data-total` 取自 pagelist 的 `_N.html` 最大值，`data-url` 写 baseUrl；`nextContentUrl` 保持空。
  2. `preloadJs` 暴露 `window.ajaxAwait=ajaxAwait`；`injectJs` 用 `IntersectionObserver` 监听底部 sentinel，进入视口才 `ajaxAwait(noExt+'_'+N+'.html')`，抓到 `/photo/` 图片后 `loading="lazy"` 追加到 body，点击 sentinel 可手动重试。
  3. `header.Referer` 改回 `http://www.sftuku.com/`；删掉 viewer/jQuery/backToTop/进度 toast，只留纯图片竖排。
- ★新坑：`source_lint.py` 的 `js_bodies()` 假定 `ruleContent` 是 BookSource 的 dict，RSS 源里它是字符串，会直接 `AttributeError: 'str' object has no attribute 'items'`。**该脚本不能用于订阅源静态门禁**；RSS 改用 JSON 合法 + header JSON/no Accept-Encoding + `@js:` 前缀 + 无 `{{page}}` 字面量 + `node --check` + App eval_js/WS 实测。
- 验证闭环：MCP `eval_js` 拿真实文章页执行新 `ruleContent`，输出 `data-total="4"` + 5 张图（前 2 eager / 后 3 lazy）；两端 LAN WS（1123/1126）首条文章 `data-total="47"`，正文日志只出现 1 次内容页请求、无「获取正文下一页链接」，首屏 HTML 仅 7 张图；`saveRssSources` 后两端逐字段回读一致。
