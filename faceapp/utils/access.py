"""角色判定与访问控制。

系统里有两类登录人：
- 管理端：is_staff=True（admin），看场次、考生、记录、看板；
- 考生端：绑定了 Person 档案的普通账号，只能核验并监测自己。
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect


def candidate_of(user):
    """返回该登录账号绑定的考生档案，没有则 None。"""
    if not user.is_authenticated:
        return None
    return getattr(user, "candidate_profile", None)


def is_candidate(user):
    return candidate_of(user) is not None


def _deny(request, message, redirect_to):
    """接口返回 JSON 错误，页面直接跳走。"""
    if request.path.startswith("/api/"):
        return JsonResponse({"status": False, "data": None, "error": message}, status=403)
    return redirect(redirect_to)


def staff_required(view):
    """只允许管理端访问；考生访问时退回自己的核验页。"""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            return _deny(request, "仅管理端可访问", "verify_page")
        return view(request, *args, **kwargs)

    return wrapper


def candidate_required(view):
    """只允许考生访问；管理端访问时退回看板。"""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if request.user.is_staff:
            return redirect("dashboard_page")
        if candidate_of(request.user) is None:
            return redirect("dashboard_page")
        return view(request, *args, **kwargs)

    return wrapper
