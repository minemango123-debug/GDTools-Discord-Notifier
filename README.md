# 🎮 GDTools Discord Notifier v2.0.0

**Bot de Discord completo** que monitoriza tus completaciones en **Geometry Dash** leyendo directamente los archivos `.dat` del juego (o `almacen.json` de GDTools como fallback) y envía notificaciones bonitas estilo **GD Level List** cuando completas niveles **Harder (7 estrellas) en adelante** y **todos los Demons**.

---

## ✨ Características Principales

| Característica | Descripción |
|----------------|-------------|
| **Lector nativo .dat** | Lee `CCGameManager.dat` y `CCLocalLevels.dat` directamente del juego - sin depender de GDTools |
| **Fallback GDTools** | Si no encuentra .dat, usa `almacen.json` de GDTools |
| **Dificultades personalizables** | Monitoriza solo lo que quieras: Harder+, Insane+, Solo Demons, Hard Demon+, etc. |
| **Auto-instalación Python** | El launcher instala Python 3.12+ automáticamente si no está en el sistema |
| **Thumbnail real + Iconos GD** | Descarga thumbnails de niveles e iconos oficiales de dificultad |
| **Nuevo Hardest detection** | Detecta automáticamente tu nuevo demon más difícil y hace @everyone |
| **Caché persistente** | Evita notificaciones duplicadas entre reinicios |
| **Single .exe portable** | Un solo ejecutable con Python embebido (~40-60 MB) |

---

## 🚀 Inicio Rápido (Usuario Final)

