"""Generate a crisp 1280x720 promo video (docs/demo.mp4) and GIF (docs/demo.gif) for metu-mcp v0.3.0."""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(r"C:\Users\MSI\.gemini\antigravity\scratch\mcp-metu")
DOCS_DIR = REPO_ROOT / "docs"
FPS = 30
W, H = 1280, 720

# Quiet graphite ramp + METU crimson accent (unslop palette)
BG = (16, 18, 22)
WINDOW_BG = (24, 27, 33)
SURFACE = (32, 36, 44)
BORDER = (48, 54, 66)
TEXT_PRI = (238, 241, 246)
TEXT_SEC = (160, 169, 184)
TEXT_MUTED = (108, 117, 132)
ACCENT = (196, 43, 51)
ACCENT_SOFT = (64, 26, 30)
GREEN = (52, 168, 108)
GREEN_SOFT = (24, 54, 38)


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        Path(r"C:\Windows\Fonts") / name,
        Path(r"C:\Windows\Fonts\segoeui.ttf"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
    ]
    for p in candidates:
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


F_HERO = _font("segoeuib.ttf", 56)
F_SUB = _font("segoeui.ttf", 24)
F_TITLE = _font("segoeuib.ttf", 20)
F_BODY = _font("segoeui.ttf", 19)
F_BODY_B = _font("segoeuib.ttf", 19)
F_SMALL = _font("segoeui.ttf", 15)
F_MONO = _font("consola.ttf", 16)
F_MONO_B = _font("consolab.ttf", 18)


def _blend(
    c1: tuple[int, int, int], c2: tuple[int, int, int], alpha: float
) -> tuple[int, int, int]:
    a = max(0.0, min(1.0, alpha))
    return (
        int(c1[0] * (1 - a) + c2[0] * a),
        int(c1[1] * (1 - a) + c2[1] * a),
        int(c1[2] * (1 - a) + c2[2] * a),
    )


def _ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def draw_window_chrome(draw: ImageDraw.ImageDraw, tab_label: str) -> None:
    # Outer app window
    draw.rounded_rectangle(
        [64, 44, W - 64, H - 44], radius=14, fill=WINDOW_BG, outline=BORDER, width=1
    )
    # Top bar
    draw.line([64, 96, W - 64, 96], fill=BORDER, width=1)
    # Window dots (subtle muted neutral)
    for x in [92, 112, 132]:
        draw.ellipse([x - 5, 65, x + 5, 75], fill=(66, 72, 84))
    draw.text((160, 58), "metu-mcp", font=F_BODY_B, fill=TEXT_PRI)
    draw.text((264, 60), f"/  {tab_label}", font=F_SMALL, fill=TEXT_MUTED)
    # Right status indicator
    draw.ellipse([W - 296, 66, W - 288, 74], fill=GREEN)
    draw.text((W - 280, 60), "*.metu.edu.tr  •  Ankara & NCC", font=F_SMALL, fill=TEXT_SEC)


def render_intro(t: float, dur: float) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    a = _ease_out(min(1.0, t / 0.7))
    a2 = _ease_out(max(0.0, (t - 0.5) / 0.7))
    a3 = _ease_out(max(0.0, (t - 1.1) / 0.7))

    # Minimal crimson top accent bar
    bar_w = int(64 * a)
    draw.rounded_rectangle([120, 196, 120 + bar_w, 202], radius=3, fill=ACCENT)

    draw.text((120, 224), "metu-mcp", font=F_HERO, fill=_blend(BG, TEXT_PRI, a))
    draw.text(
        (120, 304),
        "ODTÜ Ankara ve Kuzey Kıbrıs (NCC) için yerel yapay zeka asistanı.",
        font=F_SUB,
        fill=_blend(BG, TEXT_SEC, a2),
    )

    pills = [
        "Ankara + Kıbrıs (NCC)",
        "Cursor / Claude / Antigravity",
        "SAIS Güvenlik Duvarı",
        "Unslop PDF",
        "%100 Yerel",
    ]
    px = 120
    for pill in pills:
        bbox = draw.textbbox((0, 0), pill, font=F_SMALL)
        pw = bbox[2] - bbox[0] + 28
        draw.rounded_rectangle(
            [px, 376, px + pw, 410],
            radius=8,
            fill=_blend(BG, SURFACE, a3),
            outline=_blend(BG, BORDER, a3),
            width=1,
        )
        draw.text((px + 14, 384), pill, font=F_SMALL, fill=_blend(BG, TEXT_PRI, a3))
        px += pw + 12

    draw.text(
        (120, 456),
        "Şifren yalnızca kendi bilgisayarının sistem kasasında tutulur.",
        font=F_SMALL,
        fill=_blend(BG, TEXT_MUTED, a3),
    )
    return img


