# 方法：掌阅系(com.chaozh.iReader) RSA 密钥与签名破解（261121 实战版）

> 首次发现：261121 得间免费小说(com.chaozh.iReader.dj v5.5.9.2)书源逆向。
> 适用范围：所有掌阅/iReader 系 APP（得间、掌阅精选等）用 `com.zhangyue.security.JNISecurity` / `com.zhangyue.iReader.JNI.util.JNISecurity` 做 RSA 签名/DRM 的场景。
> ★261121 重大更新：搜索签名彻底破解并在线实测通过；同时证伪了早期"d.g=1024"判断。

## 一、两套完全不同的 RSA 通道（最重要，先分清）

掌阅系 APP 里同时存在**两套独立 RSA 体系**，混淆点就在这里：

| 通道 | Java 入口 | native 库 | 算法 | 私钥位置 | 用途 |
|---|---|---|---|---|---|
| **A. HTTP header 签名** | `com.zhangyue.app.net.api.HttpSignOptions` → `provider.Http.sign()` → `JNISecurity.d()` | **libzywd.so** `sr()` | RSA-**2048** SHA256WithRSA | dex `com.zhangyue.security.a/b/d/e` byte[] 累积XOR混淆 | X-SIG-Sign 等 header |
| **B. URL 参数 sign** | `com.zhangyue.iReader.JNI.runtime.Security.hash()` → `JNISecurity.hash2(edition,...)` | **libUiControl.so** (!!!) | RSA-**1024** SHA1WithRSA | **so 的 .rodata 明文 DER** | 搜索等 URL `sign=` 参数 |

★踩坑：早期以为所有签名/DRM 都走 libzywd.so 的 A 通道，用 RSA-2048 私钥解 128 字节 sign/token 全是垃圾。**得间搜索 `sign` 走 B 通道**。

## 二、通道 A：dex 白盒私钥累积 XOR 解混淆（仍有效）

dex 里 `com.zhangyue.security.a/b/d/e` 类只有一堆 `byte[]`（`fill-array-data`），是混淆私钥。native `libzywd.so` 的 `sr()`(0x4f40, 关键段 0x50f4~0x511c) 反汇编：

```asm
0x50f4: ldrb w10, [x26, x8]        ; cipher[i]
0x50fc: add x11, x26, x8
0x5100: ldurb w11, [x11, -1]       ; plain[i-1] (原地覆盖后)
0x5108: mov w11, 8                 ; i==0 用常量 8
0x510c: eor w10, w11, w10          ; cipher[i] ^ prev
0x5110: strb w10, [x26, x8]        ; 原地写回
```

```python
def dexor(cipher):
    p=bytearray(len(cipher)); prev=8
    for i,b in enumerate(cipher):
        prev ^= b; p[i]=prev       # plain[0]=c[0]^8; plain[i]=plain[i-1]^c[i]
    return bytes(p)
```

验证：`a.g`(595B) 混淆头 `38 b2 86 a6` → `30 82 04 a2` = PKCS#8 RSA-**2048**。

### ★证伪记录（勿再采信旧结论）
- 旧文档写 "`d.g` 608B = PKCS#1 RSA-1024"：**错**。实测 `d.g` 608B 解出 `30 82 04 bd...` = PKCS#8 **RSA-2048**(n=9fc075eb... 2048bit)。`a.g`/`d.g` 都是 2048-bit。1024-bit 密钥不在 dex。

## 三、★★★★ 通道 B：搜索 sign 完全破解（本次核心）

### 3.1 定位链路
1. 抓包搜索请求带 `sign=<base64 128B>`，换 word 即 `code=53001 签名错误`。
2. dex 反查：`com.zhangyue.iReader.account.j.b(Map)` → `Security.hash(Util.getSortedParamStr(map))`
3. `com.zhangyue.iReader.JNI.runtime.Security.hash(String)`：
   ```java
   BASE64.encode(JNISecurity.hash2(2, Signature.getInstance("SHA1WithRSA"),
                                   KeyFactory.getInstance("RSA"), s.getBytes("utf-8")))
   ```
   `2 = EDITION_DEJIAN`；native `hash2` 在 **libUiControl.so**（`com.zhangyue.iReader.JNI.util.JNISecurity` 的 `<clinit>` `loadLibrary("UiControl")`）。

### 3.2 ★密钥藏在 so 的 .rodata 明文 DER（不是混淆 byte[]！）
把 libUiControl.so 导出后直接二进制扫描 `30 82 02 xx 02 01 00 02 81 81`（PKCS#1 RSA-1024 头），找到 **4 把**明文 1024-bit 私钥：

