"""
src/core/struct_parser.py - Парсинг Go структур для моделей API

Извлекает определения Go struct'ов для использования как requestBody/response схемы

Поддерживает:
- Простые struct определения
- Nested struct'ы
- JSON tags для документации
- Типизация полей (int, string, bool, slice, etc)
- Коммент-документацию полей

Пример:
type User struct {
    ID        int    `json:"id"`                    // User ID
    Name      string `json:"name" binding:"required"` // User full name
    Email     string `json:"email"`                 // Email address
    CreatedAt time.Time `json:"created_at"`         // Creation timestamp
}

Преобразуется в OpenAPI schema:
{
  "type": "object",
  "properties": {
    "id": {"type": "integer", "description": "User ID"},
    "name": {"type": "string", "description": "User full name"},
    "email": {"type": "string", "description": "Email address"},
    "created_at": {"type": "string", "format": "date-time"}
  },
  "required": ["name", "email"]
}
"""

import re
import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class StructField:
    """Поле Go структуры"""
    name: str
    go_type: str
    json_name: str
    required: bool = False
    description: str = ""
    enum: List[str] = None
    format: str = ""  # date, date-time, email, etc

    def to_openapi_property(self) -> Tuple[str, Dict[str, Any]]:
        """
        Преобразовать в OpenAPI property

        Returns:
            Tuple of (json_field_name, property_schema)
        """
        json_name = self.json_name or self.name.lower()

        property_def = {
            "type": self._normalize_go_type(self.go_type),
        }

        if self.description:
            property_def["description"] = self.description

        if self.format:
            property_def["format"] = self.format

        if self.enum:
            property_def["enum"] = self.enum

        return json_name, property_def

    @staticmethod
    def _normalize_go_type(go_type: str) -> str:
        """Преобразовать Go тип в OpenAPI тип"""
        type_map = {
            'int': 'integer',
            'int8': 'integer',
            'int16': 'integer',
            'int32': 'integer',
            'int64': 'integer',
            'uint': 'integer',
            'uint8': 'integer',
            'uint16': 'integer',
            'uint32': 'integer',
            'uint64': 'integer',
            'float32': 'number',
            'float64': 'number',
            'bool': 'boolean',
            'string': 'string',
            'time.Time': 'string',  # datetime
            'bytes': 'string',
            'rune': 'string',
        }

        # Базовый тип
        base_type = go_type.strip('[]{}*&')

        if base_type in type_map:
            openapi_type = type_map[base_type]
        else:
            openapi_type = 'object'  # Для custom типов

        # Если slice - array
        if go_type.startswith('[]'):
            return 'array'

        # Если pointer - игнорируем
        if go_type.startswith('*'):
            return openapi_type

        return openapi_type


class StructParser:
    """Парсит Go struct определения"""

    def __init__(self):
        """Инициализация с regex паттернами"""
        # Паттерн для struct определения
        self.struct_pattern = r'type\s+(\w+)\s+struct\s*\{([^}]+)\}'

        # Паттерн для поля внутри struct'а
        self.field_pattern = r'(\w+)\s+([^`\n]+?)(?:`([^`]*)`)?(?://\s*(.+?))?(?:\n|$)'

        logger.info("✅ StructParser инициализирован")

    def extract_structs(self, code: str) -> Dict[str, "StructDefinition"]:
        """
        Извлечь все struct определения из кода

        Args:
            code: Go исходный код

        Returns:
            Словарь {struct_name -> StructDefinition}
        """
        structs = {}

        # Найти все struct определения
        for match in re.finditer(self.struct_pattern, code, re.DOTALL):
            struct_name = match.group(1)
            struct_body = match.group(2)

            logger.debug(f"Найден struct: {struct_name}")

            # Парсить поля
            fields = self._parse_struct_fields(struct_body)

            struct_def = StructDefinition(
                name=struct_name,
                fields=fields
            )

            structs[struct_name] = struct_def

        return structs

    def extract_struct(self, code: str, struct_name: str) -> Optional["StructDefinition"]:
        """
        Извлечь конкретный struct

        Args:
            code: Go исходный код
            struct_name: Имя struct'а

        Returns:
            StructDefinition или None
        """
        pattern = rf'type\s+{struct_name}\s+struct\s*\{{([^}}]+)\}}'

        match = re.search(pattern, code, re.DOTALL)
        if not match:
            return None

        struct_body = match.group(1)
        fields = self._parse_struct_fields(struct_body)

        return StructDefinition(
            name=struct_name,
            fields=fields
        )

    def _parse_struct_fields(self, struct_body: str) -> List[StructField]:
        """Парсить поля struct'а"""
        fields = []

        # Разбить на строки
        lines = struct_body.split('\n')

        for line in lines:
            line = line.strip()
            if not line or line.startswith('//'):
                continue

            # Парсить поле
            field = self._parse_field_line(line)
            if field:
                fields.append(field)

        return fields

    def _parse_field_line(self, line: str) -> Optional[StructField]:
        """
        Парсить одну строку поля

        Форматы:
        Name string `json:"name"`
        ID int `json:"id" binding:"required"` // Description
        """
        # Разделить на основную часть и комментарий
        if '//' in line:
            main_part, comment = line.split('//', 1)
            description = comment.strip()
        else:
            main_part = line
            description = ""

        # Парсить основную часть
        parts = main_part.split()

        if len(parts) < 2:
            return None

        field_name = parts[0]
        field_type = parts[1]

        # Парсить tags
        json_name = field_name.lower()
        required = False

        if len(parts) > 2:
            tags_str = ' '.join(parts[2:])

            # Извлечь json tag
            json_match = re.search(r'json:"([^"]+)"', tags_str)
            if json_match:
                json_name = json_match.group(1)

            # Проверить binding:"required"
            if 'binding:"required"' in tags_str or 'validate:"required"' in tags_str:
                required = True

        return StructField(
            name=field_name,
            go_type=field_type,
            json_name=json_name,
            required=required,
            description=description
        )

    def struct_to_openapi_schema(self, struct_def: "StructDefinition") -> Dict[str, Any]:
        """
        Преобразовать struct definition в OpenAPI schema

        Args:
            struct_def: StructDefinition

        Returns:
            OpenAPI schema dictionary
        """
        properties = {}
        required_fields = []

        for field in struct_def.fields:
            json_name, property_schema = field.to_openapi_property()
            properties[json_name] = property_schema

            if field.required:
                required_fields.append(json_name)

        schema = {
            "type": "object",
            "properties": properties,
        }

        if required_fields:
            schema["required"] = required_fields

        return schema


