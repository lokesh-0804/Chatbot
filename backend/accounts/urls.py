from django.urls import path

from accounts import views

urlpatterns = [
    path("config/", views.AuthConfigView.as_view(), name="auth-config"),
    path("google/", views.GoogleAuthView.as_view(), name="google-auth"),
    path("profile/", views.ProfileView.as_view(), name="user-profile"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
]
