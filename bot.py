import calendar
import html
import json
import os
import re
import time
from datetime import datetime
from difflib import SequenceMatcher
from urllib.parse import parse_qs, quote as url_quote, urljoin, urlparse
from zoneinfo import ZoneInfo

import feedparser
import requests
from bs4 import BeautifulSoup
from deep_translator import GoogleTranslator, MyMemoryTranslator

TOKEN = os.environ.get("BOT_TOKEN", "")
CHANNEL = os.environ.get("CHANNEL_ID", "")
CHANNEL_USERNAME = os.environ.get("CHANNEL_USERNAME", "").strip()
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL") or "gemini-flash-latest"
GEMINI_MODELS = list(dict.fromkeys([GEMINI_MODEL, "gemini-flash-lite-latest"]))
REQUIRE_GEMINI = os.environ.get("REQUIRE_GEMINI", "1").lower() not in ("0", "false", "no")


def env_int(name, default):
    try:
        return int(os.environ.get(name, default) or default)
    except (TypeError, ValueError):
        return default


MAX_POSTS = max(1, env_int("MAX_POSTS", 1))
CHARACTERS_PER_DAY = max(1, min(10, env_int("CHARACTERS_PER_DAY", 6)))
REQUIRE_IMAGE = True
FALLBACK_NO_IMAGE = True
SEEN_FILE = os.environ.get("SEEN_FILE", "seen.json")
TG_LIMIT_CAPTION = 1024
TG_LIMIT_TEXT = 4096
GEMINI_FAILED = False

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; OnePieceNewsBot/1.0)"}
PINTEREST_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0 Safari/537.36")

BING = "https://www.bing.com/news/search?format=rss&setlang=en-US&q="
GN = "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q="
FEEDS = [
    # Bing News
    BING + "%22One+Piece%22+manga+chapter",
    BING + "%22One+Piece%22+anime+episode",
    BING + "%22One+Piece%22+spoilers+leaks",
    BING + "%22One+Piece%22+official+visual+illustration",
    BING + "%22One+Piece%22+volume+release",
    BING + "%22One+Piece%22+movie",
    # سایت‌های خبری مستقیم (دارای تصویر و متن مقاله)
    "https://www.dexerto.com/anime/feed/",
    "https://www.animehunch.com/feed/",
    "https://www.otakukart.com/feed/",
    "https://www.cbr.com/feed/",
    "https://screenrant.com/feed/",
    "https://comicbook.com/feed/",
    "https://fandomwire.com/feed/",
    "https://gamerant.com/feed/",
    "https://siliconera.com/feed/",
    "https://www.comingsoon.net/feed",
    "https://animecorner.me/feed/",
    "https://www.animenewsnetwork.com/all/rss.xml",
    "https://www.animenewsnetwork.com/interest/rss.xml",
    "https://myanimelist.net/rss/news.xml",
    # Google News
    GN + "%22One+Piece%22+chapter+when:7d",
    GN + "%22One+Piece%22+episode+when:7d",
    GN + "%22One+Piece%22+site:cbr.com+when:7d",
    GN + "%22One+Piece%22+site:comicbook.com+when:7d",
    GN + "%22One+Piece%22+site:screenrant.com+when:7d",
    GN + "%22One+Piece%22+site:fandomwire.com+when:7d",
]

BLOCK = ["live action", "netflix", "cosplay", "giveaway",
         "deals", "on sale", "amazon", "funko", "top 10", "top 5",
         "best anime", "anime like", "ranked", "quiz", "meme"]

CATS = [
    (["spoiler", "leak", "raw scan", "raws"], "🚨 اسپویل / لیک", True),
    (["visual", "poster", "illustration", "key art", "cover art", "artwork"], "🎨 تصویر رسمی", False),
    (["chapter", "manga", "volume", "tankobon", "jump"], "📖 مانگا", False),
    (["episode", "anime", "trailer", "season", "arc", "movie"], "📺 انیمه", False),
]

BDAYS = {
    (1, 1): ["ایس"], (1, 9): ["میهاوک"], (1, 10): ["یوستاس کید"],
    (2, 2): ["ویوی"], (2, 6): ["نیکو رابین"], (3, 2): ["سنجی"],
    (3, 9): ["فرانکی", "شنکس"], (3, 20): ["سابو"], (4, 1): ["اوسوپ"],
    (4, 2): ["جینبی"], (4, 3): ["بروک"], (4, 6): ["ریش‌سفید"],
    (5, 5): ["مانکی دی. لوفی"], (7, 3): ["نامی"], (8, 8): ["باگی"],
    (9, 2): ["بوآ هنکاک"], (10, 6): ["ترافالگار لا"],
    (11, 11): ["رورونوآ زورو"], (12, 24): ["چاپر"], (12, 31): ["گل دی. راجر"],
}

