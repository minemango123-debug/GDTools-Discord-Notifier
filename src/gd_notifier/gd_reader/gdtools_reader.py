"""
Lector de datos desde almacen.json de GDTools (fallback cuando no hay .dat nativos).
"""
import json
import logging
from pathlib import Path
from typing import List, Optional

from gd_notifier.gd_reader.dat_reader import GDLevelData, GDDifficulty

logger = logging.getLogger(__name__)


class GDToolsReader:
    """
    Lee datos de GD desde almacen.json de GDTools.
    Útil cuando no se tiene acceso a los .dat nativos de GD.
    """
    
    # Mapeo de dificultades GDTools -> GDDifficulty
    DIFF_MAP = {
        "auto": GDDifficulty.AUTO,
        "easy": GDDifficulty.EASY,
        "normal": GDDifficulty.NORMAL,
        "hard": GDDifficulty.HARD,
        "harder": GDDifficulty.HARDER,
        "insane": GDDifficulty.INSANE,
        "easyd": GDDifficulty.EASY_DEMON,
        "medd": GDDifficulty.MEDIUM_DEMON,
        "hardd": GDDifficulty.HARD_DEMON,
        "insaned": GDDifficulty.INSANE_DEMON,
        "extreme": GDDifficulty.EXTREME_DEMON,
    }
    
    DEMON_DIFFS = {"easyd", "medd", "hardd", "insaned", "extreme"}
    
    def __init__(self, gdtools_data_dir: Path):
        self.data_dir = gdtools_data_dir
        self.almacen_path = gdtools_data_dir / "almacen.json"
        self._username: str = ""
        self._levels_cache: List[GDLevelData] = []
    
    def load(self, username: str) -> List[GDLevelData]:
        """Carga niveles del usuario desde almacen.json."""
        self._username = username
        
        if not self.almacen_path.exists():
            raise FileNotFoundError(f"No existe {self.almacen_path}")
        
        try:
            with open(self.almacen_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            raise ValueError(f"Error leyendo almacen.json: {e}")
        
        # Buscar usuario (case-insensitive)
        user_key = f"gdstats_user_{username.lower()}"
        if user_key not in data:
            # Listar claves disponibles para debug
            available = [k for k in data.keys() if k.startswith("gdstats_user_")]
            raise ValueError(
                f"Usuario '{username}' no encontrado en almacen.json. "
                f"Usuarios disponibles: {available}"
            )
        
        user_data = json.loads(data[user_key])
        levels_data = user_data.get("levels", {})
        
        self._levels_cache = []
        for lvl_id, lvl_data in levels_data.items():
            diff_str = lvl_data.get("difficulty", "").lower()
            difficulty = self.DIFF_MAP.get(diff_str, GDDifficulty.NA)
            
            # Extraer attempts totales (oficiales + SP + DT)
            attempts = lvl_data.get("attempts", 0)
            sp = lvl_data.get("sp", 0)
            dt_runs = lvl_data.get("dt_runs", {})
            dt_deaths = sum(dt_runs.values()) if isinstance(dt_runs, dict) else 0
            total_attempts = attempts + sp + dt_deaths
            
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
                length=2,  # Default Medium
                version=1,
                game_version=21,
                binary_version=35,
                requested_stars=0,
                two_player=False,
                official_song=0,
                custom_song=0,
                objects_count=0,
                local_attempts=total_attempts,
                local_best_normal=lvl_data.get("best", 0),
                local_completed_normal=lvl_data.get("done", False),
                local_completed_practice=lvl_data.get("practice", 0) > 0,
            )
            self._levels_cache.append(lvl)
        
        logger.info(f"GDTools: Cargados {len(self._levels_cache)} niveles para {username}")
        return self._levels_cache
    
    def get_completed_levels(self, min_difficulty: str = "hard_demon_plus") -> List[GDLevelData]:
        """Retorna niveles completados que cumplen dificultad mínima."""
        if not self._levels_cache:
            return []
        
        # Mapear preset a threshold
        threshold_map = {
            "all": 1,
            "harder_plus": 5,
            "insane_plus": 6,
            "demons_only": 7,
            "hard_demon_plus": 9,
            "insane_demon_plus": 10,
            "extreme_only": 11,
        }
        threshold = threshold_map.get(min_difficulty, 9)
        
        completed = []
        for lvl in self._levels_cache:
            if lvl.is_completed() and lvl.difficulty_rank() >= threshold:
                completed.append(lvl)
        
        # Ordenar: más difícil primero
        completed.sort(key=lambda x: x.difficulty_rank(), reverse=True)
        return completed
    
    def get_all_levels(self) -> List[GDLevelData]:
        return self._levels_cache.copy()
    
    def get_level(self, level_id: int) -> Optional[GDLevelData]:
        for lvl in self._levels_cache:
            if lvl.level_id == level_id:
                return lvl
        return None
    
    def refresh(self, username: Optional[str] = None):
        """Recarga datos desde almacen.json."""
        user = username or self._username
        if user:
            self.load(user)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    import sys
    if len(sys.argv) > 1:
        data_dir = Path(sys.argv[1])
        user = sys.argv[2] if len(sys.argv) > 2 else ""
        reader = GDToolsReader(data_dir)
        if user:
            levels = reader.load(user)
            for l in reader.get_completed_levels("hard_demon_plus"):
                print(f"{l.level_name} | {l.difficulty_name()} | {l.best_percent()}% | {l.total_attempts()} att")