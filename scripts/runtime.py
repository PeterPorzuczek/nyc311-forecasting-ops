import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import venv


ROOT = Path(__file__).resolve().parents[1]


def home_dir():
    if os.environ.get('NYC311_HOME'):
        return Path(os.environ['NYC311_HOME']).expanduser().resolve()
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'):
        return Path(os.environ['LOCALAPPDATA']) / 'nyc311'
    return Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local' / 'share')) / 'nyc311'


def python_in(directory):
    return Path(directory) / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def inside(directory, relative):
    directory = Path(directory).resolve()
    result = (directory / relative).resolve()
    if not result.is_relative_to(directory) or result == directory:
        raise ValueError('Path must stay inside its application directory')
    return result


@contextmanager
def exclusive_lock(path, timeout=600):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as stream:
        stream.seek(0, os.SEEK_END)
        if not stream.tell():
            stream.write(b'0')
            stream.flush()
        deadline = time.monotonic() + timeout
        while True:
            try:
                stream.seek(0)
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError('Timed out acquiring deployment lock') from None
                time.sleep(0.1)
        try:
            yield
        finally:
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def environment(home):
    env = dict(os.environ)
    database = env.get('MONGO_DB_NAME') or 'nyc311_forecasting'
    if not re.fullmatch(r'nyc311_[A-Za-z0-9_]+', database):
        raise ValueError('Expected an explicitly named NYC311 database')
    env.update(MONGO_URI='mongodb://127.0.0.1:27017', MONGO_DB_NAME=database,
               MODEL_ARTIFACT_DIR=str(home / 'models'), RUN_ARTIFACT_DIR=str(home / 'runs'),
               PYTHONUNBUFFERED='1', PYTHONUTF8='1')
    return env


def prepare(app):
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError('Python 3.12 required')
    app = Path(app).resolve()
    config = inside(app, os.environ.get('CONFIG_PATH') or 'config/production.json')
    if not config.is_file():
        raise FileNotFoundError('Missing application configuration')
    home = home_dir()
    env = environment(home)
    dependency_hash = hashlib.sha256((app / 'requirements.lock').read_bytes()
                                    + (ROOT / 'requirements.lock').read_bytes()).hexdigest()
    directory = home / 'runtime' / f'py312-{dependency_hash[:16]}'
    python = python_in(directory)
    with exclusive_lock(home / 'runtime' / 'setup.lock'):
        ready = directory / '.ready'
        if not ready.is_file() or ready.read_text() != dependency_hash or not python.is_file():
            venv.EnvBuilder(with_pip=True).create(directory)
            subprocess.run([str(python), '-m', 'pip', 'install', '--disable-pip-version-check',
                            '-r', str(app / 'requirements.lock'), '-r', str(ROOT / 'requirements.lock')], check=True)
            subprocess.run([str(python), '-m', 'pip', 'check'], check=True)
            ready.write_text(dependency_hash, encoding='utf-8')
    return python, home, config, env


def clear_evidence(app, action):
    if action in ('fetch', 'model'):
        directory = Path(app) / 'artifacts'
        names = ('refresh-fetch.json', 'refresh-model.json', 'verification.json',
                 'app-commit.txt', 'snapshot-id.txt', 'run-id.txt')
    elif action == 'front':
        directory, names = ROOT / 'artifacts', ('frontend.json',)
    else:
        return
    for name in names:
        inside(directory, name).unlink(missing_ok=True)


def application_command(app, task):
    if (Path(app) / 'main.py').is_file():
        return ['main.py', task]
    if task == 'front':
        return ['presentation/app.py']
    if task == 'example':
        return ['-m', 'scripts.research_example']
    if task in ('fetch', 'model', 'verify'):
        return ['main_refresh.py', task]
    raise ValueError('Unsupported application task')


