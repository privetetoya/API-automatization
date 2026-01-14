"""
src/generators/swagger_generator.py - Generates Swagger 3.0 JSON (UPDATED WITH SWAGGO SUPPORT)

Fixes:
- Correct server/base_path handling (doesn't break mixed prefixes like /health + /api/...)
- OpenAPI 3 requestBody generation (instead of in: body)
- Correct default handling (default=0 must be included)
- Optional injection of component schemas (e.g., from StructCache) if you pass them
- Responses support content/schema and example (if analyzer provides them)
"""

import json
import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

from src.core.models import Endpoint, Change, ChangeType

logger = logging.getLogger(__name__)


class SwaggerGenerator:
    """Generates Swagger 3.0 JSON specification"""

    def __init__(
        self,
        endpoints: List[Endpoint],
        changes: List[Change] = None,
        component_schemas: Optional[Dict[str, Any]] = None,
    ):
        self.endpoints = endpoints
        self.changes = changes or []
        self.component_schemas = component_schemas or {}

    def generate(
        self,
        title: str = "Go API Documentation",
        version: str = "1.0.0",
        description: str = "Auto-generated API documentation",
        base_path: str = "/api",
    ) -> Dict[str, Any]:
        paths = self._generate_paths()
        server_url = self._choose_server_url(base_path)

        swagger: Dict[str, Any] = {
            "openapi": "3.0.0",
            "info": {
                "title": title,
                "description": description,
                "version": version,
                "x-generated-at": datetime.utcnow().isoformat(),
            },
            "servers": [
                {
                    "url": server_url,
                    "description": "API Server",
                }
            ],
            "paths": paths,
            "components": {
                "schemas": self._generate_schemas(),
            },
            "tags": self._generate_tags(),
        }

        logger.info(f"✅ Generated Swagger with {len(self.endpoints)} endpoints")
        return swagger

    def _choose_server_url(self, base_path: str) -> str:
        bp = (base_path or "").strip()
        if not bp:
            return "/"
        if bp != "/" and bp.endswith("/"):
            bp = bp[:-1]

        # Если есть хотя бы один путь, который НЕ начинается с base_path, server должен быть "/"
        for e in self.endpoints:
            if not e.path.startswith(bp + "/") and e.path != bp:
                return "/"

        return bp

    def _generate_paths(self) -> Dict[str, Any]:
        paths: Dict[str, Any] = {}

        by_path: Dict[str, List[Endpoint]] = {}
        for endpoint in self.endpoints:
            by_path.setdefault(endpoint.path, []).append(endpoint)

        for path, endpoints_for_path in by_path.items():
            path_item: Dict[str, Any] = {}

            for endpoint in endpoints_for_path:
                method = endpoint.method.lower()
                path_item[method] = self._generate_operation(endpoint)

            paths[path] = path_item

        return paths

    def _generate_operation(self, endpoint: Endpoint) -> Dict[str, Any]:
        summary = endpoint.swaggo_summary or endpoint.description or f"{endpoint.method} {endpoint.path}"
        description = endpoint.swaggo_description or endpoint.description or f"Endpoint: {endpoint.path}"

        x_markers: Dict[str, Any] = {}
        changes = [
            c
            for c in self.changes
            if c.endpoint_path == endpoint.path and c.endpoint_method == endpoint.method
        ]

        for change in changes:
            if change.change_type == ChangeType.ENDPOINT_ADDED.value:
                x_markers["x-added-in"] = change.version
            elif change.change_type == ChangeType.ENDPOINT_DELETED.value:
                x_markers["x-deleted-in"] = change.version
                x_markers["x-deprecated"] = True
            elif change.change_type == ChangeType.ENDPOINT_MODIFIED.value:
                x_markers["x-last-modified"] = change.timestamp
                x_markers["x-changes"] = list(change.details.keys())

        if endpoint.has_swaggo_annotations:
            x_markers["x-has-documentation"] = True

        if endpoint.swaggo_metadata.get("accept"):
            x_markers["x-accept"] = endpoint.swaggo_metadata["accept"]
        if endpoint.swaggo_metadata.get("produce"):
            x_markers["x-produce"] = endpoint.swaggo_metadata["produce"]
        if endpoint.swaggo_metadata.get("security"):
            x_markers["x-security"] = endpoint.swaggo_metadata["security"]

        parameters, request_body = self._generate_parameters_and_request_body(endpoint)

        operation: Dict[str, Any] = {
            "summary": summary,
            "description": description,
            "operationId": self._generate_operation_id(endpoint),
            "tags": endpoint.tags or ["default"],
            "parameters": parameters,
            "responses": self._generate_responses(endpoint),
            **x_markers,
        }

        if request_body is not None:
            operation["requestBody"] = request_body

        if endpoint.status == "deprecated" or endpoint.swaggo_metadata.get("deprecated"):
            operation["deprecated"] = True

        return operation

    def _generate_operation_id(self, endpoint: Endpoint) -> str:
        method = endpoint.method.lower()
        path_clean = endpoint.path.replace("/", "_").replace(":", "").lstrip("_")
        return f"{method}_{path_clean}"

    def _generate_parameters_and_request_body(
        self, endpoint: Endpoint
    ) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
        parameters: List[Dict[str, Any]] = []
        request_body: Optional[Dict[str, Any]] = None

        for param in endpoint.parameters:
            loc = (param.location or "query").lower()

            if loc == "body":
                schema = self._schema_from_type(param.type)
                request_body = {
                    "required": bool(param.required),
                    "content": {
                        "application/json": {
                            "schema": schema
                        }
                    },
                }
                if param.description:
                    request_body["description"] = param.description
                continue

            param_def: Dict[str, Any] = {
                "name": param.name,
                "in": loc,
                "required": bool(param.required),
                "schema": self._schema_from_type(param.type),
            }

            if param.description:
                param_def["description"] = param.description

            if param.example is not None:
                param_def["example"] = param.example

            if param.enum:
                param_def.setdefault("schema", {})
                param_def["schema"]["enum"] = param.enum

            if param.format:
                param_def.setdefault("schema", {})
                param_def["schema"]["format"] = param.format

            # default=0 должно попадать в swagger
            if param.default is not None:
                param_def.setdefault("schema", {})
                param_def["schema"]["default"] = param.default

            parameters.append(param_def)

        return parameters, request_body

    def _schema_from_type(self, type_name: str) -> Dict[str, Any]:
        t = (type_name or "").strip()

        primitives = {"string", "integer", "number", "boolean", "object", "array"}
        if t.lower() in primitives:
            return {"type": t.lower()}

        resolved = self._resolve_schema_name(t)
        if resolved:
            return {"$ref": f"#/components/schemas/{resolved}"}

        return {"type": "object"}

    def _resolve_schema_name(self, raw: str) -> Optional[str]:
        if not raw:
            return None
        rawl = raw.lower()
        
        schemas = self._generate_schemas()  # <-- ВАЖНО: вызываем метод
        for k in schemas.keys():
            if k.lower() == rawl:
                return k
        return None

    def _generate_responses(self, endpoint: Endpoint) -> Dict[str, Any]:
        if endpoint.responses:
            responses: Dict[str, Any] = {}

            for response in endpoint.responses:
                response_def: Dict[str, Any] = {
                    "description": response.description
                }

                # schema
                if response.schema:
                    response_def["content"] = {
                        "application/json": {
                            "schema": response.schema
                        }
                    }

                # example
                if response.example:
                    response_def.setdefault("content", {}).setdefault("application/json", {})
                    response_def["content"]["application/json"]["example"] = response.example

                responses[str(response.status_code)] = response_def

            return responses

        return {
            "200": {
                "description": "Success",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "data": {"type": "object"},
                            },
                        }
                    }
                },
            },
            "400": {"description": "Bad Request"},
            "500": {"description": "Internal Server Error"},
        }

    def _generate_schemas(self) -> Dict[str, Any]:
        schemas: Dict[str, Any] = {
            "Error": {
                "type": "object",
                "properties": {
                    "code": {"type": "integer"},
                    "message": {"type": "string"},
                },
                "required": ["code", "message"],
            },
            "Success": {
                "type": "object",
                "properties": {
                    "data": {"type": "object"},
                },
            },
        }

        for name, schema in (self.component_schemas or {}).items():
            schemas[name] = schema

        return schemas

    def _generate_tags(self) -> List[Dict[str, str]]:
        all_tags = set()
        for endpoint in self.endpoints:
            all_tags.update(endpoint.tags or ["default"])
        return [{"name": tag, "description": f"{tag} operations"} for tag in sorted(all_tags)]

    def to_json(self, **kwargs) -> str:
        spec = self.generate(**kwargs)
        return json.dumps(spec, indent=2, ensure_ascii=False)

    def to_dict(self, **kwargs) -> Dict[str, Any]:
        return self.generate(**kwargs)

    def save_to_file(self, file_path: str, **kwargs) -> bool:
        try:
            spec = self.generate(**kwargs)
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(spec, f, indent=2, ensure_ascii=False)
            logger.info(f"✅ Saved Swagger to: {file_path}")
            return True
        except Exception as e:
            logger.error(f"❌ Failed to save Swagger: {e}")
            return False
