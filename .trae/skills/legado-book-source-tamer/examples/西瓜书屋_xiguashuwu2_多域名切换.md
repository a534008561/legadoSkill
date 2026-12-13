# 案例：西瓜书屋多域名切换书源（v3）

## 站点情报（2026-10-29 实测）
- 主站 `www.xiguashuwu2.com`：CF managed challenge，`/search/*` 必中
- 备用 `www.xiguashuwu.net` / `www.xiguashuwu.com`：站点自建土盾（Cookie `nginx_waf_passed=1` 恒定值，直连免验证）
- 搜索 `GET /search/<urlencoded kw>`，无分页；隐藏表单端点 `/sdfgsdyugfsdugf.html`（`keyword` 参数）是空壳，别用
- 详情 `/book/{id}/` og:meta 全字段；**og:image 路径有重复段 bug（`image/files/article/image/...`）不可用**，封面用页内 `BGsectionOne-top-left img@_src`
- 目录 `/book/{id}/catalog/`，>100章分页 `catalog/{页}.html`（100条/页），「下一页」是 JS 跳转**无 href** → nextTocUrl 用 `text.下一页@href##.*\('(\d+)','(\d+)'\).*##/book/$1/catalog/$2.html` 从 onclick 还原
- 正文三形态：静态 `#C0NTENT` / UpWz 乱序（meta[7] b64 + codeurl）/ AES（newcon+passphrase，md5前16=iv后16=key）
- 发现分类 ID：玄幻1 修真2 都市3 历史4 网游5 科幻6 言情7 其他8 经典9 同人10 高辣11 耽美12 情欲13 复古耽美14 复古言情15 + 全部0 + finish + rank

## v3 书源设计
- 登录面板 6 按钮：状态栏(viewName动态)/切换网址(循环三站+种Cookie)/回主站/用备用站/检查连接/手动过CF
- 全部规则相对路径 → 切站全链路跟随
- loginCheckJs 弹**带关键词的 baseUrl** 过 CF（修复旧源弹空搜索页丢关键词的 bug），不 removeCookie
- 正文单 `<js>` IIFE 三形态适配（纯字符串切片，不用 jsoup），广告正则覆盖 simishuwu 空格变体
- 双版本兼容：`createSymmetricCrypto`/`md5Encode`/`base64Decode`/`getVariable`/`setVariable`/`cookie.setCookie` 两版 API 一致

## 实测结果（App Web API 全链路）
| 环节 | 结果 |
|---|---|
| 搜索(App内真机) | 16本 ✓（过盾后） |
| 详情 | og:meta+页面字段 ✓ |
| 目录 | 2章/34章/20章三本书 ✓（100条/页分页规则就位） |
| 正文静态页 | 1549B ✓ |
| 正文UpWz乱序+跨页拼接 | 4679B，p1尾p2首无缝 ✓ |
| 广告清理 | 新章无残留 ✓（旧章=缓存，非规则问题） |
| net 域结构 | 分类/搜索结构一致 ✓ |

## 交付物
- `/workspace/xiguashuwu/西瓜书屋v3.json`（12133B）
- 经验文档：references/方法-站点自建土盾与CF盾双域名切换体系-西瓜书屋.md

## 最终形态补记（261029 晚）
- **搜索通道分版本路由**：searchUrl 用 `@js:` 探测 `typeof source.getLoginUiJs==='function'`——LT 有此方法→返回 `,{"webView":true,"webViewDelayTime":1800,"timeout":30000,"retry":1}` 走 BackstageWebView（CF 指纹放行直出结果）；E 无→返回 `,{"timeout":30000,"retry":1}` 走 OkHttp+loginCheckJs 人工过盾（E 的 cf_clearance 会话保持好，过一次长期有效）。实测：LT webView 搜索成功；E webView 通道 60s 超时（TimeoutCancellationException），改 OkHttp 人工过盾后正常
- **正文最终算法=四层判据**（plainLen=容器内块去标签总字数）：nid=='C0NTENT'→静态拼块；plainLen<10 且有 newcon→AES 解密（空壳干扰页）；b64 序号数==块数且 plainLen≥10→UpWz 还原；否则直接拼块。单章实测四页混用四形态（静态/乱序/明文干扰/乱序）17686B 无缝拼接
- **Rhino 铁律**：content <js> 必须 IIFE+return；跨 try/catch 变量顶部 var 声明（"ReferenceError: out 未定义"实锤）；node 测试桩必须从书源 JSON 提取（手抄桩含 var 声明→沙盒全绿真机炸）

