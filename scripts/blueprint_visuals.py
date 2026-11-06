"""Visual reading patterns for the blueprint's existing narrative content."""

import re


CSS = r"""
.report-sheet{background:linear-gradient(145deg,#eef5f8 0,#fff 270px)}
.report-header{background:#082e46;height:58px;border-bottom:4px solid #24aa9f}
.report-title{position:relative;border-bottom:1px solid #cbdde5;padding-bottom:19px;margin-bottom:19px}
.report-title:after{content:"";position:absolute;bottom:-2px;left:0;width:76px;height:4px;background:#24aa9f}
.report-title h1{letter-spacing:-.7px}.report-kicker{letter-spacing:1px}
.report-flow .visual-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:calc(var(--rhythm) + 3px);margin:var(--rhythm) 0}
.report-flow .visual-grid.three{grid-template-columns:repeat(3,minmax(0,1fr))}
.report-flow .visual-grid:not(.three)>.visual-panel:last-child:nth-child(odd){grid-column:1/-1}
.report-flow .visual-panel{position:relative;min-width:0;background:#f0f6f8;border:1px solid #d8e6ec;border-radius:9px;padding:calc(var(--rhythm) + 3px) calc(var(--rhythm) + 5px);break-inside:avoid}
.report-flow .visual-panel:nth-child(2n){background:#eff8f6;border-color:#d5e9e4}
.report-flow .visual-panel>h2,.report-flow .visual-panel>h3{font-size:1.04em;margin:0 0 calc(var(--rhythm)*.8);line-height:1.3}
.report-flow .visual-panel>p:last-child,.report-flow .visual-panel>div>p:last-child{margin-bottom:0}
.report-flow .visual-panel p{font-size:.95em}.report-flow .visual-panel .label{font-size:.74em;margin:0 0 6px}
.report-flow .visual-panel .note{font-size:.89em;background:#fff;padding:7px 9px;margin-top:8px;border-left-width:2px}
.visual-icon{width:27px;height:27px;fill:none;stroke:currentColor;stroke-width:1.65;stroke-linecap:round;stroke-linejoin:round;color:#128b8b;display:block;margin-bottom:9px}
.report-flow .visual-panel.dark,.report-flow .executive-hero{background:linear-gradient(115deg,#082e46,#145c70);border:0;color:#e1eef3}
.report-flow .visual-panel.dark :is(h2,h3,strong,b,.label),.report-flow .executive-hero :is(h2,h3,strong,b){color:#fff}
.report-flow .visual-panel.dark .label{color:#7de0c9}.report-flow .visual-panel.dark .visual-icon{color:#65dbc0}
.report-flow .visual-panel.dark .bullet{background:#ffffff0d;border-color:#3caeac;color:#e1eef3}
.report-flow .visual-panel.dark .bullet strong{color:#fff}
.report-flow .executive-hero{border-radius:10px;padding:17px 20px;display:grid;grid-template-columns:150px 1fr;gap:20px;margin:var(--rhythm) 0}
.report-flow .executive-hero .identity{border-right:1px solid #ffffff35;padding-right:15px;align-self:stretch;display:flex;flex-direction:column;justify-content:center}
.report-flow .executive-hero .identity .label{font-size:38px;line-height:1;margin:0 0 9px;color:#63d9bf;letter-spacing:-1px}
.report-flow .executive-hero .identity p{font-size:.8em;margin:0 0 6px}.report-flow .executive-hero p{font-size:.93em}
.report-flow .executive-hero>div>p:last-child{margin-bottom:0}
.report-flow .visual-heading{font-size:1em;margin:0 0 6px;font-weight:700;line-height:1.3;color:#103f59}
.report-flow .journey-board{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:calc(var(--rhythm) + 3px);margin:var(--rhythm) 0;counter-reset:journey}
.report-flow .journey-board.two{grid-template-columns:repeat(2,minmax(0,1fr))}
.report-flow .journey-card{position:relative;background:#f0f6f8;border:1px solid #d7e5ec;border-radius:9px;padding:calc(var(--rhythm) + 4px);break-inside:avoid;counter-increment:journey}
.report-flow .journey-card:before{content:counter(journey,decimal-leading-zero);display:flex;align-items:center;justify-content:center;width:31px;height:31px;background:#0c465c;color:#fff;border-radius:50%;font-size:.82em;font-weight:700;margin-bottom:9px}
.report-flow .journey-card:not(:nth-child(3n)):after{content:"→";position:absolute;right:-12px;top:20px;z-index:1;color:#168b8d;font-weight:700;background:#fff;border-radius:50%;line-height:18px;width:19px;text-align:center}
.report-flow .journey-board.two .journey-card:after{display:none}
.report-flow .journey-card.source-numbered:before{display:none}
.report-flow .journey-card h3{font-size:1em;margin:0 0 7px}.report-flow .journey-card p{font-size:.91em;margin-bottom:calc(var(--rhythm)*.65)}
.report-flow .journey-card .label{font-size:.73em;letter-spacing:.5px;margin-top:0}.report-flow .journey-card p:last-child{margin-bottom:0}
.report-flow .journey-card .evidence{border-top:1px solid #cadae1;padding-top:8px;margin-top:8px;font-size:.89em}
.report-flow .journey-card .evidence .visual-heading{font-size:.85em;color:#087a83}
.report-flow .transfer-bar{background:#103f59;color:#e1eef3;border-radius:8px;padding:12px 17px;margin:var(--rhythm) 0;display:flex;align-items:center;justify-content:space-between;gap:16px}
.report-flow .transfer-bar p{margin:0;font-size:.91em}.report-flow .transfer-bar .label{color:#73ddc5;font-size:.76em;margin:0 0 4px}.report-flow .transfer-bar strong{color:#fff}
.report-flow .control-callout{background:#e9f5f2;border:1px solid #c8e5dc;border-left:4px solid #24aa9f;padding:calc(var(--rhythm) + 2px) 15px;border-radius:0 8px 8px 0;margin:var(--rhythm) 0}
.report-flow .control-callout p{font-size:.93em;margin-bottom:5px}.report-flow .control-callout p:last-child{margin-bottom:0}
.report-flow .control-callout>p:first-child:not(:last-child){font-size:.86em;font-weight:700;color:#087a83}
.report-flow .rail-steps{margin:var(--rhythm) 0;display:grid;gap:var(--rhythm)}
.report-flow .rail-step{position:relative;display:grid;grid-template-columns:43px minmax(0,1fr);gap:14px;break-inside:avoid;padding:calc(var(--rhythm)*.6 + 4px) 14px;background:#f0f6f8;border:1px solid #d8e6ec;border-radius:8px}
.report-flow .rail-step:not(:last-child):after{content:"";position:absolute;left:34px;top:calc(100% + 1px);height:var(--rhythm);border-left:2px solid #24aa9f}
.report-flow .step-badge{font-weight:700;color:#fff;background:#0c465c;border-radius:50%;width:33px;height:33px;display:flex;align-items:center;justify-content:center;font-size:.82em}
.report-flow .rail-step p{font-size:.95em;margin-bottom:5px}.report-flow .rail-step h3{margin:0 0 5px;font-size:1.01em}.report-flow .rail-step>div>p:last-child{margin-bottom:0}
.report-flow .swimlanes>.visual-panel{padding:17px}.report-flow .swimlanes .bullet{border:0;border-top:1px solid #d6e6eb;border-radius:0;background:transparent;padding:10px 0;margin:0;font-size:.94em}
.report-flow .swimlanes .dark .bullet{border-top-color:#ffffff25}.report-flow .swimlanes h3{font-size:1.3em}
.report-flow .comparison-grid{display:grid;grid-template-columns:1fr 1fr;gap:var(--rhythm);margin:var(--rhythm) 0}
.report-flow .comparison-card{border:1px solid #d7e5eb;border-radius:8px;padding:calc(var(--rhythm)*.7 + 4px) 12px;break-inside:avoid;background:#f6f9fb}
.report-flow .comparison-card h3{font-size:1em;margin:0 0 7px;padding-bottom:6px;border-bottom:2px solid #24aa9f}
.report-flow .comparison-card p{font-size:.9em;margin-bottom:6px}.report-flow .comparison-card .note{font-size:.84em;line-height:1.35;padding:7px 9px;margin-bottom:0}
.report-flow .comparison-card .compare-a{color:#526f80}.report-flow .comparison-card .compare-b{color:#103f59}
.report-flow .comparison-grid.dense .comparison-card{padding:7px 10px}.report-flow .comparison-grid.dense p{font-size:.88em;margin-bottom:5px}
.report-flow .signal-strip{display:flex;gap:7px;margin:var(--rhythm) 0}.report-flow .signal-strip p{position:relative;flex:1;background:#e6f2f4;border-radius:5px;text-align:center;padding:8px 6px;font-size:.78em;font-weight:700;color:#0f6576;margin:0;display:flex;align-items:center;justify-content:center}
.report-flow .signal-strip p:not(:last-child):after{content:"›";position:absolute;right:-7px;color:#087a83;font-size:20px;z-index:1;background:#fff;line-height:16px}
.report-flow .ownership-link{display:flex;align-items:center;justify-content:center;gap:14px;padding:10px;color:#087a83;text-align:center;font-size:.88em}
.report-flow .ownership-link:before,.report-flow .ownership-link:after{content:"";height:1px;flex:1;background:#24aa9f}
.report-flow .ownership-link p{margin:0}
.report-flow .chip-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin:9px 0}.report-flow .chip-grid p{background:#e5f0f4;border:1px solid #d4e4ea;padding:7px 9px;border-radius:5px;font-size:.84em;margin:0;color:#145366}
.report-flow .compact-visual .visual-panel,.report-flow .compact-visual .journey-card{padding:calc(var(--rhythm)*.5 + 5px) 11px}.report-flow .compact-visual .visual-icon{width:22px;height:22px;margin-bottom:5px}
.report-flow .compact-visual p{font-size:.92em}.report-flow .compact-visual .visual-grid{gap:var(--rhythm)}
.report-flow.spread>.visual-grid,.report-flow.spread>.rail-steps,.report-flow.spread>.journey-board{flex:1 0 auto;grid-auto-rows:1fr}
.report-flow.spread>.visual-grid .visual-panel{display:flex;flex-direction:column;justify-content:center}
.report-flow .section-band{font-size:1.03em;display:flex;align-items:center;gap:12px;margin:calc(var(--rhythm)*1.2) 0 var(--rhythm)}
.report-flow .section-band:after{content:"";height:1px;background:#cbdde5;flex:1}
.report-flow .bullet-grid{display:grid;grid-template-columns:1fr 1fr;gap:var(--rhythm);margin:var(--rhythm) 0}.report-flow .bullet-grid .bullet{margin:0;border-radius:8px;border:1px solid #d6e5eb;border-top:3px solid #24aa9f;padding:14px 16px;background:#f0f6f8}
.report-flow .bullet-grid .bullet:nth-child(2n){background:#eff8f6}
.report-flow .rail-steps.two{grid-template-columns:repeat(2,minmax(0,1fr))}.report-flow .rail-steps.two .rail-step{grid-template-columns:30px minmax(0,1fr);gap:10px;padding:calc(var(--rhythm)*.6 + 4px) 11px}.report-flow .rail-steps.two .rail-step:after{display:none}.report-flow .rail-steps.two .step-badge{width:28px;height:28px}
.report-flow .step-owner{border-top:1px solid #d3e3e9;margin-top:8px;padding-top:6px;font-size:.83em;font-weight:700;color:#087a83}
.report-flow .execution-stack{display:grid;gap:var(--rhythm);margin:var(--rhythm) 0}
.report-flow .execution-stack .visual-icon{float:left;margin:0 10px 0 0}.report-flow .execution-stack .visual-panel{padding:12px 15px}
.report-flow .detection-panels .visual-panel{border-top:5px solid #103f59;padding:25px}.report-flow .detection-panels .visual-panel:nth-child(2){border-top-color:#24aa9f}.report-flow .detection-panels .visual-icon{width:58px;height:58px;margin-bottom:25px;stroke-width:1.2}.report-flow .detection-panels h3{font-size:1.6em;letter-spacing:-.4px;margin-bottom:18px}.report-flow .detection-panels p{font-size:1.08em;line-height:1.75}
.report-flow .lifecycle-map>.visual-panel{padding:9px 14px}.report-flow .lifecycle-map .visual-grid{margin:6px 0;gap:10px}.report-flow .lifecycle-map .visual-panel p{font-size:.9em;margin-bottom:4px}.report-flow .lifecycle-map .signal-strip{margin:5px 0}.report-flow .lifecycle-map .signal-strip p{padding:3px 5px}.report-flow .lifecycle-map .control-callout{padding:7px 12px;margin:5px 0}
"""


