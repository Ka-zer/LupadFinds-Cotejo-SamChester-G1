from django.urls import path

from . import views

urlpatterns = [
    path("", views.SummaryReportView.as_view(), name="summary_report"),
    path("export/<str:table>/", views.SummaryExportView.as_view(),
         name="summary_export"),
]