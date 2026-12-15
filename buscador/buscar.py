#!/usr/bin/env python3
"""Búsqueda de apartamentos en venta - norte de Bogotá.
Uso: python3 buscar.py <carpeta_salida> [ids_metrocuadrado_extra.json]
Fuentes: Fincaraíz, Metrocuadrado, Ciencuadras (HTML público de cada portal).
Criterios: área > 110 m2, precio <= 1.050 M COP, barrios objetivo (o dentro del rango calle 116-147 al oriente de la Autopista).
Genera: <salida>/listings.json (histórico, con primera_vez) y <salida>/whatsapp.txt
"""
import json, os, re, subprocess, sys, time, unicodedata, datetime
from concurrent.futures import ThreadPoolExecutor

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
PRECIO_MAX = 1_050_000_000
AREA_MIN = 110
MIN_HAB = 3  # al menos 3 alcobas
BARRIOS_Q = ["bella-suiza", "recodo-del-country", "la-carolina", "la-calleja", "lisboa"]
MC_EXTRA = ["bella-suiza-alta", "altos-de-bella-suiza", "calleja-baja"]
OBJ = {"bella suiza": "Bella Suiza", "altos de bella suiza": "Bella Suiza", "bella suiza alta": "Bella Suiza",
       "recodo del country": "Recodo del Country", "la carolina": "La Carolina", "carolina": "La Carolina",
       "la calleja": "La Calleja", "calleja baja": "La Calleja", "calleja alta": "La Calleja", "la calleja alta": "La Calleja",
       "lisboa": "Lisboa", "lisboa usaquen": "Lisboa"}
# Caja aproximada: calle 116 (lat 4.6975) a calle 147 (lat 4.7305), oriente de la Autopista Norte (lon > -74.0565)
BOX = (4.6975, 4.7305, -74.0565, -74.015)
# Barrios al occidente de la Autopista o fuera del rango, aunque las coordenadas del aviso caigan en la caja
EXCLUIR = {"prado veraniego", "toberin", "alcala", "la liberia", "bogota", "nueva autopista", "san jose de bavaria", "", "suba"}
HOY = datetime.date.today().isoformat()


def get(url, tries=2):
    for _ in range(tries):
        r = subprocess.run(["curl", "-s", "-A", UA, "-H", "Accept-Language: es-CO,es", "--max-time", "30", url],
                           capture_output=True, text=True)
        if r.stdout:
            return r.stdout
        time.sleep(1)
    return ""


def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def barrio_obj(name):
    n = norm(name)
    n = re.sub(r"\b(zona urbana|usaquen|norte|country|cedritos)\b", "", n).strip() or norm(name)
    for k, v in OBJ.items():
        if n == k or n.startswith(k):
            return v
    for k, v in OBJ.items():
        if k in norm(name):
            return v
    return None


