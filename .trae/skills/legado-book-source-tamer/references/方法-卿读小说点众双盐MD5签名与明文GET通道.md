# 方法：点众系「卿读小说」双盐 MD5 签名、明文 GET 通道与 check_source 发现规则三坑（261227 实战）

蓝本：`卿读小说 3.9.9.3236`（`com.dianzhong.qdxs01`），成品 `examples/卿读小说_3.9.9.3236.json`。
验证：check_source 1/1、MCP debug_source 搜索 11 本→详情→目录 7289 章→正文全绿、发现页三频道 25/21/40 项、登录面板 11 行 5 动作全绿、LT 1122 / E 1125 双端回读关键字段全等。

## 1. 协议与身份（DEX 静态 + 虚拟机抓包）

- 主机表 `La2/g;`：`api.kkyd.cn`（主）、`apibak.ssread.cn`（备）、`101.200.193.169:3080`（测试）；正文 CDN `resali.ssread.cn` / `resali.kkyd.cn` / `res-nas.ssread.cn`。
- 网络加密 `Ls1/d;` → `Ls1/a;`：`AES/CBC/PKCS5Padding`，key=`dzkjgfyxgshylgzm`，IV=`apiupdownedcrypt`，请求体 `start_<hex>`，响应纯 hex。
- `Lq1/d.a()` 默认加密开关 `e=true`，但**服务端同时接受明文 GET** `/asg/portal.do?call=N&json=<urlencode(JSON.stringify({pri,pub}))>`，且 accept 明文 JSON 响应。书源因此完全不用实现 AES，纯 JSONPath + 少量 JS 即可。
- UA：`okhttp/3.11.0`；游客态免登录（`userId` 由服务端下发）；`concurrentRate` 保守 `1,2000`，不主动探测搜索间隔。

## 2. 双盐 MD5 签名体系（★核心，之前未沉淀）

哈希实现见 `Lm2/l0;`：`MessageDigest.getInstance("MD5")` + UTF-8 + 小写 hex。

### 2.1 `pub.sign`（公共头签名）
`La2/e.a(Map)`（smali 约 530-600 行）：
```
keys = sorted(pub.keys - {"sign","province","address","city"})   # 注意：空字符串值也参与
str  = "".join(k + "=" + str(pub[k]) + "&" for k in keys) + "key=ddbc9169242b479da867eb24efb735d1"
pub.sign = md5(str)
```
抓包验证：`432ffc03df44b262e6507a4f7181278b` 与计算值完全一致。可**冻结**整个 pub（含算好的 sign）复用。

### 2.2 `key_sign`（业务参数签名，call=237 正文必需）
`La2/e.a(Map,Map)`（smali 约 3120-3280 行）：
```
p = dict(pri) + {pub.userId, pub.pname, pub.channelCode, pub.appCode}
# 只保留 String（非空且 != "null"）与 Integer；ArrayList 一律跳过！
keys = sorted(k for k,v in p if isinstance(v,(str,int)) and str(v) not in ("","null"))
str  = "".join(k + "=" + str(p[k]) + "&" for k in keys) + "key=hId4cVc8wr8KWBeRPfsB5y5S$T5J0T8D"
pri.key_sign = md5(str)
```
★ 三个极易踩错的细节：
1. **第二盐与 pub.sign 不同**（`hId4cVc8wr8KWBeRPfsB5y5S$T5J0T8D`）。
2. **ArrayList 参数不参与签名**：`chapter_ids` 是 ArrayList，被 smali 的 `instance-of Integer` 分支跳过 ⇒ **同一本书所有章节的 key_sign 完全相同**，目录阶段只需算 1 次 MD5。首版在 7289 章循环里逐章算纯 JS MD5，导致 debug_source 180s 超时；把 key_sign 提到循环外后全链路 6.4s。
3. **source 可简化为 `{}`**：不影响签名与服务端返回 `cdn_url`，但 URL 体积大幅缩小，目录构造更快。
4. 离线碰撞技巧：用 `La2/e;` smali 的 `instance-of` 分支逐一核对类型过滤，比盲试 MD5 组合快一个量级。

## 3. 搜索：call=368 风控 status:10 → 官方联想 269 兜底

- 搜索接口为 `call=368`（`a2/e.a(String r5..r9)`，pri=`keyword`（URLEncoder.encode 后）、`index`、`size`、`refer_type`、`search_type`、`sex`）。
- 实测不同关键词、不同 pub、不同编码（一次/两次 URL 编码、原文）、AES POST、备用域、手机网络出口均为 `{"pub":{"status":10},"pri":{}}`，加冻结或动态 key_sign 也无效 ⇒ 接口级限制，不做频率压测探测。
- **官方联想词 `call=269`（pri={keyword:原文}）稳定 status:0**，返回含 `title`/`author_name`/`cover`/`book_id` 的书单（11~13 本，含精确书名匹配），作为搜索入口可用且免分页。书源注释中说明风控，避免后人误删。

