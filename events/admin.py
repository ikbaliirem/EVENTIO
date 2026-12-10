from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.db import transaction

from .emails import DECISION_STATUSES, send_application_decision_email
from .models import Announcement, Application, Club, ClubMembership, Event, Notification, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("Eventio", {"fields": ("role", "student_number")}),
    )
    list_display = ("username", "email", "role", "student_number", "is_active")
    list_filter = ("role", "is_active")


@admin.register(Club)
class ClubAdmin(admin.ModelAdmin):
    list_display = ("name", "created_by", "created_at")
    search_fields = ("name",)


@admin.register(ClubMembership)
class ClubMembershipAdmin(admin.ModelAdmin):
    list_display = ("club", "user", "role")
    list_filter = ("role",)


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "club", "start_at", "capacity", "status")
    list_filter = ("status", "club")
    search_fields = ("title", "location")


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("event", "student", "status", "reviewed_by", "created_at")
    list_filter = ("status",)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        # US9: a decision made from the admin panel also e-mails the student.
        if "status" in form.changed_data and obj.status in DECISION_STATUSES:
            transaction.on_commit(lambda: send_application_decision_email(obj))


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "club", "event", "created_by", "created_at")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "message", "is_read", "sent_at")
    list_filter = ("is_read",)
