import json
import random
import string
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django_daraja.mpesa.core import MpesaClient

from .models import Cake, Order, OrderItem, Flavor, Payment
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import user_passes_test
from django.utils.text import slugify


# STAFF ROLE CHECKS
# We have three groups of people in terms of staff : the admin,the senior staff member,the staff member and each have different access to the staff dashboard

def is_owner(user):
    return user.is_authenticated and user.is_superuser


def is_senior_staff(user):
    return (
            user.is_authenticated
            and user.groups.filter(name='Senior Staff').exists()
    )


def is_general_staff(user):
    return (
            user.is_authenticated
            and user.groups.filter(name='General Staff').exists()
    )


def can_access_staff_dashboard(user):
    return (
            user.is_authenticated
            and (
                    is_owner(user)
                    or is_senior_staff(user)
                    or is_general_staff(user)
            )
    )


# 1. Home Page
def get_order_count(request):
    ids = request.session.get('guest_order_ids', [])
    return Order.objects.filter(id__in=ids).count()


def home_page(request):
    return render(request, 'home_page.html', {'order_count': get_order_count(request)})


# 2.Order_page

def order_page(request):
    context = {
        'cakes': Cake.objects.filter(in_stock__gt=0),
        'flavors': Flavor.objects.filter(is_available=True),
        'occasions': OrderItem.OCCASION_CHOICES,
        'order_count': get_order_count(request),
        'selected_flavor': request.GET.get('flavor', ''),
    }

    return render(request, 'prepare_order_page.html', context)


# 3. Save Selected Cake to Session & Take Client to M-Pesa Payment Page
def prepare_order_page(request):
    if request.method != 'POST':
        return redirect('order_page')

    cake = get_object_or_404(Cake, id=request.POST.get('cake_id'))
    flavor_id = request.POST.get('flavor')
    occasion = request.POST.get('occasion', 'NORMAL')
    inscription = request.POST.get('cake_inscription', '').strip()
    quantity = request.POST.get('quantity', '1')
    customer_name = request.POST.get('customer_name', '').strip()
    phone_number = request.POST.get('phone_number', '').strip()
    delivery_choice = request.POST.get('delivery_choice', 'PICKUP')
    delivery_address = request.POST.get('delivery_address', '').strip()
    delivery_date = request.POST.get('delivery_date', '')
    delivery_time = request.POST.get('delivery_time', '')
    selected_flavor = Flavor.objects.filter(id=flavor_id,is_available=True).first()
    error = None
    if not quantity.isdecimal() or not 1 <= int(quantity) <= cake.in_stock:
        error = f'Invalid quantity. Only {cake.in_stock} available in stock.'
    elif not selected_flavor:
        error = 'Please choose an available flavour.'

    if occasion not in dict(OrderItem.OCCASION_CHOICES):
        error = 'Please choose a valid occasion.'
    if not customer_name:
        error = 'Please enter your full name.'
    if len(phone_number) != 10 or not phone_number.isdecimal():
        error = 'Please enter a 10-digit phone number, e.g. 0712345678.'
    if delivery_choice not in dict(Order.DELIVERY_CHOICES):
        error = 'Please choose pickup or delivery.'
    if delivery_choice == 'DELIVERY' and not delivery_address:
        error = 'Please enter your delivery address.'

    if error:
        messages.error(request, error)
        return redirect('order_page')
    if not delivery_date or not delivery_time:
        messages.error(
            request,
            'Please select your preferred delivery date and time.'
        )
        return redirect('order_page')
    quantity = int(quantity)
    request.session['pending_order'] = {
        'cake_id': cake.id,
        'cake_name': cake.get_size_display(),
        'price': float(cake.price),
        'flavor': selected_flavor.name,
        'flavor_id': selected_flavor.id,
        'occasion': occasion,
        'cake_inscription': inscription,
        'quantity': quantity,
        'total_amount': float(cake.price) * quantity,
        'customer_name': customer_name,
        'phone_number': phone_number,
        'delivery_choice': delivery_choice,
        'delivery_address': delivery_address,
        'delivery_date': delivery_date,
        'delivery_time': delivery_time,
    }
    return redirect('payment')


def make_payment(request):
    if request.method != 'POST':
        return redirect('payment_page')

    return initiate(request)


# 4. M-Pesa Payment Page


def payment_page(request):
    pending = request.session.get('pending_order')

    if not pending or 'customer_name' not in pending:
        messages.info(request, 'Please select a cake first.')
        return redirect('order_page')

    return render(request, 'payment_page.html', {
        'order': pending
    })



