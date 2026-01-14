"""
src/core/advanced_regex_patterns.py - Расширенные regex паттерны для большего числа фреймворков и случаев

Поддерживает дополнительно:
- Fiber (новый фреймворк)
- http.HandleFunc с различными вариантами
- Router.All() для мульти-метод маршрутов
- Regexp маршруты
- Middleware chains
- Optional path segments
- Named groups в путях

Дополняет существующие паттерны в GoAnalyzer
"""

import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)


class AdvancedPatterns:
    """Расширенные regex паттерны для дополнительных фреймворков и случаев"""

    @staticmethod
    def get_additional_route_patterns() -> List[Dict[str, Any]]:
        """
        Получить список дополнительных route паттернов

        Эти паттерны дополняют базовые в GoAnalyzer
        """
        return [
            # ════════════════════════════════════════════════════════════════════
            # FIBER: app.Get/Post/...(path, ...handlers)
            # https://docs.gofiber.io/
            # ════════════════════════════════════════════════════════════════════
            {
                "name": "fiber_all",
                "pattern": r'(app|router)\.(Get|Post|Put|Delete|Patch|Head|Options|All)\s*\(\s*"([^"]+)"',
                "method_group": 2,
                "path_group": 3,
                "handler_group": None,
                "var_group": 1,
                "framework": "fiber",
                "priority": 10,  # Высокий приоритет
            },

            # ════════════════════════════════════════════════════════════════════
            # HTTP.HANDLEFUNC со стандартной библиотекой
            # ════════════════════════════════════════════════════════════════════
            {
                "name": "http_mux_standalone",
                "pattern": r'(?:http\.)?Mux.*?\.HandleFunc\s*\(\s*"([^"]+)"',
                "method_group": None,
                "path_group": 1,
                "handler_group": None,
                "var_group": None,
                "framework": "http",
                "priority": 8,
            },

            # ════════════════════════════════════════════════════════════════════
            # REVEL FRAMEWORK: c.Result, router definitions
            # ════════════════════════════════════════════════════════════════════
            {
                "name": "revel_route",
                "pattern": r'(GET|POST|PUT|DELETE|PATCH)\s+(\S+)\s+(\w+)\.(\w+)',
                "method_group": 1,
                "path_group": 2,
                "handler_group": 3,  # Controller
                "var_group": None,
                "framework": "revel",
                "priority": 7,
            },

            # ════════════════════════════════════════════════════════════════════
            # MARTINI: m.Get/Post/...(path, handlers...)
            # ════════════════════════════════════════════════════════════════════
            {
                "name": "martini_all",
                "pattern": r'(\w+)\.(Get|Post|Put|Delete|Patch|Head|Options)\s*\(\s*"([^"]+)"',
                "method_group": 2,
                "path_group": 3,
                "handler_group": None,
                "var_group": 1,
                "framework": "martini",
                "priority": 7,
            },

            # ════════════════════════════════════════════════════════════════════
            # BEEGO: beego.Router(path, controller, method)
            # ════════════════════════════════════════════════════════════════════
            {
                "name": "beego_router",
                "pattern": r'beego\.Router\s*\(\s*"([^"]+)"\s*,\s*(?:&)?(\w+)\{\}',
                "method_group": None,  # Определено в комментарии
                "path_group": 1,
                "handler_group": 2,
                "var_group": None,
                "framework": "beego",
                "priority": 6,
            },

            # ════════════════════════════════════════════════════════════════════
            # ROUTER.ALL() - мульти-метод маршрут
            # ════════════════════════════════════════════════════════════════════
            {
                "name": "gin_echo_all_method",
                "pattern": r'(\w+)\.All\s*\(\s*"([^"]+)"',
                "method_group": None,  # Особое значение - ВСЕ методы
                "path_group": 2,
                "handler_group": None,
                "var_group": 1,
                "framework": "gin",
                "priority": 9,
                "special": "all_methods",  # Специальная обработка
            },

            # ════════════════════════════════════════════════════════════════════
            # REGEXP МАРШРУТЫ: r := regexp.MustCompile(pattern)
            # (более сложные - требует дополнительного парсинга)
            # ════════════════════════════════════════════════════════════════════
            {
                "name": "regexp_route_pattern",
                "pattern": r'(\w+)\s*:=\s*regexp\.MustCompile\s*\(\s*`([^`]+)`',
                "method_group": None,
                "path_group": 2,
                "handler_group": None,
                "var_group": 1,
                "framework": "http",
                "priority": 5,
                "special": "regexp_pattern",
            },

            # ════════════════════════════════════════════════════════════════════
            # MIDDLEWARE CHAINS - часто используются
            # r.Use(middleware) -> r.Get(path, handler)
            # ════════════════════════════════════════════════════════════════════
            {
                "name": "middleware_chain",
                "pattern": r'(\w+)\.Use\s*\(\s*(\w+(?:,\s*\w+)*)\s*\)',
                "method_group": None,
                "path_group": None,
                "handler_group": None,
                "var_group": 1,
                "framework": "middleware",
                "priority": 5,
                "special": "middleware",
            },

            # ════════════════════════════════════════════════════════════════════
            # NAMED PARAMETER PATTERNS
            # /users/:id, /posts/{slug}, /files/*filepath
            # ════════════════════════════════════════════════════════════════════
            # (обработано в post-processing)

            # ════════════════════════════════════════════════════════════════════
            # OPTIONAL PATH SEGMENTS
            # /api/v1?/users, /files(/:format)?
            # ════════════════════════════════════════════════════════════════════
            # (обработано в normalization)
        ]

    @staticmethod
    def get_path_normalization_rules() -> List[Dict[str, Any]]:
        """
        Получить правила нормализации путей

        Преобразует различные форматы параметров в единый формат OpenAPI
        """
        return [
            # Gin-style: /users/:id -> /users/{id}
            {
                "pattern": r':(\w+)',
                "replacement": r'{\1}',
                "description": "Gin/Echo style parameters"
            },

            # Gorilla-style: /users/{id} -> остаётся как есть (уже правильно)
            {
                "pattern": r'\{(\w+)\}',
                "replacement": r'{\1}',
                "description": "Gorilla Mux style (keep as is)"
            },

            # Wildcard: /files/* -> /files/{filepath}
            {
                "pattern": r'/\*(\w+)?$',
                "replacement": r'/{filepath}',
                "description": "Wildcard catch-all"
            },

            # Optional segments: /api(/:version)?/users -> /api/{version}/users
            {
                "pattern": r'\(\/:(\w+)\)\?',
                "replacement": r'/{1}',
                "description": "Optional segments"
            },

            # Question mark optional: /posts? -> /posts
            {
                "pattern": r'/(\w+)\?',
                "replacement": r'/\1',
                "description": "Optional path component"
            },
        ]

    @staticmethod
    def get_method_expansion_rules() -> Dict[str, List[str]]:
        """
        Правила расширения методов для особых случаев

        Например, Router.All() означает все HTTP методы
        """
        return {
            "all_methods": ["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"],
            "modify_methods": ["GET", "POST", "PUT", "PATCH"],  # Для .Modify()
            "safe_methods": ["GET", "HEAD", "OPTIONS"],  # Для .Safe()
        }


