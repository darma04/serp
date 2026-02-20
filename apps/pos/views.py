"""
==========================================================================
 POS VIEWS - View untuk Point of Sale (Kasir) dan Invoice
==========================================================================
 File ini berisi views untuk modul POS:

 HALAMAN POS:
   POSIndexView → Halaman utama POS/Kasir (grid produk + keranjang)

 API ENDPOINTS (JSON — dipanggil via AJAX dari frontend POS):
   create_transaction()    → Buat transaksi POS baru + kurangi stok
   check_stock()           → Cek stok produk di gudang tertentu
   search_products()       → Search produk autocomplete
   get_stocks_by_gudang()  → Ambil semua stok per gudang

 INVOICE CRUD:
   InvoiceListView    → Daftar semua invoice/transaksi POS
   InvoiceDetailView  → Detail invoice
   InvoicePrintView   → Cetak struk (tanpa TemplateLayout agar bersih)
   InvoiceDeleteView  → Hapus invoice (JSON response)

 ALUR TRANSAKSI POS:
 1. User pilih gudang → frontend load stok via get_stocks_by_gudang()
 2. User pilih produk dari grid → tambah ke keranjang
 3. User klik Bayar → frontend kirim JSON ke create_transaction()
 4. Backend: validasi stok → buat POSTransaction + items → kurangi stok
 5. Return: redirect ke halaman invoice/struk

 ⚠ Semua proses create_transaction() dalam db.transaction.atomic()
   artinya jika ada error, semua perubahan di-rollback.
==========================================================================
"""

from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.views.generic import TemplateView, ListView, DetailView
from django.http import JsonResponse
from django.db import transaction
from django.views.decorators.http import require_http_methods
from web_project import TemplateLayout
from apps.pos.models import POSTransaction, POSTransactionItem, MetodePembayaran
from apps.produk.models import Produk, Gudang, Stok
from apps.core.mixins import ReadPermissionMixin, CreatePermissionMixin, UpdatePermissionMixin, DeletePermissionMixin
import json
import logging  # Modul logging standar Python — pengganti print() untuk production
from decimal import Decimal

# Inisialisasi logger untuk modul POS
# Menggunakan __name__ agar nama logger sesuai nama modul (apps.pos.views)
logger = logging.getLogger(__name__)


# ╔══════════════════════════════════════════════════════════════╗
# ║                HALAMAN UTAMA POS                               ║
# ╚══════════════════════════════════════════════════════════════╝

class POSIndexView(CreatePermissionMixin, TemplateView):
    """
    Halaman utama POS/Kasir — menampilkan grid produk + keranjang.
    URL: /pos/
    
    Context:
    - produk_list: Semua produk diurutkan per kategori
    - kategori_list: Kategori unik dari produk (untuk tab filter)
    - metode_pembayaran: Daftar metode pembayaran aktif
    - gudang_list: Daftar gudang aktif + info pajak persen
    """
    template_name = 'pos/index.html'
    permission_module = 'pos'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        # Produk diurutkan per kategori agar tidak duplikat di regroup template
        produk_list = Produk.objects.select_related('kategori', 'satuan').order_by('kategori__nama', 'nama')
        context['produk_list'] = produk_list
        
        # Kategori unik dari produk yang ada (bukan semua kategori)
        from apps.produk.models import Kategori
        kategori_ids = produk_list.values_list('kategori_id', flat=True).distinct()
        context['kategori_list'] = Kategori.objects.filter(id__in=kategori_ids).order_by('nama')
        
        # Metode pembayaran aktif (cash, transfer, dll)
        context['metode_pembayaran'] = MetodePembayaran.objects.filter(aktif=True)
        # Gudang aktif + pajak persen (dipakai untuk kalkulasi di frontend)
        context['gudang_list'] = Gudang.objects.filter(aktif=True).values('id', 'nama', 'kode', 'pajak_persen')
        return context


# ╔══════════════════════════════════════════════════════════════╗
# ║              API ENDPOINTS (JSON via AJAX)                     ║
# ╚══════════════════════════════════════════════════════════════╝

