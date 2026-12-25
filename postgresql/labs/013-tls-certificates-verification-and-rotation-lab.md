# Lab 013 — TLS Verification and Certificate Rotation

**Audience:** DBRE/SRE. **Baseline:** Chapter 004 PostgreSQL 18 Linux/WSL2 lab; OpenSSL 3.x.
**Duration:** 90–120 minutes. **Status** · [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-011-020.md)

[Chapter](../chapters/013-tls-certificates-verification-and-rotation.md) · [Setup](004-reproducible-postgresql-operations-lab.md) · [Lab controller](../scripts/004-operations-lab.sh) · [Chapter 012 HBA helper](../scripts/012-hba-lab.py) · [Generator](../scripts/013-generate-lab-certificates.sh) · [TLS helper](../scripts/013-tls-lab.py) · [Peer probe](../scripts/013-tls-peer-probe.py) · [Inspection SQL](../scripts/013-tls-inspection.sql)

## Objective and safety boundary

Enable TLS only on the disposable primary, enforce it for lab_app/ops_lab TCP connections, rotate a leaf/key under the same CA, rehearse rollback and restore the original topology. No mutual TLS, CA rotation, production certificate issuance or standby promotion is included. The original lab administrator/replication connections are deliberately left plaintext on isolated loopback; this is **not** a production authentication policy.

Use three terminals under the same non-root Linux lab account, at the repository root with the existing Chapter 004 PG_LAB_ROOT exported. Terminal B runs changes; Terminal A will hold the actual TLS app session; Terminal C holds a verified admin session for recovery. No other configuration writer, certificate deployment, reload, restart or topology exercise may run concurrently. Protect local evidence and secrets; never enable shell tracing.

## 1. Confirm original state and generate private test PKI (Terminal B)

~~~bash
set -Eeuo pipefail
umask 077
: "${PG_LAB_ROOT:?Export the existing Chapter 004 disposable lab root}"
[[ -d postgresql/scripts && -f postgresql/scripts/013-tls-lab.py ]]
TLS013="$PG_LAB_ROOT/tls-013"
hba012() { python3 postgresql/scripts/012-hba-lab.py "$@"; }
tls013() { python3 postgresql/scripts/013-tls-lab.py "$@"; }
bash postgresql/scripts/004-operations-lab.sh verify
if [[ ! -e "$PG_LAB_ROOT/evidence-012" && ! -L "$PG_LAB_ROOT/evidence-012" ]]; then
  hba012 prepare
fi
hba012 status
bash postgresql/scripts/013-generate-lab-certificates.sh
~~~

Require original HBA, a fresh tls-013 directory (mode 700) and successful generator output. The generator validates exact lab root, primary version and credential-file ownership, refuses symlinks/hardlinks, uses a clean OpenSSL environment, and creates a seven-day test CA, two different two-day server leaves and keys, an unrelated CA, and a private passfile. No database settings are changed. Stop on partial generation; preserve evidence and do not bypass the fresh-directory guard.

Capture evidence with a private, no-overwrite wrapper. The TLS directory contains real disposable secrets; never upload the directory or all files indiscriminately.

~~~bash
capture013() (
  set -Eeuo pipefail
  name=$1; shift
  [[ "$name" =~ ^[a-z0-9-]+\.txt$ ]] || exit 125
  [[ "$PG_LAB_ROOT" =~ ^/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+$ &&
     -d "$PG_LAB_ROOT" && ! -L "$PG_LAB_ROOT" && -O "$PG_LAB_ROOT" &&
     "$(realpath -e -- "$PG_LAB_ROOT")" == "$PG_LAB_ROOT" &&
     "$(stat -c %a -- "$PG_LAB_ROOT")" == 700 ]] || exit 125
  dir="$PG_LAB_ROOT/tls-013"
  [[ -d "$dir" && ! -L "$dir" && -O "$dir" &&
     "$(stat -c %a -- "$dir")" == 700 ]] || exit 125
  for p in "$dir/$name" "$dir/$name.stderr" "$dir/$name.status"; do
    [[ ! -e "$p" && ! -L "$p" ]] || exit 125
  done
  umask 077
  set -o noclobber
  exec 3>"$dir/$name" 4>"$dir/$name.stderr" 5>"$dir/$name.status" || exit 125
  if "$@" >&3 2>&4; then rc=0; else rc=$?; fi
  printf '%s\n' "$rc" >&5
  exit "$rc"
)
capture013 original-settings.txt hba012 admin <<'SQL'
\i postgresql/scripts/013-tls-inspection.sql
SELECT name,setting,source,sourcefile FROM pg_settings
WHERE name IN ('ssl','ssl_cert_file','ssl_key_file') ORDER BY name;
SELECT count(*) FILTER (WHERE error IS NOT NULL) AS config_parse_errors,
       count(*) FILTER (WHERE sourcefile=current_setting('data_directory')||'/postgresql.auto.conf'
                          AND name LIKE 'ssl%') AS tls_auto_overrides
