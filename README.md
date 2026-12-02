<div align="center">

<img src="docs/images/logo.png" alt="GRETA" width="120" />

# GRETA

### Новое слово в финансовой аналитике

**Ансамбль из 10 ИИ-моделей, который объясняет, почему цена движется именно так**

[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://python.org)
[![Rust](https://img.shields.io/badge/Rust-1.75+-000000?logo=rust&logoColor=white)](https://rust-lang.org)
[![Dash](https://img.shields.io/badge/Dash-2.18-008DE4?logo=plotly&logoColor=white)](https://dash.plotly.com)
[![License: MIT](https://img.shields.io/badge/Code_License-MIT-yellow.svg)](LICENSE-CODE)
[![License: GRETA](https://img.shields.io/badge/Model_License-GRETA-blue.svg)](LICENSE-MODEL)

[🚀 **Продукт в работе**](https://gsign.duckdns.org/) ·
[🏢 **Сайт собственника**](https://квантъ.рф) ·
[📸 Скриншоты](docs/SCREENSHOTS.md) ·
[🏗 Архитектура](docs/ARCHITECTURE.md) ·
[🤖 Модели](docs/MODELS.md)

</div>

---

## 📱 Мобильное приложение (Android)

[![Скачать APK](https://img.shields.io/badge/Скачать-APK-3DDC84?style=for-the-badge&logo=android&logoColor=white)](https://github.com/puzanov-7/greta/releases/latest/download/GRETA.apk)

<p align="center">
  <img src="docs/mobile/qr-download.png" width="260" alt="QR-код для скачивания GRETA Mobile">
</p>

**Наведите камеру телефона на QR-код** — откроется страница скачивания.

| | |
|---|---|
| **Версия** | 1.0.5 — сразу дашборд (Android 5.0+) |
| **Размер** | 20.7 МБ |
| **Документация** | [Установка](docs/mobile/INSTALL-ANDROID.md) · [Архитектура](docs/mobile/ARCHITECTURE.md) · [Автообновление](docs/mobile/AUTOUPDATE.md) · [Изменения](docs/mobile/CHANGELOG.md) |
| **Безопасность** | Сертификатный пиннинг (сертификат до 2036 г.) |
| **Обновления** | Автоматически при запуске |

### Что внутри
- **Без авторизации** — сразу дашборд
- Прогнозы по BTCUSDT / XAUUSDT
- Арена моделей с точностью
- Новости с сентиментом
- Автообновление при запуске

---

## Что такое GRETA

**GRETA** — аналитическая платформа для финансовых рынков, которая
прогнозирует движение цен на **золото (XAU/USDT)** и **биткоин (BTC/USDT)**
с помощью ансамбля из 10 моделей машинного обучения.

В отличие от «чёрных ящиков», GRETA **объясняет** каждое решение:

> *«Баланс сил решительно смещён в пользу снижения: за снижение
> выступают 3 фактора — тренд, MACD, ансамбль. Совокупная вероятность
> роста — лишь 32% (логит −0.76).»*

<div align="center">
  <img src="docs/images/01-market.png" alt="Рынок и аналитика" width="800" />
  <br />
  <em>График с прогнозом, доверительным интервалом 95% и индикаторами</em>
</div>

---

## 🚀 Продукт в работе

Платформа **запущена в продакшене** и работает в реальном времени прямо сейчас.

| | |
|---|---|
| 🚀 **Продукт** | **[gsign.duckdns.org](https://gsign.duckdns.org/)** — работает в продакшене |
| 🏢 **Собственник** | **[квантъ.рф](https://квантъ.рф)** — ООО «КВАНТЪ» |
| 📧 **Контакты** | [llc-kvantt@yandex.ru](mailto:llc-kvantt@yandex.ru) |

> Это **не демо и не прототип** — полноценная аналитическая платформа:
> живые данные с бирж, работающий ансамбль из 10 моделей
> и объяснение каждого прогноза.

---

## 🔥 Почему это интересно

| | |
|---|---|
| **10 моделей** | Каждая со своим характером, весом и метриками |
| **Объяснимость** | Не «купи/продай», а **почему** |
| **Новостной сентимент** | Оценка тональности новостного фона |
| **Карта здоровья** | Наглядное состояние каждой модели |

---

## 📸 Скриншоты

<table>
<tr>
<td width="50%">
<img src="docs/images/05-singularity.png" alt="Карта здоровья" />
<br /><b>Карта здоровья</b> — 6 моделей, реальные метрики
</td>
<td width="50%">
<img src="docs/images/03-digest.png" alt="Дайджест" />
<br /><b>Аналитический дайджест</b> — объяснение движения цены
</td>
</tr>
<tr>
<td width="50%">
<img src="docs/images/02-news.png" alt="Новости и сентимент" />
<br /><b>Новости и сентимент</b> — тональность новостного фона
</td>
<td width="50%">
<img src="docs/images/04-contacts.png" alt="Обратная связь" />
<br /><b>Обратная связь</b> — опрос пользователей
</td>
</tr>
</table>

---

## 🏗 Технологический стек

<table>
<tr>
<td><b>Язык</b></td>
<td>
  <img src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Rust-1.75+-000000?style=flat-square&logo=rust&logoColor=white" />
</td>
</tr>
<tr>
<td><b>UI</b></td>
<td>
  <img src="https://img.shields.io/badge/Dash-2.18-008DE4?style=flat-square&logo=plotly&logoColor=white" />
  <img src="https://img.shields.io/badge/Plotly-5.24-3F4F75?style=flat-square&logo=plotly&logoColor=white" />
  <img src="https://img.shields.io/badge/Bootstrap-5-7952B3?style=flat-square&logo=bootstrap&logoColor=white" />
</td>
</tr>
<tr>
<td><b>Аналитика</b></td>
<td>
  <img src="https://img.shields.io/badge/pandas-2.2-150458?style=flat-square&logo=pandas&logoColor=white" />
  <img src="https://img.shields.io/badge/NumPy-1.26-013243?style=flat-square&logo=numpy&logoColor=white" />
</td>
</tr>
<tr>
<td><b>Обработка текста</b></td>
<td>
  <img src="https://img.shields.io/badge/Transformers-4.45-FFD21E?style=flat-square&logo=huggingface&logoColor=black" />
  <img src="https://img.shields.io/badge/opus--mt--en--ru-298MB-FF6F00?style=flat-square" />
</td>
</tr>
<tr>
<td><b>Данные</b></td>
<td>
  <img src="https://img.shields.io/badge/ccxt-4.4-F7A41D?style=flat-square" />
  <img src="https://img.shields.io/badge/RSS-120%2B%20источников-FF6600?style=flat-square" />
</td>
</tr>
<tr>
<td><b>БД</b></td>
<td>
  <img src="https://img.shields.io/badge/SQLite-3-003B57?style=flat-square&logo=sqlite&logoColor=white" />
  <em>публичная сборка</em>
</td>
</tr>
</table>

---

## 🤖 Модели ансамбля

<table>
<tr><th>Модель</th><th>Что делает</th></tr>
<tr>
<td><b>Ансамбль</b></td>
<td>Объединяет прогнозы всех моделей</td>
</tr>
<tr>
<td><b>Бустинг</b></td>
<td>Градиентный бустинг на деревьях</td>
</tr>
<tr>
<td><b>Сезонность</b></td>
<td>Выделяет временные паттерны</td>
</tr>
<tr>
<td><b>Статистика</b></td>
<td>Классические модели временных рядов</td>
</tr>
<tr>
<td><b>Нейросеть остатков</b></td>
<td>Коррекция систематических ошибок</td>
</tr>
<tr>
<td><b>Оркестратор</b></td>
<td>Выбор лучшей модели под текущий режим</td>
</tr>
<tr>
<td><b>Сентимент</b></td>
<td>Тональность новостного фона</td>
</tr>
<tr>
<td><b>Микро-колебания</b></td>
<td>Краткосрочные движения цены</td>
</tr>
<tr>
<td><b>Лексикон</b></td>
<td>Словарь финансовых терминов</td>
</tr>
<tr>
<td><b>Пробой</b></td>
<td>Уровни поддержки и сопротивления</td>
</tr>
</table>

<div align="center">
  <img src="docs/images/05-singularity.png" alt="Карта здоровья" width="800" />
  <br />
  <em>Радиолокационные диаграммы: точность, опыт, стабильность,
  надёжность, активность</em>
</div>

> ⚠️ **Алгоритмы взвешивания, оптимизации и обучения — коммерческая тайна.**
> В репозитории — только интерфейсы и документация.

## 🏛 Архитектура

```
┌─────────────────────────────────────────────────────────────┐
│                     GRETA Dashboard                          │
│  Dash + Plotly + Bootstrap 5 (dark)                         │
└──────────────────┬──────────────────────────────────────────┘
                   │ HTTP/WebSocket
┌──────────────────▼──────────────────────────────────────────┐
│                    Хранилище данных                        │
│  SQLite (публичная сборка) · файл на диске                 │
└──────────────────┬──────────────────────────────────────────┘
                   │
       ┌───────────┼───────────┐
       ▼           ▼           ▼
   ┌───────┐  ┌───────┐  ┌───────┐
   │ ccxt  │  │  RSS  │  │ Proxy │
   │ биржи │  │ новости│  │ рыноч.│
   └───────┘  └───────┘  └───────┘
```

Подробнее — [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

---

## 🚀 Быстрый старт

### Требования

- **Python 3.11+** (проверено на 3.13)
- 2 GB RAM (минимум для UI)
- Опционально: **Docker**
- Внешняя БД **не нужна** — используется встроенный SQLite

### Установка (проверено)

```bash
git clone https://github.com/puzanov-7/greta.git
cd greta

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
cp .env.example .env

# Сгенерируй SECRET_KEY:
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"
# → вставь вывод в .env

python -m greta.dashboard
```

Открой **http://127.0.0.1:8050**

> ⏳ **Первый запуск** занимает ~10-20 сек: создаётся SQLite-файл, DataStore, стартуют фоновые сервисы.

### Что будет работать сразу

| Компонент | Статус |
|---|---|
| 🖥 Дашборд (4 вкладки) | ✅ |
| 📊 Графики Plotly | ✅ (демо-данные) |
| 🌐 Интерфейс на русском/английском | ✅ |
| 🔌 Фетчеры ccxt/RSS | ✅ |
| 🧠 **Прогноз ансамбля** | ❌ приватно |

> UI работает без прогнозов. Ансамбль моделей не входит в репозиторий —
> на вкладках будут заглушки вместо живых прогнозов.

### Альтернатива: `python -m greta.run`

```bash
python -m greta.run --host 0.0.0.0 --port 8050
```

### Docker (проверено)

```bash
docker build -t greta .
docker run --rm -p 8050:8050 --env-file .env greta
```

Открой **http://127.0.0.1:8050**

> Образ: `python:3.13-slim` + Dart/Plotly зависимости. Размер ~400 MB.

### Опционально: ML-модели

Для работы сентимента (публичная часть) нужны:

```bash
pip install -r requirements-optional.txt
```

> Это добавит ML-библиотеки (~1.5 GB).
> Ансамбль всё равно не заработает — реализация моделей не публикуется.

### Частые проблемы

| Симптом | Решение |
|---|---|
| `ModuleNotFoundError: dash` | Активируй venv: `source .venv/bin/activate` |
| `SECRET_KEY не задан` | Добавь в `.env`: `SECRET_KEY=<64 hex>` |
| `Порт 8050 занят` | `python -m greta.run --port 8051` |
| `PyTorch не установлен` | Это предупреждение, не ошибка — UI работает |
| Зависает на старте | Первый запуск создаёт SQLite-файл, подожди 20 сек |

---

## 📁 Структура

```
greta/
├── greta/
│   ├── dashboard.py          # UI (Dash)
│   ├── config.py             # Конфигурация
│   ├── run.py                # CLI-точка входа
│   ├── assets/               # Переводчики
│   ├── core/                 # Публичное ядро
│   │   ├── interfaces.py     # Абстракции моделей
│   │   ├── ccxt_fetcher.py   # Загрузка данных
│   │   ├── data_store.py     # Хранилище
│   │   └── ...               # (см. core/README.md)
│   ├── services/             # Сервисы
│   ├── data/                 # Парсеры и менеджер данных
│   └── ml/                   # (приватно — см. ml/README.md)
├── docs/
│   ├── images/               # Скриншоты
│   ├── ARCHITECTURE.md
│   ├── MODELS.md
│   └── SCREENSHOTS.md
├── examples/                 # Примеры использования
├── tests/                    # Тесты
├── requirements.txt
├── requirements-optional.txt
├── Dockerfile
├── .dockerignore
├── .env.example
├── LICENSE-CODE      # MIT
├── LICENSE-MODEL     # GRETA Model License
└── README.md
```

---

## 🎯 Что в репозитории

### ✅ Публично

- 🖥 **UI-дашборд** (Dash, полностью)
- 🔌 **Интерфейсы моделей** (Protocol)
- 📡 **Фетчеры данных** (ccxt, RSS)
- 🌍 **Переводчик EN→RU**
- 📚 **Документация** (архитектура, API)

### 🔒 Приватно (ноу-хау)

- 🧠 Алгоритм ансамбля
- ⚖️ Оптимизация весов (Beta/Wilson/GLRT/TDA)
- 🎓 Обучение моделей
- 🔄 DI-контейнер
- 📈 Накопление опыта

---

## 💎 Что в репозитории и что нет

### ✅ В репозитории (MIT)

Всё, что нужно для запуска дашборда и работы с данными:
интерфейсы, фетчеры, клиент БД, UI, примеры.

### 🔒 Не в репозитории (ноу-хау)

Реализация алгоритмов ансамбля, весов и оптимизации — не публикуется.

**Публичного API на данный момент нет.**

Расширение финансовых инструментов и диапазонов таймфреймов — в разработке.
Следите за обновлениями в этом репозитории или на
[квантъ.рф](https://квантъ.рф).

### 📬 Связаться

- **Сайт собственника:** [квантъ.рф](https://квантъ.рф)
- **Email:** [llc-kvantt@yandex.ru](mailto:llc-kvantt@yandex.ru)
- **Продукт в продакшене:** [gsign.duckdns.org](https://gsign.duckdns.org/)

### 🧪 Что можно сделать прямо сейчас

```bash
# 1. Запустить локально (только UI, без ансамбля)
git clone https://github.com/puzanov-7/greta.git
cd greta
pip install -r requirements.txt
cp .env.example .env
python -m greta.dashboard

# 2. Открыть работающий продукт
#    https://gsign.duckdns.org/

# 3. Изучить архитектуру
#    docs/ARCHITECTURE.md
#    docs/MODELS.md
```

---

## 📊 Эффективность моделей

Живые метрики из продакшена — **XAU/USDT, 1h, горизонт 6ч**.

### Прогнозные модели

| Модель | Точность | MAE | RMSE | Проверок | Токенов | Опыт |
|---|---:|---:|---:|---:|---:|---:|
| **Сезонность** | **62.8%** | 1.15e-3 | 1.40e-3 | 154 | 4 321 | 59% |
| **Ансамбль** | **61.4%** | 1.25e-3 | 1.52e-3 | 155 | 1 300 | 59% |
| **Бустинг** | **61.0%** | 1.31e-3 | 1.59e-3 | 154 | 31 882 | 59% |
| **Статистика** | **56.4%** | 1.29e-3 | 1.58e-3 | 151 | 17 555 | 59% |
| **Нейросеть остатков** | **56.4%** | 1.26e-3 | 1.52e-3 | 155 | 11 323 | 59% |
| **Оркестратор** | **40.8%** | 2.37e-3 | 2.78e-3 | 153 | 649 | 59% |

### Как читать метрики

| Метрика | Что означает |
|---|---|
| **Точность** | Интегральное совпадение прогноза с реальным движением |
| **MAE** | Средняя абсолютная ошибка доходности |
| **RMSE** | Среднеквадратичная ошибка (штрафует крупные промахи) |
| **Проверок** | Сколько прогнозов уже сверено с фактом |
| **Токенов** | Объём вычислений модели |
| **Опыт** | Накопленный стаж (0–100%) |

> 🎯 Для сравнения: **случайное угадывание направления — 50%**.
> Ансамбль на **61.4%** — статистически значимое преимущество.

> 🔒 Методика расчёта точности и весов — коммерческая тайна.
> Показываются только итоговые значения.

### Что это значит на практике

```
Модель 61.4% точности при горизонте 6 часов означает:
  • из 100 прогнозов ~61 совпадает с реальным движением
  • MAE 1.25e-3 = средняя ошибка 0.125% от цены
  • при цене $3 600 — это ±$4.5
```


## 🤝 Участие

Мы открыты к контрибьюторам!

- 🐛 [Сообщить о баге](https://github.com/puzanov-7/greta/issues/new?template=bug_report.md)
- 💡 [Предложить фичу](https://github.com/puzanov-7/greta/issues/new?template=feature_request.md)
- 🔧 [Pull Request](CONTRIBUTING.md)
- 🔒 [Security Policy](SECURITY.md)

---

## 📜 Лицензия

Проект использует **двухуровневую лицензию** — так же, как DeepSeek:

| Компонент | Лицензия | Что покрывает |
|---|---|---|
| **Код** | [MIT](LICENSE-CODE) | UI, фетчеры, интерфейсы, документация |
| **Модели** | [GRETA Model License](LICENSE-MODEL) | Алгоритмы ансамбля, веса, оптимизация |

### Код (MIT)

```
✅ Использовать в коммерческих целях
✅ Модифицировать
✅ Распространять
✅ Сублицензировать
⚠️ Сохранить уведомление об авторстве
```

### Модели (GRETA Model License)

**Разрешено:**

```
✅ Использовать через API (с токеном)
✅ Модифицировать для внутренних нужд
✅ Публично оценивать, тестировать и критиковать продукт
   (gsign.duckdns.org) в рамках публичного интерфейса
✅ Проводить security-аудит (с ответственным раскрытием)
✅ Публиковать академические исследования о публичном поведении
   (без воспроизведения алгоритмов)
```

**Запрещено:**

```
🚫 Военное применение
🚫 Обход лицензирования и reverse-engineering
🚫 Distillation — обучение, дистилляция, имитация модели на основе
   её Output, confidence scores, объяснений или точности
🚫 Competing products — создание конкурирующей финансовой
   аналитики (дашборд, API, бот, сервис прогнозов) на основе
   поведения или Output GRETA
🚫 Автоматический парсинг продукта (scraping)
```

### Почему так строго?

GRETA — это **ноу-хау**. Мы открываем код инфраструктуры (UI, фетчеры,
интерфейсы), но **алгоритмы ансамбля, веса и оптимизация** — ядро бизнеса.
Лицензия защищает от копирования логики, а не от изучения кода.

Это стандартная практика: так же лицензируются Llama (Meta),
DeepSeek, Mistral и другие open-weights модели.

### Что остаётся открытым

| Открыто (MIT) | Закрыто (GRETA Model License) |
|---|---|
| `dashboard.py` (UI) | Алгоритм ансамбля |
| `ccxt_fetcher.py` (данные) | Веса моделей |
| `interfaces.py` (абстракции) | Оптимизация (Beta/Wilson/GLRT) |
| Клиент БД (SQLite) | Обучение моделей |
| Документация | DI-контейнер |

Полный текст: **[LICENSE-MODEL](LICENSE-MODEL)**

```
Copyright (c) 2026 ООО «КВАНТЪ» (KVANTT LLC)
ИНН 5024262519 · ОГРН 1265000044748 · квантъ.рф
```

---

## 📞 Контакты

<div align="center">

**ООО «КВАНТЪ»**

🌐 [квантъ.рф](https://квантъ.рф) ·
📧 [llc-kvantt@yandex.ru](mailto:llc-kvantt@yandex.ru) ·
🐙 [github.com/puzanov-7](https://github.com/puzanov-7)

[![Live](https://img.shields.io/badge/🚀_Продукт_в_работе-gsign.duckdns.org-brightgreen?style=for-the-badge)](https://gsign.duckdns.org/)

</div>

---

<div align="center">
<sub>© 2026 ООО «КВАНТЪ». Материалы носят информационный характер и не являются инвестиционной рекомендацией.</sub>
</div>