## 261029 二次报障修复（E 版「过盾后仍弹首页 + 验证结果为空」）
- **根因**：`WebBook_E.kt:65 baseUrl = bookSource.bookSourceUrl` ⇒ loginCheckJs 里 `startBrowserAwait(baseUrl)` 打开的是**首页**；首页实测 200 且无 `_cf_chl_opt`，而搜索页 403 带挑战 ⇒ WebViewActivity 的 `isCloudflareChallenge` 状态机永不置位 ⇒ 从不 `saveVerificationResult` ⇒ `checkResult` 在 finish 时补空串 ⇒ 抛 `NoStackTraceException("验证结果为空")`
- **根因2**：`AnalyzeUrl` 用 `getAbsoluteURL(baseUrl, ...)`，搜索 baseUrl 恒为 bookSourceUrl ⇒ searchUrl 返回 `/search/xx` 相对路径时，登录面板「切换网址」写入的 `source.getVariable()` **完全不生效**
- **修复**：searchUrl 改为绝对 URL（`h=source.getVariable()||主站; h+'/search/'+encodeURIComponent(k)`）；loginCheckJs 弹**搜索页**而非 baseUrl，并加 try/catch + 回包洁净度校验，失败自动切 `.net` 并种 `nginx_waf_passed=1`
- **验证**：node 四分支仿真全绿；LT 端 MCP 实测搜索16本→详情→目录→正文全链路通过；E 端代码与规则回读一致
- **261029 三修（最终形态）**：改用**镜像透明兜底**——loginCheckJs 检测到 CF 时先 `cookie.setCookie(net,'nginx_waf_passed=1')` 再 `java.connect(net+'/search/'+kw)`，用镜像结果直接返回（`java.connect` 返回真 StrResponse、`checkRedirect` 不换源、bookUrl 相对路径自动跟随镜像域名）；镜像也不可用才弹搜索页过盾；仍失败仅 toast 提示。同时 `searchUrl` 的 webView 通道**只在 CF 主站开启**（实测土盾站走 webView 只得 0 结果），`bookUrlPattern` 扩为 `xiguashuwu2?\.(?:com|net)`。LT 实测：都市 100 本、清和 16 本，详情/目录/正文全链路通过

---

# 【v4 · 261214 全量体检重写】站点整站换域名 + 自建JS盾

> 本章接着上面的 v3 继续更新（同书源覆盖旧源，不新建文档）。成品：[西瓜书屋_xiguashuwu.net_v4.json](./西瓜书屋_xiguashuwu.net_v4.json) ｜ 经验：references/方法-站点整站换域名与自建JS盾五坑-西瓜书屋v4.md

## 站点情报（2026-12-14 实测，与 v3 相比全部变化）

| 线路 | v3 状态（261029） | v4 实测（261214） |
|---|---|---|
| `www.xiguashuwu2.com` | 主站，CF managed challenge | **已失效**：302 永久跳 `www.xiguashuwu7.com` |
| `www.xiguashuwu7.com` | 不存在 | **新站**，挂站点自建混淆 JS 盾（`/_guard/delay_jump.js`），首访拦成 **58 字节壳页** |
| `www.xiguashuwu.net` | 备用，土盾 `nginx_waf_passed=1` | ✅ **完全免验证**（清空 cookie 后仍 200 直出，土盾已撤） |
| `www.xiguashuwu.com` | 备用，http 土盾 | ✅ 301 → `.net`，内容同源 |

- `.net` 与 `.com` **内容与后端完全一致**（同 book id / 同更新时间 / 同 20 条列表），现役只有这两条可用
- 7.com 的盾会下发 `guard` / `_ok2_`（96 字节二进制签名）/ `guardret` / `_err`，**由混淆 JS 现算，纯 HTTP 栈无法复刻** ⇒ 只能「过一次真浏览器长期有效」或直接换站
- ★ 关键反直觉：`java.ajax` 打 2.com 拿到 58 字节壳页，但 **`java.connect` 打同一个 2.com 却能跟随 302 + 带 CookieStore 里的 `_ok2_` 拿到 8622 字节真实正文** ⇒ 判断站点死活不能只看 curl/ajaх 的壳页

## v4 修复的 5 个实测缺陷

1. **域名整体迁移**：`bookSourceUrl` 改 `https://www.xiguashuwu.net`；`searchUrl` 按 `source.getVariable()` 拼**绝对 URL**（搜索/发现入口 baseUrl 恒为 bookSourceUrl，相对路径会让切站变量失效）
2. **旧域名书籍无法迁移（最隐蔽）**：详情/目录/正文阶段 `baseUrl` 恒为 `bookSourceUrl`（`WebBook.kt` 源码实锤），用 baseUrl 判域名永远无效 ⇒ 改用 `result.url()` 取真实请求地址，命中旧域名时**同路径换新域名重取**
3. **目录分页三形态 + 单页自环**：第1页是真实 href `/book/1/catalog/2.html`；中间页是 `javascript:runbookjump/gobookjump('id','页')`；单页书是 `javascript:gotochapterjump('id','1')` **页码指向自身** ⇒ 旧 `text.下一页@href` 会自环或取到 javascript 串
4. **乱序正文丢字**：旧版在 UpWz 分支按内容跳过广告块，但 slots 下标用的是块序号 i，跳过会**整体错位**（`/book/6/1_2.html` 实测丢 22 字：868→846）
5. **广告用数字 HTML 实体隐藏**（`&#104;&#116;&#116;...`），纯文本正则抓不到；另「本章节暂未购买」占位页会把广告墙吐给用户

