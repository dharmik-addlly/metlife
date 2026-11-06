"""Render the blueprint's editable source into consistently sized A4 pages."""

from __future__ import annotations

import base64
import re
from collections import Counter
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pymupdf

from blueprint_visuals import CSS as VISUAL_CSS, format_narrative


NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
}
W = "{" + NS["w"] + "}"
R = "{" + NS["r"] + "}"


REPORT_CSS = r"""
.report-sheet{font-family:Arial,Helvetica,sans-serif;background:#fff;print-color-adjust:exact;-webkit-print-color-adjust:exact;overflow:hidden;content-visibility:visible}
.report-sheet.landscape{width:297mm;height:210mm;page:report-landscape}
.report-header{height:56px;background:linear-gradient(110deg,#082c45,#145d73);color:#fff;display:flex;align-items:center;justify-content:space-between;padding:0 52px;font-size:9px;letter-spacing:.7px;gap:20px}
.report-header strong{font-size:11px;letter-spacing:.15px}.report-header span{text-align:right;color:#bde3e8;max-width:57%}
.report-main{position:absolute;top:86px;left:52px;right:52px;bottom:73px;display:flex;flex-direction:column;--body-size:14px;--line-height:1.5;--rhythm:10px;color:#2c4b5d}
.report-title{flex-shrink:0;margin-bottom:20px;border-bottom:3px solid #24aa9f;padding-bottom:15px}.report-kicker{margin:0 0 9px;font-size:10px;line-height:1.35;color:#087a83;font-weight:700;letter-spacing:.8px;text-transform:uppercase}
.report-title h1{margin:0;color:#103f59;font-size:29px;line-height:1.14;letter-spacing:-.55px;font-weight:700}
.report-flow{flex:1;min-height:0;font-size:var(--body-size);line-height:var(--line-height)}
.report-flow p{margin:0 0 var(--rhythm)}.report-flow h2,.report-flow h3{color:#103f59;break-after:avoid;margin:calc(var(--rhythm)*1.35) 0 calc(var(--rhythm)*.7);font-weight:700;line-height:1.25}
.report-flow h2{font-size:1.19em}.report-flow h3{font-size:1.08em}.report-flow>h2:first-child,.report-flow>h3:first-child{margin-top:0}
.report-flow .label{font-size:.86em;color:#087a83;font-weight:700;letter-spacing:.35px;line-height:1.4;margin-top:var(--rhythm)}
.report-flow .caption{font-size:.88em;color:#526f80;line-height:1.45;margin-top:6px}.report-flow .compact{font-size:.94em}.report-flow .bullet{padding:9px 12px;border-left:3px solid #b7dbdc;background:#f2f7f9;break-inside:avoid}
.report-flow a{color:#087abd;text-decoration:none}.report-flow a:hover{text-decoration:underline}.report-flow b,.report-flow strong{color:#103f59}
.report-flow figure{margin:8px 0 14px;break-inside:avoid}.report-flow figure img{display:block;width:100%;height:auto;max-height:var(--figure-height,420px);object-fit:contain;object-position:center}
.report-flow .image-caption{font-size:.86em;color:#526f80}
.table-region{margin:0 0 var(--rhythm);break-inside:avoid}.report-flow table{width:100%;border-collapse:separate;border-spacing:0;table-layout:fixed;font-size:.94em;line-height:var(--line-height);border:1px solid #d4e2e9;border-radius:7px;overflow:hidden}
.report-flow th{background:#103f59;color:#fff;font-weight:700;text-align:left;font-size:.94em;vertical-align:middle;padding:calc(var(--rhythm)*.7 + 2px) 10px;border-right:1px solid #ffffff26}
.report-flow td{padding:calc(var(--rhythm)*.7 + 1px) 10px;vertical-align:top;border-right:1px solid #dbe6ec;border-bottom:1px solid #dbe6ec;overflow-wrap:break-word}
.report-flow td:first-child{font-weight:600;color:#103f59}.report-flow td:last-child,.report-flow th:last-child{border-right:0}.report-flow tr:last-child td{border-bottom:0}.report-flow tbody tr:nth-child(even){background:#f0f6f8}.report-flow td p,.report-flow th p{margin:0 0 5px}.report-flow td p:last-child,.report-flow th p:last-child{margin-bottom:0}.report-flow th strong,.report-flow th b{color:#fff}
.report-flow .note{padding:14px 17px;border-left:4px solid #24aa9f;background:#eaf4f7;border-radius:0 6px 6px 0;break-inside:avoid}
.report-flow .note p{margin:6px 0 0}.report-flow .preface{font-size:.9em;line-height:1.45;background:#f0f6f8;padding:11px 14px;border-left:3px solid #24aa9f;margin-bottom:var(--rhythm)}
.report-flow .brief-panels{height:100%;display:grid;grid-auto-rows:1fr;gap:20px}.report-flow .brief-panels section{display:flex;align-items:center;padding:28px 32px;background:#edf5f8;border-left:4px solid #24aa9f;border-radius:0 8px 8px 0}.report-flow .brief-panels p{font-size:1.08em;line-height:1.75;margin:0}
.report-flow .revision{position:static!important;width:auto!important;left:auto!important;top:auto!important;margin-top:16px}
.report-flow .update-panel{font-size:.92em;line-height:1.45;padding:14px 16px;box-shadow:none;border-color:#cbdfe7;border-left:4px solid #24aa9f;border-radius:0 7px 7px 0}
.report-flow .update-panel h3{font-size:1.08em;margin:0 0 8px}.report-flow .update-panel p{margin:0 0 7px}.report-flow .update-panel .fine{font-size:.91em;line-height:1.4}.report-flow .mini-table{font-size:.9em}.report-flow .mini-table td,.report-flow .mini-table th{padding:5px 7px}.report-flow .mini-table th{background:#e5eff4;color:#103f59}
.report-flow .trace span{font-size:.9em}.report-flow .field-grid,.report-flow .check-grid,.report-flow .step-grid{gap:7px 10px}.report-flow .field-grid span,.report-flow .check-grid span,.report-flow .step-grid span{padding:5px 6px}.report-flow .stage-grid>div{min-height:0;padding:5px 0}
.report-flow.columns{column-count:2;column-gap:25px;column-fill:balance}.report-flow.columns>*{break-inside:avoid}.report-flow.columns h2,.report-flow.columns h3{break-after:avoid}.report-flow.columns .revision{column-span:all}
.report-flow .card-grid{display:grid;grid-template-columns:1fr 1fr;gap:var(--rhythm);margin:var(--rhythm) 0}.report-flow .content-card{border:1px solid #d7e4e9;border-top:3px solid #24aa9f;border-radius:0 6px 6px 6px;padding:calc(var(--rhythm)*.7 + 3px) calc(var(--rhythm)*.6 + 7px);background:#f8fbfc;break-inside:avoid}.report-flow .content-card h2,.report-flow .content-card h3{margin:0 0 calc(var(--rhythm)*.8)}.report-flow .content-card p{font-size:.96em;margin-bottom:calc(var(--rhythm)*.7)}.report-flow .content-card p:last-child{margin-bottom:0}
.report-flow .process-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:var(--rhythm) 0}.report-flow .process-grid section{border-top:3px solid #24aa9f;background:#eef6f8;padding:9px 11px}.report-flow .process-grid h3{font-size:1em;margin:4px 0 7px}.report-flow .process-grid p{font-size:.92em;margin:0}.report-flow .process-number{color:#087a83;font-weight:700;letter-spacing:.5px}
.report-flow .journey-strip{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 15px}.report-flow .journey-strip p{flex:1;padding:7px 8px;background:#e9f4f5;color:#086f78;font-size:.83em;font-weight:600;text-align:center;margin:0;border-radius:4px}
.report-flow .parallel-tables{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:12px 0}.report-flow .parallel-tables table{font-size:.9em}.report-flow .parallel-tables td,.report-flow .parallel-tables th{padding:5px 6px}.report-flow .parallel-tables td{vertical-align:middle}
.report-flow .agent-steps{list-style:none;padding:0;margin:var(--rhythm) 0;display:grid;grid-template-columns:1fr 1fr;gap:var(--rhythm)}.report-flow .agent-steps li{padding:10px 12px;background:#f1f7f9;border:1px solid #d5e6eb;border-radius:5px;break-inside:avoid}.report-flow .agent-steps h3{font-size:1em;margin:0 0 6px}.report-flow .agent-steps h3 b{color:#087a83;margin-right:6px}.report-flow .agent-steps p{font-size:.94em;margin:0}
.report-flow .agent-example{padding:13px 15px;background:#eaf4f7;border-top:3px solid #24aa9f;border-radius:0 0 6px 6px;margin-top:var(--rhythm)}.report-flow .agent-example>h3{font-size:1em;margin:0 0 10px}.report-flow .example-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:15px}.report-flow .example-grid h4{font-size:.85em;text-transform:uppercase;letter-spacing:.3px;color:#087a83;margin:0 0 6px}.report-flow .example-grid p{font-size:.91em;margin:0}
.report-flow.spread{display:flex;flex-direction:column;justify-content:space-between;gap:8px}.report-flow.spread>*{flex-shrink:0}.report-flow.spread>.table-region td{vertical-align:middle}.report-flow.spread>.card-grid{flex:1 0 auto;grid-auto-rows:1fr}.report-flow.spread>.card-grid .content-card{display:flex;flex-direction:column;justify-content:center}.report-flow.spread>.note{margin-bottom:0}
.report-flow.spread>.revision{margin-top:5px}.report-flow.spread>figure img{max-height:var(--figure-height,420px);min-height:0}
.report-footer{position:absolute;bottom:24px;left:52px;right:52px;border-top:1px solid #cbdde5;padding-top:12px;display:flex;align-items:center;gap:20px;color:#527082;font-size:10px;line-height:1.3}.report-footer span:first-child{flex:1}.report-footer a{color:#087abd;text-decoration:none;font-weight:600}.report-sheet::after{content:"";position:absolute;left:0;bottom:0;right:0;height:5px;background:linear-gradient(90deg,#087abd 0 68%,#24aa9f 68% 91%,#9ac653 91%)}
.report-flow .contents-entry{display:flex;gap:16px;align-items:baseline;padding:8px 0;border-bottom:1px solid #dce7ec;margin:0;line-height:1.3}.contents-entry a{flex:1;display:flex;justify-content:space-between;gap:14px;color:#103f59}.contents-entry .destination{color:#087abd;font-weight:700}
.report-flow.contents-columns{display:grid;grid-template-columns:1fr 1fr;grid-auto-flow:column;gap:0 26px}.report-flow.contents-columns .contents-intro{grid-column:1/-1;margin-bottom:16px}
@media print{.report-sheet{break-inside:avoid;page-break-inside:avoid}.report-header{background:#103f59}.report-main{font-family:Arial,Helvetica,sans-serif}}
@page report-landscape{size:A4 landscape;margin:0}
"""


