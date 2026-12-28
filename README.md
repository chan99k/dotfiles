# dotfiles

chan99k 의 macOS 개발 환경 설정. GNU Stow 로 이 저장소의 파일을 홈 디렉토리에 symlink 해서 쓴다.

> Stow - 저장소 안의 파일 구조를 그대로 본떠 홈(`~`)에 symlink(바로가기 파일)를 만들어 주는 도구.
> 원본은 저장소에 한 벌만 두고, 홈에는 그곳을 가리키는 링크만 생긴다. 그래서 설정을 고치면 곧바로 git 변경으로 잡힌다.

```
$DOTFILES/.zshrc            <---- ~/.zshrc            (symlink)
$DOTFILES/.config/ghostty/  <---- ~/.config/ghostty/  (symlink)
$DOTFILES/README.md               (홈에 링크하지 않음: .stow-local-ignore)
```

이 저장소는 msbaek/dotfiles 의 fork 에서 시작했다. `main` 브랜치는 원본 이력이고, 실제로 쓰는 브랜치는 `chan99k` 다.

## 현재 구성

| 영역 | 도구 | 설정 위치 |
|---|---|---|
| 셸 | zsh + Oh-My-Zsh (테마 agnoster, 플러그인 git, zsh-autosuggestions, autojump) | `.zshrc`, `.zprofile`, `.zshenv` |
| 터미널 | Ghostty (글꼴 JetBrains Mono) | `.config/ghostty/` |
| 터미널 멀티플렉서 | herdr | `.claude/hooks/herdr-*.sh` |
| 에디터 | Neovim (LazyVim 기반), Vim, IdeaVim | `.config/nvim/`, `.vimrc`, `.ideavimrc` |
| 파일 탐색 | yazi | `.config/yazi/` |
| Git | git, delta, lazygit, gh, 전역 훅(gitleaks) | `.gitconfig`, `.config/git/`, `.config/lazygit/` |
| 단축키 | 단축키 대장과 겹침 검사, Raycast script command | `.config/keymap/`, `.local/bin/keys-check.py`, `.config/raycast-scripts/` |
| AI 도구 | Claude Code 설정, agent, skill, hook | `.claude/` |
| JetBrains | Live Template, keymap | `jetbrains/`, `.config/keymap/intellij/` |
| 패키지 | Homebrew | `Brewfile` |

설정은 남아 있지만 지금 설치하지 않은 것: yabai, SketchyBar, borders, lsd, Goose (`.config/yabai/`, `.config/sketchybar/`, `.config/borders/`, `.config/lsd/`, `.config/goose/`).

### 셸에서 쓰는 주요 함수

| 명령 | 하는 일 |
|---|---|
| `morning-update` | `brew update && brew upgrade`, Node LTS 갱신, `vault-check` 를 한 번에 |
| `vault-check` | 볼트(`$VAULT`)의 승격 대기, 미분류, 미추적 노트 수를 센다. 읽기만 한다 |
| `update-claude-code` | `brew upgrade --cask claude-code@latest` |
| `anthkey <프로젝트>-<환경>` | Keychain 에서 Anthropic API 키를 꺼낸다. 등록은 `anthkey-set` |
| `y` | yazi 를 열고, 닫을 때 고른 디렉토리로 `cd` |

### 저장소에 두지 않는 것

비밀값과 기기마다 다른 값은 git 에 올리지 않는다. 아래 파일은 있으면 읽고, 없으면 건너뛴다.

| 파일 | 용도 | 읽는 곳 |
|---|---|---|
| `~/.secrets` | API 키 같은 머신별 비밀값 | `.zshrc` |
| `~/.zshenv.local` | 이 기기에만 두는 환경변수 | `.zshenv` |
| macOS Keychain | Anthropic API 키 (`anthropic-<프로젝트>-<환경>`) | `anthkey` |
| `~/.config/sops/age/keys.txt` | sops 복호화 키 | `SOPS_AGE_KEY_FILE` |

## 새 맥 세팅

순서가 중요하다. 특히 Oh-My-Zsh 설치기가 `~/.zshrc` 를 새로 만들기 때문에, 그 다음에 stow 를 해야 한다.