## v4 关键规则片段

**目录 nextTocUrl（内容级边界 + 双形态）**
```js
@js:(function(){
var h=String(result||'');
var tot=h.match(/\(第<span>(\d+)<\/span>\/<span>(\d+)<\/span>页\)/);
var cur=tot?parseInt(tot[1],10):1, all=tot?parseInt(tot[2],10):1;
if(cur>=all){return null;}                       // ★ 先按页内文字判边界，越界页显示(第2/1页)也成立
var m=h.match(/<a href="([^"]+)" id="next">下一页<\/a>/);
if(!m){return null;}
var u=m[1];
if(u.indexOf('javascript')===0){
  var g=u.match(/\(\s*'?(\d+)'?\s*,\s*'?(\d+)'?\s*\)/);
  if(!g){return null;}
  var pg=parseInt(g[2],10);
  if(!(pg>cur)){return null;}                     // ★ 页码必须严格递增，杜绝自环
  return hb+'/book/'+g[1]+'/catalog/'+pg+'.html';
}
return u;                                         // 第1页真实链接
})()
```

**loginCheckJs 旧域名救援（`result.url()` 而非 baseUrl）**
```js
function urlOf(x){var u='';try{u=String(x.url?(typeof x.url==='function'?x.url():x.url):'')}catch(e){u=''}return u;}
var ru=urlOf(result);
var isOldDomain=ru.indexOf('xiguashuwu2.com')>=0;
var path=ru.replace(/^https?:\/\/[^\/]+/,'');     // 取路径，同路径换域名重取
if(isOldDomain){
  var hosts=['https://www.xiguashuwu.net','https://www.xiguashuwu.com'];
  for(var m=0;m<hosts.length;m++){
    try{ var r4=java.connect(hosts[m]+path);
      if(good(bodyOf(r4))){ source.setVariable(hosts[m]); return r4; } }catch(e){}
  }
  return result;  // 兜底不崩
}
```

**正文乱序还原（不跳块 + 负下标防护）**
```js
for(var i=0;i<blocks.length;i++){
  var v=parseInt(nums[i],10);
  if(isNaN(v)){continue;}
  var kk=v-Math.ceil((i+1)%code);
  if(kk<0){continue;}          // ★ 负下标防护
  slots[kk]=blocks[i];         // ★ 不在这里跳广告块，统一放文本层清理
}
```

## 实测结果（MCP debug_source 全链路）

| 环节 | 结果 |
|---|---|
| 搜索「清和」/「修仙」 | 16 本 / 100 本 ✓ |
| 详情（普通 / VIP带图标 / 排行带名次） | 书名·作者·分类·封面·简介·最新章节·目录链接 全对 ✓ |
| 目录 | 7 页 614 章正确合并；单页 29 章正确收尾不翻页 ✓ |
| 正文四形态 | 静态 C0NTENT / UpWz 乱序 / 空块 / 「暂未购买」占位页 全部正确 ✓ |
| 正文分页 | 2 页章节正确拼接 ✓ |
| 发现页 | 18 入口全通（category 0-15 + finish 51页 + rank 5页），每页 20 本 ✓ |
| 旧域名书籍救援 | 2.com 的详情→目录→正文 自动落到 .net 全链路正常 ✓ |
| `check_source` | 通过 1/1 ✓ |
| 静态门禁 + 5 段 JS 语法门禁 | 全通过 ✓ |

## 与 v3 的差异要点（避免踩回旧坑）

- **不要再开 `webView:true`**：v3 时代 CF 主站靠它过盾；v4 实测本站在 App 内 OkHttp 通道反而能过（跟随 302 + 带 cookie），webView 只会拿到 58 字节盾壳页 ⇒ 开了就是 0 结果
- **不要再用 `text.下一页@href`** 做目录分页（会自环）
- **`concurrentRate` 必须设**：`1,3000`（站点限频约 3 秒/次）
- **字图不变**：正文敏感字仍是 `wzbodyimg/*.png`（约 212 字节小图），按原图内联；站点已轮换哈希，不做文字映射
