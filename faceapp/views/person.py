import json

from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.views.decorators.http import require_http_methods

from ..models import Person
from ..utils.access import staff_required
from ..utils.response import fail, ok

# 新增考生时自动开通的登录账号初始密码
DEFAULT_CANDIDATE_PASSWORD = "1"


@staff_required
def person_list(request):
    keyword = request.GET.get("keyword", "").strip()
    page_number = request.GET.get("page", 1)

    queryset = Person.objects.annotate(face_count=Count("faces")).order_by("code")
    if keyword:
        queryset = queryset.filter(
            Q(name__icontains=keyword) | Q(code__icontains=keyword)
            | Q(department__icontains=keyword)
        )

    paginator = Paginator(queryset, 8)
    page_obj = paginator.get_page(page_number)
    rows = [
        {
            "id": person.id,
            "code": person.code,
            "name": person.name,
            "department": person.department,
            "status": person.status,
            "status_text": person.get_status_display(),
            "remark": person.remark,
            "face_count": person.face_count,
        }
        for person in page_obj
    ]
    return ok(
        {
            "list": rows,
            "page": page_obj.number,
            "pages": paginator.num_pages,
            "total": paginator.count,
        }
    )


@staff_required
@require_http_methods(["POST"])
def person_save(request):
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return fail("请求格式错误")
    if not isinstance(payload, dict):
        return fail("请求格式错误")

    person_id = payload.get("id")
    code = (payload.get("code") or "").strip()
    name = (payload.get("name") or "").strip()
    department = (payload.get("department") or "").strip()

    if not code or not name or not department:
        return fail("准考证号、姓名、驾校/报名点不能为空")

    duplicated = Person.objects.filter(code=code)
    if person_id:
        duplicated = duplicated.exclude(pk=person_id)
    if duplicated.exists():
        return fail("准考证号已存在")

    if person_id:
        person = Person.objects.filter(pk=person_id).first()
        if person is None:
            return fail("考生不存在")
    else:
        person = Person()

    person.code = code
    person.name = name
    person.department = department
    status = payload.get("status") or Person.STATUS_ACTIVE
    if status not in dict(Person.STATUS_CHOICES):
        return fail("考生状态不合法")
    person.status = status
    person.remark = (payload.get("remark") or "").strip()

    # 新考生自动开一个登录账号：用户名 = 准考证号，初始密码见 DEFAULT_CANDIDATE_PASSWORD
    if person.user_id is None:
        if User.objects.filter(username=code).exists():
            return fail("该准考证号已被其他账号占用，请更换")
        account = User.objects.create_user(code, "", DEFAULT_CANDIDATE_PASSWORD)
        person.user = account
    elif person.user.username != code:
        if User.objects.filter(username=code).exclude(pk=person.user_id).exists():
            return fail("该准考证号已被其他账号占用，请更换")
        person.user.username = code
        person.user.save(update_fields=["username"])

    person.save()
    return ok({"id": person.id, "account": person.user.username if person.user_id else None})


@staff_required
@require_http_methods(["POST"])
def person_delete(request, person_id):
    person = Person.objects.filter(pk=person_id).first()
    if person is None:
        return fail("考生不存在")
    account = person.user
    person.delete()
    if account is not None and not account.is_staff:
        account.delete()
    return ok()