SCRIPT = r"""
const allPages = [...document.querySelectorAll('.sheet')];
function fitReportPages() {
  const results=[];
  document.querySelectorAll('.report-main').forEach(main=>{
    const flow=main.querySelector('.report-flow');
    flow.classList.remove('spread','columns');
    flow.querySelectorAll('table').forEach(table=>table.style.height='');
    const available=flow.clientHeight;
    let size=14, rhythm=10, line=1.5, figureHeight=420;
    const set=()=>{main.style.setProperty('--body-size',size+'px');main.style.setProperty('--rhythm',rhythm+'px');main.style.setProperty('--line-height',line);main.style.setProperty('--figure-height',figureHeight+'px');};
    const tooLarge=()=>flow.scrollHeight>available+1 || flow.scrollWidth>flow.clientWidth+1 || [...flow.children].some(el=>el.getBoundingClientRect().bottom>main.getBoundingClientRect().bottom+.25);
    set();
    if(tooLarge() && !flow.querySelector('table,figure,.card-grid,.contents-entry,.visual-grid,.rail-steps,.journey-board,.comparison-grid,.lifecycle-map,.bullet-grid')) {
      flow.classList.add('columns');
    }
    if(flow.querySelector('figure'))for(let i=0;i<15 && tooLarge();i++){figureHeight=Math.max(150,figureHeight-20);set();}
    for(let i=0;i<24 && tooLarge();i++){
      size=Math.max(11,size-.18);rhythm=Math.max(4,rhythm-.4);line=Math.max(1.3,line-.009);set();
    }
    if(!tooLarge() && !flow.classList.contains('columns')) {
      for(let i=0;i<15;i++){
        const previous=size;size=Math.min(16.5,size+.2);set();
        if(tooLarge()){size=previous;set();break;}
      }
      if(!tooLarge() && !flow.classList.contains('contents-columns')) {
        const children=[...flow.children];
        const tables=children.filter(child=>child.classList.contains('table-region'));
        if(tables.length===1 && !flow.querySelector('.card-grid,.visual-grid,.rail-steps,.journey-board')){
          const other=children.filter(child=>child!==tables[0]).reduce((sum,child)=>sum+child.getBoundingClientRect().height+parseFloat(getComputedStyle(child).marginTop)+parseFloat(getComputedStyle(child).marginBottom),0);
          const table=tables[0].querySelector('table');
          const target=available-other-12*(children.length-1)-rhythm;
          if(target>table.getBoundingClientRect().height)table.style.height=target+'px';
        }
        flow.classList.add('spread');
        if(tooLarge()){flow.classList.remove('spread');flow.querySelectorAll('table').forEach(table=>table.style.height='');}
      }
    }
    const bottom=Math.max(...[...flow.children].map(el=>el.getBoundingClientRect().bottom));
    const overflow=Math.max(0,Math.round(bottom-main.getBoundingClientRect().bottom),flow.scrollWidth-flow.clientWidth);
    const page=main.closest('.sheet');
    page.dataset.overflow=overflow;
    results.push({page:Number(page.id.slice(5)),font:Number(size.toFixed(2)),overflow});
  });
  document.body.dataset.layout=results.some(r=>r.overflow>1)?'overflow':'pass';
  window.blueprintLayout=results;
}
fitReportPages();
document.fonts.ready.then(fitReportPages);
window.addEventListener('beforeprint',fitReportPages);
const requested=Number(new URLSearchParams(location.search).get('page'));
if(requested>=1 && requested<=allPages.length){document.body.classList.add('single');document.getElementById('page-'+requested).classList.add('is-selected');}
document.getElementById('go-page').addEventListener('click',()=>{const n=Number(document.getElementById('page-number').value);if(n>=1 && n<=allPages.length)document.getElementById('page-'+n).scrollIntoView();});
document.getElementById('page-number').addEventListener('keydown',e=>{if(e.key==='Enter')document.getElementById('go-page').click();});
document.getElementById('search-status').textContent=allPages.length+' pages · aligned A4 layout';
"""


