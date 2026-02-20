"""
==========================================================================
 PENGATURAN VIEWS - View Settings/Konfigurasi Sistem ERP
==========================================================================
 File ini berisi views untuk modul pengaturan sistem:

 PROFIL USER:
   ProfilView → Edit profil pengguna (nama, avatar, telepon)

 PERUSAHAAN (Singleton):
   PerusahaanView → Pengaturan perusahaan + sistem + SMTP email
   Menggunakan PengaturanPerusahaan.load() (singleton pattern)

 METODE PEMBAYARAN CRUD:
   MetodePembayaranListView/Create/Update/Detail/Delete
   toggle_metode_pembayaran() → Toggle aktif/nonaktif via AJAX
   Detail: menampilkan statistik penggunaan (POS, biaya, PO)

 TEMPLATE CETAK CRUD:
   TemplateCetakListView/Create/Update
   Konfigurasi header, footer, tanda tangan untuk cetak dokumen

 MANAJEMEN DATA (⚠ KRITIS):
   ManajemenDataView → Statistik seluruh database + riwayat backup
   backup_data() → Export seluruh DB ke JSON (dumpdata)
   restore_data() → Import DB dari JSON (loaddata)
   reset_data() → HAPUS SEMUA TRANSAKSI, pertahankan master data
   hapus_riwayat_backup() → Hapus record riwayat backup

 ⚠ PERHATIAN:
 - backup/restore/reset memerlukan permission superuser atau create/delete
 - reset_data() membutuhkan konfirmasi ketik 'RESET'
 - reset_data() juga mereset stok produk ke 0
==========================================================================
"""

import os
import json
import tempfile
from datetime import datetime

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.generic import TemplateView, ListView, CreateView, UpdateView, DeleteView, DetailView
from django.utils.decorators import method_decorator
from django.urls import reverse_lazy
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.conf import settings
from django.views.decorators.http import require_POST

from web_project import TemplateLayout
from apps.pos.models import MetodePembayaran
from .models import TemplateCetak, PengaturanPerusahaan, BackupHistory
from apps.core.mixins import ReadPermissionMixin, CreatePermissionMixin, UpdatePermissionMixin, DeletePermissionMixin
from apps.core.permissions import has_permission

User = get_user_model()


class ProfilView(ReadPermissionMixin, TemplateView):
    """
    Edit Profil User — nama, avatar, telepon.
    URL: /pengaturan/profil/
    GET: tampilkan form profil, POST: simpan perubahan (termasuk avatar upload/hapus)
    """
    template_name = 'pengaturan/profil.html'
    permission_module = 'pengaturan'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        user = self.request.user
        context['user'] = user
        # Pastikan profile ada
        if not hasattr(user, 'profile'):
            from auth.models import Profile
            Profile.objects.create(user=user, email=user.email)
        context['profile'] = user.profile
        return context
    
    def post(self, request, *args, **kwargs):
        """Handle HTTP POST request."""
        user = request.user
        
        # Update field User
        user.first_name = request.POST.get('first_name', '')
        user.last_name = request.POST.get('last_name', '')
        user.email = request.POST.get('email', '')
        user.save()
        
        # Update field Profile
        profile = user.profile
        profile.phone = request.POST.get('phone', '')
        
        # Tangani upload avatar
        if 'avatar' in request.FILES:
            profile.avatar = request.FILES['avatar']
        
        # Tangani penghapusan avatar
        if request.POST.get('remove_avatar') == '1':
            if profile.avatar:
                profile.avatar.delete(save=False)
                profile.avatar = None
        
        profile.save()
        
        messages.success(request, 'Profil berhasil diperbarui!')
        return redirect('pengaturan:profil')


