"""A conceptual regional isolation pattern; it does not expand Japan POC delivery."""
from html import escape


def diagram():
    parts=['''<svg class="sad-diagram sa-regional-isolation" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 740 580" role="img" aria-labelledby="regional-isolation-title regional-isolation-description">
<title id="regional-isolation-title">Separate AIAE installations in each region</title>
<desc id="regional-isolation-description">A reusable approved code and deployment-template package may be released independently to Region A and Region B. Each example region has its own AIAE workspace, API, workers, database, checkpoints, files, secrets, logs, backups and generated applications. No business data or runtime state is shared between the regional installations. Model and API access use each region's own approved routes and grants. This illustrates a future deployment pattern, not additional POC installations.</desc>
<defs><marker id="regional-release-arrow" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0 0 L7 3.5 L0 7 Z" fill="#0780c8"/></marker></defs>
<rect x="110" y="5" width="520" height="70" rx="7" fill="#f0f7fb" stroke="#b9d2e2"/>
<text x="370" y="31" text-anchor="middle" fill="#103f59" font-size="19" font-weight="700">Reusable AIAE release package</text>
<text x="370" y="55" text-anchor="middle" fill="#315c76" font-size="16">Approved code + deployment templates only</text>
<path d="M210 75 V122" stroke="#0780c8" stroke-width="2" fill="none" marker-end="url(#regional-release-arrow)"/><path d="M530 75 V122" stroke="#0780c8" stroke-width="2" fill="none" marker-end="url(#regional-release-arrow)"/>
<text x="370" y="102" text-anchor="middle" fill="#315c76" font-size="14">Independent deployment in each region</text>''']
    for x,title,accent,tint in [(20,'Region A · example','#0780c8','#f0f7fb'),(390,'Region B · example','#258166','#edf7f3')]:
        center=x+165
        parts.append(f'<rect x="{x}" y="130" width="330" height="390" rx="8" fill="{tint}" stroke="{accent}" stroke-width="2"/>')
        parts.append(f'<text x="{center}" y="156" text-anchor="middle" fill="{accent}" font-size="20" font-weight="700">{title}</text><text x="{center}" y="178" text-anchor="middle" fill="#315c76" font-size="15">Own network and access boundary</text>')
        entries=[(190,'AIAE instance','Workspace · API · workers'),(250,'Own platform database','PostgreSQL · run / checkpoint state'),(310,'Own file storage','Requirements · files · artifacts'),(370,'Own operational stores','Secrets · logs · backups'),(430,'Generated applications','Own runtimes, data and permissions')]
        for y,name,purpose in entries:
            parts.append(f'<rect x="{x+17}" y="{y}" width="296" height="50" rx="5" fill="#fff" stroke="#c6dce8"/><text x="{center}" y="{y+20}" text-anchor="middle" fill="#103f59" font-size="17" font-weight="700">{escape(name)}</text><text x="{center}" y="{y+40}" text-anchor="middle" fill="#315c76" font-size="15">{escape(purpose)}</text>')
        parts.append(f'<text x="{center}" y="503" text-anchor="middle" fill="{accent}" font-size="15" font-weight="600">Own approved model / API routes</text>')
    parts.append('''<rect x="20" y="537" width="700" height="36" rx="5" fill="#103f59"/>
<text x="370" y="560" text-anchor="middle" fill="#fff" font-size="16" font-weight="600">No cross-region data, secrets, logs or runtime-state sharing</text></svg>''')
    return ''.join(parts)


def add_regional_pattern(pages,make_page):
    body='''<p>Future deployment pattern: each region runs its own isolated AIAE installation. The examples below show separation between regional installations, not workspaces sharing a central AIAE runtime.</p>'''+diagram()+'''
<div class="sad-cards"><article><h2>Reuse code; keep data regional</h2><p>Release the same approved code/templates independently. Requirements, business data, prompts/context, files, state, secrets, logs and backups stay within each installation’s approved regional boundary.</p></article><article><h2>Japan POC scope stays unchanged</h2><p>This is a future deployment pattern. Additional installations require separate approval. Confirm isolation, storage/processing locations and model/API access before regional activation.</p></article></div>'''
    page=make_page(pages['SAD-REGIONAL'],'SAD-REGIONAL-ISOLATION','Regional deployment · isolated AIAE instances',body)
    pages[page['id']]=page
