# 方法：ProxyPin 抓包逆向聚合阅读 App 新协议，并在 Legado 里复现 AES 解密链路

> 来源：2601105「🐈 猫眼看书」书源修复实战（ProxyPinMCP2 + LegadoTEAM + MTmcp2 三工具联动）。
> 适用：站点 App 整体换域名/换接口/换加密，旧书源搜索卡死；需要从抓包数据里还原协议并在书源 JS 里复现解密。

---

## 0. 三工具分工（本次验证有效）

| 工具 | 用途 |
|---|---|
| **ProxyPinMCP2** | `list_flows` 按 host/keyword 找接口；`get_flow_detail` 看完整请求头（App 指纹头 `pt/version/channel/package/stamp/sign`）；`get_flow_body` 拿完整响应正文；`send_request` / `replay_flow` 做对照实验 |
| **MTmcp2** | `mt_apk_list_available_apks` + `mt_apk_workspace_open` 打开用户放在 Home 的 App APK；`mt_apk_dex_read_pseudocode` 看加固壳 StubApp；`mt_apk_native_inspect` 判断 `assets/*.jpg` 是不是真 dex/ELF |
| **LegadoTEAM** | `eval_js` 探测 `java.*` API 真实签名；`save_source` 落库；`debug_source` 跑搜索→详情→目录→正文全链路；`get_http_logs` 看 App 实际出口请求 |
| 沙盒 Python | `pycryptodome` / `gmssl` 做协议爆破、已知明文攻击、批量抓页面 |

**关键：先让用户把 App 打开并操作一遍**（搜索、进详情、翻目录、读正文），ProxyPin 才会捕获到完整接口链。本次用户搜索「逆天邪神」「我真没想重生啊」时抓到了 `s.yutinglu.com/v4/1/lists.api` 与 `d/catalog/chapter/book` 全套端点。

---

## 1. 根因定位：旧书源为什么卡死

旧书源 `bookSourceComment` 里维护 13 个 `api.{domain}.com` 域名，`run()` 用 `java.ajaxAll([url])[0]` 逐个试。对照实验结论：

- `api.longchunbajiao.com` 等 5 个 old-aes 域返回 `{"code":200,"data":{}}`（伪装空结果）
- `api.yybhsl.com` 等 4 个 TCP RST
- `api.xingliangglobal.com` / `yuanxifayi.com` / `xqjcool.com` / `fangweicong.com` 的 **`/search` 仍可用**（明文旧协议，返回 15 条），但 **`/novel/{id}` 与 `/novel/{id}/chapters` 全部 Connection refused**
- 结论：域名池整体退役 → `ajaxAll` 每个域名超时 → 搜索超过 60s 无结果（**空结果伪装 + 超时叠加**，极易误判成书源规则错）

修复方向不是「补几个新域名」，而是**整体迁移到抓包里出现的新域 `yutinglu.com`**。

---

## 2. 新协议逆向：base64 → seed/IV/CT/tail → AES-256-CBC

抓包响应统一形态：

```json
{"code":1,"data":{"ver":1,"content":"<base64>"}}
```

Python 侧 `base64.b64decode(content)` 后结构（多端点对照实锤）：

```
[0:16]    seed  16B，Base32 可见 ASCII 串（如 HR63984XKG9PCG4J / 1GS9B5WSNUZCDMH3）
[16:32]   IV    16B 随机二进制
[32:-16]  CT    N*16B，AES-256-CBC 密文
[-16:]    tail  16B 可见串（干扰）
```

**密钥：`K = SHA256(seed 的 16 个 ASCII 字节)`，取完整 32 字节（AES-256）。**
⚠️ 取前 16 字节当 AES-128 是本次最大的坑，所有 Legado 侧 `BadPaddingException` 都源于此。

**必须用 `AES/CBC/NoPadding`**：服务端覆盖了首块明文（解密后第一块是乱码，第二块起才是 `data_conf":5,...` / `id":19878,...`），且尾部是 `\b`×8 之类的非标准填充，PKCS5/7 校验必失败。

**明文首块被覆盖 → 需补 JSON 前缀**（按端点类型枚举）：

| 端点 | 补前缀 | 结果 |
|---|---|---|
| `/v4/1/lists.api?keyword=..&form=1` | `{"list":[{"` | `{list:[100条],author:[]}` |
| `/book/details/v4/{id前段}/{id}.html` | `{"book_id":1` | 详情对象（name/author/remark/last_chapter_name…） |
| `/book/source/v4/...` | `{"list":[{"site_id":1` | 书源列表（site_path 明文！） |
| `/book_city/v7/...`、`/classify/v4/index.html` | `{"list":[{"` | 书城/分类 |

