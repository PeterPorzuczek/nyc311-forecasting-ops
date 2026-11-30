import json
import os
from pathlib import Path
import subprocess
import sys

import psutil
import pytest


def test_verifier_records_real_process_failure_and_output(tmp_path):
    from scripts.research_check import run_check
    result = run_check('failure', [sys.executable, '-c', 'print("evidence"); raise SystemExit(7)'],
                       tmp_path, tmp_path, dict(os.environ), timeout=10)
    assert result['status'] == 'failed'
    assert result['returncode'] == 7
    assert 'evidence' in (tmp_path / result['log']).read_text()


@pytest.mark.parametrize('dirty, status', [(True, 'passed'), (False, 'passed_with_skips')])
def test_strict_release_evidence_rejects_dirty_or_skipped_checks(dirty, status):
    from scripts.research_check import finish_report
    repositories = {'application': {'dirty': dirty, 'commit': 'exact'}}
    report = {'strict_release': True, 'repositories': repositories, 'checks': [{'status': status}]}
    finish_report(report, repositories)
    assert report['status'] == 'failed'


def test_research_example_arguments_require_both_input_files(tmp_path):
    from scripts.research_check import example_command
    app = tmp_path / 'app'
    app.mkdir()
    (app / 'main.py').touch()
    source = tmp_path / 'data'
    source.mkdir()
    with pytest.raises(FileNotFoundError):
        example_command(app, source, tmp_path / 'output')
    for name in ('events.csv', 'coverage.json'):
        (source / name).write_text('input')
    command = example_command(app, source, tmp_path / 'output')
    assert command[1:3] == ['main.py', 'example']
    assert '--events' in command and '--coverage' in command


def test_verifier_does_not_call_skipped_tests_a_complete_pass(tmp_path):
    from scripts.research_check import run_check
    junit = tmp_path / 'test.xml'
    junit.write_text('<testsuites><testsuite tests="2" failures="0" errors="0" skipped="1"/></testsuites>')
    result = run_check('skips', [sys.executable, '-c', 'print("done")'],
                       tmp_path, tmp_path, dict(os.environ), timeout=10, junit=junit)
    assert result['status'] == 'passed_with_skips'
    assert result['tests']['skipped'] == 1


def test_verifier_records_timeout_and_partial_log(tmp_path):
    from scripts.research_check import run_check
    result = run_check('timeout', [sys.executable, '-c', 'import time; print("started", flush=True); time.sleep(10)'],
                       tmp_path, tmp_path, dict(os.environ), timeout=0.5)
    assert result['status'] == 'failed'
    assert result['reason'] == 'timeout'
    assert 'started' in (tmp_path / result['log']).read_text()


def test_missing_junit_cannot_be_success(tmp_path):
    from scripts.research_check import run_check
    result = run_check('missing', [sys.executable, '-c', 'pass'], tmp_path, tmp_path,
                       dict(os.environ), junit=tmp_path / 'missing.xml')
    assert result['status'] == 'failed'


def test_existing_output_directory_is_not_reused(tmp_path):
    sentinel = tmp_path / 'report.json'
    sentinel.write_text(json.dumps({'keep': True}))
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, '-m', 'scripts.research_check', '--app-path', str(tmp_path),
                             '--output', str(tmp_path)], cwd=root, capture_output=True, text=True, timeout=10)
    assert result.returncode != 0
    assert json.loads(sentinel.read_text()) == {'keep': True}


@pytest.mark.parametrize('uri', ['mongodb://example.com:27017', 'mongodb+srv://localhost',
                                'mongodb://user:secret@127.0.0.1', 'mongodb://localhost/production'])
def test_verifier_requires_an_explicit_local_test_service(uri):
    from scripts.research_check import test_environment
    with pytest.raises(ValueError):
        test_environment(uri, None)


def test_generated_database_leaves_room_for_native_fixture_suffix():
    from scripts.research_check import test_environment
    first = test_environment('mongodb://127.0.0.1:27017', None)['MONGO_TEST_DB_NAME']
    second = test_environment('mongodb://127.0.0.1:27017', None)['MONGO_TEST_DB_NAME']
    assert len(first + '_' + '0123456789') <= 63
    assert first != second


def test_timeout_stops_children_and_preserves_the_cause(tmp_path):
    from scripts.research_check import run_check
    pid_file = tmp_path / 'child.pid'
    program = (
        'import pathlib,subprocess,sys,time\n'
        'p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"])\n'
        f'pathlib.Path({str(pid_file)!r}).write_text(str(p.pid))\n'
        'time.sleep(30)\n'
    )
    result = run_check('child', [sys.executable, '-c', program], tmp_path, tmp_path,
                       dict(os.environ), timeout=1, junit=tmp_path / 'missing.xml')
    child = None
    try:
        pid = int(pid_file.read_text())
        try:
            child = psutil.Process(pid)
        except psutil.NoSuchProcess:
            pass
        assert child is None or not child.is_running() or child.status() == psutil.STATUS_ZOMBIE
        assert result['reason'] == 'timeout'
        assert result['junit_status'] == 'missing_or_invalid'
    finally:
        if child is not None and child.is_running():
            child.kill()
            child.wait(timeout=5)


def test_changed_source_cannot_produce_a_passing_report(tmp_path):
    from scripts.research_check import finish_report, repository_identity
    (tmp_path / 'requirements.lock').write_text('')
    for args in (['init'], ['add', '.'], ['-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-m', 'fixture']):
        subprocess.run(['git', '-C', str(tmp_path), *args], check=True, capture_output=True)
    before = repository_identity(tmp_path)
    (tmp_path / 'new_source.py').write_text('value = 1\n')
    report = {'repositories': {'application': before}, 'checks': [{'status': 'passed'}]}
    finish_report(report, {'application': repository_identity(tmp_path)})
    assert report['status'] == 'failed'
    assert report['reason'] == 'repository_changed_during_checks'


def test_timeout_stops_a_fixture_after_its_launcher_exits(tmp_path):
    from scripts.research_check import run_check
    pid_file = tmp_path / 'orphan.pid'
    launcher = (
        'import pathlib,subprocess,sys\n'
        'p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"])\n'
        f'pathlib.Path({str(pid_file)!r}).write_text(str(p.pid))\n'
    )
    program = f'import subprocess,sys,time\nsubprocess.run([sys.executable,"-c",{launcher!r}],check=True)\ntime.sleep(30)'
    result = run_check('orphan', [sys.executable, '-c', program], tmp_path, tmp_path,
                       dict(os.environ), timeout=1)
    child = None
    try:
        pid = int(pid_file.read_text())
        try:
            child = psutil.Process(pid)
        except psutil.NoSuchProcess:
            pass
        assert child is None or not child.is_running() or child.status() == psutil.STATUS_ZOMBIE
        assert result['reason'] == 'timeout'
    finally:
        if child is not None and child.is_running():
            child.kill()
            child.wait(timeout=5)
