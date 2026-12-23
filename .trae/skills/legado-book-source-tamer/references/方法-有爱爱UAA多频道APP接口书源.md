---
name: 方法-有爱爱UAA多频道APP接口书源
title: 有爱爱（UAA）APP 五频道聚合书源：令牌头注入、viewId 与发现页联动
description: 单书源聚合小说/视频/漫画/有声/漫剧的 APP 接口书源；JWT 请求头 token 现拼注入、viewId 必填、漫画 offset 语义、单文件视频无目录回退、发现页 select 联动与登录面板线路管理；适用同类 Flutter/JSON API 接口站
aliases: [UAA, 有爱爱, 有爱爱书源, com.uaa]
---

# 有爱爱（UAA）APP 多频道接口书源（261223 首版）

## 一、目标与总体结构

- APP：有爱爱 UAA v2.3.1（versionCode 11），包名 `com.uaa`，Flutter（libapp.so Dart 字符串），MT 工作区 `4dliuie8`。
- 单书源覆盖 5 频道：`novel` 小说 / `video` 视频 / `comic` 漫画 / `audio` 有声 / `manju` 漫剧。
- `bookSourceUrl = https://api.25jan241318.online`，`bookSourceType = 0`。
- 主 API 与备用线路来自免鉴权启动接口：
  `GET {api}/console/app/startup?currentVersionCode=11&appType=android`
  返回 `model.apiEndpointList`（`25jan241318`、`march24168` 可用；`25fb24168`、`t26jiu1603`、`t269yue1604` 也可通但 `isEnabled=false`）。
- 官网 `www.uaa.com` / `uaa.com` 连接被重置，**没有可用网页发布页**，因此登录面板用「线路接口」输入框 + 一键获取线路（解析 startup 的 apiEndpointList），不伪造发布页。
- 所有业务接口必须带头 `token: <JWT>`；否则返回 `{"code":1,"msg":"请登录","result":"fail"}`。token 有效期 7 天，登录返回 `model.id` 即 `viewId`/`uid`。

### 频道接口对照

| 频道 | search 路径 | size | 说明 |
|---|---|---|---|
| 小说 novel | `/novel/app/novel/search` | 50 | `intro?id=` / `catalog?id=&virtual` / `chapter?id=&viewId=&offset=&force=false` |
| 视频 video | `/video/app/video/search` | 50 | `intro?id=&viewId=&force=false` / `catalog/{id}` / `chapter?id=&viewId=&force=false` |
| 漫画 comic | `/comic/app/comic/search` | 51 | `intro?id=` / `catalog/{id}` / `chapter?id=&viewId=&offset=0&force=false` |
| 有声 audio | `/audio/app/audio/search` | 51 | `intro?id=` / `catalog/{id}` / `chapter?id=&viewId=` |
| 漫剧 manju | `/video/app/video/search?...&backendOnly=1` | 50 | 漫剧不是独立路径；搜索加 `backendOnly=1`，其余全部复用 video intro/catalog/chapter |

共同参数：`searchType=1&orderType=N&page=P`；`keyword` 可空（浏览）；`category`、`includeTags` **必须传中文名**（传分类/标签 ID 返回 0 条）。
各频道 orderType 来自 `/console/app/sort/options`（仅用于搜索/分类排序）；261223 增补后发现页已加真实 rank 榜单（见 §七，注意 **rank type 与 orderType 数字语义不同**）。

## 二、JWT 请求头 token 的现拼注入（核心）

书源全局 `header` 只放 UA / `Referer: https://www.uaa.com/` / `Accept-Language`，**不放 token**；token 存在书源变量 `uaa_tk`，由各链接模板的 `@js` 在请求前现拼 URL options：

```js
function UAA_optsExtra(S){
  var tk=UAA_get(S,'uaa_tk','');
  if(!tk) return '';
  return ','+JSON.stringify({headers:{'token':tk}});
}
function UAA_bookReq(ch,id,S){
  // novel/comic/audio: intro?id=；video/manju: intro?id=&viewId=<uid>&force=false
  // 返回 {api}/path... ,{"headers":{"token":"<JWT>"}}
}
```

