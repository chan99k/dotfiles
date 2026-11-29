#!/bin/bash

# @raycast.schemaVersion 1
# @raycast.title 단축키 겹침 검사
# @raycast.mode fullOutput
# @raycast.packageName Keyboard
# @raycast.description 설정을 읽어 계층 사이의 단축키 겹침과 대장 차이를 보여준다

# 겹침이 있으면 검사기가 1 을 돌려주지만, Raycast 에는 결과 화면을 그대로 보여준다
/opt/homebrew/bin/python3 -I "$HOME/dotfiles/.local/bin/keys-check.py" 2>&1
code=$?
[ "$code" -le 1 ] || echo "일부 설정을 읽지 못했습니다 (종료 코드 $code)"
exit 0
