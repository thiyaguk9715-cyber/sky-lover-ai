"""Original procedural stereo instrumental music composer for Sky Lover AI.

Generates warm, expressive, watermark-free, royalty-free stereo WAV music tracks
using NumPy/SciPy physical-inspired synthesis (piano, flute, violin, ambient
cinematic, rain & ocean ambience) and supports locally stored licensed music.
"""
from __future__ import annotations

import math
import wave
from pathlib import Path
from typing import Optional

import numpy as np
from scipy.signal import butter, lfilter

from . import config
from .schemas import MusicCategory

SR = config.AUDIO_SAMPLE_RATE


def _midi_to_hz(note: int) -> float:
    return 440.0 * (2.0 ** ((note - 69) / 12.0))


def _lowpass(sig: np.ndarray, cutoff: float, order: int = 2) -> np.ndarray:
    b, a = butter(order, min(0.95, cutoff / (SR * 0.5)), btype="low")
    return lfilter(b, a, sig)


def _highpass(sig: np.ndarray, cutoff: float, order: int = 2) -> np.ndarray:
    b, a = butter(order, max(0.001, cutoff / (SR * 0.5)), btype="high")
    return lfilter(b, a, sig)


def _add_stereo_reverb(left: np.ndarray, right: np.ndarray, wet: float = 0.42) -> tuple[np.ndarray, np.ndarray]:
    """Lush, gentle velvet-hall multitap delay reverb optimized for low memory."""
    out_l = left.copy()
    out_r = right.copy()
    taps = [
        (0.071, 0.24), (0.119, 0.19), (0.173, 0.16), (0.241, 0.13),
        (0.317, 0.10), (0.419, 0.08), (0.547, 0.06), (0.713, 0.04),
    ]
    for delay_s, gain in taps:
        d = int(delay_s * SR)
        if d >= len(left):
            continue
        out_l[d:] += right[:-d] * gain * wet
        out_r[d:] += left[:-d] * gain * wet
    # Soft warm tail filtering
    out_l = _lowpass(out_l, 5200.0, order=2)
    out_r = _lowpass(out_r, 5200.0, order=2)
    return out_l, out_r


def _place_note(buf_l: np.ndarray, buf_r: np.ndarray, note_audio: np.ndarray, start_s: float, pan: float = 0.0) -> None:
    i0 = int(start_s * SR)
    if i0 >= len(buf_l):
        return
    n = min(len(note_audio), len(buf_l) - i0)
    gl = math.sqrt(0.5 * (1.0 - max(-0.8, min(0.8, pan))))
    gr = math.sqrt(0.5 * (1.0 + max(-0.8, min(0.8, pan))))
    buf_l[i0:i0 + n] += note_audio[:n] * gl
    buf_r[i0:i0 + n] += note_audio[:n] * gr


def _felt_piano_note(freq: float, dur_s: float, velocity: float = 0.6) -> np.ndarray:
    """Warm felt-piano voice with subtle inharmonicity and soft hammer attack."""
    n = int(dur_s * SR)
    t = np.arange(n, dtype=np.float32) / SR
    # Soft felt attack (no harsh metallic click)
    attack = 1.0 - np.exp(-t / 0.014)
    # Inharmonic string partials decaying naturally (higher partials decay faster)
    sig = np.zeros(n, dtype=np.float32)
    partials = [(1.0, 1.0, 1.45), (2.001, 0.34, 2.3), (3.004, 0.14, 3.6), (4.009, 0.06, 5.1)]
    for mult, amp, decay in partials:
        f = freq * mult
        if f >= SR * 0.45:
            continue
        sig += amp * np.sin(2.0 * np.pi * f * t) * np.exp(-t * decay)
    # Tiny warm hammer thump filtered low
    thump = np.exp(-t * 48.0) * np.sin(2.0 * np.pi * min(190.0, freq * 0.5) * t) * 0.08
    voice = (sig + thump) * attack * velocity
    # Smooth release fade
    fade = min(n, int(0.08 * SR))
    if fade > 0:
        voice[-fade:] *= np.linspace(1.0, 0.0, fade)
    return _lowpass(voice, 2900.0 + velocity * 1200.0, order=2).astype(np.float32)


def _soft_flute_note(freq: float, dur_s: float, velocity: float = 0.45) -> np.ndarray:
    n = int(dur_s * SR)
    t = np.arange(n, dtype=np.float32) / SR
    vib = 1.0 + 0.0055 * np.sin(2.0 * np.pi * 5.1 * t) * np.clip((t - 0.18) / 0.4, 0.0, 1.0)
    phase = 2.0 * np.pi * np.cumsum(freq * vib) / SR
    tone = 0.8 * np.sin(phase) + 0.18 * np.sin(2.0 * phase) + 0.06 * np.sin(3.0 * phase)
    rng = np.random.default_rng(int(freq * 10))
    breath = _highpass(_lowpass(rng.standard_normal(n).astype(np.float32), 2800.0), 900.0) * 0.045
    env = np.clip(t / 0.18, 0.0, 1.0) * np.clip((dur_s - t) / 0.25, 0.0, 1.0)
    return ((tone + breath) * env * velocity).astype(np.float32)


