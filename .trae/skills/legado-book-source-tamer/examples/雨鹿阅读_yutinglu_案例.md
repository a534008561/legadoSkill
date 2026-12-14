# 案例：🦌 雨鹿阅读（com.yuluyuedu.app 1.2.0）纯接口书源

- 成品：`examples/雨鹿阅读_yutinglu_v1.json`（约 42KB），`bookSourceUrl=https://xsxsapp.com/ylyd/`
- 目标：LT（LegadoTeam/gedoor 主线）+ legado-E 双端可用；发现规则、bookUrlPattern、UA、登录面板齐全
- 后端：`yutinglu.com`（与猫眼/全民/追书同后端），conf 实锤 `urls.domain=yutinglu.com`、二级域全空

## 1. APK 事实（MT MCP 静态分析）

- `BuildConfig`：`APPLICATION_ID=com.yuluyuedu.app`、`FLAVOR=ylyd`、`DefaultUrl=xiangxung.com`、
  `URL_ARRAY={hezongxi.com,feixianai.com,dafenunsu.com}`、`App_WEBSITE=https://xxydapps.com/ylyd/`
- `MkApplication.setDomainUrl(d)`：`{my,conf,book,ad,catalog,chapter,s,avatar,res,d,c-res,c-catalog,c-chapter,c-pic,ads-api,l}.d`
- `MkApiInterceptor` 统一注入头：
  `User-Agent=<随机移动UA>_com.yuluyuedu.app、pt=1、version=1.0.1、channel=BMOB_CHANNEL(new2026)、xf-appid=11000001、package=…、stamp=MD5(证书SHA1+time)、time=秒、sign=MD5(package+token+'1'+time+盐)`
- `RetrofitUrlManager.openBook` 盐值：`vhjJVz1St6tK7!8n#B0MqRIuE2Dh7!C#`（ProxyPin 抓包逐字节验签通过）
- `ComicsUtils.deconderContent`：主协议精确解密（见 references/方法-yutinglu主协议精确解密与Rhino-digestHex双坑.md）
- `MkAES`：正文/章节名 AES/CBC/PKCS5Padding（key/IV 与猫眼一致）
- `MkCategoryAllActivity`：`status_list=[-1 全部,2 连载,1 完结]`、`score_list=[1 热门,2 评分]`
- `BookRepository.getRandHtml()` 恒返回 `"1.html"` ⇒ 书城 index 第三段是 rand 不是页码

## 2. 接口清单（全部实测 200）

| 用途 | 方法/路径 | 域 | 说明 |
|---|---|---|---|
| 配置 | `GET /v4/android/{pkg}/{channel}.html?t=yyyyMMdd` | conf | Base64Bean；hk `volley-branches-tags:1.2.1` |
| 搜索 | `GET /v4/1/lists.api?keyword=&form=1` | s | 一次 100 条，无分页；`{book:[…]}` |
| 详情 | `GET /book/details/v4/{floor}/{id}.html` | d | 主协议 |
| 书源 | `GET /book/source/v4/{floor}/{id}.html` | d | 数组：site_id/site_name/choose/site_path/last_chapter_name |
| 目录 | `GET {site_path}` | catalog | `{code,data:[{name(MkAES),path,is_content}]}` 单请求全量 |
| 正文 | `GET {path}` | chapter | `{content(MkAES),name,num_words,is_encrypt}` |
| 书城 | `GET /book_city/v7/index/1/0/1.html` | book | 69 本（p2+ 不可靠） |
| 榜单 | `GET /rank_lists/v7/details/1/0/{sex}/{1..8}.html` | book | 200 本/榜 |
| 分类 | `GET /classify/v4/all/{sex}/{ltype}/{stype}/{end}/{score}/{page}.html` | book | 20 本/页，可分页 |
| 榜单索引 | `GET /rank_lists/v7/index/1/1.html` | book | `{male,female,comics}` |
| 分类树 | `GET /classify/v4/index.html` | book | male 14 / female 10 大类 + 84/57 子类 |
| 封面 | `https://res.yutinglu.com/{image}` | res | 200 image/jpeg |

## 3. 书源设计要点

