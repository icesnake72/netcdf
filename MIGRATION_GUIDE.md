# NetCDF 메타데이터 추가 마이그레이션 가이드

## 개요
기존 시스템에 NetCDF 파일의 메타데이터를 추출하여 저장하는 기능을 추가했습니다.

## 마이그레이션 단계

### 1. 데이터베이스 컬럼 추가
```bash
mysql -u root -p1234 netcdf < add_metadata_columns.sql
```

또는 MySQL 클라이언트에서:
```bash
mysql -u root -p1234
use netcdf;
source add_metadata_columns.sql;
```

### 2. 필요한 라이브러리 설치
```bash
# 가상환경 활성화
source venv/bin/activate

# netCDF4 라이브러리 설치
pip install -r requirements.txt
```

### 3. 기존 데이터 업데이트 (선택사항)
기존 파일의 메타데이터를 추가하려면:
```python
# update_existing_files.py 실행
python3 update_existing_files.py
```

## 새로운 컬럼 설명

### 추가된 컬럼들
1. **file_size** (BIGINT): 파일 크기 (bytes)
2. **variable_count** (INT): 변수 개수
3. **dimension_count** (INT): 차원 개수
4. **variables** (TEXT/JSON): 변수 목록
5. **dimensions** (TEXT/JSON): 차원 정보
6. **global_attributes** (TEXT/JSON): 글로벌 속성
7. **has_coordinates** (BOOLEAN): 좌표계 정보 포함 여부
8. **updated_at** (TIMESTAMP): 수정 시간

## 자동 호환성
- 메타데이터 컬럼이 없는 경우: 기존 방식으로 작동
- 메타데이터 컬럼이 있는 경우: 메타데이터까지 저장

## 사용 방법

### 1. 새 파일 추가
```bash
# 자동으로 메타데이터 추출됨
python3 netcdf_manual.py -d /path/to/netcdf/files
```

### 2. 웹 인터페이스에서
웹 인터페이스에서 파일을 처리하면 자동으로 메타데이터가 추출되어 저장됩니다.

### 3. 메타데이터 조회
```sql
-- 변수 개수가 많은 파일 찾기
SELECT filename, variable_count, file_size
FROM netcdf_files
WHERE variable_count > 10
ORDER BY variable_count DESC;

-- 특정 변수를 포함한 파일 찾기
SELECT filename, variables
FROM netcdf_files
WHERE variables LIKE '%temperature%';

-- 차원 정보 조회
SELECT filename, JSON_EXTRACT(dimensions, '$.lat.size') as lat_size
FROM netcdf_files
WHERE has_coordinates = TRUE;
```

## 성능 영향
- 파일 읽기 시간: 파일당 수십~수백 밀리초
- 저장 공간: 파일당 약 1-5KB 추가 (JSON 데이터)
- 전체 처리 시간: 대략 2-5배 증가 (파일 읽기 필요)

## 문제 해결

### netCDF4 라이브러리 설치 실패
```bash
# Ubuntu/Debian
sudo apt-get install libnetcdf-dev libhdf5-dev

# macOS
brew install netcdf hdf5

# 그 후 다시 설치
pip install netcdf4
```

### 메타데이터 추출 실패
- netCDF4 라이브러리가 없으면 파일 크기만 저장
- 파일이 손상되었으면 자동으로 건너뜀
- 로그에 경고 메시지 기록

