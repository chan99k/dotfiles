#!/usr/bin/env python3
"""단축키 겹침 검사. 설정을 읽기만 한다.

실행: python3 -I ~/dotfiles/.local/bin/keys-check.py [--registry 경로]

계층이 다를 때만 겹침이다. 앱끼리 같은 key 를 쓰는 것은 앞의 앱만 받으므로 보고하지 않는다.
  macOS, 전역  >  앞의 앱(IntelliJ, Dia, ego lite, Ghostty)
  터미널 안    Ghostty  >  herdr  >  Claude Code, zsh

종료 코드: 0 확정 겹침 없음, 1 확정 겹침 있음, 2 읽지 못한 설정 있음(확인 불가).
"""

import argparse
import glob
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tomllib
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date
from pathlib import Path

HOME = Path.home()
DEFAULT_REGISTRY = Path(__file__).resolve().parents[2] / ".config" / "keymap" / "registry.toml"
HYPER = {"ctrl", "opt", "shift", "cmd"}
MOD_ORDER = ("fn", "ctrl", "opt", "shift", "cmd")
MODS = {
    "ctrl": "ctrl", "control": "ctrl",
    "opt": "opt", "option": "opt", "alt": "opt",
    "shift": "shift",
    "cmd": "cmd", "command": "cmd", "super": "cmd",
    "fn": "fn",
}
KEYS = {
    "arrow_left": "left", "arrow_right": "right", "arrow_up": "up", "arrow_down": "down",
    "open_bracket": "[", "close_bracket": "]", "bracketleft": "[", "bracketright": "]",
    "grave_accent": "`", "back_quote": "`", "backtick": "`",
    "comma": ",", "period": ".", "slash": "/", "minus": "-", "equals": "=", "equal": "=",
    "semicolon": ";", "quote": "'", "apostrophe": "'", "back_slash": "\\", "backslash": "\\",
    "enter": "return", "escape": "esc", "back_space": "backspace",
    "pageup": "page_up", "pagedown": "page_down", "spacebar": "space",
    **{f"digit_{n}": str(n) for n in range(10)},
}


@dataclass(frozen=True)
class Binding:
    combo: str
    owner: str
    action: str
    kind: str  # system, global, app, term
    maybe: str = ""  # 특정 상황에서만 key 를 잡으면 그 조건


def canon(mods, key):
    key = key.strip().lower()
    key = KEYS.get(key, key)
    found = {MODS[m] for m in mods}
    return "+".join([m for m in MOD_ORDER if m in found] + [key])


def parse_plus(text, meta="cmd"):
    """'ctrl+shift+[' 형태. meta 의 뜻은 앱마다 달라 호출자가 정한다."""
    text = text.strip()
    parts = text[:-1].split("+") if text.endswith("+") else text.split("+")
    parts = [p for p in parts if p != ""]
    if text.endswith("+"):
        parts.append("+")
    mods, key = parts[:-1], parts[-1]
    mods = [meta if m.lower() == "meta" else m.lower() for m in mods]
    if any(m not in MODS for m in mods):
        raise ValueError(text)
    return canon(mods, key)


def has_real_modifier(combo):
    """글자 입력과 구분되는 조합만 겹침 대상으로 삼는다 (shift 단독 제외)."""
    return bool(set(combo.split("+")[:-1]) & {"ctrl", "opt", "cmd"})


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, check=True, timeout=60).stdout


# --- macOS -----------------------------------------------------------------

KEYCODES = {
    0: "a", 1: "s", 2: "d", 3: "f", 4: "h", 5: "g", 6: "z", 7: "x", 8: "c", 9: "v", 11: "b",
    12: "q", 13: "w", 14: "e", 15: "r", 16: "y", 17: "t", 18: "1", 19: "2", 20: "3", 21: "4",
    22: "6", 23: "5", 24: "=", 25: "9", 26: "7", 27: "-", 28: "8", 29: "0", 30: "]", 31: "o",
    32: "u", 33: "[", 34: "i", 35: "p", 36: "return", 37: "l", 38: "j", 39: "'", 40: "k",
    41: ";", 42: "\\", 43: ",", 44: "/", 45: "n", 46: "m", 47: ".", 48: "tab", 49: "space",
    50: "`", 51: "backspace", 53: "esc", 96: "f5", 97: "f6", 98: "f7", 99: "f3", 100: "f8",
    101: "f9", 103: "f11", 109: "f10", 111: "f12", 118: "f4", 120: "f2", 122: "f1",
    123: "left", 124: "right", 125: "down", 126: "up",
    64: "f17", 79: "f18", 80: "f19", 90: "f20", 105: "f13", 106: "f16", 107: "f14", 113: "f15",
    115: "home", 116: "page_up", 117: "delete", 119: "end", 121: "page_down",
}
# 화살표, function key 는 macOS 가 저장할 때 fn 표시를 저절로 붙인다
AUTO_FN = {"left", "right", "up", "down", "home", "end", "page_up", "page_down", "delete",
           *(f"f{n}" for n in range(1, 21))}
