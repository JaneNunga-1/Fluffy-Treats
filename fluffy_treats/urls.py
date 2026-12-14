from django.contrib import admin
from django.urls import path
from myapp import views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.home_page, name='home_page'),
    path('order/', views.order_page, name='order_page'),
    path('prepare-order/', views.prepare_order_page, name='prepare_order'),

    path('payment/', views.payment_page, name='payment_page'),
    path('make-payment/', views.make_payment, name='payment'),

    path(
        'payment-processing/<int:payment_id>/',views.payment_processing_page,name='payment_processing'),

    path(
        'payment-status/<int:payment_id>/',views.check_payment_status,name='payment_status'),

    path('initiate/', views.initiate, name='initiate'),
    path('callback/', views.callback, name='callback'),
    path('my-orders/', views.my_orders_page, name='cart'),
    path('dashboard/', views.staff_dashboard_page, name='staff_dashboard'),
    path('dashboard/add-cake/', views.add_cake, name='add_cake'),
    path('edit-cake/<int:cake_id>/', views.edit_cake, name='edit_cake'),
    path('dashboard/update-status/<int:order_id>/', views.update_order_status, name='update_order_status'),
    path('menu/', views.menu_page, name='menu_page'),
    path('staff-login/', views.staff_login_page, name='staff_login'),
    path('staff-logout/', views.staff_logout_page, name='staff_logout'),

]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
