"""人脸检测、特征提取与 1:N 比对。所有识别相关的代码都集中在本文件。"""

import numpy as np
import face_recognition
from PIL import Image, ImageOps
from django.conf import settings

from ..models import FaceFeature, Person

# 六种识别结果 + 考场场景的“不在本场名单”的统一提示语
RESULT_MESSAGES = {
    "success": "核验通过，允许进入考试",
    "low": "相似度偏低，请调整坐姿后重试或人工复核",
    "unmatched": "底库中未查询到该考生，禁止进入考试",
    "no_face": "未检测到人脸，请正对摄像头",
    "multi_face": "检测到多张人脸，请保证画面中只有一人",
    "too_small": "人脸过小，请靠近摄像头",
    "not_in_session": "该考生不在本场考试名单中",
}


def validate_upload(uploaded):
    """上传文件的基本校验，返回错误信息或 None。"""
    if uploaded is None:
        return "未接收到图片"
    if uploaded.size > settings.FACE_MAX_UPLOAD_MB * 1024 * 1024:
        return f"图片不能超过 {settings.FACE_MAX_UPLOAD_MB}MB"
    name = (uploaded.name or "").lower()
    if not name.endswith((".jpg", ".jpeg", ".png")):
        return "仅支持 JPG / PNG 格式图片"
    return None


def analyze(file_obj):
    """检测 + 质量校验 + 特征提取。

    返回字典：
        result      ok / no_face / multi_face / too_small
        message     给用户看的提示
        embedding   128 维特征（仅 ok 时存在）
        box         人脸框 [left, top, right, bottom]（原图像素坐标）
        size        人脸短边像素
        width       参与检测的图像宽
        height      参与检测的图像高
    """
    image = ImageOps.exif_transpose(Image.open(file_obj)).convert("RGB")
    image.thumbnail((800, 800))          # 限制尺寸，检测更快
    width, height = image.size
    rgb = np.array(image)

    locations = face_recognition.face_locations(rgb, model="hog")
    if not locations:
        return {
            "result": "no_face",
            "message": RESULT_MESSAGES["no_face"],
            "width": width,
            "height": height,
        }
    if len(locations) > 1:
        return {
            "result": "multi_face",
            "message": RESULT_MESSAGES["multi_face"],
            "width": width,
            "height": height,
        }

    top, right, bottom, left = locations[0]
    size = min(right - left, bottom - top)
    if size < settings.FACE_MIN_SIZE:
        return {
            "result": "too_small",
            "message": RESULT_MESSAGES["too_small"],
            "size": size,
            "width": width,
            "height": height,
        }

    encodings = face_recognition.face_encodings(
        rgb, known_face_locations=[locations[0]], num_jitters=1
    )
    if not encodings:
        return {
            "result": "no_face",
            "message": RESULT_MESSAGES["no_face"],
            "width": width,
            "height": height,
        }

    return {
        "result": "ok",
        "message": "人脸特征提取成功",
        "embedding": encodings[0].tolist(),
        "box": [left, top, right, bottom],
        "size": size,
        "width": width,
        "height": height,
    }


def match(embedding):
    """与在册考生的人脸特征做 1:N 比对，返回最小距离的候选与判定。"""
    features = list(
        FaceFeature.objects.filter(person__status=Person.STATUS_ACTIVE)
        .select_related("person")
    )
    if not features:
        # 底库为空，任何比对都只能判定为未查询到
        return {"result": "unmatched", "person": None, "distance": None}

    matrix = np.array([item.embedding for item in features], dtype=np.float64)
    distances = face_recognition.face_distance(matrix, np.array(embedding, dtype=np.float64))
    best_index = int(np.argmin(distances))
    distance = float(distances[best_index])
    person = features[best_index].person

    if distance <= settings.FACE_MATCH_THRESHOLD:
        result = "success"
    elif distance <= settings.FACE_LOW_THRESHOLD:
        result = "low"
    else:
        result = "unmatched"
        person = None       # 距离过远时不暴露候选身份

    return {"result": result, "person": person, "distance": distance}
