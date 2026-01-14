"""
src/generators/html_generator.py - ПЕРЕПИСАН

Генерирует ПОЛНОЦЕННУЮ HTML страницу с интерактивным Swagger UI
Использует ReDoc или встроенный UI для красивого отображения API

Требует:
  - swagger_spec (dict) в конструкторе
  - Метод generate() возвращает HTML строку
"""

import json
from typing import Dict, Any


class HTMLGenerator:
    """Генерирует HTML документацию из Swagger спецификации"""

    def __init__(self, swagger_spec: Dict[str, Any]):
        """
        Инициализация

        Args:
            swagger_spec: Swagger 3.0 specification dictionary
        """
        self.spec = swagger_spec
        self.title = swagger_spec.get('info', {}).get('title', 'API Documentation')
        self.version = swagger_spec.get('info', {}).get('version', '1.0.0')
        self.description = swagger_spec.get('info', {}).get('description', '')
        self.num_endpoints = len(swagger_spec.get('paths', {}))
        self.num_methods = self._count_methods()
        self.num_tags = len(swagger_spec.get('tags', []))

    def _count_methods(self) -> int:
        """Подсчитать количество HTTP методов"""
        count = 0
        http_methods = {'get', 'post', 'put', 'delete', 'patch', 'head', 'options'}
        try:
            for path_item in self.spec.get('paths', {}).values():
                if isinstance(path_item, dict):
                    for key in path_item.keys():
                        if isinstance(key, str) and key.lower() in http_methods:
                            count += 1
        except Exception as e:
            print(f"⚠️  Ошибка подсчёта методов: {e}")
            count = 0
        return count

    def generate(self) -> str:
        """
        Генерировать HTML страницу

        Returns:
            HTML string
        """
        # Экранируем JSON для безопасного встраивания в HTML
        spec_json_str = json.dumps(self.spec, indent=2, ensure_ascii=False)
        
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{self._escape_html(self.title)}</title>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@4/swagger-ui.css">
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        
        body {{
            font-family: "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: #f5f5f5;
        }}
        
        .topbar {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 2rem;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
            margin-bottom: 2rem;
        }}
        
        .topbar h1 {{
            font-size: 2rem;
            margin-bottom: 0.5rem;
            font-weight: 600;
        }}
        
        .topbar p {{
            font-size: 0.95rem;
            opacity: 0.95;
            max-width: 800px;
        }}
        
        .topbar .version {{
            display: inline-block;
            background: rgba(255, 255, 255, 0.2);
            padding: 0.25rem 0.75rem;
            border-radius: 20px;
            font-size: 0.85rem;
            margin-top: 0.5rem;
            font-weight: 500;
        }}
        
        .stats {{
            display: flex;
            gap: 2rem;
            margin-top: 1rem;
        }}
        
        .stat {{
            display: flex;
            flex-direction: column;
            gap: 0.25rem;
        }}
        
        .stat .label {{
            font-size: 0.85rem;
            opacity: 0.9;
        }}
        
        .stat .value {{
            font-size: 1.5rem;
            font-weight: 600;
        }}
        
        .swagger-ui {{
            max-width: 100%;
        }}
        
        .swagger-ui .topbar {{
            background: transparent;
            padding: 0;
            box-shadow: none;
            margin: 0;
        }}
        
        .info {{
            margin: 2rem 0;
        }}
        
        .footer {{
            background: #f9f9f9;
            border-top: 1px solid #e0e0e0;
            padding: 2rem;
            text-align: center;
            color: #666;
            font-size: 0.9rem;
            margin-top: 3rem;
        }}
        
        .endpoint-card {{
            background: white;
            border-left: 4px solid #667eea;
            margin: 1rem 0;
            padding: 1rem;
            border-radius: 4px;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
        }}
        
        .method-badge {{
            display: inline-block;
            padding: 0.25rem 0.75rem;
            border-radius: 4px;
            font-weight: 600;
            font-size: 0.8rem;
            margin-right: 0.5rem;
        }}
        
        .method-get {{
            background: #e3f2fd;
            color: #1976d2;
        }}
        
        .method-post {{
            background: #f3e5f5;
            color: #7b1fa2;
        }}
        
        .method-put {{
            background: #fff3e0;
            color: #e65100;
        }}
        
        .method-delete {{
            background: #ffebee;
            color: #c62828;
        }}
        
        .method-patch {{
            background: #f1f8e9;
            color: #558b2f;
        }}
        
        @media print {{
            .topbar {{
                page-break-after: avoid;
            }}
        }}
    </style>
</head>
<body>
    <!-- TOP BAR -->
    <div class="topbar">
        <h1>📚 {self._escape_html(self.title)}</h1>
        <p>{self._escape_html(self.description) if self.description else 'API Documentation'}</p>
        <span class="version">Version {self._escape_html(self.version)}</span>
        
        <div class="stats">
            <div class="stat">
                <div class="label">Endpoints</div>
                <div class="value">{self.num_endpoints}</div>
            </div>
            <div class="stat">
                <div class="label">Methods</div>
                <div class="value">{self.num_methods}</div>
            </div>
            <div class="stat">
                <div class="label">Tags</div>
                <div class="value">{self.num_tags}</div>
            </div>
        </div>
    </div>

    <!-- SWAGGER UI -->
    <div id="swagger-ui" class="swagger-ui"></div>

    <!-- FOOTER -->
    <div class="footer">
        <p>Generated by go-api-docs | Swagger 3.0.0</p>
    </div>

    <!-- SCRIPTS -->
    <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@4/swagger-ui-bundle.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@4/swagger-ui-standalone-preset.js"></script>
    
    <script>
        // Swagger specification (встроена в HTML)
        const swaggerSpec = {spec_json_str};
        
        // Инициализировать Swagger UI
        window.onload = function() {{
            const ui = SwaggerUIBundle({{
                spec: swaggerSpec,
                dom_id: '#swagger-ui',
                presets: [
                    SwaggerUIBundle.presets.apis,
                    SwaggerUIStandalonePreset
                ],
                layout: 'StandaloneLayout',
                deepLinking: true,
                showExtensions: true,
                showCommonExtensions: true,
                defaultModelsExpandDepth: 1,
                defaultModelExpandDepth: 1,
                validatorUrl: null,
                requestInterceptor: (request) => {{
                    console.log('Request:', request.url);
                    return request;
                }},
                responseInterceptor: (response) => {{
                    console.log('Response:', response.status);
                    return response;
                }},
            }});
            
            window.ui = ui;
        }};
    </script>
</body>
</html>
"""
        return html

    @staticmethod
    def _escape_html(text: str) -> str:
        """
        Экранировать HTML спецсимволы

        Args:
            text: Input text

        Returns:
            Escaped text
        """
        if not text:
            return ""
        
        replacements = {
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#39;',
        }
        
        result = text
        for old, new in replacements.items():
            result = result.replace(old, new)
        
        return result

    def to_file(self, file_path: str) -> bool:
        """
        Сохранить HTML в файл

        Args:
            file_path: Path to save

        Returns:
            True if successful
        """
        try:
            html_content = self.generate()
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(html_content)
            return True
        except Exception as e:
            print(f"❌ Ошибка при сохранении HTML: {e}")
            return False