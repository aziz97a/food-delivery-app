from django.contrib import admin
from modeltranslation.admin import TranslationAdmin
from .models import RestaurantProfile, MenuCategory, MenuItem, MenuItemOption


@admin.register(RestaurantProfile)
class RestaurantProfileAdmin(TranslationAdmin):
    list_display = ('name', 'user', 'opens_at', 'closes_at', 'avg_rating', 'is_active')
    search_fields = ('name', 'user__username')
    list_filter = ('is_active',)


@admin.register(MenuCategory)
class MenuCategoryAdmin(TranslationAdmin):
    list_display = ('name', 'restaurant', 'sort_order')
    list_filter = ('restaurant',)
    search_fields = ('name',)


@admin.register(MenuItem)
class MenuItemAdmin(TranslationAdmin):
    list_display = ('name', 'restaurant', 'category', 'price', 'is_available', 'prep_minutes')
    list_filter = ('restaurant', 'category', 'is_available')
    search_fields = ('name', 'description')


@admin.register(MenuItemOption)
class MenuItemOptionAdmin(admin.ModelAdmin):
    list_display = ('name', 'item')
    list_filter = ('item__restaurant',)
    search_fields = ('name',)
