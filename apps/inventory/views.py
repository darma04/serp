"""
==========================================================================
 INVENTORY VIEWS - View CRUD untuk Gudang, Stok, Transfer, Adjustment
==========================================================================
 File ini berisi semua view untuk modul Inventory:

 VIEWS CLASS-BASED (CBV):
 ┌─────────────────────────────────────────────────────────────────────┐
 │ GUDANG (Sub-module gudang)                                         │
 │   GudangListView     → Daftar semua gudang                        │
 │   GudangCreateView   → Form tambah gudang baru                    │
 │   GudangUpdateView   → Form edit gudang                           │
 │   GudangDeleteView   → Hapus gudang (return JSON)                 │
 ├─────────────────────────────────────────────────────────────────────┤
 │ STOK (Sub-module stok)                                             │
 │   StokListView       → Daftar stok per produk per gudang          │
 ├─────────────────────────────────────────────────────────────────────┤
 │ TRANSFER STOK (Sub-module transfer_stok)                           │
 │   TransferStokView       → Daftar semua transfer                  │
 │   TransferStokCreateView → Form buat transfer + items (formset)   │
 │   TransferStokDetailView → Detail transfer + items                │
 │   TransferStokUpdateView → Edit transfer (hanya status draft)     │
 │   TransferStokDeleteView → Hapus transfer (hanya status draft)    │
 ├─────────────────────────────────────────────────────────────────────┤
 │ ADJUSTMENT STOK                                                    │
 │   AdjustmentStokView       → Daftar semua adjustment              │
 │   AdjustmentStokCreateView → Form buat adjustment                 │
 └─────────────────────────────────────────────────────────────────────┘

 VIEWS FUNCTION-BASED (FBV):
 - transfer_stok_approve() → Approve dan proses transfer stok
 - get_stok_tersedia()     → API: cek stok per produk per gudang
 - get_stok_produk_gudang()→ API: stok saat ini (untuk adjustment)
 - search_produk()         → API: search produk via Select2 AJAX

 Pola penting:
 1. Semua CBV menggunakan Permission Mixins dari apps.core.mixins
 2. DeleteView mengembalikan JSON (untuk AJAX delete di frontend)
 3. TransferStok menggunakan Django Formset untuk items
 4. TemplateLayout.init() digunakan di setiap get_context_data()
==========================================================================
"""

from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, TemplateView, DetailView
from django.urls import reverse_lazy
from django.contrib import messages
from django.http import JsonResponse
from apps.produk.models import Gudang, Stok, Produk
from apps.inventory.models import TransferStok, AdjustmentStok
from apps.inventory.forms import TransferStokForm, AdjustmentStokForm, TransferStokItemFormSet
from web_project import TemplateLayout
from apps.core.mixins import ReadPermissionMixin, CreatePermissionMixin, UpdatePermissionMixin, DeletePermissionMixin


# ╔══════════════════════════════════════════════════════════════╗
# ║                    GUDANG CRUD                                 ║
# ╚══════════════════════════════════════════════════════════════╝

class GudangListView(ReadPermissionMixin, ListView):
    """
    Menampilkan daftar semua gudang.
    URL: /inventory/gudang/
    Mixin: ReadPermissionMixin → cek permission 'inventory.gudang.read'
    """
    model = Gudang
    template_name = 'inventory/gudang_list.html'
    context_object_name = 'gudang_list'
    permission_module = 'inventory'
    permission_sub_module = 'gudang'  # SubCRUD permission

    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        # Tambah metrik summary untuk export dan baris ringkasan
        context['total_gudang'] = self.get_queryset().count()
        return context


class GudangCreateView(CreatePermissionMixin, CreateView):
    """
    Form tambah gudang baru.
    URL: /inventory/gudang/add/
    Fields: kode, nama, alamat, aktif
    """
    model = Gudang
    fields = ['kode', 'nama', 'alamat', 'aktif']
    template_name = 'inventory/gudang_form.html'
    success_url = reverse_lazy('inventory:gudang')
    permission_module = 'inventory'
    permission_sub_module = 'gudang'

    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Tambah Gudang'
        return context

    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        messages.success(self.request, 'Gudang berhasil ditambahkan')
        return super().form_valid(form)


