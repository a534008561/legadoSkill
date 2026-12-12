# 方法：文楼 App（com.wlwenlou.app）与 yutinglu 家族第三套模板的三处新坑

> 261213 文楼 App 书源（com.wlwenlou.app 1.2.1）实战沉淀。
> 适用：①给 yutinglu 后端家族再做一款套壳 App 的书源；②正文里出现「随机掉字母」或「广告粘在段落末尾」；
> ③发现页有多套性别编码、状态键设计不当导致翻页永不终止。

---

## 0. 一句话速查

| 问题 | 结论 |
|---|---|
| 文楼 vs 顶点/追书 是同后端吗 | 是。`yutinglu.com` 全子域 + 同一套主协议 `D()` + 同一套 `MkAES` 正文密钥 |
| 复用顶点源能直接用吗 | 不能。**发现页端点形状、榜单数量、性别编码、书城板块**都不同（第三套模板） |
| 正文英文单词「掉字母」（brought→ought） | **不是解密问题，是 `MC()` 清洗正则误伤**（广告词命中整行后被整行删除） |
| 正文广告粘在段落末尾删不掉 | 源站把广告拼在正文行尾，必须做**行内尾缀剥离**，整行删会误伤正文 |
| 发现页无限上滑 | 状态键里含页码 ⇒ 每页各存一份状态 ⇒ 终止判据永远看不到上一页 |
| 男女频榜单串了 | `rank2tag` 用 **2=男/3=女**，`classify` 与 `rank_lists` 用 **1=男/2=女**，两套编码 |

---

## 1. 第三套模板：文楼与顶点/追书的差异清单

同为 `yutinglu.com` 后端，主协议、MkAES、`book_id` floor 规则全部可复用，但发现页这一层是**另一套模板**：

| 维度 | 顶点小说 API（旧） | 文楼（本次） |
|---|---|---|
| 书城首页 | `book_city/v7/index/{sex}/0/{page}.html`，分页稳定 | 同路径，但 `index` 的第 3 段是 `rand` 不是页码（`1.html` 才有数据，`10.html` 报参数错误） |
| 男女频书城 | `book_city/v7/{male\|female}/1/0/{page}.html` | 同；`sex` 段：`1=男 2=女`（`index` 端点用 `1/2`） |
| 排行榜 | `rank_lists/v7/details/1/0/{sex}/{rank}.html` 8 个 | 同路径同数量，但**榜单名不同**：畅销/风云/人气/热搜/飙升/潜力/热评/留存 |
| 分类榜 | `book_city/v7/1/rank2tag/{rank}/0.html` | `book_city/v7/{2\|3}/rank2tag/{rank}/{page}.html`，**页码在路径第 4 段** |
| 分类 | `classify/v4/all/{sex}/{ltype}/{stype}/-1/-1/{page}.html` | 同形状，但 `end`/`score` 语义不同：`end=1` 完结、`score=1` 评分 |
| 漫画 | 有 | `book_city/v7/comics/1/0/{page}.html` 有列表，但详情要走 `/comics/details/v4/`、正文图片域 S3 `AccessDenied` ⇒ **本版不做漫画** |

**取证方式**：不要照抄旧源端点。先 `GET https://conf.yutinglu.com/v4/android/{package}/{channel}`（主协议 `D()` 解密，补 `{"` 前缀即可整体 `JSON.parse`），从 `notify_url` 拿发布页、从 `secondary_domain` 确认有无备用域、从 `force.search_read` / `search_start_up` / `invalid_request_min` 拿限频线索。**这比压测安全得多**，也满足「不要主动探测搜索频率」的要求。

文楼 conf 实测值：`search_read=10`、`search_start_up=100`、`invalid_request_min=5`、`guest_book_number=150`（游客可读，**无需登录**）、`secondary_domain` 15 键全空（无备用域线路池）、发布页 `https://xsxsapp.com/wenlou/`（App 下载落地页，**不含接口线路**）。

---

## 2. ★新坑 A：`MC()` 广告清洗正则误伤正文，表现为「英文单词掉字母」

### 现象

《三体》正文里出现：

```
ItwasArthurClarkewhooughtmesuchfeelings      ← 原文 brought
acingthesea                                    ← 原文 embracing
“o be or not to be……”                        ← 原文 To be or not
```

同一本书《逆天邪神》中文正文完全正常。极易误判成「MkAES 解密丢字节」或「base64 填充问题」。

### 定位方法（关键）

**先解密、不经任何清洗，直接看原文**：

