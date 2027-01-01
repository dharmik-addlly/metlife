"""Export connected applications and legacy screens for isolated previews.

Connected applications own their navigation and drafts. The host adds a restrictive CSP;
the frontend sandbox withholds platform sessions and access to its parent document.
"""

import hashlib
import json
import re
from html import escape
from pathlib import Path

from core.v1.services.prototype.controls import brand_mark, label_support
from core.v1.services.prototype.schemas import PrototypeBundle
from core.v1.services.prototype.validation import PREVIEW_CSP


def screen_document(html: str) -> str:
    """Prepend host policy and wire declared screen links inside the sandbox."""
    bridge = """<script>document.addEventListener('click',event=>{
const target=event.target.closest('[data-screen-target]');
if(target){event.preventDefault();parent.postMessage({type:'prototype-navigate',
screen_id:target.dataset.screenTarget},'*');}});</script>"""
    policy = (
        '<meta http-equiv="Content-Security-Policy" content="'
        + escape(PREVIEW_CSP, quote=True)
        + '">'
    )
    html = re.sub(
        r"(<head\b[^>]*>)", lambda match: match[0] + policy, html, count=1, flags=re.I
    )
    return html + bridge


def runnable_application_html(html: str) -> str:
    """Use the same form-free navigation controls in previews and exported HTML."""
    if hashlib.sha256(html.encode()).hexdigest() == (
        "95e504e8df8bcb1c4bb915bb588207a8f8a4a0975b7978541bcefc2f72e74b54"
    ):
        html = html.replace(
            "if (targetBtn) {\n          e.preventDefault();",
            "if (targetBtn && !(targetBtn.form && targetBtn.type === 'submit')) {\n"
            "          e.preventDefault();",
            1,
        )
    navigation = (
        label_support(html)
        + """<style>
[hidden]:not([hidden="until-found"]){display:none!important}
/* A hidden sidebar leaves its explicit grid track behind on the sign-in screen. */
nav[data-primary-nav][hidden]:first-child + main:last-child{grid-column:1/-1}
</style>
<script data-aiae-navigation>
document.addEventListener('click',event=>{
const button=event.target instanceof Element
?event.target.closest('button[data-screen-target]:not([type])'):null;
if(button&&!button.form)button.type='button';
},true);
</script>"""
    )
    return re.sub(
        r"</body\s*>",
        lambda match: navigation + match[0],
        html,
        count=1,
        flags=re.I,
    )


def reload_fixture_document(document: str) -> str:
    """Keep a synthetic snapshot in one opaque parent for the lifetime of its child."""
    client = Path(__file__).with_name("fixture-client.js").read_text(encoding="utf-8")
    # Install after the trusted CSP and before any generated application script.
    document = re.sub(
        r"(?=<script\b|</head\s*>)",
        lambda _: "<script>" + client + "</script>",
        document,
        count=1,
        flags=re.I,
    )
    template = (
        Path(__file__).with_name("reload-preview.html").read_text(encoding="utf-8")
    )
    return template.replace(
        "__DOCUMENT__", json.dumps(document, ensure_ascii=True).replace("<", "\\u003c")
    )


def uses_reload(checks: list[dict]) -> bool:
    """Only reviewed reload actions opt a preview into recoverable sample fixtures."""
    return any(
        step.get("action") == "reload"
        for check in checks
        for step in check.get("steps", ())
    )


