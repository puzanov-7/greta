# GRETA v1.0 — прогнозно-аналитическая панель (золото + биткоин)
# © ООО «КВАНТЪ» (LLC "KVANTT") · ИНН 5024262519 · ОГРН 1265000044748
# watermark: GRETA/2026/KVANTT/7f3a9c1e
# ============================================================================
# Файл: __init__.py (корневая директория)
# ============================================================================
"""
GRETA v1.0 — Gold & Bitcoin Analytics
================================================================================
© 2025-2026 ООО "КВАНТЪ" | ИНН 5024262519 | ОГРН 1265000044748

Коммерческая лицензия. Все права защищены.
Копирование, распространение, модификация, взлом запрещены.

ОСОБЕННОСТИ ВЕРСИИ 1.0:
- Сервисная архитектура (services/)
- Фоновое обновление данных (цены, новости, макро, прогнозы)
- Потокобезопасное хранилище DataStore
- Единая база данных LAVINA (Rust) через HTTP-клиент
- Автоматическая оптимизация прогноза и сентимента в фоне
- Экономический календарь (ECB)
- Контекстное логирование времени выполнения ключевых операций

Коммерция, авторизация и подписки удалены: пользователь видит два графика
и два вопроса с ответами ДА/НЕТ; ответы сохраняются в LAVINA.

КОНТАКТНАЯ ИНФОРМАЦИЯ:
- Email: llc-kvantt@yandex.ru
- Сайт: www.квантъ.рф
================================================================================
"""
import logging
logger = logging.getLogger(__name__)
import sys
from pathlib import Path
from typing import Dict, Any

# Добавляем корневую директорию в путь
ROOT_DIR: Path = Path(__file__).parent.absolute()
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# Версия системы
__version__: str = '1.0'
__author__: str = 'ООО "КВАНТЪ"'
__license__: str = 'Коммерческая лицензия'
__copyright__: str = '© 2025-2026 ООО "КВАНТЪ". Все права защищены.'

# Контактная информация
COMPANY_EMAIL: str = 'llc-kvantt@yandex.ru'
COMPANY_WEBSITE: str = 'www.квантъ.рф'
COMPANY_INN: str = '5024262519'
COMPANY_OGRN: str = '1265000044748'

# Лицензионная информация
LICENSE_INFO: Dict[str, str] = {
    'company': 'ООО "КВАНТЪ"',
    'inn': '5024262519',
    'ogrn': '1265000044748',
    'kpp': '502401001',
    'okpo': '1234567890',
    'okved': '62.01, 62.02, 62.09, 63.11, 72.19',
    'address': '140000, Московская область, г. Люберцы, ул. Комсомольская, д. 15, офис 304',
    'email': 'llc-kvantt@yandex.ru',
    'website': 'www.квантъ.рф',
    'license_type': 'Коммерческая исключительная',
    'protection': 'Защищено от копирования, распространения, модификации, взлома',
    'penalty': 'Нарушение лицензии — компенсация 1 000 000 ₽ за каждый факт',
}


def get_license_info() -> Dict[str, str]:
    """Возвращает информацию о лицензии."""
    return LICENSE_INFO.copy()


def get_version() -> str:
    """Возвращает версию системы."""
    return __version__


def get_contacts() -> Dict[str, str]:
    """Возвращает контактную информацию компании."""
    return {
        'email': COMPANY_EMAIL,
        'website': COMPANY_WEBSITE,
        'inn': COMPANY_INN,
        'ogrn': COMPANY_OGRN,
    }


__all__: list = [
    '__version__',
    '__author__',
    '__license__',
    '__copyright__',
    'COMPANY_EMAIL',
    'COMPANY_WEBSITE',
    'COMPANY_INN',
    'COMPANY_OGRN',
    'LICENSE_INFO',
    'get_license_info',
    'get_version',
    'get_contacts',
]