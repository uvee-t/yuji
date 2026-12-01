#!/bin/sh
# Bootstrap local configuration before invoking Docker Compose.
set -eu
cd "$(dirname "$0")"

if [ -e .env ] || [ -L .env ]; then
  if [ ! -f .env ]; then
    printf '%s\n' 'Error: .env exists but is not a regular file.' >&2
    exit 1
  fi
  printf '%s\n' 'Using existing .env (unchanged).'
else
  if [ ! -f .env.example ]; then
    printf '%s\n' 'Error: .env.example not found.' >&2
    exit 1
  fi
  # Restrictive permissions and atomic publication: do not overwrite an
  # existing file, even if two setup commands run concurrently.
  umask 077
  tmp=$(mktemp .env.tmp.XXXXXX)
  trap 'rm -f "$tmp"' EXIT
  trap 'exit 1' HUP INT TERM
  cat .env.example > "$tmp"
  if ln "$tmp" .env 2>/dev/null; then
    printf '%s\n' 'Created .env from .env.example. Set your API credentials before live use.'
  elif [ -f .env ]; then
    printf '%s\n' 'Using existing .env (unchanged).'
  else
    printf '%s\n' 'Error: unable to create .env.' >&2
    exit 1
  fi
  rm -f "$tmp"
  trap - EXIT HUP INT TERM
fi

if [ "${1:-}" = '--init-only' ]; then
  exit 0
fi
if [ "$#" -eq 0 ]; then
  set -- build
fi
exec docker compose "$@"
