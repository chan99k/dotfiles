#!/usr/bin/env python3
"""PR 의 추가된 줄을 확률 분류 API(Decisions)로 점검하는 게이트.

흐름: diff 추출 -> 정규식 검사(결정적) -> 어댑터 호출(google | openai) -> 임계값 판정.
정규식에 걸리면 모델로 보내지 않고 실패한다(비밀값이 외부로 나가는 것을 막기 위함).
모델 판정은 시범 기간에 경고만 하고 종료 코드는 0 이다.
표준 라이브러리만 쓴다.
"""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import checklist

HERE = Path(__file__).resolve().parent
MAX_CHARS = 60000
EXCLUDES = [":(exclude)*.lock", ":(exclude)package-lock.json", ":(exclude).secrets.baseline"]

# 이름만 출력하고 매칭된 값은 출력하지 않는다. 소스 자체가 매칭되지 않도록 조각으로 이어 붙인다.
PREFILTER = {
    "aws-access-key": re.compile("AK" + r"IA[0-9A-Z]{16}"),
    "github-token": re.compile("gh" + r"[pousr]_[A-Za-z0-9]{36,}"),
    "slack-token": re.compile("xo" + r"x[abprs]-[A-Za-z0-9-]{10,}"),
    "google-api-key": re.compile("AI" + r"za[0-9A-Za-z_-]{35}"),
    "openai-key": re.compile("s" + r"k-[A-Za-z0-9_-]{32,}"),
    "private-key-block": re.compile("-----BEGIN [A-Z ]*PRIVATE" + " KEY-----"),
    "personal-tracker-id": re.compile(r"\b99" + r"K-\d+\b"),
}


def added_lines(base, head):
    """base...head 에서 추가된 줄만 '### 경로' 머리말과 함께 돌려준다."""
    out = subprocess.run(
        ["git", "diff", "--unified=0", "--no-color", f"{base}...{head}", "--", ".", *EXCLUDES],
        check=True, capture_output=True, text=True,
    ).stdout
    return parse_diff(out)


def parse_diff(diff_text):
    chunks, current = [], None
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
            chunks.append(f"### {current}")
        elif line.startswith("+") and not line.startswith("+++"):
            if current is not None:
                chunks.append(line[1:])
    return "\n".join(chunks)


def changed_files(base, head):
    out = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...{head}"],
        check=True, capture_output=True, text=True,
    ).stdout
    return [f for f in out.splitlines() if f]


def load_checklist_config():
    """저장소가 체크리스트 연결 설정을 갖고 있을 때만 돌려준다."""
    path = Path(".github/decision-gate/checklist.json")
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def prefilter(text):
    """(파일, 패턴 이름) 목록. 값은 담지 않는다."""
    hits, current = [], "?"
    for line in text.splitlines():
        if line.startswith("### "):
            current = line[4:]
            continue
        for name, rx in PREFILTER.items():
            if rx.search(line):
                hits.append((current, name))
    return sorted(set(hits))


def load_questions():
    cfg = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    return cfg["preamble"], cfg["questions"]


def post_json(url, headers, body):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers}, method="POST",
    )
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            # 응답 본문은 입력을 되돌려 줄 수 있어 출력하지 않는다
            if attempt == 0 and (e.code == 429 or e.code >= 500):
                continue
            raise RuntimeError(f"HTTP {e.code}") from None
        except (urllib.error.URLError, TimeoutError):
            if attempt == 0:
                continue
            raise RuntimeError("network error") from None


def parse_google(resp, names):
    answers = resp.get("answers", {})
    return {n: answers.get(n, {}).get("noul") for n in names}


def parse_openai(resp, names):
    result = {n: None for n in names}
    for a in resp.get("answers", []):
        if a.get("type") == "predicate" and a.get("name") in result:
            result[a["name"]] = a.get("probability")  # refusal 이면 None 으로 남는다
    return result


def call_google(key, text, questions):
    body = {
        "model": "gemini-decision-1",
        "input": text,
        "questions": {n: {"type": "noul", "instructions": q} for n, q in questions.items()},
    }
    resp = post_json("https://generativelanguage.googleapis.com/v1beta/decisions",
                     {"x-goog-api-key": key}, body)
    return parse_google(resp, questions)


def call_openai(key, text, questions):
    body = {
        "model": "gpt-6-luna",
        "input": text,
        "questions": [{"type": "predicate", "name": n, "instructions": q} for n, q in questions.items()],
    }
    resp = post_json("https://api.openai.com/v1/decisions",
                     {"Authorization": f"Bearer {key}"}, body)
    return parse_openai(resp, questions)


