#!/bin/sh
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Install Python 3.9 or later from python.org, then open Play.command again."
elif python3 serve.py --open; then
  exit 0
fi
printf 'Press Return to close this window.'
read -r answer
exit 1
