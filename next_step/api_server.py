#!/usr/bin/env python
"""
REST API Server - FastAPI/Flask сервер для Go API Documentation Generator

Endpoints:
  GET  /api/health              - Health check
  GET  /api/endpoints           - Все endpoints
  GET  /api/endpoints/<path>    - Endpoint по пути
  GET  /api/versions            - Все версии
  GET  /api/versions/<version>  - Версия по номеру
  GET  /api/swagger.json        - Swagger спецификация
  GET  /api/docs                - HTML документация
  POST /api/analyze             - Анализировать проект
  POST /api/generate            - Генерировать документацию
  POST /api/rollback            - Откатить версию
"""

import sys
import os
import json
from datetime import datetime
from typing import List, Dict, Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from core.analyzer import GoAnalyzer
from core.storage import VersionStorage
from core.change_detector import ChangeDetector
from generators.swagger_generator import SwaggerGenerator

try:
    from flask import Flask, jsonify, request, send_file
    HAS_FLASK = True
except ImportError:
    HAS_FLASK = False


class APIServer:
    """REST API сервер"""
    
    def __init__(self, port=5000):
        self.port = port
        self.analyzer = GoAnalyzer()
        self.storage = VersionStorage("./data")
        
        if HAS_FLASK:
            self.app = Flask(__name__)
            self._setup_routes()
        else:
            raise ImportError("Flask не установлен. Установи: pip install flask")
    
    def _setup_routes(self):
        """Инициализировать маршруты"""
        
        # Health check
        @self.app.route('/api/health', methods=['GET'])
        def health():
            return jsonify({
                'status': 'ok',
                'timestamp': datetime.now().isoformat(),
                'version': '1.0.0'
            })
        
        # Все endpoints
        @self.app.route('/api/endpoints', methods=['GET'])
        def get_all_endpoints():
            try:
                current = self.storage.get_current()
                if not current:
                    return jsonify({'endpoints': [], 'count': 0})
                
                endpoints = [
                    {
                        'method': ep.method,
                        'path': ep.path,
                        'handler': ep.handler_name,
                        'description': ep.description
                    }
                    for ep in current
                ]
                
                return jsonify({
                    'endpoints': endpoints,
                    'count': len(endpoints)
                })
            
            except Exception as e:
                return jsonify({'error': str(e)}), 500
        
        # Endpoint по пути
        @self.app.route('/api/endpoints/<path:path>', methods=['GET'])
        def get_endpoint(path):
            try:
                current = self.storage.get_current()
                if not current:
                    return jsonify({'error': 'No endpoints found'}), 404
                
                for ep in current:
                    if ep.path == '/' + path:
                        return jsonify({
                            'method': ep.method,
                            'path': ep.path,
                            'handler': ep.handler_name,
                            'description': ep.description,
                            'parameters': [
                                {'name': p.name, 'type': p.data_type}
                                for p in ep.parameters
                            ]
                        })
                
                return jsonify({'error': 'Endpoint not found'}), 404
            
            except Exception as e:
                return jsonify({'error': str(e)}), 500
        
        # Все версии
        @self.app.route('/api/versions', methods=['GET'])
        def get_all_versions():
            try:
                versions = self.storage.get_all_versions()
                
                version_data = []
                for v in versions:
                    v_data = self.storage.get_version(v)
                    version_data.append({
                        'version': v,
                        'endpoints': v_data.endpoints_count,
                        'created': v_data.created_at,
                        'message': v_data.message
                    })
                
                return jsonify({
                    'versions': version_data,
                    'count': len(version_data)
                })
            
            except Exception as e:
                return jsonify({'error': str(e)}), 500
        
        # Версия по номеру
        @self.app.route('/api/versions/<version>', methods=['GET'])
        def get_version(version):
            try:
                v_data = self.storage.get_version(version)
                if not v_data:
                    return jsonify({'error': 'Version not found'}), 404
                
                return jsonify({
                    'version': version,
                    'endpoints': v_data.endpoints_count,
                    'created': v_data.created_at,
                    'message': v_data.message
                })
            
            except Exception as e:
                return jsonify({'error': str(e)}), 500
        
        # Swagger спецификация
        @self.app.route('/api/swagger.json', methods=['GET'])
        def get_swagger():
            try:
                current = self.storage.get_current()
                if not current:
                    return jsonify({'error': 'No API found'}), 404
                
                generator = SwaggerGenerator(current, [])
                spec = generator.generate(
                    title="Go API",
                    version=self.storage.get_last_version() or "1.0.0"
                )
                
                return jsonify(spec)
            
            except Exception as e:
                return jsonify({'error': str(e)}), 500
        
        # Анализировать проект
        @self.app.route('/api/analyze', methods=['POST'])
        def analyze_project():
            try:
                data = request.get_json()
                path = data.get('path', '.')
                
                if not os.path.isdir(path):
                    return jsonify({'error': f'Directory not found: {path}'}), 400
                
                endpoints, files, lines, checksum = self.analyzer.analyze_directory(path)
                
                return jsonify({
                    'status': 'success',
                    'endpoints': len(endpoints),
                    'files': files,
                    'lines': lines,
                    'checksum': checksum
                })
            
            except Exception as e:
                return jsonify({'error': str(e)}), 500
        
        # Генерировать документацию
        @self.app.route('/api/generate', methods=['POST'])
        def generate_docs():
            try:
                data = request.get_json()
                path = data.get('path', '.')
                version = data.get('version', 'v1.0.0')
                message = data.get('message', 'Auto-generated')
                
                endpoints, _, _, _ = self.analyzer.analyze_directory(path)
                
                self.storage.save_version(
                    version=version,
                    endpoints=endpoints,
                    message=message,
                    author="api"
                )
                
                return jsonify({
                    'status': 'success',
                    'version': version,
                    'endpoints': len(endpoints),
                    'message': 'Documentation generated'
                })
            
            except Exception as e:
                return jsonify({'error': str(e)}), 500
        
        # Откатить версию
        @self.app.route('/api/rollback', methods=['POST'])
        def rollback_version():
            try:
                data = request.get_json()
                version = data.get('version')
                
                if not version:
                    return jsonify({'error': 'Version required'}), 400
                
                success = self.storage.rollback(version)
                
                if success:
                    return jsonify({
                        'status': 'success',
                        'message': f'Rolled back to {version}'
                    })
                else:
                    return jsonify({'error': 'Rollback failed'}), 500
            
            except Exception as e:
                return jsonify({'error': str(e)}), 500
        
        # CORS middleware
        @self.app.after_request
        def after_request(response):
            response.headers.add('Access-Control-Allow-Origin', '*')
            response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
            response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE,OPTIONS')
            return response
    
    def run(self, debug=False):
        """Запустить сервер"""
        print(f"\n🚀 Запускаем сервер на http://localhost:{self.port}")
        print(f"   API: http://localhost:{self.port}/api/health")
        print(f"   Swagger: http://localhost:{self.port}/api/swagger.json\n")
        
        self.app.run(debug=debug, port=self.port, host='0.0.0.0')


def create_app(port=5000):
    """Создать Flask app"""
    server = APIServer(port)
    return server.app


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="REST API Server")
    parser.add_argument('-p', '--port', type=int, default=5000, help='Port (default: 5000)')
    parser.add_argument('-d', '--debug', action='store_true', help='Debug mode')
    
    args = parser.parse_args()
    
    server = APIServer(args.port)
    server.run(debug=args.debug)
