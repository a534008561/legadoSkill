# 方法：Cloudflare 搜索门禁书源（bilixs 哔哩小说）与调试工具异常诊断

> 261118 会话沉淀。目标站 https://www.bilixs.com（哔哩小说，哔哩系家族站，杰奇 CMS + 墨星模板）。
> 本篇重点：①搜索接口被 Cloudflare JS 挑战保护的完整落地配方；②debug_source/check_source 会话级解析链路异常的诊断与替代验证通道；③UA 对齐 WebView 的重要性。

## 一、站点识别与结构

- 首页 `https://www.bilixs.com`，静态资源目录 `mxstatic`（墨星模板），图片路径 `/files/article/image/{a}/{aid}/{aid}s.jpg`（杰奇特征）。
- 搜索：`GET /search.html?searchkey=<关键词>`（首页表单 `input name=searchkey`，无签名无 ajax）。
- 详情页：`/novel/<book>.html`，og: meta 齐全（og:title / og:novel:author / og:novel:read_url / og:novel:status / og:novel:tags / og:image / og:novel:latest_chapter_name）。
- 目录页：`/novel/<book>/catalog`，**单页全量**（蛊真人 2336 章一页放下，无分页）。章节行 = `div.module-row-info`，章名 = `div.module-row-title span`，链接 = `a@href`；卷名是 `h2.module-title.type`（不在列表内，勿混入）。
- 正文页：`/novel/<book>/<chapterId>.html`，正文 = `div.article-content`（`<p>` 段落，无章内分页）；`div.footer` 的 a.f-left/a.f-right 是**章节间**上一篇/下一篇，不是章内翻页，**不要**误配 nextContentUrl。
- 发现页：`/book/{排序}_{p2分类}_{p3?}_{p4字数}_{p5}_{p6}_{p7}_{p8进度}_{p9页码}_{p10}.html`，共 10 段！
  - 排序(第1段文字)：lastupdate/weekvisit/monthvisit/weekvote/monthvote/newhot/words/goodnum/postdate
  - 分类(第3段)：0全部 1言情 2都市 3耽美百合 4穿越 5青春 6玄幻 7武侠 8军事 9竞技 10科幻 11悬疑 12同人 13职场
  - 字数(第4段)：0全部 1=30万以下 … 6=400万以上
  - 进度(第8段)：0全部 1连载 5完本
  - **页码在第9段**（从 1 开始）
  - 列表项 = `div.module-items > div.module-item`（name=a.module-item-title，author=div.module-item-text，cover=img@data-src，kind=div.module-item-caption span）
  - 翻页 = `div#page` 里 `a.page-next@href`；每页 30 本
- 繁体镜像 tw.bilixs.com 同样被 CF 保护，绕不开。

## 二、搜索被 Cloudflare JS 挑战保护：三段式引导（bilinovel 模式复用）

现象：详情/目录/正文/发现全部 200 正常，**唯独 /search.html 返回 403 + "Just a moment..."/"请稍候…"挑战页**。curl 带 Cookie/Referer 也 403；Legado OkHttp 同样 403；`webView:true` 的 BackstageWebView 也过不去（title 停在"请稍候…"）——**程序化 WebView 过不了 CF JS 挑战，别浪费时间调 webviewDelayTime**。

落地配方（真机已验证的同族站模式）：

1. `searchUrl` 用 `@js` 生成并缓存 URL（供后续 startBrowser 用）：
   ```js
   @js:(function(){
     var u = 'https://www.bilixs.com/search.html?searchkey=' + encodeURIComponent(String(key));
     try { java.put('blxUrl', u); } catch (e) {}
     return u;
   })()
   ```
2. `ruleSearch.bookList` 用 `@js` 检测挑战页 → 弹内置浏览器引导 → 返回空数组；正常页用 `java.setContent(body)` + `java.getElement('div.module-search-item')` 解析：
   ```js
   @js:(function(){
     var body = String(result || '');
     function isCF(h) {
       return h.indexOf('请稍候') >= 0 || h.indexOf('Just a moment') >= 0
         || h.indexOf('challenge-platform') >= 0 || h.indexOf('cf-chl') >= 0;
     }
     if (isCF(body)) {
       var u = ''; try { u = String(java.get('blxUrl') || ''); } catch (e0) {}
       if (!u || u == 'null' || u == 'undefined') { u = String(baseUrl); }
       try {
         java.startBrowser(u, '哔哩小说·安全检查（通过后回阅读重搜）');
         java.toast('搜索被 Cloudflare 拦截：已打开浏览器，等安全检查自动通过（数秒）后，回阅读重新搜索');
       } catch (e1) { java.toast('搜索需先过站点安全检查：请到书源菜单「登录」里点「打开浏览器过盾」'); }
       return [];
     }
     java.setContent(body);
     return java.getElement('div.module-search-item');
   })()
   ```
   要点：**不 await、不自动重放**（startBrowserAwait 会被 CF 判机器人作废 clearance）；挑战页特征词要覆盖中英文标题 + challenge-platform + cf-chl。
