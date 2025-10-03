"""HAProxy configuration management"""
from jinja2 import Template
from pathlib import Path
from typing import Dict, List
from controller.models import Worker
from controller.config import config
from controller.state import state_manager
from controller.docker_manager import docker_manager
import logging

logger = logging.getLogger(__name__)


class HAProxyManager:
    def __init__(self):
        self.template_path = Path(config.HAPROXY_TEMPLATE)
        self.config_path = Path(config.HAPROXY_CONFIG)

    async def render_config(self):
        """Render HAProxy configuration from template"""
        try:
            # Read template
            if not self.template_path.exists():
                raise Exception(f"RENDER_FAIL: Template not found at {self.template_path}")

            with open(self.template_path, 'r') as f:
                template_content = f.read()

            # Get current state
            workers = await state_manager.get_workers()
            user_map = await state_manager.get_user_map()

            # Group workers by country
            backends: Dict[str, List[Worker]] = {}
            for worker in workers:
                if worker.cc not in backends:
                    backends[worker.cc] = []
                backends[worker.cc].append(worker)

            # Get unique country codes
            countries = list(set(w.cc for w in workers))

            # Render template
            template = Template(template_content)
            rendered = template.render(
                user_map=user_map,
                countries=countries,
                backends=backends,
                all_workers=workers
            )

            # Write config
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.config_path, 'w') as f:
                f.write(rendered)

            logger.info(f"HAProxy config rendered to {self.config_path}")

        except Exception as e:
            logger.error(f"Failed to render HAProxy config: {e}")
            raise Exception(f"RENDER_FAIL: {str(e)}")

    async def reload(self):
        """Render config and reload HAProxy"""
        await self.render_config()
        await docker_manager.reload_haproxy()


# Global instance
haproxy_manager = HAProxyManager()
