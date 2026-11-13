"""Check the exported publication and prepare page images for visual review."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json
import re
import csv
import pymupdf as fitz
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw

SUITE = Path(__file__).resolve().parents[1]
OUT = SUITE / 'Final_V0.2'
REVIEW = OUT / 'review'
NAME = 'AIAE_Master_Blueprint_V0.2_Refined'
source = SUITE / 'AIAE_Master_Sign_Off.html'
original = BeautifulSoup(source.read_text(), 'html.parser')
final = BeautifulSoup((OUT / (NAME+'.html')).read_text(), 'html.parser')
manifest = json.loads((REVIEW/'Refinement_Manifest.json').read_text())
validation = json.loads((REVIEW/'Final_Validation.json').read_text())
pages = final.select('main > section.page')
pdf = fitz.open(OUT / (NAME+'.pdf'))
assert sha256(source.read_bytes()).hexdigest() == manifest['original_sha256']
assert len(pdf) == len(pages)
features = lambda s: Counter((e['data-feature'],e.get('data-delivery-status'),e.get('data-poc-included')) for e in s.select('[data-feature]'))
assert features(original) == features(final)
assert sum(len(final.find(id=f'JAPAN-capabilities-{i}').select('tbody tr')) for i in (1,2,3)) == 18
assert all(final.find(id=f'JAPAN-capabilities-{i}')['data-part-code']=='4' for i in (1,2,3))
assert not final.select('[id^="RES-REGISTER-"]')
assert not validation['checks']['duplicate_ids'] and not validation['checks']['broken_anchors']
assert not any(validation['geometry'].values()) and not any(validation['responsive'].values())
assert not validation['errors']
assert validation['checks']['signoff_versions'] == ['0.2']*4
assert validation['checks']['signoff_decisions'] == ['Not recorded']*4

page_by_id={p['id']:i+1 for i,p in enumerate(pages)}
for link in final.select('.ref-page'):
    assert int(link.get_text()) == page_by_id[link['data-target']]
for a in final.select('a[href]'):
    assert a['href'].startswith(('#','https:','data:')), a['href']
    if a['href'].startswith('#'):
        assert final.find(id=a['href'][1:]), a['href']

image_dir=REVIEW/'contact_sheets';image_dir.mkdir(exist_ok=True)
for old in image_dir.glob('*.png'):old.unlink()
text_hashes=[];pixel_hashes=[];orientations=Counter();pdf_links=0;small_body=[]
for n,p in enumerate(pdf):
    t=p.get_text()
    assert f'Page {n+1} of {len(pdf)}' in t, n+1
    assert len(t.strip())>90, n+1
    text_hashes.append(sha256(t.encode()).hexdigest())
    pix=p.get_pixmap(matrix=fitz.Matrix(.4,.4))
    pixel_hashes.append(sha256(pix.samples).hexdigest())
    orientations['landscape' if p.rect.width>p.rect.height else 'portrait']+=1
    pdf_links+=len(p.get_links())
    for block in p.get_text('dict')['blocks']:
        for line in block.get('lines',[]):
            for span in line['spans']:
                # Titles, captions, diagram labels and navigation are separately inspected.
                if len(span['text'])>80 and span['size']<8:
                    small_body.append({'page':n+1,'size':round(span['size'],1),'text':span['text'][:90]})

for start in range(0,len(pdf),16):
    sheet=Image.new('RGB',(1160,1720),'#c5ced5');draw=ImageDraw.Draw(sheet)
    for j in range(min(16,len(pdf)-start)):
        p=pdf[start+j];pix=p.get_pixmap(matrix=fitz.Matrix(280/p.rect.width,280/p.rect.width))
        im=Image.frombytes('RGB',[pix.width,pix.height],pix.samples);im.thumbnail((280,396))
        x=5+(j%4)*290;y=22+(j//4)*430
        sheet.paste(im,(x,y));draw.text((x,y-17),str(start+j+1),fill='black')
    sheet.save(image_dir/f'{start+1:03d}-{min(start+16,len(pdf)):03d}.png')

result={
 'source_sha256':sha256(source.read_bytes()).hexdigest(),'original_unchanged':True,
 'html_pages':len(pages),'pdf_pages':len(pdf),'orientations':dict(orientations),
 'feature_records_preserved':sum(features(final).values()),'japan_capabilities_preserved':18,
 'exact_section_index_entries':len(final.select('.ref-page')),'pdf_link_annotations':pdf_links,
 'continuous_pdf_footers':True,'small_long_text_spans':small_body,
 'all_pages_rasterized':True,'contact_sheets':len(list(image_dir.glob('*.png'))),
 'page_text_hashes':text_hashes,'page_pixel_hashes':pixel_hashes,
 'html_sha256':sha256((OUT/(NAME+'.html')).read_bytes()).hexdigest(),
 'pdf_sha256':sha256((OUT/(NAME+'.pdf')).read_bytes()).hexdigest(),
}
prior=REVIEW/'Publication_Regression.json'
if prior.exists():
    previous=json.loads(prior.read_text())
    result['repeat_render_same_text']=previous['page_text_hashes']==text_hashes
    result['repeat_render_same_pixels']=previous['page_pixel_hashes']==pixel_hashes
prior.write_text(json.dumps(result,indent=2))
changes=json.loads((REVIEW/'Refinement_Changes.json').read_text())
changes.append(dict(section='Publication-wide',severity='Medium',issue='Readability, contents numbering and pagination needed a rendered correction pass.',action='Applied consistent type and tables, balanced section indexes, corrected contents-number overlap, split dense sections at content boundaries and checked every PDF page.'))
with (OUT/'Issue_and_Change_Register.csv').open('w',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=['section','severity','issue','action']);writer.writeheader();writer.writerows(changes)
print(json.dumps({k:v for k,v in result.items() if 'hash' not in k},indent=2))
