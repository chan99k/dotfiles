"""PR 본문 체크리스트를 모델 판정으로 자동 체크하는 부분.

저장소마다 체크리스트가 다르므로 항목 문구는 PR 템플릿이, 항목과 질문의 연결은
저장소의 .github/decision-gate/checklist.json 이 가진다. 설정에 연결되지 않은 항목은 건드리지 않는다.
자동 체크는 `- [ ]` 를 `- [x]` 로 바꾸는 방향만 한다. 이미 체크된 것을 풀지 않는다.
"""
import fnmatch
import json
import re
import urllib.error
import urllib.request

ITEM_RE = re.compile(r"^(\s*[-*]\s+)\[( |x|X)\](\s+.*)$")
MARKER = "<!-- decision-gate -->"


def parse_items(body):
    """[(줄 번호, 체크됨, 항목 문구)]"""
    items = []
    for i, line in enumerate((body or "").split("\n")):
        m = ITEM_RE.match(line)
        if m:
            items.append((i, m.group(2) != " ", m.group(3).strip()))
    return items


def find_rule(text, rules):
    for rule in rules:
        if rule["match"] in text:
            return rule
    return None


def changed_matches(changed_files, patterns):
    return any(fnmatch.fnmatch(f, p) for f in changed_files for p in patterns)


def decide(rule, probs, changed_files, prefilter_clean, max_p=0.2):
    """(판정, 이유). 판정은 check | leave | unknown."""
    names = rule["questions"]
    values = [probs.get(n) for n in names]
    if any(v is None for v in values):
        return "unknown", "모델 응답이 없거나 거부됨"
    low = all(v < max_p for v in values)
    shown = ", ".join(f"{n}={v:.2f}" for n, v in zip(names, values))
    if rule.get("requires_clean_prefilter") and not prefilter_clean:
        return "leave", "정규식 검사에 걸림"
    if low:
        return "check", f"확신 있게 문제 없음 ({shown})"
    files = rule.get("or_files_changed")
    if files and changed_matches(changed_files, files):
        return "check", f"필요한 파일이 함께 바뀜 ({', '.join(files)}) ({shown})"
    return "leave", f"사람이 확인 필요 ({shown})"


def apply_checks(body, line_numbers):
    lines = body.split("\n")
    for i in line_numbers:
        m = ITEM_RE.match(lines[i])
        if m and m.group(2) == " ":
            lines[i] = f"{m.group(1)}[x]{m.group(3)}"
    return "\n".join(lines)


def evaluate(body, rules, probs, changed_files, prefilter_clean, max_p=0.2):
    """[(항목 문구, 이미 체크됨, 판정, 이유, 줄 번호)] 설정에 연결된 항목만."""
    out = []
    for i, checked, text in parse_items(body):
        rule = find_rule(text, rules)
        if rule is None:
            continue
        verdict, reason = decide(rule, probs, changed_files, prefilter_clean, max_p)
        if checked:
            # 이미 체크된 항목은 풀지 않는다. 지금 모델 판정만 참고로 남긴다
            out.append((text, True, "already", f"이미 체크됨, 건드리지 않음. 현재 판정: {reason}", i))
            continue
        out.append((text, False, verdict, reason, i))
    return out


def render_comment(results, wrote_body):
    icon = {"check": "자동 체크", "leave": "확인 필요", "unknown": "알 수 없음", "already": "체크됨"}
    rows = [MARKER, "### decision-gate 체크리스트 점검", "",
            "| 항목 | 판정 | 근거 |", "|---|---|---|"]
    for text, _, verdict, reason, _ in results:
        short = text if len(text) <= 60 else text[:57] + "..."
        rows.append(f"| {short} | {icon[verdict]} | {reason} |")
    wanted = any(r[2] == "check" for r in results)
    if wanted and not wrote_body:
        rows += ["", "자동 체크할 항목이 있었지만 본문을 바꾸지 못했다(권한 없음)."]
    rows += ["", "자동 체크는 모델 판정이다. 확인 필요와 알 수 없음 항목은 직접 확인한다."]
    return "\n".join(rows)


def gh_request(method, url, token, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"GitHub HTTP {e.code}") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("GitHub network error") from None


def upsert_comment(repo, number, token, text):
    base = f"https://api.github.com/repos/{repo}/issues"
    for c in gh_request("GET", f"{base}/{number}/comments?per_page=100", token):
        if MARKER in (c.get("body") or "") and c.get("user", {}).get("type") == "Bot":
            gh_request("PATCH", f"{base}/comments/{c['id']}", token, {"body": text})
            return
    gh_request("POST", f"{base}/{number}/comments", token, {"body": text})


def update_body(repo, number, token, new_body):
    gh_request("PATCH", f"https://api.github.com/repos/{repo}/pulls/{number}", token, {"body": new_body})
