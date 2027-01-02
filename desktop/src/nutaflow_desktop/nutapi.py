"""NutAPI: read-only queries to Prism with the resources of nutapi-web/catalog.js.

A query goes to API v4 in the version this Prism Central speaks. If v4 is not there or does not
answer, the older API is asked, and its answer is given in the shape of v4.
"""
import io, json, re, ssl, sys, zipfile
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from xml.sax.saxutils import escape

import httpx

def read_catalog():
    root = Path(sys._MEIPASS) / 'nutapi_source' if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[3] / 'nutapi-web'
    text = (root / 'catalog.js').read_text(encoding='utf-8')
    return json.loads(text[text.index('{'):text.rindex('}') + 1])

CATALOG = read_catalog()
RESOURCES, NEWEST = CATALOG['resources'], CATALOG['newest']
OPERATORS = {
    'text': {'eq': lambda a, b: str(a) == b, 'startswith': lambda a, b: str(a).startswith(b), 'contains': lambda a, b: b in str(a)},
    'number': {'eq': lambda a, b: a == int(b), 'ge': lambda a, b: a >= int(b), 'le': lambda a, b: a <= int(b)},
}

def read_filters(body):
    """The checked filters as (field, operator, value)."""
    kinds, filters = RESOURCES[body['resource']]['filters'], body.get('filters', [])
    if filters and not kinds: raise ValueError('Für diese Ressource ist noch kein Filter hinterlegt')
    if not isinstance(filters, list) or len(filters) > 5: raise ValueError('Höchstens fünf Filter sind möglich')
    found = []
    for f in filters:
        field, op, value = f.get('field'), f.get('op'), f.get('value')
        if body['resource'] == 'tasks' and field == 'name': field = 'operationDescription'  # queries saved before 0.7
        kind = kinds.get(field)
        if kind is None or op not in OPERATORS[kind] or not isinstance(value, str): raise ValueError('Ungültiger Filter')
        if not (0 < len(value) <= 200 if kind == 'text' else value.isdecimal() and len(value) <= 15): raise ValueError('Ungültiger Filter')
        found.append((field, op, value))
    return found

def build_params(body):
    limit = body.get('limit', 50)
    if type(limit) is not int or not 1 <= limit <= 100: raise ValueError('Seitengröße muss zwischen 1 und 100 liegen')
    resource, params = RESOURCES[body['resource']], {'$page': 0, '$limit': limit}
    clauses = []
    for field, op, value in read_filters(body):
        literal = str(int(value)) if resource['filters'][field] == 'number' else "'" + value.replace("'", "''") + "'"
        clauses.append(f'{field} {op} {literal}' if op in ('eq', 'ge', 'le') else f'{op}({field},{literal})')
    if clauses: params['$filter'] = ' and '.join(clauses)
    fields = body.get('fields') or []
    if not isinstance(fields, list) or any(x not in resource['select'] for x in fields): raise ValueError('Ungültige Feldauswahl')
    if fields: params['$select'] = ','.join(dict.fromkeys(fields))
    order = body.get('order') or ''
    if order:
        if order not in [f'{key} {way}' for key in resource['sort'] for way in ('asc', 'desc')]: raise ValueError('Ungültige Sortierung')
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

class QueryError(Exception):
    """Prism refused or did not answer. The text is meant for the person."""
    def __init__(self, text, status=None):
        super().__init__(text)
        self.status = status

def refused(response):
    return QueryError(f'Prism antwortet mit HTTP {response.status_code}.', response.status_code)

def read_json(response):
    if response.status_code != 200: raise refused(response)
    try: data = response.json()
    except ValueError: data = None
    if not isinstance(data, dict): raise QueryError('Unerwartete API-Antwort; Ergebnis ist unvollständig')
    return data

async def choose_version(client, path):
    """The path in the newest version that Prism and this program both know. The official SDKs do the same."""
    namespace, known = path.split('/')[2], re.search(r'/v4\.(\d+)/', path)
    try: response = await client.request('OPTIONS', f'/api/{namespace}/unversioned/info')
    except (httpx.ReadTimeout, httpx.RemoteProtocolError): return path
    if response.status_code == 401: raise refused(response)  # one wrong password is enough, accounts can lock
    try: newest = re.fullmatch(r'v4\.(\d+)', str(response.json().get('data'))) if response.status_code == 200 else None
    except (ValueError, AttributeError): newest = None
    minor = min(int(newest[1]), NEWEST[namespace]) if newest else int(known[1])
    return path.replace(known[0], f'/v4.{minor}/', 1)