class PerusahaanView(UpdatePermissionMixin, UpdateView):
    """
    Pengaturan Perusahaan — data perusahaan, sistem, SMTP email (singleton).
    URL: /pengaturan/perusahaan/
    Menggunakan PengaturanPerusahaan.load() untuk singleton pattern.
    """
    model = PengaturanPerusahaan
    template_name = 'pengaturan/perusahaan.html'
    permission_module = 'pengaturan'
    fields = [
        # Company Identity
        'nama_perusahaan', 'logo', 'alamat', 'telepon', 'email', 'website', 'pajak_default',
        # System Settings
        'system_title', 'system_description', 'system_keywords', 'system_logo', 'system_favicon',
        'maintenance_mode', 'maintenance_message',
        # Email/SMTP
        'email_smtp_host', 'email_smtp_port', 'email_smtp_user', 'email_smtp_password', 'email_use_tls',
        # Email Templates
        'email_header', 'email_footer',
        'forgot_password_subject', 'forgot_password_message',
        'register_subject', 'register_message'
    ]
    success_url = reverse_lazy('pengaturan:perusahaan')
    
    def get_object(self):
        """Mendapatkan objek berdasarkan parameter URL."""
        return PengaturanPerusahaan.load()
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        return context
    
    def form_valid(self, form):
        """
        Simpan pengaturan perusahaan dan hapus cache agar perubahan
        meta sistem (judul, deskripsi, keywords, favicon, dll) langsung
        terasa di semua halaman tanpa menunggu cache 60 detik expired.
        """
        from django.core.cache import cache
        # Hapus cache context processor agar data terbaru langsung dimuat
        cache.delete('ctx_pengaturan_perusahaan')
        messages.success(self.request, 'Pengaturan perusahaan berhasil diperbarui!')
        return super().form_valid(form)


class MetodePembayaranListView(ReadPermissionMixin, ListView):
    """Daftar semua metode pembayaran (tunai, transfer, QRIS, dll)."""
    model = MetodePembayaran
    template_name = 'pengaturan/metode_pembayaran_list.html'
    context_object_name = 'metode_list'
    ordering = ['nama']
    permission_module = 'pengaturan'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        return context


class MetodePembayaranCreateView(CreatePermissionMixin, CreateView):
    """Tambah metode pembayaran baru."""
    model = MetodePembayaran
    template_name = 'pengaturan/metode_pembayaran_form.html'
    fields = ['nama', 'kode', 'deskripsi', 'gambar', 'saldo', 'aktif']
    success_url = reverse_lazy('pengaturan:metode_pembayaran_list')
    permission_module = 'pengaturan'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['action'] = 'Tambah'
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        messages.success(self.request, 'Metode pembayaran berhasil ditambahkan!')
        return super().form_valid(form)


class MetodePembayaranUpdateView(UpdatePermissionMixin, UpdateView):
    """Edit metode pembayaran yang sudah ada."""
    model = MetodePembayaran
    template_name = 'pengaturan/metode_pembayaran_form.html'
    fields = ['nama', 'kode', 'deskripsi', 'gambar', 'saldo', 'aktif']
    success_url = reverse_lazy('pengaturan:metode_pembayaran_list')
    permission_module = 'pengaturan'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['action'] = 'Edit'
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        messages.success(self.request, 'Metode pembayaran berhasil diperbarui!')
        return super().form_valid(form)



class MetodePembayaranDetailView(ReadPermissionMixin, DetailView):
    """Detail metode pembayaran + statistik penggunaan (POS, biaya, PO)."""
    model = MetodePembayaran
    template_name = 'pengaturan/metode_pembayaran_detail.html'
    context_object_name = 'metode'
    permission_module = 'pengaturan'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        # Hitung jumlah transaksi yang menggunakan metode ini
        from apps.pos.models import POSTransaction
        from apps.biaya.models import TransaksiBiaya
        from apps.pembelian.models import PurchaseOrder
        from django.db.models import Sum
        
        context['total_transaksi'] = POSTransaction.objects.filter(metode_pembayaran=self.object).count()
        context['transaksi_lunas'] = POSTransaction.objects.filter(metode_pembayaran=self.object, status='paid').count()
        
        # Hitung total pendapatan dari POS
        result = POSTransaction.objects.filter(metode_pembayaran=self.object, status='paid').aggregate(total=Sum('total_harga'))
        context['total_pendapatan'] = result['total'] or 0
        
        # Hitung total pengeluaran dari Biaya + PO
        biaya_total = TransaksiBiaya.objects.filter(
            metode_pembayaran=self.object, status='approved'
        ).aggregate(total=Sum('jumlah'))['total'] or 0
        
        po_total = PurchaseOrder.objects.filter(
            metode_pembayaran=self.object, status='received'
        ).aggregate(total=Sum('total_harga'))['total'] or 0
        
        context['total_pengeluaran'] = biaya_total + po_total
        
        return context


