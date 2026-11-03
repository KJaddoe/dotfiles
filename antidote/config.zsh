#!/bin/zsh
## Detect OS
OS_TYPE="$(uname -s)"

# Function to check if a command exists
command_exists() {
  command -v "$1" >/dev/null 2>&1
}

# Set Antidote path dynamically: use the first location that actually exists
ANTIDOTE_PATH=""
antidote_candidates=(
  "$HOME/.zsh_plugins/antidote/antidote.zsh"   # antidote/install.sh (Ubuntu)
  "$HOME/.antidote/antidote.zsh"
  "/usr/local/share/antidote/antidote.zsh"
)
if command_exists brew; then
  antidote_candidates=("$(brew --prefix)/opt/antidote/share/antidote/antidote.zsh" $antidote_candidates)
fi
for candidate in $antidote_candidates; do
  if [[ -f "$candidate" ]]; then
    ANTIDOTE_PATH="$candidate"
    break
  fi
done
unset antidote_candidates candidate

# Source Antidote if found
if [[ -n "$ANTIDOTE_PATH" ]]; then
  source "$ANTIDOTE_PATH"

  # Initialize plugins from ~/.zsh_plugins.txt
  antidote load
else
  echo "Warning: Antidote not found!"
fi
