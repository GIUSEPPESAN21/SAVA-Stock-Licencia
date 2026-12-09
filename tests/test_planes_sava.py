"""Los tres planes de SAVA se diferencian claramente."""
from core import sava


def test_niveles_de_plan_crecen():
    basic, stock, licencia = (sava.nivel_plan(i) for i in range(3))
    assert basic[0] < stock[0] < licencia[0] == licencia[1]
    assert [p.nombre for p in sava.PLANES] == ["SAVA Basic", "SAVA Stock", "SAVA Stock Licencia"]
    assert sava.PRODUCTO == "SAVA Stock Licencia"
