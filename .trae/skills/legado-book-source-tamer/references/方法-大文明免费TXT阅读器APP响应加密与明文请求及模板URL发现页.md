# 方法-大文明免费TXT阅读器APP响应加密与明文请求及模板URL发现页

> 案例：免费TXT阅读器（大文明）APP `1.3.0`（versionCode `14`，包名 `com.dawenming.kbreader`）
> 书源名「免费TXT阅读器」，`bookSourceUrl=https://api.v3.dawenming.com`，成品见 `examples/免费TXT阅读器_api.v3.dawenming.com.json`
> 分析材料：ProxyPin 抓包（361 条缓冲）+ MT 管理器 MCP（`免费TXT阅读器_1.3.0.apk`，工作区 `413gvsep`，临时工作区已删）

## 1. 逆向结论（DEX + 抓包实锤）

- 业务域：`https://api.v3.dawenming.com/api/`；图片域 `img-cdn.dawenming.com`；官网 `www.dawenming.com` 只是公司/APP 下载页（无发布页）。
- 公共头（DEX `Lx3/d;` 拦截器）：`Content-Client: navYVB35`、`Content-Version: 1.1`、`Content-Tourist: <游客token>`、`Authorization: <登录token>`、`User-Agent: okhttp/4.9.2`。
  - 实测只要 `Content-Client + Content-Version + Content-Type: application/json; charset=utf-8 + UA: okhttp/4.9.2`；**不带 Content-Tourist 也能全链路 200**；带不带 Cookie（服务端 Set-Cookie `content-level`）均可。
  - 缺 `Content-Client/Content-Version` 会返回 211 `illegal request`（`{"status":"error","code":211,"message":"illegal request"}`）。
- DEX 里的加密实现（`Ll5/c;` 请求加密、`Ll5/b;` 响应解密、`Li5/a;` 持有 RSA 公钥/BaseURL）：
  - 请求：随机 16 位字母数字 AES 密钥 → AES/CBC/PKCS5（IV=8 随机字节的 16 字符 hex）→ `param=base64(IV||密文)`；`encrypt=base64(RSA/ECB/PKCS1Padding(公钥, AES密钥))`。
  - 响应：`{"param": "...", "encrypt": "..."}` 同一套反过来——`encrypt` 用 **RSA 公钥**解密得到 16 位 AES 密钥（DEX 用 `Cipher.DECRYPT_MODE` + `PublicKey`；Android Conscrypt 允许），`param` Base64 解码后前 16 字节是 IV（ASCII hex），余下是 AES/CBC/PKCS5 密文。
  - RSA 公钥（全量，无换行）：
    `MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA0bzsboWeqNwhDgeLDcOI+ISkbv2mc39oC6LbffISx52prRCmZxcTtLfUToBxRfUkFbwQf6nDxGyOHw+C6vcKYTd5xUY4/KgyDH+LiXvDR6BZeoaFhDEDvD+0How5JTcT+6EycqTXmyEmVXAcTwGz8Zhqx6NFeO+RB8IMaqMibDgeWWqljUBzNQxEl5pl1HMU1ehknuZ6DcYwwiGB6xE9QW6HJ7FUaCW2+VZs0YUMjt61NHKxh6qIgfW6WaZDm2EiuZS1quhxNcvpATv0uxVZ81R4V8qnwReA41nv5Lz43b3TjXQGlkjYLAPPsxDzBOp2ghTACMVpRrauRZO0oXom9wIDAQAB`
- **最重要发现：请求可以明文 JSON**。服务端同时接受「加密信封请求」和「明文 JSON 请求体」（`POST` 体直接 `{"book_id":11963,"chapter_id":2675595}` 即可 200）。因此书源层**只做响应解密**，请求无需 RSA/AES。曾担心「明文是兜底」：实测 7 个业务接口全明文通过（search/res、book/detail、book/chapter、book/chapterList、book/content、category/detail、home/list、home/module、home/vip、search/hot、topic/list、login/device、txt/list）。
- 无登录：游客即可搜索/详情/目录/正文；`is_vip=1` 的书、`sub_price>0` 的付费章节正文同样直接返回（实测 10976 第11章 sub_price=40 正常返回 3131 字）。`login/device {"device":"..."}` → `{data:{tourist,user}}` 只是游客标识；不需要。
- 登录/发布页：无登录需求、无发布页，按约定不写 `loginUrl/loginUi`（`www.dawenming.com` 为公司官网，无线路发布页）。
- 核心接口（全部 POST JSON，路径前缀 `/api/`）：