```
0x3a6f46  len=605  30 82 02 5d...
0x3a71c1  len=603  30 82 02 5b...  ★这把是签名密钥
0x3a743a  len=603  30 82 02 5b...
0x3a76b3  len=604  30 82 02 5c...
```
（对应还有 PKCS#8 包装 `30 82 02 7x ... 30 0d 06 09 2a8648...` 在前 26 字节处）

### 3.3 ★★★验签恢复 EM 定位正确密钥（决定性方法）
有多把候选密钥时，**用公钥验签**（只需 n/e，不需要 d）：
```python
sig=base64.b64decode(sign)
em=pow(int.from_bytes(sig,'big'), e, n).to_bytes(128,'big')
# 正确密钥 → em 头 = 00 01 ff ff ...（PKCS#1 v1.5 签名）
# 错误密钥 → em 是随机数据
```
4 把里只有 `0x3a71c1` 恢复出 `0001ffffffff...`。解析其 DigestInfo：
```
00 01 + FF*90 + 00 + 30 21 30 09 06 05 2b 0e 03 02 1a 05 00 04 14 <20字节SHA1 digest>
```
OID `2b0e03021a` = SHA-1，确认算法 SHA1WithRSA（与 Java 源码一致）。

### 3.4 ★★★签名输入串排除法（最隐蔽的坑）
知道算法和密钥后仍签不对——因为**签名输入串不是 URL 全部参数**。方法：从 EM 里取出 digest，然后枚举候选串做 SHA1 碰撞匹配：
```python
target_digest = em[-20:]   # 从签名恢复出的 digest
# 枚举参数子集/顺序/编码，找 sha1(candidate)==target_digest
```
得间结果：只有 **6 个参数**参与签名：
```
p2=124012&p3=25295056&p4=501656&timestamp=<ms>&usr=<user>&word=<词>
```
（key 字母序）。URL 里的 type/pageSize/p33/currentPage/pluginName/pluginVersion 是后续追加的，**不参与签名**。原因：`account/j.b(map)` 只签传进来的 map，插件构造 map 时只 put 了这 6 个键。

### 3.5 纯 JS 签名公式（可写进书源）
```javascript
// n,d 为 1024-bit RSA 密钥的十六进制（从 0x3a71c1 DER 解析）
// DI = SHA1 DigestInfo 前缀 + sha1(sortedParamStr)
DI = "3021300906052b0e03021a05000414" + sha1(inputStr)
EM = "0001" + "ff".repeat(128-3-DI字节长/2) + "00" + DI
sig = base64( BigInt(EM).pow(d,n) 转 128 字节 )
```
得间实测：用当前 timestamp 生成签名 + 新请求 → `code:0 Success` 返回 22 条结果，与抓包 sign 逐字节重现成功。

### 3.6 参数/常量拆分（写源用）
固定：p2=124012 p3=25295056 p4=501656 p33=com.chaozh.iReader.dj pluginName=pluginweb_djsearch pluginVersion=920.0 type=book,listen
动态：word / timestamp(ms，与sign同步) / currentPage / pageSize=20
usr=j253079720 是设备账号，可能需用户从登录态/抓包替换；脱机环境可先固定是否服务端接受待测。

## 四、正文 DRM（★★261121 已绕过：走 H5 明文页，无需解 DRM）
- ★决定性突破：得间 H5 阅读页 `GET https://dj.palmestore.com/djwap/book/{bid}/{cid}.html?source=dejian&pkg=com.chaozh.iReader.dj&body=FCFCFC` **直接返回 `<p class="bodytext">` 明文正文**（实测第1章69段完整可读）。线索来自 detail/index API 的 `body.preview.firstChapterUrl`。**方法论：先找APP的H5/WAP阅读页，别急着逆 serializedEpub DRM。**
- 书源实现：ruleToc.chapterUrl 用 `<js>` 块（该环境有 `baseUrl`=目录API含bid），拼出完整 H5 章节URL；ruleContent.content 用普通 CSS `p.bodytext@text`。正文阶段 @js 拿不到 bid（bookUrl被拼成`.../detail/1`），必须在目录阶段把 bid+cid 拼进章节URL。
- 以下 DRM 逆向内容作为技术记录保留（虽已不需要）：
- 正文走 serializedEpub 分章 EPUB：`/dj_download/out/book/single?downInfo=<票据>&epubVer=2` → `serialbk.d.ireader.com/*.epub`；整本头 `header?type=3&isEpub=1&bid=` 免签。
- `encryption.xml`：`#KEY`(RSA) CipherValue 在整本header有值、分章空；`#T_KEY`(DES) CipherValue2 分章有值；文件 `aes128-ctr`；token 来自 `/dj_drm/djdrm/getAuthChapter`(POST)。
- ★实测：用上述 6 把私钥直接 `pow(c,d,n)` 解 header CipherValue/token 全是无 padding 乱数 —— 不是裸 RSA。

