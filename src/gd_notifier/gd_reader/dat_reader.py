"""
Lector directo de archivos .dat de Geometry Dash.
Lee niveles locales, intentos, completaciones y dificultades sin depender de GDTools.
"""
import os
import struct
import zlib
import base64
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from enum import IntEnum

logger = logging.getLogger(__name__)


class GDDifficulty(IntEnum):
    """Dificultades oficiales de Geometry Dash (valores numéricos del juego)."""
    NA = 0
    AUTO = 1
    EASY = 2
    NORMAL = 3
    HARD = 4
    HARDER = 5
    INSANE = 6
    EASY_DEMON = 7
    MEDIUM_DEMON = 8
    HARD_DEMON = 9
    INSANE_DEMON = 10
    EXTREME_DEMON = 11
    
    # Rating thresholds para auto-detección
    DEMON_THRESHOLD = 7
    HARDER_THRESHOLD = 5  # Harder (7 estrellas) en adelante


@dataclass
class GDLevelData:
    """Datos de un nivel desde los archivos .dat de GD."""
    level_id: int              # ID numérico del nivel
    level_name: str            # Nombre del nivel
    creator_name: str          # Creador
    difficulty: GDDifficulty   # Dificultad (enum)
    stars: int                 # Estrellas (0-10)
    is_demon: bool             # Es demon
    demon_difficulty: int      # Sub-tipo demon (0-4) si es demon
    downloads: int             # Descargas
    likes: int                 # Likes
    length: int                # Longitud (0=Tiny, 1=Short, 2=Medium, 3=Long, 4=XL, 5=Platformer)
    version: int               # Versión del nivel
    game_version: int          # Versión de GD al crear
    binary_version: int        # Versión binaria
    requested_stars: int       # Estrellas pedidas
    two_player: bool           # Modo 2 jugadores
    official_song: int         # ID canción oficial
    custom_song: int           # ID canción custom
    objects_count: int         # Cantidad de objetos
    
    # Datos de progreso local (desde CCGameManager.dat)
    local_attempts: int = 0            # Intentos oficiales
    local_jumps: int = 0               # Saltos totales
    local_best_normal: int = 0         # Mejor % modo normal
    local_best_practice: int = 0       # Mejor % modo práctica
    local_completed_normal: bool = False   # Completado normal
    local_completed_practice: bool = False # Completado práctica
    local_has_checkpoints: bool = False    # Tiene checkpoints
    local_level_data: bytes = b""      # Datos binarios crudos del nivel
    
    # Metadatos extra
    is_local: bool = True              # Nivel local vs online
    is_editor: bool = False            # En editor
    last_played: float = 0             # Timestamp última vez jugado
    
    def difficulty_name(self) -> str:
        """Nombre legible de la dificultad."""
        names = {
            GDDifficulty.AUTO: "Auto",
            GDDifficulty.EASY: "Easy",
            GDDifficulty.NORMAL: "Normal",
            GDDifficulty.HARD: "Hard",
            GDDifficulty.HARDER: "Harder",
            GDDifficulty.INSANE: "Insane",
            GDDifficulty.EASY_DEMON: "Easy Demon",
            GDDifficulty.MEDIUM_DEMON: "Medium Demon",
            GDDifficulty.HARD_DEMON: "Hard Demon",
            GDDifficulty.INSANE_DEMON: "Insane Demon",
            GDDifficulty.EXTREME_DEMON: "Extreme Demon",
        }
        return names.get(self.difficulty, f"Unknown({self.difficulty})")
    
    def difficulty_rank(self) -> int:
        """Rank numérico para comparar (mayor = más difícil)."""
        return int(self.difficulty)
    
    def is_harder_or_above(self) -> bool:
        """Harder (7 estrellas) o superior."""
        return self.difficulty_rank() >= GDDifficulty.HARDER
    
    def is_demon_or_above(self) -> bool:
        """Easy Demon o superior."""
        return self.difficulty_rank() >= GDDifficulty.EASY_DEMON
    
    def is_hard_demon_or_above(self) -> bool:
        """Hard Demon o superior."""
        return self.difficulty_rank() >= GDDifficulty.HARD_DEMON
    
    def should_notify(self, min_difficulty: str) -> bool:
        """Verifica si este nivel debería notificar según dificultad mínima."""
        min_map = {
            "harder": GDDifficulty.HARDER,
            "insane": GDDifficulty.INSANE,
            "easy_demon": GDDifficulty.EASY_DEMON,
            "medium_demon": GDDifficulty.MEDIUM_DEMON,
            "hard_demon": GDDifficulty.HARD_DEMON,
            "insane_demon": GDDifficulty.INSANE_DEMON,
            "extreme_demon": GDDifficulty.EXTREME_DEMON,
        }
        threshold = min_map.get(min_difficulty.lower(), GDDifficulty.HARD_DEMON)
        return self.difficulty_rank() >= threshold
    
    def total_attempts(self) -> int:
        """Intentos totales estimados."""
        return self.local_attempts
    
    def best_percent(self) -> int:
        """Mejor porcentaje (normal o práctica)."""
        return max(self.local_best_normal, self.local_best_practice)
    
    def is_completed(self) -> bool:
        """Completado en cualquier modo."""
        return self.local_completed_normal or self.local_completed_practice


