# 魔改 Legado(宝宝巴士类) 加密书源提取与私有 exploreUrl 转换

**案例**：宝宝巴士 `io.legadoyyh1.app.release` 3.26.120313（261216）
**结论**：一次完整打通「加密书源导出 → 标准 Legado 书源 → 导入开源阅读」，172 个源全部导入成功。

---

## 一、加密体系（服务端下发书源）

| 环节 | 实现 |
|---|---|
| 接口 | `POST https://8.134.191.126/api/app/V4/getBookSources` |
| 服务发现 | `GET https://app.yuedubao.top/api/server/config` → 明文 JSON，给出 `server` 与 `servers[]` 线路 |
| 请求加密 | 拦截器 `io.legado.app.help.http.api.l`：body/query 用 `EncryptHelper.encryptDataV1(androidId, version, ts秒, nonce, data, 8)`，头带 `encryptKey`(RSA公钥加密nonce) / `encryptType: V2.6` / `timestamp` / `nonce` |
| 响应解密 | 拦截器 `m`：`EncryptHelper.decryptData(body, e.s(encryptKey))` |
| encryptKey 还原 | `com.bumptech.glide.e.s()` → `q()`：**RSA-1024 公钥 DECRYPT_MODE**（服务端私钥签名，PKCS#1 v1.5 type1，块首 `00 01 FF..FF 00`），公钥硬编码在 APK |
| 请求鉴权头 | `appToken`(未登录可空) / `androidId` / `version` / `X-Client: android` |
| 请求体 | `{"localSources":{id:lastUpdateTime}}`；**为空时服务器返回全量**，非空只回增量 |

### 关键：native `decryptData` 不是纯 AES
`libencry_native_lib.so` 的 `Java_io_legado_app_utils_EncryptHelper_decryptData`：
1. 先用内部 `encryptData` 系列函数把 **key** 变换：拼盐 `yuedu&1bai322` + key + `y*y%h#132297`，走 `MD5Utils.md5Encode([B)`，再 XOR（`15ea8` 函数：`out[j] = aesDec[j] ^ key[j % keylen]`）
2. 再回调 Java `EncryptHelper.decryptAES(String, String)` = `AES/ECB/PKCS5Padding` + `Base64.decode(str, 2)`

> ⚠️ 直接拿 RSA 解出的 key 做 AES-ECB 解 body **必然 BadPadding** —— 必须先做 native 的 key 变换。纯静态穷举盐/MD5/XOR 组合极易错（std::string SSO ABI + C++ sret 调用约定），**不要在这上面死磕**。

---

## 二、可行方案：本地加载真实 so 直接调用 native

Frida 在光速虚拟机里 attach/spawn 会反复导致 App 白屏，不可用。改用**离线加载 so**，一次跑通：

### 1. 修复 Android Bionic 依赖（关键）
```bash
patchelf --replace-needed libc.so libc.so.6   libencry.so
patchelf --replace-needed libdl.so libdl.so.2 libencry.so
patchelf --replace-needed libm.so libm.so.6   libencry.so
patchelf --remove-needed liblog.so            libencry.so
```
再删掉 dynamic 段里的版本标签（否则报 `version 'LIBC' not found`）：
```python
# 遍历 PT_DYNAMIC，把 DT_VERSYM(0x6ffffff0)/DT_VERNEED(0x6ffffffe)/DT_VERNEEDNUM(0x6fffffff) 的 val 置 0
```
（versym 段本身全部改成 1=global 亦可，但删 dynamic 标签更彻底）

### 2. 补齐 Bionic 专有符号（4 个）
glibc 缺：`__sF`、`__errno`、`__system_property_get`、`android_set_abort_message`、`__android_log_print`
```c
void *__sF = 0; int __errno = 0;
int __system_property_get(const char*n,char*v){(void)n;if(v)v[0]=0;return 0;}
void android_set_abort_message(const char*m){(void)m;}
int __android_log_print(int p,const char*t,const char*f,...){return 0;}
```
编译成 `libbionicstub.so`，运行时 `LD_PRELOAD=./libbionicstub.so`。

### 3. 补齐 native 会回调的 Java 类（否则 NoSuchMethodError）
native 内部 `CallStaticObjectMethod` 会调：
- `io.legado.app.utils.MD5Utils.md5Encode(byte[])` → 32 位 hex 字符串
- `io.legado.app.utils.EncryptHelper.decryptAES(String, String)` → `AES/ECB/PKCS5Padding` + `Base64.decode(s,2)`
- `android.util.Base64.decode(String, int)`

自己实现这三个类（`Base64` 用 `java.util.Base64` + URL-safe 替换即可）。