补之前先 `while(cc<32||cc===127) r=r.slice(0,-1)` 去尾部控制符，否则 `JSON.parse` 报语法错。

接口清单（全部 `yutinglu.com` 子域，抓包实锤）：

```
s.yutinglu.com        /v4/1/lists.api?keyword={{key}}&form=1&page={{page}}   搜索
d.yutinglu.com        /book/details/v4/{id/1000取整}/{id}.html               详情
d.yutinglu.com        /book/source/v4/{id/1000取整}/{id}.html                 书源列表
conf.yutinglu.com     /v4/android/app.maoyankanshu.novel/normal.html         主配置
book.yutinglu.com     /book_city/v7/... /classify/v4/index.html              书城/分类
catalog.yutinglu.com  /{site_path}                                           目录数组
chapter.yutinglu.com  /{site_path 去 .html}/{n}.html                         正文
```

请求头**不需要** `stamp/time/sign`（对照实验：删掉照样 200），只需：

```json
{"User-Agent":"okhttp/4.9.2","package":"app.maoyankanshu.novel","pt":"1","version":"3.2.1","channel":"normal","xf-appid":"11000001"}
```

---

## 3. ★★★ Legado JS 里复现解密的可靠配方（踩坑 6 轮后定案）

### 3.1 `jsLib` 环境里 `java` 不是方法宿主

`jsLib` 写 `java.base64DecodeToByteArray(...)` →
`TypeError: base64DecodeToByteArray 不是函数，它是 object`（但 `eval_js` 和规则 `@js` 里同名调用正常）。

**铁律：jsLib 只放纯函数骨架，把 java 当显式参数从规则传进去**：

```js
// jsLib
function D(jv,c){ var b=jv.base64DecodeToByteArray(String(c)); ... }
function P2(jv,t,kind){ ... }
// 规则 @js
P2(java,result,'search')
```

### 3.2 SHA-256 与 Java Cipher

```js
var seed=''; for(var i=0;i<16;i++) seed+=String.fromCharCode(255&b[i]);
var key=jv.hexDecodeToByteArray(String(jv.digestHex(seed,'SHA-256'))); // 64 hex → 32B
var A=Packages.java.util.Arrays, C=Packages.javax.crypto.Cipher,
    K=Packages.javax.crypto.spec.SecretKeySpec, V=Packages.javax.crypto.spec.IvParameterSpec;
var ci=C.getInstance('AES/CBC/NoPadding');
ci.init(C.DECRYPT_MODE,new K(key,'AES'),new V(A.copyOfRange(b,16,32)));
var p=ci.doFinal(A.copyOfRange(b,32,b.length-16)), r='';
for(var q=0;q<p.length;q++) r+=String.fromCharCode(255&p[q]);
while(r.length>0){var cc=r.charCodeAt(r.length-1); if(cc<32||cc===127) r=r.slice(0,-1); else break;}
```

- `java.digestHex(seed,'SHA-256')` 对**纯 ASCII** 与 Python `hashlib.sha256(seed.encode())` 完全一致（seed 恰是 Base32 可见串，天然满足）。seed 含高位字节时改 `MessageDigest.update(byte[])`。
- `java.createSymmetricCrypto('AES/CBC/PKCS5Padding',...)` 在首块被覆盖的响应上必 `BadPaddingException` → 用原生 `javax.crypto.Cipher` + `NoPadding`。
- `java.hexEncodeToString(byte[])` 返回 `[B@hash`（Java 对象字符串），**不能**用来转 hex；`java.strToBytes` 对 Latin1 高位字符会按 UTF-8 重编码 → 一律用 `Packages.java.util.Arrays.copyOfRange` 拿 byte[]。

### 3.3 `bookList` 环境两个硬约束（与记忆 /topics/legado-js-env-and-return-type.md 一致）

1. **无 `key`/`page`**：列表规则只能解析 `result`（已抓到的搜索页全文），不要自己拼 URL 再 `ajax`。
2. **顶层 `return` 非法**（`EvaluatorException: 返回的值无效`）：所有返回必须 `(function(){ ... return ...; })()` 包裹。
3. `coverUrl` 等字段的 `@js` 里 `result` 是**整条书籍 JSON 字符串**，需 `JSON.parse(result).image`，不是单字段值。

### 3.4 快速自检脚本（放在 `eval_js`，绑定书源 url）

