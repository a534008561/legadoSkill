# 方法 · 站点「分流」实为图床 CDN 映射 + 双版本 CF 行为相反 + 按钮文字截断

> 沉淀日期：2026-12-13　蓝本：逆次元ACG / Xpicvid（www.niacg.com + 永久发布页 moegirl.eu.org）
> 关键词：图片分流、domainMapping、picliu Cookie、E版 webView 回退、按钮文字截断、登录面板动态行

## 0 一句话

**站点「分流一/分流二」看起来像换线路，实际只改图床域名（xunge.cyou ⇄ maoge.cyou），主站域名完全不变。**
**同一份书源 JSON 在 LT 版直连正常、E 版却被 CF 403；解法是按版本注入 webView:true，并让 E 版默认走发布页第一条镜像。**

## 1 分流机制：图床 CDN 映射（站点 npcpic.min.js 实锤）

`https://www.niacg.com/skin/comic/npcpic.min.js`：

```js
linksee2.addEventListener('click',function(){
  $.cookie('picliu','2',{expires:7,path:'/'}); location.reload()
});
linksee.addEventListener('click',function(){
  $.cookie('picliu',null); location.reload()
});
var domainMapping={
  "boom.xunge.cyou":"boom.maoge.cyou", "img1.xunge.cyou":"img1.maoge.cyou",
  "imgmh.xunge.cyou":"imgmh.maoge.cyou", "comic.xunge.cyou":"comic.maoge.cyou",
  "img2.xunge.cyou":"img2.maoge.cyou", "tu.xunge.cyou":"tu.maoge.cyou",
  "gamezy.xunge.cyou":"gamezy.maoge.cyou", "imgcg.xunge.cyou":"imgcg.maoge.cyou"
};
```

- 分流一 = 无 picliu Cookie → `*.xunge.cyou`
- 分流二 = `picliu=2` → 8 个图床域整体换成 `*.maoge.cyou`
- **只映射图片域，视频域(file.xunge.cyou) 与画廊域(wen.zhen.si / fun.zhen.si) 不在映射里。**

书源实现（不能依赖 WebView Cookie，直接改规则 URL）：

```js
function ngShunt(u,sv){
  if(ngS(sv,"ng_picliu","1")!="2")return String(u||"");
  var m={"boom.xunge.cyou":"boom.maoge.cyou", /* ...8个域 */};
  for(var k in m)u=u.split(k).join(m[k]);
  return u;
}
```

落点：列表封面/详情封面/正文 img 输出前三处统一调用。登录面板加按钮 `source.put("ng_picliu", next)` + toast + reLoginView(true)。

实测：`comic.maoge.cyou` 64801 字节真图、`gamezy.maoge.cyou` 33157 字节，`boom.maoge.cyou` 偶发 2254（挑战页），所以默认保留分流一。

## 2 双版本 CF 行为相反

| 请求 | LT java.ajax | E java.ajax | E + webView:true |
|---|---|---|---|
| www.niacg.com | 200 正常 | 3 字节 403 | 42 字节 403 |
| xpicvid.org | 正常 | CF 挑战 5400 字节 | 156141 字节真列表 |
| acg.bz / freeacg.org | 正常 | 403 | — |

版本探针：`typeof source.getLoginUiJs === 'function'` → LT；否则 E。

默认线路分版本：`h=ngIsE(sv)?"https://xpicvid.org":"https://www.niacg.com"`。
header（动态 `<js>`）内同样要按版本设 Referer。

CF 页识别：`challenge-platform` / `_cf_chl_opt` / `Just a moment` / `cf-chl` / length<200。
ruleContent 开头：`if(ngCF(result)) result=java.ajax(chapterUrl+',{"webView":true,"webViewDelayTime":2200}')`。

**反面经验：不要在 searchUrl 里做全线路探测。** 曾在 searchUrl @js 里对 8 条线路逐条 ajax 探测，单次搜索 90 秒且仍全 403，最后回滚。正解：探测放登录面板由用户手动点（NPING/NNEXT），规则层只做轻量版本分流。

## 3 登录面板动态行：按钮文字太长尾部被省略

