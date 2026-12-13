# 方法：Legado 三个 JS 环境的变量差异与返回值类型铁律

> 2026-10-28 制作 liz04.com（荔枝短剧）视频书源时源码级定位，全部与站点无关，适用于所有书源。
> 源码依据：WebBook.kt / Rss.kt 的 `analyzeUrl.evalJS(checkJs, res) as StrResponse`、
> AnalyzeUrl.kt 的 `evalJS` bindings 构造、BookSourceExtensions.kt 的 `exploreKinds()`、
> CheckSourceService.kt 的 `doCheckSource`、SourceLoginDialog.kt。

---

## 0. 三类 JS 环境速查表

| 环境 | 可用变量 | 典型场景 |
|---|---|---|
| URL 规则环境（AnalyzeUrl.evalJS） | java baseUrl cookie cache page **key** speakText speakSpeed book source result | searchUrl / exploreUrl 的 @js: |
| 内容规则环境（AnalyzeRule.evalJS） | java baseUrl result src book chapter title source cookie cache<br>**无 key/page** | ruleSearch.bookList ruleToc.chapterList ruleBookInfo.* ruleContent.content |
| 登录面板环境（SourceLoginJsExtensions） | java(被覆盖成 SourceLoginJsExtensions) source result infoMap<br>**无 baseUrl/book** | loginUrl 的函数、loginUi 按钮 action、loginUi 的 js |

---

## 1.  loginCheckJs 必须返回 StrResponse

### 1.1 源码级根因

WebBook.kt / Rss.kt 的所有网络链路都是这个形状：

```kotlin
val res = kotlin.runCatching {
    analyzeUrl.getStrResponseAwait().let {
        if (!checkJs.isNullOrBlank()) {
            analyzeUrl.evalJS(checkJs, it) as StrResponse   // 硬强转
        } else { it }
    }
}
```

`as StrResponse` 是硬强转，loginCheckJs 的返回值不是 StrResponse 就抛 ClassCastException。

### 1.2 报错指纹（极易误判）

```
java.lang.ClassCastException: java.lang.Boolean cannot be cast to
io.legado.app.help.http.StrResponse
```

**特征：搜索失败、check_source 报「网站失效」，但 HTTP 日志显示请求 200 成功、响应体完整。**
这个组合会把人引向「网络问题 / 站点问题」的错误方向，实际是书源自身 loginCheckJs 写错了。

### 1.3 正确写法

```js
(function(){
  try{
    var b='https://example.com';
    try{ var s=String(source.get('host')||''); if(s.length>6) b=s; }catch(e){}
    var ck='';
    try{ ck=String(java.getCookie(b,null)||''); }catch(e2){}
    var logged=(ck&&ck.indexOf('token')>=0);
    if(logged){
      try{
        var hm=java.getHeaderMap();
        var tk=ck.match(/token=([^;]+)/);
        if(hm&&tk&&!hm.get('Authorization')) hm.put('Authorization','Bearer '+tk[1]);
      }catch(e3){}
    }
  }catch(e4){}
  return result;   // 必须原样返回传入的 StrResponse
})()
```

**错误写法（网上教程常见，实际必崩）：**

```js
(function(){ ... return true; })()      // ClassCastException
(function(){ ... return false; })()     // ClassCastException
(function(){ ... return ''; })()        // ClassCastException
```

---

## 2. bookList / chapterList 的 @js: 没有 key / page

### 2.1 报错指纹

```
EcmaError: ReferenceError: "key" 未定义。
```

### 2.2 原因

AnalyzeRule.evalJS 构造 bindings 时**不放 key/page**（那两个只属于 AnalyzeUrl）。
所以列表规则里写 String(key||'') 会直接抛未定义。

### 2.3 铁律与防御写法

**列表规则只能从 result（或 src）解析「URL 规则已经抓到的内容」，不要在 bookList 里再调 java.ajax 自己发请求。**

```js
var raw='';
try{ raw=String(result||''); }catch(e0){}
if(raw.length<10){ try{ raw=String(src||''); }catch(e1){} }
if(raw.length<10) return [];
var o=null;
try{ o=JSON.parse(raw); }catch(e2){}
```

额外好处：避免一次搜索发两次请求，节省 concurrentRate 配额。

---

## 3. exploreUrl 的 @js: 必须返回 JSON 字符串

### 3.1 源码链路

BookSourceExtensions.kt：

