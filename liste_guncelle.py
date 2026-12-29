import concurrent.futures
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path
import threading

IPTV_ORG_TR_M3U = "https://iptv-org.github.io/iptv/countries/tr.m3u"
IPTV_ORG_CHANNELS_API = "https://iptv-org.github.io/api/channels.json"
IPTV_ORG_LOGOS_API = "https://iptv-org.github.io/api/logos.json"

OUTPUT_DIR = Path(__file__).resolve().parent

TV_USER_AGENT = (
    "Mozilla/5.0 (SMART-TV; LINUX; Tizen 7.0) "
    "AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/5.0 TV Safari/537.36"
)
WEB_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE

# Aynı CDN sunucusuna aynı anda çok fazla istek atıp engellenmemek için (ör. ercdn.net)
HOST_LOCKS_GUARD = threading.Lock()
HOST_SEMAPHORES: dict[str, threading.Semaphore] = defaultdict(lambda: threading.Semaphore(2))


def get_host_semaphore(url: str) -> threading.Semaphore:
    host = urllib.parse.urlparse(url).netloc.lower()
    with HOST_LOCKS_GUARD:
        return HOST_SEMAPHORES[host]

M3U8_REGEX = re.compile(r'https?:\\?/\\?/[^"\'\s<>\\]+\.m3u8[^"\'\s<>\\]*')

# Resmi canlı yayın sayfaları: Her çalışmada taze token (st, e, sid, app) çekilir
OFFICIAL_LIVE_PAGES = [
    {
        "name": "NOW",
        "tvg_id": "NOW.tr@SD",
        "tvg_logo": "https://i.imgur.com/5EYjWK7.png",
        "raw_group": "General",
        "page_url": "https://www.nowtv.com.tr/canli-yayin",
    },
    {
        "name": "Kanal D",
        "tvg_id": "KanalD.tr@SD",
        "tvg_logo": "https://i.imgur.com/9o1atM6.png",
        "raw_group": "General",
        "page_url": "https://www.kanald.com.tr/canli-yayin",
    },
    {
        "name": "Teve2",
        "tvg_id": "Teve2.tr@SD",
        "tvg_logo": "https://i.imgur.com/6wX3t4B.png",
        "raw_group": "General",
        "page_url": "https://www.teve2.com.tr/canli-yayin",
    },
    {
        "name": "CNN Türk",
        "tvg_id": "CNNTurk.tr@SD",
        "tvg_logo": "https://upload.wikimedia.org/wikipedia/commons/thumb/5/59/CNN_T%C3%BCrk_logo.svg/960px-CNN_T%C3%BCrk_logo.svg.png",
        "raw_group": "News",
        "page_url": "https://www.cnnturk.com/canli-yayin",
    },
    {
        "name": "Show TV",
        "tvg_id": "ShowTV.tr@SD",
        "tvg_logo": "https://i.imgur.com/1l7SCCu.png",
        "raw_group": "General",
        "page_url": "https://www.showtv.com.tr/canli-yayin",
    },
    {
        "name": "Habertürk TV",
        "tvg_id": "HaberturkTV.tr@SD",
        "tvg_logo": "https://i.imgur.com/6Tw3rUp.png",
        "raw_group": "News",
        "page_url": "https://www.haberturk.com/canliyayin",
    },
    {
        "name": "HT Spor",
        "tvg_id": "HTSporTV.tr@SD",
        "tvg_logo": "https://www.htspor.com/images/manifest/social-share-logo.png",
        "raw_group": "Sports",
        "page_url": "https://www.htspor.com/canli-yayin",
    },
    {
        "name": "TV8",
        "tvg_id": "TV8.tr@SD",
        "tvg_logo": "https://upload.wikimedia.org/wikipedia/tr/thumb/6/68/Tv8_Yeni_Logo.png/960px-Tv8_Yeni_Logo.png",
        "raw_group": "General",
        "page_url": "https://www.tv8.com.tr/canli-yayin",
    },
    {
        "name": "Kral Pop TV",
        "tvg_id": "KralPopTV.tr@SD",
        "tvg_logo": "https://i.imgur.com/ch365lh.png",
        "raw_group": "Music",
        "page_url": "https://www.kralmuzik.com.tr/tv/kral-pop-tv",
        "url_filter": "kralpop",
    },
]

