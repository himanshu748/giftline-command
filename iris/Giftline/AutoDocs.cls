/// Automatic OpenAPI 3.0.3 schema generation and interactive /docs UI for any %CSP.REST
/// dispatch class. Implements InterSystems Community Opportunity DPI-I-767
/// ("Automatically Expose Interactive API Documentation").
Class Giftline.AutoDocs Extends %RegisteredObject
{

/// Introspect a compiled %CSP.REST subclass's UrlMap XData and method descriptions
/// to produce a live OpenAPI 3.0.3 JSON document. Updates automatically when routes change.
ClassMethod OpenAPISpec(dispatchClass As %String = "Giftline.REST", basePath As %String = "/giftline") As %String
{
    Set cls=##class(%Dictionary.CompiledClass).%OpenId(dispatchClass)
    If '$IsObject(cls) {
        Set err=##class(%DynamicObject).%New()
        Do err.%Set("error","class_not_found","string")
        Do err.%Set("message","Compiled class "_dispatchClass_" not found","string")
        Quit err.%ToJSON()
    }
    Set xdata=##class(%Dictionary.CompiledXData).%OpenId(dispatchClass_"||UrlMap")
    If '$IsObject(xdata) {
        Set err=##class(%DynamicObject).%New()
        Do err.%Set("error","no_urlmap","string")
        Do err.%Set("message",dispatchClass_" has no UrlMap XData block","string")
        Quit err.%ToJSON()
    }
    Do xdata.Data.Rewind()
    Set xmlText=xdata.Data.Read(xdata.Data.Size)
    Quit ..BuildSpec(dispatchClass,basePath,cls.Description,xmlText)
}

