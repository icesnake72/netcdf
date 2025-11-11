# NetCDF 파일 데이터베이스 저장 프로젝트

## 개요
NetCDF 파일의 파일명으로부터 메타데이터를 추출하여 데이터베이스에 저장하는 프로젝트입니다.
자동 스케줄링, 수동 입력, 웹 인터페이스 기능을 제공합니다.

## 주요 기능
- 📅 **자동 스케줄링**: 하루 2회(오전 9시, 저녁 9시) 자동으로 폴더 스캔
- 🖥️ **웹 인터페이스**: 브라우저에서 파일 관리
- 💻 **수동 실행**: 명령줄에서 특정 폴더 처리
- 🔍 **중복 체크**: 이미 존재하는 파일은 건너뜀
- 📊 **통계 제공**: 데이터베이스 통계 확인
- 🖼️ **자동 이미지 생성**: NetCDF 데이터를 이미지로 변환 (v2.0)
- 📝 **메타데이터 추출**: 파일 내부 구조 자동 추출 (v2.0)

## 시스템 요구사항
- Python 3.7 이상
- MySQL 8.0 이상
- 필요한 Python 패키지: `requirements.txt` 참조

## 설치 방법

### 1. 가상환경 생성 (선택사항)
```bash
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# 또는
venv\Scripts\activate  # Windows
```

### 2. 패키지 설치
```bash
pip install -r requirements.txt
```

### 3. 데이터베이스 설정
`config.py` 파일에서 데이터베이스 정보를 수정합니다:
```python
DB_CONFIG = {
  'host': 'localhost',
  'user': 'root',
  'password': '1234',
  'database': 'netcdf',
  'charset': 'utf8mb4',
  'collation': 'utf8mb4_unicode_ci'
}
```

### 4. 테이블 생성
```bash
mysql -u root -p netcdf < create_netcdf_table.sql
```

## 설치 및 설정

### 1. 데이터베이스 설정
```bash
# MySQL 서버 시작 (필요한 경우)
brew services start mysql  # macOS
# 또는
sudo systemctl start mysql  # Linux

# 데이터베이스 및 테이블 생성
mysql -u root -p1234 < create_netcdf_table.sql

# 메타데이터 컬럼 추가 (신규 기능)
mysql -u root -p1234 netcdf < add_metadata_columns.sql
```

### 2. 라이브러리 설치
```bash
# 가상환경 활성화
source venv/bin/activate

# 필요한 패키지 설치
pip install -r requirements.txt
```

## 사용 방법

### 1. 자동 스케줄링 시작
스케줄러는 하루 2회(오전 9시, 저녁 9시) 자동으로 폴더를 스캔합니다.
```bash
# 방법 1: 실행 스크립트 사용
./run_scheduler.sh

# 방법 2: 직접 실행
python3 netcdf_scheduler.py
```

스케줄 시간은 `config.py`의 `SCHEDULE_HOURS`에서 수정할 수 있습니다.

### 2. 수동 실행
특정 폴더를 수동으로 처리하려면:
```bash
# 기본 디렉토리 처리
python3 netcdf_manual.py -d /path/to/directory

# 여러 디렉토리 처리
python3 netcdf_manual.py -d /path/dir1 -d /path/dir2

# 도움말
python3 netcdf_manual.py --help
```

### 3. 웹 인터페이스 사용
웹 인터페이스를 실행하여 브라우저에서 파일을 관리할 수 있습니다:
```bash
# 방법 1: 실행 스크립트 사용
./start_web.sh

# 방법 2: 직접 실행
python3 netcdf_web.py
```

브라우저에서 `http://localhost:5000`에 접속합니다.

**웹 인터페이스 기능:**
- 📊 현재 데이터베이스 상태 확인
- 📁 디렉토리 스캔 (데이터베이스 삽입 없이)
- 💾 파일을 데이터베이스에 저장
- 🔍 파일 검색

### 4. Cron으로 자동화 (선택사항)
시스템 재시작 후에도 자동으로 실행되도록 cron에 등록:
```bash
# 편집기 열기
crontab -e

# 매일 오전 9시, 저녁 9시에 실행 (경로는 실제 경로로 수정)
0 9,21 * * * cd /path/to/nctodb && python3 netcdf_scheduler.py >> netcdf_scheduler.log 2>&1
```

## 파일 구조

### 핵심 파일
- `config.py`: 데이터베이스 및 스케줄 설정
- `netcdf_database.py`: 데이터베이스 연결 및 파일 처리 로직
- `netcdf_scheduler.py`: 자동 스케줄링 스크립트
- `netcdf_manual.py`: 수동 실행 인터페이스
- `netcdf_web.py`: 웹 인터페이스 (Flask)

