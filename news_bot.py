import os
import re
import json
import time
import urllib.request
import xml.etree.ElementTree as ET

# --- НАЛАШТУВАННЯ TELEGRAM ---
BOT_TOKEN = os.environ.get("BOT_TOKEN")
CHANNEL_ID = os.environ.get("CHANNEL_ID")

# --- ДЖЕРЕЛА НОВИН (RSS) ---
RSS_FEEDS = {
    "BBC Sport": "https://feeds.bbci.co.uk/sport/football/rss.xml",
    "Sky Sports": "https://www.skysports.com/rss/12040",
    "ESPN FC": "https://www.espn.com/espn/rss/soccer/news",
}

HISTORY_FILE = "posted_news.json"

# --- 1. ПРЯМІ ЗБІГИ (проходить одразу, якщо є в заголовку чи описі) ---
DIRECT_KEYWORDS = [
    # АПЛ (абсолютно все + всі 20 клубів сезону 2026/27)
    "Premier League", "EPL",
    "Arsenal", "Aston Villa", "Bournemouth", "Brentford", "Brighton",
    "Burnley", "Chelsea", "Crystal Palace", "Everton", "Fulham",
    "Leeds", "Liverpool", "Manchester City", "Man City",
    "Manchester United", "Man Utd", "Man United", "Newcastle",
    "Nottingham Forest", "Sunderland", "Tottenham", "Spurs",
    "West Ham", "Wolverhampton", "Wolves",

    # Кубки Англії — обрані клуби з нижчих дивізіонів
    "Wrexham", "Leicester",

    # Ла Ліга — лише гранди
    "Real Madrid", "Barcelona", "Atletico Madrid", "Atlético Madrid",

    # Серія А — обрані клуби
    "Inter Milan", "Inter", "AC Milan", "Milan", "Juventus", "Juve",
    "AS Roma", "Roma", "Como", "Napoli", "Lazio", "Atalanta",

    # Бундесліга — лише Баварія та Боруссія Дортмунд
    "Bayern Munich", "Bayern", "Borussia Dortmund", "Dortmund",

    # Ліга 1 — лише ПСЖ
    "Paris Saint-Germain", "Paris St-Germain", "PSG",

    # Повні міжнародні та клубні турніри
    "Champions League", "UEFA Super Cup",
    "World Cup", "Euro 2028", "European Championship",
    "Finalissima", "Club World Cup", "Intercontinental Cup",

    # Суперкубки топ-5 чемпіонатів
    "Community Shield", "Supercopa de España", "Spanish Super Cup",
    "Supercoppa Italiana", "Italian Super Cup",
    "DFL-Supercup", "German Super Cup",
    "Trophée des Champions", "French Super Cup",

    # Зірки та топ-тренери поза топ-5 лігами
    "Cristiano Ronaldo", "Ronaldo", "Lionel Messi", "Messi",
    "Neymar", "Karim Benzema", "Benzema", "Sadio Mane", "Sadio Mané",
    "Victor Osimhen", "Osimhen", "Son Heung-min", "Heung-Min Son",
    "Carlo Ancelotti", "Ancelotti", "Thomas Tuchel", "Tuchel",
    "Zinedine Zidane", "Zidane", "Mauricio Pochettino", "Pochettino",
    "Simone Inzaghi", "Pep Guardiola", "Guardiola",
    "Jurgen Klopp", "Jürgen Klopp", "Klopp", "Antonio Conte",

    # Головні нагороди, гучні трансфери, тренери, правила
    "Ballon d'Or", "FIFA The Best", "Golden Boot", "Golden Boy",
    "Deadline Day", "transfer record", "world record fee",
    "sacked", "appointed manager", "new manager", "resigns",
    "FIFA rule", "IFAB", "UEFA", "Financial Fair Play", "FFP", "PSR",
    "points deduction"
]

# --- 2. КОМБІНОВАНІ ФІЛЬТРИ (потрібен збіг і з першої групи, і з другої) ---
CONDITIONAL_RULES = [
    {
        "name": "Copa America (ARG/BRA/URU)",
        "group_a": ["Copa America", "Copa América"],
        "group_b": ["Argentina", "Brazil", "Uruguay"]
    },
    {
        "name": "Nations League (League A / Playoffs)",
        "group_a": ["Nations League"],
        "group_b": [
            "League A", "play-off", "playoff", "relegation",
            "quarter-final", "semi-final", "final", "knockout",
            "Spain", "France", "Germany", "Portugal", "Italy",
            "Netherlands", "England", "Croatia", "Belgium"
        ]
    },
    {
        "name": "AFCON & Asian Cup (Knockout only)",
        "group_a": ["AFCON", "Africa Cup of Nations", "Asian Cup"],
        "group_b": [
            "last 16", "round of 16", "quarter-final", "semi-final",
            "final", "knockout"
        ]
    }
]

# --- 3. СТОП-СЛОВА (відсіюємо жіночий футбол та інші види спорту) ---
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
    """Перевіряє точний збіг слова/фрази без хибних спрацьовувань усередині інших слів."""
    pattern = r"(?<![A-Za-zÀ-ÿ])" + re.escape(keyword) + r"(?![A-Za-zÀ-ÿ])"
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def matches_any(text, keywords):
    return any(contains_word(text, kw) for kw in keywords)


def is_relevant(title, description):
    full_text = f"{title} {description}"

    # 1. Відсіюємо стоп-слова
    if matches_any(full_text, EXCLUDE_KEYWORDS):
        return False

    # 2. Перевіряємо прямі ключові слова
    if matches_any(full_text, DIRECT_KEYWORDS):
        return True

    # 3. Перевіряємо комбіновані турнірні правила
    for rule in CONDITIONAL_RULES:
        if matches_any(full_text, rule["group_a"]) and matches_any(full_text, rule["group_b"]):
            return True

    return False


def send_telegram_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHANNEL_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status == 200
    except Exception as e:
        print(f"Помилка відправки в Telegram: {e}")
        return False


def fetch_and_process():
    if not BOT_TOKEN or not CHANNEL_ID:
        print("Помилка: не задані змінні середовища BOT_TOKEN або CHANNEL_ID.")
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

            # Беремо останні 15 новин із кожного джерела у хронологічному порядку
            for item in reversed(items[:15]):
                title_el = item.find("title")
                link_el = item.find("link")
                desc_el = item.find("description")

                if title_el is None or link_el is None:
                    continue

                title = (title_el.text or "").strip()
                link = (link_el.text or "").strip()
                desc = (desc_el.text or "").strip() if desc_el is not None else ""
                # Очищаємо опис від HTML-тегів
                clean_desc = re.sub(r"<[^>]+>", "", desc).strip()

                if not link or link in history:
                    continue

                if is_relevant(title, clean_desc):
                    message = (
                        f"⚽ <b>{title}</b>\n\n"
                        f"{clean_desc[:280]}{'...' if len(clean_desc) > 280 else ''}\n\n"
                        f"📰 <i>{source_name}</i> | <a href=\"{link}\">Читати повністю</a>"
                    )
                    if send_telegram_message(message):
                        history.append(link)
                        new_posts += 1
                        time.sleep(1.5)

        except Exception as e:
            print(f"Помилка при читанні {source_name}: {e}")

    save_history(history)
    print(f"Перевірку завершено. Опубліковано нових новин: {new_posts}")


if __name__ == "__main__":
    fetch_and_process()
