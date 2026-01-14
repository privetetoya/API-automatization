"""
src/core/storage.py - Version control and storage system

Manages:
- API version history with semantic versioning
- JSON storage for versions
- Current API state
- Changelog
- Rollback capability
"""

import os
import json
import logging
from typing import List, Optional, Dict, Any
from pathlib import Path
from datetime import datetime
import yaml

logger = logging.getLogger(__name__)


class VersionStorage:
    """Manages API version history and storage"""

    def __init__(self, storage_path: str = "./api-docs"):
        """
        Initialize storage system

        Args:
            storage_path: Path to storage directory
        """
        self.storage_path = Path(storage_path)
        self.versions_dir = self.storage_path / "versions"
        self.current_file = self.storage_path / "current.json"
        self.changelog_file = self.storage_path / "changelog.json"
        self.metadata_file = self.storage_path / "metadata.json"

        # Create directories
        self.storage_path.mkdir(exist_ok=True)
        self.versions_dir.mkdir(exist_ok=True)

        logger.info(f"📁 Storage initialized at: {self.storage_path}")

    def save_version(
        self,
        endpoints: List,
        version: Optional[str] = None,
        message: str = "",
        author: str = "system",
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """
        Save API version

        Args:
            endpoints: List of endpoints (Endpoint objects or dicts)
            version: Version string (auto-generated if None)
            message: Version message
            author: Author of changes
            metadata: Additional metadata

        Returns:
            Version ID string or None
        """
        try:
            # Generate version if not provided
            if not version:
                version = self._generate_version_id()

            # Convert endpoints to dict if needed
            endpoints_data = []
            for ep in endpoints:
                if hasattr(ep, 'to_dict'):
                    endpoints_data.append(ep.to_dict())
                elif isinstance(ep, dict):
                    endpoints_data.append(ep)
                else:
                    # Convert object to dict
                    endpoints_data.append(vars(ep))

            # Prepare version data
            version_data = {
                'version': version,
                'timestamp': datetime.utcnow().isoformat(),
                'endpoints_count': len(endpoints_data),
                'endpoints': endpoints_data,
                'message': message,
                'author': author,
                'metadata': metadata or {},
            }

            # Save as JSON
            json_file = self.versions_dir / f"{version}.json"
            with open(json_file, 'w', encoding='utf-8') as f:
                json.dump(version_data, f, indent=2, ensure_ascii=False)

            # Also save as YAML for better readability
            yaml_file = self.versions_dir / f"{version}.yaml"
            with open(yaml_file, 'w', encoding='utf-8') as f:
                yaml.dump(version_data, f, default_flow_style=False, allow_unicode=True)

            # Update current
            self._save_current(version, endpoints_data)

            logger.info(f"✅ Saved version: {version}")
            logger.info(f"   JSON: {json_file}")
            logger.info(f"   YAML: {yaml_file}")

            return version

        except Exception as e:
            logger.error(f"❌ Failed to save version: {e}", exc_info=True)
            return None

    def get_version(self, version: str) -> Optional[Dict[str, Any]]:
        """
        Load specific version

        Args:
            version: Version string

        Returns:
            Version data dict or None
        """
        try:
            # Try JSON first
            json_file = self.versions_dir / f"{version}.json"
            if json_file.exists():
                with open(json_file, 'r', encoding='utf-8') as f:
                    return json.load(f)

            # Try YAML
            yaml_file = self.versions_dir / f"{version}.yaml"
            if yaml_file.exists():
                with open(yaml_file, 'r', encoding='utf-8') as f:
                    return yaml.safe_load(f)

            logger.warning(f"⚠️ Version not found: {version}")
            return None

        except Exception as e:
            logger.error(f"❌ Failed to load version {version}: {e}", exc_info=True)
            return None

    def get_current(self) -> Optional[Dict[str, Any]]:
        """Get current API state"""
        try:
            if not self.current_file.exists():
                return None

            with open(self.current_file, 'r', encoding='utf-8') as f:
                return json.load(f)

        except Exception as e:
            logger.error(f"❌ Failed to load current state: {e}")
            return None

    def _save_current(self, version: str, endpoints: List[Dict]):
        """Save current API state"""
        try:
            data = {
                'current_version': version,
                'timestamp': datetime.utcnow().isoformat(),
                'endpoints_count': len(endpoints),
                'endpoints': endpoints,
            }

            with open(self.current_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

        except Exception as e:
            logger.error(f"❌ Failed to save current state: {e}")

    def _generate_version_id(self) -> str:
        """Generate version ID based on timestamp"""
        from datetime import datetime
        now = datetime.utcnow()
        return f"v{now.strftime('%Y%m%d_%H%M%S')}"

    def get_all_versions(self) -> List[str]:
        """Get list of all versions"""
        versions = []
        try:
            # Get JSON versions
            for file in sorted(self.versions_dir.glob("*.json")):
                version = file.stem
                versions.append(version)
        except Exception as e:
            logger.error(f"❌ Failed to list versions: {e}")

        return sorted(set(versions), reverse=True)

    def get_changelog(self) -> List[Dict[str, Any]]:
        """Get changelog"""
        try:
            if not self.changelog_file.exists():
                return []

            with open(self.changelog_file, 'r', encoding='utf-8') as f:
                return json.load(f)

        except Exception as e:
            logger.error(f"❌ Failed to load changelog: {e}")
            return []

    def add_to_changelog(self, change: Dict[str, Any]) -> bool:
        """Add change to changelog"""
        try:
            changelog = self.get_changelog()
            changelog.insert(0, change)  # Add to beginning

            # Keep only last 1000 changes
            changelog = changelog[:1000]

            with open(self.changelog_file, 'w', encoding='utf-8') as f:
                json.dump(changelog, f, indent=2, ensure_ascii=False)

            return True

        except Exception as e:
            logger.error(f"❌ Failed to add to changelog: {e}")
            return False

    def rollback(self, version: str) -> bool:
        """
        Rollback to specific version

        Args:
            version: Version to rollback to

        Returns:
            True if successful
        """
        try:
            api_version = self.get_version(version)
            if not api_version:
                logger.error(f"❌ Version not found: {version}")
                return False

            # Save as current
            self._save_current(version, api_version.get('endpoints', []))

            # Record rollback in changelog
            self.add_to_changelog({
                'type': 'rollback',
                'version': version,
                'timestamp': datetime.utcnow().isoformat(),
            })

            logger.info(f"✅ Rolled back to: {version}")
            return True

        except Exception as e:
            logger.error(f"❌ Rollback failed: {e}")
            return False

    def export_version(self, version: str, format: str = "json") -> Optional[str]:
        """
        Export version to string

        Args:
            version: Version to export
            format: Export format (json, csv, yaml)

        Returns:
            Exported data or None
        """
        try:
            api_version = self.get_version(version)
            if not api_version:
                return None

            if format == "json":
                return json.dumps(api_version, indent=2, ensure_ascii=False)

            elif format == "yaml":
                return yaml.dump(api_version, default_flow_style=False, allow_unicode=True)

            elif format == "csv":
                lines = ["path,method,handler,description"]
                for endpoint in api_version.get('endpoints', []):
                    path = endpoint.get('path', '')
                    method = endpoint.get('method', '')
                    handler = endpoint.get('handler_name', '')
                    description = endpoint.get('description', '')
                    line = f"{path},{method},{handler},{description}"
                    lines.append(line)

                return "\n".join(lines)

            else:
                logger.warning(f"⚠️ Unknown format: {format}")
                return None

        except Exception as e:
            logger.error(f"❌ Export failed: {e}", exc_info=True)
            return None

    def get_version_stats(self) -> Dict[str, Any]:
        """Get storage statistics"""
        try:
            versions = self.get_all_versions()
            total_size = sum(f.stat().st_size for f in self.versions_dir.glob("*.json"))

            return {
                'total_versions': len(versions),
                'latest_version': versions[0] if versions else None,
                'total_size_bytes': total_size,
                'storage_path': str(self.storage_path),
                'versions': versions,
            }

        except Exception as e:
            logger.error(f"❌ Failed to get stats: {e}")
            return {}

    def compare_versions(self, version1: str, version2: str) -> Dict[str, Any]:
        """
        Compare two versions

        Args:
            version1: First version
            version2: Second version

        Returns:
            Comparison results
        """
        v1 = self.get_version(version1)
        v2 = self.get_version(version2)

        if not v1 or not v2:
            return {'error': 'Version not found'}

        # Create endpoint maps by key (method + path)
        endpoints1 = {f"{ep['method']}:{ep['path']}": ep for ep in v1.get('endpoints', [])}
        endpoints2 = {f"{ep['method']}:{ep['path']}": ep for ep in v2.get('endpoints', [])}

        added = [endpoints2[k] for k in endpoints2 if k not in endpoints1]
        deleted = [endpoints1[k] for k in endpoints1 if k not in endpoints2]
        modified = [
            {'old': endpoints1[k], 'new': endpoints2[k]}
            for k in endpoints1.keys() & endpoints2.keys()
            if endpoints1[k] != endpoints2[k]
        ]

        return {
            'version1': version1,
            'version2': version2,
            'added_count': len(added),
            'deleted_count': len(deleted),
            'modified_count': len(modified),
            'added': added,
            'deleted': deleted,
            'modified': modified,
        }


class VersionManager:
    """High-level version management"""

    def __init__(self, storage: VersionStorage):
        self.storage = storage

    def get_next_version(self, version_type: str = "patch") -> str:
        """
        Calculate next version based on semantic versioning

        Args:
            version_type: "major", "minor", or "patch"

        Returns:
            Next version string
        """
        versions = self.storage.get_all_versions()

        if not versions:
            return "v1.0.0"

        latest = versions[0].lstrip('v')
        parts = latest.split('.')

        if len(parts) != 3:
            return "v1.0.0"

        major, minor, patch = int(parts[0]), int(parts[1]), int(parts[2])

        if version_type == "major":
            major += 1
            minor, patch = 0, 0
        elif version_type == "minor":
            minor += 1
            patch = 0
        else:  # patch
            patch += 1

        return f"v{major}.{minor}.{patch}"