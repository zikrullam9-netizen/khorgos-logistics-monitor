from __future__ import annotations

import logging
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from . import config
from .config import DATA_DIR

logger = logging.getLogger(__name__)

ICON_ICO_PATH = DATA_DIR / "khorgos_icon.ico"
ICON_PNG_PATH = DATA_DIR / "khorgos_icon.png"


def create_app_icon_image(size: int = 128, alert_badge: bool = False) -> Image.Image:
    """Generate a crisp modern Khorgos Port logistics emblem programmatically."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = max(2, size // 16)
    radius = size // 4
    # Deep maritime/corridor blue gradient-like layered rounded badge
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=(14, 42, 71, 255),
        outline=(56, 189, 248, 255),
        width=max(2, size // 28),
    )

    # Stylized cross-border corridor arrows (East-West Silk Road rail/road link)
    cx, cy = size // 2, size // 2
    stroke = max(3, size // 14)

    # Top arrow (CN -> KZ Westbound)
    y1 = int(size * 0.36)
    draw.line([(int(size * 0.24), y1), (int(size * 0.72), y1)], fill=(56, 189, 248, 255), width=stroke)
    draw.polygon(
        [
            (int(size * 0.78), y1),
            (int(size * 0.62), y1 - int(size * 0.11)),
            (int(size * 0.62), y1 + int(size * 0.11)),
        ],
        fill=(56, 189, 248, 255),
    )

    # Bottom arrow (KZ -> CN Eastbound)
    y2 = int(size * 0.64)
    draw.line([(int(size * 0.28), y2), (int(size * 0.76), y2)], fill=(52, 211, 153, 255), width=stroke)
    draw.polygon(
        [
            (int(size * 0.22), y2),
            (int(size * 0.38), y2 - int(size * 0.11)),
            (int(size * 0.38), y2 + int(size * 0.11)),
        ],
        fill=(52, 211, 153, 255),
    )

    # Center border gateway diamond
    d = max(5, size // 11)
    draw.polygon(
        [(cx, cy - d), (cx + d, cy), (cx, cy + d), (cx - d, cy)],
        fill=(250, 204, 21, 255),
    )

    # Optional red unread alert dot in top-right corner
    if alert_badge:
        r = max(6, size // 6)
        bx = size - r - max(2, size // 24)
        by = r + max(2, size // 24)
        draw.ellipse([bx - r, by - r, bx + r, by + r], fill=(239, 68, 68, 255), outline=(255, 255, 255, 255), width=max(1, size // 32))

    return img


def ensure_icon_files() -> tuple[Path, Path]:
    if not ICON_PNG_PATH.exists():
        img = create_app_icon_image(128, alert_badge=False)
        img.save(ICON_PNG_PATH, format="PNG")
    if not ICON_ICO_PATH.exists():
        img = create_app_icon_image(128, alert_badge=False)
        img.save(ICON_ICO_PATH, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128)])
    return ICON_PNG_PATH, ICON_ICO_PATH


class DesktopNotifier:
    """Native Windows Toast notifications with graceful fallback."""

    def __init__(self) -> None:
        self.icon_png, self.icon_ico = ensure_icon_files()
        self._tray_fallback = None

    def set_tray_fallback(self, callback) -> None:
        self._tray_fallback = callback

    def notify(
        self,
        title: str,
        message: str,
        severity: str = "info",
        link: str = "",
        sound: bool = True,
    ) -> bool:
        clean_title = (title or config.get_app_short_name())[:80]
        clean_msg = (message or "")[:240]
        if sys.platform != "win32" or config.is_cloud_server():
            logger.info("[CloudAlert][%s] %s — %s", severity, clean_title, clean_msg)
            return True
        try:
            from winotify import Notification, audio

            toast = Notification(
                app_id=config.get_app_name(),
                title=clean_title,
                msg=clean_msg,
                duration="long" if severity in ("critical", "high") else "short",
                icon=str(self.icon_png) if self.icon_png.exists() else "",
            )
            if sound:
                if severity in ("critical", "high"):
                    toast.set_audio(audio.Reminder, loop=False)
                else:
                    toast.set_audio(audio.Default, loop=False)
            if link and link.startswith("http"):
                toast.add_actions(label="查看原文", launch=link)
            toast.show()
            return True
        except Exception as exc:
            logger.warning("winotify toast failed (%s); falling back to tray notify", exc)
            if self._tray_fallback:
                try:
                    self._tray_fallback(clean_title, clean_msg)
                    return True
                except Exception:
                    pass
            return False