### ★★新发现：native `core.DataDecode()` 是 LCG 流 + 位旋转（不是 RSA）
反汇编 `Java_com_zhangyue_iReader_JNI_core_DataDecode`(libUiControl.so 0xacba8)：
```c
x8 = (w4==0) ? 0x6a5 : w4;          // seed 来自 Java 参数4
for (i=0; i<len; i++) {
    x8 = x8*0x343fd + 0x269ec3;      // 经典 LCG (乘子/增量)
    b = data[i] ^ ((x8>>16)&0xff);   // 用 LCG 高16位异或
    data[i] = ((b&7)<<5) | ((b&0x38)>>1) | ((b&0xc0)>>6);  // 位重排: [2:5][5:8][0:2]
}
```
位重排是双射（可逆）：逆 `w = ((o>>5)&7)|((o&0x1c)<<1)|((o&0x3)<<6)`。
- ★对照实验：对 getAuthChapter token 逆 DataDecode 后再用 so 私钥裸解，**seed=787 + key@0x3a71c1** 得到标准 PKCS#1 v1.5 加密 padding `00 02 FF...00` + 91 字节 payload（seed=115+key@0x3a6f46 是 FF@-1 的误报）。证明 token 确实先过 DataDecode 再 RSA 解密。
- 剩余堵点：91 字节 payload 不是现成的 16 字节 AES key（试遍各窗口做 AES-128-CTR 解 xhtml 均非 `<xml`），疑似还套了 DES(#T_KEY) 或分章 key 派生，payload 结构未明。需用真实抓包的多章 token + 对应 epub 做对照实验继续。
- 降级交付：搜索/发现/目录全绿；正文返回友好提示。可临时用 useweb WebView 让 APP 自己渲染。

## 四.5、★★规则 @js 环境的 JS/Java 绑定坑（写源必看）
- **`@js:` 规则里 `java.digestHex()` 是 object 不是 function**（调用报 "digestHex 不是函数，它是 object"），但 `java.md5Encode()`、`Packages.java.*` 正常；而 eval_js 工具环境里 digestHex 却是 function。这是三环境绑定差异（见 [[legado-js-scope-binding]]）。
- 正解：jsLib 函数里**一律用 `Packages.java.security.MessageDigest.getInstance('SHA-1')` + `getBytes('UTF-8')` 手算 sha1hex**，不依赖 `java.digestHex`。
- `@js:` 规则里 `{{key}}` 不会被替换为字面量（会原样传 `{{key}}` 字符串），但**全局变量 `key` 可直接用**：searchUrl 写 `@js:djSearchUrl(key)` 而非 `'{{key}}'`。
- `@js:` 规则里 `bookUrl`/`url` 变量在 ruleBookInfo.init / ruleToc 阶段**未定义**（ReferenceError）；需要当前 URL 时改用把 bid 编码进 bookUrl 本身、由字段规则解析。
- BigInteger modPow + ByteBuffer 补齐 128 字节 + `Packages.java.util.Base64.getEncoder()` 在 `@js:` 环境全部可用（已实测纯 JS RSA 签名逐字节重现抓包 sign）。

## 五、跨源通用纪律
1. 脱壳/加固版 APK 取不到 dex 密钥 byte[]，必须未加固原版。
2. 同一 APP 有多套 RSA 通道，先按「密钥位数 = sign/token 字节数」和「native 库名」分流，别混用。
3. so .rodata 可能有**明文 DER 私钥** —— 导出 so 后直接 `grep 30 82 02/04` 二进制扫描，比逆向混淆更快。
4. 多把候选密钥用**公钥验签恢复 EM** 定位（看 `0001ffff`），不要逐把用 d 去试签。
5. 签名输入串用 **digest 碰撞枚举**反推，不要假设等于 URL 全部参数。
6. 遇到 `pow(c,d,n)` 解出垃圾：依次查①密钥位数②通道是否选对③是否白盒揉合(非裸RSA)④padding⑤输入串。

## 六、关联
- 得间完整分析见 `/workspace/areas/dejian-book-source.md`
- 二进制响应无损取 bytes：[[legado-binary-response-bytes]]
- 抓包证据：`/workspace/djsec/SEARCH_CAPTURE_逆天邪神.txt`