def initiate(request):
    pending_order = request.session.get('pending_order')

    if not pending_order:
        messages.error(request, 'No pending order found.')
        return redirect('order_page')

    cl = MpesaClient()

    # Get the phone number entered by the customer
    phone_number = pending_order['phone_number']

    # Convert the phone number to Safaricom's required format
    if phone_number.startswith('0'):
        phone_number = '254' + phone_number[1:]
    elif phone_number.startswith('+254'):
        phone_number = phone_number[1:]

    # Get the total amount from the customer's order
    amount = int(float(pending_order['total_amount']))

    if amount < 1:
        messages.error(request, 'Invalid payment amount.')
        return redirect('payment_page')

    callback_url = 'https://freehand-goggles-jubilant.ngrok-free.dev/callback/'

    try:
        response = cl.stk_push(
            phone_number,
            amount,
            'FluffyTreats',
            'Cake Order Payment',
            callback_url
        )

        m_id = response.merchant_request_id
        c_id = response.checkout_request_id

        if not m_id or not c_id:
            messages.error(request, 'Unable to initiate M-Pesa payment.')
            return redirect('payment_page')

        # Save payment details in the database
        payment = Payment.objects.create(
            mid=m_id,
            cid=c_id,
            phone=phone_number,
            amount=amount,
            order_data=pending_order
        )

        # Remember this payment in the customer's browser session
        guest_payment_ids = request.session.get('guest_payment_ids', [])
        guest_payment_ids.append(payment.id)
        request.session['guest_payment_ids'] = guest_payment_ids

        messages.success(
            request,
            'M-Pesa prompt sent. Please check your phone.'
        )

        return redirect('payment_page')

    except Exception as e:
        print('MPESA INITIATION ERROR:', e)
        messages.error(
            request,
            'Unable to initiate payment. Please try again.'
        )
        return redirect('payment_page')




@csrf_exempt
def callback(request):
    if request.method != 'POST':
        return JsonResponse({'message': 'Callback URL is working'})

    try:
        result = json.loads(request.body)

        stk_callback = result['Body']['stkCallback']

        mid = stk_callback['MerchantRequestID']
        cid = stk_callback['CheckoutRequestID']
        code = stk_callback['ResultCode']

        print(f'From Callback Result {mid} {cid} {code}')

        p = Payment.objects.filter(mid=mid, cid=cid).first()

        if not p:
            print('Payment record not found.')
            return JsonResponse({'message': 'Payment not found'})

        if code != 0:
            print('Payment was unsuccessful.')
            return JsonResponse({'message': 'Payment unsuccessful'})

        # Prevent processing the same successful callback twice
        if p.status:
            return JsonResponse({'message': 'Payment already processed'})

        metadata = stk_callback['CallbackMetadata']['Item']

        receipt_number = None

        for item in metadata:
            if item['Name'] == 'MpesaReceiptNumber':
                receipt_number = item['Value']

        if not receipt_number:
            return JsonResponse({'message': 'Receipt number missing'})

        order_data = p.order_data

        cake = Cake.objects.get(id=order_data['cake_id'])
        flavor = Flavor.objects.get(id=order_data['flavor_id'])

        quantity = int(order_data['quantity'])

        if quantity > cake.in_stock:
            print('Insufficient cake stock.')
            return JsonResponse({'message': 'Insufficient stock'})

        # Create the order only after successful payment
        from django.db import transaction

        with transaction.atomic():
            order = Order.objects.create(
                customer_name=order_data['customer_name'],
                phone_number=order_data['phone_number'],
                delivery_choice=order_data['delivery_choice'],
                delivery_address=order_data['delivery_address'],
                delivery_date=order_data['delivery_date'] or None,
                delivery_time=order_data['delivery_time'] or None,
                status='PAID',
                mpesa_checkout_id=cid,
                mpesa_receipt_number=receipt_number,
                is_paid=True
            )

            OrderItem.objects.create(
                order=order,
                cake=cake,
                flavor=flavor,
                occasion=order_data['occasion'],
                cake_inscription=order_data['cake_inscription'],
                quantity=quantity,
                unit_price=Decimal(str(order_data['price']))
            )

            cake.in_stock -= quantity
            cake.save()

        p.status = True
        p.code = receipt_number

        p.order_data['created_order_id'] = order.id

        p.save()

        print(f'ORDER #{order.id} CREATED SUCCESSFULLY')

        return JsonResponse({'message': 'Payment and order processed successfully'})

    except Exception as e:
        print('CALLBACK PROCESSING ERROR:', e)
        return JsonResponse({'message': 'Callback processing failed'}, status=500)

# 5. My Orders Page (Opened via the myorders button)


def my_orders_page(request):
    # Existing orders stored in the customer's session
    guest_order_ids = request.session.get('guest_order_ids', [])

    # Payments initiated by this customer's browser
    guest_payment_ids = request.session.get('guest_payment_ids', [])

    # Get successfully paid transactions
    successful_payments = Payment.objects.filter(
        id__in=guest_payment_ids,
        status=True
    )

    # Retrieve order IDs saved by the callback
    callback_order_ids = [
        payment.order_data.get('created_order_id')
        for payment in successful_payments
        if payment.order_data.get('created_order_id')
    ]

    # Combine both sets of order IDs without duplicates
    all_order_ids = list(set(guest_order_ids + callback_order_ids))

    my_orders = Order.objects.filter(
        id__in=all_order_ids
    ).prefetch_related(
        'items__cake',
        'items__flavor'
    ).order_by('-created_at')

    context = {
        'my_orders': my_orders,
        'order_count': my_orders.count(),
    }

    return render(request, 'my_orders_page.html', context)



