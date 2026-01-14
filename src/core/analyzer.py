"""
src/core/analyzer.py - INLINE HANDLERS + SWAGGO + EXAMPLES (GIN/ECHO/FIBER) + BEST-EFFORT STRUCT EXAMPLES

Поддерживает:
- Gin/Echo/Chi/Mux роуты (включая inline handlers)
- swaggo (@Summary/@Param/@Success/@Failure)
- response.schema из swaggo + StructCache ($ref / array)
- response.example из:
  - Gin: c.JSON / c.IndentedJSON / c.AsciiJSON / c.PureJSON
  - Echo: c.JSON / c.JSONPretty
  - Fiber: c.Status(code).JSON(payload) и c.JSON(payload)

BEST-EFFORT:
- Если payload = переменная/структура (например user/resp/result), то:
  1) пробуем вывести тип переменной из тела функции и сгенерировать пример по StructCache
  2) если не получилось — пробуем взять schema у endpoint.responses[status] и сгенерировать пример по schema
"""

import os
import re
import logging
import hashlib
from typing import Any, List, Tuple, Dict, Optional

from .models import Endpoint, Parameter, Response, EndpointStatus

logger = logging.getLogger(__name__)


class GoAnalyzer:
    """Анализирует Go‑код для извлечения REST API endpoints (regex‑based)"""

    def __init__(self):
        # ─────────────────────────────────────────────────────────────
        # Route patterns
        # ─────────────────────────────────────────────────────────────
        self.route_patterns = [
            # Gin/Echo: router.GET("/users", GetUsers) | router.GET("/users", func(...) { ... })
            {
                "name": "gin_echo_all",
                "pattern": r'(\w+)\.(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS)\s*\(\s*"([^"]+)"\s*,\s*(?:([\w\.]+)|func\s*\()',
                "method_group": 2,
                "path_group": 3,
                "handler_group": 4,
                "var_group": 1,
                "framework": "gin",
            },
            # Chi
            {
                "name": "chi_all",
                "pattern": r'(\w+)\.(Get|Post|Put|Delete|Patch|Head|Options)\s*\(\s*"([^"]+)"\s*,\s*(?:([\w\.]+)|func\s*\()',
                "method_group": 2,
                "path_group": 3,
                "handler_group": 4,
                "var_group": 1,
                "framework": "chi",
            },
            # Mux
            {
                "name": "mux_handlefunc",
                "pattern": r'(\w+)\.HandleFunc\s*\(\s*"([^"]+)"\s*,\s*(?:([\w\.]+)|func\s*\()',
                "method_group": None,
                "path_group": 2,
                "handler_group": 3,
                "var_group": 1,
                "framework": "mux",
            },
        ]

        # ─────────────────────────────────────────────────────────────
        # Group patterns
        # ─────────────────────────────────────────────────────────────
        self.group_patterns = [
            {
                "name": "gin_echo_group",
                "pattern": r'(\w+)\s*:=\s*(\w+)\.(Group)\s*\(\s*"([^"]+)"\s*\)',
                "var_group": 1,
                "path_group": 4,
            },
            {
                "name": "chi_group",
                "pattern": r'(\w+)\s*:=\s*(\w+)\.(Route)\s*\(\s*"([^"]+)"\s*\)',
                "var_group": 1,
                "path_group": 4,
            },
            {
                "name": "mux_subrouter",
                "pattern": r'(\w+)\s*:=\s*(\w+)\.(PathPrefix)\s*\(\s*"([^"]+)"\s*\)\.Subrouter\(\)',
                "var_group": 1,
                "path_group": 4,
            },
        ]

        self.groups: Dict[str, str] = {}

        # swaggo parser
        try:
            from .swaggo_parser import SwaggoParser  # pylint: disable=import-outside-toplevel
            self.swaggo_parser = SwaggoParser()
            logger.info("✅ SwaggoParser инициализирован")
        except Exception as e:
            logger.warning(f"⚠️ SwaggoParser не инициализирован: {e}")
            self.swaggo_parser = None

        # struct cache
        try:
            from .struct_parser import StructCache  # pylint: disable=import-outside-toplevel
            self.struct_cache = StructCache()
            logger.info("✅ StructCache инициализирован")
        except Exception as e:
            logger.warning(f"⚠️ StructCache не инициализирован: {e}")
            self.struct_cache = None

        # advanced patterns (optional)
        try:
            from .advanced_regex_patterns import AdvancedPatterns, PathNormalizer, FrameworkDetector  # pylint: disable=import-outside-toplevel
            self.advanced_patterns = AdvancedPatterns()
            self.path_normalizer = PathNormalizer()
            self.framework_detector = FrameworkDetector()

            additional_patterns = AdvancedPatterns.get_additional_route_patterns()
            self.route_patterns.extend(additional_patterns)
            self.route_patterns.sort(key=lambda p: p.get("priority", 0), reverse=True)

            logger.info(f"✅ Добавлено {len(additional_patterns)} расширенных regex паттернов")
        except Exception as e:
            logger.warning(f"⚠️ Advanced patterns не загружены: {e}")
            self.advanced_patterns = None
            self.path_normalizer = None
            self.framework_detector = None

        logger.info("✅ GoAnalyzer инициализирован (regex‑based)")

    # ─────────────────────────────────────────────────────────────
    # Analyze
    # ─────────────────────────────────────────────────────────────
    def analyze(
        self,
        go_files: Dict[str, str],
        exclude_files: Optional[List[str]] = None
    ) -> Tuple[List[Endpoint], int, int, str]:
        if exclude_files is None:
            exclude_files = ["*_test.go", "*_mock.go"]

        all_endpoints: List[Endpoint] = []
        total_files = 0
        total_lines = 0
        code_hash = hashlib.sha256()

        # Pass 0: structs
        if self.struct_cache:
            try:
                self.struct_cache.extract_from_files(go_files)
                logger.info(f"✅ Найдено {len(self.struct_cache.all_structs())} Go структур")
            except Exception as e:
                logger.warning(f"⚠️ Ошибка при извлечении структур: {e}")

        # Pass 1: groups
        for _, code in go_files.items():
            self._extract_groups(code)

        # Pass 2: endpoints
        for file_path, code in go_files.items():
            if any(file_path.endswith(p.replace("*", "")) for p in exclude_files):
                continue

            try:
                endpoints = self._extract_endpoints(code, file_path)
                all_endpoints.extend(endpoints)
                total_files += 1
                total_lines += len(code.split("\n"))
                code_hash.update(code.encode("utf-8"))
            except Exception as e:
                logger.debug(f"⚠️ Ошибка анализа {file_path}: {e}")

        unique_endpoints = self._deduplicate_endpoints(all_endpoints)
        unique_endpoints.sort(key=lambda e: (e.path, e.method))

        return unique_endpoints, total_files, total_lines, code_hash.hexdigest()

    def analyze_directory(
        self,
        directory: str,
        exclude_dirs: Optional[List[str]] = None,
        exclude_files: Optional[List[str]] = None
    ) -> Tuple[List[Endpoint], int, int, str]:
        if exclude_dirs is None:
            exclude_dirs = ["vendor", "node_modules", ".git", ".venv", "__pycache__", "tests"]
        if exclude_files is None:
            exclude_files = ["*_test.go", "*_mock.go"]

        go_files: Dict[str, str] = {}
        for root, dirs, files in os.walk(directory):
            dirs[:] = [d for d in dirs if d not in exclude_dirs and not d.startswith(".")]
            for fn in files:
                if not fn.endswith(".go"):
                    continue
                if any(fn.endswith(p.replace("*", "")) for p in exclude_files):
                    continue

                fp = os.path.join(root, fn)
                try:
                    with open(fp, "r", encoding="utf-8") as f:
                        go_files[fp] = f.read()
                except Exception:
                    continue

        endpoints, total_files, total_lines, checksum = self.analyze(go_files, exclude_files=exclude_files)
        return endpoints, total_files, total_lines, checksum

    # ─────────────────────────────────────────────────────────────
    # Groups
    # ─────────────────────────────────────────────────────────────
    def _extract_groups(self, code: str):
        for cfg in self.group_patterns:
            pattern = cfg["pattern"]
            var_group = cfg["var_group"]
            path_group = cfg["path_group"]

            for match in re.finditer(pattern, code):
                try:
                    var_name = match.group(var_group)
                    prefix_path = match.group(path_group)
                    self.groups[var_name] = prefix_path
                except Exception:
                    continue

    # ─────────────────────────────────────────────────────────────
    # Endpoints
    # ─────────────────────────────────────────────────────────────
    def _extract_endpoints(self, code: str, file_path: str = "") -> List[Endpoint]:
        endpoints: List[Endpoint] = []
        inline_bodies: Dict[str, str] = {}

        for cfg in self.route_patterns:
            pattern = cfg["pattern"]
            framework = cfg.get("framework", "unknown")
            method_group = cfg.get("method_group")
            path_group = cfg.get("path_group")
            handler_group = cfg.get("handler_group")
            var_group = cfg.get("var_group")

            for match in re.finditer(pattern, code):
                try:
                    if method_group is not None:
                        method = (match.group(method_group) or "").upper()
                    else:
                        method = "GET"

                    path = self._normalize_path(match.group(path_group))

                    handler_raw = match.group(handler_group) if handler_group else None
                    if not handler_raw or handler_raw.strip() == "" or "func" in handler_raw:
                        handler = f"handler_{self._path_to_identifier(path)}"
                        is_inline = True
                    else:
                        handler = handler_raw.strip()
                        is_inline = False

                    var_name = match.group(var_group) if var_group else None
                    full_path = self._apply_group_prefix(var_name, path)
                    line_number = code[:match.start()].count("\n") + 1

                    endpoint = Endpoint(
                        path=full_path,
                        method=method,
                        handler_name=self._clean_handler_name(handler),
                        description="Endpoint" + (" (inline handler)" if is_inline else ""),
                        file_path=file_path,
                        line_number=line_number,
                        status=EndpointStatus.ACTIVE.value,
                    )

                    if is_inline:
                        inline_body = self._extract_inline_func_body(code, match.end())
                        if inline_body:
                            inline_bodies[endpoint.handler_name] = inline_body

                    endpoints.append(endpoint)
                    logger.debug(f"✅ {framework} | {method} {full_path} -> {endpoint.handler_name}")
                except Exception as e:
                    logger.debug(f"⚠️ Ошибка при разборе endpoint: {e}")

        enriched: List[Endpoint] = []
        for endpoint in endpoints:
            # swaggo enrich
            if self.swaggo_parser:
                try:
                    swaggo_info = self.swaggo_parser.extract_from_code(code, endpoint.handler_name)
                    if swaggo_info.summary or swaggo_info.description or swaggo_info.tags or swaggo_info.params or swaggo_info.responses:
                        endpoint.has_swaggo_annotations = True
                        endpoint.swaggo_summary = swaggo_info.summary
                        endpoint.swaggo_description = swaggo_info.description or swaggo_info.summary

                        if not endpoint.description or endpoint.description == "Endpoint":
                            endpoint.description = swaggo_info.summary or swaggo_info.description or endpoint.description

                        if swaggo_info.tags:
                            endpoint.tags = list(dict.fromkeys((endpoint.tags or []) + swaggo_info.tags))

                        endpoint.swaggo_metadata = {
                            "accept": swaggo_info.accept,
                            "produce": swaggo_info.produce,
                            "deprecated": swaggo_info.deprecated,
                            "security": swaggo_info.security,
                        }

                        if swaggo_info.params:
                            endpoint.parameters = [
                                Parameter(
                                    name=p.name,
                                    type=p.type,
                                    location=p.location,
                                    required=p.required,
                                    description=p.description,
                                    example=p.example,
                                    enum=p.enum,
                                    format=p.format,
                                    default=p.default,
                                )
                                for p in swaggo_info.params
                            ]

                        if swaggo_info.responses:
                            endpoint.responses = []
                            for r in swaggo_info.responses:
                                schema = self._schema_from_swaggo(r.schema_type, r.schema_ref)
                                endpoint.responses.append(
                                    Response(
                                        status_code=r.status_code,
                                        description=r.description,
                                        schema=schema,
                                        example=r.example,
                                    )
                                )
                except Exception as e:
                    logger.warning(f"⚠️ Ошибка при парсинге swaggo для {endpoint.handler_name}: {e}")

            # normalize path + add path params
            if self.path_normalizer:
                try:
                    original_path = endpoint.path
                    endpoint.path = self.path_normalizer.normalize(endpoint.path)
                    if endpoint.path != original_path:
                        logger.debug(f"Нормализован путь: {original_path} -> {endpoint.path}")

                    if not endpoint.parameters:
                        from .advanced_regex_patterns import extract_path_parameters  # pylint: disable=import-outside-toplevel
                        for p in extract_path_parameters(endpoint.path):
                            endpoint.parameters.append(Parameter(**p))
                except Exception as e:
                    logger.warning(f"⚠️ Ошибка при нормализации пути {endpoint.path}: {e}")

            # examples (Gin/Echo/Fiber) — inline body overrides named func body
            try:
                body_override = inline_bodies.get(endpoint.handler_name)
                self._enrich_examples_from_http_json(code, endpoint, body_override=body_override)
            except Exception:
                pass

            enriched.append(endpoint)

        return enriched

    # ─────────────────────────────────────────────────────────────
    # Schema helpers
    # ─────────────────────────────────────────────────────────────
    def _schema_from_swaggo(self, schema_type: str, schema_ref: Optional[str]) -> Optional[Dict[str, Any]]:
        if not schema_ref:
            return None

        st = (schema_type or "object").strip().lower()
        ref = schema_ref.strip()

        is_array = st == "array" or ref.startswith("[]")
        if ref.startswith("[]"):
            ref = ref[2:].strip()

        if is_array:
            return {"type": "array", "items": self._schema_from_ref(ref) or {"type": "object"}}

        return self._schema_from_ref(ref)

    def _schema_from_ref(self, ref: str) -> Optional[Dict[str, Any]]:
        r = (ref or "").strip()
        if not r:
            return None

        primitive_map = {
            "string": "string",
            "int": "integer",
            "int32": "integer",
            "int64": "integer",
            "uint": "integer",
            "uint64": "integer",
            "integer": "integer",
            "float": "number",
            "float32": "number",
            "float64": "number",
            "number": "number",
            "bool": "boolean",
            "boolean": "boolean",
            "object": "object",
        }
        if r.lower() in primitive_map:
            return {"type": primitive_map[r.lower()]}

        if self.struct_cache and self.struct_cache.get_struct(r):
            return {"$ref": f"#/components/schemas/{r}"}

        return {"$ref": f"#/components/schemas/{r}"}

    # ─────────────────────────────────────────────────────────────
    # Example extraction: Gin/Echo/Fiber + best-effort by schema/type
    # ─────────────────────────────────────────────────────────────
    def _enrich_examples_from_http_json(self, code: str, endpoint: Endpoint, body_override: Optional[str] = None):
        body = body_override or self._extract_function_body(code, endpoint.handler_name)
        if not body:
            return

        for status_expr, parsed_example, payload_expr in self._extract_http_json_calls(body):
            status_code = self._status_to_code(status_expr)
            if status_code is None:
                continue

            # 1) literal examples (gin.H / echo.Map / fiber.Map / map[...] / []...)
            if parsed_example is not None:
                self._attach_response_example(endpoint, status_code, parsed_example)
                continue

            # 2) best-effort: payload is identifier -> infer type -> example from StructCache
            if payload_expr and self._is_identifier(payload_expr):
                inferred = self._infer_type_of_identifier(body, payload_expr)
                if inferred:
                    inferred_type, is_array = inferred
                    schema = self._schema_from_ref(inferred_type)
                    if schema:
                        if is_array:
                            schema = {"type": "array", "items": schema}
                        example = self._generate_example_from_schema(schema)
                        if example is not None:
                            self._attach_response_example(endpoint, status_code, example)
                            continue

            # 3) best-effort: example from existing endpoint response schema for this status
            schema2 = self._find_response_schema_for_status(endpoint, status_code)
            if schema2:
                example2 = self._generate_example_from_schema(schema2)
                if example2 is not None:
                    self._attach_response_example(endpoint, status_code, example2)

    def _find_response_schema_for_status(self, endpoint: Endpoint, status_code: int) -> Optional[Dict[str, Any]]:
        for r in endpoint.responses:
            if r.status_code == status_code and r.schema:
                return r.schema
        return None

    def _extract_inline_func_body(self, code: str, start_pos_after_func_paren: int) -> str:
        if start_pos_after_func_paren <= 0 or start_pos_after_func_paren >= len(code):
            return ""
        brace_start = code.find("{", start_pos_after_func_paren)
        if brace_start == -1:
            return ""
        brace_end = self._find_matching_brace(code, brace_start)
        if brace_end == -1:
            return ""
        return code[brace_start + 1:brace_end]

    def _extract_function_body(self, code: str, handler_name: str) -> str:
        if not handler_name:
            return ""
        func_pattern = rf"func\s+(?:\(\w+\s+\*?\w+\)\s+)?{re.escape(handler_name)}\s*\("
        m = re.search(func_pattern, code)
        if not m:
            return ""
        brace_start = code.find("{", m.end())
        if brace_start == -1:
            return ""
        end = self._find_matching_brace(code, brace_start)
        if end == -1:
            return ""
        return code[brace_start + 1:end]

    def _find_matching_brace(self, text: str, open_pos: int) -> int:
        depth = 0
        in_str = False
        str_ch = ""
        i = open_pos
        while i < len(text):
            ch = text[i]

            if in_str:
                if ch == "\\":
                    i += 2
                    continue
                if ch == str_ch:
                    in_str = False
                i += 1
                continue

            if ch in ("'", '"'):
                in_str = True
                str_ch = ch
                i += 1
                continue

            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return i

            i += 1

        return -1

    def _extract_http_json_calls(self, body: str) -> List[Tuple[str, Optional[Any], str]]:
        """
        Возвращает список (status_expr, parsed_example_or_None, payload_expr).
        """
        results: List[Tuple[str, Optional[Any], str]] = []

        # 1) Gin/Echo: .JSON(status, payload) + variants
        call_pattern = re.compile(
            r"\.\s*(JSON|IndentedJSON|AsciiJSON|PureJSON|JSONPretty)\s*\(\s*([^,]+?)\s*,\s*",
            re.DOTALL
        )
        for m in call_pattern.finditer(body):
            status_expr = (m.group(2) or "").strip()
            payload_start = m.end()
            payload, _ = self._extract_call_arg_expression(body, payload_start)
            if payload is None:
                continue
            parsed = self._parse_payload_to_example(payload)
            results.append((status_expr, parsed, payload.strip()))

        # 2) Fiber: .Status(code).JSON(payload)
        fiber_pattern = re.compile(
            r"\.\s*Status\s*\(\s*([^)]+?)\s*\)\s*\.\s*JSON\s*\(\s*",
            re.DOTALL
        )
        for m in fiber_pattern.finditer(body):
            status_expr = (m.group(1) or "").strip()
            payload_start = m.end()
            payload, _ = self._extract_call_arg_expression(body, payload_start)
            if payload is None:
                continue
            parsed = self._parse_payload_to_example(payload)
            results.append((status_expr, parsed, payload.strip()))

        # 3) Fiber fallback: .JSON(payload) -> 200
        fiber_json_only = re.compile(r"\.\s*JSON\s*\(\s*", re.DOTALL)
        for m in fiber_json_only.finditer(body):
            prefix = body[max(0, m.start() - 50):m.start()]
            if "Status" in prefix:
                continue
            payload_start = m.end()
            payload, _ = self._extract_call_arg_expression(body, payload_start)
            if payload is None:
                continue
            parsed = self._parse_payload_to_example(payload)
            results.append(("200", parsed, payload.strip()))

        return results

    def _extract_call_arg_expression(self, text: str, start: int) -> Tuple[Optional[str], int]:
        i = start
        depth_paren = 0
        depth_brace = 0
        depth_bracket = 0
        in_str = False
        str_ch = ""

        while i < len(text):
            ch = text[i]

            if in_str:
                if ch == "\\":
                    i += 2
                    continue
                if ch == str_ch:
                    in_str = False
                i += 1
                continue

            if ch in ('"', "'"):
                in_str = True
                str_ch = ch
                i += 1
                continue

            if ch == "(":
                depth_paren += 1
            elif ch == ")":
                if depth_paren == 0 and depth_brace == 0 and depth_bracket == 0:
                    return text[start:i].strip(), i
                depth_paren = max(0, depth_paren - 1)
            elif ch == "{":
                depth_brace += 1
            elif ch == "}":
                depth_brace = max(0, depth_brace - 1)
            elif ch == "[":
                depth_bracket += 1
            elif ch == "]":
                depth_bracket = max(0, depth_bracket - 1)
            elif ch == ",":
                if depth_paren == 0 and depth_brace == 0 and depth_bracket == 0:
                    return text[start:i].strip(), i

            i += 1

        return None, start

    def _parse_payload_to_example(self, payload_expr: str) -> Optional[Any]:
        p = (payload_expr or "").strip()

        # slice literal: []Type{ ... }
        if p.startswith("[]") and "{" in p and p.endswith("}"):
            brace_start = p.find("{")
            if brace_start != -1:
                inner = p[brace_start + 1:-1].strip()
                items = self._parse_list_of_map_literals(inner)
                return items if items else None

        # map literal: Type{ ... }
        map_start = p.find("{")
        if map_start != -1 and p.endswith("}"):
            type_prefix = p[:map_start].strip().replace(" ", "")
            if type_prefix in ("gin.H", "echo.Map", "fiber.Map") or type_prefix.startswith("map["):
                inner = p[map_start + 1:-1]
                return self._parse_string_key_map(inner)

        return None

    def _parse_list_of_map_literals(self, inner: str) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        i = 0
        while i < len(inner):
            open_pos = inner.find("{", i)
            if open_pos == -1:
                break
            close_pos = self._find_matching_brace(inner, open_pos)
            if close_pos == -1:
                break
            obj = inner[open_pos + 1:close_pos]
            parsed = self._parse_string_key_map(obj)
            if parsed:
                items.append(parsed)
            i = close_pos + 1
        return items

    def _parse_string_key_map(self, map_body: str) -> Dict[str, Any]:
        example: Dict[str, Any] = {}
        pair_pattern = re.compile(r'"([^"]+)"\s*:\s*([^,\n]+)')
        for key, raw_val in pair_pattern.findall(map_body):
            example[key] = self._coerce_go_value(key, raw_val.strip())
        return example

    def _coerce_go_value(self, key: str, raw_val: str) -> Any:
        v = raw_val.strip()

        if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
            return v[1:-1]

        if v.lower() == "true":
            return True
        if v.lower() == "false":
            return False

        if re.fullmatch(r"-?\d+", v):
            try:
                return int(v)
            except ValueError:
                pass

        if re.fullmatch(r"-?\d+\.\d+", v):
            try:
                return float(v)
            except ValueError:
                pass

        k = (key or "").lower()
        if "email" in k:
            return "user@example.com"
        if k == "id" or k.endswith("_id") or "age" in k or "count" in k or "limit" in k or "offset" in k:
            return 0

        return "string"

    def _status_to_code(self, status_expr: str) -> Optional[int]:
        s = (status_expr or "").strip()
        if not s:
            return None

        if re.fullmatch(r"\d{3}", s):
            return int(s)

        if "." in s:
            s = s.split(".")[-1].strip()

        mapping = {
            "StatusOK": 200,
            "StatusCreated": 201,
            "StatusAccepted": 202,
            "StatusNoContent": 204,
            "StatusBadRequest": 400,
            "StatusUnauthorized": 401,
            "StatusForbidden": 403,
            "StatusNotFound": 404,
            "StatusConflict": 409,
            "StatusInternalServerError": 500,
        }
        return mapping.get(s)

    def _attach_response_example(self, endpoint: Endpoint, status_code: int, example: Any):
        for r in endpoint.responses:
            if r.status_code == status_code:
                r.example = example
                return
        endpoint.responses.append(
            Response(
                status_code=status_code,
                description="Example response",
                schema=None,
                example=example,
            )
        )

    # ─────────────────────────────────────────────────────────────
    # BEST-EFFORT: infer type of payload identifier in Go function body
    # ─────────────────────────────────────────────────────────────
    def _is_identifier(self, s: str) -> bool:
        ss = (s or "").strip()
        # исключаем вызовы/литералы/композиты
        if any(ch in ss for ch in ("(", ")", "{", "}", "[", "]", ".", "&", "*", "+", "-", "/", "%", " ", "\n", "\t")):
            return False
        return bool(re.fullmatch(r"[A-Za-z_]\w*", ss))

    def _infer_type_of_identifier(self, body: str, var_name: str) -> Optional[Tuple[str, bool]]:
        """
        Возвращает (TypeName, is_array) если удаётся вывести тип переменной.

        Поддерживает паттерны:
        - var x User
        - var x *User
        - x := User{...}
        - x := &User{...}
        - x = User{...}
        - x := []User{...}
        - var x []User
        - x := make([]User, ...)
        """
        vn = re.escape(var_name)

        # var x []User
        m = re.search(rf"\bvar\s+{vn}\s+\[\]\s*([A-Za-z_]\w*)\b", body)
        if m:
            return m.group(1), True

        # var x *User | var x User
        m = re.search(rf"\bvar\s+{vn}\s+\*?\s*([A-Za-z_]\w*)\b", body)
        if m:
            return m.group(1), False

        # x := []User{...}
        m = re.search(rf"\b{vn}\s*:=\s*\[\]\s*([A-Za-z_]\w*)\s*\{{", body)
        if m:
            return m.group(1), True

        # x := make([]User, ...)
        m = re.search(rf"\b{vn}\s*:=\s*make\s*\(\s*\[\]\s*([A-Za-z_]\w*)\b", body)
        if m:
            return m.group(1), True

        # x := &User{...}
        m = re.search(rf"\b{vn}\s*:=\s*&\s*([A-Za-z_]\w*)\s*\{{", body)
        if m:
            return m.group(1), False

        # x := User{...}
        m = re.search(rf"\b{vn}\s*:=\s*([A-Za-z_]\w*)\s*\{{", body)
        if m:
            return m.group(1), False

        # x = User{...}
        m = re.search(rf"\b{vn}\s*=\s*([A-Za-z_]\w*)\s*\{{", body)
        if m:
            return m.group(1), False

        return None

    # ─────────────────────────────────────────────────────────────
    # BEST-EFFORT: example from schema
    # ─────────────────────────────────────────────────────────────
    def _generate_example_from_schema(self, schema: Dict[str, Any], _depth: int = 0) -> Optional[Any]:
        if not schema or _depth > 6:
            return None

        if "example" in schema:
            return schema.get("example")

        if "$ref" in schema:
            # "#/components/schemas/User"
            ref = schema["$ref"].split("/")[-1]
            if self.struct_cache:
                s2 = self.struct_cache.get_schema_for_struct(ref)
                if s2:
                    return self._generate_example_from_schema(s2, _depth=_depth + 1)
            return None

        t = (schema.get("type") or "").lower()

        if t == "array":
            item_schema = schema.get("items") or {}
            item_ex = self._generate_example_from_schema(item_schema, _depth=_depth + 1)
            return [item_ex] if item_ex is not None else []

        if t == "object" or (not t and "properties" in schema):
            props = schema.get("properties") or {}
            obj: Dict[str, Any] = {}
            for k, v in props.items():
                obj[k] = self._generate_example_from_schema(v, _depth=_depth + 1)
            return obj

        if t == "string":
            fmt = (schema.get("format") or "").lower()
            if fmt in ("date-time", "datetime"):
                return "2026-01-01T00:00:00Z"
            if fmt == "date":
                return "2026-01-01"
            if fmt == "email":
                return "user@example.com"
            if fmt == "uuid":
                return "00000000-0000-0000-0000-000000000000"
            return "string"

        if t == "integer":
            return 0
        if t == "number":
            return 0.0
        if t == "boolean":
            return False

        return None

    # ─────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────
    def _normalize_path(self, path: str) -> str:
        path = (path or "").strip()
        if not path.startswith("/"):
            path = "/" + path
        path = re.sub(r":(\w+)", r"{\1}", path)
        return path

    def _path_to_identifier(self, path: str) -> str:
        identifier = (path or "").strip("/")
        identifier = re.sub(r"[/{}<>]", "_", identifier)
        identifier = re.sub(r"_+", "_", identifier).strip("_")
        return identifier

    def _apply_group_prefix(self, var_name: Optional[str], path: str) -> str:
        if var_name and var_name in self.groups:
            prefix = self.groups[var_name]
            if prefix.endswith("/") and path.startswith("/"):
                return prefix[:-1] + path
            if (not prefix.endswith("/")) and (not path.startswith("/")):
                return prefix + "/" + path
            return prefix + path
        return path

    def _clean_handler_name(self, handler: str) -> str:
        h = (handler or "").strip()
        if "." in h:
            h = h.split(".")[-1]
        h = re.sub(r"\(.*\)", "", h).strip()
        return h

    def _deduplicate_endpoints(self, endpoints: List[Endpoint]) -> List[Endpoint]:
        seen = set()
        unique: List[Endpoint] = []
        for ep in endpoints:
            key = (ep.path, ep.method)
            if key in seen:
                continue
            seen.add(key)
            unique.append(ep)
        return unique

    def check_documentation_quality(self, endpoints: List[Endpoint]) -> Dict[str, Any]:
        if not endpoints:
            return {"quality_score": 0, "message": "No endpoints found"}

        documented = sum(1 for e in endpoints if e.has_swaggo_annotations)
        with_params = sum(1 for e in endpoints if e.parameters)
        with_responses = sum(1 for e in endpoints if e.responses)

        max_score = len(endpoints) * 3
        actual_score = documented + with_params + with_responses
        quality_percentage = (actual_score / max_score * 100) if max_score > 0 else 0

        return {
            "total_endpoints": len(endpoints),
            "documented_endpoints": documented,
            "documented_percentage": (documented / len(endpoints) * 100) if endpoints else 0,
            "endpoints_with_params": with_params,
            "endpoints_with_responses": with_responses,
            "quality_score_percentage": quality_percentage,
            "quality_level": "excellent" if quality_percentage >= 80 else
                             "good" if quality_percentage >= 60 else
                             "fair" if quality_percentage >= 40 else
                             "poor",
        }


class LocalFetcher:
    """Вспомогательный класс для чтения файлов с локального диска"""

    @staticmethod
    def fetch_directory(directory: str) -> Dict[str, str]:
        go_files: Dict[str, str] = {}
        exclude_dirs = ["vendor", "node_modules", ".git", ".venv", "__pycache__"]

        for root, dirs, files in os.walk(directory):
            dirs[:] = [d for d in dirs if d not in exclude_dirs and not d.startswith(".")]
            for file in files:
                if not file.endswith(".go"):
                    continue
                file_path = os.path.join(root, file)
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        content = f.read()
                    relative_path = os.path.relpath(file_path, directory)
                    go_files[relative_path] = content
                except Exception as e:
                    logger.warning(f"⚠️ Не могу прочитать {file_path}: {e}")

        return go_files