# (AniList character id, نام فارسی, نام انگلیسی, نقش, جمله معروف)
CHARACTERS = [
    (40, "مانکی دی. لوفی", "Monkey D. Luffy", "کاپیتان دزدان دریایی کلاه‌حصیری", "من می‌خوام پادشاه دزدان دریایی بشم!"),
    (62, "رورونوآ زورو", "Roronoa Zoro", "شمشیرزن اول کلاه‌حصیری‌ها", "هیچ‌وقت پشتم رو به دشمن نمی‌کنم."),
    (723, "نامی", "Nami", "ناوبر کلاه‌حصیری‌ها", "نقشه‌ی کامل دنیا رو می‌کشم."),
    (724, "اوسوپ", "Usopp", "تک‌تیرانداز کلاه‌حصیری‌ها", "من یه جنگجوی شجاع دریایم!"),
    (305, "سنجی", "Sanji", "آشپز کلاه‌حصیری‌ها", "دست‌هام برای پختنه، نه برای جنگیدن!"),
    (309, "تونی تونی چاپر", "Tony Tony Chopper", "پزشک کلاه‌حصیری‌ها", "هر بیماری‌ای رو درمان می‌کنم!"),
    (61, "نیکو رابین", "Nico Robin", "باستان‌شناس کلاه‌حصیری‌ها", "زنده موندن به‌خودی‌خود گناه نیست."),
    (64, "فرانکی", "Franky", "کشتی‌ساز کلاه‌حصیری‌ها", "سوووپر!"),
    (5627, "بروک", "Brook", "موسیقی‌دان کلاه‌حصیری‌ها", "یوهوهوهو! روح من هنوز شاده!"),
    (18938, "جینبی", "Jinbe", "سکان‌دار کلاه‌حصیری‌ها", "من به عهدم با کاپیتانم وفادارم."),
    (727, "شنکس", "Shanks", "از چهار امپراتور دریا", "هرکسی که دوستش داری رو نجات بده."),
    (3331, "مارشال دی. تیچ (ریش‌سیاه)", "Marshall D. Teach", "از چهار امپراتور دریا", "رویای آدم‌ها هرگز نمی‌میره!"),
    (2751, "ادوارد نیوگیت (ریش‌سفید)", "Edward Newgate", "امپراتور اسبق دریا", "وان‌پیس واقعاً وجود داره!"),
    (2072, "پورتگاز دی. ایس", "Portgas D. Ace", "فرمانده ستاد دوم ریش‌سفید", "من از زندگی کردن پشیمون نیستم."),
    (32893, "سابو", "Sabo", "فرمانده ستاد دوم ارتش انقلابی", "من آزادی رو انتخاب می‌کنم."),
    (13767, "ترافالگار لا", "Trafalgar Law", "کاپیتان هارت پایتس", "من جراح مرگم."),
    (16342, "بوآ هنکاک", "Boa Hancock", "ملکه‌ی آمازون‌لیلی", "زیبایی من یه گناهه."),
    (2064, "دراکول میهاوک", "Dracule Mihawk", "بهترین شمشیرزن جهان", "من تا بیدار شدن دوباره‌ات منتظرت نمی‌مونم."),
    (2749, "کروکودایل", "Crocodile", "رئیس اسبق باروک ورکس", "من به هیچ‌کس اعتماد نمی‌کنم."),
    (2754, "دانکیشوت دو فلامینگو", "Donquixote Doflamingo", "عضو اسبق شیشیبوکای دریا", "عدالت فقط مال برنده‌هاست!"),
    (2752, "آئوکیجی (کوزان)", "Kuzan", "دریاسالار اسبق نیروی دریایی", "عدالت من به آدم‌ها بستگی داره."),
    (22687, "آکائینو (ساکازوکی)", "Sakazuki", "دریاسالار نیروی دریایی", "عدالت مطلق!"),
    (21093, "کیزارو (بورسالینو)", "Borsalino", "دریاسالار نیروی دریایی", "سرعت نور!"),
    (8064, "مانکی دی. گارپ", "Monkey D. Garp", "قهرمان نیروی دریایی", "شجاعت یعنی برای عدالت بجنگی."),
    (4883, "گل دی. راجر", "Gol D. Roger", "پادشاه اسبق دزدان دریایی", "ثروتم رو می‌ذارم؛ می‌تونی پیداش کنی؟"),
    (17142, "سیلورز ریلی", "Silvers Rayleigh", "دست راست پادشاه دزدان دریایی", "من فقط یه پیرمرد بازنشسته‌ام."),
    (4884, "مانکی دی. دراگون", "Monkey D. Dragon", "رهبر ارتش انقلابی", "برای آزادی دنیا می‌جنگیم!"),
    (726, "نفرتیتی ویوی", "Nefertari Vivi", "ملکه‌ی آلباستا", "آلباستا کشور من و شما دوستان من هستید."),
    (176840, "یاماتو", "Yamato", "آزادی‌خواه سرزمین وانو", "من مثل اُدن زندگی می‌کنم!"),
    (46109, "کایدو", "Kaido", "امپراتور اسبق دریا", "قوی‌ترین موجود جهان!"),
    (54495, "شارلوت لین‌لین (بیگ مام)", "Charlotte Linlin", "امپراتور اسبق دریا", "زندگی شیرینه!"),
    (124077, "شارلوت کاتاکوری", "Charlotte Katakuri", "فرمانده شیرینی‌پزهای بیگ مام", "من از آینده هم جلوتر می‌بینم."),
    (14989, "یوستاس کید", "Eustass Kid", "کاپیتان کید پایتس", "من تا آخرین نفس می‌جنگم."),
    (18827, "کیلر", "Killer", "دست راست یوستاس کید", "برای کاپیتانم می‌جنگم!"),
    (4875, "بون کلی (بن‌سام)", "Bentham", "اوکاما‌ی وفادار", "دوستان بین راه‌ها می‌مونن!"),
    (1541, "انل", "Enel", "خدای اسبق اسکای‌پیا", "من خدای این سرزمینم!"),
    (5677, "راب لوچی", "Rob Lucci", "مأمور سی‌پول‌اگرنت ۹", "ضعیف‌ها جایی توی عدالت من ندارن."),
    (40273, "شیراهوشی", "Shirahoshi", "پرنسس جزیره ماهی‌مردها", "صدای مردمم رو به دنیا می‌رسونم!"),
    (725, "باگی", "Buggy", "کاپیتان باگی پایتس", "من یه نابغه‌ام!"),
    (126179, "کاروت", "Carrot", "جنگجوی مینک‌ها", "من هم می‌خوام دریا رو ببینم!"),
    (149797, "کوزوکی اودن", "Kozuki Oden", "دایمیوی اسبق وانو", "می‌خوام دنیا رو تغییر بدم!"),
]

