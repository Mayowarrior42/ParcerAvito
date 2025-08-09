import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from bs4 import BeautifulSoup
import time
import re # Для очистки цены
import sys # <--- Добавляем импорт sys
from selenium.common.exceptions import TimeoutException # Добавим этот импорт
from urllib.parse import quote_plus # <--- Изменяем импорт на quote_plus
import matplotlib.pyplot as plt # <--- Добавляем импорт для графиков

def get_driver():
    """Инициализирует и возвращает драйвер Chrome."""
    options = uc.ChromeOptions()
    # options.add_argument('--headless') # Включите, когда отладка не нужна
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--disable-gpu')
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36")
    options.add_argument("--lang=ru-RU") # Попробуем указать язык
    
    driver = None
    try:
        print("Initializing Chrome driver...")
        # Если chromedriver.exe лежит рядом или в PATH, это должно сработать.
        # Для undetected_chromedriver обычно не нужно явно указывать executable_path, 
        # если chromedriver соответствует версии Chrome и доступен.
        # ЗАМЕНИТЕ 125 НА ВАШУ ОСНОВНУЮ ВЕРСИЮ CHROME (напр. 124, 126 и т.д.)
        driver = uc.Chrome(options=options, use_subprocess=False, version_main=137) # <--- Изменяем use_subprocess на False
        print("Driver initialized.")
        return driver
    except Exception as e:
        print(f"Error initializing driver: {e}")
        if "cannot find chrome binary" in str(e).lower():
            print("Make sure Google Chrome is installed.")
        elif "this version of chromedriver only supports chrome version" in str(e).lower():
            print("Chromedriver version does not match Chrome version. Please download the correct chromedriver.")
        return None

def parse_price(price_text):
    """Извлекает числовое значение из строки цены."""
    if not price_text or "договорная" in price_text.lower():
        return None
    cleaned_price = re.sub(r'[^\d]', '', price_text)
    if cleaned_price:
        return int(cleaned_price)
    return None

def extract_city_from_url(item_url):
    """Пытается извлечь город из URL объявления Avito."""
    if not item_url:
        return None
    try:
        path_part = item_url
        if "avito.ru/" in item_url:
            path_part = item_url.split("avito.ru/", 1)[1]
        
        if path_part.startswith("/"): 
            path_part = path_part[1:]
            
        segments = path_part.split("/")
        if len(segments) > 0 and segments[0]:
            city_slug = segments[0]
            city_name = city_slug.replace("_", " ").replace("-", " ").title() 
            # Список служебных слов, которые точно не города
            excluded_slugs = ["all", "zapchasti_i_aksessuary", "avtomobili", "rabota", "uslugi", "nedvizhimost", "transport", "rossiya"]
            if city_slug.lower() not in excluded_slugs:
                # Увеличиваем допустимое количество слов в названии города
                if len(city_name.split()) <= 4: 
                    return city_name
    except Exception:
        return None 
    return None

