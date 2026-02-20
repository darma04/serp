"""
==========================================================================
 PENJUALAN VIEWS - View CRUD untuk Customer, Sales Order, dan Transaksi POS
==========================================================================
 File ini berisi views untuk modul Penjualan:

 CUSTOMER CRUD:
   CustomerListView   → Daftar customer
   CustomerCreateView → Tambah customer baru
   CustomerUpdateView → Edit customer
   CustomerDeleteView → Hapus customer (JSON response)

 SALES ORDER CRUD:
   SalesOrderListView   → Daftar SO + summary (total nominal)
   SalesOrderCreateView → Buat SO baru + items via formset
   SalesOrderDetailView → Detail SO + items
   SalesOrderPrintView  → Cetak SO (via TemplateCetak)
   SalesOrderUpdateView → Edit SO + items formset
   SalesOrderDeleteView → Hapus SO (JSON response)

 FUNCTION-BASED:
   sales_order_confirm() → Konfirmasi SO + kurangi stok

 TRANSACTION (POS) — views di sini tapi model dari apps.pos:
   TransactionListView   → Daftar transaksi POS
   TransactionDetailView → Detail transaksi POS
   TransactionPrintView  → Cetak struk POS
   TransactionDeleteView → Hapus transaksi POS

 ⚠ CATATAN PENTING:
 - Views Transaksi POS ada di file ini (bukan di apps/pos/views.py)
   karena URL transaksi berada di namespace 'penjualan'
 - SO CREATE menggunakan formset standar (berbeda dari PO yang custom)
 - Notifikasi Telegram dikirim saat SO baru dibuat
==========================================================================
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, TemplateView
from django.urls import reverse_lazy
from django.contrib import messages
from django.utils.decorators import method_decorator
from web_project import TemplateLayout
from apps.penjualan.models import Customer, SalesOrder, SalesOrderItem
from apps.penjualan.forms import CustomerForm, SalesOrderForm
from apps.core.mixins import ReadPermissionMixin, CreatePermissionMixin, UpdatePermissionMixin, DeletePermissionMixin


# ╔══════════════════════════════════════════════════════════════╗
# ║                  CUSTOMER CRUD                                 ║
# ╚══════════════════════════════════════════════════════════════╝

class CustomerListView(ReadPermissionMixin, ListView):
    """Daftar semua customer. URL: /penjualan/customer/"""
    model = Customer
    template_name = 'penjualan/customer_list.html'
    context_object_name = 'customer_list'
    permission_module = 'penjualan'
    permission_sub_module = 'customer'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['total_customer'] = self.get_queryset().count()
        return context


class CustomerCreateView(CreatePermissionMixin, CreateView):
    """Form tambah customer. URL: /penjualan/customer/add/"""
    model = Customer
    form_class = CustomerForm
    template_name = 'penjualan/customer_form.html'
    success_url = reverse_lazy('penjualan:customer')
    permission_module = 'penjualan'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Tambah Customer'
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        messages.success(self.request, 'Customer berhasil ditambahkan')
        return super().form_valid(form)


class CustomerUpdateView(UpdatePermissionMixin, UpdateView):
    """Form edit customer. URL: /penjualan/customer/<pk>/edit/"""
    model = Customer
    form_class = CustomerForm
    template_name = 'penjualan/customer_form.html'
    success_url = reverse_lazy('penjualan:customer')
    permission_module = 'penjualan'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Edit Customer'
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        messages.success(self.request, 'Customer berhasil diupdate')
        return super().form_valid(form)


class CustomerDeleteView(DeletePermissionMixin, DeleteView):
    """Hapus customer — return JSON untuk AJAX."""
    model = Customer
    success_url = reverse_lazy('penjualan:customer')
    permission_module = 'penjualan'
    
    def delete(self, request, *args, **kwargs):
        """Hapus data — return JSON response untuk AJAX."""
        from django.http import JsonResponse
        self.object = self.get_object()
        
        try:
            customer_name = self.object.nama
            self.object.delete()
            return JsonResponse({
                'success': True, 
                'message': f'Customer {customer_name} berhasil dihapus'
            })
        except Exception as e:
            return JsonResponse({
                'success': False, 
                'message': f'Gagal menghapus customer: {str(e)}'
            }, status=400)


# ╔══════════════════════════════════════════════════════════════╗
# ║                 SALES ORDER CRUD                               ║
# ╚══════════════════════════════════════════════════════════════╝

class SalesOrderListView(ReadPermissionMixin, ListView):
    """
    Daftar semua Sales Order + summary metrics.
    URL: /penjualan/sales-order/
    Context: total_sales_order, total_nominal_so, customer_list (untuk filter)
    """
    model = SalesOrder
    template_name = 'penjualan/sales_order_list.html'
    context_object_name = 'sales_order_list'
    permission_module = 'penjualan'
    permission_sub_module = 'sales_order'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        from apps.penjualan.models import Customer
        from django.db.models import Sum
        
        context['customer_list'] = Customer.objects.all()
        
        queryset = self.get_queryset()
        context['total_sales_order'] = queryset.count()
        context['total_nominal_so'] = queryset.aggregate(Sum('total_harga'))['total_harga__sum'] or 0
        
        return context


class SalesOrderCreateView(CreatePermissionMixin, CreateView):
    """
    Buat Sales Order baru + items via formset standar.
    URL: /penjualan/sales-order/add/
    
    Berbeda dari PO (yang create produk baru), SO menggunakan
    produk yang sudah ada di database.
    """
    model = SalesOrder
    form_class = SalesOrderForm
    template_name = 'penjualan/sales_order_form.html'
    success_url = reverse_lazy('penjualan:sales-order')
    permission_module = 'penjualan'
    permission_sub_module = 'sales_order'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Buat Sales Order Baru'
        
        from apps.penjualan.forms import SalesOrderItemFormSet
        from apps.produk.models import Produk
        
        # Sediakan formset item
        if self.request.POST:
            context['formset'] = SalesOrderItemFormSet(self.request.POST)
        else:
            context['formset'] = SalesOrderItemFormSet()
        
        context['produk_list'] = Produk.objects.filter(aktif=True).order_by('nama')
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        context = self.get_context_data()
        formset = context['formset']
        
        form.instance.dibuat_oleh = self.request.user
        
        if formset.is_valid():
            self.object = form.save()
            formset.instance = self.object
            formset.save()
            
            # Hitung ulang total setelah items tersimpan
            self.object.calculate_total()
            self.object.save()
            
            # Notifikasi Telegram (opsional)
            try:
                from apps.automation.signals import kirim_notifikasi_sales_order
                kirim_notifikasi_sales_order(self.object)
            except Exception as e:
                pass
            
            messages.success(self.request, 'Sales Order berhasil dibuat')
            return redirect(self.success_url)
        else:
            return self.form_invalid(form)


class SalesOrderDetailView(ReadPermissionMixin, TemplateView):
    """Detail SO + items. URL: /penjualan/sales-order/<pk>/"""
    template_name = 'penjualan/sales_order_detail.html'
    permission_module = 'penjualan'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        so_id = kwargs.get('pk')
        context['sales_order'] = get_object_or_404(SalesOrder, pk=so_id)
        return context


class SalesOrderPrintView(ReadPermissionMixin, TemplateView):
    """Cetak SO menggunakan TemplateCetak. URL: /penjualan/sales-order/<pk>/print/"""
    template_name = 'penjualan/sales_order_print.html'
    permission_module = 'penjualan'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = super().get_context_data(**kwargs)
        so_id = kwargs.get('pk')
        context['sales_order'] = get_object_or_404(SalesOrder, pk=so_id)
        from apps.pengaturan.models import TemplateCetak
        context['template'] = TemplateCetak.get_template('sales_order')
        return context


class SalesOrderUpdateView(UpdatePermissionMixin, UpdateView):
    """
    Edit SO + items formset.
    URL: /penjualan/sales-order/<pk>/edit/
    Recalculate total setelah items disimpan.
    """
    model = SalesOrder
    form_class = SalesOrderForm
    template_name = 'penjualan/sales_order_form.html'
    permission_module = 'penjualan'
    permission_sub_module = 'sales_order'
    
    def get_success_url(self):
        """URL redirect setelah operasi berhasil."""
        return reverse_lazy('penjualan:sales-order-detail', kwargs={'pk': self.object.pk})
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Edit Sales Order'
        
        from apps.penjualan.forms import SalesOrderItemFormSet
        from apps.produk.models import Produk
        
        if self.request.POST:
            context['formset'] = SalesOrderItemFormSet(self.request.POST, instance=self.object)
        else:
            context['formset'] = SalesOrderItemFormSet(instance=self.object)
        
        context['produk_list'] = Produk.objects.filter(aktif=True).order_by('nama')
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        context = self.get_context_data()
        formset = context['formset']
        
        if formset.is_valid():
            self.object = form.save()
            formset.instance = self.object
            formset.save()
            
            self.object.calculate_total()
            self.object.save()
            
            messages.success(self.request, 'Sales Order berhasil diupdate')
            return redirect(self.get_success_url())
        else:
            return self.form_invalid(form)


class SalesOrderDeleteView(DeletePermissionMixin, DeleteView):
    """Hapus SO — return JSON untuk AJAX."""
    model = SalesOrder
    success_url = reverse_lazy('penjualan:sales-order')
    permission_module = 'penjualan'
    permission_sub_module = 'sales_order'
    
    def delete(self, request, *args, **kwargs):
        """Hapus data — return JSON response untuk AJAX."""
        from django.http import JsonResponse
        self.object = self.get_object()
        
        try:
            self.object.delete()
            return JsonResponse({'success': True, 'message': 'Sales Order berhasil dihapus'})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=400)


# ╔══════════════════════════════════════════════════════════════╗
# ║          FUNCTION-BASED: CONFIRM SALES ORDER                   ║
# ╚══════════════════════════════════════════════════════════════╝

@login_required
def sales_order_confirm(request, pk):
    """
    Konfirmasi Sales Order + kurangi stok dari gudang.
    URL: /penjualan/sales-order/<pk>/confirm/

    Alur:
    1. Validasi status (harus draft, bukan confirmed/delivered/cancelled)
    2. Panggil so.confirm_order() → kurangi stok per item dari gudang
    3. Log activity
    
    ⚠ Perbedaan dengan PO receive:
    - PO receive: TAMBAH stok ke gudang
    - SO confirm: KURANGI stok dari gudang
    """
    so = get_object_or_404(SalesOrder, pk=pk)
    
    if so.status == 'confirmed':
        messages.error(request, 'Order ini sudah dikonfirmasi sebelumnya')
        return redirect('penjualan:sales-order-detail', pk=pk)
    
    if so.status in ['delivered', 'cancelled']:
        messages.error(request, 'Order ini tidak bisa dikonfirmasi karena statusnya sudah ' + so.get_status_display())
        return redirect('penjualan:sales-order-detail', pk=pk)
    
    try:
        # Confirm order → kurangi stok otomatis (lihat SalesOrder.confirm_order())
        so.confirm_order(request.user)
        
        from apps.activity_log.middleware import ActivityLogMiddleware
        ActivityLogMiddleware.log_activity(
            request,
            action='update',
            model_name='Sales Order',
            object_id=so.pk,
            object_repr=str(so),
            description=f'Mengkonfirmasi Sales Order: {so.nomor_so} - stok diupdate'
        )
        
        messages.success(request, f'Sales Order {so.nomor_so} berhasil dikonfirmasi dan stok diupdate')
    except ValueError as e:
        messages.error(request, str(e))
    except Exception as e:
        messages.error(request, f'Terjadi kesalahan: {str(e)}')
    
    return redirect('penjualan:sales-order-detail', pk=pk)


# ╔══════════════════════════════════════════════════════════════╗
# ║          TRANSACTION (POS) VIEWS                               ║
# ║  Model POSTransaction dari apps.pos, tapi URL di penjualan    ║
# ╚══════════════════════════════════════════════════════════════╝

class TransactionListView(ReadPermissionMixin, ListView):
    """
    Daftar transaksi POS/Kasir.
    URL: /penjualan/transaksi/
    ⚠ Model POSTransaction dari apps.pos, diakses via URL penjualan
    """
    template_name = 'penjualan/transaction_list.html'
    context_object_name = 'transaction_list'
    permission_module = 'pos'
    
    def get_queryset(self):
        """Override queryset — filter atau optimasi query data."""
        from apps.pos.models import POSTransaction
        return POSTransaction.objects.all().order_by('-tanggal')
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        from apps.pos.models import POSTransaction
        from apps.produk.models import Gudang
        from django.db.models import Sum
        
        context['gudang_list'] = Gudang.objects.filter(aktif=True)
        
        # Statistik untuk cards di atas tabel
        total_transaksi = POSTransaction.objects.exclude(status='cancelled').count()
        total_pendapatan = POSTransaction.objects.filter(
            status='paid'
        ).aggregate(Sum('total_harga'))['total_harga__sum'] or 0
        
        context['total_transaksi'] = total_transaksi
        context['total_pendapatan'] = total_pendapatan
        
        return context


class TransactionDetailView(ReadPermissionMixin, TemplateView):
    """Detail transaksi POS. URL: /penjualan/transaksi/<pk>/"""
    template_name = 'penjualan/transaction_detail.html'
    permission_module = 'pos'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        from apps.pos.models import POSTransaction
        
        transaction_id = kwargs.get('pk')
        context['transaction'] = get_object_or_404(POSTransaction, pk=transaction_id)
        return context


class TransactionPrintView(ReadPermissionMixin, TemplateView):
    """
    Cetak struk transaksi POS.
    URL: /penjualan/transaksi/<pk>/print/
    Menggunakan template 'pos/invoice_print.html' (reuse dari POS)
    """
    template_name = 'pos/invoice_print.html'
    permission_module = 'pos'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = super().get_context_data(**kwargs)
        from apps.pos.models import POSTransaction
        
        transaction_id = kwargs.get('pk')
        context['transaction'] = get_object_or_404(POSTransaction, pk=transaction_id)
        
        from apps.pengaturan.models import TemplateCetak
        try:
            context['template'] = TemplateCetak.get_template('pos_invoice')
        except:
            context['template'] = None
        
        return context


class TransactionDeleteView(DeletePermissionMixin, DeleteView):
    """Hapus transaksi POS — return JSON untuk AJAX."""
    success_url = reverse_lazy('penjualan:transaksi')
    permission_module = 'pos'
    
    def get_queryset(self):
        """Override queryset — filter atau optimasi query data."""
        from apps.pos.models import POSTransaction
        return POSTransaction.objects.all()
    
    def delete(self, request, *args, **kwargs):
        """Hapus data — return JSON response untuk AJAX."""
        from django.http import JsonResponse
        self.object = self.get_object()
        
        try:
            nomor_transaksi = self.object.nomor_transaksi
            self.object.delete()
            return JsonResponse({
                'success': True, 
                'message': f'Transaksi {nomor_transaksi} berhasil dihapus'
            })
        except Exception as e:
            return JsonResponse({
                'success': False, 
                'message': f'Gagal menghapus transaksi: {str(e)}'
            }, status=400)
