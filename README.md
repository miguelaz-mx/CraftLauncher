# CraftLauncher

- Es un launcher de minecraft que funciona sin cuenta de microsoft 

### Descargas

| Sistema operativo | Archivo | Formato |
|:------------------|:--------|:--------|
| Linux | `craftlauncher_1.1.2_amd64` | `.deb` |
| Windows | `CraftLauncher-Setup-1.1.2` | `.exe` |


### Requisitos
- Python 3.10 o superior con `tkinter` ; en Linux Debian es: `sudo apt install python3-tk`.
- Las dependencias que usa el launcher estan en `requirements.txt`.
- Se ejecuta con `python main.py`.

### La interfaz
<p align="center">
  <img src="./example/imaje.png" alt="Descripción de la imagen" width="600" />
</p>

### CurseForge
- Los mods de `CurseForge` exige una API key propia (https://console.curseforge.com/). Y pegala en **Ajustes → Integraciones**. Modrinth no necesita nada.

### Instalacion
- git clone https://github.com/miguelaz-mx/CraftLauncher.git
- cd CraftLauncher
- python3 -m pip install customtkinter requests pillow
- python3 main.py

### Estructura
CraftLauncher/
├── assets/          
├── core/            
├── example/        
├── tests/          
├── tools/       
├── main.py         
└── requirements.txt 

### Notas
- ojo no sirve para servidores que exijan cuenta premium por ejemplo Hypixel.
- Las skins que se guardan en el launcher, pero no se puede verlos en el juego.
