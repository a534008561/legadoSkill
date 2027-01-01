# 方法-Discuz论坛型站书源制作（TXT下载站 · bookSourceType=3）

> 蓝本：墨香书阁 `www.noveltxt.vip`（Discuz! X5）· 2026-09-17
> 适用：所有 Discuz!/PHPWind 论坛形态的**资源下载站**（TXT/漫画/资源包）
> 与「方法-登录注册验证码与限频破解」互补：那篇讲 qsskel 家族（自研 CMS），本篇讲 **Discuz 家族**

---

## 0. 一句话总结

Discuz 站的三大命门：
**① UA 决定模板** → header 必须给手机 UA；
**② 用户组权限** → 游客能搜、登录不能搜（或反之）；
**③ 附件下载 = 服务端 302 扣费** → 直接给 `forum.php?mod=attachment&aid=XX` 即可。
再叠加一个**登录/游客双态**架构（用 Cookie 快照 + session 重建），就能稳定跑通。

---

## 1. 站点识别：一眼认出 Discuz

| 特征 | 值 |
|---|---|
| Cookie 前缀 | `[随机4位字母]_2132_xxx`（如 `amBy_2132_sid`） |
| 手机版开关 | URL 带 `mobile=2`（或 `mobile=no` 强制 PC） |
| 帖子 URL | `/thread-{tid}-1-1.html` 或 `forum.php?mod=viewthread&tid=N` |
| 版块 URL | `/forum-{fid}-1.html` 或 `forum.php?mod=forumdisplay&fid=N` |
| 搜索 URL | `search.php?mod=forum&srchtxt=XX&searchsubmit=yes` |
| 登录 URL | `member.php?mod=logging&action=login&loginsubmit=yes&loginhash=XX` |
| 附件 URL | `forum.php?mod=attachment&aid=XXX` |
| 错误页 | `Discuz! General Error`（HTML 标题） |
| 提示页 | `<div class="jump_c"><div>提示文案</div></div>` |

**判别命令**（书源调试用）：
```js
var c = String(cookie.getCookie('https://站点/'));
if (c.indexOf('_2132_') >= 0) { /* 是 Discuz */ }
```

---

## 2. ★ 核心机制一：UA 决定模板（生死线）

### 现象
同一个 URL，UA 不同返回**完全不同的 HTML**：
- 手机 UA → `mobile=2` 模板（`.threadlist_tit`、`.threadlist_mes`）
- 桌面 UA → PC 模板（`.xs2`、`tbody[id^=normalthread]`）

更坑的是：**桌面 UA 会 302 到 `mobile=no`**，此时 `mobile=2` 参数被丢弃。

### 判定
```js
var isMobile = html.indexOf('discuz_diy') >= 0;   // 手机模板标志
var isPC     = html.indexOf('discuzx5') >= 0;     // PC 模板标志
```

### 解法
```json
"header": "{\"User-Agent\": \"Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36\"}"
```
> ⚠️ **不要依赖 App 默认 UA**（通常是桌面 Windows UA）。
> ⚠️ jsLib 内 `java.ajax` 传的 `User-Agent` 只是**双保险**，主开关还是 `header` 字段。

---

## 3. ★ 核心机制二：用户组权限（游客 vs 登录）

### 现象
登录后搜索报错：
> 抱歉，您所在的用户组(XX)无法进行此操作

而**游客反而能搜索**。Discuz 用户组权限里有独立的「**使用搜索**」开关。

### 查询方法
```
GET home.php?mod=spacecp&ac=usergroup&mobile=2
```
页面里有权限表：`<td>禁用搜索</td>` = 无权限，`<td><i class="fico-valid fc-v" title="data_valid"></i></td>` = 有权限。

### 三类站点
| 类型 | 搜索 | 下载 | 对策 |
|---|---|---|---|
| A. 游客可搜 + 下载要登录（**本蓝本**） | 游客态 | 登录态 | 双态切换（见 §5） |
| B. 登录可搜 + 下载要登录 | 登录态 | 登录态 | 正常单态 |
| C. 都要登录 | 登录态 | 登录态 | 正常单态 |

> **如何判断属于哪类**：先用游客 cookie 搜一次，再用登录 cookie 搜一次，对比返回。

---

## 4. ★ 核心机制三：附件下载

### 结构
```html
<ul id="attach_13884" class="quote post_attlist cl">
  <li class="p5">
    <a href="forum.php?mod=attachment&amp;aid=MTM4ODR8...%3D&amp;mobile=2" target="_blank">
      <div class="tit">
        <span class="link f_b">《书名》作者：XXX.rar</span>
        <p class="pl5 f_9">181.14 KB, 下载积分: 金币 -1 </p>
      </div>
    </a>
  </li>
</ul>
```

### 扣费机制
**不是** `purchase` 表单，而是**服务端 302 到 `attachcredit` 页面**：
```
GET forum.php?mod=attachment&aid=XXX
 → 302 → misc.php?mod=attachcredit&aid=XXX&...（服务端在此扣费）
 → 302 → 真实文件流
```
所以：**直接给 `downloadUrls` = 附件 URL 即可**，金币由服务端自动结算。

### ★ 关键坑：`downloadUrls` 返回值类型
`AnalyzeRule.getStringList()` 源码：
```kotlin
if (result is String) { result = result.split("\n") }   // ← String 会按 \n 切
...
return result as? List<String>                           // ← JS 数组不是 Java List！
```
**JS 数组（NativeArray）在 Rhino 里不是 `java.util.List`** → 会被判为空 → 报「下载链接为空」。

**正确写法**：
```js
return out.join(String.fromCharCode(10));   // ← 换行分隔字符串
```
**错误写法**：
```js
return out;   // ← JS 数组 → getStringList 拿到空
```

### ★ 关键坑：附件 URL 的 `&amp;`
HTML 里是 `&amp;`，必须解码：
```js
var u = String(m[1]).split('&amp;').join('&');
u = u.replace(/[&?]mobile=2/, '');   // 去掉多余参数
```

---

## 5. ★★ 双态架构：搜索游客态 + 下载登录态

### 问题链
1. `cookie.removeCookie(url)` 清空 cookie → 搜索**仍失败**
   → 服务端 session 里记着账号；`amBy_2132_lip`（上次 IP）把 IP 与账号关联
2. 显式给 `Cookie` 头（手动头优先）→ 搜索成功，但**翻页失败**
   → Legado 请求翻页 URL 时用的是**库 cookie**，不是手动头
3. 只清 cookie 不重建 session → 返回 4470 字节提示页
   → 服务端要求「先建立 session 再搜索」

### 最终方案（三步）
```js
// searchUrl 里
if (nLogged(cookie)) { nGuest(cookie); }   // 1) 切到干净游客态（★必须 setCookie 整体替换）
nSession(java);                            // 2) 访问 index 让服务端下发新 session
// 3) 此后库 cookie 即游客态 → Legado 的常规请求（含翻页）都能正常搜索
var r = nx(java, NT_BASE + 'search.php?mod=forum&srchtxt=' + kw + '&searchsubmit=yes&mobile=2');
```

配套函数：
```js
// ★★ 必须用 setCookie【整体替换】，不能只 removeCookie！
//   实测：本站签到插件会写 amBy_2132_zqlj_sign_<uid>=日期 这类账号绑定 cookie，
//   removeCookie 只清客户端 → 服务端仍按旧 session 认账号 → 搜索被拒
//   （现象：cookie 显示为空，但搜索仍报"您所在的用户组无法进行此操作"）
function nGuest(C) {
  try {
    C.setCookie(NT_BASE, 'amBy_2132_saltkey=' + String(Math.random()).substring(2, 12)
                        + '; amBy_2132_mobile=2');
  } catch (e) {}
}
function nSession(J) { return nx(J, NT_BASE + 'index.php?mobile=2'); }
function nLogged(C) {
  try { return String(C.getCookie(NT_BASE)).indexOf('amBy_2132_auth') >= 0; }
  catch (e) { return false; }
}
```

> **为什么"替换 + 重建"缺一不可**：
> - 只 removeCookie → 服务端 session 里仍有账号痕迹（含插件写的 `zqlj_sign_<uid>` 键）→ 仍被拒
> - 只 setCookie 不重建 session → 服务端认为会话异常，返回提示页
> - 同时 `setCookie` 是**整体替换**语义：传的串就是新全集，旧键自动消失
>
> **排查技巧**：`cookie.getCookie(url)` 打印出来看有没有**插件写入的账号绑定键**
> （如 `amBy_2132_zqlj_sign_2249=20260918`），有的话必须整体替换。

### 下载态怎么恢复？
**不需要特殊处理**。用户点「🔓 登录」时：
1. 登录成功 → 当前 session 内即建立了 auth
2. 之后 `downloadUrls` 提取的链接，Legado 用库 cookie 请求 → 正常下载
3. 但用户**下次搜索**会清掉登录态 → 所以：
   - **每次要用下载/签到前，重新点一次登录**（登录页 button 一键完成）
   - 或在 `downloadUrls` 里提示「⚠️ 未登录」（本蓝本做法）

---

## 6. ★ 登录接口的两个大坑

### 坑 1：手机版登录接口触发风控
```
POST member.php?mod=logging&action=login&loginsubmit=yes&loginhash=XX&mobile=2
→ 请输入验证码后继续登录
```
**解法**：改用 **PC 版接口**（不带 `mobile=2`）：
```
POST member.php?mod=logging&action=login&loginsubmit=yes&loginhash=XX
→ 欢迎您回来，XXX
```

### 坑 2：已登录时登录页会 302
登录状态下访问 `member.php?mod=logging&action=login` → 返回「欢迎您回来」提示页 → 拿不到 `loginhash`。

**解法 A（推荐）**：`loginhash` 值服务端**不校验**，可传任意值：
```js
var u = NT_BASE + 'member.php?mod=logging&action=login&loginsubmit=yes&loginhash=LoGin';
```
**解法 B**：先从任意页面抓 `formhash`（未登录时 PC 首页也带）。

### formhash 抓取（多形态兼容）
```js
function nfh(html) {
  var t = String(html);
  var m = t.match(/name="formhash" id="formhash" value='([0-9a-f]+)'/);
  if (m) { return m[1]; }
  m = t.match(/name="formhash" value="([0-9a-f]+)"/);
  if (m) { return m[1]; }
  m = t.match(/formhash=([0-9a-f]{8})/);
  return m ? m[1] : '';
}
```

### 登录 POST body（Discuz 标准）
```
formhash=XXX&referer=URL编码的首页&fastloginfield=username
&username=URL编码&password=URL编码&questionid=0&answer=&cookietime=2592000
```
> ⚠️ **不要手动设 `Content-Type`**（会让 AnalyzeUrl 跳过 analyzeFields → body 空）。

---

## 7. 列表解析：手机模板三种结构

### 结构 A：标准列表（搜索页 / 分类页）
```html
<li class="list">
  <div class="threadlist_top cl">  <!-- 头像/作者/时间 -->
  <a href="thread-9369-1-1.html">
    <div class="threadlist_tit cl"><em>《书名》作者：XXX【完结】</em></div>
  </a>
  <a href="thread-9369-1-1.html">
    <div class="threadlist_imgs1 cl"><ul><li><img src="forum.php?mod=image&aid=..."></li></ul></div>
  </a>
  <a href="thread-9369-1-1.html"><div class="threadlist_mes cl">简介...</div></a>
  <div class="threadlist_foot cl">
    <ul>
      <li class="mr"><a href="forum-2-1.html">#分类名</a></li>   <!-- 或 forum.php?mod=forumdisplay&fid=2&filter=typeid&typeid=1 -->
      <li><i class="dm-eye-fill"></i>45</li>
      <li><i class="dm-chat-s-fill"></i>0</li>
    </ul>
  </div>
</li>
```

### ★ 关键坑：不能用非贪婪正则切块
```js
// ❌ 错误：块内 threadlist_imgs1 里还有嵌套 <li> → 提前截断
var re = /<li class="list">([\s\S]*?)<\/li>/g;
//     → 丢失 threadlist_mes(简介) 与 threadlist_foot(分类)

// ✅ 正确：按 <li class="list"> 作分隔符 split
var parts = t.split('<li class="list">');
```

### 结构 B：置顶帖（`list_top`）
```html
<li class="list_top">
  <a href="thread-7076-1-1.html">
    <span class="micon">置顶</span>
    <em style="...">✨论坛 VIP 会员功能正式上线啦！</em>
  </a>
</li>
```
**过滤规则**：含 `<span class="micon">` 的是纯公告，应跳过；其余（书籍置顶）可保留。
```js
t = t.replace(/<li class="list_top[^"]*">([\s\S]*?)<\/li>/g, function (all, body) {
  if (body.indexOf('<span class="micon">') >= 0) { return ''; }
  return '<li class="list">' + body + '</li>';
});
```

### 结构 C：首页「最新主题」swiper
```html
<div class="swiper-slide">
  <ul><li>
    <a href="thread-9369-1-1.html">
      <span class="mybk">8 小时前</span><span class="mico"></span>
      《七零五好家庭[美食]》作者：海底玫瑰【完结】
    </a>
  </li></ul>
</div>
```
正则：
```js
var hr = /<a href="(thread-[0-9]+-1-[0-9]+\.html)"><span class="mybk">[^<]*<\/span><span class="mico"><\/span>([\s\S]*?)<\/a>/g;
```

---

## 8. ★ 搜索分页：searchid 复用

Discuz 搜索流程：
```
GET search.php?mod=forum&srchtxt=XX&searchsubmit=yes&mobile=2
 → 302 → search.php?mod=forum&searchid=141&orderby=lastpost&...
```
**后续翻页必须带同一个 `searchid`**，否则回第一页。

