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
BATCH, TOKENS, TOKENS_A_LETTER = 4, 40, 1.6
#: The most GPU memory it may hold (bytes): on Windows it counts against the whole computer's memory too.
MOST = 7 << 30


def spoken(model, prompt, job: dict, names: list, raw: Path) -> None:
    """Speak the takes `names` of `job` into `raw`, then give back the memory they took."""
    torch.manual_seed(zlib.crc32(names[0].encode()))
    clips, rate = model.generate_voice_clone(
        text=[job['say']] * len(names), language=['English'] * len(names), voice_clone_prompt=prompt,
        max_new_tokens=int(TOKENS + TOKENS_A_LETTER * len(job['say'])))
    for name, clip in zip(names, clips):
        soundfile.write(raw / f'{name}.wav', clip, rate)
    torch.cuda.empty_cache()


def main() -> None:
    """Speak every take of jobs.json that `raw/` does not have yet, each batch saved when made."""
    work = Path(sys.argv[1])
    raw = work / 'raw'
    torch.cuda.set_per_process_memory_fraction(min(1.0, MOST / torch.cuda.get_device_properties(0).total_memory))
    model = Qwen3TTSModel.from_pretrained(MODEL, device_map='cuda:0', dtype=torch.bfloat16, attn_implementation='sdpa')
    for job in json.loads((work / 'jobs.json').read_text('utf-8')):
        missing = [name for name in job['takes'] if not (raw / f'{name}.wav').exists()]
        if not missing:
            continue
        prompt = model.create_voice_clone_prompt(ref_audio=job['prompt'], ref_text=job['prompt_text'],
                                                 x_vector_only_mode=False)
        for at in range(0, len(missing), BATCH):
            spoken(model, prompt, job, missing[at:at + BATCH], raw)
        print(job['takes'][0], f'and the rest spoken; {torch.cuda.memory_reserved() / 2 ** 30:.1f} GB held, '
              f'{torch.cuda.max_memory_allocated() / 2 ** 30:.1f} GB at most', flush=True)


if __name__ == '__main__':
    main()