def en_caja(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return False
    return BOX[0] <= lat <= BOX[1] and BOX[2] <= lon <= BOX[3]


def num(x):
    """Precio u otro entero con puntos de miles: '1.050.000.000' -> 1050000000."""
    try:
        return float(str(x).replace(".", "").replace(",", ".")) if isinstance(x, str) else float(x)
    except (TypeError, ValueError):
        return None


def area_num(x):
    """Área con decimales: '131.14', '154,5', 131.14."""
    try:
        return float(str(x).replace(",", ".")) if isinstance(x, str) else float(x)
    except (TypeError, ValueError):
        return None

# ---------------- Fincaraíz ----------------

def fincaraiz():
    out = {}
    for b in BARRIOS_Q:
        page = 1
        while page <= 30:
            url = f"https://www.fincaraiz.com.co/venta/apartamentos/{b}/zona-norte/bogota/hasta-{PRECIO_MAX}/pesos" + (f"/pagina{page}" if page > 1 else "")
            m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', get(url), re.S)
            if not m:
                break
            sf = json.loads(m.group(1)).get("props", {}).get("pageProps", {}).get("fetchResult", {}).get("searchFast") or {}
            for d in sf.get("data") or []:
                out[d["id"]] = d
            if not (sf.get("paginatorInfo") or {}).get("hasMorePages"):
                break
            page += 1
            time.sleep(0.4)
    res = []
    for d in out.values():
        loc = (d.get("locations") or {}).get("location_main") or {}
        owner = d.get("owner") or {}
        ce = (d.get("commonExpenses") or {}).get("amount")
        res.append(dict(
            fuente="Fincaraíz", id=f"FR-{d['id']}", url="https://www.fincaraiz.com.co" + d.get("link", ""),
            titulo=d.get("title"), barrio_portal=loc.get("name"), precio=(d.get("price") or {}).get("amount"),
            area=d.get("m2Built") or d.get("m2") or d.get("m2apto"), hab=d.get("bedrooms") or d.get("rooms"),
            banos=d.get("bathrooms"), park=d.get("garage"), admin=ce, piso=d.get("floor"),
            antiguedad=next((t.get("value") for t in d.get("technicalSheet") or [] if t.get("field") == "constructionYear"), None),
            amen_txt=" | ".join((f or {}).get("name", "") for f in d.get("facilities") or []) + " | " + (d.get("description") or ""),
            estrato=d.get("stratum"), lat=d.get("latitude"), lon=d.get("longitude"), direccion=d.get("address") if d.get("showAddress") else None,
            anunciante=owner.get("name"), tipo_anunciante=owner.get("type"), telefono=None, whatsapp=None,
            img=d.get("img"), publicado=(d.get("created_at") or "")[:10], descripcion=(d.get("description") or "")[:600]))
    return res

# ---------------- Metrocuadrado ----------------

def mc_list_ids(slug):
    t = get(f"https://www.metrocuadrado.com/apartamento/venta/bogota/{slug}/")
    i = t.find("initialResults")
    if i < 0:
        return {}
    seg = t[i:t.find("recommended", i)].replace('\\"', '"')
    ids = {}
    for m in re.finditer(r'"midinmueble":"([^"]+)".*?"mvalorventa":(\d+|null)', seg):
        ids[m.group(1)] = int(m.group(2)) if m.group(2) != "null" else 0
    return ids


def mc_detail(mid):
    t = get(f"https://www.metrocuadrado.com/inmueble/x/{mid}")
    if not t:
        return None
    body = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))
    g = lambda rx, s=txt: (re.search(rx, s) or [None, None])[1]
    raw = t.replace('\\"', '"')
    img = g(r'property="og:image" content="([^"]+)"', t)
    hab = g(r"(\d+)-habitaciones", t)
    return dict(
        fuente="Metrocuadrado", id=f"MC-{mid}", url="https://www.metrocuadrado.com" + (g(r'"urlDetail":"(/inmueble/[^"]+)"', raw) or f"/inmueble/x/{mid}"),
        titulo=g(r"<title>(.*?)</title>", t), barrio_portal=g(r"Barrio común: (.*?) Código"),
        precio=num(g(r"\$ ?([\d\.]{9,})")), area=area_num(g(r"Área Privada ([\d\.,]+) ?m²")) or area_num(g(r"Área Construida ([\d\.,]+) ?m²")),
        area_construida=area_num(g(r"Área Construida ([\d\.,]+) ?m²")), hab=num(g(r'"rooms":"?(\d+)', raw)) or num(hab),
        banos=num(g(r'"bathrooms":"?(\d+)', raw)) or num(g(r"(\d+)-banos", t)), park=num(g(r'"garages":"?(\d+)', raw)) or num(g(r"(\d+)-garajes", t)),
        admin=num(g(r"Administración: \$ ?([\d\.]+)")) or num(g(r'"adminPrice":(\d+)', raw)), piso=g(r'"Número de piso (\d+)"', raw),
        amen_txt=" | ".join(re.findall(r'"items":\[([^\]]*)\]', raw)) + " | " + (g(r'"comment":"(.*?)","detail"', raw) or "") + " | " + (g(r"Acerca de este inmueble (.*?) (?:Ver mas|Antigüedad)") or ""), antiguedad=g(r"Antigüedad: (.*?) Barrio"),
        estrato=g(r"Estrato (\d)"), lat=g(r'"coordinates":\{"lon":-?[\d\.]+,"lat":(-?[\d\.]+)', raw), lon=g(r'"coordinates":\{"lon":(-?[\d\.]+)', raw), direccion=None,
        anunciante=g(r'"companyName":"([^"]+)"', raw), tipo_anunciante=None, telefono=g(r'"contactPhone":"(\d{7,})"', raw),
        whatsapp=g(r'"whatsapp":"(\d{7,})"', raw), img=img, publicado=None,
        descripcion=(g(r"Acerca de este inmueble (.*?) (?:Ver mas|Antigüedad)") or "")[:600])