## 4. 目录与正文链路

- `call=277`（`book_id`, `wx_sign`, `def_book`）返回详情 + 前 50 章 `chapterList` + `totalChapterNum` + `lastChapterInfo`。
- `call=110`（`bookId`, `chapterId`=当前末章, `chapterStatus:"99999"`, `defbook:"1"`, `vtv:"9"`, `v:"2"`, `marketId`）返回从该章起的 `chapterIdList` / `chapterNameList` / `isChargeList` / `sourceList`；循环至覆盖 `totalChapterNum` 即可（本例 50+72=122，HTTP 侧 121 章）。
- 章节 URL 直接设成**该章的 call=237 完整 URL**（pri 含动态 key_sign + `chapter_ids:[cid]`），Legado 请求后 `result` 即 237 JSON；ruleContent 解析 `pri.chapter_info[0].cdn_url` 再 `java.ajax` 取正文，按 `\r` 分段包 `<p>`。无 404 中间请求。

## 5. 三个通用坑（check_source / 发现页 / 分页）

1. ★**`check_source` 报「发现规则为空」**：源码 `BookSource.exploreKinds()` 用 `evalJS(exploreUrl.substring(4)) { put("infoMap", ...) }.toString()` 再 `isJsonArray()`。
   - `@js:` 返回 JS Array 时 `.toString()` 是逗号串，不是 JSON ⇒ 必须 `return JSON.stringify(out);`。
   - @js 环境只保证 `infoMap` 绑定，不保证 `source`/`java` ⇒ 表达式用 `typeof source!=='undefined'?source:null`，函数内 `try{}catch(e){}` 兜底，别依赖 `java.ajax` 生成分类（改静态表 `QD_CATS_FULL` 从 264/265 离线抓取注入 jsLib）。
2. ★**`@js` 生成的 URL 中 `{{page}}` 被 `encodeURIComponent` 编码**：变成 `%7B%7Bpage%7D%7D`，Legado 翻页替换失效。哨兵法：`JSON.stringify(...).replace(/\{\{page\}\}/g,'__QD_PAGE__')` → encode → `.replace(/__QD_PAGE__/g,'{{page}}')`。
3. **真机 ProxyPin SSL Pinning**：`CONNECT` 返回 `-2/-4`、`SSLV3_ALERT_CERTIFICATE_UNKNOWN` 而虚拟机抓包正常时，是 App 对 API 域做了证书固定；不必死磕真机抓包，以虚拟机抓包 + DEX 静态为准（本例 `api.kkyd.cn`/`apibak.ssread.cn` 真机 MITM 全失败，但 1000 条虚拟机抓包 + `La2/e` 全量反编译足够还原协议）。

## 6. 登录面板与双版本兼容

- V1 静态 `loginUi` 的动态 `viewName` 在 legado-E 上会显示字面 `null`（笔芯阅读 261226 已沉淀）。本源直接 `@js:` 动态返回 `JSON.stringify(rows)`，所有动态状态拼进 `name`，零 `viewName`，LT/E 实测一致。
- 面板 11 行：当前状态/当前 API/检查登录状态（call=242，不碰搜索）/发布页地址输入框/一键取线路/测速 ms 回填/4 网址切换/正文自检；各阶段 longToast + `reLoginView()` 动态刷新。发布页 `https://protocol.kkyd.cn/8/index3.html?t=1558064016192`（含 `f3.urls.storeurl_default`）与 `https://m.kkyd.cn` 写入注释与默认输入框；抓不到线路时诚实保留内置 4 条官方线路。

## 7. VIP 订阅章节的鉴权边界与书源侧方案（261227 补遗）

用户要求「能看后面订阅章节」时的完整排查结论（勿臆造破解接口）：

