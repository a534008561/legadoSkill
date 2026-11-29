# 方法：发布页改版适配（WebView 渲染 + jsoup chip 列表 + 线路池面板）

> 来源：261130 18AV 订阅源（mjv006.com）发布页改版修复。用户原话「不是重写规则，是修复现在这个」。
> 适用：老源里"从发布页取最新网址"按钮突然失效、但站点本身还能打开的情况。

## 一、先定性：改的是发布页，不是站点

典型症状：
- 源还能看列表/正文，只有「🌐获取网址」「发布页」类按钮报错或填入空网址；
- 错误形态多为 `java.head('')` 抛异常、或 toast「得到的网址 无法访问」；
- 原代码用 `rr.select('.list:nth-of-type(3) a')` 这类**按位置数第几个列表**的选择器。

结论：站点结构没变，发布页（域名导航页）改版了，选择器 0 命中 → 拿到空串 → 后续全崩。
**修复只动发布页解析这一段，别重写 sortUrl/ruleArticles/ruleContent。**

## 二、看清新版结构：必须渲染 JS

很多发布页正文是 `eval(function(p,a,c,k,e,r){...})` 打包脚本 document.write 出来的，`java.ajax` 只能拿到打包代码。

两步：
1. 用 Firecrawl/浏览器看**渲染后** DOM，确认新分节与条目选择器（本次：`section.biz` + `#b-news` / `#b-18av` / `#b-javbooks` / `#b-bbs`，条目 `a.chip`）。
2. 在 App 内实测无头渲染：
   ```js
   var h = java.webView(null, 'https://mm18vd.com', null);   // 后台 WebView，返回渲染后 HTML
   var rr = org.jsoup.Jsoup.parse(h);
   rr.select('#b-18av a.chip').size()
   ```
   `java.webView` 不弹界面；`java.startBrowserAwait` 会打开可见浏览器（老代码常用）。优先 webView，失败再退化 startBrowserAwait。

## 三、chip 列表的正确过滤（本次踩到的三个坑）

新发布页用 chip 卡片区分线路状态：

| 类名 | 含义 | 处理 |
|---|---|---|
| `.chip` | 免翻墙可用 | 收 |
| `.chip.dark` | 永久域名，需代理 | 仅当没有免翻墙时才收（两遍扫描） |
| `.chip.dead` | 已失效（需翻墙） | 丢弃 |

坑 1：**永久域名 href 里带空格**（`https://1  8  a  v  .mm-cg.c  o  m`），直接 push 会得到非法 URL → 用 `/\s/.test(h)` 过滤。
坑 2：**按位置取第 N 个列表**在改版后必错 → 改成按语义容器 `#b-news`（发布页）/`#b-18av`（内容站）取。
坑 3：**默认值不要取永久域名**（需代理，用户直连必失败）→ 两遍扫描先非 dark，再 dark；发布页 URL 也存非 dark 的那条（本次 `source.put('fbyu','https://mm18vd.com')`）。

```js
function _chips(rr, sel) {
  var out = [], els = rr.select(sel);
  for (var pass = 0; pass < 2 && !out.length; pass++) {
    for (var i = 0; i < els.size(); i++) {
      var a = els.get(i);
      if (a.hasClass('dead')) continue;
      if (pass === 0 && a.hasClass('dark')) continue;
      if (pass === 1 && !a.hasClass('dark')) continue;
      var h = a.attr('href') + '';
      if (!/^https?:\/\//.test(h) || /\s/.test(h)) continue;
      h = h.replace(/\/+$/, '');
      if (out.indexOf(h) < 0) out.push(h);
    }
  }
  return out;
}
```

## 四、线路池 + 面板三件套（用户固定要求）

修复时顺手补齐（老源通常只有「网址」输入框 + 一个获取按钮）：

1. `source.put('linePool', JSON.stringify(sites))` 存线路池；
2. `fabuye()`：渲染发布页 → 解析 → **当前网址若在池中则保留**（不打断用户既有设置）→ 否则依次 `java.connect(site+'/zh/')` 判活（body>500B）取第一条活的 → `java.upLoginData({网址:pick})` + 分阶段 Toast；
3. `ceshi()`：串行 connect 每条线路，`callTime()` 写 `source.put('ms'+i, ms+'ms')`，最快回填网址，末尾 `java.reLoginView()` 让按钮文本刷新；
4. `linebtn(i)`：`▶当前 + ⚡ms + 域名`（viewName 直接写 `linebtn(0)`）；`xianlu(i)`：切换 + Toast「请点右上角 √ 保存」。

注意：
- `java.upLoginData()` 只改界面值，**必须点 √ 才写入 loginInfo**；源里 `uinfo()['网址']` 读的是 loginInfo。
- 测速接口不要假设有 `/status.html`；本次 18AV 没有，直接用站点首页 `/zh/`（返回 18+ 门也算活）。
- 覆盖老源时 `loginInfo`/源变量不会丢，可以放心修。

## 五、落库前检查清单

- [ ] `loginUrl` 用 qjs 包 `(function(){...})()` 跑语法；
- [ ] `loginUi`（@js 模板串）eval 出来能 `eval('('+S+')')` 成数组，行数/按钮数对；
- [ ] loginUrl 与 jsLib 函数名交集为 0（避免同名覆盖）；
- [ ] 在 App 内用 `java.webView` + jsoup 实跑一次发布页解析，打印 pubs/sites；
- [ ] LAN `/saveRssSources` 双端保存后 `/getRssSources` 回读 diff=0；
- [ ] WS `/rssSourceDebug` tag=sourceUrl 跑一遍列表 + 内容页，确认没把原规则改坏。

## 六、18AV 本次实测参数（备查）

- 发布页：`https://mm18vd.com`（mm18vb/mm18va 备用；mm18news 需代理；mm18vc 失效）
- 视频站：`mjv015 / mjv011 / mjv008 / mjv006 / mjv005`（全部活，~340ms）
- 18+ 门：`#fwin_dialog_submit` 的 onclick → `/zh/chinese_IamOverEighteenYearsOld/19/index.html`，拿 Set-Cookie 后重取
- mjv 站 m3u8 主机：`cdnfb.streamfastpro.com`（含 "cdn"，老正则 `.+cdn.+\.m3u8` 仍有效）
- 详情页：`mvarr['10_1']` + `play.php?numresolution=1080&lo=on&id=`（与 18av02 同构，前缀多了 `&lo=on`）
