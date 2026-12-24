"""Corte de silencios sobre un clip sintético (tono + silencio) y export real con FFmpeg."""
from conftest import duracion, requiere_ffmpeg

from api.audio_tools import detect_silences
from api.orchestrator import _compute_keep_segments


@requiere_ffmpeg
def test_detecta_los_dos_silencios(audio_silencios):
    sils = detect_silences(str(audio_silencios), 500, -40)
    assert len(sils) == 2
    (a0, b0), (a1, b1) = sils
    assert abs(a0 / 1000 - 1.0) < 0.1 and abs(b0 / 1000 - 2.2) < 0.1
    assert abs(a1 / 1000 - 3.2) < 0.1 and abs(b1 / 1000 - 4.0) < 0.1


@requiere_ffmpeg
def test_segmentos_conservados_quitan_silencios_y_muletillas(audio_silencios):
    sils = [{"start": a / 1000, "end": b / 1000} for a, b in detect_silences(str(audio_silencios), 500, -40)]
    muletillas = [{"start": 0.5, "end": 0.9}]
    keep = _compute_keep_segments(5.0, sils, muletillas, pad=0.05)
    total = sum(e - s for s, e in keep)
    assert len(keep) == 3
    assert 2.1 < total < 3.0  # 3 s de tono menos la muletilla de 0.4 s (y los márgenes de corte)


@requiere_ffmpeg
def test_export_corta_de_verdad(video_silencios, tmp_path):
    from api.ffmpeg_engine import export_single_pass
    keep = [(0.0, 1.0), (2.2, 3.2), (4.0, 5.0)]
    out = export_single_pass(str(video_silencios), keep, None, [], None, [], "low", str(tmp_path / "out.mp4"))
    assert abs(duracion(out) - 3.0) < 0.25
