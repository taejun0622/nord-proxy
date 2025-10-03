"""State management for workers and user mappings"""
import json
import asyncio
from typing import List, Dict, Optional
from pathlib import Path
from controller.models import Worker
from controller.config import config


class StateManager:
    def __init__(self):
        self.state_file = Path(config.STATE_FILE)
        self.lock = asyncio.Lock()
        self._ensure_state_file()

    def _ensure_state_file(self):
        """Ensure state file exists with initial structure"""
        if not self.state_file.exists():
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            self._write_state({"workers": [], "user_map": {}})

    def _read_state(self) -> Dict:
        """Read state from file"""
        try:
            with open(self.state_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            return {"workers": [], "user_map": {}}

    def _write_state(self, state: Dict):
        """Write state to file"""
        with open(self.state_file, 'w') as f:
            json.dump(state, f, indent=2)

    async def get_workers(self) -> List[Worker]:
        """Get all workers"""
        async with self.lock:
            state = self._read_state()
            return [Worker(**w) for w in state.get("workers", [])]

    async def get_worker(self, name: str) -> Optional[Worker]:
        """Get a specific worker by name"""
        workers = await self.get_workers()
        for w in workers:
            if w.name == name:
                return w
        return None

    async def get_workers_by_cc(self, cc: str) -> List[Worker]:
        """Get workers for a specific country code"""
        workers = await self.get_workers()
        return [w for w in workers if w.cc == cc]

    async def add_worker(self, worker: Worker):
        """Add a new worker"""
        async with self.lock:
            state = self._read_state()
            # Remove if exists (update)
            state["workers"] = [w for w in state["workers"] if w["name"] != worker.name]
            # Add new
            state["workers"].append(worker.dict())
            self._write_state(state)

    async def remove_worker(self, name: str):
        """Remove a worker"""
        async with self.lock:
            state = self._read_state()
            state["workers"] = [w for w in state["workers"] if w["name"] != name]
            self._write_state(state)

    async def update_worker(self, name: str, **kwargs):
        """Update worker properties"""
        async with self.lock:
            state = self._read_state()
            for w in state["workers"]:
                if w["name"] == name:
                    w.update(kwargs)
                    break
            self._write_state(state)

    async def get_user_map(self) -> Dict[str, str]:
        """Get user -> country code mapping"""
        async with self.lock:
            state = self._read_state()
            return state.get("user_map", {})

    async def set_user_mapping(self, user: str, cc: str):
        """Set user -> country code mapping"""
        async with self.lock:
            state = self._read_state()
            if "user_map" not in state:
                state["user_map"] = {}
            state["user_map"][user] = cc
            self._write_state(state)

    async def remove_user_mapping(self, user: str):
        """Remove user mapping"""
        async with self.lock:
            state = self._read_state()
            if "user_map" in state and user in state["user_map"]:
                del state["user_map"][user]
                self._write_state(state)

    async def get_summary(self) -> Dict[str, int]:
        """Get worker count summary by country"""
        workers = await self.get_workers()
        summary = {}
        for w in workers:
            summary[w.cc] = summary.get(w.cc, 0) + 1
        return summary


# Global instance
state_manager = StateManager()
