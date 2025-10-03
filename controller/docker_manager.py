"""Docker container management for gluetun workers"""
import docker
import asyncio
from typing import List, Optional
from controller.models import Worker
from controller.config import config
from controller.state import state_manager
import logging

logger = logging.getLogger(__name__)


class DockerManager:
    def __init__(self):
        self._client = None

    @property
    def client(self):
        """Lazy initialization of Docker client"""
        if self._client is None:
            try:
                self._client = docker.from_env()
            except Exception as e:
                logger.error(f"Failed to initialize Docker client: {e}")
                raise

            self._ensure_network()
        return self._client

    def _ensure_network(self):
        """Ensure Docker network exists"""
        try:
            self._client.networks.get(config.DOCKER_NETWORK)
        except docker.errors.NotFound:
            self._client.networks.create(
                config.DOCKER_NETWORK,
                driver="bridge"
            )
            logger.info(f"Created network: {config.DOCKER_NETWORK}")

    def _get_worker_name(self, cc: str, index: int) -> str:
        """Generate worker container name"""
        return f"{config.WORKER_PREFIX}-{cc}-{index}"

    async def _get_container_ip(self, container) -> Optional[str]:
        """Get container IP address from network"""
        await asyncio.to_thread(container.reload)
        networks = container.attrs.get("NetworkSettings", {}).get("Networks", {})
        network_info = networks.get(config.DOCKER_NETWORK, {})
        return network_info.get("IPAddress")

    async def create_worker(self, cc: str, name: Optional[str] = None) -> Worker:
        """Create a new gluetun worker container"""
        logger.info(f"Starting worker creation: {name or 'auto-name'}")

        # Find next available index if name not provided
        if not name:
            workers = await state_manager.get_workers_by_cc(cc)
            indices = []
            for w in workers:
                try:
                    # Extract index from name like "gluetun-us-1"
                    parts = w.name.split('-')
                    if len(parts) >= 3:
                        indices.append(int(parts[-1]))
                except:
                    pass
            next_index = max(indices) + 1 if indices else 1
            name = self._get_worker_name(cc, next_index)

        logger.info(f"Creating worker with name: {name}")

        # Country code mapping (NordVPN uses full country names)
        country_map = {
            "us": "United States",
            "fr": "France",
            "jp": "Japan",
            "de": "Germany",
            "uk": "United Kingdom",
            "ca": "Canada",
            "au": "Australia",
            "kr": "South Korea",
            "nl": "Netherlands",
            "se": "Sweden",
        }

        country_name = country_map.get(cc.lower(), cc)

        # Container environment
        environment = {
            "VPN_SERVICE_PROVIDER": "nordvpn",
            "OPENVPN_USER": config.NORD_USER,
            "OPENVPN_PASSWORD": config.NORD_PASS,
            "SERVER_COUNTRIES": country_name,
            "HTTPPROXY": "on",
            "HTTPPROXY_LISTENING_ADDRESS": f":{config.HTTPPROXY_PORT}",
            "TZ": config.TZ,
        }

        # Create container
        try:
            container = await asyncio.to_thread(
                self.client.containers.run,
                config.WORKER_IMAGE,
                name=name,
                environment=environment,
                cap_add=["NET_ADMIN"],
                devices=["/dev/net/tun"],
                network=config.DOCKER_NETWORK,
                restart_policy={"Name": "unless-stopped"},
                detach=True,
            )
            logger.info(f"Created container: {name}")

            # Wait for container to get IP
            await asyncio.sleep(2)
            ip = await self._get_container_ip(container)

            if not ip:
                raise Exception(f"Failed to get IP for container {name}")

            worker = Worker(
                name=name,
                cc=cc,
                ip=ip,
                port=config.HTTPPROXY_PORT
            )

            await state_manager.add_worker(worker)
            return worker

        except Exception as e:
            logger.error(f"Failed to create worker {name}: {e}")
            # Cleanup if creation failed
            try:
                container = await asyncio.to_thread(self.client.containers.get, name)
                await asyncio.to_thread(container.remove, force=True)
            except:
                pass
            raise Exception(f"DOCKER_ERROR: {str(e)}")

    async def remove_worker(self, name: str):
        """Remove a worker container"""
        try:
            container = await asyncio.to_thread(self.client.containers.get, name)
            await asyncio.to_thread(container.remove, force=True)
            logger.info(f"Removed container: {name}")
            await state_manager.remove_worker(name)
        except docker.errors.NotFound:
            logger.warning(f"Container not found: {name}")
            await state_manager.remove_worker(name)
        except Exception as e:
            logger.error(f"Failed to remove worker {name}: {e}")
            raise Exception(f"DOCKER_ERROR: {str(e)}")

    async def restart_worker(self, name: str) -> Worker:
        """Restart a worker container (for IP rotation)"""
        try:
            container = await asyncio.to_thread(self.client.containers.get, name)
            await asyncio.to_thread(container.restart)
            logger.info(f"Restarted container: {name}")

            # Wait for new IP
            await asyncio.sleep(3)
            ip = await self._get_container_ip(container)

            if not ip:
                raise Exception(f"Failed to get IP after restart for {name}")

            # Get current worker info
            worker = await state_manager.get_worker(name)
            if not worker:
                raise Exception(f"WORKER_NOT_FOUND: {name}")

            # Update IP
            await state_manager.update_worker(name, ip=ip)
            worker.ip = ip

            return worker

        except docker.errors.NotFound:
            raise Exception(f"WORKER_NOT_FOUND: {name}")
        except Exception as e:
            logger.error(f"Failed to restart worker {name}: {e}")
            raise Exception(f"DOCKER_ERROR: {str(e)}")

    async def scale_workers(self, cc: str, replicas: int) -> List[Worker]:
        """Scale workers for a country to target replica count"""
        current_workers = await state_manager.get_workers_by_cc(cc)
        current_count = len(current_workers)

        if replicas < 0:
            raise Exception("BAD_REQUEST: replicas must be >= 0")

        # Scale up (parallel creation with pre-allocated names)
        if replicas > current_count:
            # Pre-allocate indices to avoid race conditions
            indices = []
            for w in current_workers:
                try:
                    parts = w.name.split('-')
                    if len(parts) >= 3:
                        indices.append(int(parts[-1]))
                except:
                    pass
            next_index = max(indices) + 1 if indices else 1

            # Create tasks with pre-assigned names
            tasks = []
            for i in range(replicas - current_count):
                name = self._get_worker_name(cc, next_index + i)
                tasks.append(self.create_worker(cc, name=name))

            await asyncio.gather(*tasks)

        # Scale down (parallel removal)
        elif replicas < current_count:
            workers_to_remove = current_workers[replicas:]
            tasks = [self.remove_worker(worker.name) for worker in workers_to_remove]
            await asyncio.gather(*tasks)

        # Return updated list
        return await state_manager.get_workers_by_cc(cc)

    async def move_worker(self, name: str, new_cc: str) -> Worker:
        """Move worker to different country (recreate)"""
        # Get current worker
        worker = await state_manager.get_worker(name)
        if not worker:
            raise Exception(f"WORKER_NOT_FOUND: {name}")

        # Remove old container
        await self.remove_worker(name)

        # Create new container with same name
        new_worker = await self.create_worker(new_cc, name=name)
        return new_worker

    async def reload_haproxy(self):
        """Send reload signal to HAProxy container"""
        try:
            container = await asyncio.to_thread(self.client.containers.get, config.HAPROXY_CONTAINER)
            # Send SIGUSR2 for graceful reload
            await asyncio.to_thread(container.kill, signal="SIGUSR2")
            logger.info("HAProxy reloaded")
        except docker.errors.NotFound:
            logger.warning(f"HAProxy container not found: {config.HAPROXY_CONTAINER}")
        except Exception as e:
            logger.error(f"Failed to reload HAProxy: {e}")
            raise Exception(f"RELOAD_FAIL: {str(e)}")


# Global instance
docker_manager = DockerManager()