3. `loginUrl` 写 JS 函数库（`BLX_open()` 过盾 + `BLX_check()` 通道检查 + 空 `function login(){}`），`loginUi` 用 V1 静态数组（E 版唯一稳定形态），给用户常驻的过盾入口和状态检查按钮。
4. `loginCheckJs` 探测搜索通道，**必须返回 StrResponse**：`new Packages.io.legado.app.help.http.StrResponse(url, body)`；body 非空=通道正常、空=未过盾。

### ★ UA 对齐是 cf_clearance 复用的生死线

- CF 的 cf_clearance 与 **User-Agent 精确绑定**。用户在内置浏览器过盾时，浏览器 UA = 系统 WebView UA（本机实测 `java.getWebViewUA()` → `Mozilla/5.0 (Linux; Android 10; MI 8 Build/QKQ1.190828.002; wv) ... Chrome/154.0.8037.22 Mobile Safari/537.36`）。
- **书源 header 的 UA 必须写成与 WebView UA 完全一致**（用 `java.getWebViewUA()` 的实测值写死进 header），否则过盾后书源网络栈复用 clearance 会因 UA 不匹配失败（西瓜书屋 LT 版失败根因）。
- Legado 的 `AppConfig.userAgent` 默认是**桌面 Chrome UA**（日志实测 `Mozilla/5.0 (Windows NT 10.0; Win64; x64) ... Chrome/152`），与 WebView UA 不同 ⇒ **不要依赖默认 UA，必须显式写**。
- 写 header 前先跑一次 `eval_js: java.getWebViewUA()` 拿当前设备真值。

## 三、★ debug_source / check_source 会话级解析链路异常（新坑，261118 实锤）

现象：本次会话中 debug_source 对 bilixs 详情/目录解析**全空**（书名/作者/目录列表 0，抛 TocEmptyException）；check_source 判"发现失效, 搜索失效"。但：
- HTTP 日志显示响应 200 且 HTML 完全正常；
- **同一 App 内 eval_js + `org.jsoup.Jsoup.parse(body)` + 同样的选择器解析全部正确**（目录 2336 章、发现页 30 本、正文 86 段、og 全字段）；
- **已知真机全绿的哔哩轻小说书源在同一 debug_source 下也全空 + TocEmptyException**。

⇒ 结论：debug_source / check_source 的解析链路在本次会话中处于异常状态（工具问题），**其"空结果/失效"判定不可信**。

诊断方法（对照实验三步）：
1. 查 HTTP 日志确认响应体正常（get_http_log 看 status 与正文开头）；
2. eval_js 里 `org.jsoup.Jsoup.parse(java.ajax(url)).select(同一选择器)` 复现 App 解析——正常 ⇒ 规则没问题；
3. debug 一个已知正常的存量书源——同样空 ⇒ 实锤工具链路异常，本次交付以 eval_js 验证为准，并提醒用户真机实测。

## 四、E 版 LAN 回读细节

- E 版 web 服务端口 1125，端点与 LT 不同：单源回读是 **`GET /getBookSource?url=<bookSourceUrl>`（单数）**；`/getBookSources`（复数）404。
- E 版保存后的序列化差异（正常，功能等价）：`loginUi` 数组会被存成 **JSON 字符串**；`enabledSearch` 回读为 null（默认 true）。
- 双端落库：POST /saveBookSource（Content-Type: application/json，头 x-legado-token）到 1122（LT）与 1125（E）各推一次，再用各自端点回读比对。

## 五、搜索结果页与发现页结构不同的坑

bilixs 搜索结果页的列表项是 **`div.module-search-item`**（书名在 `h3 a`，**无作者字段**，标签在 `div.novel-info-aux span`），与发现页的 `div.module-item`（书名在 `a.module-item-title`，作者在 `div.module-item-text`）**完全不同**。不能拿发现页选择器套搜索页——本源第一版就因套用 module-item 导致列表 0。搜索结果页结构无法本地 curl 验证时（被 CF 挡），用 Firecrawl 真浏览器抓一次确认结构。

## 六、本次验证结论清单（eval_js + JSoup 实测）

- 详情：name/author(去"作者："前缀)/kind(tags+status)/lastChapter/cover/tocUrl(og:read_url)/wordCount(span.tag-link "729.4 万字")/intro 全部命中
- 目录：2336 章，首"序 不是走向成功，就是走向毁灭"，末"番外篇 第二章 剑下败将——厉煌传"
- 正文：86 段，内容完整
- 发现：人气榜 30 本、玄幻第2页 30 本、a.page-next 指向第3页
- 搜索：挑战页 isCF=true / 结果页 isCF=false，module-search-item 各字段命中


## 七、★261118 晚间定案：cf_clearance 与 TLS 指纹（真机实测）

