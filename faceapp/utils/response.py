from django.http import JsonResponse


def ok(data=None):
    """业务成功：status 为 True。"""
    return JsonResponse({"status": True, "data": data, "error": None})


def fail(error, data=None):
    """业务失败：status 为 False，error 给前端直接展示。"""
    return JsonResponse({"status": False, "data": data, "error": error})
