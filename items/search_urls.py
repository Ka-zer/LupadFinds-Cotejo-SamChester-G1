from django.urls import path
from . import search_views

urlpatterns = [
    path("browse/", search_views.ItemSearchView.as_view(), name="item_search"),
    path("browse/<int:pk>/", search_views.ItemDetailView.as_view(), name="item_detail"),
]