# لیست اسم‌های ثابت برای ترجمه؛ هر اسمی دیدی غلط ترجمه شد اینجا اضافه کن
GLOSSARY = {
    "One Piece": "وان‌پیس",
    "Monkey D. Luffy": "مانکی دی. لوفی",
    "Luffy": "لوفی", "Zoro": "زورو", "Nami": "نامی", "Usopp": "اوسوپ",
    "Sanji": "سنجی", "Chopper": "چاپر", "Nico Robin": "نیکو رابین",
    "Franky": "فرانکی", "Brook": "بروک", "Jinbe": "جینبی",
    "Straw Hat Pirates": "دزدان دریایی کلاه‌حصیری",
    "Straw Hats": "کلاه‌حصیری‌ها",
    "Gear 5": "گیر ۵", "Devil Fruit": "میوه‌ی شیطان",
    "Elbaf": "الباف", "Wano": "وانو", "Eiichiro Oda": "ایچیرو اودا",
    "Toei Animation": "تویی انیمیشن", "Shonen Jump": "شونن جامپ",
    "Yonko": "یونکو", "Marines": "نیروی دریایی",
    "Shanks": "شنکس", "Blackbeard": "ریش‌سیاه", "Whitebeard": "ریش‌سفید",
    "Trafalgar Law": "ترافالگار لا", "Sabo": "سابو",
    "Portgas D. Ace": "پورتگاز دی. ایس",
}

# اصلاح ترجمه‌های اشتباه رایج ترجمه‌ی ماشینی (فقط وقتی Gemini در دسترس نیست)
FIX = {
    "یک تکه": "وان‌پیس",
    "وان پیس": "وان‌پیس",
}

DIVIDER = "━━━━━━━━━━━━━━━"
ONE_PIECE_RE = re.compile(r"(?<![a-z0-9])one\s?piece(?![a-z0-9])")

google = GoogleTranslator(source="auto", target="fa")
mymemory = MyMemoryTranslator(source="en-GB", target="fa-IR")

_fa_cache = {}
_page_cache = {}


