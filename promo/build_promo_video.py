from __future__ import annotations

import asyncio
import math
import pathlib
import re
import subprocess
import urllib.request
import wave
from typing import Any

import edge_tts
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROMO_DIR = ROOT / "promo"
ASSETS = PROMO_DIR / "assets"
AUDIO_DIR = PROMO_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

OUT_MP4 = PROMO_DIR / "霍尔果斯口岸国际物流监测中心_产品宣传片.mp4"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

W, H = 1920, 1080
FPS = 30
VOICE = "zh-CN-XiaoxiaoNeural"

FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_REG = r"C:\Windows\Fonts\msyh.ttc"


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size=size)


SCENES: list[dict[str, Any]] = [
    {
        "id": "s1_intro",
        "kind": "hero_intro",
        "image": "hero_khorgos.jpg",
        "title": "霍尔果斯口岸国际物流实时监测中心",
        "subtitle": "公铁联运 · 电子排号 · 中欧班列 · 进出口商品行情 一屏尽览",
        "badge": "v1.2.0 桌面工作台正式发布",
        "voice": "你好呀！连接亚欧的霍尔果斯口岸，每天车水马龙、瞬息万变。现在，这套国际物流实时监测中心，帮你把口岸动态全都装进一个屏幕里！",
        "caption": "连接亚欧的丝路黄金门户 · 霍尔果斯口岸国际物流实时监测中心",
    },
    {
        "id": "s2_overview",
        "kind": "ui_light",
        "image": "01_overview_light.png",
        "section": "01 / 综合总览看板",
        "headline": "大白话今日速览，零基础三秒看懂全局",
        "pills": ["口岸畅通评分", "公路排号预警", "实时天气与中行汇率"],
        "voice": "打开软件，一眼就是清清爽爽的工作台。最上面直接用大白话总结今天好不好走，哪怕第一次做跨境物流的新手，三秒钟也能完全看懂。",
        "caption": "全新企业级桌面工作台 · 自动生成今日口岸速览，三秒看懂全局",
    },
    {
        "id": "s3_queue",
        "kind": "ui_light",
        "image": "02_queue_weather.png",
        "section": "02 / CarGoRuqsat 电子排号与气象",
        "headline": "五大中哈口岸 60 天排号热力图，拥堵一键找分流",
        "pills": ["努尔饶尔-霍尔果斯直连", "智能推荐分流口岸", "4节点走廊气象"],
        "voice": "它直接连上了哈萨克斯坦官方排队系统，中哈五大公路口岸未来六十天的余号一目了然。霍尔果斯一堵，马上帮你挑出最空的分流口岸，还带沿线天气和中行实时汇率。",
        "caption": "直连 CarGoRuqsat 官方系统 · 对比 5 大中哈口岸 60 天余号与沿线气象",
    },
    {
        "id": "s4_railway",
        "kind": "ui_light",
        "image": "03_railway.png",
        "section": "03 / 中欧（中亚）班列实施实况",
        "headline": "9,000+ 列实时追踪 · 阿腾科里换装与箱号管理",
        "pills": ["91条常态化干线", "4条全程时刻表", "在途箱号一键跟踪"],
        "voice": "走铁路也很省心！霍尔果斯中欧、中亚班列九千多列开行数据、九十一条干线时效，还有阿腾科里换装场状态全都有，自家的集装箱号也能随时登记追踪。",
        "caption": "中欧（中亚）班列实况 · 9,000+列通行、91条干线与阿腾科里换装联动",
    },
    {
        "id": "s5_commodities",
        "kind": "ui_light",
        "image": "04_commodities.png",
        "section": "04 / 进出口商品实时价格汇总",
        "headline": "27 种核心大宗与农副商品，自动三币折算",
        "pills": ["铜/原油/碳酸锂/小麦/果蔬", "CNY/USD/KZT 折算", "企业自维护报价表"],
        "voice": "报价算账更方便！二十七种进出口热门商品，从铜、原油、碳酸锂，到国际小麦和新疆果蔬，实时价格自动帮你换算成人民币、美元和坚戈，还能一键导出表格。",
        "caption": "27 种进出口核心商品实时行情 · 自动折算人民币 / 美元 / 哈国坚戈",
    },
    {
        "id": "s6_news",
        "kind": "ui_light",
        "image": "05_news.png",
        "section": "05 / 政策情报与桌面主动预警",
        "headline": "海关公告、班列与突发动态自动打标，托盘常驻弹窗",
        "pills": ["自动分类打标", "系统托盘后台常驻", "Windows 原生弹窗"],
        "voice": "海关新政、口岸通知和突发消息自动归类整理。平时缩小到右下角托盘悄悄盯着，一遇到新放号或者大风暴雪，立马在桌面弹窗提醒你。",
        "caption": "多源情报自动打标 · 托盘后台常驻，异常波动即时桌面弹窗提醒",
    },
    {
        "id": "s7_global",
        "kind": "ui_dual_dark",
        "image": "06_global_dark_en.png",
        "image2": "07_global_dark_ru.png",
        "section": "06 / 双版本 · 四语切换 · 深浅双主题",
        "headline": "中国国内免代理特供版 & 全球多语种版同步提供",
        "pills": ["简体中文", "English", "Русский", "Қазақша"],
        "voice": "而且贴心准备了两个版本：国内免代理特供版开箱即用，全球版还支持中、英、俄、哈四种语言和深浅双主题随心切换，中外团队协作零障碍。",
        "caption": "国内免代理特供版 & 全球四语版 · 支持中/英/俄/哈与深浅双主题切换",
    },
    {
        "id": "s8_outro",
        "kind": "hero_outro",
        "image": "hero_khorgos.jpg",
        "title": "霍尔果斯口岸国际物流实时监测中心",
        "subtitle": "绿色单文件 .exe 双击即用 · 开源免费",
        "url": "github.com/zikrullam9-netizen/khorgos-logistics-monitor",
        "pills": ["中国国内特供版 .exe", "全球四语版 .exe", "GitHub v1.2.0 开源"],
        "voice": "单文件绿色免安装，双击就能直接用，现已在 GitHub 开源分享。让每一票跨越亚欧的好货，一路畅通、尽在掌握！",
        "caption": "绿色免安装单文件 · 让每一票跨越亚欧的国际货物尽在掌握",
    },
]