MAC_RESOURCES = Path("/System/Library/ExtensionKit/Extensions/KeyboardSettings.appex/Contents/Resources")
MAC_FLAGS = ((0x800000, "fn"), (0x40000, "ctrl"), (0x80000, "opt"), (0x20000, "shift"), (0x100000, "cmd"))


def mac_combo(code, flags, keep_fn):
    if code not in KEYCODES:
        return ""
    key = KEYCODES[code]
    mods = [name for bit, name in MAC_FLAGS if flags & bit]
    if not keep_fn and key in AUTO_FN:
        mods = [m for m in mods if m != "fn"]
    return canon(mods, key)


def macos_entries():
    """시스템 설정의 단축키 항목 전부. macOS 기본 표에 사용자가 바꾼 값을 덮어쓴다."""
    table = plistlib.loads((MAC_RESOURCES / "en.lproj/DefaultShortcutsTable.xml").read_bytes())
    korean = plistlib.loads((MAC_RESOURCES / "DefaultShortcutsTable.loctable").read_bytes()).get("ko", {})
    saved = plistlib.loads(run("/usr/bin/defaults", "export", "com.apple.symbolichotkeys", "-")) \
        .get("AppleSymbolicHotKeys", {})

    def label(node):
        name = node.get("name", "").replace("DO_NOT_LOCALIZE: ", "")
        return korean.get(name, name)

    def walk(node):
        for child in node.get("elements", []):
            if "elements" in child:
                yield from walk(child)
            else:
                yield child

    for category in table:
        for item in walk(category):
            if "sybmolichotkey" not in item:
                continue
            variants = [(item["sybmolichotkey"], label(item), 0)]
            if "slow_sybmolichotkey" in item:  # shift 를 함께 누르면 느리게 움직이는 짝
                variants.append((item["slow_sybmolichotkey"], f"{label(item)} (느리게)", 0x20000))
            for ident, name, extra in variants:
                code, flags = item.get("key", 65535), item.get("modifier", 0)
                combo = mac_combo(code, flags | extra, keep_fn=True)
                enabled = bool(item.get("enabled", True))
                main = saved.get(str(item["sybmolichotkey"]))
                if extra and main is not None:  # 짝은 따로 저장된 값이 없으면 본 항목을 따른다
                    enabled = bool(main.get("enabled"))
                entry = saved.get(str(ident))
                if entry is not None:
                    enabled = bool(entry.get("enabled"))
                    params = (entry.get("value") or {}).get("parameters")
                    if params:
                        combo = mac_combo(params[1], params[2], keep_fn=bool(flags & 0x800000))
                yield {"category": label(category), "id": ident, "name": name, "combo": combo,
                       "enabled": enabled, "saved": entry is not None}


def read_macos(notes):
    for entry in macos_entries():
        if entry["enabled"] and entry["combo"]:
            yield Binding(entry["combo"], "macOS", entry["name"], "system")
    notes.append("macOS: 시스템 설정 항목은 읽음. 서비스, 앱 단축키는 --macos-table 에서 봄")


def service_combo(key):
    """서비스 key 표기. 앞의 @ cmd, ^ ctrl, ~ option, $ shift. cmd 는 항상 붙고 대문자는 shift."""
    prefix = key[:-1]
    mods = ["cmd"] + [name for mark, name in (("^", "ctrl"), ("~", "opt"), ("$", "shift")) if mark in prefix]
    if key[-1].isupper():
        mods.append("shift")
    return canon(mods, key[-1])


def macos_services():
    """앱이 기본 key 를 정해 둔 서비스 메뉴."""
    roots = ("/Applications", "/System/Applications", str(HOME / "Applications"), "/System/Library/Services",
             str(HOME / "Library/Services"))
    for root in roots:
        for pattern in ("*.app", "*.service", "*.workflow", "*/*.app"):
            for bundle in sorted(Path(root).glob(pattern)):
                info = bundle / "Contents/Info.plist"
                if not info.exists():
                    continue
                try:
                    services = plistlib.loads(info.read_bytes()).get("NSServices", [])
                except Exception:
                    continue
                for service in services:
                    key = (service.get("NSKeyEquivalent") or {}).get("default")
                    if key:
                        title = (service.get("NSMenuItem") or {}).get("default", "?")
                        yield bundle.stem, title, service_combo(key)


