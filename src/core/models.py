"""
src/core/models.py - Data models for API documentation (ОБНОВЛЕНО)

Определяет все структуры данных для:
- Endpoints (с поддержкой swaggo)
- Parameters
- Changes
- Versions
- API states
"""

from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Any
from enum import Enum
from datetime import datetime


class HTTPMethod(Enum):
    """HTTP methods"""
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    DELETE = "DELETE"
    PATCH = "PATCH"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"


class ParameterLocation(Enum):
    """Parameter location in request"""
    PATH = "path"
    QUERY = "query"
    HEADER = "header"
    BODY = "body"
    COOKIE = "cookie"
    FORM_DATA = "formData"


class EndpointStatus(Enum):
    """Endpoint lifecycle status"""
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    DELETED = "deleted"


class ChangeType(Enum):
    """Type of change detected"""
    ENDPOINT_ADDED = "endpoint_added"
    ENDPOINT_DELETED = "endpoint_deleted"
    ENDPOINT_MODIFIED = "endpoint_modified"
    PARAMETER_ADDED = "parameter_added"
    PARAMETER_REMOVED = "parameter_removed"
    DESCRIPTION_CHANGED = "description_changed"


@dataclass
class Parameter:
    """API Parameter"""
    name: str
    type: str = "string"
    location: str = "query"  # path, query, header, body
    required: bool = False
    description: str = ""
    example: Optional[str] = None
    enum: List[str] = field(default_factory=list)
    format: str = ""  # НОВОЕ: date, date-time, email, uuid, etc
    default: Optional[str] = None  # НОВОЕ: default value

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Response:
    """API Response"""
    status_code: int  # 200, 400, 404, etc.
    description: str = ""
    schema: Optional[Dict[str, Any]] = None
    example: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Endpoint:
    """API Endpoint (ОБНОВЛЕН для swaggo)"""
    path: str
    method: str  # GET, POST, PUT, DELETE, PATCH
    handler_name: str
    description: str = ""
    parameters: List[Parameter] = field(default_factory=list)
    responses: List[Response] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)

    # Metadata
    file_path: str = ""
    line_number: int = 0
    status: str = EndpointStatus.ACTIVE.value
    deprecated: bool = False

    # Version tracking
    added_version: str = ""
    deleted_version: Optional[str] = None
    last_modified: str = ""

    # НОВОЕ: swaggo metadata
    swaggo_summary: str = ""  # @Summary из комментариев
    swaggo_description: str = ""  # @Description из комментариев
    swaggo_metadata: Dict[str, Any] = field(default_factory=dict)  # @Accept, @Produce, @Security, etc
    has_swaggo_annotations: bool = False  # True если были найдены swaggo аннотации

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data['parameters'] = [p.to_dict() for p in self.parameters]
        data['responses'] = [r.to_dict() for r in self.responses]
        return data

    def unique_key(self) -> str:
        """Generate unique key for endpoint"""
        return f"{self.method}:{self.path}"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Endpoint':
        """Create Endpoint from dictionary"""
        params = [Parameter(**p) for p in data.get('parameters', [])]
        responses = [Response(**r) for r in data.get('responses', [])]
        data['parameters'] = params
        data['responses'] = responses
        return cls(**data)


@dataclass
class Change:
    """Detected change in API"""
    change_type: str  # endpoint_added, endpoint_deleted, endpoint_modified
    endpoint_path: str
    endpoint_method: str
    version: str
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    # Details
    old_value: Optional[Endpoint] = None
    new_value: Optional[Endpoint] = None
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        if self.old_value:
            data['old_value'] = self.old_value.to_dict()
        if self.new_value:
            data['new_value'] = self.new_value.to_dict()
        return data


@dataclass
class APIVersion:
    """API Version snapshot"""
    version: str  # e.g., "v1.0.0"
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    endpoints: List[Endpoint] = field(default_factory=list)
    changes: List[Change] = field(default_factory=list)

    # Metadata
    message: str = ""
    author: str = ""

    @property
    def endpoints_count(self) -> int:
        return len(self.endpoints)

    @property
    def changes_count(self) -> int:
        return len(self.changes)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'version': self.version,
            'created_at': self.created_at,
            'endpoints_count': self.endpoints_count,
            'changes_count': self.changes_count,
            'message': self.message,
            'author': self.author,
            'endpoints': [e.to_dict() for e in self.endpoints],
            'changes': [c.to_dict() for c in self.changes],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'APIVersion':
        """Create APIVersion from dictionary"""
        endpoints = [Endpoint.from_dict(e) for e in data.get('endpoints', [])]
        changes = [Change(**c) for c in data.get('changes', [])]
        return cls(
            version=data['version'],
            created_at=data['created_at'],
            endpoints=endpoints,
            changes=changes,
            message=data.get('message', ''),
            author=data.get('author', ''),
        )


@dataclass
class APIMetadata:
    """API Project metadata"""
    project_name: str
    project_path: str
    current_version: str
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    last_analyzed_at: str = ""
    total_endpoints: int = 0
    total_versions: int = 0
    total_changes: int = 0

    # Configuration
    frameworks: List[str] = field(default_factory=lambda: ["Gin", "Echo", "Chi", "Fiber"])
    languages: List[str] = field(default_factory=lambda: ["Go"])

    # НОВОЕ: swaggo metadata
    has_swaggo_annotations: bool = False  # True если проект использует swaggo
    swaggo_endpoints_count: int = 0  # Количество endpoints с swaggo аннотациями

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'APIMetadata':
        return cls(**data)