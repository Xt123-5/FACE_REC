from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    # ---------- 页面 ----------
    path("login/", auth_views.LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", views.index, name="index"),
    path("verify/", views.verify_page, name="verify_page"),
    path("sessions/", views.session_page, name="session_page"),
    path("persons/", views.person_page, name="person_page"),
    path("records/", views.record_page, name="record_page"),
    path("dashboard/", views.dashboard_page, name="dashboard_page"),

    # 兼容旧地址
    path("recognize/", views.verify_page, name="recognize_page"),

    # ---------- 考生接口 ----------
    path("api/persons/", views.person_list),
    path("api/persons/save/", views.person_save),
    path("api/persons/<int:person_id>/delete/", views.person_delete),
    path("api/persons/options/", views.person_options),

    # ---------- 人脸底库接口 ----------
    path("api/face/register/", views.face_register),
    path("api/face/<int:person_id>/delete/", views.face_delete),

    # ---------- 场次与名单接口 ----------
    path("api/sessions/", views.session_list),
    path("api/sessions/save/", views.session_save),
    path("api/sessions/<int:session_id>/delete/", views.session_delete),
    path("api/sessions/<int:session_id>/candidates/", views.session_candidates),
    path("api/sessions/<int:session_id>/assign/", views.session_assign),
    path("api/candidates/<int:candidate_id>/remove/", views.candidate_remove),
    path("api/candidates/<int:candidate_id>/reset/", views.candidate_reset),

    # ---------- 核验与监测接口 ----------
    path("api/verify/", views.verify),
    path("api/monitor/", views.monitor),

    # ---------- 记录与统计接口 ----------
    path("api/records/", views.record_list),
    path("api/records/export/", views.record_export),
    path("api/monitor_logs/", views.monitor_list),
    path("api/monitor_logs/export/", views.monitor_export),
    path("api/stats/", views.stats),
]
