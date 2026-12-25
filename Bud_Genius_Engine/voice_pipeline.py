"""
Bud_Genius 2.0 — Streamlined Audio & Verbal Reasoning Pipeline
Fixes verbal inquiry failures & latency:
1. Lazy audio/COM imports so engine startup stays fast.
2. Hardware-adaptive microphone capture (handles native 44.1/48 kHz Windows audio devices
   smoothly, resamples to 16 kHz PCM16 WAV, normalizes quiet speech, supports instant
   click-to-stop early capture, and prevents _MIC_ACTIVE_LOCK deadlock with wake-word listener).
3. Gemini-First high-accuracy audio transcription (using verified sub-second Gemini Audio
   models via cached client) with offline SpeechRecognition fallback & transparent diagnostics.
4. Interruptible Windows SAPI / pyttsx3 speech synthesis with barge-in and auto-pruned voice_cache.
"""

import importlib.util
import os
import re
import threading
import time
from typing import Any, List, Optional, Tuple

try:
    from .model_router import (
        GENAI_AVAILABLE,
        VERIFIED_AUDIO_STT_MODELS,
        VERIFIED_MULTIMODAL_MODELS,
        classify_and_cooldown_error,
        get_cached_genai_client,
        get_ordered_candidate_models,
    )
except ImportError:
    from model_router import (
        GENAI_AVAILABLE,
        VERIFIED_AUDIO_STT_MODELS,
        VERIFIED_MULTIMODAL_MODELS,
        classify_and_cooldown_error,
        get_cached_genai_client,
        get_ordered_candidate_models,
    )