def full_sentences(text, limit=400):
    """متن رو تا آخرین جمله‌ی کامل نگه می‌داره؛ تکه‌ی ناقص و ... حذف می‌شه"""
    raw = (text or "").strip()
    if not raw:
        return ""
    too_long = len(raw) > limit
    text = raw[:limit]
    if text.endswith(("...", "…")):
        text = re.sub(r"\s*[.…]+$", "", text).rstrip()
        if not too_long:
            return text
    if not too_long:
        return text
    ends = [m.end() for m in re.finditer(r"[.!?؟](?=\s|$)", text)]
    return text[:ends[-1]].strip() if ends else ""


def fa(text):
    if not text:
        return ""
    key = text[:900]
    if key in _fa_cache:
        return _fa_cache[key]
    time.sleep(1.2)
    out = None
    try:
        out = google.translate(key)
    except Exception as ex:
        print("GOOGLE TRANSLATE ERROR", str(ex)[:120])
    if not out or out.strip() == key.strip():
        try:
            out = mymemory.translate(text[:450])
        except Exception as ex:
            print("MYMEMORY ERROR", str(ex)[:120])
    out = out or text
    for a, b in FIX.items():
        out = out.replace(a, b)
    _fa_cache[key] = out
    return out


def gemini_call(prompt):
    for model in GEMINI_MODELS:
        for attempt in range(3):
            try:
                r = requests.post(
                    "https://generativelanguage.googleapis.com/v1beta/models/" + model + ":generateContent",
                    headers={"x-goog-api-key": GEMINI_KEY, "Content-Type": "application/json"},
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                    timeout=45)
            except Exception as ex:
                print("GEMINI ERROR", model, str(ex)[:120])
                time.sleep(5)
                continue
            if r.ok:
                try:
                    return r.json()["candidates"][0]["content"]["parts"][0]["text"]
                except Exception as ex:
                    print("GEMINI BAD RESPONSE", model, str(ex)[:120])
                    break
            print("GEMINI ERROR", model, r.status_code, r.text[:120].replace("\n", " "))
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(6 * (attempt + 1))
                continue
            break
    return None


def gemini_fa(title, excerpt, article):
    if not GEMINI_KEY:
        print("GEMINI: کلید تنظیم نشده")
        return None
    gl = "\n".join("%s = %s" % (k, v) for k, v in GLOSSARY.items())
    prompt = (
        "You are a professional anime news translator and editor. Based ONLY on the information "
        "below, write a Persian (Farsi) post for a Telegram channel about One Piece.\n"
        "- TITLE: natural, fluent Persian translation of the title.\n"
        "- SUMMARY: 2 to 3 COMPLETE Persian sentences (about 250 to 400 characters) summarizing the "
        "key point of the news. It must end with a full sentence. Never cut off mid-sentence and "
        "never end with '...'. If there is little information, write 1 complete sentence. "
        "Do not invent facts.\n"
        "- When a name from the glossary appears, use exactly the Persian form given; "
        "transliterate other names naturally. Keep chapter and episode numbers as digits.\n"
        "Output ONLY in this exact format:\n"
        "TITLE: <title>\nSUMMARY: <summary>\n\n"
        "Glossary:\n" + gl + "\n\n"
        "ENGLISH TITLE: " + title + "\n"
        "FEED EXCERPT: " + (excerpt or "") + "\n"
        "ARTICLE TEXT: " + (article or "")[:1800]
    )
    txt = gemini_call(prompt)
    if not txt:
        return None
    txt = txt.replace("**", "").strip()
    m = re.search(r"TITLE:\s*(.+?)\s*(?:\nSUMMARY:\s*(.*))?$", txt, re.S)
    if not m:
        print("GEMINI FORMAT?", txt[:150])
        return None
    return m.group(1).strip(), full_sentences((m.group(2) or "").strip(), 600)


def fetch_soup(url):
    """دریافت صفحه با کش تا هر لینک فقط یک بار دانلود بشه"""
    if not url or not url.startswith(("http://", "https://")):
        return None
    if url in _page_cache:
        return _page_cache[url]
    soup = None
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        if r.ok:
            soup = BeautifulSoup(r.text, "html.parser")
    except Exception:
        pass
    _page_cache[url] = soup
    return soup


def article_text(e):
    if "news.google.com" in e.link:
        return ""
    soup = fetch_soup(e.link)
    if soup is None:
        return ""
    parts = []
    d = (soup.find("meta", property="og:description")
         or soup.find("meta", attrs={"name": "description"}))
    if d and d.get("content"):
        parts.append(d["content"].strip())
    for p in soup.find_all("p"):
        t = p.get_text(" ", strip=True)
        if len(t) > 80:
            parts.append(t)
        if sum(len(x) for x in parts) > 1800:
            break
    return " ".join(parts)[:2000]


