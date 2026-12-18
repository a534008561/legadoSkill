# 方法：did 白名单型「注册成功但未授权」与种子恢复

> 来源：人人书库API（`v1.renrenapi.com`）261218 修复「非法：403 非法请求 / 设备未授权」全案。
> 适用：所有走「游客免登录自动注册设备号」的原生 App API 站
> （`/device/register` 返回 token，业务接口再校验该 token 的站点）。
> 本文是 `方法-设备令牌顶替型403自愈与jsLib作用域盲区.md` 的**续篇与修正**。

---

## 0 一句话总结

**`/device/register` 返回 `code=0` + token ≠ 设备已授权。**
服务端维护的是一份**「已授权 did 名单」**：

- **名单内**的 did，被顶/过期后**同 did 重注册立即恢复**（实测连续 5 轮全 OK）；
- **名单外**的新 did，注册多少次都 `403 设备未授权`（实测同 did 连注册 4 次全 403）。

⇒ 新 did 进名单是**随机事件**（实测通过率 8%~12%）。
⇒ **正确策略是「内置已授权 did 种子 + 同 did 重注册」**，
而不是「每次 403 就换新 did 碰运气」——后者会把已碰中的好 did 扔掉，且期望耗时几十秒。

---

## 1 现象与三个关键误判

### 1.1 用户看到的现象

```
Legado-E  ：手动清理源变量后可用
LegadoTeam：手动清理源变量后仍不可用，日志「非法：403 非法请求」
```

同一份 JSON、同一台手机、同一个网络，**两个版本表现不同**。

### 1.2 误判一：以为「非法：403 非法请求」是 Legado 的报错

翻遍 Team 版源码（本地 `/tmp/legado-master` 与最新 master），**搜不到「非法：」字样**：

```
grep -rn "非法" app/src/main/java/io/legado/app/
→ 只有「非法文件名 / 非法路径 / 非法步长 / 非法命令 / 非法值 / type 非法」
```

⇒ `非法：` 是 **App 的异常前缀**，`403 非法请求` 是**服务端返回的 msg**。

服务端语义（实测）：

| 请求特征 | 服务端响应 |
|---|---|
| 缺签名头 / `X-Dev-Token` 为空 | `{"code":403,"msg":"非法请求"}` |
| 签名算错 | `{"code":403,"msg":"签名校验失败"}` |
| `X-Ts` 偏离 >±600s | `{"code":403,"msg":"请求过期"}` |
| did 未在授权名单 / 被顶 | `{"code":403,"msg":"设备未授权"}` |
| 路径不存在 | `{"code":404,"msg":"接口不存在"}` |

**⇒「非法请求」= 空 token 发请求**。旧实现里「注册失败仍用空 token 签名」
或 `{{RR_headers(...)}}` 插值失败返回 `{}`，都会拼出空 `X-Dev-Token`。

### 1.3 误判二：以为「两个版本有 bug 差异」

E 版能用、Team 版不能，**不是版本 bug**，而是**拿到未授权 did 的概率问题**：
新 did 通过率约 10%，E 版那次恰好抽中，Team 版那次没抽中。
（双版本源码差异确实存在，但与本故障无关，见 §7。）

### 1.4 误判三：以为是「签名头 / 字段顺序 / track 上报 / 频率 / IP」

逐一做过对照实验，**全部无效**：

| 实验 | 结果 |
|---|---|
| 注册请求带完整签名头（X-Ver/X-Did/X-Sign…） | signed 1/5，plain 1/5 → 无差别 |
| 注册后追加 `POST /v1/track` | 成功率无变化 |
| 同 did 反复重注册（连续 4 次，新 did） | 4 次全 403 |
| 换出口 IP（手机 ↔ 工作区，不同公网 IP） | 结果一致 |
| 拉长注册间隔（8 秒一次，6 次） | 1/6，与高频注册同量级 |
| 注册后等 40 秒再探测 | 仍 403（不是延迟生效） |

---

## 2 ★★★ 决定性实测：白名单机制

### 2.1 名单外：新 did 注册 10 次

```
注册成功 10/10 | 授权可用 1/10
1 403 设备未授权 ... 9 OK did=b8331bed ... 10 403 设备未授权
```

注意：**10 个 did 全部 register 成功并拿到 token**，只有 1 个能过业务接口。

### 2.2 ★ 名单内：同一个 did 连续 5 轮注册+探测

用抓包拿到的 APP 真实 did `25112e35236e4eff85fd9c53a0a99489`：

