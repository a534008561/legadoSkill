# 案例：哔哩轻小说🌟（www.bilinovel.net）搜索修复 + 全站体检 261116

**症状**：搜索无任何结果（`debug_source`：列表大小 1 → 书名空 → 书籍总数 0）。
**成品**：`examples/哔哩轻小说_www.bilinovel.net.json`（8974 B，已落库、`check_source` 1/1 通过）

## 根因（一条，实测锤死）

站点把**搜索**换成了「服务端图形验证码」门禁：搜索返回 `搜索验证` 页（4 位图片码，`search_challenge` + `/checkcode.php`），
通过后 30 分钟免验证。而书源原来那条 `searchUrl` 走的三步票据链

```
/search.html?search_guard=js   → 取 body 里的 jieqiSearchJs=
/search.html?search_guard=css  → 取 set-cookie 里的 jieqiSearchCss=
/search.html?search_guard=redeem&r=…  → 取 set-cookie 里的 jieqiSearchTicket=
```

**已被站点废弃**：三个端点现在统统只返回普通搜索表单页，`jieqiSearchJs=` 根本不存在 → `tk` 取空 →
拼出 `"headers":{"Cookie":"jieqiSearchTicket="}` 这种空值 Cookie 头 → 抓到的是验证码页 →
旧的 `bookList` 兜底分支把 og 元数据合成了一张**空书名卡片** → Legado 按"无书名"丢弃 → 0 本。

免检路全部实测过：`?searchkey=` GET、`/search/词_页.html`、`searchtype=author|tag`、同后端 `www.linovelib.com`、
`{"webView":true}` —— 统统同闸门，**只能人工过码**。

## 改了什么

| # | 位置 | 改动 |
|---|---|---|
| 1 | `searchUrl` | 删掉失效三步链（顺带省掉每次搜索 3 次白请求）；改纯 URL 拼接 + 按站点「第X/Y页」终止翻页（不写死页码上限） |
| 2 | `ruleSearch.bookList` | 三段式：①命中图形码 → `java.startBrowser(站点搜索页,标题)` + `java.toast` + `return []`（不 await、不重放）②正则取站点总页数写进 `java.put` 缓存供 searchUrl 限幅 ③正常 `java.setContent`+`java.getElement` ④保留精确命中 302 时用 og 合成卡片的兜底 |
| 3 | `ruleSearch.kind` / `ruleBookInfo.kind` | 清掉尾部空段 `&&` |
| 4 | `ruleBookInfo.wordCount` | 原规则整串吞下「290 万字\|连载\|已动画化」→ 改为只取 `12.8万字` |
| 5 | `bookUrlPattern` | 新增（`/novel/\d+.html`）防幽灵书 |
| 6 | `loginUrl` | 新增=站点搜索页，30 分钟过期后可从"书源菜单→登录"主动过码 |
| 7 | `ruleSearch.checkKeyWord` | `--URL`（无效写法）→ `约会` |
| 8 | `bookSourceComment` | 写清过码用法与限制 |

**未动**（体检确认本来就是好的）：`ruleBookInfo` 其余字段、`ruleToc`（437 条：412 章 + 25 卷，卷条 `isVolume` 正常）、
`ruleContent`（多页 `url_next` 链 + 防串章判据有效）、`exploreUrl`（6 组筛选频道，越界页 0 条自然终止）、`header`。

## 实测记录（全部在真机 legadoT 上）

- 搜索「恋爱」：`debug_source` 列表 30 本，书名/作者/分类/简介/封面/详情链接齐全，链路一路通到正文；
- 翻页判据：`第1/10页` 正确解析为 10 页 → `page>10` 时 `searchUrl` 返回 null；
- 过码通道：`java.startBrowser` 打开验证页 → 用户人工过码 → 随后 `java.ajax(搜索URL)` 直接拿到结果页
  （**内置浏览器 Cookie 能被书源网络栈复用**，这是本站方案成立的前提）；
- 验证码分支：用真实验证码页 HTML 喂进分支代码 → 浏览器成功弹出（关键词已预填）+ 吐司出现；
- `check_source` 1/1 通过；落库后 `getBookSources` 逐字段 diff = **0 差异**，enabled/customOrder/weight/group 保留。

## 坑位提醒（详见 references/方法-图形验证码站人工过码通道.md）

- `java.startBrowser(url)` 单参在本引擎报"找不到方法"，**必须 `startBrowser(url, title)` 两参**；
- `typeof java.xxx` **不能**判断函数是否存在（不存在的成员也返回 `"function"`），只能 try/catch 实调；
- 沙盒（机房 IP）会看到正文被截断成「內容加載失敗」，手机却是完整正文 —— **截断类结论必须回 App 复验**；
- `java.clearCookie()` 清不掉浏览器里那份 pass，无法用它人为造"过期"做回归；
- 同站两个入口的越界页行为相反：搜索回吐第 1 页（重复），发现页返回 0 条（自然终止）。
