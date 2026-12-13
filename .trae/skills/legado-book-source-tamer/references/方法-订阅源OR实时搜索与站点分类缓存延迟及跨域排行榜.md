# 方法：订阅源 OR 实时搜索绕站点分类缓存延迟 + 跨域排行榜（ExHentai v6）

> 261114。ExHentai 订阅源 v6：「⭐ 关注列表不显示」修复 + 排行榜列表。两个主题：
> ①站点分类页有站方缓存时改用实时搜索通道；②排行榜等资源在另一域名时跨域取数与分页跟随。

## 一、主题一：站点分类页有站方缓存延迟 → OR 实时搜索

### 1. 根因定性方法（对照实验闭环）

「关注列表不显示」两类根因要先分离：
- **数据真的没有**（账号没订阅任何 tag）→ 用诊断面板回报名单大小；
- **数据有但站点页有缓存**（订阅后 ~1h 才出现在 /watched）→ 空态页不代表空数据。

本次定性链（全在沙盒 curl 完成）：
1. POST /mytags 订阅 tag → 302（站方 POST→GET 重定向，302 不能判成败）
2. GET /mytags 回读 → `tagwatch_513301 checked` 确认订阅成功
3. GET /tag/character:ronova → 实时 153 个画廊（**数据存在**）
4. GET /watched → 恒 3527B 空态页（"You do not have any watched tags"）
5. /watched 全参数变体（?_=ts / ?f_search= / ?next= / ?f_watched=on&advsearch=1）→ 全部同样空态
   ⇒ **站点侧缓存**，无实时参数可绕

### 2. E-Hentai 搜索 OR 语法（EHWiki 权威 + 实测）

- **OR 是词条前缀 `~`，词条间空格分隔**：`~"tag1$" ~"tag2$" ...`
- `$` = 精确匹配；不加引号的裸词也能 OR，但含空格的 tag 必须带引号
- 中缀 `~`（`a~b`）在带引号/带冒号的词条上失败（实测 "No hits"），不是可靠写法
- URL 长度实测 26 tag（1086 字符）正常返回 334,896 结果；>26 未测，源里 cap 26
- GET 参数 f_watched=on/1 全被站方忽略（高级搜索复选框是 POST 语义，GET 无效）

### 3. 标签来源：/mytags 解析

```regex
id="usertag_(\d+)">([\s\S]*?)(?=<div id="usertag_|id="mytag"|$)   # 段切分
id="tagwatch_N"[^>]*checked                                        # watched 判定
id="tagpreview_N"[^>]*title="([^"]*)"                              # tag 全名
```

### 4. ★源码级铁律：URL 类 @js: 环境没有 loginUrl 函数作用域

`AnalyzeUrl.evalJS` 的 bindings **只有** `java/baseUrl/cookie/cache/page/key/speakText/
speakSpeed/book/source/result/infoMap` —— 没有 jsLib、没有 loginUrl 函数。

⇒ sortUrl 里生成的 `@js:EH_WATCHED_Q()` 会 ReferenceError。
正确做法：**URL 行内联自包含 JS**（IIFE 全部逻辑塞进单行），抓不到标签时回退站点页：

```
name::@js:"(function(){ ...自包含... return d+'/watched' })()"
```

- 字符串常量 `@js:` 用 `'@js' + ':'` 拼接（防大块内字面量被 JS_PATTERN 二次匹配的版本差异）
- JS_PATTERN = `@js:((?s:.+?))(?=<js>|$)|<js>((?s:.+?))</js>`：首个 @js: 吞到 <js> 或串尾
- loginUrl 里的同名函数 EH_WATCHED_Q 只服务登录面板按钮（面板环境有完整 loginUrl 作用域）；
  **两处逻辑必须同步维护**（注释里写明）

### 5. 交付结构（v6 实际写法）

- sortUrl「⭐ 关注」行 = `@js:` + JSON.stringify(自包含 IIFE)
- IIFE 内：读 ehCookie/ehIgneous → 构造两项+igneous Cookie → java.ajax /mytags →
  解析 watched 名单 → 拼 OR 查询 → `d+'/?f_search='+encodeURIComponent(...)`；任何失败 return d+'/watched'
