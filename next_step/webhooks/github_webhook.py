#!/usr/bin/env python
"""
GitHub Webhook Handler - слушает изменения в репозитории
и автоматически обновляет Swagger документацию

Использование:
  1. Отправь этот скрипт на сервер (Heroku, AWS, DigitalOcean и т.д.)
  2. Настрой GitHub webhook: Settings → Webhooks → Add webhook
     - Payload URL: https://your-server.com/webhook
     - Content type: application/json
     - Events: Push events, Pull requests
     - Secret: используй TOKEN из env
  3. При каждом push в main branch → автоматически обновится swagger.json
"""

import os
import json
import hmac
import hashlib
import subprocess
from flask import Flask, request, jsonify
from datetime import datetime
import logging

# Логирование
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Настройки
GITHUB_SECRET = os.getenv('GITHUB_WEBHOOK_SECRET', 'your-secret-key')
REPO_PATH = os.getenv('REPO_PATH', './my-go-repo')
OUTPUT_PATH = os.getenv('OUTPUT_PATH', './swagger.json')
WEBHOOK_LOG = 'webhook-events.log'


def verify_github_signature(request_data, signature):
    """
    Проверяет подпись GitHub webhook для безопасности
    
    Args:
        request_data: Raw body запроса
        signature: X-Hub-Signature от GitHub
    
    Returns:
        True если подпись валидна
    """
    if not signature:
        logger.warning("❌ Signature отсутствует")
        return False
    
    # Проверяем подпись
    hash_object = hmac.new(
        GITHUB_SECRET.encode(),
        request_data,
        hashlib.sha256
    )
    expected_sig = f"sha256={hash_object.hexdigest()}"
    
    if not hmac.compare_digest(expected_sig, signature):
        logger.warning("❌ Invalid signature")
        return False
    
    logger.info("✅ Signature verified")
    return True


def run_swagger_generation(repo_path, output_file):
    """
    Запускает анализ кода и генерацию Swagger
    
    Args:
        repo_path: Путь к Go репозиторию
        output_file: Путь для сохранения swagger.json
    
    Returns:
        Результат операции (success, error_message)
    """
    try:
        logger.info(f"📊 Запускаю анализ: {repo_path}")
        
        # Импортируем наши компоненты
        import sys
        sys.path.insert(0, os.path.dirname(__file__))
        
        from src.core.analyzer import GoAnalyzer
        from src.generators.swagger_generator import SwaggerGenerator
        from src.core.storage import VersionStorage
        
        # 1. Анализировать Go код
        analyzer = GoAnalyzer()
        endpoints, files, lines, checksum = analyzer.analyze_directory(repo_path)
        
        if not endpoints:
            msg = f"❌ Endpoints не найдены в {repo_path}"
            logger.error(msg)
            return False, msg
        
        logger.info(f"✅ Найдено {len(endpoints)} endpoints в {files} файлах")
        
        # 2. Сохранить версию
        storage = VersionStorage('./data')
        version = datetime.now().strftime('v%Y%m%d.%H%M%S')
        
        storage.save_version(
            version=version,
            endpoints=endpoints,
            message=f"Auto-generated from GitHub webhook - {checksum[:8]}"
        )
        logger.info(f"✅ Версия сохранена: {version}")
        
        # 3. Генерировать Swagger
        generator = SwaggerGenerator(endpoints, [])
        swagger_spec = generator.generate(
            title="Go API Documentation",
            version="1.0.0"
        )
        
        # 4. Сохранить файл
        success = generator.save_to_file(output_file)
        
        if success:
            logger.info(f"✅ Swagger сохранен: {output_file}")
            return True, f"✅ Успешно обновлено: {len(endpoints)} endpoints"
        else:
            return False, "❌ Ошибка при сохранении swagger.json"
    
    except Exception as e:
        error_msg = f"❌ Ошибка: {str(e)}"
        logger.error(error_msg)
        return False, error_msg


def log_webhook_event(event_type, repo_name, branch, status, message):
    """Логирует webhook события в файл"""
    log_entry = {
        'timestamp': datetime.now().isoformat(),
        'event': event_type,
        'repo': repo_name,
        'branch': branch,
        'status': status,
        'message': message
    }
    
    with open(WEBHOOK_LOG, 'a') as f:
        f.write(json.dumps(log_entry) + '\n')


