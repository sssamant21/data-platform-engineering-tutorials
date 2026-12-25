"""Stopped, disposable PostgreSQL 17 to 18 check only. No migration action."""
import argparse
import os
import re
from pathlib import Path
import subprocess
import tempfile


def plan(old_bin, new_bin, old_data, new_data):
    ob, nb, source, target = [Path(p).resolve(strict=True)
                              for p in (old_bin,new_bin,old_data,new_data)]
    if ob == nb or source == target or source in target.parents or target in source.parents:
        raise ValueError("Use separate installations and disjoint data directories")
    for binaries, data, major in [(ob,source,'17'), (nb,target,'18')]:
        if (data/'PG_VERSION').read_text().strip() != major:
            raise ValueError("Unexpected data directory version")
        if (data/'postmaster.pid').exists() or not (data/'global/pg_control').is_file():
            raise ValueError("Check server state and control file. Never remove a PID file here")
        if not (binaries/'postgres').is_file():
            raise ValueError("Missing server executable")
    if not (nb/'pg_upgrade').is_file():
        raise ValueError("Missing target pg_upgrade")
    return [str(nb/'pg_upgrade'), '--check', '--copy', '--old-bindir', str(ob),
            '--new-bindir', str(nb), '--old-datadir', str(source),
            '--new-datadir', str(target), '--old-port', '55417', '--new-port', '55418']


def check_versions(old_bin, new_bin):
    for folder, tool, major in [(old_bin, 'postgres', 17), (new_bin, 'postgres', 18),
                                (new_bin, 'pg_upgrade', 18)]:
        executable = Path(folder).resolve(strict=True) / tool
        result = subprocess.run([str(executable), '--version'], check=True,
                                capture_output=True, text=True, timeout=10,
                                env={**os.environ, 'LC_ALL': 'C'})
        if not re.match(rf'^{tool} \(PostgreSQL\) {major}\.[0-9]+(?:\s|$)', result.stdout):
            raise ValueError(f'Expected a released PostgreSQL {major} {tool} binary')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('old-bin','new-bin','old-data','new-data'):
        parser.add_argument('--'+name, required=True)
    parser.add_argument('--confirmed-isolated',action='store_true',required=True)
    args = parser.parse_args()
    if os.name != 'posix' or os.geteuid() == 0:
        parser.error('Use a non-root PostgreSQL service account on the isolated Linux lab')
    argv = plan(args.old_bin,args.new_bin,args.old_data,args.new_data)
    check_versions(args.old_bin, args.new_bin)
    work = Path(tempfile.mkdtemp(prefix='check082-',dir=Path.cwd()))
    print('Review the private check directory',work,flush=True)
    raise SystemExit(subprocess.run(argv + ['--socketdir',str(work)],cwd=work).returncode)