def metrocuadrado(extra_ids):
    ids = {}
    for s in BARRIOS_Q + MC_EXTRA:
        ids.update(mc_list_ids(s))
    for i in extra_ids:
        ids.setdefault(i, 0)
    todo = [i for i, p in ids.items() if p == 0 or p <= PRECIO_MAX]
    with ThreadPoolExecutor(6) as ex:
        res = [r for r in ex.map(mc_detail, todo) if r]
    return res

# ---------------- Ciencuadras ----------------

def cc_state(t):
    m = re.search(r'<script id="result-state"[^>]*>(.*?)</script>', t, re.S)
    if not m:
        return None
    s = m.group(1).replace("&q;", '"').replace("&a;", "&").replace("&s;", "'").replace("&l;", "<").replace("&g;", ">")
    return json.loads(s)


def ciencuadras():
    out = {}
    for b in BARRIOS_Q:
        page = 1
        while page <= 20:
            path = f"/venta/bogota/apartamento/{b}"
            j = cc_state(get("https://www.ciencuadras.com" + path + (f"?page={page}" if page > 1 else "")))
            if not j:
                break
            r = next((v for k, v in j.items() if k.startswith("results-")), {}) or {}
            data = r.get("data") or {}
            for d in (data.get("results") or []) + (data.get("highlights") or []):
                out[d["id"]] = d
            if page >= (data.get("totalPages") or 1):
                break
            page += 1
    res = []
    for d in out.values():
        if d.get("offerType") != "Venta":
            continue
        co = d.get("coordinates") or {}
        res.append(dict(
            fuente="Ciencuadras", id=f"CC-{d['id']}", url="https://www.ciencuadras.com" + d.get("url", ""),
            titulo=None, barrio_portal=d.get("neighborhoodUser") or d.get("neighborhood"), precio=d.get("salePrice"),
            area=d.get("privateArea") or d.get("area"), hab=d.get("rooms"), banos=d.get("baths"), park=d.get("garages"),
            admin=d.get("adminValue"), piso=None, antiguedad=d.get("antiquity"), estrato=d.get("stratum"),
            lat=co.get("lat") or co.get("latitude"), lon=co.get("lng") or co.get("lon") or co.get("longitude"),
            direccion=d.get("address"), anunciante=d.get("userName"), tipo_anunciante=d.get("userType"),
            telefono=d.get("contactPhone"), whatsapp=d.get("contactWhatsapp"), img=d.get("image"),
            publicado=(d.get("createdAt") or "")[:10], descripcion=""))
    return res

# ---------------- Engel & Völkers (sitio propio, 35 avisos más recientes de Usaquén) ----------------

