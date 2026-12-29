from django.urls import path

from .api_views import DashboardStatsAPIView, InvoiceListAPIView
from .views import (
    InvoiceDetailView,
    InvoiceReanalyzeView,
    InvoiceReviewView,
    InvoiceUploadView,
)

app_name = 'invoices'

urlpatterns = [
    path('upload/', InvoiceUploadView.as_view(), name='upload'),
    path('<int:pk>/review/', InvoiceReviewView.as_view(), name='review'),
    path('<int:pk>/', InvoiceDetailView.as_view(), name='detail'),
    path('<int:pk>/reanalyze/', InvoiceReanalyzeView.as_view(), name='reanalyze'),
    # DRF API endpoints
    path('api/list/', InvoiceListAPIView.as_view(), name='api_list'),
    path('api/stats/', DashboardStatsAPIView.as_view(), name='api_stats'),
]