def write_macos_table(path):
    today = date.today().strftime("%y%m%d")
    parts = ["---", "scope: personal", "disclosure: internal", f"created: {today}", "---", "",
             "# macOS 시스템 단축키 전수 조사", "",
             f"`keys-check.py --macos-table` 이 {today} 에 읽어 만든 표다. 손으로 고치지 않고 다시 만든다.",
             "`바꿈` 은 사용자 설정 파일에 저장된 항목, `기본` 은 macOS 기본 표 값이다."]
    entries = list(macos_entries())
    for category in dict.fromkeys(e["category"] for e in entries):
        rows = [e for e in entries if e["category"] == category]
        active = sum(1 for e in rows if e["enabled"] and e["combo"])
        parts += ["", f"## {category} (항목 {len(rows)}, key 가 있고 켜진 것 {active})", "",
                  "| 항목 | key | 상태 | 출처 |", "|---|---|---|---|"]
        for e in rows:
            key = f"`{e['combo'].replace('`', 'backtick')}`" if e["combo"] else "-"
            state = "key 없음" if not e["combo"] else ("켜짐" if e["enabled"] else "꺼짐")
            parts.append(f"| {e['name'].replace('|', '/')} | {key} | {state} | {'바꿈' if e['saved'] else '기본'} |")
    services = list(macos_services())
    parts += ["", f"## 서비스: 앱이 기본 key 를 정해 둔 것 ({len(services)})", "",
              "| 앱 | 서비스 | key |", "|---|---|---|"]
    parts += [f"| {app} | {title.replace('|', '/')} | `{combo}` |" for app, title, combo in services]
    override = plistlib.loads(run("/usr/bin/defaults", "export", "pbs", "-")).get("NSServicesStatus", {})
    custom = [f"- {name}: {value['key_equivalent']}" for name, value in override.items()
              if value.get("key_equivalent")]
    parts += ["", "사용자가 바꾼 서비스 key:", ""] + (custom or ["- 없음"])
    user_keys = []
    domains = ["-g"] + run("/usr/bin/defaults", "domains").decode().strip().split(", ")
    for domain in domains:
        found = subprocess.run(["/usr/bin/defaults", "read", domain, "NSUserKeyEquivalents"],
                               capture_output=True, text=True, timeout=30)
        if found.returncode == 0:
            user_keys.append(f"- {domain}: {' '.join(found.stdout.split())}")
    function_state = subprocess.run(["/usr/bin/defaults", "read", "-g", "com.apple.keyboard.fnState"],
                                    capture_output=True, text=True, timeout=30).stdout.strip()
    modifiers = run("/usr/bin/defaults", "-currentHost", "read", "-g").decode(errors="replace")
    parts += ["", "## 앱 단축키 (사용자가 앱 menu 에 더한 key)", ""] + (user_keys or ["- 없음"])
    parts += ["", "## 기능 키, 보조 키", "",
              f"- F1 부터 F12 를 표준 function key 로 쓰기: {'켬' if function_state == '1' else '끔(기본)'}",
              f"- 시스템 설정의 보조 키(Caps Lock 등) 변경: {'있음' if 'modifiermapping' in modifiers else '없음'}",
              "- Raycast 의 Hyper Key 는 이 설정에 나타나지 않는다", ""]
    path.write_text("\n".join(parts), encoding="utf-8")
    return len(entries), sum(1 for e in entries if e["enabled"] and e["combo"]), len(services)


# --- Ghostty ---------------------------------------------------------------

GHOSTTY_LINE = re.compile(
    r"^keybind = (?P<flags>(?:(?:global|all|unconsumed|performable):)*)"
    r"(?P<key>.+?)=(?P<action>[a-z_]+(?::.*)?)$")
GHOSTTY_SITUATIONAL = {
    "adjust_selection": "글자를 선택한 상태에서",
    "end_search": "검색 중에", "navigate_search": "검색 중에",
}


def parse_ghostty(output):
    for line in output.splitlines():
        found = GHOSTTY_LINE.match(line)
        if not found:
            continue
        flags, action = found["flags"], found["action"]
        if "unconsumed:" in flags:
            continue
        combo = parse_plus(found["key"].split(">")[0])
        kind = "global" if "global:" in flags else "app"
        maybe = GHOSTTY_SITUATIONAL.get(action.split(":")[0], "")
        if "performable:" in flags:
            maybe = maybe or "동작할 수 있을 때만"
        yield Binding(combo, "Ghostty", action.split(":")[0], kind, maybe)


def read_ghostty(notes):
    binary = "/Applications/Ghostty.app/Contents/MacOS/ghostty"
    yield from parse_ghostty(run(binary, "+list-keybinds").decode())
    config = run(binary, "+show-config").decode()
    if not re.search(r"^macos-option-as-alt = (true|left|right)", config, re.M):
        notes.append("조건부: Ghostty 에 macos-option-as-alt 지정이 없음. 문서상 기본값이 true 인 "
                     "배열은 U.S. 두 가지뿐이라 Claude Code 의 option 조합이 전달되지 않을 수 있음"
                     "(Claude Code 에서 opt+p 로 확인)")
    if shutil.which("nvim", path="/opt/homebrew/bin:/usr/local/bin:/usr/bin"):
        notes.append("Neovim: 설치돼 있으나 keymap 은 검사하지 않음 (herdr prefix 안쪽 계층)")


