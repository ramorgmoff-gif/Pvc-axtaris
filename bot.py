import re, json, time, os, requests

BOT_TOKEN = os.environ["TG_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]
MAX_PRICE = 90
MAX_MESSAGES = 15          # bir işləmədə maksimum bildiriş sayı
SEEN_FILE = "seen.json"
HEADERS = {"User-Agent": "Mozilla/5.0"}

SEARCH_URLS = [
    "https://tap.az/elanlar?keywords=plastik+qapı",
    "https://tap.az/elanlar?keywords=pvc+qapı",
]

# (hündürlük aralığı, en aralığı), sm ilə
TARGETS = [((185, 187), (77, 77)), ((181, 183), (69, 70))]


def matches(a, b):
    for h, w in TARGETS:
        for x, y in ((a, b), (b, a)):
            if h[0] <= x <= h[1] and w[0] <= y <= w[1]:
                return True
    return False


def find_sizes(text):
    text = text.lower().replace(",", ".")
    out = []
    pattern = r"(\d{2,4}(?:\.\d)?)\s*(?:sm|mm|см|мм)?\s*[x*×х-]\s*(\d{2,4}(?:\.\d)?)"
    for m in re.finditer(pattern, text):
        a, b = float(m.group(1)), float(m.group(2))
        if a > 400:
            a, b = a / 10, b / 10
        out.append((a, b))
    return out


def find_price(text):
    m = re.search(r"(\d[\d\s]{0,6})\s*(?:AZN|azn|₼|man)", text)
    return int(m.group(1).replace(" ", "")) if m else None


def load_seen():
    if os.path.exists(SEEN_FILE):
        return set(json.load(open(SEEN_FILE)))
    return set()


def send(msg):
    requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": msg},
        timeout=20,
    )


def listing_links(html):
    return set(re.findall(r'href="(/elanlar/[^"]+/\d+)"', html))


def main():
    seen = load_seen()
    sent = 0
    for url in SEARCH_URLS:
        try:
            html = requests.get(url, headers=HEADERS, timeout=20).text
        except Exception as e:
            print("Xəta:", url, e)
            continue
        links = listing_links(html)
        print(url, "->", len(links), "elan tapıldı")
        for path in links:
            link = "https://tap.az" + path
            if link in seen or sent >= MAX_MESSAGES:
                continue
            seen.add(link)
            try:
                page = requests.get(link, headers=HEADERS, timeout=20).text
            except Exception:
                continue
            text = re.sub(r"<[^>]+>", " ", page)
            low = text.lower()

            price = find_price(text)
            if MAX_PRICE and price and price > MAX_PRICE:
                continue
            if "çərçivəsiz" in low or "carcivesiz" in low:
                continue

            has_frame = "çərçivə" in low or "carcive" in low or "karobka" in low
            f = "çərçivə var" if has_frame else "çərçivə yazılmayıb"
            p = f"{price} AZN" if price else "qiymət məlum deyil"
            sizes = find_sizes(text)

            if any(matches(a, b) for a, b in sizes):
                send(f"✅ Ölçü uyğundur, {p}, {f}\n{link}")
                sent += 1
            elif not sizes:
                send(f"❓ Ölçü yazılmayıb, {p}, {f}\n{link}")
                sent += 1
            time.sleep(2)
    json.dump(list(seen), open(SEEN_FILE, "w"))


main()
