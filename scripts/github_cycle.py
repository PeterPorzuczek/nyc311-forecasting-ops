import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

from scripts.runtime import exclusive_lock, python_in


ROOT = Path(__file__).resolve().parents[1]


def utc_today():
    return datetime.now(timezone.utc).date()


def source_identity(path):
    commit = subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip()
    dirty = bool(subprocess.check_output(['git', '-C', str(path), 'status', '--porcelain']))
    return {'commit': commit, 'dirty': dirty}


def run_cycle(app, home, today=None, history_days=184):
    app, home = Path(app).resolve(), Path(home).expanduser().resolve()
    if home.is_relative_to(app) or home.is_relative_to(ROOT) or history_days < 90:
        raise ValueError('Use persistent storage outside both repositories and at least 90 days')
    today = today or utc_today()
    end = today - timedelta(days=2)
    start = end - timedelta(days=history_days - 1)
    home.mkdir(parents=True, exist_ok=True)
    with exclusive_lock(home / 'cycle.lock'):
        identities = {'application': source_identity(app), 'operations': source_identity(ROOT)}
        if any(value['dirty'] for value in identities.values()):
            raise ValueError('Scheduled evidence requires clean source checkouts')
        run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid4().hex[:12]
        run = home / 'runs' / run_id
        run.mkdir(parents=True, exist_ok=False)
        report = {'run_id': run_id, 'start_date': start.isoformat(), 'end_date': end.isoformat(),
                  'repositories': identities, 'status': 'running', 'timezone': 'UTC',
                  'grouping': 'repository_totals', 'acquisition_mode': 'full_window_export',
                  'scope': 'Live public issue totals by repository and retrospective model evaluation'}
        def save():
            (run / 'cycle.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        save()
        try:
            repositories = json.loads((app / 'examples/github_repositories.json').read_text())
            command = [str(python_in(app / '.venv')), '-m', 'event_forecast', 'export-github',
                       '--start', start.isoformat(), '--end', end.isoformat(), '--output', str(run / 'input'),
                       '--experiment-config', str(app / 'examples/github_level_experiment.json')]
            for repository in repositories:
                command.extend(['--repository', repository])
            commands = [command, [str(python_in(app / '.venv')), '-m', 'event_forecast', 'example',
                         '--events', str(run / 'input/events.csv'), '--coverage', str(run / 'input/coverage.json'),
                         '--output', str(run / 'result')]]
            for phase, command in zip(['export', 'experiment'], commands, strict=True):
                print(json.dumps({'run_id': run_id, 'phase': phase, 'status': 'started'}), flush=True)
                with (run / (phase + '.log')).open('w', encoding='utf-8') as stream:
                    subprocess.run(command, cwd=app, check=True, stdout=stream, stderr=subprocess.STDOUT, timeout=6000)
                print(json.dumps({'run_id': run_id, 'phase': phase, 'status': 'completed'}), flush=True)
            model = json.loads((run / 'result/report.json').read_text())
            source = json.loads((run / 'input/fetch_manifest.json').read_text())
            coverage = json.loads((run / 'input/coverage.json').read_text())
            if (coverage.get('categories') != ['issue']
                    or coverage.get('groups') != [[repository, 'issue'] for repository in repositories]
                    or 'category_policy' in source or 'labels_sha256' in source
                    or (run / 'input/labels.csv').exists()):
                raise ValueError('Scheduled GitHub forecasts require repository totals without label categories')
            data_hash = hashlib.sha256((run / 'input/events.csv').read_bytes()).hexdigest()
            coverage_hash = hashlib.sha256((run / 'input/coverage.json').read_bytes()).hexdigest()
            final = {'application': source_identity(app), 'operations': source_identity(ROOT)}
            if (identities != final or model['application_commit'] != identities['application']['commit']
                    or model['application_working_tree_dirty'] or model['input_sha256'] != data_hash
                    or source['events_sha256'] != data_hash or model['coverage_sha256'] != coverage_hash
                    or source['coverage_sha256'] != coverage_hash
                    or not (run / 'result/index.html').is_file()):
                raise ValueError('Source or input identity changed before publication')
            target = today + timedelta(days=1)
            if not model['forecasts'] or any(row['date'] != target.isoformat() for row in model['forecasts']):
                raise ValueError('Forecast target does not match the next UTC day')
            if utc_today() >= target:
                raise ValueError('Forecast target day has already started')
            report.update(status='completed', selected_model=model['selection']['selected_model'],
                          target_date=target.isoformat(),
                          result=str(run / 'result/index.html'), input_sha256=data_hash,
                          coverage_sha256=coverage_hash,
                          finished_at=datetime.now(timezone.utc).isoformat())
            save()
            temporary = home / ('latest.' + uuid4().hex + '.json')
            temporary.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
            os.replace(temporary, home / 'latest.json')
            return report
        except Exception as exc:
            report.update(status='failed', error_type=type(exc).__name__)
            save()
            raise


def main(argv=None):
    parser = argparse.ArgumentParser(description='Archive and evaluate a separate live GitHub event source')
    parser.add_argument('--app-path', type=Path, required=True)
    parser.add_argument('--home', type=Path, default=Path(os.environ.get('GITHUB_EVENT_HOME') or Path.home() / '.local/share/github-events'))
    parser.add_argument('--evidence-dir', type=Path)
    args = parser.parse_args(argv)
    report = run_cycle(args.app_path, args.home)
    if args.evidence_dir:
        args.evidence_dir.mkdir(parents=True, exist_ok=True)
        result = Path(report['result'])
        for name in ['index.html', 'report.json', 'forecasts.csv', 'selection.json']:
            shutil.copy2(result.parent / name, args.evidence_dir / name)
        (args.evidence_dir / 'cycle.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
