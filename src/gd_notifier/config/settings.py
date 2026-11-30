"""
Configuración centralizada del GDTools Discord Notifier.
Soporta personalización de dificultades a monitorizar, rutas, y comportamiento.
"""
import os
import json
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict, Any
from enum import Enum

from gd_notifier.gd_reader.dat_reader import GDDifficulty


class DifficultyFilter(str, Enum):
    """Filtros de dificultad predefinidos."""
    ALL = "all"                    # Todo
    HARDER_PLUS = "harder_plus"    # Harder (7 estrellas) +
    INSANE_PLUS = "insane_plus"    # Insane (8-9 estrellas) +
    DEMONS_ONLY = "demons_only"    # Solo Demons (Easy Demon+)
    HARD_DEMON_PLUS = "hard_demon_plus"  # Hard Demon+ (default)
    INSANE_DEMON_PLUS = "insane_demon_plus"
    EXTREME_ONLY = "extreme_only"  # Solo Extreme Demon


@dataclass
class DifficultyConfig:
    """Configuración de qué dificultades monitorizar."""
    # Filtro predefinido
    preset: DifficultyFilter = DifficultyFilter.HARD_DEMON_PLUS
    
    # O personalizado: lista de dificultades específicas a monitorizar
    custom_difficulties: List[int] = field(default_factory=list)  # Valores GDDifficulty
    
    # Umbral mínimo (rank numérico)
    min_difficulty_rank: int = GDDifficulty.HARD_DEMON
    
    # Incluir niveles sin dificultad determinada (NA)
    include_unknown: bool = False
    
    def should_notify(self, difficulty: GDDifficulty) -> bool:
        """Verifica si una dificultad debe notificar."""
        if difficulty == GDDifficulty.NA:
            return self.include_unknown
        
        # Si hay lista personalizada, usar esa
        if self.custom_difficulties:
            return int(difficulty) in self.custom_difficulties
        
        # Si no, usar preset
        rank = int(difficulty)
        
        preset_thresholds = {
            DifficultyFilter.ALL: GDDifficulty.AUTO,
            DifficultyFilter.HARDER_PLUS: GDDifficulty.HARDER,
            DifficultyFilter.INSANE_PLUS: GDDifficulty.INSANE,
            DifficultyFilter.DEMONS_ONLY: GDDifficulty.EASY_DEMON,
            DifficultyFilter.HARD_DEMON_PLUS: GDDifficulty.HARD_DEMON,
            DifficultyFilter.INSANE_DEMON_PLUS: GDDifficulty.INSANE_DEMON,
            DifficultyFilter.EXTREME_ONLY: GDDifficulty.EXTREME_DEMON,
        }
        
        threshold = preset_thresholds.get(self.preset, GDDifficulty.HARD_DEMON)
        return rank >= threshold
    
    def get_monitored_names(self) -> List[str]:
        """Nombres legibles de las dificultades monitorizadas."""
        if self.custom_difficulties:
            return [GDDifficulty(d).name for d in self.custom_difficulties if d in GDDifficulty._value2member_map_]
        
        preset_names = {
            DifficultyFilter.ALL: ["Auto", "Easy", "Normal", "Hard", "Harder", "Insane", "All Demons"],
            DifficultyFilter.HARDER_PLUS: ["Harder", "Insane", "All Demons"],
            DifficultyFilter.INSANE_PLUS: ["Insane", "All Demons"],
            DifficultyFilter.DEMONS_ONLY: ["Easy Demon", "Medium Demon", "Hard Demon", "Insane Demon", "Extreme Demon"],
            DifficultyFilter.HARD_DEMON_PLUS: ["Hard Demon", "Insane Demon", "Extreme Demon"],
            DifficultyFilter.INSANE_DEMON_PLUS: ["Insane Demon", "Extreme Demon"],
            DifficultyFilter.EXTREME_ONLY: ["Extreme Demon"],
        }
        return preset_names.get(self.preset, ["Hard Demon", "Insane Demon", "Extreme Demon"])


@dataclass
class DiscordConfig:
    """Configuración de Discord."""
    bot_token: str = ""
    user_id: int = 0
    guild_id: int = 0
    channel_name: str = "general"
    notify_in_channel: bool = True
    notify_via_dm: bool = False
    mention_everyone_on_hardest: bool = True
    mention_user_on_completion: bool = False
    embed_color: int = 0xE5483C  # Hard Demon red default


