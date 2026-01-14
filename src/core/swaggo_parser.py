"""
src/core/swaggo_parser.py - Парсинг swaggo аннотаций для Go API

Поддерживает парсинг:

- @Summary
- @Description
- @Tags
- @Accept
- @Produce
- @Param (включая default/enum/format/example)
- @Success/@Failure (включая schema type + имя структуры)
- @Router
- @Deprecated
- @Security
"""

import re
import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class SwaggoParam:
    """Параметр из swaggo аннотации"""
    name: str
    location: str  # path, query, header, body, formData
    type: str      # integer, string, number, boolean, object, array
    required: bool = False
    description: str = ""
    enum: List[str] = field(default_factory=list)
    default: Optional[Any] = None
    format: str = ""  # date, date-time, int64, float, double
    example: Optional[Any] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "location": self.location,
            "type": self.type,
            "required": self.required,
            "description": self.description,
            "enum": self.enum,
            "default": self.default,
            "format": self.format,
            "example": self.example,
        }


@dataclass
class SwaggoResponse:
    """Ответ из swaggo аннотации"""
    status_code: int
    description: str
    schema_type: str = "object"           # object, array, string, number, boolean
    schema_ref: Optional[str] = None      # Имя структуры (UserList) или raw-тип
    example: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status_code": self.status_code,
            "description": self.description,
            "schema_type": self.schema_type,
            "schema_ref": self.schema_ref,
            "example": self.example,
        }


@dataclass
class SwaggoInfo:
    """Полная информация о swaggo аннотациях для endpoint'a"""
    summary: str = ""
    description: str = ""
    tags: List[str] = field(default_factory=list)
    accept: List[str] = field(default_factory=lambda: ["json"])
    produce: List[str] = field(default_factory=lambda: ["json"])
    params: List[SwaggoParam] = field(default_factory=list)
    responses: List[SwaggoResponse] = field(default_factory=list)
    deprecated: bool = False
    security: Dict[str, List[str]] = field(default_factory=dict)
    router_path: Optional[str] = None
    router_method: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "summary": self.summary,
            "description": self.description,
            "tags": self.tags,
            "accept": self.accept,
            "produce": self.produce,
            "params": [p.to_dict() for p in self.params],
            "responses": [r.to_dict() for r in self.responses],
            "deprecated": self.deprecated,
            "security": self.security,
            "router_path": self.router_path,
            "router_method": self.router_method,
        }


