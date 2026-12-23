"""Speak the wanted takes with Qwen3-TTS, in nehrim-voice's `qwen` environment: speak.py <work folder>.

See: docs/commentary/tes4_export_redguard.md#guard-voices
"""
import json
import sys
import zlib
from pathlib import Path

import soundfile
import torch
from qwen_tts import Qwen3TTSModel

MODEL = 'Qwen/Qwen3-TTS-12Hz-1.7B-Base'
#: Takes spoken at once, and the most sound tokens a line may take: some, and more for each letter.
BATCH, TOKENS, TOKENS_A_LETTER = 8, 40, 1.6


def main() -> None:
    """Speak every job of jobs.json into `raw/`, each batch saved when made."""
    work = Path(sys.argv[1])
    model = Qwen3TTSModel.from_pretrained(MODEL, device_map='cuda:0', dtype=torch.bfloat16, attn_implementation='sdpa')
    for job in json.loads((work / 'jobs.json').read_text('utf-8')):
        prompt = model.create_voice_clone_prompt(ref_audio=job['prompt'], ref_text=job['prompt_text'],
                                                 x_vector_only_mode=False)
        for at in range(0, len(job['takes']), BATCH):
            names = job['takes'][at:at + BATCH]
            torch.manual_seed(zlib.crc32(names[0].encode()))
            clips, rate = model.generate_voice_clone(
                text=[job['say']] * len(names), language=['English'] * len(names), voice_clone_prompt=prompt,
                max_new_tokens=int(TOKENS + TOKENS_A_LETTER * len(job['say'])))
            for name, clip in zip(names, clips):
                soundfile.write(work / 'raw' / f'{name}.wav', clip, rate)
        print(job['takes'][0], 'and the rest spoken', flush=True)


if __name__ == '__main__':
    main()
