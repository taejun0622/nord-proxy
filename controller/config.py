"""Configuration management"""
import os
from typing import Optional


class Config:
    # NordVPN credentials
    NORD_USER: str = os.getenv("NORD_USER", "")
    NORD_PASS: str = os.getenv("NORD_PASS", "")

    # API Security
    API_KEY: str = os.getenv("API_KEY", "")

    # Paths
    STATE_FILE: str = os.getenv("STATE_FILE", "/app/state/state.json")
    HAPROXY_TEMPLATE: str = os.getenv("HAPROXY_TEMPLATE", "/app/haproxy/haproxy.tpl.cfg")
    HAPROXY_CONFIG: str = os.getenv("HAPROXY_CONFIG", "/etc/haproxy/haproxy.cfg")

    # Docker
    DOCKER_NETWORK: str = os.getenv("DOCKER_NETWORK", "nord-proxy-net")
    WORKER_IMAGE: str = os.getenv("WORKER_IMAGE", "qmcgaw/gluetun:latest")
    WORKER_PREFIX: str = os.getenv("WORKER_PREFIX", "gluetun")

    # HAProxy
    HAPROXY_CONTAINER: str = os.getenv("HAPROXY_CONTAINER", "haproxy")

    # Worker defaults
    HTTPPROXY_PORT: int = int(os.getenv("HTTPPROXY_PORT", "8888"))
    TZ: str = os.getenv("TZ", "Asia/Seoul")

    @classmethod
    def validate(cls) -> None:
        """Validate required configuration"""
        if not cls.NORD_USER:
            raise ValueError("NORD_USER environment variable is required")
        if not cls.NORD_PASS:
            raise ValueError("NORD_PASS environment variable is required")


config = Config()
