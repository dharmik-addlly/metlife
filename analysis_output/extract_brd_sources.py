from pathlib import Path
from html.parser import HTMLParser


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.heading = None

    def handle_starttag(self, tag, attrs):
        if tag in {'h1', 'h2', 'h3', 'h4'}:
            self.heading = tag
            self.parts.append('\n' + tag.upper() + ': ')
        elif tag in {'p', 'li', 'tr', 'div'}:
            self.parts.append('\n')
        elif tag in {'td', 'th'}:
            self.parts.append(' | ')

    def handle_endtag(self, tag):
        if tag in {'h1', 'h2', 'h3', 'h4'}:
            self.heading = None
            self.parts.append('\n')

    def handle_data(self, data):
        value = ' '.join(data.split())
        if value:
            self.parts.append(value + ' ')

source = next(Path('docs/aiae/blueprint/V2.1').glob('*.html'))
parser = Text()
parser.feed(source.read_text(encoding='utf-8'))
result = ''.join(parser.parts)
Path('analysis_output/blueprint_v2_1_extracted.txt').write_text(result, encoding='utf-8')
for line in result.splitlines():
    if line.startswith(('H1:', 'H2:', 'H3:', 'H4:')):
        print(line)
