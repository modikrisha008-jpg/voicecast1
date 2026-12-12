from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("accounts/signup/", views.signup, name="signup"),
    path("accounts/login/", views.VoiceCastLoginView.as_view(), name="login"),
    path("accounts/logout/", views.VoiceCastLogoutView.as_view(), name="logout"),
    path("app/", views.dashboard, name="dashboard"),
    path("app/new/", views.workspace, name="workspace"),
    path("app/history/", views.history, name="history"),
    path("app/calendar/", views.calendar, name="calendar"),
    path("app/brand/", views.brand_settings, name="brand_settings"),
    path("app/brand/new/", views.brand_create, name="brand_create"),
    path("app/brand/<int:pk>/", views.brand_edit, name="brand_edit"),
    path("app/brand/<int:pk>/default/", views.brand_make_default, name="brand_make_default"),
    path("app/brand/<int:pk>/delete/", views.brand_delete, name="brand_delete"),
    path("app/settings/", views.settings_page, name="settings_page"),
    path("app/export/", views.export_data, name="export_data"),
    path("app/account/delete/", views.delete_account, name="delete_account"),
    path("app/idea/<int:pk>/", views.session_detail, name="session_detail"),
    path("app/idea/<int:pk>/revise/", views.regenerate_session, name="regenerate_session"),
    path("app/idea/<int:pk>/brief/", views.update_brief, name="update_brief"),
    path("app/idea/<int:pk>/archive/", views.toggle_archive, name="toggle_archive"),
    path("app/idea/<int:pk>/delete/", views.delete_session, name="delete_session"),
    path("app/draft/<int:pk>/save/", views.update_draft, name="update_draft"),
    path("app/draft/<int:pk>/schedule/", views.schedule_draft, name="schedule_draft"),
    path("app/draft/<int:pk>/unschedule/", views.unschedule_draft, name="unschedule_draft"),
    path(
    "sessions/<int:session_id>/review/",
    views.brief_review,
    name="brief_review",
),
]