def search_avito_selenium(driver, query_text, city=None):
    """
    Ищет объявления на Avito с использованием Selenium и BeautifulSoup.
    Возвращает список словарей с данными объявлений.
    """
    results = []
    try:
        # Формируем URL
        query_for_url = query_text
        if city:
            # Добавляем город к поисковому запросу, если он указан
            query_for_url = f"{query_text} {city}"
        
        # Кодируем полный поисковый запрос для параметра q
        encoded_q_param = quote_plus(query_for_url)
        
        # Всегда используем /all и передаем город в параметре q
        search_url = f"https://www.avito.ru/all?q={encoded_q_param}&s=2"
        
        print(f"Navigating to: {search_url}")
        driver.get(search_url)
        
        print("Waiting for page to potentially load dynamic content (20s)...")
        time.sleep(20) # Увеличиваем основное ожидание
        print(f"Current URL after navigation: {driver.current_url}")
        print(f"Page title: {driver.title}")

        items_container_selector = "[data-marker='catalog-serp']" 
        print(f"Waiting for items container with selector: {items_container_selector}")
        
        try:
            WebDriverWait(driver, 20).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, items_container_selector))
            )
            print("Items container found.")
        except Exception as e:
            print(f"Could not find items container: {e}")
            print("Page source might be different than expected (e.g., CAPTCHA or error page).")
            # print(driver.page_source) 
            return results

        soup = BeautifulSoup(driver.page_source, 'lxml')
        item_selector_pattern = "div[data-marker='item']" # Возвращаемся к этому более общему селектору для карточки
        
        print(f"Looking for items with selector pattern: {item_selector_pattern}")
        ad_cards = soup.select(item_selector_pattern)
        print(f"Found {len(ad_cards)} ad cards.")

        if not ad_cards: # Если data-marker='item' не сработал, пробуем старый вариант
            item_selector_pattern = "div[class*='iva-item-root-']"
            print(f"No items with primary selector, trying alt: {item_selector_pattern}")
            ad_cards = soup.select(item_selector_pattern)
            print(f"Found {len(ad_cards)} ad cards with alt selector.")

        for card_index, card in enumerate(ad_cards):
            title = "N/A"
            price_str = "N/A"
            location = "N/A"
            url = "N/A" 
            
            title_element = card.select_one("h3[itemprop='name'], a[data-marker='item-title'], div[class*='title-root'] a, a[class*='link-link']")
            if title_element:
                title = title_element.get_text(strip=True)
                if title_element.name == 'a' and title_element.has_attr('href'):
                     raw_url = title_element['href']
                     url = "https://www.avito.ru" + raw_url if raw_url.startswith('/') else raw_url

            price_element = card.select_one("meta[itemprop='price']")
            if price_element and price_element.has_attr('content'):
                 price_str = price_element['content']
            else: 
                price_text_element = card.select_one("span[class*='price-text'], strong[data-marker='item-price'] span")
                if price_text_element:
                    price_str = price_text_element.get_text(strip=True)
            price = parse_price(price_str)

            location_element = card.select_one("div[data-marker='item-address']")
            if location_element:
                location_text = location_element.get_text(separator=" ", strip=True).replace("\n", " ")
                if location_text:
                    location = location_text
                    if location.startswith("Рядом с вами"): 
                        location = location.replace("Рядом с вами", "", 1).strip(", ")
            
            if location == "N/A" and url != "N/A":
                city_from_url = extract_city_from_url(url)
                if city_from_url:
                    location = city_from_url

            if location == "N/A":
                 secondary_location_element = card.select_one("[data-marker='search-history-item-region']")
                 if secondary_location_element:
                     location = secondary_location_element.get_text(strip=True)

            results.append({
                "title": title,
                "price_value": price,
                "price_str": price_str,
                "location": location, 
                "url": url
            })
        
        if not results and ad_cards:
            print("Found ad cards, but could not extract data. Check CSS selectors for title, price, location.")
        elif not ad_cards:
            print("No ad cards found on the page. The page structure might have changed or it's a CAPTCHA/error page.")
            # print(driver.page_source) 

    except Exception as e:
        print(f"An error occurred during scraping: {e}")
        # print(driver.page_source) 
    
    return results