线路按钮写成 `"1. acg.bz · 88ms"` 时，E 版登录对话框宽度有限，末尾的 `88ms` 被省略号吃掉。用户要求「延时 ms 写在网址前面」。

```js
// ❌ ms 在尾巴，被截断
var nm=(i+1)+". "+host+" · "+ms;
// ✅ ms 在前面，网址在后面（网址被截也能看到 ms）
var nm=(i+1)+". "+ms+" · "+host;
```

通用原则：**动态按钮把用户要读的状态值放在 name 最前面，URL/长文本放后面。**

V1 面板纪律复述：loginUi 只接受 JSON 数组 / @js: / <js>；E 版不渲染 label，状态也要用 button；每个动作结尾 longToast + try reLoginView(true)；逐条按钮 action 用 `NUSE('https://host')`。

## 4 交付验证清单（本轮实际做的）

1. node --check 抽出 13 个 JS 块全通过
2. LT MCP debug_source「巨乳」→ 搜索60 / 详情 / 62章目录 / 219图正文全通
3. LT 四类详情页：图集 / 日漫 / 视频 / 画廊全通
4. E 版 LAN1125 + WS1126：搜索60 / 详情 / 目录1 / 正文219图全通
5. 双端 getBookSource 回读逐字段零差异
6. check_source 1/1 通过
7. 临时诊断源 `##DIAG` 已用 deleteBookSources（对象数组 body）从两端删除
8. 成品 /workspace/temp/逆次元ACG/逆次元ACG.json，构建脚本 build.py 同目录

## 5 相关

- 方法-CF盾双版本行为差异与书源运行时自适应
- 方法-发布页线路轮换与登录界面测速选线
- 方法-legadoE登录面板V1动态与发现页点选化
- 方法-legado-E列表条目必须JSON字符串化

## 6 增量：人机验证弹窗的触发边界（本轮实锤）

- `loginCheckJs` 里用 `java.startBrowserAwait(u,"人机验证")` 可以实现「弹出→人工过盾→返回后自动继续」，因为返回值就是过盾后的 StrResponse，直接 `r=rr` 即可。
- **但触发条件必须收紧**：只用 「Just a moment / challenge-platform / challenges.cloudflare / _cf_chl_opt / cf-chl / 人机验证 / 请完成验证 / Verify you are human」 这些明确标记。
  - 用宽泛的 `verify && captcha` 会在正常页误判；
  - 把「纯 403 文本」也算作人机验证，会让调试/后台链路永久卡在 startBrowserAwait。
- **线路切换按钮里可以主动弹一次**：`NUSE(host)` 写入 ng_host 后调 `java.startBrowserAwait(host+"/","线路验证")`，让用户在新线路完成验证；过完返回再 refreshExplore。这样发布页换线路后不会一路 403。
- **发布页按钮优先 `java.openUrl(pub)` 走系统浏览器**，失败再 `startBrowser`；内置 WebView 访问发布页/镜像常被 CF 403，要在 Toast 里提示用户「点右上角用系统浏览器打开」。
- legado-E 变量残留陷阱：即使 `ngHost()` 做了版本兜底，用户可能已在面板里保存了 `ng_host=https://www.niacg.com`，E 版会一直 403。必须在 `ngHost()` 和动态 `header` 里都做「E 版 + niacg.com ⇒ 强制 xpicvid.org」的兜底。

## 7 增量修正：LT 版绝不能弹人工验证窗口

用户反馈 LT 版本来不需要验证却反复弹出网页。根因：LT 的系统 WebView 指纹被 CF **无感放行**，
弹窗里直接进入真实页面、没有验证过程，也不会签发 cf_clearance ⇒ 弹多少次都没用，还打断使用。

**最终正确分流**：
- `loginCheckJs` 开头用 `typeof source.getLoginUiJs=="function"` 判 LT，**LT 直接 `return r`，任何情况都不弹**。
- 仅 legado-E 版：出现明确交互式验证特征（challenge-platform / challenges.cloudflare / _cf_chl_opt / cf-chl / 人机验证 / 请完成验证 / Verify you are human）才 `startBrowserAwait`。
- 普通 403、Just a moment 自动盾一律不弹（E 版走 webView 通道回退即可）。
- 线路切换按钮 NUSE 绝不弹窗，只写变量 + refreshExplore + toast。
- 发布页按钮用 `java.openUrl()` 走系统浏览器，避免内置 WebView 403。

