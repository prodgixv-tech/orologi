#!/usr/bin/env python3
"""Cerca su eBay.it, con l'API ufficiale Browse, gli orologi delle marche scelte.

Requisiti: orologi da polso, prezzo da 20 a 50 EUR, oggetto in Italia,
spedizione verso l'Italia max 15 EUR, solo venditori privati.

Uso:
  pip install requests
  export EBAY_CLIENT_ID="..."      # App ID (Client ID) di developer.ebay.com
  export EBAY_CLIENT_SECRET="..."  # Cert ID (Client Secret)
  python cerca_orologi_ebay.py

Stampa i risultati e scrive "annunci.json", che la pagina index.html legge.
"""
import base64
import json
import os
import re
import sys

import requests

CLIENT_ID = os.environ.get("EBAY_CLIENT_ID")
CLIENT_SECRET = os.environ.get("EBAY_CLIENT_SECRET")

BRANDS = ["Casio", "Seiko", "Festina", "Maserati", "Tissot",
          "Swatch", "Sector", "Bulova", "Citizen", "Fossil"]
MIN_PRICE = 20
MAX_PRICE = 50
MAX_SHIP = 15
# True = scarta anche gli annunci senza costo di spedizione indicato (regola "spedizione max 15").
# Se non esce nessun risultato, prova con False.
ESCLUDI_SPEDIZIONE_SCONOSCIUTA = True
# CAP di consegna (facoltativo, es. "00100"): aiuta eBay a calcolare la spedizione. Vuoto = solo Italia.
CAP = ""
ONLY_PRIVATE = True          # metti False se il filtro sui privati dà errore
CATEGORY_WRISTWATCHES = "31387"

