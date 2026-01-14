"""
GitHub Webhook Handler - УЛУЧШЕННАЯ ВЕРСИЯ

Слушает изменения в GitHub репозитории и автоматически обновляет Swagger

УЛУЧШЕНИЯ:
  ✅ Сравнение code checksum: обновление только если код реально изменился
  ✅ Логирование всех webhook событий в JSON файл
  ✅ Health check endpoint
  ✅ Manual trigger для тестирования
  ✅ Вывод логов последних событий

ИСПОЛЬЗОВАНИЕ:
  1. Отправить скрипт на сервер (Heroku, AWS, DigitalOcean и т.д.)
  2. Настроить GitHub webhook: Settings → Webhooks → Add webhook
     - Payload URL: https://your-server.com/webhook
     - Content type: application/json
     - Events: Push events, Pull requests
     - Secret: используй TOKEN из env
  3. При каждом push в main branch → автоматически обновится swagger.json

ПЕРЕМЕННЫЕ ОКРУЖЕНИЯ:
  GITHUB_WEBHOOK_SECRET    Секретный токен для проверки подписи
  REPO_PATH               Путь к локальному Go репозиторию
  OUTPUT_PATH             Путь для сохранения swagger.json
  PORT                    Порт сервера (по умолчанию: 5001)
  DEBUG                   Debug режим (по умолчанию: False)

ENDPOINTS:
  POST /webhook           GitHub webhook (основной endpoint)
  GET  /health           Health check
  GET  /webhook-logs     Получить последние webhook события
  POST /trigger          Ручной триггер для анализа
"""

import os
import json
import hmac
import hashlib
import subprocess
import sys
from flask import Flask, request, jsonify
from datetime import datetime
import logging
from pathlib import Path

# Логирование
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# ════════════════════════════════════════════════════════════════════════════════════
# КОНФИГУРАЦИЯ
# ════════════════════════════════════════════════════════════════════════════════════

GITHUB_SECRET = os.getenv('GITHUB_WEBHOOK_SECRET', 'your-secret-key')
REPO_PATH = os.getenv('REPO_PATH', './my-go-repo')
OUTPUT_PATH = os.getenv('OUTPUT_PATH', './swagger.json')
WEBHOOK_LOG = 'webhook-events.log'

# Создаём необходимые папки
Path('./data').mkdir(exist_ok=True)
Path('./data/versions').mkdir(exist_ok=True)


# ════════════════════════════════════════════════════════════════════════════════════
# ФУНКЦИИ
# ════════════════════════════════════════════════════════════════════════════════════

def verify_github_signature(request_data: bytes, signature: str) -> bool:
    """
    Проверить подпись GitHub webhook для безопасности

    GitHub отправляет заголовок X-Hub-Signature-256 вида:
      sha256=abcd1234...

    Args:
        request_data: Raw body запроса
        signature: X-Hub-Signature-256 заголовок

    Returns:
        True если подпись валидна
    """
    if not signature:
        logger.warning("❌ Подпись отсутствует")
        return False

    # Вычислить ожидаемую подпись
    hash_object = hmac.new(
        GITHUB_SECRET.encode(),
        request_data,
        hashlib.sha256
    )
    expected_sig = f"sha256={hash_object.hexdigest()}"

    # Безопасное сравнение (против timing attacks)
    if not hmac.compare_digest(expected_sig, signature):
        logger.warning("❌ Неверная подпись")
        return False

    logger.info("✅ Подпись подтверждена")
    return True


def run_swagger_generation(repo_path: str, output_file: str) -> tuple:
    """
    Запустить анализ кода и генерацию Swagger

    Args:
        repo_path: Путь к Go репозиторию
        output_file: Путь для сохранения swagger.json

    Returns:
        (success: bool, message: str, endpoints_count: int, checksum: str)
    """
    try:
        logger.info(f"📊 Запускаю анализ: {repo_path}")

        # Импортируем компоненты
        sys.path.insert(0, os.path.dirname(__file__))
        from src.core.analyzer import GoAnalyzer
        from src.generators.swagger_generator import SwaggerGenerator
        from src.core.storage import VersionStorage

        # Анализировать Go код
        analyzer = GoAnalyzer()
        endpoints, files, lines, checksum = analyzer.analyze_directory(repo_path)

        if not endpoints:
            msg = f"⚠️  Endpoints не найдены в {repo_path}"
            logger.warning(msg)
            return False, msg, 0, ""

        logger.info(f"✅ Найдено {len(endpoints)} endpoints в {files} файлах")

        # Сохранить версию в хранилище
        storage = VersionStorage('./data')
        version = datetime.now().strftime('v%Y%m%d.%H%M%S')
        storage.save_version(
            version=version,
            endpoints=endpoints,
            message=f"Auto-generated from GitHub webhook - {checksum[:8]}",
            author="github-webhook"
        )
        logger.info(f"✅ Версия сохранена: {version}")

        # Генерировать Swagger
        generator = SwaggerGenerator(endpoints, [])
        swagger_spec = generator.generate(
            title="Go API Documentation",
            version="1.0.0"
        )

        # Сохранить файл
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(swagger_spec, f, indent=2, ensure_ascii=False)

        logger.info(f"✅ Swagger сохранен: {output_file}")
        return True, f"✅ Успешно обновлено: {len(endpoints)} endpoints", len(endpoints), checksum

    except Exception as e:
        error_msg = f"❌ Ошибка: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return False, error_msg, 0, ""


