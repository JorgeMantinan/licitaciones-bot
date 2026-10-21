#!/usr/bin/env python3
"""
bot_licitaciones.py
===================

Recopilador y filtrador de licitaciones públicas de software en España.

Descripción
-----------
Consume el feed Atom público oficial de la Plataforma de Contratación del
Sector Público (PLACSP), filtra las licitaciones activas relacionadas con
software / servicios de TI (códigos CPV 720* y 722* + palabras clave) y
guarda los resultados en JSON y CSV, mostrando además una tabla en consola
con `rich` y una notificación de escritorio con `plyer`.

Uso
---
    python bot_licitaciones.py
    python bot_licitaciones.py --paginas 3 --coincidencia cpv-y-palabras
    python bot_licitaciones.py --prefijo licitaciones_hoy --sin-notificacion
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import re
import subprocess
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import feedparser
import requests
from bs4 import BeautifulSoup
from requests.exceptions import RequestException

# Notificación de escritorio (Windows): se usa si la librería está instalada.
try:  # pragma: no cover - depende del entorno
    from plyer import notification as plyer_notification
except Exception:  # noqa: BLE001 - plyer es opcional; se seguirá sin notificaciones
    plyer_notification = None

from rich.console import Console
from rich.logging import RichHandler
from rich.markup import escape
from rich.table import Table
from rich.text import Text

# ==========================================================================
# 1. CONFIGURACIÓN GENERAL
# ==========================================================================

BASE_DIR = Path(__file__).resolve().parent
ARCHIVO_LOG = BASE_DIR / "licitaciones_bot.log"

# Feed oficial solicitado (perfil del contratante de la PLACSP).
URL_FEED_PRINCIPAL = (
    "https://contrataciondelestado.es/sourcing/licitaciones/"
    "PerfilContratante/perfilesContratantes.atom"
)

# URLs de respaldo oficiales: mismo canal de sindicación (sindicacion_643).
URLS_FEED_RESPALDO: tuple[str, ...] = (
    (
        "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/"
        "licitacionesPerfilesContratanteCompleto3.atom"
    ),
    (
        "https://contrataciondelestado.es/sindicacion/sindicacion_643/"
        "licitacionesPerfilesContratanteCompleto3.atom"
    ),
)

URLS_FEED: tuple[str, ...] = (URL_FEED_PRINCIPAL,) + URLS_FEED_RESPALDO

# Feed opcional de CONTRATOS MENORES (sindicacion_1143). La PLACSP los publica
# una vez resueltos y, en su mayoría, sin código CPV: se filtran con reglas propias.
URLS_FEED_MENORES: tuple[str, ...] = (
    (
        "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_1143/"
        "contratosMenoresPerfilesContratantes.atom"
    ),
    (
        "https://contrataciondelestado.es/sindicacion/sindicacion_1143/"
        "contratosMenoresPerfilesContratantes.atom"
    ),
)

# Feed opcional de licitaciones de PLATAFORMAS AUTONÓMICAS PROPIAS, que publican
# en la PLACSP mediante el mecanismo de agregación (sindicacion_1044).
URLS_FEED_AGREGADAS: tuple[str, ...] = (
    (
        "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_1044/"
        "PlataformasAgregadasSinMenores.atom"
    ),
    (
        "https://contrataciondelestado.es/sindicacion/sindicacion_1044/"
        "PlataformasAgregadasSinMenores.atom"
    ),
)

# Feed opcional de CONSULTAS PRELIMINARES DE MERCADO (sindicacion_1403):
# la administración consulta al mercado antes de licitar. Casi nunca llevan CPV.
URLS_FEED_CONSULTAS: tuple[str, ...] = (
    (
        "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_1403/"
        "CPM_SectorPublico.atom"
    ),
    (
        "https://contrataciondelestado.es/sindicacion/sindicacion_1403/"
        "CPM_SectorPublico.atom"
    ),
)

# TED (Tenders Electronic Daily): avisos de licitación de la UE por encima de
# umbrales. Search API pública y anónima (sin autenticación).
URL_TED_BUSQUEDA = "https://api.ted.europa.eu/v3/notices/search"
TED_CAMPOS: tuple[str, ...] = (
    "publication-number",
    "notice-type",
    "notice-title",
    "description-glo",
    "buyer-name",
    "buyer-legal-type",
    "publication-date",
    "total-value",
    "deadline-receipt-tender-date-lot",
    "classification-cpv",
)
TED_LIMITE_PAGINA = 100  # avisos por petición (máximo admitido por la API)
TED_PAGINAS_MAX: int = 5
TED_DIAS_DEFECTO: int = 7  # días hacia atrás que se consulta en TED

# Espacios de nombres XML del formato CODICE usado por la PLACSP.
NS: dict[str, str] = {
    "atom": "http://www.w3.org/2005/Atom",
    "cac": "urn:dgpe:names:draft:codice:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:dgpe:names:draft:codice:schema:xsd:CommonBasicComponents-2",
    "cacx": "urn:dgpe:names:draft:codice-place-ext:schema:xsd:"
    "CommonAggregateComponents-2",
    "cbcx": "urn:dgpe:names:draft:codice-place-ext:schema:xsd:"
    "CommonBasicComponents-2",
}

# Estados de licitación (lista oficial CODICE 2.04).
ESTADOS_CODICE: dict[str, str] = {
    "PRE": "Anuncio previo",
    "PUB": "En plazo",
    "EV": "Pendiente de adjudicación",
    "ADJ": "Adjudicada",
    "RES": "Resuelta",
    "ANUL": "Anulada",
}

# Estados considerados "activos / en plazo" por defecto.
ESTADOS_ACTIVOS_DEFECTO: tuple[str, ...] = ("PUB",)

# Los contratos menores se publican ya resueltos (RES) o todavía en plazo (PUB).
ESTADOS_MENORES_DEFECTO: tuple[str, ...] = ("RES", "PUB")

# Orígenes de datos posibles (campo `origen` de cada licitación).
ORIGEN_LICITACIONES = "licitaciones"
ORIGEN_MENORES = "contratos menores"
ORIGEN_AGREGADAS = "licitaciones agregadas"
ORIGEN_CONSULTAS = "consultas preliminares"
ORIGEN_TED = "TED (UE)"

# Etiqueta que se muestra junto al criterio de match de cada origen.
ETIQUETAS_ORIGEN: dict[str, str] = {
    ORIGEN_MENORES: "contrato menor",
    ORIGEN_AGREGADAS: "agregada",
    ORIGEN_CONSULTAS: "consulta preliminar",
    ORIGEN_TED: "TED",
}

# Orígenes donde se aplica "CPV o palabra clave": el CPV no es obligatorio
# (los menores y las consultas casi nunca lo llevan; en TED ya viene filtrado
# por la propia consulta a la API).
ORIGENES_LOGICA_OR: tuple[str, ...] = (
    ORIGEN_MENORES,
    ORIGEN_CONSULTAS,
    ORIGEN_TED,
)

# Orígenes que usan la lista estricta de palabras clave (sin términos genéricos
# como "sistema" o "web", que en títulos sueltos generan mucho ruido).
ORIGENES_LISTA_ESTRECHA: tuple[str, ...] = (ORIGEN_MENORES, ORIGEN_CONSULTAS)

# Prefijos CPV de interés: 720* (servicios de informática) y 722* (TI/programación).
PREFIJOS_CPV: tuple[str, ...] = ("720", "722")

# Palabras clave (la comparación elimina acentos y distinción de mayúsculas).
PALABRAS_CLAVE: tuple[str, ...] = (
    # --- Núcleo: software y programación ---
    "software",
    "desarrollo",
    "desarrollo de software",
    "programación",
    "programador",
    "aplicación",
    "aplicaciones",
    "app",
    "web",
    "sistemas",
    "sistema",
    "mantenimiento de sistemas",
    "digitalización",
    # --- Lenguajes y plataformas ---
    "python",
    "javascript",
    "typescript",
    "java",
    "php",
    "sql",
    "mysql",
    "postgresql",
    "html",
    "angular",
    "react",
    "node",
    "django",
    "laravel",
    "wordpress",
    # --- Arquitectura y despliegue ---
    "api",
    "api rest",
    "backend",
    "frontend",
    "full stack",
    "microservicios",
    "devops",
    "docker",
    "kubernetes",
    "cloud",
    "saas",
    # --- Datos e inteligencia artificial ---
    "bases de datos",
    "big data",
    "inteligencia artificial",
    "erp",
    "crm",
    # --- Otros términos de desarrollo ---
    "móvil",
    "móviles",
    "interfaz",
    "migración de datos",
    # "informática" (y femenino) es señal de TI; el masculino ("equipos
    # informáticos", "equipamiento informático") suele ser compra de hardware.
    "informatica",
    "informaticas",
    "servicios informaticos",
    "sistemas de informacion",
)

# Palabras demasiado genéricas (o ambiguas en español: "desarrollo local",
# "programación cultural"): solo convencen cuando además hay CPV 720/722.
# En los contratos menores y las consultas (casi nunca llevan CPV) no se usan.
PALABRAS_GENERICAS: tuple[str, ...] = (
    "sistema",
    "sistemas",
    "web",
    "móvil",
    "móviles",
    "interfaz",
    "desarrollo",
    "programación",
)

# Palabras válidas con CPV pero ambiguas sin él: "API" aparece en códigos
# urbanísticos y "mantenimiento de sistemas" en maquinaria y vehículos.
PALABRAS_EXCLUIDAS_ESTRECHA: tuple[str, ...] = ("api", "mantenimiento de sistemas")

# Subconjunto estricto de términos de software (contratos menores y consultas).
PALABRAS_CLAVE_ESTRECHAS: tuple[str, ...] = tuple(
    palabra
    for palabra in PALABRAS_CLAVE
    if palabra not in PALABRAS_GENERICAS
    and palabra not in PALABRAS_EXCLUIDAS_ESTRECHA
)

# ---------------------------------------------------------------------------
# PERFIL AUTÓNOMO: contratos accesibles para un profesional individual sin
# plantilla, sin antigüedad empresarial ni cifra de facturación consolidada.
# ---------------------------------------------------------------------------
# Límite de presupuesto por defecto del perfil. Es una barrera práctica: por
# encima de esa cifra los pliegos suelen exigir solvencia económica (volumen
# de negocios, fondo de circulante) que un autónomo reciente no acredita.
IMPORTE_MAX_AUTONOMO: int = 75_000

# Requisitos que se detectan en el texto del pliego (todas las descripciones
# de requisitos/evaluación que trae el feed). Los patrones van EN MINÚSCULAS Y
# SIN ACENTOS, igual que el texto ya normalizado con `normalizar()`.
REQUISITOS_PLIEGO: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "facturación mínima (volumen/cifra de negocios)",
        ("volumen anual de negocios", "cifra de negocios", "volumen de negocio",
         "volumen anual de ventas"),
    ),
    (
        "solvencia patrimonial (fondo de circulante/patrimonio)",
        ("fondo de circulante", "patrimonio neto", "fondo de propietario",
         "situacion financiera"),
    ),
    (
        "plantilla o personal mínimo",
        ("plantilla minima", "personal minimo", "numero minimo de trabajadores",
         "minimo de trabajadores", "plantilla media", "cuadrilla minima"),
    ),
    (
        "experiencia mínima acreditada",
        ("anos de experiencia", "experiencia minima", "contratos similares",
         "antiguedad minima"),
    ),
    (
        "certificación obligatoria (ISO/ENS)",
        ("iso 9001", "iso 27001", "iso 14001", "esquema nacional de seguridad",
         "certificacion de calidad", "certificado de calidad"),
    ),
    (
        "mínimo cuantificado exigido",
        ("no inferior", "minimo de", "minimo del", "valor minimo"),
    ),
)

# Requisitos que el perfil autónomo considera barrera de entrada (se descartan).
REQUISITOS_BARRERA: tuple[str, ...] = (
    "facturación mínima (volumen/cifra de negocios)",
    "solvencia patrimonial (fondo de circulante/patrimonio)",
    "plantilla o personal mínimo",
    "experiencia mínima acreditada",
    "certificación obligatoria (ISO/ENS)",
)

# Blacklist de ruido: si el texto contiene alguna expresión, se descarta.
EXCLUSIONES: tuple[str, ...] = (
    "licencia de uso microsoft",
    "licencia microsoft",
    "licencias microsoft",
    "office365",
    "office 365",
    "microsoft 365",
    "compra de impresoras",
    "impresora",
    "impresoras",
    "suministro de toner",
    "toner",
    "hardware",
    "limpieza",
    "mobiliario",
)

# Ajustes de red y de proceso.
TIMEOUT_CONEXION: tuple[int, int] = (15, 120)  # (conectar, leer) en segundos
REINTENTOS: int = 3
ESPERA_REINTENTO: int = 2  # segundos; se eleva al número de intento
MAX_PAGINAS: int = 10  # tope de seguridad al seguir el enlace rel="next"
USER_AGENT: str = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "LicitacionesBot/1.0 (+uso personal; feed oficial PLACSP)"
)

# Prefijo por defecto de los ficheros de salida (sin extensión).
PREFIJO_SALIDA_DEFECTO: str = "licitaciones_encontradas"

console = Console()


# ==========================================================================
# 2. EXCEPCIONES PROPIAS
# ==========================================================================


class ErrorLicitaciones(Exception):
    """Excepción base del bot."""


class ErrorDescarga(ErrorLicitaciones):
    """No se ha podido descargar ningún feed oficial."""


class ErrorParseo(ErrorLicitaciones):
    """El contenido descargado no es un feed Atom/CODICE válido."""


# ==========================================================================
# 3. LOGGING Y CONSOLA
# ==========================================================================

FORMATO_LOG = logging.Formatter(
    "%(asctime)s | %(levelname)-8s | %(message)s", "%H:%M:%S"
)


def configurar_logging(verbose: bool = False) -> logging.Logger:
    """Prepara el logger: fichero `.log` (siempre) + consola con rich."""
    log = logging.getLogger("bot_licitaciones")
    log.setLevel(logging.DEBUG if verbose else logging.INFO)
    log.handlers.clear()
    log.propagate = False

    # Fichero: imprescindible cuando se ejecuta oculto desde el .bat/.vbs.
    try:
        manejador_fichero = logging.FileHandler(ARCHIVO_LOG, encoding="utf-8")
        manejador_fichero.setFormatter(FORMATO_LOG)
        manejador_fichero.setLevel(logging.DEBUG)
        log.addHandler(manejador_fichero)
    except OSError as exc:  # pragma: no cover
        log.warning("No se pudo crear el fichero de log: %s", exc)

    # Consola.
    manejador_consola = logging.StreamHandler(sys.stdout)
    manejador_consola.setFormatter(
        RichHandler(console=console, show_time=False, show_path=False, markup=True)
    )
    manejador_consola.setLevel(logging.DEBUG if verbose else logging.INFO)
    log.addHandler(manejador_consola)
    return log


def configurar_consola_windows() -> None:
    """Fuerza la consola de Windows a UTF-8 para no romper acentos/emojis."""
    if sys.platform != "win32":  # pragma: no cover
        return
    try:  # pragma: no cover
        import ctypes

        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        for flujo in (sys.stdout, sys.stderr):
            flujo.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    except Exception as exc:  # noqa: BLE001 - la consola puede ser de solo lectura
        # Sigue siendo posible ejecutar el bot: solo se pierde el formato UTF-8.
        logging.getLogger("bot_licitaciones").debug(
            "No se pudo configurar la consola UTF-8: %s", exc
        )


# La consola se configura antes que el logger para no perder tildes/emojis.
configurar_consola_windows()
logger = configurar_logging()


# ==========================================================================
# 4. UTILIDADES DE TEXTO Y DE DATOS
# ==========================================================================


def normalizar(texto: str) -> str:
    """Minúsculas, sin acentos y con espacios colapsados (para comparar)."""
    if not texto:
        return ""
    bajo = unicodedata.normalize("NFKD", texto.lower())
    sin_acentos = "".join(c for c in bajo if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sin_acentos).strip()


def limpiar_texto(texto: str) -> str:
    """Elimina etiquetas/entidades HTML (beautifulsoup) y espacios sobrantes."""
    if not texto:
        return ""
    texto = texto.replace("\r", " ").replace("\n", " ")
    if "<" in texto or "&" in texto:
        texto = BeautifulSoup(texto, "html.parser").get_text(" ")
    return re.sub(r"\s+", " ", texto).strip()


def compilar_frase(frase: str) -> re.Pattern[str]:
    """Compila una frase como patrón con límites de palabra, insensible a mayúsculas."""
    palabras = normalizar(frase).split()
    if not palabras:
        raise ValueError("Frase de búsqueda vacía")
    cuerpo = r"\s+".join(re.escape(p) for p in palabras)
    return re.compile(r"(?<!\w)" + cuerpo + r"(?!\w)")


def detectar_requisitos(texto: str) -> list[str]:
    """
    Detecta en el texto del pliego las exigencias que dificultan acceder
    como autónomo (facturación mínima, plantilla, certificaciones…).

    `texto` debe llegar ya normalizado (minúsculas y sin acentos), igual que
    los patrones de `REQUISITOS_PLIEGO`.
    """
    if not texto:
        return []
    return [
        etiqueta
        for etiqueta, patrones in REQUISITOS_PLIEGO
        if any(patron in texto for patron in patrones)
    ]


def parsear_importe(texto: str) -> float | None:
    """Convierte importes ('684719.35', '1.234,56', '6.500') a float en euros."""
    if not texto:
        return None
    limpio = texto.replace("€", "").replace("EUR", "").replace("\xa0", "")
    limpio = limpio.replace(" ", "").strip()
    if not limpio:
        return None

    if "," in limpio and "." in limpio:
        # El separador situado más a la derecha es el decimal.
        if limpio.rfind(",") > limpio.rfind("."):
            limpio = limpio.replace(".", "").replace(",", ".")
        else:
            limpio = limpio.replace(",", "")
    elif "," in limpio:
        limpio = limpio.replace(".", "").replace(",", ".")
    elif "." in limpio and re.fullmatch(r"\d{1,3}(\.\d{3})+", limpio):
        # Distingue miles ('1.234') de decimal ('1234.56').
        limpio = limpio.replace(".", "")

    try:
        return round(float(limpio), 2)
    except ValueError:
        return None


def formatear_euros(valor: float | None) -> str:
    """Formatea un importe al estilo español: 1.234,56 €."""
    if valor is None:
        return "—"
    texto = f"{valor:,.2f}"
    return texto.replace(",", "\x00").replace(".", ",").replace("\x00", ".") + " €"


def acortar(texto: str, maximo: int = 60) -> str:
    """Recorta un texto para las tablas de consola."""
    texto = texto or ""
    return texto if len(texto) <= maximo else texto[: maximo - 1] + "…"


# ==========================================================================
# 5. MODELO DE DATOS
# ==========================================================================


@dataclass
class Licitacion:
    """Representación normalizada de una licitación publicada en la PLACSP."""

    id_expediente: str
    origen: str
    titulo: str
    descripcion: str
    organo_contratacion: str
    importe_estimado_eur: float | None
    presupuesto_base_eur: float | None
    fecha_limite_oferta: str
    fecha_actualizacion: str
    estado: str
    cpv: list[str] = field(default_factory=list)
    requisitos: list[str] = field(default_factory=list)
    criterios: list[str] = field(default_factory=list)
    enlace: str = ""

    @property
    def importe_referencia(self) -> float | None:
        """Presupuesto base si existe; si no, importe estimado."""
        return self.presupuesto_base_eur or self.importe_estimado_eur

    @property
    def cpv_claves(self) -> list[str]:
        """Códigos CPV que empiezan por 720 o 722."""
        return [codigo for codigo in self.cpv if codigo.startswith(PREFIJOS_CPV)]

    @property
    def es_menor(self) -> bool:
        """True si proviene del feed de contratos menores."""
        return self.origen == ORIGEN_MENORES

    @property
    def texto_busqueda(self) -> str:
        """Título + descripción normalizados (sobre ellos actúan los filtros)."""
        return normalizar(f"{self.titulo} {self.descripcion}")

    @property
    def clave_duplicado(self) -> str:
        """Clave de deduplicación por origen y expediente."""
        if self.origen == ORIGEN_TED:
            # TED republica el mismo contrato con un número de aviso nuevo
            # cuando hay modificaciones: se deduplica por título.
            return f"{self.origen}:{normalizar(self.titulo)}"
        return f"{self.origen}:{self.id_expediente or normalizar(self.titulo)}"


@dataclass
class Estadisticas:
    """Contadores de la ejecución, para el resumen por consola."""

    paginas: int = 0
    leidas: int = 0
    descartadas_estado: int = 0
    descartadas_caducidad: int = 0
    descartadas_exclusion: int = 0
    descartadas_sin_coincidencia: int = 0
    descartadas_importe: int = 0
    descartadas_requisitos: int = 0
    coincidencias: int = 0
    coincidencias_estrictas: int = 0  # CPV y palabra clave a la vez
    duplicadas: int = 0
    guardadas: int = 0


# ==========================================================================
# 6. DESCARGA DEL FEED (reintentos + URL de respaldo)
# ==========================================================================


def crear_sesion() -> requests.Session:
    """Sesión HTTP con cabeceras de navegador (algunos servidores las exigen)."""
    sesion = requests.Session()
    sesion.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept": "application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
            "Accept-Language": "es-ES,es;q=0.9",
        }
    )
    return sesion


def descargar_pagina(
    sesion: requests.Session, url: str, timeout: tuple[int, int] = TIMEOUT_CONEXION
) -> bytes:
    """Descarga una URL con reintentos. Lanza ErrorDescarga si todo falla."""
    ultimo_error: Exception | None = None

    for intento in range(1, REINTENTOS + 1):
        try:
            respuesta = sesion.get(url, timeout=timeout)
            if respuesta.status_code == 404:
                # URL antigua o retirada: no tiene sentido reintentar.
                raise ErrorDescarga(f"HTTP 404 (URL no disponible): {url}")
            respuesta.raise_for_status()
            if not respuesta.content:
                raise ErrorDescarga(f"Respuesta vacía desde {url}")
            return respuesta.content
        except ErrorDescarga:
            raise
        except (RequestException, OSError) as exc:
            ultimo_error = exc
            espera = ESPERA_REINTENTO**intento
            logger.warning(
                "Error de red en %s (intento %s/%s): %s — reintentando en %ss",
                url,
                intento,
                REINTENTOS,
                exc,
                espera,
            )
            time.sleep(espera)

    raise ErrorDescarga(f"No se pudo descargar {url}: {ultimo_error}")


def obtener_feed_inicial(
    sesion: requests.Session, urls: Sequence[str], etiqueta: str = ORIGEN_LICITACIONES
) -> tuple[bytes, str]:
    """Prueba las URLs oficiales en orden hasta que alguna responda."""
    errores: list[str] = []
    for url in urls:
        try:
            logger.info("Descargando feed de %s: %s", etiqueta, url)
            contenido = descargar_pagina(sesion, url)
            logger.info(
                "Feed descargado: %.1f MB", len(contenido) / (1024 * 1024)
            )
            return contenido, url
        except ErrorDescarga as exc:
            errores.append(str(exc))
            logger.warning("Fuente descartada: %s", exc)

    raise ErrorDescarga(
        f"Ninguna fuente oficial de {etiqueta} respondió correctamente:\n  - "
        + "\n  - ".join(errores)
    )


# ==========================================================================
# 7. PARSEO DEL FEED ATOM/CODICE
# ==========================================================================


def _txt(nodo: ET.Element, ruta: str, defecto: str = "") -> str:
    """Extrae el texto de una ruta XPath relativa con los espacios de nombres."""
    valor = nodo.findtext(ruta, default=None, namespaces=NS)
    return (valor or "").strip() if valor else defecto


def _enlace_entry(entrada: ET.Element) -> str:
    """URL de la licitación en la PLACSP (primer <link href=...> del entry)."""
    for enlace in entrada.findall("atom:link", NS):
        href = (enlace.get("href") or "").strip()
        if href:
            return href
    return _txt(entrada, "atom:id")


def _extraer_organo(resumen: str) -> str:
    """Órgano de contratación a partir del resumen textual del entry."""
    patron = re.search(
        r"[OÓ]rgano de contrataci[óÓ]n:\s*(.+?);\s*Importe:",
        resumen,
        re.IGNORECASE,
    )
    if not patron:
        patron = re.search(
            r"[OÓ]rgano de contrataci[óÓ]n:\s*(.+?)\s*;", resumen, re.IGNORECASE
        )
    return limpiar_texto(patron.group(1)) if patron else ""


def _extraer_importe_resumen(resumen: str) -> float | None:
    """Importe indicado en el resumen ('Importe: 6500 EUR')."""
    patron = re.search(r"Importe:\s*([0-9][0-9.,]*)", resumen, re.IGNORECASE)
    return parsear_importe(patron.group(1)) if patron else None


def parsear_entrada(entrada: ET.Element, origen: str = ORIGEN_LICITACIONES) -> Licitacion | None:
    """Convierte un <entry> del feed en un objeto Licitacion."""
    titulo = limpiar_texto(_txt(entrada, "atom:title"))
    resumen = limpiar_texto(_txt(entrada, "atom:summary"))
    enlace = _enlace_entry(entrada)

    if not titulo and not resumen:
        return None

    cfs = entrada.find("cacx:ContractFolderStatus", NS)

    expediente = ""
    organo = ""
    estado_codigo = ""
    fecha_limite = ""
    importe_estimado: float | None = None
    presupuesto_base: float | None = None
    cpv: list[str] = []
    requisitos: list[str] = []
    proyecto = ""
    partes: list[str] = []

    if cfs is not None:
        expediente = _txt(cfs, "cbcx:ContractFolderID")
        estado_codigo = _txt(cfs, "cbcx:ContractFolderStatusCode").upper()

        # Órgano de contratación (estructurado).
        organo = _txt(
            cfs, "cacx:LocatedContractingParty/cac:Party/cac:PartyName/cbc:Name"
        )

        # Importes: presupuesto base sin IVA e importe estimado global.
        presupuesto_base = parsear_importe(
            _txt(cfs, "cac:ProcurementProject/cac:BudgetAmount/cbc:TaxExclusiveAmount")
        )
        importe_estimado = parsear_importe(
            _txt(
                cfs,
                "cac:ProcurementProject/cac:BudgetAmount/"
                "cbc:EstimatedOverallContractAmount",
            )
        )
        if presupuesto_base is None:
            presupuesto_base = parsear_importe(
                _txt(cfs, "cac:ProcurementProject/cac:BudgetAmount/cbc:TotalAmount")
            )

        # Códigos CPV del expediente y de sus lotes (si los hubiera).
        rutas_cpv = (
            (
                "cac:ProcurementProject/cac:RequiredCommodityClassification/"
                "cbc:ItemClassificationCode"
            ),
            (
                "cac:ProcurementProjectLot/cac:RequiredCommodityClassification/"
                "cbc:ItemClassificationCode"
            ),
        )
        for ruta in rutas_cpv:
            for nodo in cfs.findall(ruta, NS):
                codigo = (nodo.text or "").strip()
                if codigo and codigo not in cpv:
                    cpv.append(codigo)

        # Objeto del contrato: proyecto y, si existen, los lotes asociados.
        proyecto = limpiar_texto(_txt(cfs, "cac:ProcurementProject/cbc:Name"))
        if proyecto:
            partes.append(proyecto)
        for lote in cfs.findall("cac:ProcurementProjectLot", NS):
            nombre_lote = limpiar_texto(_txt(lote, "cbc:Name"))
            if nombre_lote:
                partes.append(nombre_lote)

        # Fecha límite de presentación de ofertas (respaldo: doc. disponibles).
        fin_oferta = _txt(
            cfs, "cac:TenderingProcess/cac:TenderSubmissionDeadlinePeriod/cbc:EndDate"
        )
        hora_oferta = _txt(
            cfs, "cac:TenderingProcess/cac:TenderSubmissionDeadlinePeriod/cbc:EndTime"
        )
        if fin_oferta:
            fecha_limite = f"{fin_oferta} {hora_oferta}".strip()
        else:
            fin_docs = _txt(
                cfs, "cac:TenderingProcess/cac:DocumentAvailabilityPeriod/cbc:EndDate"
            )
            hora_docs = _txt(
                cfs, "cac:TenderingProcess/cac:DocumentAvailabilityPeriod/cbc:EndTime"
            )
            fecha_limite = f"{fin_docs} {hora_docs}".strip()

        # Requisitos del pliego (solvencia económica, plantilla, certificaciones…):
        # se extraen de todas las descripciones de requisitos y evaluación que
        # trae el propio feed y se usan en el perfil autónomo.
        textos_requisitos = [
            (nodo.text or "")
            for nodo in cfs.iter()
            if nodo.tag.endswith("}Description") and nodo.text
        ]
        requisitos = detectar_requisitos(normalizar(" ".join(textos_requisitos)))

    # ---- Respaldos a partir del resumen textual del propio entry ----
    if not organo:
        organo = _extraer_organo(resumen)
    if presupuesto_base is None and importe_estimado is None:
        presupuesto_base = _extraer_importe_resumen(resumen)
    if not estado_codigo:
        encontrado = re.search(r"Estado:\s*([A-Za-zÁÉÍÓÚÑáéíóúñ]+)", resumen, re.IGNORECASE)
        if encontrado:
            estado_codigo = encontrado.group(1).upper()
    if not expediente:
        ident = re.search(r"Id licitaci[óÓ]n:\s*([^;]+)", resumen, re.IGNORECASE)
        expediente = ident.group(1).strip() if ident else ""
    if not titulo:
        titulo = proyecto

    # Descripción: objeto del contrato (proyecto de compra y lotes).
    # No se usa el resumen estructurado del entry porque incluye el nombre del
    # órgano de contratación y provocaría falsos positivos en las palabras clave.
    vistos: set = set()
    descripcion_partes: list[str] = []
    for parte in partes:
        clave = normalizar(parte)
        if clave and clave not in vistos:
            vistos.add(clave)
            descripcion_partes.append(parte)
    descripcion = " | ".join(descripcion_partes)

    return Licitacion(
        id_expediente=expediente or titulo,
        origen=origen,
        titulo=titulo,
        descripcion=descripcion,
        organo_contratacion=organo,
        importe_estimado_eur=importe_estimado,
        presupuesto_base_eur=presupuesto_base,
        fecha_limite_oferta=fecha_limite,
        fecha_actualizacion=_txt(entrada, "atom:updated"),
        estado=estado_codigo,
        cpv=cpv,
        requisitos=requisitos,
        enlace=enlace,
    )


def parsear_feed(
    contenido: bytes, origen: str = ORIGEN_LICITACIONES
) -> tuple[list[Licitacion], dict[str, object]]:
    """Parsea un fichero Atom/CODICE y devuelve las licitaciones + metadatos."""
    try:
        raiz = ET.fromstring(contenido)
    except ET.ParseError as exc:
        raise ErrorParseo(f"El feed no es XML válido: {exc}") from exc

    if not raiz.tag.endswith("feed"):
        raise ErrorParseo(f"La raíz del documento no es <feed>: {raiz.tag}")

    # feedparser valida la sintaxis Atom (RFC 4287) y aporta metadatos del canal.
    meta: dict[str, object] = {"url_siguiente": ""}
    try:
        canal = feedparser.parse(contenido)
        if getattr(canal, "bozo", False):
            logger.debug("feedparser avisa: %s", canal.get("bozo_exception"))
        meta["titulo_feed"] = canal.feed.get("title", "") if canal.feed else ""
        meta["actualizado_feed"] = canal.feed.get("updated", "") if canal.feed else ""
        meta["entradas_feedparser"] = len(canal.entries)
    except Exception as exc:  # noqa: BLE001 - respaldo ante feed extraño
        logger.debug("feedparser no pudo analizar el feed: %s", exc)

    # Enlace de paginación rel="next" (la PLACSP reparte 500 entradas por fichero).
    for enlace in raiz.findall("atom:link", NS):
        if enlace.get("rel") == "next" and enlace.get("href"):
            meta["url_siguiente"] = enlace.get("href", "")
            break

    licitaciones: list[Licitacion] = []
    for entrada in raiz.findall("atom:entry", NS):
        try:
            licitacion = parsear_entrada(entrada, origen)
        except Exception as exc:  # noqa: BLE001 - entry mal formado se ignora
            logger.debug("Entry ignorado por error de parseo: %s", exc)
            continue
        if licitacion is not None:
            licitaciones.append(licitacion)

    return licitaciones, meta


def recopilar_licitaciones(
    sesion: requests.Session,
    urls: Sequence[str],
    max_paginas: int,
    timeout: tuple[int, int] = TIMEOUT_CONEXION,
    origen: str = ORIGEN_LICITACIONES,
    etiqueta: str = ORIGEN_LICITACIONES,
) -> tuple[list[Licitacion], str, int]:
    """Descarga y parsea el feed. Devuelve (licitaciones, URL usada, páginas)."""
    contenido, url_usada = obtener_feed_inicial(sesion, urls, etiqueta)
    todas: list[Licitacion] = []
    paginas = 0
    url_actual: str | None = url_usada

    while url_actual and paginas < max_paginas:
        if paginas:
            try:
                contenido = descargar_pagina(sesion, url_actual, timeout)
            except ErrorDescarga as exc:
                logger.warning(
                    "No se pudo leer la página %s/%s de %s; se conservan los datos "
                    "ya leídos. %s",
                    paginas + 1,
                    max_paginas,
                    etiqueta,
                    exc,
                )
                break

        licitaciones, meta = parsear_feed(contenido, origen)
        paginas += 1
        todas.extend(licitaciones)
        logger.info(
            "%s · página %s: %s entradas leídas (total %s)",
            etiqueta,
            paginas,
            len(licitaciones),
            len(todas),
        )

        url_actual = str(meta.get("url_siguiente") or "")
        if not url_actual:
            break
        if paginas >= max_paginas:
            logger.info(
                "Límite de páginas alcanzado (%s); usa --paginas para ampliar.",
                max_paginas,
            )

    if not todas:
        raise ErrorParseo(f"El feed de {etiqueta} no contiene ninguna licitación.")
    return todas, url_usada, paginas


# ==========================================================================
# 7b. TED — Tenders Electronic Daily (avisos de la UE, Search API anónima)
# ==========================================================================


def _ted_texto(valor: object, idiomas: Sequence[str] = ("spa", "eng")) -> str:
    """Extrae texto de un campo multilingüe de TED ({'spa': [...]} o str)."""
    if isinstance(valor, str):
        return valor.strip()
    if isinstance(valor, (int, float)):
        return str(valor)
    if isinstance(valor, list):
        for elemento in valor:
            texto = _ted_texto(elemento, idiomas)
            if texto:
                return texto
        return ""
    if isinstance(valor, dict):
        for idioma in idiomas:
            if valor.get(idioma):
                texto = _ted_texto(valor[idioma], idiomas)
                if texto:
                    return texto
        for elemento in valor.values():
            texto = _ted_texto(elemento, idiomas)
            if texto:
                return texto
    return ""


def _ted_fecha(valor: object) -> str:
    """De '2026-10-14+02:00' (o lista por lote) a '2026-10-14' (la más temprana)."""
    candidatas = valor if isinstance(valor, list) else [valor]
    fechas = []
    for candidata in candidatas:
        if candidata is None:
            continue
        texto = str(candidata).strip()[:10]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", texto):
            fechas.append(texto)
    return min(fechas) if fechas else ""


def _ted_importe(valor: object) -> float | None:
    """Importe total del aviso de TED (número, dict de moneda o texto)."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return round(float(valor), 2)
    if isinstance(valor, dict):
        for elemento in valor.values():
            if isinstance(elemento, (int, float)) and not isinstance(elemento, bool):
                return round(float(elemento), 2)
        return parsear_importe(str(next(iter(valor.values()), "")))
    return parsear_importe(str(valor or ""))