class PathNormalizer:
    """Нормализует пути из разных фреймворков к единому формату OpenAPI"""

    @staticmethod
    def normalize(path: str, framework: str = "") -> str:
        """
        Нормализовать путь к OpenAPI формату

        Входные форматы:
        - :id (Gin/Echo)
        - {id} (Gorilla)
        - $id (некоторые фреймворки)
        - *rest (wildcard)

        Выходной формат:
        - {id} (OpenAPI)

        Args:
            path: Путь для нормализации
            framework: Фреймворк (для специальных правил)

        Returns:
            Нормализованный путь
        """
        if not path:
            return ""

        # Gin/Echo style :param -> {param}
        path = re.sub(r':(\w+)', r'{\1}', path)

        # Dollar sign $param -> {param}
        path = re.sub(r'\$(\w+)', r'{\1}', path)

        # Wildcard catch-all
        path = re.sub(r'/\*(\w+)?$', r'/{filepath}', path)

        # Optional segments
        path = re.sub(r'\(([^)]*)\)\?', r'\1', path)

        # Double slashes
        path = re.sub(r'/+', '/', path)

        # Ensure leading slash
        if not path.startswith('/'):
            path = '/' + path

        return path

    @staticmethod
    def extract_parameters(path: str) -> List[Dict[str, str]]:
        """
        Извлечь параметры из пути

        /users/{id}/posts/{post_id} -> [{'name': 'id', 'type': 'path'}, ...]

        Args:
            path: Нормализованный путь

        Returns:
            Список параметров
        """
        params = []
        pattern = r'\{(\w+)\}'

        for match in re.finditer(pattern, path):
            param_name = match.group(1)
            params.append({
                'name': param_name,
                'type': 'path',
                'location': 'path',
                'required': True,
                'description': f'Path parameter: {param_name}'
            })

        return params

    @staticmethod
    def combine_group_paths(group_path: str, route_path: str) -> str:
        """
        Объединить префикс группы с путём маршрута

        group_path: "/api"
        route_path: "/users"
        result: "/api/users"

        Args:
            group_path: Префикс группы
            route_path: Путь маршрута

        Returns:
            Объединённый путь
        """
        # Удалить trailing slash из group_path
        group_path = group_path.rstrip('/')

        # Добавить leading slash к route_path если его нет
        if not route_path.startswith('/'):
            route_path = '/' + route_path

        combined = group_path + route_path

        # Нормализовать
        combined = PathNormalizer.normalize(combined)

        return combined


