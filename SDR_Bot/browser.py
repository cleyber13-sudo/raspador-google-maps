"""Abre o Chrome usado para ler o Maps e os sites das empresas."""

import functools
import os
import sys

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

print = functools.partial(print, flush=True)


def maps_headless() -> bool:
    """O Maps mostra bem menos empresas e nenhuma avaliação ao Chrome sem janela."""
    if os.getenv("MAPS_SEM_JANELA", "").strip().lower() in ("1", "true", "sim"):
        return True
    if sys.platform.startswith("linux") and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
        print("[AVISO] Servidor sem tela: o Maps vai trazer menos empresas e nenhuma avaliação. "
              "Inicie com `xvfb-run -a python server.py` para criar uma tela virtual.")
        return True
    return False


def new_chrome(headless: bool, block_downloads: bool = False) -> webdriver.Chrome:
    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--lang=pt-BR")
    options.add_argument("--window-size=1366,900")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    # Sem isto, o Chrome para de desenhar a página quando outra janela o cobre
    options.add_argument("--disable-backgrounding-occluded-windows")
    options.add_argument("--disable-renderer-backgrounding")
    if block_downloads:
        options.add_experimental_option("prefs", {"download_restrictions": 3})
    options.page_load_strategy = 'eager'  # Não esperar recursos secundários
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    driver.set_page_load_timeout(30)
    driver.set_script_timeout(15)
    return driver
