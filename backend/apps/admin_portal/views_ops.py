"""
Admin Dashboard operational APIs: orders, customers, coupons, inquiries,
review moderation, AI configuration/analytics, and audit logs.
"""
from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.models import User
from apps.ai_assistant.models import AIConfiguration
from apps.cart.models import Coupon
from apps.cms.models import ContactMessage, NewsletterSubscriber
from apps.common.pagination import StandardResultsSetPagination
from apps.common.permissions import IsAdminOrAbove, IsSuperAdmin
from apps.orders.models import Order, OrderStatusHistory
from apps.payments.serializers import AdminRefundInputSerializer
from apps.payments.services import process_admin_order_refund
from apps.reviews.models import Review
from .models import AdminActivityLog
from .serializers import (
    AdminActivityLogSerializer,
    AdminAIConfigurationSerializer,
    AdminContactMessageSerializer,
    AdminCouponSerializer,
    AdminCustomerSerializer,
    AdminNewsletterSubscriberSerializer,
    AdminOrderSerializer,
    AdminReviewModerationSerializer,
)
from .services.analytics_service import build_ai_conversation_analytics
from .services.audit_service import record_admin_action, recalculate_product_rating
from .views_auth import AdminBaseAPIView

# Allowed fulfilment transitions (payment-driven transitions happen via payment confirmation).
ORDER_TRANSITIONS = {
    Order.Status.PENDING_PAYMENT: {Order.Status.CANCELLED},
    Order.Status.CONFIRMED: {Order.Status.PROCESSING, Order.Status.CANCELLED},
    Order.Status.PROCESSING: {Order.Status.SHIPPED, Order.Status.CANCELLED},
    Order.Status.SHIPPED: {Order.Status.DELIVERED},
    Order.Status.DELIVERED: set(),
    Order.Status.CANCELLED: set(),
    Order.Status.REFUNDED: set(),
}


def _paginate(request, queryset, serializer_cls, view):
    paginator = StandardResultsSetPagination()
    page = paginator.paginate_queryset(queryset, request, view=view)
    return paginator.get_paginated_response(serializer_cls(page, many=True).data)


class AdminOrderListView(AdminBaseAPIView):
    def get(self, request):
        qs = (
            Order.objects.select_related("user")
            .prefetch_related("items", "payments__transactions", "status_history__changed_by")
            .order_by("-created_at")
        )
        p = request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("payment_status"):
            qs = qs.filter(payment_status=p["payment_status"])
        q = (p.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(order_number__icontains=q)
                | Q(recipient_email__icontains=q)
                | Q(recipient_name__icontains=q)
            )
        return _paginate(request, qs, AdminOrderSerializer, self)


class AdminOrderDetailView(AdminBaseAPIView):
    def _get(self, order_number):
        return get_object_or_404(
            Order.objects.select_related("user").prefetch_related(
                "items", "payments__transactions", "status_history__changed_by"
            ),
            order_number=order_number,
        )

    def get(self, request, order_number):
        return Response({"order": AdminOrderSerializer(self._get(order_number)).data})

    @transaction.atomic
    def patch(self, request, order_number):
        order = self._get(order_number)
        data = request.data
        changes: dict = {}

        new_status = data.get("status")
        if new_status and new_status != order.status:
            allowed = ORDER_TRANSITIONS.get(order.status, set())
            if new_status not in allowed:
                raise ValidationError(
                    {"status": f"Cannot move order from {order.status} to {new_status}."}
                )
            now = timezone.now()
            if new_status == Order.Status.SHIPPED:
                order.shipped_at = now
            elif new_status == Order.Status.DELIVERED:
                order.delivered_at = now
            elif new_status == Order.Status.CANCELLED:
                if order.payment_status == Order.PaymentStatus.PAID:
                    raise ValidationError(
                        {"status": "Paid orders must be refunded through the payment gateway before cancelling."}
                    )
                order.cancelled_at = now
            OrderStatusHistory.objects.create(
                order=order,
                from_status=order.status,
                to_status=new_status,
                note=(data.get("note") or "")[:300],
                changed_by=request.user,
            )
            changes["status"] = [order.status, new_status]
            order.status = new_status

        for field in ("tracking_carrier", "tracking_number"):
            if field in data:
                new_val = str(data[field] or "")[:100]
                if new_val != getattr(order, field):
                    changes[field] = [getattr(order, field), new_val]
                    setattr(order, field, new_val)

        order.save()
        if changes:
            record_admin_action(
                request,
                action=AdminActivityLog.Action.STATUS_CHANGE,
                target_module="ORDERS",
                target_id=order.order_number,
                summary=f"Updated order {order.order_number}.",
                changes_diff=changes,
            )
        return Response({"success": True, "order": AdminOrderSerializer(self._get(order_number)).data})


