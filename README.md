# 🚀 API Documentation Generator

Система автоматического анализа и документирования REST API на Go с поддержкой **версионирования**, **swaggo аннотаций**, и **OpenAPI 3.0**.

---

## 📋 Содержание

- [Обзор](#обзор)
- [Архитектура](#архитектура)
- [Установка](#установка)
- [Использование](#использование)
- [Примеры](#примеры)
- [API и компоненты](#api-и-компоненты)

---

## 🎯 Обзор

Система предназначена для:

✅ **Автоматического анализа** Go кода и извлечения REST API endpoints  
✅ **Поддержки swaggo аннотаций** для документации  
✅ **Генерации OpenAPI 3.0 спецификации** (Swagger JSON)  
✅ **Версионирования API** - отслеживание изменений между версиями  
✅ **Обнаружения изменений** - какие endpoints добавлены, удалены, изменены  
✅ **Генерации HTML документации** с интерактивным UI  
✅ **Работы с GitHub API** - анализ репозиториев напрямую  
✅ **Локального анализа** - анализ файлов на диске  

### Поддерживаемые фреймворки Go:

- **Gin** (`router.GET("/path", handler)`)
- **Echo** (`e.GET("/path", handler)`)
- **Chi** (`r.Get("/path", handler)`)
- **Gorilla Mux** (`router.HandleFunc("/path", handler)`)
- **Fiber** (`app.Get("/path", handler)`)
- Стандартная библиотека `http`

---

## 🏗️ Архитектура

```
api-docs-generator/
├── src/
│   ├── core/                      # Ядро системы
│   │   ├── analyzer.py            # Анализатор Go кода (regex-based)
│   │   ├── models.py              # Модели данных (Endpoint, Parameter, etc)
│   │   ├── swaggo_parser.py       # Парсинг swaggo аннотаций
│   │   ├── struct_parser.py       # Парсинг Go struct'ов
│   │   ├── storage.py             # Версионирование и хранение
│   │   ├── change_detector.py     # Обнаружение изменений
│   │   └── advanced_regex_patterns.py  # Расширенные паттерны для фреймворков
│   │
│   ├── generators/                # Генераторы документации
│   │   ├── swagger_generator.py   # Генерация OpenAPI 3.0 JSON
│   │   └── html_generator.py      # Генерация HTML документации
│   │
│   ├── fetchers/                  # Получение исходного кода
│   │   └── github_fetcher.py      # GitHub API интегрция
│   │
│   └── api/
│       └── cli.py                 # Command-line интерфейс
│
└── api-docs/                      # Хранилище (создается при работе)
    ├── versions/                  # Сохраненные версии
    │   ├── v20260107_194456.json
    │   ├── v20260107_194456.yaml
    │   └── ...
    ├── current.json               # Текущее состояние API
    ├── changelog.json             # История изменений
    └── metadata.json              # Метаданные проекта
```

---

## 📦 Компоненты системы

### 1. **GoAnalyzer** (`analyzer.py`)
Анализирует Go код и извлекает endpoints.

**Функции:**
- Regex-based парсинг различных фреймворков
- Поддержка inline handlers и именованных функций
- Извлечение parameters, responses
- Парсинг swaggo аннотаций
- Парсинг Go структур для примеров

**Поддерживаемые паттерны:**
```go
// Gin/Echo
router.GET("/users", GetUsers)
router.POST("/users", CreateUser)

// Chi
r.Get("/posts/{id}", GetPost)

// Gorilla Mux
r.HandleFunc("/api/v1/items", GetItems)

// С inline handlers
router.GET("/health", func(c *gin.Context) {
    c.JSON(200, gin.H{"status": "ok"})
})
```

### 2. **SwaggoParser** (`swaggo_parser.py`)
Парсит swaggo аннотации из Go кода.

**Поддерживаемые аннотации:**
```go
// @Summary Get all users
// @Description Retrieve list of all registered users
// @Tags users
// @Accept json
// @Produce json
// @Param limit query integer false "Max results"
// @Param offset query integer false "Offset"
// @Success 200 {array} User "List of users"
// @Failure 400 "Bad request"
// @Failure 500 "Internal error"
// @Router /users [GET]
func GetUsers(c *gin.Context) {
    ...
}
```

### 3. **StructParser** (`struct_parser.py`)
Парсит Go struct'ы и преобразует в OpenAPI schemas.

**Примеры:**
```go
type User struct {
    ID       int       `json:"id"`              // User ID
    Name     string    `json:"name" binding:"required"`  // Full name
    Email    string    `json:"email"`           // Email address
    CreatedAt time.Time `json:"created_at"`    // Created timestamp
}
```

Преобразуется в:
```json
{
  "type": "object",
  "title": "User",
  "properties": {
    "id": {"type": "integer", "description": "User ID"},
    "name": {"type": "string", "description": "Full name"},
    "email": {"type": "string"},
    "created_at": {"type": "string", "format": "date-time"}
  },
  "required": ["name", "email"]
}
```

### 4. **ChangeDetector** (`change_detector.py`)
Обнаруживает и отслеживает изменения между версиями.

**Типы изменений:**
- ➕ Добавлены endpoints
- ➖ Удалены endpoints
- ✏️ Изменены endpoints (параметры, описание, ответы)

### 5. **VersionStorage** (`storage.py`)
Управляет версионированием API.

**Функции:**
- Сохранение версий в JSON и YAML
- История всех версий
- Откат к предыдущей версии
- Сравнение версий
- Экспорт в различные форматы

### 6. **SwaggerGenerator** (`swagger_generator.py`)
Генерирует OpenAPI 3.0 спецификацию.

**Функции:**
- Корректная генерация paths и operations
- Поддержка всех HTTP методов
- Правильная генерация requestBody
- Примеры и схемы responses
- Поддержка custom компонентов (schemas)

### 7. **GitHubFetcher** (`github_fetcher.py`)
Получает Go файлы из GitHub репозиториев через REST API.

**Возможности:**
- Работа без git clone (экономия места и времени)
- Поддержка GitHub Personal Access Token
- Обработка rate limits
- Поддержка различных веток

---

## 🔧 Установка

### Требования
- Python 3.8+
- pip

### Зависимости
```bash
pip install requests pyyaml
```

### Структура проекта

```bash
# Клонирование репозитория
git clone <repo>
cd api-docs-generator

# Создание виртуального окружения
python -m venv venv
source venv/bin/activate  # На Windows: venv\Scripts\activate

# Установка зависимостей
pip install requests pyyaml
```

---

## 🎮 Использование

### Базовое использование через CLI

#### 1️⃣ Анализировать репозиторий и сохранить версию

```bash
# Из GitHub репозитория
python -m src.api.cli --analyze --repo-url golang/go

# С GitHub token для большего лимита запросов
python -m src.api.cli --analyze --repo-url myname/myapi --github-token ghp_xxxxx

# Из локальной директории
python -m src.api.cli --analyze --directory ./my-go-project
```

#### 2️⃣ Показать все сохраненные версии

```bash
python -m src.api.cli --list-versions
```

**Вывод:**
```
════════════════════════════════════════════════════════════════════════════════════════════════════
📋 ВСЕ ВЕРСИИ API
════════════════════════════════════════════════════════════════════════════════════════════════════
1. v20260114_123045            | 42 endpoints | 2026-01-14T12:30:45.123456
2. v20260114_100230            | 40 endpoints | 2026-01-14T10:02:30.987654
3. v20260113_150045            | 38 endpoints | 2026-01-13T15:00:45.654321
════════════════════════════════════════════════════════════════════════════════════════════════════
```

#### 3️⃣ Показать информацию о конкретной версии

```bash
python -m src.api.cli --show-version v20260114_123045
```

**Вывод:**
```
════════════════════════════════════════════════════════════════════════════════════════════════════
📋 ВЕРСИЯ: v20260114_123045
════════════════════════════════════════════════════════════════════════════════════════════════════
Timestamp: 2026-01-14T12:30:45.123456
Message: API analysis
Author: system
Endpoints: 42

📋 ENDPOINTS:
────────────────────────────────────────────────────────────────────────────────────────────────────
 1. GET    /api/v1/users                         → GetUsers
 2. POST   /api/v1/users                         → CreateUser
 3. GET    /api/v1/users/{id}                    → GetUser
 4. PUT    /api/v1/users/{id}                    → UpdateUser
 5. DELETE /api/v1/users/{id}                    → DeleteUser
...
════════════════════════════════════════════════════════════════════════════════════════════════════
```

#### 4️⃣ Обновить HTML на конкретную версию

```bash
python -m src.api.cli --version v20260114_123045 --output-dir ./docs
```

Создаст:
- `docs/api-docs.html` - интерактивная HTML документация
- `docs/swagger.json` - OpenAPI спецификация
- `docs/metadata.json` - метаданные версии

#### 5️⃣ Сравнить две версии

```bash
python -m src.api.cli --compare-versions v20260114_123045 v20260114_100230
```

**Вывод:**
```
════════════════════════════════════════════════════════════════════════════════════════════════════
📊 СРАВНЕНИЕ ВЕРСИЙ
════════════════════════════════════════════════════════════════════════════════════════════════════
Версия 1: v20260114_123045
Версия 2: v20260114_100230

➕ Добавлено: 2 endpoints
➖ Удалено: 0 endpoints
✏️ Изменено: 1 endpoints

➕ ДОБАВЛЕННЫЕ ENDPOINTS:
 + GET    /api/v1/users/{id}/details
 + POST   /api/v1/users/{id}/upload
════════════════════════════════════════════════════════════════════════════════════════════════════
```

---

## 💻 Использование в коде (программный API)

### Пример 1: Анализ Go кода

```python
from src.core.analyzer import GoAnalyzer

# Инициализация анализатора
analyzer = GoAnalyzer()

# Анализ локальной директории
endpoints, total_files, total_lines, checksum = analyzer.analyze_directory('./my-api')

# Вывод результатов
print(f"Найдено {len(endpoints)} endpoints")
for ep in endpoints:
    print(f"  {ep.method} {ep.path} → {ep.handler_name}")
```

**Вывод:**
```
Найдено 12 endpoints
  GET /api/v1/users → GetUsers
  POST /api/v1/users → CreateUser
  GET /api/v1/users/{id} → GetUser
  ...
```

### Пример 2: Работа с GitHub

```python
from src.fetchers.github_fetcher import GitHubFetcher
from src.core.analyzer import GoAnalyzer

# Получение файлов из GitHub
fetcher = GitHubFetcher(github_token="ghp_xxxxx")
go_files = fetcher.fetch_repository("golang/go", branch="master")

print(f"Загружено {len(go_files)} файлов")

# Анализ полученных файлов
analyzer = GoAnalyzer()
endpoints, _, _, _ = analyzer.analyze(go_files)

print(f"Найдено {len(endpoints)} endpoints")
```

### Пример 3: Генерация Swagger спецификации

```python
from src.core.analyzer import GoAnalyzer
from src.generators.swagger_generator import SwaggerGenerator

# Анализ кода
analyzer = GoAnalyzer()
endpoints, _, _, _ = analyzer.analyze_directory('./api')

# Генерация Swagger
swagger_gen = SwaggerGenerator(endpoints)
swagger_spec = swagger_gen.generate(
    title="My API",
    version="1.0.0",
    description="REST API документация"
)

# Сохранение в файл
swagger_gen.save_to_file('./swagger.json')

# Или получить JSON строку
import json
swagger_json = json.dumps(swagger_spec, indent=2)
```

### Пример 4: Версионирование

```python
from src.core.analyzer import GoAnalyzer
from src.core.storage import VersionStorage

# Анализ
analyzer = GoAnalyzer()
endpoints, files, lines, checksum = analyzer.analyze_directory('./api')

# Сохранение версии
storage = VersionStorage('./api-docs')
version_id = storage.save_version(
    endpoints=endpoints,
    message="Added user management endpoints",
    author="john_doe",
    metadata={
        "files": files,
        "lines": lines,
        "checksum": checksum
    }
)

print(f"Версия сохранена: {version_id}")

# Получение версии
version = storage.get_version(version_id)
print(f"Endpoints в версии: {len(version['endpoints'])}")

# Получение всех версий
all_versions = storage.get_all_versions()
print(f"Всего версий: {len(all_versions)}")
```

### Пример 5: Обнаружение изменений

```python
from src.core.change_detector import ChangeDetector, ChangeFormatter

# Предположим, у нас есть старые и новые endpoints
previous_endpoints = [...]  # endpoints из версии 1
current_endpoints = [...]   # endpoints из версии 2

# Обнаружение изменений
changes = ChangeDetector.detect_changes(
    previous_endpoints,
    current_endpoints,
    version="v1.1.0"
)

# Форматирование вывода
print(ChangeFormatter.format_changes_list(changes))

# Получение сводки
summary = ChangeDetector.generate_summary(changes)
print(f"Добавлено: {summary['added_count']}")
print(f"Удалено: {summary['deleted_count']}")
print(f"Изменено: {summary['modified_count']}")
```

### Пример 6: Парсинг swaggo аннотаций

```python
from src.core.swaggo_parser import SwaggoParser

parser = SwaggoParser()

go_code = '''
// @Summary Get user by ID
// @Description Retrieve a user by their ID
// @Tags users
// @Accept json
// @Produce json
// @Param id path integer true "User ID"
// @Param include_details query boolean false "Include additional details"
// @Success 200 {object} User "User object"
// @Failure 404 "User not found"
// @Router /users/{id} [GET]
func GetUser(c *gin.Context) {
    // ...
}
'''

swaggo_info = parser.extract_from_code(go_code, handler_name="GetUser")

print(f"Summary: {swaggo_info.summary}")
print(f"Tags: {swaggo_info.tags}")
print(f"Parameters: {len(swaggo_info.params)}")
for param in swaggo_info.params:
    print(f"  - {param.name} ({param.location}): {param.type}")
```

---

## 📚 Примеры использования

### Пример Go API для анализа

```go
package main

import "github.com/gin-gonic/gin"

type User struct {
    ID    int    `json:"id"`
    Name  string `json:"name" binding:"required"`
    Email string `json:"email"`
}

// @Summary Get all users
// @Description Retrieve list of all users
// @Tags users
// @Accept json
// @Produce json
// @Param limit query integer false "Maximum results" default(10)
// @Param offset query integer false "Offset" default(0)
// @Success 200 {array} User "List of users"
// @Failure 500 "Server error"
// @Router /api/v1/users [GET]
func GetUsers(c *gin.Context) {
    users := []User{
        {ID: 1, Name: "Alice", Email: "alice@example.com"},
        {ID: 2, Name: "Bob", Email: "bob@example.com"},
    }
    c.JSON(200, users)
}

// @Summary Create new user
// @Description Create a new user
// @Tags users
// @Accept json
// @Produce json
// @Param user body User true "User data"
// @Success 201 {object} User "Created user"
// @Failure 400 "Invalid input"
// @Failure 500 "Server error"
// @Router /api/v1/users [POST]
func CreateUser(c *gin.Context) {
    var user User
    if err := c.BindJSON(&user); err != nil {
        c.JSON(400, gin.H{"error": err.Error()})
        return
    }
    user.ID = 3
    c.JSON(201, user)
}

// @Summary Get user by ID
// @Tags users
// @Accept json
// @Produce json
// @Param id path integer true "User ID"
// @Success 200 {object} User "User object"
// @Failure 404 "User not found"
// @Router /api/v1/users/{id} [GET]
func GetUser(c *gin.Context) {
    id := c.Param("id")
    user := User{ID: 1, Name: "Alice", Email: "alice@example.com"}
    c.JSON(200, user)
}

func main() {
    router := gin.Default()
    
    router.GET("/api/v1/users", GetUsers)
    router.POST("/api/v1/users", CreateUser)
    router.GET("/api/v1/users/:id", GetUser)
    
    router.Run(":8080")
}
```

### Анализ этого API

```bash
python -m src.api.cli --analyze --directory ./my-api

# Результаты:
# ✅ Загружено 1 файлов
# ✅ Найдено 3 endpoints
# ✅ Версия сохранена: v20260114_194530
# ✅ HTML документация: ./api-docs/api-docs.html
# ✅ Swagger JSON: ./api-docs/swagger.json
```

---

## 📊 Модели данных

### Endpoint

```python
@dataclass
class Endpoint:
    path: str                              # "/api/v1/users"
    method: str                            # "GET", "POST", etc
    handler_name: str                      # "GetUsers"
    description: str = ""                  # Описание
    parameters: List[Parameter] = []       # Параметры
    responses: List[Response] = []         # Ответы
    tags: List[str] = []                   # Tags для группировки
    status: str = "active"                 # Статус (active/deprecated/deleted)
    
    # swaggo metadata
    swaggo_summary: str = ""
    swaggo_description: str = ""
    swaggo_metadata: Dict[str, Any] = {}
    has_swaggo_annotations: bool = False
```

### Parameter

```python
@dataclass
class Parameter:
    name: str                              # "user_id"
    type: str = "string"                   # "string", "integer", etc
    location: str = "query"                # "query", "path", "header", "body"
    required: bool = False
    description: str = ""
    example: Optional[str] = None
    enum: List[str] = []
    format: str = ""                       # "date", "date-time", etc
    default: Optional[str] = None
```

### Response

```python
@dataclass
class Response:
    status_code: int                       # 200, 404, 500, etc
    description: str = ""
    schema: Optional[Dict[str, Any]] = None
    example: Optional[Dict[str, Any]] = None
```

### Change

```python
@dataclass
class Change:
    change_type: str                       # "endpoint_added", "endpoint_deleted", etc
    endpoint_path: str
    endpoint_method: str
    version: str
    timestamp: str
    details: Dict[str, Any] = {}
```

---

## 🔍 Обнаруживаемые фреймворки

| Фреймворк | Пример | Статус |
|-----------|--------|--------|
| Gin | `router.GET("/path", handler)` | ✅ Полная поддержка |
| Echo | `e.GET("/path", handler)` | ✅ Полная поддержка |
| Chi | `r.Get("/path", handler)` | ✅ Полная поддержка |
| Gorilla Mux | `router.HandleFunc("/path", handler)` | ✅ Полная поддержка |
| Fiber | `app.Get("/path", handler)` | ✅ Полная поддержка |
| Стандартная lib | `http.HandleFunc("/path", handler)` | ✅ Полная поддержка |

---

## 📝 Swaggo аннотации

Поддерживаемые аннотации:

| Аннотация | Пример | Описание |
|-----------|--------|---------|
| `@Summary` | `@Summary Get all users` | Короткое описание |
| `@Description` | `@Description Retrieve list of users` | Полное описание |
| `@Tags` | `@Tags users,auth` | Теги для группировки |
| `@Accept` | `@Accept json` | Принимаемые типы контента |
| `@Produce` | `@Produce json` | Генерируемые типы контента |
| `@Param` | `@Param id path int true "User ID"` | Параметр |
| `@Success` | `@Success 200 {object} User` | Успешный ответ |
| `@Failure` | `@Failure 400 "Bad request"` | Ошибка |
| `@Router` | `@Router /users/{id} [GET]` | Маршрут |
| `@Deprecated` | `@Deprecated` | Отмечает deprecated endpoint |
| `@Security` | `@Security Bearer[]` | Требования безопасности |

---

## 📂 Структура хранилища

```
api-docs/
├── versions/
│   ├── v20260114_194530.json          # Версия в JSON
│   ├── v20260114_194530.yaml          # Версия в YAML
│   ├── v20260114_194530.changelog.md  # Описание изменений
│   └── ...
├── current.json                        # Текущее состояние API
├── changelog.json                      # История всех изменений
└── metadata.json                       # Метаданные проекта
```

### Пример версии (v20260114_194530.json)

```json
{
  "version": "v20260114_194530",
  "timestamp": "2026-01-14T19:45:30.123456",
  "endpoints_count": 12,
  "endpoints": [
    {
      "path": "/api/v1/users",
      "method": "GET",
      "handler_name": "GetUsers",
      "description": "Retrieve all users",
      "parameters": [...],
      "responses": [...],
      "tags": ["users"]
    }
    ...
  ],
  "message": "Added user management endpoints",
  "author": "john_doe",
  "metadata": {
    "files": 5,
    "lines": 1250,
    "checksum": "abc123..."
  }
}
```

---

## ⚙️ Конфигурация

### Переменные окружения

```bash
# GitHub Personal Access Token для приватных репозиториев и увеличения лимита запросов
export GITHUB_TOKEN=ghp_xxxxxxxxxxxxx

# Директория для хранения версий (по умолчанию: ./api-docs)
export API_DOCS_DIR=./api-docs

# Директория для вывода HTML (по умолчанию: ./api-docs)
export OUTPUT_DIR=./api-docs
```

### CLI опции

```bash
--data-dir PATH              # Директория хранилища версий
--output-dir PATH            # Директория для вывода
--project-name NAME          # Название проекта
--github-token TOKEN         # GitHub token
--branch BRANCH              # Git ветка (default: main)
--message MESSAGE            # Сообщение о версии
--author AUTHOR              # Автор анализа
```

---

## 🚀 Быстрый старт

### 1. Анализ GitHub репозитория

```bash
# Без токена (60 requests/hour)
python -m src.api.cli --analyze \
  --repo-url myname/myapi \
  --project-name "My API" \
  --message "Initial analysis"

# С токеном (5000 requests/hour)
python -m src.api.cli --analyze \
  --repo-url myname/myapi \
  --github-token ghp_xxxxx \
  --project-name "My API"
```

### 2. Анализ локальной директории

```bash
python -m src.api.cli --analyze \
  --directory ./my-go-project \
  --project-name "My API" \
  --message "v1.0.0 - Initial release"
```

### 3. Просмотр результатов

```bash
# Показать все версии
python -m src.api.cli --list-versions

# Показать детали версии
python -m src.api.cli --show-version v20260114_194530

# Открыть HTML документацию
open api-docs/api-docs.html
```

---

## 🐛 Troubleshooting

### GitHub Rate Limit

**Проблема:** "API rate limit exceeded"

**Решение:** Используйте GitHub Personal Access Token
```bash
python -m src.api.cli --analyze --repo-url owner/repo --github-token ghp_xxxxx
```

### Endpoints не найдены

**Проблема:** "No endpoints found"

**Проверьте:**
1. Используется ли поддерживаемый фреймворк?
2. Правильно ли записаны route определения?
3. Анализируется ли правильная директория?

### Swaggo аннотации не распознаны

**Проблема:** Summary и другие аннотации не попадают в документацию

**Проверьте:**
- Комментарии находятся ДО определения функции
- Используется формат `// @Summary` (с пробелом)
- Нет лишних пробелов в аннотациях

---

## 📄 Лицензия

MIT License

---

## 👨‍💻 Разработка

Система разработана для автоматизации процесса документирования REST API на Go. Используется regex-based парсинг для максимальной гибкости и поддержки различных фреймворков.

### Основные преимущества:

✅ **Не требует специального синтаксиса** - работает с любым Go кодом  
✅ **Опциональная поддержка swaggo** - можно использовать или нет  
✅ **Версионирование встроено** - отслеживание всех изменений  
✅ **GitHub интеграция** - анализ удаленных репозиториев  
✅ **OpenAPI 3.0 совместимость** - использование с любыми tools  
✅ **Программный API** - использование в своем коде  

---

## 📞 Поддержка

Для вопросов и предложений используйте Issues в репозитории.

**Happy Documenting! 🚀**
