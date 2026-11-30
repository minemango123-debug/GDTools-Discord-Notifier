"""
Bot de Discord principal - Integra lector de GD, generador de imágenes y notificaciones.
"""
import asyncio
import json
import logging
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Optional, Set

import discord
from discord.ext import tasks

from gd_notifier.config.settings import get_config, AppConfig, DifficultyFilter
from gd_notifier.gd_reader.dat_reader import GDDatReader, GDLevelData, GDDifficulty
from gd_notifier.image_gen.generator import ImageGenerator, LevelImageData

logger = logging.getLogger(__name__)


@dataclass
class CachedCompletion:
    """Entrada de caché para completaciones ya notificadas."""
    level_id: int
    difficulty_rank: int
    timestamp: float
    is_hardest_at_time: bool = False


class GDCache:
    """Caché persistente de completaciones notificadas."""
    
    def __init__(self, cache_file: Path):
        self.cache_file = cache_file
        self.completions: Dict[int, CachedCompletion] = {}  # level_id -> data
        self.current_hardest_rank: int = 0
        self.current_hardest_id: int = 0
        self._load()
    
    def _load(self):
        if self.cache_file.exists():
            try:
                with open(self.cache_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for item in data.get("completions", []):
                    cc = CachedCompletion(**item)
                    self.completions[cc.level_id] = cc
                self.current_hardest_rank = data.get("current_hardest_rank", 0)
                self.current_hardest_id = data.get("current_hardest_id", 0)
                logger.info(f"Caché cargado: {len(self.completions)} completaciones, hardest rank: {self.current_hardest_rank}")
            except Exception as e:
                logger.error(f"Error cargando caché: {e}")
    
    def save(self):
        try:
            data = {
                "completions": [asdict(c) for c in self.completions.values()],
                "current_hardest_rank": self.current_hardest_rank,
                "current_hardest_id": self.current_hardest_id,
            }
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Error guardando caché: {e}")
    
    def is_known(self, level_id: int) -> bool:
        return level_id in self.completions
    
    def mark_notified(self, level_id: int, difficulty_rank: int, is_new_hardest: bool = False):
        self.completions[level_id] = CachedCompletion(
            level_id=level_id,
            difficulty_rank=difficulty_rank,
            timestamp=time.time(),
            is_hardest_at_time=is_new_hardest
        )
        if is_new_hardest:
            self.current_hardest_rank = difficulty_rank
            self.current_hardest_id = level_id
        self.save()
    
    def get_hardest(self) -> tuple[int, int]:
        return self.current_hardest_rank, self.current_hardest_id


class GDNotifierBot:
    """Bot principal que monitoriza completaciones y notifica por Discord."""
    
    def __init__(self, config: AppConfig):
        self.config = config
        self.cache = GDCache(config.cache_file)
        
        # Cliente Discord
        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True
        intents.dm_messages = True
        
        self.client = discord.Client(intents=intents)
        self.http_session: Optional[aiohttp.ClientSession] = None
        self.image_generator: Optional[ImageGenerator] = None
        self.gd_reader: Optional[GDDatReader] = None
        
        # Estado
        self._ready = False
        self._first_run = True
        self._channel: Optional[discord.TextChannel] = None
        self._target_user: Optional[discord.User] = None
        
        # Registrar event handlers
        self._setup_events()
    
    def _setup_events(self):
        @self.client.event
        async def on_ready():
            await self._on_ready()
        
        @self.client.event
        async def on_error(event, *args, **kwargs):
            logger.exception(f"Error en evento {event}")
    
    async def _on_ready(self):
        logger.info(f"Bot conectado: {self.client.user} (ID: {self.client.user.id})")
        
        # Encontrar guild y canal
        guild = self.client.get_guild(self.config.discord.guild_id)
        if not guild:
            logger.error(f"Guild {self.config.discord.guild_id} no encontrado")
            await self.client.close()
            return
        
        logger.info(f"Servidor: {guild.name} (ID: {guild.id})")
        
        # Buscar canal
        self._channel = discord.utils.get(guild.text_channels, name=self.config.discord.channel_name)
        if not self._channel:
            logger.error(f"Canal '{self.config.discord.channel_name}' no encontrado en {guild.name}")
            # Listar canales disponibles
            for ch in guild.text_channels:
                logger.info(f"  Canal disponible: #{ch.name}")
            await self.client.close()
            return
        
        logger.info(f"Canal de notificaciones: #{self._channel.name}")
        
        # Obtener usuario objetivo para DMs
        try:
            self._target_user = await self.client.fetch_user(self.config.discord.user_id)
            logger.info(f"Usuario objetivo: {self._target_user}")
        except Exception as e:
            logger.warning(f"No se pudo obtener usuario {self.config.discord.user_id}: {e}")
        
        # Inicializar lector GD
        await self._init_gd_reader()
        
        # Inicializar generador de imágenes
        if self.http_session is None:
            import aiohttp
            self.http_session = aiohttp.ClientSession()
        self.image_generator = ImageGenerator(self.http_session, self.config.cache_dir, self.config.image)
        
        # Primera carga
        if self._first_run:
            await self._check_completions(first_run=True)
            self._first_run = False
        
        # Iniciar loop de polling
        self._poll_loop.start()
        self._ready = True
        logger.info("Bot listo - Polling iniciado")
    
    async def _init_gd_reader(self):
        """Inicializa el lector de GD (dat o GDTools fallback)."""
        gd_cfg = self.config.gd
        
        # Intentar lector .dat nativo primero
        if gd_cfg.gd_path:
            try:
                self.gd_reader = GDDatReader(Path(gd_cfg.gd_path))
                logger.info(f"Lector .dat nativo inicializado: {gd_cfg.gd_path}")
                return
            except Exception as e:
                logger.warning(f"Error inicializando lector .dat: {e}")
        
        # Fallback a GDTools almacen.json
        if gd_cfg.use_gdtools_fallback and gd_cfg.gdtools_data_dir:
            try:
                from gd_notifier.gd_reader.gdtools_reader import GDToolsReader
                self.gd_reader = GDToolsReader(Path(gd_cfg.gdtools_data_dir))
                logger.info(f"Lector GDTools inicializado: {gd_cfg.gdtools_data_dir}")
                return
            except Exception as e:
                logger.warning(f"Error inicializando lector GDTools: {e}")
        
        # Auto-detectar GD
        try:
            self.gd_reader = GDDatReader()
            logger.info("Lector .dat auto-detectado")
            return
        except Exception as e:
            logger.warning(f"Auto-detección GD falló: {e}")
        
        raise RuntimeError("No se pudo inicializar ningún lector de GD. Configura gd_path o gdtools_data_dir.")
    
    @tasks.loop(seconds=300)  # Se actualiza desde config
    async def _poll_loop(self):
        """Loop principal de polling."""
        if not self._ready:
            return
        await self._check_completions()
    
    @_poll_loop.before_loop
    async def _before_poll(self):
        await self.client.wait_until_ready()
    
    async def _check_completions(self, first_run: bool = False):
        """Verifica nuevas completaciones."""
        if not self.gd_reader:
            logger.error("Lector GD no disponible")
            return
        
        try:
            # Obtener configuración de dificultad
            diff_cfg = self.config.difficulty
            min_difficulty = diff_cfg.preset.value if not diff_cfg.custom_difficulties else "custom"
            
            # Leer niveles completados
            completed = self.gd_reader.get_completed_levels(min_difficulty)
            logger.info(f"Chequeo: {len(completed)} niveles completados en rango monitorizado")
            
            # Filtrar nuevos
            new_completions = []
            for lvl in completed:
                if self.cache.is_known(lvl.level_id):
                    continue
                
                # Verificar filtro personalizado
                if diff_cfg.custom_difficulties and int(lvl.difficulty) not in diff_cfg.custom_difficulties:
                    continue
                
                new_completions.append(lvl)
            
            if not new_completions:
                if first_run:
                    logger.info("Primera ejecución: no hay nuevas completaciones (todo en caché)")
                return
            
            # Limitar notificaciones por ciclo
            max_notif = self.config.bot.max_notifications_per_cycle
            if len(new_completions) > max_notif:
                logger.warning(f"Muchas completaciones nuevas ({len(new_completions)}), limitando a {max_notif}")
                new_completions = new_completions[:max_notif]
            
            # Procesar cada completación nueva
            for lvl in new_completions:
                await self._notify_completion(lvl)
                
        except Exception as e:
            logger.exception(f"Error en check_completions: {e}")
    
    async def _notify_completion(self, lvl: GDLevelData):
        """Envía notificación de una completación."""
        try:
            # Determinar si es nuevo hardest
            current_hardest_rank, _ = self.cache.get_hardest()
            is_new_hardest = lvl.difficulty_rank() > current_hardest_rank
            
            # Preparar datos para imagen
            img_data = LevelImageData(
                level_name=lvl.level_name,
                creator_name=lvl.creator_name,
                difficulty=lvl.difficulty,
                stars=lvl.stars,
                downloads=lvl.downloads,
                likes=lvl.likes,
                length=lvl.length,
                attempts=lvl.total_attempts(),
                best_percent=lvl.best_percent(),
                is_new_hardest=is_new_hardest,
                level_id=lvl.level_id,
                is_completed=lvl.is_completed(),
            )
            
            # Generar imagen
            logger.info(f"Generando imagen para: {lvl.level_name} ({lvl.difficulty_name()})")
            img_bytes = await self.image_generator.generate(img_data)
            
            # Crear archivo Discord
            file = discord.File(io.BytesIO(img_bytes), filename=f"gd_{lvl.level_id}.png")
            
            # Preparar mensaje
            username = self.config.gd.username or "Jugador"
            diff_name = lvl.difficulty_name()
            
            # Embed
            embed = discord.Embed(
                title="🎮 Nivel Completado",
                description=f"**{username}** ha completado **{lvl.level_name}**",
                color=self.config.discord.embed_color
            )
            
            embed.add_field(name="Dificultad", value=f"{diff_name} ⭐{lvl.stars}", inline=True)
            embed.add_field(name="Creador", value=lvl.creator_name, inline=True)
            embed.add_field(name="Progreso", value=f"Intentos: **{lvl.total_attempts():,}** | Mejor: **{lvl.best_percent()}%**", inline=False)
            
            if is_new_hardest:
                embed.add_field(name="🏆 ¡NUEVO HARDEST!", value=f"Anterior hardest: rank {current_hardest_rank} → Nuevo: rank {lvl.difficulty_rank()}", inline=False)
            
            embed.set_footer(text=f"Geometry Dash • ID: {lvl.level_id}")
            embed.set_image(url=f"attachment://gd_{lvl.level_id}.png")
            
            # Enviar
            sent = False
            
            # 1. Canal (si configurado)
            if self.config.discord.notify_in_channel and self._channel:
                content = ""
                if is_new_hardest and self.config.discord.mention_everyone_on_hardest:
                    content = "@everyone "
                if self.config.discord.mention_user_on_completion and self._target_user:
                    content += f"{self._target_user.mention} "
                
                await self._channel.send(content=content or None, file=file, embed=embed)
                logger.info(f"✅ Enviado a #{self._channel.name}" + (" con @everyone" if is_new_hardest else ""))
                sent = True
            
            # 2. DM (si configurado y hay usuario)
            if self.config.discord.notify_via_dm and self._target_user:
                try:
                    # Re-generar archivo para DM (Discord no permite reutilizar)
                    file2 = discord.File(io.BytesIO(img_bytes), filename=f"gd_{lvl.level_id}.png")
                    await self._target_user.send(file=file2, embed=embed)
                    logger.info(f"✅ Enviado DM a {self._target_user}")
                    sent = True
                except discord.Forbidden:
                    logger.warning("No se pudo enviar DM (usuario tiene DMs cerrados)")
            
            if sent:
                # Marcar en caché
                self.cache.mark_notified(lvl.level_id, lvl.difficulty_rank(), is_new_hardest)
                logger.info(f"Completación registrada en caché: {lvl.level_name}")
            else:
                logger.warning("No se pudo enviar notificación (sin canal ni DM)")
                
        except Exception as e:
            logger.exception(f"Error notificando {lvl.level_name}: {e}")
    
    async def start(self):
        """Inicia el bot."""
        if not self.config.discord.bot_token:
            raise ValueError("DISCORD_BOT_TOKEN no configurado")
        
        logger.info("Iniciando bot...")
        await self.client.start(self.config.discord.bot_token)
    
    async def stop(self):
        """Detiene el bot."""
        self._poll_loop.cancel()
        if self.http_session:
            await self.http_session.close()
        await self.client.close()
        logger.info("Bot detenido")


# Import aiohttp aquí para evitar circular imports
import aiohttp
import io


# ============================================================
# READER GDTools (fallback)
# ============================================================

class GDToolsReader:
    """Lector de datos desde almacen.json de GDTools (fallback)."""
    
    DIFF_MAP = {
        "auto": 0, "easy": 1, "normal": 2, "hard": 3, "harder": 4, "insane": 5,
        "easyd": 6, "medd": 7, "hardd": 8, "insaned": 9, "extreme": 10,
    }
    DEMON_DIFFS = {"easyd", "medd", "hardd", "insaned", "extreme"}
    
    def __init__(self, gdtools_data_dir: Path):
        self.data_dir = gdtools_data_dir
        self.almacen_path = gdtools_data_dir / "almacen.json"
    
    def load(self, username: str) -> List[GDLevelData]:
        if not self.almacen_path.exists():
            raise FileNotFoundError(f"No existe {self.almacen_path}")
        
        with open(self.almacen_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        # Buscar usuario
        user_key = f"gdstats_user_{username.lower()}"
        if user_key not in data:
            raise ValueError(f"Usuario '{username}' no encontrado en almacen.json")
        
        user_data = json.loads(data[user_key])
        levels_data = user_data.get("levels", {})
        
        levels = []
        for lvl_id, lvl_data in levels_data.items():
            diff_str = lvl_data.get("difficulty", "").lower()
            difficulty = GDDifficulty(self.DIFF_MAP.get(diff_str, 0))
            
            lvl = GDLevelData(
                level_id=int(lvl_data.get("lid", lvl_id)),
                level_name=lvl_data.get("name", "Unknown"),
                creator_name=lvl_data.get("author", "Unknown"),
                difficulty=difficulty,
                stars=lvl_data.get("stars", 0),
                is_demon=diff_str in self.DEMON_DIFFS,
                demon_difficulty=0,
                downloads=0,
                likes=0,
                length=2,
                version=1,
                game_version=21,
                binary_version=35,
                requested_stars=0,
                two_player=False,
                official_song=0,
                custom_song=0,
                objects_count=0,
                local_attempts=lvl_data.get("attempts", 0),
                local_best_normal=lvl_data.get("best", 0),
                local_completed_normal=lvl_data.get("done", False),
            )
            levels.append(lvl)
        
        return levels
    
    def get_completed_levels(self, min_difficulty: str) -> List[GDLevelData]:
        # Mapear min_difficulty a threshold
        threshold_map = {
            "harder_plus": 4, "insane_plus": 5, "demons_only": 6,
            "hard_demon_plus": 8, "insane_demon_plus": 9, "extreme_only": 10,
        }
        threshold = threshold_map.get(min_difficulty, 8)
        
        levels = self.load(self.config.gd.username if hasattr(self, 'config') else "")
        return [l for l in levels if l.is_completed() and l.difficulty_rank() >= threshold]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    # Test básico
    try:
        reader = GDDatReader()
        levels = reader.get_completed_levels("hard_demon_plus")
        print(f"Niveles Hard Demon+: {len(levels)}")
        for l in levels[:5]:
            print(f"  {l.level_name} | {l.difficulty_name()} | {l.best_percent()}% | {l.total_attempts()} att")
    except Exception as e:
        print(f"Error: {e}")