| 接口 | 请求体 | 说明 |
|---|---|---|
| `search/res` | `{"text":"关键词","page":1,"size":20}` | 搜索分页；`data:{current_page,last_page,total,data[...]}`；越界页 `data:[]`（Legado 会自动停） |
| `book/detail` | `{"book_id":11963,"search":0}` | `data:{book:{...},last_chapter:{...},recommend:[...]}` |
| `book/chapter` | `{"book_id":11963,"all":true}` | 一次取全目录，`data` 直接是数组（858~1050 章 ≈ 100KB，0.3s） |
| `book/chapterList` | `{"book_id":11963,"page":1,"size":50}` | 分页目录（备选，未用） |
| `book/content` | `{"book_id":11963,"chapter_id":2675595}` | `data:{id,book_id,chapter_id,content}`，`content` 为纯文本 |
| `category/list` | `{}` | 频道树：1000 男生(12 子类) / 2000 女生(10 子类) / 3000 出版(18 子类) |
| `category/tag` | `{"c2_id":1010}` | 二级标签（多数为 `[""]`，1010 有 4 个） |
| `category/detail` | `{"c_id":1000,"c2_id":1003,"is_end":-1,"word":0,"total":0,"page":1,"size":20}` | 分类书单（分页）；`tag` 可省略；**`is_end` -1 全部 / 0 (与全部同效，疑似服务端 bug) / 1 完结**；`word` 0 全部 / 1 <50万 / 2 50-100万 / 3 >100万；`total` 0 综合人气 / 1 最高评分 / 2 热门搜索 / 3 最新上架 |
| `home/module` | `{"module":"male"}`（或 `female`） | 首页板块：`data.board[]/other[]` 各 4 组，内嵌 8 本书；`recommend` 不是 module（报「模块输入错误」） |
| `home/list` | `{"module":"male","type":"system","day":true}` | 榜单列表（非分页，最多 30 条）：`system` 主推榜 / `popular` 人气榜 / `finish` 完结榜 / `search` 热搜榜 / `score` 高分榜 / `recent` 新书榜 / `vip` 精选（`like` 返回 0、`switch_like` 报「类型输入错误」） |
| `home/vip` | `{"module":"male","is_end":-1,"word":0,"total":0,"page":1,"size":20}` | 全部书籍（分页，150 本 = 8 页），参数语义同 category/detail |
| `search/hot` | `{}` | 5 个热搜词（本次抄入 jsLib 常量 DWM_HOT） |
| `topic/list` / `topic/detail` | `{"topic_id":9}` | 6 个专题，但 `topic/detail.book` 恒为 `[]`，**不放入口** |
| `home/recommend` | `{}` | 推荐（burst/other/like），未放入口 |
| `txt/list` / `txt/can` | `{}` | 外站 TXT 下载（www.mintarts.com 等），与阅读无关，未用 |

## 2. 新坑一：Rhino 里 `java.ajax` 返回值 `typeof === 'object'`，先 `String(raw)` 再 `JSON.parse`

DEX 解密没问题，但移植到 jsLib 后 `DWM_dec(result)` 恒返回 null，原因：

```js
// ❌ 错：java.ajax 返回的是 Java String（Rhino 包装对象），typeof 不是 'string'
var o = (typeof raw === 'string') ? JSON.parse(raw) : raw;  // -> o=raw(NativeJavaObject) -> o.param undefined -> null
// ✅ 对：无条件 String() 再 JSON.parse
var o = DWM_json(String(raw));
```

- 同样的坑也适用于 `getVariable()`（可能返回 Java String）——统一 `String(v)` 兜底。
- 响应解密在 Legado Rhino 内的可用写法（双端实测）：

```js
function DWM_dec(raw){
  try{
    var o = DWM_json(String(raw));
    if(!o || !o.param || !o.encrypt) return null;
    var B = Packages.android.util.Base64;
    var enc = B.decode(String(o.encrypt), 0);
    var kf = Packages.java.security.KeyFactory.getInstance('RSA');
    var pub = kf.generatePublic(new Packages.java.security.spec.X509EncodedKeySpec(B.decode(DWM_PUB, 0)));
    var c = Packages.javax.crypto.Cipher.getInstance('RSA/ECB/PKCS1Padding');
    c.init(Packages.javax.crypto.Cipher.DECRYPT_MODE, pub);   // 公钥 DECRYPT_MODE 可行（App 同款）
    var kb = c.doFinal(enc);
    var key = new Packages.java.lang.String(kb, 'UTF-8');
    var rw = B.decode(String(o.param), 0);
    var iv = new Packages.javax.crypto.spec.IvParameterSpec(rw, 0, 16);
    var sk = new Packages.javax.crypto.spec.SecretKeySpec(key.getBytes('UTF-8'), 'AES');
    var ac = Packages.javax.crypto.Cipher.getInstance('AES/CBC/PKCS5Padding');
    ac.init(Packages.javax.crypto.Cipher.DECRYPT_MODE, sk, iv);
    var pl = ac.doFinal(rw, 16, rw.length - 16);
    return DWM_json(new Packages.java.lang.String(pl, 'UTF-8'));
  }catch(e){ return null; }
}
```