ICONS = {
    "layers": '<path d="m3 8 9-5 9 5-9 5-9-5Z"/><path d="m3 12 9 5 9-5M3 16l9 5 9-5"/>',
    "check": '<path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6l8-3Z"/><path d="m8 12 3 3 5-6"/>',
    "branch": '<circle cx="6" cy="5" r="2"/><circle cx="18" cy="6" r="2"/><circle cx="6" cy="19" r="2"/><path d="M6 7v10M6 14c0-6 12 0 12-6"/>',
    "data": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',
    "person": '<circle cx="12" cy="7" r="4"/><path d="M4 22v-3a8 8 0 0 1 16 0v3"/>',
    "code": '<path d="m8 7-5 5 5 5m8-10 5 5-5 5m-3-14-2 18"/>',
    "document": '<path d="M14 3H5v18h14V8l-5-5Zm0 0v5h5M8 12h8M8 16h6"/>',
}


def icon(kind="layers"):
    return '<svg class="visual-icon" viewBox="0 0 24 24" aria-hidden="true">' + ICONS[kind] + '</svg>'


def heading(block):
    return re.sub(r'^<p[^>]*>(.*?)</p>$', r'<h3 class="visual-heading">\1</h3>', block, flags=re.S)


def panel(blocks, kind=None, dark=False):
    blocks = list(blocks)
    if blocks and blocks[0].startswith('<p>'):
        blocks[0] = heading(blocks[0])
    return '<section class="visual-panel' + (' dark' if dark else '') + '">' + (icon(kind) if kind else '') + ''.join(blocks) + '</section>'


