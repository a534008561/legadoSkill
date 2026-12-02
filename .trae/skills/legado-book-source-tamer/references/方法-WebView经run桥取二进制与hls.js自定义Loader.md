# 方法 · WebView 经 run 桥取二进制 + hls.js 自定义 Loader（51sxsx AI剧实战）

## 0. 症状

- 站点播放页在手机浏览器正常，Legado 内播不了；
- 原生 `<video src="...m3u8">` 报 `video.error.code=4`（MEDIA_ERR_SRC_NOT_SUPPORTED）；
- `java.webView(null, m3u8, ...)` → `net::ERR_CONNECTION_RESET`；
- `java.ajax(m3u8)` 正常（Legado 的 OkHttp 请求栈能连）；
- `java.ajax(seg.ts)` 返回长度只有真实字节数的一半，且夹着两万多个 `U+FFFD`（按 UTF-16 解码，二进制已不可逆）。

## 1. 结论

- 该 CDN 只放行 Legado 的 OkHttp 请求栈（`AnalyzeUrl`），WebView/Chromium 网络栈被 RST；
- 原生 `<video>` 也走 WebView 网络栈 ⇒ 必然失败，换 UA/Referer/协议都无用；
- 唯一可行：页面里用 **hls.js** 播放，但把 manifest / key / 分片的请求全部改走 Rhino 的 `AnalyzeUrl.getByteArray()`。

## 2. 字节通道：`AnalyzeUrl.getByteArray()`

```js
var A = Packages.io.legado.app.model.analyzeRule.AnalyzeUrl;
var b = new A(url).getByteArray();                 // byte[]，无损
String(Packages.android.util.Base64.encodeToString(b, 2)); // 2 = NO_WRAP
```

- 不要用 `java.ajax`：返回 String，二进制被 UTF-16 解码，长度减半且不可逆；
- 不要用 `new Packages.okhttp3.OkHttpClient()`：默认 TLS 指纹会被站方 RST，只有 Legado 客户端配置的 OkHttp 才通；
- 实测 1.7MB 分片约 0.5s，base64 后 2.28MB；字符串经桥传回 WebView 无压力。

## 3. 把 `run` 挂到 window（官方支持）

订阅源「预注入JS」是在注入 IIFE 内执行的，能直接拿到内置的 `run/ajaxAwait/...`，但默认不暴露到 window。官方《订阅源规则帮助》明确写了要自己挂：

```js
// preloadJs
try { window.__SJ_RUN = run; } catch (e) {}
```

页面里：

```js
window.__SJ_RUN(code).then(function (r) { /* r 是字符串 */ })
```

注意：`run` 的参数与返回值都是字符串；代码在 Rhino 里执行，可用 `Packages`，最后一个表达式即返回值。

## 4. hls.js 自定义 Loader

```js
function BridgeLoader() {}
function mkStats(n) {
  var t = new Date().getTime();
  return { aborted: false, loaded: n, total: n, retry: 0, trequest: t, tfirst: t, tload: t };
}
BridgeLoader.prototype.load = function (ctx, cfg, cb) {
  var url = String(ctx && ctx.url || '');
  var rt = String(ctx && ctx.responseType || '');
  var isText = (ctx && ctx.type === 'manifest') || rt === 'text' || rt === 'json';
  if (isText) {
    try {
      var txt = String(J.ajax(url));
      cb.onSuccess({ url: url, data: txt, code: 200 }, mkStats(txt.length), ctx, null);
    } catch (e) { cb.onError({ code: 0, text: String(e) }, ctx, null); }
    return;
  }
  bytesB64(url, function (b64) {
    var bin = atob(b64), n = bin.length, u8 = new Uint8Array(n);
    for (var i = 0; i < n; i++) { u8[i] = bin.charCodeAt(i); }
    cb.onSuccess({ url: url, data: u8.buffer, code: 200 }, mkStats(n), ctx, null);
  }, function (er) { cb.onError({ code: 0, text: String(er) }, ctx, null); });
};
BridgeLoader.prototype.abort = function () {};
BridgeLoader.prototype.destroy = function () {};
```

```js
var opts = {
  enableWorker: false, maxBufferLength: 30,
  loader: BridgeLoader, pLoader: BridgeLoader, fLoader: BridgeLoader
};
hls = new Hls(opts);
hls.on(Hls.Events.MANIFEST_PARSED, function () { v.play().catch(function () {}); });
hls.on(Hls.Events.ERROR, function (e, d) { if (d && d.fatal) { /* 换线路 */ } });
hls.loadSource(u);
hls.attachMedia(v);
```

铁律：

1. 回调签名必须是 `onSuccess(response, stats, context, networkDetails)`；**stats 不能省**（ABR 要读 `trequest/tload/loaded`），漏了会把 context 当 stats，下一跳拿到 null 直接崩。
2. `loader`、`pLoader`、`fLoader` 三个都要设：hls.js 取 loader 时 `pLoader/fLoader` 优先于 `loader`。
3. manifest 用 `J.ajax`（文本），key 与 fragment 用 run 桥（二进制）；hls.js 自己会做 AES-128 解密与 TS demux，**不要自己解密**。
4. 页面必须显式引入 hls.js（如站点自带的 `/static/player/dplayer/hls.min.js`，实测含 `loader/pLoader/fLoader` 配置位）。
5. 只对“WebView 网络不通、OkHttp 能通”的线路启用桥；其它线路继续原生 `<video>`，避免把原本能播的链路改坏。

## 5. 实测数据（vod.djqiepian.app，2026-12-02）

- manifest：43 个分片 × 6s，总时长 256s，VOD，1 个 `AES-128` KEY（`URI="key.key"`）；
- key 16B；分片 1,710,624B；`AES/CBC/PKCS5Padding` 解密后 1,710,612B，`mod 188 = 0`，首字节 `0x47`（MPEG-TS 同步字节）；
- base64 2,280,832 字符；单分片获取+解码约 0.7s。

## 6. 内容缓存提醒

播放器 HTML 是 ruleContent 在“首次打开文章”时生成并缓存的；模板改动后，**已打开过的旧文章仍是旧模板**，需要换一篇没打开过的文章或清除该文章缓存。