def application_document(html: str, notice: str, states: dict[str, list[str]]) -> str:
    """Use the same contained, branded document for browser checks and exports."""
    html = runnable_application_html(html)
    policy = (
        '<meta http-equiv="Content-Security-Policy" content="'
        + escape(PREVIEW_CSP, quote=True)
        + '"><meta name="aiae-preview-notice" content="'
        + escape(notice, quote=True)
        + '"><style>[data-screen-id][hidden],'
        + "[data-preview-tools][hidden]{display:none!important}"
        + "[data-preview-tools]:not([hidden]){display:flex!important;"
        + "flex-wrap:wrap}</style>"
    )
    html = re.sub(
        r"(<head\b[^>]*>)", lambda match: match[0] + policy, html, count=1, flags=re.I
    )
    # Keep old drafts immutable. If the writer omitted the shared mark, place
    # it next to the visible heading without rewriting user text or handlers.
    fallback = "" if brand_mark() in html else f"<template>{brand_mark()}</template>"
    bridge = (
        fallback
        + """<script>(()=>{
const sharedMark=document.querySelector('img[data-aiae-control="brand"]');
const mark=sharedMark?.cloneNode() ||
    document.currentScript.previousElementSibling?.content?.firstElementChild;
const visible=el=>el?.checkVisibility({visibilityProperty:true,opacityProperty:true});
function showBrand(view){
  if(!(mark instanceof HTMLImageElement))return;
  if(visible(sharedMark)){
    if(mark.isConnected)mark.remove();
    return;
  }
  const root=view || document.body;
  if(root.contains(mark) && visible(mark))return;
  const heading=[...root.querySelectorAll('h1,h2,[role=heading]')].find(visible);
  // Keep positional selectors on the screen's controls intact when there
  // is no heading. A footer mark stays outside the product's own layout.
  const target=heading || document.body;
  if(mark.parentElement===target)return;
  mark.style.marginInlineEnd='8px';
  if(heading)heading.prepend(mark);
  else target.append(mark);
}
document.querySelectorAll('dialog,[role="dialog"]').forEach((dialog,index)=>{
if(dialog.getAttribute('aria-label')||dialog.getAttribute('aria-labelledby'))return;
const title=dialog.querySelector('h1,h2,h3,[data-dialog-title]');if(!title)return;
if(!title.id){let id='aiae-dialog-title-'+index;
while(document.getElementById(id))id+='-title';title.id=id;}
dialog.setAttribute('aria-labelledby',title.id);});
const api=window.prototypePreview;
const activeView=()=>[...document.querySelectorAll('[data-screen-id]')].find(
element=>!element.hidden&&element.checkVisibility());
window.addEventListener('resize',()=>showBrand(activeView()));
if(!api)showBrand(activeView());
if(api){
api.currentScreen=()=>activeView()?.dataset.screenId||null;
let reportedScreen=null;
const reportScreen=()=>{
const view=activeView();
showBrand(view);
const screen=view?.dataset.screenId||null;
if(screen===reportedScreen)return;
reportedScreen=screen;
parent.postMessage({type:'prototype-screen-changed',screen_id:screen},'*');
};
window.addEventListener('message',event=>{
if(event.source===parent&&event.data?.type==='prototype-current-screen'){
reportedScreen=null;reportScreen();
}});
new MutationObserver(reportScreen).observe(document.body,{
subtree:true,childList:true,attributes:true,attributeFilter:['hidden','style','class']
});
reportScreen();
requestAnimationFrame(reportScreen);
const applicable=__AIAE_STATES__;
const probes=['normal','empty','loading','invalid','success','error','denied'];
let tools=document.querySelector('[data-preview-tools]');
if(!tools){tools=document.createElement('div');tools.dataset.previewTools='';
document.body.append(tools);}tools.hidden=true;
tools.replaceChildren(...probes.map(state=>{
const button=document.createElement('button');
button.type='button';button.dataset.previewState=state;button.textContent=state;
return button;}));
const banner=document.createElement('div');banner.hidden=true;
banner.dataset.aiaeInspection='';banner.setAttribute('role','status');
Object.assign(banner.style,{position:'fixed',top:'8px',left:'8px',right:'8px',
zIndex:'2147483646',padding:'10px',background:'#fff5df',color:'#17263d',
border:'1px solid #dbe4ef',font:'14px system-ui',overflowWrap:'anywhere'});
document.body.append(banner);const disabled=new Map();
api.setState=state=>{
if(!probes.includes(state))return;
disabled.forEach((value,element)=>element.disabled=value);disabled.clear();
banner.hidden=state==='normal';if(banner.hidden)return;
const relevant=(applicable[api.currentScreen()]||[]).includes(state);
banner.textContent=state==='success'?
'Simulated visual state — no real execution or approval':
(relevant?'Inspection probe: ':'Not applicable to this view: ')+state+
' — visual inspection only; draft preserved';
if(relevant&&['loading','denied'].includes(state)){
const view=[...document.querySelectorAll('[data-screen-id]')].find(
element=>element.dataset.screenId===api.currentScreen());
view?.querySelectorAll('button,input,select,textarea').forEach(element=>{
disabled.set(element,element.disabled);element.disabled=true;});}
};
tools.addEventListener('click',event=>{
const target=event.target.closest('[data-preview-state]');
if(target){event.preventDefault();event.stopImmediatePropagation();
api.setState(target.dataset.previewState);}},true);
}
window.addEventListener('message',event=>{
if(event.source!==parent)return;const data=event.data;
if(data?.type==='prototype-navigate')window.prototypePreview?.navigate(data.screen_id);
if(data?.type==='prototype-state')window.prototypePreview?.setState(data.state);
});document.addEventListener('submit',event=>event.preventDefault());
document.addEventListener('keydown',event=>{
if(event.altKey&&event.shiftKey&&event.code==='KeyP'){
event.preventDefault();const tools=document.querySelector('[data-preview-tools]');
if(tools)tools.hidden=!tools.hidden;}});})();</script>"""
    )
    bridge = bridge.replace(
        "__AIAE_STATES__", json.dumps(states, ensure_ascii=True).replace("<", "\\u003c")
    )
    return re.sub(
        r"</body\s*>", lambda match: bridge + match[0], html, count=1, flags=re.I
    )


