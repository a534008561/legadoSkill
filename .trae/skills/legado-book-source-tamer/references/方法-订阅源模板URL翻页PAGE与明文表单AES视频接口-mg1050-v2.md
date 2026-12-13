# 方法：订阅源模板 URL 真正可用的翻页 + 明文表单 AES 视频接口（mg1050 v2）

适用：Legado 阅读 3.0 / legado-E 订阅源（RSS），分类/搜索 URL 用 `{{MG_BASE(...)}}` / `{{page}}` 模板拼装，但列表/详情靠 jsLib 调站点 API。

## 1. 结论先行（含一次自我纠错）

### 1.1 错误结论：只用 `ruleNextPage=PAGE`

源码里确实有：

```kotlin
if (rssSource.ruleNextPage!!.uppercase() == "PAGE") {
    nextUrl = sortUrl
}
```

但这**不等于订阅源一定能翻到第 2 页**。因为 `RssParserByRule.parseXML` 同时有：

```kotlin
analyzeRule.setContent(body).setBaseUrl(sortUrl)
```

这里的 `baseUrl` 是**未展开的 sortUrl 原串**（仍含页码模板）。本源 `ruleArticles` 从 `baseUrl` 解析 `p` 当作 `PageIndex`；如果下一页拿到的仍是原串，`ruleArticles` 永远解析成第 1 页，返回的还是同一批 12 条，`loadMoreSuccess` 去重后判定无更多 ⇒ 用户现象就是「只能获取一页」。

### 1.2 正确方案：`ruleNextPage` 用 @js 返回**绝对且页码已展开**的下一页 URL

- 首轮 `baseUrl` 是模板串，页码值不是数字 ⇒ 视为第 1 页，返回绝对第 2 页。
- 后续 `baseUrl` 已是绝对 URL，形如 `...&p=2` ⇒ 直接递增为 `p=3`。
- `ruleArticles` 因 `baseUrl` 里已有真实数字，能正确调用 API 的第 2、3、… 页。
- 停止条件仍由框架按「当前页列表非空」决定，不写死页码上限。

### 1.3 ★致命坑：@js 规则源码里禁止出现页码模板字面量

`SourceRule.init` 的 evalPattern 会把 @js 规则文本里的任意模板片段拆成内联 JS 片段求值。于是把页码模板写进 @js 的注释或正则里，会在真机报：

```text
ReferenceError: “page” 未定义
```

本源第一次修复就踩了这个坑：注释里写了模板字面量，WS 日志列表正常但获取下一页时抛 ScriptException。

⇒ 正解：@js 源码完全不写该模板字面量，改用「`p=` 后面的值不是数字就当首轮」的通配判断；路径前缀用 `bs.indexOf('/manifest.webmanifest')` 切，不用含双大括号的正则去剥模板前缀。

可用规则骨架：

```javascript
@js:
(function () {
    var bs = String(baseUrl || '');
    var host = '';
    var hm = bs.match(/^(https?:\/\/[^\/]+)/i);
    if (hm) host = MG_trim(hm[1]);
    else { try { host = MG_trim(MG_BASE(source, java)); } catch (e0) { host = ''; } }
    if (!host) return '';
    var mi = bs.indexOf('/manifest.webmanifest');
    var path = mi >= 0 ? bs.substring(mi) : bs.replace(/^https?:\/\/[^\/]+/i, '');
    if (path.charAt(0) !== '/') path = '/' + path;
    var m = path.match(/([?&]p=)(\d+)/i);
    if (m) {
        var cur = parseInt(m[2], 10) || 1;
        return host + path.replace(/([?&]p=)\d+/i, function (all, g1) { return g1 + (cur + 1); });
    }
    var mt = path.match(/([?&]p=)([^&]+)/i);
    if (mt) {
        return host + path.replace(/([?&]p=)[^&]+/i, function (all, g1) { return g1 + '2'; });
    }
    return '';
})()
```

验证判据：

- 第 1 页 WS 日志下一页必须是绝对 `...p=2`，不能是模板串。
- 临时把 sortUrl 设为绝对 `...p=2` 后，WS 标题必须是第 2 页内容，且下一页为 `...p=3`。

## 2. mg1050 接口分层

### 2.1 短剧：`ShortMovie/*` / `WEB/SearchByKeyword`

- 请求体：`JSON.stringify(obj)` → AES-128-CBC → base64。
- 头：`X-Should-Encrypt: 1`，`Content-Type: application/x-www-form-urlencoded; charset=utf-8`。
- 响应：AES base64，解密后 JSON。
- KEY/IV：`gFzviOY0zOxVq1cu` / `ZmA0Osl677UdSrl0`。

### 2.2 视频：`Web/VideoList` / `Web/VideoDetail`

