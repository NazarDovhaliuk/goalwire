import os
import re
import json
import time
import urllib.request
import xml.etree.ElementTree as ET

BOT_TOKEN = os.environ.get("BOT_TOKEN")
CHANNEL_ID = os.environ.get("CHANNEL_ID")

RSS_FEEDS = {
    "BBC Sport": "https://feeds.bbci.co.uk/sport/football/rss.xml",
    "Sky Sports": "https://www.skysports.com/rss/12040",
    "ESPN FC": "https://www.espn.com/espn/rss/soccer/news",
}

HISTORY_FILE = "posted_news.json"

DIRECT_KEYWORDS = [
    "Premier League", "EPL",
    "Arsenal", "Aston Villa", "Bournemouth", "Brentford", "Brighton",
    "Burnley", "Chelsea", "Crystal Palace", "Everton", "Fulham",
    "Leeds", "Liverpool", "Manchester City", "Man City",
    "Manchester United", "Man Utd", "Man United", "Newcastle",
    "Nottingham Forest", "Sunderland", "Tottenham", "Spurs",
    "West Ham", "Wolverhampton", "Wolves",
    "Wrexham", "Leicester",
    "Real Madrid", "Barcelona", "Atletico Madrid", "Atlético Madrid",
    "Inter Milan", "Inter", "AC Milan", "Milan", "Juventus", "Juve",
    "AS Roma", "Roma", "Como", "Napoli", "Lazio", "Atalanta",
    "Bayern Munich", "Bayern", "Borussia Dortmund", "Dortmund",
    "Paris Saint-Germain", "Paris St-Germain", "PSG",
    "Champions League", "UEFA Super Cup",
    "World Cup", "Euro 2028", "European Championship",
    "Finalissima", "Club World Cup", "Intercontinental Cup",
    "Community Shield", "Supercopa de España", "Spanish Super Cup",
    "Supercoppa Italiana", "Italian Super Cup",
    "DFL-Supercup", "German Super Cup",
    "Trophée des Champions", "French Super Cup",
    "Cristiano Ronaldo", "Ronaldo", "Lionel Messi", "Messi",
    "Neymar", "Karim Benzema", "Benzema", "Sadio Mane", "Sadio Mané",
    "Victor Osimhen", "Osimhen", "Son Heung-min", "Heung-Min Son",
    "Carlo Ancelotti", "Ancelotti", "Thomas Tuchel", "Tuchel",
    "Zinedine Zidane", "Zidane", "Mauricio Pochettino", "Pochettino",
    "Simone Inzaghi", "Pep Guardiola", "Guardiola",
    "Jurgen Klopp", "Jürgen Klopp", "Klopp", "Antonio Conte",
    "Ballon d'Or", "FIFA The Best", "Golden Boot", "Golden Boy",
    "Deadline Day", "transfer record", "world record fee",
    "sacked", "appointed manager", "new manager", "resigns",
    "FIFA rule", "IFAB", "UEFA", "Financial Fair Play", "FFP", "PSR",
    "points deduction"
]

CONDITIONAL_RULES = [
    {
        "group_a": ["Copa America", "Copa América"],
        "group_b": ["Argentina", "Brazil", "Uruguay"]
    },
    {
        "group_a": ["Nations League"],
        "group_b": [
            "League A", "play-off", "playoff", "relegation",
            "quarter-final", "semi-final", "final", "knockout",
            "Spain", "France", "Germany", "Portugal", "Italy",
            "Netherlands", "England", "Croatia", "Belgium"
        ]
    },
    {
        "group_a": ["AFCON", "Africa Cup of Nations", "Asian Cup"],
        "group_b": [
            "last 16", "round of 16", "quarter-final", "semi-final",
            "final", "knockout"
        ]
    }
]

EXCLUDE_KEYWORDS = [
    "Women's", "WSL", "Lionesses", "cricket", "rugby", "tennis", "Formula 1", "F1"
]


def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history[-500:], f, ensure_ascii=False, indent=2)


def contains_word(text, keyword):
    pattern = r"(?<![A-Za-zÀ-ÿ])" + re.escape(keyword) + r"(?![A-Za-zÀ-ÿ])"
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def matches_any(text, keywords):
    return any(contains_word(text, kw) for kw in keywords)