ADAPTERS = {
    "google": ("GEMINI_API_KEY", call_google),
    "openai": ("OPENAI_API_KEY", call_openai),
}


def judge(p, warn=0.7, review=0.3):
    if p is None:
        return "unknown"
    if p >= warn:
        return "warn"
    if p >= review:
        return "review"
    return "ok"


def write_summary(lines):
    text = "\n".join(lines) + "\n"
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
    print(text)


def run_checklist(cfg, probs, files):
    """PR 본문 체크리스트를 판정하고, 확신 높은 항목만 체크한다. 요약에 붙일 줄을 돌려준다."""
    body = os.environ.get("PR_BODY", "")
    repo, number = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("PR_NUMBER", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    results = checklist.evaluate(body, cfg["rules"], probs, files, True, cfg.get("max_p", 0.2))
    if not results:
        return ["", "### 체크리스트", "설정에 연결된 항목이 PR 본문에 없다"]
    to_check = [r[4] for r in results if r[2] == "check"]
    wrote = False
    notes = []
    if token and repo and number:
        try:
            if to_check:
                checklist.update_body(repo, number, token, checklist.apply_checks(body, to_check))
                wrote = True
            checklist.upsert_comment(repo, number, token, checklist.render_comment(results, wrote))
        except RuntimeError as e:
            notes.append(f"PR 갱신 실패({e}). 결과는 이 요약에만 남는다")
    else:
        notes.append("토큰이나 PR 정보가 없어 PR 은 바꾸지 않았다")
    rows = ["", "### 체크리스트", "", "| 항목 | 판정 | 근거 |", "|---|---|---|"]
    rows += [f"| {t[:50]} | {v} | {why} |" for t, _, v, why, _ in results]
    return rows + notes


def main():
    base, head = os.environ["BASE_SHA"], os.environ["HEAD_SHA"]
    provider = os.environ.get("DECISION_PROVIDER", "google")
    if provider not in ADAPTERS:
        print(f"알 수 없는 provider: {provider}", file=sys.stderr)
        return 2
    key_env, call = ADAPTERS[provider]
    warn = float(os.environ.get("DECISION_WARN", "0.7"))
    review = float(os.environ.get("DECISION_REVIEW", "0.3"))

    text = added_lines(base, head)
    if not text.strip():
        write_summary(["## decision-gate", "추가된 줄이 없어 건너뜀"])
        return 0

    hits = prefilter(text)
    if hits:
        rows = ["## decision-gate: 정규식 검사 실패", "모델로 보내지 않았다. 값은 출력하지 않는다.", "",
                "| 파일 | 패턴 |", "|---|---|"] + [f"| {f} | {n} |" for f, n in hits]
        write_summary(rows)
        for f, n in hits:
            print(f"::error file={f}::decision-gate 정규식 검사: {n}")
        return 1

    key = os.environ.get(key_env, "")
    if not key:
        write_summary(["## decision-gate", f"{key_env} 가 없어 모델 점검을 건너뜀 (포크 PR 이거나 시크릿 미등록)"])
        return 0

    preamble, questions = load_questions()
    base_names = list(questions)
    files = changed_files(base, head)
    cfg = load_checklist_config() if os.environ.get("PR_BODY") is not None else None
    if cfg:
        questions = {**questions, **cfg.get("questions", {})}
    payload = preamble + "\n\n변경된 파일: " + ", ".join(files) + "\n\n" + text[:MAX_CHARS]
    truncated = len(text) > MAX_CHARS
    try:
        probs = call(key, payload, questions)
    except RuntimeError as e:
        write_summary(["## decision-gate", f"호출 실패({e}). 결과를 알 수 없음: 통과로 보지 않는다."])
        print("::warning::decision-gate 호출 실패, 사람이 확인 필요")
        return 0

    rows = [f"## decision-gate ({provider})", "", "| 질문 | p(yes) | 판정 |", "|---|---|---|"]
    flagged = False
    for name in questions:
        p = probs.get(name)
        verdict = judge(p, warn, review)
        if name in base_names:
            flagged = flagged or verdict in ("warn", "review", "unknown")
        rows.append(f"| {name} | {'-' if p is None else f'{p:.2f}'} | {verdict} |")
    if truncated:
        rows += ["", f"입력이 {MAX_CHARS}자를 넘어 앞부분만 점검했다."]
    if cfg:
        rows += run_checklist(cfg, probs, files)
    write_summary(rows)
    if flagged:
        print("::warning::decision-gate 경고 또는 확인 필요 항목이 있다 (시범 기간이라 실패 처리하지 않음)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