# Resmi CDN / ek aday yayınlar
EXTRA_OFFICIAL_CANDIDATES = [
    {
        "tvg_id": "TRTSpor.tr@SD",
        "tvg_logo": "https://i.imgur.com/6tv0zxh.png",
        "raw_group": "Sports",
        "name": "TRT Spor",
        "raw_name": "TRT Spor (1080p) [Official]",
        "url": "https://trt.daioncdn.net/trtspor/master.m3u8?app=web&platform=trtspor",
        "user_agent": "",
        "referrer": "",
        "vlc_opts": [],
        "official_bonus": 25,
    },
    {
        "tvg_id": "StarTV.tr@SD",
        "tvg_logo": "https://i.imgur.com/9O3DHRB.png",
        "raw_group": "General",
        "name": "Star TV",
        "raw_name": "Star TV (1080p) [Official]",
        "url": "https://dogus.daioncdn.net/startv/startv.m3u8?app=a20ac41e-bdc3-4aa1-934d-26b484480ac9&ce=3",
        "user_agent": "",
        "referrer": "",
        "vlc_opts": [],
        "official_bonus": 25,
    },
    {
        "tvg_id": "TV85.tr@SD",
        "tvg_logo": "https://i.imgur.com/V7p1yG4.png",
        "raw_group": "Sports",
        "name": "TV8,5",
        "raw_name": "TV8,5 (1080p) [Official]",
        "url": "https://tv8.daioncdn.net/tv8bucuk/tv8bucuk.m3u8?app=tv8bucuk_web&ce=3",
        "user_agent": "",
        "referrer": "",
        "vlc_opts": [],
        "official_bonus": 25,
    },
]

PRETTY_NAMES = {
    "atv": "ATV",
    "kanal d": "Kanal D",
    "show tv": "Show TV",
    "star tv": "Star TV",
    "now": "NOW",
    "tv8": "TV8",
    "tv8,5": "TV8,5",
    "tv8.5": "TV8,5",
    "kanal 7": "Kanal 7",
    "kanal 7 avrupa": "Kanal 7 Avrupa",
    "beyaz tv": "Beyaz TV",
    "360": "360",
    "tv 4": "TV4",
    "tv4": "TV4",
    "a2tv": "A2",
    "teve2": "Teve2",
    "dmax": "DMAX",
    "tlc": "TLC",
    "cnbc-e": "CNBC-e",
    "trt 1": "TRT 1",
    "trt 2": "TRT 2",
    "trt turk": "TRT Türk",
    "trt avaz": "TRT Avaz",
    "trt kurdi": "TRT Kurdî",
    "trt genc": "TRT Genç",
    "euro d": "Euro D",
    "eurostar": "EuroStar",
    "show turk": "Show Türk",
    "trt haber": "TRT Haber",
    "ntv": "NTV",
    "cnn turk": "CNN Türk",
    "haberturk tv": "Habertürk TV",
    "haberturk": "Habertürk TV",
    "halk tv": "Halk TV",
    "sozcu tv": "Sözcü TV",
    "a haber": "A Haber",
    "tgrt haber": "TGRT Haber",
    "haber global": "Haber Global",
    "bloomberg ht": "Bloomberg HT",
    "ekoturk": "Ekotürk",
    "24 tv": "24 TV",
    "a para": "A Para",
    "a news": "A News",
    "flash haber tv": "Flash Haber TV",
    "benguturk tv": "Bengütürk TV",
    "tbmm tv": "TBMM TV",
    "tele 1": "Tele 1",
    "krt": "KRT TV",
    "trt spor": "TRT Spor",
    "trt spor yildiz": "TRT Spor Yıldız",
    "a spor": "A Spor",
    "htspor tv": "HT Spor",
    "ht spor": "HT Spor",
    "tivibu spor": "Tivibu Spor",
    "fb tv": "FB TV",
    "tjk tv": "TJK TV",
    "trt belgesel": "TRT Belgesel",
    "trt eba": "TRT EBA",
    "ciftci tv": "Çiftçi TV",
    "agro tv": "Agro TV",
    "trt muzik": "TRT Müzik",
    "kral pop tv": "Kral Pop TV",
    "powerturk tv": "PowerTürk TV",
    "powerturk akustik": "PowerTürk Akustik",
    "powerturk slow": "PowerTürk Slow",
    "powerturk taptaze": "PowerTürk Taptaze",
    "power tv": "Power TV",
    "dream turk": "Dream Türk",
    "med muzik": "Med Müzik",
    "radyo gunes": "Radyo Güneş",
    "number 1 ask": "Number1 Aşk",
    "number 1 damar": "Number1 Damar",
    "number 1 dance": "Number1 Dance",
    "number 1 tv": "Number1 TV",
    "trt cocuk": "TRT Çocuk",
    "trt diyanet cocuk": "TRT Diyanet Çocuk",
    "minika cocuk": "Minika Çocuk",
    "minika go": "MinikaGO",
    "cartoon network": "Cartoon Network",
    "spacetoon turkey": "Spacetoon Türkiye",
    "diyanet tv": "Diyanet TV",
    "lalegul tv": "Lalegül TV",
}