```js
var t=String(java.ajax('https://s.yutinglu.com/v4/1/lists.api?keyword=逆天邪神&form=1'));
var c=JSON.parse(t).data.content, s=D(java,c);
// 应输出 id":19878,"author":"\u706b\u661f\u5f15\u529b"...
// F(s,'search').list.length 应 = 100
```

---

## 4. 「短密文」爆破方法论（本次未破，但排除了全部常规路径）

`catalog[].name` 与 `chapter.data.content` 是另一套短密文：长度全为 16 倍数（16/32/48/64/80B），**每 100 章共享前 16 字节**（批次 IV/nonce），两次请求同一章密文完全相同（无随机 IV）。

已系统性排除（437k 候选 key × 多结构，全部零真命中）：
- AES-128/256 的 CBC/ECB/CFB/OFB/CTR；SM4-ECB/CBC；DES/3DES/Blowfish/CAST/RC4/ChaCha20/Salsa20
- key 来源：APK 全量 strings、`.jgapp`(faf80baa4bd8a9ba)、`na.czl`(59 条 XOR 编码记录)、conf 全字段、`assets/.jgapp`、加固 so hex 常量、响应头 `Content-MD5`/`ETag`、`stamp/uuid/path/章号` 及其组合 hash
- 明文判据：UTF-8/GBK/GB18030/UTF-16 中文、PKCS7 padding、zlib/gzip/LZ4/zstd magic、章节名「第」前缀、CBC 第2块起与 IV 无关的一致性判据
- 已知明文攻击：`qu/51/01/3d/138` 末章「第3034章 胜利的天平开始倾斜」的完整 KPA（CBC/CFB/CTR/ECB 全结构）
- 明文站点 URL 直连：`www.sjwx.info` 可返回完整 HTML，`www.mianhua.la` / `readlou.com` 403，`www.whzh-xs.com` 返回的是 GBK 书籍首页

**结论：短密文大概率在加固壳 native 层（`libjiagu_a64.so` / `assets/dex/3.9.41-NewVersionEncrypt.jpg`，梆梆加固，MTmcp2 `native_inspect` 判定非 ELF）里用自定义算法/白盒密钥。**

### 降级策略（本次采用）

`source.site_path` 与 `catalog[].path` / `catalog[].url` **全是明文**，所以：
1. 详情 → `source` 拿 `site_path`
2. `catalog.yutinglu.com/{site_path}` 拿目录数组（path/url 明文），章节名用序号兜底
3. 正文走 `url` 直连原始站点 HTML（多模板正文容器正则）
4. 目录规则里遍历多个 source 站点，跳过已知 403/失效域，选第一个直连返回 >2000 字节的

**局限**：原始站点可用性随地域/时间波动（本次实测 `xsjtxt`/`wangshugu` 连接重置、`mianhua.la` 403），正文稳定性不如官方加密接口。要彻底解决仍需脱壳拿短密文密钥。

---

## 5. 交付前实测清单（App 内跑，不要只看 Python 模拟）

```
debug_source(key="逆天邪神")
  ⇒ 搜索页 200 → 列表大小 100 → 书名/作者/分类/字数/简介/封面/详情URL
  ⇒ 详情页 200 → init → last_chapter_name / tocUrl
  ⇒ 目录页 200 → 列表大小 2198 → 首章 URL
  ⇒ 正文页 → 内容
```

本次实测结果：搜索/详情/目录 **全绿**（100 条 / 逆天邪神·火星引力 / 2198 章），正文因源站 403 或 TCP reset 不稳定（已在交付说明里标注）。

---

## 6. 排查心法（避免本次踩过的弯路）

1. **根因会演变**：先以为「域名全死」，对照实验发现 4 个域的 `/search` 还活；再以为「旧协议可修」，发现详情/目录端点全 refused；最后才确定必须整体迁新域。每步都要反向验证组。
2. **实验操作本身会改变环境**：反复 `save_source` 会覆盖正式版，排查用的诊断桩要及时重存。
3. **Python 通 ≠ App 通**：Legado 的 `java`/`jsLib`/规则三套绑定不同、key 长度、padding 模式、顶层 return、变量有无，全要 App 实测。
4. **不要无限爆破**：短密文扫了 40 万+ key 无果后，果断走「明文 path/url 降级」交付，把未破项写清楚，比卡死不交付有价值。
5. **提醒用户 App 内实测**：搜索、进详情、翻目录、读正文四步，尤其正文换几个源站试。

---