- 注意 `key.getBytes('UTF-8')`（不要拿 doFinal 返回的 byte[] 直接 new SecretKeySpec，Rhino 原生数组转换易踩坑）。
- 若平台将来禁止公钥 DECRYPT，可退化为 `BigInteger(1,enc).modPow(e,n)` 去 PKCS#1 v1.5 填充（n/e 由 `RSAPublicKey` 取），本案例 Cipher 直接可用无需退化。

## 3. 新坑二：发现页 URL 里用 `{{jsLibFn(...,page)}}` 动态生成 POST 选项，实现「POST 体也能翻页」

Legado 的 `{{}}` 是**内嵌 JS 表达式**（AnalyzeUrl.replaceKeyPageJs 用 `RuleAnalyzer.innerRule("{{","}}")` + `evalJS`，bindings 含 `page`），不是只能写 `{{page}}`。所以可以让 `{{}}` 调 jsLib 函数、带着当前页号返回**整个 URL 选项 JSON**：

```js
// 发现页行 url（page 是 Legado 绑定的页号）
function DWM_catUrl(c1,c2,sc,st,wc){
  return DWM_API + 'category/detail,{{DWM_catOpt(' + c1 + ',' + c2 + ',' + sc + ',' + st + ',' + wc + ',page)}}';
}
function DWM_catOpt(c1,c2,sc,st,wc,pg){   // 返回值 = URL 的 ,{...} 选项部分
  var b = {c_id:+c1,c2_id:+c2,is_end:+st,word:+wc,total:+sc,page:parseInt(pg,10)||1,size:20};
  return JSON.stringify({method:'POST', body:JSON.stringify(b)});
}
```

调试实锤（LT MCP `debug_source key=::<url>`、E WS 1126 同一 key）：
```
⇒开始访问发现页:.../category/detail,{{DWM_catOpt(1000,1003,0,-1,0,page)}}
≡获取成功:.../category/detail,{"method":"POST","body":"{\"c_id\":1000,\"c2_id\":1003,\"is_end\":-1,\"word\":0,\"total\":0,\"page\":1,\"size\":20}"}
└列表大小:20
```
- 上滑加载第 2 页时，ExploreShowViewModel→WebBook.exploreBook(url, page=2)→AnalyzeUrl 重新求值 `{{DWM_catOpt(...,page)}}`，body 里的 `page` 自动变 2。
- 同一手法适用于 `home/vip`、`search/res` 热门搜索等一切「POST 体里要页码」的分页入口。
- 注意：`{{}}` 内表达式里不能出现 `}}` 字面量；`{{DWM_catOpt(...,page)}}` 这种函数调用是安全的。函数在 jsLib 中，`page` 作为参数显式传入最稳（jsLib 作用域不保证能直接看到 `page` 绑定）。

## 4. 新坑三：Laravel 明文 JSON 请求的 `""` 会被转 null（跟加密链路行为不同）

- 库里 `category/detail` 的 `tag` 是可选参数；加密请求里传 `"tag":""` 正常，但**明文请求**传 `"tag":""` 会得到 410：`tag 必须是一个字符串。参数校验失败`。
- 原因是 Laravel `ConvertEmptyStringsToNull` 全局中间件把空串变 null（加密请求走的是另一条 `json_decode` 路径，没这个转换）。
- 对策：**可选字符串字段在没有值时直接不写这个 key**（`{c_id,c2_id,is_end,word,total,page,size}` 即可，实测 200）。同理其他可选字符串都按「缺省不传」写。
- `is_end=-1` 在明文里也要传（默认可能被要求）；`word/total` 传 0 是有效值，别省略。

## 5. 发现页设计（无 emoji · select 切频道 · 二级分类按钮 · 男女频榜单分开）

