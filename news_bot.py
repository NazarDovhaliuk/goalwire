import os
import re
import json
import html
import asyncio
import feedparser
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]
HISTORY_FILE = "sent_news.json"

RSS_FEEDS = [
    ("BBC Sport", "https://feeds.bbci.co.uk/sport/football/rss.xml"),
    ("Sky Sports", "https://www.skysports.com/rss/12040"),
    ("ESPN FC", "https://www.espn.com/espn/rss/soccer/news"),
]

KEYWORDS = [
    "champions league", "premier league", "la liga", "serie a", "bundesliga", "world cup", "euro",
    "real madrid", "barcelona", "arsenal", "liverpool", "man city", "manchester city",
    "man utd", "manchester united", "chelsea", "tottenham", "bayern", "psg", "inter", "juventus",
    "ronaldo", "messi", "yamal", "mbappe", "haaland", "bellingham", "salah", "guler", "mourinho", "guardiola", "ancelotti",
    "transfer", "official", "signed", "sack", "sacked", "injury", "final", "derby", "el clasico"
]

def load_sent() -> list:
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_sent(sent_list: list):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(sent_list[-800:], f, indent=2)

def clean_html(raw_html: str) -> str:
    clean_text = re.sub(r"<.*?>", "", raw_html or "")
    clean_text = html.unescape(clean_text).strip()
    if len(clean_text) > 260:
        clean_text = clean_text[:257].rsplit(" ", 1)[0] + "..."
    return clean_text

def get_image(entry) -> str | None:
    if "media_thumbnail" in entry and entry.media_thumbnail:
        return entry.media_thumbnail[0].get("url")
    if "media_content" in entry and entry.media_content:
        return entry.media_content[0].get("url")
    for link in entry.get("links", []):
        if link.get("type", "").startswith("image/"):
            return link.get("href")
    return None

def is_relevant(title: str, summary: str) -> bool:
    text = f"{title} {summary}".lower()
    return any(kw in text for kw in KEYWORDS)

def get_tag(title: str) -> str:
    t = title.lower()
    if any(w in t for w in ["transfer", "sign", "deal", "bid", "loan", "official"]):
        return "🚨 TRANSFER & DEAL"
    if "champions league" in t:
        return "🏆 CHAMPIONS LEAGUE"
    if any(w in t for w in ["sack", "sacked", "injury", "injured", "ban"]):
        return "⚡ BREAKING"
    return "⚽ FOOTBALL NEWS"

async def main():
    bot = Bot(token=BOT_TOKEN)
    is_first_run = not os.path.exists(HISTORY_FILE)
    sent_news = load_sent()
    updated = is_first_run
    posts_this_run = 0

    for source_name, feed_url in RSS_FEEDS:
        feed = feedparser.parse(feed_url)
        for entry in reversed(feed.entries[:15]):
            news_id = entry.get("id") or entry.get("link")
            if not news_id or news_id in sent_news:
                continue

            title = html.unescape(entry.get("title", "")).strip()
            summary = clean_html(entry.get("summary", "") or entry.get("description", ""))
            link = entry.get("link", "")

            if not is_relevant(title, summary):
                sent_news.append(news_id)
                updated = True
                continue

            if not is_first_run and posts_this_run < 5:
                tag = get_tag(title)
                img = get_image(entry)
                caption = (
                    f"<b>{tag}</b>  |  <i>{source_name}</i>\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"<b>{html.escape(title)}</b>\n\n"
                    f"{html.escape(summary)}"
                )
                kb = InlineKeyboardMarkup([[InlineKeyboardButton("Read Full Article ↗️", url=link)]])

                try:
                    if img:
                        await bot.send_photo(chat_id=CHANNEL_ID, photo=img, caption=caption, parse_mode="HTML", reply_markup=kb)
                    else:
                        await bot.send_message(chat_id=CHANNEL_ID, text=caption, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=False)
                    posts_this_run += 1
                    await asyncio.sleep(1.5)
                except Exception:
                    try:
                        await bot.send_message(chat_id=CHANNEL_ID, text=caption, parse_mode="HTML", reply_markup=kb)
                        posts_this_run += 1
                    except Exception:
                        pass

            sent_news.append(news_id)
            updated = True

    if is_first_run:
        await bot.send_message(
            chat_id=CHANNEL_ID,
            text="⚽ <b>GoalWire is live!</b>\nCurrent headlines indexed silently. Fresh English football news will appear here automatically.",
            parse_mode="HTML"
        )

    if updated:
        save_sent(sent_news)

if __name__ == "__main__":
    asyncio.run(main())
