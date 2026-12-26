from django.contrib import admin
from .models import Payment, PaymentTransaction, PaymentWebhookEvent

admin.site.register(Payment)
admin.site.register(PaymentTransaction)
admin.site.register(PaymentWebhookEvent)
