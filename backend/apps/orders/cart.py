import json
import hashlib
from decimal import Decimal
import redis as redis_lib
from django.conf import settings
from rest_framework.exceptions import APIException
from rest_framework import status

from apps.restaurants.models import MenuItem


class CartRestaurantMismatch(APIException):
    """Exception raised when a user tries to add items from a different restaurant to their cart."""
    status_code = status.HTTP_409_CONFLICT
    default_detail = 'Cannot add items from a different restaurant to the cart. Clear your cart first.'
    default_code = 'CART_RESTAURANT_MISMATCH'


class CartService:
    """Service class for managing user carts in Redis."""

    def __init__(self):
        self.r = redis_lib.from_url(settings.REDIS_URL, decode_responses=True)
        self.ttl = 86400  # 24 hours in seconds

    def _get_key(self, user_id):
        return f"cart:{user_id}"

    def _get_cart_item_id(self, menu_item_id, options):
        """Generate a deterministic unique ID for a cart item based on its ID and choices."""
        # Sort options list to ensure consistent hashing
        sorted_options = sorted(options, key=lambda x: str(x.get('name', '')) + str(x.get('choice', {}).get('label', '')))
        option_str = json.dumps(sorted_options, sort_keys=True)
        hash_str = f"{menu_item_id}:{option_str}"
        return hashlib.md5(hash_str.encode('utf-8')).hexdigest()

    def get_cart(self, user_id) -> dict:
        """Retrieve the current cart for a user.
        
        Returns:
            A dictionary containing:
            - 'restaurant_id': int or None
            - 'items': dict of cart items (keyed by cart_item_id)
        """
        key = self._get_key(user_id)
        data = self.r.get(key)
        if not data:
            return {'restaurant_id': None, 'items': {}}
        return json.loads(data)

    def _save_cart(self, user_id, cart_data):
        key = self._get_key(user_id)
        self.r.setex(key, self.ttl, json.dumps(cart_data))

    def validate_options(self, menu_item, options) -> list[dict]:
        """Return a canonical, server-priced representation of item options.

        Cart data is client controlled. In particular, ``extra_price`` must
        never be copied from the request: it is looked up from the restaurant's
        current MenuItemOption records instead.
        """
        if not isinstance(options, list):
            raise ValueError('Options must be a list.')

        available = {
            option.name: {
                str(choice.get('label')): choice.get('extra_price')
                for choice in option.choices
                if isinstance(choice, dict) and choice.get('label') is not None
            }
            for option in menu_item.options.all()
        }
        canonical = []
        selected_names = set()
        for selected in options:
            if not isinstance(selected, dict):
                raise ValueError('Each selected option must be an object.')
            name = selected.get('name')
            choice = selected.get('choice')
            label = choice.get('label') if isinstance(choice, dict) else None
            if not isinstance(name, str) or not isinstance(label, str):
                raise ValueError('Each selected option requires a name and choice label.')
            if name in selected_names:
                raise ValueError(f'Duplicate option selection: {name}.')
            if name not in available or label not in available[name]:
                raise ValueError(f'Invalid option selection: {name} / {label}.')
            selected_names.add(name)
            canonical.append({
                'name': name,
                'choice': {
                    'label': label,
                    'extra_price': str(Decimal(str(available[name][label]))),
                },
            })
        return canonical

    @staticmethod
    def calculate_options_extra(options) -> Decimal:
        return sum(
            (Decimal(str(option['choice']['extra_price'])) for option in options),
            Decimal('0.00'),
        )

    def add_item(self, user_id, menu_item_id, quantity=1, options=None) -> dict:
        """Add a menu item to the user's cart.
        
        Raises:
            CartRestaurantMismatch: If the item belongs to a different restaurant.
            ValueError: If the MenuItem is not found or is unavailable.
        """
        options = options or []
        if quantity < 1:
            raise ValueError('Quantity must be at least one.')

        try:
            menu_item = MenuItem.objects.select_related('restaurant').prefetch_related('options').get(id=menu_item_id)
        except MenuItem.DoesNotExist:
            raise ValueError("Menu item not found.")

        if not menu_item.is_available or not menu_item.restaurant.is_active:
            raise ValueError("This menu item is currently unavailable.")

        cart = self.get_cart(user_id)
        restaurant_id = menu_item.restaurant.id

        # Validate same restaurant
        if cart['restaurant_id'] is not None and cart['restaurant_id'] != restaurant_id:
            raise CartRestaurantMismatch()

        # Update restaurant_id if it's the first item
        if cart['restaurant_id'] is None:
            cart['restaurant_id'] = restaurant_id

        options = self.validate_options(menu_item, options)

        # Generate unique cart item ID
        cart_item_id = self._get_cart_item_id(menu_item_id, options)

        # Add or update item in cart
        if cart_item_id in cart['items']:
            cart['items'][cart_item_id]['quantity'] += quantity
        else:
            cart['items'][cart_item_id] = {
                'id': cart_item_id,
                'menu_item_id': menu_item_id,
                'quantity': quantity,
                'options': options,
                'name': menu_item.name,
                'price': str(menu_item.price),  # Store as string to preserve decimal
            }

        self._save_cart(user_id, cart)
        return cart

    def update_item(self, user_id, item_id, quantity) -> dict:
        """Update the quantity of a specific cart item."""
        cart = self.get_cart(user_id)
        if item_id in cart['items']:
            if quantity <= 0:
                return self.remove_item(user_id, item_id)
            else:
                cart['items'][item_id]['quantity'] = quantity
                self._save_cart(user_id, cart)
        return cart

    def remove_item(self, user_id, item_id) -> dict:
        """Remove a specific item from the cart."""
        cart = self.get_cart(user_id)
        if item_id in cart['items']:
            del cart['items'][item_id]
            
            # Reset restaurant_id if cart is empty
            if not cart['items']:
                cart['restaurant_id'] = None
                
            self._save_cart(user_id, cart)
        return cart

    def clear(self, user_id) -> None:
        """Delete the user's cart from Redis."""
        key = self._get_key(user_id)
        self.r.delete(key)

    def calculate_subtotal(self, user_id) -> Decimal:
        """Calculate the subtotal of all items currently in the cart."""
        cart = self.get_cart(user_id)
        if not cart['items']:
            return Decimal('0.00')

        # Bulk fetch menu items from DB to get fresh prices
        menu_item_ids = [item['menu_item_id'] for item in cart['items'].values()]
        db_items = {
            item.id: item
            for item in MenuItem.objects.filter(id__in=menu_item_ids).prefetch_related('options')
        }

        subtotal = Decimal('0.00')
        for item in cart['items'].values():
            menu_item = db_items.get(item['menu_item_id'])
            if not menu_item:
                continue

            if not menu_item.is_available:
                raise ValueError(f'Menu item #{menu_item.id} is no longer available.')
            base_price = menu_item.price
            canonical_options = self.validate_options(menu_item, item.get('options', []))
            option_extra = self.calculate_options_extra(canonical_options)

            item_total = (base_price + option_extra) * item['quantity']
            subtotal += item_total

        return subtotal
