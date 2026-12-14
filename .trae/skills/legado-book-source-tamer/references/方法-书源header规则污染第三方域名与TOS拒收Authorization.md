# 方法：书源 `header` 规则污染第三方域名 —— TOS 拒收 `Authorization`

> 来源：禁漫天堂免代理直连源 v23 实战（2026-12-14，LT 版 `check_source` 1/1 + 双端实测）
> 涉及：`header` 规则的作用域、`AnalyzeUrl` 的 `headerMapF` 分支、`J().connect` / `J().ajax` 差异、`java.head` 不可用

## 0. 现象（很容易误判成"线路表挂了"）

书源有个「更新线路」按钮，从三个地址拉线路表（AES 加密的 base64 文本）：

```js
try { t = S(J().ajax(urls[i])); } catch (e) { t = ''; }
```

结果永远失败，toast 报「线路表拉取失败」。用 curl 直接请求同一个 URL：

```
HTTP 200, len=451, 内容正常
```

也就是说 —— **curl 能拿到，书源里拿不到**。

## 1. 根因：`header` 规则是全局的

书源的 `header` 字段（含 `@js:` 形式）不是"只给源站用"，legado 会把它套到这条源
**发出的每一个请求**上，包括第三方域名。

`AnalyzeUrl.kt`（LT 与 E 版同构）：

```kotlin
(headerMapF ?: runScriptWithContext(coroutineContext) {
    source?.getHeaderMap(hasLoginHeader && isLoginHeaderSite(mUrl))
})?.let {
    headerMap.putAll(it)
    ...
}
```

- `J().ajax(url)` → `AnalyzeUrl(url, source = getSource())`，`headerMapF = null`
  → **走 `source.getHeaderMap()`，套用书源 header 规则**
- `J().connect(url, header, timeout)` → `AnalyzeUrl(url, headerMapF = headerMap, ...)`
  → **`headerMapF` 非 null，整体替换，不读书源 header 规则**

当时书源的 header 规则里带着登录后的 `Authorization: Bearer <jwt>`。
线路表放在字节跳动 TOS（`*.tos-cn-hongkong.bytepluses.com`）上，
TOS 见到不认识的 Authorization 直接 400：

```json
{"Code":"InvalidArgument","RequestId":"...","Message":"Unsupported Authorization Type",
 "ArgumentName":"Authorization","ArgumentValue":"Bearer abc"}
```

注意这个错误是 **HTTP 400 + JSON 体**，`java.ajax()` 不会抛异常，
只是把错误 JSON 当正常响应返回 —— 所以代码里 `if (!t) continue` 判断不出来，
一路走到 AES 解密失败，最后报"拉取失败"。

## 2. 三个连锁坑（必须一起解决）

### 坑 1：`header` 规则不能放登录凭证

**修法**：header 规则只放与源站无关痛痒的基础头，登录凭证只在实际访问源站 API 时显式带。

```js
/* 只给 header 规则用：刻意不含 Authorization / Cookie */
function hdrBase(t) {
  return '{"Tokenparam":"' + t + ',' + APPVER + '","Token":"' + md5(t + TOKEN) +
         '","User-Agent":"' + UA + '","Accept":"*/*"}';
}
function jmHdr() { return hdrBase(nowSec()); }   // header 字段调这个
```

源站自己的请求走 `jmAjax()`，那里用 `hdrFor(t)` 显式拼完整头（含 jwt/AVS）。

### 坑 2：`J().connect` 在 jsLib 函数里不可用

jsLib 里的**函数定义**在共享作用域，函数体里查 `java` 拿到的是共享作用域那个
**空壳**（JavaPackage），`connect` / `md5Encode` / `ajax` / `aesBase64DecodeToString`
全都是 `object` 而不是 `function`：

```
typeof java === 'object'          // true
typeof java.connect === 'object'  // ← 不是 'function'！
java.connect(...)  → TypeError: connect 不是函数，它是 object。
```

只有 `jmi()` 显式注入的 `$J` 才是真对象。但**按钮脚本、发现页规则不保证注入过**。

所以 `J()` 必须做类型探测，不能盲返：

```js
function J() {
  if ($J) return $J;
  try {
    if (typeof java !== 'undefined' && java && typeof java.ajax === 'function') return java;
  } catch (e) { }
  return null;   // 让调用方走 Packages 兜底，而不是拿到空壳再炸
}
```

### 坑 3：Rhino 里 `Packages.java.lang.reflect.Array` 会被解析成 JS 的 Array

想用 `HttpURLConnection` 自己发请求时，典型写法是：

```js
var tmp = Packages.java.lang.reflect.Array.newInstance(Packages.java.lang.Byte.TYPE, 4096);
// → TypeError: newInstance 不是函数，它是 object。
```

Rhino 把 `java.lang.reflect.Array` 解析到了 JS 全局 `Array` 上。
**改用 `BufferedReader` 逐行读**，最简单也最稳：

```js
var rd = new Packages.java.io.BufferedReader(
  new Packages.java.io.InputStreamReader(conn.getInputStream(), 'UTF-8'));
var sb = '', ln = '';
while ((ln = rd.readLine()) !== null) { sb += ln; }
rd.close();
```

