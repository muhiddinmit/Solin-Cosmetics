from django.contrib import admin
from .models import AdminActivityLog, AdminSession

admin.site.register(AdminSession)
admin.site.register(AdminActivityLog)
