"""Check the built site for broken local links and executable archived content."""
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup
from build import SITE, sanitize


def main():
    problems = []
    files = list(SITE.rglob('*.html'))
    for path in files:
        soup = BeautifulSoup(path.read_text(encoding='utf-8'), 'html.parser')
        if not soup.html or soup.html.get('lang') != 'fa' or soup.html.get('dir') != 'rtl':
            problems.append(f'{path}: missing Persian/RTL document metadata')
        if not soup.title or not soup.select_one('main#main'):
            problems.append(f'{path}: missing title or main content')
        if soup.select('iframe, object, embed, form'):
            problems.append(f'{path}: archived active element remains')
        for element in soup.find_all(True):
            if any(a.lower().startswith('on') for a in element.attrs):
                problems.append(f'{path}: event handler remains')
            for attr in ('href', 'src'):
                url = element.get(attr)
                if not url:
                    continue
                parsed = urlsplit(url)
                if parsed.scheme:
                    if parsed.scheme not in ('https', 'http', 'mailto', 'tel'):
                        problems.append(f'{path}: unsafe URL scheme {parsed.scheme}')
                    if attr == 'src':
                        problems.append(f'{path}: remote asset dependency {url}')
                    continue
                if url.startswith('#'):
                    continue
                if parsed.path.startswith('/52hertz/'):
                    target = SITE / unquote(parsed.path[len('/52hertz/'):])
                else:
                    target = path.parent / unquote(parsed.path)
                target = target.resolve()
                if not target.is_relative_to(SITE.resolve()) or not target.exists():
                    problems.append(f'{path.relative_to(SITE)}: missing local target {url}')
        for script in soup.find_all('script'):
            if script.get('src') != 'assets/search.js' or script.string:
                problems.append(f'{path}: unexpected script')
    index = json.loads((SITE / 'search-index.json').read_text(encoding='utf-8'))
    for post in index:
        if not (SITE / 'posts' / (post['id'] + '.html')).exists():
            problems.append(f'Search points at missing article {post["id"]}')
    # The sanitizer is a real trust boundary: check hostile archived markup.
    hostile = '<script>alert(1)</script><p onclick="bad()">متن سالم <a href="javascript:alert(1)">پیوند</a><img src="data:text/html,bad" onerror="bad()"></p><iframe src="https://evil.test"></iframe>'
    cleaned = sanitize(hostile, {'original':'https://52hertzz.com/test/', 'timestamp':'20260301201729'}, {}, {})
    assert 'متن سالم' in cleaned and 'javascript:' not in cleaned and 'onclick' not in cleaned and '<script' not in cleaned and '<iframe' not in cleaned and 'onerror' not in cleaned
    assert len(index) == len({post['id'] for post in index})
    rewritten = sanitize('<p><a href="https://52hertzz.com/known/">مطلب</a><a href="https://52hertzz.com/?p=123">شناسه</a></p>', {'original':'https://52hertzz.com/test/', 'timestamp':'20260301201729'}, {'/known':'abc'}, {})
    assert 'href="abc.html"' in rewritten and '20260301201729/https://52hertzz.com/?p=123' in rewritten
    published = [p for p in SITE.rglob('*') if p.is_file()]
    total_bytes = sum(p.stat().st_size for p in published)
    if total_bytes >= 1_000_000_000:
        problems.append('Published site exceeds the GitHub Pages 1 GB size ceiling')
    for path in published:
        if path.stat().st_size >= 100 * 1024 ** 2:
            problems.append(f'{path.relative_to(SITE)} exceeds the normal GitHub per-file limit')
    report = {'html_files_checked': len(files), 'search_entries': len(index), 'published_bytes': total_bytes, 'published_mib': round(total_bytes / 1048576, 2), 'problems': problems}
    (SITE.parent / 'recovery' / 'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if problems:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
