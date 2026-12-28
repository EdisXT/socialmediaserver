"""Operator commands for the existing Ubuntu / systemd installation. Run via python3 -I -B."""
import getpass
import hashlib
import stat
import pwd
import shutil
import warnings
import os
from pathlib import Path
import re
import secrets
import subprocess as sp
import sys
import tempfile
import time

BASE = Path('/root/vortex-release')
PG = ['runuser', '-u', 'postgres', '--', 'env', '-i', 'PATH=/usr/bin:/bin']
SOCKET = ['-h', '/var/run/postgresql', '-p', '5432', '-w']
TABLES = 'users posts post_images comments tags post_tags votes follows bookmarks messages notifications'.split()
ROLE = 'vortex_runtime'
HEAD = '1a5ec1408e23'


def check(condition, reason):
    if not condition:
        raise SystemExit('STOP: ' + reason)


def call(args, **kwargs):
    proc = sp.run(args, stdout=sp.PIPE, stderr=sp.DEVNULL, cwd='/', **kwargs)
    check(proc.returncode == 0, 'command failed: ' + Path(args[0]).name + ' (details withheld)')
    return proc.stdout.decode().strip()


def write(path, value):
    with path.open('x') as f:
        f.write(value)


def api():
    pid = int(call(['systemctl', 'show', 'api.service', '-p', 'MainPID', '--value']))
    check(pid > 1, 'no running API master')
    raw = Path(f'/proc/{pid}/environ').read_bytes().split(b'\0')
    env = dict(s.decode().split('=', 1) for s in raw if b'=' in s)
    check(env.get('DATABASE_HOSTNAME') in ('localhost', '127.0.0.1', '::1')
          and env.get('DATABASE_PORT') == '5432', 'unexpected database location')
    db = env['DATABASE_NAME']
    check(re.fullmatch('[A-Za-z_][A-Za-z_0-9]{0,62}', db)
          and db not in ('postgres', 'template0', 'template1'), 'database needs private identification')
    return env, db


def psql(db):
    return PG + ['psql', *SOCKET, '-XqAt', '-v', 'ON_ERROR_STOP=1', '-d', db]


def sql(db, query):
    return call(psql(db), input=(query+'\n').encode())


def counts():
    return ' UNION ALL '.join(
        f"SELECT '{t}',count(*) FROM public.{t}" for t in sorted(TABLES)) + ' ORDER BY 1;'


def data_signature(client):
    # Match the restored data against one consistent live snapshot, including
    # edits that do not change counts. Keep row values inside PostgreSQL.
    query = """BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
    SET LOCAL TIME ZONE 'UTC';
    SET LOCAL DateStyle = 'ISO, YMD';
    SET LOCAL statement_timeout = '30s';
    """
    for table in sorted(TABLES):
        query += f"""SELECT '{table}', encode(sha256(convert_to(to_jsonb(r)::text,'UTF8')),'hex') COLLATE "C" AS digest
                     FROM public.{table} r ORDER BY 2;\n"""
    result = call(client, input=(query + 'ROLLBACK;\n').encode())
    return hashlib.sha256(result.encode()).hexdigest()


