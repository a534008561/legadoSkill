# 方法：夸克/sm.cn 搜索页 x5sec 盾用 webView 选项绕过 + 搜索页改版适配

> 来源：2026-11-28 修复「夸克搜书」（玄奇 Pro V50 通用聚合源）。跨站适用于所有 quark.sm.cn / m.sm.cn 搜索源，以及一切"OkHttp 被 TLS 指纹拦、WebView 正常"的搜索站。

## 一、症状与根因（对照实验确认）

搜索 HTTP 200 但列表为 0，回退详情页解析出一堆垃圾简介。抓 HTTP 日志看真实响应：

```
GET https://quark.sm.cn/s?page=1&q=xxx
header: bxpunish: 1
body: <script>sessionStorage.x5referer=..._____tmd_____/punish?x5secdata=...<!--rgv587_flag:sm-->
```

**双故障**：
1. **x5sec 盾（TLS 指纹判定）**：`java.ajax` / `java.get` / debug 搜索三通道（OkHttp 栈）全被拦；换 UA/Cookie 无效。
2. **页面改版**：即便拿到干净页，旧选择器 `a.c-header-inner` / `a[data-index]` 已消失。

## 二、过盾正解（一行 URL 选项）

在 searchUrl **末尾**追加 `,{"webView":true}`：

```
https://quark.sm.cn/s?page={{page}}&q={{...key处理JS...}},{"webView":true}
```

Legado 框架层据此用 Chromium WebView 栈抓该 URL → 574KB 干净搜索页、无盾、有 `#results`。

### 三种方案对比（为什么选它）

| 方案 | 结果 | 结论 |
|---|---|---|
| `java.startBrowserAwait(baseUrl,'验证')` 弹窗 | 后台流程被 canOpenSourceUi 拦截，debug 空转 9s 仍盾 | ✗ |
| `java.webView(null,url,js)` 手抓 + java.put 缓存 + name 里 setContent | 可行但繁琐，要自己管缓存和注入 | △ 备选 |
| **URL 选项 `,{"webView":true}`** | 框架层自动走 WebView，干净页直接进 result | ✓ 最优 |

- `java.webView` 正确签名是**三参** `java.webView(null, url, 'document.documentElement.outerHTML')`；两参会报"找不到方法"。
- 与 [[幻想姬]] v6 手抓+弹窗方案相比，本方案一行搞定；但注意 E 版是否支持 `webView` URL 选项需在真机确认（本轮是 LT 版 gedoor 实测）。

## 三、改版后页面结构（2026-11 实测）

```
#results > div.sc_natural_result (每个自然结果块)
  └─ div.qk-card
       └─ a.qk-link-wrapper[data-log="1"][href]   ← 目标小说站链接（去重锚点）
            ├─ .qk-title-text       书名标题（含站点后缀）
            └─ .qk-paragraph-text   简介（含"X创作/著"作者线索）
       （目标 URL 也藏在 div 的 data-sc 属性 "u" 字段）
```

- **取结果卡片**：`#results>div.sc_natural_result a.qk-link-wrapper[data-log="1"][href]` —— 用 `data-log="1"` 过滤掉块内第二个 source 链接（否则一页 16 条含 8 条重复）。
- 广告/推广块类型是 `.sc_yisou`/`.sc_text_recommend`/`.sc_novel_reco_book`，不在 natural_result 内，天然被排除。

## 四、V50 通用嗅探源的字段 @put 数据流（最小侵入重构）

玄奇 Pro V50 这类源，search 字段靠全局变量串联，**不要整段重写超长嗅探规则**，只改源头的两个规则：

- 搜索阶段的 `src` = **当前 bookList 元素**（实测约 973B 的 `a.qk-link-wrapper`），不是整页 → 可在 name 规则里直接解析当前卡片。
- `name` 规则：从新结构提取，put 全部变量 `au`(作者)/`link`(bookUrl)/`类`/`zt`/`ii`/`d`，返回书名。
- `lastChapter` 规则：put `link` 保底，返回简介里的"最新章节:《X》"。
- `author`=`@get:{au}`、`bookUrl`=`@get:{link}`、`kind`=`@get:{类}`、`intro`=`@get:{zt/ii}`、`coverUrl`=`@get:{d/l}` **全部不动**。
- 详情页 `ruleBookInfo` 的超长嗅探规则（解析真实小说站）**完全不动** —— 只要 bookUrl 给对，详情→目录→正文全绿。