链接模板（仿哔哩轻小说 API 源）：

```js
bookUrl = https://api.25jan241318.online/uaa/book/{ch}/{id}@js:UAA_bookReq("{ch}","{id}",source)
tocUrl  = https://api.25jan241318.online/uaa/toc/{ch}/{id}@js:UAA_tocReq("{ch}","{id}",source)
chapUrl = https://api.25jan241318.online/uaa/chap/{ch}/{bid}/{cid}@js:UAA_chapReq(...)
```

- `bookUrlPattern = .*/uaa/book/(novel|video|comic|audio|manju)/\d+.*` 能命中详情 URL，且不会误伤搜索/发现 URL。
- `AnalyzeUrl.analyzeJs()` 先于 `replaceKeyPageJs()`：发现 URL 里把 `{{page}}` 放在 `@js:` 前缀中，`UAA_withOpts(result,source)` 只追加 `,{"headers":...}`，随后 `{{page}}` 仍会被替换。实测 LT 发现页 `page=1` 成功。
- 每条请求的 token 取当前变量，换号/重登立即生效；最终正式源不硬编码账号/token。

### viewId / uid

- 必需接口：`video intro`、`video chapter`、`novel/comic/audio chapter`。缺 `viewId` 返回「非法操作」或空。
- `uid` 存变量 `uaa_uid`；缺失时规则可从 `uaa_tk` 的 JWT payload 用 `Packages.java.util.Base64` 解出 `id` 兜底。
- 调试版可临时把 token/uid 写在 jsLib 顶部 `UAA_DBG_TK/UAA_DBG_UID` 作 fallback；**交付正式版必须清空**（本次已清空并验证 JSON 中无账号与 token）。

## 三、列表 / 详情 / 目录 / 正文

### 1. 搜索与发现列表

- `ruleSearch.bookList` / `ruleExplore.bookList` 都调 `@js:UAA_list(java,source,result,baseUrl)`。
- 返回 `Packages.java.util.ArrayList`，逐项 `JSON.stringify({name,author,kind,intro,coverUrl,lastChapter,wordCount,bookUrl})`，字段规则用 `$.name` 等（E 版兼容）。
- 频道识别 `UAA_chanByUrl(baseUrl)`：`/video/app/video/` 且含 `backendOnly=1` → `manju`，否则 `video`。
- 搜索节流：`searchUrl` 里用 `uaa_last_search` + `Thread.sleep` 温和 1.2s；`concurrentRate: 1/800`。不主动探测站点限频。

### 2. 详情（ruleBookInfo.init）

`@js:UAA_infoInit(result,baseUrl,source,book)`：
- 生成 `{name,author,kind,intro,coverUrl,lastChapter,wordCount,tocUrl}`；
- `intro` 把简介 + 作者/分类/标签/状态/章节/字数/图片/时长/评分/观看/收藏/更新/最新/视角/性向/篇幅/肉量/VIP/价格拼成多行；
- `coverUrl` 走 `UAA_cdn()`（相对路径补 `https://cdn.uameta.ai/file/bucket-media`）；
- **同时写 `book.type`**：小说 8、视频/漫剧 4、漫画 64、有声 32。

### 3. 目录（ruleToc.chapterList）

`@js:UAA_tocList(result,baseUrl,source,book)`：
- 先按 `baseUrl` 识别频道并**在错误返回之前再写一次 `book.type`**（`WebBook.getChapterListAwait` 每次刷目录会 `removeAllBookType` 冲掉详情页设置）。
- 小说 `model.menus[]` 兼容多卷：有 `children[]` 的节点输出卷标题（`isVolume=true`、`url=''`）并递归展平子章节（实测 9 卷 2318 章全部展开）。章节 `url` 用 `UAA_chapUrl(ck,bid,nid)`。
- 视频/漫剧/漫画/有声直接遍历 `menus[]`；`tag` 标注 `[VIP]/[会员]/[N U币]`（仅非游客限制）。
- **单文件视频回退**：部分视频 `chapterCount=0`、`catalog` 的 `menus=[]`，但 `intro.model.url` 直接给 m3u8。此时目录输出单条 `{name:'正片', url:UAA_bookUrl(ck,bid)}`（章节链接指回 intro 模板），正文规则再从 `intro.model.url` 取直链。否则目录空会让后续正文抛 `ContentEmptyException`。