```
第1轮: 注册=ok 探测=OK
第2轮: 注册=ok 探测=OK
第3轮: 注册=ok 探测=OK
第4轮: 注册=ok 探测=OK
第5轮: 注册=ok 探测=OK
```

**100% 成功，且跨天、跨 IP 都稳定。**

### 2.3 ★ 名单外 did「同 did 重注册」无效的对照

```
#1 did=a07f2198 首次探测=设备未授权 | 重注册=有token 再探测=设备未授权
#2 did=fa8cf135 首次探测=设备未授权 | 重注册=有token 再探测=设备未授权
#3 did=94942c83 首次探测=设备未授权 | 重注册=有token 再探测=设备未授权
```

⇒ 同样的「同 did 重注册」操作，名单内恢复、名单外无效。
**这就是「白名单」的决定性证据。**

### 2.4 由此得到的设计铁律

```
① register 的 code=0 只证明「did 已登记」，不证明「已授权」
② 必须用最轻的业务接口（如 /v1/categories）实测一次
③ 403 时第一步永远是【同 did 重注册】——名单内 did 靠这一步恢复
④ 同 did 重注册无效 ⇒ 该 did 不在名单，才换下一个 did
⑤ 把已验证可用的 did 作为「种子」内置进 jsLib，冷启动直接用它
⑥ 空 token 绝不发请求（否则报「非法请求」，把真实原因盖掉）
```

---

## 3 ★ 落地模板（可直接复用）

### 3.1 种子常量 + 三层自愈

```js
/* ★ 内置已授权 did 种子（从抓包/历史变量里取，名单内 did 重注册必恢复） */
var RR_SEEDS=['25112e35236e4eff85fd9c53a0a99489'];

/* 种子恢复：注册 → 实测，通过即保存 */
function RR_seedTry(J,S){
  for(var i=0;i<RR_SEEDS.length;i++){
    var nm={did:RR_SEEDS[i],tok:'',skew:0,ts:0};
    if(!RR_regOnce(J,nm,S))continue;
    var j=RR_json(RR_req(J,nm,'/v1/categories','',S));
    if(Number(j.code)===0){RR_save(nm,S);return nm;}
  }
  return null;
}

/* 碰运气：新 did → 注册 → 实测 */
function RR_try(J,S){
  var nm={did:RR_uuid(),tok:'',skew:0,ts:0};
  if(!RR_regOnce(J,nm,S))return {did:'',tok:'',skew:0,ts:0};
  var j=RR_json(RR_req(J,nm,'/v1/categories','',S));
  if(Number(j.code)===0){RR_save(nm,S);return nm;}
  return {did:'',tok:'',skew:0,ts:0};
}

/* 统一请求器：变量 → 种子 → 碰运气，403 先同 did 重注册 */
function RR_get(J,path,query,S,depth){
  var m=RR_load(S),raw='',triedSeed=false;
  for(var i=0;i<20;i++){
    if(!m||!m.tok){
      var sd=triedSeed?null:RR_seedTry(J,S);
      triedSeed=true;
      if(sd){m=sd;}
      else{
        m={did:RR_uuid(),tok:'',skew:0,ts:0};
        if(!RR_regOnce(J,m,S)){m={did:'',tok:'',skew:0,ts:0};RR_sleep(100);continue;}
      }
    }
    raw=RR_req(J,m,path,query,S);
    var j=RR_json(raw);
    if(j.code===0){RR_save(m,S);return raw;}
    if(j.code!==403)return raw;
    var msg=String(j.msg||'');
    if(msg.indexOf('限制访问')>=0)return raw;      // 风控，立刻停手
    /* 第 1 步：同 did 重注册（名单内 did 的恢复路径；请求过期顺带校正时钟） */
    var oldTok=m.tok;
    if(RR_regOnce(J,m,S)&&m.tok!==oldTok)continue;
    /* 第 2 步：同 did 重注册无效 → 不在名单，丢弃换下一个 */
    RR_sleep(120);
    m={did:'',tok:'',skew:0,ts:0};
  }
  return raw;
}
```

### 3.2 ★ 踩过的三个实现坑

**坑 1：`return null` 让调用方崩溃**

`RR_try` 最初失败时 `return null`，`RR_headers` 里 `if(!m.tok)` 直接崩：

```
TypeError: 无法读取 null 的属性 "tok"  (<script-542>#119)
  at io.legado.app.model.analyzeRule.AnalyzeUrl.evalJS
```

⇒ **纪律：jsLib 里可能失败的函数，返回值类型必须恒定**（对象/字符串/数组），
绝不混用 `null`；调用方一律写 `if(!m||!m.tok)` 双保险。