## 7. 261106 四工具联动复核（LegadoTEAM + ProxyPinMCP2 + MTmcp2 + **SOmcp**）

> 用户要求「利用所有 mcp 功能 / 用 SOmcp 逆向分析」后的第二轮攻坚。结论：**短密文仍未破，但把「未破」从猜测升级为证据链**，并修掉了旧降级规则的一个实锤 bug。

### 7.1 旧书源的真实 bug（上一轮降级规则没写全）

`ruleToc.chapterList` 里写的是「遍历多个 source，若首章 url 命中 `sjwx.info|sjshuku` 就 `break`」，否则 `arr=first`。实测「斗破苍穹」三个 source 分别是 `mianhua.la`(403) / `xs.23sk.com`(DNS不存在) / `apptuxing.com`(域名停放)，**没有一个命中白名单** ⇒ 必然落到 `first` = `mianhua.la` = 403。

修复：改为**遍历全部 source → 按「域名黑名单 + 章节数」打分排序 → 选最优**；章节对象同时写入官方 `path`、源站 `url`、`siteUrl`、`officialPath`。正文规则按域名健康度选通道：健康域直连、死域走官方 `chapter.yutinglu.com/{path}`（稳定 200）并给出**明确诊断提示**，不再伪装成 403/空白。

### 7.2 ★ 官方正文接口的精确形态（新增实锤）

```
GET https://chapter.yutinglu.com/{catalog[].path}
→ {"code":1,"data":{"content":"<base64>","name":"<base64>","num_words":2854,"is_encrypt":true}}
```

- `chapter.chuangke.tv/{同path}` 返回**逐字节相同**的密文 ⇒ 同一静态 CDN 对象（响应带 `ETag` / `Last-Modified` / `Content-MD5` / `x-amz-*`）。
- 20 种变体（`.json` / `.txt` / `_raw.html` / `?plain=1` / `?is_encrypt=0` / `?decode=1` / `?v=1` / `?form=1` …）全部返回同一份密文或 S3 `AccessDenied` XML ⇒ **无明文旁路、无参数开关**。
- base64 解码后 `content` = 纯 `N*16` 字节（本例 8464B=529 块），**无 seed/IV/tail 前后缀、零重复块、无 PKCS7**。与主协议「16B可见seed + 16B IV + CT + 16B tail」完全不同 ⇒ 不能套 `D()`。

### 7.3 ★ `catalog[].name` 的「按书固定前缀」结构（纠正上一轮描述）

上一轮写「每 100 章共享前 16 字节」。本次跨书对照实锤：

- 同一本书 `qu/25/fc/cb/437.html` 的**前 30 章 `name` 前 16 字节完全相同**：`931bcb9225a6e7ed47ae26f22327ea7f`；
- `qu/79/aa/94/358.html`（另一本）是 `977579d5d095a19b92009414e00b867ae5`，不同；
- **`qu/25/fc/cb/437.html` 与 `xsjtxt/90/62/89/19581.html` 两本不同书的前 30 章 `name` 逐条完全相同** ⇒ 前缀不是按书随机，而是**按章节名内容确定性派生**（同一套章节名模板跨书复用）。

这个「同前缀 + 不同尾块」是已知明文攻击的完美样本，但仍**不足以还原密钥**：本次又跑了 SHA256(seed)/seedx2/conf 全部 secret 派生/单字节 XOR/XOR-seed/SUB-seed/AES CBC·ECB·CTR·CFB·OFB·PKCS5 共 840 组严格判据（要求解出 GBK 中文或「第/章/卷」），**零命中**。

### 7.4 ★ conf 主配置解密成功，但**没有**正文密钥

```
https://conf.yutinglu.com/v4/android/app.maoyankanshu.novel/normal.html
→ {"code":1,"data":{"ver":1,"content":"<主协议密文>"}}
```

用 `D()` 解密后补前缀 `'{"'` 即可 `JSON.parse`（⚠ 补的是 `'{"'` 不是 `'{'`；少一个引号会 `SyntaxError`，排查时在这里卡了两轮）。全文 10236B、49 个顶层字段，`secondary_domain` 全部为空；含 `force.stamp` 与 `push_data.{appkey,master_secret,um_key,um_master_secret,um_message_secret,bug_key}` 共 7 个 Base32 大写前缀的 base64 串（与主协议 seed 同构），但**用它们派生的所有 key 组合解短密文全部失败** ⇒ 这些是推送/统计 SDK 配置，不是正文密钥。

### 7.5 ★ SOmcp 对加固壳的独立判定（本次新增工具链）

