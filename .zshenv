export PATH=$HOME/development/flutter/bin:$PATH

# dotfiles 저장소 위치 (stow 대상은 홈, 저장소 자체는 여기)
export DOTFILES="$HOME/workspace/infra/dotfiles"

# Obsidian vault path
export VAULT="$HOME/workspace/vault"

# ZenNotes CLI 기본 볼트 (zn 이 --vault 없이 볼 곳)
export ZENNOTES_VAULT="$HOME/workspace/vault"

# 이 기기에만 두는 설정. git 에 올리지 않는다
[ -f "$HOME/.zshenv.local" ] && source "$HOME/.zshenv.local"

# archify 의 visual-check 가 쓸 Chromium 기반 browser (Chrome 대신 ego lite)
export ARCHIFY_CHROME="/Applications/ego lite.app/Contents/MacOS/ego lite"
