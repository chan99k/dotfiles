#!/usr/bin/env python3
"""내 Mac 의 도구와 앱 목록을 모아 "언제 마지막으로 썼는지"와 상태를 판정한다. (C9K-276)

사용: python3 -I env-inventory.py --note <vault 노트.md> --raw <원자료.json> [--days 90]

- 읽기 전용이다. 설치, 삭제, 해지를 하지 않는다
- 비밀값을 내보내지 않는다. 셸 기록과 Claude 대화 기록에서는 "알고 있는 실행 파일 이름"과
  skill, MCP 서버 이름만 세고, 인자와 본문은 버린다. 설정 파일은 이름 대조에만 쓴다
- 판정은 code 로 한다. 다음 달에 다시 돌려 raw JSON 이나 노트를 diff 하면 달라진 것이 보인다
"""
import argparse
import collections
import datetime as dt
import json
import os
import plistlib
import re
import subprocess
from pathlib import Path

HOME = Path.home()
WORK = HOME / "workspace"
DOT = Path(os.environ.get("DOTFILES", HOME / "workspace" / "infra" / "dotfiles"))
NOW = dt.datetime.now(dt.timezone.utc)
ENV = {**os.environ, "HOMEBREW_NO_AUTO_UPDATE": "1", "HOMEBREW_NO_INSTALL_CLEANUP": "1", "HOMEBREW_NO_ENV_HINTS": "1"}


def run(*cmd, timeout=120):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=ENV, stdin=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(type(e).__name__)
    return r.returncode, r.stdout


def lines(*cmd, **kw):
    code, out = run(*cmd, **kw)
    return [x for x in (out or "").splitlines() if x.strip()] if code == 0 else []


def day(ts):
    return ts.astimezone().strftime("%Y-%m-%d") if ts else "-"


def age(ts):
    return (NOW - ts).days if ts else None


def size_mb(path):
    code, out = run("du", "-skL" if Path(path).is_symlink() else "-sk", str(path))
    return round(int(out.split()[0]) / 1024) if code == 0 and out else None


# ---------------------------------------------------------------- 사용 신호
SPLIT = re.compile(r"\n|&&|\|\||;|\|")
PREFIX = re.compile(r"^(?:(?:sudo|time|env|nohup|exec|command|then|do)\s+|[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+")


HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?(?:\n\s*\1\b|\Z)", re.S)
QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", re.S)


def heads(command):
    # heredoc 본문과 따옴표 안의 글자는 명령이 아님 (검색 pattern 의 | 를 명령 구분으로 세지 않음)
    command = QUOTED.sub(" q ", HEREDOC.sub("\n", command))
    for part in SPLIT.split(command):
        words = PREFIX.sub("", part.strip()).split()
        if not words:
            continue
        head = words[0].rsplit("/", 1)[-1]
        yield head
        if head == "git" and len(words) > 1:
            # git filter-repo 처럼 하위 명령으로 부르는 도구
            yield f"git-{words[1]}"


def shell_history(known):
    last, undated, first = {}, collections.Counter(), None
    path = HOME / ".zsh_history"
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"^: (\d{10}):\d+;(.*)$", line)
            ts = dt.datetime.fromtimestamp(int(m.group(1)), dt.timezone.utc) if m else None
            if ts and (first is None or ts < first):
                first = ts
            for name in heads(m.group(2) if m else line):
                if name not in known:
                    continue
                if ts:
                    last[name] = max(ts, last.get(name, ts))
                else:
                    undated[name] += 1
    return last, undated, first