# --- herdr -----------------------------------------------------------------

def read_herdr(notes):
    text = run("/opt/homebrew/bin/herdr", "--default-config").decode()
    section = text.split("\n[keys]", 1)[1].split("# Custom commands", 1)[0]
    keys = dict(re.findall(r'^# (\w+) = "([^"]*)"', section, re.M))
    config = HOME / ".config/herdr/config.toml"
    if config.exists():
        keys.update(tomllib.loads(config.read_text(encoding="utf-8")).get("keys", {}))
    for name, value in keys.items():
        # remote, navigate mode 에서만 쓰는 key 는 평소에 가로채지 않는다
        if name == "remote_image_paste" or name.startswith("navigate_"):
            continue
        for item in value if isinstance(value, list) else [value]:
            if not isinstance(item, str) or not item or item.startswith("prefix+"):
                continue
            yield Binding(parse_plus(item), "herdr", name, "term")


# --- Claude Code, zsh ------------------------------------------------------

def read_claude_code(notes):
    data = json.loads((HOME / ".claude/keybindings.json").read_text(encoding="utf-8"))
    for block in data.get("bindings", []):
        for key, action in block.get("bindings", {}).items():
            if action is None:
                continue
            # Claude Code 문서: meta, alt, opt 는 macOS 에서 Option
            combo = parse_plus(key.split()[0], meta="opt")
            yield Binding(combo, "Claude Code", f"{block.get('context')} {action}", "term")
    notes.append("Claude Code: keybindings.json 에 적힌 것만 검사")


def read_zsh(notes):
    output = run("/bin/zsh", "-f", "-c", "bindkey -M emacs").decode()
    for line in output.splitlines():
        found = re.match(r'^"(\^\[|\^)([a-zA-Z])" (\S+)$', line)
        if found and found[3] != "self-insert":
            mod = "ctrl" if found[1] == "^" else "opt"
            yield Binding(canon([mod], found[2]), "zsh", found[3], "term")
    notes.append("zsh: .zshrc 를 읽지 않은 기본 emacs keymap 기준")


# --- IntelliJ --------------------------------------------------------------

def keymap_actions(root):
    return {a.get("id"): [k.get("first-keystroke") for k in a.findall("keyboard-shortcut")]
            for a in root.findall("action")}


def idea_stroke(stroke, inherited):
    parts = [t for t in stroke.lower().split() if t not in ("pressed", "typed", "released")]
    mods, key = parts[:-1], parts[-1]
    mods = ["ctrl" if m == "control" else ("cmd" if m == "meta" else m) for m in mods]
    if inherited:
        # $default 에서 물려받은 항목은 macOS keymap 에서 ctrl 과 cmd 가 바뀐다
        mods = [{"ctrl": "cmd", "cmd": "ctrl"}.get(m, m) for m in mods]
    return canon([m for m in mods if m in MODS], key)


def idea_paths():
    app = HOME / "Applications/IntelliJ IDEA.app/Contents"
    version = plistlib.loads((app / "Info.plist").read_bytes())["CFBundleShortVersionString"]
    config = HOME / "Library/Application Support/JetBrains" / ("IntelliJIdea" + ".".join(version.split(".")[:2]))
    return app, config


def idea_disabled_dirs(app, config):
    """꺼 둔 plugin 의 폴더. 그 plugin 이 선언한 key 는 적용되지 않는다."""
    listing = config / "disabled_plugins.txt"
    disabled = set(listing.read_text(encoding="utf-8").split()) if listing.exists() else set()
    found = set()
    for root in (app / "plugins", config / "plugins"):
        for folder in (p for p in root.iterdir() if p.is_dir()):
            for jar_path in sorted(folder.glob("lib/*.jar")):
                try:
                    jar = zipfile.ZipFile(jar_path)
                    if "META-INF/plugin.xml" not in jar.namelist():
                        continue
                    text = jar.read("META-INF/plugin.xml").decode("utf-8", "replace")
                except zipfile.BadZipFile:
                    continue
                ident = re.search(r"<id>\s*([^<]+?)\s*</id>", text) or re.search(r"<name>\s*([^<]+?)\s*</name>", text)
                if ident and ident[1] in disabled:
                    found.add(folder)
                break
    return found


