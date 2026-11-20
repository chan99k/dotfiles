export PATH=$HOME/development/flutter/bin:$PATH

# Obsidian vault path
export VAULT="$HOME/chan99k-workspace/vault"

# ZenNotes CLI 기본 볼트 (zn 이 --vault 없이 볼 곳)
export ZENNOTES_VAULT="$HOME/chan99k-workspace/vault"

# 이 기기에만 두는 설정. git 에 올리지 않는다
[ -f "$HOME/.zshenv.local" ] && source "$HOME/.zshenv.local"