class AdminOrderRefundView(AdminBaseAPIView):
    """Executes full or partial gateway refund (ADMIN / SUPER_ADMIN only)."""

    permission_classes = [IsAdminOrAbove]

    def post(self, request, order_number: str):
        serializer = AdminRefundInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        order, _payment = process_admin_order_refund(
            request.user,
            request,
            order_number=order_number,
            refund_amount_krw=data.get("refund_amount"),
            reason=data.get("reason", ""),
            restock=data.get("restock", False),
        )
        hydrated = Order.objects.select_related("user").prefetch_related(
            "items", "payments__transactions", "status_history__changed_by"
        ).get(pk=order.pk)
        return Response(
            {
                "success": True,
                "message": f"Refund processed on order {hydrated.order_number}.",
                "order": AdminOrderSerializer(hydrated).data,
            }
        )


class AdminCustomerListView(AdminBaseAPIView):
    permission_classes = [IsAdminOrAbove]

    def get(self, request):
        qs = (
            User.objects.select_related("profile")
            .annotate(
                order_count=Count("orders", distinct=True),
                total_spent=Coalesce(
                    Sum(
                        "orders__grand_total",
                        filter=Q(orders__payment_status=Order.PaymentStatus.PAID),
                    ),
                    Value(Decimal("0.00")),
                    output_field=DecimalField(max_digits=14, decimal_places=2),
                ),
            )
            .order_by("-date_joined")
        )
        role = request.query_params.get("role")
        qs = qs.filter(role=role) if role else qs.filter(role=User.Role.CUSTOMER)
        q = (request.query_params.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
            )
        return _paginate(request, qs, AdminCustomerSerializer, self)


class AdminCustomerDetailView(AdminBaseAPIView):
    permission_classes = [IsAdminOrAbove]

    @transaction.atomic
    def patch(self, request, user_id):
        target = get_object_or_404(User, pk=user_id)
        data = request.data
        actor = request.user
        is_super = actor.role == User.Role.SUPER_ADMIN or actor.is_superuser

        # Only Super Admins may touch privileged accounts or assign roles.
        if target.role != User.Role.CUSTOMER and not is_super:
            raise PermissionDenied("Only Super Admins can modify staff or admin accounts.")
        if "role" in data and data["role"] != target.role:
            if not is_super:
                raise PermissionDenied("Only Super Admins can assign roles.")
            if data["role"] not in User.Role.values:
                raise ValidationError({"role": "Invalid role."})
            if target.pk == actor.pk:
                raise ValidationError({"role": "You cannot change your own role."})

        if "is_active" in data and target.pk == actor.pk and not data["is_active"]:
            raise ValidationError({"is_active": "You cannot deactivate your own account."})

        changes = {}
        for field in ("first_name", "last_name", "phone_number", "role", "is_active"):
            if field in data and data[field] != getattr(target, field):
                changes[field] = [getattr(target, field), data[field]]
                setattr(target, field, data[field])
        target.save()

        if changes.get("is_active") and not target.is_active:
            target.admin_sessions.filter(revoked_at__isnull=True).update(revoked_at=timezone.now())

        record_admin_action(
            request,
            action=AdminActivityLog.Action.UPDATE,
            target_module="CUSTOMERS",
            target_id=str(target.id),
            summary=f"Updated account {target.email}.",
            changes_diff=changes,
        )
        return Response({"success": True, "customer": AdminCustomerSerializer(target).data})


class AdminCouponListCreateView(AdminBaseAPIView):
    def get(self, request):
        return Response(
            {"coupons": AdminCouponSerializer(Coupon.objects.order_by("-created_at"), many=True).data}
        )

    def post(self, request):
        serializer = AdminCouponSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        coupon = serializer.save()
        record_admin_action(
            request,
            action=AdminActivityLog.Action.CREATE,
            target_module="COUPONS",
            target_id=str(coupon.id),
            summary=f"Created coupon {coupon.code}.",
        )
        return Response(
            {"success": True, "coupon": AdminCouponSerializer(coupon).data},
            status=status.HTTP_201_CREATED,
        )


