"""
Generador de imágenes estilo GD Level List para notificaciones.
Thumbnail grande (400x450) + panel lateral de info (200px).
"""
import asyncio
import io
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from gd_notifier.config.settings import get_config, ImageConfig
from gd_notifier.gd_reader.dat_reader import GDDifficulty

logger = logging.getLogger(__name__)


# Colores oficiales de dificultad de GD
DIFFICULTY_COLORS = {
    GDDifficulty.AUTO: (0xF2, 0xB8, 0x4B),       # #F2B84B
    GDDifficulty.EASY: (0x35, 0xC0, 0xF2),       # #35C0F2
    GDDifficulty.NORMAL: (0x4F, 0xD4, 0x5A),     # #4FD45A
    GDDifficulty.HARD: (0xF5, 0xA6, 0x23),       # #F5A623
    GDDifficulty.HARDER: (0xF0, 0x50, 0x3C),     # #F0503C
    GDDifficulty.INSANE: (0xF0, 0x46, 0xB8),     # #F046B8
    GDDifficulty.EASY_DEMON: (0xB5, 0x7B, 0xFF), # #B57BFF
    GDDifficulty.MEDIUM_DEMON: (0xE5, 0x6B, 0xD0), # #E56BD0
    GDDifficulty.HARD_DEMON: (0xE5, 0x48, 0x3C), # #E5483C
    GDDifficulty.INSANE_DEMON: (0xB3, 0x24, 0x3A), # #B3243A
    GDDifficulty.EXTREME_DEMON: (0x6A, 0x1B, 0x3A), # #6A1B3A
    GDDifficulty.NA: (0x80, 0x80, 0x80),         # Gris
}

STAR_COLORS = {
    0: (0x80, 0x80, 0x80),
    1: (0xFF, 0xD7, 0x00), 2: (0xFF, 0xD7, 0x00), 3: (0xFF, 0xD7, 0x00),  # 1-3: Dorado
    4: (0x00, 0xB4, 0xD8), 5: (0x00, 0xB4, 0xD8), 6: (0x00, 0xB4, 0xD8),  # 4-6: Azul
    7: (0x9B, 0x59, 0xB6), 8: (0x9B, 0x59, 0xB6), 9: (0x9B, 0x59, 0xB6),  # 7-9: Morado
    10: (0xE7, 0x4C, 0x3C),  # 10: Rojo demon
}


@dataclass
class LevelImageData:
    """Datos para generar la imagen de notificación."""
    level_name: str
    creator_name: str
    difficulty: GDDifficulty
    stars: int
    downloads: int = 0
    likes: int = 0
    length: int = 2
    attempts: int = 0
    best_percent: int = 0
    is_new_hardest: bool = False
    level_id: Optional[int] = None
    is_completed: bool = True


