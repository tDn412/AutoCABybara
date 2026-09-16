#!/usr/bin/env python3
"""
scripts/build_dcim_dashboard.py
Tạo trang web DCIM Monitoring Dashboard (app/static/dcim_dashboard.html)
tuân thủ tuyệt đối Brand Guidelines Viettel và yêu cầu UI/UX.
"""

import json
from pathlib import Path

base_dir = Path("/home/tu/Documents/AutoCAB/cloud-impact-lab")
data_path = base_dir / "app/static/dcim_data.json"
html_output_path = base_dir / "app/static/dcim_dashboard.html"

with open(data_path, "r", encoding="utf-8") as f:
    dcim_data = json.load(f)

json_data_str = json.dumps(dcim_data, ensure_ascii=False)

html_content = f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>VIETTEL CLOUD INFRASTRUCTURE MONITORING — DCIM & Operations Dashboard</title>
  <link rel="icon" type="image/png" href="/static/images/viettel_logo.png">
  
  <!-- Fonts: Montserrat (Headings & Numbers), Inter (Body), JetBrains Mono (Data/Code) -->
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&family=Montserrat:wght@500;600;700;800&display=swap" rel="stylesheet">
  
  <!-- TailwindCSS CDN -->
  <script src="https://cdn.tailwindcss.com"></script>
  <script>
    tailwind.config = {{
      theme: {{
        extend: {{
          colors: {{
            brand: {{
              red: '#EE0033',
              redHover: '#D0002C',
              navy: '#0B192C',
              navyDark: '#07101C',
              navyLight: '#142942',
              bg: '#F8F9FA',
              card: '#FFFFFF',
              textPrimary: '#1E1E1E',
              textSecondary: '#2B2B2B',
              textMuted: '#64748B',
              border: '#E2E8F0',
              borderLight: '#F1F5F9',
              green: '#28A745',
              greenLight: '#E8F5E9',
              yellow: '#FFB800',
              yellowLight: '#FFF8E1',
              redLight: '#FDE8E8'
            }}
          }},
          fontFamily: {{
            sans: ['Inter', 'Segoe UI', 'sans-serif'],
            heading: ['Montserrat', 'Inter', 'sans-serif'],
            mono: ['"JetBrains Mono"', 'monospace']
          }}
        }}
      }}
    }}
  </script>

  <!-- Lucide Icons & Chart.js -->
  <script src="https://unpkg.com/lucide@latest"></script>
  <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>

  <style>
    body {{
      font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      background-color: #F8F9FA;
      color: #1E1E1E;
    }}
    .font-heading {{
      font-family: 'Montserrat', sans-serif;
    }}
    .font-mono {{
      font-family: 'JetBrains Mono', monospace;
    }}
    /* Custom Scrollbar for NOC Monitoring */
    ::-webkit-scrollbar {{
      width: 6px;
      height: 6px;
    }}
    ::-webkit-scrollbar-track {{
      background: #F1F5F9;
    }}
    ::-webkit-scrollbar-thumb {{
      background: #CBD5E1;
      border-radius: 3px;
    }}
    ::-webkit-scrollbar-thumb:hover {{
      background: #94A3B8;
    }}
    .brand-red-line {{
      height: 3px;
      background-color: #EE0033;
    }}
    /* Active Nav Tab Indicator */
    .tab-active {{
      background-color: #EE0033 !important;
      color: #FFFFFF !important;
      font-weight: 600;
    }}
    .tab-inactive {{
      background-color: rgba(255, 255, 255, 0.08);
      color: #E2E8F0;
    }}
    .tab-inactive:hover {{
      background-color: rgba(255, 255, 255, 0.16);
      color: #FFFFFF;
    }}
    /* Badge styling */
    .badge-healthy {{
      background-color: #E8F5E9;
      color: #1B5E20;
      border: 1px solid #A5D6A7;
    }}
    .badge-warning {{
      background-color: #FFF8E1;
      color: #8D6E63;
      border: 1px solid #FFE082;
    }}
    .badge-critical {{
      background-color: #FDE8E8;
      color: #B71C1C;
      border: 1px solid #F8B4B4;
    }}
    /* Pulse dot */
    .pulse-dot {{
      animation: pulse-animation 2s infinite;
    }}
    @keyframes pulse-animation {{
      0% {{ box-shadow: 0 0 0 0 rgba(40, 167, 69, 0.6); }}
      70% {{ box-shadow: 0 0 0 8px rgba(40, 167, 69, 0); }}
      100% {{ box-shadow: 0 0 0 0 rgba(40, 167, 69, 0); }}
    }}
  </style>
