# Ràng buộc DB hiện tại

Kiểm tra trực tiếp PostgreSQL trong phiên làm việc ngày 19/11/2026. Đây là cấu trúc DB; điều kiện kiểm tra trong ứng dụng không được coi là constraint của DB.

NOT NULL chỉ cấm NULL, không tự cấm chuỗi rỗng. DEFAULT chỉ được áp dụng khi bỏ qua cột hoặc dùng DEFAULT; không thay thế NULL được truyền tường minh.

## bao_cao_tinh_trang

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mabaocao` | integer | NO | `nextval('bao_cao_tinh_trang_mabaocao_seq'::regclass)` |
| `tinhtrangcuthe` | text | NO | — |
| `maphong` | integer | NO | — |
| `ngaygui` | date | YES | `CURRENT_DATE` |
| `manguoidung` | integer | NO | — |

Ràng buộc:

- `bao_cao_tinh_trang_manguoidung_fkey`: `FOREIGN KEY (manguoidung) REFERENCES nguoi_dung(manguoidung)`
- `bao_cao_tinh_trang_pkey`: `PRIMARY KEY (mabaocao)`
- `fk_baocao_phong`: `FOREIGN KEY (maphong) REFERENCES phong(maphong)`

## buoi

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mabuoi` | integer | NO | — |
| `tenbuoi` | text | NO | — |

Ràng buộc:

- `buoi_pkey`: `PRIMARY KEY (mabuoi)`
- `buoi_tenbuoi_key`: `UNIQUE (tenbuoi)`

## cau_hinh

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `macauhinh` | integer | NO | `nextval('cau_hinh_macauhinh_seq'::regclass)` |
| `cpu` | character varying(100) | YES | — |
| `ram` | character varying(50) | YES | — |
| `ocung` | character varying(100) | YES | — |
| `cardmanhinh` | character varying(100) | YES | — |

Ràng buộc:

- `cau_hinh_pkey`: `PRIMARY KEY (macauhinh)`

## cau_hinh_phan_mem

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `macauhinh` | integer | NO | — |
| `maphanmem` | integer | NO | — |

Ràng buộc:

- `cau_hinh_phan_mem_pkey`: `PRIMARY KEY (macauhinh, maphanmem)`
- `fk_chpm_cauhinh`: `FOREIGN KEY (macauhinh) REFERENCES cau_hinh(macauhinh) ON DELETE CASCADE`
- `fk_chpm_phanmem`: `FOREIGN KEY (maphanmem) REFERENCES phan_mem(maphanmem) ON DELETE CASCADE`

## hoc_ham

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mahocham` | integer | NO | `nextval('hoc_ham_mahocham_seq'::regclass)` |
| `tenhocham` | character varying(100) | NO | — |
| `tenviettat` | character varying(20) | YES | — |

Ràng buộc:

- `hoc_ham_pkey`: `PRIMARY KEY (mahocham)`
- `hoc_ham_tenhocham_key`: `UNIQUE (tenhocham)`

## hoc_ky

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mahocky` | integer | NO | — |
| `tenhocky` | character varying(50) | NO | — |
| `ngaybatdau` | date | NO | — |
| `ngayketthuc` | date | NO | — |
| `namhoc` | character varying(20) | NO | — |

Ràng buộc:

- `hoc_ky_pkey`: `PRIMARY KEY (mahocky)`

## hoc_phan

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mahocphan` | integer | NO | `nextval('hoc_phan_mahocphan_seq'::regclass)` |
| `tenhocphan` | character varying(100) | NO | — |

Ràng buộc:

- `hoc_phan_pkey`: `PRIMARY KEY (mahocphan)`

## hoc_phan_phan_mem

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mahocphan` | integer | NO | — |
| `maphanmem` | integer | NO | — |

Ràng buộc:

- `hoc_phan_phan_mem_mahocphan_fkey`: `FOREIGN KEY (mahocphan) REFERENCES hoc_phan(mahocphan)`
- `hoc_phan_phan_mem_maphanmem_fkey`: `FOREIGN KEY (maphanmem) REFERENCES phan_mem(maphanmem)`
- `hoc_phan_phan_mem_pkey`: `PRIMARY KEY (mahocphan, maphanmem)`

