# 方法-APK原生查表签名与伪URL通道书源（小说迷 261224 蓝本）

> 适用：只有 Android App、接口签名放在 native `.so` 里做「MD5 + 定长字符查表替换」，
> 且正文/详情/发现列表/目录都要在「发请求那一刻」现算签名（和 10 秒时间窗 token）的纯 API 书源。
> 蓝本：小说迷 `com.wbydq.txtreader` v2.2.2(222)（接口域 `novel/read/img.wowonongjia.com`）。
> 结果：LT `check_source 1/1` + `debug_source` 搜索全链路全绿；LT `eval_js` 发现/翻页全绿；
> E 版 WS 1126 搜索全链路 + 发现页链路全绿；双端 LAN 1122/1125 回读仅剩运行时默认字段差异。
> 成品见 `examples/小说迷_novel.wowonongjia.com.json`。

## 0. 结论先行（可复用配方）

1. **ProxyPin 抓包先看「域的分工」**：列表/详情/目录在 `novel.*`，正文在 `read.*`，封面在 `img.*`；
   公共参数 `app_name/app_vn/app_vc/dev_id/ts/master` 每个请求都带；签名头只有 `xss` + `xst` 两个。
2. **MT 反查 dex**：搜 `xss`/`xst` 落在 OkHttp 拦截器（类 `ty`）→ `HttpKitKt.getRequest` 补公共参数 →
   签名函数是 JNI `native`（`libnewxsmlib.so` 的 `sign` / `afsfee`）。
3. **静态读 .so**：`afsfee` 直接返回常量 UUID（签名盐），`sign` 是
   `md5(明文) → 大写 → 按 mask 位查 26 字符表替换`；表/掩码都是 `.rodata` 立即数，纯 JS 30 行可复现。
4. **正文 token 不是签名盐**：`md5(hash + (int(ts/10000)+5) + "v4")` 小写，10 秒窗口，随 `ts` 一起发。
5. **Legado 侧整体用「伪 URL 通道」**：书 URL/章节 URL/发现项 URL 都是**稳定、可辨识、HTTP 200** 的
   伪地址（真实存在的接口路径 + 自造参数），规则 `@js` 从伪 URL 里解析参数 → 现签 → `java.ajax`。
   这样规避了「Legado 不给正文/目录/列表自定义请求 URL」和「`{{page}}` 在 `@js` 之后才替换」两个硬限制。

## 1. 请求签名协议（复现细节，100% 对上抓包）

```
base  = 协议 + 域名 + 路径（不含查询串，注意 read 端点是 https://read.wowonongjia.com/v4/ 带末尾斜杠）
qs    = 全部查询参数（含公共参数）按 key 字典序排序，k=URL编码(v)，& 连接
raw   = base + qs + xst + "+" + AF
xss   = 查表替换( md5(raw).toUpperCase() )
xst   = 当前秒级时间戳（字符串）
AF    = 797f446d-21ee-442d-bf18-79f3b22e7f06   （.so afsfee 常量）
```

- 查表替换：`NF_TBL='CHIKMBBBBBBBBBBBB2DEFGJBLN'`，`NF_MASK=0x37f001f = 58654751`；
  仅当 `c = charCode - 0x31` 在 `[0,26)` 且 `(mask>>c)&1` 为 1 时替换成 `tbl[c]`，其他字符原样。
  实际映射：`1→C 2→H 3→I 4→K 5→M A→B B→2 C→D D→E E→F F→G G→J I→L J→N`；
  `0/6/7/8/9/H` 及字母表 `K` 之后（`L..Z`）都不变。
- 只需 `xss`/`xst`/`data-decrypt:false` 三个头；不带也返回 JSON，只是 `code` 非 0：
  无 `xst`→`1001 设备时间有误`，无 `xss`→`1002 未传递签名`，签名错→`1003`，正确→`code 0`。
- **签名包含全部查询参数**：`ts` 也必须参与排序与拼接（第一版把 `master` 留在签名后才拼，恒 `1003`）。
- ★ 十六进制转十进制抄错会白查半天：`0x37f001f=58654751`（正确）；误写 `0x37a001f=58327071` → 恒 `1003`。
- 校准脚本（Python，能逐字节复现抓包后再写 JS）：`api_test.py`（见案例工作区），
  流程 = 抓包取一组 `(url, xst, xss)` → 用 Python 跑公式 → 必须完全相同 → 再搬到 jsLib。