- 顶层 4 个 `select`（action 走 jsLib，状态存 `source.getVariable()` JSON 的 `dwm_ch/dwm_sort/dwm_stat/dwm_word`）：
  - 频道：`男生 / 女生 / 出版`（`action:'DWM_setCh(java,infoMap)'`）
  - 排序：`综合人气 / 最高评分 / 热门搜索 / 最新上架`
  - 状态：`全部 / 连载 / 完结`
  - 字数：`全部 / 50万字以下 / 50-100万字 / 100万字以上`
- 选择变化：`DWM_imset(im,'频道',v)` + `source.setVariable(...)` + `java.refreshExplore()`（`SourceLoginJsExtensions.refreshExplore()` → 回调 reUiView → `ExploreAdapter.refreshExplore`；**LT 与 E 都有**，E 的 `SourceLoginJsExtensions` 同样含 `refreshExplore()`）。脚本里保留 fallback：`java.reUiView(true)`。
  - `action` 作用域里没有 `source`，要用 `java.getSource()` 取 BookSource 再 get/setVariable（LT 的 eval_js 实测 `java.getSource()` 可用）。
- `二级分类 · 男生/女生/出版`：按频道平铺二级分类按钮（男生 12 / 女生 10 / 出版 18），每项 url 用上面的 `DWM_catUrl(c1,c2,sc,st,wc)`，自动带当期排序/状态/字数 + 可翻页。
- `全部书籍`（仅男/女频）：`home/vip` 分页，同筛选参数；URL `.../home/vip,{{DWM_vipOpt('male',sc,st,wc,page)}}`（注意 `{{}}` 内用单引号字符串，避免和外层 JSON 双引号混淆）。
- `榜单 · 男生/女生`（男女频各自）：7 个按钮 = 主推榜 system / 人气榜 popular / 完结榜 finish / 热搜榜 search / 高分榜 score / 新书榜 recent / VIP精选 vip，URL 为 `home/list` 明文 POST 选项（无页码，非分页）。
- `热门搜索`：5 个热搜词（来自 `search/hot`，抄为常量 `DWM_HOT`），每个是一个 `search/res` 的分页入口 `{{DWM_searchOptIdx(i,page)}}`。
- 出版频道：只有二级分类（18 个）+ 热门搜索（无榜单、无全部书籍，server 无对应 module）。
- 全部分类标题/按钮/element 不含 emoji（`二级分类 · 男生`、`榜单 · 男生` 为纯文字 + 间隔点）。

## 6. 搜索 / 详情 / 目录 / 正文 规则

- `searchUrl = "@js:DWM_searchUrl(key, page, java, source)"`：返回 `search/res` 的 `,{"method":"POST","body":"{\"text\":...,\"page\":N,\"size\":20}"}`；函数内做 1.2 秒节流（`source.setVariable` 存 `dwm_search_ts` + `Thread.sleep`，与 `dwm_ch` 等状态共存同一个 JSON）。`concurrentRate: 1/800`。**不主动探测限频**。
- `ruleSearch.checkKeyWord = "至尊仙途"`（真正存在的书，返回 5 条；曾经试「斗破苍穹」为 0 条，别用泛词）。
- 列表 `bookList`：`DWM_bookList(result, baseUrl, java, source)` → `DWM_dec(result)` → 兼容 `data` 直接是数组（home/list）和 `data.data` 数组（分页接口）；返回 `ArrayList<String>`（每条 `JSON.stringify`），字段用 `$.name` 等 JSONPath。
- 列表 `bookUrl = https://api.v3.dawenming.com/app/share/book/<id>`（DEX 里 `c4.k` 的分享页格式），`bookUrlPattern = ^https?://api\.v3\.dawenming\.com/app/share/book/\d+$`。
- `ruleBookInfo.init = "@js:DWM_infoInit(baseUrl, java, source)"`：**init 内用 `J.ajax(DWM_apiUrl('book/detail',{book_id,search:0}))` 自取、DWM_dec 后返回归一化 JSON**（含 bookName/author/kind/intro/coverUrl/wordCount/lastChapter/tocUrl）；字段规则 `$.bookName` 等。init 返回 URL 字符串不会二次请求（沿用书路阅读的经验）。
  - `tocUrl = DWM_apiUrl('book/chapter',{book_id,all:true})`（POST 选项内嵌在 JSON 值里，`tocUrl` 字段带选项正常）。