- loginUrl 追加 EH_WATCHED_Q（面板「⭐ 关注列表说明」按钮用，回报三分类失败原因）
- loginUi 插一行 button（name 中文、无 viewName 走 null 分支显示 name）

## 二、主题二：跨域排行榜（toplist.php 只在表站）

### 1. 站点事实（三方交叉：nginx 404 实测 + Venera ehentai.js 源码 + EHWiki）

- `exhentai.org/toplist.php` → nginx 404（**里站没有此路径**）
- 排行榜永远在 `e-hentai.org/toplist.php?tl=N&p=M`
- tl 值：11总/12年/13月/15昨（画廊榜）；21-75 是上传者/打标/H@H/种子/清理/评分榜
- 里站账号 SSO 同一 Cookie 对表站有效；Venera 的做法是结果 id 的 e-hentai 域名
  替换成 exhentai（画廊详情在里站一样开）——本源不做替换，直接进详情页走现有链路
- 分页 **p 从 0 开始**（与画廊搜索 ?page=1 起、分类 ?next=GID 游标三套体系并存）

### 2. 分页器 table.ptt 结构（实测）

```
非末页右箭头  <td onclick=...><a href="...&p=N+1">&gt;</a></td>
末页右箭头    <td class="ptdd">&gt;</td>   ← 无链接！
```

ruleNextPage 顺序：①抓箭头链接（`<td...><a...>&gt;</a></td>` 锚定）→ ②`ptdd>&gt;`
无链接 ⇒ 末页返回空 → ③兜底 max+1 必须 **cap 199**（防末页伪造 p=200 幽灵页）。
排行榜站点上限 200 页（p=0..199）。

### 3. 行结构兼容性

排行榜行 = `table.itg.gltc` 的 tr，首列是 `<p>#名次</p><p>得票</p>`（多一列名次），
但 gl2c（封面/日期）/gl3c glname（glink+tags）与普通列表完全一致 ⇒
现有 ruleArticles/ruleTitle/ruleImage/ruleLink/rulePubDate **零修改兼容**。
真机 jsoup 验证：.glink / a[href*=/g/] / div[id^=posted_] / .glthumb img@src 全命中。

### 4. 不加的入口（甄别）

- `torrents.php` 是种子列表不是画廊列表（无 glink → title 空 → parseXML null 过滤掉）
- `favorites.php` 是 div.gl1t 布局（与 ruleArticles 兼容）但属收藏夹功能，未在需求内

## 三、验证配方（本次全绿路径）

1. **沙盒 curl 闭环**：POST /mytags 订阅 → GET /mytags 回读 → /watched 空态对照 →
   tag 页实时对照 → OR 语法 6 组对照（前缀 vs 中缀、引号、冒号、URL 长度）
2. **QuickJS/eval_javascript 编译**：4 个新块逐个 new Function（40 块全过）
3. **真机 Rhino（MCP eval_js）**：
   - sortUrl 关注内联 JS 端到端：真实 Cookie → /mytags → 26 tag → OR URL 1079 字符 ✓
   - ruleNextPage 双样本：p=0 → p=1 / p=199 → 空 ✓
   - 排行榜行 jsoup 字段抽取 4/4 ✓
4. **LAN 落库回读**：1122 仅 lastUpdateTime str→int 类型归一；1125 仅 enableReadRecord（E版 GSON 丢弃）

## 四、坑位清单

