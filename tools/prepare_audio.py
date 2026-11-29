"""Create compact spoken-audio derivatives while preserving recovered originals.

Preparation can run during downloads; --apply must run after assets.py finishes.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from recover import ROOT, RECOVERY, write_json

sys.path.insert(0, str(ROOT / '.tools'))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    import imageio_ffmpeg
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    manifest_path = RECOVERY / 'image-manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    derivatives_path = RECOVERY / 'audio-derivatives.json'
    derivatives = json.loads(derivatives_path.read_text(encoding='utf-8')) if derivatives_path.exists() else {}
    audio = {r['path'] for r in manifest.values() if r.get('status') == 'saved' and r.get('mime','').startswith('audio/') and not r.get('original_path')}
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    mappings = {}
    for number, relative in enumerate(sorted(audio), 1):
        source = (ROOT / relative).resolve()
        if not source.is_relative_to((ROOT / 'site' / 'assets').resolve()):
            raise ValueError('Unexpected media location')
        key = digest(source)
        target = ROOT / 'site' / 'assets' / 'audio' / (key[:24] + '.mp3')
        target.parent.mkdir(parents=True, exist_ok=True)
        if key not in derivatives or not target.exists():
            temporary = target.with_suffix('.partial.mp3')
            result = subprocess.run([ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(source), '-map', '0:a:0', '-vn', '-ac', '1', '-ar', '24000', '-c:a', 'libmp3lame', '-b:a', '48k', str(temporary)], capture_output=True, text=True)
            if result.returncode or not temporary.exists() or temporary.stat().st_size < 100:
                raise RuntimeError(f'Audio conversion failed for {relative}: {result.stderr}')
            temporary.replace(target)
            derivatives[key] = {'path': target.relative_to(ROOT).as_posix(), 'bytes': target.stat().st_size, 'sha256': digest(target), 'encoding': 'MP3 48 kbit/s mono, 24 kHz', 'source_sha256': key}
            write_json(derivatives_path, derivatives)
        mappings[relative] = (key, derivatives[key])
        print(f'{number}/{len(audio)} prepared {source.name}', flush=True)
    if not args.apply:
        print('Prepared derivatives only; source manifest and originals unchanged.', flush=True)
        return
    originals = RECOVERY / 'original-audio'
    originals.mkdir(exist_ok=True)
    to_move = {}
    for record in manifest.values():
        relative = record.get('path')
        if relative not in mappings:
            continue
        key, derivative = mappings[relative]
        source = ROOT / relative
        original = originals / source.name
        record.update({'original_path': original.relative_to(ROOT).as_posix(), 'original_bytes': source.stat().st_size, 'original_sha256': key, 'original_mime': record['mime'], 'path': derivative['path'], 'bytes': derivative['bytes'], 'mime':'audio/mpeg', 'sha256':derivative['sha256'], 'encoding': derivative['encoding']})
        to_move[source] = original
    write_json(manifest_path, manifest)
    for source, destination in to_move.items():
        if not source.resolve().is_relative_to((ROOT/'site'/'assets').resolve()) or not destination.resolve().is_relative_to(originals.resolve()):
            raise ValueError('Unsafe move target')
        if not destination.exists():
            source.rename(destination)
    print(f'Applied derivatives for {len(to_move)} original files; all originals preserved.', flush=True)


if __name__ == '__main__':
    main()
