# Сервис расчёта стоимости доставки

Практическая работа № 6, вариант 3.

Участники: Минская Анастасия, Миронов Данил, Лесняк Кирилл, Кубанцев Владислав.

Сервис реализован на Python и FastAPI. Он получает заказ и адрес, запрашивает зону
у внешнего Geo Service, рассчитывает доставку и сохраняет успешное предложение на
диск. В проекте намеренно только восемь отслеживаемых файлов: код компактно собран
в `app.py`, а четыре вида тестов разделены для явного запуска и проверки.

## Установка и запуск

Требуется Python 3.11 или новее.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```

По умолчанию API работает на `http://localhost:8000`, Geo Service ожидается на
`http://localhost:9090`, предложения сохраняются в `data/offers`.

Настройки можно переопределить:

```bash
GEO_SERVICE_BASE_URL=http://localhost:9090 \
DELIVERY_STORAGE_DIRECTORY=data/offers \
uvicorn app:app
```

Пример запроса:

```bash
curl -i http://localhost:8000/api/v1/delivery-offers \
  -H 'Content-Type: application/json' \
  -d '{
    "order_id": "order-1",
    "address": "Санкт-Петербург, Невский проспект, 1",
    "items": [
      {"price": 2000, "weight_kg": 2.7, "pickup_only": false}
    ]
  }'
```

Сохранённое предложение доступно по
`GET /api/v1/delivery-offers/{order_id}`. Интерактивная документация — `/docs`.

## Контракт Geo Service

```http
POST /v1/zones:classify
Content-Type: application/json
Accept: application/json

{"address":"Санкт-Петербург, Невский проспект, 1"}
```

Успешный ответ: `{"zone":"LOCAL"}`. Разрешены `LOCAL`, `REGIONAL`, `REMOTE`.
HTTP 404 означает `ADDRESS_NOT_SERVICEABLE`. Ошибка 5xx, неизвестная зона и ответ
без `zone` преобразуются в `GEO_UNAVAILABLE` и HTTP 503.

## Тесты

```bash
# Все 26 сценариев
pytest -q

# Unit: чистые правила расчёта, без сети, API и диска
pytest -q test_unit.py

# API: JSON, маршруты и HTTP-ошибки; прикладной сервис заменён stub
pytest -q test_api.py

# Contract: настоящий GeoClient и управляемый HTTPX transport
pytest -q test_contract.py

# System: настоящее FastAPI-приложение и файловое хранилище;
# заменён только внешний Geo Service
pytest -q test_system.py
```

System-тест перезапускает прикладной сервис над тем же временным каталогом и
проверяет, что предложение сохранилось. `PICKUP_ONLY` проверяется до вызова Geo
Service. Ошибочные расчёты на диск не записываются.

## TDD и ветки

| Цикл | Red | Green |
|---|---|---|
| Правила расчёта | `012b01b` | `e262447` |
| API, contract, system | `9de6c5c` | `e04754a` |

- `main` — чистый Python-каркас;
- `feature/core-tdd` — первый PR с доменными правилами;
- `feature/api-contract-system` — второй PR с API, интеграцией и хранением;
- итоговый коммит функциональной реализации — `e04754a`.

## Создание PR

Git remote пока не настроен. После создания пустого GitHub-репозитория:

```bash
git remote add origin <URL_РЕПОЗИТОРИЯ>
git push -u origin main feature/core-tdd feature/api-contract-system

gh pr create --base main --head feature/core-tdd \
  --title 'PR 1: правила расчёта доставки' \
  --body 'Python unit-тесты и реализация. Red: 012b01b, Green: e262447.'

# Выполнить после слияния PR 1
gh pr create --base main --head feature/api-contract-system \
  --title 'PR 2: API, Geo Service и хранение' \
  --body 'API, contract и system тесты. Red: 9de6c5c, Green: e04754a.'
```

Пушить нужно только эти три ветки, без `--all`. Их история начинается с нового
корневого Python-коммита и не содержит старых Java-коммитов.

## Границы решения

- зону определяет только внешний Geo Service;
- цена и вес заказа вычисляются по позициям;
- успешные предложения хранятся в JSON-файлах и переживают перезапуск;
- файловое хранилище рассчитано на один экземпляр учебного сервиса;
- при невозможности доставки API возвращает причину вместо стоимости.
