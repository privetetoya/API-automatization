"""
src/api/cli.py - НОВАЯ ВЕРСИЯ С ВЕРСИОНИРОВАНИЕМ

Новые команды:
✅ --analyze - Анализировать API и сохранить версию
✅ --version VERSION - Обновить HTML на конкретную версию
✅ --list-versions - Показать все сохранённые версии
✅ --show-version VERSION - Показать информацию о версии
✅ --compare-versions V1 V2 - Сравнить две версии
"""

import sys
import os
import logging
import argparse
import json
from pathlib import Path
from typing import Optional, Dict, Any

# Добавить parent directory в path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.analyzer import GoAnalyzer
from core.storage import VersionStorage
from generators.swagger_generator import SwaggerGenerator
from generators.html_generator import HTMLGenerator
from fetchers.github_fetcher import GitHubFetcher, LocalFetcher

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


class CLIAnalyzer:
    """Command-line интерфейс для анализа Go API с версионированием"""

    def __init__(self, data_dir: str = "./api-docs", output_dir: str = "./api-docs"):
        self.analyzer = GoAnalyzer()
        self.storage = VersionStorage(data_dir)
        self.data_dir = data_dir
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    # ════════════════════════════════════════════════════════════════════════
    # КОМАНДА 1: Анализировать и сохранить версию
    # ════════════════════════════════════════════════════════════════════════
    def cmd_analyze(self, args) -> bool:
        """
        Анализировать Go проект и сохранить как новую версию

        Использование:
          python -m src.api.cli --analyze --repo-url owner/repo
          python -m src.api.cli --analyze --directory ./my-project
        """
        try:
            logger.info("=" * 70)
            logger.info("🔍 АНАЛИЗ И СОХРАНЕНИЕ ВЕРСИИ")
            logger.info("=" * 70)

            # ШАГ 1: Получить Go файлы
            if args.repo_url:
                logger.info("🌐 GitHub API метод выбран")
                go_files = self._fetch_from_github(args)
            elif args.directory:
                logger.info(f"📁 Локальный метод: {args.directory}")
                go_files = LocalFetcher.fetch_directory(args.directory)
            else:
                logger.error("❌ Укажи либо --repo-url, либо --directory")
                return False

            if not go_files:
                logger.error("❌ Go файлы не найдены!")
                return False

            logger.info(f"✅ Загружено {len(go_files)} Go файлов")

            # ШАГ 2: Анализировать
            logger.info("🔍 Анализирую Go код...")
            endpoints, total_files, total_lines, code_checksum = self.analyzer.analyze(go_files)

            if not endpoints:
                logger.warning("⚠️ Endpoints не найдены!")
                return False

            logger.info(f"✅ Найдено {len(endpoints)} endpoints")

            # ШАГ 3: Генерировать Swagger (FIX: прокидываем components.schemas)
            logger.info("📝 Генерирую Swagger спецификацию...")

            component_schemas: Dict[str, Any] = {}
            try:
                # Предпочтительно: публичный метод (если он есть в analyzer)
                if hasattr(self.analyzer, "get_component_schemas"):
                    component_schemas = self.analyzer.get_component_schemas() or {}
                # Fallback: напрямую из struct_cache (если он есть)
                elif hasattr(self.analyzer, "struct_cache") and self.analyzer.struct_cache:
                    for name, struct_def in self.analyzer.struct_cache.all_structs().items():
                        component_schemas[name] = struct_def.to_openapi_schema()
            except Exception as e:
                logger.warning(f"⚠️ Не удалось собрать component schemas: {e}")
                component_schemas = {}

            swagger_generator = SwaggerGenerator(endpoints, component_schemas=component_schemas)
            swagger_dict = swagger_generator.generate(
                title=args.project_name,
                version="1.0.0",
                description="Auto-generated API documentation"
            )

            # ШАГ 4: Сохранить версию
            logger.info("💾 Сохраняю версию в хранилище...")
            version_id = self.storage.save_version(
                endpoints=endpoints,
                message=args.message or "API analysis",
                author=args.author or "system",
                metadata={
                    "total_files": total_files,
                    "total_lines": total_lines,
                    "code_checksum": code_checksum,
                    "swagger_spec": swagger_dict,
                    "source": args.repo_url or args.directory,
                }
            )

            if not version_id:
                logger.error("❌ Ошибка при сохранении версии")
                return False

            logger.info(f"✅ Версия сохранена: {version_id}")

            # ШАГ 5: Генерировать HTML документацию
            logger.info("📄 Генерирую HTML документацию...")
            html_generator = HTMLGenerator(swagger_dict)
            html_content = html_generator.generate()

            # Сохранить HTML
            html_file = self.output_dir / "api-docs.html"
            with open(html_file, "w", encoding="utf-8") as f:
                f.write(html_content)

            # Сохранить Swagger JSON
            swagger_file = self.output_dir / "swagger.json"
            with open(swagger_file, "w", encoding="utf-8") as f:
                json.dump(swagger_dict, f, indent=2, ensure_ascii=False)

            # Сохранить metadata
            metadata_file = self.output_dir / "metadata.json"
            with open(metadata_file, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "version_id": version_id,
                        "endpoints_count": len(endpoints),
                        "files_analyzed": total_files,
                        "lines_of_code": total_lines,
                        "code_checksum": code_checksum,
                    },
                    f,
                    indent=2,
                    ensure_ascii=False
                )

            logger.info(f"✅ HTML документация: {html_file}")
            logger.info(f"✅ Swagger JSON: {swagger_file}")
            logger.info(f"✅ Метаданные: {metadata_file}")
            logger.info("=" * 70)

            return True

        except Exception as e:
            logger.error(f"❌ Ошибка при анализе: {e}", exc_info=True)
            return False

    # ════════════════════════════════════════════════════════════════════════
    # КОМАНДА 2: Обновить HTML на конкретную версию
    # ════════════════════════════════════════════════════════════════════════
    def cmd_use_version(self, args) -> bool:
        """
        Обновить HTML документацию на основе конкретной версии API

        Использование:
          python -m src.api.cli --version v20260107_194456 --output-dir ./api-docs
        """
        try:
            logger.info("=" * 70)
            logger.info(f"📌 ОБНОВЛЕНИЕ HTML НА ВЕРСИЮ: {args.use_version}")
            logger.info("=" * 70)

            logger.info(f"📂 Загружаю версию: {args.use_version}")
            version_data = self.storage.get_version(args.use_version)

            if not version_data:
                logger.error(f"❌ Версия не найдена: {args.use_version}")
                logger.error("Доступные версии:")
                self.cmd_list_versions(args)
                return False

            logger.info("✅ Версия загружена")

            swagger_dict = version_data.get("metadata", {}).get("swagger_spec")
            if not swagger_dict:
                logger.info("⚠️ Swagger спец не найден в версии, восстанавливаю...")

                endpoints = version_data.get("endpoints", [])
                swagger_generator = SwaggerGenerator(endpoints)
                swagger_dict = swagger_generator.generate(
                    title=f"API v{version_data.get('version')}",
                    version=version_data.get("version", "1.0.0"),
                    description=f"API version: {version_data.get('version')}"
                )

            logger.info("📄 Генерирую HTML документацию...")
            html_generator = HTMLGenerator(swagger_dict)
            html_content = html_generator.generate()

            output_dir = Path(args.output_dir or self.output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)

            html_file = output_dir / "api-docs.html"
            with open(html_file, "w", encoding="utf-8") as f:
                f.write(html_content)

            swagger_file = output_dir / "swagger.json"
            with open(swagger_file, "w", encoding="utf-8") as f:
                json.dump(swagger_dict, f, indent=2, ensure_ascii=False)

            metadata_file = output_dir / "metadata.json"
            with open(metadata_file, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "version_id": args.use_version,
                        "endpoints_count": version_data.get("endpoints_count", 0),
                        "timestamp": version_data.get("timestamp"),
                        "message": version_data.get("message"),
                    },
                    f,
                    indent=2,
                    ensure_ascii=False
                )

            logger.info(f"✅ HTML документация: {html_file}")
            logger.info(f"✅ Swagger JSON: {swagger_file}")
            logger.info(f"✅ Метаданные: {metadata_file}")
            logger.info("=" * 70)

            return True

        except Exception as e:
            logger.error(f"❌ Ошибка при обновлении HTML: {e}", exc_info=True)
            return False

    # ════════════════════════════════════════════════════════════════════════
    # КОМАНДА 3: Показать все версии
    # ════════════════════════════════════════════════════════════════════════
    def cmd_list_versions(self, args):
        """Показать все сохранённые версии"""
        logger.info("=" * 100)
        logger.info("📋 ВСЕ ВЕРСИИ API")
        logger.info("=" * 100)

        versions = self.storage.get_all_versions()
        if not versions:
            logger.info("⚠️ Нет сохранённых версий")
            return

        for i, version in enumerate(versions, 1):
            version_data = self.storage.get_version(version)
            if version_data:
                endpoints_count = version_data.get("endpoints_count", 0)
                timestamp = version_data.get("timestamp", "N/A")
                logger.info(f"{i}. {version:30} | {endpoints_count:3} endpoints | {timestamp}")

        logger.info("=" * 100)

    # ════════════════════════════════════════════════════════════════════════
    # КОМАНДА 4: Показать информацию о версии
    # ════════════════════════════════════════════════════════════════════════
    def cmd_show_version(self, args):
        """Показать информацию о конкретной версии"""
        version_data = self.storage.get_version(args.show_version)
        if not version_data:
            logger.error(f"❌ Версия не найдена: {args.show_version}")
            return

        logger.info("=" * 100)
        logger.info(f"📋 ВЕРСИЯ: {version_data.get('version')}")
        logger.info("=" * 100)

        logger.info(f"Timestamp: {version_data.get('timestamp')}")
        logger.info(f"Message: {version_data.get('message')}")
        logger.info(f"Author: {version_data.get('author')}")
        logger.info(f"Endpoints: {version_data.get('endpoints_count')}")

        logger.info("")
        logger.info("📋 ENDPOINTS:")
        logger.info("-" * 100)

        for i, ep in enumerate(version_data.get("endpoints", []), 1):
            method = ep.get("method", "N/A")
            path = ep.get("path", "N/A")
            handler = ep.get("handler_name", "N/A")
            logger.info(f"{i:2}. {method:6} {path:40} → {handler}")

        logger.info("=" * 100)

    # ════════════════════════════════════════════════════════════════════════
    # КОМАНДА 5: Сравнить две версии
    # ════════════════════════════════════════════════════════════════════════
    def cmd_compare_versions(self, args):
        """Сравнить две версии"""
        result = self.storage.compare_versions(args.compare_versions[0], args.compare_versions[1])
        if "error" in result:
            logger.error(f"❌ {result['error']}")
            return

        logger.info("=" * 100)
        logger.info("📊 СРАВНЕНИЕ ВЕРСИЙ")
        logger.info("=" * 100)

        logger.info(f"Версия 1: {result['version1']}")
        logger.info(f"Версия 2: {result['version2']}")
        logger.info("")

        logger.info(f"➕ Добавлено: {result['added_count']} endpoints")
        logger.info(f"➖ Удалено: {result['deleted_count']} endpoints")
        logger.info(f"✏️ Изменено: {result['modified_count']} endpoints")
        logger.info("")

        if result.get("added"):
            logger.info("➕ ДОБАВЛЕННЫЕ ENDPOINTS:")
            for ep in result["added"]:
                logger.info(f" + {ep.get('method', 'N/A'):6} {ep.get('path', 'N/A')}")

        if result.get("deleted"):
            logger.info("➖ УДАЛЁННЫЕ ENDPOINTS:")
            for ep in result["deleted"]:
                logger.info(f" - {ep.get('method', 'N/A'):6} {ep.get('path', 'N/A')}")

        logger.info("=" * 100)

    # ════════════════════════════════════════════════════════════════════════
    # ВСПОМОГАТЕЛЬНЫЕ МЕТОДЫ
    # ════════════════════════════════════════════════════════════════════════
    def _fetch_from_github(self, args) -> dict:
        """Получить Go файлы из GitHub репозитория"""
        github_token = args.github_token or os.environ.get("GITHUB_TOKEN")

        if github_token:
            logger.info("🔑 Используется GitHub token (авторизованный доступ)")
        else:
            logger.info("⚠️ GitHub token не указан (60 запросов/час лимит)")

        fetcher = GitHubFetcher(github_token=github_token)

        try:
            rate_limit = fetcher.get_rate_limit()
            if rate_limit:
                import time
                reset_in = (rate_limit["reset"] - time.time()) / 60
                logger.info(
                    f"📊 Rate limit: {rate_limit['remaining']}/{rate_limit['limit']} "
                    f"(обновится через {reset_in:.0f} минут)"
                )
        except Exception:
            logger.debug("⚠️ Не удалось получить информацию о rate limit")

        branch = args.branch or "main"
        logger.info(f"📦 Получаю репозиторий: {args.repo_url} (ветка: {branch})")

        try:
            return fetcher.fetch_repository(args.repo_url, branch=branch)
        except ValueError as e:
            logger.error(f"❌ Ошибка при парсе URL: {e}")
            sys.exit(1)
        except Exception as e:
            logger.error(f"❌ Ошибка при получении репозитория: {e}")
            sys.exit(1)