@dataclass
class StructDefinition:
    """Определение Go struct'а"""
    name: str
    fields: List[StructField]

    def to_openapi_schema(self) -> Dict[str, Any]:
        """Преобразовать в OpenAPI schema"""
        properties = {}
        required_fields = []

        for field in self.fields:
            json_name, property_schema = field.to_openapi_property()
            properties[json_name] = property_schema

            if field.required:
                required_fields.append(json_name)

        schema = {
            "type": "object",
            "title": self.name,
            "properties": properties,
        }

        if required_fields:
            schema["required"] = required_fields

        return schema

    def to_dict(self) -> Dict[str, Any]:
        """Преобразовать в dict"""
        return {
            'name': self.name,
            'fields': [
                {
                    'name': f.name,
                    'type': f.go_type,
                    'json_name': f.json_name,
                    'required': f.required,
                    'description': f.description,
                }
                for f in self.fields
            ]
        }


# ════════════════════════════════════════════════════════════════════════════════════
# ИНТЕГРАЦИЯ С ANALYZER
# ════════════════════════════════════════════════════════════════════════════════════

class StructCache:
    """Кэш найденных struct'ов для переиспользования"""

    def __init__(self):
        self.structs: Dict[str, StructDefinition] = {}
        self.parser = StructParser()

    def extract_from_files(self, go_files: Dict[str, str]):
        """
        Извлечь все struct'ы из набора файлов

        Args:
            go_files: Dict[file_path -> content]
        """
        for file_path, code in go_files.items():
            structs = self.parser.extract_structs(code)
            self.structs.update(structs)

        logger.info(f"✅ Найдено {len(self.structs)} struct'ов в коде")

    def get_schema_for_struct(self, struct_name: str) -> Optional[Dict[str, Any]]:
        """
        Получить OpenAPI schema для struct'а

        Args:
            struct_name: Имя struct'а

        Returns:
            OpenAPI schema или None
        """
        struct_def = self.structs.get(struct_name)
        if not struct_def:
            return None

        return struct_def.to_openapi_schema()

    def get_struct(self, struct_name: str) -> Optional[StructDefinition]:
        """Получить определение struct'а"""
        return self.structs.get(struct_name)

    def all_structs(self) -> Dict[str, StructDefinition]:
        """Получить все найденные struct'ы"""
        return self.structs.copy()


# ════════════════════════════════════════════════════════════════════════════════════
# УТИЛИТЫ
# ════════════════════════════════════════════════════════════════════════════════════

def get_schema_from_type_name(type_name: str, structs: Dict[str, StructDefinition]) -> Optional[Dict[str, Any]]:
    """
    Получить OpenAPI schema по названию типа

    Args:
        type_name: Имя типа (например, "User", "*User", "[]User")
        structs: Словарь найденных struct'ов

    Returns:
        OpenAPI schema или None
    """
    # Удалить * и []
    clean_type = type_name.strip('[]{}*&')

    struct_def = structs.get(clean_type)
    if not struct_def:
        return None

    schema = struct_def.to_openapi_schema()

    # Если был slice - обернуть в array
    if type_name.startswith('[]'):
        schema = {
            "type": "array",
            "items": schema
        }

    return schema