FROM pg_file_settings;
SQL
capture013 baseline.txt tls013 baseline
cat "$TLS013/original-settings.txt" "$TLS013/baseline.txt"
~~~

Require ssl off from the original primary postgresql.conf, default server.crt/server.key, zero config errors and no TLS auto.conf overrides. The helper rechecks these disk and loaded values in an authenticated admin session, records the exact primary start identity and public PKI fingerprints, privately preserves the original auto.conf bytes and hashes the unrelated auto.conf settings. It refuses a changed baseline, additional TLS directives in includes, or unknown prior overrides. Do not overwrite or share original-auto.conf or baseline.json. The prerequisite is the unchanged Chapter 004 TLS baseline, not an arbitrary SSL-enabled cluster.

In Terminal C open the independently verified administrator session (same repository root and exported PG_LAB_ROOT):

~~~bash
python3 postgresql/scripts/012-hba-lab.py admin
~~~

~~~sql
SELECT session_user,current_user,pg_backend_pid(),pg_postmaster_start_time(),current_setting('hba_file');
~~~

Keep it open without a transaction; retain OS access for recovery.

## 2. Inspect both certificates offline

The generator and the TLS helper already verify both pairs, including hostname, IP SAN, chain, serverAuth, validity and distinct keys. Inspect the public information; never print private key material.

~~~bash
for v in 1 2; do
  openssl x509 -in "$TLS013/leaf-v$v.crt" -noout \
    -subject -issuer -serial -dates -ext subjectAltName -fingerprint -sha256
  openssl x509 -in "$TLS013/leaf-v$v.crt" -checkend 86400 -noout
  openssl verify -no-CApath -no-CAstore -CAfile "$TLS013/ca.crt" \
    -purpose sslserver -verify_hostname postgresql-lab.invalid "$TLS013/leaf-v$v.crt"
  openssl verify -no-CApath -no-CAstore -CAfile "$TLS013/ca.crt" \
    -purpose sslserver -verify_ip 127.0.0.1 "$TLS013/leaf-v$v.crt"
  cert_digest=$(openssl x509 -in "$TLS013/leaf-v$v.crt" -pubkey -noout |
    openssl pkey -pubin -outform DER | openssl dgst -sha256)
  key_digest=$(openssl pkey -in "$TLS013/leaf-v$v.key" -pubout -outform DER | openssl dgst -sha256)
  [[ "$cert_digest" == "$key_digest" ]]
  printf 'v%s matched public-key digest: %s\n' "$v" "$cert_digest"
  if [[ "$v" == 1 ]]; then first_digest="$key_digest"; else [[ "$first_digest" != "$key_digest" ]]; fi
done
~~~

Require different leaf fingerprints, serials and public-key digests. Both must validate against the lab CA, for the expected DNS name and IP, and remain valid. Stop if verification fails; never relax verification or use a mismatched key.

## 3. Enable v1, then enforce the scoped HBA policy

The guarded enable action stages SSL certificate and key paths, then ssl=on via separate ALTER SYSTEM commands. It verifies exact pre/post disk state and that unrelated auto.conf settings did not change; a multi-command ALTER SYSTEM sequence is not atomic. Do not reload between changes. If staging fails, do not reload incomplete settings. Restore only owned values using section 8.

