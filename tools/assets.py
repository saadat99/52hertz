"""Download archived article images, preserving a resumable provenance manifest."""
import concurrent.futures
import hashlib
import json
import mimetypes
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from recover import RECOVERY, ROOT, original_url, session, write_json


def run(proxy='', workers=4):
    manifest_path = RECOVERY / 'image-manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else {}
    captures_path = RECOVERY / 'media-captures.json'
    captures = json.loads(captures_path.read_text(encoding='utf-8')) if captures_path.exists() else []
    by_path, by_base = {}, {}
    def key(url):
        from urllib.parse import unquote
        return unquote(urlsplit(url).path).casefold()
    def base(url):
        return re.sub(r'-\d+x\d+(?=\.[a-z]+$)', '', key(url))
    for row in captures[1:]:
        cap = dict(zip(captures[0], row))
        by_path.setdefault(key(cap['original']), cap)
        by_base.setdefault(base(cap['original']), cap)
    wanted = {}
    for path in (RECOVERY / 'records').glob('*.json'):
        record = json.loads(path.read_text(encoding='utf-8'))
        if record.get('status') != 'recovered':
            continue
        post = record['post']
        urls = [im['src'] for im in post['images']] + [post.get('featured_image')]
        body = BeautifulSoup(post['html'], 'html.parser')
        urls += [el.get('src') for el in body.select('audio[src], video[src], source[src]')]
        urls += [el.get('href') for el in body.select('a[href]') if re.search(r'\.(mp3|m4a|pdf)(?:[?#]|$)', el.get('href', ''), re.I)]
        for url in urls:
            if not url:
                continue
            url = original_url(urljoin(post['original'], url))
            if urlsplit(url).hostname not in ('52hertzz.com', 'www.52hertzz.com'):
                continue
            wanted.setdefault(url, post['timestamp'])

    def fetch(pair):
        url, timestamp = pair
        previous = manifest.get(url)
        if previous and previous.get('status') == 'saved' and (ROOT / previous['path']).exists():
            return url, previous
        source = f'https://web.archive.org/web/{timestamp}id_/{url}'
        alternate = by_path.get(key(url)) or by_base.get(base(url))
        if alternate:
            source = f'https://web.archive.org/web/{alternate["timestamp"]}id_/{alternate["original"]}'
        elif previous and previous.get('status') == 'unresolved':
            return url, previous
        if previous and previous.get('status') == 'unresolved' and previous.get('source') == source and '404 Client Error' in previous.get('error', ''):
            return url, previous
        try:
            response = session(proxy).get(source, timeout=(15, 35))
            response.raise_for_status()
            mime = response.headers.get('Content-Type', '').split(';')[0].strip()
            extensions = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/gif': '.gif', 'image/webp': '.webp', 'image/avif': '.avif', 'image/x-icon': '.ico', 'audio/mpeg': '.mp3', 'audio/mp3': '.mp3', 'audio/mp4': '.m4a', 'audio/x-m4a': '.m4a', 'audio/ogg': '.ogg', 'application/pdf': '.pdf'}
            if mime not in extensions or len(response.content) < 24:
                raise ValueError(f'Not a supported media type: {mime}')
            data = response.content
            if not (data.startswith(b'\xff\xd8\xff') or data.startswith(b'\x89PNG\r\n\x1a\n') or data.startswith((b'GIF87a', b'GIF89a')) or data[:4] == b'RIFF' or b'ftypavif' in data[:32] or data[:4] == b'\0\0\1\0' or data.startswith((b'%PDF-',b'ID3',b'OggS')) or data[:2] in (b'\xff\xfb',b'\xff\xf3',b'\xff\xf2') or (mime.startswith('audio/') and data[4:8] == b'ftyp')):
                raise ValueError('Image signature does not match a supported image')
            target = ROOT / 'site' / 'assets' / 'images' / (hashlib.sha256(url.encode()).hexdigest()[:20] + extensions[mime])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            return url, {'status': 'saved', 'path': target.relative_to(ROOT).as_posix(), 'source': source, 'resolved_source': response.url, 'bytes': len(data), 'mime': mime, 'substitute_original': alternate['original'] if alternate and key(alternate['original']) != key(url) else None}
        except Exception as exc:
            return url, {'status': 'unresolved', 'source': source, 'error': str(exc)}

    groups = {}
    for url, timestamp in wanted.items():
        cap = by_path.get(key(url)) or by_base.get(base(url))
        source_key = (cap['timestamp'], cap['original']) if cap else (timestamp, url)
        groups.setdefault(source_key, []).append((url, timestamp))

    def fetch_group(pairs):
        primary = next((pair for pair in pairs if manifest.get(pair[0], {}).get('status') == 'saved' and (ROOT / manifest[pair[0]]['path']).exists()), pairs[0])
        primary_url, result = fetch(primary)
        return [(url, {**result, **({'alias_of': primary_url} if url != primary_url else {})}) for url, _ in pairs]

    print(f'{len(wanted)} media references in {len(groups)} distinct capture groups', flush=True)
    number = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fetch_group, pairs) for pairs in groups.values()]
        for future in concurrent.futures.as_completed(futures):
            results = future.result()
            for url, result in results:
                manifest[url] = result
            previous_number = number
            number += len(results)
            write_json(manifest_path, manifest)
            if number // 20 != previous_number // 20 or number == len(wanted):
                print(f'{number}/{len(wanted)} processed; {sum(x["status"] == "saved" for x in manifest.values())} saved', flush=True)
    return manifest


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--proxy', default='')
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    run(args.proxy, args.workers)
