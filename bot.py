import re, json, os, time, html, requests

BOT_TOKEN = os.environ["TG_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]

# ============ BURANI DƏYİŞƏ BİLƏRSİNİZ ============
MAX_PRICE = 90            # maksimum qiymət, AZN (limitsiz üçün None)
TOL = 0                   # ölçüyə sm ilə əlavə tolerantlıq
# (hündürlük aralığı), (en aralığı)
TARGETS = [((183, 187), (76, 77)), ((180, 183), (69, 75))]
MAX_MESSAGES = 15         # bir işləmədə maksimum bildiriş

CHANNELS = ["tekraristifade", "ikinci_hand"]   # Telegram, @ olmadan

SITES = [
    {"name": "tap.az",
     "base": "https://tap.az",
     "search_urls": [
         "https://tap.az/elanlar/ev-ve-bag-ucun/temir-tikinti?p%5B754%5D=3876&q%5Bregion_id%5D=420",
     ],
     "link_regex": r"/elanlar/ev-ve-bag-ucun/temir-tikinti/\d{5,}",
     "must_words": ["qapı", "qapi", "qapılar", "дверь"],
     "exclude_words": ["kilid", "qıfıl", "tutacaq", "maqnit", "rezin", "fitil",
                       "dəstək", "petlə", "açar", "içlik", "sancağ", "jalüz"]},
    {"name": "lalafo.az",
     "base": "https://lalafo.az",
     "search_urls": [
         "https://lalafo.az/baku/insaat-ve-temir-ucun-her-sey/qapilar/plastik-qapilar/used",
         "https://lalafo.az/baku/insaat-ve-temir-ucun-her-sey/qapilar/plastik-qapilar/used?page=2",
         "https://lalafo.az/baku/insaat-ve-temir-ucun-her-sey/qapilar/plastik-qapilar/used?page=3",
         "https://lalafo.az/baku/insaat-ve-temir-ucun-her-sey/qapilar/plastik-qapilar/used?page=4",
     ],
     "link_regex": r'/baku/ads/[^"\s<>\\]+?-id-\d+'},
]
# ===================================================

SEEN_FILE = "seen.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36",
    "Accept-Language": "az,en;q=0.8",
}
NUM = r"(\d{1,4}(?:[.,]\d{1,2})?)"
state = {"sent": 0}


def norm(v):
    v = float(v.replace(",", "."))
    if v < 10:
        v *= 100
    elif v > 400:
        v /= 10
    return v


def matches(a, b):
    for h, w in TARGETS:
        for x, y in ((a, b), (b, a)):
            if h[0] - TOL <= x <= h[1] + TOL and w[0] - TOL <= y <= w[1] + TOL:
                return True
    return False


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


def find_price(text):
    m = re.findall(r"(\d{1,5}(?:[.,]\d{1,2})?)\s*(?:azn|₼|man)", text.lower())
    vals = [float(x.replace(",", ".")) for x in m[:2]]
    return min(vals) if vals else None


def send(msg):
    r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                      data={"chat_id": CHAT_ID, "text": msg}, timeout=20)
    print("Telegram:", r.status_code)


def check(title, text, price, link, first_run):
    low = text.lower()
    sizes = find_sizes(low)
    print("  ", title[:60], "|", price, "|", sizes)
    if MAX_PRICE and price and price > MAX_PRICE:
        return
    if "çərçivəsiz" in low or "carcivesiz" in low:
        return
    has_frame = any(k in low for k in ["çərçivə", "cercive", "carcive", "karcv", "karobka", "blok"])
    f = "çərçivə var" if has_frame else "çərçivə yazılmayıb"
    if price is None:
        p = "qiymət məlum deyil"
    elif price <= 10:
        p = f"{price:g} AZN (qiymət dəqiq olmaya bilər)"
    else:
        p = f"{price:g} AZN"
    if any(matches(a, b) for a, b in sizes):
        send(f"✅ Ölçü uyğundur\n{title[:120]}\n{p}, {f}\n{link}")
        state["sent"] += 1
    elif not sizes and not first_run:
        send(f"❓ Ölçü yazılmayıb\n{title[:120]}\n{p}, {f}\n{link}")
        state["sent"] += 1


