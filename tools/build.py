"""Build a dependency-free GitHub Pages site from locally recovered content."""
import hashlib
import html
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, Comment
from recover import ROOT, RECOVERY, CUTOFF, original_url, path_key, write_json

SITE = ROOT / 'site'
ALLOWED = {'p', 'div', 'span', 'h2', 'h3', 'h4', 'h5', 'h6', 'blockquote', 'ul', 'ol', 'li', 'strong', 'b', 'em', 'i', 'u', 's', 'del', 'sup', 'sub', 'br', 'hr', 'a', 'img', 'figure', 'figcaption', 'table', 'thead', 'tbody', 'tr', 'th', 'td', 'pre', 'code', 'dl', 'dt', 'dd', 'audio', 'source'}
UNSAFE = {'script', 'style', 'iframe', 'object', 'embed', 'form', 'input', 'button', 'textarea', 'select', 'svg', 'math', 'noscript', 'template'}


def esc(value):
    return html.escape(str(value or ''), quote=True)


def date_label(value):
    return value[:10] if value else ''


def excerpt(post):
    text = re.sub(r'https?://\S+', '', post['text']).strip()
    if text:
        return text[:180] + ('…' if len(text) > 180 else '')
    return 'مطلب صوتی؛ برای مشاهدهٔ وضعیت فایل و نسخهٔ منبع، صفحهٔ نوشته را باز کنید.'


def sanitize(content, post, routes, images):
    soup = BeautifulSoup(content, 'html.parser')
    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()
    for node in list(soup.find_all(True)):
        if node.parent is None:
            continue
        if node.name in UNSAFE:
            node.decompose()
            continue
        if node.name not in ALLOWED:
            node.unwrap()
            continue
        attrs = dict(node.attrs)
        node.attrs = {}
        if node.name == 'a':
            href = attrs.get('href', '')
            if href.startswith('#'):
                continue  # Original generated anchors are not retained.
            target = original_url(urljoin(post['original'], href))
            parsed = urlsplit(target)
            if not href or parsed.scheme not in ('http', 'https', 'mailto', 'tel'):
                continue
            if parsed.hostname in ('52hertzz.com', 'www.52hertzz.com'):
                if images.get(target, {}).get('status') == 'saved':
                    target = '../' + images[target]['path'].removeprefix('site/')
                elif path_key(target) == '/' and not parsed.query:
                    target = '../index.html'
                elif path_key(target) in routes:
                    target = routes[path_key(target)] + '.html'
                else:
                    target = f'https://web.archive.org/web/{post["timestamp"]}/{target}'
                    node['title'] = 'این پیوند در Wayback Machine باز می‌شود'
            node['href'] = target
            node['rel'] = 'noopener noreferrer'
        elif node.name in ('audio', 'source'):
            src = original_url(urljoin(post['original'], attrs.get('src', '')))
            saved = images.get(src, {})
            if node.name == 'audio':
                node['controls'] = ''
                node['preload'] = 'none'
            if saved.get('status') == 'saved':
                node['src'] = '../' + saved['path'].removeprefix('site/')
                if node.name == 'source':
                    node['type'] = saved['mime']
            elif attrs.get('src'):
                if node.name == 'source':
                    node.decompose()
                else:
                    placeholder = soup.new_tag('p')
                    placeholder['class'] = 'missing-image'
                    placeholder.string = 'فایل صوتی بازیابی نشده است؛ پیوند منبع آرشیوی در پایان صفحه قرار دارد.'
                    node.replace_with(placeholder)
        elif node.name == 'img':
            src = original_url(urljoin(post['original'], attrs.get('src', '')))
            saved = images.get(src, {})
            if saved.get('status') == 'saved':
                node['src'] = '../' + saved['path'].removeprefix('site/')
                node['alt'] = attrs.get('alt', '')
                node['loading'] = 'lazy'
                node['decoding'] = 'async'
            else:
                placeholder = soup.new_tag('span')
                placeholder['class'] = 'missing-image'
                placeholder.string = 'تصویر بازیابی نشده' + (': ' + attrs['alt'] if attrs.get('alt') else '')
                node.replace_with(placeholder)
        elif node.name in ('td', 'th'):
            for key in ('colspan', 'rowspan'):
                if str(attrs.get(key, '')).isdigit() and int(attrs[key]) <= 100:
                    node[key] = attrs[key]
    return str(soup)


