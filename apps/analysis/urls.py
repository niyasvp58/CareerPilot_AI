from django.urls import path

from . import views

app_name = "analysis"

urlpatterns = [
    path("", views.analysis_list, name="list"),
    path("run/", views.analysis_run, name="run"),
    path("<int:pk>/", views.analysis_detail, name="detail"),
]
