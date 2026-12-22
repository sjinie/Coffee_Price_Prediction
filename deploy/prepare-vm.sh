#!/usr/bin/env bash
# 새 서버(Ubuntu 24.04)를 준비하거나, 이 폴더의 구성 파일을 고친 뒤 서버에 반영할 때 root로 실행한다. 여러 번 실행해도 된다.
#   scp -r deploy <관리자>@<서버>:   →   ssh <관리자>@<서버> sudo bash deploy/prepare-vm.sh [Actions 공개 키 파일]
# 공개 키는 처음 한 번만 필요하다.
set -euo pipefail
test "$(id -u)" = 0
cd "$(dirname "$0")"

# Docker 공식 저장소에서 설치한다.
if ! command -v docker > /dev/null; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get install -y ca-certificates curl rsync
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  cat > /etc/apt/sources.list.d/docker.sources <<SOURCES
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: noble
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
SOURCES
  apt-get update
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi

# 메모리가 1 GiB뿐이라 스왑을 둔다.
if [[ ! -e /swapfile-coffee ]]; then
  fallocate -l 2G /swapfile-coffee
  chmod 600 /swapfile-coffee
  mkswap /swapfile-coffee
  swapon /swapfile-coffee
  echo '/swapfile-coffee none swap sw 0 0' >> /etc/fstab
fi

# Actions 계정. 포트 전달은 PostgreSQL로만, sudo는 coffee-deploy 하나만 허용한다.
id coffee-actions > /dev/null 2>&1 || useradd --create-home --shell /bin/bash coffee-actions
if [[ -n ${1:-} ]]; then
  ssh-keygen -lf "$1" > /dev/null
  install -d -m 0700 -o coffee-actions -g coffee-actions /home/coffee-actions/.ssh
  printf 'restrict,port-forwarding,permitopen="127.0.0.1:15432" %s\n' "$(cat "$1")" > /home/coffee-actions/.ssh/authorized_keys
  chown coffee-actions:coffee-actions /home/coffee-actions/.ssh/authorized_keys
  chmod 600 /home/coffee-actions/.ssh/authorized_keys
fi
install -m 0755 coffee-deploy /usr/local/sbin/coffee-deploy
echo 'coffee-actions ALL=(root) NOPASSWD: /usr/local/sbin/coffee-deploy' > /etc/sudoers.d/coffee-actions
chmod 0440 /etc/sudoers.d/coffee-actions
visudo -cf /etc/sudoers.d/coffee-actions

install -d -m 0755 /srv/coffee
install -d -m 0700 /srv/coffee/backups
install -d -m 0700 -o coffee-actions -g coffee-actions /srv/coffee/v2 /srv/coffee/v2/sources
install -m 0644 compose.yaml Caddyfile /srv/coffee/
install -m 0755 init-db.sh /srv/coffee/
[[ -e /srv/coffee/.env ]] || install -m 0600 .env.example /srv/coffee/.env   # 값은 직접 채운다

cat > /etc/ssh/sshd_config.d/00-coffee.conf <<'SSHD'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
Match User coffee-actions
    AllowTcpForwarding local
    PermitOpen 127.0.0.1:15432
    X11Forwarding no
    AllowAgentForwarding no
    PermitTTY no
Match all
SSHD
sshd -t
systemctl reload ssh
