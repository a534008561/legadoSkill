# 方法-发现页 @js 项 URL 与签名头（解决 check「发现失效」）

> 案例：人人书库 APP（com.renren.shuku 1.0.25，HMAC-SHA256 头签名）→ 书源「人人书库」
> 实测：2026-12-13；LT check_source 1/1 + `::@js:` 全链路；LAN 1122/1125 保存回读一致
> 适用：**发现页（exploreUrl 的 kinds）请求需要动态请求头/动态签名，且 check_source 必须绿**

---

## 1. 症状：debug 正常，check 报「发现失效」

发现项最初写成：

```
url: 'https://api/v1/books?sortid=1&page={{page}},{"headers":{{RR_headers(java,source,"/v1/books")}}}'
```

- MCP `debug_source` 用 `::URL`（已解析、带头）→ 20 本，详情/目录/正文全绿；
- 但 `check_source` 报 **[失败] 发现失效**；
- `get_http_log` 看校验器实际请求：`GET /v1/books?...&page=1` → **没有任何 X-Sign/X-Did 头**，响应 `{"code":403,"msg":"非法请求"}`，列表 0。

⇒ 不是签名算错，是**校验器吃掉了 option 里的 `{{...}}`**。

## 2. 根因

- `CheckSourceService` 的发现校验：`exploreKinds().firstOrNull { url 非空 }` 取**原始 kind.url** 交给 `exploreBookAwait`；
- 该链路只保证 `{{page}}` 被替换；URL 尾部的 `,{"headers":{{jsLibFn(...)}}}` 里模板没有被求值（或被吞成空），JSON 解析失败 → **整个 options 被丢弃** → 裸 URL 发出去；
- 搜索 URL 的 `{{RR_headers(...)}}` 位于整个 urlStr 上，走 `replaceKeyPageJs` 正常，所以「搜索绿、发现红」很容易误判成随机误报。

⚠️ 不要把它当成「@js exploreUrl 必然误报」：本例 exploreUrl 本来就是 `@js`，真正的问题是 **option JSON 里带 `{{}}`**。

## 3. 正解：整个 kind.url 用 `@js:`，返回「URL + option」字符串

`AnalyzeUrl.initUrl()` 对 `@js:` 开头的 url 先 `analyzeJs()`（此时 jsLib 共享作用域、`java`、`source` 都在），再 `replaceKeyPageJs()` 替换 `{{page}}`，最后发请求。

```js
// explore 的 @js 脚本里
function mk(path, q) {
  var a = "https://api.example.com" + path + "?" + q + ",{\"headers\":'"; // 注意结尾的单引号
  var b = "RR_headers(java,source,'" + path + "')";
  return "@js:'" + a + "+" + b + "+'}'";
}
out.push({ title: '玄幻·热度',
           url: mk('/v1/books', 'sortid=1&channel=1&order=&status=0&page={{page}}'),
           style: { layout_wrapBefore: true } });
```

生成的 kind.url：

```
@js:'https://api.example.com/v1/books?sortid=1&...&page={{page}},{"headers":'+RR_headers(java,source,'/v1/books')+'}' 
```

- 签名在 `@js` 求值时现算 → 每次发起请求都是新 ts/nonce；
- `{{page}}` 留在返回串里，由 `replaceKeyPageJs` 后替换，翻页正常；
- 若签名 payload **不含 query**（本例 `req|GET|/v1/books`），`{{page}}` 晚替换也不影响签名。

## 4. 拼接细节（易错）

1. `mk` 里 `a` 必须以**单引号**收尾（`",{\"headers\":'"`），否则拼出 `...{"headers":+RR_headers(...)` → 内层 `@js` 语法错 `Unexpected string`（本次实际踩到）。
2. 内层 `@js` 只用单引号包 URL 片段，`{"headers":` 里的双引号用 `\"` 转义；
3. 模板体内不能出现 `}}`；`+RR_headers(...)+` 这种结构安全；
4. 生成后必须离线跑一遍：把每种 kind 的 `url.substring(4)` 用 `eval()` 模拟（stub 掉 `RR_headers`），确认 0 个语法错、输出形如 `https://...page={{page}},{"headers":{...}}`；
5. 再做真机门禁：`debug_source(key="::@js:'...'+RR_headers(java,source,'/path')+'}'")`，日志里应看到**已解析且带头**的 URL、列表非空；随后 `check_source` 应 1/1。

