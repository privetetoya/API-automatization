"""
src/core/change_detector.py - Detects and tracks API changes

Compares API versions to identify:
- Added endpoints
- Deleted endpoints
- Modified endpoints
- Parameter changes
- Description changes
"""

import logging
from typing import List, Dict, Any
from datetime import datetime

from .models import Endpoint, Change, ChangeType

logger = logging.getLogger(__name__)


class ChangeDetector:
    """Detects changes between API versions"""
    
    @staticmethod
    def detect_changes(
        previous_endpoints: List[Endpoint],
        current_endpoints: List[Endpoint],
        version: str
    ) -> List[Change]:
        """
        Detect changes between two endpoint lists
        
        Args:
            previous_endpoints: Previous API state
            current_endpoints: Current API state
            version: Version string
            
        Returns:
            List of detected changes
        """
        changes = []
        
        # Create maps for easy lookup
        prev_map = {e.unique_key(): e for e in previous_endpoints}
        curr_map = {e.unique_key(): e for e in current_endpoints}
        
        # Detect added endpoints
        for key, endpoint in curr_map.items():
            if key not in prev_map:
                change = Change(
                    change_type=ChangeType.ENDPOINT_ADDED.value,
                    endpoint_path=endpoint.path,
                    endpoint_method=endpoint.method,
                    version=version,
                    new_value=endpoint,
                    details={'type': 'added', 'endpoint': endpoint.to_dict()},
                )
                changes.append(change)
                logger.info(f"➕ Added: {endpoint.method} {endpoint.path}")
        
        # Detect deleted endpoints
        for key, endpoint in prev_map.items():
            if key not in curr_map:
                change = Change(
                    change_type=ChangeType.ENDPOINT_DELETED.value,
                    endpoint_path=endpoint.path,
                    endpoint_method=endpoint.method,
                    version=version,
                    old_value=endpoint,
                    details={'type': 'deleted', 'endpoint': endpoint.to_dict()},
                )
                changes.append(change)
                logger.info(f"➖ Deleted: {endpoint.method} {endpoint.path}")
        
        # Detect modified endpoints
        for key in prev_map.keys() & curr_map.keys():
            prev_endpoint = prev_map[key]
            curr_endpoint = curr_map[key]
            
            modifications = ChangeDetector._compare_endpoints(prev_endpoint, curr_endpoint)
            
            if modifications:
                change = Change(
                    change_type=ChangeType.ENDPOINT_MODIFIED.value,
                    endpoint_path=curr_endpoint.path,
                    endpoint_method=curr_endpoint.method,
                    version=version,
                    old_value=prev_endpoint,
                    new_value=curr_endpoint,
                    details=modifications,
                )
                changes.append(change)
                logger.info(f"✏️  Modified: {curr_endpoint.method} {curr_endpoint.path} ({len(modifications)} changes)")
        
        logger.info(f"🔍 Detected {len(changes)} changes for version {version}")
        return changes
    
    @staticmethod
    def _compare_endpoints(prev: Endpoint, curr: Endpoint) -> Dict[str, Any]:
        """
        Compare two endpoints and find differences
        
        Args:
            prev: Previous endpoint
            curr: Current endpoint
            
        Returns:
            Dictionary of changes
        """
        changes = {}
        
        # Check description
        if prev.description != curr.description:
            changes['description'] = {
                'old': prev.description,
                'new': curr.description,
            }
        
        # Check parameters
        prev_params = {p.name: p for p in prev.parameters}
        curr_params = {p.name: p for p in curr.parameters}
        
        # Added parameters
        added_params = set(curr_params.keys()) - set(prev_params.keys())
        if added_params:
            changes['parameters_added'] = [
                curr_params[p].to_dict() for p in added_params
            ]
        
        # Removed parameters
        removed_params = set(prev_params.keys()) - set(curr_params.keys())
        if removed_params:
            changes['parameters_removed'] = [
                prev_params[p].to_dict() for p in removed_params
            ]
        
        # Modified parameters
        modified_params = {}
        for param_name in prev_params.keys() & curr_params.keys():
            prev_param = prev_params[param_name]
            curr_param = curr_params[param_name]
            
            if prev_param.to_dict() != curr_param.to_dict():
                modified_params[param_name] = {
                    'old': prev_param.to_dict(),
                    'new': curr_param.to_dict(),
                }
        
        if modified_params:
            changes['parameters_modified'] = modified_params
        
        # Check responses
        prev_responses = {r.status_code: r for r in prev.responses}
        curr_responses = {r.status_code: r for r in curr.responses}
        
        if prev_responses != curr_responses:
            changes['responses'] = {
                'old': [r.to_dict() for r in prev.responses],
                'new': [r.to_dict() for r in curr.responses],
            }
        
        # Check status
        if prev.status != curr.status:
            changes['status'] = {
                'old': prev.status,
                'new': curr.status,
            }
        
        return changes
    
    @staticmethod
    def mark_status(endpoint: Endpoint, status: str):
        """
        Mark endpoint with status
        
        Args:
            endpoint: Endpoint to mark
            status: Status (active, deprecated, deleted)
        """
        endpoint.status = status
        endpoint.last_modified = datetime.utcnow().isoformat()
    
    @staticmethod
    def generate_summary(changes: List[Change]) -> Dict[str, Any]:
        """
        Generate summary of changes
        
        Args:
            changes: List of changes
            
        Returns:
            Summary dictionary
        """
        added = [c for c in changes if c.change_type == ChangeType.ENDPOINT_ADDED.value]
        deleted = [c for c in changes if c.change_type == ChangeType.ENDPOINT_DELETED.value]
        modified = [c for c in changes if c.change_type == ChangeType.ENDPOINT_MODIFIED.value]
        
        return {
            'total_changes': len(changes),
            'added_count': len(added),
            'deleted_count': len(deleted),
            'modified_count': len(modified),
            'added': [{'path': c.endpoint_path, 'method': c.endpoint_method} for c in added],
            'deleted': [{'path': c.endpoint_path, 'method': c.endpoint_method} for c in deleted],
            'modified': [
                {'path': c.endpoint_path, 'method': c.endpoint_method, 'changes': list(c.details.keys())}
                for c in modified
            ],
        }