# ================= 1. VOICEOVER GENERATION (EDGE-TTS WITH RETRY & ATEMPO FALLBACK) =================
async def _gen_tts_all() -> list[tuple[pathlib.Path, float]]:
    proxies = urllib.request.getproxies()
    proxy_url = proxies.get("https") or proxies.get("http") or None
    results: list[tuple[pathlib.Path, float]] = []
    for sc in SCENES:
        mp3_path = AUDIO_DIR / f"{sc['id']}_natural.mp3"
        ok = False
        for attempt in range(3):
            try:
                comm = edge_tts.Communicate(
                    sc["voice"],
                    VOICE,
                    rate="+12%",
                    pitch="+0Hz",
                    proxy=proxy_url,
                )
                await comm.save(str(mp3_path))
                if mp3_path.exists() and mp3_path.stat().st_size > 2000:
                    ok = True
                    break
            except Exception as exc:
                print(f"  TTS retry {attempt + 1} for {sc['id']}: {type(exc).__name__}")
                await asyncio.sleep(1.0)
        if not ok:
            raise RuntimeError(f"Failed to generate natural TTS for {sc['id']}")
        dur = probe_audio_duration(mp3_path)
        results.append((mp3_path, dur))
        print(f"Natural TTS ({VOICE}) {sc['id']}: {dur:.2f}s")
    return results


