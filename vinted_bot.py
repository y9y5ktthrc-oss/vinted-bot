import json
import os
import sys
from urllib.parse import urlparse, parse_qsl

import requests

SEARCH_URL = os.environ["SEARCH_URL"]
TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
SEEN_FILE = "seen.json"

# Correspondance entre les paramètres de l'URL du site et ceux de l'API
PARAM_MAP = {
    "catalog": "catalog_ids",
    "size_ids": "size_ids",
    "brand_ids": "brand_ids",
    "status": "status_ids",
    "status_ids": "status_ids",
    "color_ids": "color_ids",
}


def build_request(url):
    u = urlparse(url)
    params = {"order": "newest_first", "per_page": "30"}
    for key, value in parse_qsl(u.query):
        key = PARAM_MAP.get(key.replace("[]", ""), key.replace("[]", ""))
        if key in ("order", "page", "per_page"):
            continue
        if key in params:
            params[key] += "," + value
        else:
            params[key] = value
    return f"{u.scheme}://{u.netloc}", params


def price_text(item):
    p = item.get("price")
    if isinstance(p, dict):
        return f"{p.get('amount')} {p.get('currency_code', '')}".strip()
    return f"{p} €"


def notify(item):
    lines = [
        item.get("title", "Nouvelle annonce"),
        f"Prix : {price_text(item)}",
    ]
    if item.get("brand_title"):
        lines.append(f"Marque : {item['brand_title']}")
    if item.get("size_title"):
        lines.append(f"Taille : {item['size_title']}")
    lines.append(item.get("url", ""))
    requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": "\n".join(lines)},
        timeout=20,
    )


def load_seen():
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE) as f:
            return json.load(f)
    return None


def save_seen(ids):
    with open(SEEN_FILE, "w") as f:
        json.dump(ids[-500:], f)


def main():
    base, params = build_request(SEARCH_URL)
    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) "
                "Version/17.0 Mobile/15E148 Safari/604.1"
            ),
            "Accept-Language": "fr-FR,fr;q=0.9",
        }
    )
    # Première requête : récupère les cookies de session
    s.get(base, timeout=20)
    r = s.get(f"{base}/api/v2/catalog/items", params=params, timeout=20)
    if r.status_code != 200:
        print(f"Vinted a répondu {r.status_code} (probablement un blocage)")
        sys.exit(1)

    items = r.json().get("items", [])
    ids = [i["id"] for i in items]
    seen = load_seen()

    if seen is None:
        # Premier lancement : on mémorise l'existant sans notifier
        save_seen(ids)
        print(f"Initialisation : {len(ids)} annonces mémorisées")
        return

    new = [i for i in items if i["id"] not in seen]
    for item in reversed(new):
        notify(item)
    print(f"{len(new)} nouvelle(s) annonce(s)")
    save_seen(seen + [i for i in ids if i not in seen])


if __name__ == "__main__":
    main()
