# 方法：yutinglu 家族主协议「精确解密」与 Rhino digestHex 双坑（261129 雨鹿阅读实锤）

适用范围：猫眼看书 / 全民小说 / 追书大全 / 顶点小说 / 雨鹿阅读 等同后端（`me.jessyan.art` + `Mk*` 类 + `domain=yutinglu.com`）的 App 接口书源。

## 1. 旧的 NoPadding 近似法 vs 源码精确法

历史做法（猫眼 v4 起、全民、追书沿用）：

```js
// 近似：把 raw[16:32] 当成 IV，NoPadding，明文首块被吃掉 → 需要 F() 补 JSON 前缀
ci.init(DECRYPT_MODE, key=SHA256(seed), iv=raw[16:32]);
ct = raw[32:len-16];
```

261129 在雨鹿阅读 APK 里找到**客户端权威实现**（`com.amgcyo.cuttadon.utils.comic.ComicsUtils.deconderContent`）：

```java
byte[] raw = Base64.decode(content);
String seed   = new String(raw[0:16]);                  // 16B 可见 Base32
String cipher = raw[16 : len-16];                        // 注意：从 16 开始
String tail   = new String(raw[len-16 : len]);           // 16B
key = hexToBytes( SHA256hex(seed) );                     // AES-256
iv[i] = ~( md5hex(tail)[i] ^ tail.byte(i) ); i=0..15    // tail 派生 IV
AES/CBC/PKCS5Padding(decrypt, key, iv, cipher)
```

要点：

- `iv` **由尾部 16B 派生**，不是 `raw[16:32]`；所以旧法把真正的 C1 当 IV 用，白白丢掉明文首块（这正是「主协议首块被 IV 覆盖」现象的根因，不是服务端特殊格式）。
- 模式是 **PKCS5Padding**，精确解密后 `JSON.parse` 直接成功，**不需要 F()/OBJS() 前缀修补**。
- 同一份 conf/详情/搜索/书城数据用两种算法都能“大致解出”，但精确法首块完整，字段 `book_id`/`{"list":[...` 不会缺；新源一律用精确法，F() 只留作兜底。

## 2. Rhino 两个必踩的 `digestHex` 坑（本源实测，顺序出现）

1. **ConsString 坑**：`String.fromCharCode` 循环拼接得到的字符串是 Rhino 的 `ConsString`，
   传给 `java.digestHex(...)` 会抛
   `找不到方法 “io.legado.app.data.entities.BookSource.digestHex(org.htmlunit.corejs.javascript.ConsString)”`。
   **修法**：用数组 `push` + `join('')` 强制拍平成普通 String 再传。
2. **单参坑**：`java.digestHex(x)`（只传数据）同样抛
   `找不到方法 “…digestHex(string)”`。Legado 的签名是 **`digestHex(data, algorithm)` 两参**，
   且算法名大小写不敏感（`'MD5'`、`'SHA-256'` 实测可用）。

正确写法：

```js
var tp=[]; for(i=b.length-16;i<b.length;i++) tp.push(String.fromCharCode(255&b[i]));
var tail=tp.join('');                              // ★拍平
var mh=String(jv.digestHex(tail,'MD5'));           // ★两参
var key=jv.hexDecodeToByteArray(String(jv.digestHex(seed,'SHA-256')));
```

> 经验：凡「JS 循环拼字符串 → 传给 Kotlin Java 方法」的链路，先 join 再传；凡 `digestHex` 一律带算法名。

## 3. 变量双通道（登录面板 ↔ 规则）

源码实锤存在两套存储：

| 通道 | 写 | 读 | 用途 |
|---|---|---|---|
| 整块 JSON | `source.setVariable(str)` | `source.getVariable()` | **规则 @js 读的就是它**（explore 折叠、api 域等） |
| 逐键 | `source.put(k,v)` / `jv.put` | `source.get(k)` / `jv.get(k)` | 面板逐项状态 |

登录面板（action 环境只有 `java`）要写整块 JSON：

```js
jv.getSource().setVariable(JSON.stringify(obj));   // 同时再 jv.put(k,v) 兼容逐键读取
```

**jsLib 共享作用域没有 `source`**，所以 jsLib 里读变量必须显式传参：

```js
function RDOM(src){ var d='yutinglu.com'; try{var o=JSON.parse(String(src.getVariable()||'{}'))||{}; if(o.api)d=String(o.api);}catch(e){} return d; }
// 规则层：var DM=RDOM(source); 再 BURL(id,DM) / MYKINDS(...,DM) / EXD(...,DM)
```

## 4. book_city/v7/index 第三段是 `rand` 不是页码

`BookRepository.getRandHtml()` 源码硬编码返回 `"1.html"`；接口签名是
`GET /book_city/v7/{sex}/1/{data_conf}/{rand}`。
⇒ `…/index/1/0/{{page}}.html` 只有 `1.html` 稳定有数据；p2/p3 时好时坏、多数返回空壳
（`{banner,icon,data:[]}`）。发现页不要把翻页寄望在这个端点上——用 `classify/v4/all` 系列做分页。

## 5. classify 的 end/score 语义（源码 status_list/score_list）

`GET /classify/v4/all/{sex}/{ltype}/{stype}/{end}/{score}/{page}.html`

- `end`：`-1`=全部、`2`=连载、`1`=完结（实测完结页 status 全为 1）
- `score`：`1`=热门、`2`=评分
- 旧模板写 `end=-1,score=-1` 也能出数据，但「完结」入口必须用 `end=1`。

## 6. 榜单名称要实时取，别抄旧模板

`rank_lists/v7/index/1/1.html` 解密后 `{male,female,comics:[{rank_id,rank_title}]}`，
本后端实测 8 个榜单为：畅销/风云/人气/热搜/飙升/潜力/热评/留存。
旧模板里的「推荐/收藏/更新/新书/完结/大热」已过时，直接照抄会出现“按钮名与数据不符”。

## 7. 其它

- 身份头固定 `pt=1 / version=1.0.1 / channel=new2026 / xf-appid=11000001 / package=<包名>`；
  真实 App 还带 `time/sign/stamp`（`sign=MD5(package+token+'1'+time+'vhjJVz1St6tK7!8n#B0MqRIuE2Dh7!C#')`、
  `stamp=MD5(证书SHA1大写冒号串+time)`），抓包可复现，但实测服务端不校验，静态 header 即可。
- 书籍正文/章节名走 `MkAES`（AES/CBC/PKCS5Padding，key=`Pxga!h*e4@T8xfOm`，IV=`E&z!EHGLd$fli*8R`），
  与主协议是两套，绝不能混用（主协议密文喂 MkAES 必 BadPadding）。
- `book_id` 的 floor 规则：`>=5位` 去末 3 位、`4位` 取首位、`<=3位` 用 `0`；`v4/0/396.html` 实测有效。
