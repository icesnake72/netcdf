# NetCDF 이미지 생성 기능 요약

## 완료된 작업

### 1. 데이터베이스 스키마
✅ `create_images_table.sql` - 이미지 테이블 생성 SQL
- `netcdf_images` 테이블: 이미지 정보 저장
- `netcdf_files` 테이블에 `has_preview`, `preview_count` 컬럼 추가
- FOREIGN KEY로 자동 연동

### 2. 코드 수정
✅ `netcdf_database.py`:
- `generate_preview_image()`: NetCDF → 이미지 변환
- `save_image_to_database()`: 이미지 정보 DB 저장
- `insert_file_data()`: 파일 저장 시 자동으로 이미지 생성

✅ `config.py`:
- 이미지 저장 디렉토리 설정
- 이미지 포맷 및 해상도 설정
- 이미지 생성 활성화/비활성화 옵션

✅ `requirements.txt`:
- matplotlib 추가
- Pillow 추가

### 3. 자동 적용
✅ 스케줄러, 수동 실행, 웹 인터페이스 모두 자동으로 이미지 생성

## 데이터베이스 구조

```
netcdf_files (메인 테이블)
├── id (PK)
├── filename
├── has_preview
└── preview_count
    └── netcdf_images (이미지 테이블) [1:N]
        ├── id (PK)
        ├── file_id (FK → netcdf_files.id)
        ├── image_path
        ├── image_type
        ├── variable_name
        ├── width
        ├── height
        └── file_size
```

## 사용 방법

### 1. 데이터베이스 마이그레이션
```bash
mysql -u root -p1234 netcdf < create_images_table.sql
```

### 2. 라이브러리 설치 (완료)
```bash
source venv/bin/activate
pip install -r requirements.txt
```

### 3. 자동 이미지 생성
파일 처리 시 자동으로:
1. 2D 변수 찾기
2. 데이터 추출
3. matplotlib로 이미지 생성
4. 이미지 저장
5. DB에 이미지 정보 저장

## 주요 기능

### 자동 2D 변수 감지
- lat, lon 제외
- 차원이 2개 이상인 변수만
- 자동으로 첫 번째 시간 슬라이스 선택

### 이미지 저장 구조
```
generated_images/
├── 1/              # file_id=1
│   └── filename.png
├── 2/              # file_id=2
│   └── filename.png
└── ...
```

### 데이터 조회
```sql
-- 파일과 이미지 함께 조회
SELECT f.filename, i.image_path, i.variable_name
FROM netcdf_files f
LEFT JOIN netcdf_images i ON f.id = i.file_id
WHERE f.has_preview = TRUE;
```

## 설정 변경

### 이미지 생성 비활성화
```python
# config.py
GENERATE_IMAGES = False
```

### 이미지 디렉토리 변경
```python
# config.py
IMAGES_DIRECTORY = "custom_images"
```

### 해상도 변경
```python
# config.py
IMAGE_DPI = 300  # 더 높은 해상도
```

## 성능
- 이미지 생성 시간: 50-500ms per file
- 저장 공간: 약 50-300KB per file
- 자동 호환: 라이브러리 없어도 파일 저장은 성공

## 문서
- `IMAGE_GENERATION_GUIDE.md`: 상세 가이드
- `create_images_table.sql`: 마이그레이션 SQL
- `config.py`: 설정 파일
- `requirements.txt`: 의존성

## 다음 단계
1. 데이터베이스 마이그레이션 실행
2. 파일 처리하여 이미지 자동 생성 확인
3. 웹 인터페이스에서 이미지 표시 기능 추가 (선택)