- `java.md5Encode` 在 LT/E 都可用；`Date` 取当前时间即可（服务端只查时钟窗口，不看缓存）。

### 1.1 接口一览（本次实锤，全是 GET）

| 用途 | 路径（域 novel，除外注明） | 关键参数 | 返回要点 |
|---|---|---|---|
| 搜索 | `/search/return` | `query,start=(page-1)*20,language=zh_cn` | `data` 数组 20/页：`_id,book_name,book_author,cate_big,cate_sub,book_score,read_views,word_size,book_cover,book_intro` |
| 详情 | `/book/info/{_id}` | `language=zh_cn` | `data`：`_id,x_id,book_name,book_author,book_score,cate_big,cate_sub,word_size,word_daily,chapter_num,chapter_last,time_update,time_start,book_role,is_finish,book_cover,book_tag[],book_intro` |
| 目录 | `/v4/book/catalog/{_id}` | `https=1` | `data.chapter_list[]={cp,hash,id}`（一次全量，无分页） |
| 正文 | **read 域** `/v4/` | `bid=x_id,zs=_id,id=章节id,ts,token` + 公共参数 | `data.data` 为正文（首行是章节标题） |
| 分类树 | `/sort/min` | `language=zh_cn` | `data.male/female`：`[{cate_big, cate_sub[]}]`（男 16 大类 62 小类 / 女 12 大类 20 小类） |
| 排序配置 | `/sort/index` | `type=0|1,language=zh_cn` | group sorts / 人设 / 剧情 / 套路 marks |
| 分类列表 | `/sort/list` | `gender=0|1,type=update|sort_pop|sort_score|sort_final|sort_new,major,minor,start=(page-1)*20,limit=20,language` | `data` 20/页；`major` 必填，`type` 只认这 5 个 |
| 标签列表 | `/tag/list` | `gender,type,tags,start,limit=20,language` | 多标签逗号连接无效，只能单标签 |
| 榜单配置 | `/top/index` | `language=zh_cn` | male/female 各 5 榜：`rank_pop/rank_score/rank_strive/rank_final/rank_new` |
| 榜单列表 | `/top/list` | `gender,rankid,language` | `data` 50 条 |
| 每日推荐 | `/store/rec/daily` | `type=0|1,language` | `data` 100 条 |
| 新书 | `/store/new-user` | `type=0|1,language` | 数组（7/4 条，多 `chapter_last`） |
| 首页聚合 | `/store/rec/home` | `type=0|1` | rec_banner/rec_daily/rec_people |
| 相关推荐 | `/book/relation/{_id}` | `language=zh_cn` | 推荐书数组 |

- 男女频映射：男频 `gender=0/type=0`，女频 `gender=1/type=1`。
- 游客全通、无 Cookie、无登录、未发现发布页（`/pub/api?type=app-old` 只给两个别的包名，不是发布页）。
- UA 与 APP 一致：`okhttp/4.11.0`。

## 2. 正文 token：10 秒窗口 + 两个必填主键

```
token = md5( hash + (整数(ts / 10000) + 5) + "v4" )   // 小写 hex；ts 为毫秒
```

- `hash` 来自目录项 `chapter_list[i].hash`（每章不同）；`ts` 必须和请求参数里是同一个值。
- `bid` 必须是详情接口的 `x_id`（数字），传 `0` 会得到「章节内容维护中」；`zs` 是书的 `_id`。
- 公式来自 dex 类 `pw/qd`，不是 HMAC，没有密钥；`+5` 让 10 秒窗口提前半窗生效，避免跨秒边界。
- 因此**正文不能在生成目录时预先签名**（10 秒后必失效），必须在 `ruleContent.content` 的 `@js` 里现算。

## 3. 核心结构：伪 URL 通道（4 条）

| 通道 | 伪 URL 形态 | 承载什么 | 谁去真请求 |
|---|---|---|---|
| 书籍 | `https://novel.wowonongjia.com/book/{_id}` | 书籍主键 `_id` | `ruleBookInfo.init` 的 `@js` 调 `/book/info/{id}` |
| 目录 | 真签名 URL（`tocUrl` 可合法用 `@js`，因为目录无 `{{page}}` 也不怕缓存） | — | 规则层直接请求 |
| 章节 | `https://novel.wowonongjia.com/top/index?r={zs}-{bid}-{cid}-{hash}` | 正文四要素 | `ruleContent.content` 的 `@js` 解析 `r` 后签 read 域 |
| 发现项 | `https://novel.wowonongjia.com/top/index?nfx=daily|newuser|sort|rank|tag&g=0|1&...&pg={{page}}` | 频道/排序/分类/页码 | `ruleExplore.bookList` 的 `@js` 解析后签真正接口 |

