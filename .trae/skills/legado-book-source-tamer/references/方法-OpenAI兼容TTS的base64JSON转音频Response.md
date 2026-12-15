# 方法-OpenAI兼容TTS的base64JSON转音频Response

> 适用：TTS 服务走 OpenAI 兼容 `POST /v1/chat/completions`，音频以 `choices[0].message.audio.data`（base64）返回，
> 例如小米 MiMo-V2.5-TTS（`mimo-v2.5-tts`，限时免费）。
> 结论均来自 LegadoTeam 源码逐行核对 + 阅读T 真机（MCP `save_tts/test_tts/eval_js/get_http_log`）实测。

---

## 0. 一句话结论

**HttpTTS 只认「音频响应」；JSON/base64 响应必须用 `loginCheckJs` 在 Rhino 里重建成一个 okhttp3.Response（body=解码后的字节、Header=audio/*），
不是改 `contentType` 字段、也不是 `data:` URI。**

---

## 1. 为什么常规办法全都不行（源码级）

`HttpReadAloudService.getSpeakStream()`：

```kotlin
val response = analyzeUrl.getResponseAwait().let {
    if (!checkJs.isNullOrBlank()) analyzeUrl.evalJS(checkJs, it) as Response else it
}
response.headers["Content-Type"]?.let { contentType ->
    if (contentType == "application/json" || contentType.startsWith("text/"))
        throw NoStackTraceException(response.body.string())   // ← JSON 直接被拒
    ...
}
response.body.byteStream()  // ← 最终要的是字节流
```

- `HttpTTS.contentType` 只用于**校验**响应头是否匹配（正则），**不能改变**服务端返回的 `application/json`；
- `AnalyzeUrl.getResponseAwait()` **不支持 `data:` URI**（只有 `getByteArrayAwait()/getInputStreamAwait()` 里有 `getByteArrayIfDataUri()` 分支），
  所以 `url` 返回 `data:audio/mpeg;base64,...` 会走 OkHttp 直接报 `no scheme`；
- `file://` 同样走 OkHttp，不可用；
- 起本地/远程转码代理当然可以，但多一个依赖，不如原生。

---

## 2. 正解：loginCheckJs 重建 Response

`loginCheckJs` 的 `result` 是 **okhttp3.Response**（不是 StrResponse）。Rhino 里 `Packages.*` 可用，实测可构造：

```js
(function(){
 var r=result;
 var txt=r.body().string();
 var o=JSON.parse(txt);
 if(o&&o.error){throw new Error('TTS 接口错误: '+o.error.message);}
 var a=o.choices[0].message.audio;
 var bytes=java.base64DecodeToByteArray(String(a.data));   // 返回 Java byte[]
 var mt=Packages.okhttp3.MediaType.parse('audio/mpeg');
 var rb=Packages.okhttp3.ResponseBody.create(bytes,mt);
 var b=r.newBuilder();
 try{b.removeHeader('Content-Length');}catch(e){}
 return b.code(200).message('OK').header('Content-Type','audio/mpeg').body(rb).build();
})()
```

要点：

| 点 | 说明 |
|---|---|
| `java.base64DecodeToByteArray(str)` | 返回 Java `byte[]`，10 万字节约几十毫秒；失败返回 null，必须判空 |
| `Packages.okhttp3.ResponseBody.create(byte[], MediaType)` | OkHttp Kotlin companion 的 `@JvmStatic create`，Rhino 可直接调 |
| `result.newBuilder()` | 拷贝原响应；**必须** `.header('Content-Type','audio/mpeg')` 覆盖原 `application/json` |
| `removeHeader('Content-Length')` | 不清掉旧长度也不影响播放，但清掉更干净（老版本若无此方法需 try 包裹） |
| `.code(200)` | 非 200 会被上层当异常；重建时统一置 200（错误在 JS 里 throw） |
| 错误必须 `throw new Error(...)` | 会一路冒到朗读错误提示与 App 日志，比"静音"好排查百倍 |

---

## 3. 实测到的引擎行为（踩坑）

1. **`url` 裸 JS 会被当 URL**：实测报 `Expected URL scheme 'http' or 'https' but no scheme was found for var Q=...`。
   必须 `<js>...</js>` 或 `@js:` 包裹（与书源一致）。
2. **JS 里 `resp.headers["Content-Type"]` 取不到值**（Rhino 对 Headers 的下标访问无效），调试时用 `resp.header('Content-Type')`；
   但 Kotlin 侧 `response.headers["Content-Type"]` 是 `Headers.get`，正常工作。
3. **`response.body().string()` 只能读一次**：先读 JSON，再 `newBuilder().body(新 body)`，顺序不能反。
4. `StrResponse`（`java.ajax`）与 `Response`（HttpTTS 的 loginCheckJs）是两套对象，别混用 `result.body` 与 `result.body()`。

---

## 4. 面板取值：别依赖 getLoginInfoMap 的"自动保存"

源码 `BaseSource.getLoginInfoMap()`：

```kotlin
if (isLoginUiV2()) return mutableMapOf()          // ← V2（@js: / <js>）直接返回空 Map
```

所以「用 `loginUi: @js:` 生成面板 + url 里读 `getLoginInfoMap()`」在 V2 下拿不到值。

**最稳写法（本案例采用）**：

- `loginUi` 用**经典 RowUi 静态数组**；
- 每个 `text/password/select` 都写 `action`：
  - RowUi 的 `select` 变更时先写 `loginInfo[name]`，再执行 `action`，`result` 里已有新值；
  - `text/password` 输入停止 600ms 后执行 `action`，等价「输入即保存」；
- action 内统一 `source.put('k', String(result['控件名']))`，`url` 规则只读 `source.get('k')`；
- 全部给兜底值：`source.get()` 未设置返回 `""`（不是 null），`parseInt("")=NaN`，照「默认值兜底」写就不会首耳无声。

---

## 5. 音色切换：isLongClick 只在登录面板按钮里

`SourceLoginDialog.handleButtonClick` 会 `put("isLongClick", isLongClick)`（>666ms 为 true）。
所以「单击下一个、长按上一个」可以塞进**一个按钮**：

```js
function nextVoice(){
 var list=['冰糖','茉莉','苏打','白桦','Mia','Chloe','Milo','Dean','mimo_default'];
 var i=list.indexOf(String(source.get('voice'))); if(i<0){i=0;}
 i = isLongClick ? (i-1+list.length)%list.length : (i+1)%list.length;
 source.put('voice', list[i]);
}
```

这比铺 9 个按钮省版面，也符合「🌈Next引擎-长按切换音色」的交互习惯。

---

## 6. 验证方法论（本次真实用过）

| 手段 | 能证明什么 |
|---|---|
| `save_tts` → `get_tts` 回读 | 传输层没有转义损坏（逐字段比对） |
| `test_tts`（无 Key） | url JS 执行、URL 选项 JSON 合法、POST body/Header 正确、loginCheckJs 真被调用、错误链路可读 |
| `get_http_log` | 请求体 JSON 转义是否保真（用含 `"` `\` 制表符 emoji 的文本测） |
| `eval_js`：造一个 `application/json` 的 Response，跑**同一段** loginCheckJs | 只验证转换逻辑本身，不依赖网络/密钥；断言输出字节数与原文逐字节一致 |
| `eval_js` 跑 loginUrl 全部函数 + stub `result`/`isLongClick` | 面板按钮写入的变量名、兜底、单击/长按方向、`_ins()` 返回值 |
| 真 Key + `test_tts` | 唯一能证明「真的出声」的一步，必须做 |

---

## 7. 案例：小米 MiMo-V2.5-TTS（`mimo-v2.5-tts`）

| 项 | 值 |
|---|---|
| 端点 | `https://api.xiaomimimo.com/v1/chat/completions` |
| 鉴权 | Header `api-key: sk-xxxx`（也支持 `Authorization: Bearer`） |
| 模型 | `mimo-v2.5-tts`（预置音色）；另有 voicedesign / voiceclone |
| body | `messages:[{role:'user',content:风格指令(可省)},{role:'assistant',content:正文}]` + `audio:{format:'mp3'|wav'|pcm16, voice:'冰糖'}` |
| 音色 | `mimo_default, 冰糖, 茉莉, 苏打, 白桦, Mia, Chloe, Milo, Dean` |
| 返回 | `choices[0].message.audio.data` = base64（格式跟随请求） |
| 错误 | HTTP 401 + `{"error":{"message":"Invalid API Key","code":"401","type":"invalid_key"}}` |
| 选型 | **mp3**：同样字数体积约为 wav 的 1/8，base64 解析更快，Legado 直接可播 |
| 计费 | 文档标注「限时免费」，但仍需申请 Key |

**风格控制**：MiMo 靠自然语言指令（放 `user.content`），也能用 `(标签)`（放正文开头，如 `(粤语)`）。
本案例把语速也映射成指令：`speakSpeed/10` = 显示倍速，默认 1.0 不加指令；>1.15 追加「语速约为正常语速的X倍」，>2.2 追加「请用非常快的语速朗读」。

---

## 8. 复用清单（换一家 OpenAI 兼容 TTS 只改这些）

1. `url` 里：端点、`model`、`audio.format/voice`、`api-key` 头（本案例把 key 放进 URL 选项 JSON，避免依赖 `header` 字段求值时机）；
2. `loginCheckJs` 里：`audio.data` 的取值路径、`Content-Type`（mp3→audio/mpeg，wav→audio/wav）；
3. 面板：音色列表、风格映射表；
4. 校验：先用无 Key 跑 `test_tts` 看是否回「Invalid API Key」，能回就说明链路全通，再补真 Key 测成功路径。

---

## 9. 版本差异

- 本方案在 **LegadoTeam** 版实测通过（`loginCheckJs` 的 `result` 为 okhttp3.Response）。
- **Legado-E** 未验证：若其 `getSpeakStream` 仍以 `StrResponse` 传给 loginCheckJs，则 `Packages.okhttp3.ResponseBody.create` 这一步要改成 E 版可用的返回类型；
  先在 E 版 `eval_js` 里跑 `typeof Packages` 与 `result.body` 类型再决定。

---

## 10. 追加坑：换音色后缓存不失效（混音）

`HttpReadAloudService` 的语音缓存名 = `md5(chapterTitle + httpTts.url + speechRate + getVariable() + getLoginHeader() + content)`：

- `httpTts.url` 是**规则原文**（静态），不含运行时展开的 voice；
- `getVariable()` 读的是 `sourceVariable_{key}`，**不是** `source.put()` 写的 `v_{key}_xxx`；
- `getLoginHeader()` 是登录时缓存的头，也不随音色变。

所以只 `source.put('voice',...)` 换音色，**旧段落仍播旧音色**（同章混音）。
本案例做法：面板切换音色/风格时 `try{java.clearTtsCache();}catch(e){}`，并在提示里写明。
`java.clearTtsCache()` 只存在于面板上下文（`SourceLoginJsExtensions`），书源请求 JS 里没有，必须 try 包裹兼容。

---

## 11. 面板小结构（最终采用）

| 行 | 控件 | 说明 |
|---|---|---|
| 1 | password「API Key」 | 输入 600ms 后 action `savekey()` → `source.put('apikey',...)` |
| 2 | select「音色」+ select「风格」+ button「🌈下一个音色」 | 0.34 / 0.34 / 0.30 |
| 3 | text「自定义风格」 | 覆盖预设，直接作为 `user.content` |
| 4 | 试听 / 当前设置（动态 viewName）/ 清缓存 / 说明 | 2 行按钮 |

`viewName:"curLabel()"` 这类动态文字会先拼 `loginUrl` 再 eval，返回字符串即显示；返回空显示 `null`，抛错显示 `err`。

---

## 12. 追加坑：面板「登录」按钮要求 loginUrl 里必须有 login()

点击登录面板底部的「登录」时，源码执行的是：

```kotlin
val buttonFunctionJS = "if (typeof login=='function'){ login.apply(this); } else { throw('Function login not implements!!!') }"
source.evalJS("$loginJS\n$buttonFunctionJS")
```

**即使这个 TTS 根本不需要账号登录**，只要面板有「登录」按钮，`loginUrl` 里就必须有 `function login(){}`，
否则用户一按登录就报 `Function login not implements!!!`（本次真实翻车）。
建议让 login() 顺手回显当前设置，兼当「保存/确认」按钮：

建议把「登录」做成**保存全部设置**的按钮（面板底部登录按钮必然存在，用户会去点）：

```js
function login(){
  var k=String(result['API Key']);   if(k!==''&&k!=='undefined'&&k!=='null'){source.put('apikey',k);}
  var v=String(result['音色']);      if(v!==''&&v!=='undefined'&&v!=='null'){source.put('voice',v);}
  var s=String(result['风格']);      if(s!==''&&s!=='undefined'&&s!=='null'){source.put('style',s);}
  var t=String(result['自定义风格']); if(t!==''&&t!=='undefined'&&t!=='null'){source.put('styletext',t);}
  try{java.clearTtsCache();}catch(e){}
  java.toast('设置已保存\n音色：'+_g('voice','冰糖')+' ／ 风格：'+_g('style','自然')+'\nKey：'+_bl());
}
```

这样即使 text 的 600ms 防抖还没触发就点了登录，Key 也不会丢。


### 面板加「申请 Key」外链按钮

RowUi 的 `action` 写成 **http(s) 绝对地址** 时，`handleButtonClick` 走的是
`if (action.isAbsUrl()) context.openUrl(action)`，即**直接调系统浏览器打开**，不会当 JS 执行
（`isAbsUrl` = 忽略大小写以 `http://` / `https://` 开头）。

```json
{"name":"🌐 申请 MiMo API Key（浏览器打开）","type":"button",
 "action":"https://mimo.mi.com/platform/console/api-keys",
 "style":{"layout_flexBasisPercent":1.0,"layout_wrapBefore":true}}
```

比在 JS 里 `java.openUrl()` 更稳：不依赖 `java` 绑定，也不受脚本异常影响。

---

## 13. 追加坑：login() 不能硬依赖 result

面板底部的「登录」走 `SourceLoginDialog.login()`，会 `put("result", loginData)`；
但 **`BaseSource.login()`（`@JavascriptInterface`）是 `evalJS(js)`，一个绑定都不加**：

```kotlin
fun login() {
    val js = """$loginJs
        if(typeof login=='function'){ login.apply(this); } else throw('Function login not implements!!!')
    """
    evalJS(js)          // ← 没有 result
}
```

所以任何会调用 `source.login()` 的路径（编辑弹窗工具栏菜单、某些源在 loginCheckJs 里刷新凭证）都会让
`login(){var k=String(result['API Key'])}` 抛 `ReferenceError: “result” 未定义`。

正确写法（有就存、没有就只回显，永不抛）：

```js
function login(){
  var r=(typeof result!=='undefined'&&result)?result:{};
  var k=String(r['API Key']);
  if(k!==''&&k!=='undefined'&&k!=='null'){source.put('apikey',k);}
  ...
}
```

`typeof result` 对未声明标识符是安全的（不会抛），这是判断绑定是否存在的最稳妥方式。

> 附带自坑：修这个时用全局替换把 `result['音色']` 也换成了 `r['音色']`，导致 `onVoice()` 在面板上下文里
> 反而 `r` 未定义。**改公共变量名后必须按函数逐个复核**（或只改 login 函数体那一段）。

---

## 14. 追加坑：Key「明明输了」却提示未填写

面板 `text/password` 的 action 是**防抖 600ms** 才执行（`handler.postDelayed(runnable, 600)`），
而 `onDismiss` 会 `handler.removeCallbacksAndMessages(null)`。
所以「输完 Key 立刻点试听/登录并关闭」时，保存动作可能被取消；再叠加下面两点，就会表现为 Key 丢了：

1. `source.put()` 写的是 `v_{key}_apikey`，`getLoginInfoMap()` 读的是登录信息缓存，**两套存储**；
2. `BaseSource.login()` 不带 `result`（见第 13 节），走这条路也存不到。

**三层兜底（本案例最终写法）**：

```js
// 1) 每个按钮执行时，都先从面板值 result 再落一次盘（按钮点击一定有 result）
function savekey(){ var v=(typeof result!=='undefined'&&result)?String(result['API Key']):''; source.put('apikey',v); }
function tst(){ ...; var rv=(typeof result!=='undefined'&&result)?String(result['API Key']):'';
  if(rv!==''&&rv!=='undefined'&&rv!=='null'){source.put('apikey',rv);} ... }

// 2) 取 Key 统一走 keyOf()：source 变量优先，空则读 getLoginInfoMap()['控件名']
function keyOf(){var k=g('apikey','');if(k!==''){return k;}
  try{var m=source.getLoginInfoMap();var x=String(m['API Key']||'');
      if(x!==''&&x!=='null'&&x!=='undefined'){return x;}}catch(e){}return '';}

// 3) 面板给一个显式「💾 保存 Key」按钮，彻底绕开防抖
```

---

## 15. 音色面板：9 个按钮平铺（不要下拉）

```json
{"name":"🎙 冰糖","type":"button","action":"v1()","viewName":"vLabel('冰糖')",
 "style":{"layout_flexBasisPercent":0.31}}
```

- 0.31 × 3 一行，9 个正好三行；`layout_wrapBefore` 只在第一行前给一次即可（Flexbox 自动换行）；
- `viewName` 用**函数调用**（不带包裹单引号）→ 每次面板构建时 eval，返回 `✅ 冰糖` / `🎙 冰糖` 做选中态；
- 每个按钮 `pickVoice()` 时 `source.put('voice',n)` + `java.clearTtsCache()`，切换立即生效且不混音；
- 下拉 `select` 的缺点是「点开再选」两步，且部分用户不知道要点开；按钮墙一步到位，更适合音色少的源（≤12 个）。

---

## 16. 追加坑：「清语音缓存」清不到 / 换音色仍播旧声

Legado 的在线朗读其实有**两套缓存**：

| 缓存 | 位置 | 谁清 |
|---|---|---|
| 音频文件缓存 | `cacheDir/httpTTS/` | `java.clearTtsCache()`（删目录 + 重启朗读服务） |
| 流式播放缓存 | `cacheDir/httpTTS_cache`（ExoPlayer `SimpleCache`，128MB LRU） | **没人清**，`clearTtsCache` 完全不碰 |

而缓存文件名（也是流式缓存的 key）是：

```
md5(chapterTitle + httpTts.url + speechRate + getVariable() + getLoginHeader() + content)
```

`voice/style` 只是 `source.put()` 的变量，**不在这串里**。所以：

- 换音色后，旧段落命中旧文件名/旧流式 key → 继续播旧音色；
- 开过「流式朗读」的用户，点清缓存只删了 `httpTTS/`，`httpTTS_cache` 里的旧音频还在 → 表现为「清了没用」。

**根治：把音色写进缓存身份。** `getVariable()` 读的是 `sourceVariable_<getKey()>`，面板里可以写：

```js
function _syncVar(){
  var v = voice+'#'+style+'#'+styletext+'#'+cachetag;
  cache.put('sourceVariable_'+source.getKey(), v);   // HttpTTS 的 getKey() = "httpTts:<id>"
}
```

- 每次切音色/风格/自定义/登录都调用一次 → 文件名与流式 key 随音色变化，旧音频自然不再被复用；
- 清缓存按钮再补一个时间戳 `cachetag`，等于「强制换键」；
- 旧的流式缓存不用手删，LRU 到 128MB 自动淘汰。

> 注意：`sourceVariable_*` 就是书源「变量」功能用的同一个键；对 TTS 源来说它只参与缓存身份，写它副作用最小。
> 不要试图在 JS 里直接删 `httpTTS_cache`（SimpleCache 正在使用，删库有损坏风险）。

---

## 17. 风格控制的三条路：预设 / 导演指令 / 音频标签

MiMo-V2.5-TTS 官方其实有**两个控制通道**，位置完全不同，混用会没效果：

| 方式 | 放哪 | 写法 | 本案例面板 |
|---|---|---|---|
| 预设音色 | `audio.voice` | `"冰糖"` | 9 个音色按钮 |
| 自然语言指令（含导演模式） | `messages[role=user].content` | 「用温柔亲切的语气…」/ 角色+场景+指导 | **导演指令** 输入框（覆盖预设） |
| 音频标签 | `messages[role=assistant].content` **开头** | `(粤语)正文`、`(唱歌)歌词` | **音频标签** 输入框 |

- 标签必须是正文**第一个字符**起：`(标签)` + 正文；括号支持 `()`/`（）`/`[]`；多个风格可同括号内分隔。
- 导演模式就是自然语言指令的高级写法，三段式：`角色：… 场景：… 指导：…`，放在 user 消息里即可。
- 「自定义风格」这种单框如果只写「温柔」，模型会当**自然语言**理解，不是标签；想要标签效果必须走 `(温柔)` 的 assistant 前缀。
- 标签/指令变了也要换缓存键（见第 16 节），本案例把 `tag` 也写进 `sourceVariable_*`。

**实测（本次）**：`test_tts` 真实合成成功 `15096 bytes / 1270ms`，请求体 `messages` 只有 assistant（无 user 指令时省略 user），`audio.format=mp3`、`voice=苏打`。

---

## 18. 追加坑（v1.1 真机修复）：朗读一会报「Internal Server Error at line number 7」

### 18.1 现象

朗读正常开始，播了几段后弹出：

```
Error: MiMo TTS 接口错误: Internal Server Error in <Unknown source> at line number 7
```

`line number 7` 精确指向旧 `loginCheckJs` 的第 7 行 `if(o&&o.error){throw new Error(...)}`。

### 18.2 根因（实测，不是猜测）

**MiMo 服务端会随机返回 HTTP 500，与文本内容无关。** 量化结果（2026-12-15，同一 Key）：

| 场景 | 样本 | 500 次数 | 失败率 |
|---|---|---|---|
| 顺序请求正常小说段落 | 16 | 1 | 6% |
| 顺序请求（含长文本） | 11 | 1 | 9% |
| 6 线程并发突发 | 6 | 2 | 33% |
| 4 线程并发 × 4 轮 | 16 | 1 | 6% |

关键证据链：

1. **同一句重发即成功**——`"这段内容提到了一些政治敏感话题。"` 第一次 500，1.5 秒后原样重发 200。排除内容审核（该句后续单独复测 2/2 成功）。
2. **正常小说段落也 500**——`D-正常小说` 组 10 条里 2 条 500，内容完全无害。排除敏感词。
3. **长文本不是主因**——100/300/600/1000/1500/2000/3000 字全部 200（耗时 11s→132s）。2500 字以上才会因 60s 读超时先挂，属另一类问题（见 18.6）。
4. **两种错误信封**，旧代码只认第一种：
   - `{"error":{"code":"500","message":"Internal Server Error","param":"","type":"InternalServerError"}}`
   - `{"object":"error","message":"Internal Server Error","type":"InternalServerError","param":null,"code":"500"}` ← **顶层就是错误体，没有 `error` 键**，旧 `if(o&&o.error)` 判不出来，会落到「未返回音频」分支
5. **旧代码零容错**：`loginCheckJs` 一 `throw`，`HttpReadAloudService.getSpeakStream` 的 `catch` 里 `is ScriptException, is WrappedException -> throw e` **直接上抛中断整本朗读**，不像其它错误还能「用无声音频代替」继续。

> 结论：**这是服务端缺陷 + 源侧零容错共同导致**。任何 OpenAI 兼容 TTS 只要服务端会偶发 5xx，源就必须自带重试，否则长时段朗读必炸。

### 18.3 修复方案（三层，按优先级）

#### 第一层（最关键）：用 `AnalyzeUrl` URL 选项的原生 `retry`，让 OkHttp 自己重发

源码 `help/http/OkHttpUtils.kt`：

```kotlin
suspend fun OkHttpClient.newCallResponse(retry: Int = 0, builder: ...): Response {
    var retriesRemaining = retry.coerceAtLeast(0)
    while (true) {
        val response = newCall(requestBuilder.build()).await()
        if (response.isSuccessful || response.code in 300..399 || retriesRemaining == 0) {
            return response
        }
        response.close()          // ← 非 2xx/3xx 自动重发，无需 JS 介入
        retriesRemaining--
    }
}
```

`HttpReadAloudService.getSpeakStream` 走的就是 `getResponseAwait()` → `newCallResponse(retry)`。
所以只要在 `url` 规则产出的选项 JSON 里加 `"retry": 3`，**服务端 500 在 OkHttp 层就被吃掉，JS 根本看不到**：

```js
var u='https://api.xiaomimimo.com/v1/chat/completions,{"method":"POST","retry":3,"timeout":300000,'
  +'"headers":{"api-key":"...","Content-Type":"application/json"},"body":...}';
```

实测验证（错误 Key 制造稳定 401，`newCallResponse` 对 401 同样重试）：

```
retry=0 耗时 83ms
retry=3 耗时 318ms      ← 4 次请求，retry 确实生效
```

**这是本案例最优雅的修复**：不写一行重试 JS，不占 JS 执行时间，不会因 Rhino 异常打断朗读。

#### 第二层：`loginCheckJs` 兜底静音，绝不 `throw`

OkHttp 重试 3 次仍失败时，返回 300ms 静音 WAV（`code=200`），让朗读跳过该句继续——与原生「无声音频代替」策略一致：

```js
function silentWav(ms){                 // 8000Hz/mono/16bit 全零 PCM
  var rate=8000,ch=1,bits=16;
  var n=Math.floor(rate*ms/1000), dataLen=n*ch*(bits/8);
  var bos=new Packages.java.io.ByteArrayOutputStream();
  function w2(v){bos.write(v&0xff);bos.write((v>>8)&0xff);}
  function w4(v){bos.write(v&0xff);bos.write((v>>8)&0xff);bos.write((v>>16)&0xff);bos.write((v>>24)&0xff);}
  function ws(s){for(var i=0;i<s.length;i++){bos.write(s.charCodeAt(i)&0xff);}}
  ws('RIFF');w4(36+dataLen);ws('WAVEfmt ');w4(16);w2(1);w2(ch);w4(rate);w4(rate*ch*bits/8);
  w2(ch*bits/8);w2(bits);ws('data');w4(dataLen);
  for(var i=0;i<dataLen;i++){bos.write(0);}
  return bos.toByteArray();
}
```

实测 300ms → **4844 字节，前 4 字节 `RIFF`**，可被 ExoPlayer 直接解码。

连续失败计数走 `cache.put('mimo_fail', n)`（`loginCheckJs` 上下文有 `cache` 绑定，实测可用），**连续 6 次才 throw**，此时基本可判定 Key 失效/服务宕机，值得让用户看到错误。

#### 第三层：`contentType` 放宽

静音兜底返回 `audio/wav`，成功返回 `audio/mpeg`。`contentType` 必须同时容纳：

```
audio/(mpeg|wav)
```

> ⚠️ `contentType` 是**正则**（`contentType.matches(ct.toRegex())`），不是字面量。写成 `audio/mpeg` 时，wav 兜底会被判「TTS服务器返回错误」直接抛。

### 18.4 硬错误不重试

400/401/403/`invalid_key` 属于配置问题，重试只是浪费时间并让用户多等 3 轮：

```js
var hard=(c==='400'||c==='401'||c==='403'||ty==='invalid_key');
return {retry: hard?0:1, err:...};
```

实测接口真实错误体（400 系列，`Param Incorrect`）：

| 触发 | 响应 |
|---|---|
| 音色名不存在 | `Unknown voice: 不存在. Available voices: [mimo_default, 冰糖, 茉莉, 苏打, 白桦, Mia, Chloe, Milo, Dean]` |
| 格式不支持 | `Unsupported audio format: flac. Supported formats: wav, mp3, pcm, pcm16` |
| messages 为空 | `messages must not be empty` |
| 缺 assistant | `messages must contain an assistant role for TTS model` |

**空字符串 `voice:""` 不报错**（返回 `mimo_default` 音色），所以 `voice` 留空不是 500 来源。
**空文本 / 单个标点 / 纯空白 / emoji 都不报错**（分别返回 9KB/9KB/6KB/18KB），排除「段落太短」这类猜测。

### 18.5 验证方法（本次真实用过）

| 手段 | 结果 |
|---|---|
| `eval_js` 造一个 500 的 okhttp Response，跑 checkJs 的 `parse/silentWav/build` | `parse` → `retry=1 err=Internal Server Error`；`silentWav(300)` → 4844 字节 `RIFF`；`build` → `code=200 CT=audio/wav`；`contentType` 正则匹配 `true` |
| `eval_js` 用错误 Key 测 `retry` 选项 | `retry=0` 83ms vs `retry=3` 318ms，确认 4 次请求 |
| `eval_js` 连续 20 段真实朗读文本 | **20/20 成功，JS 层重试 0 次**（OkHttp 层已吸收） |
| `eval_js` + `java.ajaxAll` 并发 6 条 | **6/6 成功，34.4s** |
| `test_tts` 真机管线（短文本 / 长段落） | 17592 bytes / 9048ms；89016 bytes / 7297ms |
| `save_tts` → `get_tts` 回读逐字段比对 | 一致 |

> 注意 `java.ajaxAll` 返回的 `StrResponse`，**`body` 是方法不是属性**，要写 `rs[i].body()`；写成 `rs[i].body` 会得到 `function body() {...}` 字符串。

### 18.6 附带发现：长文本会先撞 60 秒读超时

| 字数 | 耗时 | 结果 |
|---|---|---|
| 100 | 10.9s | OK |
| 300 | 27.8s | OK |
| 600 | 58.6s | OK（擦边） |
| 1000 | 108s | OK |
| 1500 | 148s | OK |
| 2000 | 116s | OK |
| 3000 | 132s | OK |
| 2640（`java.ajax` 单参） | — | **60s `InterruptedIOException: timeout`** |

`java.ajax(url)` 不传第二参数时用默认 **60 秒** 读超时，长文本必挂。
`HttpReadAloudService.getSpeakStream` 自己建 `AnalyzeUrl` 时是 `readTimeout = 300 * 1000L`（5 分钟），所以**朗读路径不受 60s 限制**，但**面板试听/调试脚本里 `java.ajax` 会**。

→ 试听和调试一律用 URL 选项的 `"timeout":300000`（实测生效：`timeout:1` 立刻 `SocketTimeoutException`）。

### 18.7 Rhino 调用 Kotlin 的签名坑（本次踩到）

```js
java.ajax(u, 300000)                          // ❌ InternalError: 找不到方法 ajax(ConsString, number)
java.ajax(u, java.lang.Long.parseLong('300000'))  // ❌ TypeError: 无法读取 undefined 的属性 "Long"
java.ajax(u)                                   // ✅ 默认 60s
java.ajax(u2)  // u2 的选项 JSON 里带 "timeout":300000  ✅ 300s
```

Rhino 的 `number` 无法匹配 Kotlin `Long?` 形参，且本环境下 `java.lang` 不可直接取。
**结论：给 `java.ajax` 调超时不要走第二参数，改用 URL 选项的 `timeout` 字段。**

### 18.8 复用清单

换任何 OpenAI 兼容 TTS，把下面 5 条抄走：

1. `url` 选项 JSON 加 `"retry":3`（服务端 5xx 自动重吸收）；
2. `url` 选项 JSON 加 `"timeout":300000`（避开 60s 默认）；
3. `loginCheckJs` 的 `parse()` 同时识别 `{"error":{...}}` 与 `{"object":"error",...}` 两种信封；
4. 软错误（5xx/超时/非 JSON/无 audio）→ 静音 WAV 兜底，**绝不 throw**；硬错误（400/401/403）→ throw 明确提示；
5. `contentType` 写成 `audio/(mpeg|wav)`，兜底 WAV 才不会被判错。

### 18.9 交付纪律：修源只覆盖，不要新建 `_v1.x` 副本

本次修 v1.1 时踩了个流程坑：既把 `examples/小米MiMo-V2.5-TTS_朗读引擎.json` 覆盖成 v1.1，**又**多写了一份 `..._v1.1.json`。

后果：

- 同一书源在 `examples/` 里出现两份**内容完全等价**的文件（只是外层一个 `list`、一个 `object`），使用者不知道该导哪个；
- 后续再改一版会出现第三份，很快失控；
- 与「同书源更新后覆盖旧源」的约定直接冲突。

**纪律**：

| 场景 | 正确做法 |
|---|---|
| 同一个源修出新版本 | **只覆盖原文件名**，文件名里不带版本号 |
| 版本信息要留痕 | 写进 `_ver()` 返回值、面板「当前设置」文案、`help()` 说明、文档章节标题 |
| 确实是**同站点的另一个独立源**（如 E 兼容版 vs 原版） | 才允许另起文件名，且文件名要体现差异点（`_E兼容版`），不是 `_v1.1` |

校验方法（推送前后都做一次）：

```bash
# 查重：同名源是否有多份
ls examples/ | grep -i mimo
# 等价性：两份内容是否其实一样（一样就说明是冗余）
python3 - <<'PY'
import json
a=json.load(open("examples/XXX.json",encoding="utf-8"))
b=json.load(open("examples/XXX_v1.1.json",encoding="utf-8"))
ao=a[0] if isinstance(a,list) else a
bo=b[0] if isinstance(b,list) else b
print("等价" if all(ao.get(k)==bo.get(k) for k in ["name","url","loginCheckJs","contentType"]) else "不同")
PY
```

> 本次已用 contents API 的 DELETE 把远端冗余文件清掉（`commit 1019d09`），本地同步删除。
> 若以后误建了多份，删远端**不要**用「重建全量 tree」的办法——条目近千时 GitHub 网关会回 **502 Bad Gateway**；改用 `DELETE /repos/{o}/{r}/contents/{path}` 带 `sha` 单删，稳且小。
