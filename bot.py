import os
import asyncio
import aiohttp
import requests
import xml.etree.ElementTree as ET
from flask import Flask
from threading import Thread
from telegram import Update
from telegram.ext import Application, MessageHandler, filters, ContextTypes

# --- Конфигурация ---
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
DATA_FILE = "fresh_data.txt"
API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL_NAME = "openai/gpt-4o-mini-2024-07-18"

RSS_URLS = [
    "http://feeds.bbci.co.uk/news/rss.xml",
    "https://lenta.ru/rss",
]

FACTS_2025 = [
    "В 2025 году искусственный интеллект активно используется во всех сферах жизни.",
    "Климатические изменения продолжают влиять на глобальную политику и экономику.",
    "Технологии квантовых вычислений делают значительные прорывы в науке.",
    "Зеленая энергетика стала ключевым направлением развития экономики многих стран.",
    "Автономные электромобили массово выходят на дороги городов.",
]

# --- keep_alive сервер ---
app = Flask('')

@app.route('/')
def home():
    return "Бот работает!"

def run():
    app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run)
    t.start()

# --- Функции для обновления свежих данных ---

def fetch_news_from_rss(url):
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        root = ET.fromstring(response.content)
        items = root.findall(".//item")[:5]  # берем 5 последних новостей
        titles = [item.findtext("title", "Без заголовка") for item in items]
        return titles
    except Exception as e:
        print(f"Ошибка при получении новостей с {url}: {e}")
        return []

def update_fresh_data():
    print("Обновление свежих данных...")
    all_news = []
    for url in RSS_URLS:
        news = fetch_news_from_rss(url)
        all_news.extend(news)

    # Объединяем факты и новости
    fresh_data = "ФАКТЫ 2025 ГОДА:\n" + "\n".join(f"• {fact}" for fact in FACTS_2025)
    if all_news:
        fresh_data += "\n\nПОСЛЕДНИЕ НОВОСТИ:\n" + "\n".join(f"• {news}" for news in all_news[:10])

    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            f.write(fresh_data)
        print(f"Данные обновлены. Сохранено {len(all_news)} новостей.")
    except Exception as e:
        print(f"Ошибка при сохранении данных: {e}")

# --- Запрос к OpenRouter ---
async def query_openrouter_async(messages):
    if not OPENROUTER_API_KEY:
        return "API ключ OpenRouter не настроен."

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    json_data = {
        "model": MODEL_NAME,
        "messages": messages,
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(API_URL, headers=headers, json=json_data) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data["choices"][0]["message"]["content"]
                else:
                    text = await resp.text()
                    print(f"OpenRouter API error {resp.status}: {text}")
                    return "Ошибка при обработке запроса."
    except Exception as e:
        print(f"Error calling OpenRouter API: {e}")
        return "Ошибка при обработке запроса."

# --- Обработка сообщений ---
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text
    fresh_data = load_fresh_data()
    messages = [
        {"role": "system", "content": f"Ты — бот с самыми свежими данными 2025 года:\n{fresh_data}"},
        {"role": "user", "content": user_text},
    ]
    answer = await query_openrouter_async(messages)
    await update.message.reply_text(answer)

# --- Загрузка свежих данных ---
def load_fresh_data():
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return "Свежих данных нет."

# --- Фоновое обновление данных каждые 30 минут ---
async def background_data_updater():
    while True:
        update_fresh_data()
        await asyncio.sleep(1800)  # 1800 секунд = 30 минут

# --- Запуск бота ---
def main():
    if not TELEGRAM_TOKEN:
        print("ОШИБКА: TELEGRAM_TOKEN не установлен!")
        return

    keep_alive()  # Запускаем веб-сервер для внешнего пинга

    update_fresh_data()  # Обновляем данные при старте

    application = Application.builder().token(TELEGRAM_TOKEN).build()
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # Запускаем фоновую задачу обновления данных
    application.job_queue.run_repeating(lambda ctx: update_fresh_data(), interval=1800, first=10)

    print("Бот запущен...")
    application.run_polling()

if __name__ == "__main__":
    main()