def _ted_es_institucion_ue(aviso: dict) -> bool:
    """True si el comprador es una institución de la UE y no una entidad española.

    El filtro de país de TED (`buyer-country = ESP`) también devuelve avisos de
    instituciones europeas con presencia en España; se descartan aquí.
    """
    tipos = aviso.get("buyer-legal-type") or []
    if isinstance(tipos, str):
        tipos = [tipos]
    if any(str(tipo).startswith("eu-") for tipo in tipos):
        return True
    nombre = normalizar(_ted_texto(aviso.get("buyer-name")))
    return nombre.startswith(
        (
            "european",
            "comision europea",
            "union europea",
            "parlamento europeo",
            "consejo de la union europea",
            "banco central europeo",
        )
    )


def convertir_aviso_ted(aviso: dict) -> Licitacion | None:
    """Convierte un aviso de la Search API de TED en una Licitacion."""
    tipo = str(aviso.get("notice-type") or "")
    # Solo convocatorias abiertas (cn-*). Se ignoran los avisos previos (pin-*)
    # y, sobre todo, los de adjudicación (can-*), que ya están resueltos.
    if not tipo.startswith("cn"):
        return None
    # Solo compradores españoles (ver doc de _ted_es_institucion_ue).
    if _ted_es_institucion_ue(aviso):
        return None

    publicacion = str(aviso.get("publication-number") or "").strip()
    titulo = _ted_texto(aviso.get("notice-title"))
    if not publicacion and not titulo:
        return None

    enlace = ""
    enlaces = aviso.get("links") or {}
    if isinstance(enlaces, dict):
        html = enlaces.get("html") or {}
        if isinstance(html, dict):
            enlace = str(html.get("SPA") or html.get("ENG") or "")
    if not enlace:
        enlace = f"https://ted.europa.eu/en/notice/-/detail/{publicacion}"

    cpv = [str(codigo) for codigo in (aviso.get("classification-cpv") or []) if codigo]

    return Licitacion(
        id_expediente=publicacion or titulo,
        origen=ORIGEN_TED,
        titulo=titulo or publicacion,
        descripcion=_ted_texto(aviso.get("description-glo"))[:1000],
        organo_contratacion=_ted_texto(aviso.get("buyer-name")),
        importe_estimado_eur=_ted_importe(aviso.get("total-value")),
        presupuesto_base_eur=None,
        fecha_limite_oferta=_ted_fecha(aviso.get("deadline-receipt-tender-date-lot")),
        fecha_actualizacion=str(aviso.get("publication-date") or "")[:10],
        estado="PUB",
        cpv=cpv,
        enlace=enlace,
    )