def page_info(page):
    title = re.search(r"<title[^>]*>(.*?)</title>", page, re.S)
    title = html.unescape(title.group(1)).strip() if title else ""
    short = re.split(r"\s*[:—|➤]\s*", title)[0] if title else ""
    desc = ""
    for tag in re.findall(r'<meta[^>]+(?:name|property)="(?:og:)?description"[^>]*>', page):
        c = re.search(r'content="([^"]*)"', tag)
        if c:
            desc += " " + html.unescape(c.group(1))
    price = None
    m = re.search(r'product:price:amount"[^>]*content="([\d.,]+)"', page)
    if m:
        price = float(m.group(1).replace(",", "."))
    if price is None:
        price = find_price(title)
    if price is None:
        body = re.sub(r"<(script|style).*?</\1>", " ", page, flags=re.S)
        price = find_price(re.sub(r"<[^>]+>", " ", body))
    return short, desc, price


def run_channel(name, seen, first_run):
    r = requests.get(f"https://t.me/s/{name}", headers=HEADERS, timeout=25)
    print(name, "Status:", r.status_code, "uzunluq:", len(r.text))
    count = 0
    for chunk in r.text.split('data-post="')[1:]:
        post_id = chunk.split('"', 1)[0]
        m = re.search(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', chunk, re.S)
        if not m:
            continue
        count += 1
        text = re.sub(r"<br\s*/?>", " ", m.group(1))
        text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())
        link = f"https://t.me/{post_id}"
        if link in seen or state["sent"] >= MAX_MESSAGES:
            continue
        seen.add(link)
        low = text.lower()
        if not (("qapı" in low or "qapi" in low) and
                any(k in low for k in ["plastik", "plastiq", "pvc", "pılastik"])):
            continue
        check(text, text, find_price(text), link, first_run)
    print(name, "->", count, "mesaj oxundu")
    if count == 0:
        print("  QEYD: bu ünvandan mesaj oxunmadı (qrup və ya bağlı kanal ola bilər).")


def run_site(site, seen, first_run):
    for url in site["search_urls"]:
        try:
            r = requests.get(url, headers=HEADERS, timeout=25)
        except Exception as e:
            print(site["name"], "Xəta:", e)
            continue
        page = r.text.replace("\\/", "/")
        print(site["name"], "Status:", r.status_code, "uzunluq:", len(page))
        if r.status_code != 200:
            print("  Sayt sorğunu qəbul etmədi, keçirəm.")
            if r.status_code == 403:
                break          # eyni saytın qalan səhifələrinə də vurmuruq
            continue
        links = set(re.findall(site["link_regex"], page))
        print(site["name"], "->", len(links), "elan tapıldı")
        for path in sorted(links, reverse=True):
            link = path if path.startswith("http") else site["base"] + path
            if link in seen or state["sent"] >= MAX_MESSAGES:
                continue
            seen.add(link)
            try:
                ad = requests.get(link, headers=HEADERS, timeout=25).text
            except Exception:
                continue
            short, desc, price = page_info(ad)
            tl = short.lower()
            time.sleep(1.5)
            if site.get("must_words") and not any(w in tl or w in desc.lower() for w in site["must_words"]):
                continue
            if any(w in tl for w in site.get("exclude_words", [])):
                continue
            check(short, short + " " + desc, price, link, first_run)


def main():
    seen = set(json.load(open(SEEN_FILE))) if os.path.exists(SEEN_FILE) else set()
    first_run = len(seen) == 0
    if first_run:
        send("Bot işləyir ✅ Uyğun elan çıxanda bura yazacam.")
    for ch in CHANNELS:
        try:
            run_channel(ch, seen, first_run)
        except Exception as e:
            print("Kanal xətası:", ch, e)
    for s in SITES:
        run_site(s, seen, first_run)
    json.dump(sorted(seen), open(SEEN_FILE, "w"))


main()
