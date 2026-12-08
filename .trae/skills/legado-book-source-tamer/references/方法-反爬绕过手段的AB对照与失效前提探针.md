# 方法：反爬「绕过手段」必须做 A/B 交替对照，并为旧结论补上失效前提探针

> 沉淀日期：2026-12-08　｜　来源：dichtienghoa.net（越南·Dịch Tiếng Hoa 书源 v11 修复）
> 关联：[方法-dnsIp绕过CF的TLS指纹拦截](方法-dnsIp绕过CF的TLS指纹拦截.md)（本文推翻了它的结论）、
> [方法-CF盾双版本行为差异与书源运行时自适应](方法-CF盾双版本行为差异与书源运行时自适应.md)

---

## 一、事故复盘：一个「曾经正确」的结论如何演变成全线故障

时间线：

| 时间 | 事件 |
|---|---|
| 261203 | 站点 CF 按 TLS 指纹拦 OkHttp。实测「裸请求 6/6 被拦、加 dnsIp 6/6 通过」 |
| 261203~261204 | 把这个结论铺到 **全部 7 条链路**：searchUrl / exploreUrl / 详情 init / 目录 / 正文 / 登录 / 列表自愈 |
| 261208 | 站点 CF 判据变化（不再校验 TLS 指纹，改为请求头/会话） |
| 261208 | 结果：**加 dnsIp 的请求 8/8 被拦，裸请求 10/10 通过**。整个源全线故障 |

故障表现是「发散」的，这正是最危险的地方：

| 用户看到的现象 | 实际原因 |
|---|---|
| LT 版搜索列表全空 | bookList 自愈分支用 dnsIp 重放，把本来能成功的请求改成了挑战页 |
| E 版部分书名是越南文 | `ajaxAll` 补中文名分支恰好没带 dnsIp → 成功；主列表带 dnsIp → 失败 |
| E 版详情「本站该书暂无章节」 | 详情 init 带 dnsIp 被拦 → `det` 为空 → 章数按 `Number(x)||0` 变成 0 → **谎报站点 0 章** |
| 目录「有显示但详情说没章节」 | 目录走了本地缓存，正文走了 `__NUXT_DATA__` 兜底 → 只有详情这一条路真的断了 |

**四个现象、一个根因。** 如果只看现象去分别修，会修出四套互相冲突的逻辑。

---

## 二、核心方法论：A/B 交替对照（不是单侧验证）

### 2.1 为什么单侧验证一定不够

```
只测「加 dnsIp」→ 通过 → 结论「dnsIp 有用」   ← 261203 就是这么得出错误结论的
```

单侧验证只能证明「它不阻碍成功」，**不能证明「它是成功的必要条件」**，
更不能发现「它其实是失败的原因」。

必须交替测：

```js
function run(tag, opt){
  var b = String(java.ajax(URL + (opt?(','+JSON.stringify(opt)):'')), 25000) || '';
  return tag + ' → ' + (b.charAt(0)==='{' ? 'JSON'
        : (b.indexOf('Just a moment')>=0 ? 'CF挑战页' : 'OTHER'));
}
// 交替，至少 4 轮，排除偶发
for(var i=0;i<4;i++){
  run('A 不加', null);
  run('B 加dnsIp', {dnsIp:'1.2.3.4,5.6.7.8', headers:{'Accept':'application/json'}});
}
```

实测输出（261208，dichtienghoa.net）：

```
A 不加     → JSON
B 加dnsIp  → CF挑战页
A 不加     → JSON
B 加dnsIp  → CF挑战页
A 不加     → JSON
B 加dnsIp  → CF挑战页
A 不加     → JSON
B 加dnsIp  → CF挑战页
```

**8/8 vs 8/8，完全一致 ⇒ 确定因果，不是偶发。**

### 2.2 对照矩阵要覆盖全部接口，不能只测一个

只测搜索会漏掉「详情被拦、目录被缓存掩盖」这种组合故障：