`searchUrl` 写法：
```js
(function(){
  if (nLogged(cookie)) { nGuest(cookie); }
  nSession(java);
  var kw = encodeURIComponent(key);
  var r = nx(java, NT_BASE + 'search.php?mod=forum&srchtxt=' + kw + '&searchsubmit=yes&mobile=2');
  var sid = String(r).match(/searchid=([0-9]+)/);
  if (!sid) {
    return NT_BASE + 'search.php?mod=forum&srchtxt=' + kw + '&searchsubmit=yes&mobile=2';
  }
  return NT_BASE + 'search.php?mod=forum&searchid=' + sid[1]
       + '&orderby=lastpost&ascdesc=desc&searchsubmit=yes&kw=' + kw
       + '&page=' + (page || 1) + '&mobile=2';
})()
```

### ★ 大坑：`searchUrl` 必须返回**纯 URL**
```js
// ❌ 返回 "url,{json}" 形式 → Legado 把 ,{json} 当成 URL 的一部分
return url + ',' + JSON.stringify({headers: {...}});
//    → 请求变成 ...mobile=2,{"headers":{...}} → 列表为空

// ✅ 正确：返回纯 URL
return url;
```

---

## 9. 详情页规则

### 字段位置（手机模板）
```html
<div class="view_tit">
  <em>[现代情感]</em>
  《七零五好家庭[美食]》作者：海底玫瑰【完结】
</div>
<!-- 面包屑 -->
<h2><a href="forum.php?mod=forumdisplay&fid=2&page=1&amp;mobile=2">浪漫言情-TXT全本下载</a></h2>
<!-- 正文/简介 -->
<div class="message">简介内容<br />...</div>
<!-- 附件 -->
<ul id="attach_13884" class="quote post_attlist cl">...</ul>
```

### 书名净化
标题可能带 `[分类]` 前缀，且 `《》` 后还有 `作者：XX【完结】`：
```js
function nname(s) {
  s = nc(s);
  s = s.replace(/^\[[^\]]{1,12}\]\s*/, '');   // 去 [分类] 前缀
  s = s.replace(/^【[^】]{1,12}】\s*/, '');
  s = s.replace(/^《/, '');
  s = s.replace(/》[\s\S]*$/, '');            // 去 作者/完结 尾巴
  return s;
}
```

### 简介（`div.message` → 到 `ul#attach_` 之间）
```js
var i = t.indexOf('<div class="message">');
var j = t.indexOf('<ul id="attach_', i);
var s = t.substring(i + 21, j);
s = s.split('<br />').join('\n');
s = s.replace(/<[^>]*>/g, '');
```

### 字数（附件大小）
```js
var m = String(result).match(/([0-9.]+\s*(?:KB|MB|GB))/);
```
> 注意：这个正则第一个命中通常是附件大小（`181.14 KB`）。
> 如果帖子正文里也有类似数值，建议限定在 `attach_` 块内匹配。

---

## 10. 通用坑清单（K1~K15）

| # | 坑 | 解法 |
|---|---|---|
| K1 | 桌面 UA → 302 到 `mobile=no` | `header` 显式给手机 UA |
| K2 | 登录用户组禁用搜索 | 双态：搜索前清 cookie + 重建 session |
| K3 | `removeCookie` 清不掉服务端 session | 清完后必须 `GET index.php` 重建 |
| K4 | 手机版登录接口触发验证码 | 改用 PC 版接口（去掉 `mobile=2`） |
| K5 | 已登录时拿不到 `loginhash` | `loginhash` 可传任意值 |
| K6 | `downloadUrls` 返回 JS 数组被判空 | `return out.join(String.fromCharCode(10))` |
| K7 | 附件 URL 的 `&amp;` 未解码 | `.split('&amp;').join('&')` |
| K8 | 列表用非贪婪正则切块 → 丢字段 | 用 `split('<li class="list">')` |
| K9 | 搜索翻页回第一页 | 复用 `searchid` |
| K10 | `searchUrl` 返回 `url,{json}` | 必须返回纯 URL |
| K11 | 公告置顶帖污染列表 | 过滤含 `<span class="micon">` 的 |
| K12 | jsLib 里 `java.ajax` 不可用 | 参数注入 `nx(java, url)` |
| K13 | 书名带 `[分类]` 前缀 | `nname()` 正则剥离 |
| K14 | 高频请求触发 `General Error` | 降低频率；`concurrentRate` 设保守值 |
| K15 | 附件下载链接带时效签名 | 每次从详情页重新提取 |
| K16 | `removeCookie` 清不干净 → 搜索仍被拒 | **`setCookie` 整体替换**（插件会写 `zqlj_sign_<uid>` 绑定键） |
| K17 | 签到判据误用「今日已签到」字符串 | 该文案在**排行榜别人区块**也有 → 改判 **按钮文案** + **`discuz_uid='0'`** |
| K18 | 游客访问签到页按钮文案仍是"点击签到" | 先判 `discuz_uid = '0'`，否则误报"签到失败" |
| K19 | ★Discuz 登出后 cookie 值为字符串 `deleted` | `nLogged` 必须排除 `deleted`（`m[1].length>4 && m[1]!=='deleted'`） |
| K20 | 登录页本身无验证码字段 | 验证码是**按 IP 频率动态触发**，属站点防护；书源无需处理，等几分钟自愈 |

---

## 10.5 ★ 签到插件（zqlj_sign）判据三态

签到页 `plugin.php?id=zqlj_sign&mobile=2` 是**插件页**，判据比想象复杂：

### 三态判据表

| 状态 | `discuz_uid` | 按钮文案 | 说明 |
|---|---|---|---|
| **未登录** | `'0'` | `点击签到` | ⚠️ 游客也能看到按钮！点了才失败 |
| **已登录未签** | 真实 uid | `点击签到` | 正常执行签到 |
| **已登录已签** | 真实 uid | `今日已签到` | 重复点击服务端返回"请勿重复操作" |

### ★ 两个致命误判

**误判 1**：`if (t.indexOf('今日已签到') >= 0) return 'done'`
→ **错**！该文案在页面**「签到记录」排行榜里其他用户**的区块也会出现（如 `用户名：rongyi ... 今日已签到`）
→ 必须看**按钮文案**：`/<a href="[^"]*sign=[0-9a-f]+[^"]*" class="btna">([^<]+)<\/a>/`

**误判 2**：游客访问时按钮文案仍是「点击签到」
→ 直接点会失败，必须**先判 `discuz_uid = '0'`**

### 正确实现

```js
function ntSign(J, C) {
  var t = nx(J, NT_BASE + 'plugin.php?id=zqlj_sign&mobile=2');
  if (!t) { return { s: 'fail', m: '页面获取失败' }; }
  if (t.indexOf('General Error') >= 0) { return { s: 'fail', m: '站点限流中' }; }
  // ① 未登录判据（零双引号写法，防 MCP 传输层破坏）
  var Q0 = String.fromCharCode(39);
  var pUid = t.indexOf('discuz_uid');
  var isGuest = false;
  if (pUid >= 0) { isGuest = t.substring(pUid, pUid + 24).indexOf(Q0 + '0' + Q0) >= 0; }
  if (isGuest) { return { s: 'need', m: '未登录，请先登录' }; }
  // ② 取 uid，定位当前用户统计区块
  var uidM = String(t).match(/discuz_uid\s*=\s*'(\d+)'/);
  var uid = uidM ? uidM[1] : '';
  var block = t;
  if (uid) {
    var i = t.indexOf('uid=' + uid);
    if (i >= 0) { block = t.substring(i, i + 800); }
  }
  var dTotal = block.match(/总天数[:：]\s*([0-9]+)/);
  var dMonth = block.match(/月天数[:：]\s*([0-9]+)/);
  var dAll   = block.match(/总奖励[:：]\s*([0-9]+)金币/);
  var dLast  = block.match(/上次奖励[:：]\s*([0-9]+)金币/);
  // ③ 看按钮文案
  var m = t.match(/<a href="([^"]*sign=[0-9a-f]+[^"]*)" class="btna">([^<]+)<\/a>/);
  if (!m) { return { s: 'fail', m: '未找到签到按钮（站点可能改版）' }; }
  var label = nc(m[2]);
  var href = String(m[1]).split('&#38;').join('&').split('&amp;').join('&');
  if (href.indexOf('http') !== 0) { href = nu(href); }
  if (label.indexOf('已签到') >= 0) {
    var s1 = '今天已经签过啦';
    if (dTotal) { s1 += '（累计 ' + dTotal[1] + ' 天'; }
    if (dMonth) { s1 += '，本月 ' + dMonth[1] + ' 天'; }
    if (dTotal || dMonth) { s1 += '）'; }
    if (dLast) { s1 += String.fromCharCode(10) + '上次奖励 ' + dLast[1] + ' 金币'; }
    if (dAll) { s1 += '，总奖励 ' + dAll[1] + ' 金币'; }
    return { s: 'done', m: s1 };
  }
  // ④ 执行签到
  var r = nx(J, href);
  var ok = String(r).indexOf('签到成功') >= 0 || String(r).indexOf('恭喜') >= 0;
  if (!ok) {
    var msg = String(r).match(/jump_c">\s*<div>([\s\S]{0,200}?)<\/div>/);
    return { s: 'fail', m: '签到失败：' + (msg ? nc(msg[1]) : nc(String(r).substring(0, 100))) };
  }
  // ⑤ 成功 → 回签到页抓最新统计
  var t2 = nx(J, NT_BASE + 'plugin.php?id=zqlj_sign&mobile=2');
  var blk2 = t2;
  if (uid) {
    var j = t2.indexOf('uid=' + uid);
    if (j >= 0) { blk2 = t2.substring(j, j + 800); }
  }
  var aTotal = blk2.match(/总天数[:：]\s*([0-9]+)/);
  var aLast  = blk2.match(/上次奖励[:：]\s*([0-9]+)金币/);
  var aAll   = blk2.match(/总奖励[:：]\s*([0-9]+)金币/);
  var out = '签到成功 🎉';
  if (aLast)  { out += String.fromCharCode(10) + '本次奖励 +' + aLast[1] + ' 金币'; }
  if (aTotal) { out += String.fromCharCode(10) + '累计 ' + aTotal[1] + ' 天'; }
  if (aAll)   { out += '，总奖励 ' + aAll[1] + ' 金币'; }
  return { s: 'ok', m: out };
}
```

### 插件页的其它可用入口
```
plugin.php?id=zqlj_sign&tb=index     签到记录（全站）
plugin.php?id=zqlj_sign&tb=my        我的记录
plugin.php?id=zqlj_sign&tb=today     今日排行
plugin.php?id=zqlj_sign&tb=month     本月排行
plugin.php?id=zqlj_sign&tb=rank      总天数排行
plugin.php?id=zqlj_sign&tb=money     总奖励排行
plugin.php?id=zqlj_sign&tb=checkall  全勤奖励
plugin.php?id=zqlj_sign&tb=rule      签到规则
```

---

## 11. 开箱模板（jsLib 骨架）

```js
var NT_UA = 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36';
var NT_BASE = 'https://你的站点/';

function nu(url) { /* 相对转绝对 */ }

function nx(J, url, extra) {          // ★ 参数注入 java
  var o = { headers: { 'User-Agent': NT_UA } };
  if (extra) { for (var k in extra) { o[k] = extra[k]; } }
  var r = '';
  try { r = String(J.ajax(String(url) + ',' + JSON.stringify(o))); } catch (e) { return ''; }
  if (r.indexOf('javax.net.ssl') >= 0 || r.indexOf('java.net.UnknownHost') >= 0
      || r.indexOf('InternalError') >= 0 || r.indexOf('reset by peer') >= 0) { return ''; }
  return r;
}

function nGuest(C)   { try { C.removeCookie(NT_BASE); } catch (e) {} }
function nSession(J) { return nx(J, NT_BASE + 'index.php?mobile=2'); }
function nLogged(C)  { try { return String(C.getCookie(NT_BASE)).indexOf('_2132_auth') >= 0; } catch (e) { return false; } }
function nfh(html)   { /* formhash 多形态抓取 */ }
function nc(s)       { /* 去标签 + 实体解码 */ }
function nname(s)    { /* 书名净化 */ }
function nauthor(s)  { /* 作者提取 */ }
function nlist(html) { /* 列表解析（split 法） */ }
```

---

## 12. 验证方法论

### 沙盒 vs 真机
| 现象 | 原因 |
|---|---|
| 沙盒游客搜索成功，真机失败 | 真机 cookie 里残留登录态 → 必须走"清+重建" |
| 沙盒 `followRedirects:false` 返回空 | 302 无 body，属正常 |
| `discuz_diy` 标志 | 判断拿到的是手机模板还是 PC 模板 |

### 调试命令
```
# 搜索（游客态应返回 20 条）
debug_source(url=书源URL, key='重生')

# 发现页
debug_source(url=书源URL, key='::https://站点/index.php?mobile=2')
debug_source(url=书源URL, key='::https://站点/forum-3-1.html')

# 详情
debug_source(url=书源URL, key='https://站点/thread-9369-1-1.html')

# 官方校验
check_source(urls=[书源URL])
```

### 真机 eval_js 验证片段
```js
// 1) 确认模板
var h = nx(java, NT_BASE + 'index.php?mobile=2');
java.log('isMobile=' + (h.indexOf('discuz_diy') >= 0));

// 2) 确认游客态搜索
try { cookie.removeCookie(NT_BASE); } catch (e) {}
nSession(java);
var r = nx(java, NT_BASE + 'search.php?mod=forum&srchtxt=' + encodeURIComponent('重生') + '&searchsubmit=yes&mobile=2');
java.log('sid=' + (String(r).match(/searchid=([0-9]+)/) || ['', 'NONE'])[1]);
java.log('nlist=' + nlist(r).length);

// 3) 确认登录
var lp = nx(java, NT_BASE + 'member.php?mod=logging&action=login&mobile=no&_t=' + Date.now());
var fh = nfh(lp), lh = String(lp).match(/loginhash=([A-Za-z0-9]+)/);
java.log('fh=' + fh + ' lh=' + (lh ? lh[1] : 'NONE'));
```

