# 方法：登录接口返回 code=200 却没 jwttoken —— 只给 AVS 会话值

> 来源：禁漫天堂免代理直连源 v23 实战（2026-12-14，LT + E 双端实测）
> 现象关键词：「源站没给凭证」、「登录成功但没凭证」、`code=200` + 用户信息齐全

## 0. 现象

登录接口 HTTP 200、`code=200`、用户信息字段全都正常返回，但代码报「源站没给凭证」。

## 1. 根因：源站换了凭证字段

禁漫 2.1.14 的 `/login` 返回 `data` 里 **已经没有 `jwttoken` / `jwt` / `token`**，
只给一个 `s`：

```
返回 keys: uid,username,email,emailverified,photo,fname,gender,message,coin,
          album_favorites,s,level_name,level,nextLevelExp,exp,expPercent,badges,
          album_favorites_max,ad_free,ad_free_before,charge,jar,
          invitation_qrcode,invitation_url,invited_cnt

jwttoken=undefined | s=5a5f11e6cc89b6c084f5fd64e542f226 | uid=2851847 | username=a534008561
```

`d.s` 就是 **AVS 会话值**（服务端 Cookie `AVS=xxx`）。

旧代码：

```js
var jwt = S(d.jwttoken || d.jwt || d.token);
if (!jwt) return say('登录失败：源站没给凭证');   // ← 永远命中
```

## 2. 修法：两种凭证都认

```js
var jwt = S(d.jwttoken || d.jwt || d.token);
var avs = S(d.s || d.avs);
if (!jwt && !avs) return say('登录失败：源站没给凭证');

lgPut('jwt', jwt);
lgPut('avs', avs);

var hh = {};
if (jwt) hh['Authorization'] = 'Bearer ' + jwt;
if (avs) hh['Cookie'] = 'AVS=' + avs;
SR().putLoginHeader(JSON.stringify(hh));
```

配套三处要一起改，否则登录态判定/请求头仍会漏：

```js
function jwAvs()    { return lgGet('avs'); }
function jwLogged() { return (jwToken() || jwAvs()) ? true : false; }   // 原来是 jwToken() ? true : false

function hdrFor(t, post) {
  ...
  var jwt = jwToken(), avs = jwAvs();
  if (jwt) h += ',"Authorization":"Bearer ' + jwt + '"';
  if (avs) h += ',"Cookie":"AVS=' + avs + '"';
  return h + '}';
}
```

## 3. 实测：两种凭证单独发请求都能通

拿 `/daily?user_id=...` 做对照（只带 AVS vs 只带 Bearer）：

| 凭证 | code | 解密后内容 |
|---|---|---|
| 只有 `Cookie: AVS=...` | 200 | `{"daily_id":75,"three_days_coin":"150",...}` |
| 只有 `Authorization: Bearer ...` | 200 | 同上 |

→ 说明源站**同时接受**两种，不必非此即彼。保留两条写头逻辑最稳。

## 4. 一个容易忽略的坑：`putLoginHeader` 里的 Cookie 会被拆走

`BaseSource.putLoginHeader`（两端同构）：

```kotlin
fun putLoginHeader(header: String) {
    val headerMap = GSON.fromJsonObject<Map<String, String>>(header).getOrNull()
    val cookie = headerMap?.get("Cookie") ?: headerMap?.get("cookie")
    cookie?.let { CookieStore.replaceCookie(getKey(), it) }
    CacheManager.put("loginHeader_${getKey()}", header)
}
```

也就是说 `Cookie` 会被**同时**写进 `CookieStore`（按书源 key 归属）和 loginHeader。
这不影响功能，但调试时 `getHeaderMap(true)` 里能同时看到 `Authorization` 和 `Cookie`，
不要以为是重复注入了。

## 5. 自查清单

以后遇到「登录接口 200 但报没凭证」：

1. 把 `data` 的所有 key 打出来（别只看 `jwttoken`）
2. 找可疑的短字段：`s` / `avs` / `session` / `sid` / `access_token` / `ticket`
3. 拿它当 Cookie 单独请求一个需要登录的接口（如 `/daily`）验证
4. 认证头写成「有 A 就发 A，有 B 就发 B」，而不是二选一
5. 记得同步改 `jwLogged()` 和 `hdrFor()`，否则登录成功但功能仍不可用

## 6. 调试技巧：怎么在书源里打印 data 的全部 key

```js
var r = lgReq('login', '', 'username=xxx&password=yyy');
var keys = [];
for (var k in r.data) { if (Object.prototype.hasOwnProperty.call(r.data, k)) keys.push(k); }
java.longToast('KEYS=' + keys.join(','));
```

Rhino 里 `for...in` 能遍历 Java Map 转换后的 JS 对象，
但**必须**加 `hasOwnProperty` 过滤（否则会把原型链上的方法名也列出来）。
