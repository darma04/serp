"""
==========================================================================
 DASHBOARD VIEWS - View utama Dashboard ERP (1015 baris)
==========================================================================
 Satu class DashboardView (TemplateView) dengan get_context_data() raksasa
 yang mengumpulkan data dari SELURUH modul untuk ditampilkan di dashboard.

 DATA YANG DIKUMPULKAN:
 1. Sales Overview: total penjualan (SO + POS), revenue, growth bulan ini
 2. Produk: total produk, stok rendah, stok kosong, produk terlaris
 3. Keuangan: pendapatan, pengeluaran (PO + biaya), profit margin
 4. Customer & Supplier: statistik jumlah + baru
 5. Grafik: data penjualan harian (7 hari), penjualan bulanan (6 bulan)
 6. HR Stats: karyawan aktif, absensi hari ini, penggajian
 7. Inventory: transfer stok, adjustment, nilai stok total
 8. Payment Methods: statistik per metode pembayaran (build_card_data)
 9. Quick Stats: transaksi hari ini, pending, produk terlaris

 FITUR KHUSUS:
 - Filter tanggal dari GET params (start_date, end_date)
 - build_card_data(): helper nested function untuk metode pembayaran
 - fmt(): helper format angka ke format singkat (K, Jt, M)
 - Semua query dibungkus try/except agar dashboard tidak crash
==========================================================================
"""

from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.views.generic import TemplateView
from django.utils.decorators import method_decorator
from web_project import TemplateLayout
from django.db.models import Sum, Count, Q, F, DecimalField, ExpressionWrapper
from django.db.models.functions import Coalesce
from datetime import datetime, timedelta
from decimal import Decimal
import logging  # Modul logging standar Python — pengganti print() untuk production

# Inisialisasi logger untuk modul Dashboard
logger = logging.getLogger(__name__)