def render_chat_scene(
    t: float,
    tab_label: str,
    user_prompt: str,
    tools: list[str],
    card_title: str,
    lines: list[tuple[str, str]],
) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw_window_chrome(draw, tab_label)

    # 1) User prompt typing (0.0 -> 1.4s)
    typed_ratio = min(1.0, t / 1.4)
    shown_prompt = user_prompt[: max(1, int(len(user_prompt) * typed_ratio))]
    draw.rounded_rectangle(
        [104, 124, W - 104, 186], radius=10, fill=SURFACE, outline=BORDER, width=1
    )
    draw.text((126, 134), "SEN", font=_font("segoeuib.ttf", 12), fill=TEXT_MUTED)
    draw.text((126, 154), shown_prompt, font=F_BODY, fill=TEXT_PRI)

    # 2) Tool calls (1.5s -> 2.3s)
    if t >= 1.5:
        ta = _ease_out((t - 1.5) / 0.45)
        tx = 104
        for tool_name in tools:
            label = f"tool: {tool_name}()"
            bbox = draw.textbbox((0, 0), label, font=F_MONO)
            tw = bbox[2] - bbox[0] + 36
            draw.rounded_rectangle(
                [tx, 206, tx + tw, 240],
                radius=6,
                fill=_blend(WINDOW_BG, GREEN_SOFT, ta),
                outline=_blend(WINDOW_BG, GREEN, ta * 0.6),
                width=1,
            )
            draw.ellipse([tx + 12, 219, tx + 20, 227], fill=_blend(WINDOW_BG, GREEN, ta))
            draw.text((tx + 28, 214), label, font=F_MONO, fill=_blend(WINDOW_BG, TEXT_PRI, ta))
            tx += tw + 12

    # 3) Response card (2.2s+)
    if t >= 2.2:
        ra = _ease_out((t - 2.2) / 0.5)
        y0 = 264 + int((1.0 - ra) * 14)
        draw.rounded_rectangle(
            [104, y0, W - 104, H - 76],
            radius=10,
            fill=_blend(WINDOW_BG, SURFACE, ra),
            outline=_blend(WINDOW_BG, BORDER, ra),
            width=1,
        )
        # Accent left stripe
        draw.rounded_rectangle(
            [104, y0, 110, H - 76],
            radius=3,
            fill=_blend(WINDOW_BG, ACCENT, ra),
        )
        draw.text((132, y0 + 18), card_title, font=F_TITLE, fill=_blend(WINDOW_BG, TEXT_PRI, ra))
        draw.line([132, y0 + 52, W - 132, y0 + 52], fill=_blend(WINDOW_BG, BORDER, ra), width=1)

        ly = y0 + 68
        for idx, (k, v) in enumerate(lines):
            la = _ease_out(max(0.0, (t - (2.4 + idx * 0.22)) / 0.35))
            if la <= 0:
                continue
            draw.text((132, ly), k, font=F_BODY_B, fill=_blend(SURFACE, TEXT_PRI, la))
            draw.text((340, ly), v, font=F_BODY, fill=_blend(SURFACE, TEXT_SEC, la))
            ly += 42

    return img


def render_outro(t: float) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    a = _ease_out(min(1.0, t / 0.6))
    a2 = _ease_out(max(0.0, (t - 0.5) / 0.6))

    draw.rounded_rectangle([120, 200, 184, 206], radius=3, fill=ACCENT)
    draw.text(
        (120, 226), "3 dakikada kur, tek komutla bağla", font=F_HERO, fill=_blend(BG, TEXT_PRI, a)
    )

    # Command box
    draw.rounded_rectangle([120, 318, 1020, 470], radius=10, fill=SURFACE, outline=BORDER, width=1)
    cmds = [
        "$ git clone https://github.com/Hanzademir/mcp-metu.git && cd mcp-metu",
        "$ uv sync && uv run metu-mcp setup",
        "$ uv run metu-mcp install antigravity   # veya cursor / claude",
    ]
    cy = 344
    for c in cmds:
        draw.text((146, cy), c, font=F_MONO_B, fill=_blend(BG, TEXT_PRI, a2))
        cy += 38

    draw.text(
        (120, 498),
        "github.com/Hanzademir/mcp-metu  •  v0.3.0  •  MIT Lisansı  •  %100 yerel",
        font=F_SUB,
        fill=_blend(BG, TEXT_SEC, a2),
    )
    return img