```python
d = chapter('slmh/417/51/da/3557/9572.html')
raw = MK(d['content'])          # 只用 MkAES，不跑 MC
print('brought' in raw)          # False  ← 说明源站原文就已经缺
```

本次实测原文里就是 `oughtmyimagination`，说明**不是解密问题**。但紧接着发现另一个反例：另一本书的广告 `请大家搜索（品@书￥网）` 在原文里是有的，却也没被删掉 —— 这说明两件事同时存在，必须分开治。

### 根因（两条，都很隐蔽）

1. **整行删除的判据太宽**：原 `BAD` 正则里含 `https?:\/\/`，任何带链接的行（包括正文里引用网址的行）会被整行删掉。
2. **整行删除遇上「广告粘在正文行尾」**：源站把广告拼在正文段落末尾（不是独立行）：

```
　　汪淼觉得，来找他的这四个人是一个奇怪的组合：……两名陆军军官。请大家搜索（品@书￥网）
```

整行删会连整段正文一起删；不删又留着广告。

### 正解：分三层，各管一段

```js
function MC(jv,t){
 // ① 广告词只用于「短行整行删」：必须同时满足「命中广告词」+「行很短」
 var BAD=/免费阅读|最快.{0,6}更新|提供最快|请收藏|记住本站|一秒记住|最新网址|手机阅读|
         加入书签|请退出转码页面|请下载.{0,8}app|下载.{0,8}app阅读|章节错误.{0,6}举报|
         本章未完.{0,6}下一页/i;            // ★ 这里绝不放 https?://
 var URL_ONLY=/^[\s\u3000]*(?:www\.[a-z0-9.-]+\.(?:com|net|cc|la|info|org|tv)|https?:\/\/\S+)[\s\u3000]*$/i;
 // ② 行内尾缀广告：剥掉行尾的广告片段，保留正文
 var TAIL=[
   /[\s\u3000]*请大家搜索[（(][^）)]{0,20}[）)][\s\u3000]*$/gm,
   /[\s\u3000]*[（(]品@?书[￥$¥]?[网站]{0,2}[）)][\s\u3000]*$/gm,
   /[\s\u3000]*品@书￥网[\s\u3000]*$/gm
 ];
 for(...){
   var L=ls[i];
   if(BAD.test(L) && L.length<=40) continue;   // ③ 长行不整行删
   if(URL_ONLY.test(L)) continue;              // 纯链接行才删
   ...
 }
 var txt=o.join('\n');
 for(var k=0;k<TAIL.length;k++) txt=txt.replace(TAIL[k],'');
 txt=txt.replace(/[\s\u3000]*（品@书￥网）[\s\u3000]*/g,'');
 txt=txt.replace(/[\s\u3000]*请大家搜索[\s\u3000]*/g,'');
 return txt.replace(/\n{3,}/g,'\n\n').trim();
}
```

### 回归用例（必须全过）

| 输入 | 期望 |
|---|---|
| `正文第一段\n一秒记住本站地址\n正文第二段` | 广告行消失，两段正文都在 |
| `ItwasArthurClarkewhooughtmesuchfeelings...`（长英文行） | **原样保留** |
| `正文\nhttps://abc.com/xyz\n正文2` | 纯链接行消失 |
| `带链接的行 https://abc.com/x 中间还有文字` | **原样保留** |
| `汪淼觉得……两名陆军军官。请大家搜索（品@书￥网）` | 只剥尾缀，正文完整 |
| `他在免费阅读区坐了一下午，……（长中文行）` | **原样保留** |

> 通用教训：**正文清洗的「整行删」判据必须同时带长度上限**。只要判据里有能匹配普通正文的宽泛模式（`http`、常见词），就必须加 `&& L.length<=N`，否则迟早吃掉正文。

---

## 3. ★新坑 B：发现页状态键里带页码 ⇒ 翻页永不终止

### 现象

发现页可以无限上滑，每次都是同一批书。

### 根因

`ruleExplore.bookList` 用 `baseUrl` 生成状态键：

```js
// ✗ 错：把页码一起编进 key
KS = bu.replace(/^https?:\/\//,'').replace(/[^A-Za-z0-9]+/g,'_');
// https://…/all/1/12/-1/-1/-1/1.html -> book_yutinglu_com_all_1_12_1_1_1_1_html
// https://…/all/1/12/-1/-1/-1/2.html -> book_yutinglu_com_all_1_12_1_1_1_2_html  ← 不同的键！
```

