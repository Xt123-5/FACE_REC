"""单图自检：检测人脸、提取特征、比较两个人脸的距离。

用法：
    python scripts/check_face.py photos/P001.jpg
    python scripts/check_face.py photos/P001.jpg photos/P001_2.jpg
"""

import sys
import time

import face_recognition
import numpy as np
from PIL import Image, ImageOps


def load_rgb(path, max_side=800):
    """读取图片并统一为 RGB，最长边限制到 800 像素，加快检测。"""
    image = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    image.thumbnail((max_side, max_side))
    return np.array(image)


def encode(image):
    locations = face_recognition.face_locations(image, model="hog")
    print(f"检测到人脸：{len(locations)} 张")
    for index, (top, right, bottom, left) in enumerate(locations, start=1):
        print(f"  {index}. 位置=({left}, {top}, {right}, {bottom}) "
              f"尺寸={right - left}×{bottom - top}")
    if not locations:
        return None
    encodings = face_recognition.face_encodings(image, known_face_locations=locations)
    print(f"特征维度：{len(encodings[0])}")
    return encodings[0]


def main():
    if len(sys.argv) < 2:
        print("用法：python scripts/check_face.py 图片A [图片B]")
        return

    start = time.time()
    face_a = encode(load_rgb(sys.argv[1]))
    print(f"耗时：{(time.time() - start) * 1000:.0f} ms")

    if face_a is None:
        print("这张图里没有人脸，请换一张正面照")
        return

    if len(sys.argv) > 2:
        face_b = encode(load_rgb(sys.argv[2]))
        if face_b is None:
            return
        distance = face_recognition.face_distance([face_a], face_b)[0]
        print(f"两张人脸的欧氏距离：{distance:.4f}")
        if distance <= 0.40:
            print("判断：很可能是同一人")
        elif distance <= 0.50:
            print("判断：可能是同一人，但不够稳定")
        else:
            print("判断：大概率不是同一人")


if __name__ == "__main__":
    main()