def _ted_consultar(sesion: requests.Session, cuerpo: dict) -> dict:
    """POST a la Search API de TED con reintentos. Lanza ErrorDescarga si falla."""
    ultimo_error: Exception | None = None
    for intento in range(1, REINTENTOS + 1):
        try:
            respuesta = sesion.post(
                URL_TED_BUSQUEDA, json=cuerpo, timeout=TIMEOUT_CONEXION
            )
            respuesta.raise_for_status()
            return respuesta.json()
        except (RequestException, OSError, ValueError) as exc:
            ultimo_error = exc
            espera = ESPERA_REINTENTO**intento
            logger.warning(
                "Error en la API de TED (intento %s/%s): %s — reintentando en %ss",
                intento,
                REINTENTOS,
                exc,
                espera,
            )
            time.sleep(espera)
    raise ErrorDescarga(f"No se pudo consultar la API de TED: {ultimo_error}")


def recopilar_ted(
    sesion: requests.Session,
    dias: int = TED_DIAS_DEFECTO,
    max_paginas: int = TED_PAGINAS_MAX,
) -> tuple[list[Licitacion], str, int]:
    """Descarga de TED los avisos de España con CPV 720/722 de los últimos días."""
    desde = (
        datetime.now().astimezone().date() - timedelta(days=max(0, dias))
    ).strftime("%Y%m%d")
    consulta = (
        "buyer-country = ESP AND classification-cpv IN (720* 722*) "
        f"AND publication-date >= {desde}"
    )
    cuerpo: dict = {
        "query": consulta,
        "fields": list(TED_CAMPOS),
        "limit": TED_LIMITE_PAGINA,
        "page": 1,
        "scope": "ACTIVE",
        "checkQuerySyntax": False,
        "paginationMode": "PAGE_NUMBER",
    }

    avisos: list[dict] = []
    total = 0
    paginas = 0
    for pagina in range(1, max(1, max_paginas) + 1):
        cuerpo["page"] = pagina
        datos = _ted_consultar(sesion, cuerpo)
        lote = [aviso for aviso in (datos.get("notices") or []) if isinstance(aviso, dict)]
        paginas += 1
        avisos.extend(lote)
        total = int(datos.get("totalNoticeCount") or 0)
        if datos.get("timedOut"):
            logger.warning("La API de TED devolvió resultados incompletos (timeout).")
        if len(lote) < TED_LIMITE_PAGINA or len(avisos) >= total:
            break

    licitaciones: list[Licitacion] = []
    for aviso in avisos:
        try:
            licitacion = convertir_aviso_ted(aviso)
        except Exception as exc:  # noqa: BLE001 - aviso mal formado se ignora
            logger.debug("Aviso de TED ignorado por error de conversión: %s", exc)
            continue
        if licitacion is not None:
            licitaciones.append(licitacion)

    logger.info(
        "%s · %s página(s): %s convocatorias abiertas de %s avisos (últimos %s días)",
        ORIGEN_TED,
        paginas,
        len(licitaciones),
        total,
        dias,
    )
    return licitaciones, URL_TED_BUSQUEDA, paginas


