# Viết frontend

Trang này hướng dẫn viết giao diện cho app: dựng một trang, theo luật giao diện chung, cho portal nhúng app, và tự kiểm trước khi bàn giao. Frontend của mọi app, kể cả app Django, là **Vue 3 + Vite + TypeScript** trong thư mục `web/`.

**Trong trang này**

1. [Dựng một trang](#dung-trang)
2. [Theo luật giao diện](#luat)
3. [Cho portal nhúng app](#nhung-portal)
4. [Tự kiểm trước khi bàn giao](#checklist)

### Trước khi bắt đầu

- Bạn đã chạy được app mẫu theo [Bắt đầu nhanh](README.md#bat-dau-nhanh).
- API của bạn đã có `openapi.json` ([Thiết kế API và sinh OpenAPI](03-backend.md#api)).

> [!NOTE]
> Starter có sẵn khung, màu, font, component và 4 trang mẫu trong `web/src/` (`pages/notes/` danh sách, chi tiết, form; `pages/dashboard/` tổng quan). Component có sẵn: badge, button, dialog, input, select, sonner, table, textarea, tooltip (`components/ui/`) và `EmptyState`, `ErrorState`, `PageHeader`, `SourceError` (`components/common/`). Danh sách đầy đủ: [Dùng phần giao diện có sẵn](02-tai-nguyen.md#giao-dien).

---

<a id="dung-trang"></a>
## 1. Dựng một trang

Ví dụ dưới là trang "Danh sách trạm" của app "Tối ưu năng lượng". Nó gom đủ các cách làm chuẩn trong một trang, nên chép làm điểm bắt đầu cho trang mới.

```vue
<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import IconRefresh from '~icons/lucide/refresh-cw'
import { api } from '@/api/client'
import PageHeader from '@/components/common/PageHeader.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { Button } from '@/components/ui/button'
import { formatDateTime } from '@/lib/datetime'

const stations = useQuery({
  queryKey: ['stations'],
  queryFn: async () => {
    const { data, error } = await api.GET('/api/v1/stations', { params: { query: { limit: 50 } } })
    if (error) throw error
    return data
  },
})
</script>

<template>
  <PageHeader title="Trạm">
    <template #actions>
      <Button variant="outline" :disabled="stations.isFetching.value" @click="stations.refetch()">
        <IconRefresh aria-hidden="true" /> Làm mới
      </Button>
    </template>
  </PageHeader>
  <ErrorState
    v-if="stations.isError.value"
    title="Không tải được danh sách trạm"
    retryable
    :retrying="stations.isFetching.value"
    @retry="stations.refetch()"
  />
  <EmptyState v-else-if="stations.data.value?.items.length === 0" title="Chưa có trạm nào" />
  <table v-else class="w-full text-sm">
    <tr v-for="s in stations.data.value?.items" :key="s.station_id" class="border-b border-hairline">
      <td>{{ s.name }}</td>
      <td class="text-right tabular-nums">{{ s.peak_kw }} <span class="text-subtle">kW</span></td>
      <td class="text-subtle">{{ formatDateTime(s.updated_at) }}</td>
    </tr>
  </table>
</template>
```

Thấy gì trong ví dụ:

- màu bằng tên token (`border-hairline`, `text-subtle`), không mã hex;
- icon qua `~icons/lucide/...`;
- gọi API bằng client sinh từ `openapi.json`;
- lỗi, rỗng, có dữ liệu là ba trạng thái riêng;
- ngày giờ qua hàm chung.

Khi **làm mới** lỗi mà đã có dữ liệu cũ, trang giữ dữ liệu cũ và hiện `ErrorState` ngay trên bảng (dùng `isRefetchError`), không xoá bảng. Mẫu: `web/src/pages/notes/NotesListPage.vue`.

---

<a id="luat"></a>
## 2. Theo luật giao diện

Mọi app theo cùng 11 luật dưới. Làm đúng thì người dùng chuyển giữa các app trong portal không thấy lạ, và `make check` không đỏ vì ESLint hay quét bundle.

### Tham chiếu: luật frontend

| # | Luật | Vì sao |
| --- | --- | --- |
| 1 | Màu chỉ dùng **tên token** (`base`, `elevated`, `text`, `strong`, `subtle`, `line`, `hairline`, `primary`/`accent`, `accent-text`, `focus`, `ok`, `warn`, `info`, `danger` và nền `-soft` của chúng). Mã hex chỉ được trong `src/brand/` | đổi màu hay thêm giao diện tối chỉ sửa một file; ESLint chặn hex ở chỗ khác |
| 2 | Font chỉ **Inter** (chữ) và **JetBrains Mono** (mã, JSON), cài qua gói `@fontsource`, không tải từ Google Fonts | mạng kín; mọi app cùng một kiểu chữ |
| 3 | Mọi trang nằm trong **`AppShell`**; mỗi route có `meta.title` | người dùng chuyển giữa các app không thấy lạ; tab trình duyệt hiện tên trang |
| 4 | Dựng trang từ **4 mẫu**: danh sách (lọc + phân trang), chi tiết, form, dashboard | ít kiểu trang thì ít chỗ sai, người dùng quen nhanh |
| 5 | Component lấy từ `components/ui/` (shadcn-vue trên Reka UI); không thêm thư viện UI, icon khác | ESLint chỉ cho import thư viện trong danh sách ([Kiểm chất lượng code](06-chat-luong-code.md)) |
| 6 | Gọi API bằng `openapi-fetch` với type sinh từ `openapi.json`; dữ liệu server qua `@tanstack/vue-query` | đổi API mà quên cập nhật frontend thì `vue-tsc` báo lỗi khi build |
| 7 | **Lỗi, rỗng, đang tải là ba trạng thái khác nhau.** Nguồn lỗi thì nói rõ nguồn nào (`SourceError`), không hiện 0 hay danh sách rỗng | người dùng không nhầm "lỗi" thành "không có gì" |
| 8 | Chữ trên giao diện tiếng Việt, không emoji. Ngày giờ dạng `dd/MM/yyyy HH:mm`, múi `Asia/Ho_Chi_Minh` (hàm trong `lib/datetime.ts`) | thống nhất với portal |
| 9 | Không gọi bất kỳ URL Internet nào (CDN, font, ảnh, script) | mạng kín; `make check` quét bundle và chặn ([Kiểm chất lượng code](06-chat-luong-code.md)) |
| 10 | Không comment cuối dòng (`x = 1 // ...`), comment đặt dòng riêng | ESLint `no-inline-comments`; dễ đọc diff |
| 11 | Giao diện sáng và tối đều phải đọc được; trạng thái không chỉ báo bằng màu (luôn có chữ hoặc icon) | người mù màu, màn hình chói; class `.dark` đổi token |

### Tham chiếu: cỡ chữ, khoảng cách

| Phần | Giá trị | Class Tailwind |
| --- | --- | --- |
| Chữ thường | 14px | `text-sm` |
| Tiêu đề trang | 20px, nửa đậm | |
| Nút, ô nhập | cao 32px | `h-8` |
| Khoảng giữa các khối | 24px | `gap-6` |

Trong `web/`, dùng class Tailwind đã map sẵn, không tự đặt `px` lạ. Bảng token đầy đủ nằm ở `web/src/brand/tokens.css`.

---

<a id="nhung-portal"></a>
## 3. Cho portal nhúng app

Portal mở app **bên trong khung (iframe)** của nó: sidebar portal ở trái, app ở vùng nội dung. App phải làm các việc dưới, nếu không người dùng kẹt ở khung trắng hoặc trình duyệt chặn khung.

> [!NOTE]
> Starter làm sẵn mọi việc ở đây. Phần này giải thích để bạn không vô tình làm hỏng.

### Bước 1. Báo "đã tải xong"

Khi trang đầu tiên hiện, `web/src/main.ts` gọi `announceReady()` (`web/src/lib/ready.ts`). Hàm gửi `{ type: 'aiops:ready', app_id: '<id>' }` cho khung cha, chỉ khi app đang ở trong iframe, đúng một lần, tới `window.location.origin`: portal và `/a/<id>/` cùng origin, nên không bao giờ gửi tới `'*'`.

`app_id` lấy từ `VITE_APP_ID` trong `web/.env` (`make init` đặt sẵn). Quá 5 giây không nhận tin, portal hiện nút "Mở trong tab mới" để người dùng không kẹt ở khung trắng.

### Bước 2. Ẩn phần đầu trùng với portal

Trong iframe (`isEmbedded()` trong `web/src/lib/embed.ts`), `AppShell` ẩn thanh trên và logo của app. Nhờ vậy không có hai thanh tiêu đề chồng nhau.

<a id="giao-dien-toi"></a>
### Bước 3. Theo giao diện sáng/tối của portal

`web/src/lib/theme.ts` lưu lựa chọn sáng/tối ở `localStorage` với key `aiops.theme`, **cùng key với portal**. Vì cùng origin, app trong iframe theo đúng lựa chọn của portal, kể cả khi người dùng đổi trên portal lúc app đang mở. Chưa chọn bao giờ thì lúc tải trang app theo hệ điều hành (máy để giao diện tối thì app tối).

Đừng đổi tên key hay tự lưu theme ở chỗ khác.

### Bước 4. Giữ focus và tiêu đề khi chuyển trang

Sau mỗi lần chuyển trang, `web/src/router.ts` đặt `document.title` thành `<meta.title> · <VITE_APP_TITLE>` và chuyển focus về `<main id="main">`. Nhờ vậy người dùng bàn phím và trình đọc màn hình bắt đầu ở trang mới. Trang mới chỉ cần khai `meta.title` trong router.

### Bước 5. Cho phép portal nhúng

Gửi header `Content-Security-Policy: frame-ancestors 'self'` (hoặc origin portal), không gửi `X-Frame-Options: DENY`. Trình duyệt chặn iframe nếu thiếu. Đội AIOps chỉnh lại khi triển khai, bạn chỉ cần không tự gửi `DENY`.

> [!WARNING]
> **Django:** `django.middleware.clickjacking.XFrameOptionsMiddleware` (có sẵn trong project Django tạo bằng `startproject`) gửi `X-Frame-Options: DENY` và chặn portal nhúng. Starter không có middleware này và có test canh; đừng thêm lại.

### Bước 6. Không viết cứng đường dẫn gốc

Đường dẫn gốc của app có thể là `/a/<id>/` (chưa có tên miền riêng). Vì vậy:

- không viết cứng đường dẫn tuyệt đối `/assets/...` hay `/api/v1/...` trong code; dùng `import.meta.env.BASE_URL` (Vite `base`) và client API đã cấu hình base;
- router dùng `createWebHistory(import.meta.env.BASE_URL)`.

Starter đặt sẵn `base` qua biến build `VITE_BASE` (`web/vite.config.ts`, mặc định `/`); client API trong `web/src/api/client.ts` và router đã dùng `import.meta.env.BASE_URL`. Bạn không phải nghĩ tới khi viết trang.

---

<a id="checklist"></a>
## 4. Tự kiểm trước khi bàn giao

Danh sách 10 mục dưới rút từ checklist giao diện của đội AIOps. Tự kiểm trước thì đội AIOps không phải trả lại app vì lỗi giao diện.

Xem từng trang ở màn hình 1440 px và 390 px, sáng và tối:

1. Trang nằm trong `AppShell`; tiêu đề là danh từ ("Trạm", không "Chào mừng đến…").
2. Một nút chính màu `primary` (đỏ đặc) mỗi vùng; nút khác là nút viền. Nút xoá, khoá dùng variant `destructive`: nút viền màu `danger`, luôn có icon.
3. Bảng: cột số căn phải, `tabular-nums`, đơn vị màu `subtle`; không sọc ngựa vằn.
4. Trạng thái có icon + chữ ("Lỗi: DCIM không trả lời"), không chỉ chấm màu.
5. Số 0 thật in "0"; không có giá trị in "—".
6. Khối rỗng giữ khung và có một câu giải thích.
7. Khối lỗi nói nguồn nào lỗi, kèm nút "Thử lại"; không banner lỗi toàn trang.
8. Nút đang chạy việc thì vô hiệu và hiện đang chạy; xong báo bằng toast ngắn.
9. Phím Tab đi đúng thứ tự, phần tử đang focus có vòng nhìn thấy; nút chỉ có icon có `aria-label` tiếng Việt.
10. Màn hình hẹp 390 px không có thanh cuộn ngang.

---

## Bước tiếp theo

- [Kiểm chất lượng code](06-chat-luong-code.md): ESLint, `vue-tsc`, quét bundle trong `make check`.
- [Chạy thử trên máy mình](07-chay-cuc-bo.md): chạy Vite cùng backend.
- [Bàn giao app](08-ban-giao.md): checklist 10 mục.