### 书名/作者提取配方

```js
// 书名：标题去括号作者，按站点后缀词切第一段，空则回退搜索词
nm = String(t.replace(/[(（][^)）]*[)）]/g,'')).split(/\s*(?:小说在线阅读|全文在线阅读|最新章节|在线阅读|首发|全文|官网|手机端|中文网|男生网|女生网|小说网|免费在线阅读|-|—|_)/)[0].trim().replace(/^[《「〖]|[》」〗]$/g,'');
if(!nm) nm = key.replace(/#.*$/,'').replace(/\$.*$/,'');
// 作者：括号作者优先，其次 简介里 "X创作|著|写的"（带可选"是"）
au = (t.match(/[(（]([^)）]{2,8})[)）]/)||[])[1] || (p.match(/(?:是)?([\u4e00-\u9fa5]{2,6})(?:创作|写的|著)/)||[])[1] || '';
```

⚠️ 书名正则切忌用 `.*网` 这类贪婪后缀配 `.replace(/...$/,'')` —— 会从"小说在线阅读"起把整串吃掉得到空串。用 `.split(分隔符)[0]` 更稳。

## 五、Rhino / Java String 坑（本轮复现）

1. `org.jsoup` 的 `.text()`/.attr() 返回 Java String，直接 `.replace(regex,str)` 报 **"replace 重载歧义(char,char vs CharSequence,CharSequence)"** → 必须先 `String(xxx)` 包一层。
2. `@js:` 规则顶层不能写裸 `return`（编译成表达式，报"返回的值无效"）→ 用 IIFE `(function(){...})()`。
3. 语法预检技巧：eval_js 里 `eval('('+规则体+')')`，报"src/result 未定义"= 语法通过（执行期才缺绑定），报 SyntaxError 才是真语法错。
4. `@put 规则 JSON 格式不规范` 警告可忽略（V50 用 `@put:{...}` 组合规则，框架解析警告但不影响）。

## 六、冷门词无自然结果卡片 → 抓 sc_structure_template_normal（261128 二次修复）

热门词（斗破苍穹等）有 `sc_natural_result` 自然结果；**冷门词/轻小说（如"实教，比企谷梦见未来老婆""东京女友们的千层套路"）夸克完全没有自然结果**，只有 `sc_structure_template_normal`（ss_kv 聚合卡）。原规则只抓 natural_result → 列表为 0 → 用户报"有的不显示"。

### 关键发现
1. **域名风控差异**：连续搜索后 quark.sm.cn 触发 x5sec 滑块（title=验证码拦截、212KB punish 页），但 `m.sm.cn` 同词**不被盾**、热门词也正常（8 natural + m.qidian.com 首链）⇒ 直接把 searchUrl 主域换成 `m.sm.cn`，比对抗盾更省事。
2. **结构卡结构**：`#results>div.sc_structure_template_normal`，每张卡一个真实小说站（qidian/waxstxt/d8qxsw/gzjyjc168/huilingtian/漫画站…）：
   - 标题 `.qk-title-text`，格式 `书名(作者)最新章节_书名_站名`（name 规则的切分词表要加 `最新章节_`）
   - **书主页在 `div[data-url]`**，`a[href]` 是章节页！必须用 data-url 覆盖 href，否则详情/目录解析崩（章节页当目录页 → TocEmptyException）
   - 按域名去重，避免同站章节链接刷屏（一个卡有 8 个 a）
3. bookList 组合选择器：`#results>div.sc_natural_result, #results>div.sc_structure_template_normal`，每块取 `a[href]:has(.qk-title-text)`，有 `[data-url]` 则覆盖 href。

### 非小说卡片过滤（混合结果必做）
热门词如「雪中悍刀行」的 `sc_natural_result` 里会混入百度百科/豆瓣电影卡片（标题"书名-百度百科"、无 data-url、无小说特征词）。若不过滤会排在第一本导致点进去不是小说。bookList 判据：
- 有 `data-url` 的 `sc_structure_template_normal` 卡 → 直接收（都是小说站）
- `sc_natural_result` 卡 → 标题须含 `最新章节|在线阅读|全文阅读|全文无弹窗|免费阅读|小说|笔趣|书屋|文学|阅读|txt|章节|完本|全集` 之一，否则跳过
- 域名黑名单：`baike.baidu|douban|movie|v.qq|microsoft|zhihu|weibo|bilibili|iqiyi|youku|taobao|jd.com`
实测过滤后雪中悍刀行首选变成免费站 x520xs，2111章目录+正文全链路打通。

