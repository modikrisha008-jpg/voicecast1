from django.contrib import admin
from .models import BrandProfile, IdeaSession, PlatformDraft, Profile

admin.site.register(Profile)
admin.site.register(BrandProfile)
admin.site.register(IdeaSession)
admin.site.register(PlatformDraft)