class GudangUpdateView(UpdatePermissionMixin, UpdateView):
    """
    Form edit gudang.
    URL: /inventory/gudang/<pk>/edit/
    """
    model = Gudang
    fields = ['kode', 'nama', 'alamat', 'aktif']
    template_name = 'inventory/gudang_form.html'
    success_url = reverse_lazy('inventory:gudang')
    permission_module = 'inventory'
    permission_sub_module = 'gudang'

    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Edit Gudang'
        return context

    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        messages.success(self.request, 'Gudang berhasil diupdate')
        return super().form_valid(form)


class GudangDeleteView(DeletePermissionMixin, DeleteView):
    """
    Hapus gudang — return JSON response untuk AJAX.
    URL: /inventory/gudang/<pk>/delete/
    
    ⚠ Jika gudang masih punya stok atau transfer, akan gagal
    karena ForeignKey PROTECT pada model Stok dan TransferStok.
    """
    model = Gudang
    success_url = reverse_lazy('inventory:gudang')
    permission_module = 'inventory'
    permission_sub_module = 'gudang'

    def delete(self, request, *args, **kwargs):
        """Hapus data — return JSON response untuk AJAX."""
        from django.http import JsonResponse
        self.object = self.get_object()
        
        try:
            gudang_name = self.object.nama
            self.object.delete()
            return JsonResponse({
                'success': True, 
                'message': f'Gudang {gudang_name} berhasil dihapus'
            })
        except Exception as e:
            return JsonResponse({
                'success': False, 
                'message': f'Gagal menghapus gudang: {str(e)}'
            }, status=400)


# ╔══════════════════════════════════════════════════════════════╗
# ║                    STOK LIST                                   ║
# ╚══════════════════════════════════════════════════════════════╝

class StokListView(ReadPermissionMixin, ListView):
    """
    Menampilkan daftar stok per produk per gudang.
    URL: /inventory/stok/
    
    Menggunakan select_related untuk optimasi query (1 query bukannya N+1).
    Menampilkan semua stok termasuk yang 0 agar user bisa melihat produk yang habis.
    """
    model = Stok
    template_name = 'inventory/stok_list.html'
    context_object_name = 'stok_list'
    permission_module = 'inventory'
    permission_sub_module = 'stok'
    
    def get_queryset(self):
        # select_related: ambil data produk dan gudang dalam 1 query (JOIN)
        """Override queryset — filter atau optimasi query data."""
        return Stok.objects.select_related('produk', 'gudang').order_by('produk__nama', 'gudang__nama')
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        from django.db.models import Sum
        stok_queryset = self.get_queryset()
        context['total_stok_records'] = stok_queryset.count()
        context['total_stok_jumlah'] = stok_queryset.aggregate(Sum('jumlah'))['jumlah__sum'] or 0
        return context


# ╔══════════════════════════════════════════════════════════════╗
# ║                 TRANSFER STOK CRUD                             ║
# ╚══════════════════════════════════════════════════════════════╝

class TransferStokView(ReadPermissionMixin, ListView):
    """Daftar semua transfer stok. URL: /inventory/transfer/"""
    model = TransferStok
    template_name = 'inventory/transfer_stok.html'
    context_object_name = 'transfer_list'
    permission_module = 'inventory'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['total_transfer'] = self.get_queryset().count()
        return context


class AdjustmentStokView(ReadPermissionMixin, ListView):
    """Daftar semua adjustment stok. URL: /inventory/adjustment/"""
    model = AdjustmentStok
    template_name = 'inventory/adjustment_stok.html'
    context_object_name = 'adjustment_list'
    permission_module = 'inventory'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['total_adjustment'] = self.get_queryset().count()
        return context


