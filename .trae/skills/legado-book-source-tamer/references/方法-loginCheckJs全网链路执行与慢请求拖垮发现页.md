# 方法：loginCheckJs 全网链路执行 —— 慢请求拖垮发现页/详情/目录

> 来源：哔哩小说 www.bilixs.com 书源修复（2026-11-18，E 版用户真机「发现页网络错误/超时」实锤）
> 关联：[[方法-搜索限频交替页的三态重试与验证方法学]]（同站；本次是登录检查脚本的锅）

## 0. 一句话结论

**`loginCheckJs` 不只搜索执行 —— `WebBook.kt` 的搜索/发现/详情/目录/正文五条链路
全都先执行它。** 若在 loginCheckJs 里放慢网络请求（如抓 CF 挑战页），会拖垮所有非搜索链路。

症状指纹：**搜索/详情/目录正常，唯独发现页点进去「网络错误/超时」，而手机浏览器秒开同一 URL**。

## 1. 源码依据（E/LT 两版一致）

`WebBook.kt` 五个方法全部有这段：

```kotlin
val checkJs = bookSource.loginCheckJs
val res = kotlin.runCatching {
    analyzeUrl.getStrResponseAwait().let {
        if (!checkJs.isNullOrBlank()) {
            analyzeUrl.evalJS(checkJs, it) as StrResponse   // ← 每条链路都跑
        } else { it }
    }
}
```

涉及方法：`searchBookAwait` / `exploreBookAwait` / `getBookInfo` / `getChapterList` / `getContent`。
**很多人误以为 loginCheckJs 只在搜索前跑 —— 错。**

## 2. 本次事故复盘

书源把「搜索通道检查」写进了 loginCheckJs：

```js
// ❌ 错误示范：loginCheckJs 里抓 CF 搜索页
(function(r){
  var body = String(java.ajax(searchUrl + ',{"webView":true}')); // 抓搜索页验通道
  ...
})(result)
```

后果：

- 搜索页处于 CF Turnstile/限频状态时，这个 webView 请求耗时 8 秒以上甚至卡死；
- 每次打开发现页（点榜单 tab）都先跑一遍这个慢检查；
- 表现 = 发现页「网络错误/超时」，即使榜单 URL 本身浏览器秒开、选择器正确、数据 30 本齐全。

## 3. 正确写法

### 3.1 免登录站点：原样返回 result，零网络请求

```js
// ruleBookInfo/发现/目录/正文共用，必须轻量
(function (r) {
  // ★ loginCheckJs 的返回值 res 直接成为后续解析的 body（源码 body = res.body），
  //   必须原样 return result！造新 StrResponse(url,'OK') 会把 body 变成 'OK' → 列表全空。
  //   本站免登录，不做任何检查、不发任何网络请求。
  try { return result; } catch (e) { return r; }
})(result)
```

必须返回 `StrResponse`（返回 Boolean/String 会 ClassCastException，见
[[Legado JS 环境与返回值铁律]]），且 **body 必须是原始响应体**——所以唯一正确姿势就是
原样 `return result`。切勿为了「表示通过」而造一个新 StrResponse，那会替换掉响应体。

### 3.2 搜索的 CF 过盾：全部移进 `ruleSearch.bookList`

bookList 本来就有独立能力：webView 主动抓取 + startBrowserAwait 弹浏览器 + 限频重试 +
Jsoup 解析。搜索过盾不依赖 loginCheckJs。

### 3.3 通道自检：放登录面板按钮（action），不放 loginCheckJs

登录 UI 的按钮 action（`java.ajax(...webView...)` 检查 + toast）是**按需触发**，
不会污染发现页等链路。

## 4. 排查 Checklist

1. 发现页超时但浏览器秒开同 URL → 先查 loginCheckJs 有无网络请求
2. 用 `curl`/浏览器确认榜单 URL 本身返回正常（排除站点/规则问题）
3. 临时把 loginCheckJs 改成原样 `return result`（零网络请求）验证现象是否消失
4. 确认消失 → 把原检查逻辑迁到 bookList（搜索过盾）和登录面板按钮（手动自检）
5. LT/E 双端都要落库验证（两端 WebBook 逻辑一致）