要点：

1. **伪 URL 选一个真实存在且未签名会返回 HTTP 200 的接口**（`/top/index` 就是），不要指向 404 路径：
   Legado 对 4xx 会记错误/中断；并且伪 URL 必须**结构唯一且稳定**（不含时间戳）——它是书架/章节的持久主键。
2. **发现项的 `{{page}}` 故意留在伪 URL 里**，不要放进 `@js` 生成的签名 URL。
   `AnalyzeUrl` 是「先跑 `@js`、再替换 `{{page}}`」（既有结论），在 `exploreUrl` 的 `@js` 里签名会把
   `pg=1` 签进去，翻页必 `1003`。放伪 URL 里，等 `bookList` 的 `@js` 拿到 `baseUrl` 和 `page` 再签。
3. **`bookUrlPattern` 要精确**：`https?://novel\.wowonongjia\.com/book/[A-Za-z0-9]+`。
   写宽会误伤搜索/发现接口 URL（同域），搜索会被判成「搜索直达详情」整页 JSON 喂给详情规则。
4. `ruleBookInfo.init` 用 `book.putVariable('nf_bid'/'nf_zs')` 缓存在书籍变量里，同时写一份
   `source.put('nf_bid_<id>')` 兜底：`tocUrl` 与 `ruleToc.chapterList` 是两次独立求值，
   目录规则里拿不到详情 `init` 的 `result`，只有 `book` 变量与 `source` 变量稳。
   若目录规则在 `tocUrl` 与 `chapterList` 之间丢 `book` 变量，`nf_bid_<id>` 还能救。

## 4. 本次新踩的 Legado 细节（可复用清单）

1. **`check_source` 里没有 `page`**：`ruleExplore.bookList = @js` 直接写 `page` → `ReferenceError: page 未定义`，
   校验报错。必须 `(typeof page!=='undefined'?page:1)`。
2. **`ruleToc` 没有 `tocUrl` 字段**：目录链接字段属于 `ruleBookInfo.tocUrl`。
   写进 `ruleToc` 不报错，但保存时被 Kotlin 数据类**静默丢弃**（LAN 回读 `ruleToc` 少一项）。
   这是识别「规则里写了没用」的高效信号：回读 diff。
3. **LAN `/getBookSource` 返回 `{"data": {...}}` 包裹**；回读会比本地多三个运行时默认字段
   `customButton:false / lastUpdateTime:0 / respondTime:180000`，逐字段比对时要排除这三个。
4. **`java.getSource()` 不是万能**：`explore` 的 `action` 作用域没有 `source`，用 `java.getSource()` 存变量；
   存完要 `java.refreshExplore()` 重绘（不是 `source.refreshExplore()`——那个是清缓存）。
5. **select 默认值要从 `infoMap` 回读**：`exploreUrl` 每次求值都重新算，选完的频道/排序必须
   先读 `infoMap.get('频道')`、再退 `source.get('nf_ch')`，否则切完又跳回默认。
6. **正文首行清洗要克制**：`data.data` 首行是 `第X章 标题`，剥掉后要再 `trim` 掉首尾空白
   （否则正文开头多一个空行）。**不要顺手剥第二行**——有的书第二行是正文自带的小标题
   （如「　　血染花堂」），是真内容。
7. **大书目录慢是网络不是规则**：7947 章的 catalog 响应约 2MB，App 内 10~30 秒，而 Python 只用 0.5 秒；
   2276 章约 11~14 秒。没有分页参数可拆，别在这上面改规则。
8. **`dev_id` 持久化**：随书源变量 `nf_dev` 生成 UUID 后长期复用（与登录无关，但避免每次换设备指纹）。
9. **发现页规模**：男频 89 项（推荐/新书 + 频道/排序 select + 排行榜 5 按钮 + 16 大类 62 小类）、
   女频 43 项（12 大类 20 小类）。带 select 的发现页仍然可以点按钮直进分类：
   分类按钮的 URL 里带上**当前排序 key**（`s=sort_pop` 等），`action` 切排序后重绘即可生效。
