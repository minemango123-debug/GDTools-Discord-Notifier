#!/usr/bin/env python3
"""
Launcher universal para GDTools Discord Notifier.
- Auto-instala Python si no está presente (Windows)
- Auto-instala dependencias
- Ejecuta la app principal
- Compatible con .exe compilado y desarrollo
"""
import os
import sys
import subprocess
import platform
import shutil
import urllib.request
import tempfile
from pathlib import Path

# Versión del launcher
LAUNCHER_VERSION = "2.0.0"

# Python requerido
REQUIRED_PYTHON = (3, 10)
PYTHON_DOWNLOAD_URL = "https://www.python.org/ftp/python/3.12.7/python-3.12.7-amd64.exe"


def print_banner():
    print(f"""
╔══════════════════════════════════════════════════════════╗
║     GDTools Discord Notifier Launcher v{LAUNCHER_VERSION}       ║
║     Auto-instala Python y dependencias si es necesario   ║
╚══════════════════════════════════════════════════════════╝
""")


def is_windows():
    return platform.system() == "Windows"


def get_python_executable():
    """Obtiene el ejecutable de Python a usar."""
    # Si estamos en un .exe compilado (PyInstaller), sys.executable es el .exe
    if getattr(sys, 'frozen', False):
        return sys.executable
    
    # Buscar python en PATH
    for name in ["python", "python3", "py"]:
        path = shutil.which(name)
        if path:
            return path
    return None


def check_python_version(python_exe: str) -> tuple[bool, str]:
    """Verifica si la versión de Python es compatible."""
    try:
        result = subprocess.run(
            [python_exe, "-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            version_str = result.stdout.strip()
            major, minor = map(int, version_str.split(".")[:2])
            if (major, minor) >= REQUIRED_PYTHON:
                return True, f"Python {version_str} ✓"
            else:
                return False, f"Python {version_str} (requiere {REQUIRED_PYTHON[0]}.{REQUIRED_PYTHON[1]}+)"
    except Exception as e:
        return False, f"Error verificando Python: {e}"
    return False, "Python no encontrado"


def install_python_windows() -> bool:
    """Descarga e instala Python en Windows silenciosamente."""
    print("📥 Descargando Python installer...")
    
    try:
        with tempfile.NamedTemporaryFile(suffix=".exe", delete=False) as tmp:
            installer_path = tmp.name
        
        # Descargar
        urllib.request.urlretrieve(PYTHON_DOWNLOAD_URL, installer_path)
        print(f"✅ Descargado: {installer_path}")
        
        # Instalar silenciosamente con opciones recomendadas
        # /quiet = sin UI, /norestart = no reiniciar, Include_test=0, InstallAllUsers=1, PrependPath=1
        cmd = [
            installer_path,
            "/quiet",
            "/norestart",
            "InstallAllUsers=1",
            "PrependPath=1",
            "Include_test=0",
            "Include_launcher=1",
            "AssociateFiles=1",
        ]
        
        print("🔧 Instalando Python (puede requerir permisos de administrador)...")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        
        # Limpiar installer
        try:
            os.unlink(installer_path)
        except:
            pass
        
        if result.returncode == 0:
            print("✅ Python instalado correctamente")
            # Refrescar PATH
            os.environ["PATH"] = os.environ.get("PATH", "") + ";" + os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python312") + ";" + os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python312\Scripts")
            return True
        else:
            print(f"❌ Error instalando Python: {result.stderr}")
            return False
            
    except Exception as e:
        print(f"❌ Error descargando/instalando Python: {e}")
        return False


def ensure_python() -> str:
    """Asegura que Python está disponible, instalando si es necesario."""
    python_exe = get_python_executable()
    
    if python_exe:
        ok, msg = check_python_version(python_exe)
        if ok:
            print(f"✅ {msg}")
            return python_exe
        else:
            print(f"⚠️  {msg}")
    else:
        print("⚠️  Python no encontrado en PATH")
    
    # En Windows, intentar auto-instalar
    if is_windows():
        print("🔄 Intentando instalar Python automáticamente...")
        if install_python_windows():
            # Verificar nuevamente
            python_exe = get_python_executable()
            if python_exe:
                ok, msg = check_python_version(python_exe)
                if ok:
                    print(f"✅ {msg}")
                    return python_exe
    
    # Si llegamos aquí, falló
    print(f"""
❌ No se pudo configurar Python {REQUIRED_PYTHON[0]}.{REQUIRED_PYTHON[1]}+

Soluciones manuales:
1. Instala Python desde: https://python.org/downloads
   ☑ IMPORTANTE: Marca "Add Python to PATH" durante la instalación
2. Reinicia la terminal/consola después de instalar
3. Verifica con: python --version
""")
    sys.exit(1)


def get_project_root() -> Path:
    """Obtiene la raíz del proyecto."""
    # Si es .exe compilado, usar directorio del exe
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).parent
    # Si es script, usar directorio del script
    return Path(__file__).parent.parent


def install_dependencies(python_exe: str, project_root: Path) -> bool:
    """Instala dependencias desde requirements.txt."""
    req_file = project_root / "requirements.txt"
    if not req_file.exists():
        # Fallback: dependencias mínimas
        deps = ["discord.py>=2.3", "aiohttp>=3.8", "Pillow>=10.0", "python-dotenv>=1.0"]
    else:
        deps = None
    
    print("📦 Verificando/instalando dependencias...")
    
    try:
        if deps:
            cmd = [python_exe, "-m", "pip", "install", "-q"] + deps
        else:
            cmd = [python_exe, "-m", "pip", "install", "-q", "-r", str(req_file)]
        
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if result.returncode == 0:
            print("✅ Dependencias OK")
            return True
        else:
            print(f"⚠️  Advertencia instalando dependencias: {result.stderr}")
            return False
    except Exception as e:
        print(f"❌ Error instalando dependencias: {e}")
        return False


def run_app(python_exe: str, project_root: Path, args: list) -> int:
    """Ejecuta la aplicación principal."""
    main_py = project_root / "src" / "gd_notifier" / "main.py"
    
    if not main_py.exists():
        # Buscar en otras ubicaciones
        for alt in [
            project_root / "main.py",
            project_root / "gd_notifier" / "main.py",
        ]:
            if alt.exists():
                main_py = alt
                break
    
    if not main_py.exists():
        print(f"❌ No se encuentra main.py en {project_root}")
        return 1
    
    print(f"🚀 Iniciando aplicación: {main_py}")
    print("─" * 60)
    
    # Ejecutar
    cmd = [python_exe, str(main_py)] + args
    try:
        result = subprocess.run(cmd, cwd=str(project_root))
        return result.returncode
    except KeyboardInterrupt:
        print("\n👋 Interrumpido por usuario")
        return 0
    except Exception as e:
        print(f"❌ Error ejecutando app: {e}")
        return 1


def main():
    print_banner()
    
    # Obtener directorio del proyecto
    project_root = get_project_root()
    print(f"📁 Proyecto: {project_root}")
    
    # Verificar/Instalar Python
    python_exe = ensure_python()
    print(f"🐍 Python: {python_exe}")
    
    # Instalar dependencias
    install_dependencies(python_exe, project_root)
    
    # Ejecutar app
    args = sys.argv[1:]  # Pasar argumentos adicionales
    return run_app(python_exe, project_root, args)


if __name__ == "__main__":
    sys.exit(main())