def shell(title, body, prefix='', description='آرشیو بازیابی‌شدهٔ نوشته‌های علم و فلسفه، وب‌سایت ۵۲ هرتز', script=False):
    return f'''<!doctype html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{esc(description[:180])}"><meta name="color-scheme" content="light dark">
<title>{esc(title)} | آرشیو ۵۲ هرتز</title><link rel="stylesheet" href="{prefix}assets/style.css">
{f'<script src="{prefix}assets/search.js" defer></script>' if script else ''}</head><body>
<a class="skip" href="#main">رفتن به محتوا</a>
<header class="site-header"><a class="brand" href="{prefix}index.html"><span class="brand-number" dir="ltr">52<span>Hz</span></span><span>علم و فلسفه<small>آرشیو نوشته‌ها</small></span></a><nav aria-label="منوی اصلی"><a href="{prefix}index.html">جستجو</a><a href="{prefix}archive.html">همهٔ نوشته‌ها</a><a href="{prefix}about.html">دربارهٔ بازیابی</a></nav></header>
{body}
<footer class="site-footer"><p>آرشیو بازیابی‌شدهٔ 52hertzz.com از Wayback Machine</p><p>نوشته‌ها متعلق به نویسندگان اصلی‌اند. این نسخه، بازسازی آرشیوی است و ممکن است کامل نباشد.</p><a href="{prefix}about.html">منابع و وضعیت بازیابی</a></footer>
</body></html>'''


def card(post, ident):
    date = date_label(post['dates'].get('published_time'))
    return f'<article class="card"><p class="card-meta">{esc(date) if date else "تاریخ انتشار نامشخص"}</p><h2><a href="posts/{ident}.html">{esc(post["title"])}</a></h2><p class="excerpt">{esc(excerpt(post))}</p><a class="read-link" href="posts/{ident}.html">خواندن نوشته <span aria-hidden="true">←</span></a></article>'