### 4. 正文（ruleContent.content）

`@js:UAA_content(result,baseUrl,java,source,book,chapter)` 按频道分支：
- 小说：`model.lines[]` 字符串数组。逐行去 HTML 标签/实体；遇到「以下正文内容已隐藏」/`login_click` 截断并追加提示；遇到广告尾巴（`本网站永久域名`、`为获得最佳浏览效果`、`欢迎您加入UAA`、`有爱爱每日更新丰富多彩`、`最新热门色情视频`、`UAA热门板块`、`为什么要使用VPN`）提前结束；截断时去掉末尾省略号行。免费章/会员章实测都会带广告尾和隐藏提示。
- 漫画：`model.images[]` 全部拼 `<img src="...">`（双引号），无图时兼容 `originalImages[]`，仍无图按 VIP/会员/付费提示。**`offset` 是相对锚点的章节偏移而非图片分页**：对相邻章节实测 `offset=0` 才返回本章；正文 URL 固定 `offset=0`，按接口返回的全部 images 渲染，不臆造分页。
- 视频/漫剧：取 `model.url` 返回 m3u8 直链（如 `https://cdn.uameta.ai/file/bucket-media/video/.../video.m3u8`）。无目录单文件走 intro 分支同样有 `model.url`。实测 CDN 分片是 `.jpg` 伪装 MPEG-TS（magic `47 40 11 10`），无 `#EXT-X-KEY`。
- 有声：取 `model.url` 返回 mp3 直链；`result=fail` 或 url 为空时 `toast` 提示会员/VIP/付费并返回空串（播放器会提示未获取到资源链接）。实测部分书（如 id `4156` 第1集）返回可用 `https://cdn.uameta.ai/file/bucket-media/audio/13191.mp3`，多数章节需会员/付费。

## 四、发现页（无 emoji）与 select 联动

`exploreUrl = @js:UAA_explore(java,source,typeof infoMap!=='undefined'?infoMap:null)`，返回 JSON 数组：

1. **首项必须是可直接请求的 URL**（`全部`，check_source 会取首个非空 `kind.url`）；URL 含 `{{page}}` 与 `@js:` 尾缀。
2. 4 个 select：`频道`（小说/视频/漫画/有声/漫剧）、`排序`（各频道 orderType 标签）、`标签分组`（一级标签父组）、`标签`（当前分组下二级标签）。
3. `全部 + 一级分类` 按钮直达列表（带当前排序/标签）；不列 `AI生成`（视频分类实测 0 条）。
4. 分类与标签数据来自 `/xxx/app/xxx/categories` 与 `/tags`：小说 15 分类 / 555 标签 17 组、视频 5 分类（去空 AI生成） / 807 标签 13 组、漫画 `categories` 为空改用 `日漫/韩漫` / 304 标签 10 组、有声 5 分类 / 206 标签 8 组；漫剧标签复用视频标签，分类 `AI短剧`。

### 发现页刷新与 infoMap 的坑

- 整串 `exploreUrl` 会被 `ACache` 缓存（key = md5(bookSourceUrl+exploreUrl)），select 的 `action` 必须写 `java.refreshExplore()`（单字符串，不是数组）才会清缓存重求值重绘。
- **action 环境只有 `java`(SourceLoginJsExtensions) 与 `infoMap`，没有 `source`**：动作里用 `java.getSource()` 拿书源对象；`java.toast`/`java.refreshExplore` 可用。
- `infoMap` 是 Java Map：写入用 `im.put(k,v)`（封装 `UAA_imset` 同时兼容普通对象），读取先 `.get` 再 `[]`（`UAA_imv`）。
- select 切换频道后重置排序为默认标签、标签分组/标签回「全部」，同步写 `infoMap` 与书源变量，避免重绘时 live InfoMap 滞后。
- **登录面板切频道必须调 `source.refreshExplore()`**：面板里的 `java` 是 `SourceLoginJsExtensions`，它的 `refreshExplore()` 只是 `reUiView()` 重绘登录框，**不清发现页 aCache**；`BaseSource.refreshExplore()` 才清，再 `java.reLoginView(false)` 重绘面板。发现页 select 的 `java.refreshExplore()` 走 ExploreAdapter 的 callback，会清缓存并重载，行为不同。
- 登录面板切换频道：写 `uaa_ch` 并清空 `uaa_sort/uaa_tgroup/uaa_tag`，与 `searchUrl`（读 `uaa_ch`）和 `exploreUrl`（读 `uaa_ch`）双向联动。

