import hashlib
import json
import subprocess
from datetime import date

import pytest


def setup(tmp_path, monkeypatch, fail=False, mismatch=False):
    from scripts import github_cycle
    app = tmp_path / 'app'
    app.mkdir()
    (app / 'examples').mkdir()
    for name in ['github_categories_policy.json', 'github_level_experiment.json']:
        (app / 'examples' / name).write_text('{}')
    (app / 'examples/github_repositories.json').write_text('["a/b"]')
    monkeypatch.setattr(github_cycle, 'source_identity', lambda p: {'commit': 'exact', 'dirty': False})
    monkeypatch.setattr(github_cycle, 'utc_today', lambda: date(2026, 12, 1))

    def execute(command, **kwargs):
        output = command[command.index('--output') + 1]
        from pathlib import Path
        output = Path(output)
        output.mkdir()
        if 'export-github' in command:
            assert '--category-policy' not in command
            data = b'event_id,created_at,area,category\n'
            (output / 'events.csv').write_bytes(data)
            coverage = json.dumps({'categories': ['issue'], 'groups': [['a/b', 'issue']]}).encode()
            (output / 'coverage.json').write_bytes(coverage)
            (output / 'fetch_manifest.json').write_text(json.dumps({'events_sha256': hashlib.sha256(data).hexdigest(),
                'coverage_sha256': hashlib.sha256(coverage).hexdigest()}))
        else:
            if fail:
                raise subprocess.CalledProcessError(1, command)
            (output / 'index.html').write_text('completed output')
            (output / 'report.json').write_text(json.dumps({'application_commit': 'exact', 'application_working_tree_dirty': False,
                'input_sha256': 'wrong' if mismatch is True else hashlib.sha256(b'event_id,created_at,area,category\n').hexdigest(),
                'coverage_sha256': hashlib.sha256((output.parent / 'input/coverage.json').read_bytes()).hexdigest(),
                'forecasts': [{'date': '2026-12-01' if mismatch == 'target' else '2026-12-02'}],
                'selection': {'selected_model': 'rolling_mean28'}}))
            if mismatch == 'coverage':
                path = output.parent / 'input/coverage.json'
                coverage = json.loads(path.read_text())
                coverage['completeness_scope'] = 'changed after model execution'
                path.write_text(json.dumps(coverage))
            elif mismatch == 'labels':
                (output.parent / 'input/labels.csv').write_text('unexpected label file')
    monkeypatch.setattr(github_cycle.subprocess, 'run', execute)
    return github_cycle, app


def test_daily_github_cycle_retains_two_runs_and_publishes_only_complete_results(tmp_path, monkeypatch):
    module, app = setup(tmp_path, monkeypatch)
    home = tmp_path / 'persistent'
    first = module.run_cycle(app, home, today=date(2026, 12, 1))
    second = module.run_cycle(app, home, today=date(2026, 12, 1))
    assert first['run_id'] != second['run_id']
    assert first['end_date'] == '2026-11-29'
    assert first['start_date'] == '2026-05-30'
    assert first['status'] == second['status'] == 'completed'
    assert first['grouping'] == 'repository_totals'
    assert first['acquisition_mode'] == 'full_window_export'
    assert 'labels_sha256' not in first
    assert json.loads((home / 'latest.json').read_text())['run_id'] == second['run_id']
    assert len(list((home / 'runs').glob('*/cycle.json'))) == 2


@pytest.mark.parametrize('mismatch', [False, True, 'coverage', 'labels', 'target'])
def test_failed_or_mismatched_cycle_does_not_replace_published_result(tmp_path, monkeypatch, mismatch):
    module, app = setup(tmp_path, monkeypatch, fail=not mismatch, mismatch=mismatch)
    home = tmp_path / 'persistent'
    home.mkdir()
    (home / 'latest.json').write_text('{"run_id":"previous"}')
    with pytest.raises((subprocess.CalledProcessError, ValueError)):
        module.run_cycle(app, home, today=date(2026, 12, 1))
    assert json.loads((home / 'latest.json').read_text())['run_id'] == 'previous'
    report = json.loads(next((home / 'runs').glob('*/cycle.json')).read_text())
    assert report['status'] == 'failed'


def test_cycle_crossing_target_midnight_retains_previous_publication(tmp_path, monkeypatch):
    module, app = setup(tmp_path, monkeypatch)
    home = tmp_path / 'persistent'
    home.mkdir()
    (home / 'latest.json').write_text('{"run_id":"previous"}')
    monkeypatch.setattr(module, 'utc_today', lambda: date(2026, 12, 2))
    with pytest.raises(ValueError, match='target day'):
        module.run_cycle(app, home, today=date(2026, 12, 1))
    assert json.loads((home / 'latest.json').read_text())['run_id'] == 'previous'
    assert json.loads(next((home / 'runs').glob('*/cycle.json')).read_text())['status'] == 'failed'


def test_source_identity_ignores_nested_application_checkout_but_not_tracked_changes(tmp_path):
    from pathlib import Path
    from scripts.github_cycle import source_identity
    repo = tmp_path / 'ops'
    repo.mkdir()
    (repo / '.gitignore').write_text((Path(__file__).resolve().parents[1] / '.gitignore').read_text())
    (repo / 'runner.py').write_text('original')
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                    'commit', '-qm', 'Fixture'], check=True)
    (repo / 'app').mkdir()
    (repo / 'app/main.py').write_text('source')
    assert source_identity(repo)['dirty'] is False
    (repo / 'runner.py').write_text('changed')
    assert source_identity(repo)['dirty'] is True
