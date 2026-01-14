#!/usr/bin/env python
"""
Unit Tests - Набор тестов для всех компонентов

Запуск:
  python -m pytest tests/
  python -m pytest tests/ -v
  python -m pytest tests/ --cov=src
"""

import sys
import os
import pytest
import json
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from core.models import Endpoint, Parameter, HTTPMethod, ChangeType, Change
from core.analyzer import GoAnalyzer
from core.storage import VersionStorage
from core.change_detector import ChangeDetector
from generators.swagger_generator import SwaggerGenerator


class TestModels:
    """Тесты для моделей"""
    
    def test_endpoint_creation(self):
        """Создание endpoint"""
        ep = Endpoint(
            path="/api/users",
            method="GET",
            handler_name="GetUsers",
            description="Get all users"
        )
        
        assert ep.path == "/api/users"
        assert ep.method == "GET"
        assert ep.handler_name == "GetUsers"
    
    def test_endpoint_serialization(self):
        """Сериализация endpoint"""
        ep = Endpoint(
            path="/api/users",
            method="POST",
            handler_name="CreateUser"
        )
        
        data = ep.to_dict()
        
        assert data['path'] == "/api/users"
        assert data['method'] == "POST"
    
    def test_parameter_creation(self):
        """Создание параметра"""
        param = Parameter(
            name="id",
            data_type="string",
            required=True
        )
        
        assert param.name == "id"
        assert param.data_type == "string"
        assert param.required is True