## 五、登录面板与线路管理（loginUrl 自包含）

- `loginUrl` 顶层定义完整 `UAL_` 函数库（不依赖 jsLib）；`loginUi = @js:UAL_loginUi()`；`loginCheckJs` 检测响应含 `"请登录"` 时 throw 提示到登录面板登录。
- 账号密码登录：`POST {line}/console/app/login`，`Content-Type: application/x-www-form-urlencoded`，字段 `loginName/password/platform=app`。用 `Packages.okhttp3` 的 `OkHttpClient + Request.Builder + FormBody.Builder`，避免依赖各版 `java.post` 差异；响应 `resp.code()` 取状态码，`resp.body().string()` 取正文。
- 登录成功保存 `uaa_tk/uaa_uid/uaa_nick`；检查登录：`GET /console/app/user/info` 带 `token` 头；退出登录清空变量。
- 线路接口：默认主 API，输入框 key 用 `线路接口`；一键获取线路解析 `startup.model.apiEndpointList`，保存 `uaa_hosts`（`[{name,url}]` JSON）、重置 `uaa_pingmap`；测试延时逐条请求 startup，用时 ms 写入 `uaa_pingmap` 并自动切最快；线路按钮 `viewName` 动态显示 `123ms · 1号 主机`（ms 在网址前防截断，`--ms` 表示未测，`[当前]` 标记）。
- `loginUi` 的按钮/文本 `name` 不要写 `title`；动态 `viewName` 首尾单引号且长度 3..19 才当字面量，否则在 `loginUrl + viewName` 环境求值（可读 `source.get`，无 `java`）。每个动作带 Toast 并 `java.reLoginView(false)` 刷新面板。
- `login()` 顶层函数：已有 `uaa_tk` 直接 `return 'ok'`；若面板里账号密码都填了则尝试 `UAL_doLogin()`，失败抛错；不硬编码账号密码。

## 六、验证记录与复用清单

本次实测：
- 本地 node `test_js.js`：5 频道 searchUrl / 列表解析 / bookReq 现拼 headers / 4 类详情 init / 4 类目录 / 4 类正文 / 5 频道发现 JSON（4 select + 分类数）/ select 动作 / 登录 UI 与动态 viewName 全部 PASS。
- LT MCP：双端 LAN 保存后回读 `diffs=[]`；`check_source 1/1`（`uaa_ch=小说` 时）；`debug_source` 覆盖小说（后宫→详情→目录→正文）、视频（后宫→单文件正片 m3u8）、漫剧（后宫→私教后宫→目录→m3u8）、漫画（后宫→目录 11 话→2 图正文）、有声发现（`::` URL→4156 详情→目录 3 集→mp3）。
- LT `eval_js`：`UAA_explore` 5 频道、`UAA_setChEvt` 视频/小说往返及 infoMap 同步、`UAL_fetchLines` 5 线路、`UAL_ping` 测速（ms 前置显示）、`UAL_http` GET/POST 均通过。
- E 版：LAN 1125 保存回读 `diffs=[]`；WS 1126 `debug()` 小说搜索全链路、漫剧 `::` 发现全链路通过；正式源未登录搜索触发 `loginCheckJs`「请先登录…」符合预期。
- **check_source 依赖当前频道变量**：切到「有声」时首本可能是有声会员书，正文返回空会报「搜索正文失效」；把 `uaa_ch` 切回「小说」并 `source.refreshExplore()` 后 `check_source 1/1`。