class SwaggoParser:
    """Парсит swaggo аннотации из Go кода"""

    def __init__(self):
        # Паттерны сделаны построчными (MULTILINE).
        self.patterns = {
            "summary": r"^\s*//\s*@Summary\s+(.+?)\s*$",
            "description": r"^\s*//\s*@Description\s+(.+?)\s*$",
            "tags": r"^\s*//\s*@Tags\s+(.+?)\s*$",
            "accept": r"^\s*//\s*@Accept\s+(.+?)\s*$",
            "produce": r"^\s*//\s*@Produce\s+(.+?)\s*$",
            # @Param name location type required "desc" extra...
            "param": r'^\s*//\s*@Param\s+(\w+)\s+(\w+)\s+(\S+)\s+(true|false)\s+"([^"]*)"(?:\s+(.*))?\s*$',
            # @Success 200 {object} User "desc"
            # @Success 204 "desc"  (без схемы)
            "success": r'^\s*//\s*@Success\s+(\d+)(?:\s+\{(object|array|string|number|boolean)\}\s+(\S+))?\s+"([^"]*)"\s*$',
            "failure": r'^\s*//\s*@Failure\s+(\d+)(?:\s+\{(object|array|string|number|boolean)\}\s+(\S+))?\s+"([^"]*)"\s*$',
            "router": r"^\s*//\s*@Router\s+(\S+)\s+\[(\w+)\]\s*$",
            "deprecated": r"^\s*//\s*@Deprecated\b",
            "security": r"^\s*//\s*@Security\s+(\w+)(?:\s+\[(.+?)\])?\s*$",
        }
        logger.info("✅ SwaggoParser инициализирован")

    def extract_from_code(self, code: str, handler_name: str = "") -> SwaggoInfo:
        info = SwaggoInfo()

        func_comments = self._extract_function_comments(code, handler_name)
        if not func_comments:
            return info

        info.summary = self._extract_summary(func_comments)
        info.description = self._extract_description(func_comments)
        info.tags = self._extract_tags(func_comments)
        info.accept = self._extract_accept(func_comments)
        info.produce = self._extract_produce(func_comments)
        info.params = self._extract_params(func_comments)
        info.responses = self._extract_responses(func_comments)
        info.deprecated = self._is_deprecated(func_comments)
        info.security = self._extract_security(func_comments)
        info.router_path, info.router_method = self._extract_router(func_comments)

        return info

    def _extract_function_comments(self, code: str, handler_name: str) -> str:
        if not handler_name:
            return ""

        # func GetUsers(...)
        # func (s *Server) GetUsers(...)
        func_pattern = rf"func\s+(?:\(\w+\s+\*?\w+\)\s+)?{re.escape(handler_name)}\s*\("
        func_match = re.search(func_pattern, code)
        if not func_match:
            return ""

        func_start = func_match.start()
        code_before = code[:func_start]
        lines = code_before.split("\n")

        comments: List[str] = []
        for line in reversed(lines):
            stripped = line.strip()
            if stripped.startswith("//"):
                comments.insert(0, stripped)
            elif stripped == "":
                continue
            else:
                break

        return "\n".join(comments)

    def _extract_summary(self, comments: str) -> str:
        m = re.search(self.patterns["summary"], comments, re.MULTILINE)
        return m.group(1).strip() if m else ""

    def _extract_description(self, comments: str) -> str:
        matches = re.findall(self.patterns["description"], comments, re.MULTILINE)
        return " ".join(s.strip() for s in matches) if matches else ""

    def _extract_tags(self, comments: str) -> List[str]:
        matches = re.findall(self.patterns["tags"], comments, re.MULTILINE)
        tags: List[str] = []
        for m in matches:
            parts = [t.strip() for t in m.split(",") if t.strip()]
            tags.extend(parts)
        return tags

    def _extract_accept(self, comments: str) -> List[str]:
        m = re.search(self.patterns["accept"], comments, re.MULTILINE | re.IGNORECASE)
        if not m:
            return ["json"]
        return [a.strip() for a in m.group(1).split() if a.strip()]

    def _extract_produce(self, comments: str) -> List[str]:
        m = re.search(self.patterns["produce"], comments, re.MULTILINE | re.IGNORECASE)
        if not m:
            return ["json"]
        return [p.strip() for p in m.group(1).split() if p.strip()]

    def _extract_params(self, comments: str) -> List[SwaggoParam]:
        matches = re.findall(self.patterns["param"], comments, re.MULTILINE | re.IGNORECASE)
        params: List[SwaggoParam] = []

        for name, location, param_type, required, description, extra in matches:
            openapi_type = self._normalize_type(param_type)

            param = SwaggoParam(
                name=name,
                location=location.lower(),
                type=openapi_type,
                required=(required.lower() == "true"),
                description=description.strip(),
            )

            if extra:
                self._parse_param_extra(param, extra)

            params.append(param)

        return params

    def _extract_responses(self, comments: str) -> List[SwaggoResponse]:
        responses: List[SwaggoResponse] = []

        success_matches = re.findall(self.patterns["success"], comments, re.MULTILINE | re.IGNORECASE)
        for status_code, schema_type, schema_ref, description in success_matches:
            # ВАЖНО: не теряем имя типа (User / UserList / []Post / ErrorResponse ...)
            schema_ref = (schema_ref or "").strip() or None
            responses.append(
                SwaggoResponse(
                    status_code=int(status_code),
                    description=description.strip(),
                    schema_type=(schema_type or "").strip() or "object",
                    schema_ref=schema_ref,
                )
            )

        failure_matches = re.findall(self.patterns["failure"], comments, re.MULTILINE | re.IGNORECASE)
        for status_code, schema_type, schema_ref, description in failure_matches:
            schema_ref = (schema_ref or "").strip() or None
            responses.append(
                SwaggoResponse(
                    status_code=int(status_code),
                    description=description.strip(),
                    schema_type=(schema_type or "").strip() or "object",
                    schema_ref=schema_ref,
                )
            )

        return responses

    def _is_deprecated(self, comments: str) -> bool:
        return bool(re.search(self.patterns["deprecated"], comments, re.MULTILINE | re.IGNORECASE))

    def _extract_security(self, comments: str) -> Dict[str, List[str]]:
        matches = re.findall(self.patterns["security"], comments, re.MULTILINE | re.IGNORECASE)
        security: Dict[str, List[str]] = {}

        for scheme_name, scopes_str in matches:
            scopes: List[str] = []
            if scopes_str:
                scopes = [s.strip() for s in scopes_str.split(",") if s.strip()]
            security[scheme_name] = scopes

        return security

    def _extract_router(self, comments: str) -> Tuple[Optional[str], Optional[str]]:
        m = re.search(self.patterns["router"], comments, re.MULTILINE | re.IGNORECASE)
        if not m:
            return None, None
        return m.group(1), m.group(2).upper()

    def _normalize_type(self, go_type: str) -> str:
        gt = (go_type or "").strip()

        if gt.startswith("[]"):
            return "array"
        if gt.startswith("map["):
            return "object"

        type_map = {
            "int": "integer",
            "int64": "integer",
            "int32": "integer",
            "uint": "integer",
            "uint64": "integer",
            "float": "number",
            "float32": "number",
            "float64": "number",
            "bool": "boolean",
            "boolean": "boolean",
            "string": "string",
            "object": "object",
            "array": "array",
            "date": "string",
            "datetime": "string",
        }

        return type_map.get(gt.lower(), gt.lower())

    def _coerce_value(self, raw: str, openapi_type: str) -> Any:
        s = raw.strip().strip('"').strip("'")
        t = (openapi_type or "").lower()

        if t == "integer":
            try:
                return int(float(s))
            except ValueError:
                return s

        if t == "number":
            try:
                return float(s)
            except ValueError:
                return s

        if t == "boolean":
            if s.lower() in ("true", "1", "yes", "y"):
                return True
            if s.lower() in ("false", "0", "no", "n"):
                return False
            return s

        return s

    def _parse_param_extra(self, param: SwaggoParam, extra: str):
        # default(...)
        default_match = re.search(r"default\s*\(\s*([^)]+?)\s*\)", extra, re.IGNORECASE)
        if default_match:
            param.default = self._coerce_value(default_match.group(1), param.type)

        # enum(a,b,c)
        enum_match = re.search(r"enum\s*\(\s*([^)]+?)\s*\)", extra, re.IGNORECASE)
        if enum_match:
            raw_items = [x.strip() for x in enum_match.group(1).split(",")]
            param.enum = [x.strip('"').strip("'") for x in raw_items if x]

        # format(date)
        format_match = re.search(r"format\s*\(\s*([^)]+?)\s*\)", extra, re.IGNORECASE)
        if format_match:
            param.format = format_match.group(1).strip()

        # example(...)
        example_match = re.search(r"example\s*\(\s*([^)]+?)\s*\)", extra, re.IGNORECASE)
        if example_match:
            param.example = self._coerce_value(example_match.group(1), param.type)