@login_required
@require_http_methods(["POST"])
def create_transaction(request):
    """
    API: Buat transaksi POS baru via AJAX POST.
    URL: /pos/api/create-transaction/

    Input JSON:
    {
      "items": [{"id": 1, "qty": 2, "price": 50000, "diskon": 0}, ...],
      "gudang_id": 1,
      "metode_pembayaran_id": 1,
      "customer_name": "Umum",
      "diskon": 0,
      "pajak": 0,
      "jumlah_bayar": 100000,
      "catatan": ""
    }

    Alur proses:
    1. Validasi: keranjang tidak kosong, gudang dipilih
    2. Validasi stok: cek setiap produk punya stok cukup
    3. Buat POSTransaction + items dalam atomic transaction
    4. Kurangi stok per item
    5. Hitung ulang total
    6. Kirim notifikasi Telegram
    7. Log activity stok keluar
    """
    try:
        data = json.loads(request.body)
        
        # Validasi keranjang
        if not data.get('items') or len(data['items']) == 0:
            return JsonResponse({
                'success': False,
                'message': 'Keranjang kosong! Tambahkan produk terlebih dahulu.'
            }, status=400)
        
        # Validasi gudang
        gudang_id = data.get('gudang_id')
        if not gudang_id:
            return JsonResponse({
                'success': False,
                'message': 'Pilih gudang terlebih dahulu!'
            }, status=400)
        
        gudang = get_object_or_404(Gudang, pk=gudang_id, aktif=True)
        metode_pembayaran_id = data.get('metode_pembayaran_id')
        metode_pembayaran = get_object_or_404(MetodePembayaran, pk=metode_pembayaran_id, aktif=True)
        
        # Validasi stok untuk SEMUA item sebelum proses
        for item_data in data['items']:
            produk = get_object_or_404(Produk, pk=item_data['id'])
            try:
                stok = Stok.objects.get(produk=produk, gudang=gudang)
                if stok.jumlah < Decimal(str(item_data['qty'])):
                    return JsonResponse({
                        'success': False,
                        'message': f'Stok {produk.nama} tidak mencukupi! Tersedia: {stok.jumlah}'
                    }, status=400)
            except Stok.DoesNotExist:
                return JsonResponse({
                    'success': False,
                    'message': f'Stok {produk.nama} tidak ditemukan di gudang {gudang.nama}!'
                }, status=400)
        
        # ===== PROSES TRANSAKSI (atomic — rollback jika error) =====
        with transaction.atomic():
            logger.info("Memulai proses transaksi POS — user: %s, gudang: %s, jumlah items: %d",
                        request.user.username, gudang.id, len(data['items']))
            
            # Buat transaksi header
            pos_transaction = POSTransaction(
                kasir=request.user,
                gudang=gudang,
                nama_customer=data.get('customer_name', 'Umum'),
                diskon=Decimal(str(data.get('diskon', 0))),
                pajak=Decimal(str(data.get('pajak', 0))),
                metode_pembayaran=metode_pembayaran,
                jumlah_bayar=Decimal(str(data.get('jumlah_bayar', 0))),
                status='paid',  # Langsung paid
                catatan=data.get('catatan', '')
            )
            
            # Save dulu untuk generate PK dan nomor_transaksi
            pos_transaction.save()
            logger.info("Transaksi berhasil disave — ID: %s, Nomor: %s",
                        pos_transaction.id, pos_transaction.nomor_transaksi)
            
            # Buat items + kurangi stok
            for idx, item_data in enumerate(data['items'], 1):
                produk = Produk.objects.get(pk=item_data['id'])
                logger.debug("Processing item %d/%d — Produk: %s, Qty: %s",
                             idx, len(data['items']), produk.nama, item_data['qty'])
                
                # Buat item transaksi
                POSTransactionItem.objects.create(
                    transaction=pos_transaction,
                    produk=produk,
                    jumlah=Decimal(str(item_data['qty'])),
                    harga_satuan=Decimal(str(item_data['price'])),
                    diskon=Decimal(str(item_data.get('diskon', 0)))
                )
                logger.debug("Item transaksi berhasil dibuat untuk produk: %s", produk.nama)
                
                # Kurangi stok
                stok = Stok.objects.get(produk=produk, gudang=gudang)
                stok_awal = stok.jumlah
                logger.debug("Stok awal: %s", stok_awal)
                stok.jumlah -= Decimal(str(item_data['qty']))
                stok.save()
                logger.debug("Stok akhir: %s — dikurangi sebanyak %s", stok.jumlah, item_data['qty'])
            
            logger.info("Transaksi %s BERHASIL!", pos_transaction.nomor_transaksi)
            
            # Hitung ulang total
            pos_transaction.calculate_total()
            pos_transaction.save()
            
            # Notifikasi Telegram
            try:
                from apps.automation.signals import kirim_notifikasi_pos
                kirim_notifikasi_pos(pos_transaction)
            except Exception as e:
                logger.warning("Gagal kirim notifikasi Telegram: %s", e)
            
            # Log activity stok keluar
            try:
                from apps.activity_log.stock_signals import log_pos_stock_out
                log_pos_stock_out(pos_transaction, request.user, request)
            except Exception as e:
                logger.warning("Gagal log activity stok keluar: %s", e)
        
        return JsonResponse({
            'success': True,
            'message': 'Transaksi berhasil!',
            'transaction_id': pos_transaction.id,
            'nomor_transaksi': pos_transaction.nomor_transaksi,
            'redirect_url': f'/pos/invoice/{pos_transaction.id}/'
        })
        
    except json.JSONDecodeError:
        return JsonResponse({
            'success': False,
            'message': 'Format data tidak valid!'
        }, status=400)
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Terjadi kesalahan: {str(e)}'
        }, status=500)

