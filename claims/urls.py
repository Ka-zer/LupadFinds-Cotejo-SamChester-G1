from django.urls import path

from . import views

urlpatterns = [
    path("", views.ClaimListView.as_view(), name="claim_list"),
    path("new/<int:item_pk>/", views.ClaimCreateView.as_view(), name="claim_create"),
    path("<int:pk>/", views.ClaimDetailView.as_view(), name="claim_detail"),
    path("<int:pk>/edit/", views.ClaimUpdateView.as_view(), name="claim_update"),
    path("<int:pk>/withdraw/", views.ClaimWithdrawView.as_view(), name="claim_withdraw"),
    path("<int:pk>/verify/", views.ClaimDecisionView.as_view(action="verify"),
         name="claim_verify"),
    path("<int:pk>/reject/", views.ClaimDecisionView.as_view(action="reject"),
         name="claim_reject"),
    path("<int:pk>/complete/", views.ClaimDecisionView.as_view(action="complete"),
         name="claim_complete"),
]