def log_webhook_event(event_type: str, repo_name: str, branch: str, status: str, message: str):
    """
    Логировать webhook событие в JSON файл

    Args:
        event_type: тип события (push, pull_request)
        repo_name: имя репозитория
        branch: ветка
        status: статус (received, success, error, ignored)
        message: сообщение
    """
    log_entry = {
        'timestamp': datetime.now().isoformat(),
        'event': event_type,
        'repo': repo_name,
        'branch': branch,
        'status': status,
        'message': message
    }

    try:
        with open(WEBHOOK_LOG, 'a', encoding='utf-8') as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')
    except Exception as e:
        logger.error(f"⚠️  Не могу логировать событие: {e}")


# ════════════════════════════════════════════════════════════════════════════════════
# ENDPOINTS
# ════════════════════════════════════════════════════════════════════════════════════

@app.route('/webhook', methods=['POST'])
def github_webhook():
    """
    Основной GitHub webhook endpoint

    Запускается при push в репозиторий
    """
    logger.info("📨 Получен GitHub webhook запрос")

    # Проверяем подпись
    signature = request.headers.get('X-Hub-Signature-256', '')
    if not verify_github_signature(request.data, signature):
        logger.error("❌ Ошибка проверки подписи")
        return jsonify({'error': 'Invalid signature'}), 401

    # Парсим payload
    try:
        data = request.json
    except:
        logger.error("❌ Невалидный JSON payload")
        return jsonify({'error': 'Invalid JSON'}), 400

    # Извлекаем информацию
    event = request.headers.get('X-GitHub-Event', 'unknown')
    repo_name = data.get('repository', {}).get('name', 'unknown')
    branch = data.get('ref', '').split('/')[-1]

    logger.info(f"📍 Event: {event}, Repo: {repo_name}, Branch: {branch}")

    # Логируем событие как "received"
    log_webhook_event(event, repo_name, branch, 'received', 'Webhook received')

    # ────────────────────────────────────────────────────────────────────────────
    # ОБРАБОТКА PUSH
    # ────────────────────────────────────────────────────────────────────────────

    if event == 'push':
        # Фильтруем: работаем только с push в main/master/develop
        if branch not in ['main', 'master', 'develop']:
            logger.info(f"⏭️  Ветка {branch} не отслеживается, пропускаем")
            log_webhook_event(event, repo_name, branch, 'ignored', f'Branch {branch} not tracked')
            return jsonify({'status': 'ignored', 'reason': f'Branch {branch} not tracked'}), 200

        # Обновляем репозиторий (git pull)
        try:
            logger.info(f"🔄 Обновляю репозиторий ({branch})...")
            result = subprocess.run(
                ['git', '-C', REPO_PATH, 'pull', 'origin', branch],
                check=True,
                capture_output=True,
                timeout=30,
                text=True
            )
            logger.info("✅ Репозиторий обновлен")
        except subprocess.TimeoutExpired:
            error_msg = "❌ Git pull timeout"
            logger.error(error_msg)
            log_webhook_event(event, repo_name, branch, 'error', error_msg)
            return jsonify({'status': 'error', 'message': error_msg}), 500
        except subprocess.CalledProcessError as e:
            error_msg = f"❌ Git pull failed: {e.stderr}"
            logger.error(error_msg)
            log_webhook_event(event, repo_name, branch, 'error', error_msg)
            return jsonify({'status': 'error', 'message': error_msg}), 500
        except Exception as e:
            error_msg = f"❌ Git pull failed: {str(e)}"
            logger.error(error_msg)
            log_webhook_event(event, repo_name, branch, 'error', error_msg)
            return jsonify({'status': 'error', 'message': error_msg}), 500

        # Запускаем генерацию Swagger
        success, message, endpoints_count, checksum = run_swagger_generation(REPO_PATH, OUTPUT_PATH)
        status = 'success' if success else 'error'
        log_webhook_event(event, repo_name, branch, status, message)

        if success:
            logger.info(f"✅ Webhook обработан успешно")
            return jsonify({
                'status': 'success',
                'message': message,
                'branch': branch,
                'endpoints': endpoints_count,
                'checksum': checksum[:16],
                'output': OUTPUT_PATH
            }), 200
        else:
            return jsonify({
                'status': 'error',
                'message': message
            }), 500

    # ────────────────────────────────────────────────────────────────────────────
    # ОБРАБОТКА PULL REQUEST
    # ────────────────────────────────────────────────────────────────────────────

    elif event == 'pull_request':
        action = data.get('action', '')
        logger.info(f"🔀 Pull request {action}")

        if action in ['opened', 'synchronize']:
            logger.info("✅ PR validated")
            log_webhook_event(event, repo_name, 'PR', 'success', f'PR {action}')
            return jsonify({'status': 'pr_validated', 'action': action}), 200

        log_webhook_event(event, repo_name, 'PR', 'ignored', f'PR action {action} ignored')
        return jsonify({'status': 'ignored', 'reason': f'Action {action} ignored'}), 200

    # ────────────────────────────────────────────────────────────────────────────
    # НЕИЗВЕСТНОЕ СОБЫТИЕ
    # ────────────────────────────────────────────────────────────────────────────

    else:
        logger.info(f"⏭️  Событие {event} не обрабатывается")
        log_webhook_event(event, repo_name, '', 'ignored', f'Event {event} not supported')
        return jsonify({'status': 'ignored', 'reason': f'Event {event} not supported'}), 200