## 3. 最终可用的"与作用域无关"取文本函数

```js
function jmGetText(url, tmo) {
  var u = S(url);
  if (!u) return '';
  var to = tmo || 15000;
  var conn = null;
  try {
    var ur = new Packages.java.net.URL(u);
    conn = ur.openConnection();
    conn.setConnectTimeout(to);
    conn.setReadTimeout(to);
    conn.setInstanceFollowRedirects(true);
    conn.setRequestProperty('User-Agent', UA);
    conn.setRequestProperty('Accept', '*/*');
    if (conn.getResponseCode() !== 200) return '';
    var rd = new Packages.java.io.BufferedReader(
      new Packages.java.io.InputStreamReader(conn.getInputStream(), 'UTF-8'));
    var sb = '', ln = '';
    while ((ln = rd.readLine()) !== null) { sb += ln; }
    rd.close();
    return sb;
  } catch (e4) {
    try {   // 兜底：$J 已注入时可用
      var r = J().connect(u, '{"User-Agent":"' + UA + '","Accept":"*/*"}', to);
      if (r) return S(typeof r.body === 'function' ? r.body() : r.body);
    } catch (e5) { }
    return '';
  } finally {
    try { if (conn) conn.disconnect(); } catch (e6) { }
  }
}
```

同样思路的 AES 解密兜底（LT 用 JsExtensions，E 版用 JDK）：

```js
function jmAesDec(b64, keyStr) {
  var s = S(b64).replace(/^\uFEFF/, '').replace(/\s+/g, '');
  if (!s) return '';
  try {
    var j = J();
    if (j && typeof j.aesBase64DecodeToString === 'function') {
      var r0 = S(j.aesBase64DecodeToString(s, String(keyStr), 'AES/ECB/PKCS5Padding', ''));
      if (r0) return r0;
    }
  } catch (e) { }
  try {
    var raw = Packages.java.util.Base64.getDecoder().decode(s);
    var ks  = new Packages.java.lang.String(String(keyStr)).getBytes('UTF-8');
    var spec = new Packages.javax.crypto.spec.SecretKeySpec(ks, 'AES');
    var ci   = Packages.javax.crypto.Cipher.getInstance('AES/ECB/PKCS5Padding');
    ci.init(Packages.javax.crypto.Cipher.DECRYPT_MODE, spec);
    return String(new Packages.java.lang.String(ci.doFinal(raw), 'UTF-8'));
  } catch (e2) { }
  return '';
}
```

`md5` 同理要有 JDK 兜底（`Packages.java.security.MessageDigest`），
因为 `md5Encode` 在共享作用域里也是 object。

## 4. 自查清单

以后遇到「curl 能拿到、书源拿不到」，按这个顺序查：

1. 这个 URL 是**源站域名**还是**第三方域名**？
2. 书源 `header` 规则里有没有 `Authorization` / `Cookie` / 自定义鉴权头？
3. 若第 2 条为是，且第 1 条为第三方 → 就是本坑。
   第三方常见反应：阿里 OSS / 字节 TOS 报 `InvalidArgument: Unsupported Authorization Type`；
   Cloudflare 报 403；某些 CDN 直接断连。
4. 修法二选一：
   - **推荐**：header 规则去掉鉴权头，源站请求在 `jmAjax()` 里显式带（本案例采用）
   - 临时：该请求改用 `J().connect(url, 显式头)`（`headerMapF` 分支会整体替换）
5. 别忘了 `J().connect` 在 jsLib 里可能是空壳 → 加 `Packages.java.net` 兜底。

## 5. 附带发现：`java.head()` 在 jsLib 里同样不可用

`java.head(url, header, timeout)` 在规则作用域能用，在 jsLib 函数里是 object。
测速要自己写 `HttpURLConnection`（见 `cdnPing()` 的实现）。

## 6. 验证记录

| 验证项 | LT 版 | E 版 |
|---|---|---|
| `refreshHosts()` 拉到 5 条线路 | ✅ 48ms | ✅ 158ms |
| 解密出的线路表 JSON | ✅ 4+5 条 | ✅ 同 |
| `check_source` | ✅ 1/1 | — |
| 全链路（搜索→详情→目录→正文 36 页） | ✅ | ✅ |

线路表实测解出：

```json
{"Setting":["www.cdnutc.club","www.cdnutc.cc","www.cdngwc.net","www.cdngwc.club"],
 "Server":["www.cdnutc.club","www.cdnutc.cc","www.cdngwc.net","www.cdngwc.club"],
 "jm3_Server":[["www.cdnutc.club","線路1"],["www.cdnutc.cc","線路2"],
               ["www.cdngwc.net","線路3"],["www.cdngwc.club","線路4"],
               ["www.cdnutc.me","線路5"]]}
```

注意：内置 `HOSTS` 第一条是 `www.cdnhjk.net`，而官方线路表里**没有**它，
换成官方线路后 `setHost(list[0])` 会切到 `www.cdnutc.club`（实测 API 200 可用）。
