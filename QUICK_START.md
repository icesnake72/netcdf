# 빠른 시작 가이드

## 1. 데이터베이스 마이그레이션

새로 추가된 메타데이터 기능을 사용하려면:

```bash
# MySQL에 연결
mysql -u root -p1234

# netcdf 데이터베이스 선택
use netcdf;

# 메타데이터 컬럼 추가
source add_metadata_columns.sql;
```

또는:
```bash
mysql -u root -p1234 netcdf < add_metadata_columns.sql
```

## 2. 라이브러리 설치

```bash
source venv/bin/activate
pip install -r requirements.txt
```

## 3. 테스트 실행

```bash
# 기존 파일 삭제 후 재생성
mysql -u root -p1234 netcdf -e "DELETE FROM netcdf_files;"

# 파일 처리 (메타데이터 포함)
source venv/bin/activate
python3 netcdf_manual.py -d /Users/eunbumkim/Documents/practice/data/NetCDF
```

## 4. 메타데이터 확인

```sql
SELECT 
  filename,
  file_size,
  variable_count,
  dimension_count,
  variables,
  has_coordinates
FROM netcdf_files
LIMIT 5;
```

## 주요 변경사항

### 이전 (메타데이터 없음)
- 파일명에서만 정보 추출
- 실제 파일 내용 알 수 없음

### 현재 (메타데이터 포함)
- 파일 내부 구조 추출
- 변수 목록 및 개수 확인
- 차원 정보 포함
- 파일 크기 기록

## 자동 호환성

- 메타데이터 컬럼이 없어도 작동
- 컬럼이 있으면 자동으로 메타데이터 저장
- 기존 데이터는 그대로 유지

