"""生成阈值实验的困难样本。

- P001_test3 / P002_test3：强降采样 + 暗光 + 模糊 + 边缘遮挡的同人照
- U006 / U007 / U008：70% 未知人员 + 30% 底库人员的“高相似未知脸”
  （用于暴露单阈值 0.50 的误接受风险，不是真实人员照片）
"""

import os

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PHOTOS = os.path.join(BASE, "photos")
KNOWN = os.path.join(BASE, "experiments", "known")
UNKNOWN = os.path.join(BASE, "experiments", "unknown")


def degrade(image, scale, blur, brightness, occlusion):
    width, height = image.size
    image = image.resize((scale, scale), Image.LANCZOS).resize((width, height), Image.LANCZOS)
    image = ImageEnhance.Brightness(image).enhance(brightness)
    image = image.filter(ImageFilter.GaussianBlur(blur))
    if occlusion:
        draw = ImageDraw.Draw(image)
        box_w = int(width * occlusion)
        draw.rectangle([width - box_w, 0, width, height], fill=(20, 20, 20))
    return image


def main():
    os.makedirs(KNOWN, exist_ok=True)
    os.makedirs(UNKNOWN, exist_ok=True)

    p001 = Image.open(os.path.join(PHOTOS, "P001.jpg")).convert("RGB")
    p002 = Image.open(os.path.join(PHOTOS, "P002.jpg")).convert("RGB")
    p003 = Image.open(os.path.join(PHOTOS, "P003.jpg")).convert("RGB")

    degrade(p001, 96, 3.0, 0.60, 0.35).save(os.path.join(KNOWN, "P001_test3.jpg"), quality=60)
    degrade(p002, 64, 4.0, 0.45, 0.0).save(os.path.join(KNOWN, "P002_test3.jpg"), quality=45)

    u001 = Image.open(os.path.join(UNKNOWN, "U001.jpg")).convert("RGB")
    u002 = Image.open(os.path.join(UNKNOWN, "U002.jpg")).convert("RGB")
    u003 = Image.open(os.path.join(UNKNOWN, "U003.jpg")).convert("RGB")

    Image.blend(u001, p001, 0.70).save(os.path.join(UNKNOWN, "U006.jpg"), quality=90)
    Image.blend(u002, p002, 0.70).save(os.path.join(UNKNOWN, "U007.jpg"), quality=90)
    Image.blend(u003, p001, 0.70).save(os.path.join(UNKNOWN, "U008.jpg"), quality=90)

    print("已生成 P001_test3 / P002_test3 / U006 / U007 / U008")


if __name__ == "__main__":
    main()