### Opción A: Ejecutable Portable (Recomendado)
1. Descarga `GDTools-Discord-Notifier-v2.0.0-Windows.zip` de los [Releases](https://github.com/tu-repo/releases)
2. Descomprime en una carpeta permanente (ej: `C:\GDTools-Bot\`)
3. Ejecuta `launch.bat` (o `GDTools-Discord-Notifier.exe`)
4. **Primera vez:** Instalará Python y dependencias automáticamente
5. Se abrirá una ventana pidiendo configuración → sigue los pasos abajo

### Opción B: Desde Código (Desarrolladores)
```bash
# Clonar repo
git clone https://github.com/tu-repo/GDTools-Discord-Notifier.git
cd GDTools-Discord-Notifier

# Ejecutar launcher (auto-instala todo)
python launcher/launcher.py
```

---

## ⚙️ Configuración Paso a Paso

### 1. Crear Bot de Discord
1. Ve a [Discord Developer Portal](https://discord.com/developers/applications)
2. **New Application** → Nombre: `GDTools Notifier`
3. Pestaña **Bot** → **Add Bot** → **Reset Token** → **Copy** → Guárdalo
4. **OAuth2** → **URL Generator**:
   - Scopes: `bot` + `applications.commands`
   - Permissions: `116736` (Send Messages, Embed Links, Attach Files, Read History, Mention Everyone, Slash Commands)
5. Abre la URL generada, invita al bot a **tu servidor**

### 2. Obtener IDs de Discord
**Activa Modo Desarrollador:** Configuración de usuario → Avanzado → **Modo desarrollador = ON**

| Configuración | Cómo obtener |
|---------------|--------------|
| `user_id` | Click derecho en TU usuario → **Copy User ID** |
| `guild_id` | Click derecho en el ICONO del servidor → **Copy Server ID** |
| `channel_name` | Nombre exacto del canal (ej: `general`, `gd-notificaciones`) |

### 3. Configurar la App
Al ejecutar por primera vez, se creará `config/settings.json`. Edítalo:

```json
{
  "discord": {
    "bot_token": "TU_TOKEN_AQUI",
    "user_id": 123456789012345678,
    "guild_id": 987654321098765432,
    "channel_name": "general",
    "notify_in_channel": true,
    "notify_via_dm": false,
    "mention_everyone_on_hardest": true
  },
  "gd": {
    "username": "TuUsuarioGD",
    "gd_path": "",
    "gdtools_data_dir": "",
    "use_gdtools_fallback": true
  },
  "difficulty": {
    "preset": "hard_demon_plus",
    "custom_difficulties": []
  }
}
```

### 4. Dificultades a Monitorizar (Personalizable)

Cambia `"preset"` en `difficulty` por uno de estos:

| Preset | Qué monitoriza | Código |
|--------|----------------|--------|
| **Todo** | Auto, Easy, Normal, Hard, Harder, Insane, Todos Demons | `all` |
| **Harder+** | Harder (7★), Insane, Todos Demons | `harder_plus` |
| **Insane+** | Insane (8-9★), Todos Demons | `insane_plus` |
| **Solo Demons** | Easy/Medium/Hard/Insane/Extreme Demon | `demons_only` |
| **Hard Demon+** | Hard Demon, Insane Demon, Extreme Demon | `hard_demon_plus` ⭐ DEFAULT |
| **Insane Demon+** | Insane Demon, Extreme Demon | `insane_demon_plus` |
| **Solo Extreme** | Solo Extreme Demon | `extreme_only` |

**¿Quieres solo Harder e Insane (sin Demons)?** Usa `custom_difficulties`:
```json
"difficulty": {
  "preset": "harder_plus",
  "custom_difficulties": [5, 6]  // 5=Harder, 6=Insane
}
```
*Valores: 1=Auto, 2=Easy, 3=Normal, 4=Hard, 5=Harder, 6=Insane, 7=Easy Demon, 8=Medium Demon, 9=Hard Demon, 10=Insane Demon, 11=Extreme Demon*

### 5. Ruta de Geometry Dash (Opcional)
La app **auto-detecta** GD en:
- Steam: `C:\Program Files (x86)\Steam\steamapps\common\Geometry Dash`
- Standalone: `%LOCALAPPDATA%\GeometryDash` o `%APPDATA%\GeometryDash`

Si no la encuentra, pon la ruta en `gd.gd_path`:
```json
"gd_path": "C:\\Tu\\Ruta\\Personal\\Geometry Dash"
```

### 6. Fallback GDTools (Si no tienes GD instalado)
Si usas GDTools para sincronizar:
```json
"gdtools_data_dir": "C:\\Users\\TuUsuario\\AppData\\Local\\GDTools\\datos",
"use_gdtools_fallback": true
```

---

## 🏃‍♂️ Uso Diario

1. **Juega GD** y completa niveles
2. **Abre GDTools** y haz **Sync** (botón nube) → esto actualiza `almacen.json` Y los `.dat` locales
3. El bot detecta automáticamente cada **5 minutos** (configurable en `bot.check_interval_seconds`)
4. Recibes notificación en `#general` con:
   - 📸 Thumbnail real del nivel (grande, 400x450)
   - 🎨 Icono oficial de dificultad
   - ⭐ Estrellas
   - 📝 Nombre, creador, intentos, mejor %
   - 🏆 Badge "NUEVO HARDEST" + @everyone si aplica

---

## 📁 Estructura del Paquete Portable

```
GDTools-Discord-Notifier-Portable/
├── GDTools-Discord-Notifier.exe    # Ejecutable principal (~50 MB)
├── launch.bat                      # Launcher con logs visibles
├── config_template.json            # Plantilla de configuración
├── README.md                       # Este archivo
└── config/                         # Se crea al ejecutar
    └── settings.json               # Tu configuración (NO compartir)
└── data/                           # Se crea al ejecutar
    ├── gd_cache.json               # Caché de completaciones notificadas
    └── cache/                      # Iconos dificultad descargados
```

---

## 🛠️ Desarrollo / Build desde Código

### Requisitos
- Python 3.10+
- PyInstaller: `pip install pyinstaller`

### Compilar .exe
```bash
cd build
python build_exe.py
```
Genera:
- `dist/GDTools-Discord-Notifier.exe` (ejecutable único)
- `dist/GDTools-Discord-Notifier-Portable/` (carpeta portable)
- `dist/GDTools-Discord-Notifier-v2.0.0-Windows.zip` (para distribuir)

### Estructura de Código
```
src/gd_notifier/
├── __init__.py              # v2.0.0
├── main.py                  # Entry point
├── config/
│   └── settings.py          # Configuración completa (JSON + migración .env)
├── gd_reader/
│   ├── dat_reader.py        # Lector .dat nativo (Harder 7+ / Demons)
│   └── gdtools_reader.py    # Fallback GDTools
├── image_gen/
│   └── generator.py         # Thumbnail grande + panel info estilo GD
├── discord_bot/
│   └── bot.py               # Bot principal + polling + notificaciones
└── launcher/
    └── launcher.py          # Auto-instala Python + deps + ejecuta
```

---

## 🔧 Solución de Problemas

| Problema | Solución |
|----------|----------|
| "Python no encontrado" | Ejecuta `launch.bat` - auto-instala Python |
| "Token inválido" | Regenera token en Discord Developer Portal |
| "Guild/Channel not found" | Verifica IDs y que el bot esté en el servidor |
| "No detecta completaciones" | 1. Haz Sync en GDTools 2. Verifica `gd.username` exacto 3. Revisa `difficulty.preset` |
| "Permisos denegados cache" | Ejecuta como admin o da permisos a carpeta `data/` |
| "Thumbnail/iconos no cargan" | Normal en primera ejecución (Cloudflare), usa fallback dibujado |

### Debug: Ver qué niveles detecta
```bash
# Desde la carpeta del proyecto
python -c "
from gd_notifier.gd_reader.dat_reader import GDDatReader
r = GDDatReader()
for l in r.get_completed_levels('harder_plus'):
    print(f'{l.level_name} | {l.difficulty_name()} | {l.best_percent()}% | {l.total_attempts()} att')
"
```

### Resetear notificaciones (volver a notificar todo)
```bash
del data\gd_cache.json
del data\cache\*.png
```

---

## 🔒 Seguridad

- **NUNCA** compartas `config/settings.json` (contiene token del bot)
- El token permite control total del bot
- Si se filtra: **Regenera inmediatamente** en Discord Developer Portal
- La app es **100% local** - no envía datos a servidores externos
- Solo conecta a: Discord API, GitHub/CDN (iconos), levelthumbs.prevter.me (thumbnails)

---

## 📄 Licencia

MIT License - Libre para uso personal y comercial.

---

## 🙏 Créditos

- **Geometry Dash** por RobTop Games
- **GDTools** por [CVolton](https://github.com/CVolton/GDTools) - Formato `almacen.json`
- **discord.py** - Librería Discord
- **Iconos dificultad** - [cdc-sys/gd-difficulty-icons](https://github.com/cdc-sys/gd-difficulty-icons)
- **Thumbnails** - [levelthumbs.prevter.me](https://levelthumbs.prevter.me)
- **PyInstaller** - Compilación a .exe

---

## 📞 Soporte

- Revisa los logs en la consola (son detallados)
- Verifica que GDTools haga Sync correctamente
- Issues: [GitHub Issues](https://github.com/tu-repo/issues)

---

**¡Disfruta tus notificaciones de completaciones! 🎮🔔**

*Versión 2.0.0 - 2026-11-30*