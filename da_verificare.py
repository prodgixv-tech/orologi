#!/usr/bin/env python3
"""Avvisa quando esce un orologio valido ma con spedizione non leggibile.

Cerca gli stessi annunci di cerca_orologi_ebay.py (stessa marca, prezzo e parole escluse) e
tiene solo quelli che il programma principale scarta perché eBay non manda il costo di
spedizione. Per ogni annuncio nuovo scrive una riga in "nuovi_da_verificare.txt" (la notifica
la manda il file aggiorna.yml) e ricorda quelli già segnalati in "da_verificare.json".

Va tenuto nella stessa cartella di cerca_orologi_ebay.py e non lo modifica.
Se in cerca_orologi_ebay.py ESCLUDI_SPEDIZIONE_SCONOSCIUTA è False, non fa nulla.
"""
import json
import sys

import cerca_orologi_ebay as c

STATO = "da_verificare.json"
NUOVI = "nuovi_da_verificare.txt"


def leggi_stato():
    try:
        with open(STATO, encoding="utf-8") as f:
            return {x["url"] for x in json.load(f)}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def main():
    if not getattr(c, "ESCLUDI_SPEDIZIONE_SCONOSCIUTA", True):
        open(NUOVI, "w", encoding="utf-8").close()
        print("ESCLUDI_SPEDIZIONE_SCONOSCIUTA è False: nessun annuncio viene scartato "
              "per la spedizione, niente da segnalare.")
        return
    if not c.CLIENT_ID or not c.CLIENT_SECRET:
        sys.exit("Imposta EBAY_CLIENT_ID e EBAY_CLIENT_SECRET.")

    token = c.get_token()
    prezzo_min = getattr(c, "MIN_PRICE", 20)
    prezzo_max = getattr(c, "MAX_PRICE", 50)
    trovati, visti = [], set()
    for brand in c.BRANDS:
        for item in c.search(token, brand):
            item_id, url = item.get("itemId"), item.get("itemWebUrl")
            if not item_id or not url or item_id in visti:
                continue
            if brand.lower() not in item.get("title", "").lower():
                continue
            if c.scartato(item):
                continue
            info = item.get("price") or item.get("currentBidPrice")
            if not info or info.get("currency", "EUR") != "EUR":
                continue
            prezzo = float(info["value"])
            if prezzo < prezzo_min or prezzo > prezzo_max:
                continue
            if c.shipping_cost(item) is not None:
                continue  # la spedizione si legge: ci pensa il programma principale
            visti.add(item_id)
            trovati.append({"t": item["title"], "price": prezzo, "url": url.split("?")[0]})

    vecchi = leggi_stato()
    nuovi = [x for x in trovati if x["url"] not in vecchi]
    with open(NUOVI, "w", encoding="utf-8") as f:
        for x in nuovi[:10]:
            f.write(f'{x["price"]:.2f} EUR - {x["t"][:70]}\n{x["url"]}\n')
        if len(nuovi) > 10:
            f.write(f"... e altri {len(nuovi) - 10} annunci\n")
        if nuovi:
            f.write("Spedizione non leggibile: controllala aprendo l'annuncio.\n")
    with open(STATO, "w", encoding="utf-8") as f:
        json.dump(trovati, f, ensure_ascii=False, indent=1)
    print(f"{len(trovati)} annunci con spedizione da verificare, {len(nuovi)} nuovi.")


if __name__ == "__main__":
    main()