# 6. Staff login page

def staff_login_page(request):
    if request.user.is_authenticated and can_access_staff_dashboard(request.user):
        return redirect('staff_dashboard')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None and can_access_staff_dashboard(user):
            login(request, user)
            return redirect('staff_dashboard')

        messages.error(
            request,
            'Invalid username or password, or you do not have an assigned staff role.'
        )

    return render(request, 'staff_login.html')


# 7.Staff log out button
def staff_logout_page(request):
    logout(request)
    messages.success(request, 'You have successfully logged out.')
    return redirect('home_page')


# 8. Staff / Admin Dashboard (Only accessible by logged-in staff/superusers)

def can_manage_products(user):
    return (
            user.is_authenticated
            and (
                    is_owner(user)
                    or is_senior_staff(user)
            )
    )


@user_passes_test(can_access_staff_dashboard, login_url='staff_login')
def staff_dashboard_page(request):
    orders = Order.objects.all().order_by('-created_at')
    cakes = Cake.objects.all().order_by('size')

    # Calculate quick dashboard summary stats
    total_orders = orders.count()
    pending_baking = orders.filter(status__in=['PAID', 'BAKING']).count()
    ready_orders = orders.filter(status='READY').count()
    total_revenue = sum(
        order.total_amount for order in orders.filter(is_paid=True)
    )

    context = {
        'orders': orders,
        'cakes': cakes,
        'status_choices': Order.STATUS,
        'total_orders': total_orders,
        'pending_baking': pending_baking,
        'ready_orders': ready_orders,
        'total_revenue': total_revenue,
        'is_owner': is_owner(request.user),
        'is_senior_staff': is_senior_staff(request.user),
        'is_general_staff': is_general_staff(request.user),
        'can_manage_products': can_manage_products(request.user),
    }

    return render(request, 'staff_dashboard.html', context)


# Update Single Order Status from Dashboard
@user_passes_test(can_access_staff_dashboard, login_url='staff_login')
def update_order_status(request, order_id):
    if request.method == 'POST':
        order = get_object_or_404(Order, id=order_id)
        new_status = request.POST.get('status')

        if new_status in dict(Order.STATUS):
            order.status = new_status
            order.save()

            messages.success(
                request,
                f'Order #{order.id} ({order.customer_name}) updated to '
                f'{order.get_status_display()}.',
            )

    return redirect('staff_dashboard')


# at the staff dashboard the only person given access to add cakes and their prices is the senior staff member
@user_passes_test(can_manage_products, login_url='staff_login')
def add_cake(request):
    if request.method == 'POST':
        size = request.POST.get('size')
        price = request.POST.get('price')
        in_stock = request.POST.get('in_stock')

        # Check whether the cake size already exists
        if Cake.objects.filter(size=size).exists():
            messages.error(request, 'This cake size already exists.')

        else:
            try:
                Cake.objects.create(
                    size=size,
                    price=price,
                    in_stock=in_stock
                )

                messages.success(request, 'Cake size added successfully!')

            except Exception:
                messages.error(request, 'Unable to add cake. Please check your details.')

    return redirect('staff_dashboard')


# now we need the senior staff member via the staff dashboard to eb able to edit the cake prices without having to register the same cake size with a different price,also can change the cake size and the stock number


@user_passes_test(can_manage_products, login_url='staff_login')
def edit_cake(request, cake_id):
    cake = get_object_or_404(Cake, id=cake_id)

    if request.method == 'POST':

        try:
            price = Decimal(request.POST.get('price'))
            in_stock = int(request.POST.get('in_stock'))

            if price <= 0 or in_stock < 0:
                messages.error(request, 'Enter valid price and stock values.')

            else:
                cake.price = price
                cake.in_stock = in_stock
                cake.save()

                messages.success(request, 'Cake details updated successfully!')

                return redirect('staff_dashboard')

        except (ValueError, TypeError, InvalidOperation):
            messages.error(request, 'Please enter valid details.')

    return render(request, 'edit_cake.html', {'cake': cake})


# 9.Menu Page

def menu_page(request):
    flavors = Flavor.objects.filter(is_available=True)

    context = {
        'flavors': flavors,
        'order_count': get_order_count(request),
    }

    return render(request, 'menu.html', context)


def can_access_staff_dashboard(user):
    return (
            user.is_authenticated
            and (
                    user.is_superuser
                    or is_senior_staff(user)
                    or is_general_staff(user)
            )
    )