def needs_space(left: str, right: str) -> bool:
    return bool(left and right and re.search(r'[\w?:.)]$', left) and re.match(r'[\w(]', right))


def plain(el: ET.Element) -> str:
    result = ""
    for node in el.iter(W + "t"):
        text = node.text or ""
        result += (" " if needs_space(result, text) else "") + text
    return result


class Source:
    def __init__(self, path: Path):
        self.zip = ZipFile(path)
        self.rels = {
            rel.attrib["Id"]: rel.attrib["Target"]
            for rel in ET.fromstring(self.zip.read("word/_rels/document.xml.rels"))
        }
        body = ET.fromstring(self.zip.read("word/document.xml")).find("w:body", NS)
        self.pages: list[list[ET.Element]] = [[]]
        for el in body:
            if el.tag == W + "sectPr" or el.find(".//w:sectPr", NS) is not None:
                self.pages.append([])
            else:
                self.pages[-1].append(el)
        self.pages = [page for page in self.pages if page]
        if len(self.pages) != 192:
            raise ValueError("Expected 192 source sections")
        self.pdf = None
        self.current_page = 0
        self.image_index = 0
        self.diagram_cache = {}

    def diagram(self) -> str:
        """Use complete PDF figures; the Word export clips several image canvases."""
        number=self.current_page
        if number not in self.diagram_cache:
            page=self.pdf[number-1]
            drawings=page.get_drawings()
            white=[d['rect'] for d in drawings if d.get('fill') and all(v>.99 for v in d['fill']) and d['rect'].y0>100 and d['rect'].width>300 and d['rect'].height>60]
            if 88<=number<=115:
                stop=min(b[1] for b in page.get_text('blocks') if b[4].startswith('01') and b[0]<62)
                candidates=[r for r in white if r.y0>190 and r.y1<stop-4]
                rectangles=[max(candidates,key=lambda r:r.get_area())]
            elif number==32:
                rectangles=[d['rect'] for d in drawings if d.get('fill') and 450<d['rect'].width<500 and d['rect'].height>60 and d['rect'].y0>100]
                rectangles.sort(key=lambda r:r.y0)
            elif number in (28,30):
                rectangles=[max(white,key=lambda r:r.get_area())]
            elif number in (120,121):
                rectangles=sorted(white,key=lambda r:r.y0)
            else:
                raise ValueError(f'No diagram crop defined for source page {number}')
            images=[]
            for rect in rectangles:
                crop=(rect+(-3,-3,3,3)) & page.rect
                pixmap=page.get_pixmap(matrix=pymupdf.Matrix(2,2),clip=crop,alpha=False)
                images.append('data:image/png;base64,'+base64.b64encode(pixmap.tobytes('png')).decode())
            self.diagram_cache[number]=images
        data=self.diagram_cache[number][self.image_index]
        self.image_index+=1
        return f'<img alt="Complete workflow diagram, source page {number}, figure {self.image_index}" src="{data}">'

    def inline(self, el: ET.Element) -> str:
        if el.tag == W + "t":
            return escape(el.text or "")
        if el.tag == W + "br":
            return "<br>"
        if el.tag == W + "tab":
            return " "
        if el.tag == W + "drawing":
            if self.pdf is not None:
                return self.diagram()
            blip = el.find(".//a:blip", NS)
            if blip is None:
                return ""
            target = self.rels[blip.attrib[R + "embed"]]
            data = self.zip.read("word/" + target)
            kind = "jpeg" if target.lower().endswith((".jpg", ".jpeg")) else "png"
            return '<img alt="Blueprint workflow diagram" src="data:image/' + kind + ';base64,' + base64.b64encode(data).decode() + '">'
        chunks = []
        previous_text = ""
        previous_bold = False
        style = el.find('w:pPr/w:pStyle', NS)
        in_cell = style is not None and style.attrib.get(W+'val','').startswith('Table')
        for child in el:
            if child.tag in (W + 'pPr', W + 'rPr'):
                continue
            text = plain(child)
            chunk = self.inline(child)
            bold = child.find('w:rPr/w:b', NS)
            is_bold = bold is not None and bold.attrib.get(W+'val','1') not in ('0','false')
            if needs_space(previous_text, text):
                chunks.append('<br>' if in_cell and previous_bold and not is_bold else ' ')
            chunks.append(chunk)
            if text:
                previous_text = text
                previous_bold = is_bold
        content = ''.join(chunks)
        if el.tag == W + "r":
            bold = el.find("w:rPr/w:b", NS)
            if bold is not None and bold.attrib.get(W + "val", "1") not in ("0", "false"):
                content = "<strong>" + content + "</strong>"
            italic = el.find("w:rPr/w:i", NS)
            if italic is not None and italic.attrib.get(W + "val", "1") not in ("0", "false"):
                content = "<em>" + content + "</em>"
        elif el.tag == W + "hyperlink":
            target = self.rels.get(el.attrib.get(R + "id", ""), "")
            anchor = el.attrib.get(W + "anchor", "")
            if target.startswith(("https://", "http://")):
                content = f'<a href="{escape(target, quote=True)}">{content}</a>'
            elif re.fullmatch(r"page[-_]\d+", anchor):
                content = f'<a href="#{anchor.replace("_", "-")}">{content}</a>'
        return content

    def paragraph(self, el: ET.Element, *, cell: bool = False) -> str:
        content = self.inline(el)
        text = plain(el).strip()
        if "<img " in content:
            return "<figure>" + content + "</figure>"
        if not text:
            return ""
        style = el.find("w:pPr/w:pStyle", NS)
        name = style.attrib.get(W + "val", "") if style is not None else ""
        if not cell and name=='Compact' and text.startswith('01 ') and ' • ' in text:
            labels={}
            if self.pdf is not None:
                for block in self.pdf[self.current_page-1].get_text('blocks'):
                    lines=block[4].strip().splitlines()
                    if len(lines)>1 and re.fullmatch(r'\d{2}',lines[0]) and (50<block[0]<62 or 300<block[0]<320):
                        labels[lines[0]]=' '.join(lines[1:])
            items=[]
            for part in text.split(' • '):
                part=part.strip()
                identifier=part[:2]
                rest=part[3:]
                label=labels.get(identifier,'')
                if label and rest.startswith(label):
                    items.append(f'<li><h3><b>{identifier}</b>{escape(label)}</h3><p>{escape(rest[len(label):].strip())}</p></li>')
                else:
                    items.append(f'<li><h3>{identifier}</h3><p>{escape(rest)}</p></li>')
            return '<ol class="agent-steps">'+''.join(items)+'</ol>'
        example=re.fullmatch(r'Example · Situation · (.*?) · Agent action · (.*?) · Result · (.*)',text,re.S)
        if not cell and name=='Compact' and example:
            return '<section class="agent-example"><h3>Example</h3><div class="example-grid">'+''.join(f'<div><h4>{label}</h4><p>{escape(value)}</p></div>' for label,value in zip(['Situation','Agent action','Result'],example.groups()))+'</div></section>'
        tag = "p"
        kind = ""
        if not cell and name in ("Heading1", "Heading2", "Heading3"):
            tag = "h2" if name != "Heading3" else "h3"
        elif name == "Caption":
            kind = "caption"
        elif name == "Compact":
            kind = "compact"
        elif text.startswith(("•", "–")):
            kind = "bullet"
        elif text.isupper() and len(text) < 100:
            kind = "label"
        elif text.startswith(("Gate:", "Boundary:", "Scope boundary:", "Acceptance boundary", "Change rule:", "PASS means")):
            kind = "note"
        return f'<{tag}' + (f' class="{kind}"' if kind else "") + f'>{content}</{tag}>'

    def table(self, el: ET.Element, number: int) -> str:
        grid = [int(col.attrib[W + "w"]) for col in el.findall("w:tblGrid/w:gridCol", NS)]
        header = el.find('w:tr', NS)
        labels = [plain(cell).strip() for cell in header.findall('w:tc', NS)]
        has_header = any(labels)
        if not has_header:
            labels=next(([plain(cell).strip() for cell in row.findall('w:tc',NS)] for row in el.findall('w:tr',NS)[1:] if any(plain(cell).strip() for cell in row.findall('w:tc',NS))),labels)
        if self.pdf is not None and 2 <= len(labels) <= 9:
            page = self.pdf[number-1]
            hits = [page.search_for(label) if label else [] for label in labels]
            for first in hits[0]:
                if first.y0 < 90:
                    continue
                row = [first]
                for options in hits[1:]:
                    near = [r for r in options if abs(r.y0-first.y0)<10 and r.x0>row[-1].x0+15]
                    if not near:
                        break
                    row.append(min(near, key=lambda r:r.x0))
                if len(row)==len(labels):
                    xs = [r.x0-7 for r in row]+[544.5]
                    widths = [xs[i+1]-xs[i] for i in range(len(row))]
                    if min(widths)>17:
                        grid=widths
                        break
        widths = '<colgroup>' + ''.join(f'<col style="width:{w / sum(grid) * 100:.3f}%">' for w in grid) + '</colgroup>' if grid and sum(grid) else ''
        rows = []
        for ri, row in enumerate(el.findall("w:tr", NS)):
            if ri == 0 and not has_header:
                continue
            cells = []
            row_cells = row.findall("w:tc", NS)
            for ci, cell in enumerate(row_cells):
                merge = cell.find("w:tcPr/w:vMerge", NS)
                if merge is not None and merge.attrib.get(W + "val") != "restart":
                    continue
                colspan = cell.find("w:tcPr/w:gridSpan", NS)
                attr = f' colspan="{colspan.attrib[W + "val"]}"' if colspan is not None else ""
                tag = "th" if ri == 0 else "td"
                content = ''.join(self.paragraph(p, cell=True) for p in cell.findall("w:p", NS))
                if number == 87 and ci == len(row_cells) - 1 and 1 <= ri <= 6:
                    content = f'<a href="#page-{[88, 91, 98, 104, 111, 114][ri-1]}">{[88, 91, 98, 104, 111, 114][ri-1]}</a>'
                cells.append(f'<{tag}{attr}>{content}</{tag}>')
            rows.append('<tr>' + ''.join(cells) + '</tr>')
        heading = '<thead>'+rows[0]+'</thead>' if has_header else ''
        body = ''.join(rows[1:] if has_header else rows)
        return '<div class="table-region"><table>' + widths + heading + '<tbody>' + body + '</tbody></table></div>'