def render_preview(
    bundle: PrototypeBundle,
    *,
    notice: str = "Saved prototype · review required",
    wrap_reload: bool = True,
) -> str:
    """Export the generated application or a navigator for older screen bundles."""
    if bundle.application is not None:
        document = application_document(
            bundle.application.html,
            notice,
            {screen.screen_id: screen.states for screen in bundle.plan.screens},
        )
        if wrap_reload and uses_reload(
            [check.model_dump() for check in bundle.plan.browser_checks]
        ):
            return reload_fixture_document(document)
        return document
    if not bundle.plan.screens:
        return (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>No interface required</title></head><body>"
            "<h1>No user interface required</h1><p>"
            + escape(bundle.plan.summary)
            + "</p><p>"
            + escape(notice)
            + "</p></body></html>"
        )
    documents = {s.screen_id: screen_document(s.html) for s in bundle.screens}
    payload = json.dumps(documents, ensure_ascii=True).replace("<", "\\u003c")
    options = "".join(
        f'<option value="{escape(s.screen_id)}">{escape(s.title)}'
        f" · {escape(s.route)}</option>"
        for s in bundle.plan.screens
    )
    trace = escape(json.dumps(bundle.plan.model_dump(), indent=2, ensure_ascii=False))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(bundle.plan.title)} · Prototype</title>
