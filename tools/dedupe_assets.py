"""Consolidate identical downloaded bytes; retain duplicates outside the published site.

Run only after assets.py has finished, since both update its manifest.
"""
import hashlib
import json
import re
from recover import ROOT, RECOVERY, write_json


def main():
    manifest_path = RECOVERY / 'image-manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    seen = {}
    mapping = {}
    duplicate_paths = set()
    for record in manifest.values():
        if record.get('status') != 'saved':
            continue
        old_path = record['path']
        if old_path in mapping:
            record['path'] = mapping[old_path]
            continue
        path = (ROOT / old_path).resolve()
        if not path.is_relative_to((ROOT / 'site' / 'assets').resolve()):
            raise ValueError(f'Unexpected media path: {old_path}')
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        record['sha256'] = digest
        if digest in seen:
            record['path'] = seen[digest]
            duplicate_paths.add(old_path)
        else:
            seen[digest] = old_path
        mapping[old_path] = record['path']
    # Keep a pre-deduplication manifest for audit and recovery.
    backup = RECOVERY / 'image-manifest-before-deduplication.json'
    if not backup.exists():
        backup.write_bytes(manifest_path.read_bytes())
    write_json(manifest_path, manifest)
    live_paths = {record['path'] for record in manifest.values() if record.get('status') == 'saved'}
    for path in (ROOT / 'site' / 'assets' / 'images').glob('*'):
        relative = path.relative_to(ROOT).as_posix()
        if path.is_file() and re.fullmatch(r'[a-f0-9]{20}\.[a-z0-9]+', path.name) and relative not in live_paths:
            duplicate_paths.add(relative)
    backup_dir = RECOVERY / 'duplicate-media'
    backup_dir.mkdir(exist_ok=True)
    saved_bytes = 0
    for old_path in duplicate_paths:
        path = (ROOT / old_path).resolve()
        destination = (backup_dir / path.name).resolve()
        if not destination.is_relative_to(backup_dir.resolve()):
            raise ValueError('Unsafe destination')
        if path.exists() and not destination.exists():
            saved_bytes += path.stat().st_size
            path.rename(destination)
    print(f'{len(seen)} unique media files; {len(duplicate_paths)} duplicates retained outside site; {saved_bytes / 1048576:.1f} MiB removed from publish output.')


if __name__ == '__main__':
    main()