def group_cards(markup: str) -> str:
    """Keep repeated capability/control descriptions together in two columns."""
    pattern = r'(<h[23][^>]*>.*?</h[23]>)'
    parts = re.split(pattern, markup, flags=re.S)
    first = next((i for i in range(1, len(parts), 2) if re.search(r'>\s*(?:R0\d|0[1-8])\b', parts[i])), None)
    if first is None:
        return markup
    before = ''.join(parts[:first])
    cards = []
    after = ''
    for i in range(first, len(parts), 2):
        if not re.search(r'>\s*(?:R0\d|0[1-8])\b', parts[i]):
            after += ''.join(parts[i:])
            break
        content = parts[i] + (parts[i+1] if i+1 < len(parts) else '')
        if re.search(r'>\s*R08\b', parts[i]):
            paragraphs=list(re.finditer(r'<p\b.*?</p>', content, flags=re.S))
            if len(paragraphs)>3:
                cut=paragraphs[2].end()
                after+=content[cut:]
                content=content[:cut]
        if i == len(parts)-2:
            note = re.search(r'<p class="note"',content)
            if note:
                after=content[note.start():]
                content=content[:note.start()]
        cards.append('<section class="content-card">' + content + '</section>')
    return before + '<div class="card-grid">' + ''.join(cards) + '</div>' + after


