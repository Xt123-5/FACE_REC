from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from openpyxl import Workbook

from ..models import MonitorLog, RecognizeLog
from ..utils.access import staff_required
from ..utils.response import ok


@staff_required
def record_list(request):
    """核验记录列表。"""
    page_number = request.GET.get("page", 1)
    result = request.GET.get("result", "").strip()
    keyword = request.GET.get("keyword", "").strip()
    session_id = request.GET.get("session_id", "").strip()

    queryset = (
        RecognizeLog.objects.select_related("person", "operator", "session")
        .order_by("-id")
    )
    if result:
        queryset = queryset.filter(result=result)
    if keyword:
        queryset = queryset.filter(
            Q(person__name__icontains=keyword) | Q(person__code__icontains=keyword)
        )
    if session_id:
        queryset = queryset.filter(session_id=session_id)

    paginator = Paginator(queryset, 10)
    page_obj = paginator.get_page(page_number)
    rows = [
        {
            "id": log.id,
            "time": log.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            "session": log.session.name if log.session else "-",
            "subject": log.session.get_subject_display() if log.session else "-",
            "result": log.result,
            "result_text": log.get_result_display(),
            "name": log.person.name if log.person else "-",
            "code": log.person.code if log.person else "-",
            "distance": round(log.distance, 4) if log.distance is not None else None,
            "image": log.image.url if log.image else "",
            "operator": log.operator.username if log.operator else "-",
        }
        for log in page_obj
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
def monitor_list(request):
    """监测记录（违规流水）列表。"""
    page_number = request.GET.get("page", 1)
    state = request.GET.get("state", "").strip()
    keyword = request.GET.get("keyword", "").strip()
    only_violation = request.GET.get("violation") == "1"

    queryset = (
        MonitorLog.objects.select_related("candidate__person", "session")
        .order_by("-id")
    )
    if state:
        queryset = queryset.filter(state=state)
    if only_violation:
        queryset = queryset.filter(violation=True)
    if keyword:
        queryset = queryset.filter(
            Q(candidate__person__name__icontains=keyword)
            | Q(candidate__person__code__icontains=keyword)
        )

    paginator = Paginator(queryset, 10)
    page_obj = paginator.get_page(page_number)
    rows = [
        {
            "id": log.id,
            "time": log.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            "session": log.session.name if log.session else "-",
            "name": log.candidate.person.name if log.candidate else "-",
            "code": log.candidate.person.code if log.candidate else "-",
            "state": log.state,
            "state_text": log.get_state_display(),
            "violation": log.violation,
            "absent_seconds": log.absent_seconds,
            "distance": round(log.distance, 4) if log.distance is not None else None,
            "image": log.image.url if log.image else "",
        }
        for log in page_obj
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
def record_export(request):
    """核验记录导出 Excel。"""
    logs = (
        RecognizeLog.objects.select_related("person", "operator", "session")
        .order_by("-id")[:1000]
    )

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "核验记录"
    sheet.append(["序号", "核验时间", "场次", "科目", "结果", "姓名", "准考证号", "距离", "操作账号"])
    for index, log in enumerate(logs, start=1):
        sheet.append([
            index,
            log.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            log.session.name if log.session else "",
            log.session.get_subject_display() if log.session else "",
            log.get_result_display(),
            log.person.name if log.person else "",
            log.person.code if log.person else "",
            round(log.distance, 4) if log.distance is not None else "",
            log.operator.username if log.operator else "",
        ])

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = 'attachment; filename="verify_logs.xlsx"'
    workbook.save(response)
    return response


@staff_required
def monitor_export(request):
    """违规与监测记录导出 Excel。"""
    logs = (
        MonitorLog.objects.select_related("candidate__person", "session")
        .order_by("-id")[:2000]
    )

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "监测记录"
    sheet.append(["序号", "抓拍时间", "场次", "姓名", "准考证号", "监测状态", "是否违规", "累计离座秒", "距离"])
    for index, log in enumerate(logs, start=1):
        sheet.append([
            index,
            log.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            log.session.name if log.session else "",
            log.candidate.person.name if log.candidate else "",
            log.candidate.person.code if log.candidate else "",
            log.get_state_display(),
            "是" if log.violation else "否",
            log.absent_seconds,
            round(log.distance, 4) if log.distance is not None else "",
        ])

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = 'attachment; filename="monitor_logs.xlsx"'
    workbook.save(response)
    return response