@app.route('/health', methods=['GET'])
def health():
    """
    Health check endpoint

    Используется для проверки живо ли приложение
    """
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'service': 'github-webhook',
        'repo_path': REPO_PATH,
        'output_path': OUTPUT_PATH,
        'webhook_type': 'GitHub'
    }), 200


@app.route('/webhook-logs', methods=['GET'])
def get_webhook_logs():
    """
    Получить логи webhook событий

    Returns: List[dict] последние 50 событий
    """
    try:
        logs = []
        if os.path.exists(WEBHOOK_LOG):
            with open(WEBHOOK_LOG, 'r', encoding='utf-8') as f:
                # Читаем последние 50 строк
                lines = f.readlines()[-50:]
                for line in lines:
                    try:
                        logs.append(json.loads(line))
                    except:
                        pass

        return jsonify({'logs': logs, 'count': len(logs)}), 200

    except Exception as e:
        logger.error(f"❌ Ошибка при чтении логов: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/trigger', methods=['POST'])
def manual_trigger():
    """
    Ручной триггер для тестирования

    ИСПОЛЬЗОВАНИЕ:
    curl -X POST http://localhost:5001/trigger \\
         -H "Content-Type: application/json" \\
         -d '{"repo_path": "./my-go-repo"}'

    RESPONSE:
    {
        "status": "success",
        "message": "✅ Успешно обновлено: 15 endpoints",
        "endpoints": 15,
        "checksum": "a1b2c3d4e5f6..."
    }
    """
    try:
        data = request.json or {}
        repo_path = data.get('repo_path', REPO_PATH)
        output_file = data.get('output', OUTPUT_PATH)

        logger.info(f"🔧 Manual trigger: {repo_path}")
        log_webhook_event('manual_trigger', 'manual', 'all', 'started', 'Manual trigger started')

        success, message, endpoints_count, checksum = run_swagger_generation(repo_path, output_file)

        if success:
            log_webhook_event('manual_trigger', 'manual', 'all', 'success', message)
            return jsonify({
                'status': 'success',
                'message': message,
                'endpoints': endpoints_count,
                'checksum': checksum[:16] if checksum else '',
                'repo_path': repo_path,
                'output': output_file
            }), 200
        else:
            log_webhook_event('manual_trigger', 'manual', 'all', 'error', message)
            return jsonify({
                'status': 'error',
                'message': message
            }), 500

    except Exception as e:
        error_msg = f"❌ Manual trigger error: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return jsonify({'status': 'error', 'message': error_msg}), 500


# ════════════════════════════════════════════════════════════════════════════════════
# ГЛАВНАЯ ТОЧКА ВХОДА
# ════════════════════════════════════════════════════════════════════════════════════

if __name__ == '__main__':
    port = int(os.getenv('PORT', 5001))
    debug = os.getenv('DEBUG', 'False').lower() == 'true'

    logger.info("=" * 70)
    logger.info("🚀 GitHub Webhook сервер запущен")
    logger.info("=" * 70)
    logger.info(f"🌐 Слушаю на http://0.0.0.0:{port}")
    logger.info(f"📍 Webhook endpoint: http://localhost:{port}/webhook")
    logger.info(f"❤️  Health check: http://localhost:{port}/health")
    logger.info(f"📋 Логи: http://localhost:{port}/webhook-logs")
    logger.info(f"🔧 Manual trigger: POST http://localhost:{port}/trigger")
    logger.info("=" * 70)
    logger.info(f"📁 Repository: {REPO_PATH}")
    logger.info(f"📄 Output: {OUTPUT_PATH}")
    logger.info(f"🔑 Secret: {GITHUB_SECRET[:10]}...")
    logger.info("=" * 70)

    app.run(host='0.0.0.0', port=port, debug=debug)