def process_steps(markup: str) -> str:
    pattern = r'<p(?: class="label")?>(0[1-6](?: · HUMAN)?)</p><p>(.*?)</p><p>(.*?)</p>'
    matches=list(re.finditer(pattern,markup,flags=re.S))
    if len(matches)<3:
        return markup
    if any(markup[left.end():right.start()].strip() for left,right in zip(matches,matches[1:])):
        return markup
    cards=''.join(f'<section><p class="process-number">{m[1]}</p><h3>{m[2]}</h3><p>{m[3]}</p></section>' for m in matches)
    return markup[:matches[0].start()]+'<div class="process-grid">'+cards+'</div>'+markup[matches[-1].end():]


def check_content(elements: list[ET.Element], markup: str, number: int) -> None:
    class Text(HTMLParser):
        def __init__(self):
            super().__init__()
            self.parts=[]

        def handle_data(self, data):
            self.parts.append(data)

    parser=Text()
    parser.feed(markup)
    words=lambda text:Counter(re.findall(r'[a-z0-9]+',text.lower()))
    expected=words(' '.join(plain(el) for el in elements))
    missing=expected-words(' '.join(parser.parts))
    if number==87:
        missing=Counter({key:value for key,value in missing.items() if not key.isdigit()})
    if missing:
        raise ValueError(f'Page {number}: source text missing from layout: {dict(missing)}')


