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

# brew 가 zsh 를 올리면 옛 버전 폴더를 가리키는 FPATH 를 물려받은 셸은 compinit 등을 못 찾는다
# 그때만 지금 있는 함수 폴더를 뒤에 붙인다. opt 경로는 업그레이드 후에도 그대로다
() {
  local -a found=($^fpath/compinit(N))
  (( $#found )) && return
  local dir
  for dir in /usr/share/zsh/$ZSH_VERSION/functions /opt/homebrew/opt/zsh/share/zsh/functions; do
    [[ -r $dir/compinit ]] && fpath+=($dir) && return
  done
}
