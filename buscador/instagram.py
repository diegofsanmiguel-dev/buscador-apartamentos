#!/usr/bin/env python3
"""Instagram por hashtags y por cuentas (API oficial de Meta: IG Hashtag Search y Business Discovery).

Cuentas a seguir: data/ig_cuentas.txt, un usuario por línea.

Necesita dos secretos del repositorio (Settings → Secrets and variables → Actions):
  IG_USER_ID  id de tu cuenta profesional de Instagram (número)
  IG_TOKEN    token de acceso de la página de Facebook conectada a esa cuenta

Uso: python3 buscador/instagram.py data
Acumula en data/instagram.json las publicaciones de los últimos 60 días que hablan de venta en los barrios objetivo.
Límites de Meta: máximo 30 hashtags distintos por semana; recent_media solo trae las últimas 24 horas,
por eso este script debe correr todos los días.
"""
import datetime, json, os, re, sys, unicodedata, urllib.parse, urllib.request

API = "https://graph.facebook.com/v21.0"
HASHTAGS = [  # máximo 30 por semana en total
    "ventaapartamentobogota", "apartamentosenventabogota", "apartamentoenventa", "apartamentosbogota",
    "inmueblesbogota", "bienesraicesbogota", "inmobiliariabogota", "usaquen", "bellasuiza",
    "lacalleja", "recododelcountry", "apartamentousaquen", "ventaapartamentos", "fincaraizbogota",
    "apartamentosenventa",
]
BARRIOS = {"bella suiza": "Bella Suiza", "recodo del country": "Recodo del Country", "la carolina": "La Carolina",
           "carolina": "La Carolina", "la calleja": "La Calleja", "calleja": "La Calleja", "lisboa": "Lisboa"}


def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn"))


def api(path, **params):
    params["access_token"] = os.environ["IG_TOKEN"]
    with urllib.request.urlopen(f"{API}/{path}?{urllib.parse.urlencode(params)}", timeout=30) as r:
        return json.load(r)


def precio(t):
    m = re.search(r"\$\s?([\d\.]{9,13})", t)
    if m:
        return int(m.group(1).replace(".", ""))
    m = re.search(r"(\d{3,4}(?:[\.,]\d+)?)\s?(?:millones|mill|m(?:\b|illones)|mm)\b", t)
    if m:
        return int(float(m.group(1).replace(",", ".")) * 1_000_000)
    return None


def area(t):
    m = re.search(r"(\d{2,3}(?:[\.,]\d+)?)\s?(?:m2|m²|mts2|mts|metros)", t)
    return float(m.group(1).replace(",", ".")) if m else None


def alcobas(t):
    m = re.search(r"(\d)\s?(?:habitaciones|habitacion|alcobas|alcoba|hab\b)", t)
    return int(m.group(1)) if m else None


def analizar(media):
    cap = media.get("caption") or ""
    t = norm(cap)
    if not re.search(r"venta|vendo|se vende|en venta", t) or re.search(r"arriendo|alquiler|se arrienda", t) and "venta" not in t:
        return None
    barrio = next((v for k, v in BARRIOS.items() if k in t or k.replace(" ", "") in t), None)
    if not barrio:
        return None
    return dict(
        fuente="Instagram", id=f"IG-{media['id']}", url=media.get("permalink"), titulo=cap[:120], barrio_portal=barrio,
        precio=precio(t), area=area(t), hab=alcobas(t), banos=None, park=None, admin=None, piso=None, antiguedad=None,
        estrato=None, lat=None, lon=None, direccion=None, anunciante=media.get("username") and "@" + media["username"],
        tipo_anunciante=None, telefono=None, whatsapp=(re.search(r"(3\d{2}\s?\d{3}\s?\d{4})", cap) or [None, None])[1],
        img=media.get("media_url") if media.get("media_type") == "IMAGE" else None,
        publicado=(media.get("timestamp") or "")[:10], descripcion=cap[:600], amen_txt=cap)


def cuentas(out):
    """Usuarios de Instagram a seguir, uno por línea en data/ig_cuentas.txt (con o sin @; # = comentario)."""
    path = os.path.join(out, "ig_cuentas.txt")
    if not os.path.exists(path):
        return []
    return [l.split("#")[0].strip().lstrip("@") for l in open(path) if l.split("#")[0].strip()]


def main():
    out = sys.argv[1]
    path = os.path.join(out, "instagram.json")
    prev = json.load(open(path)) if os.path.exists(path) else []
    if not os.environ.get("IG_TOKEN") or not os.environ.get("IG_USER_ID"):
        print("Instagram: faltan IG_TOKEN / IG_USER_ID, se omite", file=sys.stderr)
        return
    uid = os.environ["IG_USER_ID"]
    nuevos = {}
    for tag in HASHTAGS:
        try:
            hid = api("ig_hashtag_search", user_id=uid, q=tag)["data"][0]["id"]
            for edge in ("recent_media", "top_media"):
                r = api(f"{hid}/{edge}", user_id=uid, limit=50, fields="id,caption,permalink,timestamp,media_type,media_url")
                for m in r.get("data", []):
                    x = analizar(m)
                    if x:
                        nuevos[x["id"]] = x
        except Exception as e:
            print("Instagram", tag, "error:", e, file=sys.stderr)
    # Cuentas profesionales (inmobiliarias, agentes) que publican sin hashtags: Business Discovery
    for cuenta in cuentas(out):
        try:
            campos = f"business_discovery.username({cuenta}){{username,media.limit(30){{id,caption,permalink,timestamp,media_type,media_url}}}}"
            bd = api(uid, fields=campos)["business_discovery"]
            for m in bd.get("media", {}).get("data", []):
                m.setdefault("username", bd.get("username"))
                x = analizar(m)
                if x:
                    nuevos[x["id"]] = x
        except Exception as e:
            print("Instagram cuenta", cuenta, "error:", e, file=sys.stderr)
    corte = (datetime.date.today() - datetime.timedelta(days=60)).isoformat()
    todos = {x["id"]: x for x in prev if (x.get("publicado") or "9999") >= corte}
    todos.update(nuevos)
    json.dump(list(todos.values()), open(path, "w"), ensure_ascii=False, indent=1)
    print(f"Instagram: {len(nuevos)} encontrados hoy, {len(todos)} guardados", file=sys.stderr)


if __name__ == "__main__":
    main()