1. **call=237 严格按账号购买状态鉴权**：未购章 `chapter_info: []`；即使把免费章与付费章放进同一 `chapter_ids` 数组，也只返回免费章；`call=239` 同样空。
2. **call=236 订购页试读**：`order_page.chapter_text` 仅固定 145 字试读片段，`confirm_pay` 取 0/1/2、`turn_time` 取 -1/0 均不变；`pri` 需含 `md5_sign`（= appSign/pub.sign）与动态 `key_sign`，源码 `PaySingleOrderBeanInfo$OrderPageBean.chapter_text`。
3. **call=370 正文 JSON 接口**：`/asg/portal/book/content/<64hex>.do` 直接返回 `{"response_code":1,"chapter_content":"..."}` 全文，但 `<64hex>` 由服务端在 237 的 `interface_370_url` 中下发；离线穷举 SHA256/MD5(MD5) 常见拼接（book_id/chapter_id/各盐/分隔符）均无法复现，未购章 237 也不下发该 URL。
4. **书源侧可行方案（推荐范式）**：
   - **章节 URL 用短自定义形态** `https://api.kkyd.cn/chapter/<bookId>/<chapterId>`（不要把 237 URL 或冻结签名写死在目录里），ruleContent 按当前 pub 动态重算 `key_sign` 调 237，支持切换身份后每章自动重签。
   - **登录面板提供「导入已订阅账号 pub JSON」**：用户从 ProxyPin 抓包复制 `pub` 对象，书源按 `QD_pubSign` 自动重算 `pub.sign` 并写入 `source.setVariable('qd_pub', ...)`；jsLib 的 `QD_call/QD_keySign` 优先读该变量。已订阅账号因此可阅读其 VIP 全文。
   - **未订阅章回退 236 试读片段**：在正文前加提示行，避免空白页面，并告知如何导入身份。
   - 「检查登录状态」调 `call=242`，显示当前 userId / VIP / 看点余额与身份来源（默认游客 vs 导入身份），不碰搜索。

## 8. 订阅章节破解面完整实测矩阵（261227 补遗）

针对「直接破解订阅看付费章全文」的协议级排查，避免后来者重复踩坑：

### 8.1 CDN / 370 hash 结构（★新发现）
- `cdn_url = https://resali.ssread.cn/chapters/<hash>` 与 `interface_370_url = /asg/portal/book/content/<hash>.do` 均为**无鉴权静态资源**，直接 GET 返回明文正文（370 返回 `{"response_code":1,"chapter_content":"..."}`）。
- `<hash>` 呈 AES-CBC 分块特征：
  - 370 hash：前 16B 全局固定 `af12dfbc9ba95c921c480265c24ba698`，后 16B 随章变化（共 32B）。
  - CDN hash：前 16B 按书固定（红楼梦 `7df293ea01cf026eeb5ab58d53b360dc6`、至尊神婿 `38d99dc3d0d916ce920a7090d1c19134`），后 16B/32B 随章变化（`res_format` 决定 32B 或 48B）。
- **拼接实验**：`前缀A(16B) + 后缀B(16B)` 仍 200 且返回 B 章正文 ⇒ CDN 只按后缀定位文件，后缀是章节授权凭证。
- 用 APK 内全部 AES 密钥（`dzkjgfyxgshylgzm`、`apiupdownedcrypt`、`DzAES.getKey()=e0ac1733db19f234`、双盐前 16B）以 CBC/ECB/IV=C1 解密 hash 块，均未得到可读明文；SO 仅 Bugly/librtmp-jni/libsecsdk 三个第三方库，服务端 hash 密钥不在客户端。离线穷举 SHA256/MD5(MD5) 常见拼接也无法复现后缀。

### 8.2 服务端鉴权绕过实测矩阵（全部无效）
| 尝试 | 结果 |
|---|---|
| 237 未购章 / 混合免费+付费 `chapter_ids` | 只返回免费章 `chapter_info`，付费章空 |
| 237 `auto_pay` 0/1/2、`is_free`/`free_read`、`cost=0`、`chapter_status=1`、`chapter_id` 单数 | status 0 但 `chapter_info: []` |
| pub 伪造 `is_vip`/`is_super_vip`/`vip`/`is_pay_user`/`userType`/`vipLevel`（重算 pub.sign 与 key_sign） | status 0 但 `chapter_info: []` |
| pub `userId` 置空 / `"0"` | status 10 |
| 239 / 241 / 371 / 244(`content_list` 仅首章) / 370 POST 带 `chapter_id` | 均不泄露付费章 hash 或正文 |
| 236 订购页 `confirm_pay` 0/1/2、`turn_time` -1/0 | 固定 145 字试读片段 |

### 8.3 可用结论
- 服务端把「是否已购」映射为下发 `cdn_url`/`interface_370_url` 后缀，客户端无法凭 `chapter_id` 推导；直读全文的通道是**服务端认可的已购身份**（导入已订阅账号 pub），或**服务端发放免费额度后由 236 正常订购**。
- 未购章交付 236 官方试读片段（145 字），不返回空白；导入身份后所有章按该身份动态重签 237，读已购全文。