def main() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    mp4_path = DOCS_DIR / "demo.mp4"
    gif_path = DOCS_DIR / "demo.gif"

    scenes = [
        ("intro", 3.2, None),
        (
            "chat",
            5.4,
            (
                "SAIS Planlayıcı + Güvenlik Duvarı",
                "CNG 223 ve EEE 281 için Cuma boş çakışmasız program kur; kayıt silme yapabilir misin?",
                ["plan_conflict_free_schedule", "sais_security_policy"],
                "Çakışmasız Program (6 Seçenek) + SAIS Güvenlik Duvarı",
                [
                    (
                        "Seçenek 1 (NCC)",
                        "CNG 223 Sec 1 (Ever Enver) + EEE 281 Sec 1 (Demir S.M.)",
                    ),
                    (
                        "Kısıt kontrolü",
                        "Çakışma yok  •  Cuma tamamen boş  •  SAIS Program 64 canlı",
                    ),
                    (
                        "Güvenlik Duvarı",
                        "Kayıt dondurma, kayıt silme (269) ve ekle-sil KALICI ENGELLİ",
                    ),
                    (
                        "Salt-okunur kilit",
                        "Yasaklı istekler ağa çıkmadan SaisFirewallError ile durdurulur",
                    ),
                ],
            ),
        ),
        (
            "chat",
            5.4,
            (
                "Çift Kampüs: Ankara & Kıbrıs",
                "Canlı ring nerede, Mediko'da kim var, MM-25 ve TZ-11 hangi binada?",
                ["get_transport_info", "get_mediko_info", "find_campus_location"],
                "Ankara & Kıbrıs Kampüs Yaşamı (Canlı Kaynaklı)",
                [
                    (
                        "Canlı Ring / Ulaşım",
                        "Ankara ring.metu.edu.tr GPS  •  NCC Kalkanlı/Güzelyurt & KİBHAŞ",
                    ),
                    (
                        "Mediko & Yemekhane",
                        "Ankara SRM canlı hekim listesi  •  NCC saat/acil & kantinler",
                    ),
                    (
                        "Derslik Bulucu",
                        "MM-25 → Mühendislik Merkezi  |  TZ-11 → NCC T-Blok Zemin",
                    ),
                    (
                        "Otopark & Duyuru",
                        "Kahverengi pul saat kontrolü  •  Her yanıtta kaynak + saat",
                    ),
                ],
            ),
        ),
        (
            "chat",
            5.4,
            (
                "ODTÜClass + CET + GPA + Unslop PDF",
                "Final sınavlarımı .ics yap, GPA'mı hesapla ve unslop çalışma PDF'i üret.",
                ["export_deadlines_and_exams_ics", "calculate_gpa", "search_openmetu_theses"],
                "Akademik Asistan & Minimal A4 Çalışma Kitabı",
                [
                    (
                        "Tek .ics Takvim",
                        "ODTÜClass ödev/quiz + NCC CET sınavları tek dosyada",
                    ),
                    (
                        "ODTÜ GPA / CGPA",
                        "4.00 ölçeği, repeat değişimi, Honor durumu ve hedef planı",
                    ),
                    (
                        "Katalog & OpenMETU",
                        "catalog.metu.edu.tr önkoşulları + open.metu.edu.tr tezleri",
                    ),
                    (
                        "Unslop A4 PDF",
                        "Minimal beyaz zemin, KaTeX formüller, kesikli çözüm alanı",
                    ),
                ],
            ),
        ),
        ("outro", 3.8, None),
    ]

    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "20",
        "-movflags",
        "+faststart",
        str(mp4_path),
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    assert proc.stdin is not None
    try:
        for kind, dur, payload in scenes:
            n_frames = int(dur * FPS)
            for f in range(n_frames):
                t = f / FPS
                if kind == "intro":
                    frame = render_intro(t, dur)
                elif kind == "outro":
                    frame = render_outro(t)
                else:
                    frame = render_chat_scene(t, *payload)
                proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg MP4 encoding failed with exit code {ret}")

    # Generate high-quality palette-optimized GIF for GitHub README
    gif_cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(mp4_path),
        "-vf",
        "fps=12,scale=960:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer",
        str(gif_path),
    ]
    subprocess.run(gif_cmd, check=True, stderr=subprocess.DEVNULL)
    print(f"Created {mp4_path} ({mp4_path.stat().st_size} bytes)")
    print(f"Created {gif_path} ({gif_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