def main():
    """Главная функция CLI"""
    parser = argparse.ArgumentParser(
        description="🚀 API Documentation Generator - анализ Go REST API с версионированием",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
ПРИМЕРЫ:

1️⃣ Анализировать и сохранить версию:
python -m src.api.cli --analyze --repo-url owner/repo
python -m src.api.cli --analyze --directory ./my-go-project

2️⃣ Обновить HTML на конкретную версию:
python -m src.api.cli --version v20260107_194456
python -m src.api.cli --version v20260107_194456 --output-dir ./docs

3️⃣ Показать все версии:
python -m src.api.cli --list-versions

4️⃣ Показать информацию о версии:
python -m src.api.cli --show-version v20260107_194456

5️⃣ Сравнить две версии:
python -m src.api.cli --compare-versions v20260107_194456 v20260107_195230

ПЕРЕМЕННЫЕ ОКРУЖЕНИЯ:
GITHUB_TOKEN - GitHub Personal Access Token (для приватных репозиториев)
"""
    )

    # Глобальные аргументы
    parser.add_argument(
        "--data-dir",
        default="./api-docs",
        help="Директория для хранения версий (по умолчанию: ./api-docs)"
    )
    parser.add_argument(
        "--output-dir",
        default="./api-docs",
        help="Директория для вывода HTML и JSON (по умолчанию: ./api-docs)"
    )
    parser.add_argument(
        "--project-name",
        default="REST API",
        help="Название проекта"
    )

    # Команды
    parser.add_argument(
        "--analyze",
        action="store_true",
        help="Анализировать и сохранить новую версию API"
    )
    parser.add_argument(
        "--version",
        dest="use_version",
        metavar="VERSION_ID",
        help="Обновить HTML на конкретную версию (например, v20260107_194456)"
    )
    parser.add_argument(
        "--list-versions",
        action="store_true",
        help="Показать все сохранённые версии"
    )
    parser.add_argument(
        "--show-version",
        metavar="VERSION_ID",
        help="Показать информацию о версии"
    )
    parser.add_argument(
        "--compare-versions",
        nargs=2,
        metavar=("VERSION_1", "VERSION_2"),
        help="Сравнить две версии"
    )

    # Опции для анализа
    parser.add_argument(
        "--repo-url",
        help="GitHub URL репозитория (например, owner/repo)"
    )
    parser.add_argument(
        "--directory",
        "-d",
        help="Локальная директория для анализа"
    )
    parser.add_argument(
        "--branch",
        default="main",
        help="Git ветка (по умолчанию: main)"
    )
    parser.add_argument(
        "--github-token",
        help="GitHub Personal Access Token (или GITHUB_TOKEN env var)"
    )
    parser.add_argument(
        "--message",
        "-m",
        help="Сообщение о версии"
    )
    parser.add_argument(
        "--author",
        default="system",
        help="Автор анализа"
    )

    args = parser.parse_args()

    cli = CLIAnalyzer(
        data_dir=args.data_dir,
        output_dir=args.output_dir
    )

    if args.analyze:
        success = cli.cmd_analyze(args)
        sys.exit(0 if success else 1)
    elif args.use_version:
        success = cli.cmd_use_version(args)
        sys.exit(0 if success else 1)
    elif args.list_versions:
        cli.cmd_list_versions(args)
    elif args.show_version:
        cli.cmd_show_version(args)
    elif args.compare_versions:
        cli.cmd_compare_versions(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
