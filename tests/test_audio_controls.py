import io
import json
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from audio_controls import AudioAnalyzer, analyze_audio_controls
from audio_controls.integration import parse_configuration
from expert_system import InferenceEngine


def wav_bytes(samples, rate=8000):
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(np.asarray(samples, dtype='<i2').tobytes())
    return stream.getvalue()


class AudioControlsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_pcm_levels_and_silence(self):
        path = self.root / 'audio.wav'
        path.write_bytes(wav_bytes([16384] * 8000))
        data = AudioAnalyzer().analyze_volume(path)
        self.assertAlmostEqual(-6.02, data['rms_dbfs'])
        self.assertAlmostEqual(-6.02, data['peak_dbfs'])
        self.assertEqual(1, data['duration_seconds'])
        path.write_bytes(wav_bytes([0] * 8000))
        data = AudioAnalyzer().analyze_volume(path)
        self.assertIsNone(data['rms_dbfs'])
        json.dumps(data, allow_nan=False)

    def test_full_scale_and_bounded_analysis(self):
        path = self.root / 'audio.wav'
        path.write_bytes(wav_bytes([-32768, 32767] * 30500, rate=1000))
        data = AudioAnalyzer().analyze_volume(path)
        self.assertEqual(100, data['full_scale_percent'])
        self.assertEqual(60, data['seconds_analyzed'])
        self.assertTrue(data['truncated_analysis'])

    def test_24bit_sign_extension(self):
        data = AudioAnalyzer._samples(bytes.fromhex('000080 ffff7f 000000'), 3)
        np.testing.assert_allclose(data, [-1, 1 - 1/8388608, 0])

    def test_caption_formats(self):
        srt = self.root / 'caption.srt'
        srt.write_text('1\n00:00:01,000 --> 00:00:03,000\nHello\n\n2\n00:00:05,000 --> 00:00:04,000\nBad\n')
        vtt = self.root / 'caption.vtt'
        vtt.write_text('WEBVTT\n\nNOTE comment\n\n00:01.000 --> 00:02.000 align:start\nHello\n')
        text = self.root / 'notes.txt'
        text.write_text('Press the button.')
        self.assertEqual(1, AudioAnalyzer().analyze_captions(srt)['invalid_cue_blocks'])
        self.assertEqual(1, AudioAnalyzer().analyze_captions(vtt)['caption_cue_count'])
        self.assertEqual(3, AudioAnalyzer().analyze_captions(text)['word_count'])
        outputs = analyze_audio_controls(text_paths=[srt, vtt, text])
        self.assertEqual(3, len(outputs[0]['media_evidence']))
        self.assertIn('R3', InferenceEngine().evaluate(module_outputs=outputs)['unknown_rules'])

    def test_audio_measurements_do_not_infer_masking(self):
        path = self.root / 'audio.wav'
        path.write_bytes(wav_bytes([32767] * 8000))
        outputs = analyze_audio_controls(audio_paths=[path])
        self.assertTrue(outputs[0]['media_evidence'])
        result = InferenceEngine().evaluate(module_outputs=outputs)
        self.assertIn('R9', result['unknown_rules'])
        self.assertIn('R3', result['unknown_rules'])

    def test_bad_upload_isolated(self):
        bad = self.root / 'bad.wav'
        bad.write_bytes(b'not a wav')
        good = self.root / 'good.wav'
        good.write_bytes(wav_bytes([0] * 8000))
        audio, _ = analyze_audio_controls(audio_paths=[bad, good])
        self.assertEqual(1, len(audio['errors']))
        self.assertEqual(1, len(audio['measurements']))
        self.assertNotIn(str(self.root), json.dumps(audio))

    def test_all_contextual_rules_and_combinations(self):
        config = json.loads(Path('examples/audio_controls_config.json').read_text())
        outputs = analyze_audio_controls(configuration=config)
        result = InferenceEngine().evaluate(module_outputs=outputs)
        findings = {f['rule_id']: f for f in result['findings']}
        self.assertEqual({'R3', 'R5', 'R6', 'R7', 'R9'}, set(findings))
        self.assertEqual({'C2', 'C3'}, {c['id'] for c in result['combinations']})
        self.assertEqual('High', findings['R5']['severity'])
        self.assertIn('Interact', findings['R5']['evidence'])
        self.assertFalse(findings['R5']['automated'])
        self.assertEqual(False, findings['R5']['evidence_details'][0]['measurements']['remappable'])
        json.dumps(result, allow_nan=False)

    def test_partial_and_alternative_controls(self):
        action = {'name': 'Jump', 'essential': True, 'remappable': True,
                  'rapid_presses': True, 'alternative_input': True}
        config = {'controls': {'actions': [action]}}
        result = InferenceEngine().evaluate(module_outputs=analyze_audio_controls(configuration=config))
        self.assertIn('R5', result['unknown_rules'])
        self.assertIn('R6', result['unknown_rules'])
        config['controls']['actions_complete'] = True
        result = InferenceEngine().evaluate(module_outputs=analyze_audio_controls(configuration=config))
        self.assertNotIn('R5', result['unknown_rules'])
        self.assertNotIn('R6', result['unknown_rules'])
        self.assertEqual([], result['findings'])
        action['alternative_input'] = None
        result = InferenceEngine().evaluate(module_outputs=analyze_audio_controls(configuration=config))
        self.assertIn('R6', result['unknown_rules'])

    def test_questionnaire_conflict(self):
        config = {'audio': {'dialogue_present': True, 'subtitles_available': False}}
        result = InferenceEngine().evaluate({'missing_subtitles': 'no'}, analyze_audio_controls(configuration=config))
        finding = result['findings'][0]
        self.assertTrue(finding['conflict'])
        self.assertTrue(finding['review_required'])

    def test_invalid_configuration(self):
        for value in ('[]', '{', '{"audio": []}', '{"audio": {"typo": true}}'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_configuration(value)
        with self.assertRaises(ValueError):
            analyze_audio_controls(configuration={'audio': {'dialogue_present': 'false'}})

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg is optional')
    def test_video_audio_extraction(self):
        video = self.root / 'video.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=size=64x64:rate=10',
                        '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=44100',
                        '-t', '1', '-c:v', 'mpeg4', '-c:a', 'aac', str(video)], check=True, timeout=20)
        audio, _ = analyze_audio_controls(video_paths=[video])
        self.assertEqual('video_audio_excerpt', audio['measurements'][0]['kind'])
        self.assertFalse(audio['warnings'])


