import json
import os
import re
import html
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

# Ora italiana
now_utc = datetime.now(timezone.utc)
ora_it = now_utc + timedelta(hours=1)
oggi_str = ora_it.strftime("%d/%m/%Y %H:%M")
cache_bust = ora_it.strftime("%Y%m%d%H%M")

# 1. Prime pagine reali in formato .webp su static.brunorachiele.it/copertine/
COPERTINE_BASE = "https://static.brunorachiele.it/copertine/"
GIORNALI = [
    ("Corriere della Sera", "corriere-della-sera.webp"),
    ("La Repubblica", "la-repubblica.webp"),
    ("La Stampa", "la-stampa.webp"),
    ("Il Sole 24 Ore", "il-sole-24-ore.webp"),
    ("Il Fatto Quotidiano", "il-fatto-quotidiano.webp"),
    ("Il Giornale", "il-giornale.webp"),
    ("Libero Quotidiano", "libero-quotidiano.webp"),
    ("La Verità", "la-verita.webp"),
    ("Il Tempo", "il-tempo.webp"),
    ("Domani", "domani.webp"),
    ("QN Quotidiano Nazionale", "qn-quotidiano-nazionale.webp"),
    ("Il Secolo XIX", "il-secolo-xix.webp"),
    ("Gazzetta del Sud", "gazzetta-del-sud.webp"),
    ("The New York Times", "the-new-york-times.webp"),
    ("The Washington Post", "the-washington-post.webp"),
    ("Financial Times", "financial-times.webp"),
    ("Le Figaro", "le-figaro.webp"),
    ("Le Monde", "le-monde.webp"),
    ("El País", "el-pais.webp"),
    ("El Mundo", "el-mundo.webp"),
    ("ABC", "abc-es.webp"),
]

prime_pagine = [
    {"testata": nome, "url": f"{COPERTINE_BASE}{file}?v={cache_bust}"}
    for nome, file in GIORNALI
]

# 2. Feed RSS notizie del giorno + brunorachiele.it
FEEDS = [
    ("ANSA", "https://www.ansa.it/sito/notizie/topnews/topnews_rss.xml"),
    ("Corriere della Sera", "https://xml2.corriereobjects.it/rss/ultimora.xml"),
    ("La Repubblica", "https://www.repubblica.it/rss/homepage/rss2.0.xml"),
    ("Il Sole 24 Ore", "https://www.ilsole24ore.com/rss/italia.xml"),
    ("La Stampa", "https://www.lastampa.it/rss/copertina.xml"),
    ("Il Fatto Quotidiano", "https://www.ilfattoquotidiano.it/feed/"),
    ("Sky TG24", "https://tg24.sky.it/rss/tg24.xml"),
    ("brunorachiele.it", "https://www.brunorachiele.it/feeds/posts/default?alt=rss"),
]

def clean_text(raw):
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def estrai_immagine(item, raw_desc):
    enclosure = item.find("enclosure")
    if enclosure is not None:
        url = enclosure.attrib.get("url", "")
        if url.startswith("http"):
            return url

    for child in item:
        tag = child.tag.lower()
        if tag.endswith("content") or tag.endswith("thumbnail"):
            url = child.attrib.get("url", "")
            if url.startswith("http") and not url.endswith(".mp4"):
                return url

    testo_ricerca = raw_desc or ""
    for child in item:
        if child.tag.lower().endswith("encoded") and child.text:
            testo_ricerca += " " + child.text

    match = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', testo_ricerca, re.IGNORECASE)
    if match:
        return match.group(1)

    return ""