@method_decorator(login_required, name='dispatch')
class DashboardView(TemplateView):
    """
    View utama DASHBOARD ERP — mengumpulkan data dari SELURUH modul.

    Dashboard menampilkan ringkasan bisnis:
    - Sales overview (penjualan SO + POS, revenue, growth)
    - Statistik produk (total, stok rendah, terlaris)
    - Keuangan (pendapatan, pengeluaran, profit margin)
    - Grafik penjualan harian & bulanan (Chart.js)
    - HR stats (karyawan, absensi, penggajian)
    - Inventory (transfer, adjustment, nilai stok)

    Semua query dibungkus try/except agar dashboard tidak crash
    ketika salah satu modul bermasalah.

    Template: dashboard/index.html
    URL: / (halaman utama setelah login)
    """
    template_name = 'dashboard/index.html'
    
    def get_context_data(self, **kwargs):
        """Menambahkan data konteks tambahan ke template."""
        context = TemplateLayout.init(self, super().get_context_data(**kwargs))
        
        try:
            from apps.produk.models import Produk, Stok, Kategori
            from apps.penjualan.models import SalesOrder, SalesOrderItem, Customer
            from django.contrib.auth.models import User
            from django.utils import timezone
            
            today = timezone.now().date()
            month_start = today.replace(day=1)
            last_month_start = (month_start - timedelta(days=1)).replace(day=1)
            
            # --- FILTER WAKTU dari GET params ---
            start_date_str = self.request.GET.get('start_date', '')
            end_date_str = self.request.GET.get('end_date', '')
            filter_start = None
            filter_end = None
            has_date_filter = False
            
            if start_date_str:
                try:
                    filter_start = datetime.strptime(start_date_str, '%Y-%m-%d').date()
                    has_date_filter = True
                except ValueError:
                    pass
            if end_date_str:
                try:
                    filter_end = datetime.strptime(end_date_str, '%Y-%m-%d').date()
                    has_date_filter = True
                except ValueError:
                    pass
            
            context['filter_start_date'] = start_date_str
            context['filter_end_date'] = end_date_str
            context['has_date_filter'] = has_date_filter
            
            # --- 1. SALES OVERVIEW - Real Data ---
            from apps.pos.models import POSTransaction
            
            # Bangun filter tanggal sebagai dictionary kwargs
            # so_date_filter → untuk Sales Order, pos_date_filter → untuk POS
            so_date_filter = {}
            pos_date_filter = {}
            if filter_start:
                so_date_filter['tanggal__date__gte'] = filter_start
                pos_date_filter['tanggal__date__gte'] = filter_start
            if filter_end:
                so_date_filter['tanggal__date__lte'] = filter_end
                pos_date_filter['tanggal__date__lte'] = filter_end
            
            total_sales_so = SalesOrder.objects.exclude(status='cancelled').filter(**so_date_filter).count()
            total_sales_pos = POSTransaction.objects.exclude(status='cancelled').filter(**pos_date_filter).count()
            total_sales = total_sales_so + total_sales_pos
            
            revenue_so = SalesOrder.objects.filter(
                status__in=['confirmed', 'delivered', 'completed'],
                **so_date_filter
            ).aggregate(total=Sum('total_harga'))['total'] or 0
            
            revenue_pos = POSTransaction.objects.filter(
                status='paid',
                **pos_date_filter
            ).aggregate(total=Sum('total_harga'))['total'] or 0
            
            total_revenue = revenue_so + revenue_pos
            
            # Hitung pertumbuhan pendapatan dibanding bulan lalu (SO + POS)
            this_month_revenue_so = SalesOrder.objects.filter(
                tanggal__date__gte=month_start,
                status__in=['confirmed', 'delivered', 'completed']
            ).aggregate(total=Sum('total_harga'))['total'] or 0
            
            this_month_revenue_pos = POSTransaction.objects.filter(
                tanggal__date__gte=month_start,
                status='paid'
            ).aggregate(total=Sum('total_harga'))['total'] or 0
            
            this_month_revenue = this_month_revenue_so + this_month_revenue_pos
            
            last_month_revenue_so = SalesOrder.objects.filter(
                tanggal__date__gte=last_month_start,
                tanggal__date__lt=month_start,
                status__in=['confirmed', 'delivered', 'completed']
            ).aggregate(total=Sum('total_harga'))['total'] or 0
            
            last_month_revenue_pos = POSTransaction.objects.filter(
                tanggal__date__gte=last_month_start,
                tanggal__date__lt=month_start,
                status='paid'
            ).aggregate(total=Sum('total_harga'))['total'] or 0
            
            last_month_revenue = last_month_revenue_so + last_month_revenue_pos
            
            if last_month_revenue > 0:
                growth_percentage = ((this_month_revenue - last_month_revenue) / last_month_revenue) * 100
            else:
                growth_percentage = 100 if this_month_revenue > 0 else 0
            
            # Customer baru tahun ini — dari model Customer di modul Penjualan
            new_customers = Customer.objects.filter(
                dibuat_pada__year=timezone.now().year
            ).count()
            
            # Total produk aktif dan total stok keseluruhan
            total_produk = Produk.objects.filter(aktif=True).count()
            total_stok = Stok.objects.aggregate(total=Sum('jumlah'))['total'] or 0
            
            # ===== Hitung Total Keseluruhan Aset, Total Harga Beli, Total Harga Jual, Estimasi Keuntungan =====
            total_keseluruhan_aset = Decimal('0')
            total_harga_beli_ready = Decimal('0')
            total_harga_jual_ready = Decimal('0')
            estimasi_keuntungan = Decimal('0')
            
            try:
                from apps.penjualan.models import SalesOrderItem
                from apps.pos.models import POSTransactionItem
                
                # Qty terjual per produk dari SO (confirmed/delivered/completed)
                so_sold_filter = Q(sales_order__status__in=['confirmed', 'delivered', 'completed'])
                if filter_start:
                    so_sold_filter &= Q(sales_order__tanggal__date__gte=filter_start)
                if filter_end:
                    so_sold_filter &= Q(sales_order__tanggal__date__lte=filter_end)
                
                so_sold_by_produk = {}
                for item in SalesOrderItem.objects.filter(so_sold_filter).values('produk_id').annotate(total_qty=Sum('jumlah')):
                    so_sold_by_produk[item['produk_id']] = item['total_qty']
                
                # Qty terjual per produk dari POS (paid)
                pos_sold_filter_q = Q(transaction__status='paid')
                if filter_start:
                    pos_sold_filter_q &= Q(transaction__tanggal__date__gte=filter_start)
                if filter_end:
                    pos_sold_filter_q &= Q(transaction__tanggal__date__lte=filter_end)
                
                pos_sold_by_produk = {}
                for item in POSTransactionItem.objects.filter(pos_sold_filter_q).values('produk_id').annotate(total_qty=Sum('jumlah')):
                    pos_sold_by_produk[item['produk_id']] = item['total_qty']
                
                # Hitung per produk
                for produk in Produk.objects.prefetch_related('stok_set').all():
                    stok_saat_ini = sum(s.jumlah for s in produk.stok_set.all())
                    qty_sold_so = so_sold_by_produk.get(produk.pk, Decimal('0'))
                    qty_sold_pos = pos_sold_by_produk.get(produk.pk, Decimal('0'))
                    qty_total_pernah_masuk = stok_saat_ini + qty_sold_so + qty_sold_pos
                    
                    # Total Keseluruhan Aset = harga_beli × total stok pernah masuk
                    total_keseluruhan_aset += produk.harga_beli * qty_total_pernah_masuk
                    
                    # Hanya produk ready (stok > 0)
                    if stok_saat_ini > 0:
                        total_harga_beli_ready += produk.harga_beli * stok_saat_ini
                        total_harga_jual_ready += produk.harga_jual * stok_saat_ini
                
                estimasi_keuntungan = total_harga_jual_ready - total_harga_beli_ready
            except Exception as asset_err:
                # Catat error perhitungan aset ke log — tidak menghentikan proses
                logger.error("Error menghitung total aset: %s", asset_err, exc_info=True)
            
            context['sales_overview'] = {
                'total_sales': total_sales,
                'revenue': total_revenue,
                'growth': round(growth_percentage, 1),
                'new_customers': new_customers,
                'products': total_produk,
                'stock': int(total_stok),
                'total_keseluruhan_aset': total_keseluruhan_aset,
                'total_harga_beli': total_harga_beli_ready,
                'total_harga_jual': total_harga_jual_ready,
                'estimasi_keuntungan': estimasi_keuntungan,
            }
            
            # --- 2. SALES SLIDER - Real Data ---
            # Slider 1: Transaksi POS + Top Product dari POS
            # Slider 2: Sales Order + Top Product dari SO
            # Slider 3: Produk dengan stock terbanyak
            
            weekly_sales_data = []
            
            # ===== SLIDER 1: Transaksi POS =====
            try:
                from apps.pos.models import POSTransactionItem
                
                # POS queries — with optional date filter
                pos_qs = POSTransaction.objects.filter(status='paid', **pos_date_filter)
                total_pos_count = pos_qs.count()
                total_pos_revenue = pos_qs.aggregate(total=Sum('total_harga'))['total'] or 0
                
                # Top products dari POS
                pos_item_filter = {'transaction__status': 'paid'}
                if filter_start:
                    pos_item_filter['transaction__tanggal__date__gte'] = filter_start
                if filter_end:
                    pos_item_filter['transaction__tanggal__date__lte'] = filter_end
                
                top_pos_items = POSTransactionItem.objects.filter(
                    **pos_item_filter
                ).values('produk__id', 'produk__nama', 'produk__gambar').annotate(
                    total_qty=Sum('jumlah'),
                    total_revenue=Sum('subtotal')
                ).order_by('-total_qty')[:3]
                
                pos_items_list = []
                top_pos_product = None
                
                for item in top_pos_items:
                    pos_items_list.append({
                        'name': item['produk__nama'],
                        'count': int(item['total_qty'])
                    })
                    if top_pos_product is None and item['produk__id']:
                        produk_obj = Produk.objects.filter(pk=item['produk__id']).first()
                        if produk_obj:
                            top_pos_product = produk_obj
                
                # Format revenue
                if total_pos_revenue < 1000000:
                    earning_str = f'Rp {total_pos_revenue/1000:.1f}k'
                else:
                    earning_str = f'Rp {total_pos_revenue/1000000:.1f}jt'
                
                weekly_sales_data.append({
                    'category': 'Transaksi POS',
                    'items': pos_items_list if pos_items_list else [
                        {'name': 'Belum ada transaksi', 'count': 0}
                    ],
                    'earning': earning_str,
                    'growth': total_pos_count,
                    'product_image': top_pos_product.gambar if top_pos_product and top_pos_product.gambar else None
                })
                
            except Exception as e:
                weekly_sales_data.append({
                    'category': 'Transaksi POS',
                    'items': [{'name': 'Belum ada data', 'count': 0}],
                    'earning': 'Rp 0',
                    'growth': 0,
                    'product_image': None
                })
            
            # ===== SLIDER 2: Sales Order =====
            try:
                # SO queries — with optional date filter
                so_qs = SalesOrder.objects.filter(
                    status__in=['confirmed', 'delivered', 'completed'],
                    **so_date_filter
                )
                total_so = so_qs.count()
                total_so_revenue = so_qs.aggregate(total=Sum('total_harga'))['total'] or 0
                
                # Top products dari Sales Order
                so_item_filter = {'sales_order__status__in': ['confirmed', 'delivered', 'completed']}
                if filter_start:
                    so_item_filter['sales_order__tanggal__date__gte'] = filter_start
                if filter_end:
                    so_item_filter['sales_order__tanggal__date__lte'] = filter_end
                
                top_so_items = SalesOrderItem.objects.filter(
                    **so_item_filter
                ).values('produk__id', 'produk__nama', 'produk__gambar').annotate(
                    total_qty=Sum('jumlah'),
                    total_revenue=Sum('subtotal')
                ).order_by('-total_qty')[:3]
                
                so_items_list = []
                top_so_product = None
                
                for item in top_so_items:
                    so_items_list.append({
                        'name': item['produk__nama'],
                        'count': int(item['total_qty'])
                    })
                    if top_so_product is None and item['produk__id']:
                        produk_obj = Produk.objects.filter(pk=item['produk__id']).first()
                        if produk_obj:
                            top_so_product = produk_obj
                
                # Format revenue
                if total_so_revenue < 1000000:
                    earning_str = f'Rp {total_so_revenue/1000:.1f}k'
                else:
                    earning_str = f'Rp {total_so_revenue/1000000:.1f}jt'
                
                weekly_sales_data.append({
                    'category': 'Sales Order',
                    'items': so_items_list if so_items_list else [
                        {'name': 'Belum ada order', 'count': 0}
                    ],
                    'earning': earning_str,
                    'growth': total_so,
                    'product_image': top_so_product.gambar if top_so_product and top_so_product.gambar else None
                })
                
            except Exception as e:
                weekly_sales_data.append({
                    'category': 'Sales Order',
                    'items': [{'name': 'Belum ada data', 'count': 0}],
                    'earning': 'Rp 0',
                    'growth': 0,
                    'product_image': None
                })
            
            # ===== SLIDER 3: Produk dengan Stock Terbanyak =====
            try:
                # Gunakan Coalesce agar nilai None menjadi 0 (aman untuk perhitungan)
                # Menampilkan semua produk termasuk non-aktif
                # Coalesce dan Decimal sudah di-import di bagian atas file
                
                highest_stock_products = Produk.objects.annotate(
                    total_stock=Coalesce(Sum('stok_set__jumlah'), Decimal('0'))
                ).order_by('-total_stock')[:3]
                
                stock_items_list = []
                highest_stock_product = None
                total_stock_value = 0
                
                for produk in highest_stock_products:
                    # Coalesce menjamin tidak None, tapi tetap aman dikonversi ke float
                    stock_count = produk.total_stock
                    
                    stock_items_list.append({
                        'name': produk.nama,
                        'count': int(stock_count)
                    })
                    
                    # Ambil gambar produk dengan stok tertinggi (item pertama)
                    if highest_stock_product is None:
                        highest_stock_product = produk
                    
                    # Hitung total nilai stok (stok × harga jual)
                    total_stock_value += float(stock_count) * float(produk.harga_jual or 0)
                
                # Format nilai ke format singkat
                if total_stock_value < 1000000:
                    value_str = f'Rp {total_stock_value/1000:.1f}k'
                else:
                    value_str = f'Rp {total_stock_value/1000000:.1f}jt'
                
                weekly_sales_data.append({
                    'category': 'Produk Stock Terbanyak',
                    'items': stock_items_list if stock_items_list else [
                        {'name': 'Belum ada produk', 'count': 0}
                    ],
                    'earning': value_str,
                    'growth': 8,
                    'product_image': highest_stock_product.gambar if highest_stock_product and highest_stock_product.gambar else None
                })
                
            except Exception as e:
                weekly_sales_data.append({
                    'category': 'Produk Stock Terbanyak',
                    'items': [{'name': 'Belum ada data', 'count': 0}],
                    'earning': 'Rp 0',
                    'growth': 0,
                    'product_image': None
                })

            
            context['weekly_sales_data'] = weekly_sales_data
            
            # --- 3. TOP PRODUCTS TABLE - Real Data (Sales Order + POS) ---
            from apps.pos.models import POSTransactionItem
            from collections import defaultdict
            
            # Dictionary untuk menggabungkan data penjualan dari SO + POS
            # Key = produk_id, Value = {total_qty, total_revenue, produk_data}
            product_sales = defaultdict(lambda: {'total_qty': 0, 'total_revenue': 0, 'produk_data': None})
            
            # Ambil data penjualan dari SalesOrderItem (dengan filter tanggal)
            so_top_filter = {'sales_order__status__in': ['confirmed', 'delivered', 'completed']}
            if filter_start:
                so_top_filter['sales_order__tanggal__date__gte'] = filter_start
            if filter_end:
                so_top_filter['sales_order__tanggal__date__lte'] = filter_end
            
            so_items = SalesOrderItem.objects.filter(
                **so_top_filter
            ).values(
                'produk__id',
                'produk__nama',
                'produk__sku',
                'produk__harga_jual',
                'produk__harga_beli',
                'produk__gambar'
            ).annotate(
                total_qty=Sum('jumlah'),
                total_revenue=Sum('subtotal')
            )
            
            for item in so_items:
                pid = item['produk__id']
                product_sales[pid]['total_qty'] += float(item['total_qty'] or 0)
                product_sales[pid]['total_revenue'] += float(item['total_revenue'] or 0)
                product_sales[pid]['produk_data'] = item
            
            # Ambil data penjualan dari POSTransactionItem (dengan filter tanggal)
            pos_top_filter = {'transaction__status': 'paid'}
            if filter_start:
                pos_top_filter['transaction__tanggal__date__gte'] = filter_start
            if filter_end:
                pos_top_filter['transaction__tanggal__date__lte'] = filter_end
            
            pos_items = POSTransactionItem.objects.filter(
                **pos_top_filter
            ).values(
                'produk__id',
                'produk__nama',
                'produk__sku',
                'produk__harga_jual',
                'produk__harga_beli',
                'produk__gambar'
            ).annotate(
                total_qty=Sum('jumlah'),
                total_revenue=Sum('subtotal')
            )
            
            for item in pos_items:
                pid = item['produk__id']
                product_sales[pid]['total_qty'] += float(item['total_qty'] or 0)
                product_sales[pid]['total_revenue'] += float(item['total_revenue'] or 0)
                if not product_sales[pid]['produk_data']:
                    product_sales[pid]['produk_data'] = item
            
            # Urutkan berdasarkan total revenue terbesar, ambil 5 teratas
            sorted_products = sorted(
                product_sales.items(),
                key=lambda x: x[1]['total_revenue'],
                reverse=True
            )[:5]
            
            top_products_list = []
            for pid, data in sorted_products:
                item = data['produk_data']
                if not item:
                    continue
                
                # Ambil objek produk asli untuk penanganan gambar yang benar
                produk_obj = Produk.objects.filter(pk=pid).first()
                    
                # Ambil status stok saat ini untuk menentukan label status
                total_stock = Stok.objects.filter(
                    produk__id=pid
                ).aggregate(total=Sum('jumlah'))['total'] or 0
                
                if total_stock > 10:
                    status = 'In Stock'
                    status_class = 'success'
                elif total_stock > 0:
                    status = 'Low Stock'
                    status_class = 'warning'
                else:
                    status = 'Out of Stock'
                    status_class = 'danger'
                
                # Hitung keuntungan (profit)
                revenue = data['total_revenue']
                cost = float(item['produk__harga_beli'] or 0) * data['total_qty']
                profit = revenue - cost
                profit_percentage = (profit / revenue * 100) if revenue > 0 else 0
                
                top_products_list.append({
                    'id': pid,
                    'name': item['produk__nama'],
                    'sku': item['produk__sku'],
                    'image': produk_obj.gambar if produk_obj and produk_obj.gambar else None,
                    'status': status,
                    'status_class': status_class,
                    'revenue': revenue,
                    'profit': profit,
                    'profit_percentage': round(profit_percentage, 1),
                    'qty_sold': int(data['total_qty'])
                })
            
            context['top_products'] = top_products_list
            
            # --- 4. ACTIVITY TIMELINE - Real Data from Activity Log ---
            try:
                from apps.activity_log.models import UserActivity
                recent_activities = UserActivity.objects.all().order_by('-timestamp')[:5]
                
                activity_timeline = []
                for activity in recent_activities:
                    # Hitung selisih waktu untuk tampilan "X hari/jam/menit lalu"
                    time_diff = timezone.now() - activity.timestamp
                    if time_diff.days > 0:
                        time_ago = f"{time_diff.days} hari lalu"
                    elif time_diff.seconds // 3600 > 0:
                        time_ago = f"{time_diff.seconds // 3600} jam lalu"
                    else:
                        time_ago = f"{time_diff.seconds // 60} menit lalu"
                    
                    # Tentukan warna badge berdasarkan jenis aksi
                    color_map = {
                        'create': 'success',
                        'update': 'info',
                        'delete': 'danger',
                        'view': 'primary',
                        'login': 'success',
                        'logout': 'warning',
                    }
                    color = color_map.get(activity.action, 'primary')
                    
                    # Format judul aktivitas
                    title = f"{activity.get_action_display()}"
                    if activity.model_name:
                        title += f" {activity.model_name}"
                    if activity.object_repr:
                        title += f": {activity.object_repr}"
                    
                    activity_timeline.append({
                        'title': title,
                        'time': time_ago,
                        'color': color,
                        'desc': activity.description or f"User {activity.user.username if activity.user else 'Unknown'} melakukan {activity.get_action_display()}",
                    })
                
                if activity_timeline:
                    context['activity_timeline'] = activity_timeline
                else:
                    raise Exception("No activities")
                    
            except Exception as e:
                # Catat error loading aktivitas — gunakan fallback data dummy
                logger.error("Error loading activities: %s", e, exc_info=True)
                # Fallback ke data dummy jika gagal load aktivitas
                context['activity_timeline'] = [
                    {
                        'title': 'Belum ada aktivitas',
                        'time': 'Baru saja',
                        'color': 'secondary',
                        'desc': 'Mulai gunakan sistem untuk melihat aktivitas',
                    }
                ]
            
            # --- 5. MARKETING & SALES METRICS - REPLACED WITH PAYMENT METHOD STATS ---
            try:
                from apps.pos.models import MetodePembayaran
                
                # Ambil semua metode pembayaran beserta total revenue
                # Gunakan Coalesce agar None menjadi 0
                payment_methods = MetodePembayaran.objects.annotate(
                    revenue=Coalesce(Sum('postransaction__total_harga', filter=Q(postransaction__status='paid')), Decimal('0')),
                    trx_count=Count('postransaction', filter=Q(postransaction__status='paid'))
                ).order_by('-revenue')
                
                # Hitung total revenue seluruh metode untuk persentase share
                total_revenue_all = sum(pm.revenue for pm in payment_methods) or Decimal('1')
                
                marketing_sales_data = []
                
                if payment_methods.exists():
                    # Fungsi helper untuk membangun data kartu statistik pembayaran
                    def build_card_data(method, title):
                        # Hitung statistik tambahan (saldo, pendapatan, pengeluaran)
                        """Membuat data kartu dashboard dari parameter yang diberikan."""
                        saldo = method.saldo
                        pendapatan = method.revenue
                        # Pengeluaran needs to be calculated (PO + Biaya)
                        try:
                            pengeluaran = method.total_pengeluaran
                        except:
                            pengeluaran = 0
                            
                        trx_total = method.trx_count
                        
                        # Hitung persentase share dari total revenue
                        share_percent = round((pendapatan / total_revenue_all) * 100, 1)
                        
                        # Format mata uang ke singkat (Rp Xk / Rp Xjt)
                        def fmt(val): 
                            """Format angka untuk ditampilkan di dashboard."""
                            return f'Rp {val/1000:.0f}k' if val < 1000000 else f'Rp {val/1000000:.1f}jt'
                        
                        # Statistik metode pembayaran — menggunakan label singkat dan bersih
                        # Label dibuat minimalis agar tampilan ringkas tanpa menghilangkan konteks
                        
                        stats = [
                            {'label': 'Saldo', 'value': fmt(saldo)},
                            {'label': 'Masuk', 'value': fmt(pendapatan)},
                            {'label': 'Keluar', 'value': fmt(pengeluaran)},
                            {'label': 'Trx', 'value': str(trx_total)},
                        ]
                        
                        # URLs
                        detail_url = f"/pengaturan/pembayaran/{method.pk}/" # Hardcoded based on standard URL pattern or use reverse
                        # We can use 'pengaturan:metode_pembayaran_detail' but need reverse inside view or pass ID
                        # Let's construct data so template can generate URL or pass ID
                        
                        return {
                            'title': title,
                            'total': method.nama,
                            'growth': share_percent, # Percentage share
                            'stats': stats,
                            'product_image': method.gambar if method.gambar else None,
                            'id': method.pk # Pass ID for URL generation in template
                        }

                    # === 1. Metode Pembayaran Tertinggi ===
                    marketing_sales_data.append(build_card_data(payment_methods.first(), 'Metode Pembayaran Tertinggi'))
                    
                    # === 2. Metode Pembayaran Terrendah ===
                    low_method = payment_methods.last()
                    marketing_sales_data.append(build_card_data(low_method, 'Metode Pembayaran Terrendah'))
                    
                else:
                    # Fallback jika belum ada metode pembayaran
                    marketing_sales_data = [
                        {'title': 'Metode Pembayaran Tertinggi', 'total': 'Belum ada data', 'growth': 0, 'stats': [], 'id': None},
                        {'title': 'Metode Pembayaran Terrendah', 'total': 'Belum ada data', 'growth': 0, 'stats': [], 'id': None}
                    ]
                    
            except Exception as e:
                # Catat error perhitungan statistik pembayaran
                logger.error("Error menghitung statistik pembayaran: %s", e, exc_info=True)
                marketing_sales_data = []
            
            context['marketing_sales_data'] = marketing_sales_data
            
            # --- 6. CHARTS DATA ---
            
            # Sales Chart Data — "Penjualan Bulan Ini"
            # Show daily sales for the current month (day 1 to today)
            sales_data = []
            sales_labels = []
            chart_start = month_start
            chart_end_date = today
            # Jika filter tanggal aktif, gunakan rentang filter sebagai gantinya
            if filter_start and filter_end:
                chart_start = filter_start
                chart_end_date = filter_end
            
            num_days = (chart_end_date - chart_start).days + 1
            for i in range(num_days):
                date = chart_start + timedelta(days=i)
                total_so = SalesOrder.objects.filter(
                    tanggal__date=date,
                    status__in=['confirmed', 'delivered', 'completed']
                ).aggregate(total=Sum('total_harga'))['total'] or 0
                total_pos_day = POSTransaction.objects.filter(
                    tanggal__date=date,
                    status='paid'
                ).aggregate(total=Sum('total_harga'))['total'] or 0
                sales_data.append(float(total_so) + float(total_pos_day))
                sales_labels.append(date.day)
            context['sales_chart_data'] = sales_data
            context['sales_chart_labels'] = sales_labels
            
            # Default data chart — akan di-override dengan data riil jika tersedia
            context['live_visitors_data'] = [0]  # Default: keuntungan per cabang
            context['visits_by_day_data'] = [0]  # Default: biaya per kategori
            context['cabang_names'] = ['Belum ada']
            context['biaya_labels'] = ['Belum ada']
            
            # --- 7. USER TABLE - Real Data with Roles ---
            latest_users = User.objects.all().order_by('-date_joined')[:7]
            users_list = []
            
            for user in latest_users:
                # Tentukan role user
                if user.is_superuser:
                    role = 'Admin'
                    role_icon = 'ri-vip-crown-line'
                    role_color = 'danger'
                elif user.is_staff:
                    role = 'Editor'
                    role_icon = 'ri-edit-box-line'
                    role_color = 'info'
                else:
                    role = 'Subscriber'
                    role_icon = 'ri-user-line'
                    role_color = 'success'
                
                # Tentukan status user
                if user.is_active:
                    if user.last_login and (timezone.now() - user.last_login).days < 7:
                        status = 'Active'
                        status_class = 'success'
                    else:
                        status = 'Pending'
                        status_class = 'warning'
                else:
                    status = 'Inactive'
                    status_class = 'secondary'
                
                users_list.append({
                    'id': user.id,  # PENTING: diperlukan untuk URL reverse di template
                    'username': user.username,
                    'email': user.email,
                    'role': role,
                    'role_icon': role_icon,
                    'role_color': role_color,
                    'status': status,
                    'status_class': status_class,
                    'is_superuser': user.is_superuser,  # For delete action condition
                })
            
            context['latest_users'] = users_list
            
            # Sales This Month
            context['sales_this_month'] = this_month_revenue
            
            # Statistik tambahan
            context['total_customers'] = Customer.objects.filter(aktif=True).count()
            context['total_produk'] = total_produk
            context['total_sales'] = total_sales
            context['total_revenue'] = total_revenue

            # --- NEW: ERP Dashboard Cards Data ---
            # --- ERP Dashboard Cards Data ---
            
            # Initialize with safe defaults FIRST
            context['cabang_profit_data'] = []
            
            try:
                from apps.produk.models import Gudang
                from apps.pembelian.models import PurchaseOrder
                from apps.biaya.models import TransaksiBiaya  # DIPERBAIKI: sebelumnya Biaya
                

                
                # 1. Cabang/Gudang data
                total_gudang = Gudang.objects.filter(aktif=True).count()
                
                gudang_ratio_percent = round((total_gudang / (total_produk + total_gudang) * 100)) if (total_produk + total_gudang) > 0 else 0
                
                context['cabang_data'] = {
                    'total_gudang': total_gudang,
                    'total_produk': total_produk,
                    'gudang_percent': gudang_ratio_percent,
                    'produk_percent': 100 - gudang_ratio_percent
                }

                
                # 2. Profit/Keuntungan calculation
                # Keuntungan = (harga_jual - harga_beli) * jumlah terjual dari SO + POS
                
                # Keuntungan dari Sales Order
                from apps.penjualan.models import SalesOrderItem
                profit_so_filter = {'sales_order__status__in': ['confirmed', 'delivered', 'completed']}
                if filter_start:
                    profit_so_filter['sales_order__tanggal__date__gte'] = filter_start
                if filter_end:
                    profit_so_filter['sales_order__tanggal__date__lte'] = filter_end
                
                keuntungan_so = SalesOrderItem.objects.filter(
                    **profit_so_filter
                ).annotate(
                    margin=ExpressionWrapper(
                        (F('harga_satuan') - F('produk__harga_beli')) * F('jumlah'),
                        output_field=DecimalField()
                    )
                ).aggregate(total=Sum('margin'))['total'] or 0
                
                # Keuntungan dari POS Transaction
                from apps.pos.models import POSTransactionItem
                profit_pos_filter = {'transaction__status': 'paid'}
                if filter_start:
                    profit_pos_filter['transaction__tanggal__date__gte'] = filter_start
                if filter_end:
                    profit_pos_filter['transaction__tanggal__date__lte'] = filter_end
                
                keuntungan_pos = POSTransactionItem.objects.filter(
                    **profit_pos_filter
                ).annotate(
                    margin=ExpressionWrapper(
                        (F('harga_satuan') - F('produk__harga_beli')) * F('jumlah'),
                        output_field=DecimalField()
                    )
                ).aggregate(total=Sum('margin'))['total'] or 0
                
                # Total keuntungan dari semua penjualan
                total_keuntungan = float(keuntungan_so or 0) + float(keuntungan_pos or 0)
                
                # Total revenue (untuk persentase margin)
                total_sales_revenue = SalesOrder.objects.filter(
                    status__in=['confirmed', 'delivered', 'completed']
                ).aggregate(total=Sum('total_harga'))['total'] or 0
                
                revenue_pos = POSTransaction.objects.filter(
                    status='paid'
                ).aggregate(total=Sum('total_harga'))['total'] or 0
                
                total_revenue = float(total_sales_revenue or 0) + float(revenue_pos or 0)
                
                # Persentase margin keuntungan
                profit_margin = round((total_keuntungan / total_revenue * 100), 1) if total_revenue > 0 else 0
                
                # Ambil data pembelian sebagai referensi
                total_purchase_cost = PurchaseOrder.objects.filter(
                    status__in=['approved', 'received']
                ).aggregate(total=Sum('total_harga'))['total'] or 0
                
                # Total biaya operasional
                total_expenses = TransaksiBiaya.objects.aggregate(total=Sum('jumlah'))['total'] or 0
                
                context['profit_data'] = {
                    'gross_profit': total_keuntungan,
                    'net_profit': total_keuntungan - float(total_expenses or 0),
                    'revenue': total_revenue,
                    'cogs': total_purchase_cost,
                    'expenses': total_expenses,
                    'margin_percent': profit_margin,
                    'is_profit': total_keuntungan > 0
                }

                
                # 3. Pembelian/Purchase data
                total_pembelian_count = PurchaseOrder.objects.exclude(status='cancelled').count()
                
                context['pembelian_data'] = {
                    'total_count': total_pembelian_count,
                    'total_value': total_purchase_cost
                }
                
                # 4. Biaya/Expense total
                context['biaya_total'] = total_expenses
                
                # 5. Data cabang/gudang dengan rincian keuntungan & pembelian
                # Menggunakan FK gudang langsung dari SalesOrder dan PurchaseOrder
                # (lebih akurat daripada via Produk.cabang yang bisa berubah)
                from apps.penjualan.models import SalesOrderItem
                from apps.pos.models import POSTransactionItem
                
                cabang_list = Gudang.objects.filter(aktif=True).order_by('nama')[:7]
                cabang_stats = []
                cabang_biaya_values = []  # Total pembelian per cabang untuk chart biaya
                
                for gudang in cabang_list:
                    # Hitung jumlah produk di gudang ini
                    produk_count = Produk.objects.filter(cabang=gudang, aktif=True).count()
                    
                    # === KEUNTUNGAN per cabang (dari SalesOrder.gudang langsung) ===
                    # Revenue SO di gudang ini
                    gudang_revenue_so = SalesOrder.objects.filter(
                        gudang=gudang,
                        status__in=['confirmed', 'delivered', 'completed']
                    ).aggregate(total=Sum('total_harga'))['total'] or 0
                    
                    # Margin keuntungan SO di gudang ini
                    gudang_profit_so = SalesOrderItem.objects.filter(
                        sales_order__gudang=gudang,
                        sales_order__status__in=['confirmed', 'delivered', 'completed']
                    ).annotate(
                        margin=ExpressionWrapper(
                            (F('harga_satuan') - F('produk__harga_beli')) * F('jumlah'),
                            output_field=DecimalField()
                        )
                    ).aggregate(total=Sum('margin'))['total'] or 0
                    
                    # Revenue & margin POS (menggunakan transaction__gudang langsung)
                    # POSTransaction PUNYA gudang FK, jadi pakai langsung seperti SalesOrder
                    gudang_revenue_pos = POSTransactionItem.objects.filter(
                        transaction__gudang=gudang,
                        transaction__status='paid'
                    ).aggregate(total=Sum('subtotal'))['total'] or 0
                    
                    gudang_profit_pos = POSTransactionItem.objects.filter(
                        transaction__gudang=gudang,
                        transaction__status='paid'
                    ).annotate(
                        margin=ExpressionWrapper(
                            (F('harga_satuan') - F('produk__harga_beli')) * F('jumlah'),
                            output_field=DecimalField()
                        )
                    ).aggregate(total=Sum('margin'))['total'] or 0
                    
                    gudang_revenue = float(gudang_revenue_so or 0) + float(gudang_revenue_pos or 0)
                    gudang_profit = float(gudang_profit_so or 0) + float(gudang_profit_pos or 0)
                    
                    # === PEMBELIAN per cabang (dari PurchaseOrder.gudang langsung) ===
                    gudang_pembelian = PurchaseOrder.objects.filter(
                        gudang=gudang,
                        status__in=['approved', 'received']
                    ).aggregate(total=Sum('total_harga'))['total'] or 0
                    
                    cabang_stats.append({
                        'nama': gudang.nama,
                        'kode': gudang.kode,
                        'produk_count': produk_count,
                        'revenue': gudang_revenue,
                        'profit': gudang_profit,
                        'pembelian': float(gudang_pembelian or 0)
                    })
                    cabang_biaya_values.append(float(gudang_pembelian or 0))
                
                context['cabang_profit_data'] = cabang_stats

                # Grafik Keuntungan per Cabang — data dari penjualan riil per SO.gudang
                cabang_name_list = [c['nama'][:10] for c in cabang_stats] if cabang_stats else ['Belum ada']
                context['cabang_names'] = cabang_name_list
                
                if cabang_stats:
                    profit_values = [float(c['profit']) for c in cabang_stats]
                    context['live_visitors_data'] = profit_values
                
                # Grafik Biaya per Cabang — total pembelian (PO) per gudang
                # Jika ada data pembelian per cabang, tampilkan itu
                # Jika tidak ada PO, fallback ke biaya operasional per kategori
                has_po_data = any(v > 0 for v in cabang_biaya_values)
                
                if has_po_data:
                    # Tampilkan total pembelian per cabang
                    context['visits_by_day_data'] = cabang_biaya_values
                    context['biaya_labels'] = cabang_name_list
                else:
                    # Fallback: biaya operasional per kategori
                    expenses_by_cat = TransaksiBiaya.objects.values('kategori__nama').annotate(
                        total=Sum('jumlah')
                    ).order_by('-total')[:7]
                    
                    if expenses_by_cat:
                        expense_values = [float(item['total']) for item in expenses_by_cat]
                        expense_labels = [item['kategori__nama'] or 'Lainnya' for item in expenses_by_cat]
                        context['visits_by_day_data'] = expense_values
                        context['biaya_labels'] = expense_labels

                
                # 6. Loss/Kerugian per cabang (expenses allocated)
                if total_gudang > 0:
                    expense_per_gudang = total_expenses / total_gudang
                    context['expense_per_cabang'] = expense_per_gudang
                else:
                    context['expense_per_cabang'] = 0
                

                
            except Exception as erp_error:
                logger.error("[DASHBOARD ERP CARDS] Error: %s", erp_error, exc_info=True)


        except Exception as e:
            # Catat error fatal dashboard — gunakan nilai default aman
            logger.error("[DASHBOARD ERROR] %s", e, exc_info=True)
            # Nilai default aman jika seluruh proses gagal
            context.update({
                'sales_overview': {
                    'total_sales': 0, 'revenue': 0, 'growth': 0,
                    'new_customers': 0, 'products': 0, 'stock': 0,
                    'total_keseluruhan_aset': 0, 'total_harga_beli': 0,
                    'total_harga_jual': 0, 'estimasi_keuntungan': 0
                },
                'total_produk': 0, 'total_sales': 0, 'total_revenue': 0,
                'sales_chart_data': [0, 0, 0, 0, 0, 0, 0], 
                'live_visitors_data': [0, 0, 0, 0, 0, 0, 0], 
                'visits_by_day_data': [0, 0, 0, 0, 0, 0, 0], 
                'latest_users': [],
                'marketing_sales_data': [], 
                'weekly_sales_data': [],
                'top_products': [],
                'activity_timeline': [],
                'sales_this_month': 0,
                'total_customers': 0,
                # Nilai default aman untuk Card Dashboard ERP
                'cabang_data': {
                    'total_gudang': 0,
                    'total_produk': 0,
                    'gudang_percent': 0,
                    'produk_percent': 0
                },
                'profit_data': {
                    'gross_profit': 0,
                    'net_profit': 0,
                    'revenue': 0,
                    'cogs': 0,
                    'expenses': 0,
                    'margin_percent': 0,
                    'is_profit': False
                },
                'pembelian_data': {
                    'total_count': 0,
                    'total_value': 0
                },
                'biaya_total': 0,
                'cabang_profit_data': [],
                'expense_per_cabang': 0,
                'cabang_names': ['Belum ada'],
                'biaya_labels': ['Belum ada'],
                'sales_chart_labels': [],
            })

        return context