@dataclass
class GDConfig:
    """Configuración de Geometry Dash / GDTools."""
    username: str = ""
    gd_path: str = ""                    # Ruta a instalación de GD (para .dat)
    gdtools_data_dir: str = ""           # Ruta a datos de GDTools (para almacen.json)
    use_gdtools_fallback: bool = True    # Si falla .dat, usar GDTools
    sync_on_start: bool = False          # Intentar sync automático al iniciar


@dataclass
class BotConfig:
    """Configuración general del bot."""
    check_interval_seconds: int = 300        # 5 minutos
    notify_existing_on_start: bool = False   # Notificar completados previos al iniciar
    max_notifications_per_cycle: int = 10    # Límite anti-spam
    cache_file: str = "data/gd_cache.json"   # Archivo de caché
    log_level: str = "INFO"
    auto_update_check: bool = True           # Verificar actualizaciones
    language: str = "es"                     # es, en


@dataclass
class ImageConfig:
    """Configuración de generación de imágenes."""
    use_real_thumbnails: bool = True
    use_real_difficulty_icons: bool = True
    thumbnail_size: tuple = (400, 450)       # W, H del thumbnail grande
    panel_width: int = 200                   # Ancho panel info derecha
    show_attempts: bool = True
    show_best_percent: bool = True
    show_stars: bool = True
    show_downloads_likes: bool = False
    show_length: bool = False
    custom_footer: str = "Geometry Dash Notifier"