**坑 2：嵌套双循环让尝试次数爆炸**

早期写法 `RR_ensure` 内循环 4 次 + `RR_get` 外循环 12 次
⇒ 实际注册 48 次，冷启动卡 30 秒+ 且触发风控。
⇒ 改为**单一循环 + 单一计数器**。

**坑 3：★★★ 第一次 403 就丢弃 did（最致命）**

「设备未授权就换新 did」看起来合理，实际会把**已碰中的好 did 扔掉**：

```
实测：连续 5 次清空变量冷启动
换 did 版：21257ms / 1552ms / 403 43655ms / 1425ms / 403 43494ms   ← 2 次全败，最差 43 秒
种子版  ：2235ms / 2688ms / 2682ms / 2688ms / 2670ms               ← 5/5 全成，稳定 2.2~2.7 秒
```

⇒ **403 必须先同 did 重注册，无效才换 did。**

### 3.3 登录面板同步改法

面板必须遵守同一条铁律：**只有实测通过的才写变量**，且**优先用种子**。

```js
function RR_reset(jv){
  try{source.setVariable('');}catch(e){}
  var ok=false,keep=null;
  /* 先试种子（名单内 did 必恢复） */
  for(var s=0;s<LK_SEEDS.length&&!ok;s++){ ... 注册+实测 ... }
  /* 种子全失效才碰运气 */
  for(var i=0;i<10&&!ok;i++){ ... 注册+实测 ... }
  if(keep)LK_save(keep);else{try{source.setVariable('');}catch(e){}}
  ...
}

/* 单独一个「恢复内置身份」按钮：只用种子，不动随机新 did */
function RR_restore(jv){ ... 只跑种子 ... }
```

旧写法 `if(LK_regOnce(...)){LK_save(nm); ...}` 会把**未授权 did 存进变量**，
之后每次请求都 403，用户以为「重置了还是坏的」。

实测面板「恢复内置身份」：**1274ms 恢复授权**，状态标签立即变为「已授权」。

---

## 4 「非法请求」的完整定位过程（可复用排查路径）

```
① 用户报「非法：403 非法请求」
② grep 源码找「非法：」→ Team/E 两版都没有
③ ⇒ 判定为服务端 msg，转去抓包
④ ProxyPin 看真实响应体 → {"code":403,"msg":"非法请求"}
⑤ 比对成功请求 vs 失败请求的 header
   → 失败请求 X-Dev-Token 为空串
⑥ 回溯代码：注册失败 → tok 仍为 '' → 签名照算 → 发出空 token 请求
⑦ 修复：空 token 不发请求 + 同 did 重注册优先 + 只有实测通过才存变量
```

★ 教训：**「非法」这种中文词先查是不是自己 App 的文案，再查服务端**。
若源码里没有，就一定是远端返回，此时唯一有效手段是抓包看 body。

---

## 5 如何拿到「种子 did」

种子必须来自**真实可用的身份**，不能编造（编造的 did 必然 403，白白浪费轮次）。
获取途径，按优先级：

1. **ProxyPin 抓包**：抓 APP 自己的请求，读 `X-Did` 头。这是最可靠来源：
   ```
   GET https://v1.renrenapi.com/v1/book/875641
   X-Did: 25112e35236e4eff85fd9c53a0a99489
   ```
2. **本机书源变量**：`source.getVariable()` 里 `rr_did`（若当前可用）；
3. **历史日志**：`get_http_logs` 里成功请求的 `X-Did`。

拿到后**立即验证**（注册 → 探测是否 OK），通过才写进 `RR_SEEDS`。

---

## 6 备用线路（IP 直连 + Host 头）

APP 源码（MT 反编译 `Api$client$1`）用自定义 Dns：
**仅 `UnknownHostException` 时**回退到 `142.0.143.134`，并非带 Host 头直连。

但实测**手工加 `Host: v1.renrenapi.com` 直连 IP 也能正常 200**：

```js
var RR_ROUTES=['https://v1.renrenapi.com','http://142.0.143.134'];
if(ip)o.Host=RR_HOSTNAME;      // ip 线路时补 Host
```

实测延时：主线路 225~346ms，备用 877~1201ms。
登录面板做「测速 + 切换」，把 ms 显示在线路名前。

---

## 7 双版本源码差异（与本故障无关，但影响写法）