# ==========================================================================
# 8. FILTRADO DE LICITACIONES
# ==========================================================================


class FiltroLicitaciones:
    """Aplica los criterios de estado, CPV, palabras clave y exclusiones."""

    def __init__(
        self,
        estados_activos: Sequence[str],
        estados_menores: Sequence[str] = ESTADOS_MENORES_DEFECTO,
        logica: str = "cpv-y-palabras",
        excluir_caducadas: bool = True,
        hoy: date | None = None,
        perfil: str = "general",
        importe_max: float | None = None,
    ) -> None:
        self.estados_activos = {
            estado.strip().upper() for estado in estados_activos if estado.strip()
        }
        self.estados_menores = {
            estado.strip().upper() for estado in estados_menores if estado.strip()
        }
        self.logica = logica
        self.excluir_caducadas = excluir_caducadas
        self.perfil = perfil
        self.importe_max = importe_max
        self.hoy = hoy or datetime.now().astimezone().date()

        self._patrones_exclusion = [compilar_frase(frase) for frase in EXCLUSIONES]
        self._patrones_keyword = [
            (frase, compilar_frase(frase)) for frase in PALABRAS_CLAVE
        ]
        # Lista estricta para contratos menores (sin términos genéricos).
        self._patrones_keyword_estrechos = [
            (frase, compilar_frase(frase)) for frase in PALABRAS_CLAVE_ESTRECHAS
        ]

    def _esta_caducada(self, licitacion: Licitacion) -> bool:
        """True si la fecha límite de ofertas ya ha pasado."""
        if not licitacion.fecha_limite_oferta:
            return False
        try:
            limite = date.fromisoformat(licitacion.fecha_limite_oferta[:10])
        except ValueError:
            return False
        return limite < self.hoy

    def evaluar(
        self, licitacion: Licitacion
    ) -> tuple[bool, str, bool, list[str]]:
        """
        Evalúa una licitación.

        Devuelve (¿pasa?, motivo, ¿coincide CPV?, palabras clave detectadas).
        """
        es_menor = licitacion.es_menor
        origen = licitacion.origen

        # 1) Estado: licitaciones activas/en plazo; los contratos menores se
        #    publican ya resueltos, por eso usan su propia lista de estados.
        estados_ok = self.estados_menores if es_menor else self.estados_activos
        if licitacion.estado not in estados_ok:
            nombre = ESTADOS_CODICE.get(
                licitacion.estado, licitacion.estado or "sin estado"
            )
            licitacion.criterios = [
                f"estado {licitacion.estado or '?'} ({nombre})"
            ]
            return False, "estado", False, []

        # 2) Caducidad de la fecha límite de presentación de ofertas.
        #    Los menores no se comprueban: se publican ya adjudicados.
        if self.excluir_caducadas and not es_menor and self._esta_caducada(licitacion):
            return False, "caducada", False, []

        # 2b) Umbral de presupuesto (obligatorio con el perfil autónomo).
        if self.perfil == "autonomo" and licitacion.origen == ORIGEN_TED:
            # TED solo publica avisos por encima de los umbrales de la UE,
            # es decir, contratos grandes por definición (aunque no lleven importe).
            return False, "importe", False, []
        importe = licitacion.importe_referencia
        if self.importe_max and importe is not None and importe > self.importe_max:
            return False, "importe", False, []

        # 2c) Perfil autónomo: barreras de solvencia detectadas en el pliego.
        if self.perfil == "autonomo":
            barreras = [
                requisito
                for requisito in licitacion.requisitos
                if requisito in REQUISITOS_BARRERA
            ]
            if barreras:
                return False, "requisito", False, []

        # 3) Blacklist de ruido (sobre título + descripción).
        texto = licitacion.texto_busqueda
        for patron in self._patrones_exclusion:
            if patron.search(texto):
                return False, "excluida", False, []

        # 4) Códigos CPV clave (720* / 722*).
        cpv_ok = bool(licitacion.cpv_claves)

        # 5) Palabras clave (menores y consultas usan la lista estricta).
        patrones = (
            self._patrones_keyword_estrechos
            if origen in ORIGENES_LISTA_ESTRECHA
            else self._patrones_keyword
        )
        keywords = [frase for frase, patron in patrones if patron.search(texto)]

        # 6) Lógica de combinación entre CPV y palabras clave.
        if origen in ORIGENES_LOGICA_OR:
            # Menores/consultas casi nunca llevan CPV y en TED el CPV ya viene
            # filtrado por la consulta a la API: basta con uno de los dos.
            coincide = cpv_ok or bool(keywords)
        elif self.logica == "cpv-y-palabras":
            coincide = cpv_ok and bool(keywords)
        elif self.logica == "solo-cpv":
            coincide = cpv_ok
        elif self.logica == "solo-palabras":
            coincide = bool(keywords)
        else:  # "cpv-o-palabras"
            coincide = cpv_ok or bool(keywords)

        if not coincide:
            return False, "sin coincidencia", cpv_ok, keywords

        # Motivo de la coincidencia, para mostrarlo en la tabla.
        etiqueta = ETIQUETAS_ORIGEN.get(origen)
        if etiqueta:
            licitacion.criterios.append(etiqueta)
        if cpv_ok:
            licitacion.criterios.append(
                "CPV " + "/".join(licitacion.cpv_claves[:3])
            )
        if keywords:
            licitacion.criterios.append(
                "palabra clave: " + ", ".join(keywords[:3])
            )
        return True, "coincidencia", cpv_ok, keywords


