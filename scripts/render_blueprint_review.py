"""Render every PDF page and contact sheet for publication visual review."""
from pathlib import Path
import sys,json
import pymupdf as fitz
from PIL import Image,ImageDraw
q=Path(sys.argv[1]);d=fitz.open(q/'blueprint.pdf');out=q/'pages';out.mkdir(exist_ok=True)
for i,page in enumerate(d):page.get_pixmap(matrix=fitz.Matrix(1.4,1.4),alpha=False).save(out/f'{i+1:03d}.png')
for start in range(0,len(d),6):
 sheet=Image.new('RGB',(1530,1450),'#ccd5db');draw=ImageDraw.Draw(sheet)
 for j in range(6):
  n=start+j
  if n>=len(d):break
  im=Image.open(out/f'{n+1:03d}.png');im.thumbnail((490,693));x=(j%3)*510+10;y=(j//3)*725+25;sheet.paste(im,(x,y));draw.text((x,y-18),f'PAGE {n+1}',fill='black')
 sheet.save(q/f'contact-{start//6+1:02d}.jpg',quality=90)
# Check every page for A4 geometry, text outside bounds, page labels and evaluator IDs.
issues=[]
for i,p in enumerate(d):
 if abs(p.rect.width-595)>2 or abs(p.rect.height-842)>2:issues.append([i+1,'not A4'])
 if f'Page {i+1} of {len(d)}' not in p.get_text():issues.append([i+1,'footer missing'])
 for b in p.get_text('blocks'):
  if b[0]<0 or b[1]<0 or b[2]>p.rect.width+1 or b[3]>p.rect.height+1:issues.append([i+1,'outside bounds',b[:4]])
text='\n'.join(p.get_text() for p in d)
import re
ids=re.findall(r'\b(?:D[1-6]|\d{2})-[REJ]\d{2}\b',text)
result={'pages':len(d),'issues':issues,'evaluator_ids':len(ids),'unique_evaluator_ids':len(set(ids))}
(q/'pdf-audit.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
