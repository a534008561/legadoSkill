# 方法 - 笔趣阁 m.biquge.icu 书源与 Legado 字段名/换行/E版LAN端点坑

> 261205 实战沉淀。成品 `/workspace/biquge/笔趣阁_m.biquge.icu.json`（4.3KB），LT MCP 全链路 + E LAN 目录正文双端全绿。

## 一、站点结构（笔趣阁家族 WAP 模板，UTF-8）

| 项 | 实测结论 |
|---|---|
| 根域 | `https://m.biquge.icu`，移动域与 www 同库；curl 用 m 域时 meta/链接均回 m 域 |
| 搜索 | `POST /search`，body `s={{key}}`（UTF-8），无登录、robots 未写搜索间隔 |
| 详情 | `/booklist/<id>.html`，og meta 全字段；`og:novel:book_name` 带尾部「最新章节」需 `##最新章节$##` 去掉 |
| 目录 | **详情页自带全量目录**；全量目录在 `section.zxjz` 内、`div.gengduo` 之后的那个 `ul`；前面 `最新九章` 的 ul 必须排除 |
| 目录坑 | 全量 ul 末尾混入 `/zzbooklist/...` 广告 li ⇒ 选择器必须 `div.gengduo + ul li a[href^='/chapter/']`；某书 7120 条中含 1 条重复，App 自动去重到 7119 |
| 正文 | `section#nr > #tts-content@html`；`<br/>` 需替换成真实换行 |
| 章内分页 | 第一页有 `<a>下一页</a>` → `/chapter/<id>/<n>/2.html`；**第二页的 JS 变量 `next_page` 指向 `/booklist/...`（回目录），绝不能拿来当 nextContentUrl** ⇒ 只用 `text.下一页@href` 文本判据，末页无该链接自动 null，天然防串章 |
| 发现页 | 分类 `/category/<slug>/{{page}}`、排行 `/paihang/allvisit|allvote|size/{{page}}`、完本 `/full/{{page}}`；列表 `section.list li.tjxs`，书名 `span.xsm a[href^='/booklist/']`；**不写死页码上限**，跟随站点「下页」链接/空列表 |
| 搜索结果 | `div.slist ul.fk li a.blue`；分类文本是**未渲染模板字面量** `[{article.sortname}}]`，不可用；作者 `a[href^='/author/']@text` |
| UA | 移动 Chrome UA 与模板一致；书源 `concurrentRate=1,5000` 保守限速，不主动探测频率 |

## 二、本次 4 个新坑（★ 通用机制级，务必记住）

### 坑1：封面规则字段叫 `coverUrl`，不是 `cover`
- 写 `"ruleBookInfo": {"cover": "..."}` 时 **GSON 静默丢弃未知字段**：MCP 保存成功、debug「获取封面链接」恒空、回读 ruleBookInfo 里根本没有 cover。
- 正解：`"coverUrl": "meta[property=og:image]@content"`。所有成品源里 ruleBookInfo 的键都是 `coverUrl`（同类历史坑：`lastChapter` 不是 `latestChapter`）。
- 教训：书源 JSON 写入后**必须回读**，不能只看「已保存」。

### 坑2：正文 `replaceRegex` 的换行必须传**真实换行符**
- 规则串 `#tts-content@html##<br\\s*/?>##\\n`（JSON 里 `\\n` = 反斜杠+n）在 App 内输出满屏孤立字母 `n`。
- 根因：Legado 替换处理会消耗反斜杠转义，`\\n` 变成字面 `n`。
- 正解：JSON 里写 `"##\n"`（单个反斜杠+n，JSON 解析为 LF 字符），即
  `"content": "#tts-content@html##<br\\s*/?>##\n"`。
- 验证指纹：debug 正文若出现 `　　n` 独占一行，就是这个坑。