@login_required
def check_stock(request, produk_id):
    """
    API: Cek stok produk di gudang tertentu.
    URL: /pos/api/check-stock/<produk_id>/?gudang_id=1
    Digunakan: saat user klik produk di grid POS
    """
    gudang_id = request.GET.get('gudang_id')
    
    if not gudang_id:
        return JsonResponse({
            'success': False,
            'message': 'Gudang tidak dipilih'
        }, status=400)
    
    try:
        produk = get_object_or_404(Produk, pk=produk_id)
        stok = Stok.objects.get(produk=produk, gudang_id=gudang_id)
        
        return JsonResponse({
            'success': True,
            'stok': float(stok.jumlah),
            'satuan': produk.satuan.nama if produk.satuan else 'pcs'
        })
    except Stok.DoesNotExist:
        return JsonResponse({
            'success': True,
            'stok': 0,
            'satuan': produk.satuan.nama if produk.satuan else 'pcs'
        })

@login_required
def search_products(request):
    """
    API: Search produk untuk autocomplete di POS.
    URL: /pos/api/search-products/?q=keyword&gudang_id=1
    Minimal 2 karakter untuk trigger search.
    """
    query = request.GET.get('q', '')
    gudang_id = request.GET.get('gudang_id')
    
    if len(query) < 2:
        return JsonResponse({'results': []})
    
    products = Produk.objects.filter(
        nama__icontains=query
    ).select_related('kategori', 'satuan')[:10]
    
    results = []
    for produk in products:
        stok_tersedia = 0
        if gudang_id:
            try:
                stok = Stok.objects.get(produk=produk, gudang_id=gudang_id)
                stok_tersedia = float(stok.jumlah)
            except Stok.DoesNotExist:
                stok_tersedia = 0
        
        results.append({
            'id': produk.id,
            'nama': produk.nama,
            'sku': produk.sku,
            'harga': float(produk.harga_jual),
            'stok': stok_tersedia,
            'satuan': produk.satuan.nama if produk.satuan else 'pcs',
            'kategori': produk.kategori.nama if produk.kategori else '',
            'gambar': produk.gambar.url if produk.gambar else ''
        })
    
    return JsonResponse({'results': results})


