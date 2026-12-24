#!/usr/bin/env bash
# Disposable PG18 PKI only; no database configuration changes.
set -Eeuo pipefail
umask 077
: "${PG_LAB_ROOT:?Export the Chapter 004 disposable lab root}"
[[ "$(id -u)" != 0 && "$PG_LAB_ROOT" =~ ^/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+$ &&
   -d "$PG_LAB_ROOT" && ! -L "$PG_LAB_ROOT" && -O "$PG_LAB_ROOT" &&
   "$(realpath -e -- "$PG_LAB_ROOT")" == "$PG_LAB_ROOT" &&
   "$(stat -c %a -- "$PG_LAB_ROOT")" == 700 ]] || { echo 'Unexpected lab root or OS user.' >&2; exit 2; }
private_file() {
  [[ -f "$1" && ! -L "$1" && -O "$1" && "$(stat -c %a:%h -- "$1")" == 600:1 ]]
}
private_file "$PG_LAB_ROOT/LAB_MARKER"
[[ "$(cat "$PG_LAB_ROOT/LAB_MARKER")" == postgresql18-dbre-sre-disposable ]]
[[ -d "$PG_LAB_ROOT/primary" && ! -L "$PG_LAB_ROOT/primary" && -O "$PG_LAB_ROOT/primary" &&
   "$(stat -c %a -- "$PG_LAB_ROOT/primary")" == 700 ]]
private_file "$PG_LAB_ROOT/primary/PG_VERSION"
[[ "$(cat "$PG_LAB_ROOT/primary/PG_VERSION")" == 18 ]]
private_file "$PG_LAB_ROOT/credentials.pgpass"
# Do not inherit caller-controlled OpenSSL configuration/provider variables.
ossl() { env -i PATH="$PATH" HOME="$HOME" LC_ALL=C openssl "$@"; }
[[ "$(ossl version)" == 'OpenSSL 3.'* ]] || { echo 'Use OpenSSL 3.x.' >&2; exit 2; }
TLS013="$PG_LAB_ROOT/tls-013"
[[ ! -e "$TLS013" && ! -L "$TLS013" ]] || { echo 'Preserve existing PKI; use a fresh lab.' >&2; exit 2; }

mkdir -m 700 "$TLS013"
# Validate the disposable credential before generating keys; never print it.
python3 - "$PG_LAB_ROOT" "$TLS013" <<'PY'
import os,re,stat,sys
from pathlib import Path
root,tls=map(Path,sys.argv[1:])
path=root/"credentials.pgpass"
before=path.lstat()
with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as handle:
    st=os.fstat(handle.fileno())
    if (not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or st.st_nlink!=1
        or stat.S_IMODE(st.st_mode)!=0o600 or (st.st_dev,st.st_ino)!=(before.st_dev,before.st_ino)):
        raise SystemExit("Expected owned, private Chapter 004 credential file")
    data=handle.read(65537)
if len(data)>65536:
    raise SystemExit("Unexpected credential file size")
matches=[]
for line in data.decode("ascii").splitlines():
    fields=line.split(":")
    if len(fields)==5 and fields[:4]==["127.0.0.1","55432","*","lab_app"]:
        matches.append(fields[4])
if len(matches)!=1 or not re.fullmatch(r"[0-9a-f]{48}",matches[0]):
    raise SystemExit("Unexpected Chapter 004 app credential structure")
with (tls/"app.pgpass").open("x") as handle:
    os.fchmod(handle.fileno(),0o600)
    for host in ("127.0.0.1","postgresql-lab.invalid","wrong-name.invalid"):
        handle.write(f"{host}:55432:ops_lab:lab_app:{matches[0]}\n")
PY
for ca in ca wrong-ca; do
  ossl req -x509 -newkey rsa:2048 -noenc -sha256 -days 7 \
    -keyout "$TLS013/$ca.key" -out "$TLS013/$ca.crt" -subj "/CN=Chapter013-$ca" \
    -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' \
    -addext 'keyUsage=critical,keyCertSign,cRLSign' \
    -addext 'subjectKeyIdentifier=hash'
done
cat > "$TLS013/leaf.ext" <<'EXT'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:postgresql-lab.invalid,IP:127.0.0.1
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid,issuer
EXT
for v in 1 2; do
  ossl req -new -newkey rsa:2048 -noenc -sha256 \
    -keyout "$TLS013/leaf-v$v.key" -out "$TLS013/leaf-v$v.csr" \
    -subj '/CN=postgresql-lab.invalid'
  ossl x509 -req -in "$TLS013/leaf-v$v.csr" \
    -CA "$TLS013/ca.crt" -CAkey "$TLS013/ca.key" \
    -set_serial "0x130$v" -days 2 -sha256 \
    -extfile "$TLS013/leaf.ext" -out "$TLS013/leaf-v$v.crt"
  private_file "$TLS013/leaf-v$v.key"
  private_file "$TLS013/leaf-v$v.crt"
  ossl verify -no-CApath -no-CAstore -CAfile "$TLS013/ca.crt" -purpose sslserver \
    -verify_hostname postgresql-lab.invalid "$TLS013/leaf-v$v.crt"
  ossl verify -no-CApath -no-CAstore -CAfile "$TLS013/ca.crt" -purpose sslserver \
    -verify_ip 127.0.0.1 "$TLS013/leaf-v$v.crt"
  ossl x509 -in "$TLS013/leaf-v$v.crt" -checkend 86400 -noout
  cert_digest=$(ossl x509 -in "$TLS013/leaf-v$v.crt" -pubkey -noout |
    ossl pkey -pubin -outform DER | ossl dgst -sha256)
  key_digest=$(ossl pkey -in "$TLS013/leaf-v$v.key" -pubout -outform DER | ossl dgst -sha256)
  [[ "$cert_digest" == "$key_digest" ]] || { echo 'Certificate/key mismatch' >&2; exit 2; }
  if [[ "$v" == 1 ]]; then first_digest="$key_digest"; else [[ "$first_digest" != "$key_digest" ]]; fi
  printf 'PASS: leaf v%s name, IP, trust, validity and matching distinct key\n' "$v"
done
for f in ca.key wrong-ca.key app.pgpass ca.crt wrong-ca.crt; do private_file "$TLS013/$f"; done
printf '%s\n' 'Test PKI generated. Never commit CA keys, leaf keys or app.pgpass.'