~~~bash
capture013 enable-stage.txt tls013 enable
capture013 enable-reload.txt hba012 reload
capture013 v1-peer.txt tls013 wait-enable
capture013 v1-tls.txt tls013 app <<'SQL'
\i postgresql/scripts/013-tls-inspection.sql
SELECT 'TLS_READ',1 / CASE WHEN EXISTS (SELECT FROM public.lab_probe WHERE id=1) THEN 1 ELSE 0 END;
SQL
cat "$TLS013/enable-stage.txt" "$TLS013/v1-peer.txt" "$TLS013/v1-tls.txt"
~~~

Require PRECHECK|1 and STAGED|1; then the reload signal and advanced fresh-session configuration-load time. A bounded peer observation retries only the expected previous TLS refusal (SSLRequest N) before matching the v1 fingerprint. A bad chain/name, unexpected leaf or negotiation error stops the procedure. The peer validates TLS 1.2+, name and chain using only the fixture CA, and verifies the same administrator-observed primary start identity before/after; it does not execute SQL.

The separate real lab_app login requires completed SCRAM and verify-full with the fixture CA, fixed loopback hostaddr and intended host postgresql-lab.invalid, disabled GSS encryption and disabled client-certificate sending. It verifies the same primary start, actual TCP endpoint, correct session identity, ssl true and no client certificate. Require TLS_READ|1 and inspect pg_stat_ssl. Its server certificate fingerprint is not in pg_stat_ssl; the raw peer and SQL are independent complementary evidence.

Stage the Chapter 012 narrow first-match reject and assert the exact disk rule before reload:

~~~bash
capture013 reject-stage.txt hba012 reject
capture013 reject-disk.txt hba012 admin <<'SQL'
SELECT 'REJECT',1 / CASE WHEN count(*)=4 AND count(error)=0
  AND count(*) FILTER (WHERE rule_number=1 AND type='hostnossl'
    AND database=ARRAY['ops_lab'] AND user_name=ARRAY['lab_app']
    AND address='127.0.0.1' AND netmask='255.255.255.255' AND auth_method='reject')=1
  THEN 1 ELSE 0 END
FROM pg_hba_file_rules;
SQL
capture013 reject-reload.txt hba012 reload
capture013 plaintext-denied.txt hba012 wait-reject
capture013 tls-after-reject.txt tls013 app <<'SQL'
SELECT session_user,current_user,current_database(),pg_backend_pid(),pg_postmaster_start_time();
SELECT ssl,version,cipher,client_dn FROM pg_stat_ssl WHERE pid=pg_backend_pid();
SQL
cat "$TLS013/plaintext-denied.txt" "$TLS013/plaintext-denied.txt.stderr"
~~~

Require exact explicit HBA rejection of the plaintext app tuple; TLS app remains admitted by the original host SCRAM rule. Administrative and replication rules are unchanged. Do not treat a generic failure as a plaintext-policy pass.

## 4. Test wrong trust and wrong name

~~~bash
capture013 wrong-ca.txt tls013 wrong-ca
capture013 wrong-name.txt tls013 wrong-name
cat "$TLS013/wrong-ca.txt" "$TLS013/wrong-ca.txt.stderr"
cat "$TLS013/wrong-name.txt" "$TLS013/wrong-name.txt.stderr"
~~~

Both must return 0 from the lab helper only because the underlying noninteractive psql failed with the expected numeric endpoint and certificate-verification/name-mismatch diagnostic (exit 2), with an independent raw TLS handshake confirming an OpenSSL issuer verification code (19, 20 or 21) or hostname mismatch code (62). This additional check is necessary because libpq can report only the generic certificate verification error for an unrelated CA. Each test is bracketed by successful fresh TLS/SCRAM SQL and an authenticated primary-identity check. The fixture passfile covers both host names so a credential-lookup failure cannot masquerade as a TLS test. The negative classifier is intentionally scoped to PostgreSQL 18/OpenSSL C-locale diagnostics. A password failure, expiry, refusal, generic TLS failure, unexpected success or timeout is a failed test. Inspect protected logs rather than changing sslmode.

## 5. Rotate to v2 and prove the new leaf

In Terminal A use the same repository root, PG_LAB_ROOT and real TLS session helper:

~~~bash
python3 postgresql/scripts/013-tls-lab.py app
~~~

