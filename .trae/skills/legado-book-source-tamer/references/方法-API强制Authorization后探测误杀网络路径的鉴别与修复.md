---
name: 方法-API强制Authorization后探测误杀网络路径的鉴别与修复
title: API强制Authorization后探测误杀网络路径的鉴别与修复
description: pixiv书源261130实测——全部API端点现强制要求Authorization，不带token的可达性探测会误判网络路径为不可达；含三组对照实验定根因、探测URL选型铁律、别名域直连图片通道、探测与真实请求分离原则
aliases: [探测误杀, API强制Authorization, 可达性探测, pixiv直连, 免代理直连]
---

# 方法：API强制Authorization后探测误杀网络路径的鉴别与修复

> 蓝本：🌈pixiv小说 261130 修复（App 内 v4e → v5.3）。
> 症状：书源「直连」失效——任何搜索/详情/目录/正文都报「⛔ pixiv API 不可达」，但 check_source 却通过、反代也活着。
> 根因：**不是网络路径失效，是探测逻辑误杀**。

## ★★★ 核心认知（真机 2026-11-30 钉死）

1. **pixiv 全部 API 端点现强制要求 Authorization**：`recommended/ranking/search/follow` 无 token 裸打全部返回 **400 OAuth invalid_request**；带有效 token 经反代全部 200。这是 pixiv 服务端策略收紧，与 GFW 无关。
2. **书源 gethd 的可达性探测是不带 token 的**：裸打 `v1/novel/recommended`（个性化推荐流），必 400 → 探测判定 `apiok='0'` → 抛出「⛔ API 不可达」。**这会误杀任何网络路径**——反代、系统代理、甚至未来的直连通道全部被误判为失效。
3. **免代理直连 API 域仍然不可行**（与 10 月结论一致）：`app-api.pixiv.net` 被 GFW DNS 污染（`face:b00c` IPv6 黑洞）+ SNI RST；OkHttp / WebView / JSSE 无 SNI / dnsIp 钉 IP 全部失败。dnsIp 不生效的根因：Cronet 与 dnsIp 互斥，移除拦截器后回退到 OkHttp TCP 仍走污染 DNS。
4. **图片通道可以免代理直连**：别名域 `b/d/imgaz/source.pximg.net` 系统 DNS 干净（`210.140.139.*` 东京 CDN），OkHttp / Glide / 无 SNI 全通，已接入 gethdi 作为图片首选路径。

## ★★ 三组对照实验定根因（别再猜，要实测）

当书源出现「直连失效」但 check_source 通过时，按此矩阵实测：

| 实验组 | 操作 | 预期 | 实锤结论 |
|---|---|---|---|
| A 反代 ping | GET `反代域/ping` | 200 ok | 反代本身活着 |
| B 反代转发 API（无 token） | GET `反代域/app-api.pixiv.net/v1/novel/recommended` | **400 OAuth** | pixiv 上游策略收紧，不是反代坏 |
| C 反代转发 API（带 token） | 同上 + `authorization: Bearer <token>` | **200** | 反代+token 链路正常 |
| D 官方 API 直连 | GET `https://app-api.pixiv.net/...` | **超时 face:b00c** | GFW DNS 污染，直连不可行 |
| E 别名图床 | GET `https://b.pximg.net/...` | **200** | 图片通道可直连 |

**判据**：B 400 + C 200 + D 超时 ⇒ 根因=「API 强制 Authorization + 探测无 token」双重叠加，不是网络失效。

## ★ 修复要点（v4 → v5 → v5.3 回退）

### 1. 探测 URL 必须换成「无需登录也能 200」的公开端点

```js
// ❌ 旧（必 400）：个性化推荐流，需 token
let pu = 'https://app-api.pixiv.net/v1/novel/recommended?include_privacy_policy=true&filter=for_android';
// ✅ 新（公开榜单，无 token 也 200）
let pu = 'https://app-api.pixiv.net/v1/novel/ranking?filter=for_android&mode=day';
```

**铁律**：可达性探测的 URL 选型，必须选「服务端不强制 Authorization」的端点（如 ranking、公开榜单、ping 页），不能选个性化/用户相关端点（recommended/follow/bookmarks）。探测与真实业务请求分离——探测只验网络通不通，不验 token 对不对。

### 2. 探测头里若带 token 要一并带上

