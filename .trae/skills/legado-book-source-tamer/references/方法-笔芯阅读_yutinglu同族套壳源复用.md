# 笔芯阅读 1.0.9 书源制作案例（2026-12-26）

## 成品

- `笔芯阅读_1.0.9.json`（40.2 KB）：bookSourceUrl=`https://bxydapp.com`，bookSourceName=笔芯阅读
- 状态：Legado-team 1122 落库 + 回读全字段一致；legado-E 1125 落库 + 回读全字段一致
- check_source：1/1 通过；搜索→详情→目录→正文全链路通过

## 身份（从抓包/清单实锤）

- package=`com.kkmfxs.xsfmkkapp`，versionName=`1.0.9`，versionCode=9
- channel=`bixin_baidu` ← AndroidManifest `<meta-data android:name="BMOB_CHANNEL" android:value="bixin_baidu">`
- 配置入口：GET `https://conf.yutinglu.com/v4/android/com.kkmfxs.xsfmkkapp/bixin_baidu.html?t=20261226`
  （主协议 D() 解密后可读：urls.domain=yutinglu.com、urls.website_url=https://bxydapp.com/、notify_content=App唯一官方网站：bxydapp.com）
- 业务域仍是 s/d/book/catalog/chapter/my/conf/res/c-res.yutinglu.com —— 与全民小说/追书大全同一个 yutinglu 后端

## 复用结论（同后端套壳 App）

全量复用「追书大全_yutinglu.json」的算法层，只改 4 类身份/命名：
- header: UA 用抓包 conf 请求的 UCBrowser 内核 UA + 后缀 `_com.kkmfxs.xsfmkkapp`；package=com.kkmfxs.xsfmkkapp；version=1.0.9；channel=bixin_baidu；xf-appid=11000001；pt=1
- 状态/函数前缀：zd_→bx_、ZD_→BX_
- bookSourceUrl=https://bxydapp.com（官网，唯一主键，避开同族占用的 book.yutinglu.com，否则会静默覆盖全民小说）
- 注释/服务说明里的 name 跟着改

## 本次实测要点

- **sign/time/stamp**：三组对照（省略 / 填全假值 / 裸请求无身份头）详情接口都 200 + code:1 同长度密文 → 服务端不校验，书源不复制。
- **搜索间隔**（读 conf.force，不压测）：invalid_request_min=5、search_start_up=100、search_read=10、search_start_up1=100、search_read1=400 → concurrentRate=1/2000 保守节流。
- **登录**：游客态免登录（下发 uid Cookie）；「✅ 检查登录状态」按钮走 book_city 书城接口，不碰搜索。
- **发布页**：https://bxydapp.com/ 写注释与登录面板默认值；实测超时（App 内也超时）。一键获取失败时保留官方子域池并 Toast。
- **发现页**：select 切换 男频/女频；书城精选常驻；男频14类84子类、女频10类57子类；8总榜+4分类榜；{{page}} 跟随站点 + 内容级翻页终止。发现规则标题已去 emoji（▾/▸ → [-]／[+]，🌐/📚/🏆/📈 全去掉）。
- **无漫画**：按用户指示「漫画分类不用写」——未纳入漫画频道（探到的漫画接口 c-catalog/c-pic/c-chapter 与 book.yutinglu.com/comics/details 不写入书源）。
- **验证**：MCP check_source 1/1；debug_source 关键词「我真没想重生啊」→ 列表 100 → 目录 1098 → 正文成功；:: 女频发现页 70 本→详情→目录→正文成功；Rhino compile gate 14 段 0 失败；1122/1125 回读字节级一致；E 版 refreshToc/getChapterList/getBookContent 通过。

## 新沉淀（可复用）

1. `BMOB_CHANNEL` meta 是 channel 值的直接来源：conf 配置 URL 的 `{channel}` 就用 manifest 的 BMOB_CHANNEL（本机 bixin_baidu）；不用猜、不用抓 404。
2. 加固壳（StubApp、classes.dex 只有8个类）不等于要脱壳：先用 ProxyPin 看 conf URL 是否同 yutinglu 协议族，同族直接全量复用既有规则；不再花时间 Frida 脱壳。
3. 同族多个套壳源千万不能都用 book.yutinglu.com 作 bookSourceUrl（已存在「📖 全民小说」等），用其官网（conf.urls.website_url）作唯一主键最稳（本例 bxydapp.com）；原主键被同族占用会静默覆盖别人的源。
4. 同族 conf 的 force 字段每个 app 不同（笔芯 search_read=10、search_start_up=100、search_read1=400、search_start_up1=100、invalid_request_min=5），必须每次解当前包 conf 现读，不能抄上个源注释里的数字。
5. 抓包中 UA 是随机 UA 池 + `_包名` 后缀（UC/iPhone/华为等轮换）；取任意一条带 `_com.kkmfxs.xsfmkkapp` 的 UA 即可（本次用 conf 请求的 UC Browser UA），可用同一 UA 跑全套接口。
6. 发布页查证：conf.urls.website_url 与 notify.notify_url 互证（bxydapp.com）；域名解析/请求超时时仍照用户要求写进注释+登录界面默认值，面板按「抓取失败→保留官方子域池」诚实提示，不伪造线路。
7. 只做发现页要改 emoji：原家族 MYKINDS 的标题含 🏆/📈/📚/🌐/▾/▸，按用户「发现规则不要加 emoji」全部改纯文本（[-]/[+] 取代 ▾/▸），模拟 MYKINDS 输出 + /[\u{1F300}-\u{1FAFF}\u2600-\u27BF]/ 正则扫 0 命中。
8. 同族规则里的 `zd_` 状态键/`ZD_` 函数必须换成 `bx_`/`BX_`（source 级 variable 全局共用，不换会与追书大全互相污染）。


## 2026-12-26 补丁：legado-E 登录界面按钮显示 null 的修复

- 症状：同一份书源 legado-team 登录面板正常，legado-E 登录面板 7 个动态 viewName 行（📡 当前线路 + 🌐 网址1..6）显示字面 "null"。
- 根因：V1 loginUi 的 viewName 非 null 且不是 3..19 首尾单引号字面量时走 evalUiJs(viewName)（拼 loginUrl 后 eval）。Team 侧 evaluateLoginUiScript + normalizeJsResult 会把空值转空串；E 版 SourceLoginDialog.evalUiJs 直接 source.evalJS(...).toString()，Rhino 返回 null/Undefined 时 Kotlin null.toString() → 字面 "null"。
- 修法：loginUi 从静态 JSON 数组改成 `@js:` 动态数组 `(function(){return BX_rows()})()`，调用 loginUrl 新增的 BX_rows()：所有行只写 name、不再有 viewName；BX_rows() 从 source.get('bx_line'/'bx_sp') 拼当前线路名与网址按钮名（含 ms），每次 BX_re(jv)→reLoginView() 重算。
- 验证：Team MCP eval_js 执行 loginUrl + 换行 + loginUi@js 返回 13 行 JSON（无 viewName、无 "null"，name 动态值正常）；1122/1125 重新落库回读一致。
- 通用教训：V1 登录面板显示动态状态时，优先把动态文本拼进 name（用 @js: loginUi 动态数组生成），不要依赖动态 viewName 求值（Team 正常 ≠ E 正常，双版本要分别验）。
