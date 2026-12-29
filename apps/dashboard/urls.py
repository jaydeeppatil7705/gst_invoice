from django.urls import path

from .views import (
    AnomalyDetectionView,
    DashboardIndexView,
    DuplicateDetectionView,
    ValidationResultsView,
)

app_name = 'dashboard'

urlpatterns = [
    path('', DashboardIndexView.as_view(), name='index'),
    path('validations/', ValidationResultsView.as_view(), name='validations'),
    path('duplicates/', DuplicateDetectionView.as_view(), name='duplicates'),
    path('anomalies/', AnomalyDetectionView.as_view(), name='anomalies'),
]
