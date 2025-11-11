# NetCDF 데이터 저장 전략 분석

## 현재 구조 (메타데이터만 저장)
```
┌─────────────────────┐
│   데이터베이스      │
│  - 파일 정보        │
│  - 메타데이터       │
│  - 검색 인덱스      │
└─────────────────────┘
         ↓
┌─────────────────────┐
│   파일 시스템       │
│  - 실제 NetCDF      │
│  - 대용량 데이터    │
└─────────────────────┘
```

## 방법 비교

### 1. 메타데이터만 저장 (현재 방식) ✅ 권장
**장점:**
- ✅ 빠른 검색 및 쿼리
- ✅ 데이터베이스 크기 최소화
- ✅ 원본 파일 보존
- ✅ 파일 포맷 변경에 유연
- ✅ 데이터 관리 간단

**단점:**
- ⚠️ 실제 데이터 접근 시 파일 읽기 필요
- ⚠️ 네트워크 파일 시스템 사용 시 느릴 수 있음

**용량 예시:**
- 메타데이터만: ~100 bytes per record
- NetCDF 파일: 수 MB ~ 수십 MB per file
- **차이: 10,000배 이상**

### 2. 실제 데이터까지 DB에 저장
**장점:**
- ✅ 중앙 집중식 관리
- ✅ 빠른 데이터 접근 (상대적)
- ✅ 트랜잭션 지원

**단점:**
- ❌ 매우 큰 데이터베이스 필요
- ❌ 복잡한 스키마 설계
- ❌ 데이터 추출 및 변환 오버헤드
- ❌ 백업 용량 급증
- ❌ 비효율적인 저장 (NetCDF는 이미 최적화된 형식)

**예상 용량:**
- 1,000개 파일 × 10 MB = **10 GB 이상**
- 데이터베이스 백업 시간 급증

## 구체적인 추천 접근법

### 현재 방식 개선: 하이브리드 접근

```python
# 추천 구조
CREATE TABLE netcdf_files (
  id INT AUTO_INCREMENT PRIMARY KEY,
  filename VARCHAR(255) NOT NULL,
  filepath VARCHAR(500) NOT NULL,
  
  # 메타데이터 (현재)
  satellite VARCHAR(50) NOT NULL,
  sensor VARCHAR(50) NOT NULL,
  data_level VARCHAR(50) NOT NULL,
  variable_id VARCHAR(50) NOT NULL,
  region_code VARCHAR(50) NOT NULL,
  region_name VARCHAR(50) NOT NULL,
  observation_datetime DATETIME NOT NULL,
  
  # 추가된 메타데이터 (권장)
  file_size BIGINT,           -- 파일 크기
  data_start DATETIME,        -- 데이터 시작 시간
  data_end DATETIME,          -- 데이터 끝 시간
  variables TEXT,             -- 변수 목록 (JSON)
  dimensions TEXT,            -- 차원 정보 (JSON)
  attributes TEXT,            -- 글로벌 속성 (JSON)
  
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  
  INDEX idx_observation_datetime (observation_datetime),
  INDEX idx_satellite (satellite),
  INDEX idx_variable_id (variable_id),
  INDEX idx_region_code (region_code)
);
```

### 실제 데이터 접근 방법

```python
# 1. 메타데이터로 검색
SELECT * FROM netcdf_files 
WHERE satellite = 'gk2a' 
  AND observation_datetime BETWEEN '2025-10-20' AND '2025-10-21';

# 2. 선택한 파일의 실제 데이터 읽기
import netCDF4
file = netCDF4.Dataset(filepath)
temperature = file.variables['temperature'][:]
```

## 사용 사례별 권장사항

### 케이스 1: 파일 관리 + 간헐적 분석
- **현재 방식 유지** ✅
- 메타데이터로 검색 후 필요 시 파일 읽기
- 가장 일반적인 사용

### 케이스 2: 자주 사용하는 특정 변수만 추출
- **추가 테이블 생성** 고려
```sql
CREATE TABLE extracted_data (
  file_id INT,
  variable_name VARCHAR(50),
  data_values JSON,  -- 또는 LONGBLOB
  FOREIGN KEY (file_id) REFERENCES netcdf_files(id)
);
```
- 자주 조회하는 변수만 저장 (예: 온도, 습도)
- 원본 파일은 유지

### 케이스 3: 실시간 모니터링/시각화
- **시계열 데이터베이스** 고려 (InfluxDB, TimescaleDB)
- 또는 **캐시 레이어** 추가 (Redis)
- 전체 데이터를 DB에 저장하지 않고 핵심 변수만

## 결론

**현재 방식(메타데이터만 저장)을 유지하고 필요시 파일 읽기**가 가장 효율적입니다.

### 이유:
1. NetCDF는 이미 효율적인 과학 데이터 형식
2. 데이터베이스에 저장하면 2중 저장이 됨
3. 검색이 빠르고 관리가 쉬움
4. 필요 시 필요한 파일만 선택적으로 읽을 수 있음

### 개선 사항 제안:
1. 파일의 추가 메타데이터 추출 (변수 목록, 차원 정보 등)
2. 빠른 접근을 위한 캐시 레이어 추가
3. 자주 사용하는 변수만 별도 저장 고려

