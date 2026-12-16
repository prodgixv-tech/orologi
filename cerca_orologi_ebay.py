#!/usr/bin/env python3
"""Cerca su eBay.it, con l'API ufficiale Browse, gli orologi delle marche scelte.

Requisiti: orologi da polso, prezzo max 50 EUR, oggetto in Italia,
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
import sys

import requests

CLIENT_ID = os.environ.get("EBAY_CLIENT_ID")
CLIENT_SECRET = os.environ.get("EBAY_CLIENT_SECRET")

BRANDS = ["Casio", "Seiko", "Festina", "Maserati", "Tissot",
          "Swatch", "Sector", "Bulova", "Citizen", "Fossil"]
MAX_PRICE = 50
MAX_SHIP = 15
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
# 3) Parole in più da escludere, a tua scelta. Esempio per togliere i cinturini in pelle:
#    EXCLUDE_EXTRA = ["pelle", "cuoio", "leather"]
EXCLUDE_EXTRA = ["pelle", "cuoio", "leather"]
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
    flt = [f"price:[..{MAX_PRICE}]", "priceCurrency:EUR",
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
                 "X-EBAY-C-MARKETPLACE-ID": "EBAY_IT"},
        params={"q": f"{brand} orologio", "category_ids": CATEGORY_WRISTWATCHES,
                "filter": ",".join(flt), "sort": "newlyListed", "limit": 100},
        timeout=30,
    )
    r.raise_for_status()
    return r.json().get("itemSummaries", [])


def scartato(item):
    """True se il titolo contiene parole da evitare o il venditore ha poco feedback."""
    titolo = item.get("title", "").lower()
    if any(p in titolo for p in EXCLUDE_WORDS + EXCLUDE_EXTRA):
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
            if price > MAX_PRICE or (ship is not None and ship > MAX_SHIP):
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