def esc(s):
    return html.escape(s or "", quote=False)


def clean(h):
    return BeautifulSoup(h or "", "html.parser").get_text(" ", strip=True)


def norm_text(s):
    """یکسان‌سازی خط تیره و فاصله‌ها برای تطبیق کلمات"""
    return re.sub(r"[-_/]+", " ", (s or "").lower())


def contains_word(text, words):
    """تطبیق کلمه/عبارت کامل تا مثلاً arc با search یا march اشتباه نشه"""
    for word in words:
        pattern = r"(?<![a-z0-9])" + r"\s+".join(re.escape(p) for p in word.split()) + r"s?(?![a-z0-9])"
        if re.search(pattern, text):
            return True
    return False


def is_relevant(title, summary):
    if ONE_PIECE_RE.search(title):
        return True
    return len(ONE_PIECE_RE.findall(summary)) >= 2


def categorize(title):
    t = norm_text(title)
    for i, (words, label, sp) in enumerate(CATS):
        if contains_word(t, words):
            return label, sp, (7 if sp else i + 2)
    return "📰 خبر", False, 6


def fresh(e, days=7):
    t = e.get("published_parsed") or e.get("updated_parsed")
    return (not t) or (time.time() - calendar.timegm(t) < days * 86400)


def is_dup(k, pool):
    nums = re.findall(r"\d+", k)
    for p in pool:
        if re.findall(r"\d+", p) != nums:
            continue
        sm = SequenceMatcher(None, k, p)
        if sm.real_quick_ratio() > 0.8 and sm.quick_ratio() > 0.8 and sm.ratio() > 0.8:
            return True
    return False


def real_link(link):
    if "bing.com/news/apiclick" in link:
        q = parse_qs(urlparse(link).query)
        if q.get("url"):
            return q["url"][0]
    return link