def enrich_endpoint_with_swaggo(endpoint_dict: Dict[str, Any], go_code: str) -> Dict[str, Any]:
    """
    Обогатить информацию об endpoint'е swaggo аннотациями (для analyzer, который работает со словарями).
    """
    parser = SwaggoParser()
    handler_name = endpoint_dict.get("handler_name", "")
    swaggo_info = parser.extract_from_code(go_code, handler_name)

    if swaggo_info.summary:
        endpoint_dict["description"] = swaggo_info.summary
    elif swaggo_info.description:
        endpoint_dict["description"] = swaggo_info.description

    if swaggo_info.tags:
        endpoint_dict["tags"] = swaggo_info.tags

    if swaggo_info.params:
        endpoint_dict["parameters"] = [
            {
                "name": p.name,
                "type": p.type,
                "location": p.location,
                "required": p.required,
                "description": p.description,
                "example": p.example,
                "default": p.default,
                "format": p.format,
                "enum": p.enum if p.enum else None,
            }
            for p in swaggo_info.params
        ]

    if swaggo_info.responses:
        endpoint_dict["responses"] = [
            {
                "status_code": r.status_code,
                "description": r.description,
                "schema_type": r.schema_type,
                "schema_ref": r.schema_ref,
            }
            for r in swaggo_info.responses
        ]

    endpoint_dict["swaggo_metadata"] = {
        "accept": swaggo_info.accept,
        "produce": swaggo_info.produce,
        "deprecated": swaggo_info.deprecated,
        "security": swaggo_info.security,
        "extracted": bool(
            swaggo_info.summary
            or swaggo_info.description
            or swaggo_info.tags
            or swaggo_info.params
            or swaggo_info.responses
        ),
    }

    if swaggo_info.router_path:
        endpoint_dict["swaggo_path"] = swaggo_info.router_path
    if swaggo_info.router_method:
        endpoint_dict["swaggo_method"] = swaggo_info.router_method

    return endpoint_dict