~~~sql
SELECT 'RETAINED_BEFORE',pg_backend_pid(),pg_postmaster_start_time(),session_user,current_user;
SELECT ssl,version,cipher FROM pg_stat_ssl WHERE pid=pg_backend_pid();
~~~

Record PID and identity privately; keep the session open without a transaction. In Terminal B:

~~~bash
capture013 v2-stage.txt tls013 rotate
capture013 v2-reload.txt hba012 reload
capture013 v2-peer.txt tls013 wait-v2
capture013 v2-tls.txt tls013 app <<'SQL'
\i postgresql/scripts/013-tls-inspection.sql
SELECT 'TLS_READ',1 / CASE WHEN EXISTS (SELECT FROM public.lab_probe WHERE id=1) THEN 1 ELSE 0 END;
SQL
cat "$TLS013/v2-peer.txt" "$TLS013/v2-tls.txt"
~~~

The helper requires exact v1 disk and loaded state, checks the replacement's validity and key match before staging v2, then verifies no unrelated config changed. Require fresh v2 DER fingerprint (distinct from v1) and independently successful verified TLS/SCRAM SQL. It retries only previously known v1 within the bounded window; an unknown fingerprint or TLS verification error is a stop, not a pass. For a direct, single-shot guarded peer observation use:

~~~bash
python3 postgresql/scripts/013-tls-peer-probe.py --cafile "$TLS013/ca.crt" \
  --expect-cert "$TLS013/leaf-v2.crt"
~~~

Exit 0 matches, exit 1 is a different verified leaf, exit 2 is other failure. The probe does not authenticate the DB login.

In Terminal A run:

~~~sql
SELECT 'RETAINED_AFTER',pg_backend_pid(),pg_postmaster_start_time(),session_user,current_user;
SELECT 1 AS retained_session_usable;
~~~

Require the **same** backend PID, start identity, lab_app and successful query. This establishes retained-session usability, not the historical certificate fingerprint on that session. The new handshakes prove what is served to new clients. Close Terminal A with \q, reconnect using the TLS helper and verify a fresh app login/SQL before closing it again. Record outputs.

## 6. Rehearse same-CA rollback

~~~bash
capture013 rollback-stage.txt tls013 rollback
capture013 rollback-reload.txt hba012 reload
capture013 rollback-peer.txt tls013 wait-rollback
capture013 rollback-tls.txt tls013 app <<'SQL'
SELECT session_user,1;
SELECT ssl,version,cipher FROM pg_stat_ssl WHERE pid=pg_backend_pid();
SQL
cat "$TLS013/rollback-peer.txt"
~~~

The helper requires v2 disk and loaded state; it revalidates v1 as an eligible unexpired pair and stages its two paths. Require the original v1 fingerprint and fresh verified SQL. Do not use an expired, compromised or untrusted pair as production rollback material.

## 7. Restore HBA and SSL baseline before secret removal

Close all experimental TLS sessions first; retain Terminal C until fresh restoration is proven. Restore HBA bytes and reload (TLS still available at this point), verify fresh plaintext app access, then reset only the three introduced TLS auto.conf values while preserving unrelated entries. This is not ALTER SYSTEM RESET ALL.

~~~bash
capture013 restore-hba.txt hba012 restore
capture013 restore-hba-reload.txt hba012 reload
capture013 plaintext-restored.txt hba012 wait-allow
capture013 reset-stage.txt tls013 reset
capture013 reset-reload.txt hba012 reload
capture013 tls-off-peer.txt tls013 wait-off
capture013 restored.txt tls013 verify-restored
capture013 final-settings.txt hba012 admin <<'SQL'
\i postgresql/scripts/013-tls-inspection.sql
SELECT 'HBA_ORIGINAL',1 / CASE WHEN count(*)=3 AND count(error)=0 THEN 1 ELSE 0 END
FROM pg_hba_file_rules;
SQL
capture013 final-allow.txt hba012 wait-allow
capture013 topology.txt bash postgresql/scripts/004-operations-lab.sh verify
cat "$TLS013/restored.txt" "$TLS013/final-settings.txt" "$TLS013/topology.txt"
~~~