---

## 13. 案例档案

| 站点 | 程序 | 搜索 | 下载 | 特有点 |
|---|---|---|---|---|
| **noveltxt.vip**（墨香书阁） | Discuz! X5 | 游客态 | 登录 + 1 金币 | UA 分流 + 登录组禁搜 + IP 级限流 |
| 63sg.com（63书阁） | PTcms | 游客 | 登录（假墙） | `search_time` cookie 限频 |
| 35sw.org（35书屋） | PTcms | 游客 | 登录（假墙） | 60 秒搜索限频 |
| ppxsw.cc（皮皮小说） | qsskel | 登录 | 免费 | `search_time` cookie 限频 |
| xuken.net（笔趣阁） | qsskel | 游客 | 免费 | TCP RST 需 retry |

---

## 14. 通用结论

1. **Discuz 站的 UA 是生死线**：先在 header 里钉死手机 UA，再谈规则。
2. **权限要先查用户组表**：`home.php?mod=spacecp&ac=usergroup` 一眼看清。
3. **双态不是"清 cookie"那么简单**：必须「清 + 重建 session」两步，才能让 Legado 的**常规请求**（含翻页）走对通道。
4. **`getStringList` 只吃 String/List**：JS 数组不是 Java List，`downloadUrls` 必须 join 成字符串。
5. **`searchUrl` 返回纯 URL**：任何额外后缀都会被当 URL 的一部分。
6. **列表解析用 split，不用非贪婪正则**：嵌套 `<li>` 会让正则提前截断。
7. **附件扣费是服务端 302**：书源只需给出 `mod=attachment&aid=` 的原始链接。
8. **jsLib 作用域受限**：联网一律参数注入 `nx(java, url)`。

---

## 15. 案例：尚香书苑（sxsy31.com，261231）——全站登录 + 付费附件「购买」按钮 + 文件源兜底

> 成品：type=3 文件源「尚香书苑」（bookSourceUrl `https://sxsy31.com`，约 50KB，jsLib 55 个 `SXS_*` 函数，分组「写源」）
> 双端实测：LT 1122 / E 1125 保存回读 28 字段 ALL MATCH；LT `check_source` 1/1；LT `debug_source` 与 E WS 1126 的搜索（20 条）、发现（17 条）、详情（已购 + 未购）全通过；搜索翻页（searchid 复用 + `&page=2`）双端各 20 条且首条不同。

### 15.1 站点档案

| 项 | 值 |
|---|---|
| 永久地址 | `sxsy.org`（浏览器直接输入）；地址1 `sxsy.org`；地址2 `sxsy.pw`（**实为发布页**） |
| 当前主域名 | `sxsy31.com`、`sxsy33.com`（内置线路池 `['sxsy31.com','sxsy33.com','sxsy.org']`，**排除发布页域名**） |
| 发布页 | `https://sxsy.pw/`：HTML 内 `const CONFIG={siteName,logo,latestDomain:"sxsy31.com",websiteUrl:"https://sxsy31.com",telegramUrl,email:"dz@sxyx.org"}` → 「一键获取网址路线」就解析这段；TG `https://t.me/shangxiangshuyuan` |
| 登录 | **全站需登录**：首页/版块/帖子/搜索/RSS 一律 302 到 `member.php?mod=logging&action=login`；注册走 `plugin.php?id=k_qareg:k_qareg`（答题 + 邮箱激活，无法自助注册） |
| 验证码 | 登录页 Discuz seccode 图形码；字符集只有 `BCEFGHJKMPQRTVWXY2346789`（无 A/D/I/L/N/O/S/U/Z/0/1/5），比对时 `strtoupper`；单码 10 分钟有效、最多错 4 次；校验接口 `misc.php?mod=seccode&action=check&mobile=2&secverify=CODE&idhash=ID` 返回 succeed/invalid |
| 版块 | 小说区 fid：刘备文 7 / 常规文 18 / AI小说区 24 / 原创区 14 / 轻小说 29 / 重口文 39（外链 41）；图片区 27/34/28（外链 21）、视频区 35（外链 42）/37、站务 11/12/13 |
| 主题分类 | fid7 typeid：1 NTR被绿 / 2 NTL绿别人 / 3 纯爱 / 5 伦理 / 6 同人 / 7 二次元 / 8 异能 / 9 未知 / 32 男同 / 33 女同 / 34 短篇 / 51 加料 / 68 乱交；fid18：18 都市 / 19 玄幻 / 20 武侠 / 21 历史 / 22 科幻 / 23 灵异 / 24 同人 / 25 其他 / 26 仙侠 / 94 系统 / 95 穿越重生 / 96 游戏网游 / 97 娱乐 / 98 末世；fid24：35 NTR牛头人 / 36 NTL黄毛 / 37 纯爱 / 38 绿帽 / 39 伦理 / 40 同人 / 41 二次元 / 42 异能 / 44 男同 / 45 女同；fid29：63 短篇；fid39：71~83（与 fid7 同名） |
| 排序参数 | `orderby=dateline&filter=lastpost`（最新发表）、`orderby=lastpost&filter=lastpost`（最新回复）、`orderby=views&filter=lastpost`（浏览量）、`filter=digest&digest=1`（精华，实测 fid7 返回 11 条） |
| 列表（手机模板 `mobile=2`） | `div.threadlist > li.list`（置顶/公告是 `li.list_top`）；`.threadlist_top .muser .mmc` 发帖人、`.mtime` 时间、`.threadlist_tit` 标题、`.threadlist_mes` 摘要、`.threadlist_foot li.mr a[href*=forumdisplay]` 分类（带 `#` 前缀）、`a[href*=viewthread]` 详情链接（相对） |
| 详情 | `.view_tit`（`<em>[分类]</em>` + 标题，标题要用 `@ownText`）、`.tag-required-vt-tags`、`.display.pi.pione .message`（首帖正文，附件列表 `ul.post_attlist` 有时在其内）、`.authi .mtit .z a`（楼主） |
| 附件 | `ul.post_attlist li.b_t.p5`；已购/免费 = `<a href="forum.php?mod=attachment&aid=<base64签名>&mobile=2" id="aidNNN">`；未购 = `<a href="forum.php?mod=misc&action=attachpay&aid=NNN&tid=TID&mobile=2" class="dialog">`；名称在 `<span class="link f_b">`，另有 `售价: <strong class="xi1">N 金钱</strong>`、`N KB, 下载次数: N` |
| 购买 | GET `forum.php?mod=misc&action=attachpay&aid=X&tid=Y&mobile=2`（弹窗含 `name="formhash"`、售价/购买后余额）→ POST `forum.php?mod=misc&action=attachpay&tid=Y&mobile=2`，body `formhash=FH&referer=<enc base>&aid=X&paysubmit=true&autodl=&buyall=&submit=购买附件` → `<div class="jump_c"><p>附件购买成功</p>`；**购买后必须重抓帖子页**才拿得到带签名的直链 |
| 搜索 | POST `search.php?mod=forum&mobile=2`，body 需 `formhash`（先 GET 搜索表单页取，缓存 6h）+ `srchtxt` + `searchsubmit=yes`；`srchfid=7_18_24_14_29_39`（**下划线分隔**）可限定小说区（实测结果全在 fid 7/18/24）；302 到 `search.php?mod=forum&searchid=NNN&orderby=dateline&ascdesc=desc&searchsubmit=yes&mobile=2`，翻页 `&page=N`；缺 formhash 报「搜索页面已过期」；Discuz 源码有 `searchctrl` 洪水限制与 `maxspm`（**未探测具体值**）→ 本地节流 30 秒（不同关键词之间，可在面板切 15/30/60/120） |

### 15.2 本次新坑（K16~K24）

**K16 沙盒自写 HTTP 客户端必须逐条解析 Set-Cookie**
自己用 socket+ssl 写带 cookie jar 的客户端时，若响应头里多个 `Set-Cookie` 只保留第一个，会丢掉 `server_session_*` 与 `u52q_2132_seccode`，表现是**验证码怎么填都报「验证码填写错误」**（其实码是对的，是会话没带上）。改成按 `\n` 逐条处理后一次登录成功。另：同一路径的验证码图片会被缓存，刷新后要确认拿到的是新图（`misc.php?mod=seccode&action=check` 可先校验再提交）。

**K17 已购买附件的 attachpay 页没有 formhash**
对**已购**附件 GET attachpay 页，返回的是「提示信息」跳转页（`div.jump_c` 文本「您已购买过此附件，无需重复购买，现在将开始附件下载」），**没有表单**。购买函数若只判 formhash 就会误报「未取到 formhash」。正确做法：取不到 formhash 时先判登录页，再抽 `div.jump_c` 文本，含「已购买」则返回 `already:true`，按钮回「该附件已购买，无需重复购买；请下拉刷新详情页后下载」。双端实测（aid 951884 / tid 486139）走该分支，**零花费**。

**K18 文件源 `downloadUrls` 绝不能为空**
`ruleBookInfo.downloadUrls` 为空 → `loadWebFile` 抛 `NoStackTraceException("下载链接为空")` → **详情页直接解析失败**；而且空串经 `getAbsoluteURL` 会变成书籍页 URL（bogus）。兜底方案：未购买 → 返回第一个附件的购买页 URL；无附件 → 返回书籍页 URL；两者都**不带 `type` 选项** → App 显示「文件不支持：<name>」（不会假装能下载）。

**K19 附件直链必须带 URL 选项 `{"type":"txt"}`**
`WebFile.name` 由 `UrlUtil.getFileName(analyzeUrl)` + `normalizeWebFileName(name, analyzeUrl.type, replaceExistingSuffix)` 决定；不给 type 时 `forum.php` 路径后缀属 `unExpectFileSuffixs` → 走 HEAD（**不带 Cookie**）→ null → 回落「书名 作者：X」且 `isSupported` 失败。写法 `<直链>,{"type":"txt"}`（`paramPattern = \s*,\s*(?=\{)`）。实测免费/已购附件直链返回 `application/octet-stream` + `content-disposition: attachment; filename*=UTF-8''…`，内容为 UTF-8 TXT。

**K20 `<usehtml>` 简介 + 购买按钮**
- intro 必须以 `<usehtml>` 开头、末尾 `</usehtml>`（`html = intro.substring(9, lastIndexOf("<"))`），TextView 渲染，支持 `<div>/<b>/<br>/<hr>`。
- 按钮：`<button>名称@onclick:JS</button>`（`TextViewTagHandler` 按 `@onclick:` `split(limit=2)`）。
- 点击链路：`BookInfoViewModel.onButtonClick` → `source.evalJS(click)`，**`java` 被覆盖为 `SourceLoginJsExtensions`**（不是 BaseSource）→ 用 `java.getSource()` 取源、`java.toast()` 提示、`java.refreshBookInfo()` 刷新详情页。
- onclick 串**禁裸 `<`、禁 `&&`**（会被 HTML/TextView 解析吃掉）；本例用 `String.fromCharCode(39)` 造引号，逻辑与拆成嵌套 if。
- 布局：`【简介】… <hr> 【附件 N 个】（当前金钱：X）` + 每个附件的「文件名 / 大小 / 下载次数 / 售价 / 状态」，未购才出按钮。

**K21 规则字段名是 `lastChapter`**（`lastChapterTitle` 会被两端静默丢弃）；列表页时间用 `updateTime`（`.mtime@text`）。

**K22 `##` 正则切分是 Java `split("##")`**
`##^###` 会被切成 regex=`^` / replacement=`#`（列表 kind 显示成 `##刘备文`）→ 必须写 `##^#+##`。

**K23 详情页字段细节**
标题用 `.view_tit@ownText`（否则带 `[分类]` 前缀）；简介只取首帖 `.pione .message`、在 `ul.post_attlist` 处截断、去掉 `<i class="pstatus">`，否则会混入附件块与后续楼层；kind = `.view_tit em` + `.tag-required-vt-tags`（去 `#`、空格连接、` / ` 拼接）；wordCount 取附件大小。

**K24 面板不放账号密码框**（登录页有图形验证码）→ 改「打开登录页（内置浏览器）」(`java.startBrowserAwait` + 回来自动 `SXS_pCheck`) + 「检查登录状态」+「退出登录」；`WebViewActivity.onPageFinished` 会把 WebView Cookie 同步进 CookieStore，所以内置浏览器登录后规则请求即已登录。

### 15.3 实现要点（jsLib 55 函数）

- 变量（`source.getVariable()` JSON）：`host / hosts / autobuy / gap / pub / ms / user / group / money`；`SXS_setVar` 双通道（`setVariable` → `putVariable`）。
- 附件：`SXS_attList(html)` 解析出 `name/aid/url/pay/price/size/dl`；`SXS_buy`（含 K17 的 already 分支）；`SXS_downloads`（已购/免费直链 + `,{"type":"txt"}`，未购/无附件兜底）；`SXS_intro` / `SXS_buyClick` / `SXS_clickBuy`（K20）。
- 搜索：`SXS_fetchFormhash(java, src, cache)` + `SXS_search(java, src, key, page, cache)`（formhash 缓存 6h、searchid 按关键词缓存 900s 供翻页、命中「搜索页面已过期」清 formhash、站点洪水文案只 toast 不重试、无 searchid 但有 `threadlist` 时回退返回 POST URL）。
- 发现：`exploreUrl` 81 行静态 JSON（6 个版块标题行 `url:''` 全宽 + 每版块 4 个排序入口 basis 0.24 + 主题分类入口 basis 0.31），per-kind `url` 写 `@js:SXS_furl2(java,'7','','dateline')`（请求时求值、跟随线路、`{{page}}` 照常替换）。
- 面板：`loginUi = @js:SXS_rows(source)`（12 行：状态行、打开登录页、检查登录状态、退出登录、自动购买开关、搜索间隔、发布页输入框、一键获取网址路线、测试延时、3 个域名按钮），按钮 action 由 `SXS_act(body)` 生成 IIFE（在外层作用域取 `cache`/`cookie` 再显式传参，**E 版必需**），每个 action 都 toast + `java.reLoginView(true)`。