</head>
<body class="min-h-screen flex flex-col antialiased">

  <!-- ==================== PHẦN 1: HEADER BRANDED ==================== -->
  <header class="bg-brand-navy text-white select-none z-30 sticky top-0 shadow-md">
    <div class="max-w-[1720px] mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-4">
      
      <!-- Góc trái: Logo & Tên hệ thống -->
      <div class="flex items-center gap-3.5">
        <div class="w-10 h-10 rounded-lg bg-brand-red flex items-center justify-center font-heading font-extrabold text-white text-xl shadow-inner tracking-tighter">
          VT
        </div>
        <div>
          <div class="flex items-center gap-2">
            <h1 class="text-base sm:text-lg font-heading font-bold tracking-tight text-white uppercase">
              VIETTEL CLOUD INFRASTRUCTURE MONITORING
            </h1>
            <span class="hidden md:inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
              <span class="w-1.5 h-1.5 rounded-full bg-emerald-400 pulse-dot"></span>
              LIVE 24/7
            </span>
          </div>
          <p class="text-xs text-slate-400 font-medium tracking-wide">
            Hệ thống Giám sát & Quản lý Hạ tầng DCIM Tập trung · AutoCAB Operations
          </p>
        </div>
      </div>

      <!-- Giữa: Chuyển Tab Chính -->
      <nav class="flex items-center bg-brand-navyDark/70 p-1 rounded-lg border border-slate-700/60 text-xs font-medium">
        <button id="nav-tab-monitoring" onclick="switchMainTab('monitoring')" class="px-3.5 py-1.5 rounded-md flex items-center gap-2 transition-all tab-active">
          <i data-lucide="layout-dashboard" class="w-4 h-4"></i>
          <span>Dashboard Giám Sát</span>
        </button>
        <button id="nav-tab-dcim" onclick="switchMainTab('dcim')" class="px-3.5 py-1.5 rounded-md flex items-center gap-2 transition-all tab-inactive">
          <i data-lucide="layers" class="w-4 h-4"></i>
          <span>Thành Phần DCIM & Chi Tiết</span>
          <span id="header-total-comp-badge" class="px-1.5 py-0.2 bg-white/20 rounded-full text-[10px] font-mono">384</span>
        </button>
        <a href="/" class="px-3 py-1.5 rounded-md flex items-center gap-1.5 transition-all text-slate-300 hover:text-white hover:bg-white/10 ml-1">
          <i data-lucide="git-pull-request" class="w-4 h-4 text-brand-red"></i>
          <span>AutoCAB Queue</span>
        </a>
      </nav>

      <!-- Góc phải: Đồng hồ Real-time & User Trực ca -->
      <div class="flex items-center gap-4">
        <!-- Đồng hồ thời gian thực -->
        <div class="text-right hidden sm:block border-r border-slate-700 pr-4">
          <div id="live-clock-time" class="font-mono text-sm font-bold text-white tracking-widest">
            --:--:--
          </div>
          <div id="live-clock-date" class="text-[11px] text-slate-400">
            Đang tải giờ...
          </div>
        </div>

        <!-- Avatar & Kỹ sư trực ca -->
        <div class="flex items-center gap-2.5">
          <div class="relative">
            <div class="w-9 h-9 rounded-full bg-slate-700 border border-slate-600 flex items-center justify-center text-sm font-bold text-slate-200">
              TN
            </div>
            <span class="absolute bottom-0 right-0 w-2.5 h-2.5 rounded-full bg-brand-green border-2 border-brand-navy"></span>
          </div>
          <div class="text-left leading-tight hidden lg:block">
            <div class="text-xs font-semibold text-white">Nguyễn Văn Tuấn</div>
            <div class="text-[10px] text-slate-400">Kỹ sư Trực ca · NOC L2</div>
          </div>
        </div>

      </div>

    </div>

    <!-- Đường viền ngang đỏ Viettel chuẩn Brand Guidelines -->
    <div class="brand-red-line w-full"></div>
  </header>

  <!-- ==================== MAIN CONTENT CONTAINER ==================== -->
  <main class="flex-1 max-w-[1720px] w-full mx-auto p-4 sm:p-6 space-y-6">

    <!-- ================================================================ -->
    <!-- TAB 1: DASHBOARD GIÁM SÁT HẠ TẦNG (MONITORING VIEW)                -->
    <!-- ================================================================ -->
    <div id="view-monitoring" class="space-y-6">
      
      <!-- PHẦN 2: KPI METRICS (TOP 4 CARDS) -->
      <section class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 sm:gap-5">
        
        <!-- KPI 1: Tỷ lệ Uptime -->
        <div class="bg-brand-card rounded-xl border border-brand-border p-4 sm:p-5 shadow-sm hover:shadow transition-shadow flex flex-col justify-between relative overflow-hidden">
          <div class="absolute top-0 right-0 w-24 h-24 bg-brand-green/5 rounded-bl-full -mr-4 -mt-4 pointer-events-none"></div>
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-brand-textMuted uppercase tracking-wider">Tỷ lệ Uptime SLA</span>
            <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold badge-healthy">
              <span class="w-1.5 h-1.5 rounded-full bg-brand-green"></span> Ổn định
            </span>
          </div>
          <div class="my-3">
            <div class="text-2xl sm:text-3xl font-heading font-extrabold text-brand-textPrimary tracking-tight">
              99.98<span class="text-lg font-semibold text-brand-textMuted">%</span>
            </div>
            <p class="text-xs text-brand-textMuted mt-1">
              Cam kết SLO: <span class="font-semibold text-brand-textPrimary">99.95%</span> · 30 ngày: 0 downtime
            </p>
          </div>
          <div class="pt-2 border-t border-brand-borderLight flex items-center justify-between text-xs text-brand-textMuted">
            <span>Thời gian hoạt động liên tục:</span>
            <span class="font-mono font-medium text-brand-textPrimary">142 ngày 08h</span>
          </div>
        </div>

        <!-- KPI 2: Số lượng Node / VM đang chạy -->
        <div class="bg-brand-card rounded-xl border border-brand-border p-4 sm:p-5 shadow-sm hover:shadow transition-shadow flex flex-col justify-between relative overflow-hidden">
          <div class="absolute top-0 right-0 w-24 h-24 bg-blue-500/5 rounded-bl-full -mr-4 -mt-4 pointer-events-none"></div>
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-brand-textMuted uppercase tracking-wider">Node / VM Hoạt Động</span>
            <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold badge-healthy">
              <span class="w-1.5 h-1.5 rounded-full bg-brand-green"></span> 100% Online
            </span>
          </div>
          <div class="my-3">
            <div class="text-2xl sm:text-3xl font-heading font-extrabold text-brand-textPrimary tracking-tight">
              <span id="kpi-hosts-count">35</span> <span class="text-base font-normal text-brand-textMuted">Hosts</span> / <span id="kpi-vms-count">122</span> <span class="text-base font-normal text-brand-textMuted">VMs</span>
            </div>
            <p class="text-xs text-brand-textMuted mt-1">
              <span id="kpi-instances-count" class="font-semibold text-brand-textPrimary">168</span> Module Instances · 3 Sites DC
            </p>
          </div>
          <div class="pt-2 border-t border-brand-borderLight flex items-center justify-between text-xs text-brand-textMuted">
            <span>Phân bố:</span>
            <span class="font-mono font-medium text-brand-textPrimary">Hà Nội (22) · ĐN (8) · HCM (5)</span>
          </div>
        </div>

        <!-- KPI 3: Mức sử dụng CPU / RAM tổng thể -->
        <div class="bg-brand-card rounded-xl border border-brand-border p-4 sm:p-5 shadow-sm hover:shadow transition-shadow flex flex-col justify-between relative overflow-hidden">
          <div class="absolute top-0 right-0 w-24 h-24 bg-amber-500/5 rounded-bl-full -mr-4 -mt-4 pointer-events-none"></div>
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-brand-textMuted uppercase tracking-wider">Mức Tải CPU & RAM</span>
            <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-800 border border-amber-200">
              Tải Trung Bình
            </span>
          </div>
          <div class="my-3 space-y-2">
            <div>
              <div class="flex justify-between text-xs font-medium text-brand-textSecondary mb-1">
                <span>CPU Pool: <strong class="text-brand-textPrimary font-mono">68.4%</strong></span>
                <span class="text-brand-textMuted">1,532 / 2,240 vCPUs</span>
              </div>
              <div class="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
                <div class="bg-blue-600 h-2 rounded-full" style="width: 68.4%"></div>
              </div>
            </div>
            <div>
              <div class="flex justify-between text-xs font-medium text-brand-textSecondary mb-1">
                <span>RAM Pool: <strong class="text-brand-textPrimary font-mono">74.2%</strong></span>
                <span class="text-brand-textMuted">6.6 / 8.9 TB Memory</span>
              </div>
              <div class="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
                <div class="bg-amber-500 h-2 rounded-full" style="width: 74.2%"></div>
              </div>
            </div>
          </div>
          <div class="pt-2 border-t border-brand-borderLight flex items-center justify-between text-xs text-brand-textMuted">
            <span>Ngưỡng cảnh báo:</span>
            <span class="font-mono text-amber-700 font-semibold">85.0% Max</span>
          </div>
        </div>

        <!-- KPI 4: CR chờ duyệt CAB -->
        <div class="bg-brand-card rounded-xl border border-brand-border p-4 sm:p-5 shadow-sm hover:shadow transition-shadow flex flex-col justify-between relative overflow-hidden">
          <div class="absolute top-0 right-0 w-24 h-24 bg-brand-red/5 rounded-bl-full -mr-4 -mt-4 pointer-events-none"></div>
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-brand-textMuted uppercase tracking-wider">Change Requests (CAB)</span>
            <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold badge-critical">
              <span class="w-1.5 h-1.5 rounded-full bg-brand-red"></span> 1 Xung Đột
            </span>
          </div>
          <div class="my-3">
            <div class="text-2xl sm:text-3xl font-heading font-extrabold text-brand-textPrimary tracking-tight">
              <span id="kpi-pending-crs">4</span> <span class="text-lg font-semibold text-brand-textMuted">CRs Chờ Duyệt</span>
            </div>
            <p class="text-xs text-brand-textMuted mt-1">
              Bảo trì đêm nay: <span class="font-semibold text-brand-red">CR-001 & CR-002</span>
            </p>
          </div>
          <div class="pt-2 border-t border-brand-borderLight flex items-center justify-between text-xs text-brand-textMuted">
            <span>Nguy cơ Quorum:</span>
            <span class="font-semibold text-brand-red">Cụm Payment (2/3 Nodes)</span>
          </div>
        </div>

      </section>

      <!-- PHẦN 3: BIỂU ĐỒ CHÍNH (MAIN CHARTS) -->
      <section class="grid grid-cols-1 lg:grid-cols-12 gap-5">
        
        <!-- Biểu đồ Chuỗi thời gian (8 Cột): Network Throughput -->
        <div class="lg:col-span-8 bg-brand-card rounded-xl border border-brand-border p-5 shadow-sm">
          <div class="flex flex-wrap items-center justify-between gap-3 mb-4">
            <div>
              <h2 class="text-base font-heading font-bold text-brand-textPrimary flex items-center gap-2">
                <i data-lucide="activity" class="w-4 h-4 text-brand-red"></i>
                Lưu Lượng Mạng Băng Thông (Network Throughput 24h)
              </h2>
              <p class="text-xs text-brand-textMuted mt-0.5">
                Đo kiểm lưu lượng tổng Inbound / Outbound tại các Gateway Core Switch
              </p>
            </div>
            <!-- Bộ chọn thời gian -->
            <div class="flex items-center bg-slate-100 p-0.5 rounded-lg text-xs font-medium text-brand-textMuted">
              <button class="px-2.5 py-1 rounded bg-white text-brand-textPrimary shadow-sm font-semibold">24 Giờ</button>
              <button class="px-2.5 py-1 rounded hover:text-brand-textPrimary">7 Ngày</button>
              <button class="px-2.5 py-1 rounded hover:text-brand-textPrimary">30 Ngày</button>
            </div>
          </div>

          <!-- Khu vực Chart Canvas -->
          <div class="relative h-[280px] w-full">
            <canvas id="chart-network-throughput"></canvas>
          </div>

          <!-- Thông số phụ dưới biểu đồ -->
          <div class="mt-4 pt-3 border-t border-brand-borderLight grid grid-cols-3 gap-2 text-center text-xs">
            <div>
              <div class="text-brand-textMuted">Đỉnh Inbound</div>
              <div class="font-mono font-bold text-sky-600 text-sm">62.8 Gbps</div>
            </div>
            <div>
              <div class="text-brand-textMuted">Đỉnh Outbound</div>
              <div class="font-mono font-bold text-brand-red text-sm">74.5 Gbps</div>
            </div>
            <div>
              <div class="text-brand-textMuted">Ngưỡng An Toàn</div>
              <div class="font-mono font-bold text-brand-green text-sm">100.0 Gbps</div>
            </div>
          </div>
        </div>

        <!-- Biểu đồ Donut (4 Cột): Compute & Storage Allocation -->
        <div class="lg:col-span-4 bg-brand-card rounded-xl border border-brand-border p-5 shadow-sm flex flex-col justify-between">
          <div>
            <div class="flex items-center justify-between mb-2">
              <h2 class="text-base font-heading font-bold text-brand-textPrimary flex items-center gap-2">
                <i data-lucide="pie-chart" class="w-4 h-4 text-brand-navy"></i>
                Phân Bổ Tài Nguyên Compute
              </h2>
              <span class="text-[11px] font-mono text-brand-textMuted">Tổng: 2,240 vCPUs</span>
            </div>
            <p class="text-xs text-brand-textMuted mb-4">
              Tỷ trọng tải giữa K8s Pods, VMs nghiệp vụ và CSDL lõi
            </p>

            <div class="relative h-[200px] flex items-center justify-center">
              <canvas id="chart-resource-donut"></canvas>
            </div>
          </div>

          <!-- Legend chi tiết -->
          <div class="space-y-2 mt-4 pt-3 border-t border-brand-borderLight text-xs">
            <div class="flex items-center justify-between">
              <span class="flex items-center gap-2 text-brand-textSecondary">
                <span class="w-2.5 h-2.5 rounded-full bg-[#0B192C]"></span> K8s Microservices
              </span>
              <span class="font-mono font-semibold text-brand-textPrimary">42% (940 vCPU)</span>
            </div>
            <div class="flex items-center justify-between">
              <span class="flex items-center gap-2 text-brand-textSecondary">
                <span class="w-2.5 h-2.5 rounded-full bg-[#EE0033]"></span> Dịch vụ Core/BCCS
              </span>
              <span class="font-mono font-semibold text-brand-textPrimary">30% (672 vCPU)</span>
            </div>
            <div class="flex items-center justify-between">
              <span class="flex items-center gap-2 text-brand-textSecondary">
                <span class="w-2.5 h-2.5 rounded-full bg-[#0284C7]"></span> Databases & Storage
              </span>
              <span class="font-mono font-semibold text-brand-textPrimary">18% (403 vCPU)</span>
            </div>
            <div class="flex items-center justify-between">
              <span class="flex items-center gap-2 text-brand-textSecondary">
                <span class="w-2.5 h-2.5 rounded-full bg-[#10B981]"></span> Redis Caches & Dự phòng
              </span>
              <span class="font-mono font-semibold text-brand-textPrimary">10% (225 vCPU)</span>
            </div>
          </div>
        </div>

      </section>

      <!-- PHẦN 4: BẢNG CẢNH BÁO (ALERT & LOG FEED 24/7) -->
      <section class="bg-brand-card rounded-xl border border-brand-border shadow-sm overflow-hidden">
        <div class="p-4 sm:p-5 border-b border-brand-border flex flex-wrap items-center justify-between gap-3 bg-white">
          <div>
            <h2 class="text-base font-heading font-bold text-brand-textPrimary flex items-center gap-2">
              <i data-lucide="bell-ring" class="w-4 h-4 text-brand-red"></i>
              Bảng Cảnh Báo & Sự Kiện Vận Hành Real-time (Live NOC Feed)
            </h2>
            <p class="text-xs text-brand-textMuted mt-0.5">
              Tự động phân loại mức độ rủi ro dựa trên đồ thị tác động AutoCAB và cảm biến đo lường
            </p>
          </div>

          <!-- Filter buttons -->
          <div class="flex items-center gap-1.5 text-xs">
            <button onclick="filterAlerts('ALL')" id="alert-btn-all" class="px-2.5 py-1 rounded-md font-semibold bg-brand-navy text-white">Tất cả (6)</button>
            <button onclick="filterAlerts('CRITICAL')" id="alert-btn-crit" class="px-2.5 py-1 rounded-md font-semibold bg-slate-100 text-brand-red hover:bg-red-50">🔴 Sự cố (1)</button>
            <button onclick="filterAlerts('WARNING')" id="alert-btn-warn" class="px-2.5 py-1 rounded-md font-semibold bg-slate-100 text-amber-700 hover:bg-amber-50">🟡 Cảnh báo (2)</button>
            <button onclick="filterAlerts('HEALTHY')" id="alert-btn-norm" class="px-2.5 py-1 rounded-md font-semibold bg-slate-100 text-emerald-700 hover:bg-emerald-50">🟢 Bình thường (3)</button>
          </div>
        </div>

        <!-- Danh sách bảng cảnh báo -->
        <div class="overflow-x-auto">
          <table class="w-full text-left text-xs">
            <thead class="bg-slate-50 text-slate-500 font-semibold uppercase tracking-wider border-b border-slate-200">
              <tr>
                <th class="py-3 px-4 w-28">Mức Độ</th>
                <th class="py-3 px-4 w-32">Thời Gian</th>
                <th class="py-3 px-4 w-44">Thành Phần (Entity)</th>
                <th class="py-3 px-4">Chi Tiết Sự Kiện / Cảnh Báo</th>
                <th class="py-3 px-4 w-48">Dịch Vụ Bị Ảnh Hưởng</th>
                <th class="py-3 px-4 w-36 text-right">Thao Tác</th>
              </tr>
            </thead>
            <tbody id="alert-feed-table-body" class="divide-y divide-slate-100 font-sans">
              <!-- Sẽ được nạp động bằng Javascript -->
            </tbody>
          </table>
        </div>
      </section>

    </div>

    <!-- ================================================================ -->
    <!-- TAB 2: QUẢN LÝ THÀNH PHẦN HẠ TẦNG DCIM (COMPONENT EXPLORER)      -->
    <!-- ================================================================ -->
    <div id="view-dcim" class="space-y-6 hidden">
      
      <!-- Top Explorer Bar: Search & Category Pills -->
      <div class="bg-brand-card rounded-xl border border-brand-border p-4 sm:p-5 shadow-sm space-y-4">
        
        <div class="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 class="text-lg font-heading font-bold text-brand-textPrimary flex items-center gap-2">
              <i data-lucide="database" class="w-5 h-5 text-brand-red"></i>
              Kho Thành Phần Hạ Tầng & Dịch Vụ DCIM
            </h2>
            <p class="text-xs text-brand-textMuted mt-0.5">
              Mô hình hóa toàn bộ Baremetal Hosts, VMs, Business Services, Databases và Change Requests
            </p>
          </div>

          <!-- Ô Tìm kiếm nhanh -->
          <div class="relative w-full sm:w-80">
            <i data-lucide="search" class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2"></i>
            <input 
              type="text" 
              id="dcim-search-input" 
              oninput="handleSearchComponent(this.value)"
              placeholder="Tìm theo Tên, ID, IP, Host, Team..." 
              class="w-full pl-9 pr-4 py-2 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-brand-red/30 focus:border-brand-red bg-white"
            >
          </div>
        </div>

        <!-- Category Pills Selector -->
        <div class="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-100 text-xs font-medium">
          <span class="text-slate-400 font-semibold mr-1">Phân loại:</span>
          
          <button onclick="selectCategory('ALL')" class="category-pill active px-3 py-1.5 rounded-lg bg-brand-navy text-white" data-cat="ALL">
            Tất cả (<span id="cat-count-all">384</span>)
          </button>
          <button onclick="selectCategory('SERVICES')" class="category-pill px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 hover:bg-slate-200" data-cat="SERVICES">
            ⚙️ Services (<span id="cat-count-services">18</span>)
          </button>
          <button onclick="selectCategory('HOSTS')" class="category-pill px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 hover:bg-slate-200" data-cat="HOSTS">
            🖥️ Baremetal Hosts (<span id="cat-count-hosts">35</span>)
          </button>
          <button onclick="selectCategory('VMS')" class="category-pill px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 hover:bg-slate-200" data-cat="VMS">
            📦 Virtual Machines (<span id="cat-count-vms">122</span>)
          </button>
          <button onclick="selectCategory('DATABASES')" class="category-pill px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 hover:bg-slate-200" data-cat="DATABASES">
            🗄️ Databases & Caches (<span id="cat-count-dbs">20</span>)
          </button>
          <button onclick="selectCategory('CRS')" class="category-pill px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 hover:bg-slate-200" data-cat="CRS">
            📋 Change Requests (<span id="cat-count-crs">20</span>)
          </button>
          <button onclick="selectCategory('SITES_RACKS')" class="category-pill px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 hover:bg-slate-200" data-cat="SITES_RACKS">
            🏢 Sites & Racks (<span id="cat-count-sites">7</span>)
          </button>
        </div>

        <!-- Bộ lọc phụ: Đội ngũ & Trạng thái -->
        <div class="flex flex-wrap items-center justify-between text-xs text-slate-600 gap-3 pt-2">
          <div class="flex items-center gap-2">
            <span>Đơn vị sở hữu:</span>
            <select id="dcim-team-filter" onchange="applyFilters()" class="text-xs bg-slate-50 border border-slate-300 rounded px-2 py-1 focus:ring-1 focus:ring-brand-red">
              <option value="ALL">Tất cả đơn vị (Viettel, Unitel, Infra...)</option>
              <option value="viettel">Viettel</option>
              <option value="unitel">Unitel</option>
              <option value="infra-ops">Infra Ops</option>
              <option value="seedimpact-tenant-01">SeedImpact Tenant 01</option>
            </select>
          </div>

          <div class="flex items-center gap-2">
            <span class="text-slate-400">Đang hiển thị:</span>
            <span id="showing-count-label" class="font-mono font-bold text-brand-textPrimary">0</span>
            <span class="text-slate-400">thành phần</span>
          </div>
        </div>

      </div>

      <!-- Component Cards / Table Grid -->
      <div id="dcim-component-grid" class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        <!-- Rendered via JS -->
      </div>

      <!-- Phân trang đơn giản nếu nhiều mục -->
      <div id="dcim-pagination" class="flex items-center justify-center gap-2 py-4">
        <!-- Buttons injected by JS -->
      </div>

    </div>

  </main>

  <!-- ==================== SLIDE-OVER DRAWER CHI TIẾT COMPONENT ==================== -->
  <div id="component-detail-drawer-backdrop" onclick="closeComponentDrawer()" class="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-40 hidden transition-opacity"></div>

  <aside id="component-detail-drawer" class="fixed top-0 right-0 bottom-0 w-full max-w-2xl bg-white shadow-2xl z-50 transform translate-x-full transition-transform duration-200 flex flex-col">
    
    <!-- Drawer Header -->
    <div class="p-5 bg-brand-navy text-white flex items-center justify-between border-b-2 border-brand-red">
      <div class="flex items-center gap-3">
        <div id="drawer-type-icon" class="w-10 h-10 rounded-lg bg-white/10 flex items-center justify-center text-white">
          <i data-lucide="box" class="w-6 h-6"></i>
        </div>
        <div>
          <span id="drawer-type-badge" class="px-2 py-0.5 rounded text-[10px] font-mono uppercase bg-white/20 text-white font-semibold">
            COMPONENT
          </span>
          <h3 id="drawer-component-name" class="text-lg font-heading font-bold text-white leading-tight mt-0.5">
            Tên thành phần
          </h3>
          <p id="drawer-canonical-id" class="text-xs text-slate-300 font-mono">
            id:canonical
          </p>
        </div>
      </div>
      <button onclick="closeComponentDrawer()" class="p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-white/10">
        <i data-lucide="x" class="w-5 h-5"></i>
      </button>
    </div>

    <!-- Drawer Body -->
    <div class="flex-1 overflow-y-auto p-6 space-y-6 text-xs font-sans">
      
      <!-- Box Trạng thái & Độ quan trọng -->
      <div class="grid grid-cols-2 sm:grid-cols-3 gap-3 bg-slate-50 p-3.5 rounded-xl border border-slate-200">
        <div>
          <span class="text-slate-400 block mb-0.5">Trạng thái vận hành</span>
          <span id="drawer-status-badge" class="inline-flex items-center gap-1 font-semibold px-2 py-0.5 rounded badge-healthy text-[11px]">
            ONLINE
          </span>
        </div>
        <div>
          <span class="text-slate-400 block mb-0.5">Cấp bậc / Criticality</span>
          <span id="drawer-criticality" class="font-bold text-brand-textPrimary font-mono">
            P1 / TIER_0
          </span>
        </div>
        <div>
          <span class="text-slate-400 block mb-0.5">Đơn vị chủ quản</span>
          <span id="drawer-team" class="font-semibold text-brand-textSecondary">
            Viettel
          </span>
        </div>
      </div>

      <!-- Tab Thông tin Thuộc tính -->
      <div>
        <h4 class="font-heading font-bold text-slate-800 text-sm mb-3 flex items-center gap-1.5 border-b pb-1.5">
          <i data-lucide="cpu" class="w-4 h-4 text-brand-red"></i>
          Thông Số Kỹ Thuật & Cấu Hình
        </h4>
        <dl id="drawer-specs-list" class="grid grid-cols-2 gap-x-4 gap-y-2.5 text-xs">
          <!-- Dynamic specs -->
        </dl>
      </div>

      <!-- Quan hệ phụ thuộc & Liên kết Topology (RẤT QUAN TRỌNG) -->
      <div>
        <h4 class="font-heading font-bold text-slate-800 text-sm mb-3 flex items-center gap-1.5 border-b pb-1.5">
          <i data-lucide="git-fork" class="w-4 h-4 text-sky-600"></i>
          Đồ Thị Liên Kết & Phụ Thuộc (Topology Graph Relations)
        </h4>
        
        <div id="drawer-dependencies-container" class="space-y-2.5">
          <!-- Injected via JS -->
        </div>
      </div>

      <!-- Lịch sử thay đổi / Change Requests liên quan -->
      <div>
        <h4 class="font-heading font-bold text-slate-800 text-sm mb-3 flex items-center gap-1.5 border-b pb-1.5">
          <i data-lucide="file-clock" class="w-4 h-4 text-amber-600"></i>
          Change Requests (CR) & Bảo Trì Tác Động
        </h4>
        <div id="drawer-crs-container" class="space-y-2">
          <!-- Injected via JS -->
        </div>
      </div>

    </div>

    <!-- Drawer Footer Actions -->
    <div class="p-4 bg-slate-50 border-t border-slate-200 flex items-center justify-between gap-3">
      <button onclick="copyDrawerId()" class="px-3 py-2 rounded-lg border border-slate-300 text-slate-700 hover:bg-slate-100 flex items-center gap-1.5 font-medium text-xs">
        <i data-lucide="copy" class="w-3.5 h-3.5"></i>
        <span>Sao chép ID</span>
      </button>

      <div class="flex items-center gap-2">
        <a id="drawer-open-autocab-link" href="/" class="px-4 py-2 rounded-lg bg-brand-red hover:bg-brand-redHover text-white font-semibold flex items-center gap-1.5 text-xs shadow-sm">
          <i data-lucide="shield-alert" class="w-3.5 h-3.5"></i>
          <span>Phân Tích Rủi Ro Tác Động (AutoCAB)</span>
        </a>
      </div>
    </div>

  </aside>

  <!-- ==================== FOOTER BRANDED ==================== -->
  <footer class="bg-white border-t border-brand-border py-4 text-xs text-brand-textMuted select-none mt-auto">
    <div class="max-w-[1720px] mx-auto px-4 sm:px-6 flex flex-wrap items-center justify-between gap-2">
      <div class="flex items-center gap-2">
        <span class="w-2 h-2 rounded-full bg-brand-red"></span>
        <span class="font-heading font-bold text-brand-textPrimary">VIETTEL NETWORKS</span> · Cloud Operations & Infrastructure Center
      </div>
      <div class="flex items-center gap-4 text-[11px]">
        <span>Phiên bản DCIM: <strong class="font-mono text-slate-700">v2026.09-LTS</strong></span>
        <span>·</span>
        <span>Chuẩn Pydantic Contract AutoCAB</span>
        <span>·</span>
        <span>Trạng thái: <strong class="text-brand-green">SẴN SÀNG</strong></span>
      </div>
    </div>
  </footer>

  <!-- ==================== EMBEDDED CONSOLIDATED DATA ==================== -->
  <script>
    window.INITIAL_DCIM_DATA = {json_data_str};
  </script>

  <!-- ==================== DASHBOARD APPLICATION LOGIC ==================== -->
  <script>
    // 1. Biến toàn cục & Khởi tạo dữ liệu
    let dcimData = window.INITIAL_DCIM_DATA || {{}};
    let currentCategory = 'ALL';
    let currentTeam = 'ALL';
    let searchQuery = '';
    let currentPage = 1;
    const PAGE_SIZE = 18;

    // Danh sách Cảnh báo Mẫu chuyên sâu cho Kỹ sư Trực ca (Scannable NOC Feed)
    const alertFeedItems = [
      {{
        id: 'ALT-2026-0909-01',
        severity: 'CRITICAL',
        timestamp: '11:38:12 (3 phút trước)',
        entityId: 'host:seedimpact-device-0000',
        entityType: 'Host Baremetal',
        description: 'Phát hiện xung đột bảo trì giữa CR-2026-NETBOX-001 và CR-2026-NETBOX-002: Đều xếp lịch REBOOT lúc 01:00 đêm gây vỡ Quorum cụm Payment!',
        affectedService: 'service:nat_it_bill_004 (Payment)',
        action: 'Chặn phê duyệt tự động · Chuyển hội đồng CAB xử lý'
      }},
      {{
        id: 'ALT-2026-0909-02',
        severity: 'WARNING',
        timestamp: '11:25:40 (16 phút trước)',
        entityId: 'lb-listener:gvm9104itbccslb01',
        entityType: 'Load Balancer',
        description: 'Lưu lượng kết nối đột biến qua Gateway BCCS (+34% trong 10 phút). Đang tiệm cận ngưỡng 75k concurrent sessions.',
        affectedService: 'service:vcr_it_ipcc_069 (BCCS/Web)',
        action: 'Theo dõi auto-scale pool backend instances'
      }},
      {{
        id: 'ALT-2026-0909-03',
        severity: 'WARNING',
        timestamp: '10:45:00 (56 phút trước)',
        entityId: 'host:dell-server1',
        entityType: 'Host Baremetal',
        description: 'Mức chiếm dụng RAM máy chủ đạt 82.4% (ngưỡng cảnh báo 80%). Có 12 VMs đang hoạt động.',
        affectedService: 'Nhiều dịch vụ nội bộ',
        action: 'Chuẩn bị di trú (vMotion) 2 VMs sang Cloud Pool Host'
      }},
      {{
        id: 'ALT-2026-0909-04',
        severity: 'HEALTHY',
        timestamp: '10:30:15 (1 giờ trước)',
        entityId: 'database:db-oracle-app-1',
        entityType: 'Oracle Database',
        description: 'Đồng bộ dữ liệu Data Guard hoàn tất giữa Site Hà Nội và Site Đà Nẵng. Độ trễ replication: 1.2ms (Chuẩn < 5ms).',
        affectedService: 'service:vcr_it_ipcc_069',
        action: 'Hoạt động tối ưu'
      }},
      {{
        id: 'ALT-2026-0909-05',
        severity: 'HEALTHY',
        timestamp: '09:15:00 (2 giờ trước)',
        entityId: 'cache:seedimpact-database-0003',
        entityType: 'Redis Sentinel',
        description: 'Cụm Redis Cache hoàn thành kiểm tra định kỳ Sentinel Heartbeat. Hit-ratio đạt 98.4%.',
        affectedService: 'service:seedimpact-svc-0002',
        action: 'Không cần can thiệp'
      }},
      {{
        id: 'ALT-2026-0909-06',
        severity: 'HEALTHY',
        timestamp: '08:00:00 (3 giờ trước)',
        entityId: 'netbox-ingest-run',
        entityType: 'CMDB Ingestion',
        description: 'Tự động đồng bộ topology 384 thực thể hạ tầng từ NetBox CMDB thành công. 0 schema violations.',
        affectedService: 'Toàn bộ hệ thống DCIM',
        action: 'Đã lưu snapshot đồ thị'
      }}
    ];

    // 2. Hàm chuyển tab (Dashboard Giám sát <-> DCIM Component Explorer)
    function switchMainTab(tab) {{
      const btnMon = document.getElementById('nav-tab-monitoring');
      const btnDcim = document.getElementById('nav-tab-dcim');
      const viewMon = document.getElementById('view-monitoring');
      const viewDcim = document.getElementById('view-dcim');

      if (tab === 'monitoring') {{
        btnMon.className = 'px-3.5 py-1.5 rounded-md flex items-center gap-2 transition-all tab-active';
        btnDcim.className = 'px-3.5 py-1.5 rounded-md flex items-center gap-2 transition-all tab-inactive';
        viewMon.classList.remove('hidden');
        viewDcim.classList.add('hidden');
      }} else {{
        btnDcim.className = 'px-3.5 py-1.5 rounded-md flex items-center gap-2 transition-all tab-active';
        btnMon.className = 'px-3.5 py-1.5 rounded-md flex items-center gap-2 transition-all tab-inactive';
        viewDcim.classList.remove('hidden');
        viewMon.classList.add('hidden');
        renderComponentGrid();
      }}
      lucide.createIcons();
    }}

    // 3. Khởi tạo Đồng hồ Thời gian Thực (Real-time Clock)
    function startRealTimeClock() {{
      function update() {{
        const now = new Date();
        const timeStr = now.toLocaleTimeString('vi-VN', {{ hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' }});
        
        const days = ['Chủ Nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy'];
        const dayName = days[now.getDay()];
        const dateStr = `${{dayName}}, ${{now.getDate().toString().padStart(2, '0')}}/${{(now.getMonth() + 1).toString().padStart(2, '0')}}/${{now.getFullYear()}} (ICT)`;

        document.getElementById('live-clock-time').textContent = timeStr;
        document.getElementById('live-clock-date').textContent = dateStr;
      }}
      update();
      setInterval(update, 1000);
    }}

    // 4. Khởi tạo Biểu đồ Network Throughput (Time-series Chart)
    function initNetworkChart() {{
      const ctx = document.getElementById('chart-network-throughput').getContext('2d');
      const hours = ['00:00', '02:00', '04:00', '06:00', '08:00', '10:00', '12:00', '14:00', '16:00', '18:00', '20:00', '22:00'];
      
      // Số liệu thông lượng mạng thực tế dạng time-series
      const inboundData = [18.2, 14.5, 12.1, 19.8, 38.4, 55.2, 62.8, 58.1, 54.6, 61.2, 59.8, 42.5];
      const outboundData = [24.5, 19.1, 15.6, 26.3, 49.2, 68.4, 74.5, 71.2, 66.8, 73.4, 70.1, 52.8];

      new Chart(ctx, {{
        type: 'line',
        data: {{
          labels: hours,
          datasets: [
            {{
              label: 'Lưu lượng Outbound (Gbps)',
              data: outboundData,
              borderColor: '#EE0033',
              backgroundColor: 'rgba(238, 0, 51, 0.08)',
              borderWidth: 2.5,
              tension: 0.35,
              fill: true,
              pointRadius: 3,
              pointHoverRadius: 6,
              pointBackgroundColor: '#EE0033'
            }},
            {{
              label: 'Lưu lượng Inbound (Gbps)',
              data: inboundData,
              borderColor: '#0284C7',
              backgroundColor: 'rgba(2, 132, 199, 0.05)',
              borderWidth: 2,
              borderDash: [4, 4],
              tension: 0.35,
              fill: false,
              pointRadius: 2.5,
              pointHoverRadius: 5,
              pointBackgroundColor: '#0284C7'
            }}
          ]
        }},
        options: {{
          responsive: true,
          maintainAspectRatio: false,
          plugins: {{
            legend: {{
              position: 'top',
              align: 'end',
              labels: {{
                boxWidth: 12,
                boxHeight: 12,
                font: {{ size: 11, family: 'Inter' }},
                color: '#475569'
              }}
            }},
            tooltip: {{
              backgroundColor: '#0B192C',
              titleFont: {{ size: 12, family: 'Montserrat', weight: 'bold' }},
              bodyFont: {{ size: 11, family: 'JetBrains Mono' }},
              padding: 10,
              cornerRadius: 6,
              displayColors: true
            }}
          }},
          scales: {{
            y: {{
              beginAtZero: true,
              max: 100,
              ticks: {{
                callback: (v) => v + ' Gbps',
                font: {{ size: 10, family: 'JetBrains Mono' }},
                color: '#64748B'
              }},
              grid: {{
                color: '#F1F5F9'
              }}
            }},
            x: {{
              ticks: {{
                font: {{ size: 10, family: 'JetBrains Mono' }},
                color: '#64748B'
              }},
              grid: {{
                display: false
              }}
            }}
          }}
        }}
      }});
    }}

    // 5. Khởi tạo Biểu đồ Donut Compute & Storage
    function initResourceDonut() {{
      const ctx = document.getElementById('chart-resource-donut').getContext('2d');
      new Chart(ctx, {{
        type: 'doughnut',
        data: {{
          labels: ['K8s Microservices', 'Core Telco / BCCS', 'Databases & Storage', 'Redis & Dự phòng'],
          datasets: [{{
            data: [42, 30, 18, 10],
            backgroundColor: ['#0B192C', '#EE0033', '#0284C7', '#10B981'],
            borderWidth: 2,
            borderColor: '#FFFFFF',
            hoverOffset: 4
          }}]
        }},
        options: {{
          responsive: true,
          maintainAspectRatio: false,
          cutout: '72%',
          plugins: {{
            legend: {{
              display: false
            }},
            tooltip: {{
              backgroundColor: '#0B192C',
              titleFont: {{ size: 11, family: 'Montserrat' }},
              bodyFont: {{ size: 11, family: 'JetBrains Mono' }},
              callbacks: {{
                label: (ctx) => ` ${{ctx.label}}: ${{ctx.raw}}% tải`
              }}
            }}
          }}
        }}
      }});
    }}

    // 6. Hiển thị Bảng Cảnh báo (Alert Feed Table)
    function renderAlertTable(filter = 'ALL') {{
      const tbody = document.getElementById('alert-feed-table-body');
      tbody.innerHTML = '';

      const items = alertFeedItems.filter(item => filter === 'ALL' || item.severity === filter);

      if (items.length === 0) {{
        tbody.innerHTML = `<tr><td colspan="6" class="py-8 text-center text-slate-400 font-medium">Không có cảnh báo nào trong mục này.</td></tr>`;
        return;
      }}

      items.forEach(item => {{
        let badgeClass = 'badge-healthy';
        let badgeText = 'BÌNH THƯỜNG';
        let dotColor = 'bg-brand-green';

        if (item.severity === 'CRITICAL') {{
          badgeClass = 'badge-critical';
          badgeText = 'SỰ CỐ KHẨN CẤP';
          dotColor = 'bg-brand-red';
        }} else if (item.severity === 'WARNING') {{
          badgeClass = 'badge-warning';
          badgeText = 'CẢNH BÁO';
          dotColor = 'bg-brand-yellow';
        }}

        const row = document.createElement('tr');
        row.className = 'hover:bg-slate-50/80 transition-colors cursor-pointer border-b border-slate-100';
        row.onclick = () => openComponentDetail(item.entityId);

        row.innerHTML = `
          <td class="py-3.5 px-4 font-semibold">
            <span class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] ${{badgeClass}}">
              <span class="w-1.5 h-1.5 rounded-full ${{dotColor}}"></span>
              ${{badgeText}}
            </span>
          </td>
          <td class="py-3.5 px-4 font-mono text-slate-500">${{item.timestamp}}</td>
          <td class="py-3.5 px-4">
            <div class="font-mono font-semibold text-brand-textPrimary hover:text-brand-red">${{item.entityId}}</div>
            <div class="text-[10px] text-slate-400">${{item.entityType}}</div>
          </td>
          <td class="py-3.5 px-4 text-brand-textSecondary leading-relaxed">
            ${{item.description}}
          </td>
          <td class="py-3.5 px-4 font-mono font-medium text-slate-700">
            ${{item.affectedService}}
          </td>
          <td class="py-3.5 px-4 text-right">
            <button class="px-2.5 py-1 rounded bg-slate-100 hover:bg-brand-red hover:text-white text-slate-700 text-[11px] font-medium transition-colors">
              Xem Chi Tiết →
            </button>
          </td>
        `;
        tbody.appendChild(row);
      }});
    }}

    function filterAlerts(severity) {{
      const btnAll = document.getElementById('alert-btn-all');
      const btnCrit = document.getElementById('alert-btn-crit');
      const btnWarn = document.getElementById('alert-btn-warn');
      const btnNorm = document.getElementById('alert-btn-norm');

      [btnAll, btnCrit, btnWarn, btnNorm].forEach(b => {{
        b.className = 'px-2.5 py-1 rounded-md font-semibold bg-slate-100 text-slate-600 hover:bg-slate-200';
      }});

      if (severity === 'ALL') btnAll.className = 'px-2.5 py-1 rounded-md font-semibold bg-brand-navy text-white';
      if (severity === 'CRITICAL') btnCrit.className = 'px-2.5 py-1 rounded-md font-semibold bg-brand-red text-white';
      if (severity === 'WARNING') btnWarn.className = 'px-2.5 py-1 rounded-md font-semibold bg-brand-yellow text-slate-900';
      if (severity === 'HEALTHY') btnNorm.className = 'px-2.5 py-1 rounded-md font-semibold bg-brand-green text-white';

      renderAlertTable(severity);
    }}

    // ================================================================
    // 7. TAB 2: QUẢN LÝ THÀNH PHẦN DCIM (EXPLORER & DETAILS)
    // ================================================================

    function getAllComponentsList() {{
      let list = [];

      // 1. Services
      (dcimData.services || []).forEach(s => {{
        list.push({{
          canonicalId: s.id,
          name: s.name,
          category: 'SERVICES',
          typeLabel: 'Business Service',
          icon: 'settings-2',
          team: s.team_id || 'team:viettel',
          status: s.operational_status || 'ONLINE',
          criticality: s.criticality || 'P1',
          tier: s.service_tier || 'TIER_0',
          sla: s.slo_availability_percent ? `${{s.slo_availability_percent}}%` : '99.95%',
          rto: s.rto_minutes ? `${{s.rto_minutes}}m` : '15m',
          rpo: s.rpo_minutes ? `${{s.rpo_minutes}}m` : '5m',
          raw: s
        }});
      }});

      // 2. Hosts
      (dcimData.hosts || []).forEach(h => {{
        list.push({{
          canonicalId: h.id,
          name: h.name,
          category: 'HOSTS',
          typeLabel: 'Baremetal Compute Host',
          icon: 'server',
          team: 'infra-ops',
          status: h.operational_status || 'ENABLED',
          criticality: 'CORE_INFRA',
          tier: h.provider || 'baremetal',
          rack: h.rack_id,
          cores: `${{h.cpu_cores || 64}} Cores`,
          ram: `${{Math.round((h.memory_mb || 262144) / 1024)}} GB`,
          region: h.region || 'hni',
          raw: h
        }});
      }});

      // 3. VMs
      (dcimData.vms || []).forEach(vm => {{
        list.push({{
          canonicalId: vm.id,
          name: vm.name,
          category: 'VMS',
          typeLabel: 'Virtual Machine',
          icon: 'box',
          team: (vm.tenant_id || '').replace('tenant:', '') || 'viettel',
          status: vm.operational_status || 'ACTIVE',
          criticality: 'WORKLOAD',
          tier: vm.flavor || 'c4.large',
          vcpus: `${{vm.vcpus || 8}} vCPUs`,
          ram: `${{Math.round((vm.memory_mb || 16384) / 1024)}} GB`,
          host: vm.host_id,
          raw: vm
        }});
      }});

      // 4. Databases & Caches
      (dcimData.databases || []).forEach(db => {{
        list.push({{
          canonicalId: db.id,
          name: db.name,
          category: 'DATABASES',
          typeLabel: `Database (${{db.engine || 'SQL'}})`,
          icon: 'database',
          team: 'infra-ops',
          status: db.operational_status || 'ONLINE',
          criticality: 'TIER_0',
          tier: db.engine || 'oracle',
          engine: `${{db.engine}} v${{db.engine_version || '11.2'}}`,
          raw: db
        }});
      }});

      (dcimData.caches || []).forEach(cache => {{
        list.push({{
          canonicalId: cache.id,
          name: cache.name,
          category: 'DATABASES',
          typeLabel: 'Redis In-Memory Cache',
          icon: 'zap',
          team: 'infra-ops',
          status: cache.operational_status || 'ONLINE',
          criticality: 'TIER_1',
          tier: 'redis',
          engine: 'Redis Sentinel 7.4',
          raw: cache
        }});
      }});

      // 5. Change Requests
      (dcimData.crs || []).forEach(cr => {{
        const cid = cr.id || cr.change_id;
        list.push({{
          canonicalId: cid,
          name: cr.reason ? cr.reason.substring(0, 48) + '...' : `CR bảo trì ${{cid}}`,
          category: 'CRS',
          typeLabel: `Change Request (${{cr.action || 'MAINTENANCE'}})`,
          icon: 'clipboard-list',
          team: cr.owner_team || 'Cloud-Platform',
          status: cr.status || 'SCHEDULED',
          criticality: cr.risk_level || 'HIGH',
          tier: cr.priority || 'MEDIUM',
          target: cr.target_id || cr.target_device,
          raw: cr
        }});
      }});

      // 6. Sites & Racks
      (dcimData.sites || []).forEach(site => {{
        list.push({{
          canonicalId: site.id,
          name: `${{site.name}} (${{site.city || 'Việt Nam'}})`,
          category: 'SITES_RACKS',
          typeLabel: 'Datacenter Site',
          icon: 'building-2',
          team: 'infra-ops',
          status: site.operational_status || 'ONLINE',
          criticality: 'TIER_3_FACILITY',
          tier: 'Datacenter',
          raw: site
        }});
      }});

      (dcimData.racks || []).forEach(rack => {{
        list.push({{
          canonicalId: rack.id,
          name: `Tủ Rack ${{rack.name}}`,
          category: 'SITES_RACKS',
          typeLabel: 'Server Rack 42U',
          icon: 'columns',
          team: 'infra-ops',
          status: rack.operational_status || 'ONLINE',
          criticality: 'POWER_DOMAIN',
          tier: rack.power_domain || 'PD-01',
          raw: rack
        }});
      }});

      return list;
    }}

    function renderComponentGrid() {{
      const grid = document.getElementById('dcim-component-grid');
      grid.innerHTML = '';

      let items = getAllComponentsList();

      // Filter theo Category
      if (currentCategory !== 'ALL') {{
        items = items.filter(it => it.category === currentCategory);
      }}

      // Filter theo Team
      if (currentTeam !== 'ALL') {{
        items = items.filter(it => it.team.toLowerCase().includes(currentTeam.toLowerCase()));
      }}

      // Filter theo Search
      if (searchQuery.trim() !== '') {{
        const q = searchQuery.toLowerCase();
        items = items.filter(it => 
          it.canonicalId.toLowerCase().includes(q) ||
          it.name.toLowerCase().includes(q) ||
          (it.typeLabel || '').toLowerCase().includes(q) ||
          (it.team || '').toLowerCase().includes(q)
        );
      }}

      document.getElementById('showing-count-label').textContent = items.length;

      // Phân trang
      const totalPages = Math.ceil(items.length / PAGE_SIZE) || 1;
      if (currentPage > totalPages) currentPage = 1;

      const startIndex = (currentPage - 1) * PAGE_SIZE;
      const pagedItems = items.slice(startIndex, startIndex + PAGE_SIZE);

      if (pagedItems.length === 0) {{
        grid.innerHTML = `
          <div class="col-span-full py-12 text-center text-slate-400 font-medium">
            <i data-lucide="search-x" class="w-10 h-10 mx-auto text-slate-300 mb-2"></i>
            Không tìm thấy thành phần nào phù hợp với bộ lọc hiện tại.
          </div>
        `;
        lucide.createIcons();
        return;
      }}

      pagedItems.forEach(item => {{
        const card = document.createElement('div');
        card.className = 'bg-brand-card rounded-xl border border-brand-border p-4 shadow-sm hover:shadow-md hover:border-brand-red/40 transition-all cursor-pointer flex flex-col justify-between group';
        card.onclick = () => openComponentDetail(item.canonicalId);

        // Status badge
        let statusBadge = `<span class="badge-healthy px-2 py-0.5 rounded text-[10px] font-semibold">${{item.status}}</span>`;
        if (item.status === 'SCHEDULED') {{
          statusBadge = `<span class="badge-warning px-2 py-0.5 rounded text-[10px] font-semibold">SCHEDULED</span>`;
        }} else if (item.status === 'CRITICAL' || item.criticality === 'HIGH') {{
          statusBadge = `<span class="badge-critical px-2 py-0.5 rounded text-[10px] font-semibold">${{item.status}}</span>`;
        }}

        // Specific sub-details based on category
        let specsHtml = '';
        if (item.category === 'SERVICES') {{
          specsHtml = `
            <div class="grid grid-cols-3 gap-1 text-[11px] bg-slate-50 p-2 rounded-lg text-slate-600 mt-2 font-mono">
              <div>SLA: <strong class="text-brand-textPrimary">${{item.sla}}</strong></div>
              <div>RTO: <strong class="text-brand-textPrimary">${{item.rto}}</strong></div>
              <div>RPO: <strong class="text-brand-textPrimary">${{item.rpo}}</strong></div>
            </div>
          `;
        }} else if (item.category === 'HOSTS') {{
          specsHtml = `
            <div class="grid grid-cols-2 gap-1 text-[11px] bg-slate-50 p-2 rounded-lg text-slate-600 mt-2 font-mono">
              <div>CPU: <strong class="text-brand-textPrimary">${{item.cores}}</strong></div>
              <div>RAM: <strong class="text-brand-textPrimary">${{item.ram}}</strong></div>
            </div>
          `;
        }} else if (item.category === 'VMS') {{
          specsHtml = `
            <div class="grid grid-cols-2 gap-1 text-[11px] bg-slate-50 p-2 rounded-lg text-slate-600 mt-2 font-mono">
              <div>${{item.vcpus}}</div>
              <div>${{item.ram}}</div>
            </div>
          `;
        }} else if (item.category === 'DATABASES') {{
          specsHtml = `
            <div class="text-[11px] bg-slate-50 p-2 rounded-lg text-slate-700 mt-2 font-mono">
              Engine: <strong class="text-brand-navy">${{item.engine}}</strong>
            </div>
          `;
        }} else if (item.category === 'CRS') {{
          specsHtml = `
            <div class="text-[11px] bg-red-50 p-2 rounded-lg text-brand-red mt-2 font-mono truncate">
              Mục tiêu: <strong>${{item.target}}</strong>
            </div>
          `;
        }}

        card.innerHTML = `
          <div>
            <div class="flex items-start justify-between gap-2 mb-2">
              <div class="flex items-center gap-2.5">
                <div class="w-8 h-8 rounded-lg bg-slate-100 group-hover:bg-red-50 text-slate-700 group-hover:text-brand-red flex items-center justify-center transition-colors">
                  <i data-lucide="${{item.icon}}" class="w-4 h-4"></i>
                </div>
                <div>
                  <span class="text-[10px] font-mono uppercase text-slate-400 font-semibold block">${{item.typeLabel}}</span>
                  <h4 class="font-heading font-bold text-sm text-brand-textPrimary group-hover:text-brand-red transition-colors line-clamp-1">
                    ${{item.name}}
                  </h4>
                </div>
              </div>
              <div>${{statusBadge}}</div>
            </div>

            <p class="font-mono text-xs text-slate-500 mb-2 truncate">
              ${{item.canonicalId}}
            </p>

            ${{specsHtml}}
          </div>

          <div class="mt-4 pt-2.5 border-t border-slate-100 flex items-center justify-between text-xs text-slate-400">
            <span>Đơn vị: <strong class="text-slate-600">${{item.team}}</strong></span>
            <span class="text-brand-red font-medium flex items-center gap-1 group-hover:translate-x-0.5 transition-transform">
              Chi tiết →
            </span>
          </div>
        `;

        grid.appendChild(card);
      }});

      renderPagination(totalPages);
      lucide.createIcons();
    }}

    function renderPagination(totalPages) {{
      const pag = document.getElementById('dcim-pagination');
      pag.innerHTML = '';
      if (totalPages <= 1) return;

      const prevBtn = document.createElement('button');
      prevBtn.className = `px-3 py-1.5 rounded border text-xs font-semibold ${{currentPage === 1 ? 'border-slate-200 text-slate-300 pointer-events-none' : 'border-slate-300 text-slate-700 hover:bg-slate-100'}}`;
      prevBtn.innerHTML = '← Trước';
      prevBtn.onclick = () => {{ if (currentPage > 1) {{ currentPage--; renderComponentGrid(); }} }};
      pag.appendChild(prevBtn);

      const pageLabel = document.createElement('span');
      pageLabel.className = 'text-xs text-slate-500 font-mono px-3';
      pageLabel.textContent = `Trang ${{currentPage}} / ${{totalPages}}`;
      pag.appendChild(pageLabel);

      const nextBtn = document.createElement('button');
      nextBtn.className = `px-3 py-1.5 rounded border text-xs font-semibold ${{currentPage === totalPages ? 'border-slate-200 text-slate-300 pointer-events-none' : 'border-slate-300 text-slate-700 hover:bg-slate-100'}}`;
      nextBtn.innerHTML = 'Sau →';
      nextBtn.onclick = () => {{ if (currentPage < totalPages) {{ currentPage++; renderComponentGrid(); }} }};
      pag.appendChild(nextBtn);
    }}

    function selectCategory(cat) {{
      currentCategory = cat;
      currentPage = 1;
      document.querySelectorAll('.category-pill').forEach(btn => {{
        if (btn.getAttribute('data-cat') === cat) {{
          btn.className = 'category-pill active px-3 py-1.5 rounded-lg bg-brand-navy text-white';
        }} else {{
          btn.className = 'category-pill px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 hover:bg-slate-200';
        }}
      }});
      renderComponentGrid();
    }}

    function applyFilters() {{
      currentTeam = document.getElementById('dcim-team-filter').value;
      currentPage = 1;
      renderComponentGrid();
    }}

    function handleSearchComponent(val) {{
      searchQuery = val;
      currentPage = 1;
      renderComponentGrid();
    }}

    // ================================================================
    // 8. DRAWER CHI TIẾT COMPONENT KHI CLICK
    // ================================================================
    let activeDrawerCanonicalId = '';

    function openComponentDetail(canonicalId) {{
      activeDrawerCanonicalId = canonicalId;
      const all = getAllComponentsList();
      const comp = all.find(c => c.canonicalId === canonicalId);

      if (!comp) {{
        console.warn('Component not found:', canonicalId);
        return;
      }}

      document.getElementById('drawer-component-name').textContent = comp.name;
      document.getElementById('drawer-canonical-id').textContent = comp.canonicalId;
      document.getElementById('drawer-type-badge').textContent = comp.typeLabel;
      document.getElementById('drawer-team').textContent = comp.team;
      document.getElementById('drawer-criticality').textContent = comp.criticality || 'P1';

      // Status
      const stEl = document.getElementById('drawer-status-badge');
      stEl.textContent = comp.status;
      if (comp.status === 'SCHEDULED') stEl.className = 'badge-warning inline-flex items-center gap-1 font-semibold px-2 py-0.5 rounded text-[11px]';
      else if (comp.status === 'CRITICAL') stEl.className = 'badge-critical inline-flex items-center gap-1 font-semibold px-2 py-0.5 rounded text-[11px]';
      else stEl.className = 'badge-healthy inline-flex items-center gap-1 font-semibold px-2 py-0.5 rounded text-[11px]';

      // Specs DL
      const specsDl = document.getElementById('drawer-specs-list');
      specsDl.innerHTML = '';
      
      const raw = comp.raw || {{}};
      const specPairs = [];

      specPairs.push(['Source CMDB', raw.source || 'NetBox']);
      specPairs.push(['Môi trường', raw.environment || 'Production']);
      specPairs.push(['Vùng hạ tầng (Region)', raw.region || 'Hà Nội (hni)']);
      specPairs.push(['Failure Domain', raw.failure_domain || 'fd-01']);

      if (comp.category === 'SERVICES') {{
        specPairs.push(['SLA Khả dụng', `${{raw.slo_availability_percent || 99.95}}%`]);
        specPairs.push(['RTO / RPO', `${{raw.rto_minutes || 15}} phút / ${{raw.rpo_minutes || 5}} phút`]);
        specPairs.push(['Cấp độ dịch vụ', raw.service_tier || 'TIER_0']);
        specPairs.push(['Replicas mong muốn', `${{raw.desired_replicas || 3}} (Tối thiểu: ${{raw.minimum_available_replicas || 2}})`]);
        specPairs.push(['Phân loại dữ liệu', raw.data_classification || 'CONFIDENTIAL']);
      }} else if (comp.category === 'HOSTS') {{
        specPairs.push(['CPU Cores', `${{raw.cpu_cores || 64}} Cores x86_64`]);
        specPairs.push(['Bộ nhớ RAM', `${{Math.round((raw.memory_mb || 262144) / 1024)}} GB`]);
        specPairs.push(['Vị trí Tủ Rack', raw.rack_id || 'rack:a1r1']);
        specPairs.push(['Chế độ bảo trì', raw.maintenance_state || 'NONE']);
      }} else if (comp.category === 'VMS') {{
        specPairs.push(['Flavor', raw.flavor || 'c4.large']);
        specPairs.push(['vCPUs / Memory', `${{raw.vcpus || 8}} vCPU / ${{Math.round((raw.memory_mb || 16384) / 1024)}} GB`]);
        specPairs.push(['Host vật lý chứa', raw.host_id || 'host:cloud-compute-pool']);
        specPairs.push(['Hệ điều hành', raw.image_id || 'ubuntu-22.04-lts']);
      }} else if (comp.category === 'DATABASES') {{
        specPairs.push(['Database Engine', raw.engine || 'Oracle Database']);
        specPairs.push(['Engine Version', raw.engine_version || '11.2g']);
        specPairs.push(['Cổng mạng (Port)', raw.port || '1521']);
      }} else if (comp.category === 'CRS') {{
        specPairs.push(['Hành động (Action)', raw.action || 'REBOOT']);
        specPairs.push(['Mục tiêu (Target)', raw.target_id || raw.target_device]);
        specPairs.push(['Thời gian bắt đầu', raw.start_time || '2026-09-10 01:00']);
        specPairs.push(['Kế hoạch Rollback', raw.rollback_plan || 'Failover VM sang backup host']);
      }}

      specPairs.forEach(([k, v]) => {{
        specsDl.innerHTML += `
          <div>
            <dt class="text-slate-400">${{k}}</dt>
            <dd class="font-mono font-medium text-slate-800">${{v}}</dd>
          </div>
        `;
      }});

      // Đồ thị Liên kết Topology & Phụ thuộc
      const depContainer = document.getElementById('drawer-dependencies-container');
      depContainer.innerHTML = '';

      const rels = (dcimData.dependencies || []).filter(d => d.source_id === canonicalId || d.target_id === canonicalId);

      if (comp.category === 'SERVICES') {{
        // Tìm các instance của service
        const instances = (dcimData.instances || []).filter(inst => inst.service_id === canonicalId);
        depContainer.innerHTML += `
          <div class="bg-slate-50 p-3 rounded-lg border border-slate-200">
            <div class="font-semibold text-slate-700 mb-1">Các Module / Instances đang chạy (${{instances.length}} pods):</div>
            <div class="space-y-1">
              ${{instances.slice(0, 5).map(ins => `
                <div class="flex items-center justify-between font-mono text-[11px] bg-white p-1.5 rounded border border-slate-100">
                  <span>${{ins.name}}</span>
                  <span class="text-slate-400">${{ins.vm_id}}</span>
                </div>
              `).join('')}}
              ${{instances.length > 5 ? `<div class="text-[10px] text-slate-400 text-center">+ ${{instances.length - 5}} instances khác</div>` : ''}}
            </div>
          </div>
        `;
      }} else if (comp.category === 'HOSTS') {{
        // Tìm các VM chạy trên host này
        const vmsOnHost = (dcimData.vms || []).filter(vm => vm.host_id === canonicalId);
        depContainer.innerHTML += `
          <div class="bg-slate-50 p-3 rounded-lg border border-slate-200">
            <div class="font-semibold text-slate-700 mb-1">Máy ảo chạy trên Host này (${{vmsOnHost.length}} VMs):</div>
            <div class="space-y-1">
              ${{vmsOnHost.slice(0, 6).map(vm => `
                <div class="flex items-center justify-between font-mono text-[11px] bg-white p-1.5 rounded border border-slate-100">
                  <span class="font-semibold text-brand-textPrimary">${{vm.name}}</span>
                  <span class="text-slate-400">${{vm.id}}</span>
                </div>
              `).join('')}}
              ${{vmsOnHost.length > 6 ? `<div class="text-[10px] text-slate-400 text-center">+ ${{vmsOnHost.length - 6}} VMs khác</div>` : ''}}
            </div>
          </div>
        `;
      }}

      // Hiển thị các cạnh quan hệ phụ thuộc (Hard/Soft dependencies)
      if (rels.length > 0) {{
        depContainer.innerHTML += `
          <div class="space-y-1.5 mt-2">
            <div class="font-semibold text-slate-700">Phụ thuộc trực tiếp trong NetBox CMDB (${{rels.length}} cạnh):</div>
            ${{rels.map(r => `
              <div class="flex items-center justify-between p-2 rounded-lg bg-blue-50/60 border border-blue-100 text-[11px]">
                <div class="flex items-center gap-1.5 font-mono">
                  <span class="font-semibold text-brand-navy">${{r.source_id}}</span>
                  <span class="text-slate-400">──[${{r.relationship_type}}]──></span>
                  <span class="font-semibold text-sky-700">${{r.target_id}}</span>
                </div>
                <span class="px-1.5 py-0.5 rounded text-[10px] font-bold uppercase ${{r.dependency_type === 'hard' ? 'bg-red-100 text-red-800' : 'bg-emerald-100 text-emerald-800'}}">
                  ${{r.dependency_type}}
                </span>
              </div>
            `).join('')}}
          </div>
        `;
      }} else if (comp.category !== 'SERVICES' && comp.category !== 'HOSTS') {{
        depContainer.innerHTML = `<p class="text-slate-400 text-xs italic">Không có phụ thuộc trực tiếp ghi nhận trong file trích xuất.</p>`;
      }}

      // Change Requests liên quan
      const crsContainer = document.getElementById('drawer-crs-container');
      crsContainer.innerHTML = '';
      const matchedCrs = (dcimData.crs || []).filter(cr => (cr.target_id === canonicalId) || (cr.target_device === canonicalId));

      if (matchedCrs.length > 0) {{
        crsContainer.innerHTML = matchedCrs.map(c => `
          <div class="p-3 bg-red-50/60 border border-red-200 rounded-lg">
            <div class="flex items-center justify-between text-xs font-bold text-brand-red mb-1">
              <span>CR: ${{c.id || c.change_id}} (${{c.action}})</span>
              <span class="px-1.5 py-0.5 bg-brand-red text-white text-[10px] rounded">Xung Đột Quorum</span>
            </div>
            <p class="text-slate-700 text-xs">${{c.reason || 'Bảo trì firmware và restart máy chủ'}}</p>
            <div class="text-[10px] text-slate-500 font-mono mt-1">Cửa sổ thời gian: ${{c.start_time || '01:00'}} - ${{c.end_time || '02:00'}}</div>
          </div>
        `).join('');
      }} else {{
        crsContainer.innerHTML = `<p class="text-slate-400 text-xs italic">Hiện không có CR nào xếp lịch nhắm vào thành phần này.</p>`;
      }}

      // Mở Drawer
      document.getElementById('component-detail-drawer-backdrop').classList.remove('hidden');
      document.getElementById('component-detail-drawer').classList.remove('translate-x-full');
      lucide.createIcons();
    }}

    function closeComponentDrawer() {{
      document.getElementById('component-detail-drawer-backdrop').classList.add('hidden');
      document.getElementById('component-detail-drawer').classList.add('translate-x-full');
    }}

    function copyDrawerId() {{
      if (activeDrawerCanonicalId) {{
        navigator.clipboard.writeText(activeDrawerCanonicalId);
        alert('Đã sao chép canonical ID: ' + activeDrawerCanonicalId);
      }}
    }}

    // ================================================================
    // 9. WINDOW LOAD INITIALIZATION
    // ================================================================
    window.addEventListener('DOMContentLoaded', () => {{
      startRealTimeClock();
      initNetworkChart();
      initResourceDonut();
      renderAlertTable('ALL');

      // Cập nhật số liệu trên Badge Header
      const summary = dcimData.summary || {{}};
      const totalAll = (summary.services_count || 18) + (summary.hosts_count || 35) + (summary.vms_count || 122) + (summary.databases_count || 14) + (summary.caches_count || 6) + (summary.crs_count || 20) + (summary.sites_count || 3) + (summary.racks_count || 4);
      
      document.getElementById('header-total-comp-badge').textContent = totalAll;
      document.getElementById('cat-count-all').textContent = totalAll;
      document.getElementById('cat-count-services').textContent = summary.services_count || 18;
      document.getElementById('cat-count-hosts').textContent = summary.hosts_count || 35;
      document.getElementById('cat-count-vms').textContent = summary.vms_count || 122;
      document.getElementById('cat-count-dbs').textContent = (summary.databases_count || 14) + (summary.caches_count || 6);
      document.getElementById('cat-count-crs').textContent = summary.crs_count || 20;
      document.getElementById('cat-count-sites').textContent = (summary.sites_count || 3) + (summary.racks_count || 4);

      document.getElementById('kpi-hosts-count').textContent = summary.hosts_count || 35;
      document.getElementById('kpi-vms-count').textContent = summary.vms_count || 122;
      document.getElementById('kpi-instances-count').textContent = summary.instances_count || 168;

      lucide.createIcons();
    }});
  </script>
</body>
</html>
"""

with open(html_output_path, "w", encoding="utf-8") as f:
    f.write(html_content)

print(f"Đã tạo thành công {html_output_path} (Kích thước: {html_output_path.stat().st_size} bytes)")
