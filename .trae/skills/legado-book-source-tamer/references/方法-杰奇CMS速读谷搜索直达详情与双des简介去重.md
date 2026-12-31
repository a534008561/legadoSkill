# 方法：杰奇 CMS 速读谷书源体检修复——搜索直达详情与双 .des 简介去重

> 站点：`https://www.sudugu.cc/`（速读谷，杰奇 CMS 静态站，UTF-8，游客全链路，无登录、无官方发布页）
> 成品：`examples/速读谷_www.sudugu.cc.json`
> 关联：[方法-服务端忽略页码参数与||分支空格陷阱](方法-服务端忽略页码参数与||分支空格陷阱.md)、[方法-目录顺序与章节去重铁律](方法-目录顺序与章节去重铁律.md)

## 一、站点结构与规则要点

- 搜索：站内表单 `POST /modules/article/search.php`，字段 `searchkey`、`action=login`、`searchtype=articlename`；只支持完整书名，不支持模糊搜索。命中单本时站点 **302 直达详情页**（`https://www.sudugu.cc/{书号}/`）。
- 详情：`div.item > .itemtxt`；作者 `.itemtxt p a`；分类用 `.itemtxt p span + span`（避免把“连载中/已完结”一起并入分类）；最新章节用默认索引 `class.itemtxt@tag.ul.0@tag.li.0@tag.a.0@text`。
- 发现（19 入口，无 emoji）：`最新更新 /top/lastupdate/{{page}}.html`、`阅读排行 /top.html`、`完结小说 /quanben/{{page}}.html`、16 个分类 `/fenlei/1..16/{{page}}/`；列表统一 `div.item` + `h3 a`。
- 目录：每页 1000 章，`nextTocUrl = #pages a.gr[href^="http"]@href`。第 1 页下一页是绝对链接，末页 `a.gr` 为 `href="#"`，按 `http` 前缀过滤后末页自然为 null，不再多抓一次 `#`（《道诡异仙》1025 章、2 页）。
- 正文：`.con@html` 保留 `<br>` 分段；章内分页 `.html` → `_2.html` → `_3.html`…，`nextContentUrl = text.下一页@href`。末页按钮文案变“下一章”，该规则自然返回空（不串章、不拼下一章）。

## 二、两个实测坑

### 1. 详情页有两个 `.des.bb`，`.des@text` 会把 SEO 文案拼进简介

详情页同时存在：

```html
<div class="des bb">真正的作品简介……</div>
...
<div class="des bb">《书名》无错字精校版由编辑人工手打而成，目前已完结……</div>
```

`.des@text` 会同时命中两段并用换行拼接。解法是取紧邻 `h2.op` 的第一段：

```text
h2.op + .des@text
```

### 2. 搜索直达详情时，`bookUrlPattern` 会让 Legado 用 `ruleBookInfo` 解析搜索项

设置 `bookUrlPattern = https?://(?:www\.)?sudugu\.cc/\d+/?$` 后，POST 搜索的 302 详情 URL 命中正则，`BookList.kt` 直接走“链接为详情页”分支，用 `ruleBookInfo` 生成搜索书籍，**此时搜索结果显示的作者/分类/简介/最新章节实际来自 `ruleBookInfo`**，`ruleSearch` 只作非跳转列表兜底。因此详细字段（尤其是简介去重）必须先在 `ruleBookInfo` 修好；否则旧版搜索日志里的作者/分类空白会被误判为 `ruleSearch` 问题。

### 3. 顺带避开旧源的 `||` 空格陷阱

旧源 `h3 a@text || h1 a@text`（`||` 两侧有空格）在发现页执行时第一支 `@text ` 带尾随空格恒空，第二支 `h1` 在列表页又不存在，表现为“列表 20 条但书名全空、书籍总数 0”。列表页全部是 `h3 a`，直接写 `h3 a@text` 即可（详见关联文档）。

## 三、搜索间隔与验证

- 站点未显示搜索间隔提示；按用户要求不主动探测频率。`searchUrl` 的 `@js` 内用 `source.get/put('sdg_search_last')` + `Thread.sleep` 做 **3 秒本地搜索节流**，并设 `concurrentRate: 2/1000` 兜底。
- `ruleSearch.checkKeyWord` 用完整书名 `道诡异仙`（旧值 `斗破` 非本站完整书名）。
- 验证：LT `check_source` 1/1；LT MCP 搜索/发现（最新更新、分类16、排行榜）/目录 2 页 1025 章/正文 4 页合并与末页 `_4.html` 不串章；E 版 WS 1126 搜索全链与发现页通过；双端 LAN 1122/1125 保存后回读字段 0 diff。