def to_ascii_key(text: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜîÎ", "cgiosuCGIOSUiI")
    return re.sub(r"\s+", " ", text.translate(tr_map)).strip().lower()


def extract_extinf_title(line: str) -> str:
    in_quotes = False
    for idx, ch in enumerate(line):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == "," and not in_quotes:
            return line[idx + 1 :].strip()
    return line.rsplit(",", 1)[-1].strip()


def clean_channel_name(raw_name: str) -> str:
    name = re.sub(r"\s*\[[^\]]*\]", "", raw_name)
    name = re.sub(r"\s*\(\d+p\)", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\s*\((?:Turkiye|Türkiye|Turkey)\)", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\s+(?:SD|HD|FHD|UHD)$", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\s+", " ", name).strip()

    ascii_k = to_ascii_key(name)
    if ascii_k in PRETTY_NAMES:
        return PRETTY_NAMES[ascii_k]
    return name or raw_name


def fetch_url(url: str, timeout: int = 12, user_agent: str = TV_USER_AGENT) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
        return resp.read()


def scrape_official_page(cfg: dict) -> list[dict]:
    """Kanalın resmi canlı yayın sayfasından taze token'lı .m3u8 adreslerini çeker."""
    results = []
    try:
        html = fetch_url(cfg["page_url"], timeout=12, user_agent=WEB_USER_AGENT).decode(
            "utf-8", errors="ignore"
        )
        raw_matches = M3U8_REGEX.findall(html)
        seen = set()
        for raw_u in raw_matches:
            u = raw_u.replace("\\/", "/").replace("\\u0026", "&").replace("&amp;", "&")
            u = re.sub(r"(?<!:)//+", "/", u)
            if "url_filter" in cfg and cfg["url_filter"].lower() not in u.lower():
                continue
            if u in seen:
                continue
            seen.add(u)
            results.append(
                {
                    "tvg_id": cfg["tvg_id"],
                    "tvg_logo": cfg["tvg_logo"],
                    "raw_group": cfg["raw_group"],
                    "name": cfg["name"],
                    "raw_name": f"{cfg['name']} (1080p) [OfficialFresh]",
                    "url": u,
                    "user_agent": "",
                    "referrer": "",
                    "vlc_opts": [],
                    "official_bonus": 40,
                }
            )
    except Exception:
        pass
    return results


def parse_m3u(content: str) -> list[dict]:
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    entries = []
    current = None

    for line in lines:
        if line.startswith("#EXTINF:"):
            tvg_id = re.search(r'tvg-id="([^"]*)"', line)
            tvg_logo = re.search(r'tvg-logo="([^"]*)"', line)
            group_title = re.search(r'group-title="([^"]*)"', line)
            user_agent = re.search(r'http-user-agent="([^"]*)"', line)
            referrer = re.search(r'http-referrer="([^"]*)"', line)
            raw_name = extract_extinf_title(line)
            name = clean_channel_name(raw_name)

            current = {
                "tvg_id": tvg_id.group(1) if tvg_id else "",
                "tvg_logo": tvg_logo.group(1) if tvg_logo else "",
                "raw_group": group_title.group(1) if group_title else "",
                "name": name,
                "raw_name": raw_name,
                "user_agent": user_agent.group(1) if user_agent else "",
                "referrer": referrer.group(1) if referrer else "",
                "vlc_opts": [],
                "official_bonus": 0,
            }
        elif line.startswith("#EXTVLCOPT:") and current is not None:
            current["vlc_opts"].append(line)
        elif not line.startswith("#") and current is not None:
            current["url"] = line
            entries.append(current)
            current = None

    return entries


def check_stream(entry: dict, timeout: int = 8) -> tuple[dict, bool, str]:
    url = entry["url"]
    headers = {"User-Agent": entry.get("user_agent") or TV_USER_AGENT}
    if entry.get("referrer"):
        headers["Referer"] = entry["referrer"]

    for opt in entry.get("vlc_opts", []):
        if "http-user-agent=" in opt:
            headers["User-Agent"] = opt.split("http-user-agent=", 1)[1]
        elif "http-referrer=" in opt:
            headers["Referer"] = opt.split("http-referrer=", 1)[1]

    sem = get_host_semaphore(url)
    for attempt in range(2):
        if attempt > 0:
            time.sleep(1.0)
        try:
            with sem:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(
                    req, timeout=timeout + attempt * 4, context=SSL_CTX
                ) as resp:
                    status = getattr(resp, "status", 200)
                    if status >= 400:
                        return entry, False, f"HTTP {status}"
                    ctype = (resp.headers.get("Content-Type") or "").lower()
                    sample = resp.read(512)
            text_sample = sample.decode("utf-8", errors="ignore")
            if (
                "#EXTM3U" in text_sample
                or "mpegurl" in ctype
                or "video/" in ctype
                or "octet-stream" in ctype
                or url.lower().endswith((".m3u8", ".ts", ".mpd"))
            ):
                if "<html" in text_sample.lower() and "#EXTM3U" not in text_sample:
                    return entry, False, "HTML page"
                return entry, True, "OK"
            return entry, False, f"Unexpected: {ctype}"
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 502, 503, 504) and attempt == 0:
                continue
            return entry, False, f"HTTP {exc.code}"
        except Exception as exc:
            if attempt == 1:
                return entry, False, str(exc)
    return entry, False, "Timeout"


CATEGORY_MAP = {
    "news": "Haber",
    "business": "Haber",
    "sports": "Spor",
    "music": "Müzik",
    "kids": "Çocuk",
    "animation": "Çocuk",
    "documentary": "Belgesel & Kültür",
    "education": "Belgesel & Kültür",
    "culture": "Belgesel & Kültür",
    "science": "Belgesel & Kültür",
    "travel": "Belgesel & Kültür",
    "outdoor": "Belgesel & Kültür",
    "religious": "Dini",
    "movies": "Sinema & Eğlence",
    "series": "Sinema & Eğlence",
    "entertainment": "Sinema & Eğlence",
    "lifestyle": "Sinema & Eğlence",
}

PRIORITY_GROUPS = {
    "Ulusal": [
        "TRT 1",
        "ATV",
        "Kanal D",
        "Show TV",
        "Star TV",
        "NOW",
        "TV8",
        "TV8,5",
        "Kanal 7",
        "Teve2",
        "Beyaz TV",
        "360",
        "TV4",
        "A2",
        "TLC",
        "DMAX",
        "CNBC-e",
        "TRT 2",
        "TRT Türk",
        "TRT Avaz",
        "TRT Kurdî",
        "Euro D",
        "EuroStar",
        "Show Türk",
        "Kanal 7 Avrupa",
    ],
    "Haber": [
        "TRT Haber",
        "NTV",
        "CNN Türk",
        "Habertürk TV",
        "Halk TV",
        "Sözcü TV",
        "A Haber",
        "Haber Global",
        "TGRT Haber",
        "Bloomberg HT",
        "Ekotürk",
        "A Para",
        "24 TV",
        "KRT TV",
        "Tele 1",
        "Flash Haber TV",
        "Bengütürk TV",
        "TBMM TV",
        "A News",
        "DHA",
    ],
    "Spor": [
        "TRT Spor",
        "TRT Spor Yıldız",
        "A Spor",
        "HT Spor",
        "Tivibu Spor",
        "FB TV",
        "TJK TV",
    ],
    "Belgesel & Kültür": [
        "TRT Belgesel",
        "TRT EBA",
        "Agro TV",
        "Çiftçi TV",
    ],
    "Müzik": [
        "TRT Müzik",
        "Kral Pop TV",
        "PowerTürk TV",
        "Dream Türk",
        "Number1 TV",
        "Power TV",
        "PowerTürk Akustik",
        "PowerTürk Slow",
        "PowerTürk Taptaze",
        "Number1 Aşk",
        "Number1 Damar",
        "Number1 Dance",
        "Power Love",
        "Power Dance",
    ],
    "Çocuk": [
        "TRT Çocuk",
        "MinikaGO",
        "Minika Çocuk",
        "Cartoon Network",
        "Spacetoon Türkiye",
        "TRT Diyanet Çocuk",
    ],
}

GROUP_ORDER = [
    "Ulusal",
    "Haber",
    "Spor",
    "Belgesel & Kültür",
    "Müzik",
    "Çocuk",
    "Sinema & Eğlence",
    "Dini",
    "Yerel & Diğer",
]


def classify_channel(entry: dict, meta_by_id: dict) -> tuple[str, int]:
    key = to_ascii_key(entry["name"])

    for grp, plist in PRIORITY_GROUPS.items():
        for idx, item in enumerate(plist):
            if key == to_ascii_key(item):
                return grp, idx

    if any(k in key for k in ["haber", "news", "ekonomi", "finans"]):
        return "Haber", 100
    if any(k in key for k in ["spor", "sport", "tjk"]):
        return "Spor", 100
    if any(k in key for k in ["muzik", "music", "radyo", "power", "number 1", "number1"]):
        return "Müzik", 100
    if any(k in key for k in ["cocuk", "kids", "minika", "cartoon"]):
        return "Çocuk", 100
    if any(k in key for k in ["belgesel", "tarim", "ciftci", "agro"]):
        return "Belgesel & Kültür", 100

    tvg_id = entry.get("tvg_id", "")
    raw_group = (entry.get("raw_group") or "").lower()
    cats = []
    if tvg_id and tvg_id in meta_by_id:
        cats.extend(meta_by_id[tvg_id].get("categories", []))
    if raw_group:
        cats.extend([g.strip() for g in raw_group.split(";")])

    for c in cats:
        c_low = c.lower()
        if c_low in CATEGORY_MAP:
            return CATEGORY_MAP[c_low], 150

    return "Yerel & Diğer", 300


def write_playlist(path: Path, entries: list[dict]) -> None:
    lines = ['#EXTM3U url-tvg="https://iptv-org.github.io/epg/guides/tr.xml"']
    for e in entries:
        attrs = []
        if e["tvg_id"]:
            attrs.append(f'tvg-id="{e["tvg_id"]}"')
        attrs.append(f'tvg-name="{e["name"]}"')
        if e["tvg_logo"]:
            attrs.append(f'tvg-logo="{e["tvg_logo"]}"')
        attrs.append(f'group-title="{e["group"]}"')
        lines.append(f"#EXTINF:-1 {' '.join(attrs)},{e['name']}")
        for opt in e.get("vlc_opts", []):
            lines.append(opt)
        lines.append(e["url"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    print("1) Resmi TV sitelerinden taze güvenlik anahtarlı (token) yayınlar çekiliyor...")
    fresh_official_entries = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        for res in pool.map(scrape_official_page, OFFICIAL_LIVE_PAGES):
            fresh_official_entries.extend(res)
    print(f"   -> Resmi sitelerden {len(fresh_official_entries)} canlı aday link çekildi.")

    print("2) iptv-org Türkiye listesi ve kanal bilgileri indiriliyor...")
    raw_m3u = fetch_url(IPTV_ORG_TR_M3U, timeout=15).decode("utf-8", errors="replace")

    meta_by_id = {}
    logos_by_id = {}
    try:
        channels_data = json.loads(fetch_url(IPTV_ORG_CHANNELS_API, timeout=20).decode("utf-8"))
        for ch in channels_data:
            if ch.get("country") == "TR":
                meta_by_id[ch["id"]] = ch

        logos_data = json.loads(fetch_url(IPTV_ORG_LOGOS_API, timeout=20).decode("utf-8"))
        for lg in logos_data:
            cid = lg.get("channel")
            if cid in meta_by_id and cid not in logos_by_id and lg.get("url"):
                logos_by_id[cid] = lg["url"]
    except Exception as exc:
        print(f"   (Uyarı: Ek meta veri alınamadı: {exc})")

    entries = fresh_official_entries + EXTRA_OFFICIAL_CANDIDATES + parse_m3u(raw_m3u)
    print(f"3) Toplam {len(entries)} yayın adayı canlı test ediliyor...")

    working = []
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
        futures = [pool.submit(check_stream, entry) for entry in entries]
        for fut in concurrent.futures.as_completed(futures):
            entry, ok, _ = fut.result()
            if ok:
                working.append(entry)
            else:
                failed += 1

    print(f"   -> Çalışan yayın: {len(working)} | Süresi dolmuş/elenen: {failed}")

    # Aynı kanal için en kaliteli ve en taze resmi linki seç
    best_by_name: dict[str, dict] = {}
    for entry in working:
        key = to_ascii_key(entry["name"])
        score = entry.get("official_bonus", 0)
        raw_n = entry["raw_name"].lower()
        if "1440p" in raw_n or "1080p" in raw_n:
            score += 30
        elif "720p" in raw_n:
            score += 20
        if "not 24/7" not in raw_n and "geo-blocked" not in raw_n:
            score += 15
        if entry["url"].startswith("https://"):
            score += 5
        entry["_score"] = score

        if key not in best_by_name or score > best_by_name[key]["_score"]:
            best_by_name[key] = entry

    deduped = list(best_by_name.values())

    for entry in deduped:
        tvg_id = entry.get("tvg_id", "")
        if not entry["tvg_logo"] and tvg_id in logos_by_id:
            entry["tvg_logo"] = logos_by_id[tvg_id]
        group, rank = classify_channel(entry, meta_by_id)
        entry["group"] = group
        entry["rank"] = rank

    deduped.sort(
        key=lambda e: (
            GROUP_ORDER.index(e["group"]) if e["group"] in GROUP_ORDER else 99,
            e["rank"],
            to_ascii_key(e["name"]),
        )
    )

    full_path = OUTPUT_DIR / "turkiye_iptv.m3u"
    compact_path = OUTPUT_DIR / "turkiye_ulusal_ozet.m3u"
    compact_entries = [e for e in deduped if e["group"] != "Yerel & Diğer"]

    write_playlist(full_path, deduped)
    write_playlist(compact_path, compact_entries)

    group_counts: dict[str, int] = {}
    for e in deduped:
        group_counts[e["group"]] = group_counts.get(e["group"], 0) + 1

    print("\n=== OLUŞTURULAN LİSTE ÖZETİ ===")
    for g in GROUP_ORDER:
        if g in group_counts:
            print(f"  - {g}: {group_counts[g]} kanal")
    print(f"\nTam Liste ({len(deduped)} kanal): {full_path}")
    print(f"Özet Liste ({len(compact_entries)} ana kanal): {compact_path}")


if __name__ == "__main__":
    main()