def grid(groups, kinds=None, three=False, extra=""):
    return '<div class="visual-grid' + (' three' if three else '') + (' ' + extra if extra else '') + '">' + ''.join(panel(g, kinds[i % len(kinds)] if kinds else None) for i, g in enumerate(groups)) + '</div>'


def callout(blocks):
    return '<aside class="control-callout">' + ''.join(blocks) + '</aside>'


def strip(blocks):
    return '<div class="signal-strip">' + ''.join(blocks) + '</div>'


def journey(groups, two=False):
    cards = []
    for group in groups:
        numbered = re.match(r'\d+\s*·', re.sub('<[^>]+>', '', group[0]))
        cards.append('<section class="journey-card' + (' source-numbered' if numbered else '') + '">' + ''.join(group) + '</section>')
    return '<div class="journey-board' + (' two' if two else '') + '">' + ''.join(cards) + '</div>'


def pairs(blocks, three=False, kinds=None):
    return grid([blocks[i:i+2] for i in range(0, len(blocks), 2)], kinds, three)


def rails(groups, two=False):
    steps = []
    for group in groups:
        label = re.sub('<[^>]+>', '', group[0]).strip()
        match = re.match(r'(\d+)\s*(?:·\s*)?(.*)', label)
        if not match:
            raise ValueError(f'Expected a numbered step: {label}')
        title = '<h3>' + match[2] + '</h3>' if match[2] else ''
        steps.append('<section class="rail-step"><span class="step-badge">' + match[1] + '</span><div>' + title + ''.join(group[1:]) + '</div></section>')
    return '<div class="rail-steps' + (' two' if two else '') + '">' + ''.join(steps) + '</div>'


