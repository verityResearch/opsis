#!/usr/bin/env python3
"""eval/vlm_run.py, plus requests with no image. Same arguments, model, prompt template and decoding."""
import json
import sys
from pathlib import Path

import torch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "eval"))
import vlm_run as V  # noqa: E402


def main(checkpoint, tokenizer_dir, requests_path, answers_path):
    base = Path(requests_path).resolve().parent
    tokenizer = V.Qwen2Tokenizer.from_pretrained(tokenizer_dir)
    processor = V.Qwen2VLImageProcessor()
    model = V.load(checkpoint)
    answers = {}
    for request in json.loads(Path(requests_path).read_text()):
        images = [Image.open(base / p).convert("RGB") for p in request["images"]]
        visual = processor(images=images, return_tensors="pt") if images else None
        prompt = ("<|im_start|>system\nYou are a helpful assistant.<|im_end|>\n<|im_start|>user\n"
                  + f"<|vision_start|>{V.IMAGE_PAD}<|vision_end|>" * len(images)
                  + request["prompt"] + "<|im_end|>\n<|im_start|>assistant\n")
        extra = {}
        if images:
            parts = prompt.split(V.IMAGE_PAD)
            prompt = parts[0]
            for grid, part in zip(visual["image_grid_thw"], parts[1:]):
                prompt += V.IMAGE_PAD * (int(grid.prod()) // 4) + part
        text = tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to("cuda")
        if images:
            extra = dict(pixel_values=visual["pixel_values"].to("cuda", torch.bfloat16),
                         image_grid_thw=visual["image_grid_thw"].to("cuda"),
                         mm_token_type_ids=(text["input_ids"] == V.IMAGE_TOKEN).long())
        with torch.inference_mode():
            output = model.generate(**text, **extra, max_new_tokens=8, do_sample=False,
                                    eos_token_id=V.STOP, pad_token_id=V.STOP[1])
        answers[request["id"]] = tokenizer.decode(output[0, text["input_ids"].shape[1]:],
                                                  skip_special_tokens=True).strip()
    Path(answers_path).write_text(json.dumps(answers, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:5])