0a. ★**回滚基准铁律（261114 v6.2 事故）**：回滚/重建永远以「会话内改动前抓的 App 完整快照」为基准，绝不以本地版本文件为准——本地留档可能含用户从未确认采纳的静默版本（本次把静态 viewName 的 v5.4 当原版回滚，用户的动态开关按钮版 v5.3c 才是他在用的 ⇒ 第4次纠错）；快照须在首次投递前就抓并存档。
0b. ★**边界铁律（261114 v6 事故）**：用户没要求的字段一律不动——修「关注列表」+加排行榜只涉及 sortUrl/ruleNextPage，登录面板 loginUrl/loginUi 与需求零关联；擅自追加面板函数/按钮 ⇒ 用户报「按钮全没反应」并三次纠错。排障结论（App Rhino 编译全 OK）指向 OOM/未重载，但越权部分该回滚就回滚；全量回读 1122+1125 也可能触发 E 版 OOM（记忆教训），校验须串行、单端、读后即释放。
1. `/watched` 空态页 ≠ 没有订阅（站方缓存 ~1h）——诊断要先分「没数据」和「有数据但缓存」
2. `f_watched=on` GET 参数被站方忽略——高级搜索复选框是 POST 语义
3. OR 中缀 `a~b` 对带引号/冒号词条失败——必须用前缀 `~a ~b` 空格分隔
4. URL 环境无 loginUrl 函数作用域——内联自包含，或把函数塞进 loginUrl 只服务面板
5. toplist 在表站不在里站——跨域 URL 别拼 ehHost
6. ptt 末页右箭头无链接——先查箭头链接、再查 ptdd>&gt;、兜底 cap 199
7. 分页 p 从 0 起——与 ?page=1 起（搜索）、?next=GID（分类）三套并存，别混
8. torrents.php 无 glink——不是画廊列表，别加进 sortUrl

## 五、v6.4 全站 hosts 直连（dnsIp）与 eval_js 0B 定性

### 1. dnsIp 机制（LT/E 双版源码 + 真机正反对照实锤）
- **dnsIp 只能从 URL options 读**（AnalyzeUrl.analyzeUrl 里 `option.getDnsIp()`；headerMap 无此键、header <js> 无法注入）
- 真机对照：`dnsIp=127.0.0.1` → `ConnectException: Failed to connect`（选项生效）；同对象+正确 IP → 正常
- **★dnsIp 不能绕出口 IP 封禁**（封的是连接源 IP 不是目标 IP）；它只解 DNS 污染/解析漂移
- **★★URL options 双对象并排 `,{"a":1},{"b":2}` 无效**（paramPattern 只切首个 `,`，第二段被当 URL）——dnsIp 必须并进同一对象 `,{"headers":{...},"dnsIp":"..."}`（真机 0B vs ConnectException 对照实锤）

### 2. 全站注入点（ExHentai v6.4 实际清单，8 处）
sortUrl 关注行（options 一次 stringify）/ sortUrl 排行榜行（opt.dnsIp）/ searchUrl 模板尾 / loginCheckJs（JSON.parse(H) 并 dnsIp）/ ruleContent OPT 拼装（正文分页+favorites+mytags 共用）/ 页内 tag post（opt 顶层）/ 页内 fav post（opt 顶层）/ 页内 fetchOne（fromCharCode 拼装条件段）。
**headers 里放 dnsIp 是错的**（它是 URL options 顶层键）；页内 opt 结构 = `{method,body,headers:{...},dnsIp}`。

### 3. ★★★MCP eval_js 网络通道 0B 定性（本轮最重要发现）
`eval_js` 空白环境里 `java.ajax`/`java.connect` 对 exhentai **恒返回 0B**（连裸 URL、带 Cookie、禁压缩、OkHttp 栈全 0B），而**同一时刻 OkHttp 主栈请求 HTTP 日志全部 200 正常**（cf-ray 正常、300-600ms）。261107 的「双栈差异」实为 eval_js 环境专属。
⇒ **排障纪律：eval_js 里的网络对照组全部不可信；网络行为判断只看 HTTP 日志（OkHttp 主栈）或真实规则链触发**。机制类验证（ConnectException 判定选项生效）仍可用（异常串返回不受 0B 影响）。

### 4. 构建-验证闸门补丁
- Python heredoc 里写 JS 时，`'' if False else ''` 类 Python 语法漏进 JS 字符串 ⇒ **成品必须全文扫 `if False else`/`elif ` 等 Python 残留**再投递
- eval_js 传大 JS 用 base64 时手写解码器有 padding bug ⇒ 对照沙盒原文编译为准；>20KB 截断铁律仍有效
