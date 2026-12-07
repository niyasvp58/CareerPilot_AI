"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.core.urls")),
    path("applications/", include("apps.applications.urls")),
    path("accounts/", include("apps.accounts.urls")),
    # Only the Google provider's own login/callback URLs - mounted under
    # accounts/google/ so they can never collide with our own
    # accounts/login/, accounts/register/, etc. Resulting paths:
    # accounts/google/login/ (name "google_login") and
    # accounts/google/login/callback/ (name "google_callback").
    path("accounts/", include("allauth.socialaccount.providers.google.urls")),
    # Only for the "socialaccount_login_cancelled"/"socialaccount_login_error"
    # URL names allauth's error handling needs internally when a user cancels
    # on Google's consent screen or the OAuth exchange fails - NOT allauth's
    # own signup/account-connections UI, which we deliberately don't use.
    # Mounted at a distinct prefix so it can never collide with our own
    # accounts/login/, accounts/register/, etc.
    path("accounts/social/", include("allauth.socialaccount.urls")),
    path("cv/", include("apps.cv.urls")),
    path("analysis/", include("apps.analysis.urls")),
]