## hoc_vi

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mahocvi` | integer | NO | `nextval('hoc_vi_mahocvi_seq'::regclass)` |
| `tenhocvi` | character varying(100) | NO | — |
| `tenviettat` | character varying(20) | YES | — |

Ràng buộc:

- `hoc_vi_pkey`: `PRIMARY KEY (mahocvi)`
- `hoc_vi_tenhocvi_key`: `UNIQUE (tenhocvi)`

## lich_thuc_hanh

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `malichthuchanh` | integer | NO | — |
| `malophocphan` | integer | YES | — |
| `loaiyeucau` | text | NO | — |
| `matuanhoc` | integer | NO | — |
| `mathu` | integer | NO | — |
| `mabuoi` | integer | NO | — |
| `maphong` | integer | YES | — |
| `matrangthai` | integer | NO | `0` |
| `ngaythuchanh` | date | YES | — |
| `ngayyeucau` | date | YES | `CURRENT_DATE` |
| `ghichu` | text | YES | — |
| `lydo` | text | YES | — |

Ràng buộc:

- `ck_lich_da_xep_co_phong`: `CHECK (((matrangthai <> 2) OR (maphong IS NOT NULL)))`
- `lich_thuc_hanh_check`: `CHECK (((loaiyeucau <> 'thuc_hanh'::text) OR (malophocphan IS NOT NULL)))`
- `lich_thuc_hanh_loaiyeucau_check`: `CHECK ((loaiyeucau = ANY (ARRAY['thuc_hanh'::text, 'khac'::text])))`
- `lich_thuc_hanh_mabuoi_fkey`: `FOREIGN KEY (mabuoi) REFERENCES buoi(mabuoi)`
- `lich_thuc_hanh_malophocphan_fkey`: `FOREIGN KEY (malophocphan) REFERENCES lop_hoc_phan(malophocphan)`
- `lich_thuc_hanh_maphong_fkey`: `FOREIGN KEY (maphong) REFERENCES phong(maphong)`
- `lich_thuc_hanh_mathu_fkey`: `FOREIGN KEY (mathu) REFERENCES thu(mathu)`
- `lich_thuc_hanh_matrangthai_fkey`: `FOREIGN KEY (matrangthai) REFERENCES trang_thai(matrangthai)`
- `lich_thuc_hanh_matuanhoc_fkey`: `FOREIGN KEY (matuanhoc) REFERENCES tuan_hoc(matuanhoc)`
- `lich_thuc_hanh_pkey`: `PRIMARY KEY (malichthuchanh)`

## lop_hoc_phan

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `malophocphan` | integer | NO | — |
| `mahocphan` | integer | NO | — |
| `mahocky` | integer | NO | — |
| `magiangvien` | integer | NO | — |
| `siso` | integer | YES | — |
| `manhom` | integer | NO | — |

Ràng buộc:

- `lop_hoc_phan_magiangvien_fkey`: `FOREIGN KEY (magiangvien) REFERENCES nguoi_dung(manguoidung)`
- `lop_hoc_phan_mahocky_fkey`: `FOREIGN KEY (mahocky) REFERENCES hoc_ky(mahocky)`
- `lop_hoc_phan_mahocphan_fkey`: `FOREIGN KEY (mahocphan) REFERENCES hoc_phan(mahocphan)`
- `lop_hoc_phan_pkey`: `PRIMARY KEY (malophocphan)`
- `lop_hoc_phan_siso_check`: `CHECK ((siso > 0))`

## may_tinh

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mamaytinh` | character varying(50) | NO | `nextval('may_tinh_mamaytinh_seq'::regclass)` |
| `tinhtrangmay` | integer | YES | — |
| `maphong` | integer | NO | — |

Ràng buộc:

- `fk_maytinh_phong`: `FOREIGN KEY (maphong) REFERENCES phong(maphong)`
- `may_tinh_pkey`: `PRIMARY KEY (mamaytinh)`

## nguoi_dung

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `manguoidung` | integer | NO | — |
| `mataikhoan` | integer | NO | — |
| `mavaitro` | integer | NO | — |
| `tennguoidung` | character varying(100) | NO | — |
| `sodienthoai` | character varying(20) | YES | — |
| `email` | character varying(100) | YES | — |
| `gioitinh` | integer | YES | — |
| `ngaysinh` | date | YES | — |
| `mahocvi` | integer | NO | `0` |
| `mahocham` | integer | NO | `0` |