class GDDatReader:
    """
    Lee archivos .dat nativos de Geometry Dash.
    
    Archivos principales:
    - CCGameManager.dat: Progreso local, intentos, completaciones
    - CCLocalLevels.dat: Niveles creados/guardados localmente
    - CCGameManager.dat: Configuración, usuarios, etc.
    """
    
    # Rutas típicas de GD
    GD_PATHS = [
        # Steam
        Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "Steam" / "steamapps" / "common" / "Geometry Dash",
        # Instalador standalone
        Path(os.environ.get("LOCALAPPDATA", "")) / "GeometryDash",
        # AppData Roaming
        Path(os.environ.get("APPDATA", "")) / "GeometryDash",
        # Windows Store / UWP
        Path(os.environ.get("LOCALAPPDATA", "")) / "Packages" / "RobTopGames.GeometryDash_*" / "LocalState",
    ]
    
    def __init__(self, custom_path: Optional[Path] = None):
        self.gd_path = custom_path or self._find_gd_path()
        self.ccgm_path = self.gd_path / "CCGameManager.dat"
        self.ccll_path = self.gd_path / "CCLocalLevels.dat"
        
        # Caché de datos parseados
        self._levels_cache: Dict[int, GDLevelData] = {}
        _ = self._parse_all()
    
    def _find_gd_path(self) -> Path:
        """Busca la carpeta de instalación de Geometry Dash."""
        for path in self.GD_PATHS:
            if path.exists():
                # Verificar que tiene los .dat
                if (path / "CCGameManager.dat").exists() or (path / "CCLocalLevels.dat").exists():
                    logger.info(f"GD encontrado en: {path}")
                    return path
        
        # Fallback: buscar en toda la unidad C: (lento, solo primera vez)
        logger.warning("GD no encontrado en rutas estándar, buscando...")
        for root in [Path("C:/"), Path("D:/")]:
            try:
                for match in root.rglob("CCGameManager.dat"):
                    if match.parent.name in ("Geometry Dash", "GeometryDash", "Geometry Dash (Steam)"):
                        return match.parent
            except (PermissionError, OSError):
                continue
        
        raise FileNotFoundError(
            "No se encontró Geometry Dash. "
            "Especifica la ruta manualmente con custom_path="
        )
    
    def _parse_all(self) -> Dict[int, GDLevelData]:
        """Parsea todos los archivos .dat y construye el índice de niveles."""
        self._levels_cache.clear()
        
        # 1. Parsear CCLocalLevels.dat (niveles locales + descargados)
        if self.ccll_path.exists():
            local_levels = self._parse_cclocal_levels(self.ccll_path)
            for lvl in local_levels:
                self._levels_cache[lvl.level_id] = lvl
        
        # 2. Parsear CCGameManager.dat (progreso, intentos, completaciones)
        if self.ccgm_path.exists():
            progress_data = self._parse_ccgame_manager(self.ccgm_path)
            self._merge_progress(progress_data)
        
        logger.info(f"Parseados {len(self._levels_cache)} niveles desde .dat de GD")
        return self._levels_cache
    
    def _parse_cclocal_levels(self, path: Path) -> List[GDLevelData]:
        """Parsea CCLocalLevels.dat - contiene metadata de niveles."""
        levels = []
        try:
            with open(path, "rb") as f:
                data = f.read()
            
            # Formato: zlib compressed -> base64 -> plist-like binary
            # Intentar descomprimir
            try:
                if data.startswith(b"bplist"):
                    # Ya es plist binario
                    decompressed = data
                else:
                    # Probablemente zlib + base64
                    decoded = base64.b64decode(data)
                    decompressed = zlib.decompress(decoded)
            except Exception:
                decompressed = data
            
            # Parsear estructura plist-like (simplificado)
            # En la práctica, GD usa un formato propietario basado en cocos2d
            # Usamos heurísticas para extraer level strings
            levels = self._extract_levels_from_binary(decompressed)
            
        except Exception as e:
            logger.error(f"Error parseando CCLocalLevels.dat: {e}")
        
        return levels
    
    def _extract_levels_from_binary(self, data: bytes) -> List[GDLevelData]:
        """
        Extrae niveles del binario de CCLocalLevels.dat.
        GD usa un formato: count + [level_string_length + level_string]...
        """
        levels = []
        
        # Buscar patrones de level strings (k:v pairs codificados)
        # Level strings en GD empiezan típicamente con "1:" (level ID)
        # y contienen pares clave:valor separados por ":"
        
        # Buscar "1:" que indica inicio de level data
        pos = 0
        while True:
            idx = data.find(b"1:", pos)
            if idx == -1:
                break
            
            # Intentar extraer level string completo
            # Buscar fin: siguiente "1:" o fin de datos razonable
            next_idx = data.find(b"1:", idx + 2)
            if next_idx == -1:
                next_idx = min(idx + 5000, len(data))
            
            chunk = data[idx:next_idx]
            level = self._parse_level_string(chunk)
            if level:
                levels.append(level)
            
            pos = idx + 2
        
        return levels
    
    def _parse_level_string(self, data: bytes) -> Optional[GDLevelData]:
        """Parsea un level string de GD (formato k:v;k:v;...)."""
        try:
            # Convertir a string, manejando bytes no-ASCII
            text = data.decode("utf-8", errors="ignore")
            
            # Buscar pares clave:valor
            # Formato: 1:levelID:2:name:3:creator:4:desc... etc
            parts = text.split(":")
            if len(parts) < 10:
                return None
            
            # Mapeo de claves GD (basado en formato conocido)
            # 1=levelID, 2=name, 3=creator, 4=desc(base64), 5=difficulty, 6=stars, 
            # 8=downloads, 9=likes, 10=length, 13=version, 14=gameVersion, 
            # 17=demonDifficulty, 18=starsRequested, 25=auto, 27=twoPlayer, 
            # 28=officialSong, 29=customSong, 37=coins, 38=coinsVerified, 
            # 39=requestStars, 40=isEpic, 41=isLegendary, 42=isMythic, 
            # 43=objectCount, 45=...
            
            level_data = {}
            i = 0
            while i < len(parts) - 1:
                key = parts[i]
                val = parts[i + 1]
                if key.isdigit():
                    level_data[int(key)] = val
                i += 2
            
            # Extraer campos requeridos
            level_id = int(level_data.get(1, 0))
            if level_id == 0:
                return None
            
            # Nombre (base64 decoded)
            name_b64 = level_data.get(2, "")
            try:
                name = base64.b64decode(name_b64).decode("utf-8", errors="ignore")
            except Exception:
                name = "Unknown"
            
            creator_b64 = level_data.get(3, "")
            try:
                creator = base64.b64decode(creator_b64).decode("utf-8", errors="ignore")
            except Exception:
                creator = "Unknown"
            
            # Dificultad
            diff_val = int(level_data.get(5, 0))
            is_demon = bool(int(level_data.get(25, 0)))  # auto field sometimes used as demon flag
            demon_diff = int(level_data.get(17, 0))
            
            # Determinar dificultad real
            if is_demon or diff_val >= 10:
                if demon_diff == 3: difficulty = GDDifficulty.EASY_DEMON
                elif demon_diff == 4: difficulty = GDDifficulty.MEDIUM_DEMON
                elif demon_diff == 0: difficulty = GDDifficulty.HARD_DEMON
                elif demon_diff == 5: difficulty = GDDifficulty.INSANE_DEMON
                elif demon_diff == 6: difficulty = GDDifficulty.EXTREME_DEMON
                else: difficulty = GDDifficulty.HARD_DEMON
            else:
                difficulty = GDDifficulty(diff_val) if diff_val <= 11 else GDDifficulty.NA
            
            return GDLevelData(
                level_id=level_id,
                level_name=name,
                creator_name=creator,
                difficulty=difficulty,
                stars=int(level_data.get(6, 0)),
                is_demon=is_demon,
                demon_difficulty=demon_diff,
                downloads=int(level_data.get(8, 0)),
                likes=int(level_data.get(9, 0)),
                length=int(level_data.get(10, 2)),
                version=int(level_data.get(13, 1)),
                game_version=int(level_data.get(14, 21)),
                binary_version=int(level_data.get(15, 35)),
                requested_stars=int(level_data.get(18, 0)),
                two_player=bool(int(level_data.get(27, 0))),
                official_song=int(level_data.get(28, 0)),
                custom_song=int(level_data.get(29, 0)),
                objects_count=int(level_data.get(43, 0)),
            )
            
        except Exception as e:
            logger.debug(f"Error parseando level string: {e}")
            return None
    
    def _parse_ccgame_manager(self, path: Path) -> Dict[int, Dict[str, Any]]:
        """Parsea CCGameManager.dat para progreso local."""
        progress = {}
        try:
            with open(path, "rb") as f:
                data = f.read()
            
            # Descomprimir si necesario
            try:
                decoded = base64.b64decode(data)
                decompressed = zlib.decompress(decoded)
            except Exception:
                decompressed = data
            
            # Buscar progress strings: "levelID:attempts:jumps:bestNormal:bestPractice:completed..."
            # Formato típico en CCGameManager: claves como "localLevels", "levelProgress"
            
            text = decompressed.decode("utf-8", errors="ignore")
            
            # Buscar patrones de progreso
            import re
            # Patrón: levelID:attempts:jumps:bestN:bestP:completed:hasCheckpoints
            progress_pattern = re.compile(r"(\d+):(\d+):(\d+):(\d+):(\d+):(\d):(\d)")
            for match in progress_pattern.finditer(text):
                lvl_id = int(match.group(1))
                progress[lvl_id] = {
                    "attempts": int(match.group(2)),
                    "jumps": int(match.group(3)),
                    "best_normal": int(match.group(4)),
                    "best_practice": int(match.group(5)),
                    "completed_normal": bool(int(match.group(6))),
                    "completed_practice": bool(int(match.group(7))),
                }
            
            # También buscar formato alternativo con más campos
            progress_pattern2 = re.compile(r"(\d+):(\d+):(\d+):(\d+):(\d+):(\d):(\d):(\d)")
            for match in progress_pattern2.finditer(text):
                lvl_id = int(match.group(1))
                if lvl_id not in progress:
                    progress[lvl_id] = {
                        "attempts": int(match.group(2)),
                        "jumps": int(match.group(3)),
                        "best_normal": int(match.group(4)),
                        "best_practice": int(match.group(5)),
                        "completed_normal": bool(int(match.group(6))),
                        "completed_practice": bool(int(match.group(7))),
                        "has_checkpoints": bool(int(match.group(8))),
                    }
        
        except Exception as e:
            logger.error(f"Error parseando CCGameManager.dat: {e}")
        
        return progress
    
    def _merge_progress(self, progress: Dict[int, Dict[str, Any]]):
        """Combina datos de progreso con niveles existentes."""
        for lvl_id, prog in progress.items():
            if lvl_id in self._levels_cache:
                lvl = self._levels_cache[lvl_id]
                lvl.local_attempts = prog.get("attempts", 0)
                lvl.local_jumps = prog.get("jumps", 0)
                lvl.local_best_normal = prog.get("best_normal", 0)
                lvl.local_best_practice = prog.get("best_practice", 0)
                lvl.local_completed_normal = prog.get("completed_normal", False)
                lvl.local_completed_practice = prog.get("completed_practice", False)
                lvl.local_has_checkpoints = prog.get("has_checkpoints", False)
            else:
                # Nivel que solo tiene progreso pero no metadata (nivel online jugado localmente)
                # Crear entry mínimo
                lvl = GDLevelData(
                    level_id=lvl_id,
                    level_name=f"Level {lvl_id}",
                    creator_name="Unknown",
                    difficulty=GDDifficulty.NA,
                    stars=0,
                    is_demon=False,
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
                    local_attempts=prog.get("attempts", 0),
                    local_jumps=prog.get("jumps", 0),
                    local_best_normal=prog.get("best_normal", 0),
                    local_best_practice=prog.get("best_practice", 0),
                    local_completed_normal=prog.get("completed_normal", False),
                    local_completed_practice=prog.get("completed_practice", False),
                    local_has_checkpoints=prog.get("has_checkpoints", False),
                )
                self._levels_cache[lvl_id] = lvl
    
    def get_all_levels(self) -> List[GDLevelData]:
        """Retorna todos los niveles parseados."""
        return list(self._levels_cache.values())
    
    def get_completed_levels(self, min_difficulty: str = "hard_demon") -> List[GDLevelData]:
        """Retorna niveles completados que cumplen la dificultad mínima."""
        completed = []
        for lvl in self._levels_cache.values():
            if lvl.is_completed() and lvl.should_notify(min_difficulty):
                completed.append(lvl)
        # Ordenar por dificultad (más difícil primero) luego por fecha
        completed.sort(key=lambda x: (x.difficulty_rank(), x.last_played), reverse=True)
        return completed
    
    def get_level(self, level_id: int) -> Optional[GDLevelData]:
        """Obtiene un nivel por ID."""
        return self._levels_cache.get(level_id)
    
    def refresh(self):
        """Re-parsea los archivos .dat."""
        self._parse_all()


# Función de conveniencia
def create_dat_reader(gd_path: Optional[str] = None) -> GDDatReader:
    """Crea un lector de .dat con ruta opcional personalizada."""
    path = Path(gd_path) if gd_path else None
    return GDDatReader(path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        reader = GDDatReader()
        levels = reader.get_completed_levels("harder")
        print(f"Niveles completados (Harder+): {len(levels)}")
        for lvl in levels[:10]:
            print(f"  {lvl.level_name} | {lvl.difficulty_name()} | {lvl.best_percent()}% | {lvl.total_attempts()} att")
    except FileNotFoundError as e:
        print(f"Error: {e}")
        print("Especifica la ruta de GD: GDDatReader(Path('C:/ruta/a/GD'))")