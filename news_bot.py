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


def format_summary(text, max_len=240):
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_len:
        return text
    sentences = re.split(r"(?<=[.!?])\s+", text)
    summary = ""
    for s in sentences:
        if len(summary) + len(s) + 1 <= max_len:
            summary = f"{summary} {s}".strip()
        else:
            break
    return summary if summary else text[:max_len].rsplit(" ", 1)[0] + "..."


def send_telegram_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHANNEL_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status == 200
    except Exception as e:
        print(f"Telegram send error: {e}")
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
                    summary = format_summary(clean_desc)
                    message = (
                        f"⚽ <b>{title}</b>\n\n"
                        f"{summary}\n\n"
                        f"<i>— {source_name}</i>"
                    )
                    if send_telegram_message(message):
                        history.append(link)
                        new_posts += 1
                        time.sleep(1.5)

        except Exception as e:
            print(f"Feed error ({source_name}): {e}")

    save_history(history)
    print(f"Done. Published: {new_posts}")


if __name__ == "__main__":
    fetch_and_process()
