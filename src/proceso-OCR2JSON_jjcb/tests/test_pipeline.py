from ocr2json import structure, validate
from ocr2json.config import Config
from ocr2json.models import Linea
from ocr2json.normalize import importes_en, parse_fecha, parse_importe

CFG = Config()


def ticket(filas: list[str], score: float = 0.98) -> list[Linea]:
    """Líneas OCR sintéticas: una caja por fila, 30 px de alto."""
    return [
        Linea(id=i, texto=t, box=[[10, 40 * i], [400, 40 * i], [400, 40 * i + 30], [10, 40 * i + 30]], score=score)
        for i, t in enumerate(filas)
    ]


def silver(filas, score=0.98):
    lineas = ticket(filas, score)
    return validate.evaluar("t_test", structure.estructurar(lineas), lineas, CFG)


BASICO = [
    "MERCADONA S.A.",
    "C/ MAYOR 12 46001 VALENCIA",
    "05/11/2026 18:32",
    "LECHE ENTERA 1,25",
    "PAN BARRA 0,60",
    "TOTAL 1,85",
    "TARJETA BANCARIA 1,85",
]


def test_normalizacion():
    assert parse_importe("1.234,56") == 1234.56
    assert parse_importe("0,85-") == -0.85
    assert parse_importe("-0.85") == -0.85
    assert str(parse_fecha("5-11-26")) == "2026-11-05"
    assert importes_en("2 x 0,85  1,70 €") == [0.85, 1.7]


def test_ticket_basico_cuadra():
    s = silver(BASICO)
    assert s.tienda == "MERCADONA S.A."
    assert str(s.fecha) == "2026-11-05" and s.hora == "18:32"
    assert [p.nombre for p in s.productos] == ["LECHE ENTERA", "PAN BARRA"]
    assert s.total == 1.85
    assert s.senales["cuadra"] == 1.0
    assert not s.revisar and s.nota >= 0.85
    # trazabilidad: el producto conserva el id de su línea bronze
    assert s.productos[0].origen == [3] and s.total_origen == [5]


def test_varias_unidades():
    s = silver(["TIENDA X", "01/01/2026", "AGUA 2 x 0,85 1,70", "TOTAL 1,70"])
    p = s.productos[0]
    assert (p.nombre, p.cantidad, p.precio_unitario, p.importe) == ("AGUA", 2.0, 0.85, 1.7)
    assert not s.revisar


def test_producto_al_peso_en_dos_lineas():
    s = silver(["TIENDA X", "01/01/2026", "PLATANO", "0,520 kg x 1,99 €/kg 1,03", "TOTAL 1,03"])
    p = s.productos[0]
    assert (p.nombre, p.unidad, p.cantidad, p.precio_unitario, p.importe) == ("PLATANO", "kg", 0.52, 1.99, 1.03)
    assert p.origen == [2, 3]  # ambas cajas en origen
    assert s.senales["cuadra"] == 1.0


def test_descuento_en_negativo():
    s = silver(["TIENDA X", "01/01/2026", "YOGUR PACK 2,00", "DTO PROMO YOGUR 0,50", "TOTAL 1,50"])
    d = s.productos[1]
    assert d.tipo == "descuento" and d.importe == -0.5
    assert s.senales["cuadra"] == 1.0


def test_no_cuadra_marca_revisar():
    s = silver(["TIENDA X", "01/01/2026", "LECHE 1,25", "TOTAL 2,00"])
    assert s.revisar and "no_cuadra" in s.motivos_revision


def test_cantidad_por_precio_no_coincide():
    s = silver(["TIENDA X", "01/01/2026", "AGUA 2 x 0,85 1,80", "TOTAL 1,80"])
    assert s.revisar and "cantidad_x_precio_no_coincide" in s.motivos_revision


def test_sin_productos_revisar():
    s = silver(["TIENDA X", "01/01/2026"])
    assert s.productos == [] and s.revisar and "sin_productos" in s.motivos_revision


def test_nota_baja_por_ocr_dudoso():
    s = silver(BASICO, score=0.1)  # con los pesos del spec: 0,35+0,02+0,20+0,15+0,10 = 0,82
    assert s.revisar and s.nota < 0.85


def test_iva_y_pago_no_son_productos():
    s = silver(BASICO + ["IVA 10% 0,17", "ENTREGADO 5,00", "CAMBIO 3,15"])
    assert len(s.productos) == 2


# Ticket real (columnas "nombre cant precio importe"); el OCR leyó "52.19" en lugar de "2.19" en los plátanos.
REAL = [
    "SUPERMERCADOS", "el jamon", "GRUPO EMPRESARIAL EL JAMON, S.L.", "C.I.F.B21053848",
    "FACTURA SIMPLIFICADA 07402099948", "FECHA: 04/12/2026 V: 02 CENTRO:",
    "HUEVOS ROTOS 2.79 2.79", "BACALAD DORADO 3.15 3.15", "PULEVA S/LACT. 1.19 1.19",
    "CEREALES ELIGE 2 2.35 4.70", "PL-TANOS 0.765 52.19 1.68",
    "============DESGLOSE I.V.A.", "BASE", "9.67 IVA10.0%: 0.97",
    "TOTAL FACTURA 13.51", "TARJETA VISA 13.51", "04/12/2026 13:34:43",
]


