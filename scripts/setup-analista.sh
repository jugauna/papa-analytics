#!/usr/bin/env bash
# Usuario SFTP/Samba jaulado al Depósito. No abre shell.
set -euo pipefail
if [[ "$(id -u)" -ne 0 ]]; then
  echo "Correr con sudo" >&2
  exit 1
fi

PASS="${1:-}"
if [[ -z "$PASS" ]]; then
  echo "Uso: sudo scripts/setup-analista.sh 'clave-del-analista'" >&2
  exit 1
fi

id analista >/dev/null 2>&1 || useradd --home /mnt/vuelos --shell /usr/sbin/nologin analista
echo "analista:${PASS}" | chpasswd
mkdir -p /srv/sftp/analista
chown root:root /srv/sftp /srv/sftp/analista
chmod 755 /srv/sftp /srv/sftp/analista
mkdir -p /mnt/vuelos/crudo /mnt/vuelos/mosaicos
chown juan:juan /mnt/vuelos /mnt/vuelos/crudo /mnt/vuelos/mosaicos
usermod -aG juan analista

if ! grep -q '/srv/sftp/analista/crudo' /etc/fstab; then
  echo "/mnt/vuelos/crudo /srv/sftp/analista/crudo none bind 0 0" >> /etc/fstab
  echo "/mnt/vuelos/mosaicos /srv/sftp/analista/mosaicos none bind 0 0" >> /etc/fstab
fi
mkdir -p /srv/sftp/analista/crudo /srv/sftp/analista/mosaicos
mount /srv/sftp/analista/crudo || true
mount /srv/sftp/analista/mosaicos || true

if ! grep -q 'Match User analista' /etc/ssh/sshd_config; then
  cat >> /etc/ssh/sshd_config <<'EOF'

Match User analista
    ChrootDirectory /srv/sftp/analista
    ForceCommand internal-sftp
    AllowTcpForwarding no
    X11Forwarding no
    PasswordAuthentication yes
EOF
  systemctl reload ssh || systemctl reload sshd
fi

if grep -q '^\[vuelos\]' /etc/samba/smb.conf && ! grep -q 'valid users = juan analista' /etc/samba/smb.conf; then
  sed -i 's/valid users = juan/valid users = juan analista/' /etc/samba/smb.conf
fi
printf '%s\n%s\n' "$PASS" "$PASS" | smbpasswd -a -s analista
systemctl restart smbd

echo "analista listo: SFTP (chroot crudo/mosaicos) y Samba vuelos"