def inspect_backup(db, name):
    check(re.fullmatch(r'backup-[A-Za-z0-9_-]+', name), 'invalid backup identifier')
    folder = BASE / name
    for p in (BASE, folder):
        check(p.is_dir() and not p.is_symlink() and p.stat().st_uid == 0
              and not p.stat().st_mode & 0o077, 'missing or insecure backup directory')
    files = ('app.dump', 'counts.txt', 'counts.sql', 'roles.sql')
    check({p.name for p in folder.iterdir()} == set(files) | {'SHA256SUMS'}, 'unexpected backup directory contents')
    for key in (*files, 'SHA256SUMS'):
        p = folder / key
        check(p.is_file() and not p.is_symlink() and p.stat().st_uid == 0
              and not p.stat().st_mode & 0o077 and p.stat().st_nlink == 1, 'missing or insecure backup file')
    expected = (folder / 'SHA256SUMS').read_bytes()
    actual = sp.check_output(['sha256sum', *files], cwd=folder, stderr=sp.DEVNULL)
    check(actual == expected, 'backup checksum mismatch')
    toc = call(['pg_restore', '--list', str(folder / 'app.dump')], env={'PATH':'/usr/bin:/bin', 'LC_ALL':'C'})
    check(re.search(r'(?m)^;\s+dbname: '+re.escape(db)+r'\s*$', toc), 'wrong backup database')
    check(sql(db, 'SELECT version_num FROM public.alembic_version;') == HEAD, 'schema mismatch')
    age = int(time.time() - (folder / 'app.dump').stat().st_mtime)
    check(age >= 0, 'backup timestamp in future')
    # Private protocol consumed only by recover.sh. Do not print hashes in the terminal.
    print('PROOF', hashlib.sha256(expected).hexdigest(), data_signature(psql(db)), age // 3600)


def backup(db):
    check(sql(db, 'SELECT version_num FROM public.alembic_version;') == HEAD,
          'schema is not the reviewed head. Arrange a DBA backup and staging migration review')
    check(shutil.disk_usage(BASE).free > 3 * int(sql(db,'SELECT pg_database_size(current_database());')) + 2**30,
          'insufficient backup headroom')
    dest = Path(tempfile.mkdtemp(dir=BASE, prefix='backup-'))
    # Preserve one read-only snapshot for both the counts and the dump.
    p = sp.Popen(psql(db), stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL,
                 text=True, cwd='/')
    try:
        p.stdin.write('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\nSELECT pg_export_snapshot();\n')
        p.stdin.flush()
        snapshot = p.stdout.readline().strip()
        check(re.fullmatch('[0-9A-Fa-f-]+', snapshot), 'snapshot unavailable')
        query = counts()
        write(dest/'counts.sql', query+'\n')
        write(dest/'counts.txt', sql(db, "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n"
              f"SET TRANSACTION SNAPSHOT '{snapshot}';\n{query}\nROLLBACK;")+'\n')
        with (dest/'app.dump').open('xb') as f:
            proc = sp.run(PG+['pg_dump', *SOCKET, '-Fc', '--snapshot='+snapshot,
                               '--lock-wait-timeout=10s', '-d', db],
                          cwd='/', stdout=f, stderr=sp.DEVNULL, timeout=300)
        check(proc.returncode == 0, 'dump failed, do not use partial directory')
    finally:
        p.stdin.close()
        p.wait()
    call(['pg_restore','--list',str(dest/'app.dump')])
    with (dest/'roles.sql').open('xb') as f:
        proc = sp.run(PG+['pg_dumpall', *SOCKET, '--roles-only', '--no-role-passwords'],
                      cwd='/', stdout=f, stderr=sp.DEVNULL)
    check(proc.returncode == 0, 'role inventory failed')
    files = ['app.dump','counts.txt','counts.sql','roles.sql']
    sums = sp.check_output(['sha256sum', *files], cwd=dest, stderr=sp.DEVNULL)
    (dest/'SHA256SUMS').write_bytes(sums)
    check(len((dest/'counts.txt').read_text().splitlines()) == len(TABLES), 'incomplete baseline')
    print('Backup complete. Directory ID:', dest.name)


def report(name, value):
    print('VORTEX:', name, value)


def broad_rules():
    rules = call(['ufw','status','verbose'])
    check('Status: active' in rules and 'deny (incoming)' in rules, 'review firewall default privately')
    forms = set()
    for line in rules.splitlines():
        match = re.fullmatch(r'(5432|8000)(/tcp)?\s+(?:\(v6\)\s+)?ALLOW IN\s+Anywhere(?: \(v6\))?(?:\s+#.*)?', line.strip())
        if match:
            forms.add(match[1] + (match[2] or ''))
    return sorted(forms)


def external_sessions(db):
    return int(sql(db, """SELECT count(*) FROM pg_stat_activity WHERE client_addr IS NOT NULL
        AND NOT (client_addr <<= '127.0.0.0/8' OR client_addr = '::1'::inet);"""))


def current_env():
    path = Path('/home/edis/.env')
    service = call(['systemctl','show','api','-p','User','--value'])
    check(service == 'edis' and str(path) in call(['systemctl','show','api','-p','EnvironmentFiles','--value']),
          'service identity or environment source changed')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    info = os.fstat(fd)
    check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == pwd.getpwnam(service).pw_uid,
          'environment file ownership or type changed')
    return fd


