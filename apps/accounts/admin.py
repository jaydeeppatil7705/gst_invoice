from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'organization', 'role_title', 'is_staff')
    fieldsets = UserAdmin.fieldsets + (
        ('Organization Details', {'fields': ('organization', 'role_title')}),
    )