def build_document(root: Path, output: Path, css: str, cover: str, updates: dict) -> None:
    source = Source(root / "docs/aiae/blueprint/V0/AIAE_Lead_Nurturing_Pilot_POC_Generation_Blueprint_V0_Deduplicated.docx")
    pdf = pymupdf.open(root / "docs/aiae/blueprint/V0/AIAE_Lead_Nurturing_Pilot_POC_Generation_Blueprint_V0_Deduplicated.pdf")
    source.pdf = pdf
    toolbar = '''<nav class="toolbar" aria-label="Blueprint navigation"><strong>Blueprint V0.1</strong><a href="#page-1">Cover</a><a href="#page-3">Contents</a><a href="#page-5">Executive</a><a href="#page-13">Scope</a><a href="#page-41">Workflow</a><a href="#page-87">Agents</a><a href="#page-124">Cases</a><a href="#page-155">Evaluators</a><span class="spacer"></span><label for="page-number">Page</label><input id="page-number" type="number" min="1" max="192" value="1"><button id="go-page">Go</button><button onclick="window.print()">Print</button><span class="status" id="search-status">192 pages</span></nav>'''
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AIAE Lead Management Platform · Blueprint V0.1</title><style>' + css + REPORT_CSS + VISUAL_CSS + '</style></head><body>', toolbar, cover]
    for number, elements in enumerate(source.pages[1:], 2):
        source.current_page=number
        source.image_index=0
        title_index = next(i for i, el in enumerate(elements) if (style := el.find('w:pPr/w:pStyle', NS)) is not None and style.attrib.get(W+'val') in ('Heading1','Heading2','Heading3'))
        title = plain(elements[title_index]).strip()
        kicker = ' · '.join(plain(el).strip() for el in elements[:title_index] if plain(el).strip() and len(plain(el).strip())<=100)
        blocks = [f'<div class="preface">{source.paragraph(el)}</div>' for el in elements[:title_index] if len(plain(el).strip())>100]
        for el in elements[title_index+1:]:
            blocks.append(source.table(el, number) if el.tag == W+'tbl' else source.paragraph(el))
        content = format_narrative(blocks, number)
        content=re.sub(r'<p class="note">(<strong>[^<]{1,45}</strong>)</p><p>(.*?)</p>',r'<aside class="note">\1<p>\2</p></aside>',content,flags=re.S)
        if number == 2:
            content = content.replace('Blueprint v0', 'Blueprint v0.1').replace('Version 0 definition', 'Version 0.1 definition')
        if number in (19, 70):
            content = group_cards(content)
        if number == 55:
            content = process_steps(content)
        if number == 19:
            process = '<p>Receive and identify</p><p>Choose a journey</p><p>Contact or hold</p><p>Hand off to sales</p><p>Measure outcomes</p>'
            content = content.replace(process, '<div class="journey-strip">'+process+'</div>')
        if number == 148:
            content = re.sub(r'(<div class="table-region">.*?</table></div>)(<div class="table-region">.*?</table></div>)',r'<div class="parallel-tables">\1\2</div>',content,flags=re.S)
            content = re.sub(r'<colgroup>.*?</colgroup>', '<colgroup><col style="width:38%"><col style="width:24%"><col style="width:20%"><col style="width:18%"></colgroup>', content, flags=re.S)
        paragraphs=[block for block in blocks if block]
        if number not in updates and 3<=len(paragraphs)<=5 and all(block.startswith('<p>') for block in paragraphs):
            content='<div class="brief-panels">'+''.join('<section>'+block+'</section>' for block in paragraphs)+'</div>'
        if number in updates:
            content += f'<div class="revision" data-page="{number}">{updates[number][1]}</div>'
        flow_class = 'report-flow'
        if number in (3, 4):
            intro, *entries = blocks
            links=[]
            for entry in entries:
                text = re.sub('<[^>]+>', '', entry).strip()
                match = re.search(r'(\d+)\s*$',text)
                if match:
                    destination = match.group(1)
                    label = text[:match.start()].strip(' •\t')
                    links.append(f'<p class="contents-entry"><a href="#page-{destination}"><span>{escape(label)}</span><span class="destination">{destination}</span></a></p>')
            half=(len(links)+1)//2
            content = f'<div class="contents-intro">{intro}</div>' + ''.join(links)
            flow_class += ' contents-columns'
            flow_style=f' style="grid-template-rows:auto repeat({half},1fr)"'
        else:
            flow_style=''
        check_content(elements, escape(title)+' '+escape(kicker)+' '+content, number)
        footer_text = [b[4].strip().replace('\n',' ') for b in pdf[number-1].get_text('blocks') if b[1]>790 and b[0]<350 and 'Contents' not in b[4]]
        label = footer_text[0] if footer_text else 'AIAE · Blueprint V0.1'
        orientation=' landscape' if pdf[number-1].rect.width>pdf[number-1].rect.height else ''
        parts.append(f'<section class="sheet report-sheet{orientation}" id="page-{number}" aria-labelledby="title-{number}"><header class="report-header"><strong>AIAE · Lead Management Platform</strong><span>{escape(label)}</span></header><main class="report-main"><div class="report-title">' + (f'<p class="report-kicker">{escape(kicker)}</p>' if kicker else '') + f'<h1 id="title-{number}">{escape(title)}</h1></div><div class="{flow_class}"{flow_style}>{content}</div></main><footer class="report-footer"><span>Blueprint · Version 0.1</span><a href="#page-3">Contents</a><span>Page {number} of 192</span></footer></section>')
    parts.append('<script>'+SCRIPT+'</script></body></html>')
    output.write_text(''.join(parts), encoding='utf-8')
    source.zip.close()
    pdf.close()
    print(f'Created {output}: 192 editable A4 pages, native text and tables, original diagrams retained.')