def _sad_violin_note(freq: float, dur_s: float, velocity: float = 0.4) -> np.ndarray:
    n = int(dur_s * SR)
    t = np.arange(n, dtype=np.float32) / SR
    vib = 1.0 + 0.007 * np.sin(2.0 * np.pi * 5.4 * t) * np.clip((t - 0.22) / 0.45, 0.0, 1.0)
    phase = 2.0 * np.pi * np.cumsum(freq * vib) / SR
    sig = np.zeros(n, dtype=np.float32)
    for k, amp in [(1, 0.72), (2, 0.36), (3, 0.22), (4, 0.12), (5, 0.06)]:
        sig += amp * np.sin(k * phase)
    env = np.clip(t / 0.38, 0.0, 1.0) * np.clip((dur_s - t) / 0.45, 0.0, 1.0)
    return _lowpass(sig * env * velocity, 2600.0, order=2).astype(np.float32)


def _warm_pad_chord(freqs: list[float], dur_s: float, amp: float = 0.12) -> tuple[np.ndarray, np.ndarray]:
    n = int(dur_s * SR)
    t = np.arange(n, dtype=np.float32) / SR
    env = np.clip(t / 1.2, 0.0, 1.0) * np.clip((dur_s - t) / 1.4, 0.0, 1.0)
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)
    for idx, f in enumerate(freqs):
        # Gentle stereo detuning for lush cinematic warmth
        left += np.sin(2.0 * np.pi * (f * 0.9985) * t + idx) + 0.25 * np.sin(2.0 * np.pi * (f * 2.001) * t)
        right += np.sin(2.0 * np.pi * (f * 1.0015) * t + idx * 0.7) + 0.25 * np.sin(2.0 * np.pi * (f * 1.999) * t)
    scale = amp / max(1, len(freqs))
    left = _lowpass(left * env * scale, 1100.0, order=2).astype(np.float32)
    right = _lowpass(right * env * scale, 1100.0, order=2).astype(np.float32)
    return left, right


def _rain_ocean_bed(dur_s: float, rain_gain: float = 0.09, ocean_gain: float = 0.14) -> tuple[np.ndarray, np.ndarray]:
    n = int(dur_s * SR)
    t = np.arange(n, dtype=np.float32) / SR
    rng = np.random.default_rng(77)
    nl = _lowpass(rng.standard_normal(n).astype(np.float32), 2400.0)
    nr = _lowpass(rng.standard_normal(n).astype(np.float32), 2400.0)
    # Soft gentle ocean swell LFO
    swell_l = 0.45 + 0.55 * (0.5 + 0.5 * np.sin(2.0 * np.pi * 0.11 * t))
    swell_r = 0.45 + 0.55 * (0.5 + 0.5 * np.sin(2.0 * np.pi * 0.11 * t + 0.6))
    ocean_l = _lowpass(nl, 520.0) * swell_l * ocean_gain
    ocean_r = _lowpass(nr, 520.0) * swell_r * ocean_gain
    rain_l = _highpass(_lowpass(rng.standard_normal(n).astype(np.float32), 5500.0), 1100.0) * rain_gain * 0.45
    rain_r = _highpass(_lowpass(rng.standard_normal(n).astype(np.float32), 5500.0), 1100.0) * rain_gain * 0.45
    return (ocean_l + rain_l).astype(np.float32), (ocean_r + rain_r).astype(np.float32)