class TransferStokCreateView(CreatePermissionMixin, CreateView):
    """
    Form buat TRANSFER STOK BARU + items (menggunakan Django Formset).
    URL: /inventory/transfer/add/
    
    CARA KERJA FORMSET:
    1. get_context_data() menyiapkan form utama (TransferStokForm) + formset (items)
    2. form_valid() akan:
       a. Simpan TransferStok (form utama) → dapatkan ID
       b. Simpan semua TransferStokItem (formset) → link ke transfer via ID
    3. Jika formset tidak valid → render ulang form dengan error
    """
    model = TransferStok
    form_class = TransferStokForm
    template_name = 'inventory/transfer_stok_form.html'
    success_url = reverse_lazy('inventory:transfer')
    permission_module = 'inventory'
    permission_sub_module = 'transfer_stok'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Buat Transfer Stok Baru'
        
        # Sediakan formset berdasarkan request method
        if self.request.POST:
            context['formset'] = TransferStokItemFormSet(self.request.POST)
        else:
            context['formset'] = TransferStokItemFormSet()
        
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        context = self.get_context_data()
        formset = context['formset']
        
        if formset.is_valid():
            # Set user pembuat
            form.instance.dibuat_oleh = self.request.user
            self.object = form.save()
            
            # Link formset items ke transfer yang baru dibuat
            formset.instance = self.object
            formset.save()
            
            messages.success(self.request, f'Transfer Stok {self.object.nomor_transfer} berhasil dibuat')
            return super().form_valid(form)
        else:
            # Formset tidak valid → render ulang form dengan error
            return self.render_to_response(self.get_context_data(form=form))


class AdjustmentStokCreateView(CreatePermissionMixin, CreateView):
    """
    Form buat ADJUSTMENT STOK baru.
    URL: /inventory/adjustment/add/
    
    ⚠ Berbeda dengan transfer, adjustment LANGSUNG update stok
    saat save (lihat AdjustmentStok.save() di models.py).
    """
    model = AdjustmentStok
    form_class = AdjustmentStokForm
    template_name = 'inventory/adjustment_stok_form.html'
    success_url = reverse_lazy('inventory:adjustment')
    permission_module = 'inventory'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Buat Adjustment Stok'
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        form.instance.dibuat_oleh = self.request.user
        messages.success(self.request, 'Adjustment Stok berhasil dibuat')
        return super().form_valid(form)


class TransferStokDetailView(ReadPermissionMixin, DetailView):
    """
    Detail transfer stok + items.
    URL: /inventory/transfer/<pk>/
    """
    model = TransferStok
    template_name = 'inventory/transfer_stok_detail.html'
    context_object_name = 'transfer'
    permission_module = 'inventory'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        # Ambil semua items dengan optimasi query (select_related)
        context['items'] = self.object.items.select_related('produk', 'produk__satuan').all()
        return context


class TransferStokUpdateView(UpdatePermissionMixin, UpdateView):
    """
    Edit transfer stok — hanya bisa jika status masih 'draft'.
    URL: /inventory/transfer/<pk>/edit/
    
    dispatch() mengecek status sebelum tampilkan form.
    Jika bukan draft → redirect ke halaman detail dengan pesan error.
    """
    model = TransferStok
    form_class = TransferStokForm
    template_name = 'inventory/transfer_stok_form.html'
    success_url = reverse_lazy('inventory:transfer')
    permission_module = 'inventory'
    permission_sub_module = 'transfer_stok'
    
    def dispatch(self, request, *args, **kwargs):
        """Cek status sebelum menampilkan form — hanya draft yang bisa diedit."""
        obj = self.get_object()
        if obj.status != 'draft':
            messages.error(request, 'Transfer stok hanya bisa diedit jika statusnya masih Draft')
            return redirect('inventory:transfer_detail', pk=obj.pk)
        return super().dispatch(request, *args, **kwargs)
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['title'] = 'Edit Transfer Stok'
        
        # Formset diisi dengan data items yang sudah ada (instance=self.object)
        if self.request.POST:
            context['formset'] = TransferStokItemFormSet(self.request.POST, instance=self.object)
        else:
            context['formset'] = TransferStokItemFormSet(instance=self.object)
        
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        context = self.get_context_data()
        formset = context['formset']
        
        if formset.is_valid():
            self.object = form.save()
            formset.instance = self.object
            formset.save()
            
            messages.success(self.request, f'Transfer Stok {self.object.nomor_transfer} berhasil diupdate')
            return redirect(self.success_url)
        else:
            return self.render_to_response(self.get_context_data(form=form))