def transcripts(known):
    last, skills, mcp, first = {}, {}, {}, None
    for path in (HOME / ".claude" / "projects").rglob("*.jsonl"):
        with path.open(encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if '"tool_use"' not in line:
                    continue
                try:
                    record = json.loads(line)
                    ts = dt.datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00"))
                    content = record["message"]["content"]
                except (ValueError, KeyError, TypeError):
                    continue
                first = ts if first is None or ts < first else first
                for item in content if isinstance(content, list) else []:
                    if not isinstance(item, dict) or item.get("type") != "tool_use":
                        continue
                    name, data = item.get("name", ""), item.get("input") or {}
                    if name == "Bash":
                        for head in heads(str(data.get("command", ""))):
                            if head in known:
                                last[head] = max(ts, last.get(head, ts))
                    elif name == "Skill":
                        skill = str(data.get("skill", ""))[:80]
                        skills[skill] = max(ts, skills.get(skill, ts))
                    elif name.startswith("mcp__"):
                        server = name.split("__")[1]
                        mcp[server] = max(ts, mcp.get(server, ts))
    return last, skills, mcp, first


def dead_paths(data):
    argv = data.get("ProgramArguments") or [data.get("Program", "")]
    return [str(x).replace(str(HOME), "~") for x in argv if isinstance(x, str) and x.startswith("/") and not Path(x).exists()]


def config_text():
    """셸, 편집기, 창 관리자, 자동 실행 설정. Brewfile 은 모든 이름이 있으므로 넣지 않는다."""
    files = [HOME / n for n in (".zshrc", ".zprofile", ".zshenv", ".zsh.after", ".gitconfig", ".tmux.conf", ".vimrc", ".wezterm.lua", ".claude/settings.json")]
    for folder in (DOT / ".config", DOT / ".hammerspoon", HOME / "Library" / "LaunchAgents"):
        if folder.is_dir():
            files += [f for f in folder.rglob("*") if f.is_file() and f.stat().st_size < 200_000]
    files += [Path("/etc/pam.d") / n for n in ("sudo", "sudo_local")]
    chunks = {}
    for f in files:
        try:
            if f.suffix == ".plist":
                data = plistlib.loads(f.read_bytes())
                if dead_paths(data):
                    # 실행 파일이 없는 자동 실행 등록은 "쓰고 있다"는 근거가 아님
                    continue
                chunks[str(f)] = json.dumps(data, default=str)
            else:
                text = f.read_text(encoding="utf-8", errors="ignore")
                chunks[str(f)] = "\n".join(x for x in text.splitlines() if not x.lstrip().startswith(("#", "--", "//")))
        except (OSError, plistlib.InvalidFileException, ValueError):
            continue
    return chunks


def referenced(names, config):
    """이름이 처음 나오는 설정 파일. 없으면 None."""
    variants = {v for n in names if len(n) > 1 for v in (n, n.replace("-", "_"))}
    patterns = [re.compile(rf"(?<![\w-]){re.escape(n)}(?![\w-])") for n in variants]
    for path, text in config.items():
        if any(x.search(text) for x in patterns):
            return path.replace(str(HOME), "~")
    return None


# ---------------------------------------------------------------- 수집
def brew():
    code, out = run("brew", "info", "--json=v2", "--installed", timeout=300)
    data = json.loads(out) if code == 0 else {"formulae": [], "casks": []}
    prefix = Path("/opt/homebrew")
    formulae = []
    for f in data["formulae"]:
        inst = (f.get("installed") or [{}])[-1]
        keg = prefix / "Cellar" / f["name"] / inst.get("version", "")
        bins = sorted({b.name for sub in ("bin", "sbin") for b in (keg / sub).glob("*")}) if keg.exists() else []
        formulae.append({"name": f["name"], "requested": bool(inst.get("installed_on_request")), "bins": bins,
                         "deps": f.get("dependencies", []), "installed": inst.get("time"), "mb": size_mb(prefix / "Cellar" / f["name"])})
    casks = []
    for c in data["casks"]:
        apps, bins = [], []
        for art in c.get("artifacts", []):
            for x in art.get("app", []) if isinstance(art, dict) else []:
                if isinstance(x, str):
                    apps.append(Path(x).name)
            for x in art.get("binary", []) if isinstance(art, dict) else []:
                if isinstance(x, str):
                    bins.append(Path(x).name)
        casks.append({"name": c["token"], "apps": apps, "bins": bins, "installed": c.get("installed_time")})
    return formulae, casks


def applications(casks):
    by_app = {a: c["name"] for c in casks for a in c["apps"]}
    running = "\n".join(lines("ps", "-axo", "comm="))
    found = []
    for base in (Path("/Applications"), HOME / "Applications"):
        found += list(base.glob("*.app")) + list(base.glob("*/*.app"))
    rows = []
    for app in sorted(set(found)):
        try:
            info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
        except (OSError, plistlib.InvalidFileException, ValueError):
            info = {}
        bundle = str(info.get("CFBundleIdentifier", ""))
        values = {}
        for key in ("kMDItemLastUsedDate", "kMDItemDateAdded"):
            code, out = run("mdls", "-raw", "-name", key, str(app))
            try:
                values[key] = dt.datetime.strptime(out.strip(), "%Y-%m-%d %H:%M:%S %z") if code == 0 else None
            except ValueError:
                values[key] = None
        if app.name in by_app:
            origin = f"cask {by_app[app.name]}"
        elif (app / "Contents" / "_MASReceipt").exists():
            origin = "App Store"
        elif bundle.startswith("com.apple."):
            origin = "Apple"
        elif "Chrome Apps" in str(app) or bundle.startswith(("com.google.Chrome.app.", "company.thebrowser.dia.app.")):
            origin = "web app"
        else:
            origin = "직접 설치"
        rows.append({"name": app.stem, "path": str(app).replace(str(HOME), "~"), "origin": origin, "bundle": bundle,
                     "last": values["kMDItemLastUsedDate"], "added": values["kMDItemDateAdded"],
                     "running": f"/{app.name}/" in running, "mb": size_mb(app)})
    return rows


def language_globals():
    out = {}
    for node in sorted((HOME / ".nvm" / "versions" / "node").glob("v*")):
        base = node / "lib" / "node_modules"
        names = [p.name for p in base.glob("*") if not p.name.startswith(("@", "."))]
        names += [f"{p.parent.name}/{p.name}" for p in base.glob("@*/*")]
        out[f"npm -g (node {node.name})"] = sorted(n for n in names if n not in ("npm", "corepack"))
    for label, pattern in (("pnpm -g", "Library/pnpm/global/*/package.json"), ("bun -g", ".bun/install/global/package.json")):
        deps = set()
        for pkg in HOME.glob(pattern):
            try:
                deps |= set(json.loads(pkg.read_text()).get("dependencies", {}))
            except (OSError, ValueError):
                continue
        out[label] = sorted(deps)
    out["uv tool"] = [x.split()[0] for x in lines("uv", "tool", "list") if not x.startswith(("-", " "))]
    out["go bin"] = sorted(p.name for p in (HOME / "go" / "bin").glob("*"))
    return out


def pinned_versions():
    pins = collections.defaultdict(set)
    skip = {"node_modules", ".git", "build", ".gradle", ".next", "out", "dist", ".venv"}
    for folder, dirs, files in os.walk(WORK):
        dirs[:] = [d for d in dirs if d not in skip]
        for name in files:
            if not (name in (".nvmrc", "libs.versions.toml", "Dockerfile") or name.endswith(".gradle.kts")):
                continue
            path = Path(folder) / name
            text = path.read_text(encoding="utf-8", errors="ignore")
            project = "/".join(path.relative_to(WORK).parts[:2])
            for v in re.findall(r'(?:^jdk\s*=\s*"|JavaLanguageVersion\.of\(|jvmToolchain\(|temurin:)(\d+)', text, re.M):
                pins[f"JDK {v}"].add(project)
            if name == ".nvmrc":
                pins[f"node {text.strip()}"].add(project)
            for v in re.findall(r"^FROM node:(\d+)", text, re.M):
                pins[f"node {v}"].add(project)
    return {k: sorted(v) for k, v in sorted(pins.items())}


def claude_assets():
    home = HOME / ".claude"
    skills = sorted(p.name for p in (home / "skills").glob("*") if p.is_dir() and p.name != "synced" and not p.name.startswith((".", "_")))
    agents = sorted(p.stem for p in (home / "agents").rglob("*.md"))
    try:
        plugins = sorted(json.loads((home / "plugins" / "installed_plugins.json").read_text()).get("plugins", {}))
    except (OSError, ValueError):
        plugins = []

    def server_names(path, nested=False):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            return []
        names = set(data.get("mcpServers", {}))
        if nested:
            for project in data.get("projects", {}).values():
                names |= set(project.get("mcpServers", {}))
        return sorted(names)

    return {"skills": skills, "agents": agents, "plugins": plugins,
            "mcp_code": server_names(HOME / ".claude.json", True),
            "mcp_desktop": server_names(HOME / "Library/Application Support/Claude/claude_desktop_config.json")}


def vault_counts():
    root = WORK / "vault"
    counts = collections.Counter()
    for f in root.rglob("*.md"):
        parts = f.relative_to(root).parts
        if parts[0].startswith("."):
            continue
        counts["/".join(parts[:2]) if parts[0] == "raw" and len(parts) > 2 else parts[0] if len(parts) > 1 else "(root)"] += 1
    return dict(sorted(counts.items()))


def projects():
    rows, cur = [], None
    path = WORK / "status.yaml"
    for line in path.read_text().splitlines() if path.exists() else []:
        m = re.match(r"^  (\S.*):$", line)
        if m:
            cur = {"name": m.group(1)}
            rows.append(cur)
            continue
        m = re.match(r"^    (\w+): (.*)$", line)
        if m and cur is not None:
            cur[m.group(1)] = m.group(2)
    return rows


def brewfile_diff(formulae, casks):
    """brew bundle 은 신뢰하지 않은 tap 이 있으면 멈추므로 이름만 직접 대조한다."""
    text = (DOT / "Brewfile").read_text(encoding="utf-8", errors="ignore")
    listed = {kind: {m.rsplit("/", 1)[-1] for m in re.findall(rf'^{kind} "([^"]+)"', text, re.M)} for kind in ("brew", "cask")}
    have = {"brew": {f["name"] for f in formulae if f["requested"]}, "cask": {c["name"] for c in casks}}
    return {kind: {"설치됐는데 Brewfile 에 없음": sorted(have[kind] - listed[kind]),
                   "Brewfile 에 있는데 직접 설치 목록에 없음": sorted(listed[kind] - have[kind])} for kind in listed}


def launch_agents():
    loaded = {x.split("\t")[2]: x.split("\t")[1] for x in lines("launchctl", "list") if x.count("\t") == 2}
    rows = []
    for path in sorted((HOME / "Library" / "LaunchAgents").glob("*.plist")):
        try:
            data = plistlib.loads(path.read_bytes())
        except (OSError, plistlib.InvalidFileException, ValueError):
            continue
        missing = dead_paths(data)
        label = data.get("Label", path.stem)
        rows.append({"label": label, "missing": missing, "exit": loaded.get(label, "-")})
    return rows


def system_autostart():
    """모든 사용자용 자동 실행. 은행, 공공 보안 프로그램과 주변기기 helper 가 여기 있다."""
    rows = []
    for folder in (Path("/Library/LaunchAgents"), Path("/Library/LaunchDaemons")):
        for path in sorted(folder.glob("*.plist")):
            try:
                data = plistlib.loads(path.read_bytes())
            except (OSError, plistlib.InvalidFileException, ValueError):
                rows.append({"where": folder.name, "label": path.stem, "program": "(읽지 못함)", "missing": False})
                continue
            argv = data.get("ProgramArguments") or [data.get("Program", "")]
            rows.append({"where": folder.name, "label": data.get("Label", path.stem), "program": str(argv[0] if argv else ""), "missing": bool(dead_paths(data))})
    return rows


SECURITY_SUITE = re.compile(r"ahnlab|astx|delfino|wizvera|veraport|interezen|ipinside|raonsecure|nxkey|iniline|crossex|markany|touchen|kings", re.I)


def hook_mentions(name):
    """저장소의 git hook 설정에서 부르는 도구는 셸 기록에 안 남는다."""
    skip = {"node_modules", ".git", "build", ".gradle", ".next", "out", "dist", ".venv"}
    found = []
    for root in (DOT, WORK, HOME / ".config" / "git"):
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in skip]
            for f in files:
                if f in (".pre-commit-config.yaml", "lefthook.yml", "lefthook.yaml", "pre-commit", "pre-push"):
                    path = Path(folder) / f
                    if name in path.read_text(encoding="utf-8", errors="ignore"):
                        found.append(str(path).replace(str(HOME), "~"))
    return sorted(set(found))


