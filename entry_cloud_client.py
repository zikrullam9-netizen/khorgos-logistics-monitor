"""Entrypoint for Khorgos Port Logistics Monitor — Tencent Cloud Client Edition."""
from __future__ import annotations

import logging

from app.cloud_client import CloudClientController

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    CloudClientController().run()
