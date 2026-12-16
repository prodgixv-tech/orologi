#!/usr/bin/env python3
"""Pulisce annunci.json: toglie pezzi di ricambio, pubblicità, scatole vuote e altro.

Legge le stesse liste di parole di cerca_orologi_ebay.py (EXCLUDE_WORDS, EXCLUDE_PARTS,
EXCLUDE_ADS, EXCLUDE_BOX, EXCLUDE_EXTRA): basta aggiornare quelle liste, una volta sola.
Va tenuto nella stessa cartella di cerca_orologi_ebay.py.

Uso: python pulisci_annunci.py
"""
import json

import cerca_orologi_ebay as cerca

# Nel file annunci.json non c'è il feedback del venditore: qui si controlla solo il titolo.
cerca.MIN_FEEDBACK = 0


def main():
    try:
        with open("annunci.json", encoding="utf-8") as f:
            annunci = json.load(f)
    except (OSError, ValueError):
        print("annunci.json non trovato o vuoto: niente da pulire.")
        return

    tenuti, tolti = [], []
    for a in annunci:
        (tolti if cerca.scartato({"title": a.get("t", "")}) else tenuti).append(a)

    with open("annunci.json", "w", encoding="utf-8") as f:
        json.dump(tenuti, f, ensure_ascii=False, indent=1)

    for a in tolti:
        print(f"TOLTO: {a.get('price')} EUR - {a.get('t', '')[:70]}")
    print(f"{len(tolti)} annunci tolti, {len(tenuti)} rimasti.")


if __name__ == "__main__":
    main()
