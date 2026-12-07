---
name: 方法-GitHub推送GnuTLS空回复与DNS选IP应急
title: GitHub 推送 GnuTLS 空回复与 DNS 选 IP 应急
aliases: [git push 失败, GnuTLS recv error, Empty reply from server, GitHub DNS 选路]
---

## 适用场景

在本地把书源/订阅源成品和经验文档同步到 GitHub 仓库时，出现：

- `fatal: unable to access 'https://github.com/...': GnuTLS recv error (-110): The TLS connection was non-properly terminated.`
- 改用 `http.version=HTTP/1.1` 或带 token 重试后变成 `Empty reply from server`
- 但 `https://api.github.com` 返回 200，`codeload.github.com` 也能连通

这不是认证失败，也不是仓库权限问题，优先怀疑 **github.com 当前解析到的前端 IP 不可达**。

## 诊断顺序

```bash
# 1) API 通不通
curl -I --max-time 20 https://api.github.com

# 2) github.com 通不通
curl -I --max-time 20 https://github.com

# 3) 当前解析 IP
getent hosts github.com api.github.com

# 4) 逐个探测候选 IP（关键是 --resolve 保留 SNI 为 github.com）
for ip in 140.82.112.4 140.82.113.4 140.82.114.4 192.30.255.112 20.6.7.17 20.205.243.166; do
  printf '%s: ' "$ip"
  curl -sS -o /dev/null -w '%{http_code} %{time_total}\n' \
    --connect-timeout 5 --max-time 12 \
    --resolve github.com:443:$ip https://github.com 2>&1 | tail -n 1
done
```

本轮实测：`20.6.7.17` 超时，`20.205.243.166` 返回 200。IP 会变，不要长期硬编码，每次按探测结果选。

## 临时修复（推送完成后恢复）

用 `/etc/hosts` 临时把 `github.com` 指到可达 IP，并用 trap 自动恢复：

```bash
set -e
cd /path/to/repo
cp /etc/hosts /tmp/hosts.bak.$$
restore() { cp /tmp/hosts.bak.$$ /etc/hosts; rm -f /tmp/hosts.bak.$$; }
trap restore EXIT

grep -q '20.205.243.166 github.com' /etc/hosts || \
  printf '20.205.243.166 github.com\n' >> /etc/hosts

git fetch origin main
git rebase origin/main   # 本地有未推送提交时优先 rebase，不要直接强推

TOKEN='<从用户处取得，勿写入仓库>'
AUTH=$(printf 'x-access-token:%s' "$TOKEN" | base64 -w0)
GIT_TERMINAL_PROMPT=0 git -c http.version=HTTP/1.1 \
  -c http.extraHeader="AUTHORIZATION: basic $AUTH" \
  push origin main
```

要点：

- token 只放内存变量和 `-c http.extraHeader`，**不要写进 remote URL、提交信息、文档或日志**。
- `--resolve` 探测时必须保留 `github.com` 作为 SNI；直接把 URL 换成裸 IP 会遇到证书/SNI 不匹配。
- `/etc/hosts` 只做临时绕行，退出 trap 必须恢复。

## 远端已有额外提交时的处理

本轮本地 `origin/main` 落后，远端实际还多两个提交。处理顺序：

1. 先 `git fetch origin main`，以真实远端 HEAD 为准。
2. 本地仅有自己新增的一个提交时用 `git rebase origin/main`，再普通 push。
3. 若完全无法走 git 协议，只能走 API 兜底：以远端 HEAD 的 tree 为 `base_tree`，只上传本次新增/修改的 blob，创建新 commit 时 `parents=[远端HEAD]`，再更新 `refs/heads/main`。不要基于本地旧 tree 直接建树，否则会丢失远端新提交。

## 推送后验收

```bash
# 本地
git status --short --branch        # 应无 ahead/behind，工作区干净
git log --oneline -5

# 远端 HEAD 与本地 HEAD 对比
curl -sS https://api.github.com/repos/<owner>/<repo>/commits/main \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["sha"])'
git rev-parse HEAD

# 关键文件按 Contents API 解码后与本地 cmp（避免 raw.githubusercontent.com 也被 DNS 影响）
curl -sS -H "Authorization: Bearer $TOKEN" \
  "https://api.github.com/repos/<owner>/<repo>/contents/<path>?ref=main" \
  | python3 -c 'import sys,json,base64; sys.stdout.buffer.write(base64.b64decode(json.load(sys.stdin)["content"]))' \
  | cmp - <local-file>
```

## API 兜底时保持本地/远端 SHA 一致

若第二次推送时 IP 又失效，可走 API。关键是**复刻本地已有 commit**，否则远端会生成新 SHA，本地还要额外对齐：

1. `git rev-parse <local>^{tree}` 取本地 tree；`git cat-file commit <local>` 取 author/committer/时间戳与 message。
2. 远端 `base_tree` 用远端 HEAD 的 tree；新增/修改文件只上传对应 blob。
3. 创建 tree 时应得到与本地完全相同的 tree SHA。
4. 创建 commit 时逐项填入相同 `message`、`author`、`committer`（含 ISO 8601 时间戳）、`parents=[远端HEAD]`，得到的 commit SHA 就等于本地 SHA。
5. `PATCH /git/refs/heads/main` 后本地无需 fetch，只需 `git update-ref refs/remotes/origin/main <sha>` 即可消除 ahead 状态。

GitHub API 偶发 `URLError` 时，对每个 POST/PATCH 做 5～6 次指数退避重试即可；blob 已创建可复用其 SHA，不必重复上传。

## 本轮结论

- 根因：DNS 把 `github.com` 解析到不可达 IP，`api.github.com` 正常。
- 第一次推送：临时 `/etc/hosts` 指向 `20.205.243.166`，fetch + rebase + push 成功，先把 800小说网文件源和两篇经验文档推上去。
- 第二次推送：同一 IP 再次失效，git push 仍报 `Empty reply from server`；改用 GitHub API 创建 blob/tree/commit 并更新 `main`，复刻出的 commit SHA 与本地 `f087ac4...` 完全一致。
- 结果：本地与远端 HEAD 一致，四个目标文件（800小说网文件源 + 三篇经验文档）已落到仓库 `.trae/skills/legado-book-source-tamer/` 对应目录。
