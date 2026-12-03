"""Export FinBERT and the emotion model to ONNX with mostly int8 weights.

The full PyTorch models need ~1.5 GB of memory, more than Render's free plan
gives. Exported to ONNX with int8 weights they need well under half of that
and run on onnxruntime, without PyTorch.

The feed-forward output layers stay in full precision. Their inputs have
large outliers that int8 can't represent well: quantizing everything changed
FinBERT's label on ~10% of the Apple sample's sentences, while keeping just
these layers exact brings agreement with the original model to ~98%.

Runs at image build time (see the Dockerfile). To run the API outside
Docker, export once into backend/models:

    pip install -r requirements-export.txt
    python scripts/export_models.py models
"""

import json
import re
import sys
from pathlib import Path

import onnx
import torch
from onnxruntime.quantization import QuantType, quantize_dynamic
from transformers import AutoModelForSequenceClassification, AutoTokenizer

MODELS = {
    "sentiment": "ProsusAI/finbert",
    "emotion": "j-hartmann/emotion-english-distilroberta-base",
}


# The second linear layer of each transformer block's feed-forward network.
_KEEP_FULL_PRECISION = re.compile(r"/layer\.\d+/output/dense/")


class _LogitsOnly(torch.nn.Module):
    """Takes the inputs positionally, in the tokenizer's order, and returns logits."""

    def __init__(self, model, input_names):
        super().__init__()
        self.model = model
        self.input_names = input_names

    def forward(self, *tensors):
        return self.model(**dict(zip(self.input_names, tensors))).logits


def export(name, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    tokenizer = AutoTokenizer.from_pretrained(name)
    model = AutoModelForSequenceClassification.from_pretrained(name).eval()

    example = tokenizer(["A short example.", "Another one."], return_tensors="pt", padding=True)
    input_names = list(example.keys())
    dynamic_axes = {n: {0: "batch", 1: "sequence"} for n in input_names}
    dynamic_axes["logits"] = {0: "batch"}

    full_precision = out_dir / "model-fp32.onnx"
    with torch.no_grad():
        torch.onnx.export(
            _LogitsOnly(model, input_names),
            tuple(example[n] for n in input_names),
            str(full_precision),
            input_names=input_names,
            output_names=["logits"],
            dynamic_axes=dynamic_axes,
            opset_version=17,
        )
    graph = onnx.load(full_precision, load_external_data=False).graph
    keep = [node.name for node in graph.node if _KEEP_FULL_PRECISION.search(node.name)]
    quantize_dynamic(
        full_precision,
        out_dir / "model.onnx",
        weight_type=QuantType.QUInt8,
        per_channel=True,
        nodes_to_exclude=keep,
    )
    full_precision.unlink()

    tokenizer.backend_tokenizer.save(str(out_dir / "tokenizer.json"))
    config = model.config
    meta = {
        "source": name,
        "labels": [config.id2label[i] for i in range(config.num_labels)],
        "pad_id": tokenizer.pad_token_id,
        "pad_token": tokenizer.pad_token,
        "max_length": min(tokenizer.model_max_length, 512),
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2))
    print(f"{name} -> {out_dir}")


def main():
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "models")
    for key, name in MODELS.items():
        export(name, target / key)


if __name__ == "__main__":
    main()
