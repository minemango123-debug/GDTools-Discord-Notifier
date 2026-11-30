"""
Punto de entrada principal - GDTools Discord Notifier.
"""
import asyncio
import logging
import sys
from pathlib import Path

# Configurar logging temprano
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger(__name__)


def setup_environment():
    """Configura el entorno de ejecución."""
    # Añadir src al path para imports
    src_path = Path(__file__).parent
    if str(src_path) not in sys.path:
        sys.path.insert(0, str(src_path))


def check_python_version():
    """Verifica versión de Python."""
    if sys.version_info < (3, 10):
        print(f"❌ Se requiere Python 3.10+, actual: {sys.version}")
        return False
    return True


async def run_bot():
    """Ejecuta el bot principal."""
    from gd_notifier.config.settings import AppConfig, get_config, migrate_from_env
    from gd_notifier.discord_bot.bot import GDNotifierBot
    
    # Cargar configuración
    config = AppConfig.load_or_create()
    
    # Migración desde .env legacy si existe
    env_path = Path.cwd() / ".env"
    if env_path.exists() and not config.config_file.exists():
        logger.info("Migrando configuración desde .env legacy...")
        config = migrate_from_env(env_path)
    
    # Validar configuración mínima
    if not config.discord.bot_token:
        logger.error("❌ DISCORD_BOT_TOKEN no configurado")
        logger.info("Edita config/settings.json o crea .env con tu token")
        return 1
    
    if not config.discord.guild_id:
        logger.error("❌ DISCORD_GUILD_ID no configurado")
        return 1
    
    if not config.gd.username:
        logger.error("❌ GD_USERNAME no configurado")
        return 1
    
    # Crear e iniciar bot
    bot = GDNotifierBot(config)
    
    try:
        await bot.start()
    except KeyboardInterrupt:
        logger.info("Interrupción recibida, cerrando...")
    except discord.LoginFailure:
        logger.error("❌ Token de bot inválido")
        return 1
    except Exception as e:
        logger.exception(f"Error fatal: {e}")
        return 1
    finally:
        await bot.stop()
    
    return 0


def main():
    """Función principal."""
    setup_environment()
    
    if not check_python_version():
        return 1
    
    # Banner
    print("""
╔══════════════════════════════════════════════════════════╗
║           GDTools Discord Notifier v2.0.0               ║
║     Monitor de completaciones Geometry Dash → Discord    ║
╚══════════════════════════════════════════════════════════╝
""")
    
    try:
        return asyncio.run(run_bot())
    except KeyboardInterrupt:
        print("\n👋 Bot detenido por usuario")
        return 0


if __name__ == "__main__":
    sys.exit(main())