def _has_module_spec(mod_name: str) -> bool:
    try:
        return importlib.util.find_spec(mod_name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


# Lightweight spec probes (no heavy PortAudio/COM initialization at module import time)
AUDIO_ENGINE_AVAILABLE = all(
    _has_module_spec(mod)
    for mod in ("speech_recognition", "sounddevice", "soundfile", "pyttsx3")
)
WIN32_SAPI_AVAILABLE = all(
    _has_module_spec(mod)
    for mod in ("win32com.client", "pythoncom")
)

_TTS_LOCK = threading.Lock()
_TTS_GENERATION = 0
_TTS_STOP_EVENT = threading.Event()
_ACTIVE_SAPI_SPEAKER: Optional[Any] = None
_ACTIVE_PYTTSX3_ENGINE: Optional[Any] = None

_MIC_ACTIVE_LOCK = threading.Lock()
_MIC_STOP_EARLY_EVENT = threading.Event()
_MIC_REQUESTED_EVENT = threading.Event()
_LAST_VOICE_DIAGNOSTIC = ""

MAX_VOICE_CACHE_FILES = 10


def get_last_voice_diagnostic() -> str:
    return _LAST_VOICE_DIAGNOSTIC


def request_stop_microphone_capture() -> None:
    """Signals an active microphone VAD capture to stop immediately and submit captured audio."""
    _MIC_STOP_EARLY_EVENT.set()


def is_microphone_capturing() -> bool:
    return _MIC_ACTIVE_LOCK.locked()


def is_mic_requested() -> bool:
    """Thread-safe check returning True when push-to-talk microphone capture has requested exclusive stream access."""
    return _MIC_REQUESTED_EVENT.is_set()


def is_tts_speaking() -> bool:
    """Thread-safe check returning True when SAPI or pyttsx3 TTS playback is actively vocalizing."""
    with _TTS_LOCK:
        return (_ACTIVE_SAPI_SPEAKER is not None or _ACTIVE_PYTTSX3_ENGINE is not None)


def _voice_cache_dir() -> str:
    d = os.path.join(os.environ.get("LOCALAPPDATA", os.path.abspath(".")), "BudGenius", "voice_cache")
    os.makedirs(d, exist_ok=True)
    return d


def _prune_voice_cache(max_files: int = MAX_VOICE_CACHE_FILES) -> None:
    try:
        vdir = _voice_cache_dir()
        wavs = sorted(
            [os.path.join(vdir, f) for f in os.listdir(vdir) if f.lower().endswith(".wav")],
            key=lambda p: os.path.getmtime(p),
            reverse=True,
        )
        for old_p in wavs[max(1, max_files):]:
            try:
                os.remove(old_p)
            except OSError:
                pass
    except Exception:
        pass


def _sanitize_text_for_speech(text: str) -> str:
    """Normalizes Markdown, URLs, and code blocks into natural spoken prose."""
    if not text:
        return ""
    cleaned = re.sub(r"```.*?```", " Code block omitted from verbal speech. ", str(text), flags=re.DOTALL)
    cleaned = re.sub(r"https?://\S+", " ", cleaned)
    cleaned = re.sub(r"[✦•*_#`\[\]\|\~\>]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _resample_to_16k(audio_mono: Any, src_rate: int, target_rate: int = 16000) -> Any:
    import numpy as np
    if src_rate == target_rate or len(audio_mono) == 0:
        return audio_mono
    ratio = float(target_rate) / float(src_rate)
    out_len = max(1, int(round(len(audio_mono) * ratio)))
    x_old = np.linspace(0.0, 1.0, len(audio_mono), endpoint=False)
    x_new = np.linspace(0.0, 1.0, out_len, endpoint=False)
    return np.interp(x_new, x_old, audio_mono.reshape(-1)).astype(np.float32)


def record_microphone_sample(
    duration_seconds: float = 5.0,
    sample_rate: int = 16000,
    vad_enabled: bool = True,
    silence_timeout: float = 1.2,
    max_duration_seconds: float = 16.0,
    min_speech_seconds: float = 0.25,
) -> Tuple[Optional[bytes], Optional[str], str]:
    """Records microphone audio with hardware-adaptive sample rate, responsive VAD,
    manual click-to-stop support, and automatic gain normalization."""
    global _LAST_VOICE_DIAGNOSTIC
    if not AUDIO_ENGINE_AVAILABLE:
        _LAST_VOICE_DIAGNOSTIC = "Audio engine libraries not available (sounddevice/soundfile missing)."
        return None, None, _LAST_VOICE_DIAGNOSTIC

    # Signal AmbientWakeWordListener to yield the mic stream immediately
    _MIC_REQUESTED_EVENT.set()
    acquired = _MIC_ACTIVE_LOCK.acquire(timeout=0.6)
    if not acquired:
        _MIC_REQUESTED_EVENT.clear()
        _LAST_VOICE_DIAGNOSTIC = "Microphone capture is already active."
        return None, None, _LAST_VOICE_DIAGNOSTIC

    _MIC_STOP_EARLY_EVENT.clear()
    try:
        import numpy as np
        import sounddevice as sd
        import soundfile as sf

        data_dir = _voice_cache_dir()
        wav_path = os.path.join(data_dir, f"mic_sample_{int(time.time() * 1000)}.wav")

        base_dur = max(0.8, float(duration_seconds or 5.0))
        max_dur = max(base_dur, float(max_duration_seconds or 16.0))

        # Choose a hardware-compatible capture sample rate (16kHz preferred, fallback to device default)
        capture_rate = int(sample_rate or 16000)
        try:
            sd.check_input_settings(samplerate=capture_rate, channels=1, dtype="float32")
        except Exception:
            try:
                dev_info = sd.query_devices(kind="input")
                capture_rate = int(dev_info.get("default_samplerate") or 44100)
            except Exception:
                capture_rate = 44100

        chunk_sec = 0.08
        chunk_frames = max(160, int(capture_rate * chunk_sec))

        recording = None
        speech_detected = False

        if vad_enabled:
            try:
                pre_roll: List[Any] = []
                captured: List[Any] = []
                noise_samples: List[float] = []
                speech_time = 0.0
                silence_after_speech = 0.0
                total_time = 0.0
                threshold = 0.008

                with sd.InputStream(
                    samplerate=capture_rate,
                    channels=1,
                    dtype="float32",
                    blocksize=chunk_frames,
                ) as stream:
                    while total_time < max_dur and not _MIC_STOP_EARLY_EVENT.is_set():
                        data, _overflow = stream.read(chunk_frames)
                        chunk = data.copy()
                        total_time += chunk_sec
                        rms = float(np.sqrt(np.mean(np.square(chunk))))

                        # Fast 0.24s ambient noise-floor calibration
                        if total_time <= 0.24 and not speech_detected:
                            noise_samples.append(rms)
                            avg_noise = sum(noise_samples) / len(noise_samples)
                            threshold = max(0.005, min(0.05, avg_noise * 2.2))
                            pre_roll.append(chunk)
                            if len(pre_roll) > 6:
                                pre_roll.pop(0)
                            continue

                        if rms >= threshold:
                            if not speech_detected:
                                speech_detected = True
                                captured.extend(pre_roll)
                                pre_roll.clear()
                            speech_time += chunk_sec
                            silence_after_speech = 0.0
                            captured.append(chunk)
                        else:
                            if speech_detected:
                                silence_after_speech += chunk_sec
                                captured.append(chunk)
                                if speech_time >= min_speech_seconds and silence_after_speech >= silence_timeout:
                                    break
                            else:
                                pre_roll.append(chunk)
                                if len(pre_roll) > 8:
                                    pre_roll.pop(0)
                                if total_time >= base_dur:
                                    break

                if captured:
                    recording = np.concatenate(captured, axis=0)
                elif pre_roll:
                    recording = np.concatenate(pre_roll, axis=0)
            except Exception as vad_exc:
                _LAST_VOICE_DIAGNOSTIC = f"VAD stream fallback: {vad_exc}"
                recording = None

        if recording is None:
            recording = sd.rec(int(base_dur * capture_rate), samplerate=capture_rate, channels=1, dtype="float32")
            sd.wait()
            peak_rms = float(np.sqrt(np.mean(np.square(recording))))
            speech_detected = peak_rms >= 0.004

        mono = recording.reshape(-1).astype(np.float32)
        if capture_rate != 16000:
            mono = _resample_to_16k(mono, capture_rate, 16000)

        # Gentle automatic gain normalization for quiet microphones (without amplifying dead silence)
        peak = float(np.max(np.abs(mono))) if len(mono) > 0 else 0.0
        if 0.003 < peak < 0.35:
            gain = min(8.0, 0.75 / peak)
            mono = np.clip(mono * gain, -1.0, 1.0)

        actual_dur = len(mono) / 16000.0
        recording_int16 = (np.clip(mono, -1.0, 1.0) * 32767).astype(np.int16)
        sf.write(wav_path, recording_int16, 16000, subtype="PCM_16")
        with open(wav_path, "rb") as f:
            raw_bytes = f.read()

        _prune_voice_cache()
        vad_note = "speech detected" if speech_detected else "ambient/quiet sample"
        _LAST_VOICE_DIAGNOSTIC = f"Captured {actual_dur:.1f}s ({vad_note}, peak={peak:.3f})"
        return raw_bytes, wav_path, f"Captured {actual_dur:.1f}s microphone audio sample ({vad_note}, {len(raw_bytes)} bytes) to {wav_path}"
    except Exception as e:
        _LAST_VOICE_DIAGNOSTIC = f"Microphone recording failed: {e}"
        return None, None, _LAST_VOICE_DIAGNOSTIC
    finally:
        _MIC_REQUESTED_EVENT.clear()
        _MIC_STOP_EARLY_EVENT.clear()
        try:
            _MIC_ACTIVE_LOCK.release()
        except RuntimeError:
            pass


def transcribe_audio_sample(audio_path: str, api_key: Optional[str] = None) -> str:
    """High-accuracy Gemini-First audio transcription with offline SpeechRecognition fallback."""
    global _LAST_VOICE_DIAGNOSTIC
    if not audio_path or not os.path.exists(audio_path):
        _LAST_VOICE_DIAGNOSTIC = "Audio file missing."
        return ""

    # Resolve key lazily if caller didn't pass one
    key = api_key
    if not key:
        try:
            from .Bud_Genius_Engine import resolve_gemini_api_key
            key = resolve_gemini_api_key()
        except Exception:
            key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")

    # 1. Primary: Verified fast Gemini Multimodal Audio STT (dramatically higher accuracy & lower latency than legacy Google Web Speech)
    if GENAI_AVAILABLE and key:
        try:
            from google.genai import types
            client = get_cached_genai_client(key, timeout_ms=10000, max_attempts=1)
            if client is not None:
                with open(audio_path, "rb") as f:
                    data = f.read()
                part = types.Part.from_bytes(data=data, mime_type="audio/wav")
                candidates = get_ordered_candidate_models(
                    primary_model=VERIFIED_AUDIO_STT_MODELS[0],
                    fallback_pool=VERIFIED_AUDIO_STT_MODELS,
                    rescue_models=("gemini-4-hydrogen", "gemini-4-neon", "gemini-3.5-flash-lite"),
                )
                for m in candidates:
                    try:
                        # Empirically verified on v1beta: gemini-3.5-transcribe supports generateContent
                        # strictly for audio-only transcription payloads (no tools/thinking/system configs).
                        if "transcribe" in m.lower():
                            stt_contents = [part, "Transcribe the exact spoken words verbatim."]
                        else:
                            stt_contents = [
                                part,
                                "Transcribe the exact spoken words in this audio clip accurately. "
                                "If there is only silence or background noise with no human speech, return an empty string. "
                                "Output ONLY the verbatim transcript without quotes or commentary.",
                            ]
                        resp = client.models.generate_content(
                            model=m,
                            contents=stt_contents,
                        )
                        if resp is not None:
                            raw_txt = getattr(resp, "text", None) or ""
                            cleaned = raw_txt.strip().strip("\"'")
                            if cleaned and cleaned.lower() not in {"empty", "none", "[silence]", "(silence)", "silence", "no speech", "n/a"}:
                                _LAST_VOICE_DIAGNOSTIC = f"Transcribed via {m}"
                                return cleaned
                            _LAST_VOICE_DIAGNOSTIC = f"{m} detected silence"
                            return ""
                    except Exception as exc:
                        is_auth_fatal, msg = classify_and_cooldown_error(m, exc)
                        _LAST_VOICE_DIAGNOSTIC = f"STT error ({msg[:100]})"
                        if is_auth_fatal:
                            break
                        continue
        except Exception as exc:
            _LAST_VOICE_DIAGNOSTIC = f"Gemini STT unavailable: {exc}"

    # 2. Secondary fallback: SpeechRecognition library
    if AUDIO_ENGINE_AVAILABLE:
        try:
            import speech_recognition as sr
            r = sr.Recognizer()
            r.energy_threshold = 200
            r.dynamic_energy_threshold = True
            with sr.AudioFile(audio_path) as source:
                audio_data = r.record(source)
            text = r.recognize_google(audio_data)
            if text and text.strip():
                _LAST_VOICE_DIAGNOSTIC = "Transcribed via SpeechRecognition fallback"
                return text.strip()
        except Exception as exc:
            _LAST_VOICE_DIAGNOSTIC = f"SpeechRecognition fallback failed: {exc}"

    return ""


def _map_wpm_to_sapi_rate(rate_wpm: int) -> int:
    try:
        wpm = int(rate_wpm)
    except Exception:
        wpm = 185
    return max(-10, min(10, int(round((wpm - 180) / 15.0))))


def stop_voice_speech() -> bool:
    """Immediately halts any ongoing TTS playback across SAPI & pyttsx3 cleanly on owning threads."""
    global _TTS_GENERATION, _ACTIVE_SAPI_SPEAKER, _ACTIVE_PYTTSX3_ENGINE
    with _TTS_LOCK:
        _TTS_GENERATION += 1
        _TTS_STOP_EVENT.set()
        has_active_sapi = _ACTIVE_SAPI_SPEAKER is not None
        active_pyttsx3 = _ACTIVE_PYTTSX3_ENGINE

    if active_pyttsx3 is not None:
        try:
            active_pyttsx3.stop()
        except Exception:
            pass
    return bool(has_active_sapi or active_pyttsx3 is not None or WIN32_SAPI_AVAILABLE)


def synthesize_voice_speech(
    text: str,
    voice_index: int = 0,
    rate: int = 185,
    **kwargs: Any,
) -> bool:
    """Synthesizes and speaks text out loud asynchronously via Windows SAPI or pyttsx3 with barge-in."""
    global _TTS_GENERATION, _ACTIVE_SAPI_SPEAKER, _ACTIVE_PYTTSX3_ENGINE
    on_finished_callback = kwargs.get("on_finished_callback")
    on_cancelled_callback = kwargs.get("on_cancelled_callback")
    clean_text = _sanitize_text_for_speech(text)

    if not clean_text:
        if callable(on_finished_callback):
            threading.Thread(target=lambda: on_finished_callback(), daemon=True).start()
        return False

    # Cap overly long spoken dumps (e.g., 40 KB skill directory) so voice remains crisp and usable
    if len(clean_text) > 1400:
        clean_text = clean_text[:1350].rsplit(" ", 1)[0] + ". Full details are displayed on screen."

    stop_voice_speech()

    with _TTS_LOCK:
        _TTS_GENERATION += 1
        my_gen = _TTS_GENERATION
        _TTS_STOP_EVENT.clear()

    def _speak_worker():
        global _ACTIVE_SAPI_SPEAKER, _ACTIVE_PYTTSX3_ENGINE
        pythoncom = None
        win32_client = None
        if WIN32_SAPI_AVAILABLE:
            try:
                import pythoncom as _pc
                import win32com.client as _w32
                pythoncom = _pc
                win32_client = _w32
                pythoncom.CoInitialize()
            except Exception:
                pythoncom = None
                win32_client = None

        spoken = False
        cancelled = False
        if win32_client is not None:
            speaker = None
            try:
                speaker = win32_client.Dispatch("SAPI.SpVoice")
                with _TTS_LOCK:
                    if _TTS_GENERATION != my_gen or _TTS_STOP_EVENT.is_set():
                        cancelled = True
                    else:
                        _ACTIVE_SAPI_SPEAKER = speaker
                if not cancelled:
                    voices = speaker.GetVoices()
                    if voices and 0 <= voice_index < voices.Count:
                        speaker.Voice = voices.Item(voice_index)
                    speaker.Rate = _map_wpm_to_sapi_rate(rate)
                    speaker.Speak(clean_text, 1)  # SVSFlagsAsync
                    while True:
                        with _TTS_LOCK:
                            if _TTS_GENERATION != my_gen or _TTS_STOP_EVENT.is_set():
                                cancelled = True
                                try:
                                    speaker.Speak("", 2)  # SVSFPurgeBeforeSpeak
                                    speaker.Skip("Sentence", 10000)
                                except Exception:
                                    pass
                                break
                        try:
                            if speaker.WaitUntilDone(40):
                                break
                        except Exception:
                            break
                    spoken = not cancelled
            except Exception:
                spoken = False
            finally:
                with _TTS_LOCK:
                    if _ACTIVE_SAPI_SPEAKER is speaker:
                        _ACTIVE_SAPI_SPEAKER = None

        if not spoken and not cancelled and AUDIO_ENGINE_AVAILABLE:
            eng = None
            try:
                import pyttsx3
                eng = pyttsx3.init()
                with _TTS_LOCK:
                    if _TTS_GENERATION != my_gen or _TTS_STOP_EVENT.is_set():
                        cancelled = True
                    else:
                        _ACTIVE_PYTTSX3_ENGINE = eng
                if not cancelled:
                    voices = eng.getProperty("voices")
                    if voices and 0 <= voice_index < len(voices):
                        eng.setProperty("voice", voices[voice_index].id)
                    eng.setProperty("rate", rate)
                    eng.say(clean_text)
                    eng.runAndWait()
                    with _TTS_LOCK:
                        cancelled = (_TTS_GENERATION != my_gen or _TTS_STOP_EVENT.is_set())
                    spoken = not cancelled
            except Exception:
                pass
            finally:
                with _TTS_LOCK:
                    if _ACTIVE_PYTTSX3_ENGINE is eng:
                        _ACTIVE_PYTTSX3_ENGINE = None

        if pythoncom is not None:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass

        with _TTS_LOCK:
            was_cancelled = cancelled or (_TTS_GENERATION != my_gen) or _TTS_STOP_EVENT.is_set()
            still_current = not was_cancelled

        if still_current and callable(on_finished_callback):
            try:
                on_finished_callback()
            except Exception:
                pass
        elif was_cancelled and callable(on_cancelled_callback):
            try:
                on_cancelled_callback()
            except Exception:
                pass

    threading.Thread(target=_speak_worker, daemon=True, name=f"BudGeniusTTS-{my_gen}").start()
    return True


def audio_voice_reasoning_pipeline(
    audio_bytes: Optional[bytes] = None,
    audio_path: Optional[str] = None,
    prompt: Optional[str] = None,
) -> str:
    """Performs end-to-end multimodal audio reasoning via verified fast Gemini Audio models."""
    transcript = ""
    if audio_path and os.path.exists(audio_path):
        transcript = transcribe_audio_sample(audio_path)

    key = None
    try:
        from .Bud_Genius_Engine import resolve_gemini_api_key
        key = resolve_gemini_api_key()
    except Exception:
        key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")

    if GENAI_AVAILABLE and key:
        try:
            from google.genai import types
            client = get_cached_genai_client(key, timeout_ms=15000, max_attempts=1)
            if client is not None:
                parts: List[Any] = []
                if audio_bytes:
                    parts.append(types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav"))
                elif audio_path and os.path.exists(audio_path):
                    with open(audio_path, "rb") as f:
                        parts.append(types.Part.from_bytes(data=f.read(), mime_type="audio/wav"))

                user_text = prompt or "Transcribe, interpret acoustic tone and intent, and formulate a direct response to this audio."
                if transcript:
                    user_text += f'\n(Transcript: "{transcript}")'
                parts.append(types.Part.from_text(text=user_text))

                for m in get_ordered_candidate_models(VERIFIED_MULTIMODAL_MODELS[0], VERIFIED_MULTIMODAL_MODELS):
                    if "transcribe" in m.lower():
                        continue
                    try:
                        resp = client.models.generate_content(
                            model=m,
                            contents=parts,
                            config=types.GenerateContentConfig(
                                system_instruction=(
                                    "You are Bud_Genius, an autonomous AI assistant with native audio perception. "
                                    "Answer the spoken inquiry directly and accurately. DO NOT SHOW YOUR WORK."
                                )
                            ),
                        )
                        if resp and getattr(resp, "text", None):
                            return (
                                f"🎙️ Audio Reasoning Assessment:\n"
                                f"• Transcript: {transcript or '[Acoustic token analysis]'}\n"
                                f"• Analysis & Synthesis:\n{resp.text.strip()}"
                            )
                    except Exception as exc:
                        is_auth_fatal, _ = classify_and_cooldown_error(m, exc)
                        if is_auth_fatal:
                            break
                        continue
        except Exception as e:
            return f"Audio reasoning analysis encountered an error: {e}"

    if transcript:
        return f'🎙️ Audio Transcript: "{transcript}"\nReasoning: Audio ingested. Ready for query directive.'
    return "Audio captured. Audio reasoning pipeline ready."