10. **书名等不出 emoji**；本站无登录、无发布页，所以 `loginUrl/loginUi` 整字段不写（加了反而是迷惑项）。
11. **`concurrentRate` 设温和值**（`1/500`）：全程未主动探测搜索限频；发现页与搜索共用签名器，避免触发风控。

## 5. 纯 JS 签名器（jsLib 骨架）

```js
var NF_AF='797f446d-21ee-442d-bf18-79f3b22e7f06';
var NF_TBL='CHIKMBBBBBBBBBBBB2DEFGJBLN';
var NF_MASK=58654751; /* 0x37f001f */
function NF_signmap(s){
  var out='';
  for(var i=0;i<s.length;i++){
    var c=s.charCodeAt(i)-0x31;
    out += (c>=0 && c<26 && ((NF_MASK>>c)&1)) ? NF_TBL.charAt(c) : s.charAt(i);
  }
  return out;
}
function NF_sign(J, base, params){            /* base 含完整路径，不含 ? */
  var ks=[]; for(var k in params) ks.push(k);
  ks.sort();
  var q='';
  for(var i=0;i<ks.length;i++){ if(i)q+='&'; q+=ks[i]+'='+encodeURIComponent(String(params[ks[i]])); }
  var xst=String(Math.floor(Date.now()/1000));
  var xss=NF_signmap(String(J.md5Encode(base+q+xst+'+'+NF_AF)).toUpperCase());
  return {url:base+'?'+q, xst:xst, xss:xss};
}
/* 规则 URL 字段/伪 URL 通道统一返回：url + 选项 JSON（逗号分隔，Legado 约定） */
function NF_apiUrl(J,base,params){
  var r=NF_sign(J,base,params);
  return r.url+','+JSON.stringify({headers:{xss:r.xss,xst:r.xst,'data-decrypt':'false'}});
}
```

- `params` 直接组装 `app_name/app_vn/app_vc/dev_id/ts/master` + 业务参数；
  **`ts` 是毫秒字符串**，`xst` 是秒，两者独立。
- 规则里永远 `NF_xxx(java, source, baseUrl, ...)` 显式传参（E 版 jsLib 共享作用域无 `source`，既有结论）。
- 列表必须返回 `new Packages.java.util.ArrayList()`，元素是 `JSON.stringify` 后的字符串，
  字段用纯 JSONPath `$.book_name` 等（LT/E 双版本通吃）。

## 6. 验证记录（261224）

- LT MCP `check_source`：**通过 1/1**。
- LT `debug_source`「修炼从简化功法开始」：搜索 20 本 → 详情全字段（kind「玄幻 东方玄幻 热血/轻松 完结 评分96 男频」、
  最新章节「完结感言」）→ 目录 2276 章 → 正文 4409 字完整。
- LT `debug_source` 发现页：女频二级分类 `古代言情/经商种田` 20 本、男频评分榜 50 本、
  女频每日推荐 100 本、`玄幻` 第 2 页 20 本（与第 1 页不同）。
- LT `eval_js`：`NF_explore` 男 89 项 / 女 43 项；`infoMap` 传 `频道=女频,排序=评分榜` 后
  select 默认值与分类树正确切换。
- E 版 WS 1126（`/bookSourceDebug`，protocol `legado`）：搜索链路（20 → 详情 → 2276 章 → 正文）；
  发现链路 `::…nfx=sort&g=1&major=古代言情`（20 → 详情 → 1461 章 → 正文）。
- 双端 LAN 1122/1125 保存 + 回读：排除 3 个默认字段后 **完全一致**（含 jsLib/规则/header/comment）。
- 性能观察：catalog 大书 10~30s、正文 ~1s；与规则无关。

## 7. 与旧文档的关系

- 「SO 静态逆向 + 纯 JS 自签名」的通用步骤见 `方法-App签名SO静态逆向与纯JS自签名.md`（青橙小说蓝本，HMAC/DES 型）。
  本文补的是**查表型 MD5 签名 + 时间窗正文 token + 伪 URL 通道**三件套。
- 「`@js` 与 `{{page}}` 的先后顺序」同 `方法-APP接口逆向与URL实时签名模板.md`；
  该文用 `{{SB_auth()}}` 模板在 AnalyzeUrl 内联求值，本文用伪 URL + `bookList` 内现签——两者都能避开顺序坑。
