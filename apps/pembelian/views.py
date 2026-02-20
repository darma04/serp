"""
==========================================================================
 PEMBELIAN VIEWS - View CRUD untuk Supplier & Purchase Order (PO)
==========================================================================
 File ini berisi semua view untuk modul Pembelian:

 SUPPLIER CRUD:
   SupplierListView   → Daftar supplier
   SupplierCreateView → Tambah supplier baru
   SupplierUpdateView → Edit supplier
   SupplierDeleteView → Hapus supplier (JSON response)

 PURCHASE ORDER CRUD:
   PurchaseOrderListView   → Daftar PO + summary metrics
   PurchaseOrderCreateView → Buat PO baru + create produk baru otomatis
   PurchaseOrderDetailView → Detail PO + items
   PurchaseOrderPrintView  → Cetak PO (menggunakan TemplateCetak)
   PurchaseOrderUpdateView → Edit PO + items (formset)
   PurchaseOrderDeleteView → Hapus PO + rollback stok + hapus produk orphan

 FUNCTION-BASED:
   purchase_order_receive() → Terima barang + update stok

 FITUR UNIK PO CREATE:
 - Saat buat PO baru, produk baru OTOMATIS dibuat jika belum ada
 - SKU auto-generate (PRD-xxxxxxxxxx)
 - Harga jual = harga beli × 1.2 (markup 20%)
 - Stok langsung ditambahkan ke gudang tujuan
 - Status langsung 'received' (simplified workflow)
 - Notifikasi Telegram dikirim setelah PO dibuat
==========================================================================
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, TemplateView
from django.urls import reverse_lazy
from django.contrib import messages
from django.utils.decorators import method_decorator
from web_project import TemplateLayout
from apps.pembelian.models import Supplier, PurchaseOrder, PurchaseOrderItem
from apps.pembelian.forms import SupplierForm, PurchaseOrderForm
from apps.core.mixins import ReadPermissionMixin, CreatePermissionMixin, UpdatePermissionMixin, DeletePermissionMixin


# ╔══════════════════════════════════════════════════════════════╗
# ║                   SUPPLIER CRUD                                ║
# ╚══════════════════════════════════════════════════════════════╝

class SupplierListView(ReadPermissionMixin, ListView):
    """Daftar semua supplier. URL: /pembelian/supplier/"""
    model = Supplier
    template_name = 'pembelian/supplier_list.html'
    context_object_name = 'supplier_list'
    permission_module = 'pembelian'
    permission_sub_module = 'supplier'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['total_supplier'] = self.get_queryset().count()
        return context


class SupplierCreateView(CreatePermissionMixin, CreateView):
    """Form tambah supplier baru. URL: /pembelian/supplier/add/"""
    model = Supplier
    form_class = SupplierForm
    template_name = 'pembelian/supplier_form.html'
    success_url = reverse_lazy('pembelian:supplier')
    permission_module = 'pembelian'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Tambah Supplier'
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        messages.success(self.request, 'Supplier berhasil ditambahkan')
        return super().form_valid(form)


class SupplierUpdateView(UpdatePermissionMixin, UpdateView):
    """Form edit supplier. URL: /pembelian/supplier/<pk>/edit/"""
    model = Supplier
    form_class = SupplierForm
    template_name = 'pembelian/supplier_form.html'
    success_url = reverse_lazy('pembelian:supplier')
    permission_module = 'pembelian'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Edit Supplier'
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        messages.success(self.request, 'Supplier berhasil diupdate')
        return super().form_valid(form)


class SupplierDeleteView(DeletePermissionMixin, DeleteView):
    """
    Hapus supplier — return JSON untuk AJAX.
    ⚠ Gagal jika supplier masih punya PO (FK PROTECT)
    """
    model = Supplier
    success_url = reverse_lazy('pembelian:supplier')
    permission_module = 'pembelian'
    
    def delete(self, request, *args, **kwargs):
        """Hapus data — return JSON response untuk AJAX."""
        from django.http import JsonResponse
        self.object = self.get_object()
        
        try:
            supplier_name = self.object.nama
            self.object.delete()
            return JsonResponse({
                'success': True, 
                'message': f'Supplier {supplier_name} berhasil dihapus'
            })
        except Exception as e:
            return JsonResponse({
                'success': False, 
                'message': f'Gagal menghapus supplier: {str(e)}'
            }, status=400)


# ╔══════════════════════════════════════════════════════════════╗
# ║                PURCHASE ORDER CRUD                             ║
# ╚══════════════════════════════════════════════════════════════╝

class PurchaseOrderListView(ReadPermissionMixin, ListView):
    """
    Daftar semua Purchase Order + summary metrics.
    URL: /pembelian/purchase-order/
    Context tambahan: total_nominal_po, supplier_list (untuk filter)
    """
    model = PurchaseOrder
    template_name = 'pembelian/purchase_order_list.html'
    context_object_name = 'purchase_order_list'
    permission_module = 'pembelian'
    permission_sub_module = 'purchase_order'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        from django.db.models import Sum
        queryset = self.get_queryset()
        context['total_purchase_order'] = queryset.count()
        context['total_nominal_po'] = queryset.aggregate(Sum('total_harga'))['total_harga__sum'] or 0
        context['supplier_list'] = Supplier.objects.filter(aktif=True)
        return context


class PurchaseOrderCreateView(CreatePermissionMixin, CreateView):
    """
    Buat Purchase Order baru + OTOMATIS buat produk baru.
    URL: /pembelian/purchase-order/add/

    ALUR KHUSUS (berbeda dari CRUD biasa):
    1. User input nama produk, jumlah, harga di form
    2. Untuk setiap item:
       a. Buat record Produk baru (SKU auto-generate, markup 20%)
       b. Buat PurchaseOrderItem
       c. Langsung update stok di gudang tujuan
    3. PO langsung set status 'received'
    4. Kirim notifikasi Telegram
    5. Log ke activity_log
    """
    model = PurchaseOrder
    form_class = PurchaseOrderForm
    template_name = 'pembelian/purchase_order_form.html'
    success_url = reverse_lazy('pembelian:purchase-order')
    permission_module = 'pembelian'
    permission_sub_module = 'purchase_order'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Buat Purchase Order Baru'
        # Sediakan data kategori dan satuan untuk dropdown di template
        from apps.produk.models import Kategori, Satuan
        context['kategori_list'] = Kategori.objects.all()
        context['satuan_list'] = Satuan.objects.all()
        return context
    
    def form_valid(self, form):
        """
        Override form_valid untuk proses kustom pembuatan PO.
        Items diambil dari POST data manual (bukan formset standar).
        """
        from apps.produk.models import Produk, Kategori, Satuan
        from decimal import Decimal
        import random
        
        # Simpan PO (tanpa items dulu)
        po = form.save(commit=False)
        po.dibuat_oleh = self.request.user
        
        if not po.nomor_po:
            po.nomor_po = po.generate_nomor()
        
        po.save()
        
        # Proses setiap item dari POST data
        items_created = 0
        i = 0
        while True:
            nama_produk = self.request.POST.get(f'items-{i}-nama_produk')
            if nama_produk is None:
                break
            
            # Skip baris kosong
            if not nama_produk.strip():
                i += 1
                continue
            
            jumlah = self.request.POST.get(f'items-{i}-jumlah', '0')
            harga_satuan = self.request.POST.get(f'items-{i}-harga_satuan', '0')
            kategori_id = self.request.POST.get(f'items-{i}-kategori')
            satuan_id = self.request.POST.get(f'items-{i}-satuan')
            catatan = self.request.POST.get(f'items-{i}-catatan', '')
            
            try:
                jumlah = Decimal(jumlah) if jumlah else Decimal('0')
                harga_satuan = Decimal(harga_satuan) if harga_satuan else Decimal('0')
            except:
                i += 1
                continue
            
            if jumlah <= 0 or harga_satuan <= 0:
                i += 1
                continue
            
            # Dapatkan kategori dan satuan (fallback ke yang pertama jika tidak valid)
            kategori = None
            satuan = None
            
            if kategori_id:
                try:
                    kategori = Kategori.objects.get(pk=kategori_id)
                except Kategori.DoesNotExist:
                    pass
            if not kategori:
                kategori = Kategori.objects.first()
            
            if satuan_id:
                try:
                    satuan = Satuan.objects.get(pk=satuan_id)
                except Satuan.DoesNotExist:
                    pass
            if not satuan:
                satuan = Satuan.objects.first()
            
            # Generate SKU unik (PRD-xxxxxxxxxx)
            sku = f"PRD-{random.randint(1000000000, 9999999999)}"
            while Produk.objects.filter(sku=sku).exists():
                sku = f"PRD-{random.randint(1000000000, 9999999999)}"
            
            # Buat Produk baru
            produk = Produk.objects.create(
                sku=sku,
                nama=nama_produk.strip(),
                kategori=kategori,
                satuan=satuan,
                harga_beli=harga_satuan,
                harga_jual=harga_satuan * Decimal('1.2'),  # Markup 20%
                aktif=True,
                dibuat_oleh=self.request.user
            )
            
            # Buat PurchaseOrderItem
            PurchaseOrderItem.objects.create(
                purchase_order=po,
                produk=produk,
                jumlah=jumlah,
                harga_satuan=harga_satuan,
                catatan=catatan
            )
            
            # Update stok langsung di gudang tujuan
            from apps.produk.models import Stok
            stok, created = Stok.objects.get_or_create(
                produk=produk,
                gudang=po.gudang,
                defaults={'jumlah': 0}
            )
            stok.jumlah += jumlah
            stok.save()
            
            items_created += 1
            i += 1
        
        # Set status langsung ke received
        po.status = 'received'
        po.calculate_total()
        po.save()
        
        # Kirim notifikasi Telegram (opsional)
        try:
            from apps.automation.signals import kirim_notifikasi_purchase_order
            kirim_notifikasi_purchase_order(po)
        except Exception as e:
            pass
        
        # Log activity
        from apps.activity_log.middleware import ActivityLogMiddleware
        ActivityLogMiddleware.log_activity(
            self.request,
            action='create',
            model_name='Purchase Order',
            object_id=po.pk,
            object_repr=str(po),
            description=f'Membuat Purchase Order: {po.nomor_po} ke {po.supplier.nama} ({items_created} produk baru)'
        )
        
        messages.success(self.request, f'Purchase Order {po.nomor_po} berhasil dibuat dengan {items_created} produk baru')
        return redirect(self.success_url)


class PurchaseOrderDetailView(ReadPermissionMixin, TemplateView):
    """Detail PO + items. URL: /pembelian/purchase-order/<pk>/"""
    template_name = 'pembelian/purchase_order_detail.html'
    permission_module = 'pembelian'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        po_id = kwargs.get('pk')
        context['purchase_order'] = get_object_or_404(PurchaseOrder, pk=po_id)
        return context


class PurchaseOrderPrintView(ReadPermissionMixin, TemplateView):
    """
    Cetak PO — menggunakan TemplateCetak untuk format.
    URL: /pembelian/purchase-order/<pk>/print/
    Template cetak diambil dari apps/pengaturan/models.TemplateCetak
    """
    template_name = 'pembelian/purchase_order_print.html'
    permission_module = 'pembelian'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = super().get_context_data(**kwargs)
        po_id = kwargs.get('pk')
        context['purchase_order'] = get_object_or_404(PurchaseOrder, pk=po_id)
        from apps.pengaturan.models import TemplateCetak
        context['template'] = TemplateCetak.get_template('purchase_order')
        return context


class PurchaseOrderUpdateView(UpdatePermissionMixin, UpdateView):
    """
    Edit PO + items menggunakan formset.
    URL: /pembelian/purchase-order/<pk>/edit/
    Setelah save: recalculate total + log activity
    """
    model = PurchaseOrder
    form_class = PurchaseOrderForm
    template_name = 'pembelian/purchase_order_edit.html'
    permission_module = 'pembelian'
    permission_sub_module = 'purchase_order'
    
    def get_success_url(self):
        """URL redirect setelah operasi berhasil."""
        return reverse_lazy('pembelian:purchase-order-detail', kwargs={'pk': self.object.pk})
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Edit Purchase Order'
        
        from apps.pembelian.forms import PurchaseOrderItemFormSet
        from apps.produk.models import Produk
        
        # Sediakan formset dengan data existing
        if self.request.POST:
            context['formset'] = PurchaseOrderItemFormSet(self.request.POST, instance=self.object)
        else:
            context['formset'] = PurchaseOrderItemFormSet(instance=self.object)
        
        context['produk_list'] = Produk.objects.filter(aktif=True)
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        context = self.get_context_data()
        formset = context['formset']
        
        if formset.is_valid():
            self.object = form.save()
            formset.instance = self.object
            formset.save()
            
            # Recalculate total setelah items berubah
            self.object.calculate_total()
            self.object.save()
            
            # Log activity
            from apps.activity_log.middleware import ActivityLogMiddleware
            ActivityLogMiddleware.log_activity(
                self.request,
                action='update',
                model_name='Purchase Order',
                object_id=self.object.pk,
                object_repr=str(self.object),
                description=f'Mengubah Purchase Order: {self.object.nomor_po} - Rp {self.object.total_harga:,.0f}'
            )
            
            messages.success(self.request, 'Purchase Order berhasil diupdate')
            return redirect(self.get_success_url())
        else:
            return self.render_to_response(self.get_context_data(form=form))


class PurchaseOrderDeleteView(DeletePermissionMixin, DeleteView):
    """
    Hapus PO — rollback stok + hapus produk orphan.
    URL: /pembelian/purchase-order/<pk>/delete/

    ALUR PENGHAPUSAN:
    1. Log activity (sebelum hapus agar masih ada data)
    2. Untuk setiap item PO:
       a. Rollback stok (kurangi jumlah dari gudang)
       b. Cek apakah produk hanya referensi dari PO ini
       c. Jika produk orphan (tidak ada di SO, POS, transfer) → hapus produk
    3. Hapus PO (items CASCADE otomatis)
    """
    model = PurchaseOrder
    success_url = reverse_lazy('pembelian:purchase-order')
    permission_module = 'pembelian'
    permission_sub_module = 'purchase_order'
    
    def delete(self, request, *args, **kwargs):
        """Hapus data — return JSON response untuk AJAX."""
        from django.http import JsonResponse
        from apps.produk.models import Stok
        
        self.object = self.get_object()
        po = self.object
        
        # Log activity sebelum hapus (agar referensi masih ada)
        from apps.activity_log.middleware import ActivityLogMiddleware
        ActivityLogMiddleware.log_activity(
            request,
            action='delete',
            model_name='Purchase Order',
            object_id=po.pk,
            object_repr=str(po),
            description=f'Menghapus Purchase Order: {po.nomor_po}'
        )
        
        try:
            for item in po.items.all():
                # Rollback stok
                try:
                    stok = Stok.objects.get(produk=item.produk, gudang=po.gudang)
                    stok.jumlah -= item.jumlah
                    if stok.jumlah < 0:
                        stok.jumlah = 0  # Pastikan tidak negatif
                    stok.save()
                except Stok.DoesNotExist:
                    pass
                
                # Hapus produk orphan (hanya ada di PO ini, tidak ada di modul lain)
                if item.produk.purchaseorderitem_set.count() == 1:
                    if not item.produk.salesorderitem_set.exists() and \
                       not item.produk.positem_set.exists() and \
                       not item.produk.transferstokitem_set.exists():
                        item.produk.delete()
            
            po.delete()  # Items CASCADE otomatis
            return JsonResponse({'success': True, 'message': 'Purchase Order berhasil dihapus'})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=400)


# ╔══════════════════════════════════════════════════════════════╗
# ║           FUNCTION-BASED VIEW: RECEIVE GOODS                   ║
# ╚══════════════════════════════════════════════════════════════╝

@login_required
def purchase_order_receive(request, pk):
    """
    Terima barang dari supplier — update stok di gudang.
    URL: /pembelian/purchase-order/<pk>/receive/

    Alur:
    1. Cek apakah PO sudah diterima → error jika ya
    2. Auto-approve jika status masih draft
    3. Panggil po.receive_goods() → tambah stok per item
    4. Log activity
    """
    po = get_object_or_404(PurchaseOrder, pk=pk)
    
    if po.status == 'received':
        messages.error(request, 'PO ini sudah diterima sebelumnya')
        return redirect('pembelian:purchase-order-detail', pk=pk)
    
    try:
        # Auto-approve jika masih draft
        if po.status == 'draft':
            po.status = 'approved'
            po.save()
        
        # Receive goods → update stok (lihat PurchaseOrder.receive_goods())
        po.receive_goods(request.user)
        
        # Log activity
        from apps.activity_log.middleware import ActivityLogMiddleware
        ActivityLogMiddleware.log_activity(
            request,
            action='update',
            model_name='Purchase Order',
            object_id=po.pk,
            object_repr=str(po),
            description=f'Menerima barang untuk PO: {po.nomor_po} - stok diupdate'
        )
        
        messages.success(request, f'Barang untuk PO {po.nomor_po} berhasil diterima dan stok diupdate')
    except ValueError as e:
        messages.error(request, str(e))
    except Exception as e:
        messages.error(request, f'Terjadi kesalahan: {str(e)}')
    
    return redirect('pembelian:purchase-order-detail', pk=pk)