### 15.4 验证记录（261231）

- LT：`debug_source` 关键词「斗破」→ 20 条；详情（已购）intro 含【附件 1 个】/大小/下载次数/售价/状态：已购买，`downloadUrls` 直链 + `,{"type":"txt"}`；详情（未购 tid=486392）intro 含「状态：未购买」+ 购买按钮，`downloadUrls` = 购买页 URL；`eval_js` 走已购附件购买链路返回「该附件已购买，无需重复购买」（零花费）；`SXS_search(java,source,'斗破',2,cache)` 翻页 URL 正确、page1/page2 各 20 条首条不同；`check_source` 1/1。
- E：WS 1126 详情（已购/未购）、发现 17 条、搜索 20 条全通过；未登录时全部规则优雅降级（intro=「未登录：请先在书源「登录界面」登录」、列表 0 条、无 JS 报错）。

---

## 16. 案例：老王论坛（laowang96gikg.com，261231）—— Discuz X3.4 PC 模板 + tncode 滑块登录 + 自定义搜索

> 成品：`examples/老王论坛_laowang96gikg.com.json`（bookSourceType=3 文件源，~50KB，jsLib 前缀 `LW_`，分组「写源」）
> 双端：LT 1122 / E 1125 保存回读 0 diff；LT check_source 1/1、LT `debug_source`（搜索/发现/详情/购买/签到状态/线路测速）全通；E WS 1126 发现页 32 条通过（E 未登录：搜索 0 条、详情优雅降级「未登录」）

### 16.1 站点档案（和 §15 尚香书苑的主要差异）

| 项 | 老王论坛 | 尚香书苑（§15） |
|---|---|---|
| 程序/模板 | Discuz! X3.4 **PC 模板**（`template/laowang`，style_26；**没有手机模板**，`?mobile=2` 也回 PC/登录页） | Discuz X3.4 手机模板 |
| 入口 | `laowangp7lqc5.com` 是**纯 JS 跳转页**：`<script>window.location.href="https://laowang96gikg.com/"</script>`（67 字节，无标题） | 直达 |
| 根路径 `/`、`/index.php` | **年龄门页**（`老王論壇` 中文警告 + `is_agree=1` cookie 的 `agree()`）；**没有 discuz_uid** → 登录状态检查必须用 `forum.php`（或 `index.php?…` 以外的任意论坛页） | index.php 正常 |
| 永久地址 | `laowang.vip`（大陆需翻墙；沙盒 TCP 直连超时）；地址发布邮箱 `laowang@laowang.vip`（发任意邮件自动回最新域名）；地址发布贴 `/thread-2163-1-1.html`（需登录），**游客可读文本版 `/archiver/?tid-2163.html`** → 可在“一键获取网址路线”里兜底解析 | 发布页 sxsy.pw（HTML 内 CONFIG） |
| 站点功能区 | 小说区：`48 文本小说下载`（16 主题分类）、`511 原创连载区`（12）、`512 目录索引区`（无附件，不收）、`1057 AI小说下载`（11）；§16 只收 48/511/1057 三个文本版块 | 6 个小说版块 |
| 搜索 | **自定义系统 `/search/s.php`**（不是 search.php）：GET `q=&f=subject&fid=48`（`f` 可选 author/subject/_all），**翻页 `&p=2`**（不是 page），登录后才能搜（未登录页面显示「错误：请先登录后再使用搜索功能」）；结果 `.result-item` | Discuz 原生 search.php + formhash + searchid |
| 详情页 | `h1.ts > span#thread_subject`（纯标题）；`h1.ts a@text` 是 `[分类]`；首帖 `<td class="t_f" id="postmessage_{pid}">`；分类信息表 `div.typeoption`（来源/资源大小/更新状态/章节范围/文章作者/解压密码） | `.view_tit` 等 |
| 附件 | `<div class="pattl"><ignore_js_op><dl class="tattl">`… `<p class="attnm"><a href>`；**未购 = `action=attachpay&aid=&tid=`**，已购/免费 = `mod=attachment&aid=<base64签名>`（带 1 小时左右时效 token）；售价 `售价: <strong>2 软妹币</strong>` | `ul.post_attlist` |
| 签到 | `/sign.php` → `plugin.php?id=k_misign:sign`（**k_misign** 插件，不是 zqlj_sign）；已签到状态特征：**`operation=qiandao` 链接消失 + 出现 `class="btnvisted"`** | zqlj_sign |
| 人机验证 | **tncode v2（滑块拼图）+ dz_fp 指纹**：登录、签到、搜索(?)/评论等敏感动作都会回「验证页面」 | 登录图形码 |

### 16.2 ★ 本站最硬的一个坑：tncode v2 滑块验证（登录/签到都绕不过）

**现象**：`POST member.php?mod=logging&action=login&loginsubmit=yes&loginhash=XX` 不带验证凭证 → 跳转页 `请先点击验证`（`id="messagetext" class="alert_error"`）。登录表单里有一个隐藏域 `name="clicaptcha-submit-info"`，**由 tncode 成功后写入**。

**机制（读 `/captcha/tn_code.js` 得到，可完全脚本化）**：

1. 验证页里 `div.tncode` 触发 `tncode.init()`，读图 `GET /captcha/tncode.php?t=<rand>`。
2. 返回的是一张 **240×450 WebP**（`RIFF....WEBP`，尺寸 240×(150×3)）：
   - y 0~149 **带缺口/描边的拼图背景**（里面还画了一个**干扰描边**）；
   - y 150~299 **拼图块 sprite**（50 宽，块体可超 50×150，非黑像素即块体）；
   - y 300~449 **干净背景**。
   - 正确落点 = 用 sprite 的非黑像素块在「干净背景」上做 SAD 模板匹配，取最小值的 x（`mark_offset`）。1440 内实测误差 0，`tn_r` 与之一致即可（服务端容差足够）。
3. `check.php` 的 POST 体由 `generateSecurePayload(trackData, markOffset)` 生成（**直接抄 tn_code.js 里该函数**，用 node 跑即可）：
   - `trackData`: `[{x,y,t},…]`（mousedown 起点 t=0，随后每次 move 记录 clientX/clientY/毫秒），**要求 `last.x - first.x == offset`**；
   - `trackStr = JSON.stringify(trackInfo)`（points/totalTime/totalDist/avgSpeed/maxSpeed/minSpeed/speedVar/dirChanges/finalX）
   - `track = base64(XOR(trackStr, hmacSecret='GWDiugh398huiw0ioOYGd0934hew'))`
   - `sign = FNV-1a(trackStr + ts + offset.toFixed(2) + secret)`
   - POST `tn_r=…&track=…&ts=…&sign=…` → 200 文本 `<32位hex>_ok`（失败会回 `error_invalid_sign` / `error_track` / `error`）。
   - ★ 用 node 一行的 `console.log` 输出会污染 payload（第一版就是 `check resp: error_invalid_sign`，因为把「加密计算」这行日志也当 body 发了），输出前把 console.log 置空。
4. 拿到 `*_ok` 后把它填进 **`clicaptcha-submit-info`**（登录表单）→ 再 POST 登录即成功。

**验证页通用流程（签到也一样）**：
- 调签到链接 `plugin.php?id=k_misign:sign&operation=qiandao&formhash=xx&format=empty` → 返回 `<title>验证页面</title>`，里面有
  `<form method="POST" id="v2_captcha_form" action="<同一 URL>">` + `input#clicaptcha-submit-info` + `input#browser_fp(hidden, value=no_js)`；
- 同一会话里 `tncode.php` → 求 offset → `check.php` → 得 token → POST 该 form（`clicaptcha-submit-info=<token>&fingerprint=<fp>`）→ 成功回签到页。

**书源里怎么用**：书源**不做滑块**（Rhino 下不现实）——「每日签到（含滑块验证）」按钮：先 `LW_signInfo` 看是否已签；未签才 GET 一次 `operation=qiandao` 链接，命中「验证页面/tn_code/滑块」→ `startBrowserAwait(plugin.php?id=k_misign:sign)` 让用户在内置浏览器里点签到+拖滑块，返回后 `LW_signInfo` 再判一次并 Toast。
**登录**同理：登录面板只放「打开登录页（内置浏览器）」（登录表单带滑块，账号密码框无意义）。

### 16.3 本站其它踩到的点

1. **`isLoginPage` 不要用「页面含 `mod=logging`+`action=login`」当判据**：本站页头/页脚模板里带着这些链接，`attachpay` 的「您已购买过此附件…」跳转页因此被误判成未登录（`LW_clickBuy` 返回「未登录，无法购买」）。改成只有 `id="loginform"` 或 `id="messagetext"` 且文案含 尚未登录/请先登录/需要登录 才算。
2. **列表页（发现/论坛）分类行**：`tbody[id^=normalthread_]`（`stickthread_` 置顶帖是公告，直接不收）；`a.xst` 标题（`href` 在排序/筛选页会是 `forum.php?mod=viewthread&tid=..&extra=..`，`bookUrlPattern` 必须两种都收）；分类 `em a@text`（可能是 `其他/无` 这种复合，截到第一个 `/` 前）；楼主 `i.z a@text`；最后回复时间 `span[title]@title`；`span.dean_view/dean_reply` 是查看/回复。
3. **搜索页结果结构**：`.result-item.uid_hidden_{uid}`（可见）与 `.uid_show_{uid}.result-item`（黑名单占位，`display:none`、**无 h3**）成对出现 → `bookList` 用 `.result-item[class*=uid_hidden_]` 过滤掉占位块；`h3.result-title a` 文本带 `1. ` 序号前缀与 `<span class="result-relevance">[相关度：100%]</span>` 尾巴，名字要 `replace(/^\s*\d+\s*\.\s*/,'')` + 去 `[相关度…]`；`em` 是关键词高亮（取 text 无影响）；meta 文本「板块: xxx 作者: xxx 发表时间: yyyy-mm-dd」——用 `.result-meta@text` + 正则取。
4. **文件类型/图片附件**：`原创连载区` 很多帖是**正文插图附件**（`<img id="aimg_123" class="zoom">` + tip 里「下载附件」，`href=...mod=attachment&aid=...&nothumb=yes`），如果不过滤会被当成 11 个「下载附件」书源项。解决：`parse(block)` 里遇到 `id="aimg_"` / `class="zoom"` 直接 return，名字是图片后缀（png/jpg/jpeg/gif/webp/bmp）也 return；且**兜底的 `<dl class="tattl">`/全页 anchor 回退只在页面没有 `<ignore_js_op>` 时跑**（否则图片帖会被回退分支救回来）。
5. **下载直链**：`mod=attachment&aid=<base64>`（带时间戳签名，**每次打开详情页现取**）——`downloadUrls` 给 `<直链>,{"type":"txt"}`（zip 就 `zip`）；**未购 → `attachpay` 页面 URL 兜底**（不带 type，App 显示「文件不支持」）；无附件 → 返回书籍页 URL。
6. **购买**：`attachpay` 页是 POST 表单（`formhash`/`referer`/`aid`/`paysubmit=true`），POST 后回「附件购买成功，开始下载…」，**购买后必须重抓帖子页**才拿到带 signed `aid` 的直链；**已购再点 attachpay → 「您已购买过此附件，无需重复购买…」跳转页（无 form，也无 `id="loginform"`）** → 判 `id="messagetext"` + 文案含「已购买」→ 返回 already。自动购买默认关，面板可切。
7. **搜索节流**：本地 30 秒（不同关键词之间，可切 15/30/60/120），落空时 searchUrl 返回裸 `/search/s.php`（0 结果 + Toast「搜索间隔保护」）；`check_source` 刚搜完会占住这个窗口——紧接着用别的关键词 debug 会看到 0 条，**等 30s 再试**即可（不是规则坏）。
8. **域名池**：`['laowang96gikg.com','laowangp7lqc5.com','laowang.vip']`；`LW_probe` 要处理「纯 JS 跳转页」——正文只有 `window.location.href="…"` 时 `ok` 仍置 true 并带 `jump`，`pUse` 时把 host 记成真实域名；`laowang.vip` 沙盒超时记 `-1`。「一键获取网址路线」先抓发布页输入框 URL，解析不到再去 `archiver/?tid-2163.html` 找 `laowang` 域名（能拿到 laowang.vip），再合并内置线路。
9. **签到状态判据**：登录后签到页 `discuz_uid != 0`；未签=有 `id=k_misign:sign…operation=qiandao` 链接；已签=无该链接且页面含 `btnvisted`（`今日已签` 文案也可，但以 btnvisted 主判）。
10. **签到成功后**（261231 实测）页面变 `btnvisted`，次日 `LW_signInfo` = `{ok:true,uid,fh,hasLink:false,signed:true}`。
11. `index.php` 是年龄门 → `LW_pCheck` 的 `discuz_uid` 从 `forum.php` 取；昵称从 `home.php?mod=space&uid=<uid>` 的 `<title>xxx的个人资料…</title>` 或 `<h2 class="mt">\n名字</h2>`；软妹币 `<em>软妹币</em>8133`。
12. UA 用 **桌面 Chrome UA**（PC 模板）；header 用静态 JSON（`UA + Accept-Language`），不把 `@js:` 放 header（`source_lint.py` G2 会判非法 JSON）。
13. jsLib 里出现「带引号的正则字面量」会被 `source_lint.py` 的 G7 括号扫描误判成顶层 return（它不认正则）→ 正则里用 `\x22`/`\x27` 代替 `"`/`'`，`\/\/` 写成 `[\x2f][\x2f]`，即可过门禁。
14. `LW_pLines` 里引用规则作用域 `result` 在 eval_js 里不存在 → `try{res=result}catch(e){}` 包一层，真机按钮里照常拿到登录面板输入值。