`mt_apk_copy_entry` 把 `assets/libjiagu_a64.so`(1367048B) 导出，`so_open` 打开后：

| 检查 | 结果 |
|---|---|
| `packer_api fingerprint` | `Qihoo 360 / libjiagu` 高置信 + anti-analysis strings |
| `analyze_elf` | `ET_DYN` arm64，4 sections / 403 dynsym / 853 reloc，**stripped** |
| `analyze_functions` | **仅 1 个函数** `entry0@0x9c90`（Rizin 自动分析只认出入口点） |
| `analyze_elf(dynsyms)` | 全是 `libc/unwind/libc++` 符号（`stpcpy/inflate/qsort/_Unwind_*`），**无 `Java_*`、无 `AES_*`、无业务符号** |
| `jni_api scan` | `jniOnLoadPresent=true @0x33db88`，但 `classes=[] methods=0` ⇒ 动态注册，静态扫不到表 |
| `search_strings` 前缀 `AES`/`SHA`/`Java_` | **全部 0 命中** |
| `analyze_crypto` | 只有成片 `high_entropy` 区（≈459k–479k 连续 256B 块），**无 AES/SHA 特征常量** |
| `strdecrypt_api scan` | `blobCount=0` ⇒ 壳里没有可定位的密文 blob |
| `dynamic_api status` | `frida.available=false`（无 frida-server/gadget）、`unidbg.available=false`（缺 64 位 libunicorn） |

`apk_analyze` 与 `mt_apk_dex_list_classes` 交叉实锤：`classes.dex` 只有 4 个类（`com.stub.StubApp` / `com.tianyu.util.*`），业务 dex 藏在 `assets/dex/3.9.41-NewVersionEncrypt.jpg`（219232B，头部 `15E2CB91…` 全熵，**不是 JPEG 也不是 ELF**）。

**结论（证据链闭合）**：`libjiagu_a64.so` 只是通用加固壳，短密文的自定义/白盒算法在加密业务 dex 里，必须**运行时脱壳**才能取到；当前环境 frida 与 unidbg 后端都不可用 ⇒ 静态路径到此为止。不要再重复 40 万量级的 key 爆破。

### 7.6 ★ 第三方源站池 261106 现状普查（逐站对照）

| 域名 | 状态 | 证据 |
|---|---|---|
| `www.mianhua.la` | **403** | nginx 403 页 146B |
| `xs.23sk.com` | **DNS 不存在** | `UnknownHostException` |
| `contentxs.apptuxing.com` | **域名已出售** | abovedomains 停放页 1000B |
| `www.xsjtxt.com` | **TCP RST / 连接失败** | `ConnectException 172.247.243.167:443` |
| `www.wangshugu.com` | **Connection reset** | `SocketException` |
| `www.23txt.com` | **IPv6 超时** | `SocketTimeoutException 2001::1f0d:5402` |
| `www.readlou.com` | **403** | nginx 403 |
| `www.23uswx.com` | **404** | nginx 404 |
| `www.biqukan.com` | **超时** | `InterruptedIOException` |
| `www.whzh-xs.com` | **活着但只给目录页** | 128340B GBK，`chapter-list-text` / `book-chapter-list`，非正文 |
| `read.zhulang.com/v1/book/read` | **又一套加密串** | 224B base64 |
| `api-ks.wtzw.com` | **要验签** | `{"errors":{...,"title":"验签失败"}}` |
| `chapter.chuangke.tv` | **官方镜像但密文** | 与 yutinglu 逐字节相同 |

⚠ **方法论教训**：把「逐站 ajax 探测」放进 `ruleToc` 运行时会因死站逐个超时而挂死（本次大批量探测直接 MCP 超时 240s）。正确做法是**静态黑名单 + 章节数打分**，不做运行时连通性探测。

### 7.7 本次交付形态

搜索 / 详情 / 目录全绿（`debug_source` 实测 100 条 / 全字段 / 1659 章），正文从「403 Forbidden」升级为**分类诊断提示**（官方加密 JSON / 域名停放 / 连接异常 / 章节列表页 四类分别提示并给出换源指引）。书源已 `save_source` 落库，本地副本 `temp/猫眼看书/猫眼看书_v2.json`。

**遗留项写清楚**：正文短密文需运行时脱壳；若后续能装上 frida-server 或 64 位 unidbg，直接 hook `Cipher.doFinal` / `SecretKeySpec` 构造器，或从内存 dump 脱壳后的 dex 搜 `SecretKeySpec` 调用点，即可补齐最后一块。