- `ruleToc.chapterList = "@js:DWM_tocList(...)"`：解密后按 `sort` 升序（保险），每条 `{n:name, u:DWM_apiUrl('book/content',{book_id,chapter_id}), v:false}` → `chapterName $.n / chapterUrl $.u / isVolume $.v`。
- `ruleContent.content = "@js:DWM_content(result)"`：解密 → `data.content` → `\r\n` 归一 → 每行 trim（含全角空格 `\u3000`）→ `<p>...</p>` 输出；错误信封时返回 `（message）`。无翻页 `nextContentUrl`（接口一次返回整章）。
- 字数格式：`size` 是字符数，`DWM_words` 转成 `466.7万字`；`kind` 用 `c2_name · 完结/连载 · VIP · 评分(仅>0)` 拼接，搜索列表的 `score` 有 `0.0` 的脏值要过滤。

## 7. 验收记录（261225）

- 分析：ProxyPin 缓存的 flows（`search/res`、`book/detail`、`book/chapter`、`book/content`、`home/list`、`home/module`、`category/list`、`category/detail`、`category/tag`、`home/vip`、`search/hot`、`login/device` 等）；MT 管理器 MCP 打开 `免费TXT阅读器_1.3.0.apk` 临时工作区 `413gvsep`，`mt_apk_dex_read_pseudocode` 读 `Ll5/c;`（请求加密）、`Ll5/b;`（响应解密）、`Li5/a;`（公钥）、`Lx3/a;`（Retrofit 注解：方法→路径+参数名）、`Lw3/c;`（tourist/login token）、`Lx3/d;`（公共头）。
- 本地 Python 复现加密/解密：`cryptography` 实现 RSA pub DECRPYT + AES/CBC（`dwmcrypt.py`），验证抓包响应的明文内容、确认明文请求 200。
- 书源保存：LAN 1122 `/saveBookSource`（带 `x-legado-token: a7894563`）与 1125 `/saveBookSource`（无 token）各回读逐字段 0 diff；LT `mcp__LegadoTEAM__check_source` 1/1 通过。
- LT MCP `debug_source`：搜索「至尊仙途」→ 详情 → 目录 958 章 → 正文全链路（另测《神豪驾到》195 章）；`::` 发现页分别验证 `category/detail` 模板 URL（20 条）、`home/list`（30 条）、`home/vip` 模板 URL（20 条）、`search/res` 热门模板 URL（6 条）。
- E 版 WS 1126 `/bookSourceDebug`：`至尊仙途` 搜索、`::category/detail` 模板发现（20 条）、`--book/content` 正文全部通过。
- 搜索翻页边界实测：`search/res` page=2 返回空；`category/detail` 第 6 页（last_page=5）返回空 → 发现页上滑不会无限重复。

## 8. 复用 checklist（同类「响应加密 + 明文请求 + POST 参数发现页」APP 站）

1. 抓包看请求体是不是 `{"param":..., "encrypt":...}`；是的话先用**明文 JSON**打业务接口试一次（带上公共头），很多 Laravel 站同时放行明文，省掉整个请求加密实现。
2. 响应解密先确认公钥能否直接 `Cipher.getInstance("RSA/ECB/PKCS1Padding").init(DECRYPT_MODE, pub)`；`AES/CBC/PKCS5Padding`，IV=param 前 16 字节（ASCII hex 的字节，不是 hex 解码后的 8 字节）。
3. Rhino：`JSON.parse(String(raw))`；`String(raw)` 对 `java.ajax`/`getVariable` 返回的 Java String 必做。
4. 明文 JSON 可选字符串字段（如 tag）**空值就别传 key**，否则 Laravel `ConvertEmptyStringsToNull` → 校验 410。
5. 发现页分页 POST：URL 用 `...path,{{jsLibFn(...,page)}}`，让 jsLib 返回完整的 `,{"method":"POST","body":"..."}`；LT 与 E 均可用。
6. select 切换：状态写 `source.setVariable`（action 里先 `java.getSource()`），再 `java.refreshExplore()`（LT/E 都有 SourceLoginJsExtensions.refreshExplore → reUiView）；不要只写 `infoMap`，因为刷新后 exploreUrl 重新求值读的是源变量。
7. 发现页入口以抓包能拿到的真实接口为准：`home/module` 的 board/other 名称是 UI 的一部分，但 `home/list` 才是可翻页/完整的榜单接口（非分页）；`topic/detail` 空数组不要放假入口。
8. 验收顺序：python 解密 → 源 JSON 静态 lint（node --check jsLib）→ LT LAN 1122 保存 → MCP `get_source`/`debug_source`/`check_source` → E LAN 1125 保存 + 1126 WS（search/`::explore`/`--content`）→ 双端 `/getBookSource` 回读 diff。