15. **内置浏览器登录返回：别按系统返回键，要点右上角 ✓**（261231 夜修）。Legado / Legado-E 的 `WebViewActivity` 按返回键走 `finish()` → `SourceVerificationHelp.checkResult()` 把结果置空 → 阻塞里的 `java.startBrowserAwait()` 抛 `NoStackTraceException("验证结果为空")`；旧代码 catch 后又调 `java.startBrowser` **重开登录页**，表现就是「登录完仍显示未登录 → 再点登录又要重新登录」死循环。修法：catch 只 Toast「浏览器已关闭，正在检查登录状态…」直接进 `LW_pCheck`，不再重开；首页 Toast 明确写「完成后点右上角 ✓ 返回（不要按返回键）」（✓ 走 `saveVerificationResult` 才会把结果回传）；`LW_pCheck(java, cookie)` 未登录时用 `cookie.getCookie(base)` 查 `_2132_auth=`，区分「没拿到 Cookie」与「有 Cookie 但登录态无效」两种提示。注意 `LW_act` IIFE 里 `var k=cookie` 是闭包变量，函数体内没有全局 `cookie`，按钮 action 必须写 `LW_act('return LW_pLogin(java,k);')` / `LW_act('return LW_pCheck(java,k);')`。

16. **E 版 WebView 登录后「有 Cookie 但登录态无效」的诊断与 Cookie 粘贴兜底**（270101）。`LW_pCheck` 未登录时把 Cookie 里的 auth 值/saltkey/页面长度/是否登录表单页放进 Toast（例：`auth=… ; saltkey=y3rn4uYM ; 页长=201744 ; 表单=false`）：页长 201744 正是游客 forum.php 的长度，说明「有 auth 但被当游客」。Discuz X3.4 `setloginstatus()`：`auth = authcode(password\tuid)`（cookietime 为 0 时是会话 Cookie；ENCODE 后 92 字符，uid 7 位时 base64 88 字符，若含 `+`/`/` 会被 PHP setcookie 写成 `%2B`/`%2F` 变 96 字符；服务端会 urldecode，`%XX` 形式照常有效）；密钥 = md5(authkey . saltkey)（实测：有效 auth 把 saltkey 改错 → `discuz_uid = '0'`，两者必须配对）。若内置浏览器回来的 cookie 仍无效，用面板「Cookie（可选）」文本框 + 「保存 Cookie」按钮兜底：`LW_pCookie` 读 `result.get('Cookie（可选）')`（`result` 只在按钮 eval 作用域有，jsLib 里要 try 包一层）→ 去掉 `Cookie:` 前缀 → `cookie.setCookie(base, v)` → `LW_pCheck`。另把 `discuz_uid` 正则改成同时接受单/双引号。

### 16.4 验证记录（261231）

- LT `debug_source`：搜索「诛仙」20 条（书名/作者/分类/简介/链接均正确）；发现 `fid=48&filter=author&orderby=dateline` 32 条→去重 30 条，第 2 页 + 按 typeid=599 第 2 页均 32 条；详情（未购 386461）intro / 附件信息 / 购买按钮 OK，downloadUrls=attachpay 兜底；详情（免费 3470400）直链 `…aid=…,{"type":"txt"}`；详情（已购 3474197）直链 + type；`LW_clickBuy` 实际喝道 1 次真购买（2 软妹币）→「购买成功，详情页已刷新」；已购再点 →「该附件已购买…」；`LW_signInfo` 未签/已签两态、`LW_pSign`、`LW_pPing`（96gikg 499ms / p7lqc5 1691ms(JS跳转) / laowang.vip -1）、`LW_pLines` 均通过；`check_source` 1/1。
- E WS 1126：发现页 32 条通过（E 无 Cookie → 详情「未登录」降级、搜索 0 条）。
- 双端 LAN 1122/1125 保存，canonical JSON 回读 0 diff。


### 15.5 261231 追加：登录界面「每日签到」按钮（站点插件 `sx_signin`）

**插件事实（实测，LT eval_js）**
- 签到页：`plugin.php?id=sx_signin:index`（手机模板插件页；首页顶部还有 `div#signin-mbar`「今日未签到 / 连续 N 天 · 本月 x/y 天 / 去签到」）
- 页面内嵌 `window.SIGNIN = {"ajax":"…/plugin.php?id=sx_signin:ajax","formhash":"…","signed":0|1,"makeup":1,"creditTitle":"金钱","today":20270101,"captcha":1,"captchaUrl":"…/plugin.php?id=sx_signin:captcha","makeupCost":10,"makeupUsed":0,"makeupLimit":3,…}`
- 状态锚点：`#signin-status-text`（今日已签到 / 今日未签到）、`#signin-streak`（连续天数）、`#signin-total`（累计天数）、`#signin-today-count`（今日签到人数）
- **签到接口**：POST `plugin.php?id=sx_signin:ajax`，body `op=signin&formhash=<formhash>&seccode=<4 位验证码>` → JSON：`code:0` 成功（`data` 带 streak/total/credit）、`code:2` 今日已签到、`code:11` 验证码错误（msg「验证码错误，请重新输入」）。**验证码必填**（`<input id="signin-seccode" maxlength="4">`），所以纯规则一键签到走不通
- **补签**：`op=makeup&formhash=<formhash>&ymd=YYYYMMDD`，10 金钱/次、每月最多 3 次（`SIGNIN.makeupCost / makeupLimit / makeupUsed`）

**书源实现（jsLib，55→60 个 SXS_ 函数）**
- `SXS_signInfo(java, src)`：拉签到页 → 优先 `JSON.parse(window.SIGNIN)` 取 `signed / formhash / captcha`，再用 `#signin-status-text` 兜底判已签（**不要对整页 `indexOf('今日已签到')`**，页面其它区块可能出现同样文字）；取 `#signin-streak / #signin-total`；成功后把 `{d:YYYYMMDD, s:0|1, streak, total}` 写进书源变量 `sign`
- `SXS_pSign(java)`：先查状态 → 已签到只 toast「今日已签到（连续 N 天，累计 M 天）」；未签到且 `captcha=0` 时直接 POST ajax 签到（站点将来关验证码时可用）；否则 `java.startBrowserAwait(签到页, '每日签到')` 走内置浏览器人工输验证码点「签到」，返回后复查并 toast「签到成功（连续 N 天…）」/「仍未签到」
- 面板行：「每日签到（需验证码）」放「退出登录」后（半宽，与「自动购买」成对）；状态写变量后按钮文字按当天变「今日已签到（连续 N 天）」（`SXS_today()` 判日期）
- 验证：node mock 单测 4 分支（已签到只提示不开浏览器 / 未签开浏览器后复查成功 / 未签复查仍未签 / 未登录页）全过；LT 真机 `SXS_signInfo` 实测 `{ok:true,signed:0,captcha:1,status:"今日未签到",streak:"1",total:"26"}`；POST 错验证码实测返回 `{"code":11,"msg":"验证码错误，请重新输入"}`（无误伤）；双端 LAN 1122/1125 保存回读一致

## 17. 案例：SexInSex 色中色论坛（sexinsex.net，270101）——Discuz! 6.0.0 PC 模板 + 自研 ccp PoW + 游客可读性由 UA 决定

> 成品：`examples/SexInSex_sexinsex.net.json`（bookSourceType=0，帖子=书、分页=章节、楼层=正文）。

### 17.1 站点档案（实测）

- Discuz! **6.0.0**（不是 X 系列！），桌面主题为自研 "ec"（绿色田园）+ 手机风格 styleid=27（移动 UA 访问会被页内 JS 重定向到 `?styleid=27`）。
- 主域名 `sexinsex.net` / `sis.xxx` 在国内被握断（sandbox 与手机直连均 Connection reset）。发布页 **`https://1r2r3r.com/`**（同源备用 sshuba.com；注意 `a.1r2r3r.com` 是论坛而 `1r2r3r.com` 是发布页）。
- 镜像规则：官方型域名 `1x2x3x.com`（x∈{c,f,k,r,g,q,y,u,s,z,m,h,x,v…}，可 4 段如 1u2u3u4u.com），**任意前缀子域名直达论坛**（a.1c2c3c.com、bbs.1c2c3c.com…）；发布页 updateList 里还有大量第三方命名镜像域名与 174.127.195.x IP 段（多为反代，不稳）。
- 实测手机可达：a.1c2c3c.com、a.1f2f3f.com、a.1k2k3k.com、c.1r2r3r.com、1c2c3c.com、1f2f3f.com、1k2k3k.com、1g2g3g.com、1y2y3y.com（1q1q1q.com 是论坛但 archiver 探测失败）。

### 17.2 ★ 新坑 K25：UA 决定游客可读性（先换 UA 再下结论）

- 手机默认 UA（Chrome/152）访问 `viewthread`/部分版块一律返回 567 字节「您还没有登录，请登录后再尝试访问」墙页；换成桌面 **Chrome/131 + Accept/Accept-Language** 头后，游客能直接读 thread 页（版块列表仍按用户组权限：大多数版块「访问条件: 支持 > 1」）。
- 诊断教训：**用 firecrawl / 默认 UA 抓到的"墙页"不代表结构需要登录**。本轮最初以为全部帖子都要登录，换 UA 后发现游客可读，规则全部不用降级通道。
- 结论：对 Discuz 站先固定 `header` 里的桌面 UA（本源 Chrome/131），再判断游客权限。

### 17.3 ★ 新坑 K26：登录页自研 ccp PoW（SHA-256 前 N 位为 0）

- `logging.php?action=login` 首次访问返回 2.5KB 安全验证页：`var B="<epoch>.<rand>",N=16`，浏览器脚本暴力枚举 C 使 `sha256(B+"."+C)` 前 N 位为 0，写 cookie `ccp=<B>.<C>;path=/;max-age=14400` 后 `location.replace` 重进。
- Rhino 求解（jsLib `SIS_powSolve`）：`java.digestHex(B+'.'+C,'SHA-256')` 循环，实测 ~3.7k 次命中（128ms）；`SIS_powOk` 支持非 4 倍数位数的半字节判断。求解后 `cookie.setCookie(base,'ccp=...')` 再 GET 一次即得登录表单。
- ★★ **Rhino Java/JS 字符串严格比较陷阱**：`java.digestHex` 返回的是 Java String，`String(hs)` 之前 `hs.substring(0,4)==='0000'` **恒 false**（对象身份比较）→ 表现为「永远求解不到、白跑几十万次」。必须先 `String(hs)` 再比较。（与「Rhino-JavaString 正则替换歧义」同族，但这次坑在 `===`。）

### 17.4 ★ 新坑 K27：Discuz 6 登录 POST 必须 Referer/Origin，否则静默失败

- `POST logging.php?action=login`（body：`formhash&referer=index.php&loginfield=username&username&password&questionid&answer&cookietime=2592000&loginmode=&styleid=&loginsubmit=true`）**不带 Referer/Origin 时**：响应 200、无任何错误文案、直接回显登录页、`cdb3_sid` 被换新 —— `submitcheck` 静默失败。
- 补 `Referer: <登录页URL>` + `Origin: https://<host>` 后才走验证：错误文案「用户名无效，密码错误或安全问题回答错误，您可以有至多 5 次尝试」（失败 5 次会触发图形验证码，须转内置浏览器）。
- 诊断手段：MCP `set_http_log_recording(true)` + `get_http_log(id)` 对比两次请求头，一眼定位。
- 登录态检测：`memcp.php`（游客=567B 提示页；会员=控制面板页），面板用 `SIS_whoami` 抓「欢迎您：xx / uid / 用户组」。

### 17.5 Discuz! 6.0.0 PC 模板结构（与 X3 差异大）

- 版块列表：`table[summary="forum_<fid>"]`，行 tbody id = `normalthread_<tid>` / `stickthread_<tid>` / `tgfold_<tid>`（三级置顶）；标题 `span#thread_<tid> a`；作者 `td.author cite a`；分类标签 `th em a`；回复/查看 `td.nums`；最后发表 `td.lastpost em a`；分页 `div.pages` 内 `a[href^=forum-<fid>-]` + `a.next`。
- 详情页（viewthread）：面包屑 `#nav`（`»` 分隔，末段=标题）；`<h1>` 内 `<a href=forumdisplay...typeid=N>[分类]</a> 标题`；每楼层 `table id/summary="pid<pid>"`：`td.postauthor cite a`=作者、`div.postinfo strong`="N楼" + `发表于 日期`、正文 `div#postmessage_<pid>.t_msgfont`（**可能嵌套一个同 id 的内层 div**）；分页 `div.pages` 的 `<em>&nbsp;总页数&nbsp;</em>`（**请求超出总页数的页码会被钳制到末页**，故目录按 em 生成不会越界）。
- 正文提取用 **div 平衡扫描**（`SIS_divBlock`）而不是非贪婪正则（嵌套 quote div 会截断）；剔除 `fieldset>(本帖最近评分记录)`、`p.posttags`(相关标签)、`div.notice`(附件提示)、`span.postratings`(感谢按钮)。
- archiver 兜底：`archiver/?tid-<tid>.html` / `archiver/tid-<tid>-page-N.html` 游客可读（但 fid 列表页要登录），已写进注释备用。