- 请求体：**明文 URL-encoded 表单**，但头仍带 `X-Should-Encrypt: 1`。
- 响应：AES base64，解密后 JSON。
- `Web/VideoList` 参数：`PageIndex, PageSize, SortType, ChannelId, KeyWord`。
- `Web/VideoDetail` 参数：`id=51842`。
- `Web/VideoList2` 容易 400「系统繁忙」，不要用；`Web/VideoList` 稳定。

```javascript
function MG_qs(o) {
    var a = [];
    for (var k in o) {
        if (o[k] === undefined || o[k] === null) continue;
        a.push(encodeURIComponent(k) + '=' + encodeURIComponent(String(o[k])));
    }
    return a.join('&');
}
function MG_formApi(j, base, path, obj, extra) {
    var url = MG_trim(base) + '/api-backend/' + path;
    var resp = j.post(url, MG_qs(obj || {}), MG_hdr(base, extra));
    var s = MG_dec(j, String(resp.body()));
    return JSON.parse(s);
}
```

### 2.3 搜索策略

`WEB/SearchByKeyword` 必须带随机 `X-AUTH-UUID`，否则容易 `1003 操作频繁`。`Web/VideoList` 的 `KeyWord` 也能搜索，且风控更低。推荐：

1. 搜索先走 `Web/VideoList&KeyWord=...`；
2. 只有视频搜索为空时，才兜底 `WEB/SearchByKeyword SearchType=3`（短剧）；
3. 不要在调试中反复试探搜索频率。

## 3. 封面 `.js` 是 gzip → AES → base64

mg1050 的 `post.jpg.js` / `post.webp.js` 原始字节头是 `1f8b`：

```text
原始响应 gzip(1f8b) → AES-CBC 解密 → base64 文本 → jpeg/webp 字节
```

旧 `coverDecodeJs` 只有 AES→base64，导致封面失败。修复时在 AES 前加 GZIPInputStream。

## 4. WS 调试忽略 key：用临时源验证指定分类/搜索/页码

LT/E 的 `/rssSourceDebug` 源码只读首帧 `tag`，不读 `key`，所以始终跑第一条 sortUrl 和第一篇文章。要验证指定分类、搜索、第 2 页或 `/video/<id>`：

1. 复制正式源为临时源，改 `sourceUrl` 为唯一测试主键；
2. 把 `sortUrl` 临时改成只保留待测 URL（可写绝对 `...&p=2`）；
3. 保存临时源 → WS 用该临时 `sourceUrl` 作 tag 调试；
4. 调试完立即 `POST /deleteRssSources` 删除临时源，并回读确认不存在。

## 5. LAN `/saveRssSources` 是 insert（upsert），不是全量替换

源码 `RssSourceController.saveSources()` 逐条 `appDb.rssSourceDao.insert(rssSource)`。所以保存单个源时 POST 数组 `[源对象]` 是安全的，不会删除其他订阅源。

## 6. mg1050 v2 最终验证

- LT 1122 / E 1125 `/saveRssSources` 均成功，`/getRssSource` 回读关键字段全一致。
- LT WS 1123：第 1 页 12 条，下一页为绝对 `...p=2`；临时 p=2 源标题变为第 2 页内容，下一页为 `...p=3`。
- E WS 1126：同样验证 p=2 与 p=3。
- 临时 video/search/p2 调试源均已删除。
- 最终仍需用户在 App 中实际点开播放确认 hls.js 起播。

## 7. 视频列表不要把 `collectionCount` 当集数（261205 用户反馈）

用户反馈「视频集数显示错误，列表很多集，打开只有一个视频」。根因是 `ruleArticles` 把 `Web/VideoList` / 视频搜索项的 `collectionCount` 当成了总集数：

```text
牛奶瘾君子姐妹篇1：collectionCount=61 → 被显示成「共61集」
Web/VideoDetail 实际只有 1 个 playUrl → 打开只有一个视频
```

结论：

- `collectionCount` 在 mg1050 视频接口里是**收藏数**，不是集数。
- 短剧 `ShortMovie/ShortMovieList` 的 `episodeCount/currentEpisodes/movieStatus` 和 `WEB/SearchByKeyword SearchType=3` 的 `totalEpisodeCount/currentEpisodeCount` 才是集数字段。
- `Web/VideoList` / 视频搜索 `SearchType=1` 的结果应视为单条视频，元信息改成显示时长（如 `30:07`）+ 频道 + 播放数 + 时间。

验证：搜索「教师」第一项现在显示：

```text
30:07 · 动漫 · 18360播放 · 2026-11-07 14:31:39
```

短剧分类仍正常显示：

```text
全2集 · AI真人 · 4634播放 · 2026-12-05 12:57:55
```