# ---- QUALITA' DEGLI ANNUNCI (modifica qui) ----
# 1) Stato dichiarato su eBay: esclude "per ricambi o non funzionante".
#    Se eBay risponde con un errore 400, metti False.
USE_CONDITION_FILTER = True
# 2) Parole che, se compaiono nel titolo, fanno scartare l'annuncio.
EXCLUDE_WORDS = [
    "rotto", "rotta", "guasto", "difettoso", "non funziona", "non funzionante",
    "da riparare", "riparare", "per ricambi", "ricambi", "per pezzi", "pezzi di ricambio",
    "senza batteria", "vetro rotto", "fermo", "bloccato",
    "replica", "copia", "imitazione", "falso", "fake",
    "for parts", "not working", "broken", "faulty", "defective", "spares",
    "solo cinturino", "cinturino di ricambio", "solo cassa", "lotto", "stock",
]
# 2b) Pezzi di ricambio e componenti (movimenti, ingranaggi, parti). Frasi precise:
#     parole come "movimento", "quadrante" o "cal." da sole si trovano anche in orologi interi.
EXCLUDE_PARTS = [
    "bascula", "bascule", "bilanciere", "balance wheel", "balance staff", "rotore", "rotor ",
    "ebauche", "ébauche", "ruota di scappamento", "ponte bilanciere", "molla di carica",
    "solo movimento", "movimento solo", "movimento per", "movement only", "movement for",
    "mouvement", "uhrwerk", "werk ", "ersatzteil", "pièce détachée", "pièces détachées",
    "pezzo di ricambio", "pezzi di ricambio", "ricambio", "componente", "componenti",
    "parts only", "spare part", "spare parts", "spares", "repuesto",
    "solo quadrante", "quadrante per", "dial only", "solo vetro", "vetro di ricambio",
    "set lancette", "lancette di ricambio", "corona di ricambio", "guarnizione", "guarnizioni",
    "bracciale di ricambio", "maglie bracciale", "set viti", "pulsante di ricambio",
    # --- parti interne del movimento ---
    "spirale", "hairspring", "pallet fork", "forcella", "scappamento", "escapement",
    "barilotto", "mainspring", "oscillating weight", "massa oscillante", "mainplate",
    "platina", "ingranaggi", "ingranaggio", "gears", "pinion", "treno di ruote",
    "setting lever", "tirante", "winding stem", "albero di carica", "stelo", "tige ",
    "disco datario", "date wheel", "date disc", "movement holder", "porta movimento",
    # --- parti esterne e accessori sfusi ---
    "solo corona", "crown only", "pusher only", "solo pulsanti",
    "crystal only", "solo cristallo", "cristallo di ricambio", "glass only",
    "solo lunetta", "bezel only", "bezel insert", "inserto lunetta", "solo ghiera",
    "solo fondello", "case back only", "fondello di ricambio",
    "case only", "cassa vuota", "carrure", "middle case",
    "strap only", "band only", "ricambio cinturino", "solo bracciale", "bracelet only",
    "solo fibbia", "fibbia per", "buckle only", "deployante", "deployment clasp",
    "spring bar", "spring bars", "barrette", "barretta", "screws", "o-ring",
    "hands set", "set di lancette", "watch hands", "dial only", "solo dial", "quadranti",
    # --- batterie e utensili ---
    "solo batteria", "batteria per", "batterie per", "pile per", "watch battery",
    "watch batteries", "sr626", "lr44", "cr2032",
    "kit riparazione", "repair kit", "watch tool", "attrezzi per orologi", "attrezzo per",
    "apri fondello", "case opener", "estrattore", "pinzette", "tweezers", "service kit",
    # --- orologi venduti come donatori o da recuperare ---
    "da recupero", "per recupero", "donor", "parts watch", "spares or repair",
    "spares/repair", "for spares", "to repair", "salvage",
    # --- tedesco ---
    "zifferblatt", "zeiger", "uhrenglas", "aufzugswelle", "uhrenteile", "ersatzteile",
]
# 2c) Pubblicità, cataloghi e materiale cartaceo (non sono orologi).
EXCLUDE_ADS = [
    "pubblicità", "pubblicita", "pubblicitario", "advertising", "advertisement", "advert ",
    "werbung", "anzeige", "clipping", "ritaglio", "publicité", "publicidad",
    "poster", "locandina", "brochure", "catalogo", "catalogue", "depliant", "dépliant",
    "prospekt", "prospectus", "affiche", "rivista", "magazine", "cartolina", "flyer",
]
# 2d) Scatole e custodie vuote (con frasi precise, per non togliere "con scatola originale").
EXCLUDE_BOX = [
    "solo scatola", "scatola vuota", "scatola per orologio", "scatola per orologi",
    "scatola porta orologi", "box only", "empty box", "box vuoto", "astuccio", "espositore",
    "porta orologi", "portaorologi", "solo custodia", "solo box",
]
# 3) Parole in più da escludere, a tua scelta. Esempio per togliere i cinturini in pelle:
#    EXCLUDE_EXTRA = ["pelle", "cuoio", "leather"]
EXCLUDE_EXTRA = [
    "pelle", "cuoio", "leather", "vintage",
    # solo accessori o parti (il titolo parla di cinturino/bracciale, non dell'orologio intero)
    "cinturino", "senza cinturino", "bracciale", "senza bracciale", "cint.",
    "pochette", "libretto", "ponte", "ruotismo",
    # orologi da donna e marca non voluta
    "donna", "da donna", "benetton",
    # epoche non volute
    "anni 50", "anni 60", "anni 70", "anni 80", "anni 90",
    "anni '50", "anni '60", "anni '70", "anni '80", "anni '90",
    "anni50", "anni60", "anni70", "anni80", "anni90",
]
# 3b) Esclude gli orologi con un anno nel titolo uguale o precedente a questo valore
#     (es. "Tissot 1996"). Metti None per disattivare. Funziona solo se il venditore
#     scrive l'anno nel titolo.
ESCLUDI_ANNO_FINO_A = 2000
# 4) Feedback minimo del venditore (0 = nessun minimo). Con 5 escludi gli account nuovi.
MIN_FEEDBACK = 0

TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"


