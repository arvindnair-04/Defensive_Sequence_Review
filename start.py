"""Portable setup and run launcher; Python 3.11, 3.12 or 3.13 required."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import venv
import webbrowser

ROOT = Path(__file__).resolve().parent

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-only', action='store_true', help='Install dependencies and run checks without downloading data')
    parser.add_argument('--no-browser', action='store_true')
    args, evaluation_args = parser.parse_known_args()
    if sys.version_info[:2] not in [(3, 11), (3, 12), (3, 13)]:
        parser.error('Install Python 3.11, 3.12 or 3.13, then run this launcher with that interpreter.')
    env = ROOT/'.venv'
    python = env/('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not python.exists():
        print('Creating isolated Python environment...', flush=True)
        venv.EnvBuilder(with_pip=True).create(env)
    child_env = dict(os.environ, PYTHONUTF8='1', MPLBACKEND='Agg')
    def run(*parts):
        subprocess.run([str(python), *map(str, parts)], cwd=ROOT, env=child_env, check=True)
    print('Checking/installing pinned dependencies (first run needs internet)...', flush=True)
    run('-m', 'pip', 'install', '-r', ROOT/'requirements.txt')
    run('-m', 'pip', 'check')
    run('-m', 'unittest', 'discover', '-s', 'tests', '-v')
    run('check_submission.py')
    if args.check_only:
        return
    run('run_evaluation.py', *evaluation_args)
    # Respect a custom output directory when opening the review page.
    output = ROOT/'outputs'
    for i, arg in enumerate(evaluation_args):
        if arg == '--output-dir' and i + 1 < len(evaluation_args):
            output = Path(evaluation_args[i + 1])
        elif arg.startswith('--output-dir='):
            output = Path(arg.split('=', 1)[1])
    if not output.is_absolute():
        output = ROOT/output
    page = output/'Review_Index.html'
    print(f'Finished. Open {page}', flush=True)
    if not args.no_browser:
        webbrowser.open(page.resolve().as_uri())

if __name__ == '__main__':
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f'Setup/run stopped: {error}\nSee docs/SETUP.md. Completed downloads are retained; rerun after fixing the error.', file=sys.stderr)
        sys.exit(1)