class MetodePembayaranDeleteView(DeletePermissionMixin, DeleteView):
    """Hapus metode pembayaran (JSON response untuk AJAX)."""
    model = MetodePembayaran
    success_url = reverse_lazy('pengaturan:metode_pembayaran_list')
    permission_module = 'pengaturan'
    
    def delete(self, request, *args, **kwargs):
        """Hapus data — return JSON response untuk AJAX."""
        from django.http import JsonResponse
        self.object = self.get_object()
        
        try:
            metode_name = self.object.nama
            self.object.delete()
            return JsonResponse({
                'success': True, 
                'message': f'Metode pembayaran {metode_name} berhasil dihapus'
            })
        except Exception as e:
            return JsonResponse({
                'success': False, 
                'message': f'Gagal menghapus metode pembayaran: {str(e)}'
            }, status=400)

@login_required
def toggle_metode_pembayaran(request, pk):
    """Toggle status aktif/nonaktif metode pembayaran via AJAX"""
    if request.method == 'POST':
        metode = get_object_or_404(MetodePembayaran, pk=pk)
        metode.aktif = not metode.aktif
        metode.save()
        return JsonResponse({
            'success': True,
            'aktif': metode.aktif,
            'message': f'Metode pembayaran {"diaktifkan" if metode.aktif else "dinonaktifkan"}'
        })
    return JsonResponse({'success': False}, status=400)


# ╔══════════════════════════════════════════════════════════════╗
# ║  TEMPLATE CETAK CRUD — konfigurasi cetak dokumen             ║
# ║  Header, footer, tanda tangan untuk invoice/PO/SO/expense    ║
# ╚══════════════════════════════════════════════════════════════╝


class TemplateCetakListView(ReadPermissionMixin, ListView):
    """Daftar template cetak (invoice, PO, SO, expense, dll)."""
    model = TemplateCetak
    template_name = 'pengaturan/template_cetak_list.html'
    context_object_name = 'templates'
    ordering = ['jenis']
    permission_module = 'pengaturan'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['total_template'] = TemplateCetak.objects.count()
        context['total_aktif'] = TemplateCetak.objects.filter(aktif=True).count()
        context['total_nonaktif'] = TemplateCetak.objects.filter(aktif=False).count()
        return context



class TemplateCetakUpdateView(UpdatePermissionMixin, UpdateView):
    """Edit template cetak — konfigurasi header, footer, tanda tangan."""
    model = TemplateCetak
    template_name = 'pengaturan/template_cetak_form.html'
    permission_module = 'pengaturan'
    fields = [
        'nama', 'jenis', 'header_nama_perusahaan', 'header_alamat', 
        'header_telepon', 'header_email', 'header_website',
        'footer_ucapan', 'footer_keterangan', 'footer_copyright',
        'signature_kiri_label', 'signature_kanan_label',
        'tampilkan_logo', 'tampilkan_website', 'aktif'
    ]
    success_url = reverse_lazy('pengaturan:template_cetak_list')
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['action'] = 'Edit'
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        messages.success(self.request, 'Template cetak berhasil diperbarui!')
        return super().form_valid(form)



class TemplateCetakCreateView(CreatePermissionMixin, CreateView):
    """Buat template cetak baru untuk jenis dokumen tertentu."""
    model = TemplateCetak
    template_name = 'pengaturan/template_cetak_form.html'
    permission_module = 'pengaturan'
    fields = [
        'nama', 'jenis', 'header_nama_perusahaan', 'header_alamat', 
        'header_telepon', 'header_email', 'header_website',
        'footer_ucapan', 'footer_keterangan', 'footer_copyright',
        'signature_kiri_label', 'signature_kanan_label',
        'tampilkan_logo', 'tampilkan_website', 'aktif'
    ]
    success_url = reverse_lazy('pengaturan:template_cetak_list')
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        context['action'] = 'Tambah'
        return context
    
    def form_valid(self, form):
        """Dipanggil saat form valid — proses penyimpanan data."""
        messages.success(self.request, 'Template cetak berhasil ditambahkan!')
        return super().form_valid(form)


