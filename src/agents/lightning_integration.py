"""
Agent Lightning Integration for CRM Write Operations.

Provides wrappers around Agent Lightning's emit functions for
reinforcement learning optimization of the CRM write agent.

Agent Lightning allows training/optimization of agents with:
- agl.emit_action(): Record actions taken by the agent
- agl.emit_reward(): Record rewards/feedback for training
- LightningStore: Central hub for traces, resources, and tasks
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Optional
from uuid import uuid4

from ..config import get_config

logger = logging.getLogger(__name__)

# Try to import agentlightning - graceful fallback if not installed
try:
    import agentlightning as agl
    from agentlightning import LightningStore
    AGL_AVAILABLE = True
except ImportError:
    AGL_AVAILABLE = False
    logger.warning(
        "agentlightning not installed. Lightning features disabled. "
        "Install with: pip install agentlightning"
    )


class ActionType(str, Enum):
    """Types of CRM write actions."""
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    CONVERT = "convert"
    BULK_UPDATE = "bulk_update"


class RewardType(str, Enum):
    """Reward signals for RL training."""
    SUCCESS = "success"
    FAILURE = "failure"
    VALIDATION_ERROR = "validation_error"
    USER_ACCEPTED = "user_accepted"
    USER_REJECTED = "user_rejected"


@dataclass
class LightningAction:
    """Structured action record for Lightning training."""
    action_id: str
    action_type: ActionType
    entity_type: str
    entity_id: Optional[str]
    payload: dict
    dry_run: bool
    timestamp: str
    
    def to_dict(self) -> dict:
        return {
            "action_id": self.action_id,
            "action_type": self.action_type.value,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "payload": self.payload,
            "dry_run": self.dry_run,
            "timestamp": self.timestamp,
        }


@dataclass
class LightningReward:
    """Structured reward record for Lightning training."""
    action_id: str
    reward_type: RewardType
    reward_value: float
    success: bool
    affected_rows: int
    validation_passed: bool
    error_message: Optional[str]
    timestamp: str
    
    def to_dict(self) -> dict:
        return {
            "action_id": self.action_id,
            "reward_type": self.reward_type.value,
            "reward_value": self.reward_value,
            "success": self.success,
            "affected_rows": self.affected_rows,
            "validation_passed": self.validation_passed,
            "error_message": self.error_message,
            "timestamp": self.timestamp,
        }


class LightningIntegration:
    """
    Agent Lightning integration for CRM write operations.
    
    Wraps agentlightning's emit functions to record actions and rewards
    for reinforcement learning optimization.
    
    Usage:
        lightning = LightningIntegration()
        
        # Before executing a write
        action_id = await lightning.emit_action(
            action_type=ActionType.UPDATE,
            entity_type="opportunities",
            entity_id="opp-123",
            payload={"stage": "Proposal Sent"},
            dry_run=True,
        )
        
        # After execution completes
        await lightning.emit_reward(
            action_id=action_id,
            success=True,
            affected_rows=1,
            validation_passed=True,
        )
    """
    
    def __init__(self, enabled: Optional[bool] = None):
        config = get_config()
        self.enabled = enabled if enabled is not None else config.lightning_training_enabled
        self._store: Optional[Any] = None
        self._actions: dict[str, LightningAction] = {}  # Track in-flight actions
        
        if self.enabled and AGL_AVAILABLE:
            self._initialize_store()
    
    def _initialize_store(self) -> None:
        """Initialize LightningStore connection."""
        try:
            config = get_config()
            self._store = LightningStore(
                name="crm-lightning-store",
                backend=config.lightning_store_url,
            )
            logger.info(f"LightningStore initialized: {config.lightning_store_url}")
        except Exception as e:
            logger.warning(f"Failed to initialize LightningStore: {e}")
            self._store = None
    
    async def emit_action(
        self,
        action_type: ActionType,
        entity_type: str,
        payload: dict,
        entity_id: Optional[str] = None,
        dry_run: bool = True,
    ) -> str:
        """
        Emit an action to Agent Lightning for training.
        
        Call this BEFORE executing a write operation.
        
        Args:
            action_type: Type of action (create, update, delete, etc.)
            entity_type: CRM entity type (accounts, contacts, etc.)
            payload: The changes/data being written
            entity_id: Target entity ID (None for creates)
            dry_run: Whether this is a preview or actual execution
        
        Returns:
            action_id: Unique ID to correlate with reward
        """
        action_id = str(uuid4())
        timestamp = datetime.utcnow().isoformat()
        
        action = LightningAction(
            action_id=action_id,
            action_type=action_type,
            entity_type=entity_type,
            entity_id=entity_id,
            payload=payload,
            dry_run=dry_run,
            timestamp=timestamp,
        )
        
        # Track for reward correlation
        self._actions[action_id] = action
        
        logger.info(
            f"Lightning: Emitting action {action_id} - "
            f"{action_type.value} on {entity_type}"
        )
        
        if self.enabled and AGL_AVAILABLE:
            try:
                agl.emit_action(
                    action_type=action_type.value,
                    entity=entity_type,
                    entity_id=entity_id,
                    payload=payload,
                    dry_run=dry_run,
                    action_id=action_id,
                )
            except Exception as e:
                logger.warning(f"Failed to emit action to Lightning: {e}")
        
        return action_id
    
    async def emit_reward(
        self,
        action_id: str,
        success: bool,
        affected_rows: int = 0,
        validation_passed: bool = True,
        error_message: Optional[str] = None,
        user_confirmed: Optional[bool] = None,
    ) -> None:
        """
        Emit a reward signal to Agent Lightning for training.
        
        Call this AFTER a write operation completes.
        
        Args:
            action_id: The action_id returned from emit_action
            success: Whether the operation succeeded
            affected_rows: Number of rows affected
            validation_passed: Whether validation checks passed
            error_message: Error message if failed
            user_confirmed: Whether user confirmed (for dry-run → execute flow)
        """
        timestamp = datetime.utcnow().isoformat()
        
        # Determine reward type and value
        if not validation_passed:
            reward_type = RewardType.VALIDATION_ERROR
            reward_value = -0.5  # Penalty for invalid mutations
        elif not success:
            reward_type = RewardType.FAILURE
            reward_value = -1.0  # Penalty for failures
        elif user_confirmed is False:
            reward_type = RewardType.USER_REJECTED
            reward_value = -0.3  # User rejected the preview
        elif user_confirmed is True:
            reward_type = RewardType.USER_ACCEPTED
            reward_value = 1.0  # User accepted and executed
        else:
            reward_type = RewardType.SUCCESS
            reward_value = 0.5 + (0.1 * min(affected_rows, 5))  # Scale with impact
        
        reward = LightningReward(
            action_id=action_id,
            reward_type=reward_type,
            reward_value=reward_value,
            success=success,
            affected_rows=affected_rows,
            validation_passed=validation_passed,
            error_message=error_message,
            timestamp=timestamp,
        )
        
        logger.info(
            f"Lightning: Emitting reward for {action_id} - "
            f"{reward_type.value}, value={reward_value:.2f}"
        )
        
        if self.enabled and AGL_AVAILABLE:
            try:
                agl.emit_reward(
                    action_id=action_id,
                    reward=reward_value,
                    success=success,
                    affected_rows=affected_rows,
                    validation_passed=validation_passed,
                )
            except Exception as e:
                logger.warning(f"Failed to emit reward to Lightning: {e}")
        
        # Clean up tracked action
        self._actions.pop(action_id, None)
    
    def get_pending_actions(self) -> list[LightningAction]:
        """Get list of actions awaiting rewards."""
        return list(self._actions.values())
    
    async def close(self) -> None:
        """Close Lightning store connection."""
        if self._store is not None:
            try:
                # Emit any pending actions as abandoned
                for action_id in list(self._actions.keys()):
                    await self.emit_reward(
                        action_id=action_id,
                        success=False,
                        error_message="Action abandoned",
                    )
            except Exception as e:
                logger.warning(f"Error cleaning up Lightning actions: {e}")


# Singleton instance
_lightning: Optional[LightningIntegration] = None


def get_lightning() -> LightningIntegration:
    """Get the singleton Lightning integration instance."""
    global _lightning
    if _lightning is None:
        _lightning = LightningIntegration()
    return _lightning