def test_ticket_real_en_columnas():
    s = silver(REAL)
    assert s.tienda == "SUPERMERCADOS el jamon"
    assert s.hora == "13:34"
    assert [p.nombre for p in s.productos] == ["HUEVOS ROTOS", "BACALAD DORADO", "PULEVA S/LACT.", "CEREALES ELIGE", "PL-TANOS"]
    cer, pla = s.productos[3], s.productos[4]
    assert (cer.cantidad, cer.unidad, cer.precio_unitario, cer.importe) == (2.0, "ud", 2.35, 4.7)
    assert (pla.cantidad, pla.unidad) == (0.765, "kg")
    assert s.senales["cuadra"] == 1.0
    # el error de OCR (52.19) se detecta: cantidad x precio no coincide con el importe
    assert s.revisar and "cantidad_x_precio_no_coincide" in s.motivos_revision


# ---------- Consenso entre reconocedores ----------
from ocr2json.models import Candidato  # noqa: E402
from ocr2json.ocr import elegir  # noqa: E402


def _c(modelo, texto, score):
    return Candidato(modelo=modelo, texto=texto, score=score)


def test_consenso_descarta_ideograma_del_modelo_multilingue():
    # v6 lee "日" por "B"; los dos modelos solo latinos coinciden
    ganador = elegir([_c("v6", "0,85 日", 0.91), _c("v5latin", "0,85B", 0.92), _c("v5en", "0,85B", 0.91)])
    assert ganador.texto == "0,85B"


def test_consenso_ideograma_pesa_poco_incluso_con_dos_modelos():
    assert elegir([_c("v6", "3,29 日", 0.99), _c("v5latin", "3,29B", 0.60)]).texto == "3,29B"


def test_consenso_conserva_lectura_del_primario_si_coincide():
    # Misma lectura salvo espacios/acentos: gana v6 (conserva espacios) aunque v5 tenga más nota
    assert elegir([_c("v6", "FIDEU MITJÀ", 0.93), _c("v5latin", "FIDEUMITJA", 0.99)]).texto == "FIDEU MITJÀ"


def test_consenso_voto_mayoritario():
    g = elegir([_c("v6", "40,05", 0.99), _c("v5latin", "40, a5", 0.97), _c("v5en", "40,05", 0.96)])
    assert g.texto == "40,05"


# ---------- Reglas para tickets Lidl ----------
LIDL = [
    "LiDL", "LIDL SUPERMERCADOS S.A.AU", "EUR",
    "ARROS LLARG 1,09 A",
    "DEGUDA CIVADA 0,79x 2 1,58 H",       # precio x cantidad, letra de IVA mal leída
    "PROMO LIDL PLUS -0,18",
    "TOTAL 2,49",
    "ENTREGA 2,49",
]


def test_lidl_precio_x_cantidad_y_letra_iva_confundida():
    s = silver(LIDL)
    p = s.productos[1]
    assert (p.nombre, p.cantidad, p.precio_unitario, p.importe) == ("DEGUDA CIVADA", 2.0, 0.79, 1.58)
    assert s.productos[2].tipo == "descuento" and s.senales["cuadra"] == 1.0


def test_total_alternativo_cuando_total_esta_ilegible():
    # "TOTAL" y "ENTREGA" ilegibles; la fila "IMP.:" da el total y corta la lista
    s = silver(["LiDL", "ARROS 1,09 A", "FIDEU 0,75 B", "101AI n1,84", "CNTRCGA 1,84", "IMP.: 1,84 EUR", "IVA% IVA P N PVP"])
    assert s.total == 1.84 and "total_tomado_de_importe_pagado" in s.motivos_revision


def test_reparacion_de_digitos_solo_si_hace_cuadrar():
    s = silver(["LiDL", "ARROS 1,/9 A", "FIDEU 0,75 B", "TOTAL 2,54"])
    assert [p.importe for p in s.productos] == [1.79, 0.75]
    assert "importes_reparados_por_ocr" in s.motivos_revision  # reparado => queda marcado para revisión
    # si la reparación no hace cuadrar, no se aplica
    s2 = silver(["LiDL", "ARROS 1,/9 A", "FIDEU 0,75 B", "TOTAL 9,99"])
    assert "importes_reparados_por_ocr" not in s2.motivos_revision


def test_ocr_primario_no_hereda_flags_de_llamadas_anteriores():
    """Regresión: tras precargar() (llamada solo-reconocimiento) el detector debe seguir detectando."""
    import numpy as np
    import cv2
    from ocr2json import ocr

    ocr.precargar("v6")
    img = np.full((64, 360, 3), 255, np.uint8)
    cv2.putText(img, "TOTAL 12,50 A", (8, 44), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    res = ocr.get_engine("v6")(img, use_det=True, use_cls=True, use_rec=True)
    assert hasattr(res, "boxes") and res.txts
