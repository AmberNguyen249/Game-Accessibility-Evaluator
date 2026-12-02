"""Measure PCM audio and evaluate contextual audio accessibility observations."""
from __future__ import annotations

import math
import re
import wave
from pathlib import Path

import numpy as np

from .common import observation, boolean


class AudioAnalyzer:
    MAX_SECONDS = 60

    @staticmethod
    def _samples(raw, width):
        if width == 1:
            return (np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128) / 128
        if width == 2:
            return np.frombuffer(raw, dtype='<i2').astype(np.float64) / 32768
        if width == 3:
            b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
            values = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
            values = (values ^ 0x800000) - 0x800000
            return values.astype(np.float64) / 8388608
        if width == 4:
            return np.frombuffer(raw, dtype='<i4').astype(np.float64) / 2147483648
        raise ValueError('Unsupported PCM sample width.')

    @staticmethod
    def _dbfs(value):
        # A silent recording has no finite dBFS level. JSON null is explicit.
        return round(20 * math.log10(value), 2) if value > 0 else None

    def analyze_volume(self, path):
        """Measure the first 60 seconds of uncompressed PCM WAV in 1s chunks."""
        total = 0
        energy = 0.0
        peak = 0.0
        clipped = 0
        loudest = -1.0
        loudest_time = 0.0
        with wave.open(str(path), 'rb') as audio:
            rate, channels, width, frames = (audio.getframerate(), audio.getnchannels(),
                                             audio.getsampwidth(), audio.getnframes())
            if not (0 < rate <= 192000 and 0 < channels <= 8 and frames > 0):
                raise ValueError('Unsupported sample rate, channel count, or empty WAV.')
            if width not in (1, 2, 3, 4):
                raise ValueError('Unsupported PCM sample width.')
            limit = min(frames, rate * self.MAX_SECONDS)
            offset = 0
            while offset < limit:
                requested = min(rate, limit - offset)
                raw = audio.readframes(requested)
                if len(raw) != requested * channels * width:
                    raise ValueError('Truncated WAV data.')
                samples = self._samples(raw, width)
                power = float(np.dot(samples, samples))
                rms = math.sqrt(power / samples.size)
                if rms > loudest:
                    loudest, loudest_time = rms, offset / rate
                energy += power
                total += samples.size
                peak = max(peak, float(np.max(np.abs(samples))))
                # Count samples at either digital full-scale endpoint.
                clipped += int(np.count_nonzero((samples <= -1) | (samples >= 1 - 2 ** (1 - width * 8))))
                offset += requested
        return {'duration_seconds': round(frames / rate, 3),
                'seconds_analyzed': round(limit / rate, 3), 'sample_rate_hz': rate,
                'channels': channels, 'rms_dbfs': self._dbfs(math.sqrt(energy / total)),
                'peak_dbfs': self._dbfs(peak), 'full_scale_percent': round(100 * clipped / total, 4),
                'loudest_window_start_seconds': round(loudest_time, 3),
                'truncated_analysis': limit < frames}

    @staticmethod
    def _timestamp(value):
        # SRT HH:MM:SS,mmm and WebVTT [HH:]MM:SS.mmm
        match = re.fullmatch(r'(?:(\d{2,}):)?([0-5]\d):([0-5]\d)[,.](\d{3})', value)
        if not match:
            return None
        h, m, s, ms = match.groups()
        return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000

    def analyze_captions(self, path):
        """Count valid non-empty timed cues, not proof of in-game caption coverage."""
        path = Path(path)
        text = path.read_text(encoding='utf-8-sig')
        suffix = path.suffix.lower()
        if suffix == '.txt':
            return {'format': 'txt', 'word_count': len(text.split()), 'caption_cue_count': None}
        if suffix not in ('.srt', '.vtt'):
            raise ValueError('Expected TXT, SRT or VTT.')
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        if suffix == '.vtt' and not re.match(r'^WEBVTT(?:[ \t][^\n]*)?(?:\n|$)', text):
            raise ValueError('Missing WEBVTT header.')
        cues, invalid = [], 0
        for block in re.split(r'\n[ \t]*\n', text.strip()):
            lines = block.splitlines()
            if not lines or lines[0].startswith(('WEBVTT', 'NOTE', 'STYLE', 'REGION')) and suffix == '.vtt':
                continue
            index = 0 if '-->' in lines[0] else 1
            if index >= len(lines) or '-->' not in lines[index]:
                invalid += 1
                continue
            left, right = lines[index].split('-->', 1)
            start = self._timestamp(left.strip())
            end_parts = right.split()
            end = self._timestamp(end_parts[0]) if end_parts else None
            if start is None or end is None or end <= start or not any(s.strip() for s in lines[index + 1:]):
                invalid += 1
                continue
            cues.append((start, end))
        return {'format': suffix[1:], 'caption_cue_count': len(cues), 'invalid_cue_blocks': invalid,
                'first_cue_seconds': min((a for a, _ in cues), default=None),
                'last_cue_end_seconds': max((b for _, b in cues), default=None)}

    def check_audio_cues(self, config):
        """R3/R9 require context: never infer missing speech or masking from RMS."""
        dialogue = boolean(config.get('dialogue_present'), 'audio.dialogue_present')
        subtitles = boolean(config.get('subtitles_available'), 'audio.subtitles_available')
        interference = boolean(config.get('background_interferes'), 'audio.background_interferes')
        facts = []
        source = {'media_type': 'configuration', 'filename': 'Audio configuration'}
        if dialogue is True and subtitles is not None:
            facts.append(observation(3, 'subtitle_availability', not subtitles, source,
                                     assessment='human supplied', dialogue_present=dialogue,
                                     subtitles_available=subtitles))
        if interference is not None:
            facts.append(observation(9, 'audio_interference', interference, source,
                                     assessment='human supplied', background_interferes=interference))
        return facts
