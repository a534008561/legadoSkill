# 方法：阅读星 2.9.0 双层 XOR + 冻结票据纯接口书源（261226 实锤）

蓝本：免费小说阅读星 2.9.0（`com.yueduxing.xsreader`），成品 `examples/免费小说阅读星_http.core.yueduxing.com.json`。
LT 1122 / E 1125 双版落库字段全等 + `check_source 1/1` + MCP debug 搜索/详情/目录/正文/发现全绿 + E 版 `saveBook→refreshToc→getChapterList→getBookContent` 全绿。

## 1. 逆向结论（MT 脱壳 DEX + ProxyPin 抓包）

- 脱壳入口 `com.yueduxing.xsreader.YDXApplication`；核心 API 类 `com.xd.reader.remote.RemoteApi` / `RemoteRepository` / `ParameterUtil`；加密工具类 `com.xd.reader.utils.XorEncryptUtil` 与 `com.xd.base.utils.XorEncryptUtil2`（两者同密钥）：
  - `key = JQYSd5HhnNFoR0-XDKTjqM8A9liOs7VPgpbavkfz2rcEwxUWGButCy614Im_L3eZ=`（64 字节 ASCII）
  - `flag = {0x7f,0x7f,0x7f}`，`encrypt = flag || (plain[i] ^ key[i % 64])`，`decrypt` 先判前 3 字节 `7f7f7f`
- **双层形态（关键区分）**：
  1. 所有 API 响应与请求头 `x-data` = **Base64(7f7f7f + XOR(明文))**，`transFormResponse` 先 `Base64.decode` 再 `XorEncryptUtil2.decrypt`
  2. 正文 `https://c.yueduxing.com/chapters/...` = **裸字节 7f7f7f + XOR(UTF-8 正文)**，无 Base64（ReadPresenter 直接 `XorEncryptUtil.decrypt(responseBody.bytes())`）
  3. 封面 `https://c.yueduxing.com/thumb/{md5}` = **原始 PNG（89504e47），未加密**——不要对封面套 XOR 钩子
- UA = `okhttp/3.6.0`，业务域：`core.yueduxing.com`（API）、`user.yueduxing.com`、`data.yueduxing.com`、`c.yueduxing.com`（章节/封面）；`app.config` 下发四域。
- 发布页(配置接口) = `http://core.yueduxing.com/s/app.config`，其 `data` 字段是**二次 JSON 字符串**（外层 XOR 解出 `{"code":0,"data":"{...}"}` 后需再 `JSON.parse(data)`）。

## 2. 冻结票据法（免登录、零风控）

`x-data` 由 `ParameterUtil.getOLParamHeader()` 生成；实测服务端**校验字段完整性、无时间窗**：
- 无 `x-data` → 501；仅 `appPackage/appVersion/timestamp` → 403；含 `outId/paid/umid/oaid/model/...` 的完整抓包票据 → 200，且旧 timestamp 40min+ 仍有效。
- 裁掉设备推送键 `pushRegId/pushToken/pushEndpoint` 后仍 200 → 固化该冻结票据进 `header`，不动态重算时间戳、不碰搜索频率探测。

## 3. 接口清单（全部实抓验证）

| 用途 | 端点 | 响应形态 |
|---|---|---|
| 搜索 | `GET /r/search?key=<原文中文>` | `data.books[]`（ServerBookDetailBean） |
| 详情 | `GET /r/book.detail/{bookMd5Id}` | `data`（含 `bookId/bookName/author/bookCover/brief/category/chapterCount/wordCount`） |
| 目录 | `GET /r/book.chapters/{bookMd5Id}` | `data.host` + `data.chapters[]`（`chapterName`/`filename`），正文 URL=`host+filename` |
| 正文 | `GET https://c.yueduxing.com/{filename}` | 裸 7f7f7f+XOR 字节 |
| 榜单列表 | `GET /r/rank.list` | `data.wrappers[].ranks[]`（男女各 6 榜 id） |
| 榜单书籍 | `GET /r/rank.detail/{rankId}?page=N&needCount=30` | `data` **直接是数组** |
| 分类主标签 | `GET /r/major.tag?gender=1|2` | `data[]` 5 组（热门/题材/情节/风格/身份） |
| 二级标签 | `GET /r/minor.tag?gender=1|2&tag=<主分类>` | `data.minorTags[]`（23~25 个） |
| 分类筛选 | `GET /r/tag.filter?major=<主>&minor=<二>&serial=true|false&page=N&size=20&gender=G` | 顶层 `list[]` + `total/pages`；**major 必填**，仅传 minor 报 400 |
| 猜你喜欢 | `GET /r/guess.like?page=N&gender=G&tag=<可选>` | 顶层 `list[]` |
| 模块书籍 | `GET /r/module.detail?moduleId=14` / `index.detail.new?gender=G` | `data` 数组 / `data.modules[].books` |