@dataclass
class AppConfig:
    """Configuración completa de la aplicación."""
    version: str = "2.0.0"
    difficulty: DifficultyConfig = field(default_factory=DifficultyConfig)
    discord: DiscordConfig = field(default_factory=DiscordConfig)
    gd: GDConfig = field(default_factory=GDConfig)
    bot: BotConfig = field(default_factory=BotConfig)
    image: ImageConfig = field(default_factory=ImageConfig)
    
    # Rutas internas (no configurables por usuario)
    _config_dir: Path = field(default_factory=lambda: Path.cwd() / "config", init=False)
    _data_dir: Path = field(default_factory=lambda: Path.cwd() / "data", init=False)
    
    def __post_init__(self):
        self._config_dir.mkdir(parents=True, exist_ok=True)
        self._data_dir.mkdir(parents=True, exist_ok=True)
        (self._data_dir / "cache").mkdir(parents=True, exist_ok=True)
    
    @property
    def config_file(self) -> Path:
        return self._config_dir / "settings.json"
    
    @property
    def cache_file(self) -> Path:
        return self._data_dir / "gd_cache.json"
    
    @property
    def cache_dir(self) -> Path:
        return self._data_dir / "cache"
    
    def to_dict(self) -> Dict[str, Any]:
        """Serializa a diccionario (excluye campos internos)."""
        return {
            "version": self.version,
            "difficulty": {
                "preset": self.difficulty.preset.value,
                "custom_difficulties": self.difficulty.custom_difficulties,
                "min_difficulty_rank": self.difficulty.min_difficulty_rank,
                "include_unknown": self.difficulty.include_unknown,
            },
            "discord": asdict(self.discord),
            "gd": asdict(self.gd),
            "bot": asdict(self.bot),
            "image": {
                "use_real_thumbnails": self.image.use_real_thumbnails,
                "use_real_difficulty_icons": self.image.use_real_difficulty_icons,
                "thumbnail_size": list(self.image.thumbnail_size),
                "panel_width": self.image.panel_width,
                "show_attempts": self.image.show_attempts,
                "show_best_percent": self.image.show_best_percent,
                "show_stars": self.image.show_stars,
                "show_downloads_likes": self.image.show_downloads_likes,
                "show_length": self.image.show_length,
                "custom_footer": self.image.custom_footer,
            },
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppConfig":
        """Crea AppConfig desde diccionario."""
        cfg = cls()
        
        if "difficulty" in data:
            d = data["difficulty"]
            cfg.difficulty = DifficultyConfig(
                preset=DifficultyFilter(d.get("preset", "hard_demon_plus")),
                custom_difficulties=d.get("custom_difficulties", []),
                min_difficulty_rank=d.get("min_difficulty_rank", GDDifficulty.HARD_DEMON),
                include_unknown=d.get("include_unknown", False),
            )
        
        if "discord" in data:
            cfg.discord = DiscordConfig(**data["discord"])
        
        if "gd" in data:
            cfg.gd = GDConfig(**data["gd"])
        
        if "bot" in data:
            cfg.bot = BotConfig(**data["bot"])
        
        if "image" in data:
            img = data["image"]
            cfg.image = ImageConfig(
                use_real_thumbnails=img.get("use_real_thumbnails", True),
                use_real_difficulty_icons=img.get("use_real_difficulty_icons", True),
                thumbnail_size=tuple(img.get("thumbnail_size", [400, 450])),
                panel_width=img.get("panel_width", 200),
                show_attempts=img.get("show_attempts", True),
                show_best_percent=img.get("show_best_percent", True),
                show_stars=img.get("show_stars", True),
                show_downloads_likes=img.get("show_downloads_likes", False),
                show_length=img.get("show_length", False),
                custom_footer=img.get("custom_footer", "Geometry Dash Notifier"),
            )
        
        return cfg
    
    def save(self):
        """Guarda configuración a JSON."""
        with open(self.config_file, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)
    
    @classmethod
    def load(cls) -> "AppConfig":
        """Carga configuración desde JSON, o crea default."""
        cfg = cls()
        if cfg.config_file.exists():
            try:
                with open(cfg.config_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                cfg = cls.from_dict(data)
            except Exception as e:
                print(f"Error cargando config, usando defaults: {e}")
        return cfg
    
    @classmethod
    def load_or_create(cls) -> "AppConfig":
        """Carga o crea configuración inicial."""
        cfg = cls.load()
        if not cfg.config_file.exists():
            cfg.save()  # Crea archivo default
        return cfg


# Configuración global singleton
_config: Optional[AppConfig] = None


def get_config() -> AppConfig:
    """Obtiene la configuración global (singleton)."""
    global _config
    if _config is None:
        _config = AppConfig.load_or_create()
    return _config


def set_config(cfg: AppConfig):
    """Establece la configuración global."""
    global _config
    _config = cfg


def reload_config() -> AppConfig:
    """Recarga configuración desde disco."""
    global _config
    _config = AppConfig.load()
    return _config


# ============================================================
# MIGRACIÓN DESDE .env ANTIGUO
# ============================================================

def migrate_from_env(env_path: Path) -> AppConfig:
    """Migra configuración desde archivo .env legacy."""
    import dotenv
    
    cfg = AppConfig()
    
    if not env_path.exists():
        return cfg
    
    # Cargar .env
    env_vars = dotenv.dotenv_values(env_path)
    
    # Discord
    if env_vars.get("DISCORD_BOT_TOKEN"):
        cfg.discord.bot_token = env_vars["DISCORD_BOT_TOKEN"]
    if env_vars.get("DISCORD_USER_ID"):
        cfg.discord.user_id = int(env_vars["DISCORD_USER_ID"])
    if env_vars.get("DISCORD_GUILD_ID"):
        cfg.discord.guild_id = int(env_vars["DISCORD_GUILD_ID"])
    if env_vars.get("DISCORD_CHANNEL_NAME"):
        cfg.discord.channel_name = env_vars["DISCORD_CHANNEL_NAME"]
    if env_vars.get("NOTIFY_IN_CHANNEL"):
        cfg.discord.notify_in_channel = env_vars["NOTIFY_IN_CHANNEL"].lower() == "true"
    
    # GD
    if env_vars.get("GD_USERNAME"):
        cfg.gd.username = env_vars["GD_USERNAME"]
    if env_vars.get("GDTOOLS_DATA_DIR"):
        cfg.gd.gdtools_data_dir = env_vars["GDTOOLS_DATA_DIR"]
    
    # Bot
    if env_vars.get("CHECK_INTERVAL"):
        cfg.bot.check_interval_seconds = int(env_vars["CHECK_INTERVAL"])
    if env_vars.get("MIN_DIFFICULTY"):
        # Mapear string a preset
        diff_map = {
            "harder": DifficultyFilter.HARDER_PLUS,
            "insane": DifficultyFilter.INSANE_PLUS,
            "easy_demon": DifficultyFilter.DEMONS_ONLY,
            "medium_demon": DifficultyFilter.DEMONS_ONLY,
            "hard_demon": DifficultyFilter.HARD_DEMON_PLUS,
            "insane_demon": DifficultyFilter.INSANE_DEMON_PLUS,
            "extreme": DifficultyFilter.EXTREME_ONLY,
        }
        cfg.difficulty.preset = diff_map.get(env_vars["MIN_DIFFICULTY"].lower(), DifficultyFilter.HARD_DEMON_PLUS)
    if env_vars.get("NOTIFY_EXISTING_ON_START"):
        cfg.bot.notify_existing_on_start = env_vars["NOTIFY_EXISTING_ON_START"].lower() == "true"
    
    cfg.save()
    return cfg