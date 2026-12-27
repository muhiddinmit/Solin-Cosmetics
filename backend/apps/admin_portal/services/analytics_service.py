"""Executive KPI, sales time-series, and catalog analytics aggregations."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from apps.accounts.models import User
from apps.ai_assistant.models import AIConfiguration, ChatConversation, ChatMessage
from apps.catalog.models import Category, Inventory, Product
from apps.cms.models import ContactMessage, NewsletterSubscriber
from apps.orders.models import Order
from apps.payments.models import Payment
from apps.reviews.models import Review


def build_dashboard_overview_metrics() -> dict:
    now = timezone.now()
    start_14d = (now - timedelta(days=13)).replace(hour=0, minute=0, second=0, microsecond=0)

    paid_orders_qs = Order.objects.filter(
        payment_status__in=[
            Order.PaymentStatus.PAID,
            Order.PaymentStatus.PARTIALLY_REFUNDED,
        ]
    )
    gross_revenue = paid_orders_qs.aggregate(
        total=Coalesce(Sum("grand_total"), Decimal("0.00"))
    )["total"]
    total_refunded = Payment.objects.aggregate(
        total=Coalesce(Sum("refunded_amount"), Decimal("0.00"))
    )["total"]
    net_revenue = max(Decimal("0.00"), gross_revenue - total_refunded)

    total_orders = Order.objects.count()
    pending_orders = Order.objects.filter(
        status__in=[
            Order.Status.PENDING_PAYMENT,
            Order.Status.CONFIRMED,
            Order.Status.PROCESSING,
        ]
    ).count()

    total_customers = User.objects.filter(role=User.Role.CUSTOMER).count()
    total_products = Product.objects.count()
    active_products = Product.objects.filter(is_active=True).count()
    low_stock_variants = Inventory.objects.filter(
        variant__is_active=True,
        variant__product__is_active=True,
        quantity_on_hand__lte=F("quantity_reserved") + F("low_stock_threshold"),
    ).count()

    pending_reviews = Review.objects.filter(
        moderation_status=Review.ModerationStatus.PENDING
    ).count()
    open_inquiries = ContactMessage.objects.filter(
        status__in=[ContactMessage.Status.NEW, ContactMessage.Status.IN_PROGRESS]
    ).count()
    newsletter_subscribers = NewsletterSubscriber.objects.filter(is_active=True).count()

    # 14-day revenue & order trend series
    daily_rows = (
        Order.objects.filter(created_at__gte=start_14d)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(
            orders_count=Count("id"),
            revenue=Coalesce(
                Sum(
                    "grand_total",
                    filter=Q(
                        payment_status__in=[
                            Order.PaymentStatus.PAID,
                            Order.PaymentStatus.PARTIALLY_REFUNDED,
                        ]
                    ),
                ),
                Decimal("0.00"),
            ),
        )
        .order_by("day")
    )
    by_day = {
        row["day"].isoformat(): {
            "revenue": str(row["revenue"]),
            "orders": row["orders_count"],
        }
        for row in daily_rows
        if row["day"]
    }

    revenue_series = []
    for offset in range(14):
        d_str = (start_14d + timedelta(days=offset)).date().isoformat()
        entry = by_day.get(d_str, {"revenue": "0.00", "orders": 0})
        revenue_series.append(
            {
                "date": d_str,
                "revenue": entry["revenue"],
                "orders": entry["orders"],
            }
        )

    # Recent orders
    recent_orders = [
        {
            "id": str(o.id),
            "order_number": o.order_number,
            "customer_name": o.recipient_name or o.user.full_name,
            "customer_email": o.recipient_email or o.user.email,
            "status": o.status,
            "payment_status": o.payment_status,
            "grand_total": str(o.grand_total),
            "currency": o.currency,
            "created_at": o.created_at.isoformat(),
        }
        for o in Order.objects.select_related("user").order_by("-created_at")[:8]
    ]

    # Best-selling products
    best_sellers = []
    for p in (
        Product.objects.select_related("brand", "category")
        .prefetch_related("variants__inventory")
        .order_by("-total_sold", "-average_rating")[:6]
    ):
        stock = sum(
            v.inventory.available_quantity
            for v in p.variants.all()
            if v.is_active and hasattr(v, "inventory")
        )
        best_sellers.append(
            {
                "id": str(p.id),
                "sku_prefix": p.sku_prefix,
                "name": p.name,
                "brand_name": p.brand.name,
                "category_name": p.category.name,
                "effective_price": str(p.effective_price),
                "total_sold": p.total_sold,
                "available_stock": stock,
                "is_active": p.is_active,
            }
        )

    # Main category distribution
    category_breakdown = []
    for cat in Category.objects.filter(parent__isnull=True).order_by("display_order", "name"):
        prods = Product.objects.filter(Q(category=cat) | Q(category__parent=cat))
        agg = prods.aggregate(
            prod_count=Count("id"),
            units_sold=Coalesce(Sum("total_sold"), 0),
        )
        category_breakdown.append(
            {
                "category_name": cat.name,
                "product_count": agg["prod_count"],
                "units_sold": agg["units_sold"],
            }
        )

    return {
        "kpis": {
            "total_revenue": str(net_revenue),
            "gross_revenue": str(gross_revenue),
            "total_refunded": str(total_refunded),
            "total_orders": total_orders,
            "pending_orders": pending_orders,
            "total_customers": total_customers,
            "total_products": total_products,
            "active_products": active_products,
            "low_stock_variants": low_stock_variants,
            "pending_reviews": pending_reviews,
            "open_inquiries": open_inquiries,
            "newsletter_subscribers": newsletter_subscribers,
        },
        "revenue_series": revenue_series,
        "category_breakdown": category_breakdown,
        "recent_orders": recent_orders,
        "best_selling_products": best_sellers,
    }


def build_ai_conversation_analytics() -> dict:
    cfg = AIConfiguration.get_solo()
    total_conversations = ChatConversation.objects.count()
    total_messages = ChatMessage.objects.count()
    user_messages = ChatMessage.objects.filter(role=ChatMessage.Role.USER).count()
    assistant_messages = ChatMessage.objects.filter(role=ChatMessage.Role.ASSISTANT).count()

    top_recommended = (
        Product.objects.annotate(rec_count=Count("chat_recommendations"))
        .filter(rec_count__gt=0)
        .select_related("brand")
        .order_by("-rec_count", "-total_sold")[:6]
    )

    recent_convs = [
        {
            "id": str(c.id),
            "title": c.title,
            "customer": c.user.email if c.user_id else "Guest Visitor",
            "message_count": c.messages.count(),
            "context": c.customer_context_snapshot,
            "updated_at": c.updated_at.isoformat(),
        }
        for c in ChatConversation.objects.select_related("user").order_by("-updated_at")[:8]
    ]

    return {
        "is_enabled": cfg.is_enabled,
        "active_provider": cfg.active_provider,
        "model_name": cfg.model_name,
        "total_conversations": total_conversations,
        "total_messages": total_messages,
        "user_messages": user_messages,
        "assistant_messages": assistant_messages,
        "top_recommended_products": [
            {
                "id": str(p.id),
                "name": p.name,
                "brand_name": p.brand.name,
                "recommendations_count": p.rec_count,
            }
            for p in top_recommended
        ],
        "recent_conversations": recent_convs,
    }
