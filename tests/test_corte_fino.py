"""Corte fino: muletillas, repeticiones, tropiezos, guion."""
from api import corte_fino as cf


def w(texto, ini, fin):
    return {"word": texto, "start": ini, "end": fin}


def test_muletillas_seguras_y_dudosas():
    ws = [w("eh", 0, .3), w("este", .4, .7), w("video", .7, 1.0), w("o", 1.1, 1.2), w("sea", 1.2, 1.4)]
    h = cf.detectar_muletillas(ws)
    tipos = {(x["texto"], x["tipo"]) for x in h}
    assert ("eh", "muletilla") in tipos and ("este", "posible_muletilla") in tipos
    assert ("o sea", "posible_muletilla") in tipos
    propias = cf.detectar_muletillas(ws, ["o sea"])
    assert ("o sea", "muletilla") in {(x["texto"], x["tipo"]) for x in propias}


def test_repeticion_corta_la_primera():
    h = cf.detectar_repeticiones([w("los", 0, .2), w("los", .3, .5), w("videos", .5, .9)])
    assert h and h[0]["desde"] == 0 and h[0]["hasta"] == .3


def test_reinicio_entre_bloques():
    ws = [w("respondes", 0, .5), w("con", .5, .7), w("he", .7, .8),
          w("respondes", 1.2, 1.7), w("con", 1.7, 1.9), w("hechos", 1.9, 2.4)]
    r = cf.detectar_reinicios(cf.bloques_de_voz(ws))
    assert len(r) == 1 and r[0]["desde"] < 0.1 and 1.1 < r[0]["hasta"] < 1.2


def test_guion_fuera_y_alineado():
    ws = [w("hola", 0, .3), w("mmm", .3, .6), w("a", .6, .7), w("todos", .7, 1.0)]
    h = cf.comparar_con_guion(ws, "Hola a todos")
    assert [x["tipo"] for x in h] == ["fuera_de_guion"] and h[0]["texto"] == "mmm"
    al = cf.alinear_a_guion([w("ola", 0, .3), w("a", .6, .7), w("todos", .7, 1.0)], "Hola a todos y gracias")
    assert [x["word"] for x in al] == ["Hola", "a", "todos", "y", "gracias"]
    assert all(al[i]["start"] < al[i + 1]["start"] for i in range(len(al) - 1))


def test_analizar_y_restar():
    ws = [w("eh", 0, .3), w("hola", .4, .8)]
    inf = cf.analizar(ws)
    assert inf["cortes"][0]["type"] == "muletilla"
    assert cf.restar([[0, 2]], [[0.5, 1.0]]) == [[0, 0.5], [1.0, 2]]
    assert "Muletillas (1)" in cf.informe_markdown(inf)
