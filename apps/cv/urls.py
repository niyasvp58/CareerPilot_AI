from django.urls import path

from . import views

app_name = "cv"

urlpatterns = [
    path("", views.cv_list, name="list"),
    path("upload/", views.cv_upload, name="upload"),
    path("<int:pk>/download/", views.cv_download, name="download"),
    path("<int:pk>/delete/", views.cv_delete, name="delete"),
]