def aplicar_filtros(
    licitaciones: Sequence[Licitacion], filtro: FiltroLicitaciones
) -> tuple[list[Licitacion], Estadisticas]:
    """Filtra, elimina duplicados por expediente y devuelve las coincidencias."""
    stats = Estadisticas()
    seleccionadas: list[Licitacion] = []
    vistas: dict[str, Licitacion] = {}

    for licitacion in licitaciones:
        stats.leidas += 1
        pasa, motivo, cpv_ok, keywords = filtro.evaluar(licitacion)

        if not pasa:
            if motivo == "estado":
                stats.descartadas_estado += 1
            elif motivo == "caducada":
                stats.descartadas_caducidad += 1
            elif motivo == "excluida":
                stats.descartadas_exclusion += 1
            elif motivo == "importe":
                stats.descartadas_importe += 1
            elif motivo == "requisito":
                stats.descartadas_requisitos += 1
            else:
                stats.descartadas_sin_coincidencia += 1
            continue

        stats.coincidencias += 1
        if cpv_ok and keywords:
            stats.coincidencias_estrictas += 1

        clave = licitacion.clave_duplicado
        if clave in vistas:
            stats.duplicadas += 1
            continue
        vistas[clave] = licitacion
        seleccionadas.append(licitacion)

    stats.guardadas = len(seleccionadas)
    return seleccionadas, stats


# ==========================================================================
# 9. SALIDA: FICHEROS JSON/CSV + TABLA RICH
# ==========================================================================


CAMPOS_SALIDA: tuple[str, ...] = (
    "id_expediente",
    "origen",
    "titulo",
    "descripcion",
    "organo_contratacion",
    "importe_estimado_eur",
    "presupuesto_base_eur",
    "fecha_limite_oferta",
    "fecha_actualizacion",
    "estado",
    "cpv",
    "requisitos",
    "criterios",
    "enlace",
)


def guardar_json(ruta: Path, licitaciones: Sequence[Licitacion]) -> None:
    """Guarda los resultados como JSON (UTF-8, sin escapar acentos)."""
    datos = [asdict(lic) for lic in licitaciones]
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def guardar_csv(ruta: Path, licitaciones: Sequence[Licitacion]) -> None:
    """Guarda los resultados como CSV (UTF-8 con BOM para Excel en español)."""
    with ruta.open("w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.DictWriter(
            archivo, fieldnames=list(CAMPOS_SALIDA), delimiter=";"
        )
        escritor.writeheader()
        for lic in licitaciones:
            fila = asdict(lic)
            fila["cpv"] = " ".join(lic.cpv)
            fila["criterios"] = " | ".join(lic.criterios)
            escritor.writerow(fila)


def _geometria_tabla(ancho: int) -> tuple[int, int, bool] | None:
    """Anchos de columna que caben en la consola; None si conviene usar fichas."""
    if ancho >= 140:
        return 40, 25, True  # (título, órgano, mostrar criterio)
    if ancho >= 120:
        return 40, 26, False
    return None


def _mostrar_tabla(
    seleccionadas: Sequence[Licitacion],
    ancho_titulo: int,
    ancho_organo: int,
    con_criterio: bool,
) -> None:
    """Presenta los resultados en una tabla (consolas anchas)."""
    tabla = Table(
        title=f"[bold cyan]Licitaciones de software activas ({len(seleccionadas)})[/]",
        header_style="bold white on blue",
        border_style="blue",
        expand=False,
    )
    tabla.add_column("#", justify="right", style="dim", no_wrap=True, width=3)
    tabla.add_column(
        "Título del contrato", max_width=ancho_titulo, no_wrap=True, overflow="ellipsis"
    )
    tabla.add_column(
        "Órgano de contratación", max_width=ancho_organo, no_wrap=True, overflow="ellipsis"
    )
    tabla.add_column("Importe", justify="right", no_wrap=True, overflow="ellipsis")
    tabla.add_column("Fecha límite", justify="center", no_wrap=True, overflow="ellipsis")
    if con_criterio:
        tabla.add_column(
            "Criterio de match", max_width=20, no_wrap=True, overflow="ellipsis"
        )

    for indice, lic in enumerate(seleccionadas, start=1):
        importe = lic.importe_referencia
        estilo = "green" if importe and importe >= 50_000 else "white"
        fila = [
            str(indice),
            escape(acortar(lic.titulo, ancho_titulo)),
            escape(acortar(lic.organo_contratacion, ancho_organo)),
            f"[{estilo}]{formatear_euros(importe)}[/]",
            escape(acortar(lic.fecha_limite_oferta, 16)),
        ]
        if con_criterio:
            fila.append(escape(acortar(", ".join(lic.criterios), 20)))
        tabla.add_row(*fila)

    console.print()
    console.print(tabla)

    # Enlaces directos a la ficha de la licitación en la PLACSP.
    console.print("[bold]Enlaces directos a la PLACSP:[/]")
    for indice, lic in enumerate(seleccionadas, start=1):
        linea = Text(f"  {indice:>2}. ", style="dim")
        linea.append(lic.enlace, style=f"link={lic.enlace}")
        console.print(linea, overflow="fold")


def _mostrar_listado(seleccionadas: Sequence[Licitacion]) -> None:
    """Presenta los resultados como fichas (consolas estrechas)."""
    console.print()
    console.print(
        f"[bold cyan]Licitaciones de software activas ({len(seleccionadas)})[/]"
    )
    console.print()
    for indice, lic in enumerate(seleccionadas, start=1):
        importe = lic.importe_referencia
        estilo = "green" if importe and importe >= 50_000 else "white"
        console.print(f"[bold]{indice}.[/] [white]{escape(lic.titulo)}[/]")
        console.print(f"   [dim]Órgano:[/] {escape(lic.organo_contratacion) or '—'}")
        console.print(
            f"   [dim]Importe:[/] [{estilo}]{formatear_euros(importe)}[/]"
            f"   [dim]·   Fecha límite:[/] {escape(lic.fecha_limite_oferta) or '—'}"
        )
        detalle: list[str] = []
        claves = lic.cpv_claves
        if claves:
            detalle.append("CPV: " + ", ".join(claves))
        elif lic.cpv:
            detalle.append("CPV: " + ", ".join(lic.cpv[:3]))
        if lic.criterios:
            detalle.append("Criterio: " + ", ".join(lic.criterios))
        if detalle:
            console.print("   [dim]" + escape(" · ".join(detalle)) + "[/]")
        if lic.enlace:
            linea = Text("   ")
            linea.append(lic.enlace, style=f"link={lic.enlace}")
            console.print(linea, overflow="fold")
        console.print()


def mostrar_resumen(
    seleccionadas: Sequence[Licitacion],
    stats: Estadisticas,
    fuentes: Sequence[str],
    rutas: dict[str, Path],
    perfil: str = "general",
    importe_max: float | None = None,
) -> None:
    """Muestra en consola (rich) los resultados y el resumen de la ejecución."""
    if not seleccionadas:
        console.print(
            "[yellow]No se han encontrado licitaciones que cumplan los criterios.[/]"
        )
    else:
        geometria = _geometria_tabla(console.width)
        if geometria is None:
            _mostrar_listado(seleccionadas)
        else:
            _mostrar_tabla(seleccionadas, *geometria)

    descartes = ""
    if stats.descartadas_importe:
        descartes += f", por importe [red]{stats.descartadas_importe}[/]"
    if stats.descartadas_requisitos:
        descartes += (
            f", por requisitos de solvencia [red]{stats.descartadas_requisitos}[/]"
        )
    console.print(
        f"[bold]Resumen:[/] páginas [cyan]{stats.paginas}[/] · "
        f"leídas [cyan]{stats.leidas}[/] · "
        f"coincidencias [green]{stats.coincidencias}[/] "
        f"(CPV+palabra clave: [green]{stats.coincidencias_estrictas}[/]) · "
        f"descartadas por estado [red]{stats.descartadas_estado}[/], "
        f"caducadas [red]{stats.descartadas_caducidad}[/], "
        f"excluidas [red]{stats.descartadas_exclusion}[/], "
        f"sin coincidencia [red]{stats.descartadas_sin_coincidencia}[/], "
        f"duplicadas [yellow]{stats.duplicadas}[/]{descartes}"
    )
    if perfil == "autonomo":
        console.print(
            f"[bold magenta]Perfil autónomo activo:[/] presupuesto hasta "
            f"[bold]{formatear_euros(importe_max)}[/] · sin exigencias de "
            f"facturación mínima, plantilla ni certificaciones obligatorias"
        )
    console.print(f"[dim]Fuentes consultadas: {len(fuentes)}[/]")
    for fuente in fuentes:
        console.print(f"[dim]  · {fuente}[/]")
    for nombre, ruta in rutas.items():
        console.print(f"[dim]{nombre}: {ruta}[/]")


