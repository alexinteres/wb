# ====================================================
# WILDBERRIES ПАРСЕР - ВЕРСИЯ 10.1 (FULL VERSION)
# Автор: Парсинг_ВБ
# Дата: 2026-01-18
# ====================================================

import json
import pandas as pd
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import random
import re
from datetime import datetime
import logging
from urllib.parse import unquote
import os

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('wildberries_parser_v10.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class WildberriesParserV10:
    """Класс для парсинга Wildberries - Версия 10"""
    
    def __init__(self, headless=False):
        self.driver = self._setup_driver(headless)
        self.wait = WebDriverWait(self.driver, 20)
        self.cache_supplier_info = {}
        self.cache_supplier_stats = {}
        self.results_filename = None  # Добавим для хранения имени файла
        
    def _setup_driver(self, headless):
        """Настройка ChromeDriver для Версии 10"""
        chrome_options = Options()
        
        # Настройки для обхода блокировок
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        # Случайный User-Agent
        user_agents = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        ]
        chrome_options.add_argument(f"user-agent={random.choice(user_agents)}")
        chrome_options.add_argument("accept-language=ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7")
        
        # Отключаем SSL проверку
        chrome_options.add_argument('--ignore-certificate-errors')
        chrome_options.add_argument('--ignore-ssl-errors')
        
        if headless:
            chrome_options.add_argument("--headless")
        
        driver = webdriver.Chrome(options=chrome_options)
        
        # Маскируем WebDriver
        driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
            'source': '''
                Object.defineProperty(navigator, "webdriver", { get: () => undefined });
                window.chrome = { runtime: {} };
                Object.defineProperty(navigator, "languages", {
                    get: () => ["ru-RU", "ru", "en-US", "en"]
                });
            '''
        })
        
        return driver
    
    def human_delay(self, min_sec=1, max_sec=3):
        """Случайная задержка между действиями"""
        delay = random.uniform(min_sec, max_sec)
        time.sleep(delay)
    
    def search_products_on_page(self, query):
        """Поиск товаров на странице Wildberries - ВЕРСИЯ 10"""
        encoded_query = query.replace(' ', '+')
        search_url = f"https://www.wildberries.ru/catalog/0/search.aspx?search={encoded_query}"
        
        logger.info(f"🔍 Открываем страницу поиска: {search_url}")
        self.driver.get(search_url)
        self.human_delay(3, 5)
        
        # Проверяем блокировку
        page_text = self.driver.page_source.lower()
        if any(word in page_text for word in ['подозрительная', 'блокир', 'капч', 'captcha']):
            logger.error("❌ Страница заблокирована!")
            # Сохраняем скриншот для отладки
            try:
                self.driver.save_screenshot('blocked_page.png')
                logger.info("💾 Скриншот сохранен: blocked_page.png")
            except:
                pass
            return []
        
        # Прокручиваем для загрузки всех товаров - ВЕРСИЯ 10 улучшенная прокрутка
        logger.info("📜 Прокручиваем страницу для загрузки всех товаров...")
        
        # Получаем начальную высоту
        last_height = self.driver.execute_script("return document.body.scrollHeight")
        scroll_attempts = 0
        max_attempts = 10
        
        while scroll_attempts < max_attempts:
            # Прокручиваем вниз
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            self.human_delay(2, 3)
            
            # Прокручиваем немного вверх для имитации поведения человека
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight * 0.8);")
            self.human_delay(0.5, 1)
            
            # Получаем новую высоту
            new_height = self.driver.execute_script("return document.body.scrollHeight")
            
            # Если высота не изменилась, выходим
            if new_height == last_height:
                scroll_attempts += 1
                if scroll_attempts >= 3:
                    break
            else:
                scroll_attempts = 0
                last_height = new_height
        
        # Пробуем найти скрипт с данными на странице
        try:
            logger.info("🔍 Ищем JSON данные на странице...")
            scripts = self.driver.find_elements(By.TAG_NAME, 'script')
            
            for script in scripts:
                script_text = script.get_attribute('innerHTML') or ''
                # Ищем различные варианты JSON данных
                patterns = [
                    r'"products":\s*(\[.*?\])',
                    r'window\.searchResults\s*=\s*({.*?})',
                    r'data:\s*({.*?})',
                ]
                
                for pattern in patterns:
                    match = re.search(pattern, script_text, re.DOTALL)
                    if match:
                        try:
                            # Пробуем извлечь JSON
                            json_str = match.group(1)
                            # Чистим JSON строку
                            json_str = re.sub(r',\s*}', '}', json_str)
                            json_str = re.sub(r',\s*]', ']', json_str)
                            
                            data = json.loads(json_str)
                            if isinstance(data, dict) and 'products' in data:
                                products = data['products']
                                logger.info(f"✅ Извлечено товаров из JSON: {len(products)}")
                                return products
                            elif isinstance(data, list):
                                logger.info(f"✅ Извлечено товаров из JSON: {len(data)}")
                                return data
                        except json.JSONDecodeError as e:
                            logger.debug(f"Ошибка парсинга JSON: {e}")
                        except Exception as e:
                            logger.debug(f"Ошибка обработки данных: {e}")
        except Exception as e:
            logger.warning(f"⚠️ Не удалось извлечь JSON из страницы: {e}")
        
        # Если не нашли JSON, парсим HTML
        return self.parse_products_from_html()
    
    def parse_products_from_html(self):
        """Парсинг товаров из HTML - ВЕРСИЯ 10 (обрабатывает ВСЕ товары)"""
        products = []
        
        try:
            # Ищем карточки товаров с различными селекторами
            product_selectors = [
                'article[data-nm-id]',
                'div.product-card__wrapper',
                'div[data-nm-id]',
                'div[class*="product-card"]',
                'div[class*="card"]',
                'article.card',
            ]
            
            product_elements = []
            for selector in product_selectors:
                elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                if elements:
                    product_elements = elements
                    logger.info(f"✅ Найден селектор: {selector}, товаров: {len(elements)}")
                    # Сохраняем HTML для отладки
                    if len(elements) > 50:
                        with open('products_debug.html', 'w', encoding='utf-8') as f:
                            f.write(self.driver.page_source[:50000])
                        logger.info("💾 Отладочный HTML сохранен: products_debug.html")
                    break
            
            if not product_elements:
                logger.warning("⚠️ Товары не найдены на странице")
                return []
            
            logger.info(f"📊 Начинаем парсинг {len(product_elements)} товаров...")
            
            # Собираем данные ВСЕХ товаров - ВЕРСИЯ 10
            processed_count = 0
            for i, element in enumerate(product_elements):
                try:
                    # Прокручиваем к элементу для активации
                    if i % 10 == 0:  # Каждый 10-й элемент
                        self.driver.execute_script(
                            "arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});",
                            element
                        )
                        self.human_delay(0.1, 0.3)
                    
                    # Получаем ID товара
                    product_id = element.get_attribute("data-nm-id") or element.get_attribute("data-id")
                    
                    if not product_id or not product_id.isdigit():
                        # Пробуем найти ID в других атрибутах
                        element_html = element.get_attribute('outerHTML')
                        id_match = re.search(r'nm-id["\']?\s*[:=]\s*["\']?(\d+)', element_html)
                        if id_match:
                            product_id = id_match.group(1)
                        else:
                            # Пробуем найти в ссылке
                            try:
                                link = element.find_element(By.CSS_SELECTOR, 'a[href*="/catalog/"]')
                                href = link.get_attribute('href')
                                if href:
                                    match = re.search(r'/catalog/(\d+)/', href)
                                    if match:
                                        product_id = match.group(1)
                            except:
                                pass
                    
                    if not product_id or not str(product_id).isdigit():
                        logger.debug(f"Пропущен элемент {i}: невалидный ID")
                        continue
                    
                    product_id = int(product_id)
                    
                    # Пытаемся найти название
                    name_selectors = [
                        'span.product-card__name',
                        'div.product-card__name', 
                        'a.product-card__name',
                        'h3.product-card__name',
                        'span.goods-name',
                        'div.goods-name',
                        'h3',
                        '[class*="name"]',
                        '.product-card__name-text',
                    ]
                    
                    product_name = ""
                    for selector in name_selectors:
                        try:
                            name_elem = element.find_element(By.CSS_SELECTOR, selector)
                            text = name_elem.text.strip()
                            if text and len(text) > 2:
                                product_name = text
                                # Очищаем от скидок и мусора
                                product_name = re.sub(r'^[\/\-]\s*', '', product_name)
                                product_name = re.sub(r'\s*[-–—]\s*$', '', product_name)
                                break
                        except:
                            continue
                    
                    if not product_name:
                        # Пробуем получить текст всего элемента и найти название
                        element_text = element.text.strip()
                        lines = [line.strip() for line in element_text.split('\n') if line.strip()]
                        for line in lines:
                            if len(line) > 10 and not line.startswith(('−', '-', '%', '₽', 'отзыв', 'Отзыв')):
                                product_name = line
                                break
                    
                    if not product_name:
                        product_name = f"Товар {product_id}"
                    
                    # Пытаемся найти бренд/продавца
                    brand_selectors = [
                        'span.product-card__brand',
                        'div.product-card__brand', 
                        'span[class*="brand"]',
                        'div[class*="brand"]',
                        '.product-card__brand-text',
                        '.brand-name',
                    ]
                    
                    seller_name = ""
                    for selector in brand_selectors:
                        try:
                            brand_elem = element.find_element(By.CSS_SELECTOR, selector)
                            text = brand_elem.text.strip()
                            if text:
                                seller_name = text
                                break
                        except:
                            continue
                    
                    if not seller_name:
                        seller_name = "Неизвестно"
                    
                    products.append({
                        'id': product_id,
                        'name': product_name[:200],  # Ограничиваем длину
                        'supplier': seller_name[:100],
                        'supplierId': None  # Будем получать позже
                    })
                    
                    processed_count += 1
                    
                    # Логируем прогресс
                    if processed_count % 20 == 0:
                        logger.info(f"   Обработано {processed_count}/{len(product_elements)} товаров")
                
                except Exception as e:
                    logger.debug(f"Ошибка парсинга элемента {i}: {str(e)[:50]}")
                    continue
            
            logger.info(f"✅ Спарсено товаров из HTML: {len(products)}")
            return products
            
        except Exception as e:
            logger.error(f"❌ Ошибка парсинга HTML: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return []
    
    def get_seller_id_from_product(self, product_id):
        """Получаем ID продавца для товара - ВЕРСИЯ 10"""
        try:
            # Переходим на страницу товара
            product_url = f"https://www.wildberries.ru/catalog/{product_id}/detail.aspx"
            logger.info(f"📄 Переходим на страницу товара: {product_id}")
            
            self.driver.get(product_url)
            self.human_delay(2, 4)
            
            # Сохраняем страницу для отладки (только первый раз)
            if not hasattr(self, '_debug_saved'):
                try:
                    with open('product_page_debug.html', 'w', encoding='utf-8') as f:
                        f.write(self.driver.page_source[:100000])
                    logger.info("💾 Отладочная страница товара сохранена")
                    self._debug_saved = True
                except:
                    pass
            
            # Ищем информацию о продавце на странице
            page_source = self.driver.page_source
            
            # Паттерны для поиска ID продавца - ВЕРСИЯ 10 расширенный список
            patterns = [
                r'"supplierId":\s*(\d+)',
                r'"sellerId":\s*(\d+)',
                r'supplierId["\']?\s*[:=]\s*["\']?(\d+)',
                r'sellerId["\']?\s*[:=]\s*["\']?(\d+)',
                r'/seller/(\d+)',
                r'supplier=(\d+)',
                r'seller=(\d+)',
                r'data-supplier-id=["\']?(\d+)',
                r'data-seller-id=["\']?(\d+)',
                r'content="https://www\.wildberries\.ru/seller/(\d+)"',
            ]
            
            for pattern in patterns:
                match = re.search(pattern, page_source)
                if match:
                    seller_id = int(match.group(1))
                    logger.info(f"✅ Найден ID продавца для товара {product_id}: {seller_id}")
                    return seller_id
            
            # Если не нашли в коде, ищем в тексте страницы
            try:
                # Ищем блок с продавцом
                seller_xpaths = [
                    "//*[contains(text(), 'Продавец')]",
                    "//*[contains(text(), 'Продаёт')]",
                    "//*[contains(text(), 'Поставщик')]",
                    "//*[contains(text(), 'seller', ignorecase=True)]",
                    "//*[contains(text(), 'supplier', ignorecase=True)]",
                    "//div[contains(@class, 'seller')]",
                    "//div[contains(@class, 'supplier')]",
                ]
                
                for xpath in seller_xpaths:
                    try:
                        elements = self.driver.find_elements(By.XPATH, xpath)
                        for elem in elements:
                            # Получаем родительский элемент
                            parent = elem.find_element(By.XPATH, "..")
                            parent_html = parent.get_attribute('outerHTML')
                            
                            # Ищем цифры в HTML
                            matches = re.findall(r'(\d{6,})', parent_html)
                            for match in matches:
                                if len(match) >= 6:  # ID продавца обычно от 6 цифр
                                    seller_id = int(match)
                                    logger.info(f"✅ Найден ID продавца в тексте: {seller_id}")
                                    return seller_id
                    except:
                        continue
            except:
                pass
            
            # Пробуем найти через JavaScript данные
            try:
                js_code = """
                // Ищем данные в скриптах
                let scripts = document.getElementsByTagName('script');
                for(let script of scripts) {
                    let text = script.textContent || script.innerText;
                    let match = text.match(/"supplierId":\s*(\d+)/);
                    if(match) {
                        return parseInt(match[1]);
                    }
                }
                return null;
                """
                
                seller_id = self.driver.execute_script(js_code)
                if seller_id:
                    logger.info(f"✅ Найден ID продавца через JS: {seller_id}")
                    return seller_id
            except:
                pass
            
            logger.warning(f"⚠️ Не удалось найти ID продавца для товара {product_id}")
            return None
            
        except Exception as e:
            logger.error(f"❌ Ошибка получения ID продавца: {e}")
            return None
    
    def execute_js_fetch(self, url):
        """Выполняет fetch запрос через JavaScript - ВЕРСИЯ 10"""
        try:
            js_code = f"""
            return new Promise((resolve, reject) => {{
                fetch('{url}', {{
                    headers: {{
                        'Accept': 'application/json',
                        'Cache-Control': 'no-cache',
                        'Pragma': 'no-cache'
                    }},
                    mode: 'cors',
                    credentials: 'omit'
                }})
                .then(response => {{
                    if (!response.ok) {{
                        if (response.status === 404) {{
                            resolve({{"error": "not_found", "status": 404}});
                        }} else if (response.status === 403) {{
                            resolve({{"error": "forbidden", "status": 403}});
                        }} else {{
                            resolve({{"error": "http_error", "status": response.status}});
                        }}
                    }}
                    return response.json();
                }})
                .then(data => resolve(data))
                .catch(error => {{
                    resolve({{"error": "fetch_error", "message": error.message}});
                }});
            }});
            """
            
            result = self.driver.execute_script(js_code)
            if result and 'error' in result:
                logger.warning(f"Ошибка fetch {url}: {result['error']}")
            
            return result
            
        except Exception as e:
            logger.warning(f"JS fetch error: {str(e)[:100]}")
            return {"error": str(e)}
    
    def get_supplier_info(self, supplier_id):
        """Получает информацию о поставщике по API - ВЕРСИЯ 10"""
        if supplier_id in self.cache_supplier_info:
            return self.cache_supplier_info[supplier_id]
        
        try:
            supplier_url = f"https://static-basket-01.wbbasket.ru/vol0/data/supplier-by-id/{supplier_id}.json"
            logger.info(f"📋 Запрос информации о поставщике: {supplier_id}")
            
            result = self.execute_js_fetch(supplier_url)
            self.human_delay(0.5, 1)
            
            if result and 'error' not in result:
                # Функция для корректного декодирования строк
                def decode_string(s):
                    if not isinstance(s, str):
                        return s
                    
                    # Пробуем декодировать Unicode escape последовательности
                    try:
                        # Если строка содержит \uXXXX последовательности
                        if '\\u' in s:
                            try:
                                return s.encode('utf-8').decode('unicode_escape')
                            except:
                                pass
                        
                        # Если строка в байтовом представлении
                        if s.startswith('\\x') or '\\x' in s:
                            try:
                                return s.encode('latin-1').decode('utf-8')
                            except:
                                pass
                        
                        # Пробуем разные кодировки
                        for encoding in ['utf-8', 'cp1251', 'latin-1', 'ascii']:
                            try:
                                return s.encode(encoding).decode('utf-8')
                            except:
                                continue
                        
                        return s
                    except:
                        return s
                
                # Декодируем все строковые поля
                for key in result:
                    if isinstance(result[key], str):
                        result[key] = decode_string(result[key])
                
                self.cache_supplier_info[supplier_id] = result
                logger.info(f"✅ Получена информация о поставщике {supplier_id}")
            else:
                result = {
                    'supplierId': supplier_id,
                    'supplierName': '',
                    'supplierFullName': '',
                    'inn': '',
                    'trademark': '',
                    'kpp': '',
                    'unp': '',
                    'bin': '',
                    'unn': '',
                    'taxpayerCode': '',
                    'error': result.get('error') if result else 'no_data'
                }
                self.cache_supplier_info[supplier_id] = result
                logger.warning(f"⚠️ Нет информации о поставщике {supplier_id}")
            
            return self.cache_supplier_info[supplier_id]
            
        except Exception as e:
            logger.warning(f"Ошибка получения информации о поставщике: {e}")
            result = {
                'supplierId': supplier_id,
                'supplierName': '',
                'supplierFullName': '',
                'inn': '',
                'trademark': '',
                'bin': '',
                'taxpayerCode': ''
            }
            self.cache_supplier_info[supplier_id] = result
            return result
    
    def get_supplier_stats(self, supplier_id):
        """Получает статистику продавца по API - ВЕРСИЯ 10"""
        if supplier_id in self.cache_supplier_stats:
            return self.cache_supplier_stats[supplier_id]
        
        try:
            stats_url = f"https://suppliers-shipment-2.wildberries.ru/api/v1/suppliers/{supplier_id}"
            logger.info(f"📊 Запрос статистики продавца: {supplier_id}")
            
            result = self.execute_js_fetch(stats_url)
            self.human_delay(0.5, 1)
            
            if result and 'error' not in result:
                self.cache_supplier_stats[supplier_id] = result
                logger.info(f"✅ Получена статистика продавца {supplier_id}")
            else:
                result = {
                    'id': supplier_id,
                    'saleItemQuantity': 0,
                    'registrationDate': '',
                    'suppRatio': 0,
                    'valuation': '0.0',
                    'valuationToHundredths': '0.00',
                    'feedbacksCount': 0,
                    'rating': 0,
                    'error': result.get('error') if result else 'no_data'
                }
                self.cache_supplier_stats[supplier_id] = result
                logger.warning(f"⚠️ Нет статистики для продавца {supplier_id}")
            
            return self.cache_supplier_stats[supplier_id]
            
        except Exception as e:
            logger.warning(f"Ошибка получения статистики продавца: {e}")
            result = {
                'id': supplier_id,
                'saleItemQuantity': 0,
                'registrationDate': '',
                'suppRatio': 0,
                'valuation': '0.0',
                'feedbacksCount': 0
            }
            self.cache_supplier_stats[supplier_id] = result
            return result
    
    def calculate_work_time(self, registration_date):
        """Вычисляет время работы на площадке - ВЕРСИЯ 10"""
        if not registration_date:
            return "неизвестно"
        
        try:
            # Обрабатываем различные форматы даты
            if registration_date.endswith('Z'):
                registration_date = registration_date[:-1] + '+00:00'
            
            reg_date = datetime.fromisoformat(registration_date)
            now = datetime.now(reg_date.tzinfo) if reg_date.tzinfo else datetime.now()
            
            delta = now - reg_date
            days = delta.days
            
            if days < 0:
                return "неизвестно"
            elif days == 0:
                return "менее дня"
            elif days < 30:
                return f"{days} дней"
            elif days < 365:
                months = days // 30
                remaining_days = days % 30
                if remaining_days > 0 and months < 3:
                    return f"{months} мес. {remaining_days} дн."
                else:
                    return f"{months} месяцев"
            else:
                years = days // 365
                months = (days % 365) // 30
                if months > 0:
                    return f"{years} г. {months} мес."
                else:
                    return f"{years} лет"
                
        except Exception as e:
            logger.debug(f"Ошибка вычисления времени работы: {e}")
            return "неизвестно"
    
    def parse_products(self, query, max_products=None):
        """Основной метод парсинга - ВЕРСИЯ 10 (обрабатывает ВСЕ товары)"""
        logger.info(f"🚀 Начинаем парсинг для запроса: '{query}'")
        
        # Сохраняем запрос для отчета
        self.last_query = query
        
        # Получаем товары
        products = self.search_products_on_page(query)
        if not products:
            logger.error("❌ Не удалось получить товары")
            return []
        
        # Если не указано ограничение, обрабатываем все найденные товары
        if max_products is None or max_products <= 0:
            max_products = len(products)
        
        products_to_process = products[:max_products]
        logger.info(f"📊 Всего товаров на странице: {len(products)}")
        logger.info(f"📦 Будет обработано товаров: {len(products_to_process)}")
        
        results = []
        processed_seller_ids = set()  # Для отслеживания уже обработанных продавцов
        
        for i, product in enumerate(products_to_process):
            try:
                logger.info(f"\n{'='*60}")
                logger.info(f"🔄 Обработка товара {i+1}/{len(products_to_process)}")
                
                product_id = product.get('id')
                product_name = product.get('name', 'Товар без названия')
                
                # Очищаем название от лишних символов
                product_name = re.sub(r'^[\/\-]\s*', '', product_name).strip()
                
                logger.info(f"🆔 Товар: {product_name[:50]}... (ID: {product_id})")
                
                # Получаем ID продавца
                seller_id = product.get('supplierId')
                if not seller_id:
                    seller_id = self.get_seller_id_from_product(product_id)
                
                if not seller_id:
                    logger.warning(f"⚠️ Пропускаем товар {product_id} - не найден продавец")
                    continue
                
                seller_name = product.get('supplier', 'Неизвестно')
                
                # Пропускаем если уже обрабатывали этого продавца (опционально)
                # Раскомментируйте если хотите пропускать дубликаты продавцов
                # if seller_id in processed_seller_ids:
                #     logger.info(f"↩️ Пропускаем - продавец {seller_id} уже обработан")
                #     continue
                
                # Получаем данные продавца
                supplier_info = self.get_supplier_info(seller_id)
                supplier_stats = self.get_supplier_stats(seller_id)
                
                # Вычисляем время работы
                work_time = self.calculate_work_time(supplier_stats.get('registrationDate', ''))
                
                # Форматируем числовые поля
                def format_numeric_field(value):
                    if not value:
                        return ''
                    # Преобразуем в строку и убираем пробелы
                    value_str = str(value).strip()
                    # Если это число в экспоненциальной форме, конвертируем
                    if 'e+' in value_str.lower() or 'e-' in value_str.lower():
                        try:
                            return str(int(float(value_str)))
                        except:
                            return value_str
                    # Убираем нецифровые символы (кроме первой цифры)
                    digits = re.findall(r'\d+', value_str)
                    if digits:
                        return ''.join(digits)
                    return value_str
                
                # Формируем результат
                result = {
                    # Данные товара
                    'product_id': product_id,
                    'product_name': product_name,
                    'product_link': f"https://www.wildberries.ru/catalog/{product_id}/detail.aspx",
                    
                    # Данные продавца из поиска
                    'seller_id': seller_id,
                    'seller_name': seller_name,
                    
                    # Данные из supplier-by-id.json
                    'seller_full_name': supplier_info.get('supplierFullName', ''),
                    'seller_brand_name': supplier_info.get('trademark', ''),
                    'seller_inn': format_numeric_field(supplier_info.get('inn', '')),
                    'seller_kpp': supplier_info.get('kpp', ''),
                    'seller_bin': format_numeric_field(supplier_info.get('bin', '') or supplier_info.get('taxpayerCode', '')),
                    'seller_unp': supplier_info.get('unp', ''),
                    'seller_unn': supplier_info.get('unn', ''),
                    
                    # Данные из статистики продавца
                    'items_sold': supplier_stats.get('saleItemQuantity', 0),
                    'registration_date': supplier_stats.get('registrationDate', ''),
                    'work_time_on_wb': work_time,
                    'supplier_ratio': supplier_stats.get('suppRatio', 0),
                    'seller_rating': supplier_stats.get('valuation', '0.0'),
                    'seller_rating_full': supplier_stats.get('valuationToHundredths', '0.00'),
                    'feedbacks_count': supplier_stats.get('feedbacksCount', 0),
                    'seller_rating_score': supplier_stats.get('rating', 0),
                    
                    # Ссылки
                    'seller_link': f"https://www.wildberries.ru/seller/{seller_id}",
                    'seller_stats_link': f"https://suppliers-shipment-2.wildberries.ru/api/v1/suppliers/{seller_id}",
                    'seller_info_link': f"https://static-basket-01.wbbasket.ru/vol0/data/supplier-by-id/{seller_id}.json",
                    
                    # Временные метки
                    'parsed_at': datetime.now().isoformat(),
                    'query': query,
                }
                
                results.append(result)
                processed_seller_ids.add(seller_id)  # Добавляем в обработанные
                
                logger.info(f"✅ Товар {product_id} успешно обработан")
                logger.info(f"   Продавец: {seller_name} (ID: {seller_id})")
                logger.info(f"   БИН: {result['seller_bin'][:20] if result['seller_bin'] else 'нет'}")
                logger.info(f"   Продано товаров: {result['items_sold']}")
                logger.info(f"   Время работы: {work_time}")
                logger.info(f"   Рейтинг: {result['seller_rating']}")
                
                # Возвращаемся на страницу поиска для следующего товара
                if i < len(products_to_process) - 1:
                    logger.info("↩️ Возвращаемся к странице поиска...")
                    self.driver.back()
                    self.human_delay(2, 3)
                    
                    # Обновляем страницу поиска
                    try:
                        self.driver.refresh()
                        self.human_delay(1, 2)
                    except:
                        pass
            
            except Exception as e:
                logger.error(f"❌ Ошибка обработки товара {i+1}: {e}")
                import traceback
                logger.debug(traceback.format_exc())
                continue
        
        return results
    
    def save_results(self, results, filename="wildberries_sellers_v10"):
        """Сохраняет результаты - ВЕРСИЯ 10"""
        if not results:
            logger.error("❌ Нет данных для сохранения")
            return False
        
        try:
            # Создаем временную метку для уникальности файлов
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base_filename = f"{filename}_{timestamp}"
            self.results_filename = base_filename  # Сохраняем для использования в отчете
            
            # 1. Сохраняем полные данные в JSON
            json_filename = f"{base_filename}_full.json"
            with open(json_filename, 'w', encoding='utf-8') as f:
                json.dump(results, f, ensure_ascii=False, indent=4, default=str)
            logger.info(f"💾 Полный JSON сохранен: {json_filename}")
            
            # 2. Подготавливаем данные для Excel
            excel_data = []
            for result in results:
                record = {
                    'ID товара': result.get('product_id', ''),
                    'Наименование товара': str(result.get('product_name', ''))[:150],
                    'Ссылка на товар': result.get('product_link', ''),
                    
                    'ID продавца': result.get('seller_id', ''),
                    'Наименование продавца': result.get('seller_name', ''),
                    'Полное название продавца': result.get('seller_full_name', ''),
                    'Бренд продавца': result.get('seller_brand_name', ''),
                    
                    'БИН/ИИН': result.get('seller_bin', ''),
                    'ИНН': result.get('seller_inn', ''),
                    'КПП': result.get('seller_kpp', ''),
                    'УНП': result.get('seller_unp', ''),
                    'УНН': result.get('seller_unn', ''),
                    
                    'Время работы на WB': result.get('work_time_on_wb', ''),
                    'Дата регистрации': result.get('registration_date', ''),
                    'Товаров продано': result.get('items_sold', 0),
                    'Процент выкупа (%)': result.get('supplier_ratio', 0),
                    
                    'Рейтинг продавца': result.get('seller_rating', '0.0'),
                    'Рейтинг (полный)': result.get('seller_rating_full', '0.00'),
                    'Баллы рейтинга': result.get('seller_rating_score', 0),
                    'Количество отзывов': result.get('feedbacks_count', 0),
                    
                    'Ссылка на продавца': result.get('seller_link', ''),
                    'Ссылка на статистику': result.get('seller_stats_link', ''),
                    'Ссылка на информацию': result.get('seller_info_link', ''),
                    
                    'Запрос': result.get('query', ''),
                    'Время парсинга': result.get('parsed_at', ''),
                }
                excel_data.append(record)
            
            # 3. Сохраняем в Excel
            df = pd.DataFrame(excel_data)
            excel_filename = f"{base_filename}.xlsx"
            
            # Создаем writer для настройки колонок
            with pd.ExcelWriter(excel_filename, engine='openpyxl') as writer:
                df.to_excel(writer, index=False, sheet_name='Продавцы_WB')
                
                # Настраиваем ширину колонок
                worksheet = writer.sheets['Продавцы_WB']
                column_widths = {
                    'A': 15,    # ID товара
                    'B': 40,    # Наименование товара
                    'C': 50,    # Ссылка на товар
                    'D': 15,    # ID продавца
                    'E': 25,    # Наименование продавца
                    'F': 30,    # Полное название
                    'G': 20,    # Бренд продавца
                    'H': 20,    # БИН/ИИН
                    'I': 15,    # ИНН
                    'J': 15,    # КПП
                    'K': 15,    # УНП
                    'L': 15,    # УНН
                    'M': 20,    # Время работы
                    'N': 25,    # Дата регистрации
                    'O': 15,    # Товаров продано
                    'P': 15,    # Процент выкупа
                    'Q': 15,    # Рейтинг
                    'R': 15,    # Рейтинг (полный)
                    'S': 15,    # Баллы рейтинга
                    'T': 20,    # Количество отзывов
                    'U': 40,    # Ссылка на продавца
                    'V': 50,    # Ссылка на статистику
                    'W': 50,    # Ссылка на информацию
                    'X': 20,    # Запрос
                    'Y': 25,    # Время парсинга
                }
                
                for col_letter, width in column_widths.items():
                    worksheet.column_dimensions[col_letter].width = width
            
            logger.info(f"💾 Excel файл сохранен: {excel_filename}")
            
            # 4. Сохраняем в CSV
            csv_filename = f"{base_filename}.csv"
            df.to_csv(csv_filename, index=False, encoding='utf-8-sig', sep=';')
            logger.info(f"💾 CSV файл сохранен: {csv_filename}")
            
            # 5. Сохраняем упрощенный JSON (только основные поля)
            simplified_data = []
            for result in results:
                simple = {
                    'product_id': result.get('product_id'),
                    'product_name': result.get('product_name'),
                    'product_link': result.get('product_link'),
                    
                    'seller_id': result.get('seller_id'),
                    'seller_name': result.get('seller_name'),
                    'seller_bin': result.get('seller_bin'),
                    
                    'items_sold': result.get('items_sold'),
                    'work_time_on_wb': result.get('work_time_on_wb'),
                    'seller_rating': result.get('seller_rating'),
                    'supplier_ratio': result.get('supplier_ratio'),
                    
                    'seller_link': result.get('seller_link'),
                }
                simplified_data.append(simple)
            
            simple_json_filename = f"{base_filename}_simple.json"
            with open(simple_json_filename, 'w', encoding='utf-8') as f:
                json.dump(simplified_data, f, ensure_ascii=False, indent=4)
            logger.info(f"💾 Упрощенный JSON сохранен: {simple_json_filename}")
            
            # 6. Сохраняем отчет в TXT
            report = self.generate_summary_report(results)
            report_filename = f"{base_filename}_report.txt"
            with open(report_filename, 'w', encoding='utf-8') as f:
                f.write(report)
            logger.info(f"💾 Текстовый отчет сохранен: {report_filename}")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Ошибка сохранения: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return False
    
    def generate_summary_report(self, results):
        """Генерирует текстовый отчет - ВЕРСИЯ 10 (ИСПРАВЛЕННАЯ)"""
        if not results:
            return "Нет данных для отчета"
        
        # Используем сохраненное имя файла или создаем по умолчанию
        base_filename = getattr(self, 'results_filename', 'wildberries_v10')
        if not base_filename:
            base_filename = 'wildberries_v10'
        
        report_lines = []
        report_lines.append("=" * 80)
        report_lines.append("📊 ОТЧЕТ О ПРОДАВЦАХ WILDBERRIES - ВЕРСИЯ 10")
        report_lines.append("=" * 80)
        report_lines.append(f"Дата создания: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report_lines.append(f"Поисковый запрос: {getattr(self, 'last_query', 'Неизвестно')}")
        report_lines.append("")
        
        report_lines.append("📈 ОБЩАЯ СТАТИСТИКА:")
        report_lines.append(f"   Всего товаров обработано: {len(results)}")
        
        # Уникальные продавцы
        unique_sellers = len(set(r['seller_id'] for r in results))
        report_lines.append(f"   Уникальных продавцов: {unique_sellers}")
        
        # Продавцы с БИН
        sellers_with_bin = len([r for r in results if r.get('seller_bin')])
        report_lines.append(f"   Продавцов с БИН: {sellers_with_bin}")
        
        # Общая статистика
        total_sales = sum(r.get('items_sold', 0) for r in results)
        valid_ratings = [r for r in results if r.get('seller_rating', '0.0') != '0.0']
        avg_rating = sum(float(r['seller_rating']) for r in valid_ratings) / len(valid_ratings) if valid_ratings else 0
        avg_ratio = sum(r.get('supplier_ratio', 0) for r in results) / len(results) if results else 0
        
        report_lines.append("")
        report_lines.append("💰 СТАТИСТИКА ПРОДАЖ:")
        report_lines.append(f"   Всего продано товаров: {total_sales:,}".replace(',', ' '))
        report_lines.append(f"   Средний рейтинг продавцов: {avg_rating:.2f}")
        report_lines.append(f"   Средний процент выкупа: {avg_ratio:.1f}%")
        
        # Топ продавцов
        if results:
            report_lines.append("")
            report_lines.append("🏆 ТОП-5 ПРОДАВЦОВ ПО ПРОДАЖАМ:")
            sorted_by_sales = sorted(results, key=lambda x: x.get('items_sold', 0), reverse=True)[:5]
            
            for i, seller in enumerate(sorted_by_sales, 1):
                report_lines.append(f"{i}. {seller.get('seller_name', 'Неизвестно')}")
                report_lines.append(f"   ID продавца: {seller.get('seller_id', '')}")
                report_lines.append(f"   Продано товаров: {seller.get('items_sold', 0):,}".replace(',', ' '))
                report_lines.append(f"   БИН: {seller.get('seller_bin', 'не указан')}")
                report_lines.append(f"   Время работы на WB: {seller.get('work_time_on_wb', 'неизвестно')}")
                report_lines.append(f"   Рейтинг: {seller.get('seller_rating', '0.0')}")
                report_lines.append(f"   Процент выкупа: {seller.get('supplier_ratio', 0)}%")
                report_lines.append("")
        
        # Пример полной записи
        if results:
            report_lines.append("📋 ПРИМЕР ПОЛНОЙ ЗАПИСИ:")
            example = results[0]
            
            important_fields = [
                ('ID товара', 'product_id'),
                ('Название товара', 'product_name'),
                ('Ссылка на товар', 'product_link'),
                ('ID продавца', 'seller_id'),
                ('Название продавца', 'seller_name'),
                ('Полное название', 'seller_full_name'),
                ('БИН/ИИН', 'seller_bin'),
                ('ИНН', 'seller_inn'),
                ('Продано товаров', 'items_sold'),
                ('Время работы на WB', 'work_time_on_wb'),
                ('Дата регистрации', 'registration_date'),
                ('Процент выкупа', 'supplier_ratio'),
                ('Рейтинг продавца', 'seller_rating'),
                ('Количество отзывов', 'feedbacks_count'),
            ]
            
            for display_name, field_name in important_fields:
                value = example.get(field_name, '')
                if field_name == 'product_name' and isinstance(value, str) and len(value) > 60:
                    value = value[:60] + "..."
                report_lines.append(f"   {display_name}: {value}")
        
        report_lines.append("=" * 80)
        report_lines.append("💾 СОХРАНЕННЫЕ ФАЙЛЫ:")
        report_lines.append(f"   {base_filename}_full.json - Полные данные в JSON")
        report_lines.append(f"   {base_filename}.xlsx - Excel файл с форматированием")
        report_lines.append(f"   {base_filename}.csv - CSV файл (разделитель ';')")
        report_lines.append(f"   {base_filename}_simple.json - Упрощенные данные в JSON")
        report_lines.append(f"   {base_filename}_report.txt - Текстовый отчет")
        report_lines.append(f"   wildberries_parser_v10.log - Лог выполнения")
        report_lines.append("=" * 80)
        
        return "\n".join(report_lines)
    
    def close(self):
        """Закрывает драйвер"""
        if self.driver:
            self.driver.quit()
            logger.info("👋 Драйвер закрыт")


def main_v10():
    """Основная функция запуска парсера - ВЕРСИЯ 10.1"""
    parser = None
    
    try:
        logger.info("=" * 60)
        logger.info("🚀 ЗАПУСК WILDBERRIES ПАРСЕРА - ВЕРСИЯ 10.1")
        logger.info("=" * 60)
        
        # ПАРАМЕТРЫ ПОИСКА - задаются массивом в коде
        search_queries = [
        "Джинсы",           # Ваш запрос
        "Ракетка"        # Другой запрос

        ]
        
        # Общие настройки для всех запросов
        max_products_per_query = None  # None = обработать ВСЕ товары, или укажите число
        headless_mode = False  # False для отладки, True для фонового режима
        
        logger.info(f"📋 Запланировано запросов: {len(search_queries)}")
        logger.info(f"📦 Максимальное количество товаров на запрос: {'все' if max_products_per_query is None else max_products_per_query}")
        
        # Создаем парсер
        parser = WildberriesParserV10(headless=headless_mode)
        
        all_results = []
        
        # Обрабатываем каждый запрос
        for query_index, search_query in enumerate(search_queries, 1):
            try:
                logger.info(f"\n{'#' * 60}")
                logger.info(f"🔍 ЗАПРОС {query_index}/{len(search_queries)}: '{search_query}'")
                logger.info(f"{'#' * 60}")
                
                # Выполняем парсинг для текущего запроса
                start_time = time.time()
                results = parser.parse_products(search_query, max_products_per_query)
                elapsed_time = time.time() - start_time
                
                if results:
                    # Добавляем результаты в общий список
                    all_results.extend(results)
                    
                    # Логируем статистику по текущему запросу
                    logger.info(f"✅ Запрос '{search_query}' обработан успешно!")
                    logger.info(f"   Найдено товаров: {len(results)}")
                    logger.info(f"   Время выполнения: {elapsed_time:.1f} секунд")
                    
                    # Сохраняем промежуточные результаты для каждого запроса
                    if parser.save_results(results, f"wildberries_v10_query_{query_index}"):
                        report = parser.generate_summary_report(results)
                        logger.info(f"📊 Отчет по запросу '{search_query}':")
                        # Выводим только основную статистику
                        report_lines = report.split('\n')
                        for line in report_lines[:15]:  # Первые 15 строк
                            logger.info(f"   {line}")
                    else:
                        logger.error(f"❌ Ошибка при сохранении результатов для запроса '{search_query}'")
                else:
                    logger.warning(f"⚠️ По запросу '{search_query}' не найдено товаров")
                
                # Небольшая пауза между запросами
                if query_index < len(search_queries):
                    logger.info("⏸️ Пауза между запросами...")
                    time.sleep(random.uniform(3, 7))
                    
            except Exception as e:
                logger.error(f"❌ Ошибка при обработке запроса '{search_query}': {e}")
                import traceback
                logger.error(traceback.format_exc())
                continue
        
        # Сохраняем объединенные результаты всех запросов
        if all_results:
            logger.info(f"\n{'=' * 60}")
            logger.info("📦 СОХРАНЕНИЕ ОБЪЕДИНЕННЫХ РЕЗУЛЬТАТОВ")
            logger.info(f"{'=' * 60}")
            
            if parser.save_results(all_results, "wildberries_v10_all_queries"):
                # Выводим общий отчет
                report = parser.generate_summary_report(all_results)
                logger.info("\n" + report)
                
                # Дополнительная информация
                total_time = time.time() - start_time
                logger.info(f"\n⏱️ Общее время выполнения: {total_time:.1f} секунд")
                logger.info(f"📊 Всего обработано товаров: {len(all_results)}")
                logger.info(f"📈 Уникальных продавцов: {len(set(r['seller_id'] for r in all_results))}")
                logger.info("✅ ПАРСИНГ ВСЕХ ЗАПРОСОВ ЗАВЕРШЕН УСПЕШНО!")
            else:
                logger.error("❌ Ошибка при сохранении объединенных результатов")
        else:
            logger.error("❌ Не удалось получить данные ни по одному запросу. Возможные причины:")
            logger.error("   - Сайт заблокировал запросы")
            logger.error("   - Неправильные поисковые запросы")
            logger.error("   - Проблемы с сетью")
            logger.error("   - Изменилась структура сайта Wildberries")
            
    except KeyboardInterrupt:
        logger.info("\n⚠️ Парсинг прерван пользователем (Ctrl+C)")
    except Exception as e:
        logger.error(f"❌ Критическая ошибка: {e}")
        import traceback
        logger.error(traceback.format_exc())
    finally:
        if parser:
            parser.close()


if __name__ == "__main__":
    main_v10()