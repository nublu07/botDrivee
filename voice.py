_whisper_model = None


async def text_to_speech(text: str, output_file: str):
    import edge_tts
    communicate = edge_tts.Communicate(text, "ru-RU-SvetlanaNeural")
    await communicate.save(output_file)


def _read_pcm(audio_path: str):
    import av
    import numpy as np

    container = av.open(audio_path)
    stream = container.streams.audio[0]
    resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
    pieces = []
    for frame in container.decode(stream):
        converted = resampler.resample(frame)
        frames = converted if isinstance(converted, list) else [converted]
        for item in frames:
            if item is None:
                continue
            pieces.append(item.to_ndarray().reshape(-1))
    tail = resampler.resample(None)
    frames = tail if isinstance(tail, list) else [tail]
    for item in frames:
        if item is None:
            continue
        pieces.append(item.to_ndarray().reshape(-1))
    if not pieces:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(pieces).astype(np.float32) / 32768.0


def warmup_model():
    global _whisper_model
    from faster_whisper import WhisperModel
    if _whisper_model is None:
        _whisper_model = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=4)
    return _whisper_model


def speech_to_text(audio_path: str) -> str:
    model = warmup_model()
    audio = _read_pcm(audio_path)
    if audio.size < 8000:
        return ""
    segments, _ = model.transcribe(
        audio,
        language="ru",
        beam_size=1,
        best_of=1,
        temperature=0.0,
        condition_on_previous_text=False,
        without_timestamps=True,
        initial_prompt="Бери. Не надо. Пропусти. Повтори. Сколько я сегодня заработал. Подними ставку. Давай 500. Только короткие. Отмени фильтр.",
    )
    parts = []
    for segment in segments:
        if getattr(segment, "no_speech_prob", 0) > 0.6:
            continue
        if segment.text and segment.text.strip():
            parts.append(segment.text.strip())
    return " ".join(parts)