def probe_audio_duration(path: pathlib.Path) -> float:
    proc = subprocess.run(
        [FFMPEG, "-i", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not m:
        return 5.0
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


# ================= 2. UPBEAT 122 BPM CORPORATE POP BGM SYNTHESIS =================
def generate_ambient_bgm(total_sec: float, out_wav: pathlib.Path) -> None:
    """Synthesize a bright, cheerful, upbeat 122 BPM modern tech-commercial soundtrack (44.1 kHz stereo)."""
    sr = 44100
    n = int(sr * total_sec)
    bpm = 122.0
    beat_sec = 60.0 / bpm
    step_sec = beat_sec / 2.0  # eighth-note grid
    bar_sec = beat_sec * 4.0   # 4 beats per bar

    # Bright joyful progression in G major: Gmaj7 -> D -> Em7 -> Cmaj9
    chords = [
        {"bass": 98.00, "pad": [196.00, 246.94, 293.66, 369.99], "mel": [392.00, 493.88, 587.33, 739.99, 587.33, 493.88, 587.33, 783.99]},
        {"bass": 146.83, "pad": [220.00, 293.66, 369.99, 440.00], "mel": [587.33, 739.99, 880.00, 739.99, 587.33, 659.25, 739.99, 587.33]},
        {"bass": 82.41, "pad": [164.81, 246.94, 293.66, 392.00], "mel": [493.88, 587.33, 659.25, 783.99, 659.25, 587.33, 493.88, 587.33]},
        {"bass": 130.81, "pad": [196.00, 261.63, 329.63, 493.88], "mel": [523.25, 659.25, 783.99, 987.77, 783.99, 659.25, 587.33, 659.25]},
    ]

    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(42)

    num_bars = int(math.ceil(total_sec / bar_sec))
    for bar in range(num_bars):
        b0 = int(bar * bar_sec * sr)
        b1 = min(n, int((bar + 1) * bar_sec * sr))
        if b0 >= n:
            break
        blen = b1 - b0
        ch = chords[bar % len(chords)]
        seg_l = np.zeros(blen, dtype=np.float32)
        seg_r = np.zeros(blen, dtype=np.float32)

        # 1) Warm bright chord stabs on beats 1, 2.5, 4 (bouncy pop rhythm)
        for stab_beat in (0.0, 1.5, 3.0):
            s0 = int(stab_beat * beat_sec * sr)
            s1 = min(blen, s0 + int(0.62 * sr))
            if s0 >= blen:
                break
            lt = np.linspace(0, (s1 - s0) / sr, s1 - s0, endpoint=False, dtype=np.float32)
            env = np.minimum(1.0, lt / 0.015) * np.exp(-lt * 4.2)
            for idx, f in enumerate(ch["pad"]):
                tone = (np.sin(2 * np.pi * f * lt) + 0.35 * np.sin(2 * np.pi * f * 2 * lt)) * 0.095
                pan = 0.35 if idx % 2 == 0 else 0.65
                seg_l[s0:s1] += tone * env * pan
                seg_r[s0:s1] += tone * env * (1.0 - pan)

        # 2) Cheerful bright marimba / bell pluck melody on eighth-note grid
        mel = ch["mel"]
        for step in range(8):
            if step in (3, 7) and (bar % 2 == 0):
                # Syncopated playful bounce
                pass
            m0 = int(step * step_sec * sr)
            m1 = min(blen, m0 + int(0.32 * sr))
            if m0 >= blen:
                break
            lt = np.linspace(0, (m1 - m0) / sr, m1 - m0, endpoint=False, dtype=np.float32)
            mf = mel[step % len(mel)]
            env = np.minimum(1.0, lt / 0.006) * np.exp(-lt * 10.5)
            pluck = (0.14 * np.sin(2 * np.pi * mf * lt) + 0.05 * np.sin(2 * np.pi * mf * 3.0 * lt) * np.exp(-lt * 20.0)) * env
            pan = 0.38 + 0.24 * ((step % 4) / 3.0)
            seg_l[m0:m1] += pluck * pan
            seg_r[m0:m1] += pluck * (1.0 - pan)

        # 3) Bouncy warm bassline (root + octave jump)
        for beat in range(4):
            bs0 = int(beat * beat_sec * sr)
            bs1 = min(blen, bs0 + int(0.38 * sr))
            if bs0 >= blen:
                break
            lt = np.linspace(0, (bs1 - bs0) / sr, bs1 - bs0, endpoint=False, dtype=np.float32)
            bf = ch["bass"] * (2.0 if beat in (1, 3) else 1.0)
            env = np.minimum(1.0, lt / 0.01) * np.exp(-lt * 6.5)
            bass = (0.20 * np.sin(2 * np.pi * bf * lt) + 0.06 * np.sin(2 * np.pi * bf * 2 * lt)) * env
            seg_l[bs0:bs1] += bass
            seg_r[bs0:bs1] += bass

        # 4) Light, crisp pop percussion (soft four-on-the-floor kick + airy shaker hi-hat)
        for beat in range(4):
            k0 = int(beat * beat_sec * sr)
            k1 = min(blen, k0 + int(0.14 * sr))
            if k0 < blen:
                lt = np.linspace(0, (k1 - k0) / sr, k1 - k0, endpoint=False, dtype=np.float32)
                freq_sweep = 115.0 * np.exp(-lt * 28.0) + 48.0
                phase = 2 * np.pi * np.cumsum(freq_sweep) / sr
                kick = 0.22 * np.sin(phase) * np.exp(-lt * 22.0)
                seg_l[k0:k1] += kick
                seg_r[k0:k1] += kick

            # Offbeat light shaker / crisp hat
            h0 = int((beat + 0.5) * beat_sec * sr)
            h1 = min(blen, h0 + int(0.055 * sr))
            if h0 < blen:
                hlen = h1 - h0
                lt = np.linspace(0, hlen / sr, hlen, endpoint=False, dtype=np.float32)
                noise = rng.standard_normal(hlen).astype(np.float32)
                # High-pass feel via first difference
                hp = np.diff(noise, prepend=0.0)
                hat = 0.032 * hp * np.exp(-lt * 55.0)
                seg_l[h0:h1] += hat * 0.55
                seg_r[h0:h1] += hat * 0.45

        left[b0:b1] += seg_l
        right[b0:b1] += seg_r

    # Smooth fade-in (0.8s) and fade-out (1.8s)
    fi = min(int(0.8 * sr), n // 4)
    fo = min(int(1.8 * sr), n // 4)
    left[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)
    right[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)
    left[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)
    right[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)

    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    left = (left / peak) * 0.80
    right = (right / peak) * 0.80

    stereo = np.stack([left, right], axis=1)
    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def build_master_audio(tts_info: list[tuple[pathlib.Path, float]], scene_starts: list[float], total_sec: float) -> pathlib.Path:
    bgm_wav = AUDIO_DIR / "bgm.wav"
    generate_ambient_bgm(total_sec, bgm_wav)

    master_m4a = AUDIO_DIR / "master_audio.m4a"
    cmd = [FFMPEG, "-y", "-i", str(bgm_wav)]
    for mp3_path, _ in tts_info:
        cmd.extend(["-i", str(mp3_path)])

    # Filter complex: bright upbeat BGM at 0.20 volume, delay each voiceover clip to its exact scene start + 0.22s
    filters = ["[0:a]volume=0.20[bgm]"]
    mix_inputs = ["[bgm]"]
    for idx, start_s in enumerate(scene_starts):
        delay_ms = int(round((start_s + 0.20) * 1000))
        lbl = f"v{idx}"
        filters.append(
            f"[{idx + 1}:a]highpass=f=85,equalizer=f=3200:t=q:w=1.2:g=1.8,"
            f"acompressor=threshold=-16dB:ratio=2.2:attack=15:release=120,"
            f"adelay={delay_ms}|{delay_ms},volume=1.20[{lbl}]"
        )
        mix_inputs.append(f"[{lbl}]")

    filters.append(
        "".join(mix_inputs)
        + f"amix=inputs={len(mix_inputs)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
    )
    cmd.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[aout]",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "44100",
        "-t", f"{total_sec:.3f}",
        str(master_m4a),
    ])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return master_m4a


# ================= 3. MOTION GRAPHICS FRAME RENDERER =================
def ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def prepare_rounded_window(img_path: pathlib.Path, target_w: int, target_h: int, radius: int = 20) -> Image.Image:
    """Create a crisp desktop screenshot card with rounded corners and soft studio shadow."""
    raw = Image.open(img_path).convert("RGBA")
    # Preserve aspect fit inside target box
    raw.thumbnail((target_w, target_h), Image.Resampling.LANCZOS)
    rw, rh = raw.size

    # Rounded mask
    mask = Image.new("L", (rw, rh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, rw, rh], radius=radius, fill=255)
    card = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
    card.paste(raw, (0, 0), mask)

    # Subtle 1px crisp border
    ImageDraw.Draw(card).rounded_rectangle([0, 0, rw - 1, rh - 1], radius=radius, outline=(210, 218, 230, 220), width=2)

    # Soft studio drop shadow canvas
    pad = 44
    shadow_canvas = Image.new("RGBA", (rw + pad * 2, rh + pad * 2), (0, 0, 0, 0))
    s_rect = Image.new("RGBA", (rw + pad * 2, rh + pad * 2), (0, 0, 0, 0))
    ImageDraw.Draw(s_rect).rounded_rectangle(
        [pad, pad + 14, pad + rw, pad + rh + 14],
        radius=radius,
        fill=(15, 23, 42, 72),
    )
    s_rect = s_rect.filter(ImageFilter.GaussianBlur(22))
    shadow_canvas.alpha_composite(s_rect)
    shadow_canvas.alpha_composite(card, (pad, pad))
    return shadow_canvas


def draw_pill(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    bg: tuple[int, int, int, int],
    fg: tuple[int, int, int, int],
    border: tuple[int, int, int, int] | None = None,
    px: int = 18,
    py: int = 8,
    radius: int = 99,
) -> int:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    w_box = tw + px * 2
    h_box = th + py * 2 + 4
    draw.rounded_rectangle([x, y, x + w_box, y + h_box], radius=radius, fill=bg, outline=border, width=2 if border else 0)
    draw.text((x + px, y + py - 1), text, font=font, fill=fg)
    return w_box


def draw_caption_bar(img: Image.Image, text: str, alpha: float = 1.0) -> None:
    if alpha <= 0.02 or not text:
        return
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    f = load_font(27, bold=False)
    bbox = draw.textbbox((0, 0), text, font=f)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    bw = tw + 56
    bh = th + 26
    bx = (W - bw) // 2
    by = H - bh - 30
    a_bg = int(205 * alpha)
    a_fg = int(255 * alpha)
    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=14, fill=(15, 23, 42, a_bg))
    draw.text((bx + 28, by + 11), text, font=f, fill=(248, 250, 252, a_fg))
    img.alpha_composite(overlay)


class PromoRenderer:
    def __init__(self) -> None:
        self.hero_raw = Image.open(ASSETS / "hero_khorgos.jpg").convert("RGB")
        self.ui_cards: dict[str, Image.Image] = {}
        for sc in SCENES:
            if sc["kind"] == "ui_light":
                self.ui_cards[sc["image"]] = prepare_rounded_window(ASSETS / sc["image"], 1490, 770, radius=18)
            elif sc["kind"] == "ui_dual_dark":
                self.ui_cards[sc["image"]] = prepare_rounded_window(ASSETS / sc["image"], 1450, 760, radius=18)
                self.ui_cards[sc["image2"]] = prepare_rounded_window(ASSETS / sc["image2"], 1450, 760, radius=18)

        # Pre-render clean studio backgrounds
        self.bg_light = self._make_studio_bg(light=True)
        self.bg_dark = self._make_studio_bg(light=False)

        self.f_h1 = load_font(62, bold=True)
        self.f_h2 = load_font(30, bold=True)
        self.f_sub = load_font(27, bold=False)
        self.f_tag = load_font(19, bold=True)
        self.f_pill = load_font(18, bold=True)
        self.f_url = load_font(25, bold=True)

    @staticmethod
    def _make_studio_bg(light: bool) -> Image.Image:
        y = np.linspace(0, 1, H, dtype=np.float32)[:, None]
        x = np.linspace(0, 1, W, dtype=np.float32)[None, :]
        if light:
            r = 244 - 10 * y - 4 * x
            g = 247 - 9 * y - 3 * x
            b = 252 - 6 * y - 1 * x
        else:
            r = 20 + 6 * (1 - y) + 2 * x
            g = 23 + 7 * (1 - y) + 2 * x
            b = 30 + 9 * (1 - y) + 3 * x
        arr = np.stack([r, g, b], axis=-1).clip(0, 255).astype(np.uint8)
        return Image.fromarray(arr, mode="RGB").convert("RGBA")

    def _hero_zoomed(self, progress: float, z0: float = 1.0, z1: float = 1.08, darken: float = 0.56) -> Image.Image:
        z = z0 + (z1 - z0) * progress
        nw, nh = int(W * z), int(H * z)
        scaled = self.hero_raw.resize((nw, nh), Image.Resampling.BILINEAR)
        cx, cy = (nw - W) // 2, (nh - H) // 2
        crop = scaled.crop((cx, cy, cx + W, cy + H)).convert("RGBA")
        # Clean cinematic gradient scrim (darker bottom & center for crisp typography)
        scrim = Image.new("RGBA", (W, H), (10, 18, 32, int(255 * darken)))
        crop.alpha_composite(scrim)
        return crop

    def render_scene_frame(self, sc: dict[str, Any], local_t: float, dur: float) -> Image.Image:
        p = max(0.0, min(1.0, local_t / max(dur, 0.1)))
        enter = ease_out_cubic(min(1.0, local_t / 0.75))
        cap_alpha = min(1.0, local_t / 0.45) * min(1.0, max(0.0, (dur - local_t) / 0.4))

        kind = sc["kind"]
        if kind == "hero_intro":
            frame = self._hero_zoomed(p, 1.02, 1.11, darken=0.52)
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)

            y_off = int((1.0 - enter) * 32)
            # Top pill badge centered
            b_txt = sc["badge"]
            bb = d.textbbox((0, 0), b_txt, font=self.f_pill)
            bw = (bb[2] - bb[0]) + 40
            draw_pill(
                d,
                (W - bw) // 2,
                340 + y_off,
                b_txt,
                self.f_pill,
                bg=(22, 93, 255, int(235 * enter)),
                fg=(255, 255, 255, int(255 * enter)),
                px=20,
                py=8,
            )

            # Main title centered
            t_txt = sc["title"]
            tb = d.textbbox((0, 0), t_txt, font=self.f_h1)
            tw = tb[2] - tb[0]
            d.text(((W - tw) // 2, 425 + y_off), t_txt, font=self.f_h1, fill=(255, 255, 255, int(255 * enter)))

            # Thin blue accent rule
            rw = int(140 * enter)
            d.rounded_rectangle([(W - rw) // 2, 522 + y_off, (W + rw) // 2, 528 + y_off], radius=3, fill=(56, 189, 248, int(255 * enter)))

            # Subtitle
            s_txt = sc["subtitle"]
            sb = d.textbbox((0, 0), s_txt, font=self.f_sub)
            sw = sb[2] - sb[0]
            d.text(((W - sw) // 2, 558 + y_off), s_txt, font=self.f_sub, fill=(226, 232, 240, int(245 * enter)))

            frame.alpha_composite(ov)
            draw_caption_bar(frame, sc["caption"], cap_alpha)
            return frame.convert("RGB")

        if kind == "hero_outro":
            frame = self._hero_zoomed(p, 1.09, 1.01, darken=0.64)
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            y_off = int((1.0 - enter) * 26)

            t_txt = sc["title"]
            tb = d.textbbox((0, 0), t_txt, font=self.f_h1)
            d.text(((W - (tb[2] - tb[0])) // 2, 300 + y_off), t_txt, font=self.f_h1, fill=(255, 255, 255, int(255 * enter)))

            s_txt = sc["subtitle"]
            sb = d.textbbox((0, 0), s_txt, font=self.f_h2)
            d.text(((W - (sb[2] - sb[0])) // 2, 405 + y_off), s_txt, font=self.f_h2, fill=(147, 197, 253, int(255 * enter)))

            # 3 CTA Pills centered
            pills = sc["pills"]
            widths = [d.textbbox((0, 0), pt, font=self.f_pill)[2] + 40 for pt in pills]
            gap = 18
            total_w = sum(widths) + gap * (len(pills) - 1)
            cx = (W - total_w) // 2
            for pt in pills:
                w_used = draw_pill(
                    d,
                    cx,
                    490 + y_off,
                    pt,
                    self.f_pill,
                    bg=(255, 255, 255, int(30 * enter)),
                    fg=(248, 250, 252, int(255 * enter)),
                    border=(148, 163, 184, int(130 * enter)),
                    px=20,
                    py=10,
                )
                cx += w_used + gap

            # GitHub URL box
            u_txt = f"开源地址：{sc['url']}"
            ub = d.textbbox((0, 0), u_txt, font=self.f_url)
            uw = ub[2] - ub[0] + 54
            draw_pill(
                d,
                (W - uw) // 2,
                590 + y_off,
                u_txt,
                self.f_url,
                bg=(22, 93, 255, int(235 * enter)),
                fg=(255, 255, 255, int(255 * enter)),
                px=27,
                py=12,
                radius=12,
            )

            frame.alpha_composite(ov)
            draw_caption_bar(frame, sc["caption"], cap_alpha)
            return frame.convert("RGB")

        # ---- UI Showcase Scenes (Light Enterprise or Dual Dark) ----
        is_dark = kind == "ui_dual_dark"
        frame = (self.bg_dark if is_dark else self.bg_light).copy()
        draw = ImageDraw.Draw(frame)

        # Header Bar above the floating desktop screenshot
        y_hdr = 34 + int((1.0 - enter) * 14)
        sec_w = draw_pill(
            draw,
            76,
            y_hdr,
            sc["section"],
            self.f_tag,
            bg=(22, 93, 255, 255),
            fg=(255, 255, 255, 255),
            border=None,
            px=15,
            py=6,
            radius=8,
        )

        # Headline beside section pill
        draw.text(
            (76 + sec_w + 16, y_hdr + 3),
            sc["headline"],
            font=self.f_h2,
            fill=(241, 245, 249, 255) if is_dark else (17, 24, 39, 255),
        )

        # Feature highlight pills on the right
        pills = sc.get("pills") or []
        rx = W - 76
        for pt in reversed(pills):
            pb = draw.textbbox((0, 0), pt, font=self.f_pill)
            pw = (pb[2] - pb[0]) + 28
            rx -= pw
            draw_pill(
                draw,
                rx,
                y_hdr + 3,
                pt,
                self.f_pill,
                bg=(34, 40, 52, 255) if is_dark else (255, 255, 255, 255),
                fg=(218, 226, 238, 255) if is_dark else (55, 65, 81, 255),
                border=(62, 72, 90, 255) if is_dark else (211, 219, 230, 255),
                px=14,
                py=6,
                radius=99,
            )
            rx -= 8

        # Floating Desktop Window with subtle smooth Ken Burns scale (1.00 -> 1.035)
        if not is_dark:
            card = self.ui_cards[sc["image"]]
            scale = 0.96 + 0.04 * enter + 0.025 * p
            cw, ch = int(card.width * scale), int(card.height * scale)
            resized = card.resize((cw, ch), Image.Resampling.BILINEAR)
            px_x = (W - cw) // 2
            px_y = 104 + int((1.0 - enter) * 30) - int(10 * p)
            frame.alpha_composite(resized, (px_x, px_y))
        else:
            # Crossfade smoothly from English dark screenshot to Russian dark screenshot halfway through!
            c1 = self.ui_cards[sc["image"]]
            c2 = self.ui_cards[sc["image2"]]
            scale = 0.96 + 0.04 * enter + 0.022 * p
            cw, ch = int(c1.width * scale), int(c1.height * scale)
            px_x = (W - cw) // 2
            px_y = 106 + int((1.0 - enter) * 28) - int(8 * p)
            if p < 0.45:
                r1 = c1.resize((cw, ch), Image.Resampling.BILINEAR)
                frame.alpha_composite(r1, (px_x, px_y))
            elif p > 0.60:
                r2 = c2.resize((cw, ch), Image.Resampling.BILINEAR)
                frame.alpha_composite(r2, (px_x, px_y))
            else:
                blend = (p - 0.45) / 0.15
                r1 = c1.resize((cw, ch), Image.Resampling.BILINEAR)
                r2 = c2.resize((cw, ch), Image.Resampling.BILINEAR)
                blended = Image.blend(r1, r2, blend)
                frame.alpha_composite(blended, (px_x, px_y))

        draw_caption_bar(frame, sc["caption"], cap_alpha)
        return frame.convert("RGB")


def main() -> None:
    print("=== [1/3] Generating Chinese Neural Voiceover (edge-tts) ===")
    tts_info = asyncio.run(_gen_tts_all())

    # Compute snappy scene timelines (faster, punchier commercial pacing)
    scene_durs: list[float] = []
    scene_starts: list[float] = []
    cur_t = 0.0
    for idx, (_, vdur) in enumerate(tts_info):
        pad = 0.70 if idx in (0, len(tts_info) - 1) else 0.45
        sdur = round(max(4.0, vdur + pad), 2)
        scene_starts.append(cur_t)
        scene_durs.append(sdur)
        cur_t += sdur

    total_sec = cur_t
    total_frames = int(round(total_sec * FPS))
    print(f"Total video duration: {total_sec:.2f}s ({total_frames} frames @ {FPS}fps)")

    print("=== [2/3] Synthesizing Upbeat 122 BPM BGM & Mixing Master Audio ===")
    master_audio = build_master_audio(tts_info, scene_starts, total_sec)

    print("=== [3/3] Rendering 1080p H.264 Promotional Video ===")
    renderer = PromoRenderer()
    xfade_sec = 0.32

    ff_cmd = [
        FFMPEG,
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{W}x{H}",
        "-pix_fmt", "rgb24",
        "-r", str(FPS),
        "-i", "-",
        "-i", str(master_audio),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-movflags", "+faststart",
        "-shortest",
        str(OUT_MP4),
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        for fi in range(total_frames):
            t_now = fi / FPS
            # Locate active scene
            si = 0
            for idx, st in enumerate(scene_starts):
                if t_now >= st:
                    si = idx
                else:
                    break
            local_t = t_now - scene_starts[si]
            sdur = scene_durs[si]

            img = renderer.render_scene_frame(SCENES[si], local_t, sdur)

            # Smooth crossfade into next scene during last xfade_sec
            rem = sdur - local_t
            if si + 1 < len(SCENES) and rem < xfade_sec:
                alpha = 1.0 - (rem / xfade_sec)
                next_img = renderer.render_scene_frame(SCENES[si + 1], 0.0, scene_durs[si + 1])
                img = Image.blend(img, next_img, max(0.0, min(1.0, alpha)))

            # Gentle fade in from black at start and fade out at end
            if t_now < 0.45:
                k = t_now / 0.45
                arr = (np.asarray(img, dtype=np.float32) * k).astype(np.uint8)
                proc.stdin.write(arr.tobytes())
            elif total_sec - t_now < 0.75:
                k = max(0.0, (total_sec - t_now) / 0.75)
                arr = (np.asarray(img, dtype=np.float32) * k).astype(np.uint8)
                proc.stdin.write(arr.tobytes())
            else:
                proc.stdin.write(img.tobytes())

            if fi % 150 == 0 or fi == total_frames - 1:
                pct = int(round((fi + 1) / total_frames * 100))
                print(f"  Rendering progress: {pct}% ({fi + 1}/{total_frames} frames)", flush=True)
    finally:
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg failed (code {ret}): {err[-500:]}")

    size_mb = OUT_MP4.stat().st_size / (1024 * 1024)
    print(f"DONE! Rendered promo video: {OUT_MP4} ({size_mb:.2f} MB, {total_sec:.1f}s)")


if __name__ == "__main__":
    main()
