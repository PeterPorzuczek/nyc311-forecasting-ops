import json
from pathlib import Path
import subprocess
import sys

import pytest

from scripts import runtime


def test_failed_runtime_setup_cannot_leave_previous_success_evidence(tmp_path, monkeypatch):
    app = tmp_path / 'app'
    artifacts = app / 'artifacts'
    artifacts.mkdir(parents=True)
    for name in ('refresh-fetch.json', 'verification.json', 'app-commit.txt', 'snapshot-id.txt'):
        (artifacts / name).write_text('previous successful build')
    preserved = artifacts / 'unrelated.txt'
    preserved.write_text('keep')
    monkeypatch.setattr(sys, 'argv', ['runtime', 'fetch', '--app-path', str(app)])

    def fail_setup(path):
        raise RuntimeError('setup failed')

    monkeypatch.setattr(runtime, 'prepare', fail_setup)
    with pytest.raises(RuntimeError, match='setup failed'):
        runtime.main()
    assert not (artifacts / 'verification.json').exists()
    assert not (artifacts / 'app-commit.txt').exists()
    assert preserved.read_text() == 'keep'


@pytest.mark.parametrize('failed_check', [False, True])
@pytest.mark.parametrize('unified', [False, True])
def test_post_model_fetch_checks_after_refresh_and_propagates_failure(tmp_path, monkeypatch, failed_check, unified):
    app = tmp_path / 'app'
    app.mkdir()
    (app / ('main.py' if unified else 'main_refresh.py')).touch()
    output = app / 'artifacts'
    output.mkdir()
    config = app / 'config.json'
    config.write_text('{}')
    env = {'FETCH_MODE': 'verify', 'SNAPSHOT_ID': 'source-snapshot', 'EXPECTED_RUN_ID': 'model-run'}
    monkeypatch.setattr(runtime, 'prepare', lambda path: (Path(sys.executable), tmp_path, config, env))
    monkeypatch.setattr(sys, 'argv', ['runtime', 'fetch', '--app-path', str(app)])
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        assert command[1] == ('main.py' if unified else 'main_refresh.py')
        assert kwargs['check'] is True
        if command[2] == 'fetch':
            (output / 'refresh-fetch.json').write_text(json.dumps({'snapshot_id': 'source-snapshot'}))
        else:
            assert command[2] == 'verify'
            assert command[command.index('--snapshot-id') + 1] == 'source-snapshot'
            assert command[command.index('--forecast-run-id') + 1] == 'model-run'
            if failed_check:
                raise subprocess.CalledProcessError(4, command)

    monkeypatch.setattr(runtime.subprocess, 'run', run)
    monkeypatch.setattr(runtime.subprocess, 'check_output', lambda *args, **kwargs: 'a' * 40)
    if failed_check:
        with pytest.raises(subprocess.CalledProcessError):
            runtime.main()
        assert not (output / 'app-commit.txt').exists()
    else:
        runtime.main()
        assert (output / 'snapshot-id.txt').read_text() == 'source-snapshot'
    assert [command[2] for command in calls] == ['fetch', 'verify']


def test_model_receives_the_snapshot_from_upstream(tmp_path, monkeypatch):
    app = tmp_path / 'app'
    app.mkdir()
    output = app / 'artifacts'
    output.mkdir()
    config = app / 'config.json'
    config.write_text('{}')
    env = {'SNAPSHOT_ID': 'upstream-snapshot', 'RUN_ID': 'requested-run', 'TRAINING_POLICY': 'reuse'}
    monkeypatch.setattr(runtime, 'prepare', lambda path: (Path(sys.executable), tmp_path, config, env))
    monkeypatch.setattr(sys, 'argv', ['runtime', 'model', '--app-path', str(app)])

    def run(command, **kwargs):
        assert command[command.index('--snapshot-id') + 1] == env['SNAPSHOT_ID']
        assert command[command.index('--run-id') + 1] == env['RUN_ID']
        (output / 'refresh-model.json').write_text(json.dumps({'prediction': {
            'run_id': 'requested-run', 'snapshot_id': 'upstream-snapshot'}}))

    monkeypatch.setattr(runtime.subprocess, 'run', run)
    monkeypatch.setattr(runtime.subprocess, 'check_output', lambda *args, **kwargs: 'a' * 40)
    runtime.main()
    assert (output / 'run-id.txt').read_text() == 'requested-run'
    assert (output / 'snapshot-id.txt').read_text() == 'upstream-snapshot'


