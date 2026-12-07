"""考场在座监测的判定规则。

把“人脸检测结果”翻译成考场语义：
    正常在座 / 离座（画面无人）/ 多人入镜 / 距离过远 / 偏出监控区 / 身份不符
并负责累计离座时长与自动终止。
"""

from django.conf import settings
from django.core.files.base import ContentFile

from ..models import ExamCandidate, MonitorLog

# 监测状态提示语
STATE_MESSAGES = {
    "normal": "正常在座",
    "absent": "画面中未检测到人脸，疑似离座",
    "multi_face": "画面中出现多张人脸，疑似他人协助或替考",
    "too_small": "人脸过小，疑似身体后仰离开监控区",
    "offset": "人脸偏出监控框，请回到框内",
    "identity_mismatch": "当前人脸与核验身份不一致，疑似换人",
}

# 会累计“离座时长”的状态；换人单独处理，直接终止
ABSENT_STATES = {"absent", "multi_face", "too_small", "offset"}


def judge_state(analysis):
    """根据 analyze() 的结果给出监测状态。"""
    result = analysis.get("result")
    if result == "no_face":
        return "absent"
    if result == "multi_face":
        return "multi_face"
    if result == "too_small":
        return "too_small"
    if result != "ok":
        return "absent"

    box = analysis.get("box")
    width = analysis.get("width") or 0
    height = analysis.get("height") or 0
    if not box or not width or not height:
        return "absent"

    left, top, right, bottom = box
    center_x = (left + right) / 2 / width
    center_y = (top + bottom) / 2 / height
    margin = settings.EXAM_ROI_MARGIN
    inside_center = margin <= center_x <= (1 - margin) and margin <= center_y <= (1 - margin)
    inside_frame = left >= 0 and top >= 0 and right <= width and bottom <= height

    if not (inside_center and inside_frame):
        return "offset"
    return "normal"


def apply_monitor(candidate, state):
    """把一次监测状态写入考生记录，返回给前端的状态字典。

    规则：
    - 正常：不累计
    - 离座 / 多人 / 过小 / 偏框：累计 +EXAM_MONITOR_INTERVAL 秒；
      累计达到 EXAM_ABSENT_LIMIT_SECONDS 自动终止考试
    - 身份不符：视为替考，立即终止
    """
    interval = settings.EXAM_MONITOR_INTERVAL
    limit = settings.EXAM_ABSENT_LIMIT_SECONDS
    warn = settings.EXAM_WARN_SECONDS

    if candidate.status != ExamCandidate.STATUS_TERMINATED:
        if state in ABSENT_STATES:
            candidate.absent_seconds += interval
            candidate.violation_count += 1
        elif state == "identity_mismatch":
            candidate.violation_count += 1

        if state == "identity_mismatch":
            candidate.status = ExamCandidate.STATUS_TERMINATED
            candidate.terminate_reason = "监测到与核验身份不一致的人脸，疑似替考"
        elif candidate.absent_seconds >= limit:
            candidate.status = ExamCandidate.STATUS_TERMINATED
            candidate.terminate_reason = (
                f"累计离座 {candidate.absent_seconds} 秒，超过 {limit} 秒上限"
            )

        candidate.save(update_fields=[
            "absent_seconds", "violation_count", "status", "terminate_reason",
        ])

    violated = state != "normal"
    terminated = candidate.status == ExamCandidate.STATUS_TERMINATED
    remaining = max(0, limit - candidate.absent_seconds)

    if state == "normal":
        message = STATE_MESSAGES["normal"]
    elif state == "identity_mismatch":
        message = f"{STATE_MESSAGES[state]}，考试已自动终止"
    elif terminated:
        message = f"{STATE_MESSAGES[state]}，累计离座 {candidate.absent_seconds} 秒，考试已自动终止"
    elif candidate.absent_seconds >= warn:
        message = (
            f"{STATE_MESSAGES[state]}，累计 {candidate.absent_seconds} 秒，"
            f"剩余 {remaining} 秒将自动终止考试"
        )
    else:
        message = f"{STATE_MESSAGES[state]}，累计 {candidate.absent_seconds} 秒"

    return {
        "state": state,
        "violation": violated,
        "message": message,
        "absent_seconds": candidate.absent_seconds,
        "violation_count": candidate.violation_count,
        "limit": limit,
        "warn": warn,
        "remaining": remaining,
        "terminated": terminated,
        "terminate_reason": candidate.terminate_reason,
        "candidate_status": candidate.status,
        "candidate_status_text": candidate.get_status_display(),
    }


def write_log(candidate, state, violation, raw_bytes, distance, absent_seconds):
    """保存监测抓拍与流水。"""
    log = MonitorLog(
        session=candidate.session,
        candidate=candidate,
        state=state,
        violation=violation,
        distance=distance,
        absent_seconds=absent_seconds,
    )
    log.image.save("monitor.jpg", ContentFile(raw_bytes), save=True)
    return log