## 4. 书源规则要点与跨版本定式

- `bookUrlPattern` 精确 `core\.yueduxing\.com/r/book\.detail/[0-9a-f]{32}`，防覆盖搜索/目录 URL。
- `jsLib` 纯函数 `YD_dec(s,J)`：**纯 JS Base64 解码 → 无符号字节数组 → `J.hexDecodeToByteArray(hex)` → `Packages.java.lang.String(bytes,'UTF-8')`**。
  - ★ `jsLib` 共享 scope 没有 `java` 绑定，必须把 `java` 作为参数显式传入（`YD_dec(s,java)`），否则函数体内报 `java 未定义`。
  - ★ `java.base64Decode` 在 Rhino 里不是稳定 byte[]，别依赖它；纯 JS Base64 + hexDecodeToByteArray 双版稳定。
- `ruleContent` 用 `Packages.okhttp3.OkHttpClient().newCall(req).execute().body().bytes()` 取**原始字节**（`java.ajax`/`result` 因 UTF-8 解码损坏二进制），再逐字节 `raw[i] ^ key.charCodeAt((i-3)%64)`，UTF-8 转串后按 `\n` 分段。
- 列表统一 `java.util.ArrayList` + 每项 `JSON.stringify` + 字段 `$.name / $.author / $.bookUrl`，LT/E 双版一致。
- `exploreUrl` 返回 `JSON.stringify(out)`，含 `select` 频道（男频/女频）+ 分类（10/8 个热门主分类）+ 二级分类（对应 `minor.tag` 23~25 项）+ 12 榜单 + 推荐 + 题材 + 连载/完结；无 emoji。
- 登录 UI V1：发布页输入框 / 一键取线路 / 测速 ms 回填 / 4 网站按钮 / 检查登录状态 / 正文线路自检，全阶段 Toast + `viewName` 动态刷新。测速只打 `/r/rank.list`、`/common/heartbeat`、固定章节，绝不碰 `/r/search`；`concurrentRate=1,1200`。

## 5. 本次新踩的坑（可复用）

1. **Python 构建脚本 raw string 的 `\r\n` / `\n` 写进 JS 正则与字符串字面量**：生成物出现真实换行 → App Rhino `Invalid regular expression` / `Invalid or unexpected token`。修法：JS 侧写 `\\r\\n?`、`'\\n'`，构建后逐段 `node --check` + App `new Function` 编译门禁。
2. **模板替换 `__XDATA__` 漏引号**：loginUrl 生成 `'+f39/...+'` → App Rhino `ReferenceError: f39 未定义`；**node --check 未捕获**（被误解析为除号/正则）。教训：所有 JS 必须再跑一次 App 内 `eval_js` 实测，别只信 node 语法检查。
3. **MCP `debug_source` 前缀语义按本版实测**：`::URL`=发现页（并继续详情/目录/正文），`++URL`=目录页，`--URL`=正文页，裸 URL=详情页；与旧文档「`++URL` 走发现页」不一致，排障时按真实日志首行判定。
4. **6000 章大目录 ~43s 不是死循环**：JSON.parse 与正则提取耗时几乎相同，瓶颈在 Legado 逐条解析 6000 个 JSON 字符串；`debug_source` 超时给 180s。
5. **封面与正文加密状态不同**：同域 `/chapters/` 是 XOR 密文、`/thumb/` 是明文 PNG，先验魔数再决定是否需要 `coverDecodeJs`，避免把封面解坏。