```kotlin
val ruleStr = when {
    exploreUrl.startsWith("@js:", true) ->
        aCache.getAsString(exploreKindsKey)?.takeIf { it.isNotBlank() } ?: run {
            runScriptWithContext { evalJS(exploreUrl.substring(4)) { put("infoMap", ...) } }
                .toString().trim()
                .also { aCache.put(exploreKindsKey, it) }
        }
    ...
}
if (ruleStr.isJsonArray()) {
    GSON.fromJsonArray<ExploreKind>(ruleStr).getOrThrow().let { kinds.addAll(it) }
} else {
    ruleStr.split("(&&|\n)+".toRegex()).forEach { kindStr ->
        val kindCfg = kindStr.split("::")
        kinds.add(ExploreKind(kindCfg.first(), kindCfg.getOrNull(1)))
    }
}
```

### 3.2 坑点

返回 JS 对象数组，.toString() 得 [object Object]，isJsonArray() false，
按「标题::地址」文本解析，kinds 为空，CheckSourceService 报「发现规则为空」
（注意与「发现失效」是两种不同分组）。

### 3.3 正确写法

```js
@js:(function(){
  var rows=[];
  function push(t,u,grow){
    rows.push({title:t,url:u,style:(grow?{layout_flexGrow:1}:{layout_flexBasisPercent:1})});
  }
  push('精选·最热', base+'/api/v1/topic/x?tab=hot&page={{page}}&size=24', 1);
  return JSON.stringify(rows);      // 必须 stringify
})()
```

只有标题、url 为空的条目会渲染成不可点击的分组标题，可用来做发现页分区。

### 3.4 附带确认：@js: 里可安全用 {{page}}

AnalyzeUrl.initUrl() 顺序：

```kotlin
fun initUrl() {
    ruleUrl = mUrl
    analyzeJs()          // 先执行 @js / js
    replaceKeyPageJs()   // 再替换 {{page}} / {{key}} / <,page>
    analyzeUrl()         // 最后解析 URL 选项
}
```

所以「动态生成含 {{page}} 的发现 URL」合法，这让发现页跟随线路切换成为可能
（配合 source.get('host')）。

---

## 4. 视频源（bookSourceType=4）优先用 ruleBookInfo.init 模式

### 4.1 问题

视频源让各字段各自 @js: 发一次详情请求、且 tocUrl 返回带 ,{"headers":{...}} 选项的字符串，
链路解析异常（本次表现为 ClassCastException）。

### 4.2 稳妥配方

```json
"ruleBookInfo": {
  "init": "@js:(function(){ ...一次请求... return JSON.stringify({a:书名,b:作者,c:分类,d:字数,e:'',f:简介,g:封面,h:目录URL}); })()",
  "name": "a", "author": "b", "kind": "c", "wordCount": "d",
  "lastChapter": "e", "intro": "f", "coverUrl": "g", "tocUrl": "h"
}
```

- h（tocUrl）是纯 URL，不带 ,{} 选项
- 目录 chapterList 的 @js: 再从 baseUrl（即 tocUrl）自行 java.ajax(url+','+JSON.stringify({headers:{...}}))

红果短剧 / hanime1 / 花都动漫 / 荔枝短剧等成功视频源都是这个形态。

---

## 5. 调试辅助：source.get() 与类型判断

### 5.1 source.get(k) 返回包装对象

Rhino 里 typeof source.get('x') 是 object 而非 string；
未设置的键 String(source.get('x')||'') 得 ''（可正常走默认值）。

铁律：所有 source.get 结果先 String() 再判 length / indexOf。

```js
function base(){
  var b='';
  try{ b=String(source.get('host')); }catch(e){}
  if(b.length<8||b.indexOf('http')!=0) b='https://default.com';
  return b.replace(/\/+$/,'');
}
```

### 5.2 eval_js 环境里无法用 instanceof java.lang.String

r instanceof java.lang.String 抛 TypeError；r.getClass().getName() 也可能因 null 失败。

替代判据：

```js
var r = java.ajax(url);
out.len = String(r).length;         // 能拿到长度约于是字符串
try{ var o=JSON.parse(r); out.ok=true; }catch(e){ out.ok=false; }
```

---

## 6. 排查 Checklist

遇到「搜索/校验失败但 HTTP 200」按此顺序查：

1. 看报错是不是 ClassCastException ... Boolean ... StrResponse
   -> 是 -> loginCheckJs 返回值错了，改 return result