### 坑3：E 版 LAN Web 服务端点差异
- E 版 1125 **没有** `/getJsSourceApiTokenRequired`：未知路由会回显 `web/<path>` 文本（不是 JSON）。
- `/web/...` 前缀是错的（回显 `web/web/...`）；保存/回读端点与 LT 相同：`/saveBookSources`（吃数组）、`/getBookSource?url=`。
- 结论：E 版 LAN 先直接打 `/getBookSource?url=<存在的url>` 探活，不要依赖 tokenRequired 探活。

### 坑4：E 版 LAN 用 `/saveBook`+`/getBookContent` 验正文时，`origin` 必须=书源 URL
- `origin` 写书源显示名（如「笔趣阁」）→ `refreshToc`/`getChapterList` 报 `未找到对应书源,请换源`，`getBookContent` 30s 超时。
- 正解：`origin` 填 `https://m.biquge.icu`（即 bookSourceUrl），`originName` 才填显示名；随后 `/refreshToc` → 340 章 → `/getBookContent?url=&index=0` 1.2s 返回 3306 字符。

## 三、交付与验证闭环

1. MCP `save_source` 落库 → `debug_source`（关键词只搜一次，不探测频率）验证 4 条结果/7119 章/正文。
2. 发现字段坑 → 修 `coverUrl`+真实换行 → MCP 再保存 → 用**详情页 URL** 复测（避免二次搜索），封面/换行/章内 2 页全绿。
3. LAN LT 1122 `/saveBookSources` + `/getBookSource` 逐字段回读 PASS（整体 dict md5 会因字段顺序不同误报，必须逐字段比对）。
4. LAN E 1125 同端点保存回读 PASS；`/saveBook`(origin=URL) → `/refreshToc` 340 章 → `/getBookContent` 正文换行正确，无字母 n。

## 四、复用要点

- 笔趣阁家族同库站：先确认 og meta 是否齐全、全量目录 ul 是否被「最新九章」/广告 li 污染，再定选择器。
- 章内分页一律用 `text.下一页@href`，**不要**读页面 JS 的 `next_page` 变量（末站可能指向目录/下一章）。
- 任何书源 JSON 落库后都要回读关键字段；`coverUrl`、`lastChapter` 这类字段名错一个就静默失效。

## 五、补充：发现页封面不显示的根因与修复（261205 同日用户反馈）

- **现象**：发现列表书名/作者正常，但封面全空。
- **根因**：站点列表 HTML 是非法嵌套 `<li class="tjimg"><a><img></a>` 紧跟 `<li class="tjxs">书名/作者...`。jsoup 会展开为**兄弟节点**（每本书 2 个 li），而 `bookList: section.list li.tjxs` 只选中后者，封面 `img` 在**前一个兄弟** `li.tjimg` 里，常规子选择器取不到。
- **正解**：`ruleExplore.coverUrl` 用 `@js` 从当前条目取前兄弟：
  `@js:(function(){var e=result;var p=e&&e.previousElementSibling?e.previousElementSibling():null;var img=p?p.select("img").first():null;if(!img)return "";var s=img.attr("src")||"";if(/^https?:/.test(s))return s;var a=img.attr("abs:src")||"";if(/^https?:/.test(a))return a;var b=(e.baseUri&&e.baseUri())||"";var m=b.match(/^(https?:\/\/[^\/]+)/);return (m?m[1]:"https://m.biquge.icu")+s;})()`
- **兜底顺序**：`src`（绝对）→ `abs:src`（依赖 baseUri）→ `baseUri origin + src` → 固定域名。
- **验证**：App 内 eval_js + 真实 jsoup DOM 实测 20 条 `li.tjxs`，前 5 条封面 URL 全部正确；MCP 与 LAN LT 1122 / E 1125 三端覆盖回读 `ruleExplore.coverUrl` 完全一致。
- **通用经验**：列表字段被拆到相邻兄弟节点时，不必改 `bookList` 结构，用 `@js` + `previousElementSibling()` / `nextElementSibling()` 取即可；注意 `attr('abs:src')` 依赖解析时设置 baseUri，故必须准备相对路径兜底。