```
1. Xcode CLT  ->  2. Homebrew  ->  3. clone  ->  4. brew bundle
      ->  5. Oh-My-Zsh + 플러그인  ->  6. stow  ->  7. 런타임 & 기기별 값  ->  8. 앱 연결
```

### 1. Xcode Command Line Tools

```bash
xcode-select --install
```

git 과 컴파일러가 여기 들어 있다. Homebrew 도 이게 있어야 설치된다.

### 2. Homebrew

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
eval "$(/opt/homebrew/bin/brew shellenv)"
```

두 번째 줄은 지금 열린 셸에서 `brew` 를 바로 쓰기 위한 것이다. 이후로는 `.zprofile` 이 대신한다.

### 3. 저장소 받기

```bash
mkdir -p ~/workspace/infra
git clone https://github.com/chan99k/dotfiles.git ~/workspace/infra/dotfiles
cd ~/workspace/infra/dotfiles
git switch chan99k
```

저장소는 `~/workspace/infra/dotfiles` 에 둔다. Neovim 의 `colors.lua` 가 `$DOTFILES/active-colorscheme.sh` 를 직접 읽고, `DOTFILES` 는 `.zshenv` 가 이 경로로 정한다. 다른 곳에 두려면 `.zshenv` 의 `DOTFILES` 를 같이 바꾼다.

저장소가 홈 바로 아래가 아니어도 `stow .` 는 홈에 링크한다. 저장소의 `.stowrc` 가 대상을 `~` 로 고정하기 때문이다.

### 4. 패키지 설치

```bash
brew bundle --file=~/workspace/infra/dotfiles/Brewfile
```

Brewfile 에 없는 앱은 따로 설치한다: Raycast, JetBrains Toolbox, OrbStack, ego lite, Dia, JetBrains Mono 글꼴(`brew install --cask font-jetbrains-mono`).

Homebrew 6 부터 공식이 아닌 tap 의 패키지는 신뢰(trust)해야 설치된다. `untrusted` 오류로 멈추면 Brewfile 에서 해당 이름을 확인한 뒤 `brew trust --formula <이름>` (앱은 `--cask`) 을 실행하고 `brew bundle` 을 다시 돌린다.

### 5. Oh-My-Zsh 와 플러그인

```bash
sh -c "$(curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)" "" --unattended
git clone https://github.com/zsh-users/zsh-autosuggestions \
  ${ZSH_CUSTOM:-~/.oh-my-zsh/custom}/plugins/zsh-autosuggestions
```

`zsh-autosuggestions` 는 Oh-My-Zsh 에 기본으로 들어 있지 않아 따로 받는다. `zsh-syntax-highlighting` 은 Brewfile 이 설치한다.

### 6. stow 로 링크 만들기

설치기들이 만든 기본 파일이 있으면 stow 가 충돌로 멈춘다. 먼저 치워 둔다.

```bash
mkdir -p ~/dotfiles-backup
for f in .zshrc .zprofile .zshenv .gitconfig .vimrc; do
  [ -e ~/$f ] && [ ! -L ~/$f ] && mv ~/$f ~/dotfiles-backup/
done

cd ~/workspace/infra/dotfiles
stow -n -v .   # 먼저 무엇을 링크할지 미리 본다 (dry run)
stow -v .
```

`stow --adopt .` 는 쓰지 않는 편이 낫다. 홈에 있던 파일을 저장소 안으로 끌어와 덮어쓰기 때문에, 저장소의 설정이 설치기가 만든 기본값으로 바뀐다.

### 7. 런타임과 기기별 값

```bash
# Node: nvm 으로 LTS 설치
nvm install --lts && nvm alias default 'lts/*'

# Java: Homebrew JDK 를 jenv 에 등록
jenv add /opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home
jenv add /opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home
jenv add /opt/homebrew/opt/openjdk@25/libexec/openjdk.jdk/Contents/Home
jenv add /opt/homebrew/opt/openjdk/libexec/openjdk.jdk/Contents/Home   # Brewfile 의 openjdk. 지금은 27, 새 버전이 나오면 따라 올라간다

# GitHub CLI 로그인 (.gitconfig 가 git 인증을 gh 에 맡긴다)
gh auth login

