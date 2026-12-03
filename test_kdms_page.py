"""Página de KDMs: casillas de marcar y columnas ajustables.

Lo que se comprueba, que es lo que se rompe fácil:
  · la casilla marca y desmarca, y «Marcar todo» / «Desmarcar» lo hacen con
    las filas que se están viendo (con los filtros aplicados);
  · el id del KDM sigue a su fila al ordenar por cualquier columna (con la
    casilla delante, el id ya no está en la columna 0);
  · lo marcado que desaparece de la lista no se queda «fantasma»;
  · el ancho de columna que deja el usuario se guarda y se recupera.
"""
import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = Path(__file__).resolve().parent


def _base() -> Path:
    """Copia de la base real (nunca la de producción)."""
    origen = Path(os.environ.get(
        "APPDATA", str(Path.home() / "AppData" / "Roaming")
    )) / "CineKey" / "data" / "asturkdm.db"
    if not origen.exists():
        origen = ROOT / "dist" / "data" / "asturkdm.db"
    destino = Path(os.environ.get("TMPDIR", "/tmp")) / "cktest_kdms"
    (destino / "data").mkdir(parents=True, exist_ok=True)
    shutil.copy(origen, destino / "data" / "asturkdm.db")
    return destino


def main() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    # La raíz de datos se fija ANTES de importar `app.config`: los módulos
    # calculan las rutas al importarse.
    base = _base()
    os.environ["CINEKEY_DATA_ROOT"] = str(base)
    from app.config import Settings
    from app.db import Database
    from app.ui import table_sort
    from app.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    fallos: list[str] = []
    db = Database(base / "data" / "asturkdm.db")
    settings = Settings(base / "data" / "settings.json")
    window = MainWindow(db, settings)
    page = window.pages["kdms"]
    page.refresh()

    print("  filas:", page.table.rowCount(), "columnas:", page.table.columnCount())
    if page.table.columnCount() != 8:
        fallos.append("la tabla no tiene la columna de casilla")
    if page.table.horizontalHeaderItem(0).text():
        fallos.append("la columna 0 debería ser la casilla, sin título")

    # 1. Marcar dos y contarlas.
    page.table.item(0, 0).setCheckState(Qt.CheckState.Checked)
    page.table.item(1, 0).setCheckState(Qt.CheckState.Checked)
    marcadas = page.checked_ids()
    print("  marcadas a mano:", len(marcadas))
    if len(marcadas) != 2:
        fallos.append(f"se esperaban 2 marcadas, hay {len(marcadas)}")

    # 2. Marcar todo / desmarcar.
    page._set_all_checked(True)
    if len(page.checked_ids()) != page.table.rowCount():
        fallos.append("«Marcar todo» no marca todas las filas")
    page._set_all_checked(False)
    if page.checked_ids():
        fallos.append("«Desmarcar» deja casillas marcadas")
    print("  marcar todo / desmarcar: ok")

    # 3. El id sigue a su fila al ordenar (la casilla va delante).
    page.refresh()
    page.table.sortItems(3, Qt.SortOrder.AscendingOrder)   # por «Sala»
    page.table.selectRow(0)
    rid = table_sort.row_id(page.table, page._row_ids)
    if rid is None:
        fallos.append("tras ordenar, la fila no tiene id (ni detalle ni botones)")
    else:
        fila = db.get_kdm(rid)
        print("  id tras ordenar por Sala:", rid, "| película:",
              (fila["title"] or "")[:28] if fila else "?")
        if fila is None:
            fallos.append("el id de la fila no existe en la base")
    # El botón solo se activa con un KDM que se puede entregar: si la fila
    # que queda arriba ya está entregada (o caducada), es correcto que esté
    # apagado. Se comprueba que el botón concuerda con el estado de esa fila.
    estado = (db.get_kdm(rid)["status"] if rid else "")
    entregable = estado in ("matched", "failed")
    print("  detalle y botones:", page.detail_title.text()[:40],
          "| estado:", estado,
          "| Entregar:", page.btn_deliver.isEnabled())
    if page.btn_deliver.isEnabled() != entregable:
        fallos.append(
            f"«Entregar ahora» está en {page.btn_deliver.isEnabled()} con un "
            f"KDM «{estado}»: debería estar en {entregable}"
        )
    if rid is None:
        fallos.append("la fila seleccionada no da un id de KDM")

    # 3-bis. «Película» se ajusta como cualquier otra columna y el nombre
    # completo va en el tooltip (el texto se corta por el ancho, no por
    # número de caracteres).
    page.table.setColumnWidth(2, 520)
    app.processEvents()
    if page.table.columnWidth(2) != 520:
        fallos.append("«Película» no se puede ensanchar")
    titulo = page.table.item(0, 2)
    if titulo is not None and titulo.toolTip() != titulo.text():
        fallos.append("el tooltip de «Película» no lleva el nombre completo")
    print("  «Película» ajustable:", page.table.columnWidth(2), "px |",
          "tooltip completo:", bool(titulo and titulo.toolTip()))

    # 4. Lo marcado que ya no está en la lista no se queda colgando.
    page.refresh()
    page.table.item(0, 0).setCheckState(Qt.CheckState.Checked)
    antes = len(page.checked_ids())
    page.filter_screen.setCurrentIndex(1)      # primera sala
    page.search.setText("zzzz-no-existe")
    page.refresh()
    despues = len(page.checked_ids())
    print("  marcadas antes/depués de filtrar:", antes, despues)
    if despues:
        fallos.append("quedan KDM marcadas que ya no están en la lista")
    page.search.setText("")
    page.filter_screen.setCurrentIndex(0)

    # 5. Anchos de columna: se guardan y se recuperan.
    page.refresh()
    page.table.setColumnWidth(4, 260)
    page.save_column_widths()
    guardado = settings.get("kdm_columns_widths") or {}
    if str(4) not in guardado or int(guardado["4"]) != 260:
        fallos.append("no se guardó el ancho de la columna «Sala»")
    page.table.setColumnWidth(4, 60)
    page._restore_column_widths()
    print("  ancho «Sala» recuperado:", page.table.columnWidth(4))
    if page.table.columnWidth(4) != 260:
        fallos.append("no se recuperó el ancho guardado")
    # Las columnas se pueden arrastrar (no van fijas).
    from PySide6.QtWidgets import QHeaderView
    modo = page.table.horizontalHeader().sectionResizeMode(4)
    if modo != QHeaderView.ResizeMode.Interactive:
        fallos.append("la columna «Sala» no se puede ajustar con el ratón")
    print("  columna «Sala» ajustable: ok")

    print()
    if fallos:
        for f in fallos:
            print("  FALLO:", f)
        print("RESULTADO: FALLOS")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
