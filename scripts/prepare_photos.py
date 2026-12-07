"""准备演示与阈值实验用的测试照片（全部为公开合成头像，不是真实人物）。

生成内容：
    photos/P001.jpg ~ P005.jpg        底库注册照（5 人）
    photos/P001_2.jpg ~ P005_2.jpg    同一人的第二张（轻微旋转/亮度变化）
    photos/stranger.jpg               未登记人员
    photos/multi_face.jpg             两人同框
    photos/too_small.jpg              远景小人脸
    photos/no_face.jpg                无人脸风景
    experiments/known/                10 张已知照片（P001_test1/2 ...）
    experiments/unknown/              5 张未知照片（U001 ~ U005）
"""

import os
import shutil

import face_recognition
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, "photos", "_src")
PHOTOS = os.path.join(BASE, "photos")
KNOWN = os.path.join(BASE, "experiments", "known")
UNKNOWN = os.path.join(BASE, "experiments", "unknown")

# 已知人员：P001 ~ P005 各一张底库照
KNOWN_MAP = {
    "P001": "male1.jpg",
    "P002": "male2.jpg",
    "P003": "male3.jpg",
    "P004": "female1.jpg",
    "P005": "female2.jpg",
}
# 未知人员：5 个从未登记的身份
UNKNOWN_MAP = {
    "U001": "male5.jpg",
    "U002": "male6.jpg",
    "U003": "male7.jpg",
    "U004": "male8.jpg",
    "U005": "female3.jpg",
}


def variant(image):
    """亮度 + 对比度 + 轻微缩放与位移，模拟同一人的另一张照片。"""
    width, height = image.size
    image = ImageEnhance.Brightness(image).enhance(1.12)
    image = ImageEnhance.Contrast(image).enhance(1.04)
    inner = image.resize((int(width * 0.94), int(height * 0.94)), Image.LANCZOS)
    canvas = Image.new("RGB", (width, height), (238, 242, 247))
    canvas.paste(inner, ((width - inner.width) // 2 + 4, (height - inner.height) // 2 - 3))
    return canvas


def face_info(path):
    image = Image.open(path).convert("RGB")
    rgb = np.array(image)
    locations = face_recognition.face_locations(rgb, model="hog")
    encodings = face_recognition.face_encodings(rgb, known_face_locations=locations)
    return image, locations, encodings


def main():
    os.makedirs(KNOWN, exist_ok=True)
    os.makedirs(UNKNOWN, exist_ok=True)

    embeddings = {}
    for code, source in KNOWN_MAP.items():
        image = Image.open(os.path.join(SRC, source)).convert("RGB").resize((512, 512), Image.LANCZOS)
        image.save(os.path.join(PHOTOS, f"{code}.jpg"), quality=95)
        second = variant(image)
        second.save(os.path.join(PHOTOS, f"{code}_2.jpg"), quality=95)
        image.save(os.path.join(KNOWN, f"{code}_test1.jpg"), quality=95)
        second.save(os.path.join(KNOWN, f"{code}_test2.jpg"), quality=95)

        for suffix in ("", "_2"):
            _, locations, encodings = face_info(os.path.join(PHOTOS, f"{code}{suffix}.jpg"))
            embeddings[f"{code}{suffix}"] = encodings[0]
            print(f"{code}{suffix}: faces={len(locations)} size={locations[0][1] - locations[0][3]}")

    for code, source in UNKNOWN_MAP.items():
        image = Image.open(os.path.join(SRC, source)).convert("RGB").resize((512, 512), Image.LANCZOS)
        image.save(os.path.join(UNKNOWN, f"{code}.jpg"), quality=95)
        image, locations, encodings = face_info(os.path.join(UNKNOWN, f"{code}.jpg"))
        embeddings[code] = encodings[0]
        print(f"{code}: faces={len(locations)} size={locations[0][1] - locations[0][3]}")

    shutil.copyfile(os.path.join(UNKNOWN, "U001.jpg"), os.path.join(PHOTOS, "stranger.jpg"))

    # 两人同框：左右各一张，保证检测到 2 张脸
    left = Image.open(os.path.join(PHOTOS, "P001.jpg")).convert("RGB")
    right = Image.open(os.path.join(PHOTOS, "P002.jpg")).convert("RGB")
    canvas = Image.new("RGB", (1024, 512), "white")
    canvas.paste(left, (0, 0))
    canvas.paste(right, (512, 0))
    canvas.save(os.path.join(PHOTOS, "multi_face.jpg"), quality=95)
    _, locations, _ = face_info(os.path.join(PHOTOS, "multi_face.jpg"))
    print("multi_face: faces=", len(locations), locations)

    # 无人脸：渐变风景（先建背景，后面小人脸也复用它）
    canvas = Image.new("RGB", (800, 600))
    draw = ImageDraw.Draw(canvas)
    for y in range(600):
        ratio = y / 600
        draw.line([(0, y), (800, y)], fill=(
            int(135 + 80 * ratio), int(180 + 40 * ratio), int(220 + 20 * ratio)))
    draw.rectangle([0, 470, 800, 600], fill=(96, 128, 94))
    draw.polygon([(360, 600), (440, 600), (420, 470), (380, 470)], fill=(120, 120, 118))
    canvas.save(os.path.join(PHOTOS, "no_face.jpg"), quality=95)
    _, locations, _ = face_info(os.path.join(PHOTOS, "no_face.jpg"))
    print("no_face: faces=", len(locations))

    # 远景小人脸：把脸缩到 90px 再贴到风景画布
    small = Image.open(os.path.join(PHOTOS, "P001.jpg")).convert("RGB").resize((90, 90), Image.LANCZOS)
    canvas = Image.open(os.path.join(PHOTOS, "no_face.jpg")).convert("RGB")
    canvas.paste(small, (355, 255))
    canvas.save(os.path.join(PHOTOS, "too_small.jpg"), quality=95)
    _, locations, _ = face_info(os.path.join(PHOTOS, "too_small.jpg"))
    print("too_small: faces=", len(locations),
          "size=", min(locations[0][1] - locations[0][3], locations[0][2] - locations[0][0]) if locations else 0)

    # 距离实测
    same = face_recognition.face_distance([embeddings["P001"]], embeddings["P001_2"])[0]
    diff = face_recognition.face_distance([embeddings["P001"]], embeddings["P002"])[0]
    stranger = face_recognition.face_distance([embeddings["P001"]], embeddings["U001"])[0]
    print(f"P001 vs P001_2（同一人）距离：{same:.4f}")
    print(f"P001 vs P002（不同人）距离：{diff:.4f}")
    print(f"P001 vs U001（未登记）距离：{stranger:.4f}")


if __name__ == "__main__":
    main()
