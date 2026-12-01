import av

# Compatibility shim: newer PyAV versions removed the ``metadata_errors``
# argument that faster-whisper passes to ``av.open``.
_original_av_open = av.open
def _patched_av_open(*args, **kwargs):
    kwargs.pop("metadata_errors", None)
    return _original_av_open(*args, **kwargs)
av.open = _patched_av_open

import edge_tts
import asyncio
from faster_whisper import WhisperModel

async def text_to_speech(text: str, output_file: str):
    communicate = edge_tts.Communicate(text, "ru-RU-SvetlanaNeural")
    await communicate.save(output_file)

def speech_to_text(audio_path: str) -> str:
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(audio_path)
    return " ".join([s.text for s in segments])
