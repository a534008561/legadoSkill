# 方法：字体反爬类「纯 JSON 接口站」书源制作方法论

> 沉淀：2026-12-02　｜　实战：aaawz.cc（📂三爱小说 v7）
> 关联：[方法-字体反爬三代方案演进](方法-字体反爬三代方案演进.md)（离线字形位图建表算法）、[方法-加密解密](方法-加密解密.md)、[方法-登录检查JS](方法-登录检查JS.md)

---

## 〇、这套方法论解决什么问题

一类站点有三个共同特征：

1. **纯 SPA**：首页只有 `<div id="app">`，没有 SSR，所有内容走 JSON 接口；
2. **响应不是明文**：body 是 `N4Ig...`/`NobwR...` 这类 base64 文本，或者带 `?format=g2` 之类的“通道参数”才给明文；
3. **文字是汉字但读不通**：字体反爬（woff2 每次请求换一份）。

命中任意 2 条，就按下面的流水线走；只命中 1 条按对应章节局部处理。

---

## 一、阶段 1：拆解站点 → 接口清单

### 1.1 先看“壳”，拿路由

```bash
curl -s https://站点/ | grep -o 'src="[^"]*\.js[^"]*"'
# Vue/React 站点通常在首页内联路由：path: '/book/:bookId/:siteId'
```

得到页面 URL 形态后，**不要直接抓 HTML 找内容**（SPA 是空的），转去找 XHR。

### 1.2 用 App 的 HTTP 日志抓“真请求”

比 curl 靠谱：UA、Cookie、header 与应用完全一致。

```
MCP: set_http_log_recording(true) → 在 App 里点搜索/开书 → get_http_logs
```

记录每条的：**method / path / body / 关键 header / 响应头 / 响应体前 120 字**。

### 1.3 接口盘点表（必须填满再动手写规则）

| 用途 | method | path | 必填参数 | 响应形态 | 分页 |
|---|---|---|---|---|---|
| 搜索 | POST | `/api-search` | keyword,page,size | LZ 密文 | 有 |
| 详情 | GET | `/api-info-{tid}-{sid}` | - | LZ 密文 | - |
| 目录 | GET | `/api-chapterlist-{tid}-{sid}?format=g2` | g2 | 明文 JSON + font | 单页全量 |
| 正文 | GET | `/api-chapter-{tid}-{sid}-{cid}?format=g2` | g2 | 明文 JSON + font | 单章 |

> 目录/正文的 `{sid}` 常是“源站 ID”，`{tid}` 是书 ID；两者都可能在列表响应里给出，写规则时**优先从响应字段取，其次从 URL 正则取**。

### 1.4 通道参数探测（本类站的关键）

同一路径对比：

```
/api-chapterlist-123-1            → 200，148B，头 x-content-guard: chapter-list-expired，body 是密文
/api-chapterlist-123-1?format=g2  → 200，180KB，明文 JSON
```

**结论**：不带通道参数不是“老接口还能用”，而是**故意返回占位包**。这解释了为什么“新加的书好用、书架旧书目录加载失败”——旧书的 `tocUrl` 还是老链接。

---

## 二、阶段 2：识别响应编码（编码矩阵）

| 现象 | 判定 | 处理 |
|---|---|---|
| 首字符 `{` / `[` | 明文 JSON | 直接 `JSON.parse` |
| `N4Ig` / `NobwR` 开头 | **LZ-String 压缩后 base64**（不是 brotli、不是 gzip） | jsLib `decompressFromBase64()` |
| `H4sI` 开头 | gzip+base64 | base64 → gzip |
| base64 解码后长度 <300 且能解出 `error`/`expired` | 占位包 | 补通道参数重取 |
| 正文是汉字但语义乱 | 字体反爬 | 见阶段 3 |
| Content-Encoding: br | 标准 brotli | Legado 自带解压 |

**识别小技巧**：
- `JSON.parse` 报 `Unexpected token: N` ⇒ 十有八九是 LZ-String；
- 拿 `zlib`/`brotli` 去解 LZ 串一定失败，别浪费时间；
- 判断“是不是占位包”：看自定义响应头（如 `x-content-guard`）、`content-length` 极小、或解出来只有 `{"code":-1,...}`。

---

## 三、阶段 3：字体反爬拆解

