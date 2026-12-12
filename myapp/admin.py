# Register your models here.
from django.contrib import admin  # imports the django inbuilt admin tool kit
from .models import Cake, Order, OrderItem  # means from the file models import the classes cake etc
from .models import Flavor


class OrderItemAdminTable(
    admin.TabularInline):  # for creating a table for the admin page for the class OrderItem hence the name OrderItemAdminTable
    model = OrderItem  # we are going to get the rows from the table/model OrderItem
    extra = 0  # don't show the extra empty lines just show the ones that have been saved by the database after the client makes and order
    can_delete = False  # staff cannot delete the cake the client ordered
    # Lock the customer's cake choices so staff cannot accidentally edit them
    readonly_fields = (
        'cake',
        'flavor',
        'occasion',
        'cake_inscription',
        'quantity',
        'unit_price',
    )

    def has_add_permission(self, request, obj=None):
        return False  # staff cannot add extra cakes to a client's order


@admin.register(Cake)  # tells django to show ur own built tables on the admin page in this case our Cake table
class CakeAdmin(admin.ModelAdmin):  # a class which inherits from the Django Model -which  has the class Model.Admin
    #  has a function that tells which fields of the table speciefd in the @admin.register(Cake)
    list_display = ('size', 'price', 'in_stock')  # this is the function


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer_name', 'phone_number', 'delivery_choice', 'total_amount', 'is_paid', 'status',
                    'created_at')  # show this fields in the admin page
    # list_filter means when u click for status which has choices like delivered ,complete when u click complete it sorts the orders whose status are complete and only shows them in the admin page
    list_filter = ('status', 'is_paid', 'delivery_choice')
    list_editable = ('status',)
    search_fields = ('id', 'customer_name', 'phone_number')
    inlines = [OrderItemAdminTable]  # creates a child table for the OrderItem model

    # the client ,phone number,delivery choice and delivery address are information fed by the client to the bakery so the staff should not interfere with that information hence the readonly_fields
    readonly_fields = (
        'customer_name',
        'phone_number',
        'delivery_choice',
        'delivery_address',
        'mpesa_checkout_id',
        'mpesa_receipt_number',
        'is_paid',
        'created_at',
    )

    def has_add_permission(self, request):
        return False  # orders come from the website only

    admin.site.register(Flavor)
