# Bot de Licitaciones de Software (PLACSP)

> 🇬🇧 [English](README.en.md) · 🇪🇸 Español

[![Python >=3.10](https://img.shields.io/badge/Python-%3E%3D3.10-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Repositorio](https://img.shields.io/badge/GitHub-JorgeMantinan%2Flicitaciones--bot-181717)](https://github.com/JorgeMantinan/licitaciones-bot)

Recopilador y filtrador **local** de licitaciones públicas de software en España.
Consume los feeds **Atom oficiales** de la *Plataforma de Contratación del Sector
Público* (PLACSP) y, opcionalmente, la **Search API de TED** (avisos de la UE),
filtra las licitaciones **activas/en plazo** relacionadas con servicios de TI y
desarrollo de software, y guarda los resultados en **JSON**, **CSV** y un
**informe HTML** autocontenido, mostrando además una tabla en consola con `rich`
y una **notificación de escritorio** de Windows con `plyer`.

No lee el buscador web de la PLACSP (esa página es solo el menú de formularios
JSF); usa los **mismos datos** por su vía oficial: sindicación de datos abiertos
y API de TED. No envía nada a ningún servidor: solo descarga feeds y escribe
ficheros locales.

## Características

- **Varias fuentes oficiales**, activables por flags:

  | Fuente | Contenido | Flag |
  |---|---|---|
  | Licitaciones (`sindicacion_643`) | Perfil de contratación (principal) | por defecto |
  | Plataformas autonómicas (`sindicacion_1044`) | Licitaciones agregadas | `--incluir-agregadas` |
  | Contratos menores (`sindicacion_1143`) | Menores (se publican ya resueltos) | `--incluir-menores` |
  | Consultas preliminares (`sindicacion_1403`) | Avisos previos a licitar | `--incluir-consultas` |
  | TED (`api.ted.europa.eu`) | Convocatorias abiertas de España en la UE | `--incluir-ted` |

- **Filtrado por CPV y palabras clave**: CPV `720*`/`722*` (informática y
  programación) más listas de palabras clave en español e inglés, con lógica
  configurable (`cpv-y-palabras` por defecto, la más precisa) y blacklist de
  ruido (licencias Microsoft, hardware, impresoras, mobiliario...).
- **Perfil autónomo** (`--perfil autonomo`): descarta pliegos con exigencias de
  facturación, plantilla, experiencia o certificaciones, y limita el importe
  (75.000 EUR por defecto, ajustable). Ver *Perfil autónomo* más abajo.
- **Salidas**: `licitaciones_encontradas.json` y `.csv` (separador `;`, UTF-8 con
  BOM para Excel), `licitaciones_encontradas.html` (informe visual con buscador,
  filtros por fuente, ordenación, cuenta atrás de plazos y tema claro/oscuro) y
  `licitaciones_bot.log` con el detalle de cada ejecución.
- **Robustez**: reintento de red (3 intentos con espera creciente), URLs de
  respaldo si la PLACSP devuelve 404, y ejecución que no se bloquea si falla una
  fuente (p. ej. TED).
- **Notificación de escritorio** al terminar (deshabilitable) y apertura del
  informe HTML en Google Chrome (localiza `chrome.exe` en el registro; si no
  existe, usa el navegador por defecto).
- **Sin dependencias de servidor ni coste**: feeds públicos y reutilizables de
  la Administración General del Estado.

## Stack

- **Python 3.10+** (script único, sin framework)
- `feedparser` (feeds Atom), `requests` (HTTP y API de TED),
  `beautifulsoup4` (limpieza del texto del pliego), `rich` (tabla y logging de
  consola), `plyer` (notificación de escritorio de Windows)
- Lanzadores de Windows: `ejecutar_bot.bat`, `ejecutar_silencioso.vbs`,
  `abrir_resultados.bat`

## Estructura

| Fichero | Descripción |
|---|---|
| `bot_licitaciones.py` | Script principal (descarga, parseo, filtrado, salidas y notificación). |
| `requirements.txt` | Dependencias de Python. |
| `ejecutar_bot.bat` | Lanzador por lotes para Windows (usa `.venv` si existe, si no el Python del sistema). |
| `ejecutar_silencioso.vbs` | Lanza el `.bat` sin ventana CMD (para el Programador de Tareas). |
| `abrir_resultados.bat` | Abre el informe HTML en el navegador con un doble clic (acepta un prefijo: `abrir_resultados.bat licitaciones_hoy`). |
| `README.md` | Este documento. |
| `licitaciones_encontradas.json` / `.csv` / `.html` | Resultados (se generan al ejecutar). |
| `licitaciones_bot.log` | Registro de la ejecución (se genera al ejecutar). |

## Requisitos

- Windows 10/11 (también funciona en Linux/macOS, salvo la notificación de
  escritorio y los `.bat`).
- **Python 3.10 o superior** ([descarga](https://www.python.org/downloads/)),
  instalado con la opción *Add Python to PATH*.
- Conexión a Internet (el feed principal pesa ~13 MB por página).

## Puesta en marcha

### Instalación (una sola vez)

Abre una terminal en la carpeta del proyecto (`C:\web2026\licitaciones_bot`):

```bat
:: 1) (Recomendado) Entorno virtual aislado
python -m venv .venv

:: 2) Activarlo
.venv\Scripts\activate

:: 3) Instalar dependencias
pip install -r requirements.txt
```

Sin entorno virtual, instala directamente con
`pip install -r requirements.txt`. `ejecutar_bot.bat` prefiere
`.venv\Scripts\python.exe` y si no existe usa `python` del sistema.

### Ejecución manual

```bat
python bot_licitaciones.py
```

o, equivalentemente, `ejecutar_bot.bat` (por defecto ya lanza **todas** las
fuentes: la línea `set "BOT_ARGS=..."` del `.bat` tiene activados agregadas,
menores, consultas, TED, perfil autónomo y apertura del informe HTML). Los
argumentos que pases se **suman** a `BOT_ARGS`, nunca los sustituyen:

```bat
ejecutar_bot.bat --coincidencia cpv-o-palabras --paginas 2
```

Al terminar verás la tabla (o ficha por ficha en ventanas estrechas) con las
licitaciones encontradas, y aparecerá una notificación de escritorio con el
número de contratos hallados.

> Si editas `ejecutar_bot.bat`, déjalo en **ASCII puro** (sin acentos) y con fin
> de línea **CRLF**: `cmd.exe` rompe el fichero si lleva acentos UTF-8 después
> del `chcp 65001`.

### Opciones de línea de comandos

| Opción | Valor por defecto | Descripción |
|---|---|---|
| `--paginas N` | `1` | Páginas de **cada feed** a descargar (500 entradas por página; máximo 10). |
| `--estados LISTA` | `PUB` | Estados CODICE activos, p. ej. `--estados PUB,EV`. |
| `--estados-menores LISTA` | `RES,PUB` | Estados admitidos en contratos menores (se publican ya resueltos). |
| `--incluir-menores` | desactivado | Añade el feed de contratos menores (`sindicacion_1143`). |
| `--incluir-agregadas` | desactivado | Añade licitaciones de plataformas autonómicas (`sindicacion_1044`). |
| `--incluir-consultas` | desactivado | Añade consultas preliminares de mercado (`sindicacion_1403`). |
| `--incluir-ted` | desactivado | Añade convocatorias de España (CPV 720/722) de TED, avisos de la UE. |
| `--ted-dias N` | `7` | Días hacia atrás que se consulta en TED. |
| `--coincidencia MODO` | `cpv-y-palabras` | `cpv-y-palabras` (máxima precisión), `cpv-o-palabras`, `solo-cpv`, `solo-palabras`. |
| `--perfil PERFIL` | `general` | `general` = cualquier licitación; `autonomo` = solo las que un profesional individual puede acreditar (ver §5.1). Afecta al JSON/CSV y a la notificación; el informe HTML lleva siempre el listado completo. |
| `--importe-max EUR` | `None` (75000 con `--perfil autonomo`) | Presupuesto máximo; `0` = sin límite. |
| `--incluir-caducadas` | desactivado | Incluye licitaciones cuya fecha límite de ofertas ya pasó. |
| `--prefijo TEXTO` | `licitaciones_encontradas` | Nombre de los ficheros de salida (p. ej. `licitaciones_hoy`). |
| `--formato LISTA` | `json,csv,html` | Formatos de salida (`html` = informe visual). |
| `--abrir-html` | desactivado | Abre el informe visual en el navegador al terminar. |
| `--directorio RUTA` | carpeta del script | Dónde guardar los resultados. |
| `--solo-listado` | desactivado | No crea ficheros, solo muestra la tabla. |
| `--sin-notificacion` | desactivado | No envía la notificación de escritorio. |
| `--verbose` | desactivado | Registro de debug (el log se escribe siempre en `licitaciones_bot.log`). |

Ejemplos:

```bat
:: Resultados del día con el nombre licitaciones_hoy.json / .csv
python bot_licitaciones.py --prefijo licitaciones_hoy

:: Ampliar el alcance (más resultados, algo más de ruido)
python bot_licitaciones.py --coincidencia cpv-o-palabras

:: Sumar contratos menores de software
python bot_licitaciones.py --incluir-menores

:: Solo licitaciones accesibles para un autónomo
python bot_licitaciones.py --perfil autonomo
python bot_licitaciones.py --perfil autonomo --importe-max 150000
python bot_licitaciones.py --perfil autonomo --importe-max 0   :: sin límite

:: Todas las fuentes oficiales (PLACSP + agregadas + menores + consultas + TED)
python bot_licitaciones.py --incluir-agregadas --incluir-menores --incluir-consultas --incluir-ted

:: Ampliar la búsqueda a las 3 primeras páginas de cada feed
python bot_licitaciones.py --paginas 3
```

### Criterios de filtrado

1. **Estado**: solo licitaciones activas/en plazo.

   | Código | Significado | Se incluye por defecto |
   |---|---|---|
   | `PUB` | En plazo | sí |
   | `PRE` | Anuncio previo | no |
   | `EV` | Pendiente de adjudicación | no (activable con `--estados PUB,EV`) |
   | `ADJ` | Adjudicada | no |
   | `RES` | Resuelta | no |
   | `ANUL` | Anulada | no |

2. **Códigos CPV clave**: cualquier código que empiece por **`722`** (servicios
   de TI y programación) o **`720`** (servicios de informática).
3. **Palabras clave** en título o descripción del contrato (insensibles a
   mayúsculas y acentos), definidas en la constante `PALABRAS_CLAVE` del script:

   | Grupo | Términos |
   |---|---|
   | Núcleo | `software`, `desarrollo`, `desarrollo de software`, `programación`, `programador`, `aplicación`, `aplicaciones`, `app`, `web`, `sistema`, `sistemas`, `mantenimiento de sistemas`, `digitalización` |
   | Lenguajes/plataformas | `python`, `javascript`, `typescript`, `java`, `php`, `sql`, `mysql`, `postgresql`, `html`, `angular`, `react`, `node`, `django`, `laravel`, `wordpress` |
   | Arquitectura/despliegue | `api`, `api rest`, `backend`, `frontend`, `full stack`, `microservicios`, `devops`, `docker`, `kubernetes`, `cloud`, `saas` |
   | Datos e IA | `bases de datos`, `big data`, `inteligencia artificial`, `erp`, `crm` |
   | TI en español | `informatica`, `informaticas`, `servicios informaticos`, `sistemas de informacion` |
   | Otros | `móvil`, `móviles`, `interfaz`, `migración de datos` |

   Las palabras **genéricas** (`sistema`, `sistemas`, `web`, `móvil`, `móviles`,
   `interfaz`, `desarrollo`, `programación`) solo cuentan si **además** hay CPV
   720/722: evitan ruido como «programación cultural» o «sistema de incendios».

   En las fuentes **sin CPV** (menores y consultas) se usa la lista estricta
   `PALABRAS_CLAVE_ESTRECHAS` = lista completa − genéricas − ambiguas (`api`,
   que aparece en códigos urbanísticos, y `mantenimiento de sistemas`, que
   aparece en maquinaria). El masculino `informatico(s)` se dejó fuera a
   propósito: en títulos suele ser compra de hardware («equipos informáticos»).

4. **Exclusiones (blacklist de ruido)**: se descartan coincidencias con
   `licencia de uso microsoft`, `licencia microsoft`, `licencias microsoft`,
   `office365`, `office 365`, `microsoft 365`, `compra de impresoras`,
   `impresora(s)`, `suministro de toner`, `toner`, `hardware`, `limpieza`,
   `mobiliario`.
5. **Caducidad**: se ignoran las licitaciones cuya fecha límite de presentación
   ya pasó (salvo `--incluir-caducadas`). No aplica a los contratos menores
   (se publican ya resueltos) ni a las consultas (no llevan fecha).
6. **Duplicados**: por `origen` + expediente. En TED, por `origen` + título,
   porque la misma convocatoria se republica con un número de aviso nuevo
   cuando se modifica.

Las listas se editan en la sección *CONFIGURACIÓN GENERAL* de
`bot_licitaciones.py` (constantes `PREFIJOS_CPV`, `PALABRAS_CLAVE`,
`PALABRAS_GENERICAS`, `PALABRAS_EXCLUIDAS_ESTRECHA`, `EXCLUSIONES`).

### Perfil autónomo (`--perfil autonomo`)

Pensado para presentarse **como autónomo**: sin empresa, sin plantilla y sin
cifra de facturación consolidada. El bot descarta tres tipos de barreras:

| Barrera | Cómo la detecta |
|---|---|
| **Presupuesto alto** | `--importe-max` (75.000 EUR por defecto). Por encima, los pliegos suelen exigir solvencia económica que un autónomo reciente no acredita. |
| **Facturación mínima exigida** | Lee el texto del pliego del feed y descarta los que mencionan «volumen anual de negocios», «cifra de negocios», «fondo de circulante» o «patrimonio neto». |
| **Plantilla, experiencia o certificaciones** | También descarta «plantilla/personal mínimo», «X años de experiencia», «contratos similares», «ISO 9001/27001/14001» y «Esquema Nacional de Seguridad». |
| **Avisos de TED (UE)** | TED solo publica contratos **por encima de los umbrales de la UE**: grandes por definición, se descartan enteros. |

**Qué se conserva**: contratos menores, consultas preliminares, licitaciones
pequeñas y todo lo que no lleve esas exigencias. Medido sobre el feed real: 1 de
cada 3 pliegos menciona volumen de negocios y la mediana de presupuesto son
85.000 EUR (solo el 46 % está por debajo de 75.000 EUR), de ahí que el filtro
reduzca bastante el listado. En el resumen de consola verás los descartes `por
importe` y `por requisitos de solvencia`; en el informe HTML, los chips de
requisitos en rojo y un aviso morado de cabecera con el perfil activo.

> **Aviso importante**: el feed resume el pliego; el **PCAP completo (PDF)**
> puede exigir además solvencia técnica, experiencia certificada,
> subcontratación o cláusulas sociales. Antes de presentarse, lee siempre el
> pliego desde el enlace oficial de la licitación.

**También en el informe web**: la primera vez que abres
`licitaciones_encontradas.html` se crea el perfil **«Autónomo (programador)»**
con estos mismos criterios (≤ 75.000 EUR, sin barreras de solvencia, sin TED),
así que los campos aparecen rellenos y ves lo mismo que el JSON. Cualquier
persona puede borrarlo y crear sus propios perfiles: ver *Perfiles de búsqueda*
en la sección del informe visual.

### Reglas por fuente

| Fuente | Estado admitido | CPV obligatorio | Lista de palabras | Caducidad |
|---|---|---|---|---|
| Licitaciones (`643`) | `PUB` (`--estados`) | Sí (según `--coincidencia`) | Completa | Sí |
| Agregadas (`1044`) | `PUB` | Sí (según `--coincidencia`) | Completa | Sí |
| Contratos menores (`1143`) | `RES,PUB` (`--estados-menores`) | No (CPV **o** palabra) | Estricta | No |
| Consultas (`1403`) | `PUB` | No (CPV **o** palabra) | Estricta | No (no llevan fecha) |
| TED (UE) | Convocatorias `cn-*` | No (la consulta API ya filtra CPV) | Completa | Sí |

- **Contratos menores**: se publican ya resueltos (por eso `RES,PUB`), casi
  nunca llevan CPV, así que basta CPV **o** palabra; se filtran con la lista
  estricta. Si el feed no está disponible se avisa en el log y la ejecución
  continúa.
- **Consultas preliminares**: avisos donde la administración consulta al mercado
  **antes** de licitar (buen anticipo de oportunidades). No llevan CPV ni fecha
  límite; se filtran solo con la lista estricta y suelen tener títulos largos,
  por lo que es la fuente con más coincidencias.
- **TED**: API pública y **anónima** de la Unión Europea (sin claves). Consulta:
  comprador español (`ESP`) + CPV `720*`/`722*` + publicación en los últimos
  `--ted-dias` días, con `scope=ACTIVE`. Solo se conservan **convocatorias
  abiertas** (`cn-*`); se descartan avisos previos (`pin-*`), adjudicaciones
  (`can-*`) e instituciones de la UE (`buyer-legal-type = eu-*`). Cada aviso
  enlaza a `ted.europa.eu/es/notice/-/detail/…`.

### Fuente principal: feed de licitaciones

El endpoint histórico
`…/sourcing/licitaciones/PerfilContratante/perfilesContratantes.atom` devuelve
actualmente **HTTP 404**. El script mantiene el listado `URLS_FEED` y, si la
primera fuente no responde, prueba automáticamente las **URLs oficiales de
respaldo** del mismo canal de sindicación (`sindicacion_643`) publicadas por el
Ministerio de Hacienda:

```
https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom
https://contrataciondelestado.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom
```

Si la PLACSP rehabilita la URL original, volverá a usarse sin tocar nada. Las
demás fuentes (`sindicacion_1044`, `1143`, `1403`) siguen el mismo patrón con su
par de dominios. Cada feed se actualiza **a diario** con los cambios del día
anterior y reparte las entradas en páginas de 500 (`rel="next"`).

### Salidas

**`licitaciones_encontradas.json` y `.csv`** — un elemento por licitación con
estos campos:

| Campo | Contenido |
|---|---|
| `id_expediente` | Identificador de la licitación en la PLACSP. |
| `origen` | Fuente: `licitaciones`, `licitaciones agregadas`, `contratos menores`, `consultas preliminares` o `TED (UE)`. |
| `titulo` | Título del contrato. |
| `descripcion` | Objeto del contrato (proyecto/lotes). |
| `organo_contratacion` | Órgano de contratación (Ayuntamiento, Ministerio, etc.). |
| `importe_estimado_eur` | Importe estimado global del contrato. |
| `presupuesto_base_eur` | Presupuesto base sin IVA. |
| `fecha_limite_oferta` | Fecha límite de presentación de ofertas (`AAAA-MM-DD HH:MM`). |
| `fecha_actualizacion` | Última actualización de la entrada en el feed. |
| `estado` | Código de estado CODICE (`PUB`, `EV`, …). |
| `cpv` | Lista de códigos CPV del expediente. |
| `requisitos` | Exigencias detectadas en el pliego (p. ej. «facturación mínima (volumen/cifra de negocios)»). |
| `criterios` | Motivo de la coincidencia (CPV / palabra clave). |
| `enlace` | Enlace directo a la licitación en la PLACSP. |

El **CSV** usa `;` como separador y UTF-8 con BOM (Excel en español lo abre con
las tildes correctas); el **JSON** es UTF-8 sin escapar acentos.

**`licitaciones_bot.log`** — registro con fecha y hora de cada ejecución:
fuentes probadas, errores de red, páginas leídas, ficheros guardados y errores
inesperados. Es el primer sitio que hay que mirar cuando la tarea programada no
encuentra nada.

**Informe visual (`licitaciones_encontradas.html`)** — fichero autocontenido
(sin internet, sin servidor) que se abre con doble clic (o con
`abrir_resultados.bat`, que lo lanza con Google Chrome). Contiene **todos los
resultados** de la ejecución (no solo los del perfil del bot), para que cada
persona filtre a su manera:

- **Buscador** por título, órgano, CPV, criterio o requisito (sin distinguir
  mayúsculas ni acentos).
- **Píldoras por fuente** (licitaciones, agregadas, menores, consultas, TED)
  para activar o desactivar cada origen al vuelo.
- **Filtros**:
  | Filtro | Opciones |
  |---|---|
  | Importe | mínimo – máximo en euros |
  | Fecha límite | cualquiera · plazo abierto · cierra en ≤7 días · ≤30 días · sin fecha · ya caducada |
  | Actualizada | cualquier fecha · hoy · últimos 3 días · últimos 7 días |
  | Estado | todos los estados CODICE presentes (En plazo, Resuelta…) |
  | CPV | texto libre (`722`, `720`, `72224000`…) |
  | Requisitos del pliego | todos · sin barreras (aptas para autónomos) · sin ningún requisito · con requisitos |
  | Precisión | casilla «Solo CPV + palabra clave» |
  | Orden | recomendado / fecha límite / importe / más recientes / título, con ↑ ascendente o ↓ descendente |
- **Perfiles de búsqueda** (ver más abajo).
- **Fichas** con importe, cuenta atrás de la fecha límite (roja si caducó,
  ámbar si cierra en 10 días o menos), CPV, criterios de match, requisitos del
  pliego en rojo y botón al enlace oficial (PLACSP o TED).
- Cabecera con el resumen (total, coincidencias estrictas, plazos abiertos,
  cierres a 7 días) y, si el bot corre con `--perfil autonomo`, el aviso morado
  con el umbral aplicado.
- Tema claro/oscuro automático y diseño adaptable a móvil.

#### Perfiles de búsqueda (guardados en tu navegador)

Los filtros se pueden guardar como **perfiles con nombre** y reutilizarlos:

- **La primera vez** se crea automáticamente el perfil **«Autónomo
  (programador)»** con la configuración del bot (`--perfil autonomo`):
  importe hasta 75.000 €, sin barreras de solvencia y sin TED. Sus campos
  aparecen ya rellenos.
- **＋ Nuevo** — guarda los filtros actuales como un perfil nuevo.
- **💾 Guardar** — actualiza el perfil seleccionado (además, los cambios de
  cualquier filtro se guardan solos mientras haya un perfil seleccionado).
- **🗑 Borrar** — elimina el perfil (los filtros actuales se quedan en pantalla).
- **🧹 Limpiar filtros** — vuelve al estado por defecto y deselecciona el perfil.
- Todo se guarda con `localStorage`: **en tu navegador, sin salir del PC**, y se
  recuerda al día siguiente. Si abres el HTML en otro navegador u ordenador,
  tendrás que crear tus perfiles otra vez.

> Diferencia con el bot: `--perfil` decide lo que se guarda en **JSON/CSV** y lo
> que anuncia la notificación; el **HTML siempre lleva el listado completo** para
> que puedas explorar y crear tus propios perfiles.

El HTML se regenera en cada ejecución: es una fotografía del día; para histórico
conserva copias del JSON o usa `--prefijo licitaciones_hoy` y renómbralos por
fecha.

### Solución de problemas

| Problema | Solución |
|---|---|
| `No se encontró Python` | Instala Python 3.10+ con *Add to PATH*, o crea el entorno virtual: `python -m venv .venv`. |
| `ModuleNotFoundError: ...` | Faltan dependencias: `pip install -r requirements.txt` (o activa `.venv\Scripts\activate` antes). |
| No aparece la notificación | En Windows 10/11 activa *Configuración → Sistema → Notificaciones*. La tarea debe ejecutarse «con el usuario conectado». |
| Se abre en Opera/Edge en vez de Chrome | El bot busca `chrome.exe` en el registro y en las carpetas típicas; comprueba que Chrome esté instalado y mira en el log la línea «Abriendo el informe con Google Chrome». |
| La tarea no hace nada | Mira `licitaciones_bot.log`; comprueba la ruta del `.vbs` en *Acciones* y que `ejecutar_bot.bat` está en la misma carpeta. |
| `HTTP 404` en el feed | Es el comportamiento esperado: se usa automáticamente la URL oficial de respaldo. |
| Error en la API de TED | Reintenta 3 veces; si falla, se salta TED y el resto de fuentes siguen funcionando (ver el log). |
| Error de red / timeout | El script reintenta 3 veces con espera creciente y, si aun así falla, lo registra en el log y lanza una notificación de error sin bloquear la ejecución. |
| Caracteres raros en consola | El `.bat` ya ejecuta `chcp 65001`; en una terminal propia usa Windows Terminal o cambia la fuente a *Consolas* / *Cascadia Mono*. |
| Solo quiero CPV + palabras clave | `python bot_licitaciones.py --coincidencia cpv-y-palabras` |

## Despliegue

- **Ejecución 100 % local**: no hay servidor, base de datos ni despliegue en la
  nube; todo se ejecuta en el PC y solo escribe ficheros en su propia carpeta.
- La forma de «desplegarlo» en producción diaria es el **Programador de
  Tareas de Windows**: `Programador de Tareas → ejecutar_silencioso.vbs →
  ejecutar_bot.bat → bot_licitaciones.py`, sin ventanas emergentes.

  1. Prueba manual primero: `ejecutar_bot.bat` debe mostrar la tabla y crear
     `licitaciones_encontradas.json/.csv`. (Con doble clic la ventana se queda
     abierta pulsando una tecla; desde el `.vbs` no ocurre.)
  2. En el Programador de Tareas, *Crear tarea…* (no «Tarea básica»):
     - *General*: nombre `Bot Licitaciones Software`; «Ejecutar solo cuando el
       usuario esté conectado» activado (imprescindible para la notificación).
     - *Disparadores*: diario a la hora que prefieras (p. ej. 09:00).
     - *Acciones*: acción «Iniciar programa» con
       `C:\Windows\System32\wscript.exe`,
       argumentos `"C:\web2026\licitaciones_bot\ejecutar_silencioso.vbs"` e
       «Iniciar en» `C:\web2026\licitaciones_bot`. Los flags de fuentes van en
       `BOT_ARGS` del `.bat`; solo escribe argumentos en la tarea si quieres
       que use unos distintos.
     - *Condiciones*: desactiva «Solo si hay alimentación de corriente» en
       portátiles.
     - *Ajustes*: «Iniciar de nuevo cuanto antes» si no se ejecuta a tiempo y
       «Detenerla» (p. ej. a 1 hora) si sigue en ejecución.
  3. Comprobación: la ejecución dura unos 30–60 segundos; revisa la fecha del
     JSON, `licitaciones_bot.log` y el historial de la tarea.

## Herramientas de desarrollo

- **Lint con `ruff`**: `ruff check bot_licitaciones.py`. Está instalado en el
  `.venv` (no forma parte de `requirements.txt`); su caché se guarda en
  `.ruff_cache/`.
- **Tests**: ninguno aún. `pytest` es el candidato natural para la lógica de
  filtrado (CPV, palabras clave, blacklist de ruido, deduplicación y perfil
  autónomo); de momento la validación se hace con ejecuciones reales sobre el
  feed.

## Estado

- Herramienta personal local en uso diario; bajo control de versiones Git con
  remoto en `JorgeMantinan/licitaciones-bot` (rama `main`), pero sin pruebas
  automatizadas y sin CI (se valida con ejecuciones reales sobre el
  feed).
- Compatible con Python 3.10+; `plyer` es opcional en la práctica (sin él se
  sigue funcionando, solo sin notificación de escritorio).
- Los datos proceden de un feed público y reutilizable de la Administración
  General del Estado (PLACSP / datos abiertos); úsalo conforme a la normativa de
  reutilización de la información pública. Esta herramienta **no sustituye** a
  la consulta oficial ni a la presentación de ofertas en la plataforma.
