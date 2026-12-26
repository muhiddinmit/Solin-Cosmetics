from django.contrib import admin
from .models import Review, ReviewHelpfulVote, ReviewImage

admin.site.register(Review)
admin.site.register(ReviewImage)
admin.site.register(ReviewHelpfulVote)
