import re, json, time, os, html, requests

BOT_TOKEN = os.environ["TG_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]
MAX_PRICE = 90
MAX_MESSAGES = 15
SEEN_FILE = "seen.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
                  "Chrome/120 Mobile Safari/537.36",
    "Accept-Language": "az,en;q=0.8",
}

SEARCH_URLS = []
for cat in ["dom-i-sad", "insaat-ve-temir-ucun-her-sey"]:
    for q in ["plastik-qapi-islenmis", "plastik-qapi"]:
        for page in (1, 2):
            u = f"https://lalafo.az/baku/{cat}/q-{q}"
            SEARCH_URLS.append(u + (f"?page={page}" if page > 1 else ""))

# (hündürlük aralığı, en aralığı) sm ilə
TARGETS = [((185, 187), (77, 77)), ((181, 183), (69, 70))]


def norm(v):
    v = float(v.replace(",", "."))
    if v < 10:
        v *= 100          # metr -> sm
    elif v > 400:
        v /= 10           # mm -> sm
    return v


def matches(a, b):
    for h, w in TARGETS:
        for x, y in ((a, b), (b, a)):
            if h[0] <= x <= h[1] and w[0] <= y <= w[1]:
                return True
    return False


NUM = r"(\d{1,4}(?:[.,]\d{1,2})?)"


def find_sizes(text):
    t = text.lower()
    out = []
    for m in re.finditer(NUM + r"\s*(?:sm|cm|mm|m)?\s*[x*×х/]\s*" + NUM, t):
        a, b = norm(m.group(1)), norm(m.group(2))
        if 30 <= a <= 400 and 30 <= b <= 400:
            out.append((a, b))
    hh = re.search(r"(?:h[üu]n\w*|uzun\w*|boy)\D{0,6}" + NUM, t)
    ww = re.search(r"\b(?:eni|en)\b\D{0,6}" + NUM, t)
    if hh and ww:
        a, b = norm(hh.group(1)), norm(ww.group(1))
        if 30 <= a <= 400 and 30 <= b <= 400:
            out.append((a, b))
    return out


def page_info(page):
    title = re.search(r"<title[^>]*>(.*?)</title>", page, re.S)
    title = html.unescape(title.group(1)).strip() if title else ""
    desc = ""
    for tag in re.findall(r'<meta[^>]+(?:name|property)="(?:og:)?description"[^>]*>', page):
        c = re.search(r'content="([^"]*)"', tag)
        if c:
            desc += " " + html.unescape(c.group(1))
    body = re.sub(r"<(script|style).*?</\1>", " ", page, flags=re.S)
    body = re.sub(r"<[^>]+>", " ", body)
    prices = [int(x) for x in re.findall(r"(\d{1,5})\s*AZN", body, re.I)[:2]]
    price = min(prices) if prices else None
    return title, desc, price


def send(msg):
    r = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": msg},
        timeout=20,
    )
    print("Telegram:", r.status_code)


def main():
    seen = set(json.load(open(SEEN_FILE))) if os.path.exists(SEEN_FILE) else set()
    first_run = len(seen) == 0
    if first_run:
        send("Bot işləyir ✅ Uyğun elan çıxanda bura yazacam.")
    sent = 0
    for url in SEARCH_URLS:
        try:        links = set(re.findall(r'/baku/ads/[^"\s<>\\]+?-id-\d+', page))
        if not links:
            print("Səhifənin başı:", page[:300].replace("\n", " "))
        except Exception as e:
            print("Xəta:", url, e)
            continue
        links = set(re.findall(r'href="((?:https://lalafo\.az)?/baku/ads/[^"#?]+-id-\d+)"', page))
        print(url, "->", len(links), "elan tapıldı")
        for link in links:
            if not link.startswith("http"):
                link = "https://lalafo.az" + link
            if link in seen or sent >= MAX_MESSAGES:
                continue
            seen.add(link)
            try:
                ad = requests.get(link, headers=HEADERS, timeout=25).text
            except Exception:
                continue
            title, desc, price = page_info(ad)
            info = (title + " " + desc).lower()
            sizes = find_sizes(info)
            print("  ", title[:60], "|", price, "|", sizes)
            time.sleep(1.5)

            if MAX_PRICE and price and price > MAX_PRICE:
                continue
            if "çərçivəsiz" in info or "carcivesiz" in info:
                continue
            has_frame = any(k in info for k in
                            ["çərçivə", "cercive", "carcive", "karcv", "karobka", "blok"])
            f = "çərçivə var" if has_frame else "çərçivə yazılmayıb"
            p = f"{price} AZN" if price else "qiymət məlum deyil"

            if any(matches(a, b) for a, b in sizes):
                send(f"✅ Ölçü uyğundur\n{title[:90]}\n{p}, {f}\n{link}")
                sent += 1
            elif not sizes and not first_run:
                send(f"❓ Ölçü yazılmayıb\n{title[:90]}\n{p}, {f}\n{link}")
                sent += 1
    json.dump(sorted(seen), open(SEEN_FILE, "w"))


main()