def idea_scan(app, config):
    """모든 jar 에서 action 이 선언한 key 와 이름을 모은다."""
    declared, names, aliases, seen = [], {}, {}, set()
    roots = (app / "lib", app / "plugins", config / "plugins")
    skipped = idea_disabled_dirs(app, config)
    for jar_path in sorted(p for root in roots for p in root.rglob("*.jar")):
        if any(part.startswith("localization") for part in jar_path.parts):
            continue  # 언어 pack 의 번역 이름 대신 영문 이름을 쓴다
        if skipped.intersection(jar_path.parents):
            continue
        try:
            jar = zipfile.ZipFile(jar_path)
        except zipfile.BadZipFile:
            continue
        relative = jar_path.parts
        origin = relative[relative.index("plugins") + 1] if "plugins" in relative else "platform"
        for entry in jar.namelist():
            if "localization" in entry:
                continue
            if entry.endswith("Bundle.properties") and "_" not in entry.rsplit("/", 1)[-1]:
                for line in jar.read(entry).decode("utf-8", "replace").splitlines():
                    found = re.match(r"action\.(.+?)\.text=(.*)$", line)
                    if found:
                        text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), found[2])
                        names.setdefault(found[1], text.replace("_", "").replace("&", ""))
            if not entry.endswith(".xml") or entry.startswith("keymaps/"):
                continue
            data = jar.read(entry)
            if b"keyboard-shortcut" not in data and b"use-shortcut-of" not in data:
                continue
            try:
                root = ET.fromstring(data)
            except ET.ParseError:
                continue
            for node in root.iter():
                ident = node.get("id")
                if node.tag not in ("action", "group", "reference") or not ident:
                    continue
                if node.get("text"):
                    names.setdefault(ident, node.get("text").replace("_", "").replace("&", ""))
                if node.get("use-shortcut-of"):
                    aliases.setdefault(ident, (node.get("use-shortcut-of"), origin))
                for key in node.findall("keyboard-shortcut"):
                    item = (ident, key.get("keymap"), key.get("first-keystroke"),
                            key.get("remove") == "true", key.get("replace-all") == "true")
                    if item[2] and item not in seen:
                        seen.add(item)
                        declared.append((*item, origin))
    return declared, names, aliases


def idea_keymap():
    """IntelliJ 에서 실제 적용되는 key. {action: (key 목록, 출처)}, 이름표, keymap 이름."""
    app, config = idea_paths()
    options = [p for p in (config / "options/mac/keymap.xml", config / "options/keymap.xml") if p.exists()]
    active = "Mac OS X 10.5+"
    if options:
        node = ET.parse(options[0]).getroot().find(".//active_keymap")
        active = node.get("name") if node is not None else active
    jar = zipfile.ZipFile(app / "lib/intellij.platform.resources.jar")
    user_file = config / "keymaps" / f"{active}.xml"
    user = ET.parse(user_file).getroot() if user_file.exists() else None
    base = user.get("parent") if user is not None else active
    chain = {"Mac OS X": ["Mac OS X"], "Mac OS X 10.5+": ["Mac OS X", "Mac OS X 10.5+"]}.get(base)
    if chain is None:
        raise ValueError(f"지원하지 않는 keymap: {base}")
    declared, names, aliases = idea_scan(app, config)
    merged, source = {}, {}
    for layer in ["$default", *chain]:
        for action, strokes in keymap_actions(ET.fromstring(jar.read(f"keymaps/{layer}.xml"))).items():
            merged[action] = [idea_stroke(s, layer == "$default") for s in strokes]
            source.setdefault(action, "platform")
        for action, keymap, stroke, remove, replace_all, origin in declared:
            if keymap != layer:
                continue
            combo = idea_stroke(stroke, layer == "$default")
            current = [] if replace_all else list(merged.get(action, []))
            if remove:
                current = [c for c in current if c != combo]
            elif combo not in current:
                current.append(combo)
            merged[action] = current
            source[action] = origin
    for action, (target, origin) in aliases.items():
        if not merged.get(action) and merged.get(target):
            merged[action] = list(merged[target])
            source[action] = origin
    if user is not None:
        for action, strokes in keymap_actions(user).items():
            merged[action] = list(dict.fromkeys(idea_stroke(s, False) for s in strokes))
            source[action] = "사용자 수정"
    return {a: (k, source.get(a, "platform")) for a, k in merged.items()}, names, active


def read_intellij(notes):
    keymap, _, active = idea_keymap()
    for action, (combos, _) in keymap.items():
        for combo in combos:
            yield Binding(combo, "IntelliJ", action, "app")
    notes.append(f"IntelliJ: keymap '{active}', plugin 선언 포함, 꺼 둔 plugin 은 제외")