这条与技能库《方法-CF盾双版本行为差异与书源运行时自适应》§1.1 完全一致：
「弹窗即进真实页面、无验证过程、反复弹 = 指纹放行型（LT 常见）⇒ 禁走人工过盾」。

## 8 ★★★ 真正的根因：header 太简陋被 WAF 判为非浏览器（E 版全 403 / 弹窗也 403）

### 8.1 症状演进（本轮真实排查过程）

| 阶段 | 现象 | 误判方向 |
|---|---|---|
| ① | E 版搜索/详情/发现全部 403（body 只有 3 字符 `403`） | 以为是 CF 盾 → 加 webView:true |
| ② | E 版 webView 通道 240s 挂死无返回 | 以为 webView 可用 |
| ③ | 内置浏览器弹窗打开线路也是 `403` 三个字符 | 以为是人工过盾无效 |
| ④ | 换「plain 重试 8 次」：8 次里只 1 次成功（159373 真实页） | 以为是 CF 随机放行 |
| ⑤ | **给 header 补全 Accept / Accept-Language / Connection / Upgrade-Insecure-Requests** | ✅ **一次全通** |

### 8.2 结论

**`header` 只有 `User-Agent` + `Referer` 时，WAF 判定为「非浏览器请求」直接返回 403（3 字符）。**
补全成完整浏览器头后，E 版**同一个 URL 立刻 200**：

```
list0   = 159373/LIST/989ms    ✅
search  = 170246/LIST/2248ms   ✅
detail  = 87714/LIST/1524ms    ✅
```

可用的最小完整头（照抄）：

```json
{"User-Agent":"Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
 "Referer":"<当前线路>/",
 "Accept":"text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
 "Accept-Language":"zh-CN,zh;q=0.9",
 "Connection":"keep-alive",
 "Upgrade-Insecure-Requests":"1"}
```

### 8.3 两个必须避开的坑

1. **绝对不要加 `Accept-Encoding: gzip, deflate`**
   - E 版拿到 gzip 压缩字节不解压，body 以 `\x1f\x8b` 开头、长度 22KB 全是乱码。
   - 只加 `Accept`、不加 `Accept-Encoding`，服务器返回明文。
2. **`ngCF()` 判断必须带长度门槛**
   - 正常大页面里也含 `challenge-platform` 字样（本站 159KB 列表页就有），
   - 若只按关键字判断，会把真实页误判成盾页 → 误弹窗 / 误重试。
   - 正解：`h.length<8000 && 含盾标记` 才算 CF。

### 8.4 排查方法论（下次遇到「全部 403」照此顺序）

1. 先看 body 长度：3 字符 `403` = WAF 拒绝（不是 CF 挑战页）⇒ **问题在请求头，不在通道**。
2. 第二条通道对照：`{"webView":true}` 如果也 403 或挂死，进一步确认不是 CF 盾。
3. 逐项补 header 做矩阵实验：UA → Referer → Accept → Accept-Language → Connection → Upgrade-Insecure-Requests。
4. 注意 gzip：补 Accept-Encoding 后若 body 以 `\x1f\x8b` 开头就是压缩数据，去掉即可。
5. 只有确认是 `Just a moment` / `_cf_chl_opt` 短页，才是真 CF 挑战，才需要 webView / 人工过盾。

### 8.5 本轮最终取舍

- **默认线路统一 `https://xpicvid.org`**：主站 `www.niacg.com` 对部分出口 IP 恒定 403，镜像反而稳。
- **E 版 webView 通道完全禁用**（会挂死 240s）。
- **弹窗只在 E 版 + 明确交互验证页时触发**；LT 版永不弹窗（WebView 无感放行，弹了也没用）。
- 保留「手动过盾」「换到下一条线路」「恢复默认设置」三个按钮供用户自救。
