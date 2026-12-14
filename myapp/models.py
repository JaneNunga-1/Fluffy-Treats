from django.core.exceptions import ValidationError
from django.db import models


class Flavor(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    image = models.ImageField(
        upload_to='cakes/flavors/',
        blank=True,
        null=True
    )
    is_available = models.BooleanField(default=True)

    def __str__(self):
        return self.name


# menu of cakes based on the cake size ie the 0.5kg has its own price also the quantity shows how many are available at stock like the ready-made cakes
# NB:: this table is for the admin to fill not the client
class Cake(models.Model):
    CAKE_SIZE = [
        ('0.5KG', '0.5 Kg (Small)'),
        ('1KG', '1 Kg (Standard)'),
        ('1.5KG', '1.5 Kg (Medium)'),
        ('2KG', '2 Kg (Large)'),
        ('3KG', '3 Kg (Party Size)'),
        ('5KG', '5 Kg (Event / Wedding)'),
    ]

    size = models.CharField(max_length=10, choices=CAKE_SIZE, unique=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, help_text="Fixed price in KES")
    in_stock = models.PositiveIntegerField(default=10, help_text="Available stock")

    def __str__(self):
        return f"{self.get_size_display()} - KES {self.price}"


# the table that captures the order made by the client
# Also only accessible by the admin/staff member
# the staff member ticks the appropriate status of that specific order and this field will be shown to the client so as to know the satus of his/her order
# the delivery choice is for the client to choose from the two to help the staff to know where the delivery will be made
class Order(models.Model):
    STATUS = [
        ('PENDING', 'Pending Payment'),
        ('PAID', 'Paid - Sent to Bakers'),
        ('BAKING', 'Baking & Decorating'),
        ('READY', 'Ready for Pickup / Dispatch'),
        ('COMPLETED', 'Completed'),
    ]

    DELIVERY_CHOICES = [
        ('PICKUP', 'Bakery Pickup'),
        ('DELIVERY', 'Doorstep Delivery'),
    ]

    # Required official customer details for delivery & pickup communication
    customer_name = models.CharField(
        max_length=100,
        verbose_name='Customers Full Name',  # column heading
        help_text="Customer's official names for delivery and pickup verification",
        # placeholder that helps the staff know what is handled in the column
    )
    phone_number = models.CharField(
        max_length=15, help_text='Active phone number for delivery communication'
    )
    delivery_choice = models.CharField(
        max_length=15, choices=DELIVERY_CHOICES, default='PICKUP'
    )
    delivery_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Preferred Delivery Date"
    )

    delivery_time = models.TimeField(
        null=True,
        blank=True,
        verbose_name="Preferred Delivery Time"
    )
    delivery_address = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default='PENDING')

    # M-Pesa fields
    mpesa_checkout_id = models.CharField(max_length=100, blank=True, null=True)
    mpesa_receipt_number = models.CharField(max_length=50, blank=True, null=True)
    is_paid = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        # Requires a delivery address if Delivery to Doorstep is chosen
        super().clean()
        if self.delivery_choice == 'DELIVERY' and not self.delivery_address.strip():
            raise ValidationError({
                'delivery_address': 'Please enter your delivery address for doorstep delivery.'
            })

    # the    @property is a realtime  calculate
    @property
    def total_amount(self):
        return sum(item.subtotal for item in self.items.all())

    def __str__(self):
        return f"Order #{self.id} ({self.customer_name}) - KES {self.total_amount}"


class OrderItem(models.Model):
    FLAVOR_CHOICES = [
        ('Black Forest', 'Black Forest'),
        ('White Forest', 'White Forest'),
        ('Red Velvet', 'Red Velvet'),
        ('Chocolate Fudge', 'Chocolate Fudge'),
        ('Vanilla Sponge', 'Vanilla Sponge'),
        ('Carrot Cake', 'Carrot Cake'),
        ('Strawberry Cake', 'Strawberry Cake'),
        ('Blueberry Cake', 'Blueberry Cake'),
        ('Passion Cake', 'Passion Cake'),
        ('Fruit Cake', 'Fruit Cake'),
    ]

    OCCASION_CHOICES = [
        ('NORMAL', 'Normal Cake'),
        ('BIRTHDAY', 'Birthday Cake'),
        ('GRADUATION', 'Graduation Cake'),
        ('WEDDING', 'Wedding Cake'),
        ('BABY_SHOWER', 'Baby Shower Cake'),
    ]

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    cake = models.ForeignKey(Cake, on_delete=models.PROTECT)
    # flavor wont be hardcoded instead the senior staff member can add a new cake without the web developer having to like hardcode it to the menu
    flavor = models.ForeignKey(Flavor, on_delete=models.PROTECT, related_name='order_items')
    occasion = models.CharField(max_length=20, choices=OCCASION_CHOICES, default='NORMAL')
    cake_inscription = models.CharField(max_length=200, blank=True)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1)

    def save(self, *args, **kwargs):
        if self.unit_price is None:
            self.unit_price = self.cake.price
        super().save(*args, **kwargs)

    @property
    def subtotal(self):
        price = self.cake.price if self.unit_price is None else self.unit_price
        return price * self.quantity

    def __str__(self):
        return f"{self.quantity}x {self.flavor} ({self.cake.get_size_display()})"


class Payment(models.Model):
    mid = models.CharField(max_length=100, unique=True)
    cid = models.CharField(max_length=100, unique=True)
    phone = models.CharField(max_length=20, null=True)
    status = models.BooleanField(default=False)
    amount = models.PositiveIntegerField(default=0)
    code = models.CharField(max_length=20, null=True, blank=True)
    result_code = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    order_data = models.JSONField(default=dict, blank=True)
