import base64, io, json, os, ssl, zipfile, urllib.request, urllib.error, urllib.parse
from xml.sax.saxutils import escape
CATALOG = {
    'categories': ('Prism Central', '/api/prism/v4.0/config/categories'),
    'volumes': ('Prism Central', '/api/volumes/v4.0/config/volume-groups'),
    'alerts': ('Prism Central', '/api/monitoring/v4.0/serviceability/alerts'),
    'lcm': ('Prism Central', '/api/lifecycle/v4.0/resources/entities'),

    'vms': ('Prism Central', '/api/vmm/v4.0/ahv/config/vms'),
    'clusters': ('Prism Central', '/api/clustermgmt/v4.0/config/clusters'),
    'subnets': ('Prism Central', '/api/networking/v4.0/config/subnets'),
    'images': ('Prism Central', '/api/vmm/v4.0/content/images'),
    'storage': ('Prism Central', '/api/clustermgmt/v4.0/config/storage-containers'),
    'tasks': ('Prism Central', '/api/prism/v4.0/config/tasks'),
    'recovery': ('Prism Central', '/api/dataprotection/v4.2/config/recovery-points'),
    'files': ('Prism Central', '/api/files/v4.0/config/file-servers'),
    'policies': ('Prism Central', '/api/microseg/v4.0/config/policies'),
    'snapshots': ('Prism Element', '/api/nutanix/v2.0/snapshots/'),
}

VM_FIELDS = {'name', 'extId', 'powerState', 'memorySizeBytes', 'numSockets', 'numCoresPerSocket', 'host/extId', 'cluster/extId'}

def build_params(body):
    limit = body.get('limit', 50)
    if type(limit) is not int or not 1 <= limit <= 100: raise ValueError('Seitengröße muss zwischen 1 und 100 liegen')
    params = {'$page': 0, '$limit': limit}
    resource = body['resource']
    filters = body.get('filters', [])
    if resource in ('recovery','alerts','lcm','policies') and filters: raise ValueError('Für diese Ressource ist noch kein Filter hinterlegt')
    if not isinstance(filters, list) or len(filters) > 5: raise ValueError('Höchstens fünf Filter sind möglich')
    clauses = []
    for f in filters:
        field, op, value = f.get('field'), f.get('op'), f.get('value')
        if ((resource=='categories' and field in ('key','value')) or (resource!='categories' and field=='name')) and op in ('eq', 'startswith', 'contains') and isinstance(value, str) and 0 < len(value) <= 200:
            quoted = "'" + value.replace("'", "''") + "'"
            api_field = 'operationDescription' if resource == 'tasks' else field
            clauses.append(f"{api_field} eq {quoted}" if op == 'eq' else f"{op}({api_field},{quoted})")
        elif resource == 'vms' and field in ('memorySizeBytes', 'numSockets', 'numCoresPerSocket') and op in ('eq', 'ge', 'le') and isinstance(value, str) and value.isdigit() and len(value) <= 15:
            clauses.append(f'{field} {op} {int(value)}')
        else: raise ValueError('Ungültiger Filter')
    if clauses: params['$filter'] = ' and '.join(clauses)
    if resource != 'vms':
        order = body.get('order', '')
        sort = {'tasks':'operationDescription','categories':'key'}.get(resource,'name')
        if order:
            if resource in ('alerts','lcm','recovery','policies') or order not in (sort+' asc',sort+' desc'):
                raise ValueError('Ungültige Sortierung')
            params['$orderby'] = order
        if resource == 'categories' and body.get('fields'):
            if not isinstance(body['fields'], list) or not all(k in ('key','value','extId') for k in body['fields']):
                raise ValueError('Ungültige Feldauswahl')
            params['$select'] = ','.join(dict.fromkeys(body['fields']))
        return params
    fields = body.get('fields', [])
    if not isinstance(fields, list) or any(x not in VM_FIELDS for x in fields): raise ValueError('Ungültige Feldauswahl')
    if fields: params['$select'] = ','.join(dict.fromkeys(fields))
    order = body.get('order', '')
    if order:
        if order not in ('name asc','name desc','memorySizeBytes asc','memorySizeBytes desc'): raise ValueError('Ungültige Sortierung')
        params['$orderby'] = order
    return params

