#!/bin/bash

# @raycast.schemaVersion 1
# @raycast.title Dia 탭을 ego lite 로 보내기
# @raycast.mode silent
# @raycast.packageName Browser
# @raycast.description Dia 의 현재 탭 주소를 ego lite 의 dia-inbox task space 에 연다

# 에이전트에게 보여줄 페이지를 넘기는 용도. 주소만 넘기고 cookie 는 넘기지 않는다.
# 주소에 token 이 섞일 수 있어 화면과 log 에는 host 만 남긴다.
# 시험할 때만 첫 번째 인자로 주소를 직접 줄 수 있다.

EGO="$HOME/.local/bin/ego-browser"
[ -x "$EGO" ] || { echo "ego-browser 명령이 없음"; exit 1; }

if [ -z "${1:-}" ] && ! pgrep -x Dia >/dev/null; then
  echo "Dia 가 실행 중이 아님"
  exit 1
fi

# http, https 주소만 JSON 문자열로 받는다. JSON 문자열은 그대로 JavaScript literal 이 된다
read_err=$(mktemp -t dia-to-ego) || { echo "임시 파일을 만들지 못함"; exit 1; }
trap 'rm -f "$read_err"' EXIT
if ! url_json=$(osascript -l JavaScript - "${1:-}" 2>"$read_err" <<'JXA'
function run(argv) {
  const url = argv[0] || Application("Dia").windows[0].activeTab.url();
  return /^https?:\/\//i.test(url) ? JSON.stringify(url) : "";
}
JXA
); then
  # 오류 원문에는 주소가 섞일 수 있어 번호만 꺼낸다
  code=$(grep -oE '\(-[0-9]+\)' "$read_err" | tail -1)
  if [ "$code" = "(-1743)" ]; then
    echo "Raycast 에 Dia 제어 권한이 없음 (-1743)"
  else
    echo "Dia 탭을 읽지 못함 ${code:-(오류 번호 없음)}"
  fi
  exit 1
fi
[ -n "$url_json" ] || { echo "웹 페이지 탭이 아니라 보내지 않음"; exit 1; }

host=${url_json#*://}
host=${host%%[/?#\"]*}
host=${host##*@}

pgrep -x "ego lite" >/dev/null || { open -g -a "ego lite"; sleep 3; }

result=$({
  printf 'const url = %s;\n' "$url_json"
  cat <<'JS'
const NAME = "dia-inbox";
const entry = (await listTaskSpaces()).find((s) => s.name === NAME);
let task;
let page;
if (!entry) {
  task = await taskSpace(NAME);
  page = (await task.pages())[0];
} else {
  // 단축키를 누른 것이 이 space 를 다시 쓰겠다는 사용자의 요청이다
  task = entry.ownership === "user"
    ? await claimTaskSpace(entry.id)
    : entry.ownership === "agentDelegatedToUser"
      ? await takeOverTaskSpace(entry.id)
      : await taskSpace(entry.id);
  page = await task.newPage();
}
await page.goto(url);
console.log("DIA_RELAY_OK");
JS
} | "$EGO" nodejs 2>&1)

if [[ "$result" == *DIA_RELAY_OK* ]]; then
  echo "ego lite 로 보냄: $host"
else
  echo "보내기 실패: $host (ego lite 의 dia-inbox 확인)"
  exit 1
fi