### 4. 运行
```java
package io.legado.app.utils;
public class EncryptHelper {
    static { System.load("/abs/path/libencry_fix.so"); }
    public static native byte[] decryptData(String s, String key);
}
```
```bash
LD_PRELOAD=./libbionicstub.so LD_LIBRARY_PATH=. java -cp . Runner <AES_KEY>
```
输出即明文 JSON，取 `data.andOrUpdateList` 得书源数组。

> 坑：JNI 符号名必须与 Java 类全名匹配（`Java_io_legado_app_utils_EncryptHelper_decryptData`），类里必须有 `System.load`，否则 `UnsatisfiedLinkError`。

---

## 三、魔改版私有 exploreUrl → 标准 Legado 格式（**发现页全部打不开的根因**）

魔改版的 `exploreUrl` 是**私有对象结构**，标准 Legado 只认 `[{title,url}]` 数组或 `@js:`，直接导入会导致**发现页全空/打不开**。

### 三种私有形态
```jsonc
// A) link 包裹
{"link":{"urlRule":"/vodshow/{type}--{sort}-{kind}-----{{page}}---.html",
  "classifys":[{"kindName":"大分类","key":"type","kinds":[
     {"title":"电影","value":"1","kinds":[{"title":"全部","value":"","key":"kind"}, ...]}]}]}}

// B) classifyList 数组，每项自带 urlRule
{"classifyList":[{"kindName":"分类","urlRule":"/{type}/{{page}}.html","key":"type","kinds":[...]}]}

// C) value 直接是完整 URL（无 urlRule）
{"classifyList":[{"kindName":"全部","kinds":[{"title":"全部","value":"/category/order/addtime/page/{{page}}/"}]}]}
```

### 转换规则
1. 遍历 `classifys` / `classifyList`，对每组取 `urlRule` + `key`
2. 递归展开 `kinds`：末级项用 `{key}=value` 填进 urlRule；多级嵌套时标题用 `父-子` 拼接
3. **兼容变体**：`childrenKey` 当 `key` 用；`value` 本身是 URL（含 `{{page}}`）时直接用，不套 urlRule
4. 未替换的 `{xxx}` 占位清空（**保留 `{{page}}`**）
5. 输出 `[{"title":"电影-全部","url":"/vodshow/1--------{{page}}---.html"}, ...]`

### 无法静态转换的
`initJsStr` / `kindsFromJs` 类（哔哩直播、番茄短剧、七猫短剧、69书吧等）依赖 JS 动态生成分类，**保留原 exploreUrl 不动**，需 App 端支持或手动加分类。

### 实测
- 172 个源：转换成功 128、空 23、需 JS 21
- 修正后重新导入，`好好看` 发现页 `≡获取成功`（格式已通，剩余报错属源规则/站点问题）
- 纯 Python 转换器见 `examples/魔改exploreUrl转换器.py`

---

## 四、通过阅读 MCP 批量导入

端点 `http://<ip>:1236/mcp`，头 `X-Legado-Token`。必须先 `initialize` 拿 `Mcp-Session-Id`，再 `tools/list` / `tools/call`。

- `save_source`：**`source` 必须传 JSON 字符串**（传对象报 `Element class jw.a0 is not a JsonPrimitive`），`format: "json"`
- 批量 172 个零失败；`list_sources` 确认总数
- 校验：`debug_source(url, key)`，`key` 用 `++URL` 走发现页规则、`::URL` 走详情、`--URL` 走正文

---

## 五、踩坑清单

| 现象 | 根因 | 解决 |
|---|---|---|
| 直接 AES-ECB 解 body → BadPadding | native 先变换 key（盐+MD5+XOR） | 加载 so 调 native，别手搓 |
| so 加载 `version 'LIBC' not found` | Android Bionic 版本符号 | patchelf 换 NEEDED + 删 DT_VERSYM/VERNEED 标签 |
| so 加载 `undefined symbol: __sF` | Bionic 专有符号 | libbionicstub.so + LD_PRELOAD |
| `NoSuchMethodError: md5Encode` | native 回调 Java 方法 | 补 MD5Utils/decryptAES/Base64 三个类 |
| `UnsatisfiedLinkError: decryptData` | 类没 System.load / 包名不匹配 | 类全名必须等于 JNI 符号前缀 |
| Frida attach/spawn 后 App 白屏 | 光速虚拟机 Frida 兼容性 | 放弃 Frida，改离线加载 so |
| 导入后**发现页全空** | 私有 exploreUrl 对象格式 | 转成标准 `[{title,url}]` 数组 |
| `save_source` 报 `is not a JsonPrimitive` | source 传了对象 | 传 JSON **字符串** |
| 重放请求 403「北京时间不准」 | 请求签名带时间戳 | 不能重放，只能抓实时请求 |