# ╔══════════════════════════════════════════════════════════════╗
# ║  MANAJEMEN DATA — backup/restore/reset database              ║
# ║  ⚠ OPERASI KRITIS: memerlukan superuser atau permission      ║
# ╚══════════════════════════════════════════════════════════════╝


class ManajemenDataView(ReadPermissionMixin, TemplateView):
    """Halaman utama Manajemen Data — statistik, riwayat, dan aksi backup/restore/reset"""
    template_name = 'pengaturan/manajemen_data.html'
    permission_module = 'pengaturan'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        
        # Import semua model untuk statistik
        from apps.produk.models import Produk, Kategori, Satuan, Gudang
        from apps.pos.models import POSTransaction
        from apps.penjualan.models import SalesOrder, Customer
        from apps.pembelian.models import PurchaseOrder, Supplier
        from apps.inventory.models import TransferStok, AdjustmentStok
        from apps.biaya.models import TransaksiBiaya
        from apps.hr.models import Karyawan, Departemen
        from apps.activity_log.models import UserActivity
        
        # Statistik Database
        context['stats'] = {
            'produk': Produk.objects.count(),
            'kategori': Kategori.objects.count(),
            'satuan': Satuan.objects.count(),
            'gudang': Gudang.objects.count(),
            'pos': POSTransaction.objects.count(),
            'sales_order': SalesOrder.objects.count(),
            'purchase_order': PurchaseOrder.objects.count(),
            'customer': Customer.objects.count(),
            'supplier': Supplier.objects.count(),
            'transfer_stok': TransferStok.objects.count(),
            'adjustment_stok': AdjustmentStok.objects.count(),
            'biaya': TransaksiBiaya.objects.count(),
            'karyawan': Karyawan.objects.count(),
            'departemen': Departemen.objects.count(),
            'user': User.objects.count(),
            'activity_log': UserActivity.objects.count(),
        }
        
        # Hitung total transaksi
        context['total_transaksi'] = (
            context['stats']['pos'] + context['stats']['sales_order'] + 
            context['stats']['purchase_order'] + context['stats']['biaya']
        )
        context['total_master'] = (
            context['stats']['produk'] + context['stats']['kategori'] + 
            context['stats']['satuan'] + context['stats']['gudang'] +
            context['stats']['customer'] + context['stats']['supplier'] +
            context['stats']['karyawan'] + context['stats']['departemen']
        )
        
        # Riwayat Backup
        context['riwayat_list'] = BackupHistory.objects.select_related('dibuat_oleh').all()[:50]
        
        # Ukuran database
        db_path = settings.BASE_DIR / 'db.sqlite3'
        if db_path.exists():
            db_size = os.path.getsize(db_path)
            if db_size < 1024:
                context['db_size'] = f"{db_size} B"
            elif db_size < 1024 * 1024:
                context['db_size'] = f"{db_size / 1024:.1f} KB"
            else:
                context['db_size'] = f"{db_size / (1024 * 1024):.1f} MB"
            context['db_size_bytes'] = db_size
        else:
            context['db_size'] = 'N/A'
            context['db_size_bytes'] = 0
        
        # Backup terakhir
        last_backup = BackupHistory.objects.filter(jenis='backup', status='sukses').first()
        context['last_backup'] = last_backup
        
        return context


@login_required
@require_POST
def backup_data(request):
    """Export seluruh database ke file JSON"""
    # Permission check
    if not request.user.is_superuser and not has_permission(request.user, 'create', 'pengaturan'):
        messages.error(request, 'Anda tidak memiliki izin untuk melakukan backup data.')
        return redirect('pengaturan:manajemen_data')
    
    try:
        # Generate nama file
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        nama_file = f"backup_{timestamp}.json"
        
        # Backup menggunakan dumpdata
        from io import StringIO
        output = StringIO()
        call_command(
            'dumpdata',
            '--natural-foreign',
            '--natural-primary',
            '--exclude=contenttypes',
            '--exclude=auth.permission',
            '--exclude=admin.logentry',
            '--exclude=sessions.session',
            '--indent=2',
            stdout=output
        )
        
        json_data = output.getvalue()
        file_size = len(json_data.encode('utf-8'))
        
        # Simpan riwayat
        BackupHistory.objects.create(
            nama_file=nama_file,
            ukuran_file=file_size,
            jenis='backup',
            status='sukses',
            catatan=f"Backup seluruh database ({file_size / 1024:.1f} KB)",
            dibuat_oleh=request.user
        )
        
        # Kembalikan file unduhan
        response = HttpResponse(json_data, content_type='application/json')
        response['Content-Disposition'] = f'attachment; filename="{nama_file}"'
        return response
        
    except Exception as e:
        # Simpan riwayat gagal
        BackupHistory.objects.create(
            nama_file=f"backup_gagal_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            ukuran_file=0,
            jenis='backup',
            status='gagal',
            catatan=f"Error: {str(e)}",
            dibuat_oleh=request.user
        )
        messages.error(request, f'Backup gagal: {str(e)}')
        return redirect('pengaturan:manajemen_data')


