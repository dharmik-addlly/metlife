"""Presentation-only adaptation of the local blueprint V2.4 visual reference."""
from pathlib import Path

def apply_v24_design(soup):
    main=soup.find(id='document')
    if 'blueprint-v24' not in main.get('class',[]):
        main['class']=main.get('class',[])+['blueprint-v24']
    prior=soup.find('style',id='master-v24-design')
    if prior:prior.decompose()
    style=soup.new_tag('style',id='master-v24-design')
    style.string=Path(__file__).with_name('master_v24_design.css').read_text()
    soup.head.append(style)