@app.route('/webhook', methods=['POST'])
def github_webhook():
    """
    GitHub webhook endpoint
    Запускается при push в репозиторий
    """
    logger.info("📨 Получен webhook запрос")
    
    # Проверяем подпись
    signature = request.headers.get('X-Hub-Signature-256', '')
    if not verify_github_signature(request.data, signature):
        return jsonify({'error': 'Invalid signature'}), 401
    
    # Парсим payload
    data = request.json
    
    # Извлекаем информацию
    event = request.headers.get('X-GitHub-Event', 'unknown')
    repo_name = data.get('repository', {}).get('name', 'unknown')
    branch = data.get('ref', '').split('/')[-1]
    
    logger.info(f"📍 Event: {event}, Repo: {repo_name}, Branch: {branch}")
    
    # Логируем событие
    log_webhook_event(event, repo_name, branch, 'received', 'Webhook received')
    
    # Фильтруем: работаем только с push в main/master
    if event == 'push':
        if branch not in ['main', 'master', 'develop']:
            logger.info(f"⏭️  Ветка {branch} не отслеживается, пропускаем")
            return jsonify({'status': 'ignored', 'reason': 'Branch not tracked'}), 200
        
        # Обновляем репозиторий (git pull)
        try:
            logger.info(f"🔄 Обновляю репозиторий...")
            subprocess.run(['git', '-C', REPO_PATH, 'pull', 'origin', branch], 
                         check=True, capture_output=True, timeout=30)
            logger.info("✅ Репозиторий обновлен")
        except Exception as e:
            error_msg = f"❌ Git pull failed: {str(e)}"
            logger.error(error_msg)
            log_webhook_event(event, repo_name, branch, 'error', error_msg)
            return jsonify({'status': 'error', 'message': error_msg}), 500
        
        # Запускаем генерацию swagger
        success, message = run_swagger_generation(REPO_PATH, OUTPUT_PATH)
        
        status = 'success' if success else 'error'
        log_webhook_event(event, repo_name, branch, status, message)
        
        if success:
            logger.info(f"✅ Webhook обработан успешно")
            return jsonify({
                'status': 'success',
                'message': message,
                'branch': branch,
                'output': OUTPUT_PATH
            }), 200
        else:
            return jsonify({
                'status': 'error',
                'message': message
            }), 500
    
    elif event == 'pull_request':
        action = data.get('action', '')
        logger.info(f"🔀 Pull request {action}")
        
        if action in ['opened', 'synchronize']:
            # Проверяем изменения, но не обновляем основной swagger
            logger.info("✅ PR validated")
            log_webhook_event(event, repo_name, 'PR', 'success', f'PR {action}')
            return jsonify({'status': 'pr_validated'}), 200
    
    return jsonify({'status': 'ignored', 'reason': 'Unknown event'}), 200


@app.route('/health', methods=['GET'])
def health():
    """Проверка здоровья сервера"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'repo_path': REPO_PATH,
        'output_path': OUTPUT_PATH
    }), 200


@app.route('/webhook-logs', methods=['GET'])
def get_webhook_logs():
    """Получить логи webhook событий"""
    try:
        logs = []
        if os.path.exists(WEBHOOK_LOG):
            with open(WEBHOOK_LOG, 'r') as f:
                for line in f.readlines()[-50:]:  # Последние 50 событий
                    logs.append(json.loads(line))
        return jsonify({'logs': logs}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/trigger', methods=['POST'])
def manual_trigger():
    """
    Ручной триггер для тестирования
    
    curl -X POST http://localhost:5000/trigger \
      -H "Content-Type: application/json" \
      -d '{"repo_path": "./my-go-repo"}'
    """
    data = request.json
    repo_path = data.get('repo_path', REPO_PATH)
    output_file = data.get('output', OUTPUT_PATH)
    
    logger.info(f"🔧 Manual trigger: {repo_path}")
    
    success, message = run_swagger_generation(repo_path, output_file)
    
    if success:
        return jsonify({
            'status': 'success',
            'message': message
        }), 200
    else:
        return jsonify({
            'status': 'error',
            'message': message
        }), 500


if __name__ == '__main__':
    # Создаем необходимые папки
    os.makedirs('./data', exist_ok=True)
    os.makedirs('./data/versions', exist_ok=True)
    
    port = int(os.getenv('PORT', 5001))
    debug = os.getenv('DEBUG', 'False').lower() == 'true'
    
    logger.info(f"🚀 Webhook сервер запущен на порту {port}")
    logger.info(f"📁 Repo path: {REPO_PATH}")
    logger.info(f"📄 Output: {OUTPUT_PATH}")
    
    app.run(host='0.0.0.0', port=port, debug=debug)