def load(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        if not r.ok:
            print("FEED HTTP", r.status_code, url[:70])
            return []
        entries = feedparser.parse(r.content).entries
        for e in entries:
            if e.get("link"):
                e["link"] = real_link(e["link"])
        print("FEED", r.status_code, len(entries), url[:70])
        return entries
    except Exception as ex:
        print("FEED ERROR", url[:70], ex)
        return []


def clean_image_url(url, base=None):
    if not url:
        return None
    url = html.unescape(str(url).strip())
    if base:
        url = urljoin(base, url)
    return url if url.startswith(("http://", "https://")) else None


def get_image(e):
    for key in ("media_content", "media_thumbnail"):
        for item in e.get(key) or []:
            u = clean_image_url(item.get("url"))
            if u:
                return u
    for enc in e.get("enclosures", []):
        if enc.get("type", "").startswith("image"):
            u = clean_image_url(enc.get("href") or enc.get("url"))
            if u:
                return u
    summary_soup = BeautifulSoup(e.get("summary", "") or "", "html.parser")
    img = summary_soup.find("img")
    if img:
        u = clean_image_url(img.get("src"), e.link)
        if u:
            return u
    if "news.google.com" not in e.link:
        soup = fetch_soup(e.link)
        if soup:
            for attrs in ({"property": "og:image"}, {"name": "twitter:image"}):
                tag = soup.find("meta", attrs=attrs)
                if tag and tag.get("content"):
                    u = clean_image_url(tag["content"], e.link)
                    if u:
                        return u
    return clean_image_url(e.get("news_image"))


def source_label(e):
    return urlparse(e.link).netloc.replace("www.", "")


def channel_link():
    """لینک یا شناسه‌ی کانال برای فوتر پست‌ها"""
    username = CHANNEL_USERNAME or (CHANNEL if CHANNEL.startswith("@") else "")
    if username:
        username = username.lstrip("@")
        return '<a href="https://t.me/%s">@%s</a>' % (username, esc(username))
    if CHANNEL:
        return "<code>%s</code>" % esc(CHANNEL)
    return ""


def post_footer(hashtags="#OnePiece #وان_پیس"):
    footer = "\n\n" + hashtags + "\n\n" + DIVIDER
    link = channel_link()
    if link:
        footer += "\n📣 کانال: " + link
    return footer


def news_item(e):
    title = e.title.strip()
    label, spoiler, prio = categorize(title)
    summary = clean(e.get("summary", ""))[:1000]
    if "news.google.com" in e.link or summary.lower().startswith(title.lower()[:30]):
        summary = ""
    key_t = "t:" + re.sub(r"\W+", "", title.lower())[:80]
    keys = [e.link, key_t]
    m = re.search(r"(chapter|episode|volume)\s*(\d{1,4})", title.lower())
    if m:
        keys.append("n:%s%s:%s" % (m.group(1), m.group(2), label))
    return {"raw": True, "title": title, "summary": summary, "label": label,
            "prio": prio, "spoiler": spoiler, "e": e, "keys": keys}


def build_text(it):
    global GEMINI_FAILED
    e = it["e"]
    excerpt = full_sentences(it["summary"], 500)
    article = article_text(e) if GEMINI_KEY else ""
    res = gemini_fa(it["title"], excerpt, article)
    if res is None and GEMINI_KEY and REQUIRE_GEMINI:
        GEMINI_FAILED = True
        print("ترجمه Gemini ناموفق بود؛ این بار پست نمی‌شود و اجرای بعدی دوباره امتحان می‌کند")
        return None
    print("ترجمه با:", "Gemini" if res else "ترجمه ماشینی")
    if res:
        title_fa, summ_fa = res
    else:
        title_fa = fa(it["title"])
        summ_fa = full_sentences(fa(excerpt), 600) if excerpt else ""
    if it["spoiler"]:
        title_html = "<tg-spoiler><b>" + esc(title_fa) + "</b></tg-spoiler>"
    else:
        title_html = "<b>" + esc(title_fa) + "</b>"
    link_html = '🔗 منبع: <a href="' + html.escape(e.link) + '">' + esc(source_label(e)) + "</a>"
    footer = post_footer()

    def render(summ):
        text = it["label"] + "\n\n" + title_html
        if summ:
            if it["spoiler"]:
                text += "\n\n<blockquote><tg-spoiler>" + esc(summ) + "</tg-spoiler></blockquote>"
            else:
                text += "\n\n<blockquote>" + esc(summ) + "</blockquote>"
        return text + "\n\n" + link_html + footer

    text = render(summ_fa)
    if len(text) > TG_LIMIT_CAPTION and summ_fa:
        budget = len(summ_fa) - (len(text) - TG_LIMIT_CAPTION) - 10
        trimmed = full_sentences(summ_fa, budget) if budget > 0 else ""
        text = render(trimmed)
    return text


def birthday_items(now):
    out = []
    footer = post_footer("#تولد_شخصیت #OnePiece #وان_پیس")
    for n in BDAYS.get((now.month, now.day), []):
        out.append({
            "text": "🎉 <b>تولد امروز</b>\n\n🎂 امروز تولد <b>" + esc(n) + "</b> است!" + footer,
            "prio": 0,
            "keys": ["bday:%d:%d-%d:%s" % (now.year, now.month, now.day, n)],
        })
    return out


def episode_item():
    q = ("query { Page(perPage:1) { airingSchedules(mediaId:21, notYetAired:false, sort:TIME_DESC) "
         "{ episode airingAt media { coverImage { extraLarge } } } } }")
    try:
        r = requests.post("https://graphql.anilist.co", json={"query": q}, timeout=15)
        r.raise_for_status()
        s = r.json()["data"]["Page"]["airingSchedules"][0]
        print("ANILIST آخرین قسمت:", s["episode"])
        if time.time() - s["airingAt"] > 3 * 86400:
            return None
        ep = s["episode"]
        text = ("📺 <b>قسمت جدید انیمه وان‌پیس</b>\n\n"
                "✅ قسمت <b>%d</b> منتشر شد!\n\n"
                '🔗 <a href="https://anilist.co/anime/21">مشاهده در AniList</a>' % ep
                + post_footer())
        return {
            "text": text,
            "prio": 1,
            "image": s["media"]["coverImage"]["extraLarge"],
            "keys": ["ep:%d" % ep],
        }
    except Exception as ex:
        print("ANILIST ERROR", ex)
        return None


def ani_character_image(char_id):
    q = "query ($id: Int) { Character(id: $id) { image { large } siteUrl } }"
    try:
        r = requests.post("https://graphql.anilist.co",
                          json={"query": q, "variables": {"id": char_id}}, timeout=15)
        r.raise_for_status()
        node = r.json()["data"]["Character"]
        img = clean_image_url(node["image"]["large"])
        if img:
            return img, node.get("siteUrl") or "https://anilist.co/character/%d" % char_id
    except Exception as ex:
        print("ANILIST CHARACTER ERROR", char_id, ex)
    return None, None


def character_hashtag(name):
    tag = re.sub(r"[^\w\u0600-\u06FF\u200c\s-]", "", name or "")
    tag = re.sub(r"[\u200c\s-]+", "_", tag).strip("_")
    return "#" + tag


def pinterest_image_urls(pins, limit=6):
    """استخراج لینک عکس‌های مناسب از نتایج جستجوی پینترست"""
    if limit <= 0:
        return []
    urls = []
    seen = set()
    for pin in pins or []:
        if not isinstance(pin, dict):
            continue
        if pin.get("is_video") or pin.get("type") not in (None, "pin"):
            continue
        images = pin.get("images") or {}
        url = None
        for size in ("736x", "orig", "474x"):
            item = images.get(size)
            if not isinstance(item, dict):
                continue
            candidate = clean_image_url(item.get("url"))
            if not candidate or not candidate.startswith("https://i.pinimg.com/"):
                continue
            if urlparse(candidate).path.lower().endswith((".jpg", ".jpeg", ".png")):
                url = candidate
                break
        if not url:
            continue
        stem = urlparse(url).path.rsplit("/", 1)[-1].split(".")[0]
        if stem in seen:
            continue
        seen.add(stem)
        urls.append(url)
        if len(urls) >= limit:
            break
    return urls


def pinterest_images(query, limit=6):
    """جستجوی پینترست و برگرداندن لینک مستقیم عکس‌ها"""
    if not query:
        return []
    source_url = "/search/pins/?q=" + url_quote(query, safe="")
    options = {
        "article": "",
        "appliedProductFilters": "---",
        "query": query,
        "scope": "pins",
        "auto_correction_disabled": "",
        "top_pin_id": "",
        "filters": "",
        "page_size": 25,
    }
    payload = {"options": options, "context": {}}
    api_headers = {
        "Accept": "application/json, text/javascript, */*, q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "X-Pinterest-AppState": "active",
        "X-Pinterest-PWS-Handler": "www/search/[scope].js",
        "Referer": "https://www.pinterest.com" + source_url,
    }
    for attempt in range(2):
        session = requests.Session()
        session.headers.update({
            "User-Agent": PINTEREST_UA,
            "Accept-Language": "en-US,en;q=0.9",
        })
        try:
            home = session.get("https://www.pinterest.com/", timeout=20)
            if not home.ok:
                print("PINTEREST HOME HTTP", home.status_code)
                continue
            headers = dict(api_headers)
            csrf = session.cookies.get("csrftoken")
            if csrf:
                headers["X-CSRFToken"] = csrf
            r = session.get(
                "https://www.pinterest.com/resource/BaseSearchResource/get/",
                params={
                    "source_url": source_url,
                    "data": json.dumps(payload, separators=(",", ":")),
                },
                headers=headers,
                timeout=20,
            )
            if not r.ok:
                print("PINTEREST API HTTP", r.status_code)
                continue
            data = r.json()
            results = (((data.get("resource_response") or {}).get("data") or {})
                       .get("results") or [])
            photos = pinterest_image_urls(results, limit)
            print("PINTEREST", len(photos), "عکس برای", query)
            return photos
        except Exception as ex:
            print("PINTEREST ERROR", str(ex)[:150])
        finally:
            session.close()
    return []


def character_item(now, seen):
    """هر روز یک شخصیت با آلبوم عکس‌های پینترست و کپشن کوتاه فارسی"""
    key = "char:%s" % now.strftime("%Y-%m-%d")
    if key in seen:
        return None
    char_id, fa_name, en_name, role, quote = CHARACTERS[
        now.date().toordinal() % len(CHARACTERS)]
    photos = pinterest_images("one piece " + en_name, limit=CHARACTERS_PER_DAY)
    if not photos:
        fallback, _ = ani_character_image(char_id)
        if fallback:
            photos = [fallback]
    if not photos:
        return None
    text = (
        "🏴‍☠️ <b>شخصیت امروز وان‌پیس</b>\n\n"
        "<b>" + esc(fa_name) + "</b> · <i>" + esc(en_name) + "</i>\n\n"
        "<blockquote>" + esc(role) + "\n"
        "💬 «" + esc(quote) + "»</blockquote>"
        + post_footer(character_hashtag(fa_name) + " #OnePiece #وان‌پیس")
    )
    return {"text": text, "prio": 1, "image": photos[0],
            "photos": photos[:10], "keys": [key]}


def telegram_api(method, payload, attempts=3):
    base = "https://api.telegram.org/bot" + TOKEN
    for attempt in range(attempts):
        try:
            r = requests.post(base + "/" + method, timeout=30, data=payload)
        except Exception as ex:
            print("TELEGRAM ERROR", method, str(ex)[:150])
            time.sleep(3 * (attempt + 1))
            continue
        print("TELEGRAM", method, r.status_code, r.text[:200])
        if r.ok:
            return True
        if r.status_code == 429:
            wait = 5 * (attempt + 1)
            try:
                wait = int(r.json()["parameters"]["retry_after"])
            except Exception:
                pass
            time.sleep(min(wait, 60))
            continue
        if r.status_code >= 500:
            time.sleep(3 * (attempt + 1))
            continue
        return False
    return False


def send(it, img):
    if it.get("raw"):
        text = build_text(it)
        if text is None:
            return False
        it["text"] = text
        it["raw"] = False
    text = it["text"]
    if len(text) > TG_LIMIT_TEXT:
        print("متن بلندتر از حد مجاز تلگرام است؛ ارسال نشد")
        return False
    photos = [p for p in (it.get("photos") or []) if p]
    if len(photos) >= 2 and len(text) <= TG_LIMIT_CAPTION:
        media = []
        for i, photo in enumerate(photos[:10]):
            entry = {"type": "photo", "media": photo}
            if i == 0:
                entry["caption"] = text
                entry["parse_mode"] = "HTML"
                if it.get("spoiler"):
                    entry["has_spoiler"] = True
            media.append(entry)
        if telegram_api("sendMediaGroup", {
                "chat_id": CHANNEL, "media": json.dumps(media)}):
            return True
    if img and len(text) <= TG_LIMIT_CAPTION:
        if telegram_api("sendPhoto", {
                "chat_id": CHANNEL, "photo": img,
                "caption": text, "parse_mode": "HTML",
                "has_spoiler": "true" if it.get("spoiler") else "false"}):
            return True
    return telegram_api("sendMessage", {
        "chat_id": CHANNEL, "text": text, "parse_mode": "HTML",
        "link_preview_options": json.dumps({"is_disabled": True})})


def load_seen(path):
    if not os.path.exists(path):
        return set()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return {str(x) for x in data}
        print("SEEN FILE FORMAT?")
    except Exception as ex:
        print("SEEN LOAD ERROR", ex)
    return set()


def save_seen(path, seen):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sorted(seen), f, ensure_ascii=False)
    os.replace(tmp, path)