def cloud_projects():
    """프로젝트 이름과 요금, 사용 API 여부만 낸다. 프로젝트 ID 는 결과에 넣지 않는다."""
    code, out = run("gcloud", "projects", "list", "--format=value(projectId,name)", timeout=60)
    if code != 0:
        return None
    rows = []
    for i, line in enumerate(x for x in out.splitlines() if x.strip()):
        pid, _, name = line.partition("\t")
        code, billing = run("gcloud", "billing", "projects", "describe", pid, "--format=value(billingEnabled)", timeout=60)
        billed = {"True": "연결됨", "False": "꺼짐"}.get(billing.strip(), "확인 못 함") if code == 0 else "확인 못 함"
        code, apis = run("gcloud", "services", "list", "--enabled", "--project", pid, "--format=value(config.name)", timeout=90)
        apis = [x.split(".")[0] for x in apis.split()] if code == 0 else None
        rows.append({"name": name.strip() or f"(이름 없음 {i + 1})", "billing": billed, "apis": apis})
    return rows


def node_versions(config, pins, days):
    base = HOME / ".nvm" / "versions" / "node"
    found = sorted(base.glob("v*"), key=lambda p: [int(x) for x in p.name[1:].split(".")])
    newest = {p.name[1:].split(".")[0]: p.name for p in found}
    texts = list(config.values())
    for extra in (HOME / ".claude.json", HOME / "Library/Application Support/Claude/claude_desktop_config.json"):
        if extra.exists():
            texts.append(extra.read_text(encoding="utf-8", errors="ignore"))
    current = (run("node", "-v")[1] or "").strip()
    rows = []
    for p in found:
        major = p.name[1:].split(".")[0]
        why = []
        if p.name == current:
            why.append("지금 shell 의 기본")
        if any(f"versions/node/{p.name}" in t for t in texts):
            why.append("설정 파일이 이 경로를 부름")
        if newest[major] == p.name:
            why.append(f"{major} 계열의 최신")
        rows.append({"name": p.name, "mb": size_mb(p), "keep": why})
    return rows


