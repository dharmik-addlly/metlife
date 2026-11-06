"""Make publication links portable, then verify the rendered PDF itself."""
from pathlib import Path
from urllib.parse import unquote, urlsplit
import json
import sys

try:
    import pymupdf
except ImportError:
    # Reuse the PDF tools already provisioned for this workspace's reviews.
    sys.path.insert(0, '/tmp/aiae-pdf-tools')
    import pymupdf

path = Path(sys.argv[1]).resolve()
doc = pymupdf.open(path)
rewritten = 0
for page in doc:
    for link in page.get_links():
        if link.get('file'):
            source_url = urlsplit(link['file'])
            target = Path(unquote(source_url.path))
            if target.is_absolute():
                relative = target.relative_to(path.parent)
                assert (path.parent / relative).is_file(), relative
                companion_pdf = (path.parent / relative).with_suffix('.pdf')
                if target.suffix == '.html' and companion_pdf.is_file():
                    from lxml import html
                    page_number = 0
                    if source_url.fragment:
                        tree = html.parse(str(target))
                        pages = tree.xpath('//main[@id="document"]/section')
                        anchors = tree.xpath('//*[@id=$anchor]', anchor=unquote(source_url.fragment))
                        if anchors:
                            section = next((p for p in [anchors[0]] + list(anchors[0].iterancestors()) if p in pages), None)
                            if section is not None: page_number = pages.index(section)
                    link.update(kind=pymupdf.LINK_GOTOR, file=companion_pdf.relative_to(path.parent).as_posix(), page=page_number, to=pymupdf.Point(0,0), zoom=0)
                else:
                    link['file'] = relative.as_posix() + ('#' + source_url.fragment if source_url.fragment else '')
                page.update_link(link)
                rewritten += 1
if rewritten:
    temp = path.with_suffix('.portable.pdf')
    doc.save(temp, garbage=4, deflate=True)
    doc.close()
    temp.replace(path)
    doc = pymupdf.open(path)
issues = []
for number, page in enumerate(doc, 1):
    if abs(page.rect.width-595.276)>1 or abs(page.rect.height-841.89)>1:
        issues.append([number, 'Non-A4 page'])
    if number > 1 or 'Executive_Summary' in path.name:
        if f'Page {number} of {len(doc)}' not in page.get_text():
            issues.append([number, 'Missing or wrong footer'])
    for block in page.get_text('blocks'):
        if block[0]<-1 or block[1]<-1 or block[2]>page.rect.width+1 or block[3]>page.rect.height+1:
            issues.append([number, 'Text outside page'])
    for link in page.get_links():
        if link.get('kind') == pymupdf.LINK_GOTO and not 0 <= link.get('page', -1) < len(doc):
            issues.append([number, 'Invalid internal PDF destination'])
        if link.get('file') and not (path.parent / unquote(urlsplit(link['file']).path)).is_file():
            issues.append([number, 'Missing linked file', link['file']])
result = {'pages': len(doc), 'portable_links': rewritten, 'issues': issues, 'text_extractable': all(page.get_text().strip() for page in doc), 'scope': 'Rendered PDF geometry, text boundaries, footer numbering and link destinations; no implementation validation.'}
path.with_suffix('.pdf-validation.json').write_text(json.dumps(result, indent=2))
assert not issues and result['text_extractable'], result
print(json.dumps(result))