# Импорт regex для использования в функциях
import re


class FrameworkDetector:
    """Автоматическое определение фреймворка по коду"""

    @staticmethod
    def detect_framework(code: str) -> str:
        """
        Определить какой фреймворк используется в коде

        Args:
            code: Go исходный код

        Returns:
            Имя фреймворка или "unknown"
        """
        # Проверить импорты
        if 'github.com/gin-gonic/gin' in code:
            return 'gin'
        elif 'github.com/labstack/echo' in code:
            return 'echo'
        elif 'github.com/go-chi/chi' in code:
            return 'chi'
        elif 'github.com/gorilla/mux' in code:
            return 'gorilla'
        elif 'github.com/valyala/fasthttp' in code or 'github.com/gofiber/fiber' in code:
            return 'fiber'
        elif 'github.com/revel/revel' in code:
            return 'revel'
        elif 'github.com/go-martini/martini' in code:
            return 'martini'
        elif 'github.com/beego/beego' in code:
            return 'beego'
        elif 'net/http' in code and 'mux' in code.lower():
            return 'http'

        # Проверить по коду (если импорты не найдены)
        if re.search(r'&gin\.Engine', code) or re.search(r'router\.GET|router\.POST', code):
            return 'gin'
        elif 'echo.New()' in code or 'echo.Echo' in code:
            return 'echo'
        elif re.search(r'chi\.NewRouter|r\.Get\(|r\.Post\(', code):
            return 'chi'
        elif 'mux.NewRouter' in code:
            return 'gorilla'
        elif 'fiber.New()' in code or 'app.Get(' in code:
            return 'fiber'

        return 'unknown'


# ════════════════════════════════════════════════════════════════════════════════════
# УТИЛИТЫ
# ════════════════════════════════════════════════════════════════════════════════════

def get_all_patterns() -> List[Dict[str, Any]]:
    """Получить все доступные паттерны (базовые + расширенные)"""
    # Это должно вызываться из analyzer.py и объединять базовые с расширенными
    return AdvancedPatterns.get_additional_route_patterns()


def normalize_path(path: str, framework: str = "") -> str:
    """Вспомогательная функция для нормализации пути"""
    return PathNormalizer.normalize(path, framework)


def extract_path_parameters(path: str) -> List[Dict[str, str]]:
    """Вспомогательная функция для извлечения параметров пути"""
    return PathNormalizer.extract_parameters(path)