每页各存一份 `sig_/pg_`，第 2 页读 `sig_..._2_html` 永远是空 ⇒ `prevSig` 为空 ⇒ 终止判据 `prevSig===sig` 恒不成立 ⇒ 永不终止。

### 反向坑（修第一版时踩的）

把整段 `/all/1/12/-1/-1/-1/1.html` 全删掉（只留 `…/all`）⇒ 不同分类共用一个键，互相污染：切到分类 B 时读到分类 A 的 sig，第一页就被误判为「重复末页」而返回空。

### 正解：保留分类标识、只把页码换成占位符

```js
try{
 var p=bu.replace(/[?&]p=\d+/,'').replace(/\?.*$/,'');   // 先去掉 query
 // rank_lists 的末段是榜单号不是页码（页码走 ?p=），单独排除
 if(!/\/rank_lists\//.test(p)) p=p.replace(/\/\d+\.html$/,'/P.html');
 KS=p.replace(/^https?:\/\//,'').replace(/[^A-Za-z0-9]+/g,'_');
}catch(e1){}
```

实测键值（全部正确，同类同键、异类异键）：

```
book_yutinglu_com_classify_v4_all_1_12_1_1_1_P_html    ← /all/1/12/…/1.html
book_yutinglu_com_classify_v4_all_1_12_1_1_1_P_html    ← /all/1/12/…/2.html   ✓ 同键
book_yutinglu_com_classify_v4_all_1_0_1_1_1_P_html     ← /all/1/0/…/1.html    ✓ 异键
book_yutinglu_com_book_city_v7_male_1_0_P_html         ← /male/1/0/1.html
book_yutinglu_com_book_city_v7_2_rank2tag_1_P_html     ← /rank2tag/1/1.html
book_yutinglu_com_rank_lists_v7_details_1_0_1_1_html   ← /details/1/0/1/1.html?p=1  ✓ 保留榜单号
```

### 配套：页码正则必须按端点形状分别写

```js
if((mm=/\/all\/(?:-?\d+)\/(?:-?\d+)\/(?:-?\d+)\/(?:-?\d+)\/(?:-?\d+)\/(\d+)(?:_reload)?\.html/.exec(s))) pg=mm[1];
else if((mm=/\/(?:male|female|index|comics)\/(?:-?\d+)\/(?:-?\d+)\/(\d+)(?:_reload)?\.html/.exec(s))) pg=mm[1];
else if((mm=/\/rank2tag\/(?:-?\d+)\/(\d+)\.html/.exec(s))) pg=mm[1];
else if((mm=/[?&]p=(\d+)/.exec(s))) pg=mm[1];
```

漏 `rank2tag` 分支的后果：分类榜永远取不到页码 ⇒ 保守不终止 ⇒ 无限上滑（本次第一版就是这个症状）。

### 验证矩阵（本次实测结果）

| 用例 | 结果 |
|---|---|
| classify p1→p2→p3 | 20/20/20 ✓ |
| 切到分类 B 再回 A 的 p2 | 20（状态未被污染）✓ |
| 同页刷新 | >0（不误判到底）✓ |
| 回看 p3→p2 | >0（不误判到底）✓ |
| 书城 male p6/p7/p8 | 0/0/0（空页自然终止）✓ |
| rank_lists p1→p2 | 199 → 0（页码前进+内容全等）✓ |
| rank2tag p4→p5 | 8 → 0（越界 code:500 ⇒ 解密失败 ⇒ 空）✓ |

---

## 4. ★新坑 C：同一个后端里两套性别编码

```
classify/v4/all/{sex}/…        sex: 1=男 2=女
rank_lists/v7/details/1/0/{sex}/{rank}.html   sex: 1=男 2=女
book_city/v7/{male|female}/…   字符串段
book_city/v7/{sex}/rank2tag/…  sex: 2=男 3=女   ★ 与上面不同
```

写反的后果不是报错，而是**男女频榜单静默互换**（男频看到「唯她是图」，女频看到「躺平：老婆修炼我变强」）。

对策：发现页里用两个变量，名字要能自解释：

```js
var sex  = male?'1':'2';   // classify / rank_lists
var sex2 = male?'2':'3';   // rank2tag（与上面不同！）
```

实测佐证：`/2/rank2tag/1/0.html` 返回「躺平：老婆修炼我变强 / 异度旅社 / 夜无疆」（男频），`/3/rank2tag/1/0.html` 返回「唯她是图 / 嫡姐惨死？王妃她杀爆京城」（女频）。