### 17.6 权限模型与发现页

- 逐版块探测（80 个）：游客仅 9 个版块可列表：123 建议帮助、386 15秒GIF、369 我的私密趣事、364 压力释放吐槽馆、25 亚洲无码、58 亚洲有码薄码、229 欧美无码原创、466 亚洲无码原创、450 BT AI 无码；**其余全部需登录（支持>1）**，搜索也 login-only（`search.php?srchtype=title&srchtxt=<kw>&searchsubmit=yes`，GET）。
- 用户明确要求：**发现页只放游客可读版块**（3 组 9 按钮），登录后其它版块自行浏览器浏览 —— 避免"发现列表大量为空"。
- 官方 `check_source` 必报「搜索失效」＝游客禁搜所致（预期，非规则错误）。

### 17.7 面板与线路（沿用尚香书苑模式）

- loginUi=`@js:SIS_rows(source)`（jsLib 显式传参风格）：状态行、用户名/密码/安全提问(select)/回答、账号登录、内置浏览器登录、检查登录状态、退出登录、发布页输入框、一键获取网址路线、测试延时、各线路按钮（ms 前置）。
- 按钮动作统一 `SIS_act()` IIFE 包裹：外层取 `cache/cookie` 为 c/k **显式传参**（jsLib 函数体内取不到作用域绑定，本轮 pLogin 首版直接引用全局 `cookie` 在 action 环境抛 ReferenceError → 需把 cookie 作为参数传入）。
- 发布页解析只收官方型域名：`<ul id="home">` 链接 + `[a.1c2c3c.com]` 方括号专属地址 + `1x2x3x` 官方域名链接，排除第三方命名镜像，避免按钮爆炸。
- 测速探针用 `/bbs/archiver/`（5.9KB）而非 index.php（561KB），判据含 Archiver/SexInSex/Discuz。

### 17.8 验证记录（270101）

- source_lint 全通过；LAN 1122/1125 保存回读 27 字段（仅服务器字段差）。
- LT `debug_source`：发现（123/386/25/58/229/466/450/364/369 全部 23~32 条）→ 详情（书名/作者/分类/简介/共N页）→ 目录（单页→「正文」，42/44/48/181/1137 页→逐页章节）→ 正文（楼层/作者/时间/图片/引用完整，评分记录与相关标签已剔除）全链路通过；墙帖正文降级为「【本帖需要登录】…」提示。
- E WS 1126：发现/详情/目录/正文同链路通过（369 版块 25 书、26 章目录）。
- 未验证：登录成功路径（无账号）、登录后搜索结果页结构、发布页按钮真机交互。

### 17.9 270101 补验：真账号登录 + 权限分级（K28~K30）

- 测试账号（yayiayi / LEVEL 1 未达合格）走面板同路径 `SIS_pLogin` 一次成功：ccp PoW → formhash → POST（Referer/Origin）→ CookieStore 出现 `cdb3_auth=` / `cdb3_invp_lr=<uid>_<日期>`。**登录判定必须 whoami 优先**：登录页 CSS 里就有 `#seccode` 字样，`indexOf('seccode')/indexOf('验证码')` 会把成功响应误判成「需要验证码」（K28——判验证码只认强特征：请输入验证码/验证码错误/seccodeverify/name="seccode"）。
- `SIS_whoami` 锚点（ec 主题）：用户名 `a.ec-user-name[title=]` 或 `memberinfo_avatar` 里 `space.php?action=viewpro` 链接文本；用户组 `用户组:</label><font>…</font>`；UID `UID:</label> N`。 memcp.php 无「欢迎您」文案。
- 权限分级（K29）：登录 ≠ 全通——LEVEL 1 可浏览多数版块（383/185/186 等），部分版块仍墙（71）；**搜索按用户组放行，LEVEL 1 无权搜索**（`您所在的用户组(LEVEL 1(未达合格))无法进行此操作`），故 check_source「搜索失效」是权限问题非规则问题；墙页要区分「未登录」与「用户组权限不足」两种文案（`SIS_isGroupWall`：您所在的用户组 + 无法进行此操作/访问条件）。
- 简介兜底（K30）：无简介帖的 `<meta name="description">` 是「标题 - 版块 - SexInSex! Board」SEO 兜底，不能当简介用——判断含 `SexInSex! Board` 或 ` - ` 时改取首楼 `postmessage` 文本（前 220 字）。
- 状态：LT debug（383 登录后列表 19 条 → 详情/目录/正文）+ E WS（369 游客 25 书 57 章正文）通过；check_source 因测试账号组无搜索权保持「搜索失效」（预期）。

### 17.10 270101 增补：色中色小说插件「查看全书目录」（novelnav / book.php）

- 色城原创/转帖小说帖页会被站方插件注入 `novelnav` 块：`<a class="nn-bookbtn" href="book.php?tid=<tid>">查看全书目录</a>《书名》全部章节 (共 N 章，已发至第 M 章)`——**一章=一个独立 thread**。
- `book.php?tid=<任意章节tid>` 返回独立主题的书目录页（11KB、自有 novel 主题）：`h1.nv-title`=书名（无【】与章节后缀）、`.nv-meta` 含 `作者：<a href="space.php?uid=…">`、开始/最后更新、`共 N 章，已发至第 M 章`；`.nv-intro`=简介；`.nv-grid > a.nv-ch[data-tid][href="book.php?tid=X&read=1"][title="第N章 章名"]`=章节列表（顺序=正序）。
- 阅读页 `book.php?tid=X&read=1`：`h1`=章名、`.nv-meta`=作者/发布时间/约N字、**正文在 `div.nv-body#postmessage_<pid>`**；内嵌「版主评語」table 与「读文前请点击右上角/读文后请点击左下角支持楼主」提示行，需剔除。
- 书源实现（SIS_ 系列新增）：`SIS_isNovelThread`（nn-bookbtn/novelnav 判据）→ ruleBookInfo 的 name/author/intro 优先取 book.php（nv-title 去书名号、作者、nv-intro），lastChapter 用「共 N 章·已发至第 M 章」；ruleToc.chapterList 先试 book.php 的 `.nv-ch`（title=章名、href 绝对化），失败回退帖子分页；ruleContent 判 `class="nv-body"` / baseUrl 含 book.php → 取 nv-body（SIS_novelBody：div 平衡 + 版务噪音剔除）。
- 效果：从任何一章 thread 打开 → 目录=整本书全部章节（如 12 章「第1-2章/第3章 望子成龙/…/第13章」），点章节直接读对应阅读页；普通（无插件）帖保持「帖子分页=章节」逻辑不变。
- 验证：LT debug（13085321 积分时代：书名/作者/共13章→目录 12 章→第1-2章正文）+ E WS 1126 游客态同链路通过；book.php 对游客可读（自有主题页不做 UA 墙）。

### 17.11 270101 补坑：详情页书名不生效 = ruleBookInfo.canReName 未配置（K31）

- 现象：从发现/搜索列表点开小说帖（列表行 name=帖子标题「第13章」），详情规则明明正确求出书名「积分时代」（debug、HTTP 日志、eval_js 三方验证全对），UI 上书名却不变。
- 根因（Legado 源码 BookInfo.analyzeBookInfo）：
  ```kotlin
  val mCanReName = canReName && !infoRule.canReName.isNullOrBlank()
  if (名字非空 && (mCanReName || book.name.isEmpty())) book.name = 提取名
  ```
  **书源 JSON 的 ruleBookInfo 必须显式写 `"canReName": "1"`**（任何非空值），否则 mCanReName 恒 false；而 book.name 已被列表行名占用（非空）→ 永不改名。列表行名非空是常态，所以这个坑对「列表名≠详情名」的源（论坛帖、目录页书名、需要 JS 换名的源）几乎必中。
- 排查链路（值得复用）：①手机 HTTP 日志（get_http_logs）确认 UI 真的发了详情规则的网络请求（book.php×3=name/author/intro 各一次）→ 请求成功；②eval_js 绑定书源复现规则链（java.ajax 帖页→SIS_infoName）→ 返回正确；③只剩 Legado 侧 → 抓 BookInfoViewModel→WebBook.getBookInfoAwait→BookInfo.analyzeBookInfo 源码 → 发现 canReName 门槛。**规则没问题但 UI 不生效时，先怀疑 App 侧门槛字段**。
- 附带事实：BookHelp.formatBookName/formatBookAuthor 用 nameRegex(`\s+作\s*者.*|\s+\S+\s+著`)/authorRegex(`^\s*作\s*者[:：\s]+|\s+著`) 净化，不影响正常书名作者；书架长按手动改名的书点「刷新」走 loadBookInfo(book,false) 不覆盖；upBook(详情页打开,tocUrl空) 与搜索/发现点开走的 loadBookInfo 默认 canReName=true，配合书源 canReName=1 才会改名。
- GitHub raw 注意：gedoor/legado 默认分支已变为 record2021（master 404），主仓库用 `raw.githubusercontent.com/LegadoTeam/legado/master/...`；详情解析链 BookInfoViewModel→WebBook→BookInfo 三个文件均可 raw 直读。
- 修复：ruleBookInfo 加 `"canReName": "1"` + 注释补【书名】说明；LT/E 双端保存回读 diff=[]，LT debug 详情/目录/正文复验通过。

### 17.12 270101 补坑：nv-title 内嵌站方标注标签混入书名（K32）

- 现象：单篇小说帖（如 tid=6729379）书名显示成「幻身记 <span class="nv-tag">单篇</span>」——book.php 目录页 `h1.nv-title` 的 innerHTML 里带站方标注 `<span class="nv-tag">单篇</span>`，书源正则捕获后只做了实体解码没剥标签（用户实测报错）。
- 修法（SIS_infoName）：先整块移除 nv-tag 元素（`<span[^>]*nv-tag[^>]*>[\s\S]*?</span>`），再兜底剥其它内嵌标签（`<[^>]*>`），最后才 ent/trim/去书名号。**顺序不能反**：先剥标签会把「单篇」文本留在书名里（剥标签≠移除元素）。
- 连带发现（单篇帖形态）：novelnav 文案是「查看全书目录 + 本主题的正文在首帖，可以用阅读模式分页阅读」——**没有「共 N 章，已发至第 M 章」**，lastChapter 原回退「单页」不准确，加判 `nn-bookbtn + 正文在首帖` → 输出「单篇」；单篇的 book.php 目录 = 阅读页分页（`a.nv-ch title="第N页" href="book.php?tid=X&read=1&pg=N"`），目录/正文逻辑天然兼容，无需特判。
- 调试坑：eval_js 里同一次脚本连续裸 java.ajax 5~6 个请求会触发站点软限流，返回约 6KB 的异常壳页（无 nv-body），造成「正文解析失败」的假象；真实链路（concurrentRate 1/1500 + Legado 重试）不受影响。**验证脚本要控制单次请求数或分次跑**，不要把一次验证脚本的异常响应当作规则缺陷。
- 验证：LT debug tid=6729379（幻身记/clinxi/[人妖]/单篇/2页目录/正文完整）+ tid=13085321 复验（积分时代/共13章·已发至第13章/12章目录）零回归；LT/E 双端保存回读 diff=[]。

### 17.13 270101 补坑：书源图片加载慢于网页 = 图片请求同样吃 concurrentRate（K33）

- 现象：用户反馈「书源图片加载慢，网页一下加载出来了」。HTTP 日志里看不到图片请求（Legado 图片走独立的 Coil/Glide 图片通道，不经书源请求日志）。
- 根因（Legado 源码 AnalyzeUrl.kt）：`getByteArrayAwait() → getResponseAwait() → concurrentRateLimiter.withLimit{}`——**图片下载与文本请求共用书源级 concurrentRate**。1/1500 下每张图排队 1.5s，一帖 6~8 张图光间隔就 10s+；而网页端浏览器全并发加载，体感差距巨大。
- 修复①（减请求量）：Discuz 楼层正文里混着站内 UI 小图标（`images/green/attachimg.gif` 附件箭头、`images/attachicons/*.gif` 附件类型图标、`images/smilies/*.gif` 表情），都不是正文内容——cleanPost 里按**相对路径 `src="images/…"`** 整体剔除（外链 `https://host/images/…` 不受影响，内容真图在 `attachments/` 相对路径或外链床）。每帖请求量 6~8 → 1~2。
- 修复②（放宽限流）：concurrentRate 1/1500 → 2/1000。图片/正文/目录都是浏览类请求，站点对静态资源容忍度高（网页端浏览器 6 并发都没事）；搜索侧另有本地节流兜底风控，不受影响。
- 附带事实：正文 img 的相对路径 `attachments/month_…/xxx.jpg` 由 Legado 按章节页 URL 自动补全成绝对地址；给图片单独豁免限流目前无通道（skipRateLimit 只在 App 内部逻辑可用，书源不可控），所以只能「减图 + 放宽」两手。
- 验证：eval_js 复测带图帖（6139330：8图→1图、9631083：6图→1图，只剩 attachments 真图）；LT debug 全链路正文完好；LT/E 双端保存回读 diff=[]。

### 17.14 270101 补坑：正文「只看楼主」与发现页删无效分区（K34）