@login_required
@require_POST
def restore_data(request):
    """Restore data dari file backup JSON — hapus data lama lalu load data baru"""
    # Permission check
    if not request.user.is_superuser and not has_permission(request.user, 'create', 'pengaturan'):
        messages.error(request, 'Anda tidak memiliki izin untuk restore data.')
        return redirect('pengaturan:manajemen_data')
    
    if 'backup_file' not in request.FILES:
        messages.error(request, 'File backup tidak ditemukan. Pilih file .json untuk restore.')
        return redirect('pengaturan:manajemen_data')
    
    backup_file = request.FILES['backup_file']
    
    # Validasi ekstensi file
    if not backup_file.name.endswith('.json'):
        messages.error(request, 'Format file tidak valid. Hanya file .json yang diperbolehkan.')
        return redirect('pengaturan:manajemen_data')
    
    tmp_path = None
    try:
        import logging
        logger = logging.getLogger(__name__)
        
        # Baca file content
        content = backup_file.read().decode('utf-8')
        file_size = len(content.encode('utf-8'))
        
        # Validasi JSON
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            messages.error(request, 'File JSON tidak valid atau rusak.')
            return redirect('pengaturan:manajemen_data')
        
        # Validasi bahwa data adalah list (format dumpdata Django)
        if not isinstance(data, list):
            messages.error(request, 'Format file backup tidak valid. File harus berisi data dumpdata Django.')
            return redirect('pengaturan:manajemen_data')
        
        # Filter data: hapus contenttypes, auth.permission, admin.logentry, sessions
        excluded_models = {
            'contenttypes.contenttype', 
            'auth.permission', 
            'admin.logentry', 
            'sessions.session'
        }
        filtered_data = [
            item for item in data
            if item.get('model') not in excluded_models
        ]
        
        logger.info("[RESTORE] File: %s, ukuran: %d bytes, total objek: %d, setelah filter: %d",
                     backup_file.name, file_size, len(data), len(filtered_data))
        
        # Simpan user & admin info sebelum flush
        current_user = request.user
        current_user_pk = current_user.pk
        current_user_username = current_user.username
        
        # Simpan data yang sudah difilter ke temporary file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as tmp:
            json.dump(filtered_data, tmp, ensure_ascii=False, indent=2)
            tmp_path = tmp.name
        
        # === PROSES RESTORE ===
        # Hapus data transaksi dan master terlebih dahulu untuk menghindari konflik PK
        # Urutan penghapusan penting karena foreign key constraints
        from django.db import connection
        
        # Pendekatan: gunakan loaddata biasa tapi tambahkan handling untuk duplicate
        from io import StringIO
        stderr_output = StringIO()
        
        # Coba loaddata langsung — Django loaddata otomatis update jika PK sama
        # (Django loaddata menggunakan save() yang akan UPDATE jika PK exist)
        try:
            call_command(
                'loaddata',
                tmp_path,
                '--ignorenonexistent',
                verbosity=1,
                stderr=stderr_output
            )
            load_success = True
            load_error_msg = ""
        except Exception as load_err:
            load_success = False
            load_error_msg = str(load_err)
            stderr_msg = stderr_output.getvalue()
            logger.error("[RESTORE] Loaddata gagal (percobaan 1): %s | stderr: %s", load_err, stderr_msg)
        
        # Jika gagal karena IntegrityError, coba dengan flush dulu
        if not load_success and ('IntegrityError' in load_error_msg or 'UNIQUE constraint' in load_error_msg or 'duplicate' in load_error_msg.lower()):
            logger.info("[RESTORE] Percobaan 2: flush data lama lalu loaddata ulang")
            try:
                # Hapus semua data transaksi dan master (kecuali user admin)
                from apps.pos.models import POSTransaction, POSTransactionItem
                from apps.penjualan.models import SalesOrder, SalesOrderItem
                from apps.pembelian.models import PurchaseOrder, PurchaseOrderItem
                from apps.produk.models import Produk, Stok, Gudang, Kategori
                from apps.biaya.models import TransaksiBiaya
                from apps.transfer_stok.models import TransferStok, TransferStokItem
                
                # Hapus transaksi dulu (child tables)
                POSTransactionItem.objects.all().delete()
                POSTransaction.objects.all().delete()
                SalesOrderItem.objects.all().delete()
                SalesOrder.objects.all().delete()
                PurchaseOrderItem.objects.all().delete()
                PurchaseOrder.objects.all().delete()
                TransferStokItem.objects.all().delete()
                TransferStok.objects.all().delete()
                TransaksiBiaya.objects.all().delete()
                
                # Hapus master data
                Stok.objects.all().delete()
                Produk.objects.all().delete()
                Gudang.objects.all().delete()
                Kategori.objects.all().delete()
                
                logger.info("[RESTORE] Data lama berhasil dihapus, loaddata ulang...")
                
                # Coba loaddata lagi
                stderr_output2 = StringIO()
                call_command(
                    'loaddata',
                    tmp_path,
                    '--ignorenonexistent',
                    verbosity=1,
                    stderr=stderr_output2
                )
                load_success = True
                load_error_msg = ""
                
            except Exception as flush_err:
                logger.error("[RESTORE] Percobaan 2 gagal: %s", flush_err, exc_info=True)
                load_success = False
                load_error_msg = f"Flush+reload gagal: {str(flush_err)}"
        
        # Jika masih gagal, coba item-by-item approach
        if not load_success:
            logger.info("[RESTORE] Percobaan 3: load item per item")
            success_count = 0
            error_count = 0
            error_models = []
            
            for item in filtered_data:
                single_tmp = None
                try:
                    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as stmp:
                        json.dump([item], stmp, ensure_ascii=False)
                        single_tmp = stmp.name
                    
                    call_command('loaddata', single_tmp, '--ignorenonexistent', verbosity=0, stderr=StringIO())
                    success_count += 1
                except Exception:
                    error_count += 1
                    model_name = item.get('model', 'unknown')
                    if model_name not in error_models:
                        error_models.append(model_name)
                finally:
                    if single_tmp and os.path.exists(single_tmp):
                        try:
                            os.unlink(single_tmp)
                        except OSError:
                            pass
            
            if success_count > 0:
                load_success = True
                load_error_msg = f"Dimuat {success_count} objek, {error_count} gagal"
                if error_models:
                    load_error_msg += f" (model gagal: {', '.join(error_models[:5])})"
                logger.info("[RESTORE] Item-by-item: %s", load_error_msg)
        
        if load_success:
            # Simpan riwayat sukses
            BackupHistory.objects.create(
                nama_file=backup_file.name,
                ukuran_file=file_size,
                jenis='restore',
                status='sukses',
                catatan=f"Restore dari {backup_file.name} ({file_size / 1024:.1f} KB) — {len(filtered_data)} objek. {load_error_msg}",
                dibuat_oleh=request.user
            )
            messages.success(request, f'Data berhasil di-restore dari "{backup_file.name}"! ({len(filtered_data)} objek dimuat) {load_error_msg}')
        else:
            raise Exception(f"Semua metode restore gagal: {load_error_msg}")
        
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error("[RESTORE] Error: %s", e, exc_info=True)
        
        BackupHistory.objects.create(
            nama_file=backup_file.name,
            ukuran_file=0,
            jenis='restore',
            status='gagal',
            catatan=f"Error: {str(e)}",
            dibuat_oleh=request.user
        )
        messages.error(request, f'Restore gagal: {str(e)}')
    
    finally:
        # Hapus temp file (aman meskipun tmp_path None)
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    
    return redirect('pengaturan:manajemen_data')


