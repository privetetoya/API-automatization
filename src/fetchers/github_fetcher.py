"""
src/fetchers/github_fetcher.py - GitHub API Repository Fetcher

Fetches Go source files directly from GitHub repositories using GitHub REST API v3.
No git clone required. Safe, fast, and bandwidth-efficient.
"""

import re
import logging
import base64
from typing import Dict, Optional, List
from dataclasses import dataclass
from urllib.parse import urlparse

try:
    import requests
except ImportError:
    requests = None

logger = logging.getLogger(__name__)


@dataclass
class GitHubRepoInfo:
    """GitHub repository information"""
    owner: str
    repo: str
    branch: str = "main"
    
    @property
    def api_base(self) -> str:
        """Base URL for GitHub API"""
        return f"https://api.github.com/repos/{self.owner}/{self.repo}"


class GitHubFetcher:
    """Fetches Go files from GitHub repositories via REST API"""
    
    def __init__(self, github_token: Optional[str] = None):
        """
        Initialize GitHub fetcher
        
        Args:
            github_token: GitHub Personal Access Token (optional)
                         Without token: 60 requests/hour
                         With token: 5000 requests/hour
        """
        if requests is None:
            raise ImportError(
                "⚠️  'requests' library required for GitHub API\n"
                "Install with: pip install requests"
            )
        
        self.github_token = github_token
        self.session = requests.Session()
        
        if github_token:
            self.session.headers.update({
                'Authorization': f'token {github_token}'
            })
        
        self.session.headers.update({
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'go-api-docs'
        })
        
        logger.info("✅ GitHubFetcher initialized")
    
    def fetch_repository(
        self,
        repo_url: str,
        branch: str = "main"
    ) -> Dict[str, str]:
        """
        Fetch all Go files from a GitHub repository
        
        Args:
            repo_url: Repository URL or owner/repo
                     Examples:
                       - golang/go
                       - https://github.com/golang/go
                       - git@github.com:golang/go.git
            branch: Branch name (default: main)
                   Falls back to 'master' if 'main' doesn't exist
        
        Returns:
            Dictionary mapping file paths to file contents
            Example:
            {
                'cmd/main.go': 'package main\n...',
                'internal/handlers.go': 'package handlers\n...',
            }
        
        Raises:
            ValueError: If URL format is invalid
            requests.RequestException: If API request fails
        """
        
        # Parse repository URL
        repo_info = self.parse_repo_url(repo_url, branch)
        
        logger.info(
            f"📦 Fetching repository: {repo_info.owner}/{repo_info.repo} "
            f"(branch: {repo_info.branch})"
        )
        
        # Try specified branch, fall back to master if not found
        try:
            go_files = self._get_go_files(repo_info)
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404 and repo_info.branch == "main":
                logger.info("⚠️  Branch 'main' not found, trying 'master'...")
                repo_info.branch = "master"
                go_files = self._get_go_files(repo_info)
            else:
                raise
        
        logger.info(f"✅ Successfully fetched {len(go_files)} Go files")
        return go_files
    
    @staticmethod
    def parse_repo_url(repo_url: str, branch: str = "main") -> GitHubRepoInfo:
        """
        Parse various GitHub repository URL formats
        
        Supports:
        - owner/repo
        - https://github.com/owner/repo
        - https://github.com/owner/repo.git
        - git@github.com:owner/repo.git
        
        Args:
            repo_url: Repository URL in any format
            branch: Branch name
        
        Returns:
            GitHubRepoInfo with parsed owner and repo
        
        Raises:
            ValueError: If URL format is invalid
        """
        
        # Already in owner/repo format
        if '/' in repo_url and '://' not in repo_url and '@' not in repo_url:
            parts = repo_url.strip().split('/')
            if len(parts) == 2:
                return GitHubRepoInfo(owner=parts[0], repo=parts[1], branch=branch)
        
        # HTTPS URL: https://github.com/owner/repo or https://github.com/owner/repo.git
        if repo_url.startswith('https://'):
            parsed = urlparse(repo_url)
            if parsed.netloc == 'github.com':
                path_parts = [p for p in parsed.path.strip('/').split('/') if p]
                if len(path_parts) >= 2:
                    owner = path_parts[0]
                    repo = path_parts[1].replace('.git', '')
                    return GitHubRepoInfo(owner=owner, repo=repo, branch=branch)
        
        # SSH URL: git@github.com:owner/repo.git
        if repo_url.startswith('git@github.com:'):
            path = repo_url.replace('git@github.com:', '').replace('.git', '')
            parts = path.split('/')
            if len(parts) == 2:
                return GitHubRepoInfo(owner=parts[0], repo=parts[1], branch=branch)
        
        raise ValueError(
            f"Invalid GitHub repository URL: {repo_url}\n"
            f"Supported formats:\n"
            f"  - owner/repo\n"
            f"  - https://github.com/owner/repo\n"
            f"  - git@github.com:owner/repo.git"
        )
    
    def _get_go_files(self, repo_info: GitHubRepoInfo) -> Dict[str, str]:
        """
        Get all Go files from repository
        
        Process:
        1. Get repository tree (recursive)
        2. Filter only .go files (blobs)
        3. Download content for each file
        
        Args:
            repo_info: GitHub repository information
        
        Returns:
            Dictionary mapping file paths to contents
        """
        
        # Step 1: Get all .go file paths
        logger.info("📋 Fetching Go file paths...")
        go_file_paths = self._get_go_files_paths(repo_info)
        
        if not go_file_paths:
            logger.warning(f"⚠️  No Go files found in {repo_info.owner}/{repo_info.repo}")
            return {}
        
        logger.info(f"   Found {len(go_file_paths)} Go files")
        
        # Step 2: Download content for each file
        logger.info("📥 Downloading Go files...")
        go_files = {}
        
        for i, file_path in enumerate(go_file_paths, 1):
            try:
                content = self._get_file_content(repo_info, file_path)
                go_files[file_path] = content
                logger.debug(f"   [{i}/{len(go_file_paths)}] ✅ {file_path}")
            except Exception as e:
                logger.warning(f"   [{i}/{len(go_file_paths)}] ⚠️  {file_path}: {e}")
        
        return go_files
    
    def _get_go_files_paths(self, repo_info: GitHubRepoInfo) -> List[str]:
        """
        Get list of all .go file paths using Git Tree API
        
        Uses: GET /repos/OWNER/REPO/git/trees/BRANCH?recursive=1
        
        Filters:
        - type == "blob" (files, not directories)
        - path.endswith(".go")
        
        Excludes:
        - vendor/ (vendored dependencies)
        - node_modules/ (npm dependencies)
        - .git/ (git metadata)
        
        Args:
            repo_info: GitHub repository information
        
        Returns:
            List of .go file paths
        
        Raises:
            requests.RequestException: If API request fails
        """
        
        url = f"{repo_info.api_base}/git/trees/{repo_info.branch}?recursive=1"
        
        try:
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
        except requests.exceptions.Timeout:
            raise requests.RequestException(f"Timeout fetching tree from {url}")
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                raise ValueError(
                    f"Repository or branch not found: "
                    f"{repo_info.owner}/{repo_info.repo} (branch: {repo_info.branch})"
                )
            raise
        
        data = response.json()
        
        # Filter: only .go files (blobs)
        go_files = []
        exclude_patterns = ['vendor/', 'node_modules/', '.git/', 'venv/', '__pycache__/']
        
        for item in data.get('tree', []):
            # Only files (type == "blob"), not directories
            if item.get('type') != 'blob':
                continue
            
            path = item.get('path', '')
            
            # Only .go files
            if not path.endswith('.go'):
                continue
            
            # Exclude vendor, node_modules, etc.
            if any(path.startswith(pattern) for pattern in exclude_patterns):
                continue
            
            go_files.append(path)
        
        return sorted(go_files)
    
    def _get_file_content(self, repo_info: GitHubRepoInfo, file_path: str) -> str:
        """
        Download file content from GitHub
        
        Uses: GET /repos/OWNER/REPO/contents/PATH?ref=BRANCH
        Returns base64-encoded content which we decode to UTF-8
        
        Args:
            repo_info: GitHub repository information
            file_path: Path to file in repository
        
        Returns:
            File content as string
        
        Raises:
            requests.RequestException: If API request fails
        """
        
        url = f"{repo_info.api_base}/contents/{file_path}?ref={repo_info.branch}"
        
        try:
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
        except requests.exceptions.Timeout:
            raise requests.RequestException(f"Timeout fetching {file_path}")
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                raise FileNotFoundError(f"File not found: {file_path}")
            raise
        
        data = response.json()
        
        # GitHub returns content as base64-encoded
        if 'content' not in data:
            raise ValueError(f"No content in response for {file_path}")
        
        # Decode base64
        try:
            content_base64 = data['content'].replace('\n', '')
            content_bytes = base64.b64decode(content_base64)
            content = content_bytes.decode('utf-8')
            return content
        except Exception as e:
            raise ValueError(f"Failed to decode content for {file_path}: {e}")
    
    def get_rate_limit(self) -> Optional[Dict]:
        """
        Check GitHub API rate limit
        
        Returns:
            Dictionary with rate limit info:
            {
                'limit': 5000,          # or 60 without token
                'remaining': 4999,
                'reset': 1234567890     # Unix timestamp
            }
        """
        try:
            response = self.session.get(
                "https://api.github.com/rate_limit",
                timeout=5
            )
            response.raise_for_status()
            data = response.json()
            return data['resources']['core']
        except Exception as e:
            logger.warning(f"⚠️  Failed to check rate limit: {e}")
            return None


class LocalFetcher:
    """Fallback fetcher for local directory analysis (backward compatibility)"""
    
    @staticmethod
    def fetch_directory(directory_path: str) -> Dict[str, str]:
        """
        Fetch Go files from local directory
        
        Args:
            directory_path: Path to local directory
        
        Returns:
            Dictionary mapping file paths to contents
        """
        import os
        
        go_files = {}
        exclude_dirs = ['vendor', 'node_modules', '.git', '.venv', '__pycache__', 'tests']
        
        logger.info(f"📁 Scanning local directory: {directory_path}")
        
        for root, dirs, files in os.walk(directory_path):
            # Filter excluded directories
            dirs[:] = [d for d in dirs if d not in exclude_dirs and not d.startswith('.')]
            
            for file in files:
                if not file.endswith('.go'):
                    continue
                
                if file.endswith('_test.go'):
                    continue
                
                file_path = os.path.join(root, file)
                relative_path = os.path.relpath(file_path, directory_path)
                
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                    go_files[relative_path] = content
                    logger.debug(f"  ✅ {relative_path}")
                except Exception as e:
                    logger.warning(f"  ⚠️  {relative_path}: {e}")
        
        logger.info(f"✅ Loaded {len(go_files)} Go files from local directory")
        return go_files