def run_fetch(command, app, env, output):
    command = list(command)
    for attempt in range(3):
        output.unlink(missing_ok=True)
        try:
            subprocess.run(command, cwd=app, env=env, check=True)
            return
        except subprocess.CalledProcessError as exc:
            if exc.returncode != 75 or attempt == 2:
                raise
            try:
                failure = json.loads(output.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                raise exc
            if (not isinstance(failure, dict) or failure.get('status') != 'failed'
                    or failure.get('retryable') is not True or failure.get('stage') != 'fetch'):
                raise
            run_id = failure.get('run_id')
            if not isinstance(run_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', run_id):
                raise
            if '--run-id' in command:
                if command[command.index('--run-id') + 1] != run_id:
                    raise
            else:
                command.extend(['--run-id', run_id])
            delay = (120, 300)[attempt]
            print(json.dumps({'event': 'fetch_resume_scheduled', 'run_id': run_id,
                              'attempt': attempt + 2, 'wait_seconds': delay}), flush=True)
            time.sleep(delay)


def main():
    parser = argparse.ArgumentParser(description='Prepare runtime and run NYC311 operations')
    parser.add_argument('action', choices=['prepare', 'fetch', 'model', 'front'])
    parser.add_argument('--app-path', required=True, type=Path)
    args = parser.parse_args()
    app = args.app_path.resolve()
    clear_evidence(app, args.action)
    python, home, config, env = prepare(app)
    if args.action == 'prepare':
        print(json.dumps({'python': str(python), 'home': str(home)}))
    elif args.action == 'front':
        subprocess.run([str(python), '-m', 'scripts.frontend', '--app-path', str(app),
                        '--home', str(home), '--config', str(config.relative_to(app))],
                       cwd=ROOT, env=env, check=True)
    else:
        mode = env.get('FETCH_MODE') or 'ingest'
        if args.action == 'fetch' and mode not in ('ingest', 'verify'):
            raise ValueError('FETCH_MODE must be ingest or verify')
        if args.action == 'fetch' and mode == 'verify' and not (env.get('SNAPSHOT_ID') and env.get('EXPECTED_RUN_ID')):
            raise ValueError('Verification requires SNAPSHOT_ID and EXPECTED_RUN_ID')
        force_refresh = env.get('FORCE_REFRESH', 'false').lower() == 'true'
        if args.action == 'fetch' and mode == 'verify' and force_refresh:
            raise ValueError('FORCE_REFRESH is only available in ingest mode')
        output = app / 'artifacts' / f'refresh-{args.action}.json'
        command = [str(python), *application_command(app, args.action), '--config', str(config), '--output', str(output)]
        if args.action == 'fetch' and force_refresh:
            command.append('--force-refresh')
        if args.action == 'model':
            for key, option in [('TRAINING_POLICY', '--training-policy'), ('RUN_ID', '--run-id'), ('SNAPSHOT_ID', '--snapshot-id')]:
                if env.get(key):
                    command.extend([option, env[key]])
        if args.action == 'fetch':
            run_fetch(command, app, env, output)
        else:
            subprocess.run(command, cwd=app, env=env, check=True)
        result = json.loads(output.read_text(encoding='utf-8'))
        if args.action == 'fetch' and mode == 'verify':
            subprocess.run([str(python), *application_command(app, 'verify'), '--config', str(config),
                            '--snapshot-id', env['SNAPSHOT_ID'], '--forecast-run-id', env['EXPECTED_RUN_ID'],
                            '--output', str(output.parent / 'verification.json')], cwd=app, env=env, check=True)
        if args.action == 'model':
            (output.parent / 'run-id.txt').write_text(result['prediction']['run_id'], encoding='utf-8')
            snapshot_id = result['prediction']['snapshot_id']
        else:
            snapshot_id = result.get('snapshot_id') or result['ingestion']['snapshot_id']
        (output.parent / 'snapshot-id.txt').write_text(snapshot_id, encoding='utf-8')
        commit = subprocess.check_output(['git', '-C', str(app), 'rev-parse', 'HEAD'], text=True).strip()
        (output.parent / 'app-commit.txt').write_text(commit, encoding='utf-8')


if __name__ == '__main__':
    main()
