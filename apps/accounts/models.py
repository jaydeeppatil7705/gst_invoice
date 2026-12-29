from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Custom user model for GST Invoice Validation & Anomaly Detection system."""

    organization = models.CharField(max_length=150, blank=True, default='')
    role_title = models.CharField(max_length=80, blank=True, default='Finance Analyst')

    class Meta:
        db_table = 'users'
        ordering = ['username']

    def __str__(self) -> str:
        return self.username