### 排序加权的教训（已回退）
曾尝试给付费/WebView 站（qidian|qq.com|shuqi|huanxiangji）加 `data-ord` 前缀排后、免费站优先，结果热门词「诡秘之主」原本能读的 `m.qidian.com` 被挤到后面，首选变成读不了的 `m.qdmm.com`。**回退排序，保留站点原始顺序**。用户核心诉求是搜索列表能显示书；点进去读不了是目标站自身 WAF/需换源（waxstxt/huanxiangji 都 307 跳 GoEdge CAPTCHA，非本源 bug）。

## 八、从结构卡采集简介/作者/分类/最新章节（261128 三次修复）

冷门词最初只有书名+作者，简介/分类/最新章节为空，因 bookList 返回的是 `<a>`（只含标题），字段规则拿到的 src 没有兄弟节点信息。

**正解：bookList 返回整张卡片（不是 a），name 规则从整卡一次提取全部字段 put**：
- 书名 `.qk-title-text`，去括号作者后按站点后缀切第一段
- 作者：结构卡 `span.customize_attr a[data-openpageurl]`（真作者）优先 → 标题 `(作者)` → 简介 `X创作/著`
- 简介 `.qk-paragraph-text`，去掉开头的"简介："前缀
- 分类/状态：`span.customize_attr` 第一个（"未完结 · 作者"），去掉作者和"·"
- 最新章节：结构卡 `.qk-view .qk-title-text`（"第178章 ..."）；自然卡从简介 `最新章节:《X》` 提
- 书页链接**两类卡片不同**：自然卡 `a.qk-link-wrapper[data-log="1"][href]`（无 `[data-url]`！）；结构卡 `[data-url]`。必须优先取 a[data-log="1"]、再用 data-url 覆盖——只取 data-url 会让自然卡 link 为空 → bookUrl 回退到搜索页 → 详情/目录全崩（本轮踩过，诡秘之主详情链接变成 m.sm.cn 搜索页）。

**intro 规则坑**：原 intro 有 `java.get("zt")? "":ii` 判断（zt 原本装分类），当 zt 改装最新章节后恒非空 → 简介被清空。改为直接显示 ii。

实测三词全绿：东京女友们（7本，作者折夏舒芙蕾/分类未完结/最新章节第178章/完整简介）、实教（3本，作者小席间/最新章节分卷阅读365/完整简介）、诡秘之主热门词回归正常（详情页链接 m.qidian.com、1419章正文完整）。字段全在搜索结果里，点进详情读不了仍是目标站自身 WAF/换源场景。

## 七、发现页降级说明（未解决项）

发现 API `quark.sm.cn/api/rest?method=Novelnew.home` 本身正常，但每条 `url` 指向 quark 搜索页：
- 给 bookUrl 加 `,{"webView":true}` → 详情走 WebView 能拿到搜索页，但 V50 嗅探规则把 baseUrl 查询串(`?q=...&,{"webView":true}`)拼进 jsoup 正则 → `SelectorParseException: Pattern syntax error {min,max} interval` 目录崩。
- 改走 `latest_chapter_url`（真实站）→ 多为失效正版站，liaobiwx 等 IPv6/IPv4 均超时连不上。

⇒ 本轮只交付搜索链路，发现页点进去看目录/正文保持原状，勿强行折腾。

## 七、交付 checklist

- [x] 大源(>25KB)走 LAN `curl -X POST http://192.168.10.2:1122/saveBookSource -H 'x-legado-token: a7894563' --data-binary @file.json`（MCP save_source 传不动）
- [x] save 与 debug/get_source **串行**（并行会读到旧源）
- [x] 双关键词端到端全绿（斗破苍穹/诡秘之主：搜索→详情→目录→正文）
- [x] 补 `concurrentRate=3/1000` 限速（用户偏好搜索别频繁）
- [x] 回读确认无占位符残留、字段完整
- [ ] 用户真机 Legado 实测（沙盒出口 IP 与真机不同，x5sec 行为可能有差异）