Ràng buộc:

- `fk_nguoidung_hoc_ham`: `FOREIGN KEY (mahocham) REFERENCES hoc_ham(mahocham)`
- `fk_nguoidung_hoc_vi`: `FOREIGN KEY (mahocvi) REFERENCES hoc_vi(mahocvi)`
- `nguoi_dung_gioitinh_check`: `CHECK ((gioitinh = ANY (ARRAY[0, 1])))`
- `nguoi_dung_mataikhoan_fkey`: `FOREIGN KEY (mataikhoan) REFERENCES tai_khoan_dang_nhap(mataikhoan)`
- `nguoi_dung_mataikhoan_key`: `UNIQUE (mataikhoan)`
- `nguoi_dung_mavaitro_fkey`: `FOREIGN KEY (mavaitro) REFERENCES vai_tro(mavaitro)`
- `nguoi_dung_pkey`: `PRIMARY KEY (manguoidung)`

## nhom

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `manhom` | integer | NO | — |
| `tennhom` | character varying(100) | NO | — |

Ràng buộc:

- `nhom_pkey`: `PRIMARY KEY (manhom)`

## phan_mem

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `maphanmem` | integer | NO | `nextval('phan_mem_maphanmem_seq'::regclass)` |
| `tenphanmem` | character varying(100) | NO | — |
| `phienban` | character varying(50) | YES | — |
| `nhaphathanh` | character varying(100) | YES | — |
| `anhphanmem` | character varying(255) | YES | — |

Ràng buộc:

- `phan_mem_pkey`: `PRIMARY KEY (maphanmem)`

## phong

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `maphong` | integer | NO | `nextval('phong_maphong_seq'::regclass)` |
| `tenphong` | character varying(100) | NO | — |
| `tinhtrangphong` | integer | NO | `1` |
| `macauhinh` | integer | YES | — |
| `manguoiquanly` | integer | YES | — |

Ràng buộc:

- `fk_phong_cauhinh`: `FOREIGN KEY (macauhinh) REFERENCES cau_hinh(macauhinh)`
- `phong_manguoiquanly_fkey`: `FOREIGN KEY (manguoiquanly) REFERENCES nguoi_dung(manguoidung)`
- `phong_pkey`: `PRIMARY KEY (maphong)`
- `phong_tongsomay_check`: `CHECK ((tinhtrangphong = ANY (ARRAY['-1'::integer, 0, 1])))`

## quyen

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `maquyen` | integer | NO | — |
| `tenquyen` | text | NO | — |
| `mota` | text | YES | — |

Ràng buộc:

- `quyen_pkey`: `PRIMARY KEY (maquyen)`
- `quyen_tenquyen_key`: `UNIQUE (tenquyen)`

## tai_khoan_dang_nhap

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mataikhoan` | integer | NO | `nextval('tai_khoan_dang_nhap_mataikhoan_seq'::regclass)` |
| `tendangnhap` | character varying(50) | NO | — |
| `matkhau` | character varying(255) | NO | — |
| `anhdaidien` | character varying(255) | YES | `'https://thumbs.dreamstime.com/b/user-account-icon-person-solid-logo-illustration-pictog-pictogram-isolated-white-90235639.jpg'::character varying` |
| `trangthai` | integer | YES | `1` |

Ràng buộc:

- `tai_khoan_dang_nhap_pkey`: `PRIMARY KEY (mataikhoan)`
- `tai_khoan_dang_nhap_tendangnhap_key`: `UNIQUE (tendangnhap)`

## thiet_lap_tai_khoan

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mataikhoan` | integer | NO | — |
| `tokenhash` | character varying(255) | NO | — |
| `hethan` | timestamp without time zone | NO | — |
| `dasudung` | boolean | NO | `false` |

Ràng buộc:

- `thiet_lap_tai_khoan_mataikhoan_fkey`: `FOREIGN KEY (mataikhoan) REFERENCES tai_khoan_dang_nhap(mataikhoan) ON DELETE CASCADE`
- `thiet_lap_tai_khoan_mataikhoan_key`: `UNIQUE (mataikhoan)`
- `thiet_lap_tai_khoan_pkey`: `PRIMARY KEY (tokenhash)`