def generate_background_music(
    output_wav: Path,
    category: MusicCategory = "Emotional piano",
    duration_sec: float = 20.0,
    custom_music_file: Optional[str] = None,
) -> dict:
    """Generate an original stereo WAV instrumental track or use a local licensed track."""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    if custom_music_file:
        candidate = (config.MUSIC_DIR / Path(custom_music_file).name).resolve()
        if candidate.exists() and str(candidate).startswith(str(config.MUSIC_DIR.resolve())):
            import subprocess
            subprocess.run(
                [
                    "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(candidate),
                    "-t", f"{duration_sec:.2f}",
                    "-ar", str(SR), "-ac", "2", str(output_wav),
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            return {"path": str(output_wav), "provider_used": "local_music_library", "track_name": candidate.name}

    total_n = int((duration_sec + 1.2) * SR)
    buf_l = np.zeros(total_n, dtype=np.float32)
    buf_r = np.zeros(total_n, dtype=np.float32)

    # Poignant nocturnal progression: Am - Fmaj7 - Cmaj7 - G6 (classic emotional ballad)
    chords = [
        [45, 52, 57, 60, 64],  # Am
        [41, 48, 53, 57, 64],  # Fmaj7
        [48, 55, 60, 64, 71],  # Cmaj7
        [43, 50, 55, 59, 64],  # G6
    ]
    melodies = [
        [(0.4, 72, 2.2), (2.2, 71, 1.6), (3.6, 69, 2.0)],
        [(0.3, 69, 2.0), (2.0, 67, 1.8), (3.4, 64, 2.2)],
        [(0.5, 67, 2.2), (2.3, 71, 1.5), (3.6, 72, 2.0)],
        [(0.4, 71, 2.0), (2.2, 69, 1.6), (3.5, 67, 2.3)],
    ]
    bar_s = 5.0
    n_bars = int(math.ceil((duration_sec + 0.5) / bar_s))

    if category == "Emotional piano":
        for bar in range(n_bars):
            t0 = bar * bar_s
            chord = chords[bar % len(chords)]
            # Soft warm pad far underneath for dreamy moonlight fullness
            pl, pr = _warm_pad_chord([_midi_to_hz(chord[0]), _midi_to_hz(chord[2])], bar_s + 0.8, amp=0.06)
            i0 = int(t0 * SR)
            m = min(len(pl), total_n - i0)
            if m > 0:
                buf_l[i0:i0 + m] += pl[:m]
                buf_r[i0:i0 + m] += pr[:m]
            # Flowing broken felt-piano arpeggio
            arp_offsets = [0.0, 0.55, 1.15, 1.75, 2.45, 3.10, 3.85]
            arp_idx = [0, 1, 2, 3, 4, 2, 3]
            for off, ni in zip(arp_offsets, arp_idx):
                if t0 + off >= duration_sec:
                    break
                vel = 0.28 + (0.08 if ni in (0, 4) else 0.0)
                pan = -0.35 + (ni / 4.0) * 0.7
                _place_note(buf_l, buf_r, _felt_piano_note(_midi_to_hz(chord[ni]), 3.8, vel), t0 + off, pan)
            # Singing upper melody line
            for off, midi_n, ndur in melodies[bar % len(melodies)]:
                if t0 + off >= duration_sec - 0.3:
                    break
                _place_note(buf_l, buf_r, _felt_piano_note(_midi_to_hz(midi_n), ndur + 1.4, 0.44), t0 + off, 0.12)
        buf_l, buf_r = _add_stereo_reverb(buf_l, buf_r, wet=0.52)

    elif category == "Romantic flute":
        for bar in range(n_bars):
            t0 = bar * bar_s
            chord = chords[bar % len(chords)]
            pl, pr = _warm_pad_chord([_midi_to_hz(chord[0]), _midi_to_hz(chord[2]), _midi_to_hz(chord[3])], bar_s + 0.8, amp=0.11)
            i0 = int(t0 * SR)
            m = min(len(pl), total_n - i0)
            if m > 0:
                buf_l[i0:i0 + m] += pl[:m]
                buf_r[i0:i0 + m] += pr[:m]
            for off, midi_n, ndur in melodies[bar % len(melodies)]:
                if t0 + off >= duration_sec - 0.2:
                    break
                _place_note(buf_l, buf_r, _soft_flute_note(_midi_to_hz(midi_n), ndur, 0.38), t0 + off, 0.08)
        buf_l, buf_r = _add_stereo_reverb(buf_l, buf_r, wet=0.55)

    elif category == "Sad violin":
        for bar in range(n_bars):
            t0 = bar * bar_s
            chord = chords[bar % len(chords)]
            pl, pr = _warm_pad_chord([_midi_to_hz(chord[0] - 12), _midi_to_hz(chord[0]), _midi_to_hz(chord[2])], bar_s + 0.8, amp=0.14)
            i0 = int(t0 * SR)
            m = min(len(pl), total_n - i0)
            if m > 0:
                buf_l[i0:i0 + m] += pl[:m]
                buf_r[i0:i0 + m] += pr[:m]
            for off, midi_n, ndur in melodies[bar % len(melodies)]:
                if t0 + off >= duration_sec - 0.2:
                    break
                _place_note(buf_l, buf_r, _sad_violin_note(_midi_to_hz(midi_n), ndur + 0.4, 0.34), t0 + off, -0.06)
        buf_l, buf_r = _add_stereo_reverb(buf_l, buf_r, wet=0.58)

    elif category == "Ambient cinematic":
        for bar in range(n_bars):
            t0 = bar * bar_s
            chord = chords[bar % len(chords)]
            pl, pr = _warm_pad_chord([_midi_to_hz(n) for n in chord], bar_s + 1.1, amp=0.22)
            i0 = int(t0 * SR)
            m = min(len(pl), total_n - i0)
            if m > 0:
                buf_l[i0:i0 + m] += pl[:m]
                buf_r[i0:i0 + m] += pr[:m]
            # High twinkling harmonics
            _place_note(buf_l, buf_r, _felt_piano_note(_midi_to_hz(chord[-1] + 12), 4.2, 0.2), t0 + 0.8, -0.35)
            _place_note(buf_l, buf_r, _felt_piano_note(_midi_to_hz(chord[3] + 12), 3.6, 0.16), t0 + 2.8, 0.35)
        buf_l, buf_r = _add_stereo_reverb(buf_l, buf_r, wet=0.62)

    elif category == "Piano, strings and ocean":
        # Gentle nocturnal ocean surf far underneath so voice stays crystal clear
        rl, rr = _rain_ocean_bed(duration_sec + 1.2, rain_gain=0.0, ocean_gain=0.14)
        buf_l += rl
        buf_r += rr
        for bar in range(n_bars):
            t0 = bar * bar_s
            chord = chords[bar % len(chords)]
            # Warm low cello + soft romantic string ensemble swells
            pl, pr = _warm_pad_chord([_midi_to_hz(chord[0] - 12), _midi_to_hz(chord[0]), _midi_to_hz(chord[2]), _midi_to_hz(chord[3])], bar_s + 1.2, amp=0.16)
            i0 = int(t0 * SR)
            m = min(len(pl), total_n - i0)
            if m > 0:
                buf_l[i0:i0 + m] += pl[:m]
                buf_r[i0:i0 + m] += pr[:m]
            # Soft expressive bowed upper string counter-line
            _place_note(buf_l, buf_r, _sad_violin_note(_midi_to_hz(chord[-1]), bar_s * 0.9, 0.14), t0 + 0.5, -0.25)
            # Tender felt-piano broken arpeggios
            arp_offsets = [0.0, 0.65, 1.35, 2.05, 2.85, 3.65, 4.30]
            arp_idx = [0, 1, 2, 3, 4, 3, 2]
            for off, ni in zip(arp_offsets, arp_idx):
                if t0 + off >= duration_sec:
                    break
                vel = 0.27 + (0.07 if ni in (0, 4) else 0.0)
                pan = -0.30 + (ni / 4.0) * 0.60
                _place_note(buf_l, buf_r, _felt_piano_note(_midi_to_hz(chord[ni]), 4.2, vel), t0 + off, pan)
            # Intimate lyrical piano melody
            for off, midi_n, ndur in melodies[bar % len(melodies)]:
                if t0 + off >= duration_sec - 0.3:
                    break
                _place_note(buf_l, buf_r, _felt_piano_note(_midi_to_hz(midi_n), ndur + 1.8, 0.42), t0 + off, 0.10)
        buf_l, buf_r = _add_stereo_reverb(buf_l, buf_r, wet=0.58)

    else:  # Rain and ocean ambience + delicate distant piano notes
        rl, rr = _rain_ocean_bed(duration_sec + 1.2, rain_gain=0.14, ocean_gain=0.20)
        buf_l += rl
        buf_r += rr
        for bar in range(n_bars):
            t0 = bar * bar_s
            chord = chords[bar % len(chords)]
            _place_note(buf_l, buf_r, _felt_piano_note(_midi_to_hz(chord[2]), 4.0, 0.18), t0 + 0.6, -0.2)
            _place_note(buf_l, buf_r, _felt_piano_note(_midi_to_hz(chord[4]), 3.8, 0.15), t0 + 2.7, 0.2)
        buf_l, buf_r = _add_stereo_reverb(buf_l, buf_r, wet=0.45)

    # Trim to exact duration, smooth fade in/out, gentle peak normalization (-3 dBFS)
    exact_n = int(duration_sec * SR)
    buf_l = buf_l[:exact_n]
    buf_r = buf_r[:exact_n]
    fi = min(exact_n, int(1.0 * SR))
    fo = min(exact_n, int(1.8 * SR))
    buf_l[:fi] *= np.linspace(0.0, 1.0, fi)
    buf_r[:fi] *= np.linspace(0.0, 1.0, fi)
    buf_l[-fo:] *= np.linspace(1.0, 0.0, fo)
    buf_r[-fo:] *= np.linspace(1.0, 0.0, fo)

    peak = float(max(np.max(np.abs(buf_l)), np.max(np.abs(buf_r)), 1e-6))
    gain = 0.72 / peak
    stereo = np.stack([buf_l * gain, buf_r * gain], axis=1)
    pcm = np.clip(stereo * 32767.0, -32767, 32767).astype(np.int16)

    with wave.open(str(output_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    return {
        "path": str(output_wav),
        "provider_used": "procedural_composer",
        "track_name": f"Original {category} (Sky Lover AI)",
    }
