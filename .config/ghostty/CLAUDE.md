# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Overview

This is the Ghostty terminal emulator configuration directory within a personal dotfiles repository. Ghostty is a modern GPU-accelerated terminal emulator that provides extensive customization options.

## Configuration Files

- `config` - Main Ghostty configuration file with comprehensive settings
- `config.org` - Commented template/documentation showing all available configuration options

## Common Commands

### Configuration Management
```bash
# Reload Ghostty configuration (if running)
ghostty --config-reload

# List available fonts
ghostty +list-fonts

# List available themes
ghostty +list-themes

# List available keybind actions
ghostty +list-actions

# Validate configuration
ghostty --config-file=config --validate
```

### Testing and Development
```bash
# Test configuration with specific file
ghostty --config-file=./config

# Launch with debug logging
ghostty --log-level=debug

# Test specific features
ghostty --window-decoration=false
ghostty --theme="Catppuccin Mocha"
```

## Configuration Architecture

### Current Configuration Highlights

- **Font**: JetBrains Mono, 13pt, block cursor (Google Sans Code, Sarasa Term K, Noto Sans CJK KR are commented-out alternatives)
- **Theme**: Catppuccin Mocha with background opacity 0.93
- **Keybindings**: one custom bind, `ctrl+grave_accent>r` reloads config; everything else is Ghostty defaults
- **Window**: Padding balanced, native decoration on, `macos-titlebar-style = tabs`
- **Shell Integration**: `no-cursor, sudo, no-title` (Ghostty cursor and title handling is off)
- **Mouse**: Hidden while typing, 2x scroll multiplier

### Key Configuration Patterns

1. **Leader Key System**: `ctrl+grave_accent>` prefix (only `r` = reload config is bound)

2. **Splits and tabs**: not set in `config`; Ghostty's default keybinds apply.
   Check them with `ghostty +list-keybinds --default`

### Stow Integration

This configuration is deployed via GNU Stow from the parent dotfiles repository:
```bash
# Deploy from dotfiles root
stow .
```

The configuration files are symlinked to `~/.config/ghostty/` when stow is run.

## Development Workflow

When modifying Ghostty configuration:

1. Edit files in the dotfiles repository
2. Test changes immediately (Ghostty auto-reloads on config changes)
3. Use `ctrl+grave_accent>r` (or the default `cmd+shift+comma`) to reload configuration manually if needed
4. Validate syntax with `ghostty --validate` if experiencing issues
5. Commit changes to dotfiles repository

## Important Notes

- Configuration uses macOS-specific features (titlebar styles, Option key handling)
- Some keybindings may conflict with system shortcuts on different platforms
- Font dependencies: Requires JetBrains Mono font installation
- Background opacity requires compositing window manager support
- Shell integration works best with zsh/bash and requires proper shell setup

## Troubleshooting

### Common Issues

1. **Font not found**: Install JetBrains Mono or change `font-family` setting
2. **Keybindings not working**: Check for conflicts with system shortcuts
3. **Theme not loading**: Verify theme name with `ghostty +list-themes`
4. **Config not reloading**: Use manual reload with `ctrl+grave_accent>r`

### Debug Steps

```bash
# Check configuration validity
ghostty --config-file=config --validate

# Test minimal configuration
ghostty --config-file=/dev/null

# Check available options
ghostty --help
```
