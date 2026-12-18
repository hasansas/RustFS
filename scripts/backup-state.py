#!/usr/bin/env python3
"""Cold snapshot RustFS named volumes and private configuration; briefly stops RustFS."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile


def main():
    root = Path(__file__).resolve().parents[1]
    compose = ['docker', 'compose', '--project-directory', str(root)]
    rendered = subprocess.run(compose + ['config', '--format', 'json'],
                              capture_output=True, text=True)
    if rendered.returncode:
        raise RuntimeError('Invalid Compose configuration; inspect with docker compose config --quiet.')
    config = json.loads(rendered.stdout)
    service = config['services']['rustfs']
    storage = {}
    for target in ['/data', '/logs']:
        mount = next(m for m in service['volumes'] if m['target'] == target)
        if mount['type'] != 'volume':
            raise RuntimeError('This snapshot helper expects the configured named volumes.')
        name = config['volumes'][mount['source']]['name']
        check = subprocess.run(['docker', 'volume', 'inspect', name], capture_output=True)
        if check.returncode:
            raise RuntimeError('Storage volume does not exist on the selected Docker engine.')
        storage[target] = name
    result = subprocess.run(compose + ['ps', '-q', 'rustfs'], capture_output=True, text=True, check=True)
    was_running = bool(result.stdout.strip())
    backups = root / 'backups'
    backups.mkdir(exist_ok=True, mode=0o700)
    backups.chmod(0o700)
    destination = backups / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    destination.mkdir(mode=0o700)
    try:
        if was_running:
            subprocess.run(compose + ['stop', 'rustfs'], check=True)
        command = ['docker', 'run', '--rm', '--network', 'none', '--user', '0:0',
                   '--entrypoint', '/bin/sh']
        for source, target in [(storage['/data'], '/source/data'), (storage['/logs'], '/source/logs')]:
            command += ['--mount', f'type=volume,src={source},dst={target},readonly']
        # Stream the volume archive through Docker stdout. No host bind mounts,
        # so backups also work without sharing the project path with Desktop.
        command += [service['image'], '-ec', 'tar -cf - -C /source data logs']
        archive_path = destination / 'state.tar.gz'
        fd = os.open(archive_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as output, tempfile.TemporaryFile() as errors:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors)
            try:
                with tarfile.open(fileobj=output, mode='w:gz') as archive:
                    with tarfile.open(fileobj=process.stdout, mode='r|') as incoming:
                        for member in incoming:
                            content = incoming.extractfile(member) if member.isfile() else None
                            archive.addfile(member, content)
                    if process.wait() != 0:
                        raise RuntimeError('Volume snapshot failed; the archive is not a valid backup.')
                    for name in ['docker-compose.yml', '.env', '.env.example', 'README.md',
                                 'PANDUAN-PENGGUNAAN.md', 'PANDUAN-INTEGRASI-API.md',
                                 'scripts', 'examples']:
                        archive.add(root / name, arcname='config/' + name)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                process.stdout.close()
        print('Snapshot created:', destination / 'state.tar.gz')
        print('Contains objects, IAM metadata, logs, and secrets. Keep private.')
    finally:
        if was_running:
            subprocess.run(compose + ['start', 'rustfs'], check=True)


if __name__ == '__main__':
    main()
