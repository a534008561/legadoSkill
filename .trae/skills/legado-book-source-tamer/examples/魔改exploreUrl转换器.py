# -*- coding: utf-8 -*-
"""
把宝宝巴士(魔改Legado)私有 exploreUrl 转换成标准 Legado 数组格式

两种私有形态:
A) {"link":{"urlRule":..., "classifys":[{kindName,key,kinds:[...]}]}}
B) {"classifyList":[{kindName,urlRule,key,kinds:[...]}, ...]}   # 每项自带 urlRule
kinds 可多级嵌套，末级项 {title,value,key?} 或纯字符串

标准 Legado exploreUrl: [{"title":"...","url":"..."}, ...]
"""
import json, re


def _fill(rule, mapping):
    out = rule
    for k, v in mapping.items():
        out = out.replace('{%s}' % k, str(v))
    return out


def _clean_leftover(url):
    """清理未替换的 {xxx} 占位(保留 {{page}})"""
    # 先把 {{page}} 保护起来
    url = url.replace('{{page}}', '\x00PAGE\x00')
    url = re.sub(r'\{[A-Za-z_][A-Za-z0-9_]*\}', '', url)
    return url.replace('\x00PAGE\x00', '{{page}}')


def _expand_kinds(kinds, key, rule, base_map, out, prefix=''):
    for item in (kinds or []):
        if isinstance(item, str):
            item = {'title': item, 'value': item}
        if not isinstance(item, dict):
            continue
        title = item.get('title', '')
        value = item.get('value', '')
        # childrenKey 变体
        ik = item.get('key') or item.get('childrenKey') or key
        m = dict(base_map)
        if ik:
            m[ik] = value
        subs = item.get('kinds') or []
        full = f'{prefix}{title}' if prefix else title
        if subs:
            _expand_kinds(subs, '', rule, m, out, full + '-')
        else:
            # 变体: value 本身就是完整 URL(含 {{page}})
            if (not rule or '{' not in rule) and ('/' in value and ('{{page}}' in value or value.startswith('/') or value.startswith('http'))):
                url = value
            else:
                url = _fill(rule, m)
            out.append((full, url))


def convert_explore(explore_raw):
    if not explore_raw:
        return None
    raw = explore_raw.strip()
    if raw.startswith('[') or raw.startswith('@js'):
        return explore_raw
    if not raw.startswith('{'):
        return None
    try:
        d = json.loads(raw)
    except Exception:
        return None

    groups = []  # list of (urlRule, key, kinds)
    if 'classifyList' in d and isinstance(d['classifyList'], list):
        for g in d['classifyList']:
            if isinstance(g, dict):
                groups.append((g.get('urlRule') or '', g.get('key') or '', g.get('kinds') or []))
    else:
        link = d.get('link') or d
        rule = link.get('urlRule') or ''
        cls = link.get('classifys') or link.get('classifyList') or []
        for g in cls:
            if isinstance(g, dict):
                groups.append((g.get('urlRule') or rule, g.get('key') or '', g.get('kinds') or []))

    pairs = []
    for rule, key, kinds in groups:
        if not kinds:
            continue
        _expand_kinds(kinds, key, rule, {}, pairs)

    seen = set()
    arr = []
    for title, url in pairs:
        if not url:
            continue
        url = _clean_leftover(url)
        if url in seen:
            continue
        seen.add(url)
        arr.append({'title': title, 'url': url})
    if not arr:
        return None
    return json.dumps(arr, ensure_ascii=False)


def fix_sources(path_in, path_out):
    srcs = json.load(open(path_in, encoding='utf-8'))
    changed = 0
    stats = {'already': 0, 'converted': 0, 'empty': 0, 'failed': 0}
    failed_names = []
    for s in srcs:
        raw = s.get('exploreUrl') or ''
        if not raw.strip():
            stats['empty'] += 1
            continue
        if raw.strip().startswith('[') or raw.strip().startswith('@js'):
            stats['already'] += 1
            continue
        new = convert_explore(raw)
        if new:
            s['exploreUrl'] = new
            changed += 1
            stats['converted'] += 1
        else:
            stats['failed'] += 1
            failed_names.append(s.get('bookSourceName'))
    json.dump(srcs, open(path_out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return changed, stats, failed_names


if __name__ == '__main__':
    c, st, fn = fix_sources('/sdcard/MT2/mcp/work/book_sources_172.json',
                            '/sdcard/MT2/mcp/work/book_sources_172_fixed.json')
    print('转换:', c, st)
    if fn:
        print('失败:', fn[:10])