@pytest.mark.parametrize('mode,forced', [('ingest', 'true'), ('ingest', 'false'), ('verify', 'true')])
def test_force_refresh_is_explicit_and_never_used_for_verification(tmp_path, monkeypatch, mode, forced):
    app = tmp_path / 'app'
    app.mkdir()
    (app / 'main.py').touch()
    output = app / 'artifacts'
    output.mkdir()
    config = app / 'config.json'
    config.write_text('{}')
    env = {'FETCH_MODE': mode, 'FORCE_REFRESH': forced, 'SNAPSHOT_ID': 'snapshot', 'EXPECTED_RUN_ID': 'run'}
    monkeypatch.setattr(runtime, 'prepare', lambda path: (Path(sys.executable), tmp_path, config, env))
    monkeypatch.setattr(sys, 'argv', ['runtime', 'fetch', '--app-path', str(app)])
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        (output / 'refresh-fetch.json').write_text(json.dumps({'snapshot_id': 'snapshot'}))

    monkeypatch.setattr(runtime.subprocess, 'run', run)
    monkeypatch.setattr(runtime.subprocess, 'check_output', lambda *args, **kwargs: 'a' * 40)
    if mode == 'verify' and forced == 'true':
        with pytest.raises(ValueError, match='FORCE_REFRESH'):
            runtime.main()
        assert not calls
    else:
        runtime.main()
        assert ('--force-refresh' in calls[0]) is (forced == 'true')


@pytest.mark.parametrize('exhausted', [False, True])
def test_transient_fetch_resumes_original_run_and_never_publishes_failed_evidence(tmp_path, monkeypatch, exhausted):
    app = tmp_path / 'app'
    app.mkdir()
    (app / 'main.py').touch()
    output = app / 'artifacts'
    output.mkdir()
    config = app / 'config.json'
    config.write_text('{}')
    env = {'FETCH_MODE': 'ingest', 'FORCE_REFRESH': 'true'}
    monkeypatch.setattr(runtime, 'prepare', lambda path: (Path(sys.executable), tmp_path, config, env))
    monkeypatch.setattr(sys, 'argv', ['runtime', 'fetch', '--app-path', str(app)])
    monkeypatch.setattr(runtime.subprocess, 'check_output', lambda *args, **kwargs: 'a' * 40)
    sleeps, calls = [], []
    monkeypatch.setattr(runtime.time, 'sleep', sleeps.append)

    def run(command, **kwargs):
        calls.append(list(command))
        if len(calls) > 1:
            assert command[command.index('--run-id') + 1] == 'failed-source-refresh'
        if exhausted or len(calls) == 1:
            (output / 'refresh-fetch.json').write_text(json.dumps({
                'status': 'failed', 'retryable': True, 'stage': 'fetch', 'run_id': 'failed-source-refresh'}))
            raise subprocess.CalledProcessError(75, command)
        (output / 'refresh-fetch.json').write_text(json.dumps({'snapshot_id': 'recovered-snapshot'}))

    monkeypatch.setattr(runtime.subprocess, 'run', run)
    if exhausted:
        with pytest.raises(subprocess.CalledProcessError):
            runtime.main()
        assert len(calls) == 3 and sleeps == [120, 300]
        assert not (output / 'snapshot-id.txt').exists()
        assert not (output / 'app-commit.txt').exists()
    else:
        runtime.main()
        assert len(calls) == 2 and sleeps == [120]
        assert (output / 'snapshot-id.txt').read_text() == 'recovered-snapshot'


@pytest.mark.parametrize('code,failure', [
    (4, {'status': 'failed', 'retryable': False, 'stage': 'fetch', 'run_id': 'quality'}),
    (75, {'status': 'failed', 'retryable': True, 'stage': 'model', 'run_id': 'other-stage'}),
    (75, {'status': 'failed', 'retryable': True, 'stage': 'fetch', 'run_id': '../invalid'}),
])
def test_fetch_does_not_retry_quality_or_invalid_failure_identity(tmp_path, monkeypatch, code, failure):
    app = tmp_path / 'app'
    app.mkdir()
    (app / 'main.py').touch()
    output = app / 'artifacts'
    output.mkdir()
    config = app / 'config.json'
    config.write_text('{}')
    monkeypatch.setattr(runtime, 'prepare', lambda path: (Path(sys.executable), tmp_path, config, {'FETCH_MODE': 'ingest'}))
    monkeypatch.setattr(sys, 'argv', ['runtime', 'fetch', '--app-path', str(app)])
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        (output / 'refresh-fetch.json').write_text(json.dumps(failure))
        raise subprocess.CalledProcessError(code, command)

    monkeypatch.setattr(runtime.subprocess, 'run', run)
    with pytest.raises(subprocess.CalledProcessError):
        runtime.main()
    assert len(calls) == 1


@pytest.mark.parametrize('report', [None, 'not json', '[]', json.dumps({
    'status': 'failed', 'retryable': True, 'stage': 'fetch', 'run_id': 'different-run'})])
def test_fetch_rejects_missing_or_mismatched_resume_evidence(tmp_path, monkeypatch, report):
    output = tmp_path / 'fetch.json'
    output.write_text(json.dumps({
        'status': 'failed', 'retryable': True, 'stage': 'fetch', 'run_id': 'original-run'}))
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if report is not None:
            output.write_text(report)
        raise subprocess.CalledProcessError(75, command)

    monkeypatch.setattr(runtime.subprocess, 'run', run)
    with pytest.raises(subprocess.CalledProcessError):
        runtime.run_fetch(['python', 'main.py', 'fetch', '--run-id', 'original-run'], tmp_path, {}, output)
    assert len(calls) == 1
