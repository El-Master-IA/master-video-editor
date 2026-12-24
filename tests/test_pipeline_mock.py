"""Pipeline completo (prepare + export) sobre el clip sintético, sin llaves: Whisper y Gemini mockeados."""
import asyncio

from conftest import duracion, requiere_ffmpeg

from api import orchestrator


def _parchear(monkeypatch, palabras, gemini=None):
    monkeypatch.setattr(orchestrator, "transcribe", lambda path, language=None: {"words": list(palabras), "language": "es"})
    monkeypatch.setattr(orchestrator, "detect_voice_segments", lambda path: [])
    monkeypatch.setattr(orchestrator, "correct_transcription", lambda words, *a, **k: words)

    def sin_sfx(*a, **k):
        raise RuntimeError("sin ElevenLabs en tests")
    monkeypatch.setattr(orchestrator, "generate_sfx", sin_sfx)
    pedidas = []

    async def broll(query, out_path):
        pedidas.append(query)
        return None
    monkeypatch.setattr(orchestrator, "_fetch_broll", broll)
    if gemini is not None:
        monkeypatch.setattr(orchestrator, "analyze_video", lambda path, prompt=None: gemini)
        monkeypatch.setattr(orchestrator, "_detect_fillers_contextual",
                            lambda tr, lang="auto": orchestrator._detect_fillers(tr))
    return pedidas


@requiere_ffmpeg
def test_modo_sin_llm_corta_subtitula_y_exporta(monkeypatch, tmp_path, video_silencios, palabras_falsas):
    monkeypatch.setenv("EDITOR_SIN_LLM", "1")
    _parchear(monkeypatch, palabras_falsas)
    monkeypatch.setitem(orchestrator.config.get_config(), "temp_dir", str(tmp_path))
    prep = asyncio.run(orchestrator.prepare_video(str(video_silencios), options={"subtitle_style": "impacto"}))
    assert prep["modo"] == "sin_llm"
    assert any(f["word"] == "eh" for f in prep["fillers"])
    assert 2 <= len(prep["keep_segments"]) <= 4
    out = asyncio.run(orchestrator.export_video(prep, {"color_grade": None, "quality": "low"}))
    assert duracion(out) < 4.0  # 5 s originales menos silencios y la muletilla


@requiere_ffmpeg
def test_con_gemini_mockeado_pide_broll(monkeypatch, tmp_path, video_silencios, palabras_falsas):
    monkeypatch.setenv("EDITOR_SIN_LLM", "0")
    monkeypatch.setenv("GOOGLE_API_KEY", "clave-falsa-de-prueba")
    gemini = {"scenes": [{"start": 0, "end": 5}], "key_moments": [],
              "broll_suggestions": [{"start": 2.3, "end": 3.0, "query": "video editing"}]}
    pedidas = _parchear(monkeypatch, palabras_falsas, gemini)
    monkeypatch.setitem(orchestrator.config.get_config(), "temp_dir", str(tmp_path))
    prep = asyncio.run(orchestrator.prepare_video(str(video_silencios),
                                                  options={"subtitle_style": "karaoke", "guion": "Hola hoy editamos videos"}))
    assert prep["modo"] == "gemini" and pedidas == ["video editing"]
    texto_ass = open(prep["subtitles_ass"], encoding="utf-8-sig").read()
    assert "Hola" in texto_ass and "editamos" in texto_ass
    assert prep["qa_corte"]["guion"] and prep["qa_corte"]["guion"][0]["tipo"] == "fuera_de_guion"


def test_whisper_en_gpu_sin_cuda_reintenta_en_cpu(monkeypatch, tmp_path, audio_silencios):
    """GPU visible pero sin cuBLAS: la transcripción sigue en la CPU en vez de fallar."""
    from api import whisper_audio

    class Palabra:
        word, start, end = " hola", 0.1, 0.5

    class Segmento:
        words = [Palabra()]

    class Info:
        language = "es"

    class Modelo:
        def __init__(self, cpu):
            self.cpu = cpu

        def transcribe(self, *a, **k):
            if not self.cpu:
                raise RuntimeError("Library libcublas.so.12 is not found or cannot be loaded")
            return iter([Segmento()]), Info()

    monkeypatch.setattr(whisper_audio, "_get_local_model", lambda force_cpu=False: Modelo(force_cpu))
    words, lang = whisper_audio._transcribe_local(str(audio_silencios))
    assert words == [{"word": "hola", "start": 0.1, "end": 0.5}] and lang == "es"
