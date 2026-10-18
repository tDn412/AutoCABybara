'use strict';
const manager = {filters:{origin:'LOCAL_FOLDER',status:'',scope:'',cr_type:'',id:'',unit:'',creator:'',cab_user:'',title:''}, page:1, size:10, sort:'id', direction:1};
const normalizeSearch = value => String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/g,'d').replace(/Đ/g,'D').toLowerCase().trim();
function showDetailLayout(){
  const mgmt = $('#management'), ws = $('#workspace'), back = $('#back-management');
  if (mgmt) mgmt.hidden=true;
  if (ws) ws.hidden=false;
  if (back) back.hidden=false;
  const pTitle = $('.page-title'), conn = $('.connections');
  if (pTitle) pTitle.hidden=false;
  if (conn) conn.hidden=false;
  const breadcrumb = $('#breadcrumb-active') || $('.saas-breadcrumbs .active');
  if (breadcrumb) breadcrumb.textContent='Đánh giá thay đổi';
}
function showManagement(){
  if(state.busy)return;
  ++state.request;state.loading=false;
  window.closeCrChat?.();
  const mgmt = $('#management'), ws = $('#workspace'), back = $('#back-management');
  if (mgmt) mgmt.hidden=false;
  if (ws) ws.hidden=true;
  if (back) back.hidden=true;
  const pTitle = $('.page-title'), conn = $('.connections');
  if (pTitle) pTitle.hidden=true;
  if (conn) conn.hidden=true;
  const breadcrumb = $('#breadcrumb-active') || $('.saas-breadcrumbs .active');
  if (breadcrumb) breadcrumb.textContent='Quản lý CR';
  error('');
  const options=(key,label)=>`<select data-filter="${key}" aria-label="${label}"><option value="">${label}: Tất cả</option>${[...new Set(state.crs.map(c=>c[key]).filter(Boolean))].sort().map(v=>`<option value="${e(v)}">${e(({LOCAL_FOLDER:'Thư mục CR thực tế',MOCK_GNOC:'Hồ sơ demo',LOCAL_UPLOAD:'Nhập file tại máy'})[v]||v)}</option>`).join('')}</select>`;
  const cols=[['id','Số CR','Nhập một hoặc nhiều mã CR'],['unit','Đơn vị tạo','Nhập đơn vị'],['creator','Người tạo','Tên / tài khoản người tạo'],['cab_user','Người CAB','Tên / tài khoản người CAB'],['title','Tên CR','Nhập tên CR']];
  $('#management').innerHTML=`<div class="manager-title"><h1>Quản lý CR</h1><button id="sync-folders" class="button secondary">⟳ Đồng bộ thư mục</button><button id="manager-import" class="button primary">＋ Nhập MOP mới</button></div>
  <p class="manager-note">Thông tin CR kéo tự động từ GNOC khi khởi động và mỗi 60 giây khi mở danh sách (hiện dùng dữ liệu demo); tệp hồ sơ lấy từ thư mục CR.</p>
  <section class="manager-box"><details class="advanced-search" open><summary>Tìm kiếm nâng cao</summary><div class="manager-filters">${options('origin','Nguồn')}${options('status','Trạng thái')}${options('scope','Phạm vi')}${options('cr_type','Loại CR')}<button class="button secondary" id="reset-filters">Xóa bộ lọc</button></div></details>
  <div class="table-wrap"><table class="manager-table"><thead><tr><th>STT</th><th>Hành động</th>${cols.map(([key,label])=>`<th id="sort-${key}" aria-sort="none"><button class="sort-button" data-sort="${key}">${label} <span></span></button></th>`).join('')}<th>Trạng thái</th><th>Thời gian bắt đầu</th><th>Thời gian kết thúc</th></tr><tr class="column-search"><th></th><th></th>${cols.map(([key,label,placeholder])=>`<th><input data-filter="${key}" aria-label="Tìm theo ${label.toLowerCase()}" placeholder="${placeholder}"></th>`).join('')}<th><span class="filter-tip">Lọc ở phía trên</span></th><th></th><th></th></tr></thead><tbody id="manager-rows"></tbody></table></div>
  <div class="manager-pagination"><span id="manager-summary" role="status" aria-live="polite"></span><div><label>Số dòng <select id="page-size"><option>10</option><option>20</option><option>50</option></select></label><button id="previous-page" class="button secondary" aria-label="Trang trước">‹</button><span id="page-indicator"></span><button id="next-page" class="button secondary" aria-label="Trang sau">›</button></div></div></section>
  <p class="manager-hint">Tìm không phân biệt dấu hoặc chữ hoa/thường. Có thể nhập nhiều mã CR, ngăn cách bằng dấu phẩy hoặc dấu chấm phẩy. Các bộ lọc được kết hợp với nhau.</p>`;
  document.querySelectorAll('[data-filter]').forEach(input=>{
    input.value=manager.filters[input.dataset.filter];
    input.addEventListener(input.tagName==='SELECT'?'change':'input',()=>{manager.filters[input.dataset.filter]=input.value;manager.page=1;managementRows();});
  });
  document.querySelectorAll('[data-sort]').forEach(b=>b.addEventListener('click',()=>{manager.direction=manager.sort===b.dataset.sort?-manager.direction:1;manager.sort=b.dataset.sort;managementRows();}));
  $('#reset-filters').addEventListener('click',()=>{Object.keys(manager.filters).forEach(k=>manager.filters[k]='');manager.page=1;showManagement();});
  $('#manager-import').addEventListener('click',openImport);
  $('#sync-folders').addEventListener('click',()=>syncFolders(true));
  $('#page-size').value=manager.size;
  $('#page-size').addEventListener('change',ev=>{manager.size=Number(ev.target.value);manager.page=1;managementRows();});
  $('#previous-page').addEventListener('click',()=>{manager.page--;managementRows();});
  $('#next-page').addEventListener('click',()=>{manager.page++;managementRows();});
  managementRows();
}
function managementRows(){
  const rows=state.crs.filter(cr=>Object.entries(manager.filters).every(([key,value])=>{
    if(!value.trim())return true;
    if(['origin','status','scope','cr_type'].includes(key))return cr[key]===value;
    if(key==='id')return value.split(/[,;\n]+/).map(normalizeSearch).filter(Boolean).some(term=>normalizeSearch(cr.id).includes(term));
    return normalizeSearch(cr[key]).includes(normalizeSearch(value));
  })).sort((a,b)=>String(a[manager.sort]||'').localeCompare(String(b[manager.sort]||''),'vi',{numeric:true})*manager.direction);
  const pages=Math.max(1,Math.ceil(rows.length/manager.size));manager.page=Math.min(pages,Math.max(1,manager.page));
  const start=(manager.page-1)*manager.size;
  $('#manager-rows').innerHTML=rows.slice(start,start+manager.size).map((cr,i)=>`<tr><td>${start+i+1}</td><td><button class="open-cr-icon" data-open="${e(cr.id)}" aria-label="Mở hồ sơ ${e(cr.id)}" title="Mở hồ sơ CAB">↗</button></td><td><button class="cr-code-link" data-open="${e(cr.id)}">${e(cr.id)}</button><small>${cr.origin==='LOCAL_FOLDER'?'Thư mục CR':cr.origin==='MOCK_GNOC'?'CR mẫu':'CR nhập tại máy'}${cr.sync_error?'<br>Lỗi nguồn — cần đồng bộ':''}</small></td><td>${e(cr.unit)||'—'}</td><td>${e(cr.creator)||'Chưa có'}</td><td>${e(cr.cab_user)||'Chưa có trong nguồn'}</td><td class="cr-title-cell" title="${e(cr.title)}">${e(cr.title)}</td><td>${badge('manual_review',cr.status||'Chưa có')}</td><td>${e(cr.start_at)||'—'}</td><td>${e(cr.end_at)||'—'}</td></tr>`).join('')||'<tr><td colspan="10" class="empty">Không tìm thấy CR phù hợp. Thử thay đổi hoặc xóa bộ lọc.</td></tr>';
  document.querySelectorAll('[data-open]').forEach(b=>b.addEventListener('click',()=>selectCr(b.dataset.open)));
  document.querySelectorAll('[data-sort]').forEach(b=>{const active=b.dataset.sort===manager.sort;b.querySelector('span').textContent=active?(manager.direction===1?'↑':'↓'):'↕';b.parentElement.setAttribute('aria-sort',active?(manager.direction===1?'ascending':'descending'):'none');});
  $('#manager-summary').textContent=`Hiển thị ${rows.length?start+1:0}–${Math.min(start+manager.size,rows.length)} / ${rows.length} CR · Tổng ${state.crs.length} hồ sơ`;
  $('#page-indicator').textContent=`${manager.page} / ${pages}`;
  $('#previous-page').disabled=manager.page===1;$('#next-page').disabled=manager.page===pages;
}
$('#manage-cr').addEventListener('click',showManagement);
$('#back-management').addEventListener('click',showManagement);

let syncingFolders=false;
async function syncFolders(manual=false){
  if(syncingFolders||state.busy||state.loading)return;
  syncingFolders=true;
  const button=$('#sync-folders');if(button){button.disabled=true;button.textContent='Đang đồng bộ…';}
  try{
    const result=await api('/api/sync',{});
    state.crs=await api('/api/crs');sidebar();
    if(!$('#management').hidden)managementRows();
    const failures=result.results.filter(r=>r.status==='ERROR');
    if(failures.length)error(failures.map(r=>r.id+': '+r.error).join(' · '));
    else if(manual){error('');toast('Đã đồng bộ '+result.results.length+' thư mục CR. Không gọi API GNOC.');}
  }catch(err){if(manual)error(err.message);}
  finally{syncingFolders=false;if(button){button.disabled=false;button.textContent='⟳ Đồng bộ thư mục';}}
}
setInterval(()=>{if(!$('#management').hidden)syncFolders();},60000);
