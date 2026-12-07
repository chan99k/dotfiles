# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Overview

This is a personal dotfiles repository containing macOS system configurations and development environment setup files. The repository uses GNU Stow for symlink management to deploy dotfiles to the home directory.

## Common Commands

### Installation and Setup
```bash
# Install dependencies via Homebrew
brew bundle --file=Brewfile

# Deploy dotfiles using GNU Stow
stow .

# Install LazyVim (if needed)
git clone https://github.com/LazyVim/starter ~/.config/nvim
rm -rf .config/nvim/.git
```

### Package Management
```bash
# Update Brewfile with currently installed packages
brew bundle dump --force

# Install packages from Brewfile
brew bundle install

# Check which packages are not in Brewfile
brew bundle cleanup --force
```

## Architecture and Structure

### Core Components

- **Shell Configuration**: `.zshrc`, `.zprofile`, `.zshenv` - ZSH shell setup with Oh-My-Zsh (agnoster theme)
- **Terminal Emulators**:
  - `.config/ghostty/` - Ghostty terminal settings
- **Editors**:
  - `.vimrc`, `.vimrc.after` - Vim configuration
  - `.ideavimrc` - IntelliJ Vim plugin settings
- **Window Management**:
  - `.config/yabai/` - Yabai window manager (not installed on this machine)
- **Status Bar**: `.config/sketchybar/` - Custom macOS status bar with plugins and themes (not installed on this machine)
- **Keyboard Shortcuts**:
  - `.config/keymap/registry.toml` - Registry of global shortcuts
  - `.local/bin/keys-check.py` - Read-only shortcut conflict check
  - `.config/raycast-scripts/` - Raycast script commands
- **Development Tools**:
  - `.gitconfig` - Git configuration
  - `Brewfile` - Homebrew package definitions

### Configuration Directory Structure

- `.config/` - XDG-compliant application configurations
- `.claude/` - Claude AI assistant configurations and agents
- `.serena/` - Serena language server configurations
- `Library/` - macOS application support files

### Key Features

- **Terminal**: Ghostty
- **Custom Status Bar**: SketchyBar with modular plugins for system monitoring
- **Development Environment**: Comprehensive setup for multiple languages and tools

### Stow Integration

The repository is designed to work with GNU Stow, which creates symlinks from the repository to the appropriate locations in the home directory. Files and directories in the root are symlinked to `~/` when running `stow .`.

## Development Workflow

When making changes to configurations:
1. Edit files in the dotfiles repository
2. Test changes in the target environment
3. Use `stow .` to deploy changes (Stow handles existing symlinks gracefully)
4. Update Brewfile if new packages are added
5. Consider compatibility across different macOS versions

## Claude 기여자 표시(attribution) 분리

- 전역 기본값은 끔이다. `.claude/settings.json`의 `attribution`이 커밋 trailer(Co-Authored-By)와 PR 문구를 숨기고, 세션 링크도 뺀다
- 켜고 싶은 저장소만 그 저장소의 `.claude/settings.local.json`(git 제외)에 `{"attribution": {"commit": "Co-Authored-By: Claude <noreply@anthropic.com>"}}` 를 둔다
- 우선순위는 저장소 local > 저장소 shared > 전역 순이다. 전역은 이 저장소에서 코드로 관리하고 예외는 각 저장소에 둔다
- 옛 `includeCoAuthoredBy`는 deprecated 라 쓰지 않는다

## Important Notes

- This repository contains personal configurations and may need adaptation for other users
- Some configurations depend on specific fonts (Meslo Nerd Font, SF Pro) and applications installed via Brewfile
- SketchyBar configuration is modular with separate plugin files for different system monitors
- Some symlinks point to external directories (app-specific configs)
