# 方法：订阅源分类页 by_search 全站展开 + sourceDesc 字段丢弃

> 沉淀日期：2026-11-25　｜　来源：堆糖（www.duitang.com）订阅源优化

## 1. 适用场景

站点把“分类/子分类”直接实现为搜索词：分类页 HTML 里只有

```html
<form id="woo-form-hot" action="/napi/blog/list/by_search/">
  <input type="hidden" name="include_fields" value="...">
  <input type="hidden" name="kw" value="纯色壁纸">
</form>
```

主分类页 `kw=主分类显示名`，子分类页 `kw=子分类显示名`。此时**不要再维护旧版 `filter_id` 映射**（堆糖旧源 17 个 `filter_id` 大部分已失效），直接按网站当前表单展开即可。

## 2. 可复用配方

1. 抓每个 `/category/?cat=X` 页面，提取 `<a href="...&name=...">` 的显示名作为子分类。
2. `sortUrl` 每行：

```text
名称::https://www.duitang.com/napi/blog/list/by_search/?kw=<quote(名称)>&start={{(page-1)*24}}&include_fields=like_count%2Csender%2Calbum%2Cmsg%2Creply_count%2Ctop_comments
```

3. `searchUrl` 同接口，关键词用 `{{java.encodeURI(String(key))}}`，分页同样 `{{(page-1)*24}}`。
4. 列表规则与分类规则完全复用：`$.data.object_list` / `$.msg` / `$.photo.path` / `https://www.duitang.com/blog/?id={{$.id}}` / `$.add_datetime`。
5. `ruleNextPage=page`，**不写死页码上限**；UA + Referer 写进源 `header`。
6. 本站免登录、无网址发布页，不需要 loginUi；不要因为通用模板就硬加。

## 3. 本次新增/确认的坑

- ★ `sourceDesc` 字段在 LT 与 E 两版 `RssSource` 中**均被 GSON 丢弃**：保存后回读为 `None`。说明文字不要写这里，写外部 README 或规则内合法注释。
- ★ 533 行 / 103KB 的 `sortUrl` 双端 LAN `/saveRssSources`（body=数组）保存成功：LT 回读字段差异 0，E 版仅已知 `enableReadRecord` 被丢弃。大规模分类清单不是障碍。
- ★ E 版 WS 内容页 `≡获取成功` 仍写死打印 `sourceUrl`（旧知识，本次再次复现），但 `ruleContent` 输出正确；判据看「︽内容页解析完成」前后的实际图片/文本，不要看那行 URL 误判串页。
- ★ 验证要分层：MCP `eval_js` 小探针（<400B）用 `java.connect` + `java.encodeURI` 验证 App 运行时；LAN WS `/rssSourceDebug` 双端看真实规则链。搜索链路与分类链路同接口同规则，API 响应字段一致，可不再重复频繁请求（用户明确要求不主动探测搜索间隔）。

## 4. 验证结论（堆糖）

- LT 1123 / E 1126 WS 调试：列表大小 24、标题/时间/图片/文章链接全部取到，内容页均输出 `mbpho-img` 原图，零异常。
- 双端订阅源均已落库；本地成品 `/workspace/duitang/duitang_rss_v2.json`。