def make_xlsx(rows):
    if not isinstance(rows, list) or len(rows) > 5000 or any(not isinstance(r, dict) for r in rows): raise ValueError('Invalid result set')
    cols = list(dict.fromkeys(k for row in rows for k in row))
    if len(cols) > 256: raise ValueError('Too many columns')
    def col(n):
        out = ''
        while n: n, r = divmod(n-1, 26); out = chr(65+r) + out
        return out
    def text(value):
        if isinstance(value, (dict,list)): value = json.dumps(value, ensure_ascii=False)
        value = str(value if value is not None else '')
        value = ''.join(c for c in value if ord(c) >= 32 or c in '\t\n\r')[:32767]
        return escape(value)
    data=[cols]+[[r.get(k) for k in cols] for r in rows]
    xmlrows=''.join('<row r="%d">%s</row>' % (i, ''.join('<c r="%s%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (col(j),i,text(value)) for j,value in enumerate(row,1))) for i,row in enumerate(data,1))
    files={
      '[Content_Types].xml':'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
      '_rels/.rels':'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
      'xl/workbook.xml':'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="NutAPI" sheetId="1" r:id="rId1"/></sheets></workbook>',
      'xl/_rels/workbook.xml.rels':'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
      'xl/worksheets/sheet1.xml':'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'+xmlrows+'</sheetData></worksheet>'}
    output=io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as z:
        for name,content in files.items(): z.writestr(name, content)
    return output.getvalue()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None

def run_query(body):
    kind = body['resource']; target, path = CATALOG[kind]
    if body['target'] != target: raise ValueError('Ressource und Ziel passen nicht zusammen')
    url = urllib.parse.urlsplit(body['url'].strip())
    if url.scheme != 'https' or not url.hostname or url.username or url.password or url.path not in ('', '/') or url.query or url.fragment: raise ValueError('Bitte eine HTTPS-Adresse ohne Pfad eingeben')
    base = f'https://{url.netloc}'; user, password = body['username'], body['password']
    params = build_params(body) if target == 'Prism Central' else {}
    all_pages = body.get('all_pages', True) is True
    context = ssl.create_default_context() if body.get('verify', True) else ssl._create_unverified_context()
    auth = base64.b64encode(f'{user}:{password}'.encode()).decode(); entries=[]
    for page in range(100):
        params['$page'] = page if target == 'Prism Central' else 0
        suffix = ('?' + urllib.parse.urlencode(params)) if target == 'Prism Central' else ''
        req = urllib.request.Request(base + path + suffix, headers={'Authorization': 'Basic '+auth, 'Accept':'application/json'})
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=context), NoRedirect())
        with opener.open(req, timeout=20) as response: data = json.load(response)
        batch = data.get('data') if target == 'Prism Central' else data.get('entities')
        if batch is None and (data.get('metadata') or {}).get('totalAvailableResults') == 0: batch = []
        if not isinstance(batch, list): raise ValueError('Unerwartete API-Antwort; Ergebnis ist unvollständig')
        entries.extend(batch)
        total = (data.get('metadata') or {}).get('totalAvailableResults')
        if target == 'Prism Element' or not all_pages or not batch or (isinstance(total,int) and len(entries)>=total): break
    else: raise ValueError('Seitenlimit erreicht; Ergebnis ist unvollständig')
    if target == 'Prism Element':
        name_filter = body.get('snapshot_name', '')
        if not isinstance(name_filter, str) or len(name_filter) > 200: raise ValueError('Ungültiger Snapshot-Name')
        if name_filter: entries = [item for item in entries if name_filter.casefold() in str(item.get('snapshot_name') or '').casefold()]
    return {'items': entries, 'path': path, 'target': target, 'legacy': target == 'Prism Element', 'total': total, 'all_pages': all_pages, 'request': path + suffix}