def others():
    pkgs = [p for p in lines("pkgutil", "--pkgs") if not p.startswith("com.apple.")]
    links = []
    for f in sorted(Path("/usr/local/bin").glob("*")):
        target = os.readlink(f) if f.is_symlink() else ""
        links.append({"name": f.name, "target": target.replace(str(HOME), "~"), "broken": f.is_symlink() and not f.exists()})
    code, out = run("brew", "autoremove", "--dry-run")
    autoremove = [x.strip() for x in (out or "").splitlines() if x.strip() and not x.startswith(("==>", "Would"))]
    docker_code, _ = run("docker", "info", timeout=15)
    gcloud = cloud_projects()
    return {"pkgs": pkgs, "usr_local_bin": links, "brew_autoremove": autoremove, "docker_running": docker_code == 0, "brew_services": lines("brew", "services", "list"),
            "gcloud_projects": gcloud, "wrangler": run("which", "wrangler")[0] == 0,
            "launch_agents": sorted(p.stem for p in (HOME / "Library" / "LaunchAgents").glob("*.plist"))}


# ---------------------------------------------------------------- 판정
def judge_formula(f, hist, undated, claude, config, used_by, days):
    seen = [t for n in f["bins"] for t in (hist.get(n), claude.get(n)) if t]
    last = max(seen) if seen else None
    if not f["requested"]:
        return "의존성" if used_by else "의존성(쓰는 곳 없음)", last
    if last and age(last) <= days:
        return "사용 중", last
    ref = referenced([f["name"], *f["bins"]], config)
    if ref or used_by:
        f["why"] = ref or f"의존: {', '.join(used_by[:3])}"
        return "간접 사용", last
    if last:
        return "안 씀 후보", last
    if not f["bins"]:
        return "알 수 없음", last
    installed = dt.datetime.fromtimestamp(f["installed"], dt.timezone.utc) if f["installed"] else None
    if installed and age(installed) <= days:
        return "최근 설치/갱신", last
    if any(undated.get(n) for n in f["bins"]):
        return "안 씀 후보(날짜 없는 옛 기록만)", last
    return "안 씀 후보", last