<style>*{{box-sizing:border-box}}body{{margin:0;background:#edf2f6;color:#172e43;
font:14px system-ui}}header{{display:flex;align-items:center;gap:16px;padding:12px 20px;
background:#fff;border-bottom:1px solid #d5dfe8;flex-wrap:wrap}}
header strong{{margin-right:auto}}
select,button{{padding:9px;border:1px solid #c5d0dc;border-radius:6px;background:white}}
iframe{{display:block;width:100%;height:calc(100vh - 65px);
border:0;background:#fff;margin:auto}}
small{{color:#526778}}details{{padding:12px 20px}}
pre{{white-space:pre-wrap;max-height:40vh;overflow:auto}}
</style></head><body><header>{brand_mark()}<strong>{escape(bundle.plan.title)}</strong>
<small>{escape(notice)}</small><label>Screen
<select id="screens">{options}</select></label>
<button id="desktop">Desktop</button><button id="mobile">Mobile</button></header>
<iframe id="preview" title="Isolated prototype screen"
sandbox="allow-scripts allow-forms"></iframe>
<details><summary>Screen inventory, requirements and open decisions</summary>
<pre>{trace}</pre></details>
<script>const screens={payload};const picker=document.getElementById('screens');
const frame=document.getElementById('preview');
function show(id){{if(Object.hasOwn(screens,id)){{
picker.value=id;frame.srcdoc=screens[id];
parent.postMessage({{type:'prototype-screen-changed',screen_id:id}},'*');}}}}
picker.addEventListener('change',()=>show(picker.value));
window.addEventListener('message',event=>{{if(event.source===frame.contentWindow&&
event.data?.type==='prototype-navigate')show(event.data.screen_id);
else if(event.source===parent&&event.data?.type==='prototype-navigate')
show(event.data.screen_id);
else if(event.source===parent&&event.data?.type==='prototype-current-screen')
parent.postMessage({{type:'prototype-screen-changed',screen_id:picker.value}},'*');}});
document.getElementById('mobile').onclick=()=>frame.style.maxWidth='390px';
document.getElementById('desktop').onclick=()=>frame.style.maxWidth='100%';
show(picker.value);
</script></body></html>"""


def standalone_html(bundle: PrototypeBundle) -> str:
    """Keep the same application isolated when opened locally without HTTP headers."""
    document = escape(
        render_preview(bundle, notice="Interactive prototype"), quote=True
    )
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(bundle.plan.title)}</title>"
        "<style>html,body,iframe{margin:0;width:100%;height:100%;border:0;display:block}"
        "</style></head><body>"
        '<iframe title="Interactive prototype" sandbox="allow-scripts allow-forms" '
        f'srcdoc="{document}"></iframe></body></html>'
    )


def render_screen_tour(bundle: PrototypeBundle) -> str:
    """Guide a sandboxed preview through the saved screen inventory."""
    document = render_preview(bundle, wrap_reload=False)
    if not bundle.plan.screens:
        return document
    directory = Path(__file__).parent
    scripts = []
    if bundle.application:
        # Supply reviewed journeys for immutable prototypes created before tours.
        digest = hashlib.sha256(bundle.application.html.encode()).hexdigest()
        adapter = directory / "tour_adapters" / f"{digest}.js"
        if adapter.is_file():
            scripts.append(adapter.read_text(encoding="utf-8"))
    scripts.append((directory / "tour-bridge.js").read_text(encoding="utf-8"))
    bridge = "<script>" + "\n".join(scripts) + "</script>"
    end = document.lower().rfind("</body>")
    document = (
        document[:end] + bridge + document[end:] if end >= 0 else document + bridge
    )
    if bundle.application and uses_reload(
        [check.model_dump() for check in bundle.plan.browser_checks]
    ):
        document = reload_fixture_document(document)
    screens = [
        {"id": screen.screen_id, "title": screen.title, "purpose": screen.purpose}
        for screen in bundle.plan.screens
    ]
    values = {
        "__PLANS__": json.dumps(
            [
                {
                    "title": journey.goal,
                    "steps": journey.screen_ids,
                    "entry": journey.entry_condition,
                    "outcome": journey.success_signal,
                    "recovery": journey.recovery,
                }
                for journey in bundle.plan.journeys
            ],
            ensure_ascii=True,
        ).replace("<", "\\u003c"),
        "__TITLE__": escape(bundle.plan.title + " · Screen tour"),
        "__DOCUMENT__": escape(document, quote=True),
        "__SCREENS__": json.dumps(screens, ensure_ascii=True).replace("<", "\\u003c"),
    }
    template = Path(__file__).with_name("screen-tour.html").read_text(encoding="utf-8")
    return re.sub(
        r"__TITLE__|__DOCUMENT__|__SCREENS__|__PLANS__",
        lambda m: values[m[0]],
        template,
    )
