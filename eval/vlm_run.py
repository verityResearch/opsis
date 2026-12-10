#!/usr/bin/env python3
"""Answer requests with the fp8 Qwen2.5-VL-7B checkpoint already installed for ComfyUI.

    python -B vlm_run.py CHECKPOINT TOKENIZER_DIR REQUESTS.json ANSWERS.json

Needs torch, transformers and Pillow (ComfyUI's environment has them) and one 16 GB GPU.
Uses transformers' own Qwen2.5-VL model code; weights stay fp8 and are rescaled per
layer. Nothing is downloaded. Greedy decoding. Image paths are relative to REQUESTS.json.
"""

import json
import os
from pathlib import Path
import sys

os.environ["HF_HUB_OFFLINE"] = "1"

from PIL import Image
from safetensors import safe_open
import torch
from transformers import Qwen2_5_VLConfig, Qwen2_5_VLForConditionalGeneration, Qwen2Tokenizer
from transformers.models.qwen2_vl.image_processing_qwen2_vl import Qwen2VLImageProcessor

IMAGE_PAD, IMAGE_TOKEN, STOP = "<|image_pad|>", 151655, [151645, 151643]


class ScaledLinear(torch.nn.Module):
    def __init__(self, weight, scale, bias):
        super().__init__()
        self.register_buffer("weight", weight)
        self.register_buffer("scale", scale)
        self.register_buffer("bias", bias)

    def forward(self, x):
        weight = self.weight.to(x.dtype) * self.scale.to(x.dtype)
        return torch.nn.functional.linear(x, weight, None if self.bias is None else self.bias.to(x.dtype))


def load(checkpoint):
    config = Qwen2_5_VLConfig(
        text_config=dict(vocab_size=152064, hidden_size=3584, intermediate_size=18944, num_hidden_layers=28,
                         num_attention_heads=28, num_key_value_heads=4, rms_norm_eps=1e-6,
                         max_position_embeddings=128000, rope_theta=1000000.0,
                         rope_scaling={"type": "default", "rope_type": "default", "mrope_section": [16, 24, 24]}),
        vision_config=dict(depth=32, hidden_size=1280, intermediate_size=3420, num_heads=16,
                           out_hidden_size=3584, patch_size=14, spatial_merge_size=2,
                           window_size=112, fullatt_block_indexes=[7, 15, 23, 31]),
        image_token_id=IMAGE_TOKEN, video_token_id=151656, vision_start_token_id=151652,
        vision_end_token_id=151653, tie_word_embeddings=False)
    model = Qwen2_5_VLForConditionalGeneration(config).eval()

    loaded, scaled = set(), []
    with safe_open(checkpoint, "pt") as file:
        keys = set(file.keys())
        targets = dict(model.named_parameters())
        for key in sorted(keys - {"scaled_fp8"}):
            if key.endswith((".scale_input", ".scale_weight")):
                continue
            name = ("model.visual." + key[7:] if key.startswith("visual.") else
                    "model.language_model." + key[6:] if key.startswith("model.") else key)
            module, leaf = name.rsplit(".", 1)
            if key.rsplit(".", 1)[0] + ".scale_weight" in keys:
                if leaf == "weight":
                    prefix = key.rsplit(".", 1)[0]
                    bias = file.get_tensor(prefix + ".bias") if prefix + ".bias" in keys else None
                    scaled.append((module, ScaledLinear(file.get_tensor(key),
                                                        file.get_tensor(prefix + ".scale_weight"), bias)))
                    loaded.add(name)
                    if bias is not None:
                        loaded.add(module + ".bias")
                continue
            tensor = file.get_tensor(key)
            assert targets[name].shape == tensor.shape, (name, tensor.shape)
            targets[name].data = tensor
            loaded.add(name)
    missing = set(dict(model.named_parameters())) - loaded
    assert not missing, f"not in checkpoint: {sorted(missing)[:5]}"
    for module, replacement in scaled:
        parent, child = module.rsplit(".", 1)
        old = model.get_submodule(module)
        assert (old.out_features, old.in_features) == tuple(replacement.weight.shape), module
        setattr(model.get_submodule(parent), child, replacement)
    return model.to("cuda")


def main(checkpoint, tokenizer_dir, requests_path, answers_path):
    base = Path(requests_path).resolve().parent
    tokenizer = Qwen2Tokenizer.from_pretrained(tokenizer_dir)
    processor = Qwen2VLImageProcessor()
    model = load(checkpoint)
    answers = {}
    for request in json.loads(Path(requests_path).read_text()):
        images = [Image.open(base / p).convert("RGB") for p in request["images"]]
        visual = processor(images=images, return_tensors="pt")
        prompt = ("<|im_start|>system\nYou are a helpful assistant.<|im_end|>\n<|im_start|>user\n"
                  + f"<|vision_start|>{IMAGE_PAD}<|vision_end|>" * len(images)
                  + request["prompt"] + "<|im_end|>\n<|im_start|>assistant\n")
        parts = prompt.split(IMAGE_PAD)
        prompt = parts[0]
        for grid, part in zip(visual["image_grid_thw"], parts[1:]):
            prompt += IMAGE_PAD * (int(grid.prod()) // 4) + part
        text = tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to("cuda")
        with torch.inference_mode():
            output = model.generate(
                **text, pixel_values=visual["pixel_values"].to("cuda", torch.bfloat16),
                image_grid_thw=visual["image_grid_thw"].to("cuda"),
                mm_token_type_ids=(text["input_ids"] == IMAGE_TOKEN).long(),
                max_new_tokens=8, do_sample=False, eos_token_id=STOP, pad_token_id=STOP[1])
        answers[request["id"]] = tokenizer.decode(output[0, text["input_ids"].shape[1]:],
                                                  skip_special_tokens=True).strip()
        if len(answers) % 25 == 0:
            print(len(answers), flush=True)
    Path(answers_path).write_text(json.dumps(answers, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:5])
