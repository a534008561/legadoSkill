# 方法：APP接口书源的 jsLib ajax 绑定差异 + 诊断桩零转义纪律 + 发现页性别顺序坑

> 来源：追书神器免费版(com.ushaqi.zhuishushenqi.adfree v3.45.96) 261119 书源 v1→v11 实测。
> 适用：任何把带自定义头的 ajax 封装进 jsLib 函数、导致详情/目录/正文静默为空的书源。

## 一、★★★ 根因：jsLib 函数内 `java.ajax` 不可用，规则 @js 内联可用

**现象**：详情 init 里调用 jsLib 的 `ZS_ajaxTK(url)` 返回空串，字段全空、`TocEmptyException`；
但 eval_js 里手动跑同样的 TK+ajax 逻辑成功拿到详情 JSON。

**对照实验定根因**（在 ruleBookInfo.init 里注入诊断，把中间值塞进书名打印）：
```
javaT=object|ajaxT=function          // 规则@js内联作用域：java.ajax 是函数
INLINE={"_id":"65126..."             // 内联 java.ajax(u+','+JSON.stringify(hdr)) 成功
FUNC=NA|ERR=TypeError: ajax 不是函数，它是 object   // jsLib 函数 ZS_ajaxH 内 java.ajax 变成 object
```
⇒ **jsLib(shareScope) 编译环境的 `java` 绑定 ≠ 规则 evalJS 内联环境的 `java` 绑定**。
这是"三个JS环境绑定差异"的新变体：之前已知 loginUi<js>/action/规则@js 三者不同，现在实测
**同一书源的 jsLib 函数与规则 @js 内联也不同**。

**正解（铁律）**：
- 凡带自定义头的 `java.ajax` **必须内联写在规则 @js 里**，绝不封装进 jsLib 函数。
- jsLib 只放纯计算：Packages JCE / Base64 / 自定义解密 / 列表返回 / URL 抠参 / token 生成（只用 Packages，不碰 java.ajax）。
- 带 header 的 ajax 在规则里直接写：
  ```
  var hdr={};hdr.headers={};hdr.headers['X-Token']=tk;
  var r=java.ajax(url+','+JSON.stringify(hdr));
  ```

## 二、自定义头 ajax 的调用形式矩阵（真实 App 实测）

| 形式 | 结果 |
|---|---|
| `java.ajax(url+','+JSON.stringify({headers:{...}}))` | ✅ 唯一可靠（单参、逗号拼接、动态构造header） |
| `java.ajax(url, jsonStr)` 两参 | ❌ 找不到方法 ajax(string,string) |
| `java.ajax(url, JSON.stringify({headers:{...}}))` | ❌ 同上 |
| 手写双引号 header JSON 拼进 URL | ❌ 书源多层转义中引号损坏，报 `Unexpected char ... in header value` |

**配套坑**：
- `new Packages.java.security.SecureRandom()` + `java.lang.reflect.Array.newInstance(java.lang.Byte.TYPE,12)` 在规则环境抛异常 → 用时间戳+`Math.random()` 生成 12 字节数组，经自写 base64 → `Packages.java.util.Base64.getDecoder().decode()` 转 byte[]。
- GCM 明文别用 `JSON.stringify({time:ms})`（Rhino 大数字可能科学计数法）→ `var Q=String.fromCharCode(34); var pt='{'+Q+'time'+Q+':'+ms+'}'`。
- IV 必须每次不同（一次性 token）：时间戳派生 + 随机扰动，否则同一毫秒两次调用 token 相同触发重放拒绝。

## 三、正文 token 别走 java.get/put 缓存

v6 正文用 `java.get('zssq_sdktok')` 缓存 token → content 返回空；
v7 改每次直接调 `/public/login?cpusertoken=任意值` 取新 token 立即解出完整中文正文。
⇒ 正文环境的 java.get/put 可能读到脏值或不可用，敏感 token 每次现取最稳（登录接口开销可接受）。

## 四、诊断桩零反斜杠零双引号纪律（避免自己制造的假故障）

多次诊断被 JSON 双重转义坑住，浪费大量轮次：
- `bu.match(/book\/([0-9a-f]{24})/)` 里的 `\/` 经书源 JSON 双重转义变成 `/`（正则变成 `/book/([0-9a-f]{24})/`），编译报"元素列表的后面缺少 ]"；
- `out.join('","')` 的手写双引号经转义把字符串劈开，报"字符串文字没有限制"。

**纪律**：诊断脚本（塞进 init 把中间值打印出来的桩）一律做到：
- 正则改用 `indexOf('/book/')` + `slice()`，零反斜杠；
- 所有引号用 `var Q=String.fromCharCode(34), S=String.fromCharCode(39);` 或 `JSON.stringify()` 生成；
- 生成后用 `python3 -c "...; print(init.count(chr(92)), init.count(chr(34)))"` 自检必须为 0，再保存 debug。

## 五、发现页 select 性别中文映射顺序 bug

写法错误：
```
if(sex!=='male'&&sex!=='female') sex='male';   // 先把"女生"重置成male
if(sex==='女生') sex='female';                  // 太晚
```
正解：先做中文→内部值映射，再校验合法性：
```
if(sex==='男生') sex='male'; if(sex==='女生') sex='female';
if(sex!=='male'&&sex!=='female') sex='male';
```
预演方法：`eval_js` 里 `source.getExploreUrl()` 取码，`replace('var im=infoMap||{};', 'var im='+JSON.stringify({'性别':'女生'...})+';')` 后 eval，检查 group 标题/gender 参数。

## 六、章节 URL 必须可访问（content 规则执行前的隐形门槛）

Legado 在跑 ruleContent.content **之前**会先请求 chapterUrl。若 chapterUrl 是：
- `yuewenhttp://...`（站点原始 link 前缀）→ okhttp 报 `Expected URL scheme http/https but was yuewenhttp`；
- `http://vip.xxx.com/chapter/...`（DNS 不可解析）→ `UnknownHostException`；
两种都会在 content 规则执行前直接失败。

正解：在 `ruleToc.chapterList` 里把章节 URL 换成**可访问且含正文参数**的 URL：
- 新书（阅文源）：link 内嵌 `cbid/ccid` 或目录顶层 `j.cbid` + 每章 `c.ccid` → 构造 SDK 正文 API URL；
- 老书（自有源）：ccid 空、link 是 vip chapter id → `https://chapter3.{host}/chapter2/{encodeURIComponent(link+'&fieldVersion=v1')}` 代理；
- 正文规则内用 `ZS_cc(baseUrl)` 抠 cbid/ccid；无 ccid 时直接 `java.ajax(baseUrl)` 取代理响应。

## 七、check_source 不能覆盖 debug 结论

本源 check_source 报老书 vip DNS 误报（校验关键词"我的"命中自有源老书），但 debug_source 斗破苍穹/我的两本全链路实测通过。
技能库既有结论再次验证：check_source 对动态 @js exploreUrl 与缓存书误报是固有局限，**真机 debug 全绿才是判据**。

## 八、交付清单（本源 v11）

- 双层分类发现页：select 性别 + select 频道（书城/17K/分类榜）+ 真实分类树（男15类女12类，一级+二级）；
- 搜索/详情/目录/正文/发现全绿（斗破苍穹 1650章完整中文正文）；
- LT1122(令牌) + E1125(无令牌) 双端 saveBookSource 落库回读确认；
- 静态门禁 source_lint.py 全通过；
- 成品：`/workspace/zhushenqi/追书神器免费版_v11.json`。