def write_idea_table(path):
    keymap, names, active = idea_keymap()
    system = {e["combo"]: e["name"] for e in macos_entries() if e["enabled"] and e["combo"]}
    today = date.today().strftime("%y%m%d")

    def title(action):
        return names.get(action, action).replace("|", "/")

    def show(combo):
        return "`" + combo.replace("`", "backtick").replace("|", "pipe") + "`"

    blocked = [(c, a) for a, (combos, _) in keymap.items() for c in combos if c in system]
    parts = ["---", "scope: personal", "disclosure: internal", f"created: {today}", "---", "",
             "# IntelliJ 키맵 현황", "",
             f"`keys-check.py --idea-table` 이 {today} 에 읽어 만든 표다. 손으로 고치지 않고 다시 만든다.",
             f"적용 중인 keymap: `{active}`", "",
             f"## 1. macOS 단축키에 막히는 것 ({len(blocked)})", "",
             "| key | macOS | IntelliJ 기능 | 출처 | 막히지 않는 다른 key |", "|---|---|---|---|---|"]
    for combo, action in sorted(blocked):
        combos, origin = keymap[action]
        other = [show(c) for c in combos if c not in system]
        parts.append(f"| {show(combo)} | {system[combo]} | {title(action)} | {origin} | {', '.join(other) or '없음'} |")
    custom = sorted(a for a, (_, origin) in keymap.items() if origin == "사용자 수정")
    parts += ["", f"## 2. 직접 바꾼 것 ({len(custom)})", "", "| 기능 | action id | key |", "|---|---|---|"]
    parts += [f"| {title(a)} | `{a}` | {', '.join(show(c) for c in keymap[a][0]) or '해제'} |" for a in custom]
    rows = sorted((c, title(a), a, origin) for a, (combos, origin) in keymap.items() for c in combos)
    parts += ["", f"## 3. 전체 ({len(rows)})", "", "| key | 기능 | action id | 출처 |", "|---|---|---|---|"]
    parts += [f"| {show(c)} | {t} | `{a}` | {o} |" for c, t, a, o in rows]
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return len(blocked), len(custom), len(rows)


# --- 브라우저 확장, Claude Desktop -----------------------------------------

def extension_name(profile, ext_id):
    for manifest in glob.glob(f"{glob.escape(str(profile))}/Extensions/{ext_id}/*/manifest.json"):
        data = json.loads(Path(manifest).read_text(encoding="utf-8-sig"))
        name = data.get("name", ext_id)
        if name.startswith("__MSG_"):
            messages = Path(manifest).parent / "_locales" / data.get("default_locale", "en") / "messages.json"
            table = {k.lower(): v for k, v in json.loads(messages.read_text(encoding="utf-8-sig")).items()}
            name = table.get(name[6:-2].lower(), {}).get("message", ext_id)
        return name[:30]
    return ext_id[:12]


def read_extensions(notes):
    support = HOME / "Library/Application Support"
    roots = {"Dia": support / "Dia/User Data", "ego lite": support / "Citro Labs/ego lite"}
    for browser, root in roots.items():
        profiles = [p.parent for p in root.glob("*/Preferences")]
        if not profiles:
            raise FileNotFoundError(f"{browser} 설정 없음")
        for profile in profiles:
            # Preferences 에는 방문 기록 등이 있어 extensions.commands 만 꺼낸다
            commands = json.loads((profile / "Preferences").read_text(encoding="utf-8")) \
                .get("extensions", {}).get("commands", {})
            for key, value in commands.items():
                if not key.startswith("mac:"):
                    continue
                combo = parse_plus(key[4:].replace("MacCtrl", "ctrl"), meta="cmd")
                action = f"{extension_name(profile, value.get('extension'))} {value.get('command_name')}"
                owner = browser if len(profiles) == 1 else f"{browser}({profile.name})"
                yield Binding(combo, owner, action, "global" if value.get("global") else "app")


def read_claude_desktop(notes):
    path = HOME / "Library/Application Support/Claude/claude_desktop_config.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    preferences = data.get("preferences", {})
    # MCP 설정이 함께 있는 파일이라 단축키 값 셋만 꺼낸다
    values = {"전역 단축키": data.get("globalShortcut"),
              "quick entry": preferences.get("quickEntryShortcut"),
              "받아쓰기": preferences.get("quickEntryDictationShortcut")}
    for action, value in values.items():
        if isinstance(value, dict):
            value = value.get("accelerator")
        if not value or value == "off":
            continue
        combo = parse_plus(value.replace("CommandOrControl", "cmd").replace("CmdOrCtrl", "cmd"))
        yield Binding(combo, "Claude Desktop", action, "global")


# --- 대장 -------------------------------------------------------------------

def read_registry(path):
    rows = tomllib.loads(path.read_text(encoding="utf-8")).get("key", [])
    for row in rows:
        combo = parse_plus(row["combo"]) if row.get("combo") else ""
        yield {**row, "combo": combo}


def check_registry(rows, live):
    """전역 hotkey 와 herdr prefix 만 대장과 대조한다. macOS 항목은 설정에서 전부 읽는다."""
    problems, unknown = [], []
    tracked = {(b.owner, b.combo) for b in live
               if b.kind == "global" or (b.owner == "herdr" and b.action == "prefix")}
    listed = {(r["owner"], r["combo"]) for r in rows if r["combo"]}
    for owner, combo in sorted(tracked - listed):
        problems.append(f"설정에 있는데 대장에 없음: {owner} {combo}")
    for row in rows:
        if not row["combo"]:
            unknown.append(f"{row['owner']}: {row['what']}")
            continue
        if row.get("source") == "auto" and (row["owner"], row["combo"]) not in tracked:
            problems.append(f"대장에 있는데 설정에 없음: {row['owner']} {row['combo']} ({row['what']})")
        # 일부러 Hyper 를 안 쓰는 key 는 대장에 이유를 적으면 경고하지 않는다
        exempt = str(row.get("allow_non_hyper", "")).strip()
        if row.get("source") == "manual" and not exempt and set(row["combo"].split("+")[:-1]) != HYPER:
            problems.append(f"Hyper 규칙 밖의 전역 key: {row['owner']} {row['combo']} ({row['what']})")
    return problems, unknown