class AdminCouponDetailView(AdminBaseAPIView):
    def patch(self, request, coupon_id):
        coupon = get_object_or_404(Coupon, pk=coupon_id)
        serializer = AdminCouponSerializer(coupon, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        coupon = serializer.save()
        record_admin_action(
            request,
            action=AdminActivityLog.Action.UPDATE,
            target_module="COUPONS",
            target_id=str(coupon.id),
            summary=f"Updated coupon {coupon.code}.",
        )
        return Response({"success": True, "coupon": AdminCouponSerializer(coupon).data})

    def delete(self, request, coupon_id):
        coupon = get_object_or_404(Coupon, pk=coupon_id)
        code = coupon.code
        coupon.delete()
        record_admin_action(
            request,
            action=AdminActivityLog.Action.DELETE,
            target_module="COUPONS",
            target_id=str(coupon_id),
            summary=f"Deleted coupon {code}.",
        )
        return Response({"success": True, "deleted": True})


class AdminInquiryListView(AdminBaseAPIView):
    def get(self, request):
        qs = ContactMessage.objects.select_related("handled_by").order_by("-created_at")
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        subs = NewsletterSubscriber.objects.order_by("-created_at")[:200]
        paginator = StandardResultsSetPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        resp = paginator.get_paginated_response(AdminContactMessageSerializer(page, many=True).data)
        resp.data["newsletter_subscribers"] = AdminNewsletterSubscriberSerializer(subs, many=True).data
        return resp


class AdminInquiryDetailView(AdminBaseAPIView):
    def patch(self, request, inquiry_id):
        msg = get_object_or_404(ContactMessage, pk=inquiry_id)
        new_status = request.data.get("status")
        if new_status:
            if new_status not in ContactMessage.Status.values:
                raise ValidationError({"status": "Invalid status."})
            msg.status = new_status
            if new_status == ContactMessage.Status.RESOLVED:
                msg.resolved_at = timezone.now()
            msg.handled_by = request.user
        if "admin_notes" in request.data:
            msg.admin_notes = str(request.data["admin_notes"])[:5000]
        msg.save()
        record_admin_action(
            request,
            action=AdminActivityLog.Action.UPDATE,
            target_module="INQUIRIES",
            target_id=str(msg.id),
            summary=f"Updated inquiry from {msg.email} (status={msg.status}).",
        )
        return Response({"success": True, "inquiry": AdminContactMessageSerializer(msg).data})


class AdminReviewListView(AdminBaseAPIView):
    def get(self, request):
        qs = Review.objects.select_related("user", "product").order_by("-created_at")
        st = request.query_params.get("status", Review.ModerationStatus.PENDING)
        if st and st != "ALL":
            qs = qs.filter(moderation_status=st)
        return _paginate(request, qs, AdminReviewModerationSerializer, self)


class AdminReviewModerateView(AdminBaseAPIView):
    @transaction.atomic
    def post(self, request, review_id):
        review = get_object_or_404(Review.objects.select_related("product"), pk=review_id)
        decision = (request.data.get("decision") or "").upper()
        mapping = {
            "APPROVE": Review.ModerationStatus.APPROVED,
            "REJECT": Review.ModerationStatus.REJECTED,
        }
        if decision not in mapping:
            raise ValidationError({"decision": "Use APPROVE or REJECT."})
        review.moderation_status = mapping[decision]
        review.admin_moderation_note = str(request.data.get("note") or "")[:300]
        review.moderated_by = request.user
        review.moderated_at = timezone.now()
        review.save()
        recalculate_product_rating(review.product)
        record_admin_action(
            request,
            action=AdminActivityLog.Action.MODERATE,
            target_module="REVIEWS",
            target_id=str(review.id),
            summary=f"{decision.title()}d review on '{review.product.name}'.",
        )
        return Response({"success": True, "review": AdminReviewModerationSerializer(review).data})


class AdminReviewDeleteView(AdminBaseAPIView):
    @transaction.atomic
    def delete(self, request, review_id):
        review = get_object_or_404(Review.objects.select_related("product"), pk=review_id)
        product = review.product
        review.delete()
        recalculate_product_rating(product)
        record_admin_action(
            request,
            action=AdminActivityLog.Action.DELETE,
            target_module="REVIEWS",
            target_id=str(review_id),
            summary=f"Deleted review on '{product.name}'.",
        )
        return Response({"success": True, "deleted": True})


class AdminAISettingsView(AdminBaseAPIView):
    permission_classes = [IsAdminOrAbove]

    def get(self, request):
        return Response(
            {
                "config": AdminAIConfigurationSerializer(AIConfiguration.get_solo()).data,
                "analytics": build_ai_conversation_analytics(),
            }
        )

    @transaction.atomic
    def put(self, request):
        cfg = AIConfiguration.get_solo()
        serializer = AdminAIConfigurationSerializer(cfg, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        cfg = serializer.save(updated_by=request.user)
        record_admin_action(
            request,
            action=AdminActivityLog.Action.CONFIG_CHANGE,
            target_module="AI",
            target_id=str(cfg.id),
            summary=f"AI assistant configured (enabled={cfg.is_enabled}, provider={cfg.active_provider}, model={cfg.model_name}).",
        )
        return Response({"success": True, "config": AdminAIConfigurationSerializer(cfg).data})


class AdminAuditLogListView(AdminBaseAPIView):
    permission_classes = [IsAdminOrAbove]

    def get(self, request):
        qs = AdminActivityLog.objects.select_related("actor").order_by("-created_at")
        if request.query_params.get("module"):
            qs = qs.filter(target_module=request.query_params["module"])
        if request.query_params.get("action"):
            qs = qs.filter(action=request.query_params["action"])
        return _paginate(request, qs, AdminActivityLogSerializer, self)