- `bookUrlPattern`：`^https?://d\.yutinglu\.com/book/details/v4/(?:\d+/)?\d+\.html(?:[?#].*)?$`
  （既支持粘贴详情直链，又挡掉发现页空列表回退产生的幽灵书）
- `searchUrl`：`@js:` 读 `source.getVariable()` 的 `api`（默认 yutinglu.com），保留 `{{key}}`
- 详情 `init`：主协议解密 → 补 `coverUrl`；同时请求书源接口，把**实时线路列表**（源站/占比/最新章/更新时间）
  拼进简介；`tocUrl` 指向 `/book/source/v4/...`，目录规则直接复用（少一次请求）
- 目录：`SEL()` 按书籍变量选线路（custom 键）→ 默认取 choose 最大 → catalog 单请求 1658/2691/3725 章实测
- 正文：`MK()` 解密 + `MC()` 逐行广告过滤
- 发现：select 男女频（`java.put('频道',infoMap['频道']); java.refreshExplore()`）、书城精选、
  8 榜单、完结（end=1）、14/10 大类折叠 + 子类；翻页终止=页码前进 + 书籍 id 指纹重复（不写死上限）
- 双版本：`LIST()` → `java.util.ArrayList<String>`；E 版 `refreshToc/getChapterList/getBookContent` 全通
- 登录面板：发布页输入 + ①获取线路（conf 五镜像：yutinglu/xiangxung/hezongxi/feixianai/dafenunsu）
  + ②测速（conf/state.jpg，ms 写回 `yl_spN`）+ 🌐线路1..6 切换（同时写 cfg 与 conf 声明的 api）
  + ✅检查登录状态（只测 `s.{api}/v4/1/keyword.api` 热词接口，不触发搜索风控）

## 4. 实测记录（261129）

- LT：`saveBookSource`(LAN 1122) → `getBookSource` 字节级一致（仅 respondTime 由 App 回写）
- LT `debug_source(斗破苍穹)`：搜索 100 → 详情 3 线路 → 目录 1658 → 正文「斗之力，三段！」
- LT `debug_source(诡秘之主)`：100 → 8 线路 → 1415 章 → 正文「痛！」
- LT `::book_city/v7/index/1/0/1.html`：69 本 → 详情 7 线路 → 2691 章 → 正文
- LT `::rank_lists/v7/details/1/0/1/3.html`：200 本 → 5 线路 → 3725 章 → 正文
- LT `::classify/v4/all/1/-1/-1/1/1/1.html`（完结）：20 本 → 6 线路 → 2352 章 → 正文
- LT `::classify/v4/all/2/7/4/-1/1/1.html`（女频·豪门世家）：20 本 → 2 线路 → 788 章 → 正文
- LT 粘贴详情直链 `…/v4/1025/1025053.html`：棺香美人 → 8 线路 → 220 章 → 正文
- LT 短 id：396→`v4/0/396.html` 大唐第一败家子 9 线路；3057→`v4/3/3057.html`；13549→`v4/13/13549.html`
- LT `check_source` 1/1；Rhino 编译门禁 41 段 0 失败
- E（1125）：`saveBookSource` → `refreshToc` 220 章 → `getChapterList` 首章「第1章 尸香」→ `getBookContent` 2266 字
- E WS（1126）：`::classify/v4/all/1/0/-1/-1/1/1.html` 20 本 → 详情 2 线路 → 目录（正常）

## 5. 本次新增坑（已沉淀到 references）

1. Rhino `digestHex` 双坑：ConsString 需 join 拍平；必须两参 `digestHex(x,'MD5')`
2. yutinglu 主协议精确解 = tail 派生 IV + PKCS5（旧 NoPadding 近似会吃掉首块）
3. 书源变量双通道：`setVariable`(整块 JSON，规则读) vs `put/get`(逐键)；面板要两处都写
4. jsLib 无 `source`：读变量必须显式传参（RDOM(src)）
5. `book_city/v7/index` 第三段是 rand（App 恒用 1.html），不可当分页
6. classify `end`：-1 全部 / 2 连载 / 1 完结；`score`：1 热门 / 2 评分
7. 榜单名实时取（本后端 8 榜：畅销/风云/人气/热搜/飙升/潜力/热评/留存）
