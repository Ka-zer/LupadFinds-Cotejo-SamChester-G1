from django.contrib import admin

from .models import Claim, ClaimAnswer, ClaimStatusLog


class ClaimAnswerInline(admin.TabularInline):
    model = ClaimAnswer
    extra = 0
    readonly_fields = ["question", "answer_text"]
    can_delete = False


class ClaimStatusLogInline(admin.TabularInline):
    model = ClaimStatusLog
    extra = 0
    readonly_fields = ["status", "changed_by", "note", "created_at"]
    can_delete = False


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ["id", "item_report", "claimant", "status", "created_at"]
    list_filter = ["status", "created_at"]
    search_fields = ["item_report__item_name", "claimant__username",
                     "claimant__email"]
    readonly_fields = ["created_at", "reviewed_by", "reviewed_at"]
    inlines = [ClaimAnswerInline, ClaimStatusLogInline]