@login_required
@require_POST
def reset_data(request):
    """Reset data transaksi — hapus transaksi, pertahankan master data + user"""
    # Permission check: harus punya delete permission
    if not request.user.is_superuser and not has_permission(request.user, 'delete', 'pengaturan'):
        return JsonResponse({'success': False, 'message': 'Anda tidak memiliki izin untuk reset data.'}, status=403)
    
    # Validasi konfirmasi
    konfirmasi = request.POST.get('konfirmasi', '')
    if konfirmasi != 'RESET':
        messages.error(request, 'Konfirmasi tidak valid. Ketik "RESET" untuk melanjutkan.')
        return redirect('pengaturan:manajemen_data')
    
    try:
        from apps.pos.models import POSTransaction, POSTransactionItem
        from apps.penjualan.models import SalesOrder, SalesOrderItem
        from apps.pembelian.models import PurchaseOrder, PurchaseOrderItem
        from apps.inventory.models import TransferStok, TransferStokItem, AdjustmentStok
        from apps.biaya.models import TransaksiBiaya
        from apps.activity_log.models import UserActivity
        
        # Hitung data yang akan dihapus
        counts = {
            'POS Transaction': POSTransaction.objects.count(),
            'POS Item': POSTransactionItem.objects.count(),
            'Sales Order': SalesOrder.objects.count(),
            'Sales Order Item': SalesOrderItem.objects.count(),
            'Purchase Order': PurchaseOrder.objects.count(),
            'Purchase Order Item': PurchaseOrderItem.objects.count(),
            'Transfer Stok': TransferStok.objects.count(),
            'Transfer Stok Item': TransferStokItem.objects.count(),
            'Adjustment Stok': AdjustmentStok.objects.count(),
            'Transaksi Biaya': TransaksiBiaya.objects.count(),
            'Activity Log': UserActivity.objects.count(),
        }
        
        total_deleted = sum(counts.values())
        
        # Hapus data transaksi (urutan penting: items dulu, lalu parent)
        POSTransactionItem.objects.all().delete()
        POSTransaction.objects.all().delete()
        SalesOrderItem.objects.all().delete()
        SalesOrder.objects.all().delete()
        PurchaseOrderItem.objects.all().delete()
        PurchaseOrder.objects.all().delete()
        TransferStokItem.objects.all().delete()
        TransferStok.objects.all().delete()
        AdjustmentStok.objects.all().delete()
        TransaksiBiaya.objects.all().delete()
        UserActivity.objects.all().delete()
        
        # Reset stok produk ke 0
        from apps.produk.models import Stok
        Stok.objects.all().update(jumlah=0)
        
        # Buat detail catatan
        detail_parts = [f"{name}: {count}" for name, count in counts.items() if count > 0]
        detail_str = ", ".join(detail_parts) if detail_parts else "Tidak ada data"
        
        # Simpan riwayat
        BackupHistory.objects.create(
            nama_file='reset_data',
            ukuran_file=0,
            jenis='reset',
            status='sukses',
            catatan=f"Reset {total_deleted} record transaksi. Detail: {detail_str}",
            dibuat_oleh=request.user
        )
        
        messages.success(request, f'Data transaksi berhasil direset! {total_deleted} record dihapus. Master data (Produk, Supplier, Customer, dll) tetap aman.')
        
    except Exception as e:
        BackupHistory.objects.create(
            nama_file='reset_data',
            ukuran_file=0,
            jenis='reset',
            status='gagal',
            catatan=f"Error: {str(e)}",
            dibuat_oleh=request.user
        )
        messages.error(request, f'Reset gagal: {str(e)}')
    
    return redirect('pengaturan:manajemen_data')


@login_required
@require_POST
def hapus_riwayat_backup(request, pk):
    """Hapus satu record riwayat backup"""
    if not request.user.is_superuser and not has_permission(request.user, 'delete', 'pengaturan'):
        return JsonResponse({'success': False, 'message': 'Anda tidak memiliki izin.'}, status=403)
    
    riwayat = get_object_or_404(BackupHistory, pk=pk)
    riwayat.delete()
    messages.success(request, 'Riwayat berhasil dihapus.')
    return redirect('pengaturan:manajemen_data')