- 需求：用户要求正文只显示楼主（发帖人）内容、剔除回复楼层；发现页删除非书区分类（信息交流/休闲娱乐/体育/公告聊天/会员服务等）。
- 只看楼主实现：楼主名优先取 **ruleContent JS 上下文的全局 `book.author`**（AnalyzeRule 绑定 book，跨章节共享 → 多页帖第 2+ 页也能正确识别楼主，不依赖本页首楼）；ruleContent 规则改 `SIS_content(java,book,result,baseUrl)`；取不到时用本页 **1# 楼（`/^1\s*楼/`）作者**兜底（只有第 1 页可靠）；作者名匹配两侧都经 SIS_ent+SIS_trim。过滤后无楼主楼层 → 输出「【本页无楼主内容】此页均为他人回复。」提示（**不回退显示回复**，用户明确不要回复）；楼层全部解析失败仍回原「未解析」提示。novel 帖（book.php 阅读页）本来单帖无回复，不受影响。
- 发现页删分类：入口有两份——**顶层 exploreUrl JSON 数组（发现实际使用）+ jsLib 的 SIS_CATS（数据副本，无引用）**，删分类要两处同步删（分组头 `url:""` 项 + 其下版块项，按分组头 title 判断 skip）；注释里「N 分类 M 版块」计数同步改。
- 调试坑：**eval_js 环境没有全局 book 绑定**（ruleContent 的 book 是 AnalyzeRule 注入的绑定），用 eval_js 测只看楼主会误报「无法识别楼主」；测法＝eval_js 顶层 `var book={author:'…'}` 模拟绑定，或直接 LT debug_source（debug 走真实 Book 流程有 book）。
- 验证：LT debug 妻孝帖正文＝只剩「1楼 · 『紫曰』」（含图与附件信息），2~20 楼回复全剔除；exploreUrl 100→69 项（9 分类 60 版块）；LT/E 双端保存回读 diff=[]。

## 18. 案例：第一会所 SiS001（cn16.s001.uk，270101）——Quantum WAF（418-UA轮换 + fgc FNV PoW）+ UA 决定模板 + tag.php 游客搜索

> 成品：`examples/第一会所SiS001_cn16.s001.uk.json`（bookSourceType=0，帖子=书、帖子分页=章节、正文只显示楼主楼层）。LT check_source 1/1 通过，LT MCP debug 与 E WS 1126 搜索/发现/详情/目录/正文全链路通过，双端 LAN 1122/1125 保存回读 0 diff。

### 18.1 站点档案（实测）

- Discuz! **7.2**（`meta generator` 实锤），自定义「青青家园」模板 + 原生标准模板**双套并存**。论坛路径 `/forum/`（根路径是年龄门页，`linkToNext()` 按 UA 跳 `/forum/home.php|index.php`，书源直接用 `/forum/` 不受影响）。
- 主站 `cn16.s001.uk`（cnXX.s001.uk 为镜像编号池）。**发布页**：`https://sis001home.com/`（地址一 `www.sis00l.mobi`、地址二 `www.sis01.mobi`、备用 `www.sis001dz.org`）；`sis001ip.com/web.html` meta-refresh 跳 `sis001dz.org`；tg 提及 `xunse.org`（JS 卡片页，取不了）。发布页链接 host 即论坛入口（host + `/forum/`）。
- **游客可读版块**：文学区 322/383/592/279/83/96/31/334/385/368/500 + 视频区 349 + 网盘区 187/576/578/544/565/564/580（19 个）。**三大图片分类（251 唯美图坊/553 网拍图片/92 图片鉴赏区全部版块）游客一律锁死**——「列表可读≠正文可读」要按帖子级验证，图片区连列表都 NOPERM。
- 全站固定置顶（母狗婷婷/AI短剧/Shibari/2FA 公告等 5~8 条）出现在**每个版块页顶部**；自定义模板下它们的 li 有 `dt="dt_3"`，但**每组第一条 li 没有 dt 属性**——dt 属性不可作为过滤依据。
- 搜索：`search.php` 被 Quantum WAF 常驻 JS 挑战保护 + **用户组权限**（「您所在的用户组无法使用搜索」，需 LEVEL 2 或 VIP，游客/1 级禁用）。
- 论坛自带「只看该作者」：楼层 `postinfo` 区有 `viewthread.php?tid=X&page=1&authorid=<楼主uid>` 链接——**authorid 过滤视图游客可用，且分页数=楼主实际页数**，是目录「只看楼主」的天然实现。

### 18.2 ★ 新坑 K35：Quantum WAF 按 UA 轮换放行，UA 还决定模板（生死线×2）

- WAF 响应头 `Server: Quantum`，拒绝方式是 **HTTP 418 + Content-Length: 0**（不是 403 也不是挑战页）。同一 UA 策略**随时间轮换**：同一天内，桌面 Chrome UA 先放行后 418；安卓 Chrome UA、okhttp UA 全程放行。
- **UA 还决定 Discuz 模板**：`okhttp/4.11.0` → **原生标准模板**（列表 `tbody id="normalthread_TID"`、楼层 `table id="pidNNN"` + `td.postauthor` + `div id="postmessage_NNN" class="t_msgfont"`、每页 20 楼）；安卓/桌面浏览器 UA → **自定义模板**（列表 `li.Item.ItemDiscussion` 分「固定主題/重要主題/推荐主题/版块主题」四段、楼层 `<table class="table" id="pidNNN">` + `th id="postmessage_NNN"`、每页 10 楼）。`?styleid=N` 改不了模板（模板由 UA 判定）。
- 双保险实现：①源 header UA 固定 `okhttp/4.11.0`（拿标准模板，解析最稳）；②`SIS0_fetch` 对**空响应/超短响应**自动按 UA 池轮换重试（okhttp/4.11.0 → okhttp/3.8.1 → 安卓 Chrome → 桌面 Chrome）；③规则层**双模板解析**——列表 bookList 用 XPath union（标准 `tbody[id^=normalthread_]` | 自定义 `版块主题` 头 following-sibling），字段规则用 `A||B` 双选择器回退，楼层解析按 `postauthor cite a`（标准）/`viewProfile a`（自定义）与 `div id=postmessage`（配平）/`th id=postmessage` 双分支。
- 经验：**遇到 418 空响应先怀疑 UA 轮换**，用手机 HTTP 日志（get_http_log 看 Request 头 + Status 418）定位；「同一 URL 换 UA 一发就中」即实锤。不要把 418 空响应当作网络故障或 XPath 失效去查解析器。

### 18.3 ★ 新坑 K36：fgc PoW（FNV-1a + murmur 终态混淆）与 searchUrl 预热

- 挑战页特征：`<p id="m">正在确认浏览器，马上就好…`，脚本 `var s="<32hex>",d=12,t="<秒级时间戳>"`；`H(x)`=FNV-1a 32 位逐字节 + `h^=h>>>16; h=imul(h,0x85ebca6b); h^=h>>>13; h=imul(h,0xc2b2ae35); h^=h>>>16`（murmur3 终态混淆）；求最小 n 使 `H(s+"."+n) < 2^(32-d)`，cookie `fgc=t.d.s.n`（`max-age=120`）。d=12 → 平均 ~4000 次迭代，Rhino 里 <100ms，**比 SexInSex 的 ccp SHA-256 PoW 还便宜**。
- Rhino 注意：`Math.imul` 不可用，用 MDN polyfill（`((ah*bl+al*bh)<<16>>>0)+(al*bl)|0`），结果再 `>>>0`。charCodeAt 逐字符即可（参数全 ASCII）。
- **挑战会落在任何页面**（本次 tag.php/forumdisplay/viewthread 都出现过，频次压力型）。解法：统一 `SIS0_fetch` 包装——检测挑战→正则提取 s/d/t→本地求解→`cookie.setCookie + replaceCookie 双写（LT/E 兼容）+ java.setCookie`→**带显式 `Cookie: fgc=...` 头重试**（显式头不依赖 CookieStore 生效差异）。
- **searchUrl 预热模式**：searchUrl 是 JS 返回 URL、由核心抓取，核心抓取无法解挑战——让 `SIS0_search` 先 `SIS0_fetch(url)` 预热一次（解挑战+写 Cookie），再返回 URL，核心抓取即可直过。E 版首搜 0 条、复搜 45 条的差异就是这么来的。
- ruleBookInfo/ruleToc/ruleContent 各字段 @js 里对「疑似挑战/墙页/空响应」的 result 统一走 `SIS0_fetch` 重取（配 fetch 缓存 3 单位 TTL 防重复请求）。

### 18.4 ★ 新坑 K37：游客禁搜站的 tag.php 标签搜索通道 + 只看楼主目录架构

- **tag.php 游客可用**：`tag.php?name=<urlencode(关键词)>&page=N`，标准模板下结果表 `div.threadlist table tbody tr`（th>a 标题、td.forum>a 版块、td.author cite>a 作者、td.lastpost em>a 时间），分页 `div.pages em=总帖数` + `class="last"` 链接=总页数。做 checkKeyWord 用热门标签（巨乳/一代综师），不要用书名类词（标签页标题含标签名，但结果行不一定）。
- **只看楼主目录**：详情页 JS 从首楼 `只看该作者` 链接提 `authorid` 存 `cache.put('aid:'+tid, 10080)`；目录 = `viewthread.php?tid=X&authorid=aid&page=p`（p=1..last页，作者id视图的 `class="last"` 数字），章节名「楼主·第p页」；正文页带 authorid → 全部楼层即楼主内容（站方过滤，天然准确），无 authorid 时回退按 `book.author` 过滤。作者id视图分页数=楼主实际页数（20 楼/页标准模板、10 楼/页自定义模板）。
- 标准模板楼层结构：作者=`td.postauthor cite a`、楼层号=`strong id="postnum_NNN">N楼`、时间=`发表于 <date>`、正文=`div id="postmessage_NNN"`（**同一 id 出现两次**：外层 t_msgfont + 内层字号 div，取第一处配平 divBlock 即可）；只看该作者 authorid 在 `postinfo` 区。

### 18.5 其他坑与验证记录

- **K38 去标签正则会吃掉保留的 `<img>`**：cleanPost 尾部统一去标签 `/<[^>]+>/g` 会把前面 img 处理器特意保留的 `<img src>` 一起剥掉（网盘帖图片预览全部消失、正文长度 8519→1014）。修法：改负向前瞻 `/<(?!img)[^>]+>/g`。同类坑：`\r\n` 的 `\r` 记得清，否则正文出现大量空白行。
- **K39 站内推荐/评分块清洗**：楼层尾「搜索更多相关主题的帖子」块在正文结尾，`cleanPost` 里按标记截尾；`<fieldset>` 评分记录（`misc.php`）直接丢弃，只有 `aid=/attachment` 链接才转「📎 附件：名（大小）URL」。
- **K40 check_source 抓出 exploreUrl 条目错位**：制作脚本里 `for t, f in [(fid, name)...]` 解包顺序写反 → `title=322, url=SIS0_furl(java,文学作者区)`。**用绝对 URL 直调发现页（`::URL`）不会覆盖 exploreUrl 条目**，只有 check_source 会逐条求值所有入口——JSON 组装的源必须跑一次 check_source 当最后门禁。
- 双模板清单页的「版块主题」分页：标准模板 page1 的 normalthread 就有 31 条（置顶占 stickthread 不占 normalthread），`forum-{fid}-{{page}}.html` 从 1 自然翻页；自定义模板 page1 的普通区只有 2~3 条（模板把固定/推荐排第 1 页），属可接受降级。
- 列表行字段双模板回退写法（`||`）：name=`span[id^=thread_] a@text||div.Title > a@text`，author=`td.author cite a@text||span.DiscussionAuthor a@text`，kind=`th em a@text||div.Title em a@text`，updateTime=`td.lastpost em a@text||span.DiscussionAuthor em@text`。
- 权限门帖子在列表层用 XPath `not(contains(.,"阅读权限"))` 预过滤（标准分支），自定义分支保留（打开时给墙提示）；详情 kind 只查首楼块的「阅读权限」避免全页误标。
- 验证记录（270101）：LT MCP debug 搜索（45 条）/发现（31/45 条）/详情/目录（authorid 视图）/正文（1 楼楼主正文+39 图+网盘 URL）全链路通过；LT check_source 1/1；E WS 1126 搜索（预热后 45 条）/发现 45/详情/目录/正文全链路通过；双端 LAN 保存回读 0 diff。**本轮无 GH TOKEN 未推送 GitHub**。

### 18.6 270101 用户实测迭代：按楼分章 + 作者合集按钮 + 发现页裁剪（K41~K42）

