---
name: 方法-App样式发现页频道切换自动展开子分类与静态HTML榜单
title: App样式发现页：单频道select + 自动展开子分类 + 静态HTML榜单抓取
description: 把发现页做成"选择频道即自动展开该频道详细子分类+榜单"的App原生样式，含真实分类树逆向、静态HTML榜单零反斜杠解析、JSON/HTML双格式bookList兼容。适用追书神器免费版等有原生分类页的站点
---

# App 样式发现页：频道切换 + 自动展开子分类 + 静态榜单（261119 追书神器 v17）

## 一、需求与目标形态

用户要求：发现页改成 App 原生分类样式——**不要维度/分类多个 select**；只选一个频道（男生/女生/出版/阅文/17K），选完自动展示该频道下的**详细子分类**和**榜单**。

目标形态：
```
[频道 ▼ 男生]              ← 唯一 select，切换触发 infoMap + refreshExplore
▌♂ 热门                    ← 分组标题(type:button, layout_wrapBefore:true)
都市 玄幻 历史 军事 ...      ← 子分类项(style:{} 自动折行，点击出书)
▌♂ 题材
玄幻脑洞 都市脑洞 ...
▌🏅 男生榜单
🏆畅销榜 🏆完结榜 ...
```

## 二、逆向真实分类树（不臆造）

分类数据源不是猜的，从脱壳 dex 找到分类 Activity (`CategoryCatDetailListActivity`) 和接口：

- `GET http://b02.zhuishushenqi.com/tag/statics?gender=male&packageName=...`
- 返回 App 原生三级树：
```
firstTags[]:
  firstTagName: 男生/女生/出版
  tagChannel:   male_v2/female_v2/press_v2
  secondTags[]:
    secondTagName: 热门/题材/情节/角色
    tagChannel:    remen_v2/zhuti_v2/qingjie_v2/jiaose_v2
    thirdTags[]:
      name: 都市/玄幻...   alias: dushi_v2   bookCount: 18273   bookCovers:[...]
```
实测：男生130个、女生190个、出版4个三级标签。把 `name+alias` 压成 8KB JSON 内嵌书源 exploreUrl。

## 三、子分类列表接口（关键坑）

- ✅ **正确**：`/category/fuzzy-search?query=&alias={alias}&gender={male|female|press}&start={{page}}&limit=20&product_line=6&platform=2&os=android`
- ❌ **错误**：`/tag/algorec-fuzzy-search?alias=dushi_v2...` 实测对 tag/statics 的 alias 一律返回 "未将对象引用设置到对象的实例"

**经验**：分类树来自 `/tag/statics`，但其 alias 的列表接口是 `/category/fuzzy-search`，不是同族的 algorec 接口。必须实测确认，别按命名推断。

## 四、榜单：服务端静态 HTML（无需 API）

App 榜单没有独立 JSON API，榜单首页 `https://www.zhuishushenqi.com/ranking` 是**服务端静态渲染**：

- 首页 HTML 里直接有所有榜单链接：`/ranking/{32位hex id}?type=male|female|press`，旁边 `<span>畅销榜</span>`
- 实测男6（畅销/完结/热搜/飙升/新书/必读）、女6、出版4（飙升/VIP/热搜/经典）
- 榜单详情页同样静态渲染 100 本书：
```html
<a href="/book/56fdfeba..." class="book">
  <img src="//statics..." class="cover"/>
  <div class="right"><h4 class="name"><span>书名</span></h4>
  <p class="author"><span>作者</span></p> ...</div>
</a>
```
⇒ Legado 发现页直接把榜单 HTML URL 当一个 url 项，bookList 里解析 HTML 即可，无需找 API。

## 五、发现页规则写法

