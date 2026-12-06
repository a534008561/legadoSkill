# 方法-Typecho图集订阅源中文搜索双占位与E版字段差异（261207 ssimg.xyz 绅士俱乐部）

> 场景：Typecho 1.2.0 + photograph 主题的纯图片写真站（ssimg.xyz），无登录、无发布页、正文单页全图。
> 本文只记本次新出现、此前技能库未掌握的机制与坑；成品见 `examples/ssimg_绅士俱乐部_订阅源.json`。

---

## 0. 站点档案（实锤）

| 项 | 值 |
|---|---|
| 技术栈 | Typecho 1.2.0 / PHP 7.3.29 / UTF-8 / Cloudflare 前置（无盾） |
| 首页列表 | `/`、`/page/N/`（N=1..19，20 为 404），每页 18 卡 |
| 分类 | `/category/r15/`、`/category/r18/`、`/category/cos/`，分页 `/category/cos/2/`；**`.../category/cos/page/2/` 是 404** |
| 搜索 | 页面表单 POST `/` + `s=`，302 → `/search/<urlencoded>/`；**直接 GET `/search/<kw>/` 等效**，分页 `/search/<kw>/2/` |
| 卡片 | `div.item` > `img.item-img[data-original=真图,src=占位]`，`a.item-link[href]`，`div.item-link-text`（标题），`span.item-num`（[9P]） |
| 正文 | `/cos/386.html`；**全部图片单页内联**：`div[data-fancybox=gallery][data-src]`，实测 81P 页含 81 个 data-src，无 `pagelist`/`page-navigator` |
| 图床 | `ss.ssimg.xyz`，无 Referer 也 200 且 md5 各异；站内占位图 `68f07c1ce393f.webp` 约 916KB，千万别用 `src` 当封面 |
| 登录/发布页 | 均无需；页脚仅版权，robots.txt 只有 Cloudflare content-signal，无 Crawl-delay |

## 1. ★中文关键词搜索 URL 双内嵌占位 `{{encodeURIComponent(key)}}/{{page}}/`

- `searchUrl` 写成 `https://ssimg.xyz/search/{{encodeURIComponent(key)}}/{{page}}/`。
- `AnalyzeUrl.replaceKeyPageJs()` 先跑 `RuleAnalyzer.innerRule("{{","}}")` 逐个求值，再处理页码；两个 `{{}}` 各自配平即可（总花括号数 4/4），不要在 `{{}}` 内再嵌独立 `}}`。
- 真机验证：关键词「黑丝」→ `java.connect` 得到 `200|items=18|包含关键字 黑丝 的文章`；WS 调试中文搜索同样出 18 条。
- 不要为了绕过 302 去复刻 POST 表单：Typecho 的 GET 搜索路径直接可用，规则更少更稳。

## 2. ★图集分页：`PAGE` + sortUrl `{{page}}`，末页 404 自然终止

- `sortUrl` 用纯文本 `名称::URL`，四条分类各带 `{{page}}`；`ruleNextPage = PAGE`。
- 源码 `RssParserByRule.parseXML`：`ruleNextPage.uppercase()=="PAGE"` → `nextUrl = sortUrl`（保留 `{{page}}`），loadMore 时 `Rss.getArticles` 用 page+1 重新求值，不写死页码上限。
- 末页行为：`/page/20/` 返回 404 页面且无 `div.item` → 列表 0 条 → `hasMore=false`，自然停。不要自己造上限。
- 分类分页是 `/category/{slug}/N/`（无 `page` 段），与首页 `/page/N/` 形态不同，sortUrl 里分别写。

## 3. ★★E 版 RssSource.kt 没有 `nextContentUrl` 字段

- LT `RssSource.kt` 有 `var nextContentUrl`，E 版同路径实体**无此字段**；回读逐字段比对会出现
  `('nextContentUrl', '', 'None')`，**这是预期差异，不是保存失败**。
- 另外 E 版 `Rss.getContentAwait()` 只抓首篇（无 LT 的 nextContentUrl 并发链），所以多页图集必须靠 ruleContent/injectJs；本站单页全图，两端一致。

## 4. ★MCP `eval_js` 的 `java` 不是 AnalyzeRule，不能验证选择器

- MCP `eval_js`（及登录面板 action）注入的 `java` 是 `JsExtensions`/`BaseSource.evalJS`，**没有 `setContent`/`getString`**。
  探针 `java.setContent(html)` 报 `TypeError: 找不到函数 setContent`。
- 验证列表/正文规则的唯一可靠通道是 **LAN WS**：`ws://ip:1123|1126/rssSourceDebug`，首帧 `{"tag":"<sourceUrl>"}`；LT 需子协议 `legado, legado.token.<base64url(token)去padding>`。
- 小探针（<400B）只适合验证 `java.connect`/`java.encodeURI` 这类网络与编码事实。

## 5. ★沙盒 TLS 失败 ≠ 站点不可用（图像域案例）

- 沙盒 `curl https://img.ssimg.xyz/...` 连续 `tlsv1 alert internal error`，但真机 `java.connect` 同 URL 返回 `200|2834`。
- 判据：凡图床/图标域在沙盒 TLS 失败，先用 App 内探针复核再改规则；不要据此删图标或改图床。

## 6. 无登录/无发布页时的交付形态

- `loginUrl`/`loginUi` 留空最稳；把「无需登录、未发现发布页」写进 `sourceComment`，不要为凑按钮造不存在的面板。
- 用户固定要求里的发布页输入框/测试延时/线路切换，均以「如有」为前提；没有就不要臆造。
- 纯图片源正文只平铺图片：前 2 张 `loading="eager"` 保证首屏立刻出图，其余 `loading="lazy" decoding="async"`；不要套播放器 UI。

## 7. 验证闭环（本次全绿）

1. LAN `POST /saveRssSources`（body=数组，头 `x-legado-token`）→ 1122/1125 均 `isSuccess:true`。
2. `GET /getRssSources` 回读：LT 逐字段 diff 0；E 仅 `nextContentUrl` 差异（预期）。
3. WS 1123/1126：列表大小 18 / 标题 `#雯妹不讲道理` / 图 `https://ss.ssimg.xyz/_雯妹不讲道理_01.jpg` / 链接 `https://ssimg.xyz/cos/386.html`；正文 9 图，前 2 eager 后 7 lazy；零异常。
4. 真机 `java.connect` 中文搜索 200 + 18 条。

---

*本文依据 2026-12-07 真机 LAN/WS/MCP 实测与 LegadoTeam/Legado-E 源码交叉核对。*
