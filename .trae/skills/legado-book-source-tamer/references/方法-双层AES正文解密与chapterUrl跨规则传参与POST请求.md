---
name: 方法-双层AES正文解密与chapterUrl跨规则传参与POST请求
title: 双层AES正文解密与 chapterUrl 跨规则传参、ajax POST 请求
description: 脱壳APP逆向出的"每章独立密钥"双层AES正文加密破解法（GCM解key+CBC解正文），以及Legado中chapterUrl携带参数给content、java.ajax发POST、Rhino byte[]拆分的通用配方。适用追书神器免费版等自有源加密书
---

# 双层AES正文解密 + chapterUrl传参 + POST（261119 追书神器免费版实战）

## 一、何时用本方法

正文接口返回的 `cpContent` 满足以下特征时：

1. `cpContent` 是标准 base64，解码后长度 = 16(IV) + N×16(AES-CBC密文)，**长度稳定、mod16=0**；
2. 同一章两次请求密文相同（固定密文），但**没有随正文一起返回密钥**；
3. `ao3 nibble-swap+XOR`、常见固定 key 的 AES-CBC/CTR 全部失败；
4. 抓包/脱壳发现存在"按章发放 key"的接口（buy/free、chapters/bought 等）。

此时高度怀疑：**正文用每章独立的 AES key 加密，而该 key 又被另一把全局 key 包装**。这就是双层AES。

## 二、破解路径（方法论）

### 1. 不要猜 key，去脱壳 dex 里找"解密入口"

关键不是找 `getContent()`，而是找**谁调用 `setDeContent()` / 谁把密文转成可读文本**。实测追书神器：

- `Chapter.getContent()` 只是返回 cpContent，看似无解密 —— 这是**误导**；
- 真正链路：`ReaderNewActivity.L5(Chapter,link,bool)` → `v13.R(link, content, o0(order))` → `kd.g(order, content, chapterKey)`；
- `Chapter` 有 `deContent`/`hasDecode` transient 字段，xref `setDeContent` 也能辅助定位（本地TXT分支）。

**经验：xref 一个"看起来是解密"的字段 setter，往往能直接命中解密入口。**

### 2. 双层AES算法（追书神器 com/yuewen/kd 实锤）

设：
- `chapterKey` = 按章接口返回的 key（base64，约52字节）
- `cpContent` = 正文密文（base64 = IV16 + AES-CBC密文）

```
常量：
  GCM_KEY = "f35C2151A2C150abf10F0c7609FC8214"   // 解 chapterKey 的全局key
  GCM_AAD = "F1d36851BC0e5943042b261dFcFEd0e5"
步骤1：解出本章真key
  data = base64decode(chapterKey)
  iv12 = data[0:12];  ct = data[12:]
  realKeyBytes = AES-GCM-Decrypt(key=GCM_KEY, aad=GCM_AAD, iv=iv12, ct=ct)
  realKey = UTF8(realKeyBytes)   // 形如 "2uk4QCUr0a5jcJH9QGpeQw=="，是base64字符串
步骤2：解正文
  bodyData = base64decode(cpContent)
  iv16 = bodyData[0:16];  bodyCt = bodyData[16:]
  aesKey = base64decode(realKey)  // 16字节
  plain = AES-CBC-PKCS5-Decrypt(key=aesKey, iv=iv16, ct=bodyCt)
```

**关键认知**：`chapterKey` 每次请求都不同（GCM 随机 IV），但解出的 `realKey` 对同一章恒定。所以"密文"和"key"分两次请求再各自解密完全可行。

### 3. 找按章 key 接口

追书神器：`POST https://auth.zhuishushenqi.com/purchase/crypto/buy/free`
- form: `startSeqId={order}&platform=android&bookId={真实bookId}&chapterNum=1`
- 头: `third-token`（一次性）+ `X-Requested-With` + `x-app-name: zhuishuFree`
- 返回 `chapters[] = [{_id, order, key}]`
- `startSeqId` 就等于章节 order，可精确取任意章 key（实测第2/9章成功）
- 游客态通常有免费额度（实测前约50章可取，之后 TOKEN_INVALID）

### 4. 对照实验 checklist（避免误判）

- [ ] 同章 chapterKey 请求3次 → chapterKey 不同、realKey 相同（证明分两次取可行）
- [ ] startSeqId=order 是否真能取到对应章（看返回 `order` 字段）
- [ ] bookId 传错时的报错（RPC_ERROR -404 not found）——用来识别 bookId vs tocId
- [ ] Python 端到端先验证 MATCH（明文接口只首章，可用首章做已知明文对照）
- [ ] 真机 eval_js 再验证一次（Rhino JCE 与 Python 可能有差异）

## 三、Legado 书源实现要点（血坑）

### 坑1：chapterUrl 不能用自定义 scheme

`zssq://self/{bid}/{ord}/...` 作 chapterUrl → okhttp 在 content @js 执行前就报
`Expected URL scheme 'http' or 'https' but was 'zssq'`。

**正解**：用合法 https URL + query 携带参数：
```
https://chapter3.../chapter2/{enc}?zsbook={bookId}&zsord={order}
```
目标接口通常忽略额外 query；content 规则里：
```javascript
var zm = baseUrl.match(/[?&]zsbook=([^&]+)/);
var bid = decodeURIComponent(zm[1]);
var om = baseUrl.match(/[?&]zsord=([^&]+)/);
var ord = om ? decodeURIComponent(om[1]) : '1';
var cj = JSON.parse(String(result||''));  // result 是 Legado 已请求的响应，可直接用
```

### 坑2：bookId ≠ tocId

