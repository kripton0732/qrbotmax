"""
Telegram бот для max.ru - ИСПРАВЛЕННАЯ ВЕРСИЯ
"""

import logging
import os
import time
import json
import re
import asyncio
from io import BytesIO

# ИМПОРТЫ TELEGRAM
from telegram import Update, InputFile
from telegram.ext import Application, CommandHandler, ContextTypes

# ИМПОРТЫ SELENIUM
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

import traceback

# ==================== ТВОЙ ТОКЕН ====================
TOKEN = "8365170870:AAHsJXY5g3OZAQ7f35Owkj0vBO7UL-3IQbM"
URL = "https://web.max.ru"
# ====================================================

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

driver = None
user_sessions = {}

def find_chrome_path():
    """Находит путь к Chrome"""
    possible_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expanduser(r"~\AppData\Local\Google\Chrome\Application\chrome.exe")
    ]
    
    for path in possible_paths:
        if os.path.exists(path):
            logger.info(f"✅ Chrome найден: {path}")
            return path
    
    logger.error("❌ Chrome не найден!")
    return None

def create_driver():
    """Создает драйвер"""
    logger.info("🔄 Запуск Chrome...")
    
    options = Options()
    options.add_argument('--headless=new')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-gpu')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--window-size=1280,1024')
    
    chrome_path = find_chrome_path()
    if chrome_path:
        options.binary_location = chrome_path
    
    try:
        from webdriver_manager.chrome import ChromeDriverManager
        driver_path = ChromeDriverManager().install()
        
        if not driver_path.endswith('.exe'):
            driver_path = driver_path + '.exe'
        
        service = Service(executable_path=driver_path)
        driver = webdriver.Chrome(service=service, options=options)
        return driver
    except:
        driver = webdriver.Chrome(options=options)
        return driver

def find_phone_number_working(driver):
    """
    ТОЧНАЯ КОПИЯ РАБОЧЕГО КОДА ИЗ PLAYWRIGHT
    """
    try:
        logger.info("🔍 Ищу номер телефона...")
        
        # 1. Пытаемся нажать на кнопку Профиль, если она есть
        try:
            profile_buttons = driver.find_elements(By.XPATH, "//*[contains(text(), 'Профиль')]")
            if profile_buttons:
                profile_buttons[0].click()
                logger.info("✅ Нажал на Профиль")
                time.sleep(3)
        except:
            pass

        # 2. Ищем номер через JavaScript (точно как в playwright)
        phone = driver.execute_script("""
            // Ищем во всех элементах
            const elements = document.querySelectorAll('span, div, p, a');
            for (let el of elements) {
                const text = el.innerText;
                if (text && text.includes('+7')) {
                    const match = text.match(/\\+7\\d{10}/);
                    if (match) return match[0];
                }
            }
            // Поиск без плюса
            const bodyText = document.body.innerText;
            const fallbackMatch = bodyText.match(/[78]\\d{10}/);
            return fallbackMatch ? fallbackMatch[0] : null;
        """)
        
        if phone:
            logger.info(f"✅ НАЙДЕН НОМЕР: {phone}")
            return phone
        else:
            logger.warning("❌ Номер не найден")
            return None
        
    except Exception as e:
        logger.error(f"Ошибка при поиске номера: {e}")
        return None

def wait_for_login(driver, timeout=60):
    """Ожидает вход"""
    logger.info("⏳ Ожидание сканирования...")
    
    start_time = time.time()
    check_interval = 2
    
    while time.time() - start_time < timeout:
        try:
            auth = driver.execute_script("""
                return localStorage.getItem('__oneme_auth');
            """)
            
            if auth and len(auth) > 50:
                logger.info("✅ Вход выполнен!")
                return True
        except:
            pass
        
        time.sleep(check_interval)
    
    return False