### 3.1 四种形态（先分类再动手）

| 形态 | 特征 | 解法 |
|---|---|---|
| A 图标字体 PUA | 只替换数字/标点，码位 U+E000–F8FF | 固定 PUA→数字表，硬编码 |
| B 会话置换 | 固定 Cookie 后整表不变 | 离线建全量表 + 外置托管 |
| **C 每请求换字体 + gid 序稳定** | 每次请求 woff2 不同，但“gid→真字”不变 | **运行时只解 cmap，套静态 gid 表**（本篇） |
| D 每请求连字形顺序都换 | gid→真字也变 | 只能现场比对字形（重），或放弃 |

**判断 C 还是 D 的决定性实验**（务必做，否则方案选错）：

```
① 连续请求两次目录，拿两份 font.url（不同 ⇒ 换字体）
② 各自解析 cmap 得 假码位→gid，再套同一张 gid→真字 表
③ 用各自的 map 还原同一段标题 / 各自首章标题
   两份都能还原成通顺中文 ⇒ C（静态 gid 表可复用）
   任一份还原乱 ⇒ D
```

aaawz 实测：两份 map 的**键完全不同、值也不同**，但各自还原都正确 ⇒ 只换 cmap，gid 序稳定 ⇒ C。

### 3.2 woff2 只解 cmap（省 95% 工作量）

woff2 = 48B 头 + table directory + **一个 brotli 流**（所有表按 table 目录顺序拼接）。

```
目录里按 tag 累加长度 → 得到 cmap 的 offset/length
→ brotli 只解压到 offset+length（输出 buffer 给小值，靠 meta-block 边界提前 break）
→ cmap format 4 → {假码位: gid}
```

aaawz 实测：解压总表 1.67MB，但 cmap 在 506~38058，只解 38KB。

### 3.3 gid→真字 从哪来

1. **站点自带静态表**（最优）：离线把混淆字体字形与参考字体比对，导出 `gid→char` 的紧凑表（uint16 数组 base64），放进 jsLib；
2. 字体 `post` 表带 `uniXXXX` 字形名（部分站）；
3. 现场字形比对（对应形态 D，Rhino 里做不动，别硬上）。

离线建表算法见 [方法-字体反爬三代方案演进](方法-字体反爬三代方案演进.md) 第四节（包围盒裁剪 + 36×36 + 高斯模糊 + 双参考字体 + margin 筛低置信）。

---

## 四、阶段 4：规则架构（职责分层，别混）

| 位置 | 只放什么 | 绝对不要放 |
|---|---|---|
| `header` | 固定 origin/referer/Accept | 业务逻辑 |
| `searchUrl` | **标准 JSON** 的 options | 单引号包 body（会报“链接参数 JSON 格式不规范”） |
| `ruleSearch` | 字段映射、`<em>` 清理 | 网络请求 |
| `ruleBookInfo` | 字段映射 + `tocUrl`（带通道参数） | 解密 |
| `ruleToc` | 解析/容错/自愈 + 调 jsLib 还原 | 百万次循环 |
| `ruleContent` | 解密 + 还原 + 兜底 | 抛异常 |
| `loginCheckJs` | 统一响应预处理（加密/压缩通道） | 依赖规则变量 |
| `jsLib` | **纯函数**：解压、cmap 解析、映射还原、字节构建 | `java.*` / `source.*` 调用 |

> 铁律：**jsLib 里不要调 java**。实测 `typeof java !== 'undefined'` 成立，但 `java.strToBytes()` 在 jsLib 作用域里调用会抛错；I/O 一律放规则层，jsLib 只提供 `aaawzBuildMapFromBytes(bytes)` 这种纯函数。

### 4.1 目录规则骨架（可复制）

