---
title: 方法-章节正文按需重抓refresh-content与按章缓存
date: 2026-12-04
source: 越南·Dịch Tiếng Hoa(dichtienghoa.net) v7 修复「浏览器有内容、阅读说无内容」
tags: [refresh-content, 正文为空, 按需抓取, 机翻站, 正文缓存, VIP判定, 直读为空]
---

# 直读为空但浏览器有内容 ⇒ 站点是「按需抓取」型，必须调 refresh-content

> 261204 实锤。适用于任何「列表/目录正常，但正文直读返回空」的机翻站、聚合站、爬虫型站点。

## 一、症状指纹

- 用户在**浏览器里打开章节页，正文完整显示**（本例还是中文原文）。
- 但阅读 App 里同一章提示「本章暂无内容 / 尚未提供译文」。
- `debug_source` 用 `--章节URL` 调试：第一章往往正常，**从第二章起大量章节为空**。

## 二、定位方法（三步）

### 2.1 先确认 API 与 HTML 各自返回什么

```js
// 直读章节 API
var r=java.ajax(H+'/api/models/chapter/'+cid+','+JSON.stringify({headers:hd,timeout:25000,dnsIp:ip}));
var o=JSON.parse(r);
o.content            // 中文原文
o.translatedContent  // 越南译文
```

批量抽查（**关键，别只看第一章**）：

```js
var res=[];
for(var i=0;i<12;i++){
  var d=api('/api/models/chapter/'+o.chapters[i].id);
  var j=JSON.parse(d);
  res.push(o.chapters[i].id+':zh='+(j.content?String(j.content).length:0)
                         +',vi='+(j.translatedContent?String(j.translatedContent).length:0));
}
```

实测输出：

```
8679373:zh=2919,vi=112773 | 8679374:zh=0,vi=0 | 8679375:zh=0,vi=0 | ... 全 0
```

### 2.2 再确认 HTML 里的 `__NUXT_DATA__` 是否也空

若站点是 Nuxt3，正文也可能在 SSR payload 里。本例实测 HTML 里 `content` **同样为 0**：

```js
// 找含 content/translatedContent 的对象
var ob=a[found];  var c=ref(ob.content);  // 长度 0
```

⇒ **不是 API 权限问题，是站点根本没生成这份内容**。

### 2.3 试「重抓」接口

```js
java.ajax(H+'/api/models/chapter/'+cid+'/refresh-content,'+JSON.stringify({
  method:'POST', body:'{}',
  headers:Object.assign({},hd,{'Content-Type':'application/json'}),
  timeout:60000, dnsIp:ip
}))
```

返回：

```json
{"success":true,"updated":...,"reason":"updated",
 "content":"少女用最温柔的语气…（2549 字）",
 "translatedContent":"<i ch=…>（104204 字）"}
```

**重抓成功**。且**重抓之后再直读，`content` 就有值了**（服务端已落缓存）：

```
ch2_afterRefresh: {zh:2549, vi:104204}
```

## 三、根因模型

```
站点 = 「中文小说 → 机翻越南文」流水线
  ├─ 浏览器打开章节页 → 触发服务端即时抓取上游 + 机翻 → 边生成边显示
  └─ API 直读        → 只返回「已生成好的缓存」，没生成过就是空
```

所以「浏览器有、App 没有」不是 App 的问题，而是**直读路径跳过了触发抓取这一步**。

## 四、正解：auto 路线 = 直读 → 空则自动重抓

```js
var text='';
if(route==='fresh'){
  text=pick(freshChap());
  if(!text) text=pick(getChap());
} else if(route==='api'){
  text=pick(getChap());
} else {
  /* auto：直读优先，空则自动重抓（覆盖「有缓存」与「无缓存」两类书） */
  text=pick(getChap());
  if(!text) text=pick(freshChap());
  if(!text) text=pick(getChap());   // 重抓后再直读一次，拿服务端刚落的缓存
}
if(text) return text;
```

要点：

1. **`auto` 必须包含重抓兜底**。旧版 auto 只直读，遇到无缓存的书就全空。
2. **重抓后再直读一次**——有些站点重抓接口只返回 `success` 不回内容，内容要再读一次才拿到。
3. **HTML 兜底分支也要补一次重抓**（SSR payload 与 API 同源，一起空）。
4. 保留 `api` 路线给「不想触发服务端抓取」的用户（省流量/避免触发风控）。

