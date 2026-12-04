"""Adapt only service startup/listeners in a private runtime image copy.

No product data, application business logic, task instructions, or checkers are edited.
All services run as the allocation owner; no UID/GID mappings or host privileges change.
"""
import hashlib
import json
import os
from pathlib import Path
import socket


def main():
    root = Path(__file__).resolve().parents[2]
    job = os.environ['SLURM_JOB_ID']
    work = Path((root / f'.runtime/sites/debug-work-{job}.txt').read_text().strip())
    assert str(work).startswith(f'/scratch/yutengz-multitab-debug-{job}.')
    image = work / 'rootfs'
    assert (work / 'extracted.ok').is_file()
    for port in (7770, 9000, 3306, 6379, 9200, 9300, 2525, 1088):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', port))
    changes = []

    def edit(name, replacements):
        path = image / name
        old = path.read_text()
        new = old
        for before, after in replacements:
            if before not in new and after not in new:
                raise ValueError(f'Unexpected runtime configuration: {name}')
            new = new.replace(before, after)
        path.write_text(new)
        changes.append({'path': name, 'before_sha256': hashlib.sha256(old.encode()).hexdigest(),
                        'after_sha256': hashlib.sha256(new.encode()).hexdigest()})

    edit('etc/nginx/conf.d/default.conf', [('listen 80;', 'listen 127.0.0.1:7770;'),
         ('listen [::]:80 ipv6only=on default_server;', '# IPv6 listener disabled in isolated pilot')])
    edit('etc/nginx/nginx.conf', [('user  nginx;', '# Run workers as the allocation owner'),
                                 ('worker_processes  10;', 'worker_processes  2;')])
    edit('usr/local/etc/php-fpm.d/zz-docker.conf', [('listen = 9000', 'listen = 127.0.0.1:9000')])
    for directory in ('run/mysqld', 'run/nginx', 'var/tmp/nginx/client_body', 'var/log', 'var/lib/mysql', 'var/lib/mysql-tmp'):
        (image / directory).mkdir(parents=True, exist_ok=True)
    commands = {
        'mysqld': 'mysqld --tmpdir=/var/lib/mysql-tmp --bind-address=127.0.0.1 --port=3306 --socket=/run/mysqld/mysqld.sock --pid-file=/run/mysqld/mysqld.pid',
        'php-fpm': 'php-fpm --nodaemonize --fpm-config /usr/local/etc/php-fpm.conf',
        'nginx': 'nginx -c /etc/nginx/nginx.conf',
        'redis': 'redis-server --bind 127.0.0.1 --protected-mode yes',
        'elasticsearch': 'elasticsearch -Enetwork.host=127.0.0.1 -Ehttp.port=9200 -Etransport.port=9300 -Ediscovery.type=single-node',
        'mailcatcher': 'mailcatcher --foreground --ip=127.0.0.1 --smtp-port=2525 --http-port=1088',
    }
    conf = '[supervisord]\nnodaemon=true\npidfile=/run/supervisord-pilot.pid\nlogfile=/var/log/supervisord-pilot.log\n'
    for i, (name, command) in enumerate(commands.items(), 1):
        conf += (f'\n[program:{name}]\ncommand={command}\ndirectory=/var/www/html\n'
                 f'priority={i}\nautostart=true\nautorestart=unexpected\nstartretries=3\n'
                 'stopasgroup=true\nkillasgroup=true\nstdout_logfile=/dev/stdout\nstdout_logfile_maxbytes=0\n'
                 'stderr_logfile=/dev/stderr\nstderr_logfile_maxbytes=0\n')
        if name == 'elasticsearch':
            conf += 'environment=ES_JAVA_HOME="/usr",ES_JAVA_OPTS="-Xms512m -Xmx512m"\n'
    (image / 'etc/supervisord-pilot.conf').write_text(conf)
    report = {'stage': 'runtime_adapted_not_validated', 'job': job, 'changes': changes,
              'commands': commands, 'image_digest': 'sha256:3e8cb9b945ea9b1c94ab26dba53e8d12dd0406abbf4bf686fd3bb2b6a5908feb',
              'notes': 'Same app and data; ordinary-user services and loopback high ports. Cron and environment-control '
                       'HTTP server omitted for the initial direct-product pilot. Mail transport and env-control init '
                       'must be checked before accepting customer-registration validation.'}
    dest = root / f'results/training_v1/runtime-adaptation-{job}.json'
    dest.write_text(json.dumps(report, indent=2))
    print(str(work), flush=True)


if __name__ == '__main__':
    main()