class ImageGenerator:
    """Genera imágenes de notificación estilo GD Level List."""
    
    def __init__(self, session: aiohttp.ClientSession, cache_dir: Path, config: Optional[ImageConfig] = None):
        self.session = session
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.config = config or get_config().image
        
        # Fuentes
        self.font_path = self._find_font()
        self._font_cache: dict[Tuple[int, bool], ImageFont.FreeTypeFont] = {}
    
    def _find_font(self) -> Optional[str]:
        """Busca una fuente disponible en el sistema."""
        candidates = [
            # Windows
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",  # Bold
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            # Linux
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            # macOS
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/Arial.ttf",
        ]
        for c in candidates:
            if Path(c).exists():
                return c
        return None
    
    def _get_font(self, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
        """Obtiene fuente con caché."""
        key = (size, bold)
        if key in self._font_cache:
            return self._font_cache[key]
        
        if self.font_path:
            try:
                font_file = self.font_path
                if bold and "Bold" not in self.font_path and "bd" not in self.font_path.lower():
                    # Intentar variante bold
                    bold_path = self.font_path.replace(".ttf", "-Bold.ttf").replace(".ttc", "-Bold.ttc")
                    bold_path = bold_path.replace(".ttf", "bd.ttf").replace(".ttc", "bd.ttc")
                    if Path(bold_path).exists():
                        font_file = bold_path
                font = ImageFont.truetype(font_file, size)
            except Exception:
                font = ImageFont.load_default()
        else:
            font = ImageFont.load_default()
        
        self._font_cache[key] = font
        return font
    
    def _get_difficulty_color(self, difficulty: GDDifficulty) -> Tuple[int, int, int]:
        return DIFFICULTY_COLORS.get(difficulty, (0x80, 0x80, 0x80))
    
    def _get_star_color(self, stars: int) -> Tuple[int, int, int]:
        if stars >= 10:
            return STAR_COLORS[10]
        for k in sorted(STAR_COLORS.keys(), reverse=True):
            if stars >= k:
                return STAR_COLORS[k]
        return STAR_COLORS[0]
    
    def _draw_rounded_rect(self, draw: ImageDraw.Draw, xy: tuple, radius: int, fill: tuple):
        x1, y1, x2, y2 = xy
        draw.rounded_rectangle(xy, radius=radius, fill=fill)
    
    def _draw_star(self, draw: ImageDraw.Draw, center_x: int, center_y: int, size: int, color: tuple):
        """Dibuja una estrella de 5 puntas."""
        import math
        points = []
        for i in range(10):
            angle = math.pi * i / 5 - math.pi / 2
            r = size if i % 2 == 0 else size * 0.4
            x = center_x + r * math.cos(angle)
            y = center_y + r * math.sin(angle)
            points.append((x, y))
        draw.polygon(points, fill=color)
    
    async def _download_thumbnail(self, level_id: int) -> Optional[Image.Image]:
        """Descarga thumbnail del nivel desde fuentes de GD."""
        urls = [
            f"https://levelthumbs.prevter.me/thumbnail/{level_id}",
            f"https://levelthumbs.prevter.me/thumbnail/{level_id}/small",
            f"https://raw.githubusercontent.com/cdc-sys/level-thumbnails/main/thumbs/{level_id}.png",
            f"https://raw.githubusercontent.com/cdc-sys/level-thumbnails/main/thumbs/{level_id}.webp",
        ]
        
        for url in urls:
            try:
                async with self.session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        img = Image.open(io.BytesIO(data)).convert("RGBA")
                        return img
            except Exception:
                continue
        return None
    
    async def _download_gd_difficulty_icon(self, difficulty: GDDifficulty) -> Optional[Image.Image]:
        """Descarga el icono oficial de dificultad de GD."""
        icon_map = {
            GDDifficulty.AUTO: "auto",
            GDDifficulty.EASY: "easy",
            GDDifficulty.NORMAL: "normal",
            GDDifficulty.HARD: "hard",
            GDDifficulty.HARDER: "harder",
            GDDifficulty.INSANE: "insane",
            GDDifficulty.EASY_DEMON: "easy_demon",
            GDDifficulty.MEDIUM_DEMON: "medium_demon",
            GDDifficulty.HARD_DEMON: "hard_demon",
            GDDifficulty.INSANE_DEMON: "insane_demon",
            GDDifficulty.EXTREME_DEMON: "extreme_demon",
        }
        
        icon_name = icon_map.get(difficulty)
        if not icon_name:
            return None
        
        # Verificar cache local
        cache_file = self.cache_dir / f"diff_icon_{icon_name}.png"
        if cache_file.exists():
            try:
                return Image.open(cache_file).convert("RGBA")
            except Exception:
                pass
        
        # URLs de iconos
        urls = [
            f"https://cdn.jsdelivr.net/gh/cdc-sys/gd-difficulty-icons@main/icons/{icon_name}.png",
            f"https://cdn.jsdelivr.net/gh/cdc-sys/gd-difficulty-icons@main/icons/{icon_name}@2x.png",
            f"https://raw.githubusercontent.com/cdc-sys/gd-difficulty-icons/main/icons/{icon_name}.png",
            f"https://raw.githubusercontent.com/cdc-sys/gd-difficulty-icons/main/icons/{icon_name}@2x.png",
        ]
        
        for url in urls:
            try:
                async with self.session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        img = Image.open(io.BytesIO(data)).convert("RGBA")
                        # Guardar en cache
                        try:
                            img.save(cache_file, "PNG")
                        except Exception:
                            pass
                        return img
            except Exception:
                continue
        return None
    
    def _draw_gd_difficulty_fallback(self, draw: ImageDraw.Draw, x: int, y: int, size: int, diff_color: tuple, is_demon: bool):
        """Dibuja icono de dificultad estilo GD cuando no hay imagen real."""
        cx = x + size // 2
        cy = y + size // 2
        radius = min(size // 2 - 8, 50)
        
        # Círculo exterior con color de dificultad
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=diff_color)
        
        # Círculo interior más oscuro
        inner_r = radius - 8
        draw.ellipse((cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r), fill=(0x1A, 0x1A, 0x20))
        
        # Icono central según dificultad
        if is_demon:
            # Cara de demonio (triángulo invertido + cuernos sutiles)
            draw.polygon([
                (cx, cy - inner_r + 8),
                (cx - inner_r + 6, cy + inner_r - 6),
                (cx + inner_r - 6, cy + inner_r - 6)
            ], fill=diff_color)
            # Cuernos
            draw.polygon([(cx - 10, cy - inner_r + 4), (cx - 16, cy - inner_r - 4), (cx - 4, cy - inner_r + 4)], fill=diff_color)
            draw.polygon([(cx + 10, cy - inner_r + 4), (cx + 16, cy - inner_r - 4), (cx + 4, cy - inner_r + 4)], fill=diff_color)
        else:
            # Cubo simple (cuadrado rotado)
            import math
            cube_size = inner_r - 4
            points = []
            for i in range(4):
                angle = math.pi * i / 2 + math.pi / 4
                px = cx + cube_size * math.cos(angle)
                py = cy + cube_size * math.sin(angle)
                points.append((px, py))
            draw.polygon(points, fill=diff_color)
            # Detalle interno
            inner_cube = cube_size * 0.5
            points2 = []
            for i in range(4):
                angle = math.pi * i / 2 + math.pi / 4
                px = cx + inner_cube * math.cos(angle)
                py = cy + inner_cube * math.sin(angle)
                points2.append((px, py))
            draw.polygon(points2, fill=(0x1A, 0x1A, 0x20))
    
    async def generate(self, data: LevelImageData) -> bytes:
        """Genera la imagen de notificación - THUMBNAIL GRANDE + panel info."""
        cfg = self.config
        
        # Dimensiones
        thumb_w, thumb_h = cfg.thumbnail_size
        panel_w = cfg.panel_width
        WIDTH = thumb_w + panel_w
        HEIGHT = thumb_h
        
        # Colores
        diff_color = self._get_difficulty_color(data.difficulty)
        bg_color = (0x18, 0x1D, 0x26)      # #181D26
        card_bg = (0x1A, 0x20, 0x2A)
        card_border = (0x2A, 0x32, 0x41)
        text_main = (0xF0, 0xF0, 0xF0)
        text_muted = (0x99, 0x99, 0x99)
        text_dim = (0x77, 0x77, 0x77)
        accent_green = (0x4A, 0xDE, 0x80)   # #4ADE80
        tag_green_bg = (0x22, 0x3B, 0x34)   # #223B34
        star_gold = (0xFF, 0xD7, 0x00)
        
        # Crear imagen base
        img = Image.new("RGBA", (WIDTH, HEIGHT), bg_color)
        draw = ImageDraw.Draw(img)
        
        # === THUMBNAIL GRANDE (izquierda) ===
        thumb_x, thumb_y = 0, 0
        
        # Fondo del área thumbnail
        thumb_rect = (thumb_x, thumb_y, thumb_x + thumb_w, thumb_y + thumb_h)
        self._draw_rounded_rect(draw, thumb_rect, 0, (0x10, 0x14, 0x1A))
        # Borde derecho separador
        draw.line((thumb_w, 0, thumb_w, HEIGHT), fill=card_border, width=1)
        
        thumb_pasted = False
        
        # 1. Intentar descargar thumbnail real
        if cfg.use_real_thumbnails and data.level_id:
            thumb = await self._download_thumbnail(data.level_id)
            if thumb:
                thumb = thumb.convert("RGBA")
                # Cover: llenar manteniendo aspect ratio
                thumb_ratio = thumb.width / thumb.height
                target_ratio = thumb_w / thumb_h
                if thumb_ratio > target_ratio:
                    new_h = thumb_h
                    new_w = int(thumb_h * thumb_ratio)
                else:
                    new_w = thumb_w
                    new_h = int(thumb_w / thumb_ratio)
                thumb = thumb.resize((new_w, new_h), Image.Resampling.LANCZOS)
                # Centrar
                paste_x = thumb_x + (thumb_w - new_w) // 2
                paste_y = thumb_y + (thumb_h - new_h) // 2
                img.paste(thumb, (paste_x, paste_y), thumb)
                thumb_pasted = True
        
        # 2. Placeholder con icono dificultad grande
        if not thumb_pasted:
            diff_icon = await self._download_gd_difficulty_icon(data.difficulty)
            if diff_icon:
                diff_icon = diff_icon.convert("RGBA")
                icon_size = min(thumb_w, thumb_h) - 60
                diff_icon.thumbnail((icon_size, icon_size), Image.Resampling.LANCZOS)
                paste_x = thumb_x + (thumb_w - diff_icon.width) // 2
                paste_y = thumb_y + (thumb_h - diff_icon.height) // 2
                img.paste(diff_icon, (paste_x, paste_y), diff_icon)
                thumb_pasted = True
        
        # 3. Fallback dibujado
        if not thumb_pasted:
            cx = thumb_x + thumb_w // 2
            cy = thumb_y + thumb_h // 2
            self._draw_gd_difficulty_fallback(draw, cx - 100, cy - 100, 200, diff_color, data.difficulty >= GDDifficulty.EASY_DEMON)
        
        # Overlay degradado para legibilidad (más oscuro abajo)
        overlay = Image.new("RGBA", (thumb_w, thumb_h), (0, 0, 0, 0))
        overlay_draw = ImageDraw.Draw(overlay)
        for y in range(thumb_h):
            alpha = int(180 * (y / thumb_h) ** 1.5)
            overlay_draw.line((0, y, thumb_w, y), fill=(0, 0, 0, alpha))
        img.paste(overlay, (thumb_x, thumb_y), overlay)
        
        # === INFO PANEL (derecha) ===
        info_x = thumb_w
        info_w = panel_w
        
        panel_rect = (info_x, 0, WIDTH, HEIGHT)
        self._draw_rounded_rect(draw, panel_rect, 0, card_bg)
        draw.rounded_rectangle(panel_rect, radius=0, outline=card_border, width=1)
        
        # Esquinas redondeadas derecha
        corner_r = 9
        draw.pieslice((WIDTH - corner_r*2, 0, WIDTH, corner_r*2), 270, 360, fill=card_bg)
        draw.pieslice((WIDTH - corner_r*2, 0, WIDTH, corner_r*2), 270, 360, outline=card_border, width=1)
        draw.pieslice((WIDTH - corner_r*2, HEIGHT - corner_r*2, WIDTH, HEIGHT), 0, 90, fill=card_bg)
        draw.pieslice((WIDTH - corner_r*2, HEIGHT - corner_r*2, WIDTH, HEIGHT), 0, 90, outline=card_border, width=1)
        
        # Barra acento vertical (color dificultad)
        draw.rectangle((info_x, 0, info_x + 4, HEIGHT), fill=diff_color)
        
        # Contenido del panel
        pad = 20
        content_x = info_x + 4 + pad
        content_w = info_w - 4 - pad * 2
        
        # ============================================================
        # NUEVO HARDEST BADGE (arriba)
        # ============================================================
        y_pos = pad
        if data.is_new_hardest:
            badge_font = self._get_font(13, True)
            badge_text = "NUEVO HARDEST"
            bp_x, bp_y = 16, 6
            bw = draw.textlength(badge_text, font=badge_font) + bp_x * 2
            bh = 28
            badge_x = info_x + 4 + (info_w - 4 - bw) // 2
            badge_y = pad
            draw.rounded_rectangle(
                (badge_x, badge_y, badge_x + bw, badge_y + bh),
                radius=8, fill=star_gold
            )
            draw.text((badge_x + bp_x, badge_y + bp_y), badge_text, font=badge_font, fill=(0x1A, 0x15, 0x00))
            y_pos = badge_y + bh + 16
        
        # ============================================================
        # ICONO DIFICULTAD + ESTRELLAS
        # ============================================================
        icon_y = y_pos
        diff_icon = None
        if cfg.use_real_difficulty_icons:
            diff_icon = await self._download_gd_difficulty_icon(data.difficulty)
        
        if diff_icon:
            diff_icon = diff_icon.convert("RGBA")
            diff_icon.thumbnail((48, 48), Image.Resampling.LANCZOS)
            icon_x = content_x + (content_w - diff_icon.width) // 2
            img.paste(diff_icon, (icon_x, icon_y), diff_icon)
            diff_icon_bottom = icon_y + diff_icon.height
        else:
            # Fallback dibujado
            self._draw_gd_difficulty_fallback(draw, content_x + (content_w - 48)//2, icon_y, 48, diff_color, data.difficulty >= GDDifficulty.EASY_DEMON)
            diff_icon_bottom = icon_y + 48
        
        # Estrellas
        stars_y = diff_icon_bottom + 12
        star_size = 12
        stars_x = content_x + (content_w - (min(data.stars, 10) * (star_size + 3))) // 2
        for i in range(min(data.stars, 10)):
            star_color_i = self._get_star_color(i + 1)
            self._draw_star(draw, stars_x + star_size // 2, stars_y + star_size // 2, star_size // 2, star_color_i)
            stars_x += star_size + 3
        if data.stars > 10:
            star_font = self._get_font(11, True)
            stars_x += 6
            draw.text((stars_x, stars_y), f"+{data.stars - 10}", font=star_font, fill=star_gold)
        
        # ============================================================
        # NOMBRE DEL NIVEL
        # ============================================================
        name_y = stars_y + 30
        name_font = self._get_font(18, True)
        level_name = data.level_name
        while draw.textlength(level_name, font=name_font) > content_w - 10 and len(level_name) > 8:
            level_name = level_name[:-1] + "…"
        name_w = draw.textlength(level_name, font=name_font)
        draw.text((content_x + (content_w - name_w) // 2, name_y), level_name, font=name_font, fill=text_main)
        
        # Tag "Completado"
        tag_font = self._get_font(11, True)
        tag_text = "Completado" if data.is_completed else "Pendiente"
        tag_color = accent_green if data.is_completed else (0xFF, 0xA5, 0x00)
        tag_bg = tag_green_bg if data.is_completed else (0x3D, 0x30, 0x10)
        tag_y = name_y + name_font.size + 8
        tag_w = draw.textlength(tag_text, font=tag_font) + 16
        tag_h = 20
        tag_x = content_x + (content_w - tag_w) // 2
        draw.rounded_rectangle(
            (tag_x, tag_y, tag_x + tag_w, tag_y + tag_h),
            radius=4, fill=tag_bg
        )
        draw.text((tag_x + 8, tag_y + 4), tag_text, font=tag_font, fill=tag_color)
        
        # ============================================================
        # AUTOR
        # ============================================================
        author_y = tag_y + tag_h + 16
        author_font = self._get_font(13, False)
        author_text = f"por {data.creator_name}"
        author_w = draw.textlength(author_text, font=author_font)
        draw.text((content_x + (content_w - author_w) // 2, author_y), author_text, font=author_font, fill=text_muted)
        
        # ============================================================
        # MÉTRICAS (abajo, opcionales)
        # ============================================================
        if cfg.show_attempts or cfg.show_best_percent:
            metrics_y = author_y + 30
            metric_font = self._get_font(11, False)
            metric_val_font = self._get_font(12, True)
            
            parts = []
            if cfg.show_attempts and data.attempts > 0:
                parts.append(("Intentos", f"{data.attempts:,}", text_main))
            if cfg.show_best_percent and data.best_percent >= 0:
                best_color = accent_green if data.best_percent >= 100 else (0xFF, 0xA5, 0x00)
                parts.append(("Mejor", f"{data.best_percent}%", best_color))
            
            if parts:
                # Calcular ancho total para centrar
                total_w = 0
                for label, val, _ in parts:
                    total_w += draw.textlength(label + " ", font=metric_font)
                    total_w += draw.textlength(val, font=metric_val_font)
                    total_w += 20  # separador
                total_w -= 20
                
                start_x = content_x + (content_w - total_w) // 2
                x = start_x
                for label, val, color in parts:
                    draw.text((x, metrics_y), label, font=metric_font, fill=text_dim)
                    label_w = draw.textlength(label + " ", font=metric_font)
                    x += label_w
                    draw.text((x, metrics_y), val, font=metric_val_font, fill=color)
                    val_w = draw.textlength(val, font=metric_val_font)
                    x += val_w + 20
        
        # Footer
        if cfg.custom_footer:
            footer_font = self._get_font(9, False)
            footer_y = HEIGHT - 18
            footer_w = draw.textlength(cfg.custom_footer, font=footer_font)
            draw.text((info_x + (info_w - footer_w) // 2, footer_y), cfg.custom_footer, font=footer_font, fill=text_dim)
        
        # Guardar a bytes
        output = io.BytesIO()
        img.save(output, format="PNG", optimize=True)
        return output.getvalue()


async def test_image_gen():
    """Test del generador de imágenes."""
    async with aiohttp.ClientSession() as session:
        from gd_notifier.config.settings import AppConfig
        cfg = AppConfig()
        gen = ImageGenerator(session, cfg.cache_dir, cfg.image)
        data = LevelImageData(
            level_name="BuTiTi II",
            creator_name="Sea",
            difficulty=GDDifficulty.INSANE_DEMON,
            stars=10,
            downloads=0,
            likes=0,
            length=3,
            attempts=2500,
            best_percent=100,
            is_new_hardest=False,
            level_id=37259527,
        )
        img_bytes = await gen.generate(data)
        with open("test_notification.png", "wb") as f:
            f.write(img_bytes)
        print(f"Imagen generada: {len(img_bytes)} bytes")
        print("Guardado: test_notification.png")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(test_image_gen())