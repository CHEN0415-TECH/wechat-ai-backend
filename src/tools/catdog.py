"""猫狗分类工具：加载已训练的 ResNet18 权重，判别图片中的猫/狗。"""

import base64
import io
import json
import os
from pathlib import Path

import torch
from PIL import Image
from torch import nn
from torchvision import models, transforms

from src.tools.index import register

# 权重与类别顺序：ImageFolder 按目录名排序，Cat=0、Dog=1
WEIGHTS = Path(os.environ.get("CATDOG_WEIGHTS", "weights/resnet18_catdog.pth"))
CLASSES = ("猫", "狗")

TRANSFORM = transforms.Compose([
    transforms.Resize((256, 256)),
    transforms.CenterCrop(224),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
])

_net = None
_device = None


def _load_model():
    """懒加载并缓存模型，避免每次请求都重新读入 45MB 权重。"""
    global _net, _device
    if _net is None:
        if not WEIGHTS.exists():
            raise FileNotFoundError(f"未找到模型权重: {WEIGHTS}")
        _device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        net = models.resnet18(weights=None)
        net.fc = nn.Linear(net.fc.in_features, 2)
        try:
            state = torch.load(WEIGHTS, map_location=_device, weights_only=True)
        except TypeError:
            state = torch.load(WEIGHTS, map_location=_device)
        net.load_state_dict(state)
        net.to(_device)
        net.eval()
        _net = net
    return _net, _device


def classify_image(image_source):
    """输入路径 / bytes / base64，返回猫狗判别结果。"""
    net, device = _load_model()

    if isinstance(image_source, (bytes, bytearray)):
        img = Image.open(io.BytesIO(image_source)).convert("RGB")
    elif isinstance(image_source, str):
        text = image_source.strip()
        if text.startswith("data:image"):
            text = text.split(",", 1)[1]
        path = Path(text)
        if path.exists():
            img = Image.open(path).convert("RGB")
        else:
            img = Image.open(io.BytesIO(base64.b64decode(text))).convert("RGB")
    else:
        raise ValueError("不支持的图片输入类型")

    tensor = TRANSFORM(img).unsqueeze(0).to(device)
    with torch.no_grad():
        probs = torch.softmax(net(tensor), dim=1)[0]

    cat_p, dog_p = float(probs[0]), float(probs[1])
    label = CLASSES[0] if cat_p >= dog_p else CLASSES[1]
    return {
        "label": label,
        "confidence": round(max(cat_p, dog_p), 4),
        "cat_prob": round(cat_p, 4),
        "dog_prob": round(dog_p, 4),
    }


@register(
    name="classify_catdog",
    description="判别图片中是猫还是狗，返回类别与置信度。用户输入图片时优先调用。",
    parameters={
        "type": "object",
        "properties": {
            "image": {"type": "string", "description": "图片路径或 base64 字符串"},
        },
        "required": ["image"],
    },
)
def classify_catdog(image: str):
    """注册到工具层的入口，返回 JSON 字符串。"""
    return json.dumps(classify_image(image), ensure_ascii=False)