def rileva_categoria(fonte, titolo, descrizione, item=None):
    # 1. Prova prima a leggere il tag <category> nativo del feed RSS
    if item is not None:
        cat_raw = item.findtext("category")
        if cat_raw:
            cat_clean = clean_text(cat_raw).upper()
            if 3 <= len(cat_clean) <= 18 and cat_clean not in ["HOME", "NEWS", "RSS", "NOTIZIE", "GENERALE"]:
                return cat_clean

    # 2. Fallback su parole chiave estese
    t = f"{titolo} {descrizione}".lower()
    if any(k in t for k in ["meloni", "schlein", "salvini", "governo", "parlamento", "senato", "camera", "decreto", "elezioni", "quirinale", "mattarella", "ministro", "partito", "politica", "voto", "referendum"]):
        return "POLITICA"
    if any(k in t for k in ["borsa", "pil", "inflazione", "banche", "bce", "tassi", "spread", "finanza", "euro", "mercati", "mutui", "fisco", "pensioni", "lavoro", "economia", "tasse", "aziende", "stipendi"]) or fonte == "Il Sole 24 Ore":
        return "ECONOMIA"
    if any(k in t for k in ["serie a", "champions", "juve", "inter", "milan", "napoli", "roma", "lazio", "calcio", "sinner", "tennis", "f1", "ferrari", "motogp", "olimpiadi", "gol", "sport", "campionato", "allenatore"]):
        return "SPORT"
    if any(k in t for k in ["usa", "trump", "biden", "ucraina", "russia", "putin", "gaza", "israele", "iran", "cina", "ue", "europa", "nato", "francia", "germania", "onu", "mondo", "esteri", "guerra", "pace"]):
        return "ESTERI"
    if any(k in t for k in ["ai ", "intelligenza artificiale", "apple", "google", "meta", "microsoft", "iphone", "app ", "cyber", "social", "tech", "tecnologia", "digitale", "smartphone"]):
        return "TECH"
    if any(k in t for k in ["meteo", "pioggia", "neve", "temporali", "allerta", "caldo", "freddo", "vento", "temperature", "maltempo"]):
        return "METEO"
    if any(k in t for k in ["salute", "medicina", "ospedale", "malattia", "vaccino", "virus", "sanità", "ricerca", "scienza", "medici"]):
        return "SALUTE"
    if any(k in t for k in ["cinema", "film", "serie tv", "musica", "sanremo", "libro", "mostra", "teatro", "cultura", "spettacolo", "attore", "cantante"]):
        return "CULTURA"
    if any(k in t for k in ["arrestato", "omicidio", "incidente", "polizia", "carabinieri", "indagine", "tribunale", "morto", "feriti", "incendio", "terremoto", "sequestro", "cronaca", "processo", "denuncia"]):
        return "CRONACA"
    return "NOTIZIE"

notizie = []
titoli_visti = set()

for fonte, url in FEEDS:
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; Diretta24hBot/1.0)"}
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)

        aggiunte_fonte = 0
        for item in root.findall(".//item"):
            if aggiunte_fonte >= 4:
                break

            # Filtro data: salta notizie più vecchie di 24 ore
            pub_date_str = item.findtext("pubDate")
            if pub_date_str:
                try:
                    pub_dt = parsedate_to_datetime(pub_date_str)
                    if pub_dt.tzinfo is None:
                        pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                    if (now_utc - pub_dt) > timedelta(hours=24):
                        continue
                except Exception:
                    pass

            raw_desc = item.findtext("description") or ""
            titolo = clean_text(item.findtext("title"))
            descrizione = clean_text(raw_desc)
            link = clean_text(item.findtext("link"))

            if not titolo or len(titolo) < 12:
                continue

            # Controllo anti-doppioni
            titolo_key = titolo.lower()
            if titolo_key in titoli_visti:
                continue
            titoli_visti.add(titolo_key)

            immagine = estrai_immagine(item, raw_desc)
            categoria = rileva_categoria(fonte, titolo, descrizione, item)

            if len(descrizione) > 420:
                descrizione = descrizione[:417].rsplit(" ", 1)[0] + "..."

            notizie.append({
                "fonte": fonte,
                "categoria": categoria,
                "titolo": titolo,
                "riassunto": descrizione,
                "immagine": immagine,
                "link": link
            })
            aggiunte_fonte += 1
    except Exception as e:
        print(f"Errore feed {fonte}: {e}")

if not notizie:
    notizie.append({
        "fonte": "brunorachiele.it",
        "categoria": "IN DIRETTA",
        "titolo": "Segui tutti gli aggiornamenti in diretta su brunorachiele.it",
        "riassunto": "Rassegna stampa, meteo e notizie del giorno in continuo aggiornamento.",
        "immagine": "",
        "link": "https://www.brunorachiele.it/"
    })

payload = {
    "aggiornato": oggi_str,
    "prime_pagine": prime_pagine,
    "notizie": notizie
}

os.makedirs("data", exist_ok=True)
with open("data/diretta.json", "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, indent=2)

print(f"Salvato data/diretta.json con {len(notizie)} notizie e {len(prime_pagine)} prime pagine.")
