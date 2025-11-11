# NetCDF 이미지 생성 가이드

## 개요
NetCDF 파일의 데이터를 자동으로 이미지로 변환하여 저장하는 기능이 추가되었습니다.

## 기능
- ✅ NetCDF 파일에서 2D 변수 자동 감지
- ✅ 자동으로 미리보기 이미지 생성 (PNG 형식)
- ✅ **지도 투영 이미지 생성** (카카오맵 오버레이용)
- ✅ **좌표 기반 투영** (lat, lon 활용)
- ✅ **GeoJSON 데이터 추출** (웹 지도 활용)
- ✅ 파일별 독립적인 디렉토리에 이미지 저장
- ✅ 이미지 메타데이터를 별도 테이블에 저장
- ✅ 메인 테이블과 이미지 테이블 연동

## 데이터베이스 구조

### 1. 이미지 테이블 (`netcdf_images`)
```sql
CREATE TABLE netcdf_images (
  id INT AUTO_INCREMENT PRIMARY KEY,
  file_id INT NOT NULL,           -- netcdf_files.id 참조
  image_path VARCHAR(500),        -- 이미지 파일 경로
  image_type VARCHAR(50),         -- 이미지 타입 (preview)
  variable_name VARCHAR(100),     -- 표시된 변수명
  width INT,                      -- 이미지 너비
  height INT,                     -- 이미지 높이
  file_size BIGINT,               -- 이미지 파일 크기
  created_at TIMESTAMP,
  FOREIGN KEY (file_id) REFERENCES netcdf_files(id) ON DELETE CASCADE
);
```

### 2. 파일 테이블 컬럼 추가
```sql
ALTER TABLE netcdf_files ADD COLUMN has_preview BOOLEAN DEFAULT FALSE;
ALTER TABLE netcdf_files ADD COLUMN preview_count INT DEFAULT 0;
```

## 설정

### config.py
```python
# 이미지 저장 설정
IMAGES_DIRECTORY = "generated_images"  # 이미지 저장 디렉토리
IMAGE_FORMAT = "png"                   # 이미지 포맷
IMAGE_DPI = 150                         # 해상도
GENERATE_IMAGES = True                  # 이미지 생성 활성화
```

### 비활성화
```python
GENERATE_IMAGES = False  # 이미지 생성 비활성화
```

## 사용 방법

### 1. 데이터베이스 마이그레이션
```bash
# 이미지 테이블 생성
mysql -u root -p1234 netcdf < create_images_table.sql
```

### 2. 자동 이미지 생성
이미지 생성은 파일 처리 시 자동으로 수행됩니다:

```bash
# 수동 실행
python3 netcdf_manual.py -d /path/to/netcdf/files

# 자동 스케줄러
./run_scheduler.sh

# 웹 인터페이스
./start_web.sh
```

### 3. 이미지 위치
이미지는 다음 구조로 저장됩니다:
```
generated_images/
├── 1/                    # file_id=1
│   └── filename.png
├── 2/                    # file_id=2
│   └── filename.png
└── ...
```

## 데이터 조회

### 파일과 이미지 함께 조회
```sql
-- 파일과 이미지 정보 함께 조회
SELECT 
  f.filename,
  f.observation_datetime,
  f.has_preview,
  f.preview_count,
  i.image_path,
  i.variable_name,
  i.width,
  i.height
FROM netcdf_files f
LEFT JOIN netcdf_images i ON f.id = i.file_id
WHERE f.has_preview = TRUE;
```

### 이미지가 있는 파일 찾기
```sql
SELECT filename, preview_count 
FROM netcdf_files 
WHERE has_preview = TRUE
ORDER BY created_at DESC;
```

### 이미지 정보 상세 조회
```sql
SELECT 
  f.filename,
  i.image_path,
  i.variable_name,
  i.width,
  i.height,
  i.file_size,
  i.created_at
FROM netcdf_images i
JOIN netcdf_files f ON i.file_id = f.id
ORDER BY i.created_at DESC;
```