def engel():
    t = get("https://www.engelvoelkers.com/co/en/properties/res/sale/apartment/bogota/bogota/usaquen")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
    if not m:
        return []
    qs = json.loads(m.group(1))["props"]["pageProps"].get("dehydratedState", {}).get("queries", [])
    res = []
    for q in qs:
        for it in ((q.get("state") or {}).get("data") or {}).get("listings") or []:
            l = it.get("listing") or {}
            if l.get("propertyMarketingType") != "sale":
                continue
            title = (l.get("profile") or {}).get("title") or ""
            comps = [a.get("text") for a in l.get("addressComponents") or []]
            tb = re.search(r"venta en (?:el |la )?(.+)$", title, re.I)
            barrio = (("la " if re.search(r"venta en la calleja", title, re.I) else "") + tb.group(1)) if tb else (comps[-1] if comps else "")
            ar = l.get("area") or {}
            res.append(dict(
                fuente="Engel & Völkers", id=f"EV-{l.get('displayId')}", url=f"https://www.engelvoelkers.com/co/es/exposes/{l.get('id')}",
                titulo=title, barrio_portal=barrio if barrio_obj(barrio) else (comps[-1] if comps else barrio),
                precio=((l.get("basePrice") or {}).get("salesPrice") or {}).get("min"),
                area=((ar.get("livingSurface") or ar.get("totalSurface") or {}).get("min")),
                hab=(l.get("bedrooms") or {}).get("min"), banos=(l.get("bathrooms") or {}).get("min"), park=None, admin=None,
                piso=None, antiguedad=None, estrato=None, lat=None, lon=None, direccion=", ".join(c for c in comps[3:] if c),
                anunciante="Engel & Völkers " + (l.get("shopName") or ""), tipo_anunciante="inmobiliaria", telefono=None, whatsapp=None,
                img=None, publicado=None, descripcion=""))
    return res

# ---------------- Duplicados ----------------

def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _dist_m(a, b):
    try:
        la1, lo1, la2, lo2 = float(a["lat"]), float(a["lon"]), float(b["lat"]), float(b["lon"])
    except (TypeError, ValueError, KeyError):
        return None
    import math
    return math.hypot((la1 - la2) * 111_000, (lo1 - lo2) * 111_000 * math.cos(math.radians(la1)))


def _anunciante(x):
    n = norm(x.get("anunciante"))
    n = re.sub(r"\b(sas|s a s|ltda|inmobiliaria|inmobiliarios|bienes raices|real estate|y cia|& cia|cia|sa)\b|[^a-z0-9 ]", " ", n)
    return " ".join(n.split())


_HASH = {}