def visual_pages(blocks, number):
    """Apply page-specific reading order, without rewriting the source wording."""
    b = blocks
    join = lambda start, stop=None: ''.join(b[start:stop])
    if number == 5:
        hero = '<div class="executive-hero"><div class="identity">' + join(1, 4) + '</div><div>' + join(4, 6) + '</div></div>'
        roles = grid([b[6:9], b[9:12]], ['layers', 'code'])
        groups = [b[i:i+3] + ['<div class="evidence">' + heading(b[i+3]) + b[i+4] + '</div>'] for i in (13, 18, 23)]
        return b[0] + hero + roles + b[12] + journey(groups) + callout(b[28:])
    if number == 6:
        lanes = '<div class="visual-grid swimlanes">' + panel(b[1:7], 'code', True) + panel(b[11:17], 'person') + '</div>'
        transfer = '<div class="transfer-bar"><div>' + join(7, 10) + '</div>' + b[10] + '</div>'
        return b[0] + lanes + transfer + pairs(b[17:23], three=True) + callout(b[23:])
    if number in (7, 8):
        start = 2 if number == 7 else 8
        groups = []
        for i in range(start, start+18, 6):
            groups.append([b[i], heading(b[i+1]), '<div class="evidence">' + join(i+2, i+4) + '</div>'] + b[i+4:i+6])
        return join(0, 2) + (strip(b[2:8]) if number == 8 else '') + journey(groups) + callout(b[start+18:])
    if number == 9:
        return b[0] + journey([[b[i], heading(b[i+1]), b[i+2]] for i in (1, 4, 7)]) + b[10] + pairs(b[11:19]) + pairs(b[19:25], three=True) + callout(b[25:])
    if number in (10, 11):
        cards = []
        end = 25 if number == 10 else 29
        for i in range(1, end, 4):
            cards.append('<section class="comparison-card">' + heading(b[i]) + '<div class="compare-a">' + b[i+1] + '</div><div class="compare-b">' + b[i+2] + '</div>' + b[i+3] + '</section>')
        return b[0] + '<div class="comparison-grid' + (' dense' if number == 11 else '') + '">' + ''.join(cards) + '</div>' + join(end)
    if number == 12:
        return b[0] + journey([[heading(b[i]), b[i+1]] for i in (1, 3, 5)]) + join(7, 11) + pairs(b[11:17], three=True) + callout(b[17:])
    if number == 18:
        return b[0] + pairs(b[1:13], kinds=['check', 'data', 'person', 'layers', 'branch', 'check']) + callout(b[13:])
    if number in (21, 22):
        start = 3 if number == 21 else 2
        groups = []
        for i in range(start, start+30, 5):
            # Keep the source lifecycle numbers, including the jump to handoff 09.
            groups.append([b[i], '<p class="label">' + re.sub('<[^>]+>', '', b[i+1]) + '</p>', b[i+2], b[i+3], '<div class="step-owner">' + b[i+4] + '</div>'])
        tail = b[start+30:]
        if number == 21:
            ending = tail[0] + tail[1] + pairs(tail[2:8], three=True) + callout(tail[8:])
        else:
            ending = tail[0] + pairs(tail[1:7], three=True) + callout(tail[7:])
        return join(0, start) + rails(groups, two=True) + ending
    if number == 23:
        groups = []
        for i in (5, 11, 17, 23, 29, 35):
            groups.append([b[i], b[i+1], b[i+2], b[i+3], '<div class="evidence">' + heading(b[i+4]) + b[i+5] + '</div>'])
        return b[0] + strip(b[1:5]) + rails(groups, two=True) + callout(b[41:])
    if number == 24:
        return b[0] + rails([b[i:i+2] for i in (1, 3, 5, 7, 9)]) + pairs(b[11:17], three=True) + callout(b[17:])
    if number == 33:
        return '<div class="compact-visual">' + b[0] + callout(b[1:3]) + pairs(b[3:11]) + strip(b[11:12]) + grid([b[12:18], b[18:24]], ['layers', 'layers']) + callout(b[24:25]) + pairs(b[25:29]) + b[29] + rails([b[i:i+2] for i in (30, 32, 34, 36)]) + callout(b[38:]) + '</div>'
    if number == 35:
        return b[0] + b[1] + callout(b[2:5]) + grid([b[5:11], b[13:19]], ['layers', 'layers']) + callout(b[11:13]) + heading(b[19]) + '<div class="chip-grid">' + join(20, 26) + '</div>' + callout(b[26:])
    if number == 41:
        return b[0] + journey([[heading(b[i]), b[i+1]] for i in (1, 3, 5, 7)], two=True) + join(9, 11) + grid([b[11:13], b[13:15], b[15:17]], ['document', 'check', 'branch'], True) + callout(b[17:18]) + join(18)
    if number == 42:
        return b[0] + grid([b[i:i+2] for i in (1, 3, 5, 7, 9, 11)], ['document', 'check', 'branch', 'layers', 'code', 'person']) + heading(b[13]) + '<div class="chip-grid">' + join(14, 18) + '</div>' + b[18] + pairs(b[19:25], three=True) + join(25, 27) + pairs(b[27:39], three=True) + callout(b[39:])
    if number == 43:
        return b[0] + pairs(b[1:9], kinds=['document', 'branch', 'check', 'data']) + callout(b[9:])
    if number == 44:
        stage = lambda start: panel([b[start], heading(b[start+1]), b[start+2]])
        return b[0] + '<div class="lifecycle-map">' + stage(1) + strip(b[4:5]) + stage(5) + strip(b[8:9]) + '<div class="visual-grid">' + stage(9) + stage(12) + '</div>' + callout(b[15:16]) + '<div class="visual-grid">' + stage(16) + stage(19) + '</div>' + strip(b[22:23]) + stage(23) + strip(b[26:27]) + stage(27) + callout(b[30:32]) + '</div>' + callout(b[32:])
    if number == 51:
        stages = ''.join(panel([b[i], '<div class="chip-grid">' + join(i+1, i+7) + '</div>'] + (b[i+7:i+9] if i != 19 else []), kind) for i, kind in ((1, 'code'), (10, 'check'), (19, 'layers')))
        return b[0] + '<div class="execution-stack">' + stages + '</div>' + grid([b[26:28], b[28:30]], ['person', 'document']) + callout(b[30:32]) + join(32)
    if number == 56:
        groups = []
        for block in b[1:3]:
            match = re.fullmatch(r'<p><strong>(.*?)</strong>(.*?)</p>', block, re.S)
            groups.append(['<h3>' + match[1] + '</h3>', '<p>' + match[2].strip() + '</p>'])
        return b[0] + grid(groups, ['check', 'data'], extra='detection-panels') + callout(b[3:])
    if number == 61:
        return '<div class="compact-visual">' + b[0] + journey([[heading(b[i]), b[i+1]] for i in (1, 3, 5, 7)], two=True) + b[9] + pairs(b[10:18]) + b[18] + pairs(b[19:25], three=True) + callout(b[25:27]) + callout(b[27:]) + '</div>'
    if number == 66:
        return b[0] + rails([b[i:i+3] for i in (1, 4, 7, 10)]) + pairs(b[13:17]) + b[17] + pairs(b[18:26]) + join(26)
    if number == 71:
        return join(0, 3) + grid([b[i:i+2] for i in (3, 5, 7, 9)], ['layers', 'check', 'branch', 'check']) + b[11] + journey([[heading(b[i]), b[i+1]] for i in (12, 14, 16)]) + callout(b[18:])
    if number == 74:
        return join(0, 2) + rails([b[i:i+3] for i in (2, 5, 8, 11, 14)]) + pairs(b[17:])
    if number == 76:
        return b[0] + journey([[heading(b[i]), b[i+1]] for i in (1, 3, 5, 7)], two=True) + join(9, 13) + pairs(b[13:21]) + callout(b[21:])
    if number == 81:
        return '<div class="compact-visual">' + b[0] + callout(b[1:3]) + journey([[heading(b[i]), b[i+1]] for i in (3, 5, 7)]) + b[9] + grid([b[10:13], b[13:16], b[16:19]], three=True) + callout(b[19:21]) + b[21] + rails([b[i:i+2] for i in (22, 24, 26)]) + grid([b[28:30], b[30:32]]) + '</div>'
    if number == 82:
        return b[0] + callout(b[1:3]) + grid([b[3:5], b[8:10]], ['code', 'person']) + '<div class="ownership-link">' + join(5, 8) + '</div>' + callout(b[10:])
    return None


