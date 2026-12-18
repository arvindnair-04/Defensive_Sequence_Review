"""Check source-package completeness; --require-links checks final handoff metadata."""
from pathlib import Path
import argparse,json,re,sys,ast
ROOT=Path(__file__).resolve().parent

def check(require_links=False):
    failures=[]
    required=['start.py','Start_Windows.bat','Start_Mac_Linux.sh','docs/SETUP.md','docs/PORTABILITY_CHECKS.md','README.md','LICENSE.md','requirements.txt','run_evaluation.py','submission.ipynb','src/defensive_positioning.py','src/sequence_review.py','src/reporting.py','src/review_template.html','tests/test_review.py','figures/fig1_evidence_coverage.png','figures/fig2_sequence_examples.png','docs/RESULTS.md','docs/VERIFICATION.md','docs/SUBMISSION_CHECKLIST.md','docs/VIDEO_SCRIPT_3MIN.md','submission_metadata.json']
    for name in required:
        if not (ROOT/name).is_file():failures.append('Missing '+name)
    readme=(ROOT/'README.md').read_text(encoding='utf-8');words=len(readme.split());images=len(re.findall(r'!\[.*?\]\(',readme))
    if words>1000:failures.append(f'README is {words} words (>1000).')
    if images>2:failures.append('README includes more than two figures.')
    for path in (ROOT/'src').glob('*.py'):
        try:ast.parse(path.read_text(encoding='utf-8'))
        except SyntaxError as error:failures.append(f'{path.name}: {error}')
    metadata=json.loads((ROOT/'submission_metadata.json').read_text(encoding='utf-8'))
    if require_links:
        if not metadata.get('repository_url','').startswith('https://github.com/'):failures.append('Set a public GitHub repository URL in submission_metadata.json.')
        if not metadata.get('youtube_url','').startswith(('https://www.youtube.com/','https://youtube.com/','https://youtu.be/')):failures.append('Set your own narrated YouTube video URL in submission_metadata.json.')
        if metadata.get('region') not in ['Europe','USA']:failures.append('Set your registered competition region: Europe or USA.')
    print(f'README: {words} whitespace-delimited words; {images} figures.')
    for item in failures:print('NEEDS ACTION:',item)
    if not failures:print('Package checks passed.'+(' Links have valid formats; public accessibility and video duration still require your check.' if require_links else ' Final video/repository links are checked separately with --require-links.'))
    return not failures

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--require-links',action='store_true');args=parser.parse_args();sys.exit(0 if check(args.require_links) else 1)