### exploreUrl（只一个 select）
```javascript
@js:
(function(){
var CATS={/*内嵌分类树*/}, RANKS={male:[...],female:[...],press:[...]};
var im=infoMap||{}, g=String(im['频道']||'男生');
var Q=String.fromCharCode(34);
function act(v){ return '(function(){java.put('+Q+'频道'+Q+','+Q+v+Q+');java.refreshExplore();})()'; }
var out=[];
out.push({title:'频道',type:'select',chars:['男生','女生','出版','阅文好书','17K好书'],default:g,action:chans.map(act)});
// 选频道后自动平铺子分类
var secs=CATS[g]||{}, order=['热门','题材','情节','角色'];
for(var oi=0;oi<order.length;oi++){
  var sec=order[oi], tags=secs[sec]; if(!tags) continue;
  out.push({title:'▌♂ '+sec,type:'button',url:'',style:{layout_wrapBefore:true}});
  for(var t=0;t<tags.length;t++) out.push({title:tags[t][0],url:listUrl(tags[t][1])});
}
// 榜单区
for(var r=0;r<RANKS[gender].length;r++)
  out.push({title:'🏆'+RANKS[gender][r][0],url:'https://.../ranking/'+RANKS[gender][r][1]+'?type='+gender});
return JSON.stringify(out);
})()
```
要点：
- select 的 `action` 数组与 chars 一一对应（每项是切换该值的 JS）；写 infoMap 后必须 `java.refreshExplore()` 才会重新求值 + 重绘；
- infoMap 是书源级持久 Map，键名中文可用（`im['频道']`）；
- 分组标题用 `type:'button',url:''` + `style:{layout_wrapBefore:true}` 独占整行；分类项 `style:{}` 交给 Legado 自动折行（**不要手算 basis/grow**，emoji/中英混排会翻车，见新特性记忆）；
- 榜单 id 从 App 榜单首页 HTML 提取（32位hex）。

### ruleExplore.bookList（JSON + HTML 双格式兼容）
同一个发现源里既有 JSON（分类）又有 HTML（榜单），bookList @js 里按响应形态分支：

```javascript
var s=String(result||''), Q=String.fromCharCode(34);
// 静态HTML榜单：零反斜杠解析
function seg(str,a,b){var i=str.indexOf(a);if(i<0)return '';i+=a.length;var j=b?str.indexOf(b,i):str.length;return str.slice(i,j);}
function trim(x){var a=String(x||''),st=0,en=a.length;while(st<en&&a.charCodeAt(st)<=32)st++;while(en>st&&a.charCodeAt(en-1)<=32)en--;return a.slice(st,en);}
if(s.indexOf('class='+Q+'book'+Q)>=0){
  var parts=s.split('<a ');
  for(var p=0;p<parts.length;p++){
    var blk=parts[p]; if(blk.indexOf('class='+Q+'book'+Q)<0)continue;
    var href=seg(blk,'href='+Q+'/book/',Q); if(href.length<20)continue;
    var nm=trim(seg(seg(blk,'class='+Q+'name'+Q,'</h4>'),'<span>','</span>'));
    var au=trim(seg(seg(blk,'class='+Q+'author'+Q,'</p>'),'<span>','</span>'));
    var cv=seg(blk,'src='+Q,Q); if(cv.indexOf('//')===0)cv='https:'+cv;
    out.push(JSON.stringify({name:nm,author:au,bookUrl:'https://.../book/'+href,coverUrl:cv}));
  }
  return ZS_LIST(out);
}
// JSON 分类
var j=JSON.parse(s); var arr=j.books||...; /* 逐项构造 bookUrl/coverUrl */
```

**零反斜杠铁律**：HTML 正则 `<a href="\/book\/...">[\s\S]*?` 里的 `\/` `\s` 在书源 JSON 双重转义后会损坏。一律用 `indexOf`+`slice`+`charCodeAt` 实现，`trim` 不能用 `/\s/g`。真机验证：此解析法从榜单页正确提取 100 本书（书名/作者/封面/URL 全对）。

## 六、验证清单

1. 分类树接口：确认 `firstTags[].secondTags[].thirdTags[]` 结构与数量；
2. alias 列表：拿一个 alias 实测 `/category/fuzzy-search` 返回 books>0；
3. 榜单首页：确认 `/ranking` 静态 HTML 有 `/ranking/{id}?type=` 链接，提取 id+名称；
4. 榜单详情：确认 `class="book"` 锚点数量=100，字段齐全；
5. 真机 eval_js：发现控件 = 1 select + N 分组 + 子分类 + 榜单；bookList JSON 分支出书、HTML 分支出书；
6. 回归：搜索/详情/正文不受发现页改造影响（debug_source 全链路）。

## 七、已知限制

- 榜单页是站点 H5，若站点改成 JS 动态渲染则本方法失效，需改回找 JSON API；
- 分类树内嵌书源会增大体积（8KB），大书源必须走 LAN 服务落库，勿用 MCP save_source 传全文（会截断）。


## ★补充坑：多分支 bookList 的字段名必须对齐字段规则 JSONPath（v18d 实锤）

现象：`debug_source` 榜单页显示「列表大小:100」但「获取书名」为空、书籍总数 0；而分类/JSON 频道正常。

根因：`ruleExplore.name` 读 `$.title`，但 HTML 分支 `out.push(JSON.stringify({name:nm,...}))` **只写了 name 没写 title**；JSON 分支的书本对象原生带 title 所以正常。⇒ 同一规则多分支产出对象时，**每个分支的键名都必须完全对齐字段规则的 JSONPath**，否则某分支静默返回空（列表大小对但字段全空是高特征信号）。

