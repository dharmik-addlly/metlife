const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (char) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char]);

/** Keep generated scripts inside the same opaque-origin sandbox as the embedded preview. */
export function openPrototypeWindow(preview, screenId, title = 'Prototype') {
  const screen = JSON.stringify(screenId ?? null).replace(/</g, '\\u003c');
  const html = `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${escapeHtml(title)}</title>
<style>html,body{height:100%;margin:0}iframe{display:block;width:100%;height:100%;border:0}</style>
</head><body><iframe title="Interactive prototype" sandbox="allow-scripts allow-forms"
srcdoc="${escapeHtml(preview)}"></iframe>
<script>const frame=document.querySelector('iframe');
frame.addEventListener('load',()=>{const id=${screen};if(id)frame.contentWindow.postMessage({type:'prototype-navigate',screen_id:id},'*');});</script>
</body></html>`;
  const url = URL.createObjectURL(new Blob([html], { type: 'text/html' }));
  window.open(url, '_blank', 'noopener,noreferrer');
  // Give the new tab time to load before releasing its temporary document URL.
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