ClassMethod BuildSpec(dispatchClass As %String, basePath As %String, classDesc As %String, xmlText As %String) As %String [ Language = python, Private ]
{
    import datetime
    import json
    import re
    import xml.etree.ElementTree as ET
    import iris

    method_descs = {}
    for row in iris.sql.exec("SELECT Name, Description FROM %Dictionary.CompiledMethod WHERE parent=?", dispatchClass):
        method_descs[str(row[0] or "")] = str(row[1] or "")

    root = ET.fromstring(xmlText)

    paths = {}
    tag_set = []
    for route in root.findall(".//Route"):
        url = route.attrib.get("Url", "")
        http_method = route.attrib.get("Method", "GET").lower()
        call_name = route.attrib.get("Call", "")
        if not url or not call_name:
            continue

        # Convert :param style path parameters to OpenAPI {param} style.
        path_params = re.findall(r":([A-Za-z0-9_]+)", url)
        openapi_path = re.sub(r":([A-Za-z0-9_]+)", r"{\1}", url)

        raw_desc = method_descs.get(call_name, "")

        summary = ""
        tag = "General"
        desc_lines = []
        params = []
        for p in path_params:
            params.append({
                "name": p,
                "in": "path",
                "required": True,
                "schema": {"type": "string"},
                "description": f"Path parameter {p}",
            })

        for line in raw_desc.splitlines():
            stripped = line.strip()
            if stripped.startswith("@summary "):
                summary = stripped[len("@summary "):].strip()
            elif stripped.startswith("@tag "):
                tag = stripped[len("@tag "):].strip()
            elif stripped.startswith("@param "):
                # Format: @param name [required|optional] [default=val] description...
                parts = stripped[len("@param "):].strip().split()
                if parts:
                    pname = parts[0]
                    required = False
                    default_val = None
                    rest = []
                    for token in parts[1:]:
                        if token == "required":
                            required = True
                        elif token == "optional":
                            required = False
                        elif token.startswith("default="):
                            default_val = token[len("default="):]
                        else:
                            rest.append(token)
                    schema = {"type": "string"}
                    if default_val is not None:
                        schema["default"] = default_val
                    params.append({
                        "name": pname,
                        "in": "query",
                        "required": required,
                        "schema": schema,
                        "description": " ".join(rest),
                    })
            elif stripped:
                desc_lines.append(stripped)

        if not summary:
            summary = desc_lines[0] if desc_lines else f"{http_method.upper()} {openapi_path}"
        if tag not in tag_set:
            tag_set.append(tag)

        operation = {
            "operationId": f"{dispatchClass}.{call_name}",
            "summary": summary,
            "description": "\n".join(desc_lines) or summary,
            "tags": [tag],
            "parameters": params,
            "responses": {
                "200": {
                    "description": "Successful response",
                    "content": {"application/json": {"schema": {"type": "object"}}},
                },
                "400": {"description": "Invalid request parameters"},
            },
        }
        paths.setdefault(openapi_path, {})[http_method] = operation

    spec = {
        "openapi": "3.0.3",
        "info": {
            "title": f"{dispatchClass} - Interactive API",
            "version": "1.1.0",
            "description": (classDesc or "").strip() or f"Auto-generated OpenAPI specification for {dispatchClass} (DPI-I-767).",
            "x-community-idea": "https://ideas.intersystems.com/ideas/DPI-I-767",
        },
        "servers": [{"url": basePath, "description": "InterSystems IRIS %CSP.REST dispatch"}],
        "tags": [{"name": t} for t in tag_set],
        "paths": paths,
        "x-iris-dispatch-class": dispatchClass,
        "x-generated-at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    return json.dumps(spec, indent=2)
}

/// Render a self-contained, dependency-free FastAPI-style interactive API explorer
/// for any %CSP.REST dispatch class. Works offline with zero CDN dependencies.
ClassMethod RenderUI(specUrl As %String = "/giftline/openapi.json", title As %String = "Giftline Command - Interactive API Docs") As %String [ Language = python ]
{
    import html
    safe_title = html.escape(title)
    safe_spec = html.escape(specUrl)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{safe_title}</title>
<style>
:root{{--bg:#0f172a;--card:#1e293b;--border:#334155;--text:#e2e8f0;--muted:#94a3b8;--get:#0284c7;--ok:#16a34a;--err:#dc2626;--accent:#38bdf8;}}
*{{box-sizing:border-box;}}
body{{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--text);line-height:1.45;}}
header{{padding:20px 28px;border-bottom:1px solid var(--border);background:#0b1220;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;}}
header h1{{margin:0;font-size:20px;}}
header p{{margin:4px 0 0;color:var(--muted);font-size:13px;}}
.pill{{display:inline-block;padding:3px 9px;border-radius:999px;font-size:12px;background:#1e3a5f;color:#7dd3fc;text-decoration:none;}}
.controls{{display:flex;gap:8px;align-items:center;}}
.controls input{{background:var(--card);border:1px solid var(--border);color:var(--text);padding:6px 10px;border-radius:6px;font-size:13px;width:210px;}}
.controls button,.btn{{background:var(--get);color:#fff;border:none;padding:7px 14px;border-radius:6px;font-size:13px;font-weight:600;cursor:pointer;}}
.btn:hover,.controls button:hover{{filter:brightness(1.1);}}
main{{max-width:1080px;margin:24px auto;padding:0 20px 48px;}}
h2.tag{{margin:28px 0 10px;font-size:14px;text-transform:uppercase;letter-spacing:.08em;color:var(--accent);}}
.op{{background:var(--card);border:1px solid var(--border);border-radius:10px;margin-bottom:12px;overflow:hidden;}}
.op-head{{padding:12px 16px;display:flex;align-items:center;gap:12px;cursor:pointer;}}
.op-head:hover{{background:#263449;}}
.method{{font-weight:700;font-size:12px;padding:3px 9px;border-radius:5px;background:var(--get);color:#fff;text-transform:uppercase;}}
.path{{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:14px;font-weight:600;}}
.sum{{color:var(--muted);font-size:13px;margin-left:auto;}}
.op-body{{padding:14px 16px;border-top:1px solid var(--border);display:none;background:#162033;}}
.op.open .op-body{{display:block;}}
.desc{{margin:0 0 12px;font-size:13px;color:var(--muted);white-space:pre-line;}}
.params{{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px;margin-bottom:12px;}}
.param label{{display:block;font-size:12px;color:var(--muted);margin-bottom:4px;}}
.param input{{width:100%;background:var(--bg);border:1px solid var(--border);color:var(--text);padding:6px 8px;border-radius:5px;font-size:13px;font-family:ui-monospace,monospace;}}
.req{{color:#f87171;margin-left:4px;}}
.res-meta{{margin-top:10px;font-size:12px;color:var(--muted);display:flex;gap:12px;align-items:center;}}
.badge-ok{{color:#4ade80;font-weight:700;}}
.badge-err{{color:#f87171;font-weight:700;}}
pre.out{{background:#0b1220;border:1px solid var(--border);border-radius:6px;padding:12px;max-height:360px;overflow:auto;font-size:12px;margin:8px 0 0;color:#cbd5e1;}}
</style>
</head>
<body>
<header>
  <div>
    <h1 id="api-title">{safe_title}</h1>
    <p id="api-desc">Auto-generated from live InterSystems IRIS %CSP.REST UrlMap introspection | Community Opportunity <a class="pill" href="https://ideas.intersystems.com/ideas/DPI-I-767" target="_blank" rel="noreferrer">DPI-I-767</a></p>
  </div>
  <div class="controls">
    <input id="cls-input" value="Giftline.REST" aria-label="IRIS REST class" title="Any compiled %CSP.REST class in SC">
    <button id="reload-btn">Inspect class</button>
    <a class="pill" id="spec-link" href="{safe_spec}" target="_blank">openapi.json</a>
  </div>
</header>
<main id="root">Loading OpenAPI spec...</main>
<script>
const root = document.getElementById('root');
const clsInput = document.getElementById('cls-input');
const specLink = document.getElementById('spec-link');
const baseSpecUrl = {safe_spec!r};

function esc(s){{return String(s??'').replace(/[&<>'"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}}[c]));}}

async function loadSpec(clsName) {{
  const url = clsName && clsName !== 'Giftline.REST' ? baseSpecUrl + '?class=' + encodeURIComponent(clsName) : baseSpecUrl;
  specLink.href = url;
  root.textContent = 'Introspecting ' + (clsName || 'Giftline.REST') + '...';
  const r = await fetch(url, {{credentials:'same-origin'}});
  const spec = await r.json();
  if (spec.error) {{ root.innerHTML = '<pre class="out">' + esc(JSON.stringify(spec,null,2)) + '</pre>'; return; }}
  document.getElementById('api-title').textContent = spec.info.title + ' v' + spec.info.version;
  const base = (spec.servers && spec.servers[0] && spec.servers[0].url) || '/giftline';
  const byTag = {{}};
  for (const [path, methods] of Object.entries(spec.paths || {{}})) {{
    for (const [method, op] of Object.entries(methods)) {{
      const tag = (op.tags && op.tags[0]) || 'General';
      (byTag[tag] = byTag[tag] || []).push({{path, method, op}});
    }}
  }}
  let html = '';
  let idx = 0;
  for (const [tag, items] of Object.entries(byTag)) {{
    html += '<h2 class="tag">' + esc(tag) + '</h2>';
    for (const item of items) {{
      const id = 'op-' + (idx++);
      const openCls = item.path === '/next-lot' ? ' open' : '';
      const paramsHtml = (item.op.parameters || []).map(p => `
        <div class="param">
          <label>${{esc(p.name)}}${{p.required?'<span class="req">*</span>':''}} <small>${{esc(p.description||'')}}</small></label>
          <input data-name="${{esc(p.name)}}" data-in="${{esc(p.in)}}" value="${{esc(p.schema && p.schema.default || '')}}">
        </div>`).join('');
      html += `
        <section class="op${{openCls}}" id="${{id}}" data-base="${{esc(base)}}" data-path="${{esc(item.path)}}" data-method="${{esc(item.method)}}">
          <div class="op-head" onclick="this.parentElement.classList.toggle('open')">
            <span class="method">${{esc(item.method)}}</span>
            <span class="path">${{esc(base + item.path)}}</span>
            <span class="sum">${{esc(item.op.summary)}}</span>
          </div>
          <div class="op-body">
            <p class="desc">${{esc(item.op.description)}}</p>
            ${{paramsHtml ? '<div class="params">' + paramsHtml + '</div>' : ''}}
            <button class="btn" onclick="execOp('${{id}}')">Try it out</button>
            <div class="res-meta" id="${{id}}-meta"></div>
            <pre class="out" id="${{id}}-out" style="display:none"></pre>
          </div>
        </section>`;
    }}
  }}
  root.innerHTML = html || '<p>No routes found.</p>';
}}

async function execOp(id) {{
  const el = document.getElementById(id);
  const meta = document.getElementById(id + '-meta');
  const out = document.getElementById(id + '-out');
  let path = el.dataset.base + el.dataset.path;
  const qs = new URLSearchParams();
  for (const inp of el.querySelectorAll('input[data-name]')) {{
    const val = inp.value.trim();
    if (!val) continue;
    if (inp.dataset.in === 'path') path = path.replace('{' + inp.dataset.name + '}', encodeURIComponent(val));
    else qs.set(inp.dataset.name, val);
  }}
  const fullUrl = qs.toString() ? path + '?' + qs.toString() : path;
  meta.textContent = 'Requesting ' + fullUrl + '...';
  out.style.display = 'block';
  out.textContent = '';
  const t0 = performance.now();
  try {{
    const resp = await fetch(fullUrl, {{method: el.dataset.method.toUpperCase(), credentials:'same-origin'}});
    const ms = Math.round(performance.now() - t0);
    const text = await resp.text();
    const cls = resp.ok ? 'badge-ok' : 'badge-err';
    meta.innerHTML = `<span class="${{cls}}">HTTP ${{resp.status}}</span><span>${{ms}} ms</span><code>${{esc(fullUrl)}}</code>`;
    try {{ out.textContent = JSON.stringify(JSON.parse(text), null, 2); }}
    catch (_) {{ out.textContent = text; }}
  }} catch (e) {{
    meta.innerHTML = '<span class="badge-err">Error</span> ' + esc(e.message);
  }}
}}

document.getElementById('reload-btn').onclick = () => loadSpec(clsInput.value.trim());
loadSpec('Giftline.REST');
</script>
</body>
</html>"""
}

}