# --- 겹침 -------------------------------------------------------------------

TERMINAL_INNER = {"Ghostty": ("herdr", "Claude Code", "zsh"), "herdr": ("Claude Code", "zsh")}


def find_conflicts(bindings):
    """(판정, key, 바깥 binding, 안쪽 binding) 목록."""
    found = []
    by_combo = {}
    for item in bindings:
        by_combo.setdefault(item.combo, []).append(item)
    for combo, items in by_combo.items():
        outer = [b for b in items if b.kind in ("system", "global")]
        for index, first in enumerate(outer):
            for other in outer[index + 1:]:
                if first.owner != other.owner:
                    found.append(("확정", combo, first, other))
            for inner in items:
                if inner.kind in ("app", "term"):
                    found.append(("확정", combo, first, inner))
        if not has_real_modifier(combo):
            continue
        for first in items:
            for inner in items:
                if first.kind in ("app", "term") and inner.owner in TERMINAL_INNER.get(first.owner, ()):
                    if first.owner == "herdr":
                        found.append(("조건부(herdr 안에서)", combo, first, inner))
                    elif first.maybe:
                        found.append((f"조건부({first.maybe})", combo, first, inner))
                    else:
                        found.append(("확정", combo, first, inner))
        # 같은 브라우저 profile 에서 확장 두 개가 같은 key
        browser = [b for b in items if b.kind == "app" and b.owner.startswith(("Dia", "ego lite"))]
        for index, first in enumerate(browser):
            for other in browser[index + 1:]:
                if first.owner == other.owner and first.action != other.action:
                    found.append(("확정", combo, first, other))
    return found


def report(conflicts):
    grouped = {}
    for verdict, combo, outer, inner in conflicts:
        head = (verdict, combo, outer.owner, outer.action, inner.owner)
        grouped.setdefault(head, []).append(inner.action)
    for (verdict, combo, owner, action, inner_owner), actions in sorted(
            grouped.items(), key=lambda kv: (not kv[0][0] == "확정", kv[0][1])):
        names = sorted(set(actions))
        more = f" 외 {len(names) - 2}" if len(names) > 2 else ""
        print(f"[{verdict}] {combo}\n    {owner}: {action}\n    {inner_owner}: {', '.join(names[:2])}{more}")


# --- 현황 표 ----------------------------------------------------------------

# 바깥 계층부터. 앞 칸이 key 를 잡으면 뒤 칸에는 전달되지 않는다
COLUMNS = ("macOS, 전역", "IntelliJ", "Dia", "ego lite", "Ghostty", "herdr", "Claude Code", "zsh")


def column_of(binding):
    if binding.kind in ("system", "global"):
        return COLUMNS[0]
    return binding.owner.split("(")[0]


def cell(bindings):
    names = []
    for item in bindings:
        text = item.action if item.kind != "global" else f"{item.owner}: {item.action}"
        if item.kind == "system":
            text = item.action
        text = text.replace("|", "/")[:42]
        if text not in names:
            names.append(text)
    more = f" 외 {len(names) - 2}" if len(names) > 2 else ""
    return ", ".join(names[:2]) + more


def table_rows(bindings, conflicts):
    """전역 key 와 두 환경 이상에서 쓰는 key 만 고른다. (key, 판정, {칸: 글})"""
    by_combo = {}
    for item in bindings:
        if has_real_modifier(item.combo):
            by_combo.setdefault(item.combo, {}).setdefault(column_of(item), []).append(item)
    verdicts = {}
    for verdict, combo, *_ in conflicts:
        short = "겹침" if verdict == "확정" else "조건부 겹침"
        if verdicts.get(combo) != "겹침":
            verdicts[combo] = short
    for combo, columns in sorted(by_combo.items()):
        if COLUMNS[0] not in columns and len(columns) < 2:
            continue
        default = "전역" if COLUMNS[0] in columns else "앞의 앱에 따라 다름"
        yield combo, verdicts.get(combo, default), {name: cell(items) for name, items in columns.items()}


def markdown_table(rows):
    used = [c for c in COLUMNS if any(c in cells for _, _, cells in rows)]
    lines = ["| key | 판정 | " + " | ".join(used) + " |", "|" + "---|" * (len(used) + 2)]
    for combo, verdict, cells in rows:
        name = combo.replace("`", "backtick").replace("|", "pipe")
        lines.append(f"| `{name}` | {verdict} | " + " | ".join(cells.get(c, "-") for c in used) + " |")
    return "\n".join(lines)