Require actual PostgreSQL SSLRequest N (no TLS offered), original loaded/disk SSL defaults, no TLS auto.conf rows, original unrelated auto.conf digest, no settings referencing tls-013, no retained TLS sessions, three valid HBA rules, fresh plaintext SCRAM and the controller's healthy primary/two-standby replicated probe. The standbys were not reconfigured; this confirms the original topology after primary-only changes, not end-to-end replication encryption or standby TLS renewal. Review primary logs for new reload errors. Close the retained Terminal C admin session.

Review all captures and statuses; record only sanitized public certificate fingerprints, serials, dates, session/rotation evidence and error diagnostics. After successful restoration, explicitly remove only known fixture secrets and the protected auto.conf backup:

~~~bash
capture013 cleanup.txt tls013 cleanup
hba012 clean-secrets
cat "$TLS013/cleanup.txt"
~~~

Cleanup rechecks SSL-off disk/loaded state, no active SSL sessions or references, exact primary identity, fresh plaintext SCRAM and SSLRequest N; it refuses unexpected paths, symlinks, hardlinks or modes. It removes the four private keys, copied app passfile and private original-auto.conf backup. Public certificates, private baseline receipt and sanitized evidence may remain; do not commit raw evidence or the receipt. Preserve the run rather than bypassing fresh-directory guards.

## 8. If interrupted

Do not reload a partial certificate/key stage, restart with invalid files, delete referenced keys or weaken authentication. Preserve the private baseline and original-auto.conf backup. The reset action allows only the Chapter 013 known partial SSL entries (ssl=on and exact v1/v2 paths), checks original TLS baseline and unchanged unrelated entries, and refuses unknown edits or a changed primary start. It never automatically overwrites auto.conf.

With the original root and retained/proven admin path, execute these in a fresh non-root Bash terminal at the repository root:

~~~bash
set -Eeuo pipefail
umask 077
python3 postgresql/scripts/012-hba-lab.py restore
python3 postgresql/scripts/012-hba-lab.py reload
python3 postgresql/scripts/012-hba-lab.py wait-allow
python3 postgresql/scripts/013-tls-lab.py reset
python3 postgresql/scripts/012-hba-lab.py reload
python3 postgresql/scripts/013-tls-lab.py wait-off
python3 postgresql/scripts/013-tls-lab.py verify-restored
~~~

If new SQL is unavailable, preserve the existing verified administrator session and follow Chapter 012's guarded OS-owner HBA restoration/reload procedure. If SSL settings cannot be reconciled via the helper, stop with the private backup and exact owned paths, review the current auto.conf with the configuration owner, and restore only verified changes under the approved recovery procedure. Do not blindly copy the backup over any concurrent edits. Keep valid paired files available and do not restart until the restored configuration is proven valid and loaded. No automatic recovery or cleanup when the earlier primary start identity changed.

## Acceptance checklist

- [ ] Exact baseline and protected backup; both pairs have valid trust, SANs, expiry and distinct matching keys.
- [ ] v1 served leaf and fresh verified TLS/SCRAM, actual restricted SQL.
- [ ] Exact plaintext rejection, wrong-CA/issuer and wrong-name failures.
- [ ] v2 fingerprint and fresh SQL, same retained backend usable, fresh reconnect.
- [ ] Valid v1 rollback proved using peer and fresh SQL.
- [ ] Original HBA, SSL-off disk/loaded settings, no TLS overrides or secret references, original healthy topology and fresh plaintext SCRAM.
- [ ] Private fixture keys/password/backup removed only after restoration, evidence reviewed.

No PostgreSQL execution claim is made until these steps pass on the live disposable primary. Offline cryptography and mock tests alone do not establish runtime reload, session, policy or replication behavior.

## Diagnostic text provenance

The strict failure patterns are based on the PostgreSQL 18 stable libpq implementation, not a universal driver interface:

- [TLS and OpenSSL verification diagnostics](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/interfaces/libpq/fe-secure-openssl.c)
- [Server-name verification diagnostics](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/interfaces/libpq/fe-secure-common.c)
- [Connection diagnostic prefix](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/interfaces/libpq/fe-connect.c)

**Next:** [Chapter 014 — Secrets Rotation and Service Account Lifecycle](../chapters/014-secrets-rotation-and-service-account-lifecycle.md).

[Return to Chapter 013](../chapters/013-tls-certificates-verification-and-rotation.md) · [Course index](../README.md)
