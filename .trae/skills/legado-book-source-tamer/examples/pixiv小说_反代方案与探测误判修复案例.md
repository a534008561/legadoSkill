# 案例：🌈pixiv小说 修复（自建反代方案，2026-12-04）

## 需求

用户：「修复（🌈pixiv小说）直连，修复它免代理直连功能，参考 https://github.com/ZZCYUN/IllustFerry」
后续明确：「图片不用管，重要的是文字内容」→「我不需要 echrelay，希望书源本身就能免代理直连」
→「清除 ech 按钮，保持现在自建代理」

## 最终结论

**书源内免代理直连不可行**（四层封锁），**自建反代是唯一实际方案**。
本次真正修好的是三个会让「反代明明正常却被判失败」的 bug。

## 一、为什么免代理直连不可行（穷举实测）

沙盒 = 上海移动 AS9808（真实国内网络）+ 用户真机双验证。

| # | 方案 | 结果 |
|---|---|---|
| 1 | 裸域名直连 | ❌ RST（TCP 通，ClientHello 即断）|
| 2 | `dnsIp` 指定真实 CF IP | ❌ RST（SNI 仍暴露）|
| 3 | CF 非标准端口 2053/2083/2087/2096/8443 | ❌ 全部 RST |
| 4 | CF 跨 zone（pixivision SNI 打 app-api）| ❌ 403 |
| 5 | 无 SNI | ❌ handshake_failure |
| 6 | 尾点/大写/空格/punycode | ❌ RST |
| 7 | Tokyo 源站 public-api（无 SNI 可达）| ⚠️ v1 API 已下线 404 |
| 8 | QUIC/HTTP3（真 SNI）| ✅ 通，但 Legado 做不到 |
| 9 | ECH（`ECH accepted=true`）| ✅ 通，但 Legado 做不到 |

## 二、Legado 为什么做不到 8 和 9

```kotlin
// E 版 CronetHelper.kt —— 硬逻辑
private fun customHost(url: String): String {
    val urlIp = customIp.remove(url)
    if (urlIp != null) return url.replaceFirst(host, urlIp)  // ← SNI 变 IP
    ...
}
```

- `HostResolverRules` 被注释，`options` 是 `lazy val` 只读
- `dnsIp` 与 Cronet 互斥（设 dnsIp 即移除 Cronet 拦截器 → Conscrypt → RST）
- Cronet `AsyncDNS` 走明文 UDP:53 → 污染 IP → `ERR_CONNECTION_TIMED_OUT`
- JS 沙盒无 TLS API（`Packages` 反射被 R8 阻断、`JavaAdapter` 不可用）

⇒ **必须自建反代**（Deno Deploy / CF Worker）或系统代理/VPN。

## 三、本次真正修好的三个 bug

### bug1 探测误判（最致命）

```js
// jsLib gethd() 里
// ❌ 旧
let p = _pr(java.get('https://app-api.pixiv.net/v1/novel/ranking?...', {...}, 8000));
rc = (p.code==200 && p.body.indexOf('illusts')>=0) ? '1' : '0';
// pixiv 强制 Authorization，无 token 必 400 → rc='0' → throw '⛔ API 不可达'
// → 即使自建反代完全正常也被误杀

// ✅ 新
rc = (p.code > 0) ? '1' : '0';   // 拿到任何 HTTP 状态码 = 网络通
```

### bug2 HttpStatusException 未捕获

```js
// ❌ 旧
try { java.get(url, hdrs, 8000); } catch(e) { rc='0'; }

// ✅ 新
catch(e) {
  let em = String(e && e.message ? e.message : e);
  if (/Status=\d{3}/.test(em)) rc='1';
  else if (/HttpStatusException/.test(em)) rc='1';
  else rc='0';
}
```

### bug3 代理协议硬编码 https

```js
// ❌ 旧：nu = 'https://' + px + '/' + path
// ✅ 新：
let isLocal = /^(127\.|localhost|0\.0\.0\.0|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(px)
           || /:\d+$/.test(px);
let sch = isLocal ? 'http' : 'https';
```

## 四、验证结果

| 环节 | 耗时 | 结果 |
|---|---|---|
| 搜索 | 0.99s（修复前 3.7s）| 30 本 ✅ |
| 详情 | 0.6s | 225.2万字 ✅ |
| 目录 | 4.2s | 140章 / 5页 ✅ |
| 正文 | 5.1s | 完整内容 ✅ |

`check_source` 1/1 通过。

## 五、可复用经验

1. **可达性探测判据**：拿到任何 HTTP 状态码 = 网络通；只有 DNS/超时/TLS 失败才是不可达。
   业务 400/401/403 恰恰证明链路正常。
2. **`java.get`/`java.post` 走 jsoup**：非 2xx 抛 `HttpStatusException: Status=NNN`，
   必须 catch 后从 message 提取状态码。
3. **JS 单引号字符串禁止跨行**：JSON 里 `\n` 是真实换行 → Rhino 语法错 + 行号偏移。
   用 `['a','b'].join(String.fromCharCode(10))`。
4. **`debug_source` 与 `eval_js` 的 source 上下文隔离**：
   `eval_js` 里 `source.put` 不影响 `debug_source`。
5. **失败缓存 TTL 要短**（60s），否则一次抖动让用户 10 分钟用不了。
6. **代理地址协议按形态判断**：自建反代 https，本地/内网 http。
7. **SNI 封锁的鉴别**：TCP 通但 TLS 瞬间 RST = SNI 黑名单；
   换 IP 无效、换端口无效、跨 zone 403 —— 这些都指向「必须走反代」。