```js
@js:
(function(){
  var base = String(typeof baseUrl!=='undefined' && baseUrl ? baseUrl : '');
  var host = base.replace(/^(https?:\/\/[^\/]+).*$/, '$1');
  var json = null;
  try { json = JSON.parse(String(result)); } catch (e) {}
  if (!json || !json.chapters) {                 // 旧链接 / 占位包 / 密文
    var u = base;
    if (u.indexOf('format=g2') < 0) u += (u.indexOf('?')<0?'?':'&') + 'format=g2';
    try { json = JSON.parse(String(java.ajax(u))); } catch (e) {}
  }
  if (!json || !json.chapters) return [];        // ★绝不抛异常
  var chapters = json.chapters || [];
  var m = base.match(/api-(?:chapterlist|info)-(\d+)-(\d+)/);
  var tid = m ? m[1] : String(json.tid||''), sid = m ? m[2] : String(json.siteid||'');
  var map = null;
  try {
    if (json.font && json.font.url) {
      var fu = String(json.font.url);
      if (fu.indexOf('http') !== 0) fu = host + fu;
      var latin = String(java.ajax(fu + ',{"charset":"ISO-8859-1"}'));
      if (latin && latin.length > 100) {
        try { map = aaawzBuildMapFromBytes(new Uint8Array(java.strToBytes(latin,'windows-1252'))); } catch(e0){}
        if (!map) map = aaawzBuildMapFromLatin(latin);   // 兜底
      }
    }
  } catch (e) { map = null; }
  try { source.setVariable('{}'); } catch (e) {}       // 别把大表写进变量
  var out = [];
  for (var i=0;i<chapters.length;i++){
    var ch = chapters[i]||{}, t = String(ch.title||ch.name||'');
    if (map) { try { t = aaawzRestore(t, map); } catch(e){} }
    out.push({ title: t, url: host+'/api-chapter-'+tid+'-'+sid+'-'+(ch.cid||ch.id)+'?format=g2' });
  }
  return out;
})()
```

### 4.2 正文规则骨架

与目录同构：`JSON.parse → 失败补通道参数重取 → LZ/字体解码 → 还原`，不同点：
- `aaawzDecodeContent(content)`（base64+LZString uint16）在前，字体还原在后；
- 全部 `try/catch`，失败返回中文提示而不是 `[ERR]`；
- 不要用 `nextContentUrl` 除非站点真分页（这类站基本都是单章全量）。

### 4.3 loginCheckJs 加固骨架

```js
let url = String(result.url()), body = String(result.body())
try {
  if (url.indexOf('format=g2') >= 0) {
    Packages.io.legado.app.help.http.StrResponse(url, body)
  } else if (url.indexOf('-chapter-') >= 0) {
    let data = java.base64DecodeToByteArray(body)
    let x = java.createSymmetricCrypto('AES/CBC/PKCS7Padding', java.strToBytes('KEY'), data.slice(0,16))
    Packages.io.legado.app.help.http.StrResponse(url, decompressFromBase64(x.decryptStr(data.slice(16))))
  } else {
    Packages.io.legado.app.help.http.StrResponse(url, decompressFromBase64(body.replace(/\s/g,'')))
  }
} catch (e) {
  Packages.io.legado.app.help.http.StrResponse(url, body)   // 解不开退回原文
}
```

---

## 五、阶段 5：性能工程（这类站最容易踩）

| 写法 | 耗时（1MB 字体串） |
|---|---|
| JS 逐字符 `charCodeAt` + 映射表 | **6.6 s** |
| `java.strToBytes(latin,'ISO-8859-1')` | 4 ms，但**字节被破坏** |
| `java.strToBytes(latin,'windows-1252')` | 4 ms，md5 与原 woff2 完全一致 ✅ |
| Java byte[] → `new Uint8Array()` | 1.8 s（可接受） |
| woff2 → cmap（38KB 输出） | 3.2 s（Rhino 里 brotli 的固定成本） |

要点：
1. 字体必须用 `java.ajax(url + ',{"charset":"ISO-8859-1"}')` 取（1 字符 = 1 字节）；
2. 转回字节必须 `windows-1252`：站点按 CP1252 解 0x80–0x9F，用 ISO-8859-1 转回会变 `?`；
3. **映射表不要进 `source` 变量**：字体每次换、缓存永不命中，只会把变量撑大；
4. 需要的中间结果尽量一次算完，别在 1663 章循环里重复解析。

实测：目录 13s → 7s，正文 11s → 7.7s。

---

## 六、阶段 6：容错与自愈（“目录加载失败”的根治）

失败模式 → 对策：