---

## 5. 搜索分页：接口忽略 page，第 2 页直接返回空

`GET /v4/1/lists.api?keyword=&form=1&page=N` 实测 `page=1/2/3` 返回**同一批 100 条**（首条 id 完全相同）。

两种处理，优先第二种：

```js
// 方案 A（不推荐）：靠状态键记 sig，页码前进且结果全等才终止 —— 状态丢失时会无限翻页
// 方案 B（本次采用）：既然确认忽略 page，第 2 页起直接返回空
if(pg>1) return ME_LIST([]);
return ME_LIST(out);
```

配套细节：该接口**首条字段名是 `id`、其余 99 条是 `book_id`**（实测覆盖率 id:1 / book_id:99）。只取 `o.id` 会丢掉 99 条。

```js
var bid=String(o.id||o.book_id||'');
```

---

## 6. 其它复用到的东西（避免重踩）

- `digestHex` 必须两参（`digestHex(seed,'SHA-256')`），且 seed 要用数组 `push`+`join('')` 拍平，否则 Rhino `ConsString` 抛「找不到方法」。
- `book_id` floor：`>=5 位`去末 3 位、`4 位`取首位、`<=3 位`用 `0`（`v4/0/396.html` 有效）。
- 正文是**单页整章**（`num_words` 与解密后字数完全相等，实测 2519/2291/2488…），**不需要 `nextContentUrl`**；同目录无重复章节名（3148 章零重名）。
- 正文统一走 `chapter.yutinglu.com/{path}`，与线路无关；换线路只影响目录 `catalog.yutinglu.com/{site_path}`。
- 换线路用书籍变量 `custom`（同顶点源范式）：`variable` 存 `{"custom":"2"}`，`SEL()` 里 `CVAR(book,java)` 读。E 版实测：变量 `2` 后目录从 2198 章变 2121 章、走 `xsjtxt` 线。
- E 版兼容三件套：`ME_LIST` 返回 `java.util.ArrayList` 且条目 `JSON.stringify`；jsLib 不碰 `source`/`baseUrl`；jsLib 顶层无 `const`/`let`。

---

## 7. 成品

`/workspace/wenlou.json`（34.9 KB，jsLib 21.8 KB）。
双端 LAN 1122/1125 `saveBookSource` 落库，`getBookSource` 回读 27 字段 md5 全一致（`56820b6cf933`）。
LT `check_source` 1/1 通过；LT `debug_source` 搜索/详情/目录/正文/发现全绿；E 版 `/getChapterList` 2198 章、`/getBookContent` 正文解密正常。

---

## 8. 附：本次落库与推送踩的两个工具坑（非站点问题）

### 8.1 `git diff --name-status` 会把中文路径八进制转义

纯 API 推送脚本用 `git diff --name-status` 拿文件列表时，中文路径变成：

```
A  ".trae/skills/.../examples/\346\226\207\346\245\274_com.wlwenlou.app.json"
```

直接当 `path` 传给 `/git/trees` ⇒ `GitRPC::BadObjectState` (422)。

正解（两处都要改）：

```bash
git -c core.quotepath=false diff --name-status -z <base> <head>
```

Python 侧按 `\x00` 切分，成对取 `(status, path)`：

```python
toks=[t.decode('utf-8') for t in out.split(b'\x00') if t]
entries=[(toks[i],toks[i+1]) for i in range(0,len(toks)-1,2)]
```

### 8.2 纯 API 建出的 commit SHA 与本地 `commit-tree` 复刻不一致

本次远端 commit `271a4013`，本地用相同 tree/parent/author/committer/时间戳/消息复刻出 `951a48e3`，三者（含消息末尾有无换行、1 个还是 2 个换行）全试过仍不匹配。已知这是 GitHub API 建 commit 时的服务端序列化差异，**不影响交付**：

- 远端 `main` 已正确指向新 commit，文件内容经 `/contents/{path}?ref=main` 逐个核对（size + sha 一致）；
- 本地分支用 `git update-ref refs/heads/main <远端sha>` 或直接本地再 `commit` 一次，让工作区变干净即可；
- **不要**为追求 SHA 一致去 `git reset --hard`（会吃掉工作区）。

验证远端内容到位的可靠方式（不依赖 SHA 复刻）：

```bash
curl -s -H "Authorization: token $TOK" \
  "https://api.github.com/repos/$OWNER/$REPO/contents/$ENCODED_PATH?ref=main" \
  | jq -r '.size, .sha'
```