目录 JSON 顶层 `_id` 往往是 **tocId**，不是 bookId。传错时 key 接口返回 not found。
从 tocUrl 解析最稳：`baseUrl.split('/btoc/crypto/')[1].split('/')[0]`。

### 坑3：java.ajax 发 POST（java.post 不可用）

```javascript
var opts = {method:'POST', body:'a=1&b=2', headers:{}};
opts.headers['Content-Type']='application/x-www-form-urlencoded';
opts.headers['third-token']=tk;
var r = java.ajax(url + ',' + JSON.stringify(opts));   // 成功发出POST
```
- `java.post` 虽有但签名不匹配（报 `BookSource.post(string) not found`），不要用；
- GET 会 405；
- 自定义头 ajax 的唯一可靠形式仍是 `url + ',' + JSON.stringify({headers:{...}})`（单参逗号拼接）。

### 坑4：Rhino 里拆 byte[] 用 Arrays.copyOfRange

`java.lang.reflect.Array.newInstance(Byte.TYPE,n)` 规则环境报 "newInstance 不是函数，它是 object"。
```javascript
var Arr = Packages.java.util.Arrays;
var iv = Arr.copyOfRange(data, 0, 12);
var ct = Arr.copyOfRange(data, 12, data.length);
```
GCM/CBC 都用这个拆，稳定通过。

### 坑5：jsLib 只放纯计算

`java.ajax` 在 jsLib 函数里变成 object 不可调用（另一个专题详述），所以：
- jsLib 放 `ZS_TK()`（生成token）、`ZS_decChapterKey()`、`ZS_decCpBody()` 等**纯计算/密码学**函数；
- 所有带 header/POST 的 `java.ajax` **内联写在规则 @js 里**。

## 四、成品片段（可直接复用改造）

jsLib：
```javascript
function decChapterKey(ck){
  var B64=Packages.java.util.Base64,Arr=Packages.java.util.Arrays,Str=Packages.java.lang.String;
  var cs=Packages.java.nio.charset.StandardCharsets.UTF_8;
  var d=B64.getDecoder().decode(new Str(String(ck)).toString());
  var c=Packages.javax.crypto.Cipher.getInstance('AES/GCM/NoPadding');
  c.init(2,new Packages.javax.crypto.spec.SecretKeySpec(new Str(GCM_KEY).getBytes(cs),'AES'),
         new Packages.javax.crypto.spec.GCMParameterSpec(128,Arr.copyOfRange(d,0,12)));
  c.updateAAD(new Str(GCM_AAD).getBytes(cs));
  return new Str(c.doFinal(Arr.copyOfRange(d,12,d.length)),cs).toString();
}
function decCpBody(cp, realKey){
  var B64=Packages.java.util.Base64,Arr=Packages.java.util.Arrays,Str=Packages.java.lang.String;
  var cs=Packages.java.nio.charset.StandardCharsets.UTF_8;
  var d=B64.getDecoder().decode(new Str(String(cp)).toString());
  var keyb=B64.getDecoder().decode(new Str(String(realKey)).toString());
  var c=Packages.javax.crypto.Cipher.getInstance('AES/CBC/PKCS5Padding');
  c.init(2,new Packages.javax.crypto.spec.SecretKeySpec(keyb,'AES'),
         new Packages.javax.crypto.spec.IvParameterSpec(Arr.copyOfRange(d,0,16)));
  return new Str(c.doFinal(Arr.copyOfRange(d,16,d.length)),cs).toString();
}
```
content 规则：取 cpContent（chapter2 响应 result）→ POST buy/free 取 ck → `decChapterKey` → `decCpBody`。

## 六、追加血坑：source 分流与目录缓存（v14，261119）

**坑6：不能只看 cbid/ccid 判断走哪条解密分支。** 同一本书的目录响应会在两种形态间变化：

- 形态A：`source='zhuishuvip'`，每章 `ccid` 为空 → 走自有源分支；
- 形态B：`source='zhuishuvip'` **同时**顶层带 `cbid=60360651`、每章带 `ccid=1301313` → 若按 `if(cb&&cc)` 判断就会误走阅文 SDK，SDK 返回 `10010:书籍不存在` → 正文空。

**正解**：目录规则先读顶层 `source` 字段，`source==='zhuishuvip'`（自有源）时**强制**走自有源双 AES 分支，忽略 cbid/ccid：
```javascript
var src=String(j.source||'');
var isYw = (src!=='zhuishuvip' && src.indexOf('yuewen')>=0) ? true
         : (src!=='zhuishuvip' && cb && cc);
if(isYw){ /* SDK URL */ } else { /* chapter3 自有源 URL + zsbook/zsord */ }
```
这正是"debug 全绿但用户读书正文空"的根因——两次目录数据形态不同。

**坑7：目录缓存。** 书架里已加入的书，章节 URL 在加入时固化；改了目录规则后，**必须让用户在书详情里刷新目录一次**，否则仍用旧的错误 URL。判据：全新 debug 流程全绿、但用户书架同一本书行为不同 = 目录缓存旧 URL。

**坑8：content 分支失败要显式报错。** 不要在 catch 里静默 `return ''` 或返回占位假文，改成 `return '【取章节失败:'+e+'】'` 这类可见标记，用户读书时直接反馈卡在哪一步。

## 五、已知限制与风险

- 按章 key 接口通常有游客免费额度，超出需登录；书源应优雅降级（返回占位提示而不是报错/乱码）。
- chapterKey 依赖站点持续下发；若站点改算法需重做脱壳逆向。
- 双端兼容：本配方只用 `Packages.javax.crypto.*`/`java.util.Arrays`，LT 与 E 版均可用（E版 LAN 1125 落库验证过）。