@login_required
def get_stocks_by_gudang(request):
    """
    API: Ambil SEMUA stok produk berdasarkan gudang yang dipilih.
    URL: /pos/api/get-stocks-by-gudang/?gudang_id=1
    
    Digunakan: saat user pindah gudang di POS → update badge stok di grid.
    Return: dictionary produk_id → {jumlah, satuan}
    """
    gudang_id = request.GET.get('gudang_id')
    
    if not gudang_id:
        return JsonResponse({
            'success': False,
            'message': 'Gudang tidak dipilih'
        }, status=400)
    
    try:
        stoks = Stok.objects.filter(gudang_id=gudang_id).select_related('produk', 'produk__satuan')
        
        # Build dictionary: produk_id → info stok
        stock_data = {}
        for stok in stoks:
            stock_data[stok.produk_id] = {
                'jumlah': float(stok.jumlah),
                'satuan': stok.produk.satuan.nama if stok.produk.satuan else 'pcs'
            }
        
        return JsonResponse({
            'success': True,
            'gudang_id': int(gudang_id),
            'stocks': stock_data
        })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Terjadi kesalahan: {str(e)}'
        }, status=500)


# ╔══════════════════════════════════════════════════════════════╗
# ║                  INVOICE CRUD                                  ║
# ╚══════════════════════════════════════════════════════════════╝

class InvoiceListView(ReadPermissionMixin, ListView):
    """
    Daftar semua invoice/transaksi POS.
    URL: /pos/invoice/
    Paginated: 10 per halaman, urut terbaru dulu.
    """
    model = POSTransaction
    template_name = 'pos/invoice_list.html'
    context_object_name = 'transactions'
    ordering = ['-dibuat_pada']
    paginate_by = 10
    permission_module = 'pos'

    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        from django.db.models import Sum
        context['metode_pembayaran'] = MetodePembayaran.objects.filter(aktif=True)
        queryset = self.get_queryset()
        context['total_invoice'] = queryset.count()
        context['total_amount_invoice'] = queryset.filter(status='paid').aggregate(Sum('total_harga'))['total_harga__sum'] or 0
        return context


class InvoiceDetailView(ReadPermissionMixin, DetailView):
    """Detail invoice POS. URL: /pos/invoice/<pk>/"""
    model = POSTransaction
    template_name = 'pos/invoice_detail.html'
    context_object_name = 'transaction'
    permission_module = 'pos'

    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        from django.db.models import Sum
        queryset = self.get_queryset()
        context['total_invoice'] = queryset.count()
        context['total_amount_invoice'] = queryset.aggregate(Sum('total_harga'))['total_harga__sum'] or 0
        return context


class InvoicePrintView(ReadPermissionMixin, DetailView):
    """
    Cetak struk invoice — TANPA TemplateLayout agar halaman bersih untuk print.
    URL: /pos/invoice/<pk>/print/
    Menggunakan data perusahaan + template cetak dari pengaturan.
    """
    model = POSTransaction
    template_name = 'pos/invoice_print.html'
    context_object_name = 'transaction'
    permission_module = 'pos'
    
    def get_context_data(self, **kwargs):
        # TIDAK pakai TemplateLayout.init() — halaman print harus bersih
        """Menambahkan data konteks tambahan ke template."""
        context = super().get_context_data(**kwargs)
        from apps.pengaturan.models import PengaturanPerusahaan, TemplateCetak
        context['perusahaan'] = PengaturanPerusahaan.load()
        context['template'] = TemplateCetak.get_template('invoice')
        return context


class InvoiceDeleteView(DeletePermissionMixin, DetailView):
    """
    Hapus invoice POS — return JSON untuk AJAX.
    URL: /pos/invoice/<pk>/delete/
    ⚠ Extends DetailView (bukan DeleteView) tapi punya method delete()
    """
    model = POSTransaction
    permission_module = 'pos'
    
    def delete(self, request, *args, **kwargs):
        """Hapus data — return JSON response untuk AJAX."""
        from django.http import JsonResponse
        self.object = self.get_object()
        
        try:
            nomor_transaksi = self.object.nomor_transaksi
            self.object.delete()
            return JsonResponse({
                'success': True, 
                'message': f'Invoice {nomor_transaksi} berhasil dihapus'
            })
        except Exception as e:
            return JsonResponse({
                'success': False, 
                'message': f'Gagal menghapus invoice: {str(e)}'
            }, status=400)
