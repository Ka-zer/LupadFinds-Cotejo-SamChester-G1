from django.urls import path

from . import views

urlpatterns = [
    path("", views.NotificationListView.as_view(), name="notification_list"),
    path("mark-all-read/", views.MarkAllReadView.as_view(),
         name="notification_mark_all_read"),
    path("clear-read/", views.ClearReadView.as_view(), name="notification_clear_read"),
    path("<int:pk>/open/", views.NotificationOpenView.as_view(),
         name="notification_open"),
    path("<int:pk>/toggle/", views.NotificationToggleView.as_view(),
         name="notification_toggle"),
    path("<int:pk>/delete/", views.NotificationDeleteView.as_view(),
         name="notification_delete"),
]