# 기기별 값과 비밀값
touch ~/.secrets ~/.zshenv.local
chmod 600 ~/.secrets
```

필요하면 `anthkey-set <프로젝트>-<환경>` 으로 Anthropic API 키를 Keychain 에 넣는다.

### 8. 앱 연결

- **Raycast**: Settings > Extensions > Script Commands 에서 `~/.config/raycast-scripts` 를 추가한다
- **JetBrains**: IntelliJ 를 한 번 실행한 뒤 `$DOTFILES/jetbrains/sync-templates.sh` 로 Live Template 을 넣는다
- **Neovim**: `nvim` 을 처음 열면 lazy.nvim 이 플러그인을 알아서 받는다. LazyVim starter 를 따로 clone 하지 않는다 (설정이 이미 저장소에 있다)

### 확인

```bash
exec zsh                                     # 새 셸
echo $VAULT                                  # ~/workspace/vault
git config core.hooksPath                    # ~/.config/git/hooks
python3 -I ~/.local/bin/keys-check.py   # 단축키 겹침 검사
```

## 유지 관리

### 패키지를 추가하거나 뺄 때

Brewfile 은 손으로 고친다. `brew bundle dump --force` 는 지금 깔린 모든 것을 통째로 다시 쓰므로, 시험 삼아 깐 패키지까지 들어간다.

```bash
brew bundle check --file=$DOTFILES/Brewfile             # Brewfile 대비 빠진 것
brew bundle cleanup --file=$DOTFILES/Brewfile           # Brewfile 에 없는데 깔린 것 (목록만)
```

`cleanup` 은 `--force` 를 붙여야 실제로 지운다. 목록을 먼저 보고 판단한다.

### 설정을 고칠 때

저장소의 파일을 바로 고치면 된다. 홈의 파일이 symlink 라 즉시 반영된다. 새 파일이나 디렉토리를 추가했을 때만 다시 링크한다.

```bash
cd $DOTFILES && stow -R -v .
```

`.stow-local-ignore` 에 항목을 새로 넣어도, 이미 만들어진 옛 링크는 stow 가 건드리지 않는다. 그런 링크는 직접 지운다 (symlink 만 지우므로 저장소의 원본은 남는다).

```bash
find ~/.claude/plans -maxdepth 1 -type l -lname '*dotfiles/*' -print -delete   # 예시
```

### stow 충돌이 날 때

`stow -n -v .` 가 `cannot stow ... over existing target` 이나 `existing target is not owned by stow` 를 내면 아무것도 바뀌지 않은 채 멈춘 것이다. 흔한 원인은 두 가지다.

- **실제 파일이 링크 자리에 있다**: Claude Code 같은 앱이 설정을 저장하면서 symlink 를 실제 파일로 바꿔 놓는 경우가 많다 (`~/.claude/settings.json`). 작업 트리가 깨끗한 상태에서 `stow --adopt -v .` 로 홈의 파일을 저장소로 가져온 뒤, `git diff` 로 확인하고 원하지 않는 변경은 `git checkout -- <파일>` 로 되돌린다
- **절대경로 symlink**: 손으로 만든 `~/.claude/skills/x -> /Users/chan99/dotfiles/...` 같은 링크는 stow 소유가 아니라서 막힌다. 링크만 지우고 stow 를 다시 돌리면 상대경로 링크로 바뀐다

### 커밋 전 검사

- 전역 git 훅(`~/.config/git/hooks/pre-commit`)이 모든 저장소에서 gitleaks 로 비밀값을 검사한다
- `.pre-commit-config.yaml` 에는 detect-secrets, 키 파일과 `.env.*` 차단 같은 검사가 있다. 다만 `core.hooksPath` 를 바꿔 둔 상태에서는 `pre-commit install` 이 거부되므로, 쓰려면 `pre-commit run --all-files` 로 직접 돌린다

## 알아둘 점

- `.gitconfig` 의 `hooksPath` 와 일부 경로는 사용자 이름 `chan99` 을 전제로 한다. 다른 이름의 계정에서는 고쳐서 쓴다
- `.claude/skills/gstack` 은 submodule 이지만 stow 대상이 아니다. gstack 이 직접 `~/.claude/skills/gstack` 에 설치한다
- `.config/goose/skills/` 는 기기마다 Goose 설치 과정이 만드는 링크라 추적하지 않는다
