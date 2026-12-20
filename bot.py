import re, json, os, html, requests

BOT_TOKEN = os.environ["TG_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]

# ====== BURANI DƏYİŞƏ BİLƏRSİNİZ ======
CHANNELS = ["ikinci_hand"]      # kanal adları, @ olmadan
MAX_PRICE = 90
TOL = 2                          # ölçüyə sm ilə tolerantlıq
TARGETS = [((185, 187), (77, 77)), ((181, 183), (69, 70))]
MAX_MESSAGES = 15
# =======================================

SEEN_FILE = "seen.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"}
NUM = r"(\d{1,4}(?:[.,]\d{1,2})?)"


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
    m = re.findall(r"(\d{1,5})\s*(?:azn|man|manat|₼)", text.lower())
    return min(int(x) for x in m[:2]) if m else None


def send(msg):
    r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                      data={"chat_id": CHAT_ID, "text": msg}, timeout=20)
    print("Telegram:", r.status_code)


def read_channel(name):
    r = requests.get(f"https://t.me/s/{name}", headers=HEADERS, timeout=25)
    print(name, "Status:", r.status_code, "uzunluq:", len(r.text))
    posts = []
    for chunk in r.text.split('data-post="')[1:]:
        post_id = chunk.split('"', 1)[0]
        m = re.search(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', chunk, re.S)
        if not m:
            continue
        text = re.sub(r"<br\s*/?>", " ", m.group(1))
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
        posts.append((post_id, " ".join(text.split())))
    print(name, "->", len(posts), "mesaj oxundu")
    return posts


def main():
    seen = set(json.load(open(SEEN_FILE))) if os.path.exists(SEEN_FILE) else set()
    first_run = len(seen) == 0
    if first_run:
        send("Bot işləyir ✅ Uyğun elan çıxanda bura yazacam.")
    sent = 0
    for ch in CHANNELS:
        try:
            posts = read_channel(ch)
        except Exception as e:
            print("Xəta:", ch, e)
            continue
        for post_id, text in posts:
            link = f"https://t.me/{post_id}"
            if link in seen or sent >= MAX_MESSAGES:
                continue
            seen.add(link)
            low = text.lower()
            if not (("qapı" in low or "qapi" in low) and
                    any(k in low for k in ["plastik", "plastiq", "pvc", "pılastik"])):
                continue
            price = find_price(text)
            sizes = find_sizes(text)
            print("  ", text[:60], "|", price, "|", sizes)
            if MAX_PRICE and price and price > MAX_PRICE:
                continue
            if "çərçivəsiz" in low or "carcivesiz" in low:
                continue
            has_frame = any(k in low for k in ["çərçivə", "cercive", "carcive", "karcv", "karobka", "blok"])
            f = "çərçivə var" if has_frame else "çərçivə yazılmayıb"
            p = f"{price} AZN" if price else "qiymət məlum deyil"
            if any(matches(a, b) for a, b in sizes):
                send(f"✅ Ölçü uyğundur\n{text[:200]}\n{p}, {f}\n{link}")
                sent += 1
            elif not sizes and not first_run:
                send(f"❓ Ölçü yazılmayıb\n{text[:200]}\n{p}, {f}\n{link}")
                sent += 1
    json.dump(sorted(seen), open(SEEN_FILE, "w"))


main()
