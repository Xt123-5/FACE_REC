"""把一张照片录入指定人员的人脸底库。

用法：python scripts/load_face.py P001 photos/P001.jpg
"""

import os
import sys

import django

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "simpleface.settings")
django.setup()

from django.core.files import File                      # noqa: E402

from faceapp.models import FaceFeature, Person          # noqa: E402
from faceapp.utils.face import analyze                  # noqa: E402


def main():
    if len(sys.argv) < 3:
        print("用法：python scripts/load_face.py 人员编号 照片路径")
        return

    code, path = sys.argv[1], sys.argv[2]
    person = Person.objects.filter(code=code).first()
    if person is None:
        print(f"人员 {code} 不存在，请先运行 scripts/init_data.py")
        return

    with open(path, "rb") as file_obj:
        analysis = analyze(file_obj)

    if analysis["result"] != "ok":
        print("录入失败：", analysis["message"])
        return

    FaceFeature.objects.filter(person=person).delete()   # 重新录入时覆盖旧特征
    feature = FaceFeature(person=person, embedding=analysis["embedding"])
    with open(path, "rb") as file_obj:
        feature.image.save(os.path.basename(path), File(file_obj), save=True)

    print(f"录入成功：{person.name}，特征维度 {len(analysis['embedding'])}，人脸尺寸 {analysis['size']}")


if __name__ == "__main__":
    main()