async def qr_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение QR-кода"""
    global driver
    
    msg = await update.message.reply_text("⚡️ Запускаю процесс...")
    
    try:
        if driver:
            driver.quit()
        
        await msg.edit_text("🔄 Запускаю браузер...")
        driver = create_driver()
        
        await msg.edit_text("📱 Загружаю страницу max.ru...")
        driver.get(URL)
        time.sleep(5)
        
        await msg.edit_text("📸 Делаю скриншот...")
        screenshot = driver.get_screenshot_as_png()
        
        img_io = BytesIO(screenshot)
        img_io.name = "qr.png"
        
        await msg.delete()
        
        await update.message.reply_photo(
            photo=InputFile(img_io, filename="qr.png"),
            caption="✅ **QR-код готов!**\n\n📱 Отсканируй в приложении MAX",
            parse_mode='Markdown'
        )
        
        wait_msg = await update.message.reply_text("⏳ Ожидаю сканирование...")
        
        if wait_for_login(driver):
            await wait_msg.edit_text("✅ Сканирование обнаружено! Получаю данные...")
            time.sleep(2)
            
            # Получаем данные
            data = driver.execute_script("""
                return {
                    deviceId: localStorage.getItem('__oneme_device_id'),
                    auth: localStorage.getItem('__oneme_auth')
                };
            """)
            
            if data and data.get('deviceId') and data.get('auth'):
                try:
                    auth_data = json.loads(data['auth']) if isinstance(data['auth'], str) else data['auth']
                except:
                    auth_data = {"token": data['auth']}
                
                # ИЩЕМ НОМЕР ТОЧНО КАК В PLAYWRIGHT
                phone = find_phone_number_working(driver)
                
                console_code = f"""localStorage.clear();
localStorage.setItem('__oneme_device_id', '{data['deviceId']}');
localStorage.setItem('__oneme_auth', JSON.stringify({json.dumps(auth_data)}));
window.location.reload();"""
                
                # Форматирование номера для имени файла (как в playwright)
                if phone:
                    phone_clean = re.sub(r'\D', '', str(phone))
                    if phone_clean.startswith('8'):
                        phone_clean = '7' + phone_clean[1:]
                    if len(phone_clean) == 10:
                        phone_clean = '7' + phone_clean
                    # Если получилось 11 цифр, убираем первую
                    if len(phone_clean) == 11:
                        phone_clean = phone_clean[1:]
                    filename = f"{phone_clean}.txt"
                    display_phone = phone
                else:
                    filename = f"{data['deviceId'][:8]}.txt"
                    display_phone = "❌ НЕ НАЙДЕН"
                
                file_bytes = BytesIO(console_code.encode('utf-8'))
                file_bytes.name = filename
                
                await update.message.reply_document(
                    document=InputFile(file_bytes, filename=filename),
                    caption=f"✅ **Вход выполнен!**\n\n"
                            f"📁 Файл: `{filename}`\n"
                            f"📱 Номер: {display_phone}\n\n"
                            f"📞 Поддержка: @kriptonchik122",
                    parse_mode='Markdown'
                )
                
                driver.quit()
                driver = None
            else:
                await update.message.reply_text("❌ Ошибка получения данных")
        else:
            await wait_msg.edit_text("❌ Время истекло. Попробуй /qr снова")
            
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка: {str(e)[:200]}")
        if driver:
            driver.quit()
            driver = None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Приветственное сообщение"""
    await update.message.reply_text(
        "👋 **Бот для MAX**\n\n"
        "⚡️ **/qr** - получить QR\n"
        "🔄 **/reset** - сброс\n\n"
        "📞 @kriptonchik122",
        parse_mode='Markdown'
    )

async def reset_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Сброс браузера"""
    global driver
    
    if driver:
        driver.quit()
        driver = None
    
    await update.message.reply_text("✅ Браузер сброшен")

def main():
    print("="*60)
    print("🚀 MAX BOT - РАБОЧАЯ ВЕРСИЯ")
    print("="*60)
    print("✅ Импорты исправлены")
    print("✅ Поиск номера как в playwright")
    print("="*60)
    
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("qr", qr_command))
    app.add_handler(CommandHandler("reset", reset_command))
    
    print("✅ Бот готов!")
    app.run_polling()

if __name__ == "__main__":
    main()