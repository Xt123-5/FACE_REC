"""阈值实验：python scripts/threshold_sweep.py"""

import os
import sys

import django

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "simpleface.settings")
django.setup()

import numpy as np                                      # noqa: E402

from faceapp.models import FaceFeature                   # noqa: E402
from faceapp.utils.face import analyze                   # noqa: E402

BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "experiments")


def nearest(embedding):
    features = list(FaceFeature.objects.filter(person__status="active").select_related("person"))
    if not features:
        return None, 1.0
    matrix = np.array([item.embedding for item in features], dtype=np.float64)
    target = np.array(embedding, dtype=np.float64)
    distances = np.linalg.norm(matrix - target, axis=1)
    index = int(np.argmin(distances))
    return features[index].person.code, float(distances[index])


def load_samples(folder):
    samples = []
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith((".jpg", ".jpeg", ".png")):
            continue
        with open(os.path.join(folder, name), "rb") as file_obj:
            analysis = analyze(file_obj)
        if analysis["result"] != "ok":
            print(f"跳过 {name}：{analysis['message']}")
            continue
        code, distance = nearest(analysis["embedding"])
        expected = name.split("_")[0] if folder.endswith("known") else None
        samples.append({"file": name, "expected": expected, "code": code, "distance": distance})
    return samples


def main():
    known = load_samples(os.path.join(BASE, "known"))
    unknown = load_samples(os.path.join(BASE, "unknown"))
    if not known or not unknown:
        print("请先在 experiments/known 与 experiments/unknown 中放入测试照片")
        return

    print(f"{'阈值':<8}{'FAR':<10}{'FRR':<10}{'准确率':<10}")
    for threshold in [round(0.30 + 0.05 * i, 2) for i in range(7)]:
        false_reject = sum(
            1 for item in known
            if item["code"] != item["expected"] or item["distance"] > threshold
        )
        false_accept = sum(1 for item in unknown if item["distance"] <= threshold)
        far = false_accept / len(unknown)
        frr = false_reject / len(known)
        accuracy = 1 - (false_accept + false_reject) / (len(known) + len(unknown))
        print(f"{threshold:<8}{far:<10.2%}{frr:<10.2%}{accuracy:<10.2%}")


if __name__ == "__main__":
    main()