class ChangeFormatter:
    """Formats changes for display"""
    
    @staticmethod
    def format_change(change: Change) -> str:
        """Format single change as string"""
        
        if change.change_type == ChangeType.ENDPOINT_ADDED.value:
            return f"➕ Added: {change.endpoint_method} {change.endpoint_path}"
        
        elif change.change_type == ChangeType.ENDPOINT_DELETED.value:
            return f"➖ Deleted: {change.endpoint_method} {change.endpoint_path}"
        
        elif change.change_type == ChangeType.ENDPOINT_MODIFIED.value:
            changes_desc = ", ".join(change.details.keys())
            return f"✏️  Modified: {change.endpoint_method} {change.endpoint_path} ({changes_desc})"
        
        return f"❓ Unknown: {change.change_type}"
    
    @staticmethod
    def format_changes_list(changes: List[Change]) -> str:
        """Format list of changes as string"""
        if not changes:
            return "No changes"
        
        lines = []
        for change in changes:
            lines.append(ChangeFormatter.format_change(change))
        
        return "\n".join(lines)
    
    @staticmethod
    def format_changelog(changes: List[Change]) -> Dict[str, Any]:
        """Format changes for changelog"""
        summary = ChangeDetector.generate_summary(changes)
        
        return {
            'timestamp': datetime.utcnow().isoformat(),
            'summary': summary,
            'details': [
                {
                    'type': c.change_type,
                    'endpoint': f"{c.endpoint_method} {c.endpoint_path}",
                    'changes': c.details,
                }
                for c in changes
            ],
        }
