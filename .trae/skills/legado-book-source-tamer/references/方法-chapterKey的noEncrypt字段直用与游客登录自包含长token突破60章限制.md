# 方法：chapterKey 的 noEncrypt 字段直用 + 游客登录自包含长 token，突破免费额度 60 章限制

> 来源：追书神器免费版(com.ushaqi.zhuishushenqi.adfree) v18，261119。用户反馈"60章后看不到，APP正常"。
> 适用：APP 正文用双层 AES（GCM 取 key + CBC 正文），前 N 章走批量 buy/free，之后改走单章 key API 的正版 APP 接口书源。

## 一、现象与根因链（对照实验实锤）

### 现象
- 书源 v12/v14/v17：前 59 章正文全绿，第 60 章起正文空/报错。
- 同一本书同一章，APP 正常阅读。

### 根因（不是 key 错、不是缓存、不是限流）
新书/新版 APP 的取 key 方式**按章号分段**：

| 章号 | APP 实际请求 | 返回 |
|---|---|---|
| 1~59 | `POST auth.zhuishushenqi.com/purchase/crypto/buy/free`<br>body `startSeqId=0&chapterNum=59` | 批量 `chapters[]` 只含 order1~59 |
| 60+ | `GET bookapi04.zhuishushenqi.com/book/crypto/{bookId}/chapters/{order}/key?token=...` | 单章 `{data:[{key,order,noEncrypt}]}` |

对照实验：buy/free 传 `startSeqId=0&chapterNum=59` 只返回 59 条，第 60 章根本不在数组里 ⇒ 书源再怎么重试 buy/free 也拿不到 60+ 的 key。

## 二、★★★ 核心突破：noEncrypt 字段就是 realKey

传统解密链（`kd.g`）：
```
chapterKey(base64) --AES-GCM(key=f35C..,aad=F1d3..)--> realKey(base64字符串)
cpContent(base64: IV16+CBC密文) --AES-CBC(key=base64Decode(realKey),iv=前16)--> 正文
```

新 key API 响应：
```json
{"key":null,"data":[{"key":"p+oc0nsw...","order":64,"noEncrypt":"virWuIPqdERQLXAUFCfbOw=="}],"ok":true}
```

**实测（order63/64/65 三组）**：`AESGCM_dec(data[i].key, key=f35C..., aad=F1d3...) === data[i].noEncrypt` 完全相等。

⇒ `noEncrypt` 就是 `kd.a(key)` 的结果，即 CBC 解密用的 realKey。**直接用 noEncrypt 解 cpContent，跳过 AES-GCM 解 key 这一步**。

### 必须注意：key 与 order 一一对应
用 order64 的 noEncrypt 解 order65 的 cpContent 得乱码；用 order65 的得正确中文。
⇒ chapterUrl 里的 order（如 `?zsord=65`）必须是该章精确 order，复用目录 `c.order`。

## 三、★★★ 游客登录生成 APP 长 token（书源自包含，不需账号/真实设备）

### dex 逆向（`com/yuewen/v50;->j(Lcom/yuewen/nr2;)V`）
```java
String r0 = ApiService.I0() + "/user/login";         // I0()=ui2.a()="http://api.zhuishushenqi.com"
HashMap r1 = new HashMap(2,1.0f);
r1.put("platform_code", "tourist");
HashMap r4 = new HashMap(2,1.0f);
r4.put("third-token", kd.i());
dr2.b().e(new HttpRequestBody.a().i(r0).p(POST).o(r1).n(r4)...);
```

### 真机/沙盒对照实验结论
1. 带真实设备头登录成功，返回 176 字符 token + `user._id`。
2. **自造固定设备头也能登录**：
   ```
   B-Zssq = X-Device-Id = x-android-id = bGVnYWRvX3JlYWRlcl8wMDE=   (base64 "legado_reader_001")
   x-app-name: zhuishuFree
   X-Channel: FXiaomi
   User-Agent: ZhuiShuShenQi/3.45.96 (Android 10; Xiaomi Dipper / Xiaomi MI 8; )[preload=false;locale=zh_CN;clientidbase=android-xiaomi]
   third-token: <每次现生成的一次性 GCM token>
   Content-Type: application/x-www-form-urlencoded
   body: platform_code=tourist
   ```
   返回游客昵称"游客__001"、uid、token。
3. **省略 B-Zssq/X-Device-Id 会 30s 超时**（api.zhuishushenqi.com）或 `bzssq_INVALID/ecode-105`（account.zhuishushenqi.com）。设备头是必需门禁。
4. 该游客 token 直接用于 key API 的 `token=` 查询参数，order64/65/2407 全返回 key，**覆盖全书**。

⇒ 书源无需用户提供账号、无需抓包真实设备指纹，每次正文现登现用，完全自包含。

## 四、书源实现骨架