def inventory(env, db):
    for unit in ('api','nginx','postgresql'):
        report(unit, 'active' if call(['systemctl','is-active',unit])=='active' else 'check')
    with os.fdopen(current_env(), 'rb') as f:
        report('old environment mode', oct(os.fstat(f.fileno()).st_mode & 0o777))
    report('frontend URL present', bool(env.get('FRONTEND_URL')))
    report('reboot requested', Path('/var/run/reboot-required').exists())
    report('free root GiB', shutil.disk_usage('/').free // 2**30)
    has_head = sql(db, "SELECT to_regclass('public.alembic_version') IS NOT NULL;") == 't'
    report('schema matches', has_head and sql(db,'SELECT version_num FROM public.alembic_version;') == HEAD)
    report('postgres major', int(sql(db,'SHOW server_version_num;'))//10000)
    report('database MiB', int(sql(db,'SELECT pg_database_size(current_database());'))//2**20)
    report('ordinary slots estimate',int(sql(db,"""SELECT current_setting('max_connections')::int
        - current_setting('superuser_reserved_connections')::int
        - coalesce(current_setting('reserved_connections',true),'0')::int
        - count(*) FROM pg_stat_activity WHERE backend_type='client backend';""")))
    report('non-loopback DB sessions', external_sessions(db))
    role = env.get('DATABASE_USERNAME','')
    privileged = sql(db, f"""
        SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls
        FROM pg_roles WHERE rolname='{role}';
    """) if re.fullmatch(r'[a-zA-Z_][a-zA-Z_0-9-]{0,62}',role) else ''
    report('old login privileged', {'t': 'yes', 'f': 'no'}.get(privileged, 'unknown'))
    for port in ('5432','8000'):
        listeners = [row.split()[3] for row in call(['ss','-H','-ltn','sport = :'+port]).splitlines()]
        scope = 'loopback only' if all(addr in ('127.0.0.1:'+port, '[::1]:'+port) for addr in listeners) else 'non-loopback'
        report('listener '+port, scope if listeners else 'absent')
    report('broad UFW rules', ', '.join(broad_rules()) or 'none matched')
    report('UFW IPv6 enabled', bool(re.search(r'(?m)^IPV6=yes\s*$',Path('/etc/default/ufw').read_text())))
    report('previous release directory present', BASE.exists())
    print('VORTEX: end')


def contain(db):
    fd = current_env()
    check(input('Confirmed independent recovery and no other file consumers? Type PROTECT: ') == 'PROTECT',
          'authorization absent')
    os.fchmod(fd, 0o600)
    os.close(fd)
    print('Existing service-owned environment restricted to 0600.')
    forms = broad_rules()
    check(re.search(r'(?m)^IPV6=yes\s*$',Path('/etc/default/ufw').read_text()),'review IPv6 filtering')
    check(external_sessions(db) == 0,'active external database clients. Preserve their access and review manually')
    for form in forms:
        port = form.split('/')[0]
        print('Exact unrestricted UFW rule:', form)
        check(input('No direct clients including idle jobs, or scoped rules tested? Type CLOSE '+port+': ') == 'CLOSE '+port,
              'no change to this rule')
        check(form in broad_rules() and external_sessions(db)==0, 'firewall or sessions changed')
        if port=='8000':
            check(not call(['ss','-Htn','state','established','sport = :8000']),
                  'active upstream sessions. Recheck when idle or review privately')
        call(['ufw','--dry-run','delete','allow',form])
        call(['ufw','delete','allow',form])
        check(form not in broad_rules(), 'rule still matches')
        print('Removed only broad rule',form)
    print('Confirm other UFW rules and provider firewall privately. No API or DB restart.')


def runtime(env, db):
    target = Path('/etc/vortex/api.env')
    check(not target.exists() and not target.is_symlink(), 'candidate env already exists')
    check(sql(db, 'SELECT version_num FROM public.alembic_version;') == HEAD, 'schema mismatch')
    check(env.get('ALGORITHM') in {'HS256','HS384','HS512'}, 'review JWT algorithm first')
    check(0 < int(env['ACCESS_TOKEN_EXPIRE_MINUTES']), 'review token expiry')
    check(sql(db, "SELECT count(*) FROM pg_roles WHERE rolname='vortex_runtime';") == '0',
          'role already exists. Do not reuse an unknown role')
    check(input('Approved backup restored and verified? Type RESTORED: ') == 'RESTORED', 'approval absent')
    names = ', '.join('public.'+name for name in TABLES)
    # Grant only app DML. No schema owner, DDL, replication, or role administration.
    query = f"""
    BEGIN;
    CREATE ROLE {ROLE} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    GRANT CONNECT ON DATABASE "{db}" TO {ROLE};
    GRANT USAGE ON SCHEMA public TO {ROLE};
    GRANT SELECT, INSERT, UPDATE, DELETE ON {names} TO {ROLE};
    SELECT format('GRANT USAGE, SELECT ON SEQUENCE %s TO {ROLE}',seq::regclass)
    FROM (SELECT pg_get_serial_sequence('public.' || table_name, column_name) AS seq
          FROM information_schema.columns WHERE table_schema='public'
          AND table_name IN ({','.join(repr(t) for t in TABLES)})) s WHERE seq IS NOT NULL
    \\gexec
    SELECT 1 / CASE WHEN has_schema_privilege('{ROLE}','public','CREATE') THEN 0 ELSE 1 END;
    """
    # Separate transaction checked before any grant becomes permanent.
    sql(db, query+'\nCOMMIT;')
    set_password(db)
    finish_env(env, db)


def set_password(db):
    check(sql(db, "SELECT count(*) FROM pg_authid WHERE rolname='vortex_runtime' AND rolpassword IS NULL AND NOT rolsuper;")=='1',
          'runtime role already has credentials or needs separate review')
    print('Enter the fresh database password twice at the hidden psql prompts.')
    check(sp.run(psql(db)+['-c',r'\password vortex_runtime'], cwd='/').returncode==0,
          'role exists without confirmed password. Stop and review')
    check(sql(db, "SELECT count(*) FROM pg_authid WHERE rolname='vortex_runtime' AND rolpassword IS NOT NULL;")=='1',
          'password was not set. Use resume-role only after private review')


def finish_env(env, db):
    target = Path('/etc/vortex/api.env')
    check(not target.exists() and not target.is_symlink(), 'refusing to overwrite settings')
    check(sql(db, """SELECT count(*) FROM pg_roles r WHERE rolname='vortex_runtime'
        AND rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
        AND NOT has_schema_privilege(rolname,'public','CREATE')
        AND NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member=r.oid);""")=='1','unsafe role')
    password = getpass.getpass('Re-enter new runtime DB password: ')
    mail = getpass.getpass('Approved replacement Resend sending key: ')
    check(re.fullmatch('[A-Za-z0-9_-]{32,}',password) and password != env['DATABASE_PASSWORD'],
          'use a new random URL-safe DB password, 32+ characters')
    check(re.fullmatch(r're_[A-Za-z0-9_.-]{15,}', mail)
          and mail not in (password, env.get('DATABASE_PASSWORD'), env.get('SECRET_KEY'),
                           env.get('EMAIL_PASSWORD'), env.get('RESEND_API_KEY')),
          'use a dedicated replacement Resend sending key')
    check(env.get('ALGORITHM') in {'HS256','HS384','HS512'} and int(env['ACCESS_TOKEN_EXPIRE_MINUTES'])>0,
          'review JWT settings')
    cfg = dict(DATABASE_HOSTNAME='127.0.0.1', DATABASE_PORT='5432', DATABASE_NAME=db,
               DATABASE_USERNAME=ROLE, DATABASE_PASSWORD=password, SECRET_KEY=secrets.token_hex(64),
               ALGORITHM=env['ALGORITHM'], ACCESS_TOKEN_EXPIRE_MINUTES=str(int(env['ACCESS_TOKEN_EXPIRE_MINUTES'])),
               RESEND_API_KEY=mail, EMAIL_USERNAME='', EMAIL_PASSWORD='',
               API_URL='https://api.emberlylife.net', FRONTEND_URL='https://emberlylife.net',
               REQUIRE_LIVE_SETTINGS='true', ALLOW_LOCAL_MEDIA='false')
    host = input('Confirmed HTTPS frontend: type APEX or WWW: ')
    check(host in ('APEX','WWW'), 'confirm frontend URL')
    if host == 'WWW':
        cfg['FRONTEND_URL']='https://www.emberlylife.net'
    result = call(['psql','-XqAtw','-v','ON_ERROR_STOP=1','-h','127.0.0.1','-p','5432',
                   '-U',ROLE,'-d',db,'-c',counts()],
                  env={'PATH':'/usr/bin:/bin','PGPASSWORD':password,'PGOPTIONS':'-c default_transaction_read_only=on'})
    check(len(result.splitlines())==len(TABLES),'runtime table read failed')
    target.parent.mkdir(mode=0o700,exist_ok=True)
    check(not target.parent.is_symlink() and target.parent.stat().st_uid==0 and
          target.parent.stat().st_mode & 0o077 == 0,'unsafe configuration directory')
    write(target, ''.join(f'{k}={v}\n' for k,v in cfg.items()))
    print('New root-only settings prepared. Existing API unchanged.')


if __name__=='__main__':
    os.umask(0o077)
    warnings.simplefilter('error', getpass.GetPassWarning)
    check(os.geteuid()==0, 'use a trusted root connection')
    try:
        action = sys.argv[1]
        check(len(sys.argv) == (4 if action == 'inspect-backup' else 2), 'unexpected arguments')
        if action not in ('inventory', 'inspect-backup'):
            check(sys.stdin.isatty() and BASE.is_dir() and not BASE.is_symlink()
                  and BASE.stat().st_uid == 0 and BASE.stat().st_mode & 0o077 == 0,
                  'use a private root terminal and protected kit directory')
        env, db = api()
        if action == 'inventory':
            inventory(env, db)
        elif action == 'inspect-backup':
            check(not sys.stdout.isatty() and sys.argv[3] == 'pipe', 'use the recovery helper')
            inspect_backup(db, sys.argv[2])
        elif action == 'contain':
            contain(db)
        elif action == 'backup':
            backup(db)
        elif action == 'role':
            runtime(env, db)
        elif action == 'resume-role':
            set_password(db)
            finish_env(env,db)
        elif action == 'finish-env':
            finish_env(env, db)
        else:
            raise SystemExit('Unknown command')
    except Exception:
        sys.exit('STOP: operation incomplete. Inspect privately. No automatic retries.')
