from django.contrib import admin

from encounters.models import Condition, Encounter, MedicationRequest


@admin.register(Encounter)
class EncounterAdmin(admin.ModelAdmin):
    list_display = ("patient", "practitioner", "date", "status")
    list_filter = ("status",)


admin.site.register(Condition)
admin.site.register(MedicationRequest)
