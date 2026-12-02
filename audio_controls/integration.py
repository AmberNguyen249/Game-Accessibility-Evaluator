"""Backend adapter: validated local paths in, JSON-ready module outputs out."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

from .audio_analyzer import AudioAnalyzer
from .control_analyzer import ControlAnalyzer
from .common import result


def parse_configuration(raw):
    if not raw or not raw.strip():
        return {}
    if len(raw) > 32_000:
        raise ValueError('Accessibility configuration must be at most 32,000 characters.')
    try:
        config = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ValueError('Accessibility configuration must be valid JSON.') from exc
    if not isinstance(config, dict) or set(config) - {'audio', 'controls'}:
        raise ValueError('Configuration must be an object with optional audio and controls sections.')
    for section in ('audio', 'controls'):
        if section in config and not isinstance(config[section], dict):
            raise ValueError(f'{section} must be an object.')
    for section, keys in (
        ('audio', {'dialogue_present', 'subtitles_available', 'background_interferes'}),
        ('controls', {'actions', 'actions_complete', 'timed_tasks_present', 'timing_adjustable'}),
    ):
        if set(config.get(section, {})) - keys:
            raise ValueError(f'Unknown field in {section} configuration.')
    return config


def _volume_card(path, measurement, kind):
    def level(key):
        value = measurement[key]
        return 'silence' if value is None else f'{value:.2f} dBFS'
    return {'source': f'Audio measurement ({path.name})',
            'description': (f'{kind}: {measurement["seconds_analyzed"]:.2f}s analyzed; '
                            f'{measurement["channels"]} channel(s), {measurement["sample_rate_hz"]} Hz; '
                            f'RMS {level("rms_dbfs")}, peak {level("peak_dbfs")}; '
                            f'{measurement["full_scale_percent"]:.4f}% full-scale samples. '
                            f'Loudest measured 1s window starts at {measurement["loudest_window_start_seconds"]:.2f}s. '
                            'Levels alone cannot establish dialogue masking or subtitle availability.')}


def analyze_audio_controls(*, audio_paths=(), video_paths=(), text_paths=(), configuration=None):
    """Return separate Audio and Controls outputs for InferenceEngine.evaluate.

    Unknown observations produce no rule fact. Informational measurements are
    kept separate from rule facts and can be displayed as media evidence.
    """
    config = configuration or {}
    audio, controls = result('audio_analysis'), result('control_analysis')
    analyzer = AudioAnalyzer()
    audio['measurements'] = []
    audio['facts'] = analyzer.check_audio_cues(config.get('audio', {}))
    controls['facts'], controls['warnings'] = ControlAnalyzer().analyze(config.get('controls', {}))
    for raw in audio_paths:
        path = Path(raw)
        try:
            measurement = analyzer.analyze_volume(path)
            audio['measurements'].append({'filename': path.name, 'kind': 'wav', **measurement})
            audio['media_evidence'].append(_volume_card(path, measurement, 'WAV'))
            if measurement['truncated_analysis']:
                audio['warnings'].append(f'{path.name}: only the first 60 seconds of audio were analyzed.')
        except (OSError, ValueError, EOFError, wave.Error):
            audio['errors'].append({'filename': path.name, 'message': 'Audio could not be decoded as supported PCM WAV.'})
    for raw in video_paths:
        path = Path(raw)
        ffmpeg = shutil.which('ffmpeg')
        if not ffmpeg:
            audio['warnings'].append(f'{path.name}: video audio extraction requires FFmpeg; upload a WAV instead.')
            continue
        try:
            with tempfile.TemporaryDirectory(prefix='accessibility-audio-') as tmp:
                wav_path = Path(tmp) / 'track.wav'
                subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-i', str(path.resolve()),
                                '-map', '0:a:0', '-vn', '-t', str(analyzer.MAX_SECONDS),
                                '-ac', '2', '-ar', '44100', '-c:a', 'pcm_s16le', str(wav_path)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=30)
                measurement = analyzer.analyze_volume(wav_path)
                # Converted excerpt duration is not the source video duration.
                measurement.pop('duration_seconds')
                measurement.pop('truncated_analysis')
                audio['measurements'].append({'filename': path.name, 'kind': 'video_audio_excerpt', **measurement})
                audio['media_evidence'].append(_volume_card(path, measurement, 'First audio track, up to 60s (converted PCM)'))
        except (OSError, ValueError, EOFError, wave.Error, subprocess.SubprocessError):
            audio['warnings'].append(f'{path.name}: video audio could not be extracted (no audio track, unsupported format, or timeout).')
    for raw in text_paths:
        path = Path(raw)
        try:
            measurement = analyzer.analyze_captions(path)
            audio['measurements'].append({'filename': path.name, 'kind': 'text', **measurement})
            count = measurement['caption_cue_count']
            if count is None:
                description = f'Text file: {measurement["word_count"]} words; no timing format supplied.'
            else:
                description = f'{count} valid timed caption cues; {measurement["invalid_cue_blocks"]} invalid cue blocks.'
                if count:
                    description += f' Cue range: {measurement["first_cue_seconds"]:.3f}–{measurement["last_cue_end_seconds"]:.3f}s.'
                if not count or measurement['invalid_cue_blocks']:
                    audio['warnings'].append(f'{path.name}: caption file needs review for empty or invalid cues.')
            audio['media_evidence'].append({'source': f'Text measurement ({path.name})',
                'description': description + ' File contents do not establish in-game caption availability or synchronization.'})
        except (OSError, ValueError, UnicodeError):
            audio['errors'].append({'filename': path.name, 'message': 'Text could not be read as UTF-8 TXT, SRT or VTT.'})
    return [audio, controls]