**OkHttp 网络栈永远复用不了 CF 的 cf_clearance，即使 Cookie 三要素全对齐**：
- 实测：用户在登录面板用内置浏览器过盾成功后，`android.webkit.CookieManager.getCookie()` 与 `CookieStore.getCookie(sourceUrl)` **两个 jar 里都有 cf_clearance**（Legado 会自动同步 WebView→OkHttp CookieStore）；
- 但书源 OkHttp 请求 search.html **仍 403 挑战页**——CF 校验的不只是 UA+IP+Cookie，还有 **TLS/HTTP2 指纹**：OkHttp 的指纹与 Chrome WebView 不同，clearance 判定不通过；
- 推论：**凡 CF JS 挑战站，搜索类请求必须走 WebView 通道**（BackstageWebView 与过盾浏览器同指纹、同 CookieManager、同 UA）。

**正确落地（已真机链路验证）**：
1. `searchUrl` @js 返回 `url + ',{"webView":true}'`——@js 返回值会再经 `analyzeUrl()` 解析 URL 选项（AnalyzeUrl.kt: analyzeJs→replaceKeyPageJs→analyzeUrl，选项切分发生在 JS 求值之后），webView 选项生效；
2. **header UA 必须与过盾浏览器 UA 一致**（java.getWebViewUA() 实测值写死）——否则 WebView 带 clearance 也被 CF 拒；
3. `ruleSearch.bookList` @js：挑战页 → `java.startBrowserAwait(u, title)`（弹真浏览器，JS 挑战数秒自动过，无需人工）→ `java.webView(null, u, null)` 重取（此时 WebView 已带新 clearance）→ `java.setContent+java.getElement` 解析；`refetchAfterSuccess` 不要开（OkHttp 重放无意义）；
4. catch 分支 toast 指引到登录面板手动过盾（canOpenSourceUi()=false 时 startBrowser 静默不弹、startBrowserAwait 抛异常——搜索后台流程可能无前台 UI，登录面板有）。

**验证方法论**：debug_source 解析链路异常时，用 eval_js 完整复现书源请求：
`java.ajax(url + ',{"webView":true,"headers":{"User-Agent":"<书源UA>"}}')` ——与书源搜索的 AnalyzeUrl→BackstageWebView 机制完全相同，可拿到真实结果页（4 本）。注意 `java.webView(null,u,null)`（无 header）会拿到挑战页——**空白书源没有 header UA，复现必须显式带 headers**。

**debug_source 的 LOG 输出可判断 WebView 是否过盾**：站点模板 JS 的 console.log（如 Mxone 模板广告）出现在 debug 日志 ⇒ WebView 加载的是站点真页（已过盾）；只有 CF 挑战 JS 时无此 LOG。


## 八、★挑战等级动态升级 + 调试器 body 断裂实锤（261118 深夜补充）

1. **CF 挑战等级是动态的**：正常状态为 JS 挑战（BackstageWebView 数秒自动过）；**短时间多次加载搜索页会升级为 Turnstile 交互式挑战**（日志特征：`Failed to execute 'postMessage' on 'DOMWindow': target origin 'https://challenges.cloudflare.com' does not match 'https://www.bilixs.com'`）。Turnstile 连内置浏览器都需人工点一下，BackstageWebView 必被拦。⇒ 调试时不要连续多次跑搜索；书源自愈链（webView→弹浏览器→重取）已覆盖两级挑战。
2. **debug_source 的 result 传递断裂实锤方法**：bookList @js 里用 `source.put('blxDiag', ...)`（**必须 source.put 直写**；java.put 落 chapter/book/ruleData 链，跨会话读不到）埋点，debug 后用 eval_js 绑定书源 `source.get('blxDiag')` 读回。实测读出 `bodyLen=0`——**debug 工具把空 body 传给了规则**（webView 拿到的页面在 App 日志里有站点 JS LOG，但 result 为空串）。⇒ 调试器"列表零"是工具 body 断裂，真机搜索界面不受影响。
3. **让书源对 body 断裂免疫的写法**（本次最终采用，调试器/真机行为一致）：
   - searchUrl @js 只返回纯 URL（不再依赖 webView:true 选项传递）；
   - bookList @js 里主动 `java.webView(null, u, null)` 拿结果页（绑定书源 header 后 UA 对齐），成功直接 `java.setContent+java.getElement` 解析；
   - 失败 → `startBrowserAwait(u, 标题)` 弹浏览器过盾 → 再 webView 重取 → 自动继续；
   - 详情 `ruleBookInfo.init` @js：result 过短时 `return baseUrl` 触发 Legado 重新请求解析（调试器即可出全部字段）；同时提取 og:read_url 存 `source.put('blxToc')`；
   - 目录 `chapterList` @js：优先用 `source.get('blxToc')`，`java.ajax(u)` 后 `setContent+getElement('div.module-row-info')`；
   - 正文 `content` @js：result 过短时 `java.ajax(baseUrl)`，JSoup 提取 `div.article-content` 的 html 返回。
   - 效果：debug_source 全链路 搜索4本→目录967章→正文全文 全部可见。
4. **站点搜索间隔**：bilixs 短时连续加载搜索页会返回 ~9.7KB 的限频/挑战变体页（非结果页），grab 失败后 `Thread.sleep(2500)` 再取一次可自愈；不要连续压测。