正解：HTML 分支改为 `{title:nm,name:nm,author:au,bookUrl:...,coverUrl:...}`（title 为主、name 兼容）。

验证手法：debug 出现「列表大小N但书名空」⇒ 用 eval_js 手工执行 bookList 规则，打印返回对象的键名，逐个对照 ruleExplore 的 `$.xxx`；别怀疑网络/选择器。


## ★补充：频道内嵌推荐板块（阅文/17K）的正确取法（v18e 实锤）

现象：阅文"优选/上架"、17K"主编力推"等板块列表为空，用 fuzzy-search 传板块 alias 报 `ALIAS INVALID`。

根因：这些推荐板块**不是 fuzzy-search 的分类 alias**，而是 `/category/page` 响应 `data[]` 里内嵌的板块 `{alias,title,books[]}`。

正解：
1. 抓包确认频道 node（阅文 `69db32a44adb4714a608307b087d438d`、17K `fc1c2746798d4cae8a811ac4999ef82d`）与真实板块 alias（阅文 ywzrb-mf/yxbk-mf/sjxsqxk-mf/zscnxh-mf；17K mfb17ks-17kjphs/zbljhs/xssjqxk/hsywdj）。
2. 发现项 URL 指向 `/category/page?node=...&tabType=...&page={{page}}&zsalias={板块alias}`。
3. **发现规则 bookList 的 `baseUrl` 就是当前发现项完整 URL**（临时探测源实锤），从中抠 `zsalias`，再从 `result.data[]` 按 alias 精确取 `books`。
4. 固定板块（优选/上架/主编力推/新书上架）只在 page1 有数据；"猜你喜欢/好书一网打尽"每页都有可翻页——不写死页码上限，跟随 {{page}}。

验证：6 个板块 debug 全绿（书名/作者/封面/详情/目录/正文）。


## ★补充：select 切换后自动刷新不滞后（rrssk 范式，v18f 实锤）

现象：select 切频道后偶发不刷新/显示旧频道。

根因：`java.refreshExplore()` 只清 kinds 两级缓存（ACache+内存），但 **live InfoMap 是进程级缓存**，重绘时 infoMap 的选中值可能仍是旧的；且 `java.put()` 写入的 java 缓存根本不被 exploreUrl 读取（exploreUrl 只读 infoMap）。

正解（rrssk 范式两步闭环）：
1. **select action**（evalButtonClick 带 java/infoMap/source 绑定，点击先 infoMap[title]=char 再跑 action）：
   ```
   source.getVariable()读JSON → d.zs_channel=选中值 → source.putVariable → infoMap['频道']=选中值 → java.refreshExplore()
   ```
   用直接字符串表达式，不用 IIFE 包；source.putVariable 持久化真值，java.refreshExplore 清 kinds 缓存。
2. **exploreUrl 求值开头**：从 source 变量读持久化值同步回 infoMap：
   ```
   saved=JSON.parse(source.getVariable()).zs_channel
   g=infoMap['频道']||saved||默认
   infoMap['频道']=g
   ```
   这样即使 live infoMap 滞后/被清空，也能从持久化值重建正确频道。

验证手法：执行切频道 action → 清空 infoMap 模拟 live 缓存丢失 → 重新 eval exploreUrl，看能否从 source 持久化值重建出对应频道内容；5 频道往返多次无串扰。


## ★★补充：select action 环境无 source 绑定（v18g 实锤，最易被 eval_js 掩盖）

现象：按 rrssk 范式写了 `source.putVariable`，真机 select 切换仍不刷新，static 门禁和 eval_js 全绿。

根因：**按钮 action 环境只有 `java`/`infoMap`，没有 `source` 绑定**（ExploreAdapter.evalButtonClick 只 put java/infoMap）。action 里 `source.putVariable` 抛 ReferenceError 被 try/catch 吞掉 → 整个 action 静默失败。eval_js 环境有 source，所以用它验证会「通过」，恰恰掩盖这个坑。

正解：
- action 里**绝不能出现 source**；用 `java.put('频道',v)`（java.put/get 与 source.put/get 是同一键空间，crossRead=true）+ `infoMap['频道']=v` + `java.refreshExplore()`。
- exploreUrl 求值开头读持久化真值用 `java.get('频道')`（不用 source.getVariable）。

决定性验证（不能用 eval_js 全量环境替代）：
```js
var makeAction=new Function('java','infoMap','source','return ('+action+');');
var evilSource={getVariable:function(){throw Error('SOURCE_USED');},putVariable:function(){throw Error('SOURCE_USED');}};
makeAction(java,{},evilSource);  // 若action引用source必炸
```

