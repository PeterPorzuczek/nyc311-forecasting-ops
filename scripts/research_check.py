import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import distributions
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
from urllib.parse import urlparse
from uuid import uuid4
import xml.etree.ElementTree as ET

import psutil

from scripts.runtime import application_command


ROOT = Path(__file__).resolve().parents[1]


def repository_identity(path):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(path), *args], stderr=subprocess.DEVNULL)

    files = sorted(set(git('ls-files', '--cached', '--others', '--exclude-standard', '-z').split(b'\0')) - {b''})
    tree = hashlib.sha256()
    for name in files:
        source = path / os.fsdecode(name)
        tree.update(name + b'\0')
        tree.update(hashlib.sha256(source.read_bytes()).digest() if source.is_file() else b'missing')
    return {'commit': git('rev-parse', 'HEAD').decode().strip(),
            'dirty': bool(git('status', '--porcelain')), 'working_tree_sha256': tree.hexdigest(),
            'dependency_lock_sha256': hashlib.sha256((path / 'requirements.lock').read_bytes()).hexdigest()}


def test_environment(mongo_uri, mongod):
    env = {key: value for key, value in os.environ.items()
           if not key.startswith('MONGO_') and key not in ('REQUIRE_MONGO_TESTS', 'MONGOD_TEST_BIN')}
    env.update(PYTHONUTF8='1', PYTHONUNBUFFERED='1')
    if mongo_uri:
        parsed = urlparse(mongo_uri)
        if (parsed.scheme != 'mongodb' or parsed.hostname not in ('localhost', '127.0.0.1', '::1')
                or parsed.username or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment):
            raise ValueError('Use a local Mongo test service without credentials, database or query parameters')
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            raise ValueError('Invalid Mongo port')
        env.update(MONGO_TEST_URI=mongo_uri, MONGO_TEST_DB_NAME='nyc311_test_research_' + uuid4().hex[:24],
                   REQUIRE_MONGO_TESTS='1')
        if mongod:
            env['MONGOD_TEST_BIN'] = str(Path(mongod).resolve())
    return env


def run_check(name, command, cwd, output, env, timeout=900, junit=None):
    log = Path(output) / (name + '.log')
    started = time.monotonic()
    owner_token = uuid4().hex
    child_env = {**env, 'NYC311_RESEARCH_CHECK_OWNER': owner_token}
    result = {'name': name, 'command': [str(arg) for arg in command], 'log': log.name, 'status': 'failed'}
    try:
        with log.open('w', encoding='utf-8') as stream:
            with subprocess.Popen(command, cwd=cwd, env=child_env, stdout=stream, stderr=subprocess.STDOUT) as process:
                try:
                    result['returncode'] = process.wait(timeout=timeout)
                    result['status'] = 'passed' if process.returncode == 0 else 'failed'
                except subprocess.TimeoutExpired:
                    result['reason'] = 'timeout'
                    try:
                        parent = psutil.Process(process.pid)
                        family = [*parent.children(recursive=True), parent]
                    except psutil.NoSuchProcess:
                        family = []
                    for member in psutil.process_iter():
                        try:
                            if member.environ().get('NYC311_RESEARCH_CHECK_OWNER') == owner_token:
                                family.append(member)
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass
                    family = list({member.pid: member for member in family}.values())
                    for member in reversed(family):
                        try:
                            member.terminate()
                        except psutil.NoSuchProcess:
                            pass
                    _, alive = psutil.wait_procs(family, timeout=3)
                    for member in alive:
                        try:
                            member.kill()
                        except psutil.NoSuchProcess:
                            pass
                    psutil.wait_procs(alive, timeout=3)
                    result['returncode'] = process.wait(timeout=5)
    except OSError as exc:
        result['reason'] = type(exc).__name__
    if junit:
        try:
            root = ET.parse(junit).getroot()
            suites = [root] if root.tag == 'testsuite' else list(root.findall('testsuite'))
            counts = {key: sum(int(suite.attrib.get(key, 0)) for suite in suites)
                      for key in ('tests', 'failures', 'errors', 'skipped')}
            result.update(junit=Path(junit).name, tests=counts)
            if counts['failures'] or counts['errors'] or not counts['tests']:
                result['status'] = 'failed'
            elif counts['skipped'] and result['status'] == 'passed':
                result['status'] = 'passed_with_skips'
        except (OSError, ET.ParseError, ValueError):
            result.update(status='failed', junit_status='missing_or_invalid')
            result.setdefault('reason', 'missing_or_invalid_junit')
    result['duration_seconds'] = round(time.monotonic() - started, 3)
    return result