若探测端点仍需 token，探测请求必须复用 `gethd()` 生成的完整头（含 `authorization`），不能只带 UA。否则探测结果与真实请求结果系统性不一致。

### 3. 图片通道：别名域直连在 Glide 显示路径上实测不生效（v5.1 → v5.3 回退）

**v5.1 尝试**：gethdi 改写域名到别名域 `b/d/imgaz/source.pximg.net`（系统 DNS 干净，OkHttp 拉图 200），并剥离压缩参数 `c/240x480_80` → `c/240x480`（403→200 且更清晰）。
**v5.1 实测结果**：OkHttp 拉图 200，但 **Glide 显示路径上不生效**（用户实测封面仍不显示）。
**根因**：Glide 走独立网络栈/DNS，与 OkHttp 不同；别名域对 Glide 的独立 DNS 也不通，或 Glide 的 URL 消费方式与 gethdi 返回值不兼容。
**v5.3 回退**：完全恢复 v4e 图片通道原始行为——gethdi 不剥离压缩参数，直接改写到公共图床池 `i.pixiv.re` / `pximg.jackli.dev` / `pximg.hakurei.cc`（实测 Glide 可显示）。

**铁律**：**OkHttp 能拉图 ≠ Glide 能显示**。Glide 是独立网络栈，对别名域的 DNS 解析/连接行为与 OkHttp 可能不同。宣称图片通道修复必须基于**用户真机实测显示**，不能只看 OkHttp 拉图 200。

### 4. 登录面板 imgtest 回退到只测公共图床池

`loginUrl` 里 `imgtest()` 的测速池从 v4e 的 `[i.pixiv.re,pximg.jackli.dev,pximg.hakurei.cc]` 保持（v5.1 扩到别名域但 v5.3 回退），选中写 `pimg` 键（与 v4e gethdi 读取对齐）。

## ★ 通用铁律（跨书源）

1. **探测与真实请求必须同权**：探测不带 token 而真实请求带 token ⇒ 探测结果系统性偏悲观，会误杀可用路径。探测要么选无需 token 的公开端点，要么复用真实请求的完整头。
2. **check_source 通过 ≠ 直连可用**：check_source 走的是「当前配置好的路径」（如反代），不验证「免代理直连」是否可行。宣称直连可用必须实测 OkHttp/WebView/JSSE 三栈对目标域的连通性。
3. **服务端策略收紧会改变可达性结论**：pixiv 从「部分端点可匿名」变为「全部强制 Authorization」，这类变化会使旧探测逻辑失效。探测 URL 选型要随服务端策略演进。
4. **DNS 污染与 SNI RST 是两套独立机制**：`face:b00c` 黑洞是 DNS 污染（超时），SNI RST 是 TLS 层（握手即断）。`dnsIp` 钉 IP 对 DNS 污染有效但对 SNI RST 无效；Cronet(QUIC) 可绕 SNI RST 但受 dnsIp 互斥限制。
5. **Glide 是独立网络栈**：OkHttp 能拉图 ≠ Glide 能显示。图片通道修复必须以**用户真机实测显示**为准，不能只看 OkHttp 拉图 200。
6. **别名域直连在 Glide 上不生效时回退公共图床池**：公共图床池（i.pixiv.re 等）是 v4e 实测能显示的方案，别名域直连失败后应回退而非继续尝试。

## ★ 验证清单（交付前必跑）

- [ ] 真机 eval_js 实测三组对照（A/B/C/D/E）
- [ ] check_source 1/1 通过
- [ ] gethdi 改写后**用户真机实测封面显示**（不能只看 OkHttp 拉图 200）
- [ ] gethd 带 token 经反代拉 ranking 200 且含 novels
- [ ] jsLib/loginUrl 顶层 const/let 计数 = 0（双版本兼容）
- [ ] LAN 落库后回读字节级 diff = 0

## 关联

- [[方法-GFW-SNI封锁鉴别与绕过边界]]：SNI RST 鉴别、无 SNI 技术、Cronet 三条上游缺陷
- [[方法-云反代破封锁-Netlify实战]]：Netlify 反代部署、pxrelay 配置
- [[legado-rule-mechanism-gotchas]]：gethd 探测与真实请求的分离原则
- 成品：examples/pixiv小说_v5_直连修复.json（v5.3 完全回退 v4e 图片通道）