# ╔══════════════════════════════════════════════════════════════╗
# ║            FUNCTION-BASED VIEWS (FBV)                         ║
# ╚══════════════════════════════════════════════════════════════╝

@login_required
def transfer_stok_approve(request, pk):
    """
    Approve transfer stok dan proses update stok.
    URL: /inventory/transfer/<pk>/approve/
    
    Alur:
    1. Cek status (harus draft/submitted)
    2. Jika masih draft → set ke submitted dulu
    3. Panggil transfer.approve() → update stok gudang asal & tujuan
    4. Redirect ke halaman detail
    """
    transfer = get_object_or_404(TransferStok, pk=pk)
    
    if transfer.status not in ['draft', 'submitted']:
        messages.error(request, f'Transfer stok dengan status {transfer.get_status_display()} tidak bisa diapprove')
        return redirect('inventory:transfer_detail', pk=pk)
    
    try:
        # Set submitted jika masih draft
        if transfer.status == 'draft':
            transfer.status = 'submitted'
            transfer.save()
        
        # Approve → update stok otomatis (lihat TransferStok.approve())
        transfer.approve(request.user)
        messages.success(request, f'Transfer Stok {transfer.nomor_transfer} berhasil diapprove dan stok telah diupdate')
    except ValueError as e:
        messages.error(request, f'Gagal approve transfer stok: {str(e)}')
    except Exception as e:
        messages.error(request, f'Terjadi kesalahan: {str(e)}')
    
    return redirect('inventory:transfer_detail', pk=pk)


class TransferStokDeleteView(DeletePermissionMixin, DeleteView):
    """
    Hapus transfer stok — hanya bisa jika status masih 'draft'.
    URL: /inventory/transfer/<pk>/delete/
    Return: JSON response untuk AJAX
    """
    model = TransferStok
    success_url = reverse_lazy('inventory:transfer')
    permission_module = 'inventory'
    permission_sub_module = 'transfer_stok'
    
    def dispatch(self, request, *args, **kwargs):
        """Validasi: hanya draft yang bisa dihapus."""
        obj = self.get_object()
        if obj.status != 'draft':
            return JsonResponse({
                'success': False,
                'message': 'Transfer stok hanya bisa dihapus jika statusnya masih Draft'
            }, status=400)
        return super().dispatch(request, *args, **kwargs)
    
    def delete(self, request, *args, **kwargs):
        """Hapus data — return JSON response untuk AJAX."""
        self.object = self.get_object()
        
        try:
            nomor_transfer = self.object.nomor_transfer
            self.object.delete()
            return JsonResponse({
                'success': True,
                'message': f'Transfer Stok {nomor_transfer} berhasil dihapus'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'message': f'Gagal menghapus transfer stok: {str(e)}'
            }, status=400)


# ╔══════════════════════════════════════════════════════════════╗
# ║               API ENDPOINTS (JSON)                             ║
# ╚══════════════════════════════════════════════════════════════╝

@login_required
def get_stok_tersedia(request):
    """
    API endpoint: dapatkan stok tersedia per produk per gudang.
    URL: /inventory/api/stok-tersedia/?produk_id=1&gudang_id=2
    Digunakan oleh: form transfer stok (untuk validasi stok sebelum transfer)
    """
    produk_id = request.GET.get('produk_id')
    gudang_id = request.GET.get('gudang_id')
    
    if not produk_id or not gudang_id:
        return JsonResponse({
            'success': False,
            'message': 'Produk dan Gudang harus dipilih'
        })
    
    try:
        produk = Produk.objects.select_related('satuan').get(id=produk_id)
        gudang = Gudang.objects.get(id=gudang_id)
        
        try:
            stok = Stok.objects.get(produk=produk, gudang=gudang)
            jumlah_tersedia = float(stok.jumlah)
        except Stok.DoesNotExist:
            jumlah_tersedia = 0
        
        return JsonResponse({
            'success': True,
            'produk_nama': produk.nama,
            'gudang_nama': gudang.nama,
            'stok_tersedia': jumlah_tersedia,
            'satuan': produk.satuan.singkatan if produk.satuan else 'unit'
        })
    except (Produk.DoesNotExist, Gudang.DoesNotExist) as e:
        return JsonResponse({
            'success': False,
            'message': 'Produk atau Gudang tidak ditemukan'
        })