| 接口 | 不加 | 加 dnsIp |
|---|---|---|
| `/api/models/story/{id}` 详情 | ✅ | ❌ |
| `/api/models/chapter?storyId=` 目录 | ✅ | ❌ |
| `/api/models/chapter/{cid}` 正文 | ✅ | ❌ |
| `/api/models/category` 分类 | ✅ | ❌ |
| `/api/models/story?q=` 搜索 | ✅ | ❌ |
| `/api/models/story?sort=` 发现 | ✅ | ❌ |
| `/` 首页 HTML | ✅ 375KB | ❌ |

**7/7 全绿 vs 7/7 全红** —— 一条链路都不能少测，否则可能修好了搜索、漏掉了详情。

### 2.3 还要单独测「UA 这一层」

同一 URL 只换 UA（不加 dnsIp）：

```
mobileUA  (Android Chrome) → JSON   ✅
desktopUA (Windows Chrome) → CF     ❌
noUA                        → CF     ❌
curlUA                      → CF     ❌
mobileUA 再测               → JSON   ✅
```

⇒ 当前站点：**移动 UA 是硬门槛，TLS 指纹已不校验**。
旧文「UA 对齐无效」的结论是「TLS 指纹 + UA」两层叠在一起时得出的；现在只剩 UA 一层，UA 就成了决定性的。

---

## 三、给旧结论补「失效前提探针」

### 3.1 沉淀经验时必须写清三件事

1. **适用前提**（例：CF 按 TLS 指纹拦 OkHttp）
2. **如何验证前提仍成立**（例：上面那个 `run()` 交替对照）
3. **前提失效时的表现与回退方案**（例：删掉 dnsIp，凭证头交给 source.header）

只写第 1 条，就是这次事故的根源：结论被当成无条件真理，越铺越广。

### 3.2 标准探针模板（可直接抄）

```js
/* ===== 反爬手段有效性探针：先跑这个，再决定要不要用某手段 =====
   返回 'USE'   = 裸请求不通、手段能通 ⇒ 应该用
   返回 'DROP'  = 裸请求就通 ⇒ 手段是纯副作用，必须删
   返回 'BOTH'  = 都不通 ⇒ 手段无效，需要换方案（WebView / 过盾）
   返回 'NEITHER'= 都通但都异常 ⇒ 不是反爬问题，查接口/参数
*/
function probe(URL, optWithBypass){
  function hit(opt){
    var b='';
    try{ b=String(java.ajax(URL+(opt?(','+JSON.stringify(opt)):''),20000)||''); }catch(e){ return false; }
    return b.charAt(0)==='{' && b.indexOf('Just a moment')<0 && b.indexOf('"error"')<0;
  }
  var bare = hit(null);
  var withB = hit(optWithBypass);
  if(!bare && withB)  return 'USE';
  if(bare && !withB)  return 'DROP';
  if(!bare && !withB) return 'BOTH';
  return 'NEITHER';
}
```

### 3.3 书源里怎么做「运行时自适应」

如果站点行为不稳定（有时需要、有时不需要），可以让书源自己探测一次并缓存结论：

```js
/* 在 searchUrl 的 @js 里：探测一次，结论缓存 1 天 */
function needBypass(H){
  try{
    var c=String(source.get('dthBypassMode')||'');
    if(c){ var o=JSON.parse(c); if(o&&o.t&&(new Date().getTime()-o.t)<86400000) return String(o.m); }
  }catch(e){}
  function hit(opt){
    var b='';
    try{ b=String(java.ajax(H+'/api/models/category?page=1&pageSize=1'+(opt?(','+JSON.stringify(opt)):''),15000)||''); }catch(e){ return false; }
    return b.charAt(0)==='{' && b.indexOf('"error"')<0;
  }
  var m = hit(null) ? 'none' : (hit({dnsIp:'1.2.3.4'}) ? 'dnsip' : 'none');
  try{ source.put('dthBypassMode', JSON.stringify({t:new Date().getTime(), m:m})); }catch(e){}
  return m;
}
```

⚠️ 注意：探测本身会发请求，**不要放在 `header` 里**（`header` 发请求会无限递归，见下节铁律）。

---

## 四、另一类高频 bug：失败被压成默认值，冒充业务状态

### 4.1 事故形态

```js
// ❌ 把「取不到」和「真的是 0」压成同一个值
var chapN = Number(String(one('dth-chapn')).replace(/[^0-9]/g,'')) || 0;
if(chapN === 0) out += '⚠ 本站该书暂无章节';
```