async def read_pages(client, path, params, all_pages):
    entries, total = [], None
    for page in range(100):
        params['$page'] = page
        data = read_json(await client.get(f'{path}?{urlencode(params)}'))
        batch, total = data.get('data'), (data.get('metadata') or {}).get('totalAvailableResults')
        if batch is None and total == 0: batch = []
        if not isinstance(batch, list): raise QueryError('Unerwartete API-Antwort; Ergebnis ist unvollständig')
        entries.extend(batch)
        if not all_pages or not batch or (isinstance(total, int) and len(entries) >= total): return entries, total
    raise ValueError('Seitenlimit erreicht; Ergebnis ist unvollständig')

def nested(item, path):
    for key in path.split('/'): item = item.get(key) if isinstance(item, dict) else None
    return item

def select_rows(rows, body, params):
    """Filter, order and fields for the old API, which does not know the v4 parameters."""
    kinds = RESOURCES[body['resource']]['filters']
    for field, op, value in read_filters(body):
        rows = [row for row in rows if (found := nested(row, field)) is not None and OPERATORS[kinds[field]][op](found, value)]
    if '$orderby' in params:
        key, way = params['$orderby'].split()
        rows = sorted(rows, key=lambda row: (nested(row, key) is not None, nested(row, key) or 0 if kinds.get(key) == 'number' else str(nested(row, key) or '')), reverse=way == 'desc')
    if '$select' in params:
        keys = params['$select'].split(',')
        rows = [{key.split('/')[0]: row.get(key.split('/')[0]) for key in keys} for row in rows]
    return rows

async def ask_old_api(base, body, path, verify, transport):
    """The same question to the v3 or v2 API through the translation of NutaDoc, or None if it has no such resource."""
    from app.prism import legacy
    from app.prism.client import PrismClient, PrismCredentials
    from app.prism.errors import PrismError

    if urlsplit(base).port != 9440: return None  # this client knows no other port
    client = PrismClient(PrismCredentials(host=urlsplit(base).hostname, username=body['username'], password=body['password'], verify_ssl=verify),
                         timeout=20, transport=transport)
    client.base_url = base
    try:
        if body['resource'] != 'hosts': return await legacy.answer(client, path)
        version, clusters = await legacy.answer(client, path.replace('/hosts', '/clusters'))
        rows = []
        for cluster in clusters:
            _, hosts = await legacy.answer(client, path.replace('/hosts', f"/clusters/{cluster['extId']}/hosts"))
            rows += [{**host, 'cluster': {'uuid': cluster['extId'], 'name': cluster.get('name')}} for host in hosts]
        return version, rows
    except PrismError: return None
    finally: await client.aclose()

async def run_query(body, transport=None):
    resource = RESOURCES[body['resource']]
    target, path = resource['target'], resource['path']
    if body['target'] != target: raise ValueError('Ressource und Ziel passen nicht zusammen')
    url = urlsplit(body['url'].strip())
    if url.scheme != 'https' or not url.hostname or url.username or url.password or url.path not in ('', '/') or url.query or url.fragment: raise ValueError('Bitte eine HTTPS-Adresse ohne Pfad eingeben')
    base = f'https://{url.netloc}'
    verify = ssl.create_default_context() if body.get('verify', True) else False
    all_pages = body.get('all_pages', True) is True
    answer = {'path': path, 'target': target, 'legacy': target == 'Prism Element', 'all_pages': all_pages, 'total': None, 'fallback': None}
    try:
        async with httpx.AsyncClient(base_url=base, auth=(body['username'], body['password']), verify=verify, timeout=20,
                                     transport=transport, headers={'Accept': 'application/json'}) as client:
            if target == 'Prism Element':
                items = read_json(await client.get(path)).get('entities')
                if not isinstance(items, list): raise QueryError('Unerwartete API-Antwort; Ergebnis ist unvollständig')
                wanted = body.get('snapshot_name', '')
                if not isinstance(wanted, str) or len(wanted) > 200: raise ValueError('Ungültiger Snapshot-Name')
                items = [x for x in items if wanted.casefold() in str(x.get('snapshot_name') or '').casefold()]
                return {**answer, 'items': items, 'request': path}
            params = build_params(body)
            path = await choose_version(client, path)
            answer.update(path=path, request=f'{path}?{urlencode(params)}')
            try:
                items, total = await read_pages(client, path, params, all_pages)
                return {**answer, 'items': items, 'total': total}
            except (QueryError, httpx.ReadTimeout, httpx.RemoteProtocolError) as error:
                # A wrong password, a wrong question or a busy server is not a missing API.
                if getattr(error, 'status', None) in (400, 401, 409, 412, 429): raise
                found = await ask_old_api(base, body, path, verify, transport)
                if found is None: raise
                rows = select_rows(found[1], body, params)
                return {**answer, 'items': rows if all_pages else rows[:params['$limit']], 'total': len(rows), 'fallback': found[0]}
    except httpx.HTTPError as error:
        raise QueryError('Prism nicht erreichbar. Adresse, Netzwerk und Zertifikat prüfen.') from error
