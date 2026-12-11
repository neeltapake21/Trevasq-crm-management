from datetime import datetime, timezone, timedelta
from typing import Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.app.models.entities import (
    Contact,
    Product,
    Subscription,
    SuppressionRecord,
    Campaign,
    CampaignRecipient,
    EmailEvent,
    NewsletterSubscriber,
    NewsletterRecipient,
    ProspectTargetedEmail,
)


def _to_naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def get_analytics_overview(db: Session) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    now_naive = now.replace(tzinfo=None)
    month_ago = now_naive - timedelta(days=30)

    # 1. KPIs (strictly computed from database)
    total_contacts = db.query(Contact).filter(Contact.deleted_at == None).count()
    new_leads_month = (
        db.query(Contact)
        .filter(Contact.deleted_at == None, Contact.created_at >= month_ago)
        .count()
    )

    active_subscribers = (
        db.query(Subscription.contact_id)
        .filter(Subscription.status == "subscribed")
        .distinct()
        .count()
    )
    newsletter_active = (
        db.query(NewsletterSubscriber)
        .filter(NewsletterSubscriber.status == "active", NewsletterSubscriber.consent_given == True)
        .count()
    )

    unsubscribed_count = (
        db.query(Subscription.contact_id)
        .filter(Subscription.status == "unsubscribed")
        .distinct()
        .count()
    ) + db.query(NewsletterSubscriber).filter(NewsletterSubscriber.status == "unsubscribed").count()

    globally_suppressed = (
        db.query(SuppressionRecord).filter(SuppressionRecord.scope == "global").count()
    )

    total_campaigns = db.query(Campaign).count()

    # Email recipient stats across CampaignRecipient, NewsletterRecipient, ProspectTargetedEmail
    camp_sent = (
        db.query(CampaignRecipient)
        .filter(CampaignRecipient.status.in_(("sent", "delivered")))
        .count()
    )
    nl_sent = (
        db.query(NewsletterRecipient)
        .filter(NewsletterRecipient.status.in_(("sent", "delivered", "opened", "clicked")))
        .count()
    )
    pr_sent = (
        db.query(ProspectTargetedEmail)
        .filter(ProspectTargetedEmail.status.in_(("sent", "replied")))
        .count()
    )
    emails_sent = camp_sent + nl_sent + pr_sent

    camp_delivered = (
        db.query(CampaignRecipient)
        .filter(CampaignRecipient.status == "delivered")
        .count()
    )
    if camp_delivered == 0 and camp_sent > 0:
        camp_delivered = camp_sent
    nl_delivered = (
        db.query(NewsletterRecipient)
        .filter(NewsletterRecipient.status.in_(("delivered", "opened", "clicked")))
        .count()
    )
    if nl_delivered == 0 and nl_sent > 0:
        nl_delivered = nl_sent
    delivered_count = camp_delivered + nl_delivered + pr_sent

    delivery_rate = round((delivered_count / emails_sent * 100), 1) if emails_sent > 0 else 0.0

    kpis = {
        "total_contacts": total_contacts,
        "new_leads_this_month": new_leads_month,
        "active_subscribers": active_subscribers + newsletter_active,
        "unsubscribed_contacts": unsubscribed_count,
        "globally_suppressed_contacts": globally_suppressed,
        "total_campaigns": total_campaigns,
        "emails_sent": emails_sent,
        "delivered_count": delivered_count,
        "delivery_rate": delivery_rate,
    }

    # 2. Leads by Source
    source_counts = (
        db.query(Contact.lead_source, func.count(Contact.id))
        .filter(Contact.deleted_at == None)
        .group_by(Contact.lead_source)
        .all()
    )
    leads_by_source = [{"source": s or "website", "count": count} for s, count in source_counts]

    # 3. Subscribers by Product
    products = db.query(Product).all()
    subscribers_by_product = []
    for p in products:
        sub_count = (
            db.query(Subscription)
            .filter(Subscription.product_id == p.id, Subscription.status == "subscribed")
            .count()
        )
        unsub_count = (
            db.query(Subscription)
            .filter(Subscription.product_id == p.id, Subscription.status == "unsubscribed")
            .count()
        )
        subscribers_by_product.append(
            {
                "product_name": p.name,
                "product_slug": p.slug,
                "subscribers": sub_count,
                "unsubscribed": unsub_count,
            }
        )

    # 4. Campaign Performance
    campaigns = db.query(Campaign).order_by(Campaign.created_at.desc()).limit(8).all()
    campaign_performance = []
    for c in campaigns:
        sent = (
            db.query(CampaignRecipient)
            .filter(
                CampaignRecipient.campaign_id == c.id,
                CampaignRecipient.status.in_(("sent", "delivered")),
            )
            .count()
        )
        delivered = (
            db.query(CampaignRecipient)
            .filter(CampaignRecipient.campaign_id == c.id, CampaignRecipient.status == "delivered")
            .count()
        ) or sent
        failed = (
            db.query(CampaignRecipient)
            .filter(CampaignRecipient.campaign_id == c.id, CampaignRecipient.status == "failed")
            .count()
        )
        opens = (
            db.query(EmailEvent)
            .join(CampaignRecipient)
            .filter(CampaignRecipient.campaign_id == c.id, EmailEvent.event_type == "opened")
            .count()
        )
        clicks = (
            db.query(EmailEvent)
            .join(CampaignRecipient)
            .filter(CampaignRecipient.campaign_id == c.id, EmailEvent.event_type == "clicked")
            .count()
        )
        unsubs = (
            db.query(EmailEvent)
            .join(CampaignRecipient)
            .filter(CampaignRecipient.campaign_id == c.id, EmailEvent.event_type == "unsubscribed")
            .count()
        )
        campaign_performance.append(
            {
                "id": c.id,
                "name": c.name,
                "product": c.product.name if c.product else "N/A",
                "product_name": c.product.name if c.product else "N/A",
                "status": c.status,
                "sent": sent,
                "sent_count": sent,
                "failed": failed,
                "opens": opens,
                "clicks": clicks,
                "delivery_rate": round((delivered / sent * 100), 1) if sent > 0 else 0.0,
                "open_rate": round((opens / delivered * 100), 1) if delivered > 0 else 0.0,
                "click_rate": round((clicks / delivered * 100), 1) if delivered > 0 else 0.0,
                "unsubscribed_count": unsubs,
                "created_at": c.created_at.strftime("%b %d"),
            }
        )

    # 5. Leads over time (past 6 calendar months from real Contact rows)
    leads_over_time = []
    cur_year, cur_month = now_naive.year, now_naive.month
    months_list = []
    for i in range(5, -1, -1):
        m = cur_month - i
        y = cur_year
        while m <= 0:
            m += 12
            y -= 1
        months_list.append((y, m))

    for y, m in months_list:
        start_d = datetime(y, m, 1)
        end_d = datetime(y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1)
        cnt = (
            db.query(Contact)
            .filter(
                Contact.deleted_at == None,
                Contact.created_at >= start_d,
                Contact.created_at < end_d,
            )
            .count()
        )
        leads_over_time.append({"month": start_d.strftime("%b %Y"), "leads": cnt})

    # 6. Email delivery trends over last 7 actual days
    email_delivery_trends = []
    for i in range(6, -1, -1):
        day_start = (now_naive - timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day_start + timedelta(days=1)
        d_camp_sent = (
            db.query(CampaignRecipient)
            .filter(
                CampaignRecipient.sent_at != None,
                CampaignRecipient.sent_at >= day_start,
                CampaignRecipient.sent_at < day_end,
                CampaignRecipient.status.in_(("sent", "delivered")),
            )
            .count()
        )
        d_nl_sent = (
            db.query(NewsletterRecipient)
            .filter(
                NewsletterRecipient.sent_at != None,
                NewsletterRecipient.sent_at >= day_start,
                NewsletterRecipient.sent_at < day_end,
                NewsletterRecipient.status.in_(("sent", "delivered", "opened", "clicked")),
            )
            .count()
        )
        d_pr_sent = (
            db.query(ProspectTargetedEmail)
            .filter(
                ProspectTargetedEmail.sent_at != None,
                ProspectTargetedEmail.sent_at >= day_start,
                ProspectTargetedEmail.sent_at < day_end,
                ProspectTargetedEmail.status.in_(("sent", "replied")),
            )
            .count()
        )
        total_day_sent = d_camp_sent + d_nl_sent + d_pr_sent
        d_camp_del = (
            db.query(CampaignRecipient)
            .filter(
                CampaignRecipient.sent_at != None,
                CampaignRecipient.sent_at >= day_start,
                CampaignRecipient.sent_at < day_end,
                CampaignRecipient.status == "delivered",
            )
            .count()
        ) or d_camp_sent
        total_day_delivered = d_camp_del + d_nl_sent + d_pr_sent
        email_delivery_trends.append(
            {
                "day": day_start.strftime("%b %d"),
                "sent": total_day_sent,
                "delivered": total_day_delivered,
            }
        )

    # 7. Unsubscribe trends over last 4 weeks from real unsubscription timestamps
    unsubscribe_trends = []
    for w in range(4, 0, -1):
        w_start = now_naive - timedelta(weeks=w)
        w_end = now_naive - timedelta(weeks=w - 1)
        sub_unsubs = (
            db.query(Subscription)
            .filter(
                Subscription.unsubscribed_at != None,
                Subscription.unsubscribed_at >= w_start,
                Subscription.unsubscribed_at < w_end,
            )
            .count()
        )
        nl_unsubs = (
            db.query(NewsletterSubscriber)
            .filter(
                NewsletterSubscriber.unsubscribed_at != None,
                NewsletterSubscriber.unsubscribed_at >= w_start,
                NewsletterSubscriber.unsubscribed_at < w_end,
            )
            .count()
        )
        unsubscribe_trends.append(
            {
                "period": f"Week {5 - w}",
                "unsubscribes": sub_unsubs + nl_unsubs,
            }
        )

    return {
        "kpis": kpis,
        "leads_over_time": leads_over_time,
        "leads_by_source": leads_by_source,
        "subscribers_by_product": subscribers_by_product,
        "campaign_performance": campaign_performance,
        "email_delivery_trends": email_delivery_trends,
        "unsubscribe_trends": unsubscribe_trends,
    }