## 이미지 생성 로직

### 1. 좌표 정보 추출
- NetCDF 파일에서 lat, lon 좌표 자동 추출
- 다양한 좌표 변수명 지원 (lon, longitude, x / lat, latitude, y)

### 2. 2D 변수 자동 감지
- lat, lon 등 좌표 변수 제외
- 차원이 2개 이상인 변수 찾기

### 3. 지도 투영
- **좌표 정보가 있는 경우**: 지도 투영 사용 (`pcolormesh`)
  - 메쉬그리드 생성 (lon_2d, lat_2d)
  - 반투명 오버레이 (alpha=0.6)
  - 카카오맵 위에 오버레이 가능
- **좌표 정보가 없는 경우**: 일반 투영 (`imshow`)

### 4. 데이터 추출
- 3D 데이터: 첫 번째 시간 슬라이스
- 4D 데이터: 첫 번째 시간 및 레벨 슬라이스
- NaN 값 자동 처리

### 5. 시각화
- 컬러맵: viridis
- 컬러바 포함
- 제목: 변수명 + 파일명
- 투명 배경 (PNG, transparent=True)
- 좌표 정보가 있으면 격자 추가

### 6. GeoJSON 추출
- 좌표 데이터를 GeoJSON 형식으로 변환
- 카카오맵 등 웹 지도에서 직접 활용 가능
- description 컬럼에 저장

## 성능

### 이미지 생성 시간
- 소형 파일 (수 MB): ~50ms
- 중형 파일 (수십 MB): ~200ms
- 대형 파일 (수백 MB): ~500ms - 2초

### 저장 공간
- 이미지 크기: 약 50-300KB per file
- 1,000개 파일: 약 50-300MB

## 문제 해결

### 이미지가 생성되지 않는 경우
1. matplotlib 설치 확인
```bash
pip install matplotlib
```

2. 2D 변수가 없는 파일은 이미지 생성 안 됨
   - 1D 데이터는 이미지 생성 안 함

3. 라이브러리 import 오류
```bash
# 필요 라이브러리 재설치
pip install netcdf4 matplotlib Pillow
```

### 이미지 품질 개선
```python
# config.py에서 해상도 조정
IMAGE_DPI = 300  # 더 높은 해상도
```

## 커스터마이징

### 이미지 크기 변경
```python
# netcdf_database.py의 generate_preview_image() 함수 수정
fig, ax = plt.subplots(figsize=(12, 10), dpi=IMAGE_DPI)  # 더 큰 크기
```

### 컬러맵 변경
```python
# netcdf_database.py
im = ax.imshow(data, cmap='hot', aspect='auto')  # 다른 컬러맵
```

## 예제

### 웹 인터페이스에서 이미지 표시
```html
<!-- templates/index.html -->
{% for file in files %}
  {% if file.has_preview %}
    <img src="/generated_images/{{ file.id }}/{{ file.filename }}.png" 
         alt="{{ file.filename }}">
  {% endif %}
{% endfor %}
```

### Python에서 이미지 경로 조회
```python
import mysql.connector
from config import DB_CONFIG

conn = mysql.connector.connect(**DB_CONFIG)
cursor = conn.cursor()

query = """
  SELECT i.image_path 
  FROM netcdf_images i
  JOIN netcdf_files f ON i.file_id = f.id
  WHERE f.filename = 'gk2a_ami_le1b_vi006_ko005lc_skorea_202510201640.nc'
"""
cursor.execute(query)
result = cursor.fetchone()
image_path = result[0] if result else None
```

## 주의사항
- 이미지 생성은 선택적 기능입니다 (비활성화 가능)
- 이미지 생성 실패해도 파일 저장은 성공
- 이미지 디렉토리 자동 생성
- FOREIGN KEY CASCADE로 파일 삭제 시 이미지도 자동 삭제