jsLib：
```js
var ZS_DEV='bGVnYWRvX3JlYWRlcl8wMDE=';
var ZS_UA='ZhuiShuShenQi/3.45.96 (Android 10; Xiaomi Dipper / Xiaomi MI 8; )[...]';
function ZS_Headers(){
  var h={};
  h['x-app-name']='zhuishuFree';
  h['B-Zssq']=ZS_DEV; h['X-Device-Id']=ZS_DEV; h['x-android-id']=ZS_DEV;
  h['X-Channel']='FXiaomi'; h['User-Agent']=ZS_UA;
  h['third-token']=ZS_TK();   // 一次性，每次现生成
  return h;
}
function ZS_LoginToken(){
  var h=ZS_Headers(); h['Content-Type']='application/x-www-form-urlencoded';
  var r=String(java.ajax('https://api.zhuishushenqi.com/user/login'+
    ','+JSON.stringify({method:'POST',body:'platform_code=tourist',headers:h})));
  var j=JSON.parse(r);
  return (j&&j.token&&j.user&&j.user._id)?{tk:String(j.token),uid:String(j.user._id)}:null;
}
function ZS_ChapterRealKey(bid,ord,token,uid){
  var h=ZS_Headers(); h['X-Uid']=String(uid||'');
  var url='https://bookapi04.zhuishushenqi.com/book/crypto/'+bid+'/chapters/'+ord+
    '/key?token='+encodeURIComponent(token)+'&orderType=ad&version=v2&appName=zhuishuFree&productLine=6&leftOrders=';
  var j=JSON.parse(String(java.ajax(url+','+JSON.stringify({headers:h}))));
  var a=j.data||[];
  for(var i=0;i<a.length;i++) if(String(a[i].order)===String(ord)&&a[i].noEncrypt) return {key:a[i].noEncrypt,err:''};
  return {key:'',err:String(j.msg||'无noEncrypt')};
}
```

ruleContent 自有源分支：`取 chapter2 cpContent → ZS_LoginToken() → ZS_ChapterRealKey(bid,ord,...) → ZS_decCpBody(cp, rk.key)`。

## 五、踩坑清单

-1. ★★★**次致命坑：每次正文都游客登录 → RATE_LIMITER 隔次失败（v18b→v18c）**。用户现象"第一次【游客登录失败:ok=false msg=】，第二次正常，第三次又失败"。连续15次登录复现实锤 `ok=false code=REATE_LIMITER rawlen=35`（Legado限流桩，msg空）。注意与设备头缺失的 `bzssq_INVALID`(用 message 字段) 区分。★正解：**token 必须缓存复用**——`java.get/put('zssq_tourist_v2', '{tk,uid,ts}')`（规则@js eval环境实测持久）；正文先读缓存带token取key，key返回TOKEN_INVALID才清缓存重登，缓存未命中才登录并写回。真token≥20min有效。验证：连续6章零新增登录、全部命中缓存；清缓存降级路径也全绿。**APP接口书源凡"每次登录拿token"设计第一时间加缓存，否则连续阅读必限流**。

0. ★★★**最致命坑：jsLib 函数内 `java.ajax` 不可用（v18 首发即踩，用户报"游客登录失败"）**。把游客登录/key API 的 ajax 封装进 jsLib 的 `ZS_LoginToken()`/`ZS_ChapterRealKey()`，真机正文直接显示"游客登录失败"——jsLib 共享作用域里 `java.ajax` 是 object 不是 function，抛错被 try/catch 吞成 null。eval_js 内联 ajax 测试会成功、掩盖此坑。★正解：**所有带 header/POST 的 ajax 内联写在 ruleContent @js 里；jsLib 只放纯计算（ZS_Headers/ZS_TK/ZS_decCpBody）**。上面"四、实现骨架"里的 `ZS_LoginToken/ZS_ChapterRealKey` 仅作协议说明，生产必须内联。
1. **返回对象判断**：`ZS_ChapterRealKey` 返回 `{key,err}` 对象，规则里必须 `if(!rk||!rk.key)`；写 `if(!rk)` 对象永远为真，noEncrypt 空时会把空 key 传进 CBC 解密静默失败。构建后用 grep 确认。
2. **设备头必需**：游客登录与 key API 都带 B-Zssq/X-Device-Id，缺一超时。
3. **third-token 一次性**：Header 里的 third-token 仍是每次现生成；查询参数 `token=` 才是游客长 token，二者不同，别混用。
4. **order 精确**：key 按 order 一一对应，chapterUrl 的 `?zsord={order}` 必须来自目录真实 order。
5. **debug_source 喂正文 URL 会报 TocEmptyException**：它把 URL 当详情页→目录解析，是工具行为不是书源问题；正文验证要用 eval_js 直接执行规则链。
6. **交付纪律**：不要用 MCP save_source 传骨架探测源（会覆盖正式源）；保存后必须 get_source 回读关键特征确认不是骨架。LAN 1122 与 MCP 连同一 LT 数据库，可从完整文件 POST saveBookSource 恢复。

## 六、验证清单（真机 Rhino）

- `ZS_LoginToken()` 返回 token len≈176、uid 非空。
- `ZS_ChapterRealKey(bid,'61',tk,uid).key` 非空。
- `ZS_decCpBody(cp61, key61)` 开头是中文正文、长度正常（本次 3299 字）。
- 末章（如 order2407）也能取到 key ⇒ 覆盖全书。
- LT1122 + E1125 双端 LAN 保存 isSuccess=true，get_source 回读 comment/jsLib/explore 关键特征。