| 项目 | LegadoTeam | Legado-E |
|---|---|---|
| `evalJS` 绑定 | `bindings.chainTo(sharedScope, sharedGlobalStateKey)`（ScriptBindings 是 TopLevel 且 `preventExtensions`） | `bindings.prototype = sharedScope` |
| jsLib 里 `source`/`this` | 可取到 | 易丢失，需显式传参 |
| `AnalyzeUrl.evalJS` 注入 | `java baseUrl page key source result infoMap` | 同（无 `extraParams`） |
| `AnalyzeRule.evalJS`（内容规则） | `java baseUrl result src source book chapter title`，**无 key/page** | 同 |
| `loginUrl` 环境 | **不加载 jsLib** | 同 |
| `setVariable` | 写 `CacheManager`（`sourceVariable_${getKey()}`） | 同 |

**⇒ 结论**：本故障是概率/白名单问题，不是版本差异。
但写法上必须**双版本都能跑**：jsLib 只放纯计算、`java` 全部显式传参、
`loginUrl` 内联全套函数（不能依赖 jsLib）。

---

## 8 APP 协议版本无关性

261218 抓到新版 APK `renrenshuku-1.0.29.apk`（14147500 字节），反编译 dex 确认：

```
UA      : RrskApp/1.0 (Android)     ← 未变
X-Ver   : 1.0.29                    ← 只改版本号
接口    : /v1/* 全套未变
字段    : apkfp/did/nonce/sig/ts/server_time 未变
Prefs   : rrsk_device（did/ts_offset/dev_token）未变
```

⇒ **协议未变，`X-Ver` 保持 `1.0.25` 仍可正常使用**，不需为版本升级重写签名。

---

## 9 已知边界与限制

1. **种子是「共享身份」**：多个用户共用同一个种子 did 时，会**互相顶掉 token**
   （同 did 只能保留最后一次注册的 token）。但因为有「403 → 同 did 重注册」自愈，
   表现为偶发一次重试，不影响使用（实测重注册 1 次即恢复）。
   若要完全隔离，可让用户点「重置设备身份」生成私有 did（需碰运气，成功率约 10%）；
2. **种子可能某天失效**：服务端若清理名单，种子会 403。此时需重新抓包取新 did；
   源内已做「种子全失效 → 碰运气新 did」兜底；
3. **不要为了提速而并发注册**：并发会互相干扰配额判定；
4. **`限制访问` 必须立刻停手**：这是风控文案，继续轮换会加重封禁；
5. **`concurrentRate` 用 `1/1000`**（1 次/1000ms），搜索间隔由它保证。

---

## 10 排查清单（下次遇到「设备未授权」按序执行）

1. 抓包看 body，确认 msg 是 `非法请求` / `签名校验失败` / `请求过期` / `设备未授权` —— **四者根因完全不同**；
2. 若是 `非法请求`：查 `X-Dev-Token` 是否为空串 → 查注册是否真成功 → 查 `{{}}` 插值是否返回 `{}`；
3. 若是 `设备未授权`：
   a. **先从抓包里拿一个 APP 正在用的 did**，注册+探测，看是否 OK（验证白名单机制）；
   b. 若是 ⇒ 把它写进 `RR_SEEDS`；
   c. 若否 ⇒ 再连注册 10 个新 did 统计通过率（通常 8%~12%）；
4. 检查 403 分支是否**先同 did 重注册**（不是直接换 did）；
5. 检查是否把未授权身份写进了变量（`RR_reset` 常见错）；
6. 检查函数是否混用 `null` 返回值（会崩在调用方）；
7. 检查是否有嵌套双循环导致次数爆炸；
8. 改完跑：清空变量冷启动搜索 + 清空变量冷启动发现页 + `check_source`，
   双端（Team / E）各一次，**关注耗时是否稳定在 3 秒内**。

---

## 11 与旧文档的关系（重要修正）

旧文档 `方法-设备令牌顶替型403自愈与jsLib作用域盲区.md` §8 曾写：

> 本源做法：`RR_register` 失败时保持原 did，不自动换
> （避免把正常设备号刷成黑名单），由用户在登录面板手动重置

**本次实测修正**：

| 旧结论 | 新结论 |
|---|---|
| 换 did 会把设备号刷成黑名单 | **不会**。实测注册上百个 did，未见任何 IP/did 被封 |
| 同 did 重注册可以自愈 | **对名单内 did 有效**（§2.2），对名单外无效（§2.3） |
| 应由用户手动重置 | **应内置种子 + 自动同 did 重注册**，冷启动 2~3 秒即可用 |
| 「设备未授权就换新 did」 | **错**。会扔掉好 did，期望耗时 20~40 秒且常全败 |

⇒ 正确顺序：**变量里的 did 同 did 重注册 → 内置种子 → 碰运气新 did**。