def format_narrative(blocks, number):
    """Restore visual grouping on narrative pages; preserve detailed reference tables."""
    if number in (19, 55, 70):
        return ''.join(blocks)
    custom = visual_pages(blocks, number)
    if custom is not None:
        return custom
    if 88 <= number <= 115 or number >= 155:
        return ''.join(blocks)
    b = [block for block in blocks if block]
    output = []
    i = 0
    while i < len(b):
        # A numbered label followed by its title/body becomes a connected step.
        if re.fullmatch(r'<p(?: class="label")?>\d{1,2}(?: · [^<]+)?</p>', b[i]):
            groups = []
            while i < len(b) and re.fullmatch(r'<p(?: class="label")?>\d{1,2}(?: · [^<]+)?</p>', b[i]):
                group = [b[i]]
                i += 1
                while i < len(b) and b[i].startswith('<p') and not re.fullmatch(r'<p(?: class="label")?>\d{1,2}(?: · [^<]+)?</p>', b[i]):
                    # A long description terminates simple label/body sequences.
                    group.append(b[i]); i += 1
                    if len(re.sub('<[^>]+>', '', group[-1])) > 90:
                        break
                if len(group) > 2:
                    group[1] = heading(group[1])
                groups.append(group)
            output.append(rails(groups))
            continue
        if b[i].startswith('<p class="bullet">'):
            items = []
            while i < len(b) and b[i].startswith('<p class="bullet">'):
                items.append(b[i]); i += 1
            output.append('<div class="bullet-grid">' + ''.join(items) + '</div>' if len(items) >= 4 else ''.join(items))
            continue
        # Headings and their short descriptions stay together as designed panels.
        if b[i].startswith('<h3'):
            groups = []
            cursor = i
            while cursor < len(b) and b[cursor].startswith('<h3'):
                group = [b[cursor]]; cursor += 1
                while cursor < len(b) and b[cursor].startswith('<p'):
                    group.append(b[cursor]); cursor += 1
                groups.append(group)
            if len(groups) >= 2:
                output.append(grid(groups)); i = cursor; continue
        # Short label / description pairs are readable as a grid rather than prose.
        groups = []
        cursor = i
        while cursor+1 < len(b) and b[cursor].startswith('<p>') and b[cursor+1].startswith('<p>'):
            label = re.sub('<[^>]+>', '', b[cursor])
            description = re.sub('<[^>]+>', '', b[cursor+1])
            if not (len(label) <= 85 and len(description) > len(label)+15):
                break
            groups.append(b[cursor:cursor+2]); cursor += 2
        if len(groups) >= 2:
            output.append(grid(groups)); i = cursor; continue
        output.append(b[i]); i += 1
    return ''.join(output)