@login_required
def get_stok_produk_gudang(request):
    """
    API endpoint: stok saat ini (untuk form adjustment).
    URL: /inventory/api/stok-produk-gudang/?produk_id=1&gudang_id=2
    Digunakan oleh: form adjustment stok (menampilkan stok sebelum adjustment)
    """
    produk_id = request.GET.get('produk_id')
    gudang_id = request.GET.get('gudang_id')
    
    if not produk_id or not gudang_id:
        return JsonResponse({
            'success': False,
            'message': 'Produk dan Gudang harus dipilih'
        })
    
    try:
        produk = Produk.objects.select_related('satuan').get(id=produk_id)
        gudang = Gudang.objects.get(id=gudang_id)
        
        try:
            stok = Stok.objects.get(produk=produk, gudang=gudang)
            stok_saat_ini = float(stok.jumlah)
        except Stok.DoesNotExist:
            stok_saat_ini = 0
        
        return JsonResponse({
            'success': True,
            'stok_saat_ini': stok_saat_ini,
            'satuan': produk.satuan.singkatan if produk.satuan else 'unit'
        })
    except (Produk.DoesNotExist, Gudang.DoesNotExist):
        return JsonResponse({
            'success': False,
            'message': 'Produk atau Gudang tidak ditemukan'
        })


@login_required
def search_produk(request):
    """
    API endpoint: pencarian produk via Select2 AJAX.
    URL: /inventory/api/search-produk/?q=keyword&gudang_id=1&page=1
    
    Digunakan oleh: dropdown Select2 di form transfer stok.
    Fitur:
    - Search berdasarkan nama atau SKU
    - Pagination (20 hasil per halaman)
    - Menampilkan stok tersedia jika gudang_id diberikan
    - Format text: "Nama Produk (SKU) - Stok: 100 pcs"
    """
    from django.db.models import Q
    
    q = request.GET.get('q', '').strip()
    gudang_id = request.GET.get('gudang_id', None)
    page = int(request.GET.get('page', 1))
    per_page = 20
    
    # Base queryset — hanya produk aktif
    queryset = Produk.objects.filter(aktif=True).select_related('satuan', 'kategori')
    
    # Filter berdasarkan keyword (nama atau SKU)
    if q:
        queryset = queryset.filter(
            Q(nama__icontains=q) | Q(sku__icontains=q)
        )
    
    queryset = queryset.order_by('nama')
    
    # Pagination manual (slice queryset)
    start = (page - 1) * per_page
    end = start + per_page
    products = queryset[start:end + 1]  # +1 untuk cek ada halaman berikutnya
    
    # Build result — cek stok jika gudang_id diberikan
    results = []
    for produk in products[:per_page]:
        stok_tersedia = 0
        if gudang_id:
            try:
                stok = Stok.objects.get(produk=produk, gudang_id=gudang_id)
                stok_tersedia = float(stok.jumlah)
            except Stok.DoesNotExist:
                stok_tersedia = 0
        
        satuan_nama = produk.satuan.nama if produk.satuan else 'pcs'
        satuan_singkatan = produk.satuan.singkatan if produk.satuan else 'pcs'
        
        # Format text untuk tampilan Select2
        text = f"{produk.nama}"
        if produk.sku:
            text += f" ({produk.sku})"
        if gudang_id:
            text += f" - Stok: {stok_tersedia} {satuan_singkatan}"
        
        results.append({
            'id': produk.id,
            'text': text,
            'nama': produk.nama,
            'sku': produk.sku or '',
            'stok': stok_tersedia,
            'satuan': satuan_nama,
            'satuan_singkatan': satuan_singkatan,
        })
    
    # Apakah ada halaman berikutnya?
    has_more = len(products) > per_page
    
    return JsonResponse({
        'results': results,
        'pagination': {
            'more': has_more
        }
    })