### SQL 파일
- `create_netcdf_table.sql`: 테이블 생성 SQL

### 실행 스크립트
- `run_scheduler.sh`: 스케줄러 실행
- `start_web.sh`: 웹 인터페이스 실행

## 테이블 구조

```sql
CREATE TABLE netcdf_files (
  id INT AUTO_INCREMENT PRIMARY KEY,
  filename VARCHAR(255) NOT NULL,
  filepath VARCHAR(500) NOT NULL,
  satellite VARCHAR(50) NOT NULL COMMENT '위성명',
  sensor VARCHAR(50) NOT NULL COMMENT '센서명',
  data_level VARCHAR(50) NOT NULL COMMENT '데이터 레벨',
  variable_id VARCHAR(50) NOT NULL COMMENT '변수/채널 ID',
  region_code VARCHAR(50) NOT NULL COMMENT '지역 코드',
  region_name VARCHAR(50) NOT NULL COMMENT '지역명',
  observation_datetime DATETIME NOT NULL COMMENT '관측 시간',
  observation_date DATE NOT NULL COMMENT '관측 날짜',
  observation_time TIME NOT NULL COMMENT '관측 시간(시:분)',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_observation_datetime (observation_datetime),
  INDEX idx_satellite (satellite),
  INDEX idx_variable_id (variable_id),
  INDEX idx_region_code (region_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

## 파일명 패턴
```
gk2a_ami_le1b_vi006_ko005lc_skorea_202510201640.nc
```
- `gk2a`: 위성명
- `ami`: 센서명
- `le1b`: 데이터 레벨
- `vi006`: 변수 ID
- `ko005lc`: 지역 코드
- `skorea`: 지역명
- `202510201640`: 관측 시간 (YYYYMMDDHHmm 형식)

## 쿼리 예시

### 특정 위성의 데이터 조회
```sql
SELECT * FROM netcdf_files WHERE satellite = 'gk2a';
```

### 날짜 범위로 데이터 조회
```sql
SELECT * FROM netcdf_files 
WHERE observation_datetime BETWEEN '2025-10-20 16:00:00' AND '2025-10-20 17:00:00';
```

### 지역별 데이터 개수 집계
```sql
SELECT region_name, COUNT(*) as count 
FROM netcdf_files 
GROUP BY region_name;
```

### 특정 변수의 데이터 조회
```sql
SELECT * FROM netcdf_files WHERE variable_id = 'vi006';
```

### 메타데이터 활용 (v2.0)
```sql
-- 큰 파일 찾기
SELECT filename, file_size FROM netcdf_files 
WHERE file_size > 10000000 ORDER BY file_size DESC;

-- 변수가 많은 파일
SELECT filename, variable_count, variables FROM netcdf_files 
WHERE variable_count > 5;

-- 특정 변수를 포함한 파일
SELECT filename FROM netcdf_files 
WHERE variables LIKE '%temperature%';
```

### 최근 추가된 파일
```sql
SELECT filename, observation_datetime 
FROM netcdf_files 
ORDER BY created_at DESC 
LIMIT 10;
```

## 로그 파일
- `netcdf_scheduler.log`: 스케줄러 실행 로그

## 인덱스
성능 향상을 위해 다음 필드에 인덱스가 설정되어 있습니다:
- `observation_datetime`: 날짜/시간 범위 쿼리 최적화
- `satellite`: 위성별 필터링
- `variable_id`: 변수별 필터링
- `region_code`: 지역별 필터링

## 문제 해결

### 데이터베이스 연결 오류
1. MySQL 서버가 실행 중인지 확인
2. `config.py`의 데이터베이스 정보 확인
3. 데이터베이스와 테이블이 생성되었는지 확인

### 스케줄러가 실행되지 않음
1. 로그 파일(`netcdf_scheduler.log`) 확인
2. Python 경로 확인
3. 필요한 패키지가 설치되었는지 확인

### 웹 인터페이스 접속 불가
1. 포트 5000이 이미 사용 중인지 확인
2. 방화벽 설정 확인
3. `netcdf_web.py`의 호스트/포트 설정 확인

## 참고사항
- 파일명 형식이 다를 경우 `netcdf_database.py`의 `parse_filename` 함수를 수정해야 합니다
- 파일 경로는 절대 경로로 저장됩니다
- 중복된 파일은 자동으로 건너뜁니다
- 실제 운영 환경에서는 보안 설정을 강화하세요

## 개발자 정보
이 프로젝트는 NetCDF 파일을 자동으로 데이터베이스에 저장하기 위해 개발되었습니다.
