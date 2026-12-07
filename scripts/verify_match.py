"""命令行验证 1:N 比对。

用法：python scripts/verify_match.py photos/test.jpg
"""

import os
import sys

import django

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "simpleface.settings")
django.setup()

from faceapp.utils.face import RESULT_MESSAGES, analyze, match   # noqa: E402


def main():
    if len(sys.argv) < 2:
        print("用法：python scripts/verify_match.py 图片路径")
        return

    with open(sys.argv[1], "rb") as file_obj:
        analysis = analyze(file_obj)

    if analysis["result"] != "ok":
        print("检测失败：", RESULT_MESSAGES[analysis["result"]])
        return

    result = match(analysis["embedding"])
    distance = result["distance"]
    print(f"判定：{RESULT_MESSAGES[result['result']]}")
    print(f"距离：{distance:.4f}" if distance is not None else "底库为空")
    if result["person"]:
        print(f"候选人员：{result['person'].code} {result['person'].name}")


if __name__ == "__main__":
    main()
