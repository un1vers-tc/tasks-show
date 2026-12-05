<div align="center">

# 🏙️ tasks-show

### El administrador de tareas para terminal que da gusto mirar

Procesador, memoria, disco, red, GPU y procesos en tiempo real, con **cuatro estilos visuales**,
**ocho temas de color**, animaciones y hasta una ciudad 3D con mascota incluida.

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![Debian](https://img.shields.io/badge/Debian-12+-A81D33?logo=debian&logoColor=white)
![Ubuntu](https://img.shields.io/badge/Ubuntu-22.04+-E95420?logo=ubuntu&logoColor=white)
![Textual](https://img.shields.io/badge/hecho%20con-Textual-5A4FCF)
![Kitty](https://img.shields.io/badge/mejor%20en-Kitty-ff7a3d)
![Licencia](https://img.shields.io/badge/licencia-GPL--3.0-blue)

<img src="docs/capturas/reposo.png" alt="Estilo Espectacular: la ciudad 3D con la mascota Miga" width="900">

*Estilo Espectacular en Kitty: cada torre es un núcleo de la CPU y Miga se pasea por la ciudad.*

</div>

---

## ✨ Qué tiene

- 🎨 **4 estilos**: Esencial, Neón, Consola y Espectacular, y se cambian en caliente con vista previa.
- 🌈 **8 temas de color** (naranja, azul, verde, morado, rojo, cian, rosa y ámbar) o el color que tú quieras (`#ff7a3d`).
- 🏙️ **Ciudad 3D** en el estilo Espectacular: núcleos = torres, memoria = caja de cristal, disco = pila de discos, red = luces de las calles.
- 🐱 **Miga**, la mascota que pasea por la ciudad y reacciona a la carga del equipo.
- 📊 CPU, RAM, swap, disco, red, **GPU** y procesos con búsqueda, orden y opción de cerrarlos.
- ⌨️ Todo con teclado (y ratón), con comandos tipo `:tema azul`.
- 📦 **Se instala sin internet y sin sudo**, perfecto para los PCs del instituto o desde un USB.
- 🐢 Modo ligero para equipos lentos o por SSH.

## 🖼️ Capturas

| Neón | Consola |
|:---:|:---:|
| <img src="docs/capturas/neon.png" width="440"> | <img src="docs/capturas/consola.png" width="440"> |
| **Esencial** | **Elegir tema** |
| <img src="docs/capturas/esencial.png" width="440"> | <img src="docs/capturas/selector-tema.png" width="440"> |
| **Intro animada** | **Con mucha carga** |
| <img src="docs/capturas/intro-1.png" width="440"> | <img src="docs/capturas/carga-alta.png" width="440"> |

## 🐈 Se ve mucho mejor en Kitty

> [!TIP]
> **Ábrelo en [Kitty](https://sw.kovidgoyal.net/kitty/)** para verlo en todo su esplendor.
> Kitty puede dibujar imágenes de verdad dentro del terminal, así que el estilo Espectacular
> se ve con gráficos nítidos y las animaciones van mucho más suaves.
> En otros terminales funciona igual, pero la ciudad se dibuja con bloques de color.

```bash
sudo apt install kitty
kitty tasksshow --estilo espectacular
```

| En Kitty 😎 | En otros terminales (bloques) |
|:---:|:---:|
| <img src="docs/capturas/reposo.png" width="440"> | <img src="docs/capturas/bloques.png" width="440"> |

También admite **Sixel** e **iTerm**; se detecta solo, pero puedes forzarlo con `--graficos kitty|sixel|iterm|bloques`.

## 📥 Instalar

### Opción 1: paquete .deb (para todo el equipo)

```bash
sudo apt install ./tareas.deb
```

El `.deb` ya lleva sus librerías dentro, así que no necesita internet.
Si quieres crearlo tú: `./construir-deb.sh` (hace falta haber ejecutado antes `./descargar-vendor.sh`).

### Opción 2: solo para tu usuario (sin sudo)

```bash
git clone https://github.com/saerfdvdvf/tasks-show.git
cd tasks-show
./install.sh            # o ./install.sh --sin-sudo si no puedes usar sudo
```

Se instala en `~/.local` dentro de un entorno virtual propio y no toca nada del sistema.

### Opción 3: desde un USB, en un equipo sin internet

En un equipo **con** internet:

```bash
./descargar-vendor.sh   # baja las librerías a vendor/
```

Copia la carpeta entera al USB y en el otro equipo abre un terminal dentro de ella y ejecuta `bash install.sh`.

**Requisitos:** Debian 12 o posterior, Ubuntu 22.04 o posterior (o derivadas como Linux Mint) y Python 3.10+.

## 🚀 Usar

```bash
tasksshow
tasksshow --estilo 4 --tema naranja
tasksshow --estilo neon --tema "#ff7a3d"
```

| Opción | Qué hace |
|---|---|
| `--estilo N` | 1 esencial, 2 neon, 3 consola, 4 espectacular (número o nombre) |
| `--tema N` | 1 naranja, 2 azul, 3 verde, 4 morado, 5 rojo, 6 cian, 7 rosa, 8 ámbar, o un color `"#ff7a3d"` |
| `--fps N` | imágenes por segundo, de 1 a 60 (Espectacular usa 15) |
| `--graficos MODO` | cómo se dibuja Espectacular: `auto`, `kitty`, `sixel`, `iterm` o `bloques` |
| `--sin-intro` | sin animación inicial |
| `--sin-animaciones` | para equipos lentos o SSH |
| `--ascii` | solo caracteres básicos |
| `--color truecolor\|256\|8` | si la detección automática de colores falla |

### ⌨️ Teclas

| Tecla | Acción |
|---|---|
| flechas, RePág, AvPág, Inicio, Fin | moverse |
| `s` / `r` | cambiar / invertir el orden |
| `/` | buscar (Esc quita la búsqueda) |
| `u` | solo mis procesos |
| `k` / `K` | terminar / forzar cierre (pide confirmación) |
| `m` / `t` | elegir estilo / tema, con vista previa |
| `v` | girar la cámara (Espectacular) |
| `:` | comandos: `:estilo 4`, `:tema azul`, `:color #ff7a3d`, `:ayuda`, `:salir` |
| `+` / `-` | datos más o menos frecuentes |
| `a` / `p` | animaciones / pausa |
| `h` / `q` | ayuda / salir |

Las preferencias se guardan en `~/.config/tareas/config.json`.

## 🗑️ Desinstalar

```bash
./uninstall.sh          # o ./uninstall.sh --todo para borrar también las preferencias
sudo apt remove tareas  # si lo instalaste con el .deb
```

## 🛠️ Desarrollo

```
tareas/
├── app.py        teclado y ratón
├── data.py       recogida de datos (psutil)
├── scene.py      qué se dibuja y cuándo
├── theme.py      colores y temas
├── fx/           efectos: transiciones, partículas, shaders
├── styles/       Esencial, Neón, Consola y Espectacular
└── pixel/        gráficos de Espectacular: ciudad, mascota, HUD y salida Kitty/Sixel
```

- Pruebas: `python -m pytest` y `tests/docker.sh` (Debian 12/13, Ubuntu 22.04/24.04 y Mint).
- Capturas: `python tests/capturas.py CARPETA`.

## 💜 Créditos

Hecho por **Saúl Fuente González** (1.º ASIR) con la ayuda de [Claude Code](https://claude.com/claude-code) en la terminal.

Licencia [GPL-3.0](LICENSE): úsalo, cámbialo y compártelo libremente.
