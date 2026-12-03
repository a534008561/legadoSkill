# 方法：浏览器凭证 renew 自愈 + 空壳正文接口（跨站通用）

> 适用形态：正文页 HTML 里 `#showReading` 之类容器是空的（只有「正文加载中…」），真实正文由前端 JS 调 `GET /book/queryReadPage` 之类接口取；接口要求请求头带一个「浏览器凭证」token，而这个 token 页面已不再 `Set-Cookie`，而是前端在 403（响应头 `X-Browser-Renew: 1`）时 `POST /browser/renew` 续期。
>
> 首次落地：书海阁 book.washai.net（261203 v4）。旧版是 SHA-256 PoW 读门，新版 PoW 下线、只留凭证校验 —— 两者要分清。

## 一、先分清三代原型（别把 renew 当成 PoW）

| 形态 | 特征 | 书源做法 |
|---|---|---|
| A. PoW 读门 | 页面 bootstrap `readLocked:true`；JS 里有 `challenge`→`proof`→`unlock` | 每次解锁算 SHA-256 proof（复杂、易 429） |
| B. 凭证校验 + renew | bootstrap 无 `readLocked`；`front_request.js` 里有 `X-Browser-Renew` / `renewBrowserCredential` | **无 token 先 renew，403 再 renew 重试一次** |
| C. SSR 直出 | 正文容器里有 `<p>` 正文 | 纯 CSS 规则 |

判定顺序：抓章节页 → 搜 `readLocked` / `challenge` / `renew` / `X-Browser-Renew` / `queryReadPage` 关键字，命中哪个走哪条。

## 二、凭证从哪来（三步确认）

1. 冷启动（清 Cookie）抓首页/章节页，看响应头有没有 `Set-Cookie: xxx_token=...`。**没有 ⇒ 页面不再下发**。
2. 找续期接口：前端请求库（如 `/javascript/common/front_request.js`）里搜 `renew` / `403` / `X-Browser-...`，通常是 `POST /browser/renew`。
3. `GET` 正文接口做两组对照：无 token → 403 + `msg:"请求无效"`；带 `X-...-Token` + `X-Requested-With` + `Referer` + `Origin` → 200。

## 三、Legado 侧的关键事实（源码级）

- **`java.ajax` 的响应 `Set-Cookie` 会写入 Legado CookieStore**（`enabledCookieJar=true` 时）。所以 `renew` 之后 `cookie.getCookie(url)` 立刻能读到新 token，**不需要 WebView**。
- `java.ajax` 的第 2 段 URL 选项必须写成 `url + "," + JSON.stringify({...})`（`AnalyzeUrl.paramPattern = "\\s*,\\s*(?=\\{)"`）；POST 用 `{method:"POST", headers:{...}}`，无 body 也能发（服务端返回 204 正常）。
- 不要在 `try/catch` 里判断成功：`java.ajax` 对 4xx 一般仍返回响应体字符串，**要 `JSON.parse` 后判 `code`**。
- 续期失败不要抛异常，直接 `return "（正文获取失败：…）"`，让用户看到原因而不是空白。

## 四、可复用模板

```js
@js:
(function () {
    var B = "https://站点根";
    var m = String(baseUrl || "").match(/章节URL正则/);       // 从 baseUrl 取 bookId / chapterId
    if (!m) return "（无法识别章节地址）";
    var bid = m[1], cid = m[2];
    function token() { var c = cookie.getCookie(B + "/") || ""; var t = c.match(/凭证Cookie名=([^;]+)/); return t ? t[1] : ""; }
    function renew() {
        try { java.ajax(B + "/续期路径," + JSON.stringify({method:"POST", headers:{"X-Requested-With":"XMLHttpRequest","Origin":B,"Referer":B+"/"}})); } catch (e) {}
    }
    function load() {
        var u = B + "/正文接口?bookId=" + bid + "&chapterId=" + cid;
        var h = {"X-?-Token": token(), "X-Requested-With":"XMLHttpRequest", "Accept":"application/json", "Origin":B, "Referer":String(baseUrl)};
        var raw = ""; try { raw = String(java.ajax(u + "," + JSON.stringify({headers:h}))); } catch (e) { return {code:-1, msg:"网络错误"}; }
        try { return JSON.parse(raw); } catch (e) { return {code:-2, msg:"返回异常"}; }
    }
    if (!token()) renew();
    var j = load();
    if (!j || j.code !== 200) { renew(); j = load(); }        // 403 自愈，只重试一次
    if (!j || j.code !== 200) return "（正文获取失败：" + ((j && j.msg) || "未知错误") + "）";
    var d = j.data || {}, html = String(d.contentHtml || d.content || "");
    if (!html) return d.needBuy === true ? "（VIP 章节，请登录订阅）" : "（本章暂无正文）";
    var doc = org.jsoup.Jsoup.parse(html), ps = doc.select("p"), out = [];
    for (var i = 0; i < ps.size(); i++) { var tx = String(ps.get(i).text()).trim(); if (tx) out.push(tx); }
    return out.length ? out.join("\n") : doc.text();
})()
```

## 五、同源配套：发现页别再赌 token

接口依赖 token 时，**发现页优先找同站的 SSR 列表页**（分类 / 榜单），它们通常不需要 token：
- 分类页一般 `?c=N&page={{page}}`，用内容级终止（返回 0 本停），不写死页码上限。
- 榜单若是固定 Top N（`&page=` 被忽略），条目 URL **不能带 `{{page}}`**，否则会反复拉同一页。
- 分类卡与榜单卡 DOM 不同但可共用一套 `ruleExplore`：`@css:article.分类卡, article.榜单卡` + `@css:h3.分类标题 > a, h3.榜单标题 > a@text`（Jsoup 支持逗号并列选择器）。

## 六、排查清单

- [ ] 正文为空时先看章节页是否空壳、`#showReading` 是否有占位文案
- [ ] 搜前端 JS：`renew` / `X-Browser-Renew` / 接口路径 / 头部名
- [ ] 冷启动看 `Set-Cookie`，确认 token 是否还由页面下发
- [ ] 接口两组对照：无 token 403、带头 200
- [ ] 故意写坏 Cookie 里的 token → 跑规则 → 验证「403→renew→200」真的能自愈（最有力的一条）
- [ ] `java.ajax` 只重试一次，避免死循环打爆站点
- [ ] 正文 HTML 用 jsoup 拆 `<p>`，别直接 `##<[^>]+>##`（会丢分段）

## 七、双端（LT / E）落地注意

- **两个客户端各存一份书源，LAN 1122（LT）保存不会同步到 1125（E 版）**。E 版常见症状：同一本书 LT 正常、E 版正文空白——先用 `GET http://<ip>:1125/getBookSource?url=` 看 E 侧是不是还是旧版规则。
- E 版 `getElements` 只接受 `java.util.List`：目录/列表 `@js` 必须 `var list=new Packages.java.util.ArrayList(); list.add(JSON.stringify({...})); return list;`，子字段 `$.key`，否则 E 版目录 CCE 变空。
- 旧书架条目的 `baseUrl` 可能不是章节页（例如只剩书籍页），正文规则要能从 `result` 的 `readPageBootstrap`（`"book":{"id":..}` / `"bookIndex":{"id":..}`）兜底取 id。
- 免费站提示文案不要写「VIP/订阅」，用户会当成规则错判；写「需要登录后阅读」即可。
- E 版验收四步：`/saveBook` → `/refreshToc` → `/getChapterList` → `/getBookContent?url=&index=N`（index 选没读过的，避免正文缓存），最后 `/deleteBook` 清理。