def main():
    if not TOKEN or not CHANNEL:
        raise SystemExit("BOT_TOKEN و CHANNEL_ID باید تنظیم شده باشند")

    seen = load_seen(SEEN_FILE)
    now = datetime.now(ZoneInfo("Asia/Tehran"))
    items = birthday_items(now)
    ep = episode_item()
    if ep:
        items.append(ep)
    char = character_item(now, seen)
    if char:
        items.append(char)

    queued = set()
    pool = [s for s in seen if s.startswith("t:")]
    for url in FEEDS:
        entries = load(url)
        st = {"irrelevant": 0, "blocked_or_old": 0, "dup_or_seen": 0, "ok": 0}
        for e in entries:
            if not e.get("title") or not e.get("link"):
                continue
            tl = norm_text(e.title)
            summ = norm_text(clean(e.get("summary", "")))
            if not is_relevant(tl, summ):
                st["irrelevant"] += 1
                continue
            if contains_word(tl, BLOCK) or not fresh(e):
                st["blocked_or_old"] += 1
                continue
            it = news_item(e)
            if any(k in seen or k in queued for k in it["keys"]) or is_dup(it["keys"][1], pool):
                st["dup_or_seen"] += 1
                continue
            queued.update(it["keys"])
            pool.append(it["keys"][1])
            items.append(it)
            st["ok"] += 1
        print("STAT", url[:50], st)

    items = [i for i in items if not any(k in seen for k in i["keys"])]
    items.sort(key=lambda x: x["prio"])
    print("تعداد خبر آماده:", len(items))

    posted = 0
    noimg = []
    for it in items[:15]:
        if posted >= MAX_POSTS:
            break
        img = it.get("image") or (get_image(it["e"]) if it.get("e") else None)
        if REQUIRE_IMAGE and not img and it["prio"] >= 2:
            noimg.append(it)
            print("بدون عکس:", it["keys"][0][:80])
            continue
        if send(it, img):
            seen.update(it["keys"])
            posted += 1
        elif GEMINI_FAILED:
            break

    if posted == 0 and FALLBACK_NO_IMAGE and not GEMINI_FAILED:
        for it in noimg:
            if it["spoiler"]:
                continue
            if send(it, None):
                seen.update(it["keys"])
                posted += 1
            elif GEMINI_FAILED:
                break
            if posted >= MAX_POSTS:
                break

    save_seen(SEEN_FILE, seen)
    print("تعداد پست ارسال‌شده:", posted)


if __name__ == "__main__":
    main()