详情接口被 CF 拦 → `chapN` = 0 → **谎报「站点 0 章」**。
用户看到「目录有 1200 章」和「详情说暂无章节」同时存在，会以为书源坏了，实际是网络被拦。

### 4.2 修法：哨兵值 + 三态

```js
// init 里
if(!det){
  h += '<div class="dth-chapn">-1</div>';   // -1 = 接口失败（哨兵）
  return h;
}
h += '<div class="dth-chapn">' + realCount + '</div>';   // 0 或正数 = 真实业务值
```

```js
// intro 里三态分流
if(chapN === -1){
  out += '⚠ 详情获取失败：接口没返回数据，书名/章数/简介拿不到，但目录与正文通常仍可正常打开。';
} else if(chapN === 0 && 确实没有章节){
  out += '⚠ 本站该书暂无章节：站点侧章节列表为空，需等站点抓取。';
}
```

**原则：任何「0 是合法业务值」的字段，失败都必须用哨兵值（-1 / null / 空数组）区分，不能落默认值。**

### 4.3 适用字段清单（容易踩的）

| 字段 | 0 是合法值吗 | 失败该用什么 |
|---|---|---|
| `_count.chapters` 章节数 | 是（0 章书真实存在） | `-1` |
| 分页 `total` | 是 | `-1` |
| VIP 价格 `vipPrice` | 是（0 = 免费） | `-1` |
| 搜索结果条数 | 是（真的 0 结果） | 失败时不要返回空列表，要 log + 保留上次数据 |
| 字数 / 评分 | 是 | `-1` |

---

## 五、双版本表现不同时，先查「分支时序」而不是「版本差异」

这次 LT 与 E 的差异，表面看是「两版网络栈不同」，实际是**同一份代码在两版走了不同分支**：

```
searchUrl 返回的 URL 尾部带 dnsIp 选项
  ↓
AnalyzeUrl 求值 {{source.get('dthIpRaw')}} 后，baseUrl 里保留的是字面量
  ↓
bookList 里 indexOf('dnsIp') 的判断
  ├─ LT：字面量含 'dnsIp' → 判断为「已带」→ 跳过自愈 → 直接请求 → 被拦 → 列表空
  └─ E ：baseUrl 传递时序不同 → 判断为「未带」→ 走自愈 → 用 dnsIp 重放 → 也被拦
                    ↓
              但 ajaxAll 补中文名分支恰好没带 dnsIp → 成功 → 部分书名出来
```

**排查顺序：**

1. 两版在**同一行代码**上是否走了不同分支？（加 `java.log` 打印判断变量）
2. 该分支依赖的变量（`baseUrl` / `result` / `source.get`）在两版的**取值时机**是否一致？
3. 最后才怀疑底层（网络栈 / WebView / CookieJar）。

先猜底层会浪费大量时间——本次真正的差异只是一次 `indexOf` 的结果。

---

## 六、检查清单（修复类似故障时逐条过）

- [ ] 做过 A/B **交替**对照（≥4 轮），而不是只测「加手段能成功」
- [ ] 对照覆盖**全部接口**（搜索/发现/详情/目录/正文/分类/首页），不是只测一个
- [ ] 单独测过 **UA** 这一层（移动 UA / 桌面 UA / 无 UA）
- [ ] 确认手段是「必要条件」还是「纯副作用」；是副作用就**删干净**（含注释里的旧说明）
- [ ] 所有「0 是合法值」的字段，失败用哨兵值区分
- [ ] 失败日志写清**真实原因**（CF 拦 / 门禁 403 / 接口异常 / 站点真 0 章），不要一律「解析失败」
- [ ] 双版本表现不同时，先打印分支判断变量，再怀疑底层
- [ ] 旧经验文档补上「失效前提 + 探针代码」，并在标题处标注修订

---

## 七、一句话总结

> **任何反爬绕过手段都必须做「用 / 不用」交替对照：**
> **单侧验证只能证明它不阻碍成功，只有交替才能发现它是不是失败的原因。**
> **并且：接口失败绝不能落默认值 0，否则会把网络故障谎报成业务状态。**
