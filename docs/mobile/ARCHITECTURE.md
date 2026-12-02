# Архитектура GRETA Mobile

## Общая схема

```
┌────────────────────┐        HTTPS + пиннинг         ┌──────────────────────┐
│  GRETA Mobile      │ ─────────────────────────────► │  mobile.gsign...     │
│  (Flutter/Android) │   Bearer-токен (180 дней)      │  nginx 10-летний SSL │
│                    │ ◄───────────────────────────── │         ↓            │
│  • 7 экранов       │        JSON                    │  LAVINA Rust :8080   │
│  • 11 эндпоинтов   │                                │  /api/mobile/*       │
└────────────────────┘                                └──────────────────────┘
                                                                ↓
                                                       ┌──────────────────────┐
                                                       │  PostgreSQL-движок   │
                                                       │  mobile_users        │
                                                       │  mobile_wallets      │
                                                       │  token_transactions  │
                                                       │  token_packages      │
                                                       │  mobile_sessions     │
                                                       └──────────────────────┘
```

## Токеномика (модель DeepSeek)

### Схема данных

```
mobile_users
  id            BIGINT PK
  email         TEXT UNIQUE
  display_name  TEXT
  password_hash TEXT            ← Argon2id
  plan          TEXT            ← 'free' | 'pro' | ...
  created_at    BIGINT
  last_seen_at  BIGINT
  blocked       BIGINT          ← 0 | 1

mobile_wallets
  user_id       BIGINT UNIQUE
  balance       BIGINT          ← текущий баланс
  total_spent   BIGINT
  total_bought  BIGINT
  daily_spent   BIGINT
  daily_reset_at BIGINT
  updated_at    BIGINT

token_transactions
  id            BIGINT PK
  user_id       BIGINT
  kind          TEXT            ← 'bonus' | 'spend' | 'buy' | 'refund'
  tokens        BIGINT          ← >0 пополнение, <0 списание
  balance_after BIGINT
  description   TEXT
  endpoint      TEXT            ← какой API вызвал
  cost_kop      BIGINT          ← цена в копейках (0 сейчас)
  created_at    BIGINT

token_packages              ← заполняется, когда включат оплату
  id            BIGINT PK
  name          TEXT
  tokens        BIGINT
  price_rub     BIGINT
  bonus_pct     BIGINT
  active        BIGINT
  sort_order    BIGINT

mobile_sessions
  token_hash    TEXT UNIQUE     ← SHA-256 от Bearer-токена
  user_id       BIGINT
  created_at    BIGINT
  last_seen_at  BIGINT
  expires_at    BIGINT          ← +180 дней
  device        TEXT
```

### Жизненный цикл запроса

```
1. POST /api/mobile/register
   → создаём пользователя
   → создаём кошелёк с балансом 100 000
   → записываем token_transactions (kind='bonus')
   → выдаём Bearer-токен

2. GET /api/mobile/forecasts
   → проверяем Bearer (mobile_sessions)
   → mobile_charge(user_id, "forecasts_all"):
       • читаем balance
       • cost = 50
       • если balance < cost и FREE_MODE=false → 402
       • иначе списываем min(cost, balance)
       • UPDATE mobile_wallets (balance, total_spent, daily_spent)
       • INSERT token_transactions (kind='spend', tokens=-50)
   → отдаём данные
```

### Включение оплаты (одна строка)

```rust
// src/app.rs, fn mobile_charge
const FREE_MODE: bool = false;   // ← было true
```

После этого:
- при балансе < стоимости → HTTP 402 «Недостаточно токенов»
- в приложении появится экран пополнения (данные уже готовы
  из `/api/mobile/packages`)

## Безопасность

### Сертификатный пиннинг

```
Приложение → TLS handshake → сервер предъявляет leaf-сертификат
                             ↓
          CertificatePin.spkiSha256(cert.der)
                             ↓
          сравнение с закреплённым SPKI
                             ↓
      совпало → запрос идёт
      не совпало → CertPinException
```

**Почему leaf, а не корень:** `dart:io` не отдаёт цепочку, только leaf.
Поэтому:
1. ОС проверяет подпись leaf до доверенного корня (стандартная защита).
2. Мы дополнительно проверяем, что leaf — **наш** (SPKI-хеш).

**Срок:** сертификат KVANTT LLC выпущен 02.12.2026, действует до
29.11.2036. Пересборка приложения не нужна.

### Двухсертификатная схема nginx

```
gsign.duckdns.org        → Let's Encrypt (авто-обновление, браузеры)
mobile.gsign.duckdns.org → GRETA Mobile Root CA (10 лет, приложение)
```

Разные SNI — браузеры получают LE без предупреждений, приложение
пиннит собственный сертификат.

## Что НЕ отдаётся в мобильный API

| Поле | Почему скрыто |
|---|---|
| `rank` | вес модели в ансамбле — коммерческая тайна |
| `samples` | объём обучения (раскрывает масштаб) |
| `model` | внутреннее имя (`lightgbm`, `orchestrator`) |
| `extra` | служебные строки («согласовано 12/20») |
| `updated_at` | точное время пересчёта |

Приложение показывает только `display` («Бустинг», «Сезонность»)
и `accuracy` — итоговую точность.

## Эндпоинты

| Метод | Путь | Стоимость | Описание |
|---|---|---|---|
| POST | `/api/mobile/register` | — | Регистрация + 100 000 токенов |
| POST | `/api/mobile/login` | — | Вход |
| POST | `/api/mobile/logout` | — | Выход |
| GET | `/api/mobile/me` | — | Профиль + кошелёк |
| GET | `/api/mobile/wallet` | — | Баланс |
| GET | `/api/mobile/packages` | — | Тарифы пополнения |
| GET | `/api/mobile/history` | — | История операций |
| GET | `/api/mobile/pricing` | — | Стоимость запросов |
| GET | `/api/mobile/forecasts` | 50 | Все прогнозы |
| GET | `/api/mobile/forecast/:sym` | 10 | Прогноз по активу |
| GET | `/api/mobile/arena` | 30 | Арена моделей |
| GET | `/api/mobile/news` | 5 | Новости |
| GET | `/api/mobile/market/:sym` | 20 | График рынка |

## Структура приложения

```
lib/
├── main.dart                вход/выход
├── core/
│   ├── api.dart             клиент REST (11 эндпоинтов)
│   ├── secure_http.dart     HTTP + пиннинг
│   ├── cert_pin.dart        ASN.1-парсер SPKI + SHA-256
│   └── theme.dart           тёмная тема (палитра админки)
├── widgets/
│   └── common.dart          карточки, метрики, форматирование
└── screens/
    ├── login_screen.dart    вход/регистрация
    ├── home_screen.dart     обзор + баланс
    ├── forecast_screen.dart рейтинг моделей + прогнозы
    ├── arena_screen.dart    арена по активам
    ├── news_screen.dart     новости с сентиментом
    ├── wallet_screen.dart   баланс, тарифы, история
    └── profile_screen.dart  профиль + сервер
```

## Сборка

```bash
# Зависимости
flutter pub get

# Проверка
flutter analyze

# APK
flutter build apk --release
# → build/app/outputs/flutter-apk/app-release.apk
```

Требуется:
- Flutter 3.27+
- JDK 21 (Temurin)
- Android SDK 35
- AGP 8.7+, Gradle 8.9+