### 实测覆盖两类书

| 书 | 章节直读 | 处理 |
|---|---|---|
| 32139《斗破之魂族妖女》 | 第 1 章 2919 字，第 2~12 章全 0 | 靠 auto 自动重抓（2~5s/章） |
| 782《我真没想当武林盟主》 | 第 3~5 章直读就有 4057/3771/3384 字 | auto 直读直接命中，不触发重抓 |

⇒ **同一书源里两种书混存是常态，auto 双路径是必须的**。

## 五、按章正文缓存（重抓 5s 太慢，必须缓存）

```js
function cacheGet(){
  if(!cid) return '';
  try{
    var s=String(source.get('dthC_'+cid)||'');
    if(!s) return '';
    var o=JSON.parse(s);
    if(o && o.t && (new Date().getTime()-o.t)<86400000 && o.v) return String(o.v);
  }catch(e){}
  return '';
}
function cachePut(v){
  if(!cid || !v) return v;
  try{ source.put('dthC_'+cid, JSON.stringify({t:new Date().getTime(), v:String(v)})); }catch(e){}
  return v;
}
var cached=cacheGet();
if(cached) return cached;
...
if(text) return cachePut(text);
```

- **键必须带章节 id**（`dthC_<cid>`），否则跨章污染。
- 只缓存**已成功取到正文**的结果，空结果不缓存（否则下次仍空却不再重试）。
- TTL 24h（正文基本不变，但要给「站点重译」留余量）。

实测：首次 8s（直读空 + 重抓），二次 **1.8s**（纯缓存命中）。

## 六、失败提示必须分流（别让用户去手动切路线）

重抓已自动化后，旧提示「请把路线切到重抓」就变成误导。按真实原因分流：

```js
var msg=String(lastMsg||'');
if(lastVip || /VIP|mua chương|mở khóa/i.test(msg)){
  return '【VIP 章节 · 未解锁】\n本章需要站内 coin 购买后才能阅读。\n已登录且已购买的章节会显示 🔑，可直接阅读。';
}
if(/chưa có nội dung|chưa dịch|no content/i.test(msg)){
  return '【本章暂无内容】\n站点尚未为该章生成正文/译文，稍后重试或换一章。';
}
return '【本章暂无内容】\n已自动尝试从源站重抓但仍未取到正文。\n可能原因：站点该章仍在生成中，或当前网络被 CF 拦截。\n请稍后重试；若持续失败，可到「登录面板 → 🛡 一键过盾」后再试。';
```

### VIP 判定别只看 content 为空

必须同时读字段与 message：

```js
function note(o){
  if(!o) return o;
  try{
    if(o.message) lastMsg=String(o.message);
    if(o.free===false && Number(o.vipPrice||0)>0 && !o.globallyUnlocked) lastVip=true;
  }catch(e){}
  return o;
}
```

实测三种返回：

| 章节类型 | `content` | `message` |
|---|---|---|
| 普通章（无缓存） | 0 | — |
| 普通章（重抓后） | 2549 | — |
| VIP 已解锁 | 有正文 | — |
| VIP 未解锁 | 0 | `Bạn cần mua chương VIP này trước khi đọc` |
| VIP 未解锁（refresh 时） | 0 | `Bạn cần mở khóa chương VIP này trước khi cập nhật nội dung` |

⇒ 只看 `content==0` 会把 VIP 未解锁误报成「站点无内容」，体验很差。

## 七、排查清单

1. 批量抽查 ≥10 章（别只看第 1 章），统计 `content`/`translatedContent` 长度分布。
2. 若大面积 0：抓章节 HTML，看 `__NUXT_DATA__` 里是否也 0（排除 API 权限问题）。
3. 试 `POST /refresh-content`（或站点的等价「刷新/重新抓取」接口），看是否返回正文。
4. 若重抓成功：改 auto 路线为「直读→空则重抓→再直读」，加按章缓存，分流提示文案。
5. 若重抓也失败：才是真的无内容 / VIP 锁 / CF 拦截，按情况给提示。
