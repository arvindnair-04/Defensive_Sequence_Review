"""Repair missing sequence IDs in generated viewers; no analysis rerun required."""
from pathlib import Path
import argparse
import json
import re
import shutil

PATTERN = re.compile(r'(<script\s+id="data"\s+type="application/json">)(.*?)(</script>)', re.S)

def repair_page(page):
    text = page.read_text(encoding='utf-8')
    match = PATTERN.search(text)
    if match is None:
        raise ValueError(f'No embedded viewer data in {page}')
    bundle = json.loads(match.group(2))
    prefix = str(bundle['match_id']) + '_'
    changed = 0
    ids = set()
    for item in bundle['items']:
        if not item.get('pass_id'):
            key = item.get('match_pass_id', '')
            if not isinstance(key, str) or not key.startswith(prefix) or not key[len(prefix):]:
                raise ValueError(f'Cannot recover sequence ID in {page}: {key!r}')
            item['pass_id'] = key[len(prefix):]
            changed += 1
        if item['pass_id'] in ids:
            raise ValueError(f'Duplicate sequence ID in {page}')
        ids.add(item['pass_id'])
    if changed:
        payload = json.dumps(bundle, allow_nan=False).replace('<', '\\u003c')
        updated = text[:match.start(2)] + payload + text[match.end(2):]
        backup = page.with_suffix('.html.before_id_fix.bak')
        if not backup.exists():
            shutil.copy2(page, backup)
        temporary = page.with_suffix('.html.tmp')
        temporary.write_text(updated, encoding='utf-8')
        temporary.replace(page)
    return changed

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    root = args.root.resolve()
    # Also fix the old exporter so future runs retain IDs.
    source = root/'src'/'sequence_review.py'
    if source.exists():
        text = source.read_text(encoding='utf-8')
        old = 'item=card.to_dict()'
        if old in text and "item['pass_id'] = str(pid)" not in text:
            shutil.copy2(source, source.with_suffix('.py.before_id_fix.bak'))
            source.write_text(text.replace(old, old+"\n        item['pass_id'] = str(pid)"), encoding='utf-8')
    pages = sorted(root.rglob('Tracking_Review.html'))
    if not pages:
        raise SystemExit('No viewer pages found. Put this script beside start.py in your extracted project, then run it again.')
    for page in pages:
        print(f'{page}: restored {repair_page(page)} sequence IDs')
    print('Done. Close and reopen the viewer, or press Ctrl+F5. No match analysis rerun needed.')

if __name__ == '__main__':
    main()