★三次同类作用域坑汇总：①jsLib 函数内 java.ajax 是 object（ajax 必须内联规则@js）②jsLib 共享 scope 无 book/source/result（显式传参或规则内写）③**action 无 source（只用 java/infoMap）**。落库前按环境清单核绑定。


## ★★★★select切换不刷新的终极真因：action 环境的 java 是假绑定（v18h，读源码+探针实锤）

现象：select 下拉值变了，但下面分类/榜单还是旧频道；LT/E 两版都不行。前 4 次修复（java.put、source.putVariable、IIFE包装）全失败。

源码链（legadoteam/legado 与 legado-E 相同）：
- `ExploreAdapter.evalButtonClick` = `source.evalJS(jsStr){ put("java", java); put("infoMap", infoMap) }` —— 只注入 java/infoMap，无 source。
- select `onItemSelected` 先 `infoMap[title]=chars[position]`，再调 action。
- `refreshExplore()` → `clearExploreKindsCache()`（aCache文件+内存map双清）→ `exploreKinds()` 重求值 → 重绘。机制本身没问题。

★决定性真机探针（临时源实测）：
- action 里直接 `java.put(k,v)` → `TypeError: put 不是函数，它是 object`（evalButtonClick 注入的 java 与规则@js 全量环境的 java 不是同一对象！put/get 在该环境是 object 属性不是 function）。
- action 里调用 **jsLib 函数**，函数内 `this.source.putVariable(...)` → 成功（source.evalJS 把 source 作为 this 注入，jsLib 函数的 this.source 可用）——这就是 rrssk SET/GET 长期有效的机制。

正解（rrssk 1:1 范式）：
1. jsLib 定义 `function ZS_GET(k){...this.source.getVariable...}` / `function ZS_SET(k,v){...this.source.putVariable...}`（用 `const {source}=this` 或 `this.source`）。
2. select action = `ZS_SET('zs_channel', infoMap['频道']); java.refreshExplore();`（java.refreshExplore 走 callback→reUiView，这个是有效的）。
3. exploreUrl 开头 `saved=ZS_GET('zs_channel'); g=infoMap['频道']||saved||默认; infoMap['频道']=g`。

★★验证铁律：必须用**真实绑定** `source.evalJS(actionStr, {java: java, infoMap: im})` 执行 action，绝不能用裸 `eval(actionStr)` —— eval_js 全量环境会掩盖 java 假绑定坑。4 次失败都因为用裸 eval/eval_js 自证"通过"。

★同类作用域坑累计 4 次：①jsLib 内 java.ajax 不可用②jsLib 内 book/source 不可用③action 无直接 source 绑定④**action 的 java 是假绑定（put/get 不可调），持久化必走 jsLib 的 this.source**。


## ★★★★★终极真凶：select 的 action 必须是单个字符串，不是数组（v18j，6版血泪）

现象：下拉值变了，但列表完全不变；改 action 内容（java.put/ZS_SET/this.source/极简refresh）6 版全无效。

真因：**从没检查过 action 字段的数据类型**。源码 `ExploreKind.kt`：
```kotlin
data class ExploreKind(
    val title: String = "", val url: String? = null, val type: String = "url",
    val action: String? = null,          // ★单个字符串！
    val chars: Array<String?>? = null,   // chars 才是数组
    val default: String? = null, ...
)
```
而书源一直写 `action: ca`（ca 是 5 个 action 的数组）→ GSON 把 BEGIN_ARRAY 解析到 `String?` 抛错 → select 的 action 整个丢失 → 点击只有框架自动写 `infoMap[title]=chars[pos]`（下拉值变），却没有任何 action 可执行（列表不刷新）。rrssk 同款是单字符串 `"action":"SET(...); java.refreshExplore()"`。

正解：
```js
// 不要 act(v) 数组！
var chanAction='java.refreshExplore();';  // 框架已自动写 infoMap['频道']，action无需写值
out.push({title:'频道',type:'select',chars:chans,default:g,action:chanAction});
```

★★方法论铁律（6版教训）：**照抄成熟范式必须逐字段对照源码 data class 的类型**，action/chars/url/type/default 每个字段类型都要核。排查"控件显示对但行为不触发"时，第一优先 = dump 控件对象的字段类型并对照 data class（本例 `typeof action` 应是 string 却是 object/array），而不是反复猜执行环境/绑定/缓存。前面 6 版全在改 action 的内容，殊不知 action 字段从一开始就没被解析成功。