- 用户反馈四项：①长篇收藏区整本连载堆在一章 → 按楼主每一层发帖算一章；②简介 usehtml 加「作者全部帖子」按钮，点击后作者全部帖子形成一本书、一帖一章；③去视频分区；④TXT小说打包区游客无法下载、去掉。
- **K41 按楼分章（目录/正文锚点法）**：authorid 楼主视图逐页收集楼主楼层（`SIS0_floorBlocks` + 每楼 `SIS0_pidOf`），**楼主多楼 → 一楼一章**；章节名 = 楼内 `<h2>` 主题 → 前 4 行里匹配 `第N章/节/话…` 或 ≤16 字的行 → 首行截 30 字 → 「M楼」兜底；章节 URL = `viewthread.php?tid=X&authorid=aid&page=P#pidNNN`（锚点不参与请求，仅作规则参数），正文 JS 检测 `#pid` 锚点 → 只输出该 pid 楼层。楼主单楼帖维持单章。**坑：authorid 过滤视图会附带「最后回复」楼层（可能是版主/他人，带 `<a name="lastpost">`）**——分楼目录与正文都要按首楼作者（楼主名）再过滤一遍，否则多出他人楼层。占楼等空楼层（无文字无图）跳过不出章。
- **K42 作者合集（游客侧数据源只有两条）**：①`tag.php?name=<作者名>` 分页收集（本站高产作者以自己 ID 作标签是惯例，如 AboutYou 2929 帖、一代综师 106359 帖；上限 25 页/400 条）；②作者空间 `space.php?uid=X` 的「主题」模块（游客仅见最近几帖）。**空间插件 mythreads/myblogs「更多」页对游客只回 shell**（登录墙，不能当数据源）；`forumdisplay.php?fid=X&filter=author&authorid=` 参数被服务端忽略；论坛自带搜索（含按作者搜）需 LEVEL 2/VIP。实现形态：详情页 intro 返回 `<usehtml>` + `<button>标签@onclick:IIFE</button>`（onclick 作用域=SourceLoginJsExtensions，**cache 绑定不保证存在 → 合集开关标志存书源变量 cfg.modes/cfg.aunames（setVariable），cache 只作列表加速缓存，且 onclick IIFE 里 try/catch 捕获 cache/cookie 再显式传参**）；开合集=收集列表→置标志→`java.refreshBookInfo()` 重跑 ruleBookInfo；**ruleBookInfo 显式配置 `tocUrl` 字段**（@js：合集模式返回伪 URL `SIS0AU:<uid>#<tid>`，否则返回本书 URL——不要返回空串），ruleToc 检测伪 URL 前缀 → 章节=作者全部帖子（一帖一章，章节 URL=`viewthread.php?tid=X&authorid=作者uid`，正文=该帖全部楼主楼层）；书名同步变「作者·帖子合集」，按钮变「↩ 返回单帖」。`java.refreshBookInfo()` 在 LT/E 的 onclick 作用域均可用（E 待真机人工点击确认）。无同名标签作者 → 收集 0 条，按钮 Toast 说明并保持单帖模式。
- 发现页裁剪同步改 build 脚本与注释计数；**check_source 仍是 JSON 组装源的必要门禁**（本轮 explore 条目数从 19→10）。
- 验证（270101）：LT debug 祭凰殇帖目录=6 章（章节名「第十一章 与老宋的第二次」等，版主回复已剔除）、`--URL#pid` 锚点正文=【2楼】该楼内容；LT eval_js 合集收集 AboutYou=400 条（标签通道）、缘生缘灭=0 条（无同名标签，优雅降级）；E WS 1126 发现 31/45、分楼目录 6 章、锚点正文（第十一章）通过；check_source 1/1；双端 LAN 保存回读 0 diff。

### 18.7 270101 需求澄清迭代：「作者」→「上传者」+ 版块扫描通道（K43）

- 用户澄清：合集按钮要的是**上传者（发帖人）**的全部主题帖，不是小说作者。改名 + 扩数据源。
- **K43 游客拿上传者全量主题帖的现实边界**（逐项实测）：空间插件 mythreads/myblogs/myreplies「更多」页游客只回 shell；`home.php?mod=space&uid=&do=thread` 是「coming soon」壳；`forumdisplay.php?fid=&filter=author&authorid=` 被服务端忽略；论坛搜索（含按作者）需 LEVEL 2/VIP。**游客可用的只有三条**：①`tag.php?name=<上传者ID>`（高产上传者以 ID 作标签是惯例，AboutYou 实测 400 条命中上限）；②**上传者所在版块最近页扫描**——版块列表 `forum-{fid}-{p}.html` 自带作者列（`td.author cite a`），逐页解析 normalthread 行按上传者名过滤（当前版块最多 15 页、连续 4 页无新帖止损；其余 9 个小说版块各浅扫 3 页、连续 2 页止损）；③上传者空间「主题」模块（仅最近几帖）。合并去重上限 400 条，全通道无缓存跑一次约 12~40s（按钮 Toast 进度）。
- fid 从帖子页面包屑 `forum-(\d+)-\d+\.html` 提取并嵌进按钮 onclick；合集缓存 key 带 fid 匹配校验（换版块重扫）。
- **测试期突发限流现象**：eval_js 连续几十个请求（多版块扫描）会触发站点对手机 IP 的临时 418，随后 1~2 分钟内的目录请求全空 → toc 落回「楼主·第1页」单章兜底（可用但缺章），冷却后恢复。验证时要在限流窗口外复测，勿把突发限流误判为规则缺陷。
- 验证：LT debug 祭凰殇帖按钮 onclick 含 fid='334'、目录 6 章；LT eval_js 缘生缘灭全通道=1 帖（其最近确实只有此帖可发现）；check_source 1/1；E WS 发现 31/45、按钮含 fid、目录 6 章（限流冷却后）；双端保存回读 0 diff。

### 18.8 270102 需求迭代：按钮=「调起加入书架」新书（深链伪书籍 URL，K44~K48）

- 用户需求：原帖详情页「上传者全部主题帖」按钮点下去不要原地刷新本书，而是**调起「放入书架」流程**，生成一本新书《上传者·全部主题帖》。参考书源（同环境 LegadoTeam 内）：「🎦 iwara·MMD视频」详情页作者行「📚 全部作品」按钮。
- **参看 iwara 做法**：伪书籍 URL 是**真实可 200 取回**的 API URL（`/videos?user=<uid>&page=0&limit=50&un=<name>`，目录分页靠 `nextTocUrl`）；按钮 = `<button>📚 全部作品@onclick:java.openUrl('legado://import/addToBookshelf?src='+encodeURIComponent(伪URL))</button>`；伪书详情/目录按 URL 模式识别，走单独分支。要点：**伪 URL 一定是一个真能取回的地址**（详情核心抓取会先请求它）。
- **K44 本站伪书籍 URL 选型**：`<base>space.php?uid=<uid>&tid=0&fid=<版块>&un=<urlencode(上传者名)>`。`tid=0` 作伪书标记（`SIS0_authorBookUid` 只认 `space.php?` + `tid=0`）；`space.php?uid=` 游客 200 可回（标题 `<名>的个人空间` 直接给作者名，还能省一次空间页请求）；不能用 `viewthread.php?tid=0`（详情抓取会打到错误页/可能落墙）。**详情页 WebBook 仍会请求一次伪 URL**（AddToBookshelfDialog load + BookInfoActivity 再 load 各一次，HTTP 日志可见 space.php 两次 200），所以 ruleBookInfo 的每个字段函数都必须在读 `result` 之前先判伪书直接返回（name/author/kind/intro/lastChapter 全走伪书分支）。
- **K45 深链写法与三级匹配（源码 AddToBookshelfDialog.kt）**：`legado://import/addToBookshelf?src=` + encodeURIComponent(`<伪书URL>,{"origin":"<bookSourceUrl>"}`)。匹配顺序：① `src` 里 `,{...}` UrlOption 的 `origin` → `getBookSource(origin)`；② `getBookSourceAddBook(NetworkUtils.getBaseUrl(url))` = `bookSourceUrl` **精确相等**（只对主域有效）；③ 遍历启用且有 bookUrlPattern 的源，`bookUrl.matches(pattern.toRegex())` **整串匹配**。带上 `,{"origin":...}` 后即使切换了线路前缀（www.sis00l.mobi 等）也能命中 ①。**bookUrlPattern 必须同时放行两样**：a) `,{...}` 后缀 `(?:,\{[\s\S]*\})?`；b) 伪书分支 `space\.php\?[^"'#\s]*?\btid=0(?:[&#][^"'#\s]*)?`。顺手补一个老坑：`viewthread\.php\?…?tid=\d+` 这种 lazy 写法在整串 matches 下会被 `&authorid=` 等尾随参数卡掉 → 每个分支末尾加 `(?:[&#][^"'#\s]*)?`。
- **K46 onclick 的绑定只有 `result/java/book`**（BookInfoViewModel.onButtonClick → SourceLoginJsExtensions，Reference：`put("result",null); put("java",java); put("book",book)`）——**没有 source / cache / cookie**。所以按钮 onclick 只做 `java.openUrl('深链')`（深链在 intro 生成时用 `SIS0_collDeep` 拼好；单引号 `String.fromCharCode(39)`；onclick 内禁裸 `<` 与 `&&`）。**收集放到 ruleToc**（规则上下文有 cache/cookie）：伪书 tocList 首次运行收集并 `SIS0_toast` 提示（约 10~40s），结果 `cache.put('SIS0coll:'+uid, …, 10080)` 缓存 7 天；伪书简介只读缓存显示「已收集 N 帖 / ⏳ 尚未收集（打开目录时自动收集）」。
- **K47 「🔄 重新收集（清缓存重扫）」按钮**：onclick 里 `java.getSource().getVariable()/setVariable()` 把 `cfg.recoll=uid` 写进书源变量，再 `java.refreshBookToc()`（BookInfoActivity 监听 `EventBus.REFRESH_BOOK_TOC` → `loadChapter`）；伪书 tocList 开头见 `cfg.recoll===uid` → 清标志 + `cache.delete('SIS0coll:'+uid)` → 重新收集。LT `eval_js` 实测 `cache` 对象有 `delete`（object CacheManager）。E 版同样走 try/catch 包住。
- **K48 去掉 ruleBookInfo.tocUrl**：`BookInfo.kt`: `tocUrl` 空 → `tocUrl = baseUrl`，且 `if (tocUrl == baseUrl) tocHtml = body`（详情页 body=空间页）；之后 `getChapterList` 直接用 tocHtml 跑 chapterList 规则 → 伪书分支忽略 `result` 即可（不再需要旧版 `SIS0AU:` 伪 tocUrl 与 `cfg.modes/aunames` 原地刷新开关，已全部删除）。
- 附带观察：AddToBookshelfDialog 保存完会拿书名（`上传者·全部主题帖`）在用户其它书源里触发一次并发搜索，属 Legado 正常行为，无需处理。
- 验证（270102）：LT debug 伪书 URL（seed 缓存）→ 书名「缘生缘灭·全部主题帖」/作者/分类「上传者合集」/最新章节「共2帖」/intro usehtml 带重扫按钮/目录 2 章+正文 OK；LT debug 原帖 → intro 单按钮 `📜 上传者全部主题帖（新书·加书架）` + `java.openUrl('legado://import/addToBookshelf?src=…')`；LT eval_js 实发深链 → HTTP 日志 space.php 200×2；LT check_source 1/1；E WS 1126 原帖详情按钮 OK、伪书详情+**真实收集**目录=1 章（【祭凰殇】（1-42））OK；双端 LAN 保存回读 0 diff。
- **K49 合集列表乱序**：`collList` 把 4 条通道（ID 标签 / 当前版块扫描 / 其余版块浅扫 / 空间主题）按扫描先后拼接，条目顺序取决于通道与翻页次序，发布多的上传者目录看起来完全乱序。修法：`SIS0_collSort(coll)` 按帖子 ID **升序**（Discuz tid 自增≈发帖时间；用户要求「第一章=最老那个」，最早的在前），在 `SIS0_collGet`（读缓存时）、`collList` 缓存命中返回与写入前三处都过一遍，旧缓存不用清也会立即纠正。（270101 先做过一版倒序被用户否掉：合集阅读顺序要旧→新）
- **K50 文学作者区(322)/原创人生区(383) 发现页空白**：这两版块列表的帖子**全部是 `tbody id="stickthread_N"` 置顶行**（作者/题材是分类 type，`pin_1` 本版置顶 / `pin_2` 分类置顶），page1 一条 `normalthread` 都没有 → 只选 normalthread 的发现规则 = 0 条。修法：ruleExplore.bookList 增补置顶行分支 `//tbody[starts-with(@id,"stickthread_") and .//em[a[contains(@href,"filter=type")]] and not(.//em[a[contains(@href,"typeid=528")]]) and not(.//img[contains(@src,"pin_3")]) and not(contains(.,"阅读权限"))]` —— 要**有 type 分类**（排除普通版块那种无分类的置顶公告/版务，如 96/334/31 的「论坛勋章」「转文奖励」）、**非版务(typeid=528)**、**非全局置顶(pin_3 = 站级广告 母狗婷婷/BT招聘/AI短剧/Shibari 等)**、无阅读权限。**XPath 坑：`em[a[...]]` 只匹配直接子元素，页面上 em 在 tbody>tr>th>em 里，必须写 `.//em[...]`**（lxml 单测 322=26 条、383=27 条、96 仍 45 条不变；LT debug `::forum-322-1.html` 列表 26 条、首条详情/目录/正文正常）
- **K51 「登录界面打不开」= loginUrl 引用了不存在的函数**：本站源 `loginUrl` 曾写成 `@js:(… return SIS0_pLoginEntry(java,c,k);)()`，但 jsLib 里从来没有 `SIS0_pLoginEntry`（改版时遗留）。源码链路（LT `SourceLoginDialog.onFragmentCreated` → `renderLoginUi` → `evalUiJsResult`）：**渲染 loginUi 的动态 JS 时会把 `getLoginJs()` 拼在前面一起 eval**（`"$loginJS\n$jsStr"`，`getLoginJs()` 对 `@js:` 取内层、对纯文本原样返回）；被拼入的 IIFE 抛 ReferenceError → 整个脚本失败 → 一行都不渲染（表现＝登录界面打不开/空白）。**同一条 loginJS 还会拼在每个按钮 action 前面**（handleButtonClick），且 LT 点「确定」时（面板有文本输入框→loginData 非空）会检查 `typeof login=='function'`，否则抛 `Function login not implements!!!`（E 同）。**修法**：`loginUrl` 只放一句无害前导 JS `function login(){ return 'ok'; }`（必须非空、且必须自带 login()）；任何要放在 loginUrl 里的函数都必须真实存在于 jsLib 或用内联 JS 自给自足。验证法：LT `eval_js` 里复刻 `eval(getLoginJs + "\n" + loginUiJs)`、`eval(getLoginJs + "\n" + buttonActionJs)`、`eval(getLoginJs + "\nlogin()")` 三段都不报错（本次 rows=10 / action 正常 / login()='ok'）；再双端保存回读 0 diff。