class TestAnalyzer:
    """Тесты для анализатора"""
    
    @pytest.fixture
    def test_go_file(self):
        """Создать временный Go файл"""
        content = """
package main

import "github.com/gin-gonic/gin"

func main() {
    r := gin.Default()
    
    r.GET("/health", GetHealth)
    r.GET("/api/users", GetUsers)
    r.POST("/api/users", CreateUser)
    
    r.Run(":8080")
}

func GetHealth(c *gin.Context) {
    c.JSON(200, gin.H{"status": "ok"})
}

func GetUsers(c *gin.Context) {
    c.JSON(200, gin.H{"users": []string{}})
}

func CreateUser(c *gin.Context) {
    c.JSON(201, gin.H{"id": "123"})
}
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.go', delete=False) as f:
            f.write(content)
            return f.name
    
    def test_analyze_file(self, test_go_file):
        """Анализировать Go файл"""
        analyzer = GoAnalyzer()
        endpoints, _ = analyzer.analyze_file(test_go_file)
        
        assert len(endpoints) >= 2
        
        paths = [ep.path for ep in endpoints]
        assert "/health" in paths or "GetHealth" in [ep.handler_name for ep in endpoints]
    
    def test_analyze_directory(self):
        """Анализировать директорию"""
        analyzer = GoAnalyzer()
        
        # Использовать тестовый проект
        if os.path.exists("./examples/test-go-project"):
            endpoints, files, lines, checksum = analyzer.analyze_directory(
                "./examples/test-go-project"
            )
            
            assert len(endpoints) > 0
            assert files > 0
            assert lines > 0
            assert checksum is not None


class TestStorage:
    """Тесты для хранилища"""
    
    @pytest.fixture
    def temp_storage(self):
        """Временное хранилище"""
        with tempfile.TemporaryDirectory() as tmpdir:
            storage = VersionStorage(tmpdir)
            yield storage
    
    def test_save_version(self, temp_storage):
        """Сохранить версию"""
        endpoints = [
            Endpoint(
                path="/api/users",
                method="GET",
                handler_name="GetUsers"
            )
        ]
        
        success = temp_storage.save_version(
            version="v1.0.0",
            endpoints=endpoints,
            message="Test version"
        )
        
        assert success is True
    
    def test_get_version(self, temp_storage):
        """Получить версию"""
        endpoints = [
            Endpoint(
                path="/api/users",
                method="GET",
                handler_name="GetUsers"
            )
        ]
        
        temp_storage.save_version(
            version="v1.0.0",
            endpoints=endpoints,
            message="Test version"
        )
        
        loaded = temp_storage.get_version("v1.0.0")
        
        assert loaded is not None
        assert loaded.endpoints_count == 1
    
    def test_get_all_versions(self, temp_storage):
        """Получить все версии"""
        endpoints = [Endpoint(path="/api/users", method="GET", handler_name="GetUsers")]
        
        temp_storage.save_version("v1.0.0", endpoints, "v1")
        temp_storage.save_version("v1.0.1", endpoints, "v2")
        
        versions = temp_storage.get_all_versions()
        
        assert len(versions) == 2
        assert "v1.0.0" in versions
        assert "v1.0.1" in versions


class TestChangeDetector:
    """Тесты для детектора изменений"""
    
    def test_detect_added(self):
        """Детектировать добавленные endpoints"""
        old = [
            Endpoint(path="/api/users", method="GET", handler_name="GetUsers")
        ]
        
        new = [
            Endpoint(path="/api/users", method="GET", handler_name="GetUsers"),
            Endpoint(path="/api/posts", method="GET", handler_name="GetPosts")
        ]
        
        changes = ChangeDetector.detect_changes(old, new, "v1.0.1")
        
        assert len(changes) > 0
    
    def test_detect_deleted(self):
        """Детектировать удаленные endpoints"""
        old = [
            Endpoint(path="/api/users", method="GET", handler_name="GetUsers"),
            Endpoint(path="/api/posts", method="GET", handler_name="GetPosts")
        ]
        
        new = [
            Endpoint(path="/api/users", method="GET", handler_name="GetUsers")
        ]
        
        changes = ChangeDetector.detect_changes(old, new, "v1.0.1")
        
        assert len(changes) > 0
    
    def test_generate_summary(self):
        """Генерировать summary изменений"""
        old = [
            Endpoint(path="/api/users", method="GET", handler_name="GetUsers")
        ]
        
        new = [
            Endpoint(path="/api/users", method="GET", handler_name="GetUsers"),
            Endpoint(path="/api/posts", method="GET", handler_name="GetPosts")
        ]
        
        changes = ChangeDetector.detect_changes(old, new, "v1.0.1")
        summary = ChangeDetector.generate_summary(changes)
        
        assert 'added_count' in summary
        assert 'deleted_count' in summary
        assert 'modified_count' in summary


class TestSwaggerGenerator:
    """Тесты для генератора Swagger"""
    
    def test_generate_swagger(self):
        """Генерировать Swagger spec"""
        endpoints = [
            Endpoint(
                path="/api/users",
                method="GET",
                handler_name="GetUsers",
                description="Get all users"
            ),
            Endpoint(
                path="/api/users/:id",
                method="GET",
                handler_name="GetUser",
                description="Get user by ID"
            )
        ]
        
        generator = SwaggerGenerator(endpoints, [])
        spec = generator.generate(
            title="Test API",
            version="1.0.0"
        )
        
        assert spec['openapi'] == '3.0.0'
        assert spec['info']['title'] == "Test API"
        assert len(spec['paths']) > 0
    
    def test_save_to_file(self):
        """Сохранить Swagger в файл"""
        endpoints = [
            Endpoint(path="/api/users", method="GET", handler_name="GetUsers")
        ]
        
        generator = SwaggerGenerator(endpoints, [])
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            temp_file = f.name
        
        try:
            success = generator.save_to_file(temp_file)
            
            assert success is True
            assert os.path.exists(temp_file)
            
            with open(temp_file) as f:
                spec = json.load(f)
                assert spec['openapi'] == '3.0.0'
        
        finally:
            if os.path.exists(temp_file):
                os.remove(temp_file)


# Интеграционные тесты
class TestIntegration:
    """Интеграционные тесты"""
    
    def test_full_workflow(self):
        """Полный workflow"""
        # 1. Анализировать проект
        analyzer = GoAnalyzer()
        
        if os.path.exists("./examples/test-go-project"):
            endpoints, _, _, _ = analyzer.analyze_directory("./examples/test-go-project")
            
            assert len(endpoints) > 0
            
            # 2. Сохранить версию
            with tempfile.TemporaryDirectory() as tmpdir:
                storage = VersionStorage(tmpdir)
                
                success = storage.save_version(
                    version="v1.0.0",
                    endpoints=endpoints,
                    message="Initial release"
                )
                
                assert success is True
                
                # 3. Генерировать Swagger
                generator = SwaggerGenerator(endpoints, [])
                spec = generator.generate()
                
                assert spec['openapi'] == '3.0.0'
                assert len(spec['paths']) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