## thong_bao

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mathongbao` | integer | NO | `nextval('thong_bao_mathongbao_seq'::regclass)` |
| `mataikhoan` | integer | NO | — |
| `loaithongbao` | character varying(50) | NO | — |
| `daxem` | boolean | NO | `false` |
| `ngaytao` | timestamp without time zone | NO | `CURRENT_TIMESTAMP` |
| `madoituong` | integer | YES | — |

Ràng buộc:

- `thong_bao_mataikhoan_fkey`: `FOREIGN KEY (mataikhoan) REFERENCES tai_khoan_dang_nhap(mataikhoan)`
- `thong_bao_pkey`: `PRIMARY KEY (mathongbao)`

## thu

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mathu` | integer | NO | — |
| `thu` | text | NO | — |

Ràng buộc:

- `thu_mathu_check`: `CHECK (((mathu >= 2) AND (mathu <= 8)))`
- `thu_pkey`: `PRIMARY KEY (mathu)`
- `thu_thu_key`: `UNIQUE (thu)`

## tinh_trang_may_tinh

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mabaocao` | integer | NO | — |
| `mamaytinh` | character varying(50) | NO | — |
| `diengiai` | text | NO | — |

Ràng buộc:

- `tinh_trang_may_tinh_mabaocao_fkey`: `FOREIGN KEY (mabaocao) REFERENCES bao_cao_tinh_trang(mabaocao) ON DELETE CASCADE`
- `tinh_trang_may_tinh_mamaytinh_fkey`: `FOREIGN KEY (mamaytinh) REFERENCES may_tinh(mamaytinh)`
- `tinh_trang_may_tinh_pkey`: `PRIMARY KEY (mabaocao, mamaytinh)`

## trang_thai

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `matrangthai` | integer | NO | — |
| `tentrangthai` | text | NO | — |
| `diengiai` | text | YES | — |

Ràng buộc:

- `trang_thai_pkey`: `PRIMARY KEY (matrangthai)`
- `trang_thai_tentrangthai_key`: `UNIQUE (tentrangthai)`

## tuan_hoc

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `matuanhoc` | integer | NO | — |
| `tentuanhoc` | integer | NO | — |
| `ngaybatdau` | date | NO | — |
| `ngayketthuc` | date | NO | — |
| `mahocky` | integer | NO | — |

Ràng buộc:

- `fk_tuanhoc_hocky`: `FOREIGN KEY (mahocky) REFERENCES hoc_ky(mahocky) ON DELETE CASCADE`
- `tuan_hoc_pkey`: `PRIMARY KEY (matuanhoc)`

## vai_tro

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mavaitro` | integer | NO | — |
| `tenvaitro` | text | NO | — |

Ràng buộc:

- `vai_tro_pkey`: `PRIMARY KEY (mavaitro)`
- `vai_tro_tenvaitro_key`: `UNIQUE (tenvaitro)`

## vai_tro_quyen

| Cột | Kiểu | Cho NULL | Mặc định |
|---|---|---|---|
| `mavaitro` | integer | NO | — |
| `maquyen` | integer | NO | — |

Ràng buộc:

- `vai_tro_quyen_maquyen_fkey`: `FOREIGN KEY (maquyen) REFERENCES quyen(maquyen)`
- `vai_tro_quyen_mavaitro_fkey`: `FOREIGN KEY (mavaitro) REFERENCES vai_tro(mavaitro)`
- `vai_tro_quyen_pkey`: `PRIMARY KEY (mavaitro, maquyen)`

## Chỉ mục bổ sung ngoài PRIMARY KEY/UNIQUE constraint

- `lich_thuc_hanh`: `CREATE UNIQUE INDEX uq_lich_thuc_hanh_phong_da_xep ON public.lich_thuc_hanh USING btree (maphong, matuanhoc, mathu, mabuoi) WHERE (matrangthai = 2)`
- `thong_bao`: `CREATE INDEX thong_bao_unread_account_type_idx ON public.thong_bao USING btree (mataikhoan, loaithongbao) WHERE (daxem = false)`

## Trigger

Không có trigger trong schema public.

## Quy tắc xóa

Các FK không ghi ON DELETE CASCADE dùng NO ACTION. Nếu còn bản ghi tham chiếu, thao tác xóa bản ghi cha sẽ bị từ chối. Code có thể chủ động xóa/cập nhật dữ liệu con trước; đó là hành vi của ứng dụng.
