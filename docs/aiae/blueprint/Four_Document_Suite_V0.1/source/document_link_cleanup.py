"""Remove ancillary download/link strips while retaining useful explanatory prose."""
import re


def remove_reference_strips(page):
    removed=[]
    for p in list(page.select('.content > p')):
        if p.find_parent('nav') or 'v24-full-contents' in p.get('class',[]):continue
        links=p.find_all('a')
        if not links:continue
        text=p.get_text(' ',strip=True)
        if any(a.has_attr('download') for a in links):
            # This qualification is material; only its download strip is removed.
            if text.startswith('Required design;'):
                p.clear();p.append('Required design; configuration and external-result handling remain unverified.')
            else:removed.append(text);p.decompose()
            continue
        remaining=text
        for a in links:remaining=remaining.replace(a.get_text(' ',strip=True),'')
        if not re.sub(r'[\s·.,:;→←/–—-]','',remaining):
            removed.append(text);p.decompose()
    for caption in list(page.select('figcaption')):
        if caption.select_one('a[download]'):
            removed.append(caption.get_text(' ',strip=True));caption.decompose()
    for link in list(page.select('a[download]')):
        # Keep the diagram itself when it was wrapped in a download anchor.
        if link.find(['img','svg']):link.unwrap()
        else:link.decompose()
    return removed