### 新坑速查

1. `viewId=<uid>` 是 video intro/chapter 与三频道 chapter 的硬门槛，从登录返回 `model.id` 保存，别省。
2. 视频分类/标签筛选传 ID 全 0，必须传中文名。
3. 漫画 `offset` 不是图片分页；固定 `offset=0`。
4. 视频单文件（catalog 空）要回退目录「正片」并读 `intro.model.url`，否则正文空异常。
5. `book.type` 必须在 `ruleBookInfo.init` 与 `ruleToc.chapterList`（错误返回前）都写；书架旧书要删除重加才生效。
6. 发现页缓存 key 含 exploreUrl：select action 单字符串、action 环境用 `java.getSource()`；面板切频道用 `source.refreshExplore()` 清缓存。
7. 小说 lines 带广告尾与隐藏提示：截断提示行 + 清广告行 + 去尾省略号。
8. 有声大量会员/付费：空 url 时 toast + 返回空；目录标 `[会员]/[VIP]/[U币]`。
9. 调试版 token 兜底（`UAA_DBG_TK`）交付前必须清空；正式版回读确认无账号/token。
10. `AnalyzeUrl` 先 `@js` 后 `{{page}}`，发现 URL 的 `@js` 尾缀与 `{{page}}` 可共存。

## 七、发现页排行榜（261223 增补）

按用户要求给发现列表加各频道排行榜。通过 ProxyPin 实时抓包（用户在 APP 里逐个打开排行榜页）+ MT 搜 libapp.so Dart 字符串确认了真实接口：

### 1. 接口形态（抓包实锤）

- `GET /{ch}/app/{ch}/rank?type=N&count=100` —— `model` **直接是数组**（不是 `model.data` 分页信封），无 page 参数；count 可到 100。
- `GET /{ch}/app/{ch}/collect/rank?count=100` —— 收藏榜，同样是数组信封。
- **type 真实语义（261223 修正，用户实测前三书名 + ProxyPin 点 tab 时序实锤）：1=周榜、2=月榜、3=年榜、4=热榜（历史总热度）**。novel 5 榜（热榜 4 / 周榜 1 / 月榜 2 / 年榜 3 + collect 收藏榜）；video / comic / audio 各 4 榜（1/2/3 + collect，无热榜 tab，抓包从无 type=4 请求）。
- ★坑：**rank 的 type 与搜索 orderType 的数字语义完全不同**（orderType 里 1 是点击量类），首版照搬 orderType 标签导致五榜整体错位一档，用户报各榜前三才暴露；tab 真实顺序：热榜→周榜→**收藏榜（第二位）**→月榜→年榜。
- **漫剧没有 rank 接口**：APP 漫剧排行榜页实际请求 `video/search?orderType=N&page=1&size=100&backendOnly=1`，热播榜=3、口碑榜=5、新剧榜=2（与 `/console/app/sort/options` 的 `manju.rank` 场景一致）；此形态可 `{{page}}` 翻页。
- type=5 各频道返回空数组（没用）；video 周榜(type=1) 85 条 / 月榜(type=2) 43 条 / 年榜(type=3) 75 条 / 热榜(type=4) 100 条，内容各不相同（均非简单截断），novel type=2 与 type=3 同理，是真实的不同榜。
- APK Dart 字符串池可直接看到页面名：`小说排行榜/视频排行榜/漫画排行榜/有声排行榜/漫剧排行榜`、`周榜/月榜/年榜/收藏榜/热播榜/口碑榜/新剧榜`，rank 路径常量 `/novel/app/novel/rank` 等也在池里（`mt_apk_native_search_dart` 搜 `/rank` 一次全出）。

### 2. 书源实现

- `UAA_RANKS` 表配置各频道榜单；`UAA_rankUrl(S,ck,r)` 生成榜单 URL：rank/collect 形态带 `@js:UAA_withOpts(...)` 尾缀（无 `{{page}}`），漫剧形态是 `searchType=1&orderType=N&page={{page}}&size=50&backendOnly=1`。
- `exploreUrl` 在分类按钮后追加 `type:'button'` 的「排行榜」分组标题（`url:''`，`layout_flexBasisPercent:1` 独占一行）+ 各榜单按钮（三列）。榜单是固定入口，不带排序/标签筛选参数；按钮顺序按 APP tab 真实顺序排（收藏榜第二位，不是最后）。
- `UAA_list` 兼容两种信封：`model` 是数组直接用（rank），否则取 `model.data`（search）。