# ==========================================================================
# 9b. INFORME VISUAL (HTML) — se abre con doble clic en el navegador
# ==========================================================================

# Colores de cada origen en el informe (clase CSS de la insignia).
CLASES_ORIGEN: dict[str, str] = {
    ORIGEN_LICITACIONES: "b-licitaciones",
    ORIGEN_AGREGADAS: "b-agregadas",
    ORIGEN_MENORES: "b-menores",
    ORIGEN_CONSULTAS: "b-consultas",
    ORIGEN_TED: "b-ted",
}

PLANTILLA_INFORME = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Licitaciones de software · __GENERADO__</title>
<style>
:root{
  --bg:#f4f6fb; --card:#fff; --texto:#182033; --suave:#5b657b; --borde:#e2e7f0;
  --acento:#3b5bdb; --acento-suave:#e7ecff; --ok:#2f9e44; --aviso:#f08c00; --mal:#e03131;
}
@media (prefers-color-scheme: dark){
  :root{
    --bg:#0f1424; --card:#171e33; --texto:#e9edf7; --suave:#9aa5bd; --borde:#2a3350;
    --acento:#8ea2ff; --acento-suave:#232c4d; --ok:#51cf66; --aviso:#fcc419; --mal:#ff6b6b;
    .b-licitaciones{background:#232c4d;color:#9db1ff}
    .b-agregadas{background:#0f3b34;color:#63e6be}
    .b-menores{background:#3d3316;color:#ffe066}
    .b-consultas{background:#39214a;color:#e599f7}
    .b-ted{background:#153620;color:#8ce99a}
  }
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--texto);
     font:15px/1.5 "Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif}
.wrap{max-width:1060px;margin:0 auto;padding:24px 16px 60px}
header h1{margin:0 0 4px;font-size:26px;letter-spacing:-.01em}
header p{margin:0;color:var(--suave)}
.stats{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0 0}
.stat{background:var(--card);border:1px solid var(--borde);border-radius:10px;
      padding:8px 13px;font-size:13px;color:var(--suave)}
.stat b{font-size:18px;color:var(--texto);margin-right:5px}
.toolbar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:18px 0 6px;
         background:var(--card);border:1px solid var(--borde);border-radius:12px;padding:12px}
.toolbar input[type=search]{flex:1 1 200px;padding:9px 12px;border:1px solid var(--borde);
      border-radius:8px;background:var(--bg);color:var(--texto);font-size:14px}
.toolbar select{padding:9px 10px;border:1px solid var(--borde);border-radius:8px;
      background:var(--bg);color:var(--texto);font-size:14px}
.pill{border:1px solid var(--borde);background:var(--bg);color:var(--texto);
      border-radius:999px;padding:6px 12px;font-size:13px;cursor:pointer}
.pill.on{background:var(--acento);border-color:var(--acento);color:#fff}
.chk{display:flex;align-items:center;gap:6px;font-size:13px;color:var(--suave);cursor:pointer}
.conteo{color:var(--suave);font-size:13px;margin:10px 2px 4px}
.card{background:var(--card);border:1px solid var(--borde);border-radius:14px;
      padding:16px 18px;margin:12px 0;box-shadow:0 1px 2px rgba(16,24,40,.05)}
.card h2{margin:8px 0 4px;font-size:17px;line-height:1.35}
.card h2 a{color:inherit;text-decoration:none}
.card h2 a:hover{color:var(--acento);text-decoration:underline}
.badge{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.03em;
       text-transform:uppercase;padding:3px 8px;border-radius:6px;margin-right:6px}
.b-licitaciones{background:#e7ecff;color:#3b5bdb}
.b-agregadas{background:#d3f9d8;color:#0b7285}
.b-menores{background:#fff3bf;color:#997404}
.b-consultas{background:#f3d9ff;color:#7048e8}
.b-ted{background:#d3f9d8;color:#2b8a3e}
.estado{font-size:11px;color:var(--suave);border:1px dashed var(--borde);
        border-radius:6px;padding:2px 7px}
.organo{margin:2px 0 10px;color:var(--suave);font-size:14px}
.meta{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:10px}
.importe{font-weight:700;font-size:16px}
.fecha{font-size:13px;padding:3px 10px;border-radius:999px;
       background:var(--acento-suave);color:var(--acento)}
.fecha.proximo{background:#fff3bf;color:#997404}
.fecha.vencida{background:#ffe3e3;color:var(--mal)}
@media (prefers-color-scheme: dark){
  .fecha.proximo{background:#4a3612;color:#ffe066}
  .fecha.vencida{background:#4a1a1f;color:#ffa8a8}
}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}
.chip{font-size:12px;background:var(--bg);border:1px solid var(--borde);
      border-radius:6px;padding:2px 8px;color:var(--suave)}
.chip.req{border-color:#ffc9c9;color:#c92a2a;background:#fff5f5;font-weight:600}
@media (prefers-color-scheme: dark){
  .chip.req{background:#43171b;color:#ffa8a8;border-color:#7a242b}
}
.perfil{display:none;margin:10px 0 0;background:#e599f7;color:#3b0764;
        border-radius:8px;padding:5px 11px;font-size:13px;font-weight:600}
.perfil.on{display:inline-block}
@media (prefers-color-scheme: dark){ .perfil{background:#4a1d63;color:#e9c6ff} }
.btn{display:inline-block;background:var(--acento);color:#fff;text-decoration:none;
     padding:8px 15px;border-radius:8px;font-size:13px;font-weight:600}
.btn:hover{filter:brightness(1.08)}
.vacio{text-align:center;color:var(--suave);padding:56px 16px;background:var(--card);
       border:1px dashed var(--borde);border-radius:14px}
footer{color:var(--suave);font-size:12px;margin-top:26px;border-top:1px solid var(--borde);
       padding-top:14px}
footer a{color:var(--acento)}
@media (max-width:560px){ .card h2{font-size:16px} .toolbar{flex-direction:column;align-items:stretch} }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>🎯 Licitaciones de software</h1>
    <p>Informe generado el <strong>__GENERADO__</strong> · PLACSP, contratos menores,
       consultas preliminares y TED</p>
    <p id="perfil-aviso" class="perfil"></p>
    <div class="stats" id="stats"></div>
  </header>

  <div class="toolbar">
    <input type="search" id="q" placeholder="Buscar por título, órgano o CPV… (ej.: desarrollo, Ayuntamiento)">
    <select id="orden" title="Campo por el que ordenar">
      <option value="recomendado">Ordenar por: recomendado</option>
      <option value="fecha">Ordenar por: fecha límite</option>
      <option value="importe">Ordenar por: importe</option>
      <option value="reciente">Ordenar por: más recientes</option>
      <option value="titulo">Ordenar por: título</option>
    </select>
    <select id="direccion" title="Dirección del orden (ascendente o descendente)">
      <option value="asc">↑ Ascendente</option>
      <option value="desc">↓ Descendente</option>
    </select>
    <label class="chk"><input type="checkbox" id="estrictas"> Solo CPV + palabra clave</label>
    <div id="pills" style="display:flex;flex-wrap:wrap;gap:8px"></div>
  </div>

  <div class="conteo" id="conteo"></div>
  <div id="listado"></div>

  <footer>
    <p id="resumen" style="margin:0 0 6px"></p>
    <ul id="fuentes" style="margin:0;padding-left:18px;word-break:break-all"></ul>
    <p style="margin:8px 0 0">
      Datos: feeds Atom oficiales de la <strong>Plataforma de Contratación del Sector
      Público</strong> (sindicacion_643 / _1044 / _1143 / _1403) y Search API de
      <strong>TED</strong> (Unión Europea). Generado por <code>bot_licitaciones.py</code>.
      Comprueba siempre los plazos en la ficha oficial antes de presentar nada.
    </p>
  </footer>
</div>

<script id="datos" type="application/json">__DATOS__</script>
<script id="meta" type="application/json">__META__</script>
<script>
"use strict";
var DATOS = [];
try { DATOS = JSON.parse(document.getElementById("datos").textContent); }
catch (e) { document.getElementById("listado").innerHTML =
            '<div class="vacio">No se pudo leer el fichero de datos.</div>'; }

var CLASE = __CLASES__;
var HOY = new Date(); HOY.setHours(0,0,0,0);
var activos = {};   // orígenes activos (vacío = todos)

function esc(s){
  return String(s == null ? "" : s).replace(/[&<>"']/g, function(c){
    return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];
  });
}
function norm(s){
  return String(s || "").toLowerCase().normalize("NFD").replace(/[\\u0300-\\u036f]/g, "");
}
function euros(v){
  if (v === null || v === undefined || v === "") return "";
  return v.toLocaleString("es-ES", {minimumFractionDigits:2, maximumFractionDigits:2}) + " €";
}
function diasRestantes(fecha){
  if (!fecha) return null;
  var p = fecha.split("-");
  var d = new Date(+p[0], +p[1]-1, +p[2]);
  return Math.round((d - HOY) / 86400000);
}
function htmlFecha(fecha){
  if (!fecha) return '<span class="fecha">Sin fecha límite</span>';
  var dias = diasRestantes(fecha);
  var cls = "fecha", txt = fecha;
  if (dias < 0){ cls += " vencida"; txt += " · caducada"; }
  else if (dias === 0){ cls += " vencida"; txt += " · ¡hoy!"; }
  else if (dias <= 10){ cls += " proximo"; txt += " · en " + dias + " día" + (dias===1?"":"s"); }
  else { txt += " · en " + diasTxt(dias); }
  return '<span class="' + cls + '">⏰ ' + esc(txt) + "</span>";
}
function diasTxt(d){ return d + " días"; }

// Sentido por defecto de cada campo de orden:
//   asc  = orden natural creciente (fecha antigua, importe bajo, A-Z)
//   desc = orden natural decreciente (importes altos, recientes, recomendado)
var DEFECTO = {recomendado:"asc", fecha:"asc", importe:"desc", reciente:"desc", titulo:"asc"};

function cmp(a, b, modo, descendente){
  var r = 0;
  if (modo === "fecha") {
    var fa = String(a.fl || ""), fb = String(b.fl || "");
    // Los «sin fecha límite» van al final en ambos sentidos.
    if (!fa && !fb) return 0;
    if (!fa) return 1;
    if (!fb) return -1;
    r = fa.localeCompare(fb);
  } else if (modo === "importe") {
    r = (a.imp || 0) - (b.imp || 0);
  } else if (modo === "reciente") {
    r = String(a.fa || "").localeCompare(String(b.fa || ""));
  } else if (modo === "titulo") {
    r = norm(a.t).localeCompare(norm(b.t), "es");
  } else {
    // recomendado: CPV + palabra clave primero, luego plazo más próximo y mayor importe
    r = ((b.est ? 1 : 0) - (a.est ? 1 : 0))
      || String(a.fl || "9999-99-99").localeCompare(String(b.fl || "9999-99-99"))
      || ((b.imp || 0) - (a.imp || 0));
  }
  return descendente ? -r : r;
}

function ordenar(lista, modo, descendente){
  var c = lista.slice();
  c.sort(function(x, y){ return cmp(x, y, modo, descendente); });
  return c;
}

// Preferencias del usuario: el orden elegido se recuerda cada día.
function guardarPrefs(){
  try {
    localStorage.setItem("licitaciones.orden", document.getElementById("orden").value);
    localStorage.setItem("licitaciones.direccion", document.getElementById("direccion").value);
  } catch (e) { /* almacenamiento no disponible (modo privado, file://…) */ }
}
function cargarPrefs(){
  try {
    var o = localStorage.getItem("licitaciones.orden");
    var d = localStorage.getItem("licitaciones.direccion");
    if (o) document.getElementById("orden").value = o;
    if (d) { document.getElementById("direccion").value = d; return; }
  } catch (e) { /* sin preferencias guardadas */ }
  document.getElementById("direccion").value =
      DEFECTO[document.getElementById("orden").value] || "asc";
}

function tarjeta(d){
  var clase = CLASE[d.or] || "b-licitaciones";
  var cpv = d.cpv ? '<span class="chip">CPV ' + esc(d.cpv) + "</span>" : "";
  var criterios = (d.cr || []).map(function(c){
    return '<span class="chip">' + esc(c) + "</span>";
  }).join("");
  var requisitos = (d.rq || []).map(function(r){
    return '<span class="chip req">⚠ ' + esc(r) + "</span>";
  }).join("");
  var importe = (d.imp === null || d.imp === undefined || d.imp === "")
      ? "" : '<span class="importe">' + euros(d.imp) + "</span>";
  var enlace = d.u ? '<a class="btn" href="' + esc(d.u) + '" target="_blank" rel="noopener">Abrir ficha ↗</a>' : "";
  return '<article class="card" data-origen="' + esc(d.or) + '" data-estricta="' + (d.est ? "1" : "0") + '">' +
    '<div><span class="badge ' + clase + '">' + esc(d.or) + "</span>" +
    '<span class="estado">' + esc(d.es || "—") + "</span></div>" +
    "<h2>" + (d.u ? '<a href="' + esc(d.u) + '" target="_blank" rel="noopener">' + esc(d.t) + "</a>" : esc(d.t)) + "</h2>" +
    '<div class="organo">' + esc(d.o || "Órgano no indicado") + "</div>" +
    '<div class="meta">' + importe + htmlFecha(d.fl) + (d.fa ? '<span class="chip">Act. ' + esc(d.fa) + "</span>" : "") + "</div>" +
    '<div class="chips">' + cpv + criterios + requisitos + "</div>" +
    enlace + "</article>";
}

function render(){
  var q = norm(document.getElementById("q").value.trim());
  var orden = document.getElementById("orden").value;
  var descendente = document.getElementById("direccion").value === "desc";
  var soloEstrictas = document.getElementById("estrictas").checked;

  var lista = DATOS.filter(function(d){
    if (soloEstrictas && !d.est) return false;
    if (!activos[d.or]) return false;
    if (!q) return true;
    return norm(d.t + " " + d.o + " " + d.cpv + " " + (d.cr || []).join(" ")).indexOf(q) >= 0;
  });

  lista = ordenar(lista, orden, descendente);
  document.getElementById("conteo").textContent =
    "Mostrando " + lista.length + " de " + DATOS.length + " resultados";
  document.getElementById("listado").innerHTML = lista.length
    ? lista.map(tarjeta).join("")
    : '<div class="vacio">Ningún resultado con estos filtros. Prueba a quitar alguno.</div>';
}

function pintarPills(){
  var origenes = [];
  DATOS.forEach(function(d){ if (origenes.indexOf(d.or) < 0) origenes.push(d.or); });
  document.getElementById("pills").innerHTML = origenes.map(function(o){
    var n = DATOS.filter(function(d){ return d.or === o; }).length;
    return '<button type="button" class="pill on" data-o="' + esc(o) + '">' +
           esc(o) + " (" + n + ")</button>";
  }).join("");
  Array.prototype.forEach.call(document.querySelectorAll(".pill"), function(b){
    b.addEventListener("click", function(){
      var o = b.getAttribute("data-o");
      if (activos[o]) { delete activos[o]; } else { activos[o] = true; }
      b.classList.toggle("on", !!activos[o]);
      render();
    });
  });
}

function pintarStats(){
  var total = DATOS.length;
  var estrictas = DATOS.filter(function(d){ return d.est; }).length;
  var conFecha = DATOS.filter(function(d){ var x = diasRestantes(d.fl); return x !== null && x >= 0; }).length;
  var proximas = DATOS.filter(function(d){ var x = diasRestantes(d.fl); return x !== null && x >= 0 && x <= 7; }).length;
  document.getElementById("stats").innerHTML =
    '<span class="stat"><b>' + total + "</b> resultados</span>" +
    '<span class="stat"><b>' + estrictas + "</b> CPV + palabra clave</span>" +
    '<span class="stat"><b>' + conFecha + "</b> con plazo abierto</span>" +
    '<span class="stat"><b>' + proximas + "</b> cierran en 7 días</span>";
}

document.getElementById("q").addEventListener("input", render);
document.getElementById("estrictas").addEventListener("change", render);
document.getElementById("orden").addEventListener("change", function(){
  // Al cambiar de campo se aplica su sentido por defecto (se puede invertir después).
  document.getElementById("direccion").value = DEFECTO[this.value] || "asc";
  guardarPrefs();
  render();
});
document.getElementById("direccion").addEventListener("change", function(){
  guardarPrefs();
  render();
});

// Pie: resumen de la ejecución, fuentes consultadas y perfil activo.
try {
  var META = JSON.parse(document.getElementById("meta").textContent);
  document.getElementById("resumen").textContent = META.resumen || "";
  if (META.perfil) {
    var aviso = document.getElementById("perfil-aviso");
    aviso.textContent = META.perfil;
    aviso.classList.add("on");
  }
  var ulFuentes = document.getElementById("fuentes");
  (META.fuentes || []).forEach(function(u){
    var li = document.createElement("li");
    li.textContent = u;
    ulFuentes.appendChild(li);
  });
} catch (e) { /* sin metadatos */ }

pintarStats();
pintarPills();
// Preferencias guardadas (orden y dirección) y todos los orígenes activos.
cargarPrefs();
DATOS.forEach(function(d){ activos[d.or] = true; });
render();
</script>
</body>
</html>
"""


def generar_informe_html(
    ruta: Path,
    licitaciones: Sequence[Licitacion],
    stats: Estadisticas,
    fuentes: Sequence[str],
    perfil: str = "general",
    importe_max: float | None = None,
) -> Path:
    """Escribe un informe visual autocontenido (se abre con doble clic)."""
    datos = []
    for lic in licitaciones:
        cpv_claves = lic.cpv_claves
        datos.append(
            {
                "t": lic.titulo,
                "o": lic.organo_contratacion,
                "or": lic.origen,
                "imp": lic.importe_referencia,
                "fl": lic.fecha_limite_oferta[:10],
                "fa": lic.fecha_actualizacion[:10],
                "es": lic.estado,
                "cpv": ", ".join(cpv_claves or lic.cpv[:3]),
                "cr": lic.criterios,
                "rq": lic.requisitos,
                "u": lic.enlace,
                # Coincidencia "estricta": CPV 720/722 + palabra clave a la vez.
                "est": bool(cpv_claves)
                and any(c.startswith("palabra clave") for c in lic.criterios),
            }
        )

    # El JSON se incrusta dentro de <script>: se neutraliza cualquier "</".
    payload = json.dumps(datos, ensure_ascii=False).replace("</", "<\\/")
    generado = datetime.now().astimezone().strftime("%d/%m/%Y %H:%M")
    meta = {
        "resumen": (
            f"{stats.leidas} elementos leídos · {len(datos)} seleccionados · "
            f"{stats.coincidencias_estrictas} con CPV + palabra clave · "
            f"{len(fuentes)} fuentes consultadas"
        ),
        "fuentes": list(fuentes),
        "perfil": (
            "🎯 Perfil autónomo: presupuesto hasta "
            f"{formatear_euros(importe_max) if importe_max else 'sin límite'}"
            " · sin exigencias de facturación mínima, plantilla ni certificaciones"
            if perfil == "autonomo"
            else ""
        ),
    }
    contenido = (
        PLANTILLA_INFORME.replace("__GENERADO__", generado)
        .replace("__DATOS__", payload)
        .replace("__CLASES__", json.dumps(CLASES_ORIGEN, ensure_ascii=False))
        .replace(
            "__META__",
            json.dumps(meta, ensure_ascii=False).replace("</", "<\\/"),
        )
    )
    ruta.write_text(contenido, encoding="utf-8")
    logger.info("Informe visual guardado en %s", ruta)
    return ruta


# Rutas habituales de Google Chrome en Windows (registro y carpetas típicas).
RUTAS_CHROME: tuple[str, ...] = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
)


def buscar_chrome() -> str | None:
    """Devuelve la ruta de chrome.exe o None si Google Chrome no está instalado."""
    if sys.platform != "win32":  # pragma: no cover - solo Windows
        return None

    # 1) Registro de Windows (App Paths), como hace el propio lanzador de Windows.
    try:
        import winreg

        claves = (
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"),
        )
        for raiz, subclave in claves:
            try:
                with winreg.OpenKey(raiz, subclave) as clave:
                    ruta, _tipo = winreg.QueryValueEx(clave, None)
            except OSError:
                continue
            if ruta and Path(str(ruta)).exists():
                return str(ruta)
    except Exception as exc:  # noqa: BLE001 - el registro puede no estar disponible
        logger.debug("No se pudo leer el registro de Chrome: %s", exc)

    # 2) Carpetas habituales.
    for ruta in RUTAS_CHROME:
        resuelta = os.path.expandvars(ruta)
        if Path(resuelta).exists():
            return resuelta
    return None


def abrir_informe(ruta: Path) -> bool:
    """Abre el informe HTML en Google Chrome (o en el navegador por defecto)."""
    try:
        if sys.platform == "win32":
            chrome = buscar_chrome()
            if chrome:
                logger.info("Abriendo el informe con Google Chrome: %s", chrome)
                subprocess.Popen([chrome, str(ruta)])
            else:
                # Sin Chrome: se recurre al navegador predeterminado del sistema.
                logger.warning(
                    "No se encontró Google Chrome; se usará el navegador por defecto."
                )
                os.startfile(str(ruta))
        else:  # pragma: no cover - Linux/macOS
            subprocess.Popen(["xdg-open", str(ruta)])
        return True
    except Exception as exc:  # noqa: BLE001 - depende del navegador del usuario
        logger.warning("No se pudo abrir el informe: %s", exc)
        return False


# ==========================================================================
# 10. NOTIFICACIONES DE ESCRITORIO (plyer)
# ==========================================================================


def notificar_escritorio(titulo: str, mensaje: str) -> bool:
    """Lanza una notificación de Windows con plyer. Devuelve True si se envió."""
    if plyer_notification is None:
        logger.debug("plyer no está disponible: no se envía notificación.")
        return False
    try:
        plyer_notification.notify(
            title=titulo,
            message=mensaje,
            app_name="Bot Licitaciones Software",
            timeout=10,
        )
        return True
    except Exception as exc:  # noqa: BLE001 - depende del sistema operativo
        logger.warning("No se pudo mostrar la notificación: %s", exc)
        return False


# ==========================================================================
# 11. ARGUMENTOS DE LÍNEA DE COMANDOS Y PROGRAMA PRINCIPAL
# ==========================================================================


def crear_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bot_licitaciones.py",
        description=(
            "Recopila el feed Atom oficial de la PLACSP y filtra licitaciones "
            "públicas de software (CPV 720*/722* + palabras clave). Opcionalmente "
            "añade contratos menores (--incluir-menores)."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--paginas",
        type=int,
        default=1,
        help="Páginas de cada feed a descargar (500 entradas por página).",
    )
    parser.add_argument(
        "--estados",
        default=",".join(ESTADOS_ACTIVOS_DEFECTO),
        help="Estados CODICE activos, separados por comas (ej.: PUB o PUB,EV).",
    )
    parser.add_argument(
        "--estados-menores",
        default=",".join(ESTADOS_MENORES_DEFECTO),
        help="Estados admitidos en contratos menores (se publican ya resueltos).",
    )
    parser.add_argument(
        "--incluir-menores",
        action="store_true",
        help="Añadir también el feed oficial de contratos menores (sindicacion_1143).",
    )
    parser.add_argument(
        "--incluir-agregadas",
        action="store_true",
        help="Añadir licitaciones de plataformas autonómicas agregadas (sindicacion_1044).",
    )
    parser.add_argument(
        "--incluir-consultas",
        action="store_true",
        help="Añadir consultas preliminares de mercado (sindicacion_1403).",
    )
    parser.add_argument(
        "--incluir-ted",
        action="store_true",
        help="Añadir convocatorias de España con CPV 720/722 de TED (avisos de la UE).",
    )
    parser.add_argument(
        "--ted-dias",
        type=int,
        default=TED_DIAS_DEFECTO,
        help="Días hacia atrás que se consulta en TED.",
    )
    parser.add_argument(
        "--coincidencia",
        choices=("cpv-o-palabras", "cpv-y-palabras", "solo-cpv", "solo-palabras"),
        default="cpv-y-palabras",
        help="Lógica entre CPV y palabras clave (los menores siempre usan CPV o palabras).",
    )
    parser.add_argument(
        "--perfil",
        choices=("general", "autonomo"),
        default="general",
        help=(
            "general = cualquier licitación · autonomo = descarta las que exigen "
            "facturación mínima, plantilla, certificaciones o un presupuesto alto."
        ),
    )
    parser.add_argument(
        "--importe-max",
        type=float,
        default=None,
        help=(
            "Presupuesto máximo en euros (por defecto 75000 con --perfil autonomo; "
            "0 o negativo = sin límite)."
        ),
    )
    parser.add_argument(
        "--incluir-caducadas",
        action="store_true",
        help="Incluir licitaciones cuya fecha límite de ofertas ya pasó.",
    )
    parser.add_argument(
        "--prefijo",
        default=PREFIJO_SALIDA_DEFECTO,
        help="Prefijo de los ficheros de salida (licitaciones_hoy, etc.).",
    )
    parser.add_argument(
        "--formato",
        default="json,csv,html",
        help="Formatos de salida: json, csv, html o varios separados por comas.",
    )
    parser.add_argument(
        "--abrir-html",
        action="store_true",
        help="Abre el informe visual en el navegador al terminar la ejecución.",
    )
    parser.add_argument(
        "--directorio",
        default=str(BASE_DIR),
        help="Carpeta donde guardar los resultados.",
    )
    parser.add_argument(
        "--sin-notificacion",
        action="store_true",
        help="No enviar notificación de escritorio al terminar.",
    )
    parser.add_argument(
        "--solo-listado",
        action="store_true",
        help="No guardar ficheros, solo mostrar la tabla por consola.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Registro de logging detallado (DEBUG).",
    )
    return parser


def _parsear_estados(texto: str, defecto: Sequence[str]) -> list[str]:
    """Convierte la lista de estados del CLI en códigos CODICE en mayúsculas."""
    estados = [estado.strip().upper() for estado in texto.split(",") if estado.strip()]
    desconocidos = [estado for estado in estados if estado not in ESTADOS_CODICE]
    validos = [estado for estado in estados if estado in ESTADOS_CODICE]

    if desconocidos:
        logger.warning(
            "Estados desconocidos ignorados: %s (válidos: %s)",
            ", ".join(desconocidos),
            ", ".join(ESTADOS_CODICE),
        )
    if estados and not validos:
        logger.warning("Ningún estado válido; se usan los valores por defecto.")
        return list(defecto)
    return validos


def _anyadir_fuente(
    sesion: requests.Session,
    urls: Sequence[str],
    origen: str,
    max_paginas: int,
    todas: list[Licitacion],
    fuentes: list[str],
) -> int:
    """Recopila un feed Atom opcional. Devuelve las páginas leídas (0 si falla)."""
    try:
        elementos, url, paginas = recopilar_licitaciones(
            sesion, urls, max_paginas, origen=origen, etiqueta=origen
        )
    except ErrorLicitaciones as exc:
        # Una fuente opcional caída no debe abortar la ejecución diaria.
        logger.warning("Fuente «%s» no disponible: %s", origen, exc)
        return 0
    todas.extend(elementos)
    fuentes.append(url)
    return paginas


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada del script. Devuelve el código de salida del proceso."""
    global logger

    args = crear_parser().parse_args(argv)
    configurar_consola_windows()
    logger = configurar_logging(args.verbose)

    logger.info(
        "Iniciando recopilación de licitaciones de software — %s",
        datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S"),
    )

    try:
        max_paginas = max(1, min(args.paginas, MAX_PAGINAS))
        sesion = crear_sesion()

        # --- Fuente obligatoria: licitaciones de la PLACSP -------------------
        licitaciones, url_licitaciones, paginas = recopilar_licitaciones(
            sesion,
            URLS_FEED,
            max_paginas,
            origen=ORIGEN_LICITACIONES,
            etiqueta=ORIGEN_LICITACIONES,
        )
        todas: list[Licitacion] = list(licitaciones)
        fuentes: list[str] = [url_licitaciones]

        # --- Fuentes opcionales (todas tolerantes a fallos) ------------------
        if args.incluir_agregadas:
            paginas += _anyadir_fuente(
                sesion, URLS_FEED_AGREGADAS, ORIGEN_AGREGADAS,
                max_paginas, todas, fuentes,
            )
        if args.incluir_menores:
            paginas += _anyadir_fuente(
                sesion, URLS_FEED_MENORES, ORIGEN_MENORES,
                max_paginas, todas, fuentes,
            )
        if args.incluir_consultas:
            paginas += _anyadir_fuente(
                sesion, URLS_FEED_CONSULTAS, ORIGEN_CONSULTAS,
                max_paginas, todas, fuentes,
            )
        if args.incluir_ted:
            try:
                avisos, url_ted, paginas_ted = recopilar_ted(
                    sesion, dias=args.ted_dias, max_paginas=TED_PAGINAS_MAX
                )
            except ErrorLicitaciones as exc:
                logger.warning("Fuente «%s» no disponible: %s", ORIGEN_TED, exc)
            else:
                todas.extend(avisos)
                fuentes.append(url_ted)
                paginas += paginas_ted

        estados = _parsear_estados(args.estados, ESTADOS_ACTIVOS_DEFECTO)
        estados_menores = _parsear_estados(args.estados_menores, ESTADOS_MENORES_DEFECTO)

        # Umbral de presupuesto: lo fija el perfil si el usuario no lo indica.
        importe_max = args.importe_max
        if importe_max is None and args.perfil == "autonomo":
            importe_max = float(IMPORTE_MAX_AUTONOMO)
        if importe_max is not None and importe_max <= 0:
            importe_max = None  # 0 o negativo = sin límite
        if args.perfil == "autonomo":
            logger.info(
                "Perfil autónomo: presupuesto hasta %s · sin exigencias de "
                "facturación mínima, plantilla ni certificaciones",
                formatear_euros(importe_max) if importe_max else "sin límite",
            )

        filtro = FiltroLicitaciones(
            estados_activos=estados,
            estados_menores=estados_menores,
            logica=args.coincidencia,
            excluir_caducadas=not args.incluir_caducadas,
            perfil=args.perfil,
            importe_max=importe_max,
        )
        seleccionadas, stats = aplicar_filtros(todas, filtro)
        stats.paginas = paginas

        rutas: dict[str, Path] = {}
        if not args.solo_listado:
            salida = Path(args.directorio)
            salida.mkdir(parents=True, exist_ok=True)
            formatos = {
                formato.strip().lower() for formato in args.formato.split(",")
            }
            if "json" in formatos:
                ruta_json = salida / f"{args.prefijo}.json"
                guardar_json(ruta_json, seleccionadas)
                rutas["JSON"] = ruta_json
            if "csv" in formatos:
                ruta_csv = salida / f"{args.prefijo}.csv"
                guardar_csv(ruta_csv, seleccionadas)
                rutas["CSV"] = ruta_csv
            if "html" in formatos:
                ruta_html = salida / f"{args.prefijo}.html"
                generar_informe_html(
                    ruta_html, seleccionadas, stats, fuentes, args.perfil, importe_max
                )
                rutas["HTML"] = ruta_html
            for nombre, ruta in rutas.items():
                logger.info("%s guardado en %s", nombre, ruta)

        mostrar_resumen(
            seleccionadas, stats, fuentes, rutas, args.perfil, importe_max
        )

        # Informe visual: se puede abrir automáticamente tras cada ejecución.
        if args.abrir_html and "HTML" in rutas and abrir_informe(rutas["HTML"]):
            console.print(f"[dim]Informe abierto en el navegador: {rutas['HTML']}[/]")

        if not args.sin_notificacion:
            if seleccionadas:
                perfil_txt = (
                    " · perfil autónomo"
                    + (f" hasta {formatear_euros(importe_max)}" if importe_max else "")
                    if args.perfil == "autonomo"
                    else ""
                )
                notificar_escritorio(
                    "🎯 Licitaciones de Software Encontradas",
                    f"Se han encontrado {len(seleccionadas)} contratos activos"
                    f"{perfil_txt}. Ábrelos con abrir_resultados.bat "
                    f"(o {args.prefijo}.html).",
                )
            else:
                notificar_escritorio(
                    "Sin licitaciones nuevas de software",
                    "Ejecución terminada sin coincidencias activas. "
                    "Consulta el log para más detalles.",
                )

        logger.info("Ejecución finalizada correctamente.")
        return 0

    except ErrorLicitaciones as exc:
        logger.error("%s", exc)
        if not args.sin_notificacion:
            notificar_escritorio(
                "⚠️ Error en el bot de licitaciones",
                str(exc)[:200] or "Error desconocido al consultar la PLACSP.",
            )
        console.print(f"[bold red]ERROR:[/] {escape(str(exc))}")
        return 1
    except KeyboardInterrupt:  # pragma: no cover
        logger.warning("Ejecución interrumpida por el usuario.")
        return 130
    except Exception as exc:
        logger.exception("Error inesperado")
        if not args.sin_notificacion:
            notificar_escritorio("⚠️ Error en el bot de licitaciones", str(exc)[:200])
        return 1


if __name__ == "__main__":
    sys.exit(main())