| 失败模式 | 表现 | 对策 |
|---|---|---|
| 旧 tocUrl 无通道参数 | 148B 密文 / `x-content-guard` | 解析失败 → 补参数重取 |
| 响应被加密但 loginCheckJs 没匹配 | 乱码 body | loginCheckJs 加 try/catch + 分支兜底 |
| 字体 404 / cmap 解析异常 | 规则抛错 → 整页失败 | 字体部分单独 try/catch，失败只降级不报错 |
| 某章 VIP/下架 | content 为空 | 返回中文提示，保留可读性 |
| 变量里堆了几十份映射 | 越来越慢 | `setVariable('{}')` 清理 |

**降级顺序**：真字标题 → 未还原标题 → `第N章`（三档都比“目录加载失败”好）。

---

## 七、阶段 7：体检清单（check_source 通过 ≠ 能用）

1. `check_source`：只覆盖搜索/详情，**不代表目录/正文可用**；
2. `debug_source` 全链路：看目录条数、首章标题、正文首段、各阶段耗时；
3. `get_http_logs`：确认响应头（`x-content-guard`）、content-type、body 前 100 字；
4. **临时源对照实验**：复制源改 `bookSourceUrl=原址/oldtest` + 旧 `tocUrl`，实测旧书兼容，测完 `delete_sources`；
5. 大书压测（1000+ 章）看是否超时；
6. 抽查中段/VIP 章正文；
7. **真机复验**（沙盒 ≠ App 网络栈）；
8. 覆盖安装：同 `bookSourceUrl` 覆盖后，确认 `enabled`、分组、`enabledExplore` 没被重置。

---

## 八、aaawz 字段级拆解（可当模板）

```
header          : origin/referer/Accept/accept-language（用 source.key 拼）
searchUrl       : /api-search,{"method":"POST","body":"keyword={{key}}&page={{page}}&size=10"}
ruleSearch      : bookList=data.books
                  name=articlename##<\/?em>   author=author##<\/?em>
                  bookUrl=/api-info-{{$.tid}}-{{$.siteid}}
                  coverUrl=tid@js:'/bookimg/'+sid+'/'+result%100+'/'+result+'.jpg'
                  kind=null   lastChapter=lastchapter&&lastupdate##\n##·
ruleBookInfo    : name=articlename  author=author  intro=intro
                  kind=@js:fullflag=='1'?'完结':'连载' + '·'+chapters+'章'
                  wordCount=@js:(size/3/10000)+'万字'
                  tocUrl=/api-chapterlist-{{$.tid}}-{{$.siteid}}?format=g2
ruleToc         : chapterList=@js:（容错+自愈+字体还原，见 4.1）
ruleContent     : content=@js:（LZ 解压+字体还原+兜底，见 4.2）
loginCheckJs    : g2 直通 / 章节 AES→LZ / 其他 LZ，全 try/catch
jsLib           : brotli+woff2+cmap+LZString+gidReal 表 + BuildMapFromBytes/Restore/DecodeContent
bookUrlPattern  : https?://[^/]*aaawz\.cc/api-info-\d+-\d+
```

---

## 九、反模式清单

1. 拿 brotli/zlib 去解 `N4Ig` 串（那是 LZ-String）；
2. 目录/正文规则裸 `JSON.parse`，一失败整页报错；
3. 把 60KB 映射表塞进 `source` 变量；
4. 在 jsLib 里调 `java.*`；
5. 用 ISO-8859-1 把字体串转回字节（字节坏掉，解压失败）；
6. 只测新加的书，不测书架旧书（旧 URL 是最常见故障）；
7. 以为 `check_source` 通过就万事大吉；
8. 写死页码上限（站点加书就断）；
9. 在 1663 章的循环里重复下载/解析同一字体；
10. 用 `:contains()` / `:first-child` 这类不兼容写法；
11. 把“占位包”当正常空数据，直接返回空目录；
12. 不记录版本与根因，下次改版又从零查。

---

## 十、新站接入 30 分钟路径

1. 首页找 JS/路由 → 定位 4 个接口（5 min）
2. curl/HTTP 日志各打一发，填接口表（5 min）
3. 对比带/不带通道参数 → 确认占位包机制（2 min）
4. 字体：连取两份字体做“C/D 判定实验”（5 min）
5. 套 4.1/4.2/4.3 骨架，改 host/字段（8 min）
6. check_source + debug_source + 旧 URL 临时源（10 min）
7. 写交付说明与沉淀（5 min）