## 5. 附带结论

- `loginUrl` 环境**不加载 jsLib**（见旧坑 4）：面板里要「检查登录状态 / 测速」就必须把 HMAC/uuid/注册逻辑**内联**进 loginUrl，函数名与 jsLib 完全隔离（本次用 `LK_*` 前缀），只依赖 `jv.get/put/ajax/toast`。探针：`eval(String(source.getLoginUrl())); LK_reg(java)` 必须返回 true、token 长度 32。
- 保存书源后 `sourceVariable` 里的设备 token 会被重置（本次保存后 did 不变、token 换成新的）→ 必须保留「token 缺失自动注册」分支，否则保存完第一次请求 403。
- 频道类目为空时不要生成入口：本站 channel4 的 27/28/29 的 `count=0`，`/v1/books` 恒返回空列表，删掉即可，避免发现页出现点开全空的分类。

## 6. 以抓包为准的发现页结构（人人书库 261213 返工）

- 返工原因：v1 自造 59 项（频道 + 4 板块 + 榜单频道 + 5 榜单 + 每分类×3 排序）太乱，用户要求「根据 ProxyPin 抓包重新生成」。
- ProxyPin 实际接口（这是 APP 真身，不要自造）：
  - 首页板块：`/v1/homemore?block=daily|good|finish&channel=N&page=N` —— 是 **good**，不是 moregood；
  - 猜你喜欢：`/v1/guess?channel=N&page=N`（独立接口，不是 homemore 的 block）；
  - 分类与榜单是**同一个接口**：`/v1/books?sortid=<categoryId|0>&channel=N&order=day|week|month|all|vote&status=0&page=N`；
  - 抓包里**没有** `/v1/rank` 调用 ⇒ 别用 rank（虽然能返回数据），APP 的榜单 = `sortid=0 + order=day/week/...`。
- 最终 8 项：`频道(select)` + 每日精选 / 好书推荐 / 完本精品 / 猜你喜欢 + `分类(select：全部+本频道类目)` + `排序(select：日榜/周榜/月榜/总榜/推荐榜)` + 分类书单。
- `order` 实测 day/week/month/all/vote 与 update/new 都生效且列表不同；`status` 0/1/2 分不出明显差异，固定 0（与 APP 抓包一致）。
- 频道只保留 APP 的 3 个（男生/女生/二次元）；文学(channel 4) 仅 1 个非空类目、APP 也不展示，删掉避免空分类。
- 验证：8 项全非空（每日精选/好书推荐/完本精品/猜你喜欢/分类书单），`check_source` 1/1，`::@js:` 分类书单全链路通过，LAN 1122/1125 双端保存。

## 7. 目录被截断在 500 章：`/v1/book/{id}/chapters` 是 500 条/页

- 症状：APP 内《童话逃生：勇闯病娇巢》1325 章，书源目录只有 500 章。
- 原因：`/v1/book/{id}/chapters?page=N` 默认每页 500 条；`data = {book_id,list,page,size}` 里的 `size` 是**每页条数(500)**，不是总章数，容易误判成「全书 500 章」。
- 正解：`ruleToc.chapterList` 的 `@js` 里按页循环，直到 `本页条数 < size` 或空页，按 `chapter_id` 去重，上限 60 页：

```js
var ps=500;
for(var pg=1;pg<=60;pg++){
  var raw=String(java.ajax('https://.../chapters?page='+pg+',{"headers":'+RR_headers(java,source,p)+'}')||'');
  var d=(JSON.parse(raw)||{}).data||{};
  var arr=d.list||[];
  if(!arr.length)break;
  if(d.size)ps=d.size;
  for(...) list.add(JSON.stringify({name:c.title, url:'.../chapter/'+c.chapter_id, vip:c.is_vip===1}));
  if(arr.length<ps)break;
}
```

- 每页都要**重新算签名**（同一段循环里逐页调 `RR_headers`），不要复用第一页的头。
- 实测：2076311=1325 章/3 页；22=1644 章/4 页；112=1001 章/3 页，全部抓全。
- 也可以用 `nextTocUrl`，但多一层解析、且要处理末页信号；一次 `@js` 内抓全更稳（3~4 次请求，约 2~4 秒）。