### 3. ★★新坑：rank 响应的数字 id 会丢精度（本次真机实锤）

`rank` / `collect/rank` 响应里的 `id` 是 **JSON 数字**（19 位雪花 ID，如 `1216148458814181376`），超过 JS 安全整数 `9007199254740991`（16 位），`JSON.parse` 会舍入：`...181376` → `...181400`、`...0071936` → `...0072000`。用错误 id 请求 intro 必返回「未检索到数据」→ 目录/正文全空。**搜索接口的 id 本是字符串所以一直没暴露**，首次引入 rank 数据才踩中。

正解：解析前正则把超长无引号整数预转字符串（`UAA_bigIdFix`）：

```js
function UAA_bigIdFix(t){
  return UAA_v(t).replace(/("(?:id|novelId|videoId|comicId|audioId|menuId|chapterId|bookId)":)\s*(\d{15,})/g,'$1"$2"');
}
```

所有 JSON.parse 入口（列表/详情/目录/正文）统一走 `UAA_parse = JSON.parse(UAA_bigIdFix(t))`。验证点：debug 榜单条目「获取详情页链接」末段 id 与列表响应原 id 逐位一致（本次修后 video rank 75 条、audio rank 50 条全链路 → m3u8/mp3 直链通过）。

诊断指纹：列表 50~100 条全出但点开全部「未检索到数据」+ 详情页链接尾部 3~4 位数字与响应不符（手机真机不好对，最稳是 node 里 `JSON.parse` 后比对 id）。

### 4. 验证记录

- node 单测：5 频道榜单 URL 与数量、数组信封解析、搜索信封回归、数字 id 修复全 PASS。
- LT `debug_source`：novel rank type=1（100 条→详情→8 章目录→正文）、novel collect rank（100 条→151 章目录→正文）、comic collect rank（100 条→156 话→48 图正文）、video rank type=3（75 条→单文件正片 m3u8）、audio rank type=1（50 条→mp3 直链）、manju 热播榜（50 条→15 集目录→m3u8）。
- 双端 LAN 回读 `diffs=[]`；check_source 1/1。
- **261223 榜单错位修正复测**：LT `eval_js` 走书源真实链路（`UAA_list` + token 注入）拉 novel 五榜前三，与用户 APP 实报逐字一致（热榜=仙子破道曲…、周榜=【加量插图版】…、月榜=刚上大学合欢宗…、年榜=只要说"帮我个忙"…、收藏榜=反派：我的母亲是大帝…）；修正后重建双端回读 diffs=[]，node 单测 ALL TESTS PASSED。

### 5. 261223 修正记录：rank type ≠ orderType

- 现象：书源五个榜单与 APP 对不上（书源"周榜"实为 APP 热榜内容，整体错位一档）。
- 定位：用户报各榜前三书名 → python 直连接口拉五榜前三一次锁定错位关系 → 复用 ProxyPin 历史抓包按"用户点 tab 的请求时序"核对 tab 顺序（novel：type=4→1→collect→2→3，与报榜顺序热→周→收藏→月→年完全吻合；video/comic/audio 全程无 type=4 请求 → 无热榜 tab）。
- 修正：`UAA_RANKS` 改为 `novel:[['热榜',4],['周榜',1],['收藏榜','collect'],['月榜',2],['年榜',3]]`，其余频道 `[['周榜',1],['收藏榜','collect'],['月榜',2],['年榜',3]]`，按钮顺序同步。
- 经验：**排序/榜单类数字参数的语义必须用"实测数据比对"确认，不能从另一接口的 sort/orderType 标签类推**——两个接口数字形似但语义各自独立定义；抓包时序（请求发出的先后=tab 排布顺序）是低成本高置信的旁证。
