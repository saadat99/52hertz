"""Resumeable, conservative recovery of public 52hertzz.com Wayback captures.

Reads the saved CDX index; never executes downloaded HTML or JavaScript.
"""
import argparse
import concurrent.futures
import hashlib
import json
import re
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
RECOVERY = ROOT / 'recovery'
CUTOFF = '20260301235959'
LOCAL = threading.local()
LOCK = threading.Lock()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def original_url(url):
    return re.sub(r'^https?://web\.archive\.org/web/\d+[a-z_]*[/]', '', url)


def path_key(url):
    parts = urlsplit(original_url(url))
    return unquote(parts.path).rstrip('/') or '/'


def candidate(url):
    p = urlsplit(url)
    path = unquote(p.path).strip('/')
    if p.hostname not in ('52hertzz.com', 'www.52hertzz.com') or p.query:
        return False
    if not path or path.split('/')[0] in ('tag', 'category', 'author', 'page', 'wp-admin', 'wp-content', 'wp-includes', 'wp-json'):
        return False
    if path == 'sample-page' or re.fullmatch(r'\d{4}/\d{2}(?:/\d{2})?', path):
        return False
    if re.search(r'/(feed|amp|embed|comment-page-\d+)/?$', path) or re.search(r'\.(xml|php|txt|css|js)$', path):
        return False
    return True


def make_queue():
    data = json.loads((RECOVERY / 'html-captures.json').read_text(encoding='utf-8'))
    groups = {}
    for row in data[1:]:
        cap = dict(zip(data[0], row))
        if cap['timestamp'] <= CUTOFF and candidate(cap['original']):
            groups.setdefault(path_key(cap['original']), []).append(cap)
    queue = []
    for key, caps in groups.items():
        caps.sort(key=lambda c: c['timestamp'], reverse=True)
        seen = set()
        unique = []
        for cap in caps:
            if cap['digest'] not in seen:
                unique.append(cap)
                seen.add(cap['digest'])
        queue.append({'key': key, 'id': hashlib.sha256(key.encode()).hexdigest()[:16], 'captures': unique})
    queue.sort(key=lambda c: c['captures'][0]['timestamp'], reverse=True)
    write_json(RECOVERY / 'queue.json', queue)
    return queue


def session(proxy):
    if not hasattr(LOCAL, 'session'):
        LOCAL.session = requests.Session()
        LOCAL.session.headers['User-Agent'] = '52HertzRestoration/1.0 (personal archival recovery)'
        if proxy:
            LOCAL.session.proxies.update({'http': proxy, 'https': proxy})
    return LOCAL.session


def extract(html, cap):
    soup = BeautifulSoup(html, 'html.parser')
    body = soup.body
    classes = set(body.get('class', [])) if body else set()
    content = soup.select_one('.entry-content, .post-content, [itemprop="articleBody"], .elementor-widget-theme-post-content')
    title_node = next((node for selector in ('h1.entry-title', 'h1.post-title', 'article h1', 'h1') if (node := soup.select_one(selector)) is not None), None)
    if not content or not title_node:
        return None, 'No recognizable article body and heading'
    for node in content.select('script, style, iframe, form, input, button, noscript, .sharedaddy, .jp-relatedposts, #jp-relatedposts, .adsbygoogle'):
        node.decompose()
    title = title_node.get_text(' ', strip=True)
    text = content.get_text('\n', strip=True)
    if len(text) < 20 and not content.select('audio, video'):
        return None, 'Article body too short for automatic recovery'
    if not re.search(r'[\u0600-\u06ff]', title + text[:500]):
        return None, 'Not recognized as the Persian blog content'
    dates = {}
    for prop in ('article:published_time', 'article:modified_time'):
        el = soup.find('meta', attrs={'property': prop})
        if el:
            dates[prop.split(':')[1]] = el.get('content', '')
    date_el = soup.select_one('time[datetime]')
    if date_el and not dates.get('published_time'):
        dates['published_time'] = date_el.get('datetime')
    images = [{'src': im.get('src', ''), 'alt': im.get('alt', '')} for im in content.select('img[src]')]
    featured = soup.find('meta', attrs={'property': 'og:image'})
    tags = [a.get_text(' ', strip=True) for a in soup.select('a[rel="tag"]')]
    return {
        'title': title, 'html': str(content), 'text': text, 'dates': dates,
        'images': images, 'featured_image': featured.get('content') if featured else None,
        'tags': list(dict.fromkeys(tags)), 'original': cap['original'],
        'timestamp': cap['timestamp'],
        'source': f"https://web.archive.org/web/{cap['timestamp']}/{cap['original']}",
        'kind': 'post' if 'single-post' in classes or any(c.startswith('postid-') for c in classes) else 'page',
    }, None


def recover_one(item, proxy, attempts):
    result_path = RECOVERY / 'records' / (item['id'] + '.json')
    if result_path.exists():
        result = json.loads(result_path.read_text(encoding='utf-8'))
        if result.get('status') == 'recovered':
            return result
    errors = []
    for cap in item['captures'][:attempts]:
        raw_path = RECOVERY / 'raw' / (item['id'] + '-' + cap['timestamp'] + '.html')
        try:
            if raw_path.exists():
                raw = raw_path.read_bytes()
            else:
                url = f"https://web.archive.org/web/{cap['timestamp']}id_/{cap['original']}"
                response = session(proxy).get(url, timeout=(15, 45))
                if response.status_code in (429, 503):
                    raise RuntimeError(f'Temporary archive response {response.status_code}; retry on a later run')
                response.raise_for_status()
                raw = response.content
                raw_path.parent.mkdir(parents=True, exist_ok=True)
                raw_path.write_bytes(raw)
                time.sleep(0.4)
            post, reason = extract(raw, cap)
            if post:
                result = {**item, 'status': 'recovered', 'post': post, 'errors': errors, 'raw': str(raw_path.relative_to(ROOT)).replace('\\', '/')}
                write_json(result_path, result)
                return result
            errors.append({'timestamp': cap['timestamp'], 'error': reason})
        except Exception as exc:
            errors.append({'timestamp': cap['timestamp'], 'error': str(exc)})
    result = {**item, 'status': 'unresolved', 'errors': errors}
    write_json(result_path, result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--proxy', default='')
    parser.add_argument('--limit', type=int, default=0)
    parser.add_argument('--workers', type=int, default=3)
    parser.add_argument('--attempts', type=int, default=2)
    parser.add_argument('--index-only', action='store_true')
    args = parser.parse_args()
    queue = make_queue()
    print(f'{len(queue)} candidate pages dated no later than {CUTOFF}', flush=True)
    if args.index_only:
        return
    if args.limit:
        queue = queue[:args.limit]
    done = recovered = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(recover_one, item, args.proxy, args.attempts) for item in queue]
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            done += 1
            recovered += result['status'] == 'recovered'
            print(f"{done}/{len(queue)} {result['status']} {result['key']}", flush=True)
    print(f'Recovered {recovered}/{len(queue)} candidates. See recovery/records for precise results.', flush=True)


if __name__ == '__main__':
    main()