2. 看报错是不是 ReferenceError: "key" 未定义
   -> 是 -> 列表规则里用了 key/page，改从 result 解析
3. 看是不是「发现规则为空」
   -> 是 -> exploreUrl 的 @js: 没 JSON.stringify
4. 看是不是 ScriptException / WrappedException
   -> 是 -> JS 语法或运行错误，用 node --check 逐块验
5. 以上都不是 -> 才考虑网络 / 站点 / UA / 限频

---

## 7. 相关文档

- /topics/legado-js-scope-binding.md — 三环境绑定差异与 infoMap 不可用诊断
- /areas/liz04-book-source.md — 荔枝短剧书源完整案例（含站点接口契约）
- references/方法-legado-E列表条目必须JSON字符串化.md
- references/方法-legadoE登录面板V1动态与发现页点选化.md

---

## 8. 【261028 增补】封面不显示 + 视频不播放 两个通用坑

> liz04.com（荔枝短剧）书源用户实测反馈「封面不显示，视频不播放」后的根因定位。

### 8.1 封面不显示 = `header` 的 `Accept` 被 Glide 复用

**源码链路**：`AnalyzeUrl.getGlideUrl()` → `GlideUrl(url, GlideHeaders(headerMap))`，
而 `headerMap` 来自 `source.getHeaderMap()` —— **书源 `header` 字段会被原样搬到封面/图片请求上**。

**根因**：图床按 `Accept` 分流内容。

| Accept | media.lizdj009.com 返回 |
|---|---|
| `text/html,application/xhtml+xml,...` | ~2KB HTML 页（App 侧 IOException / 加载失败） |
| `image/avif,image/webp,image/apng,image/*,*/*;q=0.8` | ~95KB 正常图片 |

**修法：图床型站点的 `header.Accept` 必须图片优先。**

```json
"header": "{\"User-Agent\":\"...\",\"Accept\":\"image/avif,image/webp,image/apng,image/*,*/*;q=0.8\",\"Accept-Language\":\"zh-CN,zh;q=0.9\"}"
```

实测该 Accept **不影响** HTML / JSON API / m3u8 请求（都正常返回）。

**诊断手法**：`get_http_logs` 看封面请求是 `IOException` 还是 200；
再分别用「书源 header」和「仅 UA」两种请求头 `java.ajax` 同一个封面 URL，比长度
（本次 1967 vs 94888，一眼定位）。

> ★★【261028 复测纠错：Accept 并非本站根因】后续实测发现，media.lizdj009.com 对
> 「image 优先」和「text/html 优先」两种 Accept **返回同一份密文**（无图片魔数）——
> 真正的根因是**图床整站 AES 加密**（浏览器 Worker 解密后才显示），
> 已用 `coverDecodeJs` 解决，详见 `方法-图床AES加密图片解密.md` §八 的
> media.lizdj009.com 样本。**结论：图床型站点 header.Accept 用图片优先仍是正确标配
> （无害），但「封面不显示」必须先做魔数探测再下结论**；1~4ms 的 IOException
> 多为瞬时抖动 + Glide failUrl 进程级拉黑，不代表服务器拒绝。

### 8.2 视频不播放 = `ruleContent.content` 返回值被污染

**视频源（`bookSourceType=4`）的 `content` 返回值就是「播放地址」**：

- 合法：纯 URL 字符串，或带 URL 选项的 JSON
- **非法：任何标题/说明/换行等前后缀文字**

本次错误写法（返回了带标题的两段文本）：

```js
return '📺 ' + ttl + '\n\n' + cu;    // 播放器拿到污染字符串，无法播放
```

正确写法：

```js
return cu;    // 只回纯 URL
```

**判据**：`debug_source` 用 `--URL` 调正文页，看「获取正文内容」那行输出
是不是一个干净的 URL。出现标题、空行、说明文字 = 一定播不了。

### 8.3 防盗链判活（本次站点结论）

| 资源 | 防盗链 |
|---|---|
| `manifest.m3u8` | 无（不校验 Referer/Origin） |
| AES-128 key（`/hls/key/{uuid}?token=JWT`） | 无 |
| `.ts` 分片（S3 预签名） | 无 |

m3u8 为 63 分片 + `#EXT-X-ENDLIST`，ExoPlayer 自动处理 AES-128，**无需本地解密**。