def write_table(path, bindings, conflicts, notes):
    rows = list(table_rows(bindings, conflicts))
    groups = (("1. 전역 key (어디서나 먼저 잡힘)", [r for r in rows if "macOS, 전역" in r[2]]),
              ("2. 전역 밖에서 겹치는 key", [r for r in rows if "겹침" in r[1] and "macOS, 전역" not in r[2]]),
              ("3. 환경마다 다르게 동작하는 key", [r for r in rows if r[1] == "앞의 앱에 따라 다름"]))
    today = date.today().strftime("%y%m%d")
    parts = ["---", "scope: personal", "disclosure: internal", f"created: {today}", "---", "",
             "# 단축키 현황: 환경별 동작", "",
             f"`keys-check.py --table` 이 {today} 에 설정을 읽어 만든 표다. 손으로 고치지 않고 다시 만든다.", "",
             "칸은 바깥 계층부터 놓았다. `-` 는 읽은 설정에 지정이 없다는 뜻이며, 앱의 기본 menu",
             "단축키까지 비어 있다는 뜻은 아니다. 두 환경 이상에서 쓰는 key 와 전역 key 만 담았다."]
    for title, group in groups:
        parts += ["", f"## {title} ({len(group)}개)", "", markdown_table(group) if group else "없음"]
    parts += ["", "## 표에 빠진 것", ""] + [f"- {line}" for line in notes] + \
             ["- 앱 menu 단축키(Dia, ego lite, Claude Desktop, Figma 등)와 Raycast hotkey 는 읽지 않음", ""]
    path.write_text("\n".join(parts), encoding="utf-8")
    return {title: len(group) for title, group in groups}


def main():
    parser = argparse.ArgumentParser(description="단축키 겹침 검사 (읽기 전용)")
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--table", type=Path, help="환경별 동작 표를 이 markdown 파일에 쓴다")
    parser.add_argument("--macos-table", type=Path, help="macOS 시스템 단축키 전수 표를 쓴다")
    parser.add_argument("--idea-table", type=Path, help="IntelliJ 키맵 전체 표를 쓴다")
    args = parser.parse_args()

    if args.idea_table:
        blocked, custom, total = write_idea_table(args.idea_table)
        print(f"표를 씀: {args.idea_table}")
        print(f"  macOS 에 막히는 것 {blocked}, 직접 바꾼 것 {custom}, 전체 {total}")
        return 0

    if args.macos_table:
        total, active, services = write_macos_table(args.macos_table)
        print(f"표를 씀: {args.macos_table}")
        print(f"  시스템 설정 항목 {total}, key 가 있고 켜진 것 {active}, 서비스 기본 key {services}")
        return 0

    sources = (read_macos, read_ghostty, read_herdr, read_claude_code, read_zsh, read_intellij,
               read_extensions, read_claude_desktop)
    live, notes, failed, counts = [], [], [], []
    for source in sources:
        name = source.__name__.removeprefix("read_")
        try:
            items = list(source(notes))
        except Exception as error:  # 읽지 못한 설정은 '겹침 없음'이 아니다
            failed.append(f"{name}: {type(error).__name__} {str(error)[:120]}")
            continue
        live.extend(items)
        counts.append(f"{name} {len(items)}")

    rows = []
    try:
        rows = list(read_registry(args.registry))
    except Exception as error:
        failed.append(f"대장: {type(error).__name__} {str(error)[:120]}")

    manual = [Binding(r["combo"], r["owner"], r["what"], "global")
              for r in rows if r.get("source") == "manual" and r["combo"]]
    conflicts = find_conflicts(live + manual)
    definite = sum(1 for c in conflicts if c[0] == "확정")

    if args.table:
        counts_by_group = write_table(args.table, live + manual, conflicts, notes + failed)
        print(f"표를 씀: {args.table}")
        for title, count in counts_by_group.items():
            print(f"  {title}: {count}개")
        return 2 if failed else 0

    print("읽은 binding 수: " + ", ".join(counts))
    problems, unknown = check_registry(rows, live) if rows else ([], [])
    keys = len({(c[1], c[2].owner, c[3].owner) for c in conflicts if c[0] == "확정"})
    print(f"\n== 겹침: 확정 {keys}곳, 조건부 {len({(c[1], c[2].owner, c[3].owner) for c in conflicts if c[0] != '확정'})}곳")
    report(conflicts)
    for title, lines in (("대장 대조", problems), ("대장에 key 를 아직 안 적은 항목", unknown),
                         ("검사 범위", notes), ("읽지 못함", failed)):
        if lines:
            print(f"\n== {title}")
            print("\n".join(f"- {line}" for line in lines))
    if failed:
        return 2
    return 1 if definite else 0


if __name__ == "__main__":
    sys.exit(main())