def is_relevant(title, description):
    full_text = f"{title} {description}"
    if matches_any(full_text, EXCLUDE_KEYWORDS):
        return False
    if matches_any(full_text, DIRECT_KEYWORDS):
        return True
    for rule in CONDITIONAL_RULES:
        if matches_any(full_text, rule["group_a"]) and matches_any(full_text, rule["group_b"]):
            return True
    return False


def extract_image(item):
    for elem in item.iter():
        tag = elem.tag.split("}")[-1]
        if tag in ("thumbnail", "content", "enclosure"):
            url = elem.attrib.get("url", "")
            if url and any(ext in url.lower() for ext in (".jpg", ".jpeg", ".png", ".webp", "ichef.bbci.co.uk", "e0.365dm.com", "a.espncdn.com")):
                return url.replace("240", "976")
    return None


def pick_emojis(text):
    t = text.lower()
    if any(w in t for w in ("transfer", "sign", "bid", "deal", "loan", "clause")):
        return "🔄", "💰"
    if any(w in t for w in ("sacked", "resign", "appointed", "fired", "exit")):
        return "🚨", "👀"
    if any(w in t for w in ("injury", "injured", "ruled out", "surgery", "blow")):
        return "🤕", "😬"
    if any(w in t for w in ("win", "beat", "thrash", "victory", "goal", "hat-trick", "comeback")):
        return "🔥", "⚽"
    if any(w in t for w in ("lose", "defeat", "crash out", "eliminated", "brutal", "shock")):
        return "😳", "📉"
    if any(w in t for w in ("trophy", "final", "champion", "ballon d'or", "award", "winner")):
        return "🏆", "✨"
    return "⚽", "👀"


def format_caption(title, description):
    e1, e2 = pick_emojis(f"{title} {description}")
    clean = re.sub(r"\s+", " ", description).strip()
    sentences = re.split(r"(?<=[.!?])\s+", clean)
    body = ""
    for s in sentences:
        if len(body) + len(s) + 1 <= 220:
            body = f"{body} {s}".strip()
        else:
            break
    if not body:
        body = clean[:200].rsplit(" ", 1)[0] + "..."
    return f"<b>{title}</b> {e1}\n\n{body} {e2}"


def send_telegram_post(caption, image_url=None):
    if image_url:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
        payload = {
            "chat_id": CHANNEL_ID,
            "photo": image_url,
            "caption": caption,
            "parse_mode": "HTML"
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status == 200:
                    return True
        except Exception as e:
            print(f"Photo send failed, falling back to text: {e}")

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHANNEL_ID,
        "text": caption,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status == 200
    except Exception as e:
        print(f"Message send error: {e}")
        return False


def fetch_and_process():
    if not BOT_TOKEN or not CHANNEL_ID:
        print("Missing BOT_TOKEN or CHANNEL_ID.")
        return

    history = load_history()
    new_posts = 0

    for source_name, feed_url in RSS_FEEDS.items():
        try:
            req = urllib.request.Request(feed_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as response:
                xml_data = response.read()

            root = ET.fromstring(xml_data)
            items = root.findall(".//item")

            for item in reversed(items[:15]):
                title_el = item.find("title")
                link_el = item.find("link")
                desc_el = item.find("description")

                if title_el is None or link_el is None:
                    continue

                title = (title_el.text or "").strip()
                link = (link_el.text or "").strip()
                desc = (desc_el.text or "").strip() if desc_el is not None else ""
                clean_desc = re.sub(r"<[^>]+>", "", desc).strip()

                if not link or link in history:
                    continue

                if is_relevant(title, clean_desc):
                    image_url = extract_image(item)
                    caption = format_caption(title, clean_desc)
                    if send_telegram_post(caption, image_url):
                        history.append(link)
                        new_posts += 1
                        time.sleep(1.5)

        except Exception as e:
            print(f"Feed error ({source_name}): {e}")

    save_history(history)
    print(f"Done. Published: {new_posts}")


if __name__ == "__main__":
    fetch_and_process()