def plot_price_histogram(prices, query_text, min_price, avg_price, max_price):
    """Строит и отображает гистограмму цен с аннотациями мин/сред/макс."""
    if not prices:
        print("Нет данных о ценах для построения гистограммы.")
        return

    try:
        plt.figure(figsize=(12, 7)) # Немного увеличим размер для читаемости
        counts, bins, patches = plt.hist(prices, bins=15, color='skyblue', edgecolor='black', alpha=0.7)
        plt.title(f'Распределение цен для "{query_text}"', fontsize=16)
        plt.xlabel('Цена (₽)', fontsize=13)
        plt.ylabel('Количество объявлений', fontsize=13)
        plt.grid(axis='y', linestyle='--', alpha=0.7)

        # Добавляем линии и текст для мин, средней и макс цены
        y_max = max(counts) if counts.any() else 1 # Максимальная высота столбца для позиционирования текста
        
        text_props = dict(boxstyle='round,pad=0.3', fc='wheat', alpha=0.8)

        # Минимальная цена
        plt.axvline(min_price, color='green', linestyle='dashed', linewidth=2)
        plt.text(min_price, y_max * 0.9, f'Мин: {min_price} ₽', color='green', 
                 ha='left' if min_price < (bins[0] + bins[-1])/2 else 'right', # Расположение текста в зависимости от положения линии
                 bbox=text_props, fontsize=9)

        # Средняя цена
        plt.axvline(avg_price, color='orange', linestyle='dashed', linewidth=2)
        plt.text(avg_price, y_max * 0.8, f'Сред: {avg_price:.2f} ₽', color='darkorange', 
                 ha='center', bbox=text_props, fontsize=9)

        # Максимальная цена
        plt.axvline(max_price, color='red', linestyle='dashed', linewidth=2)
        plt.text(max_price, y_max * 0.7, f'Макс: {max_price} ₽', color='red',
                 ha='right' if max_price > (bins[0] + bins[-1])/2 else 'left', # Расположение текста
                 bbox=text_props, fontsize=9)
        
        plt.tight_layout() # Для лучшего расположения элементов
        plt.show()
    except ImportError:
        print("\nДля отображения гистограммы цен, пожалуйста, установите библиотеку matplotlib.")
        print("Выполните команду: pip install matplotlib")
    except Exception as e:
        print(f"\nНе удалось построить гистограмму: {e}")

if __name__ == "__main__":
    try:
        print("Avito Price Monitor (Selenium version) started!")
        
        search_query = input("Что вы хотите найти на Авито? ")
        city_query = input("В каком городе искать (оставьте пустым для поиска по всей России)? ").strip()
        
        if search_query:
            driver = get_driver() # driver будет локальной переменной этого блока
            if driver:
                ads_data = search_avito_selenium(driver, search_query, city_query if city_query else None)
                
                if ads_data:
                    print(f"\n--- Found {len(ads_data)} ads ---")
                    prices = []
                    for ad in ads_data:
                        print(f"\nTitle: {ad['title']}")
                        print(f"Price: {ad['price_str']} (Parsed: {ad['price_value']})")
                        print(f"Location: {ad['location']}")
                        print(f"URL: {ad['url']}")
                        if ad['price_value'] is not None and ad['price_value'] > 0:
                            prices.append(ad['price_value'])
                    
                    if prices:
                        min_price = min(prices)
                        max_price = max(prices)
                        avg_price = sum(prices) / len(prices)
                        num_offers_with_price = len(prices)

                        print("\n--- Price Statistics ---")
                        print(f"Number of offers with price: {num_offers_with_price} (out of {len(ads_data)} total found)")
                        print(f"Minimum price: {min_price} ₽")
                        print(f"Maximum price: {max_price} ₽")
                        print(f"Average price: {avg_price:.2f} ₽")
                        plot_price_histogram(prices, search_query, min_price, avg_price, max_price)
                    else:
                        print("\nNo price information found in the extracted ads to calculate statistics.")
                else:
                    print("No ads data extracted.")
                
                print("Closing driver...")
                try:
                    driver.quit()
                    print("Driver closed.")
                except OSError as e:
                    if "[WinError 6]" in str(e):
                        print("Driver quit with a known issue (OSError WinError 6), but data collection was successful.")
                    else:
                        print(f"An error occurred while closing the driver: {e}")
                except Exception as e:
                    print(f"An unexpected error occurred while closing the driver: {e}")
            else:
                print("Could not initialize the web driver. Exiting.")
        else:
            print("Поисковый запрос не может быть пустым.")
            
    except Exception as e_main:
        print(f"Произошла непредвиденная ошибка во время выполнения скрипта: {e_main}")
        # Если хотите видеть полный traceback ошибки для диагностики, можно добавить:
        # import traceback
        # traceback.print_exc()
        
    finally:
        # Этот блок выполнится всегда
        print("Скрипт завершил основную работу, ожидание ввода...") # Диагностическое сообщение
        sys.stdout.flush() # Принудительная очистка буфера вывода
        time.sleep(1) # Небольшая пауза
        input("\nНажмите Enter для выхода...") 