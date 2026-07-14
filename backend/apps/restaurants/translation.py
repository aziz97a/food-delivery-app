from modeltranslation.translator import register, TranslationOptions
from .models import RestaurantProfile, MenuCategory, MenuItem


@register(RestaurantProfile)
class RestaurantProfileTranslationOptions(TranslationOptions):
    fields = ('name', 'description', 'address')


@register(MenuCategory)
class MenuCategoryTranslationOptions(TranslationOptions):
    fields = ('name',)


@register(MenuItem)
class MenuItemTranslationOptions(TranslationOptions):
    fields = ('name', 'description')
