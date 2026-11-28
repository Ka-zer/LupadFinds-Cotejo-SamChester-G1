from django.contrib import admin

from .models import Category, ItemReport, Location, VerificationQuestion


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    search_fields = ["name"]


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    search_fields = ["name"]


class VerificationQuestionInline(admin.TabularInline):
    model = VerificationQuestion
    extra = 1
    fields = ["position", "question_text", "correct_answer"]


@admin.register(ItemReport)
class ItemReportAdmin(admin.ModelAdmin):
    list_display = ["item_name", "report_type", "category", "location",
                    "user", "status", "item_date"]
    list_filter = ["report_type", "status", "category"]
    search_fields = ["item_name", "description"]
    inlines = [VerificationQuestionInline]


@admin.register(VerificationQuestion)
class VerificationQuestionAdmin(admin.ModelAdmin):
    list_display = ["item_report", "position", "question_text"]
    list_filter = ["item_report__report_type"]
    search_fields = ["question_text", "item_report__item_name"]
