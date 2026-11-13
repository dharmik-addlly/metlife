"""Shared document-cover layout for the PRD and Solution Architecture."""
from pathlib import Path
from bs4 import BeautifulSoup


def refine_cover(cover, owner):
    classes=list(cover.get('class', []))
    if 'refined-part-cover' not in classes:classes.append('refined-part-cover')
    cover['class']=classes
    old=cover.select_one('.publication-owner')
    if old:old.decompose()
    line=BeautifulSoup('<p class="publication-owner">Document owner <strong></strong></p>','html.parser').p
    line.strong.string=owner
    cover.select_one('.publication-type').insert_after(line)
    return cover


def install_cover_style(soup):
    old=soup.find(id='part-cover-design-style')
    if old:old.decompose()
    style=soup.new_tag('style',id='part-cover-design-style')
    style.string=Path(__file__).with_suffix('.css').read_text()
    soup.head.append(style)