def foto_hash(url):
    """Huella de la foto principal (dHash 8x8). None si no se puede descargar o no hay Pillow."""
    if not url or not url.startswith("https://"):
        return None
    if url in _HASH:
        return _HASH[url]
    h = None
    try:
        from PIL import Image
        import io
        r = subprocess.run(["curl", "-s", "-L", "-A", UA, "--max-time", "20", url], capture_output=True)
        im = Image.open(io.BytesIO(r.stdout)).convert("L").resize((9, 8))
        px = list(im.getdata())
        h = sum(1 << i for i in range(64) if px[(i // 8) * 9 + i % 8] > px[(i // 8) * 9 + i % 8 + 1])
    except Exception:
        h = None
    _HASH[url] = h
    return h


def mismo_inmueble(y, x):
    if not y.get("precio_m2") or not x.get("precio_m2"):
        return False, None
    if y["barrio"] != x["barrio"]:
        return False, None
    if abs(y["area"] - x["area"]) > 1.0 or abs(y["precio"] - x["precio"]) > 0.02 * y["precio"]:
        return False, None
    for k in ("hab", "banos", "park"):
        a, b = _int(y.get(k)), _int(x.get(k))
        if a is not None and b is not None and a != b:
            return False, None
    d = _dist_m(y, x)
    if d is not None and d > 300:
        return False, None
    hy, hx = foto_hash(y.get("img")), foto_hash(x.get("img"))
    if hy is not None and hx is not None:
        dif = bin(hy ^ hx).count("1")
        if dif > 16:
            return False, None
        if dif <= 8:
            return True, "misma foto"
    ay, ax = _anunciante(y), _anunciante(x)
    if ay and ax and (ay == ax or ay in ax or ax in ay):
        return True, "mismo anunciante"
    if abs(y["area"] - x["area"]) < 0.05 and y["precio"] == x["precio"]:
        return True, "mismos datos exactos"
    return True, "datos casi iguales"

# ---------------- Unión ----------------

AMENIDADES = {
    "ascensor": r"ascensor",
    "club_house": r"club ?house|casa ?club|club social",
    "conjunto": r"conjunto cerrado|en conjunto|unidad cerrada",
    "piscina": r"piscina",
}


def rango_antiguedad(a):
    a = norm(a)
    if not a:
        return "Sin dato"
    if "remodel" in a:
        return "Remodelado"
    if re.search(r"menor a 1|1 a 8|entre 0 y 5|entre 5 y 10", a):
        return "Menos de 10 años"
    if re.search(r"9 a 15|entre 10 y 20", a):
        return "10 a 20 años"
    if re.search(r"16 a 30|mas de 20", a):
        return "Más de 15-20 años"
    if "mas de 30" in a:
        return "Más de 30 años"
    return "Sin dato"


def amenidades(x):
    t = norm((x.get("amen_txt") or "") + " " + (x.get("descripcion") or "") + " " + (x.get("titulo") or ""))
    for k, rx in AMENIDADES.items():
        x[k] = True if re.search(rx, t) else None


def main():
    outdir = sys.argv[1]
    extra = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else []
    os.makedirs(outdir, exist_ok=True)
    # Re-verifica todos los avisos de Metrocuadrado ya vistos (la portada de cada barrio solo muestra 50)
    pp = os.path.join(outdir, "listings.json")
    if os.path.exists(pp):
        for q in json.load(open(pp)).get("inmuebles", []):
            extra += [i[3:] for i in q.get("ids", []) if i.startswith("MC-")]
    extra = list(dict.fromkeys(extra))
    fuentes = {}
    for name, fn in [("Fincaraíz", fincaraiz), ("Metrocuadrado", lambda: metrocuadrado(extra)), ("Ciencuadras", ciencuadras), ("Engel & Völkers", engel), ("Instagram", lambda: instagram(outdir))]:
        try:
            fuentes[name] = fn()
        except Exception as e:  # una fuente caída no detiene las demás
            print("ERROR", name, e, file=sys.stderr)
            fuentes[name] = []
        print(name, len(fuentes[name]), file=sys.stderr)
    todos = [x for v in fuentes.values() for x in v]
    sel = []
    for x in todos:
        x["precio"] = num(x.get("precio"))
        x["area"] = area_num(x.get("area"))
        if x.get("anunciante"):
            x["anunciante"] = x["anunciante"].replace("\\u0026", "&").strip()
        if x["fuente"] == "Instagram":
            # En Instagram muchas veces no ponen precio o área: se aceptan si lo que sí dicen cumple
            x["incompleto"] = not (x["precio"] and x["area"] and x.get("hab"))
            if (x["precio"] and not 200_000_000 <= x["precio"] <= PRECIO_MAX) or (x["area"] and x["area"] <= AREA_MIN) or (_int(x.get("hab")) is not None and _int(x.get("hab")) < MIN_HAB):
                continue
            x["precio"] = x["precio"] or 0
            x["area"] = x["area"] or 0
            x["hab"] = x.get("hab") or 3
        elif not x["precio"] or not x["area"] or x["area"] <= AREA_MIN or x["precio"] < 200_000_000 or x["precio"] > PRECIO_MAX:
            continue
        try:
            if int(float(x.get("hab"))) < MIN_HAB:
                continue
        except (TypeError, ValueError):
            continue
        b = barrio_obj(x.get("barrio_portal"))
        if not b and en_caja(x.get("lat"), x.get("lon")) and norm(x.get("barrio_portal")) not in EXCLUIR:
            b = "Vecino (" + (x.get("barrio_portal") or "?").title() + ")"
        if not b:
            continue
        x["barrio"] = b
        amenidades(x)
        x.pop("amen_txt", None)
        if x.get("antiguedad") is not None and re.fullmatch(r"\d{1,2}", str(x["antiguedad"])):
            x["antiguedad"] = None  # Fincaraíz usa códigos internos
        if num(x.get("admin")) is not None and num(x.get("admin")) < 50_000:
            x["admin"] = None
        x["precio_m2"] = round(x["precio"] / x["area"]) if x["precio"] and x["area"] else 0
        sel.append(x)

    # Duplicados: el mismo apartamento publicado en varios portales o por varias inmobiliarias.
    # Regla estricta: mismo barrio, mismas alcobas, baños y parqueaderos (si ambos los dicen), área casi idéntica (±1 m²),
    # precio ±2 %, y a menos de 300 m si ambos avisos traen ubicación. Si los dos avisos tienen foto y las fotos
    # principales son claramente distintas, NO se agrupan. Cada grupo queda con su nivel de certeza y el motivo.
    sel.sort(key=lambda x: (x["fuente"] != "Fincaraíz", x["precio_m2"]))
    grupos = []
    for x in sel:
        for g in grupos:
            y = g[0]
            ok, motivo = mismo_inmueble(y, x)
            if ok:
                x["_motivo"] = motivo
                g.append(x)
                break
        else:
            grupos.append([x])

    prev_path = os.path.join(outdir, "listings.json")
    prev = {}
    if os.path.exists(prev_path):
        for p in json.load(open(prev_path)).get("inmuebles", []):
            for i in p.get("ids", []):
                prev[i] = p
    inm = []
    for g in grupos:
        p = dict(g[0])
        p["ids"] = [y["id"] for y in g]
        p["avisos"] = [dict(fuente=y["fuente"], url=y["url"], anunciante=y.get("anunciante"), whatsapp=y.get("whatsapp"),
                            telefono=y.get("telefono"), precio=y["precio"], area=y["area"], motivo=y.get("_motivo")) for y in g]
        motivos = [y.get("_motivo") for y in g[1:]]
        p["certeza_duplicado"] = None if len(g) == 1 else ("segura" if all(m in ("misma foto", "mismo anunciante") for m in motivos) else "probable")
        for k in AMENIDADES:
            p[k] = True if any(y.get(k) for y in g) else None
        for k in ("admin", "piso", "antiguedad", "estrato", "hab", "banos", "park", "img", "whatsapp", "telefono", "direccion"):
            if not p.get(k):
                p[k] = next((y.get(k) for y in g if y.get(k)), None)
        old = next((prev[i] for i in p["ids"] if i in prev), None)
        p["primera_vez"] = old["primera_vez"] if old else HOY
        p["key"] = old["key"] if old else p["ids"][0]
        p["_nuevo"] = old is None and bool(prev)  # en la primera corrida nada cuenta como "nuevo"
        if old and old.get("precio") and p["precio"] < old["precio"]:
            p["bajo_precio_desde"] = old["precio"]
        p["vigente"] = True
        p["rango_antiguedad"] = rango_antiguedad(p.get("antiguedad"))
        p["publicado"] = max((y.get("publicado") or "" for y in g), default="") or None
        inm.append(p)
    # Conserva los que ya no aparecen (marcados como no vigentes) para no perder el historial
    vivos = {i for p in inm for i in p["ids"]}
    for i, p in prev.items():
        if p["key"] not in {q["key"] for q in inm} and not (set(p["ids"]) & vivos):
            # Engel & Völkers solo se revisa en sus 35 avisos más recientes: no se da por retirado
            p = dict(p, vigente=all(i.startswith("EV-") for i in p["ids"]) and p.get("vigente", True))
            if p["key"] not in {q["key"] for q in inm}:
                inm.append(p)
    inm.sort(key=lambda x: (not x.get("vigente", True), x["precio_m2"] or 10**9))
    nuevos = [p for p in inm if p.pop("_nuevo", False) and p.get("vigente")]
    json.dump(dict(actualizado=datetime.datetime.now().isoformat(timespec="minutes"), criterios=dict(precio_max=PRECIO_MAX, area_min=AREA_MIN),
                   inmuebles=inm), open(prev_path, "w"), ensure_ascii=False, indent=1)
    escribir_salidas(outdir, inm, nuevos)
    print(f"total={len(inm)} vigentes={sum(1 for p in inm if p.get('vigente'))} nuevos_hoy={len(nuevos)} duplicados={sum(1 for p in inm if len(p['ids'])>1)}", file=sys.stderr)


def millones(v):
    return f"${v/1e6:,.0f} M".replace(",", ".") if v else "s/d"


def bloque_wa(p, i=None):
    ent = lambda v: str(int(float(v))) if v not in (None, "") else "?"
    l = [f"{'*'+str(i)+'.* ' if i else ''}🏢 *{p['barrio']}* · {millones(p['precio'])}",
         (f"📐 {p['area']:g} m² · " + f"{p['precio_m2']/1e6:.2f}".replace(".", ",") + " M/m²") if p["precio_m2"] else "📐 Área o precio sin dato (aviso de Instagram)",
         f"🛏 {ent(p.get('hab'))} hab · 🚿 {ent(p.get('banos'))} baños · 🚗 {ent(p.get('park'))} parq."]
    extra = []
    if p.get("admin"):
        extra.append(f"Admin ${num(p['admin']):,.0f}".replace(",", "."))
    if p.get("antiguedad"):
        extra.append(str(p["antiguedad"]))
    if p.get("estrato"):
        extra.append(f"Estrato {p['estrato']}")
    if p.get("piso"):
        extra.append(f"Piso {p['piso']}")
    extra.append("Ascensor ✅" if p.get("ascensor") else "Ascensor sin confirmar")
    for k, n in (("conjunto", "Conjunto cerrado"), ("club_house", "Club house"), ("piscina", "Piscina")):
        if p.get(k):
            extra.append(n + " ✅")
    if extra:
        l.append("ℹ️ " + " · ".join(extra))
    if p.get("bajo_precio_desde"):
        l.append(f"⬇️ Bajó de {millones(p['bajo_precio_desde'])}")
    for a in p["avisos"][:3]:
        tel = a.get("whatsapp") or a.get("telefono")
        l.append(f"🔗 {a['fuente']}: {a['url']}")
        if a.get("anunciante") or tel:
            l.append(f"   📞 {a.get('anunciante') or ''}{' · ' + tel if tel else ''}")
    if len(p["avisos"]) > 1:
        l.append(f"♻️ Mismo inmueble publicado {len(p['avisos'])} veces")
    return "\n".join(l)


def instagram(outdir):
    path = os.path.join(outdir, "instagram.json")
    return json.load(open(path)) if os.path.exists(path) else []


def escribir_salidas(outdir, inm, nuevos):
    vig = [p for p in inm if p.get("vigente")]
    campos = ["key", "ids", "barrio", "barrio_portal", "precio", "area", "precio_m2", "hab", "banos", "park", "admin", "antiguedad",
              "estrato", "piso", "incompleto", "certeza_duplicado", "rango_antiguedad", "publicado", "ascensor", "club_house", "conjunto", "piscina", "direccion", "anunciante", "avisos", "primera_vez", "bajo_precio_desde", "vigente", "descripcion", "fuente", "titulo"]
    data = [{k: p.get(k) for k in campos} for p in inm]
    json.dump(dict(actualizado=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), total=len(vig), nuevos=len(nuevos), inmuebles=data),
              open(os.path.join(outdir, "data.json"), "w"), ensure_ascii=False)
    top = [p for p in vig if not p["barrio"].startswith("Vecino") and p.get("ascensor") and p["precio_m2"]][:15]
    txt = [f"🏠 *Apartamentos en venta norte de Bogotá* ({HOY})", f"Barrios objetivo · 3+ alcobas · >110 m² · con ascensor · hasta $1.050 M", "",
           "*Las 15 de mejor precio por m²:*", ""]
    for i, p in enumerate(top, 1):
        txt += [bloque_wa(p, i), ""]
    open(os.path.join(outdir, "whatsapp.txt"), "w").write("\n".join(txt))
    if nuevos:
        nuevos = sorted(nuevos, key=lambda p: (not p.get("ascensor"), p["precio_m2"]))
        nt = [f"🆕 *{len(nuevos)} apartamentos nuevos* ({HOY})", ""] + [bloque_wa(p, i) + "\n" for i, p in enumerate(nuevos, 1)]
        open(os.path.join(outdir, f"nuevos_{HOY}.txt"), "w").write("\n".join(nt))


if __name__ == "__main__":
    main()
