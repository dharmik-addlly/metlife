/* Local ER-based fixtures. Generated and uploaded rows use the same validator and versioned approval. */
(function () {
  'use strict';
  var A = window.AIAE, U = A.util;
  function schema(sys) {
    var M = A.dataDesignModel, v = M.modelVersion(sys);
    if (!v && A.preview) {v={id:'sample',basis:'reference-er',fields:{},relations:{}};M.lib(sys).entities.forEach(function(t){(t.fields||[]).forEach(function(f){var ref=t.id+'.'+f.id;v.fields[ref]={ref:ref,decision:'include',type:f.type,key:f.pk?'pk':f.fk?'fk':'none',references:f.fk||'',required:f.required?'yes':'no',nullable:f.pk||f.required?'no':'yes',unique:f.pk?'yes':'no'};});});}
    if (!v) return null;
    var tables = M.lib(sys).entities.map(function (entity) {
      var fields = Object.keys(v.fields || {}).map(function (ref) { return v.fields[ref]; }).filter(function (field) { return field.ref.split('.')[0] === entity.id && field.decision === 'include'; }).map(function (field) {
        return { id: field.ref.split('.').slice(1).join('.'), type: field.type, key: field.key, references: field.references || '', required: field.required === 'yes' || field.nullable !== 'yes' || field.key === 'pk', unique: field.unique === 'yes', values: Array.isArray(field.values || field.enumValues) ? (field.values || field.enumValues) : null };
      });
      return { id: entity.id, label: entity.title || entity.id, small: /auth|user|role|permission|lookup|reference|campaign|configuration/i.test(entity.id + ' ' + entity.title), fields: fields };
    }).filter(function (table) { return table.fields.length; });
    var relations = Object.keys(v.relations || {}).map(function (id) { return v.relations[id]; }).filter(function (r) { return r.decision !== 'not-needed'; }).map(function (r) { return { from: r.from, to: r.to, unique: /^(one-one|zero-one)$/.test(r.cardinality) }; });
    tables.forEach(function (table) { table.fields.forEach(function (field) { if (field.references && !relations.some(function (r) { return r.from === table.id + '.' + field.id && r.to === field.references; })) relations.push({ from: table.id + '.' + field.id, to: field.references, unique: field.unique }); }); });
    return { version: v.id, modelBasis: v.basis, tables: tables, relations: relations };
  }
  function state(sys) { return sys.syntheticData || (sys.syntheticData = { versions: [], currentId: null, validation: null, approval: null }); }
  function current(sys) { var s = sys.syntheticData; return s && s.versions.find(function (v) { return v.id === s.currentId; }) || null; }
  function ready(sys) { return !!(A.design.currentSignoff(sys) && A.dataDesignModel.currentModelApproval(sys) && A.requirementsModel.currentCasesApproval(sys)); }
  function basis(sys) {
    return JSON.stringify({projectId:sys.id,schema:schema(sys),casesVersion:A.requirementsModel.latestCaseVersion(sys)?.number ?? null});
  }
  function basisCurrent(sys, version) {
    if (!version) return false;
    if (version.basis === basis(sys)) return true;
    // Older datasets recorded the case version inside the prototype basis.
    try {
      var legacy = JSON.parse(version.basis);
      return typeof legacy.prototype === 'string' &&
        JSON.stringify(legacy.schema) === JSON.stringify(schema(sys)) &&
        JSON.stringify(JSON.parse(legacy.prototype).cases) === JSON.stringify(A.requirementsModel.latestCaseVersion(sys));
    } catch (_) { return false; }
  }
  function actor() { return A.store.get().session.userId; }
  function writer(sys) {var id=actor(),person=A.person(id),roles=person&&person.roles&&person.roles[sys.workspaceId]||[];return !!(person && (A.prototypeApprovalsOpen || roles.some(function(role){return role!=='viewer';})));}
  function signature(v){return JSON.stringify({tables:v.tables,config:v.config});}
  function reviewers(sys) { return [].concat(sys.stageApprovers && sys.stageApprovers.synthetic || sys.approvers.qaLead || []).filter(Boolean); }
  function defaults(sys) { var s = schema(sys); return s ? s.tables.reduce(function (out, table) { out[table.id] = { rows: table.small ? 4 : 50, small: table.small }; return out; }, Object.create(null)) : {}; }
  function value(field, table, index) {
    var n = index + 1, type = String(field.type).toLowerCase();
    if (field.values && field.values.length) return field.values[index % field.values.length];
    if (/uuid/.test(type)) return '00000000-0000-4000-8000-' + String(n).padStart(12, '0');
    if (/bool/.test(type)) return index % 2 === 0;
    if (/int|number|decimal|numeric|float|double|real/.test(type)) return n;
    if (/timestamp|datetime|^time$/.test(type)) return '2026-01-' + String(index % 28 + 1).padStart(2, '0') + 'T10:00:00Z';
    if (/date/.test(type)) return '2026-01-' + String(index % 28 + 1).padStart(2, '0');
    if (/email/.test(type) || /email/.test(field.id)) return 'sample' + n + '@example.test';
    if (/phone/.test(type) || /phone/.test(field.id)) return '+000000' + String(n).padStart(6, '0');
    if (/url/.test(type)) return 'https:' + '//example.test/sample/' + n;
    if (/json/.test(type)) return { sample: n };
    var text = (field.key === 'pk' ? table.id : field.id) + '_' + n, length = type.match(/(?:varchar|char|string)\((\d+)\)/);
    return length ? text.slice(-Number(length[1])) : text;
  }
  function normalise(field, val) {
    if (val === null || val === undefined || val === '') return val;
    var type = String(field.type).toLowerCase();
    if (typeof val === 'string' && /^(true|false)$/i.test(val) && /bool/.test(type)) return val.toLowerCase() === 'true';
    if (typeof val === 'string' && /^-?\d+(\.\d+)?$/.test(val) && /int|number|decimal|numeric|float|double|real/.test(type)) return Number(val);
    return val;
  }
  function typeValid(field, val) {
    var type = String(field.type).toLowerCase(), length = type.match(/(?:varchar|char|string)\((\d+)\)/);
    if (field.values && field.values.indexOf(val) === -1) return false;
    if (/bool/.test(type)) return typeof val === 'boolean';
    if (/int/.test(type)) return Number.isSafeInteger(val);
    if (/number|decimal|numeric|float|double|real/.test(type)) return typeof val === 'number' && Number.isFinite(val);
    if (/uuid/.test(type)) return typeof val === 'string' && /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(val);
    if (/timestamp|datetime|^time$/.test(type)) return typeof val === 'string' && /^\d{4}-\d\d-\d\dT/.test(val) && Number.isFinite(Date.parse(val));
    if (/date/.test(type)) return typeof val === 'string' && /^\d{4}-\d\d-\d\d$/.test(val) && Number.isFinite(Date.parse(val)) && new Date(val).toISOString().slice(0, 10) === val;
    if (/email/.test(type)) return typeof val === 'string' && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val);
    if (/phone/.test(type)) return typeof val === 'string' && /^\+?[\d ()-]{7,20}$/.test(val);
    if (/url/.test(type)) return typeof val === 'string' && /^https?:\/\/[^\s]+$/.test(val);
    if (/json/.test(type)) return val !== null && typeof val === 'object';
    return /text|string|char|code|^id$/.test(type) && typeof val === 'string' && (!length || val.length <= Number(length[1]));
  }
  function validateRows(s, tables, config) {
    var errors = [];
    function error(table, row, message) { if (errors.length < 200) errors.push({ table: table, row: row, message: message }); }
    Object.keys(tables || {}).forEach(function (id) { if (!s.tables.some(function (t) { return t.id === id; })) error(id, null, 'Table is absent from the current ER model.'); });
    s.tables.forEach(function (table) {
      var rows = tables[table.id], policy = config[table.id] || { small: table.small }, unique = Object.create(null), primary = new Set();
      if (!Array.isArray(rows)) { error(table.id, null, 'Supply rows for this ER table.'); return; }
      if (rows.length < (policy.small ? 1 : 40)) error(table.id, null, policy.small ? 'At least one record is required.' : 'Business tables need at least 40 records; 50 is the default.');
      if (rows.length > 1000) { error(table.id, null, 'Limit each table to 1,000 records.'); return; }
      rows.forEach(function (row, index) {
        if (!row || typeof row !== 'object' || Array.isArray(row)) { error(table.id, index + 1, 'Each row must be an object.'); return; }
        Object.keys(row).forEach(function (key) { if (!table.fields.some(function (f) { return f.id === key; })) error(table.id, index + 1, 'Unknown ER column: ' + key); });
        table.fields.forEach(function (field) {
          var val = row[field.id], missing = val === null || val === undefined || val === '';
          if (missing) { if (field.required) error(table.id, index + 1, field.id + ' is required.'); return; }
          if (!typeValid(field, val)) error(table.id, index + 1, field.id + ' does not match ' + field.type + '.');
          if (field.unique) { var seen = unique[field.id] || (unique[field.id] = new Set()), key = JSON.stringify(val); if (seen.has(key)) error(table.id, index + 1, field.id + ' must be unique.'); seen.add(key); }
        });
        var keys = table.fields.filter(function (f) { return f.key === 'pk'; });
        if (keys.length) { var pk = JSON.stringify(keys.map(function (f) { return row[f.id]; })); if (primary.has(pk)) error(table.id, index + 1, 'Duplicate primary key.'); primary.add(pk); }
      });
    });
    s.relations.forEach(function (relation) {
      var from = relation.from.split('.'), to = relation.to.split('.'), child = s.tables.find(function (t) { return t.id === from[0]; }), parent = s.tables.find(function (t) { return t.id === to[0]; });
      if (!child || !parent || !child.fields.some(function (f) { return f.id === from[1]; }) || !parent.fields.some(function (f) { return f.id === to[1]; })) { error(from[0], null, 'ER relationship references an excluded or missing column.'); return; }
      var parents = new Set((tables[to[0]] || []).filter(function (r) { return r && typeof r === 'object'; }).map(function (r) { return JSON.stringify(r[to[1]]); })), used = new Set();
      (tables[from[0]] || []).forEach(function (row, index) {
        if (!row || typeof row !== 'object') return;
        var val = row[from[1]]; if (val === null || val === undefined || val === '') return;
        var key = JSON.stringify(val);
        if (!parents.has(key)) error(from[0], index + 1, from[1] + ' has no matching ' + relation.to + '.');
        if (relation.unique && used.has(key)) error(from[0], index + 1, relation.from + ' must be unique for this ER relationship.');
        used.add(key);
      });
    });
    return { ok: !errors.length, errors: errors, checkedRows: s.tables.reduce(function (n, t) { return n + (Array.isArray(tables[t.id]) ? tables[t.id].length : 0); }, 0) };
  }
  function publish(sys, tables, config, origin) {
    if (A.preview || !writer(sys) || !ready(sys)) return { ok: false, reason: 'Approve the current architecture, ER diagram and test cases first.' };
    var s = state(sys), v = { id: s.versions.length + 1, at: Date.now(), by: actor(), basis: basis(sys), tables: U.clone(tables), config: U.clone(config), origin: origin };
    s.versions.push(v); s.currentId = v.id; s.validation = null; s.approval = null;
    if (sys.gates.synthetic && sys.gates.synthetic.status === 'approved' && A.lifecycle) A.lifecycle.invalidate(sys, 'synthetic', 'Synthetic data changed');
    if (sys.gates.synthetic) { sys.gates.synthetic.status = 'ready'; sys.gates.synthetic.signoffs = {}; }
    return { ok: true, version: v };
  }
  function buildTables(s,config){
    var tables = Object.create(null);
    for (var t of s.tables) { var policy=config[t.id]||{small:t.small},count = Number(policy.rows); if (!Number.isSafeInteger(count) || count < (policy.small ? 1 : 40) || count > 1000) return { ok: false, reason: 'Choose a valid row count for ' + t.label + '.' }; tables[t.id] = Array.from({ length: count }, function (_, i) { var row = Object.create(null); t.fields.forEach(function (f) { row[f.id] = value(f, t, i); }); return row; }); }
    for(var pass=0;pass<s.tables.length;pass++)s.relations.forEach(function (r) { var from = r.from.split('.'), to = r.to.split('.'), parents = tables[to[0]] || []; (tables[from[0]] || []).forEach(function (row, i) { if (parents.length) row[from[1]] = parents[i % parents.length][to[1]]; }); });
    return {ok:true,tables:tables};
  }
  function generate(sys,config){var s=schema(sys);if(!s||!s.tables.length)return {ok:false,reason:'Prepare and approve the current ER model first.'};config=config||defaults(sys);var result=buildTables(s,config);return result.ok?publish(sys,result.tables,config,'generated'):result;}
  function sampleDataset(sys){
    var s=schema(sys);
    if(!s||!s.tables.length)return null;
    var config=defaults(sys),result=buildTables(s,config);
    return result.ok?{id:'sample',origin:'generated',config:config,tables:result.tables}:null;
  }
  function preview(sys){return A.preview?sampleDataset(sys):null;}
  function importRows(sys, payload, tableId, config) {
    var s = schema(sys); if (!s) return { ok: false, reason: 'Prepare the current ER model first.' };
    var old = current(sys), tables = basisCurrent(sys,old) ? U.clone(old.tables) : Object.create(null), supplied = Array.isArray(payload) ? { [tableId]: payload } : payload && payload.tables || payload;
    if (!supplied || typeof supplied !== 'object' || Array.isArray(supplied)) return { ok: false, reason: 'Upload a table array or a JSON object keyed by ER table name.' };
    for (var id of Object.keys(supplied)) {
      var table = s.tables.find(function (t) { return t.id === id; });
      if (!table || !Array.isArray(supplied[id]) || supplied[id].length > 1000) return { ok: false, reason: 'Unknown ER table or more than 1,000 records: ' + id };
      tables[id] = supplied[id].map(function (input) { if (!input || typeof input !== 'object' || Array.isArray(input)) return input; var row = Object.create(null); Object.keys(input).forEach(function (key) { var field = table.fields.find(function (f) { return f.id === key; }); row[key] = field ? normalise(field, input[key]) : input[key]; }); return row; });
    }
    return publish(sys, tables, config || old && old.config || defaults(sys), 'uploaded');
  }
  function validate(sys) {
    var v = current(sys); if (A.preview || !writer(sys) || !v || !ready(sys) || !basisCurrent(sys,v)) return { ok: false, reason: 'The ER diagram or approved test cases changed. Prepare a current dataset.' };
    var result = validateRows(schema(sys), v.tables, v.config);
    state(sys).validation = Object.assign({}, result, { version: v.id, signature: signature(v), at: Date.now() }); return result;
  }
  function currentApproval(sys) {
    var s = sys.syntheticData, v = current(sys), a = s && s.approval, check = s && s.validation;
    if (!ready(sys) || !basisCurrent(sys,v)) return false;
    if (A.prototypeApprovalsOpen && a && a.policy === 'prototype') return !!(v && a.version === v.id && a.signature === signature(v) && A.person(a.by) && sys.gates.synthetic.status === 'approved');
    return !!(a && check && check.ok && a.version === v.id && check.version === v.id && v.basis === a.basis && check.signature === signature(v) && a.signature === check.signature && (A.prototypeApprovalsOpen && A.person(a.by) || reviewers(sys).indexOf(a.by) >= 0) && sys.gates.synthetic && sys.gates.synthetic.status === 'approved');
  }
  function approve(sys, by) {
    var s = state(sys), v = current(sys), check = s.validation;
    if (A.preview || by !== actor() || (!A.prototypeApprovalsOpen && reviewers(sys).indexOf(by) < 0) || !A.person(by)) return { ok: false, reason: 'Only the assigned Synthetic Data reviewer can approve.' };
    if (currentApproval(sys)) return { ok: false, reason: 'This dataset version is already approved.' };
    if (!ready(sys) || !basisCurrent(sys,v) || !A.prototypeApprovalsOpen && (!check || !check.ok || check.version !== v.id || check.signature !== signature(v))) return { ok: false, reason: 'Validate the current dataset successfully before approval.' };
    s.approval = { version: v.id, basis: v.basis, signature: signature(v), by: by, at: Date.now() };
    if (A.prototypeApprovalsOpen) s.approval.policy = 'prototype';
    (s.approvals || (s.approvals = [])).push(U.clone(s.approval));
    var gate = sys.gates.synthetic; gate.status = 'approved'; gate.approvedBy = by; gate.approvedAt = s.approval.at; gate.version = v.id; gate.signoffs = { qaLead: { by: by, at: gate.approvedAt, version: v.id } };
    return { ok: true };
  }
  function csv(text) {
    var rows = [], row = [], cell = '', quoted = false,closed=false;
    text = String(text).replace(/^\uFEFF/, '');
    for (var i = 0; i <= text.length; i++) { var ch = text[i]; if (ch === '"') { if (quoted && text[i + 1] === '"') { cell += '"'; i++; } else if (!quoted && cell) throw Error('Unexpected quote in CSV.'); else {quoted=!quoted;closed=!quoted;} } else if (!quoted && (ch === ',' || ch === '\n' || ch === '\r' || ch === undefined)) { row.push(cell); cell = '';closed=false; if (ch !== ',') { if (row.some(function (v) { return v !== ''; })) rows.push(row); row = []; if (ch === '\r' && text[i + 1] === '\n') i++; } } else {if(closed&&!quoted)throw Error('Unexpected text after a quoted CSV field.');if(ch!==undefined)cell += ch;} }
    if (quoted) throw Error('Unclosed quoted CSV field.');
    var headers = rows.shift() || []; if (!headers.length || new Set(headers).size !== headers.length || headers.some(function (h) { return !h || h === '__proto__' || h === 'constructor'; })) throw Error('CSV needs unique column headers.');
    return rows.map(function (values) { if (values.length !== headers.length) throw Error('CSV row has a different column count.'); var item = Object.create(null); headers.forEach(function (h, i) { item[h] = values[i]; }); return item; });
  }
  async function parseUpload(file,sys,tableId) {
    if(file.size>2*1024*1024)throw Error('Use a file smaller than 2 MB.');
    var ext=file.name.split('.').pop().toLowerCase();
    if(!['xlsx','xls','csv','json'].includes(ext))throw Error('Choose an Excel (.xlsx or .xls), CSV or JSON file.');
    if(ext==='csv')return csv(await file.text());
    if(ext==='json')return JSON.parse(await file.text());
    if(!window.XLSX)throw Error('Excel support could not load. Refresh the page and try again.');
    var s=schema(sys);if(!s)throw Error('Prepare the current ER model first.');
    var bytes=new Uint8Array(await file.arrayBuffer());
    if(ext==='xlsx'&&!(bytes[0]===80&&bytes[1]===75&&bytes[2]===3&&bytes[3]===4)||ext==='xls'&&![208,207,17,224,161,177,26,225].every(function(b,i){return bytes[i]===b;}))throw Error('This file is not a readable Excel workbook. Save it as .xlsx or .xls and try again.');
    var X=window.XLSX,book=X.read(bytes,{type:'array',cellDates:true,sheetRows:1002}),tables=Object.create(null);
    if(!book.SheetNames.length)throw Error('The workbook has no worksheets.');
    book.SheetNames.forEach(function(name){
      var table=s.tables.find(function(t){return t.id.toLowerCase()===name.toLowerCase()||t.label.toLowerCase()===name.toLowerCase();});
      if(!table&&book.SheetNames.length===1)table=s.tables.find(function(t){return t.id===tableId;});
      if(!table)throw Error('Name each worksheet after an ER table. Unknown worksheet: '+name);
      if(tables[table.id])throw Error('More than one worksheet maps to '+table.label+'.');
      var sheet=book.Sheets[name],range=sheet['!fullref']||sheet['!ref'];
      if(!range)throw Error('The worksheet '+name+' is empty.');
      var bounds=X.utils.decode_range(range);
      if(bounds.e.r-bounds.s.r>1000||bounds.e.c-bounds.s.c>1000)throw Error('Limit each worksheet to 1,000 data rows and 1,000 columns.');
      var rows=X.utils.sheet_to_json(sheet,{header:1,raw:true,defval:null,blankrows:false}),headers=(rows.shift()||[]).map(function(v){return v==null?'':String(v).trim();});
      if(!headers.length||new Set(headers).size!==headers.length||headers.some(function(v){return !v||v==='__proto__'||v==='constructor';}))throw Error('Worksheet '+name+' needs unique column headers in the first row.');
      tables[table.id]=rows.map(function(values){var row=Object.create(null);headers.forEach(function(id,i){var val=values[i],field=table.fields.find(function(f){return f.id===id;});if(val instanceof Date)val=Number.isFinite(val.getTime())?(/date/i.test(field&&field.type||'')&&!/datetime|timestamp/i.test(field.type)?val.toISOString().slice(0,10):val.toISOString()):null;row[id]=val;});return row;});
    });
    return {tables:tables};
  }
  function useVersion(sys,version) {
    if (!basisCurrent(sys,version)) return {ok:false,reason:'This dataset was prepared for a different ER diagram or test case version.'};
    return publish(sys,version.tables,version.config,version.origin);
  }
  A.syntheticData = { preview:preview, sampleDataset:sampleDataset, signature:signature, schema: schema, defaults: defaults, current: current, ready: ready, basis: basis, basisCurrent: basisCurrent, generate: generate, importRows: importRows, validate: validate, validateRows: validateRows, currentApproval: currentApproval, approve: approve, parseCSV: csv, parseUpload:parseUpload, reviewers: reviewers, useVersion:useVersion };
})();