def get_token():
    auth = base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()
    r = requests.post(
        TOKEN_URL,
        headers={"Authorization": f"Basic {auth}",
                 "Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "client_credentials",
              "scope": "https://api.ebay.com/oauth/api_scope"},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def search(token, brand):
    flt = [f"price:[{MIN_PRICE}..{MAX_PRICE}]", "priceCurrency:EUR",
           "itemLocationCountry:IT", "deliveryCountry:IT",
           "buyingOptions:{FIXED_PRICE|BEST_OFFER}"]
    if ONLY_PRIVATE:
        flt.append("sellerAccountTypes:{INDIVIDUAL}")
    if USE_CONDITION_FILTER:
        # 1000 nuovo, 1500 nuovo senza etichetta, 2000/2500 ricondizionato, 3000 usato
        # (resta fuori 7000 = per ricambi o non funzionante)
        flt.append("conditionIds:{1000|1500|2000|2500|3000}")
    r = requests.get(
        SEARCH_URL,
        headers={"Authorization": f"Bearer {token}",
                 "X-EBAY-C-MARKETPLACE-ID": "EBAY_IT",
                 # serve a eBay per calcolare la spedizione verso l'Italia
                 "X-EBAY-C-ENDUSERCTX": "contextualLocation=country=IT"
                                        + (f",zip={CAP}" if CAP else "")},
        params={"q": f"{brand} orologio", "category_ids": CATEGORY_WRISTWATCHES,
                "filter": ",".join(flt), "sort": "newlyListed", "limit": 100},
        timeout=30,
    )
    r.raise_for_status()
    return r.json().get("itemSummaries", [])


def scartato(item):
    """True se il titolo contiene parole da evitare o il venditore ha poco feedback."""
    titolo = item.get("title", "").lower()
    if any(p in titolo for p in EXCLUDE_WORDS + EXCLUDE_PARTS + EXCLUDE_ADS + EXCLUDE_BOX + EXCLUDE_EXTRA):
        return True
    if ESCLUDI_ANNO_FINO_A:
        # anni di 4 cifre isolati (non parte di numeri più lunghi), da 1900 in poi
        for anno in re.findall(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)", titolo):
            if int(anno) <= ESCLUDI_ANNO_FINO_A:
                return True
    if MIN_FEEDBACK and (item.get("seller", {}).get("feedbackScore") or 0) < MIN_FEEDBACK:
        return True
    return False


def shipping_cost(item):
    """Costo di spedizione più basso indicato, oppure None se non disponibile."""
    costs = []
    for opt in item.get("shippingOptions", []):
        value = (opt.get("shippingCost") or {}).get("value")
        if value is not None:
            costs.append(float(value))
    return min(costs) if costs else None


def main():
    if not CLIENT_ID or not CLIENT_SECRET:
        sys.exit("Imposta EBAY_CLIENT_ID e EBAY_CLIENT_SECRET.")
    token = get_token()
    seen, rows = set(), []
    for brand in BRANDS:
        for item in search(token, brand):
            if item.get("itemId") in seen or not item.get("itemWebUrl"):
                continue
            if brand.lower() not in item.get("title", "").lower():
                continue
            if scartato(item):
                continue
            # alcuni annunci (aste, varianti) non hanno il campo "price": si saltano
            info = item.get("price") or item.get("currentBidPrice")
            if not info or info.get("currency", "EUR") != "EUR":
                continue
            price = float(info["value"])
            ship = shipping_cost(item)
            if price < MIN_PRICE or price > MAX_PRICE:
                continue
            if ship is None and ESCLUDI_SPEDIZIONE_SCONOSCIUTA:
                continue
            if ship is not None and ship > MAX_SHIP:
                continue
            seen.add(item["itemId"])
            seller = item.get("seller", {})
            rows.append((price, ship, item["title"], item["itemWebUrl"],
                         seller.get("username", "?"),
                         seller.get("feedbackScore", "?")))
    # ordine per prezzo; a parità di prezzo, prima quelli con spedizione più bassa
    # (se la spedizione manca, va in fondo): senza key, None e numeri non si confrontano
    rows.sort(key=lambda r: (r[0], 9999 if r[1] is None else r[1]))
    out = []
    for price, ship, title, url, user, fb in rows:
        ship_txt = "da verificare" if ship is None else f"{ship:.2f} EUR"
        print(f"{price:6.2f} EUR | sped. {ship_txt:>13} | {title[:60]} | "
              f"{user} ({fb}) | {url.split('?')[0]}")
        out.append({"t": title, "price": price, "src": "eBay",
                    "url": url.split("?")[0], "img": "", "ship": ship})
    # annunci già presenti nell'esecuzione precedente: servono per capire quali sono nuovi
    try:
        with open("annunci.json", encoding="utf-8") as f:
            vecchi = {x["url"] for x in json.load(f)}
    except (OSError, ValueError, KeyError):
        vecchi = set()
    nuovi = [x for x in out if x["url"] not in vecchi]
    with open("nuovi.txt", "w", encoding="utf-8") as f:
        for x in nuovi[:10]:
            f.write(f'{x["price"]:.2f} EUR - {x["t"][:70]}\n{x["url"]}\n')
        if len(nuovi) > 10:
            f.write(f"... e altri {len(nuovi) - 10} annunci\n")
    with open("annunci.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"\n{len(rows)} annunci salvati in annunci.json")


if __name__ == "__main__":
    main()