class FlaskAudioControlsTests(unittest.TestCase):
    def test_multipart_evaluation(self):
        from app import app
        config = Path('examples/audio_controls_config.json').read_text()
        response = app.test_client().post('/evaluate', data={
            'game_name': 'Demo', 'accessibility_config': config,
            'audio': (io.BytesIO(wav_bytes([0] * 8000)), 'demo.wav'),
            'text_file': (io.BytesIO(b'1\n00:00:00,000 --> 00:00:01,000\nHi\n'), 'demo.srt'),
        }, content_type='multipart/form-data')
        self.assertEqual(200, response.status_code)
        data = response.get_json()
        self.assertEqual({'R3', 'R5', 'R6', 'R7', 'R9'}, {f['rule_id'] for f in data['findings']})
        self.assertTrue(any('RMS' in card['description'] for card in data['media_evidence']))
        self.assertTrue(any('valid timed caption cues' in card['description'] for card in data['media_evidence']))
        self.assertFalse(data['warnings'])

    def test_invalid_config_returns_400_and_empty_remains_unknown(self):
        from app import app
        client = app.test_client()
        response = client.post('/evaluate', data={'game_name': 'Demo', 'accessibility_config': '{bad'}, content_type='multipart/form-data')
        self.assertEqual(400, response.status_code)
        response = client.post('/evaluate', data={'game_name': 'Demo'}, content_type='multipart/form-data')
        self.assertEqual(200, response.status_code)
        self.assertEqual(10, len(response.get_json()['unknown_rules']))


if __name__ == '__main__':
    unittest.main()
