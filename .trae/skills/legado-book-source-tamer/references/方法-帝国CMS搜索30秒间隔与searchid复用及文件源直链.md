# 方法：帝国CMS 搜索 30 秒间隔 / searchid 复用 / TXT 文件源直链（txt800.com 蓝本）

> 261207 实测：800小说网 `txt800.com`（帝国CMS + 手机模板，bookSourceType=3）。LT MCP + LAN 1122、E 版 LAN 1125/WS 1126 双端全绿。

## 1. 站点指纹

- 搜索表单：`POST /e/search/index.php`，字段 `keyboard=关键词&show=title,softwriter&tempid=1&tbname=download`。
- 302 `Location: result/?searchid=NNNNN`（相对路径，基准 `/e/search/`）。无 UA 时 nginx 直接 403，header 必须钉死浏览器 UA。
- 搜索结果页：`/e/search/result/?searchid=NNNNN`；翻页 `page=0` 是第 1 页，`page=1` 是第 2 页（**0-based**）：
  `/e/search/result/index.php?page={{page-1}}&searchid=NNNNN`。
- 列表结构：`ul.imgtextlist > li`，`p.title a`（《书名》）、`p.author`（作者/更新/大小多行）、`p.intro`（简介：）、`a.pic img`。
- 详情页 `/{分类}/txtNNNN.html` 或旧式 `/{分类}/YYYY/MM/txtNNNN.html`；`h1.title`、`.bookcover` 内 5 个 `p.gray`（作者/分类/大小/进度/更新）。
- 下载页 `/down/txtXcNNNNNb0.html`，`a.bdbtn.downbtn@href` 是 `down.8080txt.com` / `down.txt8080.cc` 两个直链 TXT。

## 2. ★★★ 30 秒搜索间隔的处置（本次最大坑）

站点服务端强制：**两次搜索最少间隔 30 秒**，否则返回 200 的「信息提示」页：
`系统限制的搜索时间间隔为 30 秒,请稍后再搜索`（不是 4xx，也没有搜索结果）。

对策（searchUrl 用 `@js:`）：

1. 第 1 次用 `java.connect(url + ',{"method":"POST","body":"..."}')` 发搜索请求（E 版 `java.post` 不可用，`connect` + URL 选项在 LT/E 都能 POST），从 `resp.url()` 或 body 正则 `searchid=(\d+)` 取 sid。
2. 把 `{sid, kw, t}` 存进 `source.put('t8_sid', ...)`；**同关键词 10 分钟内直接复用 sid**，不再 POST：
   - 第 1 页返回 `/e/search/result/?searchid=SID`
   - 第 N 页返回 `/e/search/result/index.php?page=N-1&searchid=SID`
   - 结果页 GET 不触发 30 秒限制，翻页可连续拉取。
3. 命中限制提示时 `java.toast` 明确告诉用户，并返回一个空结果页（如 `searchid=0` 的提示页），避免书源报「搜索失败」。
4. `concurrentRate` 设保守值（如 `1/1000`），并在注释里提醒用户不要短时间连续搜多个词。
5. 不要主动探测限频阈值；限制文案已经说明 30 秒，探测只会浪费请求。

## 3. ★ `bookUrlPattern` 要覆盖新旧两种详情路径

```
https?://(?:www\.)?txt800\.(?:com|cc)/[a-z]+/(?:\d{4}/\d{2}/)?txt\d+\.html
```

旧书（如 `/wangyou/2017/08/txt7001.html`）少了这个正则会被当搜索列表处理，详情页链接解析失败。

## 4. ★ 下载直链提取：别用 `\s*` 正则吃 href 尾部空格

本轮实测 `超级杂货店` 的下载页 href 是 `...txt "`（**引号前有一个空格**）。正则
`/href="([^"]+\.txt)"/g` 在 LT 正常、E 版偶发空（不同设备 Rhino/HTML 处理差异），
就算改成 `/href="([^"]+\.txt)\s*"/g` 也容易在 JSON 双层转义里写错。

更稳的写法是**纯 substring 扫描**：

```js
var pos=0;
while(true){
  var a=page.indexOf('href="',pos); if(a<0)break;
  var q=page.indexOf('"',a+6); if(q<0)break;
  var u=page.substring(a+6,q).trim().split('&amp;').join('&');
  pos=q+1;
  if(u.indexOf('.txt')<0) continue;
  out.push(u.replace(/[^\x00-\x7F]/g, function(c){return encodeURIComponent(c)}));
}
return out.join('\n');   // getStringList(isUrl=true) 按 \n 切成多行
```

`downloadUrls` 返回 JS 数组会被判空，必须返回 `\n` 连接的字符串（K6）。中文文件名路径需 percent-encode，
否则部分安卓下载器直接 400。

## 5. 双端落库一致性（MCP + LAN 并存时的坑）

- LT：`mcp__LegadoTEAM__save_source` + LAN `POST /saveBookSource`（1122）都要做；
- E：只能 LAN 1125 `POST /saveBookSource`（**不要读全部书源**）；
- 保存后逐端 `GET /getBookSource?url=<url>` 回读，字段级 md5 比对；本轮发现 E 端一次落库仍带旧正则，
  就是靠逐端回读才发现并重存。临时诊断源务必 `deleteBookSources` 清理，body 是 **对象数组**
  `[{"bookSourceUrl":"..."}]`，传字符串数组会 Gson 报错。

## 6. 发现页与面板

- 分类 URL：第 1 页 `/{cat}/index.html`，第 N 页 `/{cat}/index_{{page}}.html`；用 `{{page==1?'':'_'+page}}` 拼。
- 本站无独立发布页，页脚声明主域名；登录面板仍按惯例放：发布页输入框（默认官方 RSS）、一键获取线路
  （从 RSS/页面提取 txt800 域名）、测试延时（ms 写入按钮）、各线路切换、检查状态。免登录站点也要有
  Toast 阶段提示与 `java.reLoginView()` 动态刷新。

## 7. 验收

- LT MCP `debug_source`：关键词搜索 + 详情页双域名下载链接；
- `check_source` 1/1 通过（type=3 文件源会跳过目录/正文）；
- E 版 WS 1126 `/bookSourceDebug`：搜索 / 详情 / `::发现页` / 第 2 页发现页均全绿；
- 双端 LAN 回读字段级比对零差异。

成品：`examples/800小说网_txt800.com_文件源.json`。
