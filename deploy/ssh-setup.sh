#!/usr/bin/env bash
# GitHub Actions에서 `ssh coffee-vm`으로 서버에 접속할 수 있게 한다. runner는 작업이 끝나면 사라진다.
set -euo pipefail
umask 077
: "${COFFEE_HOST:?}" "${COFFEE_SSH_KEY:?}" "${COFFEE_KNOWN_HOSTS:?}"

mkdir -p ~/.ssh
printf '%s\n' "$COFFEE_SSH_KEY" > ~/.ssh/coffee
printf '%s\n' "$COFFEE_KNOWN_HOSTS" > ~/.ssh/coffee_known_hosts
cat >> ~/.ssh/config <<CONFIG
Host coffee-vm
  HostName $COFFEE_HOST
  User coffee-actions
  IdentityFile ~/.ssh/coffee
  IdentitiesOnly yes
  UserKnownHostsFile ~/.ssh/coffee_known_hosts
  StrictHostKeyChecking yes
  BatchMode yes
  ConnectTimeout 15
  ConnectionAttempts 3
  ServerAliveInterval 15
CONFIG