def judge_app(a, config, days):
    if a["origin"] in ("Apple",):
        return "Apple 기본"
    if a["running"]:
        return "상시 사용" if a["last"] else "상시 실행(사용 여부 모름)"
    if a["last"] and age(a["last"]) <= days:
        return "사용 중"
    ref = referenced([a["bundle"]], config) if a["bundle"] else None
    if ref:
        a["why"] = ref
        return "간접 사용"
    if a["last"]:
        return "안 씀 후보"
    if a["added"] and age(a["added"]) <= days:
        return "최근 설치/갱신"
    return "알 수 없음"


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in r) + " |" for r in rows]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--note", required=True)
    parser.add_argument("--raw", required=True)
    parser.add_argument("--days", type=int, default=90)
    args = parser.parse_args()
    days = args.days

    formulae, casks = brew()
    apps = applications(casks)
    langs = language_globals()
    known = {b for f in formulae for b in f["bins"]} | {b for c in casks for b in c["bins"]}
    known |= {n.rsplit("/", 1)[-1] for v in langs.values() for n in v}
    tex = ("pdflatex", "xelatex", "lualatex", "latexmk", "tectonic")
    known |= set(tex)
    hist, undated, hist_first = shell_history(known)
    claude, skill_use, mcp_use, claude_first = transcripts(known)
    config = config_text()
    other = others()

    used_by = collections.defaultdict(list)
    for f in formulae:
        for d in f["deps"]:
            used_by[d.rsplit("/", 1)[-1]].append(f["name"])
    for f in formulae:
        f["used_by"] = used_by.get(f["name"], [])
        f["status"], f["last"] = judge_formula(f, hist, undated, claude, config, f["used_by"], days)
    for a in apps:
        a["status"] = judge_app(a, config, days)
    for c in casks:
        if c["apps"]:
            continue
        seen = [t for n in c["bins"] for t in (hist.get(n), claude.get(n)) if t]
        c["last"] = max(seen) if seen else None
        c["status"] = ("사용 중" if c["last"] and age(c["last"]) <= days else "간접 사용" if referenced([c["name"], *c["bins"]], config)
                       else "안 씀 후보" if c["bins"] else "알 수 없음(실행 파일 없음)")
    assets, vault, repos, pins = claude_assets(), vault_counts(), projects(), pinned_versions()
    diff, agents, nodes = brewfile_diff(formulae, casks), launch_agents(), node_versions(config, pins, days)
    texlive = Path("/usr/local/texlive")
    tex_seen = [t for n in tex for t in (hist.get(n), claude.get(n)) if t]
    tex_info = {"mb": size_mb(texlive) if texlive.exists() else None, "last": max(tex_seen) if tex_seen else None}

    order = ["안 씀 후보", "안 씀 후보(날짜 없는 옛 기록만)", "알 수 없음", "상시 실행(사용 여부 모름)", "최근 설치/갱신", "간접 사용", "사용 중", "상시 사용"]
    rank = lambda s: order.index(s) if s in order else len(order)
    requested = sorted((f for f in formulae if f["requested"]), key=lambda f: (rank(f["status"]), -(f["mb"] or 0)))
    my_apps = sorted((a for a in apps if a["status"] != "Apple 기본"), key=lambda a: (rank(a["status"]), -(a["mb"] or 0)))

    candidates = []
    for f in requested:
        if f["status"].startswith("안 씀"):
            hooks = hook_mentions(f["name"])
            if hooks:
                f["status"], f["why"] = "간접 사용", ", ".join(hooks[:3])
                continue
            ask = f"`brew uninstall {f['name']}` 해도 되나"
            if f["name"] == "git-filter-repo":
                ask += ". 볼트 git 규칙이 이력의 회사명 제거에 이 도구가 필요하다고 적음"
            candidates.append(("brew formula", f["name"], f["mb"], day(f["last"]), f["status"], ask))
    system = system_autostart()
    suite = sorted(x["label"] for x in system if SECURITY_SUITE.search(x["label"] + " " + x["program"]))
    if suite:
        candidates.append(("은행, 공공 보안 프로그램", f"자동 실행 {len(suite)}건: {', '.join(suite)}", None, "-", "자동 실행 등록. 일부는 실행 중이고 일부는 파일이 없음. 사용일은 알 수 없음", "은행, 공공 사이트에 이 Mac 을 쓰나. 아니면 각 제거 프로그램으로 지워도 되나"))
    steam = HOME / "Library" / "Application Support" / "Steam"
    if steam.exists() and not any(a["name"] == "Steam" for a in apps):
        candidates.append(("남은 자료", "~/Library/Application Support/Steam", size_mb(steam), "-", "Steam 앱은 없고 자료와 자동 실행만 남음", "게임 저장 자료가 필요 없나"))
    for a in my_apps:
        if a["status"] == "안 씀 후보":
            how = f"`brew uninstall --cask {a['origin'].split()[1]}`" if a["origin"].startswith("cask") else "앱 삭제"
            candidates.append((f"앱 ({a['origin']})", a["name"], a["mb"], day(a["last"]), a["status"], f"{how} 해도 되나"))
    for c in casks:
        if not c["apps"] and c.get("status") == "안 씀 후보":
            candidates.append(("cask (앱 아님)", c["name"], None, day(c.get("last")), c["status"], f"`brew uninstall --cask {c['name']}` 해도 되나"))
    for x in agents:
        if x["missing"]:
            candidates.append(("LaunchAgent", x["label"], None, "-", f"실행 파일 없음, 마지막 종료코드 {x['exit']}", "자동 실행 등록을 해제해도 되나"))
    for x in other["usr_local_bin"]:
        if x["broken"]:
            candidates.append(("끊긴 link", f"/usr/local/bin/{x['name']}", None, "-", "대상 앱 없음", "link 를 지워도 되나"))
    spare = [x for x in nodes if not x["keep"]]
    if spare:
        candidates.append(("nvm node", f"{len(spare)}개: {', '.join(x['name'] for x in spare)}", sum(x["mb"] or 0 for x in spare), "-", "같은 계열의 새 버전이 있고 설정이 부르지 않음", "`nvm uninstall` 해도 되나"))
    if tex_info["mb"] and not (tex_info["last"] and age(tex_info["last"]) <= days):
        candidates.append(("TeX Live", "mactex (/usr/local/texlive)", tex_info["mb"], day(tex_info["last"]), "확인 필요: 기간 안의 컴파일 기록 없음", "career 의 .tex 이력서를 이 Mac 에서 더 컴파일하나"))
    candidates.sort(key=lambda r: -(r[2] or 0))

    old = lambda t: "-" if not t else f"{day(t)} ({age(t)}일)"
    skill_rows = []
    for s in assets["skills"]:
        hits = [t for k, t in skill_use.items() if k == s or k.endswith(":" + s)]
        skill_rows.append((s, day(max(hits)) if hits else "호출 기록 없음"))
    mcp_rows = []
    for source, names in (("Claude Code", assets["mcp_code"]), ("Claude Desktop", assets["mcp_desktop"])):
        for s in names:
            key = re.sub(r"[^A-Za-z0-9_-]", "_", s)
            hits = [t for k, t in mcp_use.items() if k == key or k.endswith("_" + key)]
            mcp_rows.append((source, s, day(max(hits)) if hits else "호출 기록 없음"))

    count = lambda rows: ", ".join(f"{k} {v}" for k, v in sorted(collections.Counter(r["status"] for r in rows).items(), key=lambda kv: rank(kv[0])))
    parts = [
        "---", "scope: personal", "disclosure: internal", f"created: {NOW.astimezone():%y%m%d}", "project: C9K-276", "---", "",
        f"# 디지털 환경 전수 조사 {NOW.astimezone():%Y-%m-%d} (도구, 앱, 정리 후보)", "",
        "## 판정 기준", "",
        f"- 기준 기간 {days}일. 안 씀 후보는 실행 중이 아니고, 기간 안의 사용 기록이 없고, 설정 파일의 참조와 의존 관계가 없는 것",
        f"- 셸 기록의 가장 이른 시각: {day(hist_first)}. 그 전의 일부 줄은 날짜가 없음. Claude 대화 기록의 가장 이른 시각: {day(claude_first)}",
        "- 앱의 마지막 사용일은 Spotlight 값. 값이 없으면 안 씀이 아니라 알 수 없음",
        "- 한계: cron 이나 다른 script 안에서만 부르는 도구, GUI 가 내부에서 쓰는 도구는 놓칠 수 있음. 삭제 전에 항목별로 확인", "",
        "## 정리 후보 (삭제하지 않았음. 항목마다 결정)", "",
        table(["종류", "이름", "MB", "마지막 사용", "판정", "결정할 것"], [(k, n, s or "-", l, st, q) for k, n, s, l, st, q in candidates]) if candidates else "후보 없음", "",
        "## brew formula (직접 설치한 것)", "", f"전체 {len(formulae)}개 가운데 직접 설치 {len(requested)}개. {count(requested)}", "",
        table(["이름", "MB", "마지막 사용", "판정", "간접 사용의 근거"], [(f["name"], f["mb"] or "-", old(f["last"]), f["status"], f.get("why", "")) for f in requested]), "",
        "### autoremove 와 Brewfile 대조", "",
        f"- `autoremove --dry-run`: {', '.join(other['brew_autoremove']) or '없음'}",
        table(["종류", "구분", "개수", "이름"], [(k, label, len(v), ", ".join(v) or "-") for k, d in diff.items() for label, v in d.items()]), "",
        "## 앱", "", f"{len(apps)}개 (Apple 기본 {len(apps) - len(my_apps)}개 제외 {len(my_apps)}개). {count(my_apps)}", "",
        table(["이름", "출처", "MB", "마지막 사용", "판정", "근거"], [(a["name"], a["origin"], a["mb"] or "-", old(a["last"]), a["status"], a.get("why", "")) for a in my_apps]), "",
        "### 30일에서 기준 기간 사이에 안 연 앱 (참고)", "",
        table(["이름", "MB", "마지막 사용"], [(a["name"], a["mb"] or "-", old(a["last"])) for a in my_apps if a["status"] == "사용 중" and age(a["last"]) >= 30]), "",
        "### 사용일 기록이 없는 앱 (직접 판단)", "",
        table(["이름", "출처", "MB", "추가 또는 갱신"], [(a["name"], a["origin"], a["mb"] or "-", day(a["added"])) for a in sorted(my_apps, key=lambda a: -(a["mb"] or 0)) if not a["last"] and not a["running"]]), "",
        "## 앱이 아닌 cask", "",
        table(["이름", "마지막 사용", "판정"], [(c["name"], old(c.get("last")), c["status"]) for c in casks if not c["apps"]]), "",
        "## 직접 설치의 흔적", "", f"- Apple 외 설치 package {len(other['pkgs'])}개: {', '.join(other['pkgs'])}", "",
        table(["/usr/local/bin", "가리키는 곳", "끊긴 link"], [(x["name"], x["target"] or "(파일)", "예" if x["broken"] else "") for x in other["usr_local_bin"]]), "",
        "## 자동 실행 (LaunchAgents)", "", table(["이름", "마지막 종료코드", "없는 파일"], [(x["label"], x["exit"], ", ".join(x["missing"])) for x in agents]), "",
        "## 시스템 자동 실행 (/Library)", "", table(["위치", "이름", "실행 파일 없음"], [(x["where"], x["label"], "예" if x["missing"] else "") for x in system]), "",
        "## nvm node 버전", "", table(["버전", "MB", "남길 이유"], [(x["name"], x["mb"], ", ".join(x["keep"]) or "없음") for x in nodes]), "",
        f"- TeX Live {tex_info['mb']} MB, 셸과 Claude 기록의 마지막 컴파일 명령 {day(tex_info['last'])}", "",
        "## 언어별 전역 설치", "",
        table(["관리자", "개수", "이름"], [(k, len(v), ", ".join(v) or "-") for k, v in langs.items()]), "",
        "## 저장소가 고정한 버전", "", table(["버전", "쓰는 곳"], [(k, ", ".join(v)) for k, v in pins.items()]), "",
        "## Claude", "", f"skill {len(assets['skills'])}개(내 폴더), agent {len(assets['agents'])}개, plugin {len(assets['plugins'])}개: {', '.join(assets['plugins'])}", "",
        table(["MCP 설정 위치", "서버", "마지막 호출"], mcp_rows), "",
        table(["skill", "마지막 호출(대화 기록 기준, 직접 입력한 / 명령은 빠짐)"], skill_rows), "",
        "## 프로젝트 (status.yaml)", "",
        table(["이름", "intent", "마지막 commit", "쉰 날", "미커밋"], [(r["name"], r.get("intent", "-"), r.get("last_commit", "-"), r.get("idle_days", "-"), r.get("dirty_files", "-")) for r in repos]), "",
        "## 볼트 노트 수", "", table(["폴더", "md 개수"], vault.items()), "", "- 구볼트 경로(`~/workspace/chan99k's vault`)는 없음" if not (WORK / "chan99k's vault").exists() else "- 구볼트 있음", "",
        "## 클라우드, 그 밖", "",
        *(["- gcloud 조회 실패(로그인 필요 가능)"] if other["gcloud_projects"] is None else [table(["gcloud 프로젝트", "요금 계정", "켜진 API 수", "일부"], [(g["name"], g["billing"], "확인 못 함" if g["apis"] is None else len(g["apis"]), ", ".join((g["apis"] or [])[:8])) for g in other["gcloud_projects"]]), ""]),
        f"- wrangler: {'있음' if other['wrangler'] else '설치돼 있지 않아 조회하지 않음'}",
        f"- Docker daemon: {'실행 중' if other['docker_running'] else '꺼져 있어 image 조회를 건너뜀'}",
        "- 커넥터(Jira, Confluence, Notion, Linear)와 키체인은 이번 script 의 범위 밖", "",
        "## 다시 돌리기", "", "```", "python3 -I ~/.local/bin/env-inventory.py --note <새 노트.md> --raw <원자료.json>", "```", "",
    ]
    text = "\n".join(parts).replace(str(HOME), "~")
    text = re.sub(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}", "<email>", text)
    Path(args.note).write_text(text, encoding="utf-8")
    raw = {"system_autostart": system, "launch_agents": agents, "node_versions": nodes, "brewfile_diff": diff, "formulae": formulae, "casks": casks, "apps": apps, "languages": langs, "pins": pins, "claude": assets, "other": other, "vault": vault, "projects": repos}
    Path(args.raw).write_text(json.dumps(raw, ensure_ascii=False, indent=1, default=str).replace(str(HOME), "~"), encoding="utf-8")
    print(f"formula {len(formulae)} (직접 {len(requested)}) | {count(requested)}")
    print(f"앱 {len(apps)} (Apple 제외 {len(my_apps)}) | {count(my_apps)}")
    print(f"후보 {len(candidates)}개, 합 {sum(c[2] or 0 for c in candidates)} MB")
    for c in candidates:
        print(f"  {c[0]} | {c[1]} | {c[2]} MB | {c[3]}")
    print("brew autoremove:", other["brew_autoremove"][:20], "| gcloud:", "실패" if other["gcloud_projects"] is None else len(other["gcloud_projects"]), "| docker:", other["docker_running"])
    print("끊긴 link:", [x["name"] for x in other["usr_local_bin"] if x["broken"]])


if __name__ == "__main__":
    main()