def finish_report(report, final_repositories):
    report['final_repositories'] = final_repositories
    changed = report['repositories'] != final_repositories
    failed = any(check['status'] == 'failed' for check in report['checks'])
    skipped = any(check['status'] == 'passed_with_skips' for check in report['checks'])
    report['status'] = 'failed' if failed or changed else 'passed_with_skips' if skipped else 'passed'
    if changed:
        report['reason'] = 'repository_changed_during_checks'
    if report.get('strict_release') and (skipped or any(item['dirty'] for item in final_repositories.values())):
        report['status'] = 'failed'
        report['reason'] = 'release_requires_clean_repositories_and_no_skips'
    report['finished_at'] = datetime.now(timezone.utc).isoformat()


def example_command(app, source, output):
    command = [sys.executable, *application_command(app, 'example'), '--output', str(output)]
    if source:
        source = Path(source).resolve()
        for option, name in (('--events', 'events.csv'), ('--coverage', 'coverage.json')):
            path = source / name
            if not path.is_file():
                raise FileNotFoundError(path)
            command.extend([option, str(path)])
    return command


def main():
    parser = argparse.ArgumentParser(description='Collect reproducible research checks for both repositories')
    parser.add_argument('--app-path', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--mongo-uri')
    parser.add_argument('--mongod', type=Path)
    parser.add_argument('--event-example', type=Path)
    parser.add_argument('--strict-release', action='store_true')
    args = parser.parse_args()
    if args.strict_release and not args.mongo_uri:
        parser.error('--strict-release requires --mongo-uri and all native tests')
    app, output = args.app_path.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    env = test_environment(args.mongo_uri, args.mongod)
    report = {'schema_version': 'research-checks-v1', 'status': 'running', 'started_at': datetime.now(timezone.utc).isoformat(),
              'python': platform.python_version(), 'platform': platform.platform(),
              'repositories': {'application': repository_identity(app), 'operations': repository_identity(ROOT)},
              'environment_packages': sorted({f"{item.metadata['Name']}=={item.version}" for item in distributions()}),
              'native_mongo_requested': bool(args.mongo_uri),
              'strict_release': args.strict_release,
              'scope': 'Local tests and offline examples. Does not validate live Jenkins or production data.',
              'checks': []}

    def record(name, command, cwd, junit=None):
        print('Running ' + name, flush=True)
        result = run_check(name, command, cwd, output, env, junit=junit)
        report['checks'].append(result)
        (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(name + ': ' + result['status'], flush=True)

    record('example', example_command(app, None, output / 'example'), app)
    if args.event_example:
        record('event-example', example_command(app, args.event_example, output / 'event-example'), app)
    for name, checkout in (('application', app), ('operations', ROOT)):
        junit = output / (name + '-junit.xml')
        record(name, [sys.executable, '-m', 'pytest', '-q', '--junitxml=' + str(junit)], checkout, junit)
        record(name + '-lint', [sys.executable, '-m', 'ruff', 'check', '.'], checkout)
    record('frontend', [shutil.which('node') or 'node', '--test',
                        *[str(path) for path in sorted((app / 'tests').glob('test_*.mjs'))]], app)
    finish_report(report, {'application': repository_identity(app), 'operations': repository_identity(ROOT)})
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    hashes = {path.relative_to(output).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in sorted(output.rglob('*')) if path.is_file()}
    (output / 'SHA256SUMS.json').write_text(json.dumps(hashes, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': report['status'], 'report': str(output / 'report.json')}))
    return 1 if report['status'] == 'failed' else 0


if __name__ == '__main__':
    raise SystemExit(main())
