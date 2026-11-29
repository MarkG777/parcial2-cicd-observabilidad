"""Configuracion comun del reporte HTML de pytest (columna con la descripcion y sus datos de entrada)."""

import pytest

from comun import BASE_URL, descripcion_de


def pytest_configure(config):
    try:
        from pytest_metadata.plugin import metadata_key

        datos = config.stash[metadata_key]
        for clave in ("Packages", "Plugins", "Platform", "JAVA_HOME", "Base URL"):
            datos.pop(clave, None)
        datos["Sistema probado"] = BASE_URL
        datos["Zona horaria de los registros"] = "America/Mexico_City"
    except Exception:
        pass


def pytest_html_results_table_header(cells):
    cells.insert(2, "<th>Entradas y resultado esperado</th>")
    cells.pop()


def pytest_html_results_table_row(report, cells):
    cells.insert(2, f"<td>{getattr(report, 'descripcion', '')}</td>")
    cells.pop()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    resultado = yield
    reporte = resultado.get_result()
    reporte.descripcion = descripcion_de(item).replace("<", "&lt;").replace(">", "&gt;")
    reporte.user_properties.append(("descripcion", descripcion_de(item)))