def main():
    queue = json.loads((RECOVERY / 'queue.json').read_text(encoding='utf-8'))
    eligible_ids = {r['id'] for r in queue}
    records = [json.loads(p.read_text(encoding='utf-8')) for p in (RECOVERY / 'records').glob('*.json') if p.stem in eligible_ids]
    recovered = [r for r in records if r.get('status') == 'recovered']
    recovered.sort(key=lambda r: r['post']['dates'].get('published_time', ''), reverse=True)
    unique, seen, routes = [], {}, {}
    for record in recovered:
        digest = hashlib.sha256(re.sub(r'\s+', ' ', record['post']['text']).encode()).hexdigest()
        if digest in seen:
            routes[record['key']] = seen[digest]
            continue
        seen[digest] = record['id']
        routes[record['key']] = record['id']
        unique.append(record)
    images_path = RECOVERY / 'image-manifest.json'
    images = json.loads(images_path.read_text(encoding='utf-8')) if images_path.exists() else {}
    (SITE / 'posts').mkdir(parents=True, exist_ok=True)
    (SITE / 'assets').mkdir(exist_ok=True)
    (SITE / '.nojekyll').write_text('', encoding='utf-8')
    for name in ('style.css', 'search.js'):
        shutil.copyfile(ROOT / 'web' / name, SITE / 'assets' / name)
    search = []
    for record in unique:
        post, ident = record['post'], record['id']
        published = date_label(post['dates'].get('published_time'))
        snapshot = post['timestamp'][:4] + '-' + post['timestamp'][4:6] + '-' + post['timestamp'][6:8]
        content = sanitize(post['html'], post, routes, images)
        body = f'''<main id="main" class="reader"><a class="back-link" href="../archive.html">← فهرست نوشته‌ها</a><header class="article-header"><p class="eyebrow">علم و فلسفه · نسخهٔ بازیابی‌شده</p><h1>{esc(post['title'])}</h1><p class="article-meta">{('انتشار: <time dir="ltr">' + esc(published) + '</time> · ') if published else ''}ثبت آرشیوی: <time dir="ltr">{snapshot}</time></p></header><article class="article-content">{content}</article><aside class="source-note"><strong>منبع این نسخه</strong><p>این متن از نسخهٔ آرشیوی وب‌سایت اصلی بازیابی شده است. برای مقایسهٔ متن و بررسی تصویرها، نسخهٔ منبع را ببینید.</p><a href="{esc(post['source'])}" rel="noopener noreferrer">مشاهدهٔ نسخهٔ آرشیوی ↗</a></aside></main>'''
        (SITE / 'posts' / f'{ident}.html').write_text(shell(post['title'], body, '../', post['text']), encoding='utf-8')
        search.append({'id': ident, 'title': post['title'], 'text': post['text'], 'excerpt': excerpt(post), 'date': published, 'year': published[:4], 'tags': post['tags'], 'kind': post['kind']})
    write_json(SITE / 'search-index.json', search)
    years = sorted({p['year'] for p in search if p['year']}, reverse=True)
    body = f'''<main id="main" class="home"><section class="hero"><p class="eyebrow">۵۲ هرتز / آرشیو علم و فلسفه</p><h1>اندیشه‌ها را<br><em>دوباره بخوانیم.</em></h1><p>نوشته‌های بازیابی‌شده از وب‌سایت علم و فلسفه؛ برای خواندن، جستجو و بازگشت به پرسش‌ها.</p><p class="count"><strong>{len(unique):,}</strong> صفحهٔ بازیابی‌شده</p></section>
<section class="search-panel" aria-label="جستجوی نوشته‌ها"><label for="query">در عنوان و متن نوشته‌ها جستجو کنید</label><div class="search-controls"><input id="query" type="search" placeholder="مثلاً: کیهان، آگاهی، فلسفه…" autocomplete="off"><label class="year-label" for="year">سال انتشار<select id="year"><option value="">همهٔ سال‌ها</option>{''.join(f'<option value="{year}">{year}</option>' for year in years)}</select></label></div><p id="search-status" role="status" aria-live="polite">آخرین نوشته‌های بازیابی‌شده</p></section>
<section id="results" class="cards" aria-label="نوشته‌ها">{''.join(card(r['post'],r['id']) for r in unique[:24])}</section><button id="load-more" class="load-more" hidden>نمایش نوشته‌های بیشتر</button><noscript><p>جستجو به جاوااسکریپت نیاز دارد. <a href="archive.html">فهرست کامل نوشته‌ها</a> بدون جاوااسکریپت در دسترس است.</p></noscript></main>'''
    (SITE / 'index.html').write_text(shell('علم و فلسفه', body, script=True), encoding='utf-8')
    archive = '<main id="main" class="archive"><p class="eyebrow">فهرست کامل</p><h1>همهٔ نوشته‌ها</h1><p>مرتب‌شده بر اساس تاریخ انتشار ثبت‌شده در صفحهٔ اصلی هر نوشته؛ سال‌ها میلادی‌اند.</p>'
    for year in years + ['']:
        group = [p for p in search if p['year'] == year]
        if not group:
            continue
        archive += f'<section><h2>{year or "تاریخ انتشار نامشخص"} <small>({len(group)})</small></h2><ul class="archive-list">'
        archive += ''.join(f'<li><a href="posts/{p["id"]}.html">{esc(p["title"])}</a><time dir="ltr">{p["date"]}</time></li>' for p in group)
        archive += '</ul></section>'
    archive += '</main>'
    (SITE / 'archive.html').write_text(shell('همهٔ نوشته‌ها', archive), encoding='utf-8')
    queue = json.loads((RECOVERY / 'queue.json').read_text(encoding='utf-8'))
    unresolved = len(queue) - len(recovered)
    image_counts = Counter(i['status'] for i in images.values())
    saved_images = sum(i.get('status') == 'saved' and i.get('mime', '').startswith('image/') for i in images.values())
    saved_audio = sum(i.get('status') == 'saved' and i.get('mime', '').startswith('audio/') for i in images.values())
    report = {'cutoff': CUTOFF, 'candidates': len(queue), 'processed': len(records), 'recovered_urls': len(recovered), 'unique_pages': len(unique), 'unresolved_or_pending': unresolved, 'media': dict(image_counts), 'saved_image_references': saved_images, 'saved_audio_references': saved_audio, 'generated_at': datetime.now(timezone.utc).isoformat()}
    report['unique_image_files'] = len({i['path'] for i in images.values() if i.get('status') == 'saved' and i.get('mime', '').startswith('image/')})
    report['unique_audio_files'] = len({i['path'] for i in images.values() if i.get('status') == 'saved' and i.get('mime', '').startswith('audio/')})
    write_json(RECOVERY / 'report.json', report)
    write_json(SITE / 'recovery-summary.json', report)
    about = f'''<main id="main" class="reader"><p class="eyebrow">دربارهٔ این نسخه</p><h1>حفظ نوشته‌ها، با ذکر منبع</h1><div class="article-content"><p>این وب‌سایت، نسخهٔ ایستای بازیابی‌شدهٔ «علم و فلسفه | دکتر آرین رسولی» در نشانی 52hertzz.com است. این بازسازی به معنی وابستگی به نویسنده یا تأیید او نیست.</p><h2>چه چیزی بازیابی شده است؟</h2><p>تا این مرحله، {len(recovered)} نشانی و {len(unique)} متن غیرتکراری از {len(queue)} صفحهٔ نامزد بازیابی ذخیره شده است. {unresolved} نشانی هنوز بازیابی نشده یا در انتظار بررسی است. تعداد ارجاع‌های تصویری ذخیره‌شده: {saved_images}؛ ارجاع‌های صوتی ذخیره‌شده: {saved_audio}. یک فایل ممکن است با چند نشانی ثبت شده باشد.</p><p>منابع این مجموعه از ثبت‌های Wayback Machine تا پایان ۱ مارس ۲۰۲۶ انتخاب شده‌اند. تاریخ ثبت آرشیوی با تاریخ انتشار مقاله متفاوت است؛ هر دو، هرجا موجود باشند، در صفحهٔ نوشته نمایش داده می‌شوند.</p><h2>محدودیت‌های آرشیو</h2><p>این مجموعه لزوماً شامل همهٔ مطالب وب‌سایت اصلی نیست. نوشته‌های ذخیره‌نشده، تصویرهای مفقود و امکانات پویای سایت ممکن است قابل بازیابی نباشند. دیدگاه‌های کاربران و فرم‌های سایت اصلی در این نسخه منتقل نشده‌اند. لینک مطالب بازیابی‌نشده به Wayback Machine هدایت می‌شود.</p><p>متن کامل سه نوشتهٔ تازهٔ صفحهٔ اصلی، «مذاکرات ایران و آمریکا در عمان»، «کنش‌گران مرزی یا کنش‌گران فرضی؟» و «باران مصنوعی چیست؟»، در این مجموعه بازیابی نشده است. صفحه‌های «مطالعات»، «تماس با ما» و «درباره ما» نیز ثبت موفقی در نمایهٔ بررسی‌شده ندارند.</p><h2>متن و اعتبار نویسندگی</h2><p>متن‌ها بازنویسی نشده‌اند؛ قالب سایت، کدهای اجرایی، تبلیغات و فرم‌ها حذف شده‌اند. حقوق و اعتبار نوشته‌ها متعلق به نویسندگان اصلی است. در پایان هر نوشته، پیوند منبع آرشیوی آن قرار دارد.</p><p><a href="recovery-summary.json">گزارش آماری بازیابی</a></p></div></main>'''
    (SITE / 'about.html').write_text(shell('دربارهٔ بازیابی', about), encoding='utf-8')
    if any(i.get('encoding') for i in images.values()):
        about = about.replace('<h2>متن و اعتبار نویسندگی</h2>', '<p>فایل‌های صوتی برای پخش در وب کم‌حجم شده‌اند؛ نسخه‌های اصلی بازیابی‌شده در مجموعهٔ محلی نگه‌داری می‌شوند.</p><h2>متن و اعتبار نویسندگی</h2>')
        (SITE / 'about.html').write_text(shell('دربارهٔ بازیابی', about), encoding='utf-8')
    (SITE / '404.html').write_text(shell('صفحه پیدا نشد', '<main id="main" class="reader"><h1>این صفحه پیدا نشد</h1><p>نشانی را بررسی کنید یا از صفحهٔ اصلی و فهرست نوشته‌ها کمک بگیرید.</p></main>', '/52